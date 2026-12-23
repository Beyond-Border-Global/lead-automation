"""One lead tab with a renamed column must not stop the others, and someone is told."""
import os, pathlib, sys, tempfile, types
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ.update(DATA_DIR=tempfile.mkdtemp(), SECRET_ENV_PATH="none", GOOGLE_SOURCE_SHEET_ID="x", GOOGLE_DEST_SHEET_ID="",
                  SCHEDULER_ENABLED="false", PULL_FROM_DATE="")
try:
    import resource  # noqa: F401
except ImportError:                      # Windows
    sys.modules["resource"] = types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda *_: types.SimpleNamespace(ru_maxrss=0))
from app import config, db, main, notify, sheets


def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)


db.init_db()
db.mark_seen(["someone|before"])
config.DISTRIBUTE_AFTER, config.GOOGLE_SOURCE_SHEET_ID, config.GOOGLE_DEST_SHEET_ID = {}, "x", ""
main.llm.clean_links = lambda cells: {}
main.orchestrator.start_worker = lambda: None
chat, delivered = [], {"google_chat": "sent"}
notify.send = lambda text, **k: (chat.append(text), delivered)[1]
good, bad = ["Name", "Email", "Number"], ["Full  Name!", "Email", "Number"]
tabs = {}
sheets.read_source_tabs = lambda: [("Meta Leads", [tabs["head"], ["Mia Example", "mia@x.com", "1"]]),
                                   ("Website Leads", [good, ["Wes Example", "wes@x.com", "2"]])]
emails = lambda: sorted(l["email"] for l in db.list_leads())

tabs["head"] = bad
r = main._run_cycle("test")
ok(emails() == ["wes@x.com"] and r["pulled"] == 1, "the other tab's lead still comes in")
ok("error" not in r and "Meta Leads" in r["pull_issues"][0], "the cycle goes on and names the broken tab")
ok(len(chat) == 1 and "Meta Leads" in chat[0] and "name" in chat[0], "Google Chat is told once, with the tab and column")
main._run_cycle("test")
ok(len(chat) == 1, "not told again ten minutes later")
tabs["head"] = good
r = main._run_cycle("test")
ok(emails() == ["mia@x.com", "wes@x.com"] and "pull_issues" not in r, "once fixed, the waiting lead comes in")
ok(len(chat) == 2 and "read again" in chat[1], "and Google Chat is told it works again")
tabs["head"], delivered = bad, {"google_chat": "HTTP 500"}
main._run_cycle("test"); main._run_cycle("test")
ok(len(chat) == 4, "an alert that didn't go out is tried again")


def down():
    raise sheets.SheetsError("Could not open source sheet")


sheets.read_source_tabs = down
r = main._run_cycle("test")
ok("error" not in r and r["pull_issues"] == ["Could not open source sheet"], "a sheet that can't be opened doesn't stop the rest")
