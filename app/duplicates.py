"""Returning leads: a form submitted by someone who already has a deal in Pipedrive.

Nothing here runs until a person presses "Write on Pipe". Before that the page only
shows what WOULD happen (read-only look at Pipedrive). On Write on Pipe, per submission
and in this order (each step is remembered, so a retry only does what is left and an
alert is never sent twice for the same submission):

  1. re-check the match against Pipedrive, read the original deal and its owner
  2. alert the deal's AE (Google Chat space, @ the AE's name + mailbox)  - stop if it fails
     (the owner has left the team -> the deal is reassigned to the next AE in the
     rotation and the alert says whose it was)
     (forms at most 3 days apart are one enquiry: no alert and no reassigning, only steps
     4-7. Otherwise the alert says how many days after the previous one the lead wrote)
  3. Lost -> reopen it (Open stays as is; Won stays Won and is flagged)
  4. merge a duplicate deal made meanwhile INTO the original (the original keeps its id/owner)
  5. fill the person's EMPTY fields with the new answers (conflicts only go in the note)
  6. add the "Returning Lead" note to the original deal
  7. check the owner is unchanged (put it back if not) and report
With several deals, the one owned by a current AE is the original and the other open
ones are merged into it. A current AE's deal is never given to another AE.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import time

from . import config, db, notify
from .pipeline import distribution


# ---------- the AE of a deal ----------
def ae_for(owner_id) -> dict | None:
    """Pipedrive deal owner id -> {"name": first name, "email"}; None if not one of the AEs we mail."""
    for key, (uid, _full) in config.AE_DIRECTORY.items():
        if str(uid) == str(owner_id):
            email = config.AE_EMAILS.get(key)
            return {"key": key, "name": key.title(), "full": _full, "email": email,
                    "chat_id": config.AE_CHAT_IDS.get(key, "")} if email else None
    return None


_BUFFER_DAYS = 3        # forms this close together are one enquiry: no new alert


# ---------- how long since their last enquiry ----------
def gap(r: dict, deals: list[dict]) -> tuple[int | None, str]:
    """(days between this enquiry and the one before it, the day this enquiry started).
    Forms at most 3 days apart count as one enquiry. 0 = still the first one (no alert);
    None = the dates aren't known (alert, without saying how long)."""
    now = r.get("_day")
    before = set(r.get("_dates") or []) | {dt.datetime.fromtimestamp(d["added"], dt.timezone.utc).date()
                                           for d in deals if d.get("added")}
    before = {d for d in before if now and d < now}
    if not before:
        return None, ""
    days = sorted(before | {now})
    i = len(days) - 1
    while i and (days[i] - days[i - 1]).days <= _BUFFER_DAYS:
        i -= 1
    return ((days[i] - days[i - 1]).days if i else 0), days[i].isoformat()


def _quiet_reason(days: int | None, start: str, deal_id, sid: str) -> str:
    if days == 0:
        return f"filled the form again within {_BUFFER_DAYS} days: no alert"
    if start and any(k != sid and v.get("notified") and v.get("deal_id") == deal_id and v.get("enquiry") == start
                     for k, v in _all().items()):
        return f"the AE was already alerted for a form in the last {_BUFFER_DAYS} days: no alert"
    return ""


# ---------- an owner who has left ----------
def departed(owner_id) -> str:
    """Full name of the owner if they have left the team, else ""."""
    for key, (uid, full) in config.AE_DIRECTORY.items():
        if str(uid) == str(owner_id) and key in config.REMOVED_AES:
            return full
    return ""


_NOT_AE = "the deal's owner is not one of the AEs: it goes to an AE, no chat alert"


def stranger(owner_id, owner_name="") -> str:
    """Who owns the deal if that is neither one of the AEs nor someone who left (e.g. a
    manager or an ex-colleague): the deal is simply given to an AE, nobody is alerted."""
    if ae_for(owner_id) or departed(owner_id):
        return ""
    return owner_name or str(owner_id or "nobody")


def _new_owner(r: dict, st: dict, record: bool) -> dict | None:
    """The AE who takes over a departed AE's deal. Chosen once per submission."""
    name = st.get("new_ae") or distribution.rotate(
        {"phone": r.get("number", ""), "message": r.get("message", "")}, record=record)
    uid = (config.AE_DIRECTORY.get((name or "").lower()) or ("",))[0]
    ae = ae_for(uid) if uid else None
    return dict(ae, id=int(uid)) if ae else None


# ---------- which deal is "the original" ----------
def _ts(d: dict) -> float:
    return d.get("added") or d.get("ts") or 0


def pick_original(deals: list[dict], keep=None) -> tuple[dict | None, list[dict], str]:
    """(original, duplicate deals to merge into it, reason for manual review or "").
    The original is the oldest deal owned by a current AE; failing that the oldest of an AE
    who left; failing that the oldest. Other open deals are merged into it (Won / Lost ones
    are left as they are). Two different current AEs -> manual review.
    keep = the deal id already being handled, so a retry stays on it."""
    deals = sorted({d["id"]: d for d in deals}.values(), key=_ts)
    if not deals:
        return None, [], ""
    mine = [d for d in deals if ae_for(d.get("owner_id"))]
    pool = mine or [d for d in deals if departed(d.get("owner_id"))] or deals
    orig = next((d for d in deals if d["id"] == keep), pool[0])
    if len({str(d.get("owner_id")) for d in mine}) > 1:
        who = ", ".join(f"#{d['id']} {d.get('owner_name') or d.get('owner_id')}" for d in mine)
        return orig, [], f"Two AEs each have a deal for this person ({who}): check by hand."
    return orig, [d for d in deals if d["id"] != orig["id"] and d.get("status") == "open"], ""


# ---------- what is new in the submission ----------
def _norm(s) -> str:
    return " ".join(str(s or "").lower().split())


def _digits(s) -> str:
    return "".join(ch for ch in str(s or "") if ch.isdigit())


def _slug(url: str) -> str:
    u = (url or "").lower().split("?")[0].rstrip("/")
    return u.split("/in/")[-1] if "/in/" in u else u


def new_info(person: dict, r: dict, fields: dict) -> dict:
    """Compare the submitted row with the person already in Pipedrive.
    {"fill": {label: (payload key, payload value)} for fields that are empty there,
     "new": {label: value} what to list in the note (new or different),
     "conflict": [labels where Pipedrive already holds something else]}"""
    out = {"fill": {}, "new": {}, "conflict": []}
    emails = [e.get("value", "") for e in (person.get("email") or person.get("emails") or []) if e.get("value")]
    phones = [p.get("value", "") for p in (person.get("phone") or person.get("phones") or []) if p.get("value")]
    em, ph = r.get("email", "").strip(), r.get("number", "").strip()
    if em and _norm(em) not in {_norm(e) for e in emails}:
        out["new"]["New email address"] = em
        if emails:
            out["conflict"].append("email")
        else:
            out["fill"]["New email address"] = ("email", [{"value": em, "primary": True}])
    if len(_digits(ph)) >= 7 and not any(_digits(ph)[-9:] == _digits(p)[-9:] for p in phones):
        out["new"]["New phone number"] = ph
        if phones:
            out["conflict"].append("phone")
        else:
            out["fill"]["New phone number"] = ("phone", [{"value": ph, "primary": True}])
    for col, label in (("linkedin profile url", "LinkedIn profile"), ("visa intrested in", "New visa interest"),
                       ("message", "Lead message")):
        v = (r.get(col) or "").strip()
        spec = fields.get(col)
        if not v or not spec:
            continue
        cur = person.get(spec["key"])
        if isinstance(cur, dict):
            cur = cur.get("label") or cur.get("value")
        empty = cur in (None, "", [])
        val = v
        if spec["type"] in ("enum", "set"):
            val = spec["options"].get(_norm(v))
            same = (not empty) and val is not None and str(val) in [x.strip() for x in str(cur).split(",")]
        elif col == "linkedin profile url":
            same = (not empty) and _slug(cur) == _slug(v)
        else:
            same = (not empty) and (_norm(cur) == _norm(v) or _norm(v) in _norm(cur))
        if same:
            continue
        out["new"][label] = v
        if empty:
            if val is not None:
                out["fill"][label] = (spec["key"], val)
        else:
            out["conflict"].append(label)
    blob = _norm(json.dumps(person, default=str))
    for col, label in (("company", "Company (from LinkedIn)"), ("designation", "Job title (from LinkedIn)")):
        v = (r.get(col) or "").strip()          # the form doesn't ask these: the app looked them up
        if v and _norm(v) not in blob:
            out["new"][label] = v
    return out


# ---------- remembered progress, per form submission ----------
def sub_id(row: int, key: str) -> str:
    return f"{row}|{key}"


def _all() -> dict:
    try:
        return json.loads(db.meta_get("pd_dup", "{}")) or {}
    except ValueError:
        return {}


def state(sid: str) -> dict:
    return _all().get(sid, {})


def _save(sid: str, st: dict) -> None:
    allst = _all()
    allst[sid] = st
    if len(allst) > 500:                        # keep the newest 500
        for k in sorted(allst, key=lambda k: allst[k].get("at") or 0)[:len(allst) - 500]:
            allst.pop(k, None)
    db.meta_set("pd_dup", json.dumps(allst))


def notify_status(sid: str) -> str:
    st = state(sid)
    if st.get("notified"):
        return "Sent"
    return "Failed" if st.get("notify_error") else "Pending"


# ---------- preview (read-only) ----------
def preview(c, r: dict, entry: dict, deals: list[dict], fields: dict, domain: str, reason: str) -> None:
    """Fill the plan entry of a returning lead. Only GET calls."""
    sid = sub_id(r.get("_sub") or r["_row"], entry["key"])
    st = state(sid)
    orig, extras, review = pick_original(deals, st.get("deal_id"))
    entry["status"] = "duplicate"
    entry["deal_id"] = orig["id"]
    entry["title"] = orig.get("title") or entry.get("title", "")
    entry["owner"] = orig.get("owner_name") or entry.get("owner", "")
    days, start = gap(r, deals)
    quiet = "" if st.get("notified") else _quiet_reason(days, start, orig["id"], sid)
    other = stranger(orig.get("owner_id"), orig.get("owner_name"))
    silent = bool(other or st.get("silent"))
    if silent:
        quiet = quiet or _NOT_AE
    left = st.get("left") or ("" if quiet and not silent else departed(orig.get("owner_id"))) or other
    ae = _new_owner(r, st, record=False) if left else ae_for(orig.get("owner_id"))
    if left and ae:
        entry["owner"] = ae["name"]
    pdata = {}
    try:
        pdata = c.get(f"/persons/{orig['person_id']['value']}").get("data") or {}
    except Exception:  # noqa: BLE001 — the preview still shows the match
        pass
    info = new_info(pdata, r, fields) if pdata else {"fill": {}, "new": {}, "conflict": []}
    block = review or ("" if ae or quiet else
                       f"The deal owner ({orig.get('owner_name') or orig.get('owner_id')}) is not one of the AEs with a mailbox: check by hand.")
    status = orig.get("status") or ""
    will_reopen = status == "lost"
    entry["dup"] = {
        "sub_id": sid, "reason": reason, "blocked": bool(block), "review": block,
        "deal": {"id": orig["id"], "title": orig.get("title"), "status": status, "owner": orig.get("owner_name"),
                 "url": f"https://{domain}.pipedrive.com/deal/{orig['id']}" if domain else ""},
        "merge": [{"id": d["id"], "title": d.get("title")} for d in extras],
        "notify": {"to": (f"{ae['name']} <{ae['email']}> (alert in the Returning Leads chat space)" if ae and not quiet else ""),
                   "status": "Not needed" if quiet else notify_status(sid)},
        "quiet": quiet, "days_since": days or None,
        "reassign": {"from": left, "to": ae["full"], "silent": silent} if left and ae else None,
        "reopen": will_reopen, "won": status == "won",
        "new_info": info["new"], "conflicts": info["conflict"],
        "done": bool(st.get("done")),
    }
    entry["actions"] = [
        f"DUPLICATE of deal #{orig['id']} ({status or '?'}), owner {orig.get('owner_name') or '?'} — no new deal",
        ("will reopen the deal" if will_reopen else
         "deal is Won: stays Won, flagged for the AE" if status == "won" else "deal stays in its current stage"),
    ] + ([quiet] if quiet else []) + ([(f"{left} is not an AE" if silent else f"{left} has left") + f": will reassign the deal to {ae['name']}"] if left and ae else []) \
      + [f"will merge duplicate deal #{d['id']} into it" for d in extras]
    if block:
        entry["notes"].append(block)


# ---------- the Write on Pipe run ----------
class DupError(RuntimeError):
    pass


def _message(ae: dict, name: str, url: str, left: str = "", days: int | None = None) -> str:
    after = f" {days} days after their previous one" if days else ""
    tag = f"<users/{ae['chat_id']}>" if ae.get("chat_id") else f"@{ae['name']} ({ae['email']})"
    if left:
        return (f"*Returning Lead, reassigned to you – {name}*\n"
                f"{tag}\n\n"
                f"Hi {ae['name']},\n"
                f"{name} has submitted another form with Beyond Border{after} and expressed renewed interest.\n"
                f"This was {left}'s deal. {left} is no longer on the team, so the deal is now yours.\n"
                "Please reach out to the lead at your earliest convenience. Any newly submitted information will be added "
                "to the existing Pipedrive deal.\n"
                f"Pipedrive Deal: {url}\n\n"
                "Thanks")
    return (f"*Returning Lead – {name}*\n"
            f"{tag}\n\n"
            f"Hi {ae['name']},\n"
            f"One of your existing leads, {name}, has submitted another form with Beyond Border{after} and expressed renewed interest.\n"
            "Please reach out to the lead at your earliest convenience. Any newly submitted information will be added "
            "to the existing Pipedrive deal.\n"
            f"Pipedrive Deal: {url}\n\n"
            "Thanks")


def _note_html(r: dict, when: str, info: dict, alerted: str, prev: str, cur: str, merged: str, owner: str) -> str:
    li = lambda s: f"<li>{html.escape(s)}</li>"                       # noqa: E731
    # Where the repeat form came from: its own channel, else the sheet row's Source.
    platform = (r.get("_platform") or r.get("source") or "").strip()
    platform = "Meta Ads" if platform == "Meta" else "" if platform == "Not provided" else platform
    if info["new"]:
        new = "<p>Newly submitted information:</p><ul>" + "".join(li(f"{k}: {v}") for k, v in info["new"].items()) + "</ul>"
        if info["conflict"]:
            new += ("<p>Existing details were kept; the new values above were not written over them ("
                    + html.escape(", ".join(info["conflict"])) + ").</p>")
    else:
        new = "<p>The lead submitted another form. No additional or changed contact information was provided.</p>"
    return ("<p><b>Returning Lead – Duplicate Form Submission</b></p>"
            f"<p>This lead has submitted another form with Beyond Border on {html.escape(when)}.</p>"
            + (f"<p><b>Submitted via:</b> {html.escape(platform)}</p>" if platform else "") + new
            + "<p>Actions taken:</p><ul>"
            + li(alerted) + li(f"Previous deal status: {prev}")
            + li(f"Current deal status: {cur}") + li(f"Duplicate deal merged: {merged}")
            + li(owner) + "</ul>")


def _owner(deal: dict):
    u = deal.get("user_id")
    return u.get("id") if isinstance(u, dict) else u


def execute(c, r: dict, entry: dict, deals: list[dict], fields: dict, links: dict, key: str, want: dict) -> None:
    """Run the returning-lead steps for one submission (c.write must be on). Sets entry["status"]
    to "duplicate" (done) or "error" and lists only what was CONFIRMED in entry["actions"]."""
    sid = sub_id(r.get("_sub") or r["_row"], key)
    st = state(sid)
    entry["actions"] = []
    if st.get("done"):
        entry["status"] = "unchanged"
        return

    def step(msg):                                    # a step that is confirmed done
        entry["actions"].append(msg)

    try:
        # 1. re-check against the live data, read the original deal and its owner
        orig, extras, review = pick_original(deals, st.get("deal_id"))
        if not orig:
            raise DupError("The existing deal can no longer be found in Pipedrive.")
        if review:
            raise DupError(review)
        deal = c.get(f"/deals/{orig['id']}")["data"]
        if deal.get("deleted") or deal.get("status") == "deleted":
            raise DupError(f"Deal #{orig['id']} was deleted in Pipedrive.")
        owner_id = _owner(deal)
        days, start = gap(r, deals)
        quiet = "" if st.get("notified") else _quiet_reason(days, start, orig["id"], sid)
        other = stranger(owner_id, orig.get("owner_name"))
        silent = bool(other or st.get("silent"))
        if silent:
            quiet = quiet or _NOT_AE
        left = st.get("left") or ("" if quiet and not silent else departed(owner_id)) or other
        ae = _new_owner(r, st, record=True) if left else ae_for(owner_id)
        if left and ae:
            st["left"], st["new_ae"], owner_id = left, ae["name"], ae["id"]
            if silent:
                st["silent"] = True
            _save(sid, st)                              # the turn is used: keep the choice
        if not ae and (not quiet or silent):
            raise DupError(f"The deal owner (id {owner_id}) is not one of the AEs with a mailbox: check by hand.")
        if not left and st.get("owner_id") and str(st["owner_id"]) != str(owner_id):
            raise DupError("The deal owner changed since this submission was first handled: check by hand.")
        st.setdefault("owner_id", owner_id)
        st.setdefault("prev_status", deal.get("status"))
        st.setdefault("at", time.time())
        st["deal_id"] = orig["id"]
        st["enquiry"] = start
        name = r.get("name", "").strip() or entry.get("name", "")
        url = f"https://{config.PIPEDRIVE_DOMAIN}.pipedrive.com/deal/{orig['id']}"
        step(f"revalidated: deal #{orig['id']} ({deal.get('status')}), "
             + (f"owner {left} ({'not an AE' if silent else 'left'}), going to {ae['name']}" if left else f"owner {ae['name']}" if ae else f"owner id {owner_id}"))

        # 2. alert the AE: no further step unless it was confirmed sent
        if quiet:
            step(quiet)
        elif not st.get("notified"):
            res = notify.send(_message(ae, name, url, left, days), force=True, lead=True)
            ok = res.get("google_chat") == "sent"
            if not ok:
                st["notify_error"] = str(next(iter(res.values())))[:200]
                _save(sid, st)
                raise DupError("The AE alert could not be sent, so nothing else was done (retry Write on Pipe): "
                               + st["notify_error"])
            st["notified"] = time.time()
            st.pop("notify_error", None)
            _save(sid, st)
        if not quiet:
            step(f"AE alerted: {ae['name']} ({ae['email']})")

        if left and str(_owner(c.get(f"/deals/{orig['id']}")["data"])) != str(owner_id):
            c.update_deal(orig["id"], {"user_id": owner_id})
            if str(_owner(c.get(f"/deals/{orig['id']}")["data"])) != str(owner_id):
                raise DupError(f"Deal #{orig['id']} could not be reassigned to {ae['name']}.")
        if left:
            step(f"reassigned the deal from {left} to {ae['name']}")

        # 3. status
        if deal.get("status") == "lost" and not st.get("reopened"):
            c.update_deal(orig["id"], {"status": "open"})
            if c.get(f"/deals/{orig['id']}")["data"].get("status") != "open":
                raise DupError(f"Deal #{orig['id']} did not reopen.")
            st["reopened"] = True
            _save(sid, st)
        if st.get("reopened"):
            step("reopened the Lost deal")
        elif deal.get("status") == "won":
            step("deal is Won: left as Won, flagged for the AE")
        else:
            step("deal left in its current stage")

        # 4. merge a duplicate deal into the original
        merged = list(st.get("merged") or [])
        for d in extras:
            if d["id"] in merged:
                continue
            c.write_call("PUT", f"/deals/{d['id']}/merge", {"merge_with_id": orig["id"]})
            if c.get(f"/deals/{orig['id']}")["data"].get("status") == "deleted":
                raise DupError(f"After the merge the original deal #{orig['id']} is gone: check Pipedrive now.")
            merged.append(d["id"])
            st["merged"] = merged
            _save(sid, st)
        if merged:
            step("merged duplicate deal(s) " + ", ".join(f"#{i}" for i in merged) + f" into #{orig['id']}")

        # 5. fill what is empty
        pid = (deal.get("person_id") or {}).get("value") if isinstance(deal.get("person_id"), dict) else deal.get("person_id")
        person = c.get(f"/persons/{pid}").get("data") or {}
        info = new_info(person, r, fields)
        if not st.get("filled"):
            payload = {k: v for k, v in info["fill"].values()}
            if payload:
                c.update_person(pid, payload)
            st["filled"] = True
            st["info"] = info["new"]
            st["conflict"] = info["conflict"]
            _save(sid, st)
        step(f"filled {len(info['fill'])} empty field(s) on the contact" if info["fill"] else "no empty fields to fill")
        info = {"new": st.get("info", info["new"]), "conflict": st.get("conflict", info["conflict"])}

        # 6. the note
        if not st.get("noted"):
            cur = c.get(f"/deals/{orig['id']}")["data"].get("status")
            when = dt.datetime.now(dt.timezone.utc).strftime("%d %b %Y %H:%M UTC")
            c.write_call("POST", "/notes", {"content": _note_html(
                r, when, info,
                f"AE not alerted: {quiet}" if quiet else f"AE notified: {ae['full']} ({ae['email']})",
                st.get("prev_status") or "?", cur or "?",
                "Yes" if merged else "Not required",
                f"Deal reassigned from {left} ({'not one of the AEs' if silent else 'left the team'}) to {ae['full']}" if left
                else f"Deal owner retained: {ae['full'] if ae else 'unchanged'}"), "deal_id": orig["id"], "person_id": pid})
            st["noted"] = True
            _save(sid, st)
        step("added the Returning Lead note to the deal")

        # 7. the owner must be unchanged
        now = _owner(c.get(f"/deals/{orig['id']}")["data"])
        if str(now) != str(owner_id):
            c.update_deal(orig["id"], {"user_id": owner_id})
            now = _owner(c.get(f"/deals/{orig['id']}")["data"])
            if str(now) != str(owner_id):
                raise DupError("The deal owner changed and could not be put back: fix it in Pipedrive.")
        step("deal owner verified" + ("" if left else " unchanged"))

        st["done"] = time.time()
        _save(sid, st)
        entry["status"] = "duplicate"
        entry["deal_id"] = orig["id"]
        entry["title"] = deal.get("title") or entry.get("title", "")
        entry["owner"] = ae["name"] if ae else entry.get("owner", "")
        link = links.get(key) or {"deal_id": orig["id"], "person_id": pid, "last": want}
        link["rows"] = sorted(set(link.get("rows") or []) | {r["_row"]})
        links[key] = link
    except DupError as e:
        _save(sid, st)
        entry["status"] = "error"
        entry["notes"].append(str(e))
    except Exception as e:  # noqa: BLE001 — a Pipedrive step failed: say so, keep progress, retry later
        _save(sid, st)
        entry["status"] = "error"
        entry["notes"].append(("The alert was sent; " if st.get("notified") else "") +
                               f"a step failed ({str(e)[:160]}). Retry Write on Pipe: only what is left is redone.")
