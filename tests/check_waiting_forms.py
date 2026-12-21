import pathlib, sys, types
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))


def mod(name, **kw):
    m = types.ModuleType(name)
    m.__dict__.update(kw)
    sys.modules[name] = m
    return m


def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)


done, ran, previewed, FAIL_ON = set(), [], [], []


def execute(c, r, entry, deals, fields, links, key, want):
    entry["actions"] = []
    if r["_sub"] in FAIL_ON:
        entry["status"] = "error"
        return
    ran.append(r["_sub"])
    done.add(r["_sub"])
    entry["actions"] = ["alerted " + r["_sub"]]
    entry["status"] = "duplicate"


def preview(c, r, entry, deals, fields, domain, why):
    previewed.append(r["_sub"])
    entry["status"] = "duplicate"


mod("httpx", HTTPError=Exception, Client=object)
mod("app.config", PIPEDRIVE_DOMAIN="d")
mod("app.db")
mod("app.sheets")
mod("app.gtm", _parse_date=lambda s: None)
mod("app.duplicates", execute=execute, preview=preview, sub_id=lambda row, key: f"{row}|{key}",
    state=lambda sid: {"done": sid.split("|")[0] in done})
import app
from app import pipedrive as P

P._existing = lambda *a: ([{"id": 1}], "same email")
P._came_after = lambda deal, form, day: form["id"] != 30          # form 30 is from before the deal
P._form_dates = lambda *a: []
P._submitted_on = lambda lead: None
forms = [{"id": i, "channel": "Website", "message": "", "email": "a@x.com", "phone": ""} for i in (30, 31, 32, 33)]


def run(write):
    ran.clear()
    previewed.clear()
    r = {"_row": 5, "email": "a@x.com", "number": "", "owner (ae) id": "1", "name": "A"}
    entry = {"actions": [], "notes": []}
    client = types.SimpleNamespace(write=write)
    P._sync_row(client, r, entry, {}, {}, {}, 1, 1, {}, {"a@x.com": forms})
    return entry


e = run(False)
ok(previewed == ["lead33"] and any("3 forms waiting" in n for n in e["notes"]) and not ran,
   "preview shows the newest form and how many are waiting")
FAIL_ON.append("lead32")
e = run(True)
ok(ran == ["lead31"] and e["status"] == "error", "a failed alert stops there, the rest keep waiting")
FAIL_ON.clear()
e = run(True)
ok(ran == ["lead32", "lead33"] and e["actions"] == ["alerted lead32", "alerted lead33"],
   "one Write on Pipe handles every waiting form " + str(ran))
