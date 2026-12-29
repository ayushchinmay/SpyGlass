"""Read evenly spaced blocks from the public, labeled RAID train split for a separate audit.
The official test split has no public labels. This is a convenience sample, never a leaderboard run.
"""
import csv
import io
import json
import re
import urllib.request
from pathlib import Path

SIZE = 11779491051
REVISION = "865cac74188466cb0c3b7574a10204007b57a459"
URL = f"https://huggingface.co/datasets/liamdugan/raid/resolve/{REVISION}/train.csv"
FIELD = "id adv_source_id source_id model decoding repetition_penalty attack domain title prompt generation".split()
ROOT = Path(__file__).resolve().parents[1] / "data/corpora"
START = re.compile(rb"(?m)^[0-9a-f-]{36},[0-9a-f-]{36},[0-9a-f-]{36},")
def main():
    ROOT.mkdir(parents=True,exist_ok=True)
    seen=set()
    with (ROOT/"raid.jsonl.part").open("w",encoding="utf8") as f:
        for i in range(24):
            offset = SIZE*i//24
            req = urllib.request.Request(URL,headers={"Range":f"bytes={offset}-{offset+262143}"})
            with urllib.request.urlopen(req,timeout=40) as r:
                if r.status!=206 or not r.getheader("Content-Range","").startswith(f"bytes {offset}-"):
                    raise ValueError("Server did not honor the byte range")
                data = r.read(262144)
            starts = [m.start() for m in START.finditer(data)]
            count = 0
            for l,h in zip(starts,starts[1:]):
                row = next(csv.reader(io.StringIO(data[l:h].decode("utf8"))))
                if len(row)!=len(FIELD): continue
                record = dict(zip(FIELD,row))
                if record["source_id"] in seen: continue
                seen.add(record["source_id"])
                f.write(json.dumps(record)+"\n")
                count+=1
                if count==40: break
            print(i,count,flush=True)
    (ROOT/"raid.jsonl.part").replace(ROOT/"raid.jsonl")
if __name__=="__main__":
    main()
