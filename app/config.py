"""Central configuration, loaded from environment / .env."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from the project root (one level up from this file's package).
ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# Also load a single secrets file if one is mounted (e.g. a Render "Secret File"
# named `.env` at /etc/secrets/.env). This lets you keep ALL secrets — API keys
# AND the Google service-account JSON as a single-line value — in one file, which
# then takes precedence. Override the path with SECRET_ENV_PATH if needed.
_SECRET_ENV = os.getenv("SECRET_ENV_PATH", "/etc/secrets/.env")
if os.path.isfile(_SECRET_ENV):
    load_dotenv(_SECRET_ENV, override=True)

# Where the SQLite DB + data live. Override DATA_DIR to a mounted persistent disk
# (e.g. a Render Disk at /var/data) so leads + dedup state survive redeploys.
DATA_DIR = Path(os.getenv("DATA_DIR") or (ROOT / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "leadsearch.db"


def _get(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _get_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _get_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


# LLM (OpenRouter, OpenAI-compatible)
OPENROUTER_API_KEY = _get("OPENROUTER_API_KEY")
OPENROUTER_MODEL = _get("OPENROUTER_MODEL", "anthropic/claude-sonnet-5.5")
# Cheaper model for the simple jobs (link repair, extracting lead details,
# writing search queries). OPENROUTER_MODEL handles what has to be right:
# matching a candidate profile to the lead, and column matching on uploads.
OPENROUTER_MODEL_FAST = _get("OPENROUTER_MODEL_FAST", "openai/gpt-6-luna")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_APP_URL = _get("OPENROUTER_APP_URL", "http://localhost:8000")
OPENROUTER_APP_NAME = _get("OPENROUTER_APP_NAME", "LeadSearch")

# External data providers
TAVILY_API_KEY = _get("TAVILY_API_KEY")
FIRECRAWL_API_KEY = _get("FIRECRAWL_API_KEY")
APIFY_API_TOKEN = _get("APIFY_API_TOKEN")
APIFY_LINKEDIN_ACTOR = _get("APIFY_LINKEDIN_ACTOR")
# When true, ask the actor to also find an email ($10/1k vs $4/1k on harvestapi).
APIFY_LINKEDIN_EMAIL = _get("APIFY_LINKEDIN_EMAIL", "false").lower() in ("1", "true", "yes")

# LinkedIn DISCOVERY (find the profile when no URL was provided): a search actor
# that queries LinkedIn's index by name+company+title. Far more reliable than
# hoping a web search surfaces the login-walled profile page.
APIFY_LINKEDIN_SEARCH_ACTOR = _get(
    "APIFY_LINKEDIN_SEARCH_ACTOR", "harvestapi/linkedin-profile-search-by-name"
)
# "Short" (URLs + basic data, cheapest) | "Full" (opens each profile for full
# data) | "Full + email search". "Full" gives us data to match on in one call.
APIFY_LINKEDIN_SEARCH_MODE = _get("APIFY_LINKEDIN_SEARCH_MODE", "Full")
APIFY_LINKEDIN_SEARCH_MAXITEMS = _get_int("APIFY_LINKEDIN_SEARCH_MAXITEMS", 5)

# Pipeline tuning
ACCEPT_THRESHOLD = _get_float("ACCEPT_THRESHOLD", 0.75)
REVIEW_THRESHOLD = _get_float("REVIEW_THRESHOLD", 0.45)
# The review agent (queue_review.py) decides the leads left in review: rejects
# bad-link / spam leads, accepts those whose profile is theirs with at least
# this score, leaves the rest for a person. Rules: app/review_rules.md.
REVIEW_AGENT_QUEUE = (_get("REVIEW_AGENT_QUEUE") or "1").strip().lower() not in ("0", "false", "off", "no")
REVIEW_AGENT_ACCEPT_SCORE = _get_float("REVIEW_AGENT_ACCEPT_SCORE", 0.6)
# LinkedIn gets ranking priority: a confident LinkedIn match (score >= review
# threshold) is ordered above non-LinkedIn candidates, even on a near-tie. This
# is ordering-only; the displayed score is unchanged. Wrong-person LinkedIn hits
# (low score) are NOT boosted, so they can't win.
LINKEDIN_BOOST = _get_float("LINKEDIN_BOOST", 0.15)
# The bar for a LinkedIn the agent only GUESSED (not verified): it is used only if its score is at least
# this, or if the full name matched AND something else did too (company, school, location, role).
# Below that the lead gets no LinkedIn rather than someone else's.
LINKEDIN_MIN_SCORE = _get_float("LINKEDIN_MIN_SCORE", 0.45)


def _get_list(name: str, default: str) -> list[str]:
    return [x.strip() for x in _get(name, default).split(",") if x.strip()]


# AE lead distribution (Owner column). "Tina" = Agustina.
# REMOVED_AES: people who left. They never get a lead, whatever AE_ROUND_ROBIN /
# AE_LATAM / AE_PILOT / AE_DIRECTORY say (even if a server setting still lists
# them), and they're hidden from the dashboard. Their old leads keep their name
# (and AE_DIRECTORY entry) so the history and the sheets still read correctly.
# Rahul Bamal left on 9 Dec 2026.
REMOVED_AES = {"rahul"}
AE_ROUND_ROBIN = [n for n in _get_list("AE_ROUND_ROBIN", "Vansh,Agustina,Rocio,Juline") if n.lower() not in REMOVED_AES]
AE_LATAM = [n for n in _get_list("AE_LATAM", "Agustina,Rocio,Juline") if n.lower() not in REMOVED_AES]   # LATAM round-robin (Tina/Rocio/Juline)
AE_PILOT = "" if _get("AE_PILOT", "").lower() in REMOVED_AES else _get("AE_PILOT", "")   # pilots (profession): nobody now, so they use the normal rotation


def _get_directory(name: str, default: str) -> dict[str, tuple[str, str]]:
    """'Rahul:32114362:Rahul Bamal, …' -> {'rahul': ('32114362', 'Rahul Bamal')}."""
    out = {}
    for entry in _get(name, default).split(","):
        parts = [p.strip() for p in entry.split(":")]
        if len(parts) >= 2 and parts[0] and parts[1]:
            out[parts[0].lower()] = (parts[1], parts[2] if len(parts) > 2 and parts[2] else parts[0])
    return out


# Pipedrive user id + full name per AE, keyed by the name used in the rules above.
# Written to the sheet's "Owner (AE) Id" and "Owner Name" columns.
AE_DIRECTORY = _get_directory(
    "AE_DIRECTORY",
    "Agustina:32114373:Agustina Ortiz,Vansh:32114351:Vansh,"
    "Rahul:32114362:Rahul Bamal,Rocio:32884736:Rocio Hernandez,Juline:33126230:Juline",
)

# Mailbox of each AE (same keys as AE_DIRECTORY): who a returning lead's alert is addressed to.
# "Rocio" = R. Hernandez. A deal owned by anyone not listed here is flagged for manual review.
AE_EMAILS = {k.strip().lower(): v.strip() for k, _, v in
             (e.partition(":") for e in _get(
                 "AE_EMAILS", "Rocio:rhernandez@beyondborder.co.uk,Juline:juline@beyondborder.co.uk,"
                              "Vansh:vansh@beyondborder.co.uk,Agustina:agustina@beyondborder.co.uk").split(",")) if k and v}

# Weekly GTM report: this week's and last week's channel and AE SQL cells are
# recounted from the source sheet (see gtm.py) and overwritten.
# Blank GTM_SHEET_ID disables it. Rows are found by their label in column B.
GTM_SHEET_ID = _get("GTM_SHEET_ID", "1TFVwQyFcHojXOZQ4K0DYP_1z2KxyqHbIKmaK6Li68vo")  # GTM_Funnels (original)
GTM_TAB = _get("GTM_TAB", "MQL Tracker")
GTM_CHANNEL_ROWS = {"Meta": "Inbound - Meta", "WhatsApp": "Inbound - Website (Whatsapp)",
                    "Website": "Inbound - Website (SEO + AEO)"}
# Website-form leads go to the GTM row matching their "Where have you heard about
# us" answer (substring match, lower-cased; first hit wins). Anything else —
# blank, Search Engines, ChatGPT/AI, Others, unknown — stays on the Website row.
GTM_WEBSITE_HEARD_ROWS = [
    ("facebook", "Inbound - Meta"), ("instagram", "Inbound - Meta"),
    ("google ads", "Inbound - Google"), ("reddit", "Inbound - Reddit"),
    ("linkedin", "Inbound - Linkedin"),
]
GTM_SQL_ROW = "{ae} - SQL"          # e.g. "Rahul - SQL"; {ae} = the AE's first name


# Auto-ingest scheduler: periodically pull new leads from the source sheet, run
# the pipeline, and push results. OFF by default (it spends money + writes to the
# sheet). Dedup ensures the same lead is never processed twice.
SCHEDULER_ENABLED = _get("SCHEDULER_ENABLED", "false").lower() in ("1", "true", "yes")
SCHEDULER_INTERVAL_SECONDS = _get_int("SCHEDULER_INTERVAL_SECONDS", 600)  # 10 min
SCHEDULER_MAX_PER_CYCLE = _get_int("SCHEDULER_MAX_PER_CYCLE", 50)  # cap new leads/cycle
# Daily Pipedrive run (when switched on with ▶ Pipe): at these local times, push
# the accepted leads to the sheet, check their LinkedIn links, then create the
# Pipedrive deals of the new ones (see pipedrive.write_new).
AUTO_PIPE_TZ = _get("AUTO_PIPE_TZ", "Asia/Kolkata")
AUTO_PIPE_TIMES = [t.strip() for t in _get("AUTO_PIPE_TIMES", "05:00,20:00").split(",") if t.strip()]


MAX_RESULTS_PER_LEAD = _get_int("MAX_RESULTS_PER_LEAD", 10)
MAX_CANDIDATES_MATCHED = _get_int("MAX_CANDIDATES_MATCHED", 5)
# How many LinkedIn profiles to match (on top of MAX_CANDIDATES_MATCHED, so
# LinkedIn never crowds out general candidates). Extra slots absorb same-name
# noise; the LLM matcher scores the wrong ones low.
MAX_LINKEDIN_CANDIDATES = _get_int("MAX_LINKEDIN_CANDIDATES", 3)
MIN_CONTENT_CHARS = _get_int("MIN_CONTENT_CHARS", 600)


# Screening console (RAG fit-evaluator, hosted by the ForRAG service).
# POST a profile JSON -> get a fit verdict. Base URL + key kept here so we can flip
# to the secured/HTTPS endpoint in one place once auth is deployed.
SCREENING_URL = _get("SCREENING_URL", "http://150.230.237.181/api/screen")
SCREENING_API_KEY = _get("SCREENING_API_KEY")          # X-API-Key header (blank for now)
SCREENING_ENABLED = _get("SCREENING_ENABLED", "true").lower() in ("1", "true", "yes")
SCREENING_TIMEOUT = _get_int("SCREENING_TIMEOUT", 60)


def screening_ready() -> bool:
    return bool(SCREENING_ENABLED and SCREENING_URL)


# Google Sheets (service-account). Read from a source sheet, write to a dest sheet.
# GOOGLE_SERVICE_ACCOUNT_JSON: the service-account key, as raw JSON or a file path.
GOOGLE_SERVICE_ACCOUNT_JSON = _get("GOOGLE_SERVICE_ACCOUNT_JSON")
GOOGLE_SOURCE_SHEET_ID = _get("GOOGLE_SOURCE_SHEET_ID")   # sheet the leads come from
GOOGLE_SOURCE_TAB = _get("GOOGLE_SOURCE_TAB")             # tab name; blank = first tab
GOOGLE_DEST_SHEET_ID = _get("GOOGLE_DEST_SHEET_ID")       # sheet refined leads go to
GOOGLE_DEST_TAB = _get("GOOGLE_DEST_TAB")                 # tab name; blank = first tab


def sheets_ready() -> bool:
    return bool(GOOGLE_SERVICE_ACCOUNT_JSON)


# Pipedrive: the destination sheet's rows become persons + deals (was Pabbly).
# PIPEDRIVE_WRITE=false (the default) = dry run: only read calls, a preview of
# what would be created/updated. Nothing reaches the CRM until it is true.
PIPEDRIVE_API_TOKEN = _get("PIPEDRIVE_API_TOKEN")
PIPEDRIVE_DOMAIN = _get("PIPEDRIVE_DOMAIN")          # "<company>" of <company>.pipedrive.com (links only)
PIPEDRIVE_PIPELINE = _get("PIPEDRIVE_PIPELINE", "Consulting and agencies")
PIPEDRIVE_STAGE = _get("PIPEDRIVE_STAGE", "New Lead")
PIPEDRIVE_WRITE = _get("PIPEDRIVE_WRITE", "false").lower() in ("1", "true", "yes")
# Hold: while true, NOTHING is written to Pipedrive or the GTM report sheet — by
# any button, schedule or sync. Reads still work. Off by default since 8 Dec 2026
# (every lead gets a deal); set to true to stop all writes again.
HOLD_GTM_PIPEDRIVE = _get("HOLD_GTM_PIPEDRIVE", "false").lower() not in ("0", "false", "no", "off")
# Hold for the lead (source) sheet: while true, the app never writes to it — no
# "In Progress" marks, no cleaned values written back. Reads still work.
HOLD_SOURCE_WRITES = _get("HOLD_SOURCE_WRITES", "false").lower() not in ("0", "false", "no", "off")
# Qualification: false (the default since 8 Dec 2026) = the agent doesn't judge
# leads. It only finds each lead's LinkedIn (the verified one, else the closest),
# rejects nothing but gibberish / test entries, and every other lead is accepted,
# gets an AE and a deal. true = the old flow (screening, NO-GO rejects, review).
QUALIFY_LEADS = _get("QUALIFY_LEADS", "false").lower() in ("1", "true", "yes")
# Pulls skip source rows dated before this day (YYYY-MM-DD): they are marked as
# seen and never processed. Undated rows are still processed. Blank = no limit.
PULL_FROM_DATE = _get("PULL_FROM_DATE", "2026-11-17")
# Distribution starts AFTER these leads (set it as a server setting, not in the code): per channel, the email of the
# last lead already handled by hand. In a sheet pull, every row up to and including
# that email in the tab is marked seen and never processed; only rows below it are.
# Format "Website:a@x.com,Meta:b@y.com,WhatsApp:c@z.com". A blank or unmatched email does nothing.
DISTRIBUTE_AFTER = {k.strip(): v.strip().lower() for k, _, v in
                    (e.partition(":") for e in _get("DISTRIBUTE_AFTER", "").split(",")) if k.strip() and v.strip()}
# Deals are only offered for leads the app received AFTER the leads handled by hand
# (their deals were made by hand): the Pipedrive page and every write leave out
# sheet rows whose lead has an id up to this number. 0 = no limit.
PIPEDRIVE_AFTER_LEAD_ID = _get_int("PIPEDRIVE_AFTER_LEAD_ID", 1920)
# A lead is linked to an existing deal (no new deal) only if that deal was created or
# touched in the last this-many days. Older deals no longer stop a new deal. 0 = no limit.
PIPEDRIVE_LINK_MAX_DAYS = _get_int("PIPEDRIVE_LINK_MAX_DAYS", 60)
# The weekly GTM report sheet. false (default) = the agent NEVER writes to it on its
# own: no per-cycle recount overwriting this and last week. The GTM page's
# "Recount" button still works when someone presses it. true = recount every cycle.
GTM_AUTO_WRITE = _get("GTM_AUTO_WRITE", "false").lower() in ("1", "true", "yes")
# Human control of Pipedrive: false (default) = deals are NEVER created automatically
# (no per-cycle write, no 05:00 / 20:00 run). Someone reviews the Pipedrive page and
# ticks the leads to write ("Write on Pipe"). Only set true to hand it back to the agent.
PIPEDRIVE_AUTO_WRITE = _get("PIPEDRIVE_AUTO_WRITE", "false").lower() in ("1", "true", "yes")


# Service health (health.py): how often to check credits and keys, and where
# alerts go (notify.py): the Google Chat space's incoming-webhook URL.
HEALTH_CHECK_MINUTES = _get_int("HEALTH_CHECK_MINUTES", 15)
RENDER_MEMORY_MB = _get_int("RENDER_MEMORY_MB", 512)            # the instance's RAM (Starter = 512)
RENDER_MEMORY_ALERT_PCT = _get_float("RENDER_MEMORY_ALERT_PCT", 90)   # amber from here
RENDER_MEMORY_RED_PCT = _get_float("RENDER_MEMORY_RED_PCT", 95)       # red from here
RENDER_API_KEY = _get("RENDER_API_KEY")                          # optional: latest deploy status
GCHAT_WEBHOOK_URL = _get("GCHAT_WEBHOOK_URL")
# Mute: while true, nothing is posted to Google Chat (checks still run and are
# logged on the Services page; a problem still there is posted once unmuted).
MUTE_ALERTS = _get("MUTE_ALERTS", "true").lower() not in ("0", "false", "no", "off")


def provider_status() -> dict:
    """Which integrations are configured — surfaced in the UI health panel."""
    return {
        "openrouter": bool(OPENROUTER_API_KEY),
        "model": OPENROUTER_MODEL,
        "model_fast": OPENROUTER_MODEL_FAST,
        "tavily": bool(TAVILY_API_KEY),
        "firecrawl": bool(FIRECRAWL_API_KEY),
        "apify": bool(APIFY_API_TOKEN and APIFY_LINKEDIN_ACTOR),
        "screening": screening_ready(),
        "sheets": sheets_ready(),
        "source_sheet": bool(GOOGLE_SOURCE_SHEET_ID),
        "dest_sheet": bool(GOOGLE_DEST_SHEET_ID),
        "pipedrive": bool(PIPEDRIVE_API_TOKEN),
        "pipedrive_write": PIPEDRIVE_WRITE,
        "hold_gtm_pipedrive": HOLD_GTM_PIPEDRIVE,
        "hold_source_writes": HOLD_SOURCE_WRITES,
        "pull_from_date": PULL_FROM_DATE,
        "pipedrive_auto_write": PIPEDRIVE_AUTO_WRITE,
        "thresholds": {"accept": ACCEPT_THRESHOLD, "review": REVIEW_THRESHOLD},
    }
