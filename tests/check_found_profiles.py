import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import sys,types
def mod(n,**k):
    m=types.ModuleType(n); m.__dict__.update(k); sys.modules[n]=m; return m
L=lambda i,typed,url,st="accepted",**k: dict(id=i,created_at=i,link_raw=typed,chosen={"url":url} if url else None,status=st,name="n",**k)
u="https://www.linkedin.com/in/jane"
leads=[L(1,"Jane D",u),L(2,"",u),L(3,u,u),L(4,"linkedin.com/in/jane",u),L(5,"xyz","https://example.com"),L(6,"xyz",u,"rejected"),L(7,"xyz",u,"review"),L(8,"xyz",u,"duplicate",merged_into=1),L(9,"xyz","")]
mod("app.db",list_leads=lambda:leads)
def canon(x):
    x=x.strip().rstrip("/").lower()
    return "https://www.linkedin.com/in/"+x.split("linkedin.com/in/")[1] if "linkedin.com/in/" in x else x
mod("app.pipeline"); mod("app.pipeline.linkedin",canonical_linkedin=canon)
import app; app.db=sys.modules["app.db"]
from app import found
r=found.profiles()
def ok(c,m): print(("PASS " if c else "FAIL ")+m)
ok([x["at"] for x in r]==[7,2,1],"name/blank/random typed: listed newest first; own link, non-LinkedIn, rejected, merged left out "+str([x["at"] for x in r]))
ok(r[0]["confirmed"] is False and r[2]["typed"]=="Jane D","status and typed text kept")
