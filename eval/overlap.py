"""Secondary sensitivity check for repeated passages across data splits.

This is a reproducible spot check of three anchors, not an exhaustive plagiarism
audit. Persist only aggregate counts. Score the same model on a filtered subset
without changing weights or thresholds.
"""
from collections import Counter,defaultdict
import hashlib
import json
import sys
from pathlib import Path
import unicodedata

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from eval.score import CACHE, HERE, ROWS, SPLITS, checksum, version_tag
from eval.metrics import summary


def signatures(text,span=40):
    words=unicodedata.normalize("NFKC",text).casefold().split()
    length=len(words)
    if length<span: return set()
    positions={0,(length-span)//2,length-span}
    return {hashlib.sha256(" ".join(words[p:p+span]).encode("utf8")).digest() for p in positions}


def inspect(directory):
    by_stage={}
    seen=defaultdict(set)
    excluded=defaultdict(set)
    names=defaultdict(Counter)
    for stage in SPLITS:
        current=set()
        rows=0
        eligible=0
        shared=defaultdict(set)
        docs=Counter()
        groups=defaultdict(set)
        with (directory/(stage+".jsonl")).open(encoding="utf8") as f:
            for index,line in enumerate(f):
                rows+=1
                record=json.loads(line)
                sig=signatures(record["text"])
                if not sig: continue
                eligible+=1
                current.update(sig)
                earlier=defaultdict(set)
                for key in sig:
                    for prior in seen.get(key,()):
                        earlier[prior].add(key)
                if earlier:
                    excluded[stage].add(index)
                    names[stage][record["source"]]+=1
                for prior,keys in earlier.items():
                    shared[prior].update(keys)
                    docs[prior]+=1
                    groups[prior].add(record["group"])
        for key in current:
            seen[key].add(stage)
        by_stage[stage]=dict(rows=rows,eligible=eligible,overlap_rows=len(excluded[stage]),by_source=dict(names[stage]),
                             by_earlier={s:dict(unique_shared_fragments=len(shared[s]),affected_rows=docs[s],
                                                affected_source_groups=len(groups[s])) for s in by_stage})
    return by_stage,excluded


def evaluate(directory,tag):
    meta=json.loads((CACHE/("manifest"+tag+".json")).read_text(encoding="utf8"))
    for stage,entry in meta["splits"].items():
        if checksum(directory/(stage+".jsonl"))!=entry["sha256"]:
            raise ValueError("Row set changed since scoring")
    path=CACHE/("scores"+tag+".jsonl")
    if checksum(path)!=meta["scores_sha256"]: raise ValueError("Score cache mismatch")
    benchmark=json.loads((HERE/"results"/("benchmark"+tag+".json")).read_text(encoding="utf8"))
    if benchmark["run"]["scores_sha256"]!=meta["scores_sha256"]: raise ValueError("Run mismatch")
    splits,excluded=inspect(directory)
    remaining=[]
    i=0
    with path.open(encoding="utf8") as f:
        for line in f:
            row=json.loads(line)
            if row["stage"]!="test": continue
            if i not in excluded["test"]: remaining.append(row)
            i+=1
    if i!=splits["test"]["rows"]: raise ValueError("Missing test scores")
    no_overlap=summary(remaining,benchmark["thresholds"])
    result=dict(version=benchmark["version"],
                method="NFKC casefold and collapse whitespace. Compare the first, middle and last 40-word anchors of each document against all such anchors in earlier splits. Count later rows once per prior split and once overall. Shorter documents are unchecked. Boilerplate or quoted language can produce shared spans. Other positions or paraphrases can go undetected.",
                splits=splits,filtered_test=no_overlap,
                sensitivity="Same frozen model and thresholds. Exclude only matching test rows. This does not undo any shared fragments between train, fit and calibration.",
                test_delta={k:no_overlap[k]-benchmark["test"][k] for k in ("macro_f1","ece_10","brier","coverage","auc_any")})
    (HERE/"results"/("overlap"+tag+".json")).write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print("Overlap by split",splits)
    print("Filtered test minus full test",result["test_delta"])


if __name__=="__main__":
    evaluate(ROWS,version_tag())
