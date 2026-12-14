"""New form entries from people the app has seen before.

A sheet row used to be skipped whenever its email was on the "already seen"
list, which includes the whole old backlog: a person who enquired months ago and
filled a form again never came in. Rows below the handover row of their tab (the
last one handled by hand, 8-9 Dec 2026) are now skipped only if the app already
holds that entry.
"""
from __future__ import annotations

from . import config, db
from .gtm import _digits, _parse_date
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


def already_in(leads: list[dict], email: str, phone: str, channel: str, date: str) -> bool:
    """Whether this entry is already one of `leads`: the same person on the same
    channel, or on the same day in a lead that other entries were merged into."""
    email, digits, day = (email or "").strip().lower(), _digits(phone)[-9:], _parse_date(date or "")
    for l in leads:
        same = (l.get("email") or "").strip().lower() == email if email else \
            len(digits) >= 7 and _digits(l.get("phone"))[-9:] == digits
        if same and ((l.get("channel") or "") == channel or
                     (l.get("merged_from") and day and _parse_date(l.get("lead_date") or "") == day)):
            return True
    return False
