import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import sys,types,json,hashlib,datetime as d
def mod(n,**k):
    m=types.ModuleType(n); m.__dict__.update(k); sys.modules[n]=m; return m
def a1(r,c): return chr(64+c)+str(r)
mod("gspread"); mod("gspread.utils",rowcol_to_a1=a1)
store={}
leads=[{"id":i,"email":f"l{i}@x.com","phone":"","lead_date":"12-Dec-2026","status":"accepted"} for i in (11,12,13,14,15,16)]
leads.append({"id":17,"email":"gone@x.com","phone":"","lead_date":"12-Dec-2026","status":"rejected"})
db=mod("app.db",meta_get=lambda k,dd="":store.get(k,dd),meta_set=lambda k,v:store.__setitem__(k,v),list_leads=lambda *a:leads,lead_contacts=lambda:leads)
cfg=mod("app.config",GOOGLE_SOURCE_SHEET_ID="s",PIPEDRIVE_API_TOKEN="t",HOLD_SOURCE_WRITES=False,PIPEDRIVE_PIPELINE="P",PIPEDRIVE_AFTER_LEAD_ID=10)
stages=[(17,"New Lead",1),(8,"First Outreach",2),(6,"First Consultation",4),(13,"Deal Won",11),(14,"Deal Lost",12),(22,"Unqualified",14)]
P=lambda e:{"email":[{"value":e}],"phone":[]}
deals=[dict(id=101,stage_id=8,status="open",person_id=P("l11@x.com"),update_time="2026-12-14 10:00:00"),
       dict(id=102,stage_id=17,status="open",person_id=P("l12@x.com"),update_time="2026-12-14 10:00:00"),
       dict(id=103,stage_id=22,status="open",person_id=P("l13@x.com"),update_time="2026-12-14 10:00:00"),
       dict(id=104,stage_id=22,status="open",person_id=P("l14@x.com"),update_time="2026-12-14 10:00:00"),
       dict(id=105,stage_id=8,status="lost",person_id=P("l15@x.com"),update_time="2026-12-14 10:00:00"),
       dict(id=106,stage_id=22,status="open",person_id=P("l16@x.com"),update_time="2026-12-14 10:00:00"),
       dict(id=107,stage_id=17,status="open",person_id=P("l16@x.com"),update_time="2026-12-14 11:00:00")]
SEEN=[]
class Cl:
    def __init__(s,write=False): assert not write
    def get(s,p,**k): return {"data":[{"id":2,"name":"P"}]} if p=="/pipelines" else {"data":[{"id":i,"name":n,"order_nr":o} for i,n,o in stages]}
    def iter_paged(s,p,**k):
        SEEN.append(k); return iter(sorted(deals,key=lambda x:x["update_time"],reverse=True) if "sort" in k else deals)
import threading
mod("app.pipedrive",Client=Cl,PipedriveError=Exception,_links=lambda:{},DEALS_PAGE=200,_deals_lock=threading.Lock())
class WS:
    def __init__(s,v): s.v=v; s.written=[]
    def get_all_values(s): return [list(r) for r in s.v]
    def row_values(s,n): return list(s.v[n-1])
    def batch_get(s,ranges):
        cols=[ord(x.split(":")[0])-65 for x in ranges]
        return [[[r[c]] if c<len(r) and r[c] else [] for r in s.v] for c in cols]
    def batch_update(s,c,**k):
        s.written+=c
        for x in c: s.v[int(x["range"][1:])-1][3]=x["values"][0][0]
hdr=["Email","Date of lead","Number","Lead Status","Name"]
row=lambda e,st="",date="12-Dec-2026",ph="":[e,date,ph,st,"N"]
tabs={"Website Leads":WS([hdr,["a@x.com","1-Dec-2026","",""],row("l11@x.com"),row("l12@x.com"),row("l13@x.com","Deal closed"),row("l14@x.com"),row("l15@x.com")]),
      "WA Chatbot lead form":WS([hdr,["a@x.com","1-Dec-2026","",""],row("l16@x.com")]),
      "Meta Leads":WS([hdr,["a@x.com","1-Dec-2026","",""],row("gone@x.com")])}
class SH:
    def open_by_key(s,k): return s
    def worksheet(s,t): return tabs[t]
mod("app.sheets",_client=lambda:SH())
pd=lambda s:(lambda x:x)(d.datetime.strptime(s[:11],"%d-%b-%Y").date()) if s[:1].isdigit() and "-" in s[:11] else None
mod("app.gtm",_digits=lambda s:"".join(c for c in str(s or "") if c.isdigit()),_hkey=lambda s:" ".join(str(s).lower().split()),_parse_date=pd,_swapped=lambda x:None)
import app; app.config,app.db=cfg,db
from app import source_status as S
for tt in tabs: S._AFTER[tt]=S._row_id("a@x.com","1-Dec-2026")
def ok(c,m): print(("PASS " if c else "FAIL ")+m)
import time
W,C,M=tabs["Website Leads"],tabs["WA Chatbot lead form"],tabs["Meta Leads"]
def D(i,stage,keys_email=None,phone=None,upd="2026-12-16 10:00:00",status="open"):
    return dict(id=i,stage_id=stage,status=status,update_time=upd,person_id={"email":[{"value":keys_email}] if keys_email else [],"phone":[{"value":phone}] if phone else []})
top=["a@x.com","1-Dec-2026","","",""]
def reset(w,c,m,dl,lds):
    for t,v in ((W,w),(C,c),(M,m)): t.v=[hdr,list(top)]+v; t.written.clear()
    deals[:]=dl; leads[:]=lds; store.clear(); S._deals.clear(); S._last.update(full=0.0,check=0.0,rows=0.0)
st=lambda t: [r[3] for r in t.v[2:]]
# same person on all three tabs: same email, then a new email with the same phone
reset([row("m@x.com",ph="+15550100001",date="d1"),row("new@gmail.com",ph="(555) 010-0001",date="d2")],[row("m@x.com",date="d3")],[row("M@X.com",date="d4")],
      [D(1,8,"m@x.com")],[])
r=S.mark_qualified(live=False); ok(r["marked"]==4 and not W.written,"preview: all four rows, nothing written")
S.mark_qualified()
ok(st(W)==["In Progress"]*2 and st(C)==["In Progress"] and st(M)==["In Progress"],"every tab, every form, also a new email with the same phone")
# re-engagement rows, several times
for n,d in enumerate(("r1","r2","r3")):
    W.v.append(row("m@x.com",date=d)); S._last.update(rows=0.0); S.mark_qualified()
ok(st(W)==["In Progress"]*5,"each re-engagement is marked, however many")
# picked up within 10 minutes without any deal change; not sooner
W.v.append(row("m@x.com",date="r4")); S._last.update(full=time.time(),check=time.time(),rows=time.time()); SEEN.clear(); deals_bak=list(deals); deals[:]=[]
S.mark_qualified(); a=st(W)[-1]
S._last.update(rows=time.time()-601); S.mark_qualified()
ok(a=="" and st(W)[-1]=="In Progress","a new form is marked at the next 10-minute look, deals unchanged")
# merged duplicate with a different email and no phone
reset([row("work@x.com",date="d1"),row("home@x.com",date="d2")],[],[],[D(2,6,"work@x.com")],
      [{"id":30,"email":"work@x.com","phone":"","status":"accepted"},{"id":31,"email":"home@x.com","phone":"","status":"duplicate","merged_into":30}])
S.mark_qualified(); ok(st(W)==["In Progress"]*2,"a merged duplicate with another email is marked too")
# typed values, rows above the start row, shared junk number
reset([row("p@x.com",st="Deal closed",date="d1"),row("q@x.com",ph="1234567890",date="d2"),row("r@x.com",ph="1234567890",date="d3"),row("s@x.com",ph="1234567890",date="d4"),row("t@x.com",ph="1234567890",date="d5")],[],[],
      [D(3,8,"p@x.com"),D(4,8,"q@x.com",phone="1234567890")],[])
W.v.insert(1,row("p@x.com",date="old")); S.mark_qualified()
ok(W.v[1][3]=="" and W.v[3][3]=="Deal closed","rows above the start row and typed values untouched")
ok([r[3] for r in W.v[4:]]==["In Progress","","",""],"a number shared by many emails ties nobody together "+str([r[3] for r in W.v[4:]]))
# stage moves
reset([row("m@x.com",date="d1")],[],[],[D(1,8,"m@x.com")],[])
S.mark_qualified(); deals[0].update(stage_id=22,update_time="2999-01-01 00:00:00"); S._last.update(rows=time.time()); S.mark_qualified()
ok(st(W)==["Dead lead"],"moved to Unqualified: rewritten at the next minute check")
ok(S.history()[0]["status"]=="Dead lead" and S.history()[0]["email"]=="m@x.com","history records the row")
