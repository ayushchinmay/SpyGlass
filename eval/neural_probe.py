"""Paired FP32 Desklib diagnostic. CPU, first 512 tokens, no remote code or raw text output."""
import os
os.environ.update(SPYGLASS_DEVICE="cpu", SPYGLASS_INT8="0", SPYGLASS_THREADS="6")
import sys
import json
import hashlib
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.detection.neural.catalog import SNAPSHOTS, model_root
from backend.detection.neural.runtime import resident
from backend.detection.stats import WORD, english_supported
from eval.score import checksum, offline, inspect_splits


def cases():
    for part in ("cal", "test","audit"):
        groups = {}
        with (ROOT/"eval/rows"/(part+".jsonl")).open(encoding="utf8") as source:
            for line in source:
                row = json.loads(line)
                if part == "audit":
                    if row["source"] != "BEEMO" or int(row["group"][:8],16)%5 not in (3,4) or row["level"]:
                        continue
                    bucket = "response_cal" if int(row["group"][:8],16)%5 == 3 else "response_test"
                elif part == "cal":
                    if row["source"]!="GRADTEX" or row["level"]:
                        continue
                    bucket = "cal"
                else:
                    bucket = ["human","light","substantial",row["scenario"]][row["level"]]
                text = row["text"]
                if len(WORD.findall(text)) >= 80 and english_supported(text):
                    key = hashlib.sha256(("spyglass-fp32-v1"+text).encode()).hexdigest()
                    groups.setdefault(bucket,[]).append((key,text))
        for name,items in sorted(groups.items()):
            n = 120 if name in ("cal","human","response_cal","response_test") else 40
            for key,text in sorted(items)[:n]:
                yield name,key,text


def main():
    expected = json.loads((ROOT/"eval/results/benchmark-v2.2.json").read_text(encoding="utf8"))
    if inspect_splits()!=expected["run"]["splits"]:
        raise ValueError("Unexpected splits")
    if checksum(model_root()/"desklib"/"model.safetensors")!=SNAPSHOTS["desklib"].sha256:
        raise ValueError("Unexpected weights")
    results=ROOT/"eval/cache/desklib-512-fp32-v1.jsonl"
    results.parent.mkdir(parents=True,exist_ok=True)
    done=set()
    if results.exists():
        done={json.loads(x)["key"] for x in results.read_text().splitlines()}
    start=time.monotonic()
    count=0
    with resident("desklib") as (device,models), results.open("a",encoding="utf8") as out:
        net,tok=models[0]
        if device!="cpu" or str(next(net.parameters()).dtype)!="torch.float32":
            raise RuntimeError("Expected CPU FP32")
        for group,key,text in cases():
            if key in done:
                continue
            batch=tok(text,return_tensors="pt",max_length=512,truncation=True,return_token_type_ids=False)
            hidden=net.model(**batch).last_hidden_state.mean(1)
            value=net.classifier(hidden).sigmoid().item()
            print(json.dumps(dict(key=key,group=group,value=value,tokens=batch.input_ids.size(1)),allow_nan=False),file=out,flush=True)
            count+=1
            if count%40==0 or count==1:
                print(group,count,round(time.monotonic()-start,1),"seconds",flush=True)


if __name__=="__main__":
    with offline():
        main()
