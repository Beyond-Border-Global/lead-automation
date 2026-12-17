import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import datetime as d
import types


def mod(name, **kw):
    m = types.ModuleType(name)
    m.__dict__.update(kw)
    sys.modules[name] = m
    return m


def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)


def parse(s):
    try:
        return d.datetime.strptime(s[:11].strip(), "%d-%b-%Y").date()
    except ValueError:
        return None


store, leads = {}, []
db = mod("app.db", meta_get=lambda k, dd="": store.get(k, dd), meta_set=lambda k, v: store.__setitem__(k, v),
         list_leads=lambda *a: [l for l in leads if not a or l["status"] == a[0]],
         get_lead=lambda i: next(l for l in leads if l["id"] == i),
         update_lead=lambda i, **kw: next(l for l in leads if l["id"] == i).update(kw))
cfg = mod("app.config", PIPEDRIVE_AFTER_LEAD_ID=10, PIPEDRIVE_AUTO_WRITE=True, REVIEW_AGENT_QUEUE=True)
mod("app.gtm", _digits=lambda s: "".join(c for c in str(s or "") if c.isdigit()), _parse_date=parse,
    _swapped=lambda x: None)
mod("app.source_status", _row_id=lambda e, x: "")
mod("app.pipeline")
mod("app.pipeline.llm", chat_json=lambda *a, **k: ANSWER)
mod("app.pipeline.distribution", assign_owner=lambda lead: "Vansh")
import app
import app.pipeline as pipeline
app.config, app.db = cfg, db
pipeline.llm, pipeline.distribution = sys.modules["app.pipeline.llm"], sys.modules["app.pipeline.distribution"]
from app import queue_review, returning

held = [{"id": 20, "email": "a@x.com", "phone": "", "channel": "Website", "lead_date": "11-Dec-2026"}]
ok(returning.held(held, "a@x.com", "", "Website", "11-Dec-2026") == 1, "one form held: only a second is taken in")
ok(returning.held(held, "a@x.com", "", "Website", "17-Dec-2026") == 0, "a form on another day is taken in")
merged = [{"id": 21, "email": "a@x.com", "channel": "Website", "lead_date": "11-Dec-2026", "merged_from": [22]}]
ok(returning.held(merged, "a@x.com", "", "WhatsApp", "11-Dec-2026") == 1, "a platform merged away still counts")
ok(returning.held(merged, "a@x.com", "", "Meta", "11-Dec-2026") == 0, "a higher platform does not")


def review(answer, **lead):
    global ANSWER
    ANSWER = answer
    store.clear()
    leads[:] = [dict(id=20, status="review", owner=None, chosen={"url": "u"}, confidence=0.5, candidates=[], **lead)]
    queue_review.run()
    return leads[0]


l = review({"suggest": "unsure", "spam": False})
ok(l["status"] == "accepted" and l["owner"] == "Vansh" and l["chosen"] is None,
   "automatic deals on: a real lead is accepted, an unsure profile dropped")
ok(review({"suggest": "accept", "spam": False})["chosen"] == {"url": "u"}, "a sure profile is kept")
ok(review({"suggest": "reject", "spam": True})["status"] == "review", "gibberish is not accepted")
cfg.PIPEDRIVE_AUTO_WRITE = False
ok(review({"suggest": "accept", "spam": False})["status"] == "review", "automatic deals off: a person decides")
