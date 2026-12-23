"""A form dated before the app started, added to the sheet again, still gets a deal."""
import ast, datetime as dt, pathlib, sys, time, types
root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))


def mod(name, **kw):
    m = types.ModuleType(name)
    m.__dict__.update(kw)
    sys.modules[name] = m
    return m


def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)


def source(path, name):
    text = (root / path).read_text(encoding="utf-8")
    return ast.get_source_segment(text, next(n for n in ast.parse(text).body if getattr(n, "name", "") == name))


# --- the pull ---
inserted, marked = [], []
ns = {
    "dt": dt, "HTTPException": Exception,
    "_map_columns": lambda rows, o, c: {"has_header": True, "name": 0, "email": 1, "date": 2},
    "_indices": lambda m, k: [m[k]] if k in m else [],
    "_dedup_keys": lambda n, e, p: (e.lower(), e.lower()),
    "_repair_links": lambda cells: {},
    "_insert_row": lambda val, **k: inserted.append(val("email")) or True,
    "llm": types.SimpleNamespace(LLMError=Exception),
    "db": types.SimpleNamespace(seen_keys=lambda: {"meta|old@x.com", "old@x.com", "h@x.com"}, mark_seen=marked.extend),
    "config": types.SimpleNamespace(PULL_FROM_DATE="2026-11-17", DISTRIBUTE_AFTER={}),
    "gtm": types.SimpleNamespace(fix_date=lambda raw, near: dt.datetime.strptime(raw, "%m-%d-%Y").date()),
}
rev = {"_REVIVE_MAX": 10}
exec(source("app/returning.py", "revived"), rev)
ns["returning"] = types.SimpleNamespace(
    start_index=lambda rows, email_of: 0, current_leads=lambda: [], held=lambda *a: 0,
    sub_key=lambda c, d: f"sub|{c}|{d}", revived=rev["revived"])
exec("from __future__ import annotations\n" + source("app/main.py", "_ingest_rows"), ns)
head = ["Name", "Email", "Date"]
handover = ["H", "h@x.com", "12-08-2026"]
ns["_ingest_rows"]([head, handover, ["Old", "old@x.com", "09-21-2026"]], dedup=True, channel="Meta", origin="sheet")
ok(inserted == ["old@x.com"], "an old form added below the handover row is taken in " + str(inserted))
inserted.clear()
many = [["N", f"n{i}@x.com", "09-21-2026"] for i in range(11)]
ns["_ingest_rows"]([head, handover] + many, dedup=True, channel="Meta", origin="sheet")
ok(inserted == [] and not any("n1@x.com" in k for k in marked), "a re-sorted sheet brings nothing in, and loses nothing")

# --- the automatic deal ---
written = []
mod("httpx", HTTPError=Exception, Client=object)
mod("app.config", PULL_FROM_DATE="2026-11-17", HOLD_GTM_PIPEDRIVE=False)
mod("app.db", lead_contacts=lambda: [{"email": "old@x.com", "phone": "", "created_at": time.time()},
                                     {"email": "stale@x.com", "phone": "", "created_at": 0}])
mod("app.sheets")
mod("app.duplicates")
mod("app.gtm", _parse_date=lambda s: None)
import app
from app import pipedrive as P

plan = [{"status": "create", "row": i, "key": e, "email": e, "number": "", "name": e, "day": "2026-09-21"}
        for i, e in enumerate(("old@x.com", "stale@x.com"))]


def sync(live=False, only=None, note=""):
    if live:
        written.extend(o["key"] for o in only)
        return {"counts": {"create": len(only)}, "plan": []}
    return {"plan": plan}


P.sync = sync
out = P.write_new()
ok(written == ["old@x.com"] and out["held"] == ["stale@x.com"],
   "its deal is created automatically; long-held old rows stay held")
