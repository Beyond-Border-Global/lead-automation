"""Sales pitches and opt-outs wait in Review: no deal unless a person accepts them."""
import os, pathlib, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ.update(DATA_DIR=tempfile.mkdtemp(), PIPEDRIVE_API_TOKEN="", SECRET_ENV_PATH="none")
from app import config, db, queue_review
from app.pipeline import distribution, llm, orchestrator


def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)


db.init_db()
config.QUALIFY_LEADS, config.PIPEDRIVE_API_TOKEN, config.PIPEDRIVE_AFTER_LEAD_ID = False, "", 0
went_on = []


def stop(*a, **k):                       # the first step after the form check
    went_on.append(1)
    raise RuntimeError("stop here")


llm.extract_fields = stop


def run(reply, has_deal=False):
    went_on.clear()
    def chat(*a, **k):
        if isinstance(reply, Exception):
            raise reply
        return reply
    llm.chat_json = chat
    distribution.has_deal = lambda lead: has_deal
    i = db.insert_lead("Sam Example", "", "sam@x.com", "", "hello")
    orchestrator.process_lead(i)
    return db.get_lead(i)


for kind, words in (("pitch", "sales pitch"), ("opt_out", "asks not to be contacted")):
    l = run({"kind": kind, "reason": "why"})
    ok(l["status"] == "review" and words in l["reasoning"] and not went_on, f"{kind}: held in Review with the reason")
    ok(run({"kind": kind}, has_deal=True) and went_on, f"{kind}: someone who already has a deal goes on as before")
ok("gibberish" in run({"kind": "gibberish"})["reasoning"], "gibberish is still held")
for name, reply in (("a normal lead", {"kind": "ok"}), ("a failed check", llm.LLMError("down")),
                    ("a reply of the wrong shape", [1]), ("an unknown answer", {"kind": "maybe"})):
    run(reply)
    ok(bool(went_on), f"{name} goes on")

config.PIPEDRIVE_AUTO_WRITE = config.REVIEW_AGENT_QUEUE = True
l = run({"kind": "opt_out"})
llm.chat_json = lambda *a, **k: {"suggest": "accept", "spam": False, "confidence": 1, "reason": "r"}
queue_review.run()
ok(db.get_lead(l["id"])["status"] == "review", "with automatic deals on, a flagged lead still waits for a person")
