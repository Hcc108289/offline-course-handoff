"""SQLite-authoritative state; the single file effect uses a durable intent."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

DAG = {"roster": (), "inventory": (), "report": ("roster","inventory"),
       "review": ("report",), "export": ("review",)}
CAP = 1024 * 1024
SCHEMA = "prometheus.course-input.v1"
PACKAGE = "prometheus.course-package.v1"
WORKER = re.compile(r"[A-Za-z0-9_-]{1,32}")


class Blocked(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise Blocked(reason)


def canonical(value):
    return (json.dumps(value,ensure_ascii=False,separators=(",",":"),sort_keys=True)+"\n").encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(data):
    def pairs(items):
        result=dict(items)
        require(len(result)==len(items),"duplicate JSON key")
        return result
    def bad(_):
        raise Blocked("invalid JSON number")
    return json.loads(data.decode("utf-8-sig"),object_pairs_hook=pairs,parse_constant=bad)


def read_regular(path,limit=CAP):
    meta=path.lstat()
    require(stat.S_ISREG(meta.st_mode) and not getattr(meta,"st_file_attributes",0)&0x400
            and meta.st_size <= limit,"unsafe file or size")
    with path.open("rb") as handle:
        b=handle.read(limit+1)
    require(len(b)==meta.st_size,"file size changed")
    return b


def inputs(path):
    b=read_regular(path)
    d=load(b)
    require(isinstance(d,dict) and set(d)=={"schema","roster","lessons"}
            and d["schema"]==SCHEMA,"invalid course input")
    for k,field in (("roster","name"),("lessons","title")):
        seq=d[k]
        require(isinstance(seq,list) and len(seq)<=1000,"invalid or too many records")
        ids=set()
        for row in seq:
            require(isinstance(row,dict) and set(row)=={"id",field}
                    and all(isinstance(v,str) and len(v)<=512 and "\0" not in v for v in row.values())
                    and bool(row["id"]) and row["id"] not in ids,"invalid or duplicate record")
            ids.add(row["id"])
    canonical(d)
    return d,sha(b)


def make_tasks():
    return {t:{"status":"WAITING","digest":None,"value":None,"worker":None,"lease":None,
               "reused":False} for t in DAG if t!="export"}


@contextmanager
def connection(root,new=False):
    if new:
        db=sqlite3.connect(root/"state.sqlite",timeout=5)
    else:
        path=root/"state.sqlite"
        require(stat.S_ISREG(path.lstat().st_mode),"invalid workspace database")
        db=sqlite3.connect(path.resolve().as_uri()+"?mode=rw",uri=True,timeout=5)
    try:
        with db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db
    finally:
        db.close()


def read_state(db):
    row=db.execute("SELECT state FROM current WHERE id=1").fetchone()
    require(row is not None,"missing workspace state")
    return load(row[0])


def store(db,s,action,detail=None):
    old=db.execute("SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
    prev=old[0] if old else "0"*64
    state=canonical(s)
    event=canonical({"action":action,"detail":detail,"prior_hash":prev,
                     "state_sha256":sha(state),"revision":s["revision"]})
    db.execute("INSERT INTO events (value,event_hash) VALUES (?,?)",(event,sha(event)))
    db.execute("INSERT INTO current VALUES (1,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state",(state,))


def init(source,root,budget,workers):
    d,h=inputs(source)
    require(1<=budget<=10000 and 1<=workers<=6,"invalid budget or worker slots")
    root.mkdir(mode=0o700)
    s={"revision":1,"input":d,"input_sha256":h,"budget_remaining":budget,"budget_total":budget,
       "workers":workers,"paused":False,"attempt":0,"tasks":make_tasks(),"export":{"status":"WAITING"}}
    with connection(root,True) as db:
        for ddl in ("CREATE TABLE current (id INTEGER PRIMARY KEY,state BLOB NOT NULL)",
                    "CREATE TABLE events (seq INTEGER PRIMARY KEY,value BLOB NOT NULL,event_hash TEXT NOT NULL)",
                    "CREATE TABLE history (revision INTEGER PRIMARY KEY,state BLOB NOT NULL,state_sha256 TEXT NOT NULL)"):
            db.execute(ddl)
        store(db,s,"INIT")
    return status(s)


def ready(s,t):
    if t=="export":
        return s["tasks"]["review"]["status"]=="ACCEPTED"
    return s["tasks"][t]["status"]=="WAITING" and all(
        s["tasks"][u]["status"]=="ACCEPTED" for u in DAG[t])


def status(s):
    rows=[]
    for t,deps in DAG.items():
        if t=="export":
            rows.append({"id":t,"status":s["export"]["status"],"deps":deps,"cost":0,
                         "digest":s["export"].get("digest"),"worker":None,"reused":False})
        else:
            v=s["tasks"][t]
            rows.append({"id":t,"status":"READY" if ready(s,t) else v["status"],"deps":deps,
                         "cost":1,"worker":v["worker"],"digest":v["digest"],"reused":v["reused"]})
    return {"revision":s["revision"],"budget_remaining":s["budget_remaining"],"workers":s["workers"],
            "paused":s["paused"],"tasks":rows,"export":s["export"]["status"],"attempts":s["attempt"]}


def view(s,t):
    d=s["input"]
    if t=="roster":
        return d["roster"]
    if t=="inventory":
        return d["lessons"]
    expected={"schema":PACKAGE,"roster":d["roster"],"lessons":d["lessons"]}
    if t=="report":
        return {"schema":PACKAGE,"roster":s["tasks"]["roster"]["value"],
                "lessons":s["tasks"]["inventory"]["value"]}
    require(s["tasks"]["report"]["value"]==expected,"course review failed")
    return expected


def charge(s):
    require(s["budget_remaining"]>0,"budget exhausted")
    s["budget_remaining"]-=1
    s["attempt"]+=1


def target(root,s):
    return root/("export-v"+str(s["revision"]))/"course-package.json"


def found(root,s):
    p=target(root,s)
    if not p.parent.exists() and not p.parent.is_symlink():
        return "MISSING"
    info=p.parent.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info,"st_file_attributes",0)&0x400:
        return "CONFLICT"
    if not p.exists() and not p.is_symlink():
        return "MISSING"
    try:
        got=read_regular(p,8*CAP)
    except (Blocked,OSError):
        return "CONFLICT"
    return "MATCH" if sha(got)==s["export"].get("digest") else "CONFLICT"


def save_file(p,data):
    p.parent.mkdir(mode=0o700)
    with p.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def run_export(root,interrupt):
    with connection(root) as db:
        s=read_state(db)
        e=s["export"]
        require(not s["paused"] and e["status"]=="APPROVED" and ready(s,"export")
                and e["digest"]==s["tasks"]["review"]["digest"],"export not approved or is already unresolved")
        rev=s["revision"]
        require(found(root,s)=="MISSING","existing export path requires manual review")
        e["status"]="UNKNOWN"
        store(db,s,"EXPORT_INTENT",e["digest"])
    if interrupt=="before":
        return {"status":"UNKNOWN","effect":"NOT_ATTEMPTED_IN_SIMULATION","revision":rev}
    # The committed intent precedes I/O. A second process can't cancel/revise while
    # this writer holds its transaction; crashed or partial files stay unresolved.
    with connection(root) as db:
        s=read_state(db)
        require(s["revision"]==rev and s["export"]["status"]=="UNKNOWN","export intent is no longer active")
        save_file(target(root,s),canonical(s["tasks"]["review"]["value"]))
        if interrupt=="after":
            return {"status":"UNKNOWN","effect":"POSSIBLY_WRITTEN","revision":rev}
        require(found(root,s)=="MATCH","export receipt differs")
        s["export"]["status"]="COMPLETED"
        store(db,s,"EXPORT_COMPLETED",s["export"]["digest"])
        return {"status":"COMPLETED","digest":s["export"]["digest"],"revision":rev}


def audit(root,db,s):
    prev="0"*64
    states={}
    laststate=None
    count=0
    for v,h in db.execute("SELECT value,event_hash FROM events ORDER BY seq"):
        event=load(v)
        require(sha(v)==h and event["prior_hash"]==prev,"event chain mismatch")
        prev=h
        laststate=event["state_sha256"]
        states[event["revision"]]=laststate
        count+=1
    require(laststate==sha(canonical(s)),"current state mismatch")
    allrevs=[]
    for rev,val,dig in db.execute("SELECT revision,state,state_sha256 FROM history ORDER BY revision"):
        old=load(val)
        require(states.get(rev)==dig==sha(val) and old["revision"]==rev,"history mismatch")
        allrevs.append(old)
    require([a["revision"] for a in allrevs]==list(range(1,s["revision"])),"revision history incomplete")
    for row in [*allrevs,s]:
        require(row["budget_remaining"]+row["attempt"]==row["budget_total"],"budget accounting mismatch")
        for t,v in row["tasks"].items():
            if v["status"]=="ACCEPTED":
                require(v["value"]==view(row,t) and v["digest"]==sha(canonical(v["value"])),
                        "accepted task failed replay")
        if row["export"]["status"]=="COMPLETED":
            require(found(root,row)=="MATCH","exported artifact missing or changed")
    return {"verified":True,"events":count,"revisions":len(allrevs)+1,
            "effect":found(root,s) if s["export"]["status"]=="UNKNOWN" else s["export"]["status"]}


def operate(root,action,worker=None,task=None,token=None,source=None):
    with connection(root) as db:
        s=read_state(db)
        ts=s["tasks"]
        e=s["export"]
        detail=None
        if action=="status":
            return status(s)
        if action=="verify":
            return audit(root,db,s)
        if worker is not None:
            require(WORKER.fullmatch(worker),"invalid worker")
        if action=="claim":
            require(task in ts and not s["paused"] and ready(s,task),"task not ready")
            active=[v["worker"] for v in ts.values() if v["status"]=="CLAIMED"]
            require(len(active)<s["workers"] and worker not in active,"worker slot unavailable")
            charge(s)
            lease=f'{s["revision"]}:{s["attempt"]}:{worker}'
            ts[task].update(status="CLAIMED",lease=lease,worker=worker)
            detail={"task":task,"worker":worker}
        elif action=="finish":
            require(task in ts and ts[task]["status"]=="CLAIMED"
                    and ts[task]["worker"]==worker and ts[task]["lease"]==token,"stale or incompatible lease")
            v=view(s,task)
            ts[task].update(status="ACCEPTED",value=v,digest=sha(canonical(v)),lease=None,worker=None)
            detail={"task":task,"worker":worker}
        elif action=="offline":
            pending=[t for t,v in ts.items() if v["status"]=="CLAIMED" and v["worker"]==worker]
            require(bool(pending),"worker has no open lease")
            for t in pending:
                ts[t].update(status="WAITING",lease=None,worker=None)
            detail={"worker":worker,"released":pending}
        elif action in ("pause","resume"):
            require(s["paused"]!=(action=="pause"),"requested pause state already active")
            s["paused"]=action=="pause"
        elif action=="revise":
            require(e["status"]!="UNKNOWN" and s["revision"]<32,"unresolved export or revision cap")
            new,h=inputs(source)
            require(new!=s["input"],"goal unchanged")
            previous=canonical(s)
            db.execute("INSERT INTO history VALUES (?,?,?)",(s["revision"],previous,sha(previous)))
            result=make_tasks()
            for t,k in (("roster","roster"),("inventory","lessons")):
                if ts[t]["status"]=="ACCEPTED" and s["input"][k]==new[k]:
                    result[t]={**ts[t],"reused":True}
            s.update(input=new,input_sha256=h,revision=s["revision"]+1,tasks=result,export={"status":"WAITING"})
            detail={"reused":[t for t,v in result.items() if v["reused"]]}
        elif action=="approve":
            require(e["status"]=="WAITING" and ready(s,"export"),"not ready for approval")
            e.update(status="APPROVED",digest=ts["review"]["digest"])
            detail={"digest":e["digest"]}
        elif action=="cancel-export":
            require(e["status"]=="APPROVED" or (e["status"]=="UNKNOWN" and found(root,s)=="MISSING"),
                    "cannot abandon unknown existing effect")
            e["status"]="CANCELLED"
        elif action=="reconcile":
            require(e["status"]=="UNKNOWN","no unresolved intent")
            observed=found(root,s)
            if observed=="MATCH":
                e["status"]="COMPLETED"
            detail={"observed":observed}
        else:
            raise Blocked("unsupported transition")
        store(db,s,action,detail)
        if action=="claim":
            return {"task":task,"worker":worker,"token":lease,"revision":s["revision"]}
        return {**status(s),"transition":action,"detail":detail}
