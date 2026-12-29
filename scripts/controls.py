"""Second, broader reference mix. Assign families before seeing any scores."""
from collections import defaultdict
from pathlib import Path
import json
import re
import pyarrow.parquet as pq

from prepare_rows import digest, canonical, SRC

def partition(group):
    value=int(group[:8],16)%100
    return "train" if value<55 else "fit" if value<70 else "cal" if value<85 else "audit"

def controls():
    # Do not use Gutenberg #158 and #244 here. They share authors with the first audit.
    booksets={"train":[98,1400,730,174,120,768,1260,345,76,5200,1998,2600,1399],
              "fit":[3207,1200,35,36],"cal":[2500,4300,4217,2707],"audit":[64317,23,215,45]}
    for stage,books in booksets.items():
        for book in books:
            body=(SRC/f"book-{book}.txt").read_text(encoding="utf8")
            prose=re.split(r"\*\*\* (?:START|END) OF [^\n]*",body,flags=re.I)[1]
            words=prose.split()
            for i in range(1700,min(len(words)-400,56700),370):
                n=120+i%210
                text=" ".join(words[i:i+n])
                yield stage,digest("book-"+str(book)),text,"human",0,"Books-2",str(book),None,"human",None
    for split in ("train","test"):
        for r in pq.read_table(SRC/f"essay-{split}.parquet").to_pylist():
            group=digest("essay-"+r["filename"])
            stage = "audit" if split=="test" else partition(group)
            lab=r["label"]
            if stage!="audit" and lab not in (6,int(group[8:10],16)%6,(3+int(group[8:10],16))%6): continue
            yield stage,group,r["text"],"human" if lab==6 else "ai",0 if lab==6 else 3,"Ghostbuster","essay",None,"human" if lab==6 else "generated",str(lab)
    papers={}
    for r in pq.read_table(SRC/"academic-human.parquet").to_pylist():
        group=digest("paper-"+r["paper_id"])
        papers[r["id"]]=(group,r["discipline"])
        yield partition(group),group,r["text"],"human",0,"SciDet",r["discipline"],None,"human",None
    chosen=set()
    for r in pq.read_table(SRC/"academic-ai.parquet").to_pylist():
        group,domain=papers[r["human_id"]]
        unique=r["human_id"],r["task"]
        if r["task"] not in ("topic","notes") or unique in chosen: continue
        chosen.add(unique)
        yield partition(group),group,r["text"],"ai",3,"SciDet",domain,None,r["task"],r["generator"]
    used=set()
    for split in ("train","validation"):
        # Keep at most one English human answer per conversation. Authors stay in one split.
        columns=["text","role","lang","synthetic","deleted","user_id","message_tree_id","review_result"]
        for r in pq.read_table(SRC/f"assistant-{split}.parquet",columns=columns).to_pylist():
            if r["lang"]!="en" or r["role"]!="assistant" or r["synthetic"] or r["deleted"] or not r["review_result"]: continue
            if not (80<=len(r["text"].split())<=800) or r["message_tree_id"] in used: continue
            group=digest("author-"+r["user_id"])
            used.add(r["message_tree_id"])
            yield partition(group),group,r["text"],"human",0,"OASST","conversation",None,"contributor",None
    # Audit only. Exclude Liang cohorts and Gutenberg already represented in other controls.
    for file in ("en_paired","en_hard"):
        for line in (SRC/(file+".jsonl")).read_text(encoding="utf8").splitlines():
            r=json.loads(line)
            if r["source"].startswith(("essay-","classics-")): continue
            group=digest("slopbench-"+r["source"]+"-"+r["id"].split("-")[-1])
            label=r["label"] if r["label"] in ("human","ai") else "assisted"
            level={"human":0,"ai":3,"assisted":2}[label]
            yield "audit",group,r["text"],label,level,"SlopBench" if file=="en_paired" else "SlopBench-Hard",r["source"],None,r["variant"],r["model"]
