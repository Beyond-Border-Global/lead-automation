"""The GTM page rides out short Google failures and says what is wrong when they last."""
import datetime as dt, os, pathlib, sys, tempfile, types
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ.update(DATA_DIR=tempfile.mkdtemp(), SECRET_ENV_PATH="none", SCHEDULER_ENABLED="false", APP_PASSWORD="", HOLD_GTM_PIPEDRIVE="false")
try:
    import resource  # noqa: F401
except ImportError:                      # Windows
    sys.modules["resource"] = types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda *_: types.SimpleNamespace(ru_maxrss=0))
import gspread
import requests
from fastapi.testclient import TestClient
from app import config, db, gtm, main, sheets


def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)


def api(code):
    body = {"error": {"code": code, "message": "m", "status": "S"}}
    return gspread.exceptions.APIError(types.SimpleNamespace(status_code=code, text="t", json=lambda: body))


db.init_db()
config.APP_PASSWORD, config.GTM_SHEET_ID, config.HOLD_GTM_PIPEDRIVE = "", "x", False
waits, fail, reads, wrote, broken_write = [], [], [0], [], []
sheets.time = types.SimpleNamespace(sleep=waits.append)
gtm._source_leads = lambda *a: []
day = dt.date.today()
week = day - dt.timedelta(days=(day.weekday() + 1) % 7)
GRID = [["", "", f"{week.month}/{week.day}/{week.year}"], ["", "Inbound - Meta", "4"]]


class Tab:
    id = 1

    def get_all_values(self, **k):
        reads[0] += 1
        if fail:
            raise fail.pop(0)
        return [list(r) for r in GRID]

    def batch_update(self, data, **k):
        if broken_write:
            raise broken_write.pop(0)
        wrote.append(data)


sheets._client = lambda: types.SimpleNamespace(open_by_key=lambda _: types.SimpleNamespace(worksheet=lambda _: Tab()))
c = TestClient(main.app, raise_server_exceptions=False)


def get(*errors):
    fail[:], reads[0] = list(errors), 0
    waits.clear()
    r = c.get("/api/gtm/preview")
    return r.status_code, r.json()


s, d = get()
ok(s == 200 and any(x["current"] == "4" for x in d["cells"]), "the numbers are read")
s, d = get(api(429), api(503))
ok(s == 200 and waits == [2, 5], "two short failures: tried again, and the page works")
for name, err, words in (("too many requests", api(429), "too many requests"), ("an outage", api(503), "outage"),
                         ("no answer", requests.exceptions.ConnectionError("x"), "did not answer")):
    s, d = get(err, err, err)
    ok(s == 400 and words in d["detail"] and reads[0] == 3, f"{name} that lasts: 3 tries, then the reason")
for name, err, words in (("access lost", api(403), "access"), ("access lost (gspread's own)", PermissionError(), "access"),
                         ("tab renamed", gspread.exceptions.WorksheetNotFound("MQL Tracker"), "MQL Tracker"),
                         ("sheet gone", gspread.exceptions.SpreadsheetNotFound("x"), "not found")):
    s, d = get(err)
    ok(s == 400 and words in d["detail"] and not waits, f"{name}: the reason at once, no waiting")
plan, gtm.plan = gtm.plan, lambda *a: 1 / 0
s, d = get()
ok(s == 500 and "ZeroDivisionError" in d["detail"], "a bug of our own is named, not a bare Internal Server Error")
gtm.plan = plan

cell = {"r": 2, "c": 3, "current": "4", "new": "5", "week": week.isoformat(), "label": "Inbound - Meta", "cell": "C2", "add": 1}
push = lambda: c.post("/api/gtm/push", json={"cells": [cell], "deal_keys": ["d1"]})
broken_write[:] = [api(503)]
waits.clear()
r = push()
ok(r.status_code == 400 and "before you push again" in r.json()["detail"] and not waits and not gtm._counted(),
   "a failed write is not repeated, and says to look at the sheet first")
ok(push().status_code == 200 and len(wrote) == 1 and gtm._counted() == {"d1"}, "a push writes once and counts the deal")
