"""Mark qualified leads "In Progress" in the source sheet.

A lead the agent put into Pipedrive is qualified once an AE moves its deal to
"First Outreach" (or any later stage up to "Deal Won"; not Lost, Nurture or
Unqualified). Then its row on the Website Leads, WA Chatbot or Meta Leads tab
gets "In Progress" in the "Lead Status" column.

Only an empty cell is written, so anything the team typed stays. Each lead is
handled once. Pipedrive is only read.
"""
from __future__ import annotations

import datetime as dt
import json

from gspread.utils import rowcol_to_a1

from . import config, db, pipedrive, sheets
from .gtm import _digits, _hkey, _parse_date, _swapped

STATUS = "In Progress"
TABS = ("Website Leads", "WA Chatbot lead form", "Meta Leads")


def _state() -> dict:
    try:
        return json.loads(db.meta_get("src_qualified", "{}") or "{}")
    except ValueError:
        return {}


def _keys(lead: dict) -> set[str]:
    out = {(lead.get("email") or "").strip().lower()}
    if len(_digits(lead.get("phone"))) >= 7:
        out.add("phone:" + _digits(lead["phone"]))
    return out - {""}


def _qualified(c, deal_ids: set[int]) -> set[int]:
    """Which of these deals sit between "First Outreach" and "Deal Won"."""
    pipes = c.get("/pipelines").get("data") or []
    pipe = next((p for p in pipes if _hkey(p["name"]) == _hkey(config.PIPEDRIVE_PIPELINE)), None)
    stages = c.get("/stages", pipeline_id=pipe["id"]).get("data") or [] if pipe else []
    order = {_hkey(s["name"]): s["order_nr"] for s in stages}
    first, won = order.get(_hkey("First Outreach")), order.get(_hkey("Deal Won"))
    if first is None or won is None:
        raise pipedrive.PipedriveError('Stage "First Outreach" or "Deal Won" not found: nothing marked.')
    ids = {s["id"] for s in stages if first <= s["order_nr"] <= won}
    return {d["id"] for d in c.iter_paged("/deals", status="all_not_deleted")
            if d["id"] in deal_ids and d.get("status") != "lost"
            and (d.get("stage_id") in ids or d.get("status") == "won")}


def mark_qualified(live: bool = True) -> dict:
    """Write "In Progress" for the newly qualified leads. live=False only plans."""
    out = {"marked": 0, "not_found": 0, "plan": []}
    if not config.GOOGLE_SOURCE_SHEET_ID or not config.PIPEDRIVE_API_TOKEN or config.HOLD_SOURCE_WRITES:
        return out
    links, state = pipedrive._links(), _state()
    pending = []                                       # (app lead, its deal id)
    for l in db.list_leads():
        link = next((links[k] for k in _keys(l) if k in links), None)
        if link and str(l["id"]) not in state and (l.get("id") or 0) > config.PIPEDRIVE_AFTER_LEAD_ID:
            pending.append((l, link["deal_id"]))
    if not pending:
        return out
    good = _qualified(pipedrive.Client(write=False), {d for _, d in pending})
    pending = [(l, d) for l, d in pending if d in good]
    if not pending:
        return out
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
        if t["sc"] is not None and (t["ec"] is not None or t["pc"] is not None):
            tabs.append(t)

    for l, deal_id in pending:
        hit = None                                     # the row it was read from
        for t in tabs:
            g = _find_row_gap(t["values"], l, t["dc"], t["ec"], t["pc"])
            if g and (hit is None or g[0] < hit[2]):
                hit = (t, g[1], g[0])
        if hit is None:
            out["not_found"] += 1
            continue
        t, row, _ = hit
        sc, r = t["sc"], t["values"][row]
        if not (r[sc] if sc < len(r) else "").strip():
            a1 = rowcol_to_a1(row + 1, sc + 1)
            t["cells"].append({"range": a1, "values": [[STATUS]]})
            out["plan"].append({"tab": t["title"], "cell": a1, "lead": l["id"], "deal_id": deal_id})
            r += [""] * (sc + 1 - len(r))
            r[sc] = STATUS
        state[str(l["id"])] = 1
    for t in tabs:
        if t["cells"] and live:
            t["ws"].batch_update(t["cells"], value_input_option="USER_ENTERED")
    out["marked"] = len(out["plan"])
    if live:
        db.meta_set("src_qualified", json.dumps(state))
    return out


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
