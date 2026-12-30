# SpyGlass API v1

The hosted GitHub Pages edition calls local TypeScript functions and a Web Worker directly. Its route names are internal dispatch keys. It makes no HTTP calls to these endpoints. The following HTTP contract is for the optional Python research edition.

Loopback at http://127.0.0.1:8715. JSON unless stated. Browser and server use relative routes on the same origin. Errors carry a detail string or standard 422. All text ranges are **UTF-16 code unit offsets**, zero-based, end exclusive in original unnormalized text. Python internals use code points. Server converts spans on the wire. All scores from 0 to 1, never percentages. IDs are strings. Text limit 60,000 code points. English.

## Scan

POST /api/analyze/stream with {text,profile_id?:string|null,context?:string,engines?:string[],save?:boolean,title?:string}. Default save false. POST /api/analyze returns the final JSON directly. Extra engines are opt-in. SSE always uses one data line containing JSON and two newlines per event, no event field. Messages are {type:"progress",message}, {type:"engine",engine:Engine}, {type:"result",result:Result} or {type:"error",message}. Stream closes on result/error.

    Engine = {id:string,name:string,score:number|null,weight:number,contribution:number,detail:string,raw?:number|null}
    Tier = "Low"|"Medium"|"High"
    Band = "Human Written"|"Lightly AI-Assisted"|"Moderately AI-Assisted"|"AI-Generated"|"Inconclusive"
    Result = {id:string,score:number,intensity:number,band:Band,confidence:Tier,calibrated:boolean,
      words:number,lines:Line[],engines:Engine[],warnings:string[],elapsed_ms:number,
      voice_match:number|null,disagreement:number,intercept:number,thresholds:{"0.05":number,"0.02":number,"0.005":number},
      conformal:null|{labels:string[],alpha:number,n:number},histogram:number[],baseline:number[],ranks:number[]|null,version:string}
    Line = {index:number,start:number,end:number,text:string,words:number,score:number,confidence:Tier,
      band:Band,short:boolean,excluded:boolean,voice_match:number|null,drift:number,reasons:string[],
      curvature:number|null,disagreement:number,tokens?:{text:string,surprisal:number,rank:number}[]}

Histogram and human baseline are fractions of sentences for 1–9,10–19,20–29,30–39,40+ words. Ranks are fractions for 1–10,11–100,101–1000,1001+. Null means unavailable. Zero weights mean diagnostic only. Scores represent estimated involvement on the reference mix. The line model was evaluated on synthetic, same-domain joins of human and generated prose. Its contextual scores have no validated interpretation as real-world sentence probabilities. Show uncertainty and warnings. GET /api/models/status returns {models:[{id,name,installed:boolean,description,license,size_mb:number}],offline:true,version:string}. POST /api/models/download {id} returns {command,message} for CLI setup only. No runtime downloads.

## Editing

* GET /api/thesaurus?q=word%20or%20phrase returns {query,groups:[{pos,tone,words:[{word,overused:boolean}]}],source:string}.
* POST /api/humanize/suggest {text,profile_id?,options?:{contractions?:boolean,casual?:boolean,region?:"US"|"UK"|"keep",relaxed?:boolean}} returns {suggestions:[{start,end,original,replacement:string|null,reason,category}]}. Null is writing advice. Empty string deletes.
* POST /api/models/test {provider:"ollama"|"llamacpp",model:string,port:number} checks loopback metadata only via /api/show or /props and returns {context:number}. This endpoint rejects extra fields, including manuscript text.
* POST /api/paraphrase/stream {text,profile_id?,style:"creative"|"concise"|"technical"|"academic"|"conversational",provider?:"ollama"|"llamacpp"|"rules",model?:string,port?:number,phrase?:boolean} streams {type:"token",text} then {type:"done",provider} or {type:"error",message}. Default ollama qwen3.5:4b port 11434, llama.cpp 8080. Rules explicitly labeled limited. Rescan candidate with save false.
* POST /api/import multipart field file returns {text,title}. TXT, MD, DOCX, PDF.

## History and profiles

* GET /api/history returns {items:[{id,title,words,score:number|null,band:string|null,created_at,profile_id:string|null}]}. POST /api/history {text,title?,profile_id?} saves draft, returns {id}. GET /api/history/{id} returns {id,title,text,profile_id,result:Result|null}. DELETE /api/history/{id} returns {ok:true}.
* GET /api/profiles returns {profiles:Profile[]}. POST /api/profiles {name,notes?:string,esl?:boolean,whitelist?:string[]} returns Profile. PATCH /api/profiles/{id} same fields optional. GET /api/profiles/{id} returns Profile. DELETE /api/profiles/{id} returns {ok:true}.
* POST /api/profiles/{id}/samples {text,label:"human"|"ai",tag?:string} returns Profile. POST /api/feedback {profile_id,text,label:"human"|"assisted"|"ai"|"skip",scope?:"document"|"line",tag?:string} returns Profile. Supply exact text of line or document. Only verified documents affect model fitting.
* POST /api/profiles/{id}/reset clears feedback and references, retains settings. POST /api/profiles/{id}/rollback reverts the last learning change. Both return Profile. POST /api/profiles/{id}/adapter returns {message} or 409 if insufficient checks. No auto-training.

    Profile = {id,name,notes,esl:boolean,whitelist:string[],human:number,ai:number,assisted:number,
      count:number,version:number,tier:number,audit:[{version:number,action,created_at,count:number,
      brier_before:number|null,brier_after:number|null,fpr_before:number|null,fpr_after:number|null}]}

## Internal interfaces

Project-root imports. Main owns FastAPI routes, SQLite, profile learning, UTF-16, scripts/setup_offline.py, scripts/start.ps1, supervised training and score aggregation. Paths rooted at SPYGLASS_DATA or project/data. No runtime network except loopback generation.

* backend.detection.neural provides status() -> list of model dicts per above, evaluate(texts:list[str], engines:list[str]) -> iterator of {id,name,values:list[float],detail,raw?:list[float],tokens?:list[list[{text,surprisal,rank,start,end}]],curvatures?:list[float],error?:str}. One output per requested model, one value per input window, token offsets Python. embed(texts:list[str], engine:str="style") -> list[list[float]]. release() frees cache. scripts/models.py installs selected IDs via CLI. IDs desklib, editlens, binoculars, fastdetect, style, luar, modernbert. Explicit failures, no downloads in backend.
* backend.rewrite exports suggest(text,options,voice) -> list of suggestion dicts with Python offsets, async generator paraphrase(text,style,provider,model,port,phrase,voice) yielding plain text strings. voice = {notes:str,whitelist:list[str],traits:list[str],snippets:list[str]}. backend.thesaurus exports lookup(q) -> response dict. scripts/dictionaries.py builds indexes under data. Root handles HTTP and conversion.
* backend.detection exports analyze(text,context="",profile=None,engines=None) -> Result with Python offsets, no DB. backend.main:app for tests. eval/rows/{train,fit,cal,test,audit}.jsonl containing {text,label:"human"|"assisted"|"ai",group,source,domain,esl:bool|null,level?:int,scenario?:str}. Root prepares rows. eval/run_benchmark.py and tests/ belong to evaluation. Use isolated SPYGLASS_DATA for writes. Bundled statistical model in backend/detection/artifacts, independent of user data.
