"""New form entries from people the app has seen before.

A sheet row used to be skipped whenever its email was on the "already seen"
list, which includes the whole old backlog: a person who enquired months ago and
filled a form again never came in. Rows below the handover row of their tab (the
last one handled by hand, 8-9 Dec 2026) are now skipped only if the app already
holds that entry: every further form is a new one, the same day and platform
included, so the AE hears about each.
"""
from __future__ import annotations

from . import config, db
from .gtm import _digits, _parse_date, _swapped
from .source_status import _row_id

# Last row handled by hand on each lead tab, by email and date (hashed).
_HANDOVER = {"Website Leads": "f886fdc64e4c1e46", "WA Chatbot lead form": "7a312fbb59e94a7f", "Meta Leads": "3ce3e93e859a3002"}


def start_index(rows: list[list[str]], email_of) -> int | None:
    """Index of the start row in `rows`; None if this tab doesn't have it."""
    marks = set(_HANDOVER.values())
    for i, row in enumerate(rows):
        email = email_of(row)
        if email and any(_row_id(email, c or "") in marks for c in row):
            return i
    return None


def current_leads() -> list[dict]:
    """Leads received since the handover (older ones were handled by hand)."""
    return [l for l in db.list_leads() if (l.get("id") or 0) > config.PIPEDRIVE_AFTER_LEAD_ID]


# An old form added to the sheet again: a few are real; many at once is a re-sorted sheet.
_REVIVE_MAX = 10


def revived(rows: list, channel: str) -> list:
    """Old-dated rows added below the handover row that are to be taken in: all of
    them, so a lead who never got a deal gets one, unless there are too many to be
    anything but the sheet having been moved around."""
    if len(rows) > _REVIVE_MAX:
        print(f"[pull] {channel}: {len(rows)} old-dated rows below the handover row, none taken in "
              "(re-sorted sheet?)")
        return []
    return rows


def sub_key(chan_key: str, date: str) -> str:
    """One form of one person on one platform, so it is taken in only once."""
    return f"sub|{chan_key}|{(date or '').strip()}"


_RANK = {"Meta": 0, "Website": 1, "WhatsApp": 2}     # as dedupe: a merged lead takes the higher one


def held(leads: list[dict], email: str, phone: str, channel: str, date: str) -> int:
    """How many forms of this person, this day and platform, are already among
    `leads`. Without a readable date, any on that platform count."""
    email, digits, day = (email or "").strip().lower(), _digits(phone)[-9:], _parse_date(date or "")
    days = {day, _swapped(day)} - {None} if day else set()
    here, merged_over = 0, False
    for l in leads:
        same = (l.get("email") or "").strip().lower() == email if email else \
            len(digits) >= 7 and _digits(l.get("phone"))[-9:] == digits
        if not same or (days and _parse_date(l.get("lead_date") or "") not in days):
            continue
        if (l.get("channel") or "") == channel:
            here += 1
        elif l.get("merged_from") and _RANK.get(channel, 9) > _RANK.get(l.get("channel") or "", 9):
            merged_over = True          # merging may have replaced this platform on the lead
    return here or int(merged_over)
