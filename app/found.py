"""History of the LinkedIn profiles LeadSearch found itself: the lead's own
LinkedIn cell held something else (a name, a random word, a wrong link, nothing)
and the profile came from the search."""
from __future__ import annotations

from . import db
from .pipeline.linkedin import canonical_linkedin


def _profile(url: str) -> str:
    u = (canonical_linkedin((url or "").strip()) or "").rstrip("/").lower()
    return u if "linkedin.com/in/" in u else ""


def profiles() -> list[dict]:
    """Newest first. "at" is when LeadSearch took the lead in and looked it up."""
    out = []
    for l in db.list_leads():
        url = ((l.get("chosen") or {}).get("url") or "").strip()
        if not _profile(url) or l.get("status") == "rejected" or l.get("merged_into"):
            continue
        typed = (l.get("link_raw") or "").strip()
        if _profile(typed) == _profile(url):
            continue                                   # the lead gave this link themselves
        out.append({"at": l.get("created_at") or 0, "name": l.get("name") or "", "email": l.get("email") or "",
                    "typed": typed, "url": url, "confirmed": l.get("status") != "review",
                    "form_date": l.get("lead_date") or "", "channel": l.get("channel") or ""})
    return sorted(out, key=lambda x: -x["at"])
