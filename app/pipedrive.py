"""Pipedrive sheet -> Pipedrive CRM sync (replaces the Pabbly workflow).

For every complete row of the destination ("Pipedrive") sheet:
  1. find the person by email, then phone; create one if neither matches
  2. set the person's LinkedIn Profile (+ visa / source / message) fields
  3. create the deal "<Visa>_<Name>" in the configured pipeline + stage, owned by
     the row's "Owner (AE) Id" and linked to the person
  4. on later runs, update that same deal / person when the row changes
     (title and owner on the deal; the custom fields on the person). Stage,
     activities etc. are the AEs' and are never touched.

A row whose person already has a deal in the pipeline (e.g. made by Pabbly) is
LINKED to it, not given a second one.

DRY RUN is the default: only read calls go to Pipedrive and the result is a
plan of what would happen. Writes happen only for rows a person ticked and sent
("Write on Pipe"), or for the whole sheet when PIPEDRIVE_WRITE=true; `_write`
refuses otherwise, so nothing can reach the CRM by accident.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
import time

import httpx

from . import config, db, duplicates, sheets
from .dedupe import names_match
from .gtm import _parse_date

API = "https://api.pipedrive.com/v1"


class PipedriveError(RuntimeError):
    pass


# Person custom fields we fill, by their name in Pipedrive -> sheet column.
_PERSON_FIELDS = {
    "linkedin profile": "linkedin profile url",
    "visa interested in": "visa intrested in",
    "lead source": "source",
    "lead's message": "message",
}


def _hkey(header: str) -> str:
    return " ".join((header or "").lower().split())


def _digits(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")


def _same_phone(a: str, b: str) -> bool:
    """Same number, with or without the country code / leading zeros."""
    if len(a) < 7 or len(b) < 7:
        return False
    return a == b or a.endswith(b[-9:]) and b.endswith(a[-9:])


class Client:
    def __init__(self, write: bool = False):
        if not config.PIPEDRIVE_API_TOKEN:
            raise PipedriveError("PIPEDRIVE_API_TOKEN is not set")
        self.write = write
        self.calls = 0
        self._http = httpx.Client(timeout=30, params={"api_token": config.PIPEDRIVE_API_TOKEN})

    def _req(self, method: str, path: str, **kw) -> dict:
        for attempt in range(4):
            self.calls += 1
            r = self._http.request(method, API + path, **kw)
            if r.status_code == 429:                       # rate limited: back off
                time.sleep(2 * (attempt + 1))
                continue
            try:
                body = r.json()
            except ValueError:
                body = {}
            if r.status_code >= 400 or not body.get("success", False):
                raise PipedriveError(f"{method} {path}: {r.status_code} {body.get('error') or r.text[:200]}")
            return body
        raise PipedriveError(f"{method} {path}: rate limited")

    def get(self, path: str, **params) -> dict:
        return self._req("GET", path, params=params)

    def _write(self, method: str, path: str, payload: dict) -> dict:
        if not self.write:
            raise PipedriveError("Write blocked: dry run")
        if config.HOLD_GTM_PIPEDRIVE:
            raise PipedriveError("Pipedrive writes are on hold (HOLD_GTM_PIPEDRIVE=true)")
        return self._req(method, path, json=payload)

    def iter_paged(self, path: str, **params):
        """One page at a time (500, or limit=), so a long list is never held in memory whole."""
        start, size = 0, params.pop("limit", 500)
        while True:
            body = self.get(path, start=start, limit=size, **params)
            yield from (body.get("data") or [])
            more = ((body.get("additional_data") or {}).get("pagination") or {})
            if not more.get("more_items_in_collection"):
                return
            start = more.get("next_start", start + size)

    def paged(self, path: str, **params) -> list[dict]:
        return list(self.iter_paged(path, **params))

    # --- lookups (read-only) ---
    def find_person(self, email: str, phone: str) -> dict | None:
        """The lead's existing contact: same email, else same phone number.
        Phones are compared by digits (Pipedrive may hold "+598 92…" for the
        sheet's "59892…"), so a fuzzy search is filtered to real matches. Of
        several, the oldest contact (the one made when the lead came in) wins."""
        if email:
            items = (self.get("/persons/search", term=email, fields="email",
                              exact_match="true").get("data") or {}).get("items") or []
            if items:
                return min((i["item"] for i in items), key=lambda p: p["id"])
        want = _digits(phone)
        if len(want) < 7:
            return None
        items = (self.get("/persons/search", term=want[-9:], fields="phone").get("data") or {}).get("items") or []
        same = [i["item"] for i in items
                if any(_same_phone(want, _digits(p)) for p in i["item"].get("phones") or [])]
        return min(same, key=lambda p: p["id"]) if same else None

    def persons_by_linkedin(self, url: str, key: str) -> list[dict]:
        """Every contact whose LinkedIn field is this profile (read-only)."""
        slug = duplicates._slug(url)
        if len(slug) < 4 or not key:
            return []
        items = (self.get("/persons/search", term=slug, fields="custom_fields").get("data") or {}).get("items") or []
        same = []
        for i in items:
            it = i["item"]
            vals = [v for v in (it.get("custom_fields") or []) if isinstance(v, str)]
            if any(duplicates._slug(v) == slug for v in vals):
                same.append(it)
        return same

    def person_deals(self, pid: int, pipe_id: int) -> list[dict]:
        return [_slim(d) for d in self.iter_paged(f"/persons/{pid}/deals", status="all_not_deleted")
                if d.get("pipeline_id") == pipe_id]

    # --- writes (blocked unless live) ---
    def write_call(self, method: str, path: str, payload: dict) -> dict:
        return self._write(method, path, payload)

    def create_person(self, payload: dict) -> dict:
        return self._write("POST", "/persons", payload)["data"]

    def update_person(self, pid: int, payload: dict) -> dict:
        return self._write("PUT", f"/persons/{pid}", payload)["data"]

    def create_deal(self, payload: dict) -> dict:
        return self._write("POST", "/deals", payload)["data"]

    def update_deal(self, did: int, payload: dict) -> dict:
        return self._write("PUT", f"/deals/{did}", payload)["data"]


def _setup(c: Client) -> dict:
    """Resolve the pipeline/stage ids and the person custom-field keys by name."""
    pipes = c.get("/pipelines").get("data") or []
    pipe = next((p for p in pipes if _hkey(p["name"]) == _hkey(config.PIPEDRIVE_PIPELINE)), None)
    if not pipe:
        raise PipedriveError(f"No pipeline named {config.PIPEDRIVE_PIPELINE!r} "
                             f"(have: {', '.join(p['name'] for p in pipes)})")
    stages = c.get("/stages", pipeline_id=pipe["id"]).get("data") or []
    stage = next((s for s in stages if _hkey(s["name"]) == _hkey(config.PIPEDRIVE_STAGE)), None)
    if not stage:
        raise PipedriveError(f"No stage {config.PIPEDRIVE_STAGE!r} in {pipe['name']}")
    fields, missing = {}, []
    by_name = {_hkey(f["name"]): f for f in c.paged("/personFields")}
    for name, col in _PERSON_FIELDS.items():
        f = by_name.get(name)
        if not f:
            missing.append(name)
            continue
        opts = {_hkey(o["label"]): o["id"] for o in (f.get("options") or [])}
        fields[col] = {"key": f["key"], "name": f["name"], "type": f.get("field_type"), "options": opts}
    return {"pipeline": pipe, "stage": stage, "fields": fields, "missing_fields": missing}


def _field_value(spec: dict, value: str):
    """A sheet value in the form the person field takes; None = can't set it."""
    if not value:
        return None
    if spec["type"] in ("enum", "set"):
        return spec["options"].get(_hkey(value))     # option id, or None if no such option
    return value


def _rows() -> list[dict]:
    """Complete rows of the Pipedrive sheet as {column key: value, '_row': n}."""
    _ws, values = sheets.open_dest()
    if not values:
        return []
    cols = {}
    for i, h in enumerate(values[0]):
        cols.setdefault(_hkey(h), i)
    out = []
    for n, row in enumerate(values[1:], start=2):
        r = {k: (row[i].strip() if i < len(row) else "") for k, i in cols.items()}
        r["_row"] = n
        out.append(r)
    return out


def _lead_keys(l: dict) -> list[str]:
    keys = [l["email"].strip().lower()] if l.get("email") else []
    if len(_digits(l.get("phone", ""))) >= 7:
        keys.append("phone:" + _digits(l["phone"])[-9:])
    return keys


def _returning_submissions() -> dict[str, list[dict]]:
    """Forms sent again by someone the app already has. It merges them into that person's first lead,
    so they never get a sheet row of their own. {first lead's email / phone: those forms, oldest first}."""
    leads = db.list_leads()
    by_id = {l["id"]: l for l in leads}
    out: dict[str, list[dict]] = {}
    for l in sorted(leads, key=lambda x: x.get("id") or 0):
        if l.get("status") != "duplicate" or (l.get("id") or 0) <= config.PIPEDRIVE_AFTER_LEAD_ID:
            continue
        first = by_id.get(l.get("merged_into"))
        for _ in range(5):                               # follow a chain of merges
            if not first or first.get("merged_into") not in by_id:
                break
            first = by_id[first["merged_into"]]
        if first:
            for k in _lead_keys(first):
                out.setdefault(k, []).append(l)
    return out


def _waiting(forms: list[dict], key: str) -> list[dict]:
    """The forms not dealt with yet, after the last one that was, oldest first."""
    pending = []
    for f in forms:
        if duplicates.state(duplicates.sub_id(f"lead{f['id']}", key)).get("done"):
            pending = []
        else:
            pending.append(f)
    return pending


def _form_dates(*contacts: dict) -> list:
    """The day of every form the app has from this person (their first lead and the repeats)."""
    keys = {k for c in contacts for k in _lead_keys(c)}
    leads = db.list_leads()
    mine = {l["id"] for l in leads if keys & set(_lead_keys(l))}
    mine |= {l.get("merged_into") for l in leads if l["id"] in mine and l.get("merged_into")}
    return [d for d in (_submitted_on(l) for l in leads
                        if l["id"] in mine or l.get("merged_into") in mine) if d]


def _submitted_on(lead: dict):
    return _parse_date(lead.get("lead_date", "")) or (
        dt.datetime.fromtimestamp(lead["created_at"], dt.timezone.utc).date() if lead.get("created_at") else None)


def _after_cutoff(rows: list[dict], returning: dict | None = None) -> list[dict]:
    """Only the sheet rows of leads the app got after the ones handled by hand
    (lead id above PIPEDRIVE_AFTER_LEAD_ID). Everything earlier already has its
    deal. A row that matches no such lead (by email or phone) is left out."""
    cut = config.PIPEDRIVE_AFTER_LEAD_ID
    if not cut:
        return rows
    emails, phones = set(), set()
    for l in db.list_leads():
        if (l.get("id") or 0) > cut:
            if l.get("email"):
                emails.add(l["email"].strip().lower())
            if len(_digits(l.get("phone", ""))) >= 7:
                phones.add(_digits(l["phone"])[-9:])
    return [r for r in rows if r.get("email", "").lower() in emails
            or (len(_digits(r.get("number", ""))) >= 7 and _digits(r["number"])[-9:] in phones)
            or any(k in (returning or {}) for k in _lead_keys({"email": r.get("email"), "phone": r.get("number", "")}))]


def _row_key(r: dict) -> str:
    if r.get("email"):
        return r["email"].lower()
    return "phone:" + _digits(r.get("number", ""))


def _deal_title(r: dict) -> str:
    return f"{r.get('visa intrested in') or 'AE decide'}_{r['name']}"


def _links() -> dict[str, dict]:
    raw = db.meta_get("pd_links", "{}")
    try:
        return json.loads(raw) or {}
    except ValueError:
        return {}


DEALS_PAGE = 200                       # a full deal record is large: small pages keep memory down
_DEALS_TTL = 90                       # seconds a read-only look at the deals is reused
_deals_cache: dict = {"at": 0.0, "pipe": None, "idx": {}}
_deals_lock = threading.Lock()         # one deal listing at a time: two at once doubled the memory


def _when(v) -> float:
    """Pipedrive time ("2026-01-30 05:31:03", UTC) as a unix time; 0 if unknown."""
    try:
        return dt.datetime.strptime(str(v).replace("T", " ")[:19], "%Y-%m-%d %H:%M:%S").replace(
            tzinfo=dt.timezone.utc).timestamp()
    except ValueError:
        return 0.0


def _is_recent(deal: dict) -> bool:
    days = config.PIPEDRIVE_LINK_MAX_DAYS
    return days <= 0 or (deal.get("ts") or 0) >= time.time() - days * 86400


def closed_duplicate(d: dict) -> int | None:
    """A deal someone closed as a duplicate (Lost, with a reason like "Duplicate of deal 7250"):
    the number of the deal it points to, 0 if it names none. None for every other deal."""
    why = d.get("lost_reason") or ""
    if d.get("status") != "lost" or not re.match(r"\s*(?:a )?dup(?:licate|e)?\b", why, re.I):
        return None
    m = re.search(r"\d{2,}", why)
    return int(m.group()) if m else 0


def _slim(d: dict) -> dict:
    """The few things the sync reads of a deal (the full record has hundreds of custom fields)."""
    p = d.get("person_id")
    u = d.get("user_id")
    return {"id": d.get("id"), "title": d.get("title"), "status": d.get("status"),
            "person_id": {"value": p.get("value") if isinstance(p, dict) else p,
                          "name": (p.get("name") or "") if isinstance(p, dict) else ""},
            "dup_of": closed_duplicate(d),
            "owner_id": u.get("id") if isinstance(u, dict) else u,
            "owner_name": u.get("name") if isinstance(u, dict) else "",
            "added": _when(d.get("add_time")),
            "ts": _when(d.get("update_time")) or _when(d.get("add_time"))}


def _deal_index(c: "Client", pipe_id, fresh: bool = False) -> dict[str, list[dict]]:
    """Every deal in the pipeline by its person's email / phone, keeping only what
    the sync reads (id, title, person id). The full deal records (hundreds of
    custom fields each) were what ran the server out of memory."""
    with _deals_lock:
        if not fresh and _deals_cache["pipe"] == pipe_id and time.time() - _deals_cache["at"] < _DEALS_TTL:
            return _deals_cache["idx"]
        idx: dict[str, dict] = {}
        for d in c.iter_paged("/deals", status="all_not_deleted", limit=DEALS_PAGE):
            if d.get("pipeline_id") != pipe_id or not isinstance(d.get("person_id"), dict):
                continue
            p = d["person_id"]
            slim = _slim(d)
            keys = [e["value"].lower() for e in p.get("email") or [] if e.get("value")]
            keys += ["phone:" + _digits(ph["value"])[-9:] for ph in p.get("phone") or []
                     if len(_digits(ph.get("value"))) >= 7]
            for k in keys:
                idx.setdefault(k, []).append(slim)
        _deals_cache.update({"at": 0.0 if fresh else time.time(), "pipe": pipe_id, "idx": idx})
        return idx


def sync(live: bool = False, only: list[dict] | None = None, progress=None, note: str = "") -> dict:
    """Plan (dry run) or apply the sheet -> Pipedrive sync. Returns the plan:
    one entry per sheet row with what was / would be done.

    only = [{"row": n, "key": row key}, …] limits it to those rows (the ones
    ticked in the preview). The key must still match the row, so a sheet that
    changed since the preview can't make it write the wrong lead."""
    if live and config.HOLD_GTM_PIPEDRIVE:
        raise PipedriveError("Pipedrive writes are on hold (HOLD_GTM_PIPEDRIVE=true)")
    if live and only is None and not config.PIPEDRIVE_WRITE:
        raise PipedriveError("Whole-sheet sync is off: set PIPEDRIVE_WRITE=true first")
    if only is not None and not only:
        raise PipedriveError("No rows selected")
    c = Client(write=live)
    setup = _setup(c)
    pipe_id, stage_id = setup["pipeline"]["id"], setup["stage"]["id"]
    fields = setup["fields"]
    links = _links()

    # Every deal in the pipeline, indexed by its person's email/phone, so rows
    # that already have a deal (Pabbly's) get linked instead of duplicated.
    by_contact = _deal_index(c, pipe_id, fresh=live)

    hist = _history()
    plan, counts = [], {"create": 0, "link": 0, "update": 0, "duplicate": 0, "unchanged": 0, "skipped": 0, "error": 0}
    wanted = {int(o["row"]): o.get("key", "") for o in only or []}
    returning = _returning_submissions()
    rows = _after_cutoff(_rows(), returning)
    # A lead can have several rows (same email). Its newest row (the last one) drives the
    # updates to its person; an older row never overwrites them (see _sync_row).
    newest = {_row_key(r): r["_row"] for r in rows}
    if only is not None:
        stale = [n for n, k in wanted.items()
                 if not any(r["_row"] == n and _row_key(r) == k for r in rows)]
        if stale:
            raise PipedriveError(f"The sheet changed since the preview (row {', '.join(map(str, stale))}). "
                                 "Refresh the page, then tick the leads again.")
        rows = [r for r in rows if r["_row"] in wanted]
    for i, r in enumerate(rows):
        if progress:
            progress(i, len(rows), r.get("name", ""))
        day = _parse_date(r.get("date of lead", ""))
        entry = {"row": r["_row"], "key": _row_key(r), "name": r.get("name", ""), "email": r.get("email", ""),
                 "title": "", "owner": r.get("owner name", ""), "source": r.get("source", ""),
                 "linkedin": r.get("linkedin profile url", ""), "number": r.get("number", ""),
                 "visa": r.get("visa intrested in", ""), "company": r.get("company", ""),
                 "designation": r.get("designation", ""),
                 "day": day.isoformat() if day else "", "actions": [], "notes": []}
        plan.append(entry)
        miss = [m for m, ok in (("name", r.get("name")), ("email/number", r.get("email") or r.get("number")),
                                ("owner id", r.get("owner (ae) id")), ("source", r.get("source"))) if not ok]
        if miss:
            entry["status"] = "skipped"
            entry["notes"].append("not ready: no " + ", ".join(miss))
            counts["skipped"] += 1
            continue
        try:
            _sync_row(c, r, entry, links, by_contact, fields, pipe_id, stage_id, hist, returning, newest)
        except (PipedriveError, httpx.HTTPError) as e:
            entry["status"] = "error"
            entry["notes"].append(str(e))
        counts[entry["status"]] = counts.get(entry["status"], 0) + 1
    if live:
        if note:
            for e in plan:
                e["notes"].append(note)
        db.meta_set("pd_links", json.dumps(links))
        db.meta_set("pd_last_sync", str(time.time()))
        _log([e for e in plan if e["status"] in ("create", "link", "update", "duplicate", "error")])
    return {"live": live, "counts": counts, "plan": plan, "api_calls": c.calls,
            "pipeline": setup["pipeline"]["name"], "stage": setup["stage"]["name"],
            "fields": {v["name"]: v["type"] for v in fields.values()},
            "missing_fields": setup["missing_fields"], "domain": config.PIPEDRIVE_DOMAIN}


def _history() -> dict[str, dict]:
    """What was already written per lead email: {email: {"rows": {sheet rows}, "first": time}}.
    A new sheet row for the same email is a new form submission (a returning lead)."""
    out: dict[str, dict] = {}
    for e in written():
        if e.get("status") in ("create", "link", "update", "duplicate") and e.get("email") and e.get("row"):
            h = out.setdefault(e["email"].lower(), {"rows": set(), "first": e.get("at") or 0})
            h["rows"].add(e["row"])
            h["first"] = min(h["first"], e.get("at") or h["first"])
    return out


def _is_returning(link: dict, r: dict, hist: dict, day) -> bool:
    """A sheet row we have no record of, for a lead we already made / linked a deal for,
    and dated no earlier than that write: a new submission by the same person."""
    h = hist.get(r.get("email", "").lower()) or {"rows": set(), "first": 0}
    rows = set(link.get("rows") or []) | h["rows"]
    if not rows or r["_row"] in rows:
        return False
    if day and h["first"] and day < (dt.datetime.fromtimestamp(h["first"], dt.timezone.utc).date() - dt.timedelta(days=1)):
        return False                                      # an old row that only moved (sheet re-sorted)
    return True


def _predates(deal: dict, day) -> bool:
    """The deal was made before this submission, so it is the lead's earlier deal."""
    if not day or not deal.get("added"):
        return True
    return deal["added"] < dt.datetime.combine(day, dt.time.min, dt.timezone.utc).timestamp()


def _came_after(deal: dict, form: dict, day) -> bool:
    """A repeat form sent after the lead had this deal: on a later day, or the same day
    and taken in after the deal was made."""
    if _predates(deal, day):
        return True
    made = dt.datetime.fromtimestamp(deal["added"], dt.timezone.utc).date()
    return made == day and (form.get("created_at") or 0) > deal["added"]


def _real_phone(digits: str) -> bool:
    """Long enough, and not a placeholder like 0000000000 or 1234567890."""
    tail = digits[-9:]
    return len(digits) >= 7 and len(set(tail)) > 2 and tail not in "01234567890"


def _existing(c: Client, r: dict, by_contact: dict, fields: dict, pipe_id: int) -> tuple[list[dict], str]:
    """Every deal of this lead in the pipeline, whichever contact it hangs on. Read-only.
    By email and by phone together: one person with two emails has two contacts, and a look
    at the email alone never sees the other deal. A deal found ONLY by phone while the email
    has its own counts if the name matches too (a couple can share a phone, and a merge can't
    be undone). By LinkedIn profile when neither finds any, and always before a write (it is
    a search per lead, too many for every preview). A name alone never matches."""
    em = r.get("email", "").lower()
    digits = _digits(r.get("number", ""))
    deals = list(by_contact.get(em) or []) if em else []
    why = "same email"
    by_phone = list(by_contact.get("phone:" + digits[-9:]) or []) if _real_phone(digits) else []
    if deals:
        deals += [d for d in by_phone if names_match(d["person_id"].get("name") or "", r.get("name", ""))]
    else:
        deals, why = by_phone, "same phone number"
    url = r.get("linkedin profile url", "")
    if (not deals or c.write) and url.lower().startswith("http") and "linkedin profile url" in fields:
        try:
            more = [d for p in c.persons_by_linkedin(url, fields["linkedin profile url"]["key"])
                    for d in c.person_deals(p["id"], pipe_id)]
            if not deals:
                why = "same LinkedIn profile"
            deals += more
        except (PipedriveError, httpx.HTTPError):
            pass
    return _without_closed(c, list({d["id"]: d for d in deals}.values()), pipe_id), why


def _without_closed(c: Client, deals: list[dict], pipe_id: int) -> list[dict]:
    """Leave out deals closed as a duplicate, so they are never reopened. If that is all
    there is, go to the deal their reason names; if it names none, they stay and
    pick_original holds the lead for a person."""
    kept = [d for d in deals if d.get("dup_of") is None]
    if kept or not deals:
        return kept
    for d in deals:
        n, seen = d["dup_of"], {d["id"]}
        while n and n not in seen and len(seen) < 5:
            seen.add(n)
            try:
                full = c.get(f"/deals/{n}").get("data") or {}
            except (PipedriveError, httpx.HTTPError):
                break
            if not full.get("id") or full.get("deleted") or full.get("status") == "deleted" or full.get("pipeline_id") != pipe_id:
                break
            nxt = _slim(full)
            if nxt["dup_of"] is None:
                return [nxt]
            n = nxt["dup_of"]
    return deals


def _sync_row(c: Client, r: dict, entry: dict, links: dict, by_contact: dict,
              fields: dict, pipe_id: int, stage_id: int, hist: dict, returning: dict,
              newest: dict | None = None) -> None:
    key = _row_key(r)
    title = _deal_title(r)
    entry["title"] = title
    owner = int(r["owner (ae) id"])
    custom = {}
    for col, spec in fields.items():
        v = _field_value(spec, r.get(col, ""))
        if v is None and r.get(col) and spec["type"] in ("enum", "set"):
            entry["notes"].append(f"{spec['name']}: no option {r[col]!r} in Pipedrive")
        elif v is not None:
            custom[spec["key"]] = v
    want = {"title": title, "owner": owner, "custom": custom}

    # Forms sent again by this person (merged in the app, so they have no row of their own).
    forms = next((returning[k] for k in _lead_keys({"email": r.get("email"), "phone": r.get("number", "")})
                  if k in returning), None)
    forms = _waiting(forms, key) if forms else []
    if forms:
        deals, why = _existing(c, r, by_contact, fields, pipe_id)
        # A form from before the deal isn't a repeat; it must not hold back the ones after it.
        forms = [f for f in forms if deals and any(_came_after(d, f, _submitted_on(f)) for d in deals)]
    if forms:
        # One press of Write on Pipe deals with every form waiting, each with its own alert and
        # note; taking one per press left the lead on the page again and again.
        done_steps: list[str] = []
        for sub in forms if c.write else forms[-1:]:
            sday = _submitted_on(sub)
            again = dict(r, _sub=f"lead{sub['id']}", message=sub.get("message") or "",
                         email=sub.get("email") or r.get("email", ""), number=sub.get("phone") or r.get("number", ""))
            again["_day"] = sday
            again["_platform"] = sub.get("channel") or ""
            again["_dates"] = _form_dates({"email": r.get("email"), "phone": r.get("number", "")}, sub)
            if sub.get("linkedin"):
                again["linkedin profile url"] = sub["linkedin"]
            entry["notes"].append("sent another form" + (f" on {sday:%d %b}" if sday else "")
                                  + (f" ({sub['channel']})" if sub.get("channel") else ""))
            if not c.write:
                duplicates.preview(c, again, entry, deals, fields, config.PIPEDRIVE_DOMAIN, why)
                if len(forms) > 1:
                    entry["notes"].append(f"{len(forms)} forms waiting: Write on Pipe handles them all, one alert each")
                break
            duplicates.execute(c, again, entry, deals, fields, links, key, want)
            done_steps += entry["actions"]
            entry["actions"] = done_steps
            if entry["status"] == "error":
                break                                     # the rest stay waiting, in order
        return

    link = links.get(key)
    day = _parse_date(r.get("date of lead", ""))
    deals: list[dict] = []
    if not link or _is_returning(link, r, hist, day):
        deals, why = _existing(c, r, by_contact, fields, pipe_id)
        if deals and any(_predates(d, day) for d in deals):         # a returning lead
            r = dict(r, _day=day, _dates=_form_dates({"email": r.get("email"), "phone": r.get("number", "")}))
            if duplicates.state(duplicates.sub_id(r["_row"], key)).get("done"):
                entry["status"] = "unchanged"
            elif c.write:
                duplicates.execute(c, r, entry, deals, fields, links, key, want)
            else:
                duplicates.preview(c, r, entry, deals, fields, config.PIPEDRIVE_DOMAIN, why)
            return
        if link:
            deals = []                                   # not a returning lead after all: carry on as before
    if link:                                             # synced before: update what changed
        # One record of "what was last written" is kept per lead (its email). A lead with two
        # rows (a repeat form) used to flip it back and forth: each row differed from what the
        # other had just written, so one of them always showed as "Changed" and never cleared.
        # Only the lead's newest row drives the update now; an older row has nothing to write.
        if newest and newest.get(key, r["_row"]) != r["_row"]:
            entry["status"] = "unchanged"
            entry["notes"].append("a newer row of this lead drives its updates")
            return
        last = link.get("last") or {}
        deal_upd = {k: v for k, v in (("title", title), ("user_id", owner))
                    if v != last.get({"user_id": "owner"}.get(k, k))}
        person_upd = {k: v for k, v in custom.items() if v != (last.get("custom") or {}).get(k)}
        if not deal_upd and not person_upd:
            entry["status"] = "unchanged"
            return
        if deal_upd:
            entry["actions"].append("update deal " + ", ".join(f"{k}→{v}" for k, v in deal_upd.items()))
            if c.write:
                c.update_deal(link["deal_id"], deal_upd)
        if person_upd:
            entry["actions"].append(f"update person ({len(person_upd)} field(s))")
            if c.write:
                c.update_person(link["person_id"], person_upd)
        entry["status"] = "update"
        entry["deal_id"] = link["deal_id"]
        link["last"] = want
        return

    deal = min(deals, key=lambda d: d.get("added") or 0) if deals else None
    if deal:                                             # already has a deal (Pabbly's): link it
        # The deal is left exactly as it is (no rename, no owner change); only
        # LATER changes to the row update it. The person's fields are filled in.
        entry["status"] = "link"
        entry["deal_id"] = deal["id"]
        entry["actions"].append(f"link to existing deal #{deal['id']} “{deal.get('title')}” (left as is)")
        if custom:
            entry["actions"].append(f"set {len(custom)} person field(s)")
        if c.write:
            pid = deal["person_id"]["value"]
            if custom:
                c.update_person(pid, custom)
            links[key] = {"deal_id": deal["id"], "person_id": pid, "last": want, "rows": [r["_row"]]}
        return

    person = c.find_person(r.get("email", ""), r.get("number", ""))
    if person:
        entry["actions"].append(f"use existing person #{person['id']} ({person.get('name')})")
        pid = person["id"]
        if custom:
            entry["actions"].append(f"set {len(custom)} person field(s)")
            if c.write:
                c.update_person(pid, custom)
    else:
        entry["actions"].append("create person")
        pid = None
        if c.write:
            payload = {"name": r["name"], "owner_id": owner, **custom}
            if r.get("email"):
                payload["email"] = [{"value": r["email"], "primary": True}]
            if r.get("number"):
                payload["phone"] = [{"value": r["number"], "primary": True}]
            pid = c.create_person(payload)["id"]
    entry["actions"].append(f"create deal “{title}” → {r.get('owner name') or owner}")
    entry["status"] = "create"
    if c.write:
        d = c.create_deal({"title": title, "person_id": pid, "user_id": owner,
                           "stage_id": stage_id, "status": "open", "probability": 1,
                           "visible_to": "1"})
        entry["deal_id"] = d["id"]
        links[key] = {"deal_id": d["id"], "person_id": pid, "last": want, "rows": [r["_row"]]}


# Auto-write (the daily Pipedrive run, when switched on): only rows that would
# CREATE a deal, i.e. a lead with no deal in the pipeline yet. Rows that would
# link to an existing deal or update one are left for Write on Pipe. A row
# older than this many days (or with no date) is never auto-created, so a lost
# link store can't flood Pipedrive with old leads; at most this many per run.
AUTO_MAX_AGE_DAYS = 14
AUTO_MAX_PER_RUN = 25


def auto_paused() -> bool:
    return db.meta_get("pd_auto_paused", "0") == "1"      # on unless someone switches it off


def write_new() -> dict:
    """Preview the sheet, then write only the new deals. Returns
    {"created": n, "held": [names too old / undated], "errors": [..]}."""
    if config.HOLD_GTM_PIPEDRIVE:
        return {"created": 0, "held": [], "errors": ["Pipedrive writes are on hold (HOLD_GTM_PIPEDRIVE=true)"]}
    plan = sync(live=False)["plan"]
    cutoff = time.time() - AUTO_MAX_AGE_DAYS * 86400
    taken: dict[str, float] = {}                      # email / phone -> when the app last took them in
    for l in db.lead_contacts():
        for k in _lead_keys(l):
            taken[k] = max(taken.get(k, 0), l.get("created_at") or 0)
    new, held = [], []
    for e in plan:
        if e["status"] != "create":
            continue
        day = time.mktime(time.strptime(e["day"], "%Y-%m-%d")) if e["day"] else 0
        # A form dated before the app started can only be here because it was just added to
        # the sheet again: what counts then is when it arrived, or it would never get a deal.
        if e["day"] and e["day"] < (config.PULL_FROM_DATE or "").strip():
            day = max([day] + [taken.get(k, 0) for k in _lead_keys({"email": e.get("email"), "phone": e.get("number", "")})])
        (new if day >= cutoff else held).append(e)
    out = {"created": 0, "held": [e["name"] for e in held], "errors": []}
    if not new:
        return out
    res = sync(live=True, only=[{"row": e["row"], "key": e["key"]} for e in new[:AUTO_MAX_PER_RUN]],
               note="written automatically (new deal)")
    out["created"] = res["counts"].get("create", 0)
    out["errors"] = [f"{e['name']}: {'; '.join(e['notes'][:1])}" for e in res["plan"] if e["status"] == "error"]
    # What Pipedrive accepted, so the caller can put the LinkedIn link back on the lead
    # sheet (main._write_linkedin_back, which removes this key before the result is stored).
    out["written"] = [e for e in res["plan"] if e.get("status") in ("create", "link", "update")]
    return out


def _log(entries: list[dict]) -> None:
    """Append what was written to the "Written to Pipedrive" history (newest first)."""
    if not entries:
        return
    now = time.time()
    new = [{"at": now, "status": e["status"], "row": e["row"], "name": e["name"], "email": e["email"],
            "title": e["title"], "owner": e["owner"], "deal_id": e.get("deal_id"),
            "actions": e["actions"], "notes": e["notes"]} for e in entries]
    db.meta_set("pd_log", json.dumps((new + written())[:1000]))


def written() -> list[dict]:
    try:
        return json.loads(db.meta_get("pd_log", "[]")) or []
    except ValueError:
        return []


def export_state() -> dict:
    """What this app remembers about Pipedrive (row -> deal links + write history)."""
    return {"links": _links(), "written": written()}


def import_state(data: dict) -> dict:
    """Merge another app's export into this one (e.g. local -> Render). Links this
    app already has win; history entries are de-duplicated by time + deal."""
    links = _links()
    added = 0
    for k, v in (data.get("links") or {}).items():
        if k not in links and isinstance(v, dict) and v.get("deal_id"):
            links[k] = v
            added += 1
    log = written()
    seen = {(e.get("at"), e.get("deal_id")) for e in log}
    new = [e for e in data.get("written") or [] if (e.get("at"), e.get("deal_id")) not in seen]
    db.meta_set("pd_links", json.dumps(links))
    db.meta_set("pd_log", json.dumps(sorted(log + new, key=lambda e: -(e.get("at") or 0))[:1000]))
    return {"links_added": added, "history_added": len(new)}
