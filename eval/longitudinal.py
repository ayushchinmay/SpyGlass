"""Check profile adaptation on fixed, disjoint reference and evaluation excerpts."""
import json
import os
from collections import defaultdict
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from statistics import mean

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from eval.score import ROWS, HERE, ART, checksum, offline, version_tag
from eval.metrics import rate
from backend import store, learning
from backend.detection import analyze
from backend.detection.stats import BANDS, config

CHECKPOINTS = (0,5,10,20)
POSITIVE = set(BANDS[1:4])


def collect():
    samples = defaultdict(list)
    with (ROWS/"audit.jsonl").open(encoding="utf8") as f:
        for line in f:
            row=json.loads(line)
            if row["label"]!="human": continue
            if row["source"]=="Gutenberg": key=row["domain"]
            elif row["source"]=="ELLIPSE": key="ELLIPSE"
            elif row["source"]=="Liang" and row["domain"]=="CS224N": key="CS224N"
            else: continue
            if len(samples[key])<40: samples[key].append(row["text"])
    if len(samples)!=7 or any(len(v)<40 for v in samples.values()):
        raise ValueError("Prepare all external audit cohorts for this study")
    return samples


def new_profile():
    return store.create(dict(name="Reference test",notes="",esl=False,whitelist=[]))["id"]


def measure(pid,holdout):
    result=[]
    for text in holdout:
        state=store.context(pid,text) if pid else None
        report=analyze(text,profile=state)
        result.append((report["score"],report["band"],report["voice_match"]))
    return result


def describe(probes):
    return dict(mean_score=mean(s for s,_,_ in probes),
                fpr_any=rate(sum(b in POSITIVE for _,b,_ in probes),len(probes)),
                fpr_generated=rate(sum(b==BANDS[3] for _,b,_ in probes),len(probes)),
                coverage=mean(b!=BANDS[4] for _,b,_ in probes))


def run_study():
    sources=collect()
    totals=defaultdict(list)
    history={}
    start=perf_counter()
    hashes={p.name:checksum(p) for p in ART.glob("*") if p.is_file()}
    for name,texts in sorted(sources.items()):
        refs,holdout=texts[:20],texts[20:]
        if set(map(learning.key,refs))&set(map(learning.key,holdout)):
            raise ValueError("Profile holdout overlap")
        pid=new_profile()
        history[name]={}
        n=0
        for target in CHECKPOINTS:
            while n<target:
                store.learn_event(pid,"sample",text=refs[n],label="human")
                n+=1
            probes=measure(pid if target else None,holdout)
            if target==0: baseline=probes
            if any(a[0]>b[0]+1e-10 for a,b in zip(probes,baseline)):
                raise AssertionError("Human reference raised a detection score")
            history[name][target]=describe(probes)
            if name.startswith("classic-"): totals[target].extend(probes)
    # Deliberately label known humans as AI, with both classes eligible for a tier-2 fit.
    refs=sources["CS224N"][:20]
    probes=sources["ELLIPSE"][20:]+sources["CS224N"][20:]
    base=measure(None,probes)
    pid=new_profile()
    for i,text in enumerate(refs):
        state=store.learn_event(pid,"feedback",text=text,label="ai" if i%2==0 else "human")
    altered=measure(pid,probes)
    if any(a[0]>b[0]+1e-10 for a,b in zip(altered,base)):
        raise AssertionError("Noisy labels raised a document score")
    store.learn_event(pid,"feedback",text=refs[0],label="human")
    store.learn_event(pid,"rollback")
    restored=measure(pid,probes)
    if restored!=altered: raise AssertionError("Rollback failed")
    store.learn_event(pid,"reset")
    if measure(pid,probes)!=base: raise AssertionError("Reset failed")
    if hashes!={p.name:checksum(p) for p in ART.glob("*") if p.is_file()}:
        raise AssertionError("Global model changed")
    return dict(version=config()["version"],hashes=hashes,seconds=round(perf_counter()-start,3),
                design="First 20 reference excerpts, next 20 fixed probes. Five single-book author proxies. ELLIPSE and CS224N are multi-author cohort stress tests only.",
                books={n:describe(rows) for n,rows in totals.items()},cohorts=history,
                noise=dict(base=describe(base),noisy=describe(altered),tier=state["tier"],
                           action=state["audit"][0]["action"],rollback_exact=True,reset_exact=True,
                           global_model_unchanged=True))


def main():
    previous=os.environ.get("SPYGLASS_DATA")
    try:
        with TemporaryDirectory() as tmp,offline():
            os.environ["SPYGLASS_DATA"]=tmp
            result=run_study()
    finally:
        if previous is None: os.environ.pop("SPYGLASS_DATA",None)
        else: os.environ["SPYGLASS_DATA"]=previous
    (HERE/"results").mkdir(exist_ok=True)
    (HERE/"results/longitudinal.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    (HERE/"results"/("longitudinal"+version_tag()+".json")).write_bytes((HERE/"results/longitudinal.json").read_bytes())
    print(result["books"],result["noise"])


if __name__=="__main__": main()
