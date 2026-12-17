import pathlib, sys, types
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
li = types.ModuleType("app.pipeline.linkedin")
li.canonical_linkedin = lambda u: u
pkg = types.ModuleType("app.pipeline")
pkg.__path__ = [str(pathlib.Path(__file__).resolve().parents[1] / "app" / "pipeline")]
sys.modules["app.pipeline"], sys.modules["app.pipeline.linkedin"] = pkg, li
from app.pipeline.urls import handle_url


def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)


base = "https://www.linkedin.com/in/"
ok(handle_url("Sampleuserh") == base + "Sampleuserh", "a bare username is tried")
ok(handle_url("@jane-doe/") == base + "jane-doe" and handle_url("in/jane_doe") == base + "jane_doe", "@ and in/ forms")
for junk in ("", None, "N/A", "no", "Sorry", "None", "1234567", "Jane Doe", "a@b.com", "www.site.com",
             "not-available", "No LinkedIn", "{{lead_gen}}", "Hello", "Facebook"):
    ok(handle_url(junk) == "", f"not a username: {junk!r}")

# which profile gets used
import ast
src = (pathlib.Path(__file__).resolve().parents[1] / "app" / "pipeline" / "orchestrator.py").read_text(encoding="utf-8")
ns = {}
exec(ast.get_source_segment(src, next(n for n in ast.parse(src).body if getattr(n, "name", "") == "_takes")), ns)
takes = ns["_takes"]
ok(takes({"same": "unsure", "reason": "can't tell"}, True), "typed username, unsure: used")
ok(not takes({"same": False, "reason": "another person"}, True), "typed username, someone else: not used")
ok(not takes({"same": "unsure", "reason": "LLM check failed: x"}, True), "typed username, no judgement: searched")
ok(not takes({"same": "unsure", "reason": "can't tell"}, False), "full link, unsure: searched as before")
ok(takes({"same": True, "reason": ""}, False), "full link, theirs: used")
