"""Create source-grouped splits. No test labels or statistics enter fitting."""
import collections
import os
import contextlib
import csv
import hashlib
import json
from pathlib import Path
import re
import unicodedata

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/corpora"
DEST = Path(os.getenv("SPYGLASS_ROWS", ROOT / "eval/rows"))
SPLITS = ["train", "fit", "cal", "test", "audit"]

def canonical(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

def digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()

def records():
    for split in ["train", "validation", "test"]:
        for batch in pq.ParquetFile(SRC / (split+".parquet")).iter_batches(1024):
            for row in batch.to_pylist():
                text = row["text"]
                source = row["human_source_text"] or text
                group = digest(canonical(source))
                stage = ("fit" if int(group[:8],16)%2 else "cal") if split=="validation" else split
                label = {"HWT":"human","MIX":"assisted","MGT":"ai"}[row["multiclass_label"]]
                scenario = row["scenario"]
                if label=="assisted" and canonical(text)==canonical(source):
                    continue  # No visible edit
                level = 0 if label=="human" else 3 if label=="ai" else 1 if scenario.startswith("polish") else 2
                yield stage, group, text, label, level, "GRADTEX", row["domain"], None, scenario, row["generator_model"]
    if (SRC/"ellipse.csv").exists():
        with (SRC/"ellipse.csv").open(encoding="utf8", errors="replace",newline="") as f:
            for row in csv.DictReader(f):
                text = row["full_text"]
                group = digest(canonical(text))
                # Only these learner essays augment human operating point selection.
                yield ("cal" if int(group[:2],16)<128 else "audit"),group,text,"human",0,"ELLIPSE","essay",True,"human",None
    for path in sorted(SRC.glob("*_*.json")):
        cohort = path.stem.split("_")[0]
        if cohort not in {"TOEFL","CS224N","CollegeEssay","HewlettStudentEssay"}:
            continue
        polished = "polished" in path.name
        for i,item in enumerate(json.loads(path.read_text(encoding="utf8"))):
            yield "audit",digest(cohort+str(i)),item["document"],"assisted" if polished else "human",int(polished),"Liang",cohort,True if cohort=="TOEFL" else False if cohort=="HewlettStudentEssay" else None, "polish" if polished else "human",None
    for path in sorted(SRC.glob("classic-*.txt")):
        data=path.read_text(encoding="utf-8-sig")
        data=re.split(r"\*\*\* (?:START|END) OF [^\n]*",data,flags=re.I)
        if len(data)<3: raise ValueError(f"Unexpected Gutenberg format in {path.name}")
        words = data[1].split()
        for i in range(1200, min(len(words)-300, 31200), 600):
            yield "audit",digest(path.stem)," ".join(words[i:i+240]),"human",0,"Gutenberg",path.stem,None,"classic",None
    if (SRC/"beemo.parquet").exists():
        for row in pq.read_table(SRC/"beemo.parquet").to_pylist():
            for field,label,level in [("human_output","human",0),("human_edits","assisted",2),("model_output","ai",3)]:
                if not row[field] or len(row[field].split())<30: continue
                yield "audit",digest(row["prompt_id"]),row[field],label,level,"BEEMO",row["category"],None,field,row["model"]
    if (SRC/"apt.csv").exists():
        with (SRC/"apt.csv").open(encoding="utf8",newline="") as f:
            for row in csv.DictReader(f):
                if row["polish_type"] != "degree-based": continue
                degree = row["polishing_degree"]
                yield "audit",digest("apt"+row["id"]),row["generation"],"assisted",1 if "minor" in degree else 2,"APT-Eval",row["domain"],None,degree,row["polisher"]
    if (SRC/"raid.jsonl").exists():
        with (SRC/"raid.jsonl").open(encoding="utf8") as f:
            for line in f:
                row=json.loads(line)
                human = row["model"]=="human"
                yield "audit",digest(row["source_id"]),row["generation"],"human" if human else "ai",0 if human else 3,"RAID",row["domain"],None,row["attack"],row["model"]
    if os.getenv("SPYGLASS_BASELINE")!="1":
        from controls import controls
        yield from controls()

def main():
    DEST.mkdir(parents=True,exist_ok=True)
    owners,seen,counts,skips = {},set(),collections.Counter(),collections.Counter()
    with contextlib.ExitStack() as stack:
        files = {s:stack.enter_context((DEST/(s+".jsonl.part")).open("w",encoding="utf8",newline="\n")) for s in SPLITS}
        for stage,group,text,label,level,source,domain,esl,scenario,generator in records():
            if not text or len(text.split())<4: continue
            key = digest(canonical(text))
            if key in seen or any(owners.get(k,stage)!=stage for k in [key,group]):
                skips[stage]+=1
                continue
            seen.add(key)
            owners[group]=owners[key]=stage
            row=dict(text=text,group=group,source=source,domain=domain,esl=esl,scenario=scenario,label=label,level=level,generator=generator)
            files[stage].write(json.dumps(row,ensure_ascii=False)+"\n")
            counts[stage,source,label]+=1
    for stage in SPLITS:
        path=DEST/(stage+".jsonl")
        path.with_suffix(".jsonl.part").replace(path)
    print(*sorted(counts.items()),sep="\n")
    print("Dropped duplicate or conflicting rows",skips)
if __name__=="__main__":
    main()
