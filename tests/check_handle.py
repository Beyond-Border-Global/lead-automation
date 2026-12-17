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
