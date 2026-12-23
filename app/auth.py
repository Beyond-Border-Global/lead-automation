"""Sign-in for the whole app.

One username and password, both set on the server (APP_USER, APP_PASSWORD; never
in the code). Every page and /api call needs the cookie the sign-in page hands
out, signed with the password, so changing the password signs everyone out.
With no APP_PASSWORD set the app is open, as before.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import time
from urllib.parse import parse_qs

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from . import config

COOKIE = "ls_session"
_DAYS = 30
_MAX_FAILS, _WINDOW = 10, 600                    # wrong tries per address in 10 minutes
_fails: dict[str, list[float]] = {}


# What the sign-in page itself needs. Exact names only: the rest of /static stays behind the sign-in.
_PUBLIC = {"/static/logo.png", "/static/brand-logo.png", "/static/fonts/fonts.css",
           "/static/fonts/inter-latin.woff2", "/static/fonts/inter-latin-ext.woff2", "/static/fonts/inter-cyrillic.woff2",
           "/static/fonts/cormorant-garamond-latin.woff2", "/static/fonts/cormorant-garamond-latin-ext.woff2"}


def enabled() -> bool:
    return bool(config.APP_PASSWORD)


def _sign(expires: int) -> str:
    key = hashlib.sha256(f"{config.APP_USER}\n{config.APP_PASSWORD}".encode()).digest()
    return hmac.new(key, str(expires).encode(), hashlib.sha256).hexdigest()


def token(now: float | None = None) -> str:
    expires = int((now or time.time()) + _DAYS * 86400)
    return f"{expires}.{_sign(expires)}"


def valid(value: str) -> bool:
    expires, _, sig = (value or "").partition(".")
    return expires.isdigit() and int(expires) > time.time() and \
        hmac.compare_digest(sig.encode(), _sign(int(expires)).encode())


def matches(user: str, password: str) -> bool:
    a = hmac.compare_digest(user.strip().lower().encode(), config.APP_USER.lower().encode())
    b = hmac.compare_digest(password.encode(), config.APP_PASSWORD.encode())
    return a and b


def _page(message: str = "") -> str:
    note = f'<p class="err" role="alert">{message}</p>' if message else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Sign in · LeadSearch</title>
<link rel="stylesheet" href="/static/fonts/fonts.css"><link rel="icon" type="image/png" href="/static/logo.png">
<script>try{{document.documentElement.dataset.theme=localStorage.getItem("ls-theme")||"dark"}}catch{{}}</script>
<style>
:root{{--bg:#0C1F1B;--card:#16302B;--line:#2F4E47;--text:#fff;--muted:#A9C2B8;--logo:#C8A870;--btn:#C8A870;--on:#16302B;--field:#0C1F1B;--err:#E8B59C;color-scheme:dark}}
[data-theme=light]{{--bg:#EDF4F0;--card:#fff;--line:#D3DFD9;--text:#2C3D38;--muted:#546760;--logo:#16302B;--btn:#16302B;--on:#fff;--field:#fff;--err:#74482E;color-scheme:light}}
body{{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--text);font:15px/1.5 Inter,"Segoe UI",sans-serif}}
form{{box-sizing:border-box;width:min(380px,90vw);background:var(--card);border:1px solid var(--line);border-top:3px solid #C8A870;border-radius:14px;padding:32px}}
.logo{{width:200px;aspect-ratio:778/64;margin:0 0 26px;background:var(--logo);-webkit-mask:url(/static/brand-logo.png) center/contain no-repeat;mask:url(/static/brand-logo.png) center/contain no-repeat}}
h1{{font:600 32px/1.2 "Cormorant Garamond",Georgia,serif;letter-spacing:-.02em;margin:0 0 18px}} label{{display:block;margin:0 0 6px;color:var(--muted);font-size:14px}}
input{{box-sizing:border-box;width:100%;margin:0 0 16px;padding:11px;border-radius:8px;border:1px solid var(--line);background:var(--field);color:var(--text);font:inherit}}
button{{width:100%;padding:12px;border:0;border-radius:8px;background:var(--btn);color:var(--on);font:600 15px Inter,sans-serif;cursor:pointer}}
:focus-visible{{outline:2px solid #C8A870;outline-offset:2px}}
.err{{color:var(--err);font-weight:600;margin:0 0 14px}}
</style></head><body><form method="post" action="/login"><div class="logo" role="img" aria-label="Beyond Border"></div><h1>Sign in to LeadSearch</h1>{note}
<label for="u">Username</label><input id="u" name="username" autocomplete="username" required autofocus>
<label for="p">Password</label><input id="p" name="password" type="password" autocomplete="current-password" required>
<button type="submit">Sign in</button></form></body></html>"""


def _secure(request: Request) -> bool:
    return (request.headers.get("x-forwarded-proto") or request.url.scheme) == "https"


def _address(request: Request) -> str:
    # The last entry is the one Render's proxy added; earlier ones can be made up.
    fwd = (request.headers.get("x-forwarded-for") or "").split(",")[-1].strip()
    return fwd or (request.client.host if request.client else "")


def install(app) -> None:
    @app.get("/login")
    async def login_page(request: Request):
        if not enabled() or valid(request.cookies.get(COOKIE, "")):
            return RedirectResponse("/", status_code=303)
        return HTMLResponse(_page())

    @app.post("/login")
    async def login(request: Request):
        if not enabled():
            return RedirectResponse("/", status_code=303)
        who, now = _address(request), time.time()
        recent = [t for t in _fails.get(who, []) if now - t < _WINDOW]
        if len(recent) >= _MAX_FAILS:
            return HTMLResponse(_page("Too many wrong tries. Wait 10 minutes."), status_code=429)
        form = parse_qs((await request.body()).decode("utf-8", "replace"))
        if not matches(form.get("username", [""])[0], form.get("password", [""])[0]):
            _fails[who] = recent + [now]
            await asyncio.sleep(1)
            return HTMLResponse(_page("Wrong username or password."), status_code=401)
        _fails.pop(who, None)
        res = RedirectResponse("/", status_code=303)
        res.set_cookie(COOKIE, token(), max_age=_DAYS * 86400, httponly=True, samesite="lax",
                       secure=_secure(request), path="/")
        return res

    @app.get("/logout")
    async def logout():
        res = RedirectResponse("/login", status_code=303)
        res.delete_cookie(COOKIE, path="/")
        return res

    @app.middleware("http")
    async def require_sign_in(request: Request, call_next):
        path = request.url.path
        if not enabled() or path in ("/login", "/logout") or path in _PUBLIC or valid(request.cookies.get(COOKIE, "")):
            return await call_next(request)
        if path.startswith("/api/"):
            return JSONResponse({"detail": "Please sign in."}, status_code=401)
        return RedirectResponse("/login", status_code=303)
