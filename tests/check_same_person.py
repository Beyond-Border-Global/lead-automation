"""When the AI says a profile is not the lead's, it is not used, however low its number."""
import os, pathlib, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ.update(DATA_DIR=tempfile.mkdtemp(), SECRET_ENV_PATH="none")
from app.pipeline import llm, orchestrator


def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)


def judge(answer, conf):
    llm.same_person = lambda *a: {"same_person": answer, "confidence": conf, "reason": "r"}
    return orchestrator.same_person({"name": "Jane Example"}, {"firstName": "Cap", "lastName": "G"})


for conf in (0.03, 0.5, 0.97):
    v = judge(False, conf)
    ok(v["same"] is False and not orchestrator._takes(v, True), f"a 'no' at {conf} is a no, even for a typed username")
v = judge("unsure", 0.4)
ok(v["same"] == "unsure" and orchestrator._takes(v, True), "an unsure typed username is still used (team's rule, 17 Dec)")
ok(judge(True, 0.9)["same"] is True and judge(True, 0.5)["same"] == "unsure", "a 'yes' still needs 0.7")
