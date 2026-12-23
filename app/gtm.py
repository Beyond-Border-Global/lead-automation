"""Weekly GTM report ("MQL Tracker" tab), recounted from the lead sheet.

Every automation cycle recounts the CURRENT and the PREVIOUS week from the
source sheet (Website / Meta / WhatsApp tabs) and overwrites those weeks' cells:

  - Channel rows: every lead that came in that week counts once, whether it was
    distributed or not, EXCEPT re-engagement leads:
      * a "Re-Engagement …" form, or
      * someone already in Pipedrive (contact made a day or more before this
        application) — they applied again.
    The same person applying twice in a week counts once (first application).
    Junk (test entries, keyboard-mash or bot names — see `_is_junk`) never counts.
    Meta tab -> Inbound - Meta, WhatsApp tab -> Inbound - Website (Whatsapp),
    Website tab -> by its UTM source (see `utm_row`: LinkedIn, Reddit, Meta,
    Google cpc), everything else -> Inbound - Website (SEO + AEO).
  - AE rows ("Rahul - SQL", …): those counted leads that went to an AE — the
    LeadSearch owner of an accepted lead, else the owner of a Pipedrive deal
    made for them since they applied (leads distributed by hand).

The week = the lead's date in the source sheet. Formula cells (Inbound - Total,
Totals) are never written; a week written for the first time gets the previous
week's formulas copied into its blank cells, as the team does by hand.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time

from gspread.utils import rowcol_to_a1

from . import config, db, sheets

_DATE_FORMATS = ("%m/%d/%Y", "%d-%b-%Y", "%d-%B-%Y", "%Y-%m-%d", "%m/%d/%y", "%d %b %Y", "%b %d, %Y",
                 "%m-%d-%Y")
_WEBSITE_ROW = "Inbound - Website (SEO + AEO)"
_TAB_ROWS = {"Meta": "Inbound - Meta", "WhatsApp": "Inbound - Website (Whatsapp)"}
_INTERNAL = ("beyondborder.co.uk", "beyondborderglobal.com")     # our own test entries
_TEST_DOMAINS = ("example.com", "example.org", "example.net", "test.com")
# Same person on two tabs the same day: the first application wins. The WhatsApp
# chatbot follows up Meta ad leads, so Meta goes before WhatsApp.
_TAB_ORDER = {"Website": 0, "Meta": 1, "WhatsApp": 2}
_DATE_WINDOW = 14    # days a lead's date can sit from its neighbours before it's checked for a swap


def _parse_date(text: str) -> dt.date | None:
    t = (text or "").strip()
    if not t:
        return None
    if re.fullmatch(r"4\d{4}(\.\d+)?", t):                 # a Sheets serial date, e.g. 46323
        return dt.date(1899, 12, 30) + dt.timedelta(days=int(float(t)))
    t = t.split("T")[0].split(" ")[0] if re.match(r"\d{4}-\d{2}-\d{2}", t) else t
    for fmt in _DATE_FORMATS:
        try:
            return dt.datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", t)          # "09/30/2026 5:05:51"
    if m:
        try:
            return dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
        except ValueError:
            return None
    return None


def _swapped(d: dt.date) -> dt.date | None:
    """The same date with day and month the other way round, if that's a date."""
    try:
        return dt.date(d.year, d.day, d.month)
    except ValueError:
        return None


def fix_date(raw: str, near: dt.date | None, alt: str = "") -> dt.date | None:
    """A lead's real date, given a date it must be close to (when it arrived, or
    the row above it). New rows can reach the lead sheet with day and month
    swapped (4 Nov as "11-Apr-2026" or a serial number), or with the form's name
    in the date column and the date in the next one ("04/11/2026")."""
    d = _parse_date(raw) or _parse_date(alt)
    if not d:
        return near if (raw or "").strip() else None
    if near and abs((d - near).days) > _DATE_WINDOW:
        s = _swapped(d)
        if s and abs((s - near).days) <= _DATE_WINDOW:
            return s
    return d


def clean_lead_date(raw: str, near: dt.date) -> str:
    """The date text to store: `raw` when it's right, else the corrected date in
    the sheet's own style ("4-Nov-2026"). A blank stays blank."""
    d = fix_date(raw, near)
    if not d or d == _parse_date(raw):
        return raw
    return f"{d.day}-{d:%b-%Y}"


def is_test_entry(email: str, name: str) -> bool:
    """Our own or a made-up test entry ("Test Person", test@example.com)."""
    email, domain = (email or "").strip().lower(), (email or "").strip().lower().split("@")[-1]
    return (domain in _TEST_DOMAINS or domain in _INTERNAL or bool(re.fullmatch(r"test\d*@.*", email))
            or bool(re.search(r"\btest\b", (name or "").lower())))


def _hkey(h: str) -> str:
    return " ".join((h or "").lower().split())


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def _utm(v: str) -> str:
    """A UTM cell, lower-cased; sheet errors (#N/A, #REF!) count as blank."""
    v = (v or "").strip().lower()
    return "" if v.startswith("#") else v


def _source_leads(channel_of, start: dt.date, end: dt.date) -> list[dict]:
    """Source-sheet rows dated start..end (inclusive), oldest first."""
    today = dt.date.today()
    out = []
    for title, rows in sheets.read_source_tabs():
        if not rows:
            continue
        cols = {}
        for i, h in enumerate(rows[0]):
            cols.setdefault(_hkey(h), i)

        def col(r, *names):
            for n in names:
                i = cols.get(n)
                if i is not None and i < len(r) and r[i].strip():
                    return r[i].strip()
            return ""
        channel = channel_of(title)
        order = _TAB_ORDER.get(channel, 3)
        near = None                             # rows run in date order: the row above
        for n, r in enumerate(rows[1:], start=2):
            d = fix_date(col(r, "date of lead", "date od lead", "timestamp"), near,
                         col(r, "time of lead (hongkong time)"))
            near = d or near
            if d and d > today + dt.timedelta(days=1):            # day/month swapped
                try:
                    d = dt.date(d.year, d.day, d.month)
                except ValueError:
                    d = None
            if not d or not start <= d <= end:
                continue
            email = col(r, "email").lower()
            if email.endswith(_INTERNAL):
                continue
            out.append({"date": d, "order": order, "row": n, "channel": channel,
                        "name": col(r, "name"), "email": email, "phone": col(r, "number"),
                        "form": col(r, "form type"), "heard": col(r, "where have you heard about us"),
                        "utm_source": _utm(col(r, "utm_source", "utm source")),
                        "utm_medium": _utm(col(r, "utm_medium", "utm medium"))})
    out.sort(key=lambda x: (x["date"], x["order"], x["row"]))
    return out


def _is_junk(lead: dict) -> bool:
    """Test entries ("Test Person", test@example.com) and made-up names: a
    keyboard mash (kjhdsasdsdf, hardly any vowels) or bot names in random case
    (QBQWWWhdLKEoBnBnWpi)."""
    email, name = lead["email"], lead["name"]
    if is_test_entry(email, name):
        return True
    if "@" in name:                                    # an email typed in the name box
        return False
    for tok in re.findall(r"[A-Za-z]{8,}", name):
        if sum(ch in "aeiouyAEIOUY" for ch in tok) / len(tok) < 0.2 or \
                len(re.findall(r"[a-z][A-Z]", tok)) >= 3:
            return True
    return False


def _channel_row(lead: dict) -> str:
    if lead["channel"] in _TAB_ROWS:
        return _TAB_ROWS[lead["channel"]]
    return utm_row(lead.get("utm_source", ""), lead.get("utm_medium", ""))


def utm_row(source: str, medium: str = "") -> str:
    """Website lead -> GTM channel row, by its UTM source (not by what the lead
    said on the form): linkedin -> Linkedin, reddit -> Reddit, facebook /
    instagram / meta -> Meta, google with a cpc / paid medium -> Google; every
    other lead stays on the Website (SEO + AEO) row."""
    s, m = (source or "").lower(), (medium or "").lower()
    if "linkedin" in s:
        return "Inbound - Linkedin"
    if "reddit" in s:
        return "Inbound - Reddit"
    if s in ("fb", "ig") or any(k in s for k in ("facebook", "instagram", "meta")):
        return "Inbound - Meta"
    if "google" in s and any(k in m for k in ("cpc", "ppc", "paid")):
        return "Inbound - Google"
    return _WEBSITE_ROW


def _pipedrive_info(c, lead: dict, cache: dict, need_owner: bool) -> dict:
    """{person, prior, owner} for the lead's Pipedrive contact, cached per lead.
    The contact lookup runs once (`prior` — in Pipedrive before this
    application — never changes). `owner` (of a deal made since) is re-read at
    most hourly, only while it's needed and still missing, to spare the API."""
    key = f"{lead['email'] or _digits(lead['phone'])}|{lead['date']}"
    hit = cache.get(key)
    if hit and "ids" not in hit and "prior" in hit:     # cached by the first version
        hit["ids"] = [hit["person"]] if hit.get("person") else []
    if hit and "ids" in hit:
        if c and not hit["ids"] and time.time() - hit.get("ids_at", 0) > 3600:
            hit["ids"] = _find_people(c, lead)         # the contact may have been made since
            hit["person"] = min(hit["ids"]) if hit["ids"] else None
            hit["ids_at"] = time.time()
        if need_owner and c and not hit["owner"] and time.time() - hit.get("owner_at", 0) > 3600:
            hit["owner"] = _deal_owner(c, hit["ids"], lead["date"])
            hit["owner_at"] = time.time()
        return hit
    if not c:                                          # no Pipedrive: nothing to cache
        return {"person": None, "prior": False, "owner": "", "ids": []}
    ids = _find_people(c, lead)
    cutoff = (lead["date"] - dt.timedelta(days=1)).isoformat()
    prior = any((c.get(f"/persons/{pid}").get("data") or {}).get("add_time", "9")[:10] < cutoff
                for pid in ids)
    info = {"ids": ids, "person": min(ids) if ids else None, "prior": prior, "ids_at": time.time(),
            "owner": _deal_owner(c, ids, lead["date"]) if need_owner else "",
            "owner_at": time.time() if need_owner else 0}
    cache[key] = info
    return info


def _find_people(c, lead: dict) -> list[int]:
    """Pipedrive contacts with the lead's email, or the same phone number."""
    from .pipedrive import _same_phone
    ids = set()
    if lead["email"]:
        for i in (c.get("/persons/search", term=lead["email"], fields="email",
                        exact_match="true").get("data") or {}).get("items") or []:
            ids.add(i["item"]["id"])
    want = _digits(lead["phone"])
    if len(want) >= 7:
        for i in (c.get("/persons/search", term=want[-9:], fields="phone").get("data") or {}).get("items") or []:
            if any(_same_phone(want, _digits(p)) for p in i["item"].get("phones") or []):
                ids.add(i["item"]["id"])
    return sorted(ids)


def _deal_owner(c, ids: list[int], since: dt.date) -> str:
    """Owner of the first deal made for these contacts on/after `since`."""
    for pid in ids:
        for d in c.get(f"/persons/{pid}/deals", status="all_not_deleted").get("data") or []:
            if (d.get("add_time") or "")[:10] >= since.isoformat():
                u = d.get("user_id")
                if isinstance(u, dict) and u.get("name"):
                    return u["name"]
    return ""


def _app_owners() -> tuple[dict, dict]:
    """LeadSearch's AE per email / phone (accepted leads; duplicates follow
    the lead they were merged into). '' = in LeadSearch but not distributed."""
    leads = {l["id"]: l for l in db.list_leads()}
    by_email, by_phone = {}, {}
    for l in leads.values():
        t, hops = l, 0
        while t and t.get("status") == "duplicate" and t.get("merged_into") and hops < 5:
            t, hops = leads.get(t["merged_into"]), hops + 1
        owner = (t or {}).get("owner") if (t or {}).get("status") == "accepted" else ""
        owner = owner or ""
        e, p = (l.get("email") or "").strip().lower(), _digits(l.get("phone"))[-9:]
        if e and not by_email.get(e):
            by_email[e] = owner
        if len(p) >= 7 and not by_phone.get(p):
            by_phone[p] = owner
    return by_email, by_phone


def count_week(start: dt.date, channel_of) -> dict:
    """{row label: count} for the week starting `start`, plus the per-lead detail."""
    from .pipedrive import Client
    end = start + dt.timedelta(days=6)
    leads = _source_leads(channel_of, start, end)
    c = Client() if config.PIPEDRIVE_API_TOKEN else None
    try:
        cache = json.loads(db.meta_get("gtm_pd_cache", "{}") or "{}")
    except ValueError:
        cache = {}
    by_email, by_phone = _app_owners()
    aes = {n.lower(): n for n in config.AE_ROUND_ROBIN + config.AE_LATAM + [config.AE_PILOT] if n}
    counts, seen, detail = {}, set(), []
    for lead in leads:
        p = _digits(lead["phone"])[-9:]
        in_app = lead["email"] in by_email or (len(p) >= 7 and p in by_phone)
        junk = _is_junk(lead)
        info = {"ids": [], "prior": False} if junk else _pipedrive_info(c, lead, cache, need_owner=False)
        # Same person = any shared contact, email or phone number.
        who = {f"pd:{i}" for i in info["ids"]} | {x for x in (lead["email"], p if len(p) >= 7 else "") if x}
        if junk:
            kind = "junk"
        elif lead["form"].lower().startswith("re-engagement") or info["prior"]:
            kind = "re-engagement"
        elif who & seen:
            kind = "repeat"
            seen |= who
        else:
            kind = "counted"
            seen |= who
        row, ae = _channel_row(lead), ""
        if kind == "counted":
            counts[row] = counts.get(row, 0) + 1
            owner = by_email.get(lead["email"]) or (by_phone.get(p) if len(p) >= 7 else "") or ""
            if not owner and not in_app:              # not in LeadSearch: distributed by hand?
                owner = _pipedrive_info(c, lead, cache, need_owner=True)["owner"]
            first = (owner.split() or [""])[0].lower()
            if first in aes:
                ae = aes[first]
                label = config.GTM_SQL_ROW.format(ae=ae)
                counts[label] = counts.get(label, 0) + 1
        detail.append({**lead, "date": lead["date"].isoformat(), "kind": kind, "row": row, "ae": ae})
    keep = (start - dt.timedelta(days=21)).isoformat()     # forget leads long out of the window
    db.meta_set("gtm_pd_cache", json.dumps({k: v for k, v in cache.items() if k.rsplit("|", 1)[-1] >= keep}))
    return {"counts": counts, "leads": detail}


def _week_rows() -> list[str]:
    """Every row this report owns (overwritten each recount)."""
    rows = [_WEBSITE_ROW, *_TAB_ROWS.values(), *(r for _, r in config.GTM_WEBSITE_HEARD_ROWS)]
    aes = dict.fromkeys(n for n in config.AE_ROUND_ROBIN + config.AE_LATAM + [config.AE_PILOT] if n)
    rows += [config.GTM_SQL_ROW.format(ae=a) for a in aes]
    return list(dict.fromkeys(rows))


def _row_of(rows: dict, label: str) -> int | None:
    """The row for a label. The AE rows are "Rahul - SQL" or, as the team now
    calls them, "Rahul - MQL"."""
    for name in (label, label.replace(" - SQL", " - MQL")):
        if _hkey(name) in rows:
            return rows[_hkey(name)]
    return None


def recount(channel_of, weeks_back: int = 1, write: bool = True) -> dict:
    """Recount this week and `weeks_back` weeks before it; overwrite their cells."""
    out = {"weeks": {}, "changed": 0, "skipped": []}
    if not config.GTM_SHEET_ID:
        return out
    if write and config.HOLD_GTM_PIPEDRIVE:
        out["skipped"].append("GTM report writes are on hold (HOLD_GTM_PIPEDRIVE=true)")
        return out
    ws = sheets._client().open_by_key(config.GTM_SHEET_ID).worksheet(config.GTM_TAB)
    values = ws.get_all_values()
    formulas = ws.get_all_values(value_render_option="FORMULA")
    weeks = [(d, j) for j, h in enumerate(values[0] if values else []) if (d := _parse_date(h))]
    rows = {}
    for i, r in enumerate(values):
        label = _hkey(r[1] if len(r) > 1 else "")
        if label and label not in rows:
            rows[label] = i
    today = dt.date.today()
    current = [(d, j) for d, j in weeks if d <= today < d + dt.timedelta(days=7)]
    if not current:
        out["skipped"].append(f"no week column for {today}")
        return out
    idx = weeks.index(current[-1])
    writes = []
    for d, c in weeks[max(0, idx - weeks_back): idx + 1]:
        res = count_week(d, channel_of)
        out["weeks"][d.isoformat()] = res["counts"]
        out.setdefault("detail", {})[d.isoformat()] = res["leads"]
        if not write:
            continue
        src = _template_col(formulas, weeks, c)
        if src is not None:
            _copy_formulas(ws, values, formulas, src, c)
        for label in _week_rows():
            r = _row_of(rows, label)
            if r is None:
                if res["counts"].get(label):
                    out["skipped"].append(f"no row called {label!r} in {config.GTM_TAB}")
                continue
            if str(formulas[r][c] if c < len(formulas[r]) else "").startswith("="):
                out["skipped"].append(f"{rowcol_to_a1(r + 1, c + 1)} is a formula")
                continue
            n = res["counts"].get(label, 0)
            cur = values[r][c] if c < len(values[r]) else ""
            if str(cur).strip() != (str(n) if n else ""):
                writes.append((r + 1, c + 1, n if n else ""))
    if writes:
        sheets.write_cells(ws, writes)
    out["changed"] = len(writes)
    if write:                                     # what the GTM page shows
        db.meta_set("gtm_last", json.dumps({"at": time.time(), "weeks": out["weeks"],
                                            "detail": out["detail"], "rows": _week_rows()}))
    return out


def last() -> dict:
    """The last recount written to the sheet (for the GTM page)."""
    try:
        return json.loads(db.meta_get("gtm_last", "{}") or "{}")
    except ValueError:
        return {}


def _copy_paste(ws, src_col: int, dst_col: int, rows: list[int] | None, paste_type: str) -> list:
    """copyPaste requests from one column to another (0-based). rows=None -> whole column.
    Sheets shifts relative references, exactly like copying a column by hand."""
    def rng(col, r0=None, r1=None):
        g = {"sheetId": ws.id, "startColumnIndex": col, "endColumnIndex": col + 1}
        if r0 is not None:
            g.update(startRowIndex=r0, endRowIndex=r1)
        return g
    if rows is None:
        return [{"copyPaste": {"source": rng(src_col), "destination": rng(dst_col), "pasteType": paste_type}}]
    return [{"copyPaste": {"source": rng(src_col, r, r + 1), "destination": rng(dst_col, r, r + 1),
                           "pasteType": paste_type}} for r in rows]


def _template_col(formulas, weeks, before: int) -> int | None:
    """The most recent fully set-up week before `before`: the latest week column
    with formulas beyond the row-1 date (future weeks only have the date)."""
    for _, j in sorted(weeks, key=lambda w: w[1], reverse=True):
        if j < before and any(str(fr[j] if j < len(fr) else "").startswith("=")
                              for fr in formulas[1:]):
            return j
    return None


def _copy_formulas(ws, values, formulas, src: int, dst: int) -> int:
    """Copy src week's formulas into dst's BLANK cells (never overwrite)."""
    rows = []
    for i, fr in enumerate(formulas):
        f = fr[src] if src < len(fr) else ""
        cur = (fr[dst] if dst < len(fr) else "")
        if str(f).startswith("=") and str(cur) == "":
            rows.append(i)
    if rows:
        ws.spreadsheet.batch_update({"requests": _copy_paste(ws, src, dst, rows, "PASTE_FORMULA")})
        for i in rows:                                 # keep the local view in sync
            for m in (formulas, values):
                while len(m[i]) <= dst:
                    m[i].append("")
            formulas[i][dst] = "=(copied)"
            values[i][dst] = ""
    return len(rows)


# ── Human-approved flow: plan (read-only) -> a person checks -> push ────────────

def _read_tab():
    ws = sheets.reading(lambda: sheets._client().open_by_key(config.GTM_SHEET_ID).worksheet(config.GTM_TAB))
    values = sheets.reading(ws.get_all_values)
    formulas = sheets.reading(lambda: ws.get_all_values(value_render_option="FORMULA"))
    weeks = [(d, j) for j, h in enumerate(values[0] if values else []) if (d := _parse_date(h))]
    rows = {}
    for i, r in enumerate(values):
        label = _hkey(r[1] if len(r) > 1 else "")
        if label and label not in rows:
            rows[label] = i
    return ws, values, formulas, weeks, rows


def track_from() -> float:
    """When the agent started counting for the GTM sheet: only deals created on Pipedrive
    after this are added. Set the first time the page is opened after this went live,
    so nothing already in the sheet (or already on Pipedrive) is counted again."""
    v = db.meta_get("gtm_track_from", "")
    if not v:
        v = str(time.time())
        db.meta_set("gtm_track_from", v)
    return float(v)


def _counted() -> set:
    try:
        return set(json.loads(db.meta_get("gtm_counted", "[]") or "[]"))
    except ValueError:
        return set()


def _deal_key(e: dict) -> str:
    return f"{e.get('deal_id') or e.get('email') or e.get('name')}|{int(e.get('at') or 0)}"


def plan(channel_of, weeks_back: int = 1) -> dict:
    """Read-only. The GTM sheet follows Pipedrive, not the lead sheet: each deal the
    agent CREATES on Pipedrive (Write on Pipe) after `track_from()` adds 1 to its
    channel row and its AE's row for the week it was created in. The numbers already in
    the sheet are never recounted. Each cell = what the sheet holds now + the new deals
    not yet counted. Nothing is written here."""
    from . import pipedrive
    out = {"at": time.time(), "weeks": {}, "detail": {}, "rows": _week_rows(), "cells": [],
           "setup": [], "skipped": [], "history": push_history(), "deal_keys": [],
           "tracking_since": track_from()}
    if not config.GTM_SHEET_ID:
        out["skipped"].append("No GTM sheet configured (GTM_SHEET_ID).")
        return out
    ws, values, formulas, weeks, rows = _read_tab()
    today = dt.date.today()
    current = [(d, j) for d, j in weeks if d <= today < d + dt.timedelta(days=7)]
    if not current:
        out["skipped"].append(f"no week column for {today}")
        return out
    idx = weeks.index(current[-1])
    span = weeks[max(0, idx - weeks_back): idx + 1]
    counted, since = _counted(), out["tracking_since"]
    deals = [e for e in pipedrive.written()
             if e.get("status") == "create" and (e.get("at") or 0) >= since and _deal_key(e) not in counted]
    # Which channel row each deal belongs to: its lead's tab (+ UTM source for website leads).
    start, end = span[0][0], span[-1][0] + dt.timedelta(days=6)
    chan = {}
    try:
        for l in _source_leads(channel_of, start - dt.timedelta(days=14), end):
            for k in (l["email"], "phone:" + _digits(l["phone"])[-9:]):
                if k and k != "phone:":
                    chan[k] = _channel_row(l)
    except Exception as e:  # noqa: BLE001
        out["skipped"].append(f"could not read the lead sheet for channels: {str(e)[:120]}")
    aes = {n.lower(): n for n in config.AE_ROUND_ROBIN + config.AE_LATAM + [config.AE_PILOT] if n}
    delta = {}                                   # (week iso, row label) -> new deals
    for e in deals:
        day = dt.date.fromtimestamp(e["at"])
        wk = next((d for d, _c in span if d <= day < d + dt.timedelta(days=7)), None)
        if wk is None:
            continue
        email = (e.get("email") or "").lower()
        label = chan.get(email) or _WEBSITE_ROW
        if email not in chan:
            out["skipped"].append(f"{e.get('name')}: channel not found in the lead sheet, counted on {_WEBSITE_ROW}")
        ae = aes.get(((e.get("owner") or "").split() or [""])[0].lower())
        for lab in (label, config.GTM_SQL_ROW.format(ae=ae) if ae else None):
            if lab:
                delta[(wk.isoformat(), lab)] = delta.get((wk.isoformat(), lab), 0) + 1
        out["detail"].setdefault(wk.isoformat(), []).append(
            {"date": day.isoformat(), "name": e.get("name", ""), "email": email, "phone": "", "form": "",
             "kind": "counted", "row": label, "ae": ae or ""})
        out["deal_keys"].append(_deal_key(e))
    for d, c in span:
        wk = d.isoformat()
        out["weeks"][wk] = {lab: n for (w, lab), n in delta.items() if w == wk}
        src = _template_col(formulas, weeks, c)
        if src is not None and any(
                str(fr[src] if src < len(fr) else "").startswith("=") and str(fr[c] if c < len(fr) else "") == ""
                for fr in formulas):
            out["setup"].append(wk)
        for label in _week_rows():
            r = _row_of(rows, label)
            if r is None:
                if delta.get((wk, label)):
                    out["skipped"].append(f"no row called {label!r} in {config.GTM_TAB}")
                continue
            if str(formulas[r][c] if c < len(formulas[r]) else "").startswith("="):
                continue                                   # formula cells are never written
            cur = str(values[r][c] if c < len(values[r]) else "").strip()
            add = delta.get((wk, label), 0)
            try:
                base = int(float(cur)) if cur else 0
            except ValueError:
                out["skipped"].append(f"{rowcol_to_a1(r + 1, c + 1)} holds {cur!r}, not a number: left alone")
                continue
            out["cells"].append({"week": wk, "label": label, "cell": rowcol_to_a1(r + 1, c + 1),
                                 "r": r + 1, "c": c + 1, "current": cur, "add": add,
                                 "new": str(base + add) if (base + add) else "", "changed": add > 0})
    db.meta_set("gtm_last", json.dumps({k: out[k] for k in ("at", "weeks", "detail", "rows")}))
    return out


def push_history() -> list:
    try:
        return json.loads(db.meta_get("gtm_push_log", "[]") or "[]")
    except ValueError:
        return []


def push(cells: list[dict], setup: list[str] | None = None, deal_keys: list[str] | None = None) -> dict:
    """Write exactly the cells a person approved. A cell whose value in the sheet
    changed since the preview is left alone and reported."""
    ws, values, formulas, weeks, _rows = _read_tab()
    writes, done, stale = [], [], []
    for c in cells:
        r, col = int(c["r"]), int(c["c"])
        now = str(values[r - 1][col - 1] if r - 1 < len(values) and col - 1 < len(values[r - 1]) else "").strip()
        if str(formulas[r - 1][col - 1] if r - 1 < len(formulas) and col - 1 < len(formulas[r - 1]) else "").startswith("="):
            stale.append({**c, "now": "a formula"})
        elif now != str(c.get("current", "")).strip():
            stale.append({**c, "now": now})
        else:
            writes.append((r, col, int(c["new"]) if str(c["new"]).strip() else ""))
            done.append({"week": c["week"], "label": c["label"], "cell": c["cell"], "old": now, "new": c["new"], "add": c.get("add", 0)})
    copied = 0
    for wk in setup or []:
        try:
            d = dt.date.fromisoformat(wk)
        except ValueError:
            continue
        col = next((j for dd, j in weeks if dd == d), None)
        src = _template_col(formulas, weeks, col) if col is not None else None
        if src is not None:
            try:
                copied += _copy_formulas(ws, values, formulas, src, col)
            except Exception as e:  # noqa: BLE001
                raise sheets.SheetsError(f"Could not set up the week {wk}: {sheets._why(e)[0]} No numbers were written.") from e
    if writes:
        try:
            sheets.write_cells(ws, writes)
        except sheets.SheetsError as e:
            raise sheets.SheetsError(f"The numbers may not have been written: {sheets._why(e.__cause__ or e)[0]} "
                                     "Look at the sheet before you push again.") from e
    if writes and not stale and deal_keys:         # these deals are in the sheet now: never counted twice
        db.meta_set("gtm_counted", json.dumps(sorted(_counted() | set(deal_keys))[-5000:]))
    log = push_history()
    log.insert(0, {"at": time.time(), "cells": done, "formulas_copied": copied})
    db.meta_set("gtm_push_log", json.dumps(log[:20]))
    return {"written": len(writes), "stale": stale, "formulas_copied": copied}
