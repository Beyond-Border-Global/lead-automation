"""Keep the lead sheet's "Lead Status" in step with the Pipedrive deal.

- The AE moves the deal to "First Outreach" (or any later stage up to "Deal Won"):
  the lead's row gets "In Progress".
- The AE moves it to "Unqualified": the row gets "Dead lead" (on Meta Leads the
  dropdown has "Not qualified" instead, so that is what is written there).

The sheet leads the way: every row below the start row on the three lead tabs is
looked up in Pipedrive by its email and phone, and by every other email / phone
known to be the same person (their other forms, merged duplicates, the app's own
links). So each repeat form and re-engagement is marked, however often, on
whichever tab it arrives; deals made by hand count too. Marking starts below one
row on each tab (_AFTER, the team's choice of 14 Dec 2026). Deals are checked
every minute and the rows at least every 10 minutes.

A cell is written when it is empty or still holds what LeadSearch wrote itself
(so "In Progress" becomes "Dead lead" when the deal is moved); anything else the
team typed stays. Pipedrive is only read. Every mark is kept in a history (the
"Lead Status" page).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import time

from gspread.utils import rowcol_to_a1

from . import config, db, pipedrive, sheets
from .gtm import _digits, _hkey, _parse_date, _swapped

STATUS = "In Progress"
DEAD = "Dead lead"
_TAB_LABEL = {("Meta Leads", DEAD): "Not qualified "}     # that tab's dropdown has no "Dead lead"


def _label(status: str, tab: str) -> str:
    return _TAB_LABEL.get((tab, status), status)
TABS = ("Website Leads", "WA Chatbot lead form", "Meta Leads")
# The last row on each tab that is NOT marked, recognised by its email and date
# (hashed: no lead details in the code), so it is found even if rows move.
_AFTER = {"Website Leads": "4fd67b4ad65b967d", "WA Chatbot lead form": "24e2f9322a05159f", "Meta Leads": "da0f54c4f514b046"}
_FULL_EVERY = 3600               # a scan of every deal; in between only the changed ones
_ROWS_EVERY = 600                # the sheet rows are looked at again for new forms
_last = {"full": 0.0, "check": 0.0, "rows": 0.0, "error": ""}
_deals: dict[int, dict] = {}     # deal id -> the few fields needed, kept between checks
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
            "status": deal.get("kind") or STATUS,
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


def _scan(c, since: str | None) -> dict[int, dict]:
    """The pipeline's deals as {deal id: deal}, each with its person's "keys".
    kind = "In Progress" (First Outreach up to Deal Won), "Dead lead" (Unqualified)
    or None. since (a Pipedrive "YYYY-MM-DD HH:MM:SS" UTC time): only deals changed
    from then on."""
    pipes = c.get("/pipelines").get("data") or []
    pipe = next((p for p in pipes if _hkey(p["name"]) == _hkey(config.PIPEDRIVE_PIPELINE)), None)
    stages = c.get("/stages", pipeline_id=pipe["id"]).get("data") or [] if pipe else []
    order = {_hkey(s["name"]): s["order_nr"] for s in stages}
    first, won = order.get(_hkey("First Outreach")), order.get(_hkey("Deal Won"))
    if first is None or won is None or order.get(_hkey("Unqualified")) is None:
        raise pipedrive.PipedriveError('Stage "First Outreach", "Deal Won" or "Unqualified" not found: nothing marked.')
    names = {s["id"]: s["name"] for s in stages}
    kinds = {s["id"]: (STATUS if first <= s["order_nr"] <= won else DEAD if _hkey(s["name"]) == _hkey("Unqualified") else None)
             for s in stages}
    params = {"status": "all_not_deleted", "limit": pipedrive.DEALS_PAGE}
    if since:
        params["sort"] = "update_time DESC"
    found = {}
    for d in c.iter_paged("/deals", **params):
        upd = str(d.get("update_time") or d.get("add_time") or "")
        if since and (upd or "9") < since:
            break                                      # newest first: the rest are older
        if pipe and d.get("pipeline_id") not in (None, pipe["id"]):
            continue
        kind = kinds.get(d.get("stage_id"))
        if d.get("status") == "won":
            kind = STATUS
        elif d.get("status") == "lost" and kind != DEAD:
            kind = None
        p = d.get("person_id") if isinstance(d.get("person_id"), dict) else {}
        deal = {"id": d["id"], "title": d.get("title"), "owner_name": d.get("owner_name"),
                "person_name": d.get("person_name"), "kind": kind, "ts": upd,
                "stage": names.get(d.get("stage_id"), "Won" if d.get("status") == "won" else "")}
        deal["keys"] = [k for k in (_email_key(e.get("value")) for e in p.get("email") or []) if k]
        deal["keys"] += [k for k in (_phone_key(ph.get("value")) for ph in p.get("phone") or []) if k]
        found[d["id"]] = deal
    return found


def _email_key(value) -> str:
    return str(value or "").strip().lower()


def _phone_key(value) -> str:
    d = _digits(value)
    return "phone:" + d[-9:] if len(d) >= 9 else ""


class _People:
    """Which emails and phones belong to one person."""

    def __init__(self):
        self.up: dict[str, str] = {}
        self.shared: set[str] = set()      # numbers typed with many emails: not used

    def of(self, k: str) -> str:
        while self.up.get(k, k) != k:
            self.up[k] = self.up.get(self.up[k], self.up[k])
            k = self.up[k]
        return k

    def same(self, keys) -> None:
        keys = [k for k in keys if k]
        for k in keys[1:]:
            a, b = self.of(keys[0]), self.of(k)
            if a != b:
                self.up[b] = a


_NO_LINKEDIN = "Lead didnt find linkedin"


def _li_key(value) -> str:
    m = re.search(r"linkedin\.com/in/([^/?#\s]+)", str(value or "").lower())
    return "li:" + m.group(1) if m else ""


def _lead_contacts(lead: dict) -> list[str]:
    return [k for k in (_email_key(lead.get("email")), _phone_key(lead.get("phone")),
                        _li_key(lead.get("link_raw"))) if k]


def _row_values(t: dict, i: int) -> tuple:
    r = t["values"][i]
    cell = lambda c: r[c].strip() if c is not None and c < len(r) else ""
    return cell, [k for k in (_email_key(cell(t["ec"])), _phone_key(cell(t["pc"])), _li_key(cell(t.get("lc")))) if k]


def _people(leads: list[dict], links: dict, tabs: list[dict]) -> _People:
    people = _People()
    by_id = {l["id"]: l for l in leads}
    pairs = [_lead_contacts(l) for l in leads]
    pairs += [_row_values(t, i)[1] for t in tabs for i in range(1, len(t["values"]))]
    # A number or profile typed with many different emails ("1234567890") ties nobody together.
    emails: dict[str, set] = {}
    for keys in pairs:
        for k in keys[1:]:
            if not keys[0].startswith(("phone:", "li:")):
                emails.setdefault(k, set()).add(keys[0])
    people.shared = shared = {p for p, e in emails.items() if len(e) > 3}
    for keys in pairs:
        people.same([k for k in keys if k not in shared])
    for l in leads:                                    # merged duplicates are the same person
        other = by_id.get(l.get("merged_into"))
        if other:
            people.same(_lead_contacts(l)[:1] + _lead_contacts(other)[:1])
    for d in _deals.values():
        people.same([k for k in d["keys"] if k not in shared])
    for k, v in links.items():
        deal = _deals.get(v.get("deal_id")) if isinstance(v, dict) else None
        if deal and deal["keys"]:
            key = _phone_key(k) if k.startswith("phone:") else _email_key(k)
            people.same([deal["keys"][0], key])
    return people


# The only columns read: whole tabs (long links, messages) don't fit in memory three at a time.
_NEEDED = (("lead status",), ("date of lead", "date od lead", "timestamp"), ("email",), ("number",), ("name",),
           ("time of lead (hongkong time)", "time of lead"), ("linkedin profile url", "linkedin id", "linkedin profile"))


def _read(ws, columns: list) -> list[list[str]]:
    """The tab's rows with only those columns filled, each at its own position."""
    columns = sorted({c for c in columns if c is not None})
    if not columns:
        return []
    letters = [rowcol_to_a1(1, c + 1)[:-1] for c in columns]
    got = ws.batch_get([f"{x}:{x}" for x in letters])
    rows = [[""] * (columns[-1] + 1) for _ in range(max((len(g) for g in got), default=0))]
    for c, cells in zip(columns, got):
        for i, cell in enumerate(cells):
            if cell:
                rows[i][c] = cell[0]
    return rows


def mark_qualified(live: bool = True) -> dict:
    """Write the status on every row whose person's deal calls for one.
    live=False only plans (over every deal)."""
    out = {"marked": 0, "plan": []}
    if not config.GOOGLE_SOURCE_SHEET_ID or not config.PIPEDRIVE_API_TOKEN or config.HOLD_SOURCE_WRITES:
        return out
    now = time.time()
    full = not live or not _deals or now - _last["full"] >= _FULL_EVERY
    since = None if full else dt.datetime.utcfromtimestamp(_last["check"] - 180).strftime("%Y-%m-%d %H:%M:%S")
    with pipedrive._deals_lock:          # one deal listing at a time: two at once doubled the memory
        found = _scan(pipedrive.Client(write=False), since)
    changed = any((_deals.get(i) or {}).get("kind") != d["kind"] or (_deals.get(i) or {}).get("keys") != d["keys"]
                  for i, d in found.items())
    if full:
        _deals.clear()
    _deals.update(found)
    if not full and not changed and now - _last["rows"] < _ROWS_EVERY:
        _last["check"] = now
        return out
    links, state = pipedrive._links(), _state()
    leads = db.lead_contacts()
    hist = history()
    if live and full and db.meta_get("src_q_backfilled") != "1":
        by_lead = {l["id"]: l for l in leads}
        _remember([_entry(by_lead[i], _deals.get(deal) or {"id": deal}, TABS[0] if t == "W" else TABS[2],
                          ("N" if t == "W" else "T") + str(row), _FIRST_AT)
                   for t, i, row, deal in _FIRST_RUN if i in by_lead])
        db.meta_set("src_q_backfilled", "1")
        hist = history()
    wrote = {}                                         # email -> what we wrote for them last
    for e in hist:
        wrote.setdefault(_email_key(e.get("email")), e.get("status") or STATUS)
    lead_ids = {_email_key(l.get("email")): l["id"] for l in sorted(leads, key=lambda l: l.get("id") or 0)}

    sh = sheets._client().open_by_key(config.GOOGLE_SOURCE_SHEET_ID)
    tabs = []
    for title in TABS:
        ws = sh.worksheet(title)
        header = [_hkey(h) for h in ws.row_values(1)]
        col = lambda names, _h=header: next((_h.index(n) for n in names if n in _h), None)
        values = _read(ws, [col(names) for names in _NEEDED])
        t = {"title": title, "values": values, "ws": ws, "sc": col(("lead status",)),
             "dc": col(("date of lead", "date od lead", "timestamp")),
             "ec": col(("email",)), "pc": col(("number",)), "nc": col(("name",)), "cells": [],
             "tc": col(("time of lead (hongkong time)", "time of lead")),
             "lc": col(("linkedin profile url", "linkedin id", "linkedin profile"))}
        # An unfilled chatbot variable in the LinkedIn cell reads as junk: say so plainly.
        if t["lc"] is not None:
            for i, r in enumerate(values[1:], start=1):
                if t["lc"] < len(r) and r[t["lc"]].strip().startswith("{{"):
                    t["cells"].append({"range": rowcol_to_a1(i + 1, t["lc"] + 1), "values": [[_NO_LINKEDIN]]})
                    r[t["lc"]] = _NO_LINKEDIN
        if t["sc"] is None or (t["ec"] is None and t["pc"] is None):
            continue
        t["after"] = _start_row(t)
        if t["after"] is None:                         # never guess where to start
            out.setdefault("no_start_row", []).append(title)
        tabs.append(t)

    people = _people(leads, links, tabs)
    theirs: dict[str, dict] = {}                       # person -> their newest deal
    for d in _deals.values():
        for who in {people.of(k) for k in d["keys"] if k not in people.shared}:
            if who not in theirs or d["ts"] > theirs[who]["ts"]:
                theirs[who] = d

    handled = state.get("rows") or {}                  # row -> the status dealt with there
    state["rows"] = handled
    done_entries = []
    for t in tabs:
        for i in range(len(t["values"]) if t["after"] is None else t["after"] + 1, len(t["values"])):
            cell, keys = _row_values(t, i)
            found_deals = [theirs[w] for w in {people.of(k) for k in keys if k not in people.shared} if w in theirs]
            deal = max(found_deals, key=lambda d: d["ts"]) if found_deals else None
            if not deal or not deal["kind"]:
                continue
            kind, sc = deal["kind"], t["sc"]
            key = t["title"] + "|" + _row_id(cell(t["ec"]) or cell(t["pc"]),
                                             cell(t["dc"]) + " " + cell(t["tc"]))
            if handled.get(key) == kind:
                continue                               # done; a cell the team changed since stays
            email = _email_key(cell(t["ec"]))
            before = handled.get(key) or wrote.get(email)
            cur, text = cell(sc), _label(kind, t["title"])
            if cur != text.strip() and (not cur or (before and cur == _label(before, t["title"]).strip())):
                a1 = rowcol_to_a1(i + 1, sc + 1)
                t["cells"].append({"range": a1, "values": [[text]]})
                out["plan"].append({"tab": t["title"], "cell": a1, "lead": lead_ids.get(email), "deal_id": deal["id"],
                                    "status": kind})
                done_entries.append(_entry({"id": lead_ids.get(email), "name": cell(t["nc"]), "email": email},
                                           deal, t["title"], a1, now))
            handled[key] = kind
        if t["cells"] and live:
            t["ws"].batch_update(t["cells"], value_input_option="USER_ENTERED")
    out["marked"] = len(out["plan"])
    if live:
        db.meta_set("src_qualified", json.dumps(state))
        _remember(done_entries)
        _last["check"] = _last["rows"] = now
        if "no_start_row" in out:
            _last["error"] = "start row not found on " + ", ".join(out["no_start_row"])
        else:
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
