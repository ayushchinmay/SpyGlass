"""Measure in-process default scan latency. Optional --neural checks installed CPU models."""
import argparse
from itertools import islice
import json
import os
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from eval.score import HERE, ROWS, offline, version_tag
from backend.detection.scan import events
from backend.detection.features import WORD
from backend.detection import neural
from backend.detection.stats import config
from backend import learning
import numpy as np
import psutil


def quantiles(a):
    return dict(zip(["p50","p95","max"],np.round(np.percentile(a,[50,95,100]),3).tolist()))


def measure(text,engines=(),profile=None):
    start=perf_counter()
    first=None
    for event in events(text,engines=engines,profile=profile):
        if event["type"]=="engine" and first is None:
            first=(perf_counter()-start)*1000
        elif event["type"]=="result":
            return first,(perf_counter()-start)*1000,event["result"]
    raise RuntimeError("Scan did not complete")


def memory():
    m=psutil.Process().memory_info()
    return round(getattr(m,"peak_wset",m.rss)/(1024**2),2)


def study(extra):
    with (ROWS/"test.jsonl").open(encoding="utf8") as f:
        texts=[json.loads(line)["text"] for line in islice(f,1100)]
    cold,finish,_=measure(texts[0])
    results=dict(version=config()["version"],unit="ms",device="cpu",accelerator_allocations="No GPU runtime requested",
                 cold=dict(first=cold,finish=finish,words=len(WORD.findall(texts[0]))),default={})
    for lo,hi in [(1,79),(80,149),(150,299),(300,2000)]:
        firsts,ends=[],[]
        for text in texts:
            if not lo<=len(WORD.findall(text))<=hi: continue
            first,done,report=measure(text)
            firsts.append(first)
            ends.append(done)
            if len(ends)>=40: break
        results["default"][f"{lo}-{hi}"]=dict(n=len(ends),first=quantiles(firsts),finish=quantiles(ends))
    results["default_peak_rss_mib"]=memory()
    if extra:
        installed={m["id"] for m in neural.status() if m["installed"]}
        engines=[k for k in ("style","luar","desklib","fastdetect","binoculars") if k in installed]
        if not engines: raise ValueError("No installed optional models")
        ref=texts[0]
        state=learning.learn([dict(key=learning.key(ref),label="human",text=ref,**learning.example(ref))])
        text=next(t for t in texts[1:] if 90<=len(WORD.findall(t))<=115)
        previous=measure(text,profile=state)[2]
        first,finish,report=measure(text,engines,state)
        scores={r["id"]:r["score"] for r in report["engines"] if r["id"] in engines}
        if set(scores)!=set(engines): raise RuntimeError(report["warnings"])
        if report["score"]!=previous["score"]: raise AssertionError("Diagnostic altered the core score")
        if "fastdetect" in engines:
            assert np.isclose(sum(report["ranks"]),1.)
            assert any(line["tokens"] and line["curvature"] is not None for line in report["lines"])
        results["optional"]=dict(cold_load=True,n=1,words=report["words"],engines=engines,
                                  first=first,finish=finish,peak_rss_mib=memory(),
                                  diagnostics_left_base_unchanged=True)
        neural.release()
    return results


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--neural",action="store_true",help="Also time installed optional diagnostics on one 90-115 word text.")
    args=parser.parse_args()
    os.environ["SPYGLASS_DEVICE"]="cpu"
    with offline():
        result=study(args.neural)
    (HERE/"results").mkdir(exist_ok=True)
    suffix="-neural" if args.neural else ""
    (HERE/"results"/("latency"+suffix+".json")).write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    (HERE/"results"/("latency"+suffix+version_tag()+".json")).write_bytes((HERE/"results"/("latency"+suffix+".json")).read_bytes())
    print(json.dumps(result,indent=2))
