"""Write the cleaned values of the Pipedrive sheet back into the source sheet.

Whatever LeadSearch puts in the Pipedrive sheet for a lead (the verified
LinkedIn link, the name, the visa, company, designation, the AE it went to)
also replaces the old value on that lead's row in its own source tab, so the
lead sheet holds the clean data too.

- Only leads already in the Pipedrive sheet, and only columns the tab has
  (matched by header, e.g. "Linkedin Profile URL" / "Linkedin Id").
- Email and phone are never written: they're how rows are found and deduped.
- A cell is written the first time when it differs from the clean value, and
  later only when the clean value changes, so a hand edit made after that
  stays until LeadSearch's value for that field changes again.
- A name is only replaced by a fuller version of itself (see _better_name),
  and only on rows that have an email or phone.
- Every write is logged with the old value (meta "src_wb_log") to undo it.
"""
from __future__ import annotations

import json
import re
import time

from gspread.utils import rowcol_to_a1

from . import config, db, sheets
from .gtm import _digits, _hkey
from .source_status import _find_row_gap

# Pipedrive-sheet field -> header(s) it goes under in a source tab.
_COLUMNS = {
    "name": ("name",),
    "linkedin profile url": ("linkedin profile url", "linkedin id", "linkedin profile"),
    "visa intrested in": ("visa intrested in", "visa interested in", "visa type"),
    "company": ("company name",),
    "designation": ("designation",),
    "owner name": ("distributed to",),
}
_SKIP_VALUES = {"visa intrested in": {"AE decide"}}


def _state() -> dict:
    try:
        return json.loads(db.meta_get("src_wb", "{}") or "{}")
    except ValueError:
        return {}


_TITLES = {"dr", "mr", "mrs", "ms", "md", "phd", "prof", "jr", "sr"}


def _name_toks(name: str) -> list[str]:
    toks = re.sub(r"[^\w\s]", " ", name.lower()).split()
    return [t for t in toks if t not in _TITLES]


def _clean_name(name: str) -> str:
    """A LinkedIn name without its extras: 'Joel Schuurman, CPA' -> 'Joel Schuurman',
    'Yuxin Yang — Sensors…' -> 'Yuxin Yang', 'KK (Mechatronics)' -> 'KK';
    ALL CAPS -> Title Case."""
    name = re.split(r"\s[—–|-]\s|,|\s\(", name)[0].strip()
    return name.title() if name.isupper() else name


def _better_name(new: str, old: str) -> bool:
    """Only a fuller version of the same name replaces it: every word of the old
    name is in the new one, and the new one has more ('Luis Salinas, MD' ->
    'Luis Eduardo Salinas Ruiz'). Never 'Kenneth Munachi' -> 'Kenneth', never an
    initial ('Thomas Z.'), never just a title added ('Dr.Ranjith Gopalan')."""
    n, o = _name_toks(new), _name_toks(old)
    if not o:
        return bool(n)
    if any(len(t) == 1 for t in n):
        return False
    return set(o) <= set(n) and len(n) > len(o)


def sync(channel_of, fields_of, live: bool = True) -> dict:
    """Write back every pushed lead's changed values. live=False only plans.
    Returns {"written": n, "rows": n, "plan": [...], "not_found": n}."""
    out = {"written": 0, "rows": 0, "not_found": 0, "plan": []}
    if not config.GOOGLE_SOURCE_SHEET_ID or (live and config.HOLD_SOURCE_WRITES):
        return out
    state = _state()
    leads = [l for l in db.list_leads() if l.get("pushed") and l.get("origin") == "sheet"
             and l.get("status") == "accepted"]
    if not leads:
        return out
    sh = sheets._client().open_by_key(config.GOOGLE_SOURCE_SHEET_ID)
    tabs = [t.strip() for t in (config.GOOGLE_SOURCE_TAB or "").split(",") if t.strip()] \
        or [ws.title for ws in sh.worksheets()]
    # Every tab, read once (see the row choice below).
    sheet_tabs = []
    for title in tabs:
        ws = sh.worksheet(title)
        values = ws.get_all_values()
        if not values:
            continue
        header = [_hkey(h) for h in values[0]]
        col = lambda names, _h=header: next((_h.index(n) for n in names if n in _h), None)
        ec, pc = col(("email",)), col(("number",))
        if ec is None and pc is None:
            continue
        sheet_tabs.append({
            "title": title, "ws": ws, "values": values, "channel": channel_of(title),
            "lead_tab": channel_of(title) != title,
            "dc": col(("date of lead", "date od lead", "timestamp")), "ec": ec, "pc": pc,
            "targets": {f: c for f, names in _COLUMNS.items() if (c := col(names)) is not None},
            "cells": [],
        })
    log = []
    for l in leads:
        ch = l.get("channel") or ""
        # The row it was read from: the closest date over every lead tab; on a
        # tie, the lead's channel tab. A merged lead keeps the row it was read
        # from (e.g. a WA chatbot row) while it is credited to a higher channel
        # (Meta), so that row is not always on its channel's tab.
        hit = None
        for t in sheet_tabs:
            if not (t["channel"] == ch or t["lead_tab"]):
                continue                     # never e.g. "[Import] SQL" or "AE feedback"
            g = _find_row_gap(t["values"], l, t["dc"], t["ec"], t["pc"])
            if g and (hit is None or (g[0], t["channel"] != ch) < (hit[2], hit[0]["channel"] != ch)):
                hit = (t, g[1], g[0])
        if hit is None:
            out["not_found"] += 1
            continue
        t, row, _ = hit
        values, title = t["values"], t["title"]
        f = fields_of(l)
        last = state.get(str(l["id"]), {})
        changed = []
        for field, c in t["targets"].items():
            new = f.get(field, "")
            if field == "name":
                new = _clean_name(new)
            cur = values[row][c].strip() if c < len(values[row]) else ""
            # What was written is remembered per tab (plain key = the channel's tab,
            # as before), so a row on another tab is still written once.
            key = field if t["channel"] == ch else f"{title}|{field}"
            if key in last and last[key] == new:
                continue                         # already written; a later hand edit stays
            if new in _SKIP_VALUES.get(field, ()) or (not new and field != "linkedin profile url"):
                continue                         # nothing clean to write (a cleared link is)
            if field == "name" and (not _better_name(new, cur) or not (l.get("email") or l.get("phone"))):
                continue
            if new == cur:
                last[key] = new
                continue
            t["cells"].append({"range": rowcol_to_a1(row + 1, c + 1), "values": [[new]]})
            changed.append({"field": field, "old": cur, "new": new})
            last[key] = new
        if changed:
            out["rows"] += 1
            out["plan"].append({"lead": l["id"], "name": f.get("name"), "tab": title,
                                "row": row + 1, "changes": changed})
            log += [{"at": time.time(), "lead": l["id"], "tab": title, "row": row + 1, **ch_} for ch_ in changed]
        state[str(l["id"])] = last
    for t in sheet_tabs:
        if t["cells"] and live:
            t["ws"].batch_update(t["cells"], value_input_option="RAW")
        out["written"] += len(t["cells"])
    if live:
        db.meta_set("src_wb", json.dumps(state))
        if log:
            try:
                old = json.loads(db.meta_get("src_wb_log", "[]") or "[]")
            except ValueError:
                old = []
            db.meta_set("src_wb_log", json.dumps((log + old)[:5000]))
    return out


def linkedin_after_push(channel_of, fields_of, written: list[dict]) -> dict:
    """After a manual "Write on Pipe": put the LinkedIn link that was pushed to Pipedrive
    back on the lead's row in the lead sheet (the "Linkedin Profile URL" column of the tab
    it was read from), when it differs from what the row holds (empty, or the raw link the
    lead typed). Nothing else is written, only leads in that push, never a blank link.
    `written` = the plan entries Pipedrive accepted (create / link / update).
    Every row that holds the lead's email, on every lead tab, is updated.
    Each change is logged with its old value (meta "src_wb_log") so it can be undone."""
    out = {"written": 0, "not_found": 0, "plan": []}
    if not config.GOOGLE_SOURCE_SHEET_ID or config.HOLD_SOURCE_WRITES or not written:
        return out
    want = {}
    for e in written:
        k = (e.get("email") or "").strip().lower()
        if k:
            want[k] = e
    leads = {}
    for l in db.list_leads():
        k = (l.get("email") or "").strip().lower()
        if k in want and (l.get("id") or 0) > config.PIPEDRIVE_AFTER_LEAD_ID:
            leads[k] = l                                   # the newest lead with that email
    if not leads:
        return out
    state = _state()
    sh = sheets._client().open_by_key(config.GOOGLE_SOURCE_SHEET_ID)
    titles = [t.strip() for t in (config.GOOGLE_SOURCE_TAB or "").split(",") if t.strip()] \
        or [ws.title for ws in sh.worksheets()]
    tabs = []
    for title in titles:
        if channel_of(title) == title:
            continue                                       # not a lead tab, e.g. "[Import] SQL"
        ws = sh.worksheet(title)
        values = ws.get_all_values()
        if not values:
            continue
        header = [_hkey(h) for h in values[0]]
        col = lambda names, _h=header: next((_h.index(n) for n in names if n in _h), None)
        lc, ec, pc = col(_COLUMNS["linkedin profile url"]), col(("email",)), col(("number",))
        if lc is None or (ec is None and pc is None):
            continue                                       # a tab with no LinkedIn column is left alone
        tabs.append({"title": title, "ws": ws, "values": values, "channel": channel_of(title), "lc": lc,
                     "dc": col(("date of lead", "date od lead", "timestamp")), "ec": ec, "pc": pc, "cells": []})
    log = []
    for l in leads.values():
        new = fields_of(l).get("linkedin profile url", "")
        if not new or state.get(f"li:{l['id']}") == new:
            continue                                       # nothing to write, or already written
        # Every row with this email, on every lead tab (a lead that came in twice, or on
        # several tabs, is updated everywhere). A lead with no email is matched by phone.
        email = (l.get("email") or "").strip().lower()
        phone = _digits(l.get("phone"))[-9:]
        found = 0
        for t in tabs:
            for i, r in enumerate(t["values"][1:], start=1):
                cell = lambda c: (r[c].strip() if c is not None and c < len(r) else "")
                same = (cell(t["ec"]).lower() == email) if email else \
                    (len(phone) >= 7 and _digits(cell(t["pc"]))[-9:] == phone)
                if not same:
                    continue
                found += 1
                cur = cell(t["lc"])
                if cur == new:
                    continue
                t["cells"].append({"range": rowcol_to_a1(i + 1, t["lc"] + 1), "values": [[new]]})
                out["plan"].append({"lead": l["id"], "tab": t["title"], "row": i + 1, "old": cur, "new": new})
                log.append({"at": time.time(), "lead": l["id"], "tab": t["title"], "row": i + 1,
                            "field": "linkedin profile url", "old": cur, "new": new})
        if not found:
            out["not_found"] += 1
            continue
        state[f"li:{l['id']}"] = new
    for t in tabs:
        if t["cells"]:
            t["ws"].batch_update(t["cells"], value_input_option="RAW")
            out["written"] += len(t["cells"])
    db.meta_set("src_wb", json.dumps(state))
    if log:
        try:
            old = json.loads(db.meta_get("src_wb_log", "[]") or "[]")
        except ValueError:
            old = []
        db.meta_set("src_wb_log", json.dumps((log + old)[:5000]))
    return out
