"""Decision logic (step 8), with LinkedIn given priority.

Returns (status, confidence, reasoning, chosen_candidate).

Priority order:
  1. A confident LinkedIn match           -> accept it.
  2. A moderately-confident LinkedIn       -> review, LinkedIn chosen.
  3. A LinkedIn DISCOVERED via targeted    -> review, LinkedIn chosen (human
     search but not content-confirmed          verifies) rather than silently
                                               accepting a weaker source.
  4. No usable LinkedIn                     -> fall back to the best source.

Only a page that was actually opened can be ACCEPTED: a LinkedIn profile its
data was scraped for (Apify), any other page whose content was fetched. A
candidate judged from a search snippet alone (the link may be dead) goes to
review at most.
"""
from __future__ import annotations

from typing import Optional

from .. import config


def _sc(c: dict) -> float:
    try:
        return float(c.get("score", 0) or 0)
    except (TypeError, ValueError):
        return 0.0


def _rank(c: dict) -> tuple:
    """Score first; on a tie the profile with more on it (an empty one can match a
    name perfectly, but it's rarely the one the person uses)."""
    person = c.get("person") or {}
    return _sc(c), sum(bool(person.get(k)) for k in ("role", "company", "school", "location"))


def _opened(c: dict) -> bool:
    src = c.get("content_source")
    if c.get("source_type") == "linkedin":
        return src in ("apify", "apify_search")
    return src in ("apify", "apify_search", "tavily", "firecrawl")


_UNOPENED = "The page couldn't be opened, so this needs checking. "


def _guard(c: dict) -> str:
    """The company/designation guardrail's verdict on a LinkedIn found by search
    (orchestrator.work_guard): match | mismatch | unsure; '' = not applied."""
    return str((c.get("guard") or {}).get("verdict") or "")


def _can_accept(c: dict) -> bool:
    """Accepted without a person only if its page was opened AND, when the
    guardrail applied, it confirmed the lead's company and designation."""
    return _opened(c) and _guard(c) in ("", "match")


def _hold_note(c: dict) -> str:
    if not _opened(c):
        return _UNOPENED
    if _guard(c) == "unsure":
        return "Couldn't confirm the lead's company/designation on this profile, so this needs checking. "
    return ""


def decide(candidates: list[dict]) -> tuple[str, float, str, Optional[dict]]:
    # Not finding someone online isn't a reason to drop the lead — sparse leads
    # (just a name, email and phone) often have no findable profile. Those go to
    # review, where a person or the review agent (queue_review.py) decides.
    if not candidates:
        return "review", 0.0, ("No online profile found from the details given — "
                               "check manually (accept as-is, or reject)."), None

    # GUARDRAIL: a LinkedIn found by search that doesn't show the company and
    # designation the lead gave is someone else with the same name. It stays in
    # the list (for the reviewer to see) but can never be the chosen profile.
    wrong = [c for c in candidates if _guard(c) == "mismatch"]
    candidates = [c for c in candidates if _guard(c) != "mismatch"]
    if not candidates:
        return ("review", 0.0,
                f"{len(wrong)} LinkedIn profile(s) with this name were found, but none shows the "
                "company and designation the lead gave, so none was used — check manually "
                "(accept as-is, or reject).", None)

    lis = [c for c in candidates if c.get("source_type") == "linkedin"]
    best_li = max(lis, key=_rank) if lis else None
    best_any = max(candidates, key=_rank)

    # 1) Confident LinkedIn wins outright — if its profile could be opened.
    if best_li and _sc(best_li) >= config.ACCEPT_THRESHOLD and _can_accept(best_li):
        return "accepted", _sc(best_li), best_li.get("reasoning", ""), best_li

    # 2) Moderately-confident (or unopened / unconfirmed) LinkedIn -> review, with it as the profile.
    if best_li and _sc(best_li) >= config.REVIEW_THRESHOLD:
        return "review", _sc(best_li), _hold_note(best_li) + best_li.get("reasoning", ""), best_li

    # 3) A LinkedIn was discovered via targeted (name-matched) search but not
    #    content-confirmed -> send to review with the LinkedIn to verify, instead
    #    of quietly accepting a weaker non-LinkedIn source.
    discovered = [
        c for c in lis
        if c.get("content_source") == "apify_search"
        and (c.get("signals") or {}).get("name")
    ]
    if discovered:
        d = max(discovered, key=_sc)
        return (
            "review",
            _sc(best_any),
            "A LinkedIn profile was discovered for this name via targeted search "
            "but could not be auto-confirmed against the lead — please verify. "
            f"Best non-LinkedIn source scored {_sc(best_any):.2f}.",
            d,
        )

    # 4) No usable LinkedIn -> fall back to the best source by threshold.
    if _sc(best_any) >= config.ACCEPT_THRESHOLD and _can_accept(best_any):
        return "accepted", _sc(best_any), best_any.get("reasoning", ""), best_any
    if _sc(best_any) >= config.REVIEW_THRESHOLD:
        return "review", _sc(best_any), _hold_note(best_any) + best_any.get("reasoning", ""), best_any
    return ("review", _sc(best_any),
            "No confident match online (best was %.2f) — check the candidates, or accept "
            "as-is / reject. %s" % (_sc(best_any), best_any.get("reasoning", "") or ""), None)


def best_profile(candidates: list[dict]) -> tuple[float, str, Optional[dict]]:
    """No-qualification mode (QUALIFY_LEADS=false): every lead is accepted, so
    this only picks the profile to give the AE. The verified LinkedIn when there
    is one; otherwise the closest LinkedIn found (best score) among those that
    don't contradict the lead's company/designation; else none.

    Returns (confidence, reasoning, chosen)."""
    status, conf, why, chosen = decide(candidates)
    if status == "accepted" and chosen and chosen.get("source_type") == "linkedin":
        return conf, "LinkedIn verified: " + (why or ""), chosen
    lis = [c for c in candidates if c.get("source_type") == "linkedin"]
    if not lis:
        return 0.0, "No LinkedIn profile found for this lead.", None
    ok = [c for c in lis if _guard(c) != "mismatch"]
    if not ok:                  # the guardrail said "isn't theirs": never use it anyway
        best = max(lis, key=_rank)
        return 0.0, ("A LinkedIn was found but it doesn't show the company/designation the lead gave, "
                     "so it is NOT used. " + (best.get("reasoning") or "")), None
    best = max(ok, key=_rank)
    sig = best.get("signals") or {}
    tied = bool(sig.get("name")) and any(sig.get(k) for k in ("company", "school", "location", "role"))
    if _sc(best) < config.LINKEDIN_MIN_SCORE and not tied:
        return 0.0, ("A LinkedIn was found but nothing ties it to this lead (score %.2f: name %s, nothing else "
                     "matching), so it is NOT used. " % (_sc(best), "matched" if sig.get("name") else "did not match"))\
            + (best.get("reasoning") or ""), None
    note = ("Closest LinkedIn found (not verified as theirs — score %.2f). " % _sc(best))
    return _sc(best), note + (best.get("reasoning") or ""), best
