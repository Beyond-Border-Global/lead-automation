"""One person, several emails, one phone: all their deals are seen together, a deal closed as
a duplicate is never reopened, and a lead two AEs share is held with nobody alerted."""
import os, pathlib, re, sys, tempfile, time, types
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ.update(DATA_DIR=tempfile.mkdtemp(), SECRET_ENV_PATH="none", SCHEDULER_ENABLED="false", APP_PASSWORD="", HOLD_GTM_PIPEDRIVE="false")
try:
    import resource  # noqa: F401
except ImportError:                      # Windows
    sys.modules["resource"] = types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda *_: types.SimpleNamespace(ru_maxrss=0))
from app import config, db, notify, pipedrive
from app.pipeline import distribution

AE = [int(uid) for key, (uid, _full) in config.AE_DIRECTORY.items() if key not in config.REMOVED_AES][:3]
A, B, C = AE
config.PIPEDRIVE_API_TOKEN, config.PIPEDRIVE_DOMAIN, config.PIPEDRIVE_AFTER_LEAD_ID, config.HOLD_GTM_PIPEDRIVE = "fake", "x", 0, False
db.init_db()
PHONE, DUP = "+971500000077", "Duplicate of deal 502"
people, deals, sent, merged = {}, {}, [], []
notify.send = lambda text, **k: (sent.append(text), {"google_chat": "sent"})[1]


def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)


def view(d):
    p = people[d["person_id"]]
    return {**d, "pipeline_id": 1, "user_id": {"id": d["user_id"], "name": f"u{d['user_id']}"},
            "person_id": {"value": p["id"], "name": p["name"], "email": p["email"], "phone": p["phone"]}}


def req(self, method, path, **kw):
    q, j = kw.get("params") or {}, kw.get("json") or {}
    def data():
        if path == "/pipelines":
            return [{"id": 1, "name": config.PIPEDRIVE_PIPELINE}]
        if path == "/stages":
            return [{"id": 9, "name": "New Lead"}]
        if path == "/personFields":
            return [{"name": "LinkedIn Profile", "key": "li", "field_type": "text"}]
        if path == "/persons/search":
            t, hits = q["term"].lower(), []
            for p in people.values():
                ph = [x["value"] for x in p["phone"]]
                if (q["fields"] == "email" and t in [e["value"] for e in p["email"]]) or \
                        (q["fields"] == "phone" and any(t in re.sub(r"\D", "", x) for x in ph)) or \
                        (q["fields"] == "custom_fields" and t in (p.get("li") or "")):
                    hits.append({"item": {"id": p["id"], "name": p["name"], "phones": ph, "custom_fields": [p.get("li")]}})
            return {"items": hits}
        if path == "/deals" and method == "GET":
            return [view(d) for d in deals.values()]
        if path == "/deals":
            i = max(deals, default=600) + 100
            deals[i] = {"id": i, "add_time": time.strftime("%Y-%m-%d %H:%M:%S"), **j}
            return deals[i]
        if path == "/persons":
            i = max(people) + 100
            people[i] = {"id": i, "email": [], "phone": [], **j}
            return people[i]
        if path == "/notes":
            return j
        kind, i, sub = re.match(r"/(persons|deals)/(\d+)(/\w+)?$", path).groups()
        i = int(i)
        if sub == "/deals":
            return [view(d) for d in deals.values() if d["person_id"] == i]
        if sub == "/merge":
            merged.append((i, j["merge_with_id"]))
            del deals[i]
            return {}
        store = people if kind == "persons" else deals
        if method == "PUT":
            store[i].update(j)
        if i not in store:
            raise pipedrive.PipedriveError("404")
        return view(store[i]) if kind == "deals" else store[i]
    return {"success": True, "data": data()}


pipedrive.Client._req = req


def person(i, email, phone=PHONE, name="Sam Example", li=""):
    people[i] = {"id": i, "name": name, "email": [{"value": email}], "phone": [{"value": phone}], "li": li}


def deal(i, who, ae, status="open", reason=None, day="2026-12-01"):
    deals[i] = {"id": i, "title": f"O1_{i}", "person_id": who, "user_id": ae, "status": status, "lost_reason": reason,
                "add_time": day + " 05:00:00"}


def form(email, live=True, phone=PHONE, name="Sam Example", li=""):
    """A new form from this email; returns its line in the plan."""
    sent.clear(), merged.clear()
    row = {"_row": 2 + len(sent), "name": name, "email": email, "number": phone, "linkedin profile url": li, "visa intrested in": "O1",
           "message": "hi", "date of lead": "29-Dec-2026", "owner (ae) id": str(A), "owner name": "x", "source": "Website"}
    for key in ("pd_links", "pd_log", "pd_dup"):
        db.meta_set(key, "")
    pipedrive._deals_cache.update({"at": 0.0, "pipe": None, "idx": {}})
    pipedrive._rows = lambda: [row]
    pipedrive._after_cutoff = lambda rows, returning=None: rows
    return pipedrive.sync(live=live, only=[{"row": row["_row"], "key": email}])["plan"][0]


def three(statuses):
    people.clear(), deals.clear()
    for i, e, ae, (st, why) in zip((1, 2, 3), ("work@x.test", "sam@x.test", "samm@x.test"), (A, B, C), statuses):
        person(i, e)
        deal(500 + i, i, ae, st, why, f"2026-12-0{i}")


EMAILS = ("work@x.test", "sam@x.test", "samm@x.test", "new@x.test")
three((("lost", DUP), ("open", None), ("lost", DUP)))
for e in EMAILS:
    r = form(e)
    ok(r["status"] == "duplicate" and r["deal_id"] == 502 and len(sent) == 1 and [d["status"] for d in deals.values()] == ["lost", "open", "lost"],
       f"form from {e}: goes to the open deal, the closed duplicates stay closed")
ok(form("samm@x.test", live=False)["dup"]["deal"]["id"] == 502, "the Pipedrive page shows the open deal too")
ok(distribution.existing_owner({"email": "samm@x.test", "phone": PHONE}).lower() == next(k for k, v in config.AE_DIRECTORY.items() if str(v[0]) == str(B)),
   "a new lead goes to the AE with the open deal")

three((("open", None),) * 3)
for e in EMAILS:
    held = form(e, live=False)
    r = form(e)
    ok(held["dup"]["blocked"] and "check by hand" in held["dup"]["review"] and r["status"] == "error" and not sent and not merged
       and all(d["status"] == "open" for d in deals.values()), f"form from {e}, three AEs with an open deal: held, nobody alerted, nothing changed")

three((("lost", "No budget"), ("open", None), ("lost", "Not a fit")))
r = form("work@x.test")
ok(r["deal_id"] == 502 and deals[501]["status"] == "lost", "one AE with an open deal, others really Lost: the open one is used")
three((("lost", "No budget"), ("lost", DUP), ("lost", DUP)))
r = form("sam@x.test")
ok(r["deal_id"] == 501 and deals[501]["status"] == "open" and deals[502]["status"] == "lost", "a truly Lost deal is still reopened, as before")

people.clear(), deals.clear()
person(1, "sam@x.test", "+15550001111"), person(2, "old@x.test", "+15559992222")
deal(501, 1, A, "lost", "duplicate of #502"), deal(502, 2, B)
ok(form("sam@x.test", phone="+15550001111")["deal_id"] == 502, "only the closed duplicate is found: its reason leads to the right deal")
deals[501]["lost_reason"] = "Duplicate"
r = form("sam@x.test", phone="+15550001111")
ok(r["status"] == "error" and deals[501]["status"] == "lost" and not sent and len(deals) == 2, "no number in the reason: held for a person, no new deal")

people.clear(), deals.clear()
person(1, "ann@x.test", name="Ann Example"), person(2, "bob@x.test", name="Bob Sample")
deal(501, 1, A), deal(502, 2, A)
r = form("ann@x.test", name="Ann Example")
ok(r["deal_id"] == 501 and 502 in deals and not merged, "a couple sharing a phone: the other person's deal is not merged")
person(2, "ann2@x.test", name="Ann Example")
r = form("ann@x.test", name="Ann Example")
ok(r["deal_id"] == 501 and merged == [(502, 501)], "same name, phone and AE, two emails: the second deal is merged in")

people.clear(), deals.clear()
person(1, "p@x.test", "0000000000", "Pat Other")
deal(501, 1, A)
ok(form("q@x.test", phone="0000000000", name="Quin New")["status"] == "create", "a placeholder phone matches nobody")
people.clear(), deals.clear()
LI = "https://www.linkedin.com/in/sam-example-9"
person(1, "sam@x.test", "+15550001111", li=LI), person(2, "old@x.test", "+15559992222", li=LI)
deal(501, 1, A), deal(502, 2, B)
r = form("sam@x.test", phone="+15550001111", li=LI)
ok(r["status"] == "error" and "Two AEs" in r["notes"][0] and not sent, "different email and phone, same LinkedIn, two AEs: held before anything is written")
ok(pipedrive.closed_duplicate({"status": "open", "lost_reason": DUP}) is None and pipedrive.closed_duplicate({"status": "lost", "lost_reason": "Wrong number 555"}) is None
   and pipedrive.closed_duplicate({"status": "lost", "lost_reason": "dup"}) == 0, "only Lost deals whose reason says duplicate count as closed duplicates")
