import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import sys,types,asyncio
cfg=types.ModuleType("app.config"); cfg.APP_USER="BeyondBorder"; cfg.APP_PASSWORD="test-pass"; sys.modules["app.config"]=cfg
import app; app.config=cfg
from fastapi import FastAPI
from app import auth
a=FastAPI(); auth.install(a)
@a.get("/")
async def home(): return {"home":1}
@a.get("/api/leads")
async def leads(): return {"leads":1}
@a.get("/static/app.js")
async def js(): return {"js":1}
async def call(method,path,body=b"",headers=()):
    out={"body":b""}
    scope={"type":"http","method":method,"path":path,"raw_path":path.encode(),"query_string":b"","headers":[(k.encode(),v.encode()) for k,v in headers],"scheme":"http","server":("t",80),"client":("1.1.1.1",1),"root_path":"","http_version":"1.1"}
    done=[False]
    async def rec():
        if done[0]: await asyncio.sleep(5); return {"type":"http.disconnect"}
        done[0]=True; return {"type":"http.request","body":body,"more_body":False}
    async def send(m):
        if m["type"]=="http.response.start": out["status"]=m["status"]; out["h"]={k.decode():v.decode() for k,v in m["headers"]}
        else: out["body"]+=m.get("body",b"")
    await a(scope,rec,send); return out
def ok(c,m): print(("PASS " if c else "FAIL ")+m)
async def main():
    r=await call("GET","/"); ok(r["status"]==303 and r["h"]["location"]=="/login","signed out: page goes to sign-in")
    r=await call("GET","/api/leads"); ok(r["status"]==401 and b"leads" not in r["body"],"signed out: data refused")
    r=await call("GET","/static/app.js"); ok(r["status"]==303,"signed out: files refused")
    r=await call("GET","/login"); ok(r["status"]==200 and b"Password" in r["body"],"sign-in page shows")
    r=await call("POST","/login",b"username=BeyondBorder&password=nope"); ok(r["status"]==401 and "set-cookie" not in r["h"],"wrong password refused")
    r=await call("POST","/login",b"username=beyondborder&password=test-pass",[("x-forwarded-proto","https")])
    c=r["h"].get("set-cookie",""); ok(r["status"]==303 and all(x in c.lower() for x in ("httponly","secure","samesite=lax")),"right password sets a safe cookie")
    ck=("cookie",c.split(";")[0])
    r=await call("GET","/api/leads",headers=[ck]); ok(r["status"]==200,"signed in: data served")
    r=await call("GET","/api/leads",headers=[("cookie","ls_session=9999999999.abc")]); ok(r["status"]==401,"forged cookie refused")
    cfg.APP_PASSWORD="changed"; r=await call("GET","/api/leads",headers=[ck]); ok(r["status"]==401,"password change signs everyone out")
    for i in range(10): await call("POST","/login",b"username=x&password=y")
    r=await call("POST","/login",b"username=BeyondBorder&password=changed"); ok(r["status"]==429,"blocked after 10 wrong tries")
    cfg.APP_PASSWORD=""; r=await call("GET","/api/leads"); ok(r["status"]==200,"no password set: app open as before")
asyncio.run(main())
