"""Filter cross-split quotations before fitting or evaluation.

Index non-overlapping 20-word blocks from all earlier splits. Probe every rolling
20-word substring of each later document. Any identical run of >=39 normalized
whitespace-delimited words necessarily contains one such indexed block. Drop
all members of an affected source family. No text or individual hashes exported.
"""
from collections import Counter
import json
import hashlib
import os
import unicodedata
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]
def terms(text):
    return unicodedata.normalize("NFKC",text).casefold().split()

def hashes(words,stride):
    for position in range(0,len(words)-19,stride):
        yield hashlib.blake2b(" ".join(words[position:position+20]).encode("utf8"),digest_size=16).digest()

def guard(source,dest):
    if source.resolve()==dest.resolve(): raise ValueError("Use a separate output folder.")
    dest.mkdir(exist_ok=True,parents=True)
    previous=set()
    report={}
    for name in ("train","fit","cal","test","audit"):
        rejected=set()
        f=source/(name+".jsonl")
        if previous:
            with f.open(encoding="utf8") as rows:
                for line in rows:
                    row=json.loads(line)
                    if any(k in previous for k in hashes(terms(row["text"]),1)):
                        rejected.add(row["group"])
        dest_file=dest/(name+".jsonl")
        dropped=Counter()
        kept=0
        with f.open(encoding="utf8") as rows,dest_file.with_suffix(".part").open("w",encoding="utf8",newline="\n") as out:
            for line in rows:
                row=json.loads(line)
                if row["group"] in rejected:
                    dropped[row["source"]]+=1
                    continue
                previous.update(hashes(terms(row["text"]),20))
                out.write(line)
                kept+=1
        dest_file.with_suffix(".part").replace(dest_file)
        report[name]=dict(kept=kept,excluded=dict(dropped),excluded_groups=len(rejected))
        print(name,report[name],flush=True)
    (dest/"filter.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    guard(args.source,args.destination)
