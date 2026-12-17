import json, pathlib, sqlite3, sys, tempfile, types
root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
cfg = types.ModuleType("app.config")
cfg.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "t.db"
cfg.DATA_DIR = cfg.DB_PATH.parent
sys.modules["app.config"] = cfg
import app
app.config = cfg
from app import db


def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)


db.init_db()
i = db.insert_lead("N", "", "n@x.com", "", "")
big = [{"url": "u1", "source_type": "linkedin", "score": 0.9, "text": "x" * 5000}, {"url": "u2"}]
db.update_lead(i, candidates=big, queries=["q"], chosen={"url": "u1"})
light = db.list_leads()[0]
ok(light["candidates"] == [{"url": "u1", "source_type": "linkedin", "score": 0.9}] and light["queries"] is None,
   "a listed lead keeps only the top candidate's link")
ok(light["chosen"] == {"url": "u1"} and light["email"] == "n@x.com", "the rest of the lead is there")
ok(db.list_leads(full=True)[0]["candidates"] == big and db.get_lead(i)["candidates"] == big,
   "the whole lead is still stored and readable")
