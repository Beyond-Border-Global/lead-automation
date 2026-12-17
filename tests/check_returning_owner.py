import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import sys,types,json,datetime as d
def mod(n,**k):
    m=types.ModuleType(n); m.__dict__.update(k); sys.modules[n]=m; return m
store={}
db=mod("app.db",meta_get=lambda k,dd="":store.get(k,dd),meta_set=lambda k,v:store.__setitem__(k,v))
cfg=mod("app.config",AE_DIRECTORY={"vansh":(32114351,"Vansh Wadhwa"),"rahul":(32114362,"Rahul S"),"rocio":(32884736,"Rocio H")},
        AE_EMAILS={"vansh":"vansh@x.com","rocio":"r@x.com"},AE_CHAT_IDS={},REMOVED_AES={"rahul"},PIPEDRIVE_DOMAIN="d")
sent=[]
notify=mod("app.notify",send=lambda *a,**k:(sent.append(a),{"google_chat":"sent"})[1])
mod("app.pipeline"); mod("app.pipeline.distribution",rotate=lambda lead,record=True:"Vansh")
import app; app.config,app.db,app.notify=cfg,db,notify
import app.pipeline as _p; _p.distribution=sys.modules["app.pipeline.distribution"]
from app import duplicates as D
D.config,D.db,D.notify=cfg,db,notify
def ok(c,m): print(("PASS " if c else "FAIL ")+m)
deal=lambda owner,name:{"id":6754,"title":"EB-1A_Sam","status":"open","owner_id":owner,"owner_name":name,"added":1.7e9,"person_id":{"value":9}}
class C:
    def __init__(s): s.owner=88; s.calls=[]
    def get(s,p,**k):
        if p.startswith("/persons"): return {"data":{}}
        return {"data":{"id":6754,"status":"open","user_id":{"id":s.owner},"person_id":{"value":9}}}
    def update_deal(s,i,pl): s.calls.append(("deal",i,pl)); s.owner=pl.get("user_id",s.owner)
    def update_person(s,*a): pass
    def write_call(s,*a): s.calls.append(a)
r={"_row":888,"_day":d.date(2026,12,14),"_dates":[d.date(2026,12,2)],"name":"Sam","number":"1","message":""}
e={"key":"k","notes":[],"actions":[],"name":"Sam"}
D.preview(C(),r,e,[deal(88,"Other Person")],{},"d","x")
dup=e["dup"]
ok(not dup["blocked"] and dup["reassign"]=={"from":"Other Person","to":"Vansh Wadhwa","silent":True},"preview: not blocked, goes to an AE")
ok(dup["notify"]["to"]=="" and dup["notify"]["status"]=="Not needed","preview: no chat alert")
c=C(); e2={"key":"k","notes":[],"actions":[],"name":"Sam","status":""}; links={}
D.execute(c,r,e2,[deal(88,"Other Person")],{},links,"k",{})
ok(e2["status"]=="duplicate" and not sent and ("deal",6754,{"user_id":32114351}) in c.calls,"run: deal given to Vansh, nothing sent to chat "+str(e2["notes"]+e2["actions"])[:200])
# a departed AE still alerts, a current AE too
e3={"key":"k3","notes":[],"actions":[],"name":"N"}; r3=dict(r,_row=889)
D.preview(C(),r3,e3,[deal(32114362,"Rahul S")],{},"d","x")
ok(e3["dup"]["reassign"]["silent"] is False and "Returning Leads" in e3["dup"]["notify"]["to"],"departed AE: still alerted")
e4={"key":"k4","notes":[],"actions":[],"name":"N"}; r4=dict(r,_row=890)
D.preview(C(),r4,e4,[deal(32884736,"Rocio H")],{},"d","x")
ok(e4["dup"]["reassign"] is None and "Returning Leads" in e4["dup"]["notify"]["to"],"current AE: alerted, not reassigned")
info={"new":{},"conflict":[]}
n=lambda r: D._note_html(r,"16 Dec 2026",info,"AE notified: V","open","open","Not required","Deal owner retained: V")
ok("<b>Submitted via:</b> Website</p>" in n({"_platform":"Website","source":"Meta Ads"}),"note names the second form's platform, not the first's")
ok("<b>Submitted via:</b> Meta Ads</p>" in n({"_platform":"Meta"}) and "<b>Submitted via:</b> WhatsApp</p>" in n({"source":"WhatsApp"}),"Meta wording; sheet row's Source as fallback")
ok("Submitted via" not in n({}) and "Submitted via" not in n({"_platform":"Not provided"}),"unknown platform: no line")

# no waiting period: a form the same day, or days after one already alerted, alerts again
import datetime as d
for k, dates in (("same-day", [d.date(2026,12,14), d.date(2026,12,14)]), ("next-day", [d.date(2026,12,13)])):
    r5 = dict(r, _row=900 if k == "same-day" else 901, _dates=dates)
    e5 = {"key": k, "notes": [], "actions": [], "name": "N"}
    D.preview(C(), r5, e5, [deal(32884736, "Rocio H")], {}, "d", "x")
    ok(e5["dup"]["quiet"] == "" and "Returning Leads" in e5["dup"]["notify"]["to"], k + " repeat alerts")
