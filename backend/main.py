"""SpyGlass loopback API and the self-contained dashboard."""
from __future__ import annotations
import asyncio
from contextlib import asynccontextmanager
import json
import re
import httpx
from typing import Annotated,Literal
from urllib.parse import urlsplit
from fastapi import FastAPI, HTTPException, UploadFile, Request, Query
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field,ConfigDict,field_validator
from starlette.concurrency import run_in_threadpool,iterate_in_threadpool
from . import ROOT, store, rewrite, thesaurus
from .detection import neural
from .detection.stats import config,parameters
from .detection.scan import events
from .imports import MAX_FILE,MAX_TEXT,parse

@asynccontextmanager
async def lifecycle(app):
    parameters()
    config()
    app.state.compute=asyncio.Lock()
    yield
    neural.release()

app=FastAPI(title="SpyGlass",version="1.0",lifespan=lifecycle,docs_url=None,redoc_url=None,openapi_url=None)
app.state.compute=asyncio.Lock()
LOCAL={"localhost","127.0.0.1","::1","testserver"}

@app.middleware("http")
async def local(request:Request,call_next):
    host=request.headers.get("host","").lower()
    origin=request.headers.get("origin")
    try:
        if urlsplit("//"+host).hostname not in LOCAL or "@" in host:
            return JSONResponse({"detail":"Loopback hosts only."},400)
        if (origin and origin not in ("http://"+host,"https://"+host)) or request.headers.get("sec-fetch-site")=="cross-site":
            return JSONResponse({"detail":"Same-origin access only."},403)
        if int(request.headers.get("content-length","0"))>MAX_FILE+65536:
            return JSONResponse({"detail":"Upload limit exceeded."},413)
    except ValueError:
        return JSONResponse({"detail":"Invalid request."},400)
    response=await call_next(request)
    response.headers.update({"Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
        "Referrer-Policy":"no-referrer","X-Content-Type-Options":"nosniff","Cache-Control":"no-store"})
    return response

class Model(BaseModel):
    model_config=ConfigDict(extra="forbid")

class Passage(Model):
    text:str=Field(min_length=1,max_length=MAX_TEXT)
    @field_validator("text")
    @classmethod
    def readable(cls,v):
        if not v.strip() or "\x00" in v: raise ValueError("Paste some text first.")
        return v

class Document(Passage):
    profile_id:str|None=None

class Draft(Document):
    title:str=Field(default="",max_length=180)

class Scan(Draft):
    context:str=Field(default="",max_length=MAX_TEXT)
    engines:list[str]=Field(default_factory=list,max_length=10)
    save:bool=False
    @field_validator("engines")
    @classmethod
    def model_ids(cls,v):
        if set(v)-set(neural.ENGINES): raise ValueError("Unknown diagnostic engine.")
        return v

class Options(Model):
    contractions:bool=False
    casual:bool=False
    region:Literal["US","UK","keep"]="keep"
    relaxed:bool=False

class Advice(Document):
    options:Options=Field(default_factory=Options)

class Rewrite(Document):
    style:Literal["creative","technical","concise","academic","conversational"]
    provider:Literal["ollama","llamacpp","rules"]="ollama"
    model:str|None=Field(None,max_length=160)
    port:int|None=Field(None,ge=1024,le=65535)
    phrase:bool=False

class Settings(Model):
    name:str=Field(default="",max_length=80)
    notes:str=Field(default="",max_length=3000)
    esl:bool=False
    whitelist:list[Annotated[str,Field(min_length=1,max_length=100)]]=Field(default_factory=list,max_length=200)

class Reference(Passage):
    label:Literal["human","ai"]
    tag:str=Field(default="",max_length=100)

class Feedback(Reference):
    profile_id:str
    label:Literal["human","ai","assisted","skip"]
    scope:Literal["document","line"]="document"

class Download(Model):
    id:str

class ConnectionTest(Model):
    provider:Literal["ollama","llamacpp"]
    model:str=Field(min_length=1,max_length=160)
    port:int=Field(ge=1024,le=65535)

def offsets(text,records):
    if text.isascii(): return
    index=[0]
    for c in text: index.append(index[-1]+1+(ord(c)>65535))
    for row in records:
        row.update(start=index[row["start"]],end=index[row["end"]])

def encode(msg):
    return "data: "+json.dumps(msg,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n\n"

def get_profile_data(req):
    try: return store.context(req.profile_id,req.text)
    except HTTPException: raise

def voice(req):
    ctx=get_profile_data(req)
    return ctx["voice"] if ctx else {}

async def run_scan(req):
    state=await run_in_threadpool(get_profile_data,req)
    source=events(req.text,req.context,state,req.engines)
    async def generate():
        async for event in iterate_in_threadpool(source):
            if event["type"]=="result":
                result=event["result"]
                offsets(req.text,result["lines"])
                if req.save: await run_in_threadpool(store.save,req.text,req.title,req.profile_id,result)
            yield event
    if req.engines:
        async with app.state.compute:
            async for event in generate(): yield event
    else:
        async for event in generate(): yield event

@app.post("/api/analyze")
async def analyze(req:Scan):
    try:
        async for event in run_scan(req):
            if event["type"]=="result": return event["result"]
    except ValueError as exc: raise HTTPException(422,str(exc)) from exc

@app.post("/api/analyze/stream")
async def analyze_stream(req:Scan):
    async def stream():
        try:
            async for event in run_scan(req): yield encode(event)
        except HTTPException as exc: yield encode(dict(type="error",message=exc.detail))
        except ValueError as exc: yield encode(dict(type="error",message=str(exc)))
        except Exception: yield encode(dict(type="error",message="Local analysis failed. Check your model files."))
    return StreamingResponse(stream(),media_type="text/event-stream")

@app.get("/api/models/status")
def status():
    return dict(models=neural.status(),offline=True,version=config()["version"])

async def _installed(client:httpx.AsyncClient,ollama:bool):
    """Read a bounded public model list. Never use server-supplied addresses."""
    url="http://127.0.0.1:11434/api/tags" if ollama else "http://127.0.0.1:8080/v1/models"
    try:
        async with asyncio.timeout(4):
            async with client.stream("GET",url) as response:
                if response.status_code!=200: return []
                raw=bytearray()
                async for chunk in response.aiter_bytes():
                    raw.extend(chunk)
                    if len(raw)>2_000_000: return []
            records=json.loads(raw).get("models" if ollama else "data")
            if not isinstance(records,list): return []
            found={}
            for row in records:
                if not isinstance(row,dict) or row.get("remote_host") or row.get("remote_model"): continue
                name=(row.get("name") or row.get("model")) if ollama else row.get("id")
                if (isinstance(name,str) and len(name)<=160 and ".." not in name and "cloud" not in name.lower()
                        and not re.search(r"(?:^|[/_.:-])(?:embedding|embed|embeddings|rerank|reranker)(?:$|[/_.:-])", name, re.I)
                        and re.fullmatch(r"[\w.-]+(?:/[\w.-]+){0,2}(?::[\w.+-]+)?",name,re.ASCII)):
                    found[name]=None
                    if len(found)>=512: break
            return list(found)
    except (httpx.HTTPError,TimeoutError,ValueError,AttributeError,RecursionError):
        return []

@app.get("/api/models/installed")
async def installed_models():
    # Discovery is separate from automatic model status checks. The selected
    # model still has to pass the paraphraser's local-weight preflight.
    async with httpx.AsyncClient(trust_env=False,follow_redirects=False,timeout=3) as client:
        ollama,llamacpp=await asyncio.gather(_installed(client,True),_installed(client,False))
        return {"ollama":ollama,"llamacpp":llamacpp}

@app.post("/api/models/test")
async def test_connection(req:ConnectionTest):
    try:
        return {"context":await rewrite.check_connection(req.provider, req.model, req.port)}
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc

@app.post("/api/models/download")
def model_command(req:Download):
    if req.id not in neural.ENGINES: raise HTTPException(404,"Unknown model.")
    if req.id=="modernbert": return {"command":"","message":"Supply a validated ModernBERT classifier. See docs/MODELS.md."}
    msg="Run separately during online setup. The dashboard cannot access the Internet."
    if req.id=="editlens": msg+=" Accept the noncommercial terms on Hugging Face first."
    return {"command":f"python scripts/models.py {req.id}","message":msg}

@app.post("/api/import")
async def import_file(file:UploadFile):
    try: return await run_in_threadpool(parse,file.filename or "",await file.read(MAX_FILE+1))
    except ValueError as exc: raise HTTPException(422,str(exc)) from exc
    finally: await file.close()

@app.get("/api/thesaurus")
def synonyms(q:Annotated[str,Query(min_length=1,max_length=300)]):
    return thesaurus.lookup(q)

@app.post("/api/humanize/suggest")
def suggestions(req:Advice):
    items=rewrite.suggest(req.text,req.options.model_dump(),voice(req))
    offsets(req.text,items)
    return {"suggestions":items}

@app.post("/api/paraphrase/stream")
async def rephrase(req:Rewrite):
    traits=await run_in_threadpool(voice,req)
    async def stream():
        try:
            async with app.state.compute:
                if req.provider!="rules": await run_in_threadpool(neural.release)
                async for delta in rewrite.paraphrase(req.text,req.style,req.provider,req.model,req.port,req.phrase,traits):
                    yield encode(dict(type="token",text=delta))
            yield encode(dict(type="done",provider=req.provider))
        except ValueError as exc: yield encode(dict(type="error",message=str(exc)))
        except Exception: yield encode(dict(type="error",message="Local generation failed. Check server settings."))
    return StreamingResponse(stream(),media_type="text/event-stream")

@app.get("/api/history")
def history():
    with store.db() as c:
        return {"items":[dict(row) for row in c.execute("SELECT id,title,words,score,band,created_at,profile_id FROM history ORDER BY rowid DESC")]}

@app.post("/api/history")
def save(req:Draft):
    return store.save(req.text,req.title,req.profile_id)

@app.get("/api/history/{ident}")
def reopen(ident:str):
    with store.db() as c:
        row=c.execute("SELECT id,title,text,profile_id,result FROM history WHERE id=?",(ident,)).fetchone()
        if not row: raise HTTPException(404,"Saved item not found.")
        return {**row,"result":json.loads(row["result"]) if row["result"] else None}

@app.delete("/api/history/{ident}")
def delete_item(ident:str):
    with store.db(True) as c:
        c.execute("DELETE FROM history WHERE id=?",(ident,))
    return {"ok":True}

@app.get("/api/profiles")
def profiles():
    with store.db() as c:
        return {"profiles":[store.profile(c,r["id"]) for r in c.execute("SELECT id FROM profiles ORDER BY name")]}

@app.post("/api/profiles")
def create_profile(req:Settings):
    if not req.name.strip(): raise HTTPException(422,"Name the profile.")
    return store.create(req.model_dump())

@app.patch("/api/profiles/{pid}")
def change_profile(pid:str,req:Settings):
    if "name" in req.model_fields_set and not req.name.strip(): raise HTTPException(422,"Name the profile.")
    return store.patch(pid,req.model_dump(exclude_unset=True))

@app.get("/api/profiles/{pid}")
def get_profile(pid:str):
    with store.db() as c: return store.profile(c,pid)

@app.delete("/api/profiles/{pid}")
def delete_profile(pid:str):
    with store.db(True) as c:
        c.execute("DELETE FROM profiles WHERE id=?",(pid,))
    return {"ok":True}

@app.post("/api/profiles/{pid}/samples")
def sample(pid:str,req:Reference):
    return store.learn_event(pid,"reference",**req.model_dump())

@app.post("/api/feedback")
def feedback(req:Feedback):
    return store.learn_event(req.profile_id,"verify",**req.model_dump(exclude={"profile_id"}))

@app.post("/api/profiles/{pid}/reset")
def reset(pid:str):
    return store.learn_event(pid,"reset")

@app.post("/api/profiles/{pid}/rollback")
def rollback(pid:str):
    return store.learn_event(pid,"rollback")

@app.post("/api/profiles/{pid}/adapter")
def adapter(pid:str):
    return store.train_adapter(pid)

app.mount("/",StaticFiles(directory=ROOT/"frontend/dist",html=True,check_dir=False),name="dashboard")
