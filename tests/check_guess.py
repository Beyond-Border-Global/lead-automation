import pathlib, sys, types
root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
cfg = types.ModuleType("app.config")
cfg.LINKEDIN_MIN_SCORE, cfg.ACCEPT_THRESHOLD, cfg.REVIEW_THRESHOLD = 0.45, 0.75, 0.45
sys.modules["app.config"] = cfg
pkg = types.ModuleType("app.pipeline")
pkg.__path__ = [str(root / "app" / "pipeline")]
sys.modules["app.pipeline"] = pkg
import app
app.config = cfg
from app.pipeline import decision


def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)


def cand(url, score, verdict):
    d = {"url": url, "source_type": "linkedin", "score": score, "signals": {"name": True, "location": True},
         "reasoning": "r"}
    if verdict:
        d["work_guard"] = {"verdict": verdict}
    return d


decision.decide = lambda c: ("review", 0.0, "", None)
decision._guard = lambda c: (c.get("work_guard") or {}).get("verdict")
conf, why, chosen = decision.best_profile([cand("u1", 0.2, "mismatch"), cand("u2", 0.6, "mismatch")])
ok(chosen is None and "NOT used" in why, "a profile the guardrail rejected is never used")
ok(decision.best_profile([cand("u1", 0.9, "mismatch"), cand("u2", 0.5, None)])[2]["url"] == "u2",
   "another profile that doesn't contradict is used instead")
