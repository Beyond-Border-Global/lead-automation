"""Mark qualified leads "In Progress" in the source sheet.

A lead the agent put into Pipedrive is qualified once an AE moves its deal to
"First Outreach" (or any later stage up to "Deal Won"; not Lost, Nurture or
Unqualified). Then its row on the Website Leads, WA Chatbot or Meta Leads tab
gets "In Progress" in the "Lead Status" column.

Marking starts below one row on each tab (_AFTER, the team's choice of
14 Dec 2026): that row and everything above it is left as it is.

Only an empty cell is written, so anything the team typed stays. Each lead is
handled once. Pipedrive is only read. Every mark is kept in a history (the
"In Progress" page).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import time

from gspread.utils import rowcol_to_a1

from . import config, db, pipedrive, sheets
from .gtm import _digits, _hkey, _parse_date, _swapped

STATUS = "In Progress"
TABS = ("Website Leads", "WA Chatbot lead form", "Meta Leads")
# The last row on each tab that is NOT marked, recognised by its email and date
# (hashed: no lead details in the code), so it is found even if rows move.
_AFTER = {"Website Leads": "4fd67b4ad65b967d", "WA Chatbot lead form": "24e2f9322a05159f", "Meta Leads": "da0f54c4f514b046"}
_FULL_EVERY = 3600               # a scan of every deal; in between only the changed ones
_last = {"full": 0.0, "check": 0.0, "error": ""}
# Marked on the first run (14 Dec 2026), before the history was kept: lead, tab, cell, deal.
_FIRST_AT = 1797234300
_FIRST_RUN = [("W", 2009, 5118, 5997), ("M", 1969, 3467, 7364), ("W", 1954, 5084, 7351), ("M", 1949, 3464, 7344),
              ("M", 1948, 3463, 7345), ("W", 1945, 5079, 7341), ("W", 1944, 5076, 7340), ("W", 1943, 5077, 7339),
              ("M", 1941, 3462, 7338), ("W", 1940, 5075, 7337), ("W", 1939, 5074, 7335), ("W", 1937, 5072, 7334),
              ("M", 1932, 3461, 7329), ("W", 1931, 5069, 7328), ("W", 1921, 5061, 7315)]


def _state() -> dict:
    try:
        return json.loads(db.meta_get("src_qualified", "{}") or "{}")
    except ValueError:
        return {}


def history() -> list[dict]:
    """What has been marked, newest first."""
    try:
        return json.loads(db.meta_get("src_q_log", "[]") or "[]")
    except ValueError:
        return []


def status() -> dict:
    return {"checked": _last["check"], "error": _last["error"]}


def _remember(entries: list[dict]) -> None:
    if entries:
        db.meta_set("src_q_log", json.dumps(sorted(entries + history(), key=lambda e: -e["at"])[:5000]))


def _entry(lead: dict, deal: dict, tab: str, cell: str, at: float) -> dict:
    return {"at": at, "lead": lead.get("id"), "name": lead.get("name") or deal.get("person_name") or "",
            "email": lead.get("email") or "", "tab": tab, "cell": cell, "deal_id": deal.get("id"),
            "deal": deal.get("title") or "", "ae": deal.get("owner_name") or "", "stage": deal.get("stage") or ""}


def _row_id(email: str, date: str) -> str:
    return hashlib.sha256(f"{email.strip().lower()}|{date.strip()}".encode()).hexdigest()[:16]


def _start_row(t: dict) -> int | None:
    """0-based index of the tab's _AFTER row; None if it can't be found."""
    for i, r in enumerate(t["values"][1:], start=1):
        cell = lambda c: r[c] if c is not None and c < len(r) else ""
        if _row_id(cell(t["ec"]), cell(t["dc"])) == _AFTER[t["title"]]:
            return i
    return None


def _keys(lead: dict) -> set[str]:
    out = {(lead.get("email") or "").strip().lower()}
    if len(_digits(lead.get("phone"))) >= 7:
        out.add("phone:" + _digits(lead["phone"]))
    return out - {""}


def _qualified(c, since: str | None) -> dict[int, dict]:
    """Deals between "First Outreach" and "Deal Won", by id. since (a Pipedrive
    "YYYY-MM-DD HH:MM:SS" UTC time): only deals changed from then on."""
    pipes = c.get("/pipelines").get("data") or []
    pipe = next((p for p in pipes if _hkey(p["name"]) == _hkey(config.PIPEDRIVE_PIPELINE)), None)
    stages = c.get("/stages", pipeline_id=pipe["id"]).get("data") or [] if pipe else []
    order = {_hkey(s["name"]): s["order_nr"] for s in stages}
    first, won = order.get(_hkey("First Outreach")), order.get(_hkey("Deal Won"))
    if first is None or won is None:
        raise pipedrive.PipedriveError('Stage "First Outreach" or "Deal Won" not found: nothing marked.')
    names = {s["id"]: s["name"] for s in stages if first <= s["order_nr"] <= won}
    params = {"status": "all_not_deleted"}
    if since:
        params["sort"] = "update_time DESC"
    out = {}
    for d in c.iter_paged("/deals", **params):
        if since and str(d.get("update_time") or "9") < since:
            break                                      # newest first: the rest are older
        if d.get("status") != "lost" and (d.get("stage_id") in names or d.get("status") == "won"):
            out[d["id"]] = {"id": d["id"], "title": d.get("title"), "owner_name": d.get("owner_name"),
                            "person_name": d.get("person_name"), "stage": names.get(d.get("stage_id"), "Won")}
    return out


def mark_qualified(live: bool = True) -> dict:
    """Write "In Progress" for the newly qualified leads. live=False only plans
    (over every deal)."""
    out = {"marked": 0, "not_found": 0, "plan": []}
    if not config.GOOGLE_SOURCE_SHEET_ID or not config.PIPEDRIVE_API_TOKEN or config.HOLD_SOURCE_WRITES:
        return out
    now = time.time()
    full = not live or now - _last["full"] >= _FULL_EVERY
    since = None if full else dt.datetime.utcfromtimestamp(_last["check"] - 180).strftime("%Y-%m-%d %H:%M:%S")
    good = _qualified(pipedrive.Client(write=False), since)
    links, state = pipedrive._links(), _state()
    leads = db.list_leads()
    if live and full and db.meta_get("src_q_backfilled") != "1":
        by_id = {l["id"]: l for l in leads}
        _remember([_entry(by_id[i], good.get(deal) or {"id": deal}, TABS[0] if t == "W" else TABS[2],
                          ("N" if t == "W" else "T") + str(row), _FIRST_AT)
                   for t, i, row, deal in _FIRST_RUN if i in by_id])
        db.meta_set("src_q_backfilled", "1")
    pending = []                                       # (app lead, its deal)
    for l in leads:
        link = next((links[k] for k in _keys(l) if k in links), None)
        if link and link["deal_id"] in good and str(l["id"]) not in state \
                and (l.get("id") or 0) > config.PIPEDRIVE_AFTER_LEAD_ID:
            pending.append((l, good[link["deal_id"]]))
    done = []
    if pending:
        sh = sheets._client().open_by_key(config.GOOGLE_SOURCE_SHEET_ID)
        tabs = []
        for title in TABS:
            ws = sh.worksheet(title)
            values = ws.get_all_values()
            header = [_hkey(h) for h in (values[0] if values else [])]
            col = lambda names, _h=header: next((_h.index(n) for n in names if n in _h), None)
            t = {"title": title, "ws": ws, "values": values, "sc": col(("lead status",)),
                 "dc": col(("date of lead", "date od lead", "timestamp")),
                 "ec": col(("email",)), "pc": col(("number",)), "cells": []}
            if t["sc"] is None or (t["ec"] is None and t["pc"] is None):
                continue
            t["after"] = _start_row(t)
            if t["after"] is None:                     # never guess where to start
                out.setdefault("no_start_row", []).append(title)
            tabs.append(t)

        for l, deal in pending:
            hit = None                                 # the row it was read from
            for t in tabs:
                g = _find_row_gap(t["values"], l, t["dc"], t["ec"], t["pc"])
                if g and (hit is None or g[0] < hit[2]):
                    hit = (t, g[1], g[0])
            if hit is None:
                out["not_found"] += 1
                continue
            t, row, _ = hit
            sc, r = t["sc"], t["values"][row]
            if t["after"] is None:
                continue                               # tried again once the start row is found
            if row <= t["after"]:
                state[str(l["id"])] = 1                # from before marking started
                continue
            if not (r[sc] if sc < len(r) else "").strip():
                a1 = rowcol_to_a1(row + 1, sc + 1)
                t["cells"].append({"range": a1, "values": [[STATUS]]})
                out["plan"].append({"tab": t["title"], "cell": a1, "lead": l["id"], "deal_id": deal["id"]})
                done.append(_entry(l, deal, t["title"], a1, now))
                r += [""] * (sc + 1 - len(r))
                r[sc] = STATUS
            state[str(l["id"])] = 1
        for t in tabs:
            if t["cells"] and live:
                t["ws"].batch_update(t["cells"], value_input_option="USER_ENTERED")
    out["marked"] = len(out["plan"])
    if live:
        db.meta_set("src_qualified", json.dumps(state))
        _remember(done)
        _last["check"] = now
        if "no_start_row" in out:
            _last["error"] = "start row not found on " + ", ".join(out["no_start_row"])
        elif full:
            _last["error"] = ""
        if full:
            _last["full"] = now
    return out


def note_error(e: Exception) -> None:
    _last["error"] = str(e)[:200]


def _find_row(values: list[list[str]], lead: dict, dc, ec, pc) -> int | None:
    """0-based index of the lead's row: same email or phone, on the lead's date
    (else the closest row within 3 days of it)."""
    best = _find_row_gap(values, lead, dc, ec, pc)
    return best[1] if best else None


def _find_row_gap(values: list[list[str]], lead: dict, dc, ec, pc) -> tuple[int, int] | None:
    """Like _find_row, but (days off the lead's date, index), to compare tabs."""
    email = (lead.get("email") or "").strip().lower()
    phone = _digits(lead.get("phone"))[-9:]
    undated = not (lead.get("lead_date") or "").strip()
    day = _parse_date(lead.get("lead_date") or "") or \
        dt.datetime.utcfromtimestamp(lead.get("created_at") or 0).date()
    best = None
    for i, r in enumerate(values[1:], start=1):
        cell = lambda c: (r[c].strip() if c is not None and c < len(r) else "")
        if not ((email and cell(ec).lower() == email) or
                (len(phone) >= 7 and _digits(cell(pc))[-9:] == phone)):
            continue
        d = _parse_date(cell(dc)) if dc is not None else None
        gap = min((abs((x - day).days) for x in (d, d and _swapped(d)) if x), default=99)
        if undated and not cell(dc):
            gap = 3                                   # a lead read from a row with no date: that row
        if gap <= 3 and (best is None or gap < best[0]):
            best = (gap, i)                           # the first row on the closest day
    return best
