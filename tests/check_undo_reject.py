"""Undo a rejection, and correct the LinkedIn by hand from the lead's own page."""
import os, pathlib, sys, tempfile, types
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ.update(DATA_DIR=tempfile.mkdtemp(), SECRET_ENV_PATH="none", SCHEDULER_ENABLED="false")
try:
    import resource  # noqa: F401
except ImportError:                      # Windows
    sys.modules["resource"] = types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda *_: types.SimpleNamespace(ru_maxrss=0))
from fastapi import HTTPException
from app import db, main


def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)


def fails(fn, code):
    try:
        fn()
    except HTTPException as e:
        return e.status_code == code
    return False


db.init_db()
main._sync_soon = lambda: True
i = db.insert_lead("Mia Example", "", "mia@x.com", "", "")
db.update_lead(i, status="accepted", owner="Vansh", reasoning="why")
before = db.get_lead(i)
main.reject(i)
ok(db.get_lead(i)["status"] == "rejected" and not db.get_lead(i)["owner"], "rejected as before")
main.reject(i)
main.restore(i)
now = db.get_lead(i)
ok(all(now[k] == before[k] for k in ("status", "owner", "assigned_at", "reasoning")) and not now["rejected_at"],
   "undo puts back the status, AE, date and reason, even after two rejects")
ok(fails(lambda: main.restore(i), 409), "a lead that isn't rejected can't be restored")
db.update_lead(i, status="rejected", owner=None)
main.restore(i)
ok(db.get_lead(i)["status"] == "review", "one rejected before this existed goes to Review")

db.update_lead(i, chosen={"url": "https://www.linkedin.com/in/other", "person": {"name": "Other Person", "company": "Z"}})
main.set_linkedin(i, {"url": "linkedin.com/in/mia-example/?utm_source=x"})
l = db.get_lead(i)
ok(l["chosen"]["url"] == "https://www.linkedin.com/in/mia-example" and main._dest_fields(l)["name"] == "Mia Example",
   "the right LinkedIn is saved and the lead's own name is used")
ok(fails(lambda: main.set_linkedin(i, {"url": "https://x.com/mia"}), 400), "a link that isn't a LinkedIn profile is refused")
