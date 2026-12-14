"""Where alerts go: two Google Chat spaces, each with its own incoming webhook
(space name → Apps & integrations → Webhooks), set on Render:
  SYSTEM_ALERTS_WEBHOOK_URL  service alerts and tests
  GCHAT_WEBHOOK_URL          returning-lead alerts, read by the AEs
Neither ever falls back to the other.
"""
from __future__ import annotations

import httpx

from . import config


def channels() -> dict:
    return {"google_chat": bool(config.SYSTEM_ALERTS_WEBHOOK_URL) and not config.MUTE_ALERTS}


def send(text: str, force: bool = False, lead: bool = False) -> dict:
    """Post to the Chat space. Returns {"google_chat": "sent" | error}.
    force=True: a message a person sent by hand (test / all-clear) goes out
    even while automatic alerts are muted."""
    if config.MUTE_ALERTS and not force:
        return {"google_chat": "muted (MUTE_ALERTS=true)"}
    name = "GCHAT_WEBHOOK_URL" if lead else "SYSTEM_ALERTS_WEBHOOK_URL"
    url = getattr(config, name)
    if not url:
        return {"none": f"Google Chat isn't set up ({name})"}
    try:
        with httpx.Client(timeout=20) as c:
            r = c.post(url, json={"text": text})
        return {"google_chat": "sent" if r.status_code == 200 else f"HTTP {r.status_code}: {r.text[:150]}"}
    except httpx.HTTPError as e:
        return {"google_chat": f"failed: {str(e)[:150]}"}
