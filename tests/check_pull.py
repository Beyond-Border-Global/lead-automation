import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import sys,types,hashlib,datetime as d
def mod(n,**k):
    m=types.ModuleType(n); m.__dict__.update(k); sys.modules[n]=m; return m
leads=[]
db=mod("app.db",list_leads=lambda *a:leads,get_lead=lambda i:next((dict(l) for l in leads if l["id"]==i),None),
       update_lead=lambda i,**k:next(l for l in leads if l["id"]==i).update(k))
cfg=mod("app.config",PIPEDRIVE_AFTER_LEAD_ID=1920)
def pd(s):
    for f,n in (("%d-%b-%Y",11),("%m/%d/%Y",10)):
        try: return d.datetime.strptime(s[:n].strip(),f).date()
        except ValueError: pass
mod("app.gtm",_digits=lambda s:"".join(c for c in str(s or "") if c.isdigit()),_parse_date=pd,_swapped=lambda x:None)
rid=lambda e,x:hashlib.sha256(f"{e.strip().lower()}|{x.strip()}".encode()).hexdigest()[:16]
mod("app.source_status",_row_id=rid)
mod("app.pipeline"); mod("app.pipeline.linkedin",canonical_linkedin=lambda u:u)
import app; app.config,app.db=cfg,db
from app import returning as R, dedupe as D
R._HANDOVER={"Website Leads":rid("a@x.com","11-Dec-2026")}
def ok(c,m): print(("PASS " if c else "FAIL ")+m)
rows=[["old@x.com","1-Dec-2026"],["A@x.com","11-Dec-2026"],["lee@x.com","12-Dec-2026"]]
ok(R.start_index(rows,lambda r:r[0])==1 and R.start_index(rows[2:],lambda r:r[0]) is None,"start row found, or none")
def L(i,e,ch,date,**k): return dict(id=i,email=e,channel=ch,lead_date=date,phone="",name="",status="review",pushed=0,linkedin="",**k)
leads[:]=[L(1891,"pat@x.com","Website","8-Dec-2026"),L(2000,"in@x.com","Website","12-Dec-2026"),L(2001,"up@x.com","Website","12-Dec-2026",merged_from=[2002])]
cur=R.current_leads()
ok(not R.already_in(cur,"pat@x.com","","Website","11-Dec-2026"),"old pre-handover lead doesn't block a new form")
ok(not R.already_in(cur,"lee@x.com","","WhatsApp","12/12/2026 22:11:08"),"unknown person comes in")
ok(R.already_in(cur,"In@x.com","","Website","12-Dec-2026"),"same channel, same day already held: not pulled again")
ok(R.already_in(cur,"up@x.com","","WhatsApp","12/12/2026 9:00:00"),"merged lead, same day: not pulled again")
ok(not R.already_in(cur,"in@x.com","","WhatsApp","12/12/2026 9:00:00"),"another channel, not merged yet: comes in")
leads.append(L(2100,"pat@x.com","Website","11-Dec-2026")); leads[-1]["status"]="queued"
D.check_new(2100)
g={l["id"]:l for l in leads}
ok(g[2100]["status"]=="queued" and g[1891]["status"]=="duplicate" and g[1891]["merged_into"]==2100,"old hidden lead folds into the new one")
leads.append(L(2101,"in@x.com","WhatsApp","12-Dec-2026")); D.check_new(2101)
ok({l["id"]:l for l in leads}[2101]["merged_into"]==2000,"current leads merge as before")
