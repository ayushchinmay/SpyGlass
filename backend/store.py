"""Per-installation SQLite storage. Never persist a transient scan or a skipped label."""
from contextlib import contextmanager
from datetime import datetime,timezone
import json
import sqlite3
from uuid import uuid4
from fastapi import HTTPException

from . import data_dir, learning, adapter
from .detection.features import WORD

def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

@contextmanager
def db(write=False):
    root=data_dir()
    root.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(root/"spyglass.sqlite3",timeout=10)
    conn.row_factory=sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA secure_delete=ON")
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS profiles(
             id TEXT PRIMARY KEY, name TEXT NOT NULL, notes TEXT, esl INTEGER, whitelist TEXT);
            CREATE TABLE IF NOT EXISTS feedback(
             pid TEXT REFERENCES profiles(id) ON DELETE CASCADE,
             seq INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, scope TEXT, label TEXT, tag TEXT,
             text TEXT, facts TEXT, active INTEGER DEFAULT 1);
            CREATE INDEX IF NOT EXISTS by_profile ON feedback(pid,active,seq);
            CREATE TABLE IF NOT EXISTS audit(
             pid TEXT REFERENCES profiles(id) ON DELETE CASCADE, version INTEGER,
             action TEXT, created_at TEXT, count INTEGER, metrics TEXT, PRIMARY KEY(pid,version));
            CREATE TABLE IF NOT EXISTS history(
             id TEXT PRIMARY KEY,title TEXT, text TEXT,profile_id TEXT REFERENCES profiles(id) ON DELETE SET NULL,
             result TEXT,words INTEGER,score REAL,band TEXT,created_at TEXT);
        """)
        if write: conn.execute("BEGIN IMMEDIATE")
        yield conn
        if write: conn.commit()
    finally:
        conn.close()

def metadata(c,pid):
    row=c.execute("SELECT * FROM profiles WHERE id=?",(pid,)).fetchone()
    if not row: raise HTTPException(404,"Profile not found.")
    p=dict(row)
    p.update(whitelist=json.loads(p["whitelist"]),esl=bool(p["esl"]))
    return p

def examples(c,pid,exclude=None):
    events=c.execute("""SELECT key,text,label,facts FROM feedback WHERE seq IN (
           SELECT max(seq) FROM feedback WHERE pid=? AND active=1 AND scope='document' GROUP BY key)
           ORDER BY seq""",(pid,))
    result=[]
    for r in events:
        if r["key"]==exclude:continue
        facts=json.loads(r["facts"])
        if facts.get("version")!=learning.config()["version"]:
            facts=learning.example(r["text"])
        result.append(dict(key=r["key"],text=r["text"],label=r["label"],**facts))
    return result

def active_adapter(c,pid,refs):
    row=c.execute("SELECT facts FROM feedback WHERE pid=? AND scope='adapter' AND active=1 ORDER BY seq DESC LIMIT 1",(pid,)).fetchone()
    if not row: return None
    fit=json.loads(row["facts"])
    return fit if fit["identity"]==adapter.fingerprint(refs) else None

def context(pid,text):
    if not pid: return None
    with db() as c:
        p=metadata(c,pid)
        refs=examples(c,pid,learning.key(text))
        fit=active_adapter(c,pid,refs)
    if fit:
        refs=sorted(refs,key=lambda r:r["key"])[(len(refs)+4)//5:]
    state=learning.learn(refs)
    if fit:
        state.update(adapter=fit["factors"],calibration=None,tier=3)
    state["voice"]=learning.voice(state,p,text)
    return state

def profile(c,pid):
    p=metadata(c,pid)
    refs=examples(c,pid)
    state=learning.learn(refs)
    if active_adapter(c,pid,refs): state["tier"]=3
    audit=[]
    for row in c.execute("SELECT * FROM audit WHERE pid=? ORDER BY version DESC LIMIT 100",(pid,)):
        item=dict(row)
        item.pop("pid")
        metrics=json.loads(item.pop("metrics"))
        for mode in ("before","after"):
            for name in ("brier","fpr"):
                k=name+"_"+mode
                item[k]=metrics.get(k)
        audit.append(item)
    for label in ("human","assisted","ai"):
        p[label]=sum(r["label"]==label for r in refs)
    return {**p,"audit":audit,"count":len(refs),"version":audit[0]["version"] if audit else 0,"tier":state["tier"]}

def create(data):
    pid=uuid4().hex
    with db(True) as c:
        c.execute("INSERT INTO profiles VALUES (?,?,?,?,?)",(pid,data["name"],data["notes"],data["esl"],json.dumps(data["whitelist"])))
        return profile(c,pid)

def patch(pid,changes):
    with db(True) as c:
        p=metadata(c,pid)
        p.update(changes)
        c.execute("UPDATE profiles SET name=?,notes=?,esl=?,whitelist=? WHERE id=?",
                  (p["name"],p["notes"],p["esl"],json.dumps(p["whitelist"]),pid))
        return profile(c,pid)

def learn_event(pid,action,text="",label=None,scope="document",tag=""):
    with db(True) as c:
        metadata(c,pid)
        if action=="reset":
            c.execute("DELETE FROM feedback WHERE pid=?",(pid,))
        elif action=="rollback":
            row=c.execute("SELECT max(seq) FROM feedback WHERE pid=? AND active=1",(pid,)).fetchone()
            if not row[0]: raise HTTPException(409,"No learning changes to undo.")
            c.execute("UPDATE feedback SET active=0 WHERE seq=?",(row[0],))
        elif label=="skip":
            return profile(c,pid)
        else:
            k=learning.key(text)
            previous=c.execute("SELECT label,tag FROM feedback WHERE pid=? AND key=? AND scope=? AND active=1 ORDER BY seq DESC LIMIT 1",(pid,k,scope)).fetchone()
            if previous and previous["label"]==label and previous["tag"]==tag: return profile(c,pid)
            facts=learning.example(text) if scope=="document" else {}
            c.execute("INSERT INTO feedback(pid,key,scope,label,tag,text,facts) VALUES(?,?,?,?,?,?,?)",
                      (pid,k,scope,label,tag,text,json.dumps(facts)))
            action=f"{label.capitalize()} {scope}"+(f" · {tag}" if tag else "")
        refs=examples(c,pid)
        state=learning.learn(refs)
        if "accepted" in state: action+= " · fit accepted" if state["accepted"] else " · fit rejected"
        version=c.execute("SELECT COALESCE(max(version),0)+1 FROM audit WHERE pid=?",(pid,)).fetchone()[0]
        c.execute("INSERT INTO audit VALUES(?,?,?,?,?,?)",(pid,version,action,now(),len(refs),json.dumps(state["metrics"])))
        return profile(c,pid)

def train_adapter(pid):
    with db() as c:
        metadata(c,pid)
        refs=examples(c,pid)
    try: fit=adapter.train(refs)
    except ValueError as exc: raise HTTPException(409,str(exc)) from exc
    with db(True) as c:
        metadata(c,pid)
        if adapter.fingerprint(examples(c,pid))!=fit["identity"]:
            raise HTTPException(409,"Profile changed during training. No adapter applied.")
        if fit["accepted"]:
            c.execute("INSERT INTO feedback(pid,key,scope,label,tag,text,facts) VALUES(?,?,?,?,?,?,?)",
                      (pid,fit["identity"],"adapter","adapter","","",json.dumps(fit)))
        before,after=fit["checks"]["profile"]
        metrics=dict(brier_before=before["brier"],brier_after=after["brier"],fpr_before=before["fpr"],fpr_after=after["fpr"])
        action="Rank-one adapter accepted" if fit["accepted"] else "Adapter rejected by holdout checks"
        version=c.execute("SELECT COALESCE(max(version),0)+1 FROM audit WHERE pid=?",(pid,)).fetchone()[0]
        c.execute("INSERT INTO audit VALUES(?,?,?,?,?,?)",(pid,version,action,now(),len(refs),json.dumps(metrics)))
    return {"message":action,"checks":fit["checks"]}

def save(text,title,pid,result=None):
    ident=result["id"] if result else uuid4().hex
    title=title.strip() or text.strip().splitlines()[0][:70] or "Untitled"
    with db(True) as c:
        if pid: metadata(c,pid)
        c.execute("INSERT INTO history VALUES(?,?,?,?,?,?,?,?,?)",
            (ident,title,text,pid,json.dumps(result,ensure_ascii=False) if result else None,len(WORD.findall(text)),
             result.get("involvement",result["score"]) if result else None,result["band"] if result else None,now()))
    return {"id":ident}
