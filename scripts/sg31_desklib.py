"""Offline SpyGlass 3.1 Desklib mining, LoRA and ordered scoring commands."""
from __future__ import annotations

import argparse
import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/sg31"
OUT = DATA / "desklib"
BASE = ROOT / "data/models/desklib"
SG3 = ROOT / "data/sg30"
TMP = OUT / "tmp"
TMP.mkdir(parents=True,exist_ok=True)
os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", HF_HOME=str(OUT / "hf"),
                  TEMP=str(TMP), TMP=str(TMP), TORCH_HOME=str(OUT / "torch"),
                  CUDA_CACHE_PATH=str(TMP / "cuda"), RAYON_NUM_THREADS="6")
sys.dont_write_bytecode = True
if "SG3_TORCH_SITE" in os.environ:
    spec = importlib.machinery.PathFinder.find_spec("torch", [os.environ["SG3_TORCH_SITE"]])
    if spec is None:
        raise RuntimeError("CUDA PyTorch wheel unavailable")
    lib = sys.modules["torch"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lib)

import numpy as np
import psutil
import torch

from sg31_desklib_model import ADAPTER, PINS, edge_windows, encode, load_detector, padded, predict, sha

torch.set_num_threads(6)
torch.backends.cuda.matmul.allow_tf32 = False
torch.backends.cudnn.allow_tf32 = False
GIB = 2**30
SEED = 31083


def write(path, obj):
    tmp = path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n",encoding="utf8")
    tmp.replace(path)


def gpu():
    free, total = torch.cuda.mem_get_info()
    limit = min(12*GIB,free-2.5*GIB)
    if limit < 5*GIB:
        raise RuntimeError("Insufficient free CUDA headroom")
    torch.cuda.set_per_process_memory_fraction(limit/total)
    print("CUDA", torch.__version__,torch.cuda.get_device_name(),"limit GiB", round(limit/GIB,2),flush=True)


def budget():
    peak = torch.cuda.max_memory_allocated()/GIB
    free = torch.cuda.mem_get_info()[0]/GIB
    rss = psutil.Process().memory_info().rss/GIB
    if peak>12 or free<2.5 or rss>16:
        raise RuntimeError(f"Memory limit: gpu={peak}, free={free}, rss={rss}")
    return dict(peak_gib=round(peak,2),free_gib=round(free,2),rss_gib=round(rss,2))


def default_path(name):
    return {"cal":SG3/"cal.jsonl", "test":SG3/"test.jsonl", "style":SG3/"strict/style.jsonl",
            "screens":SG3/"screens.json"}.get(name, DATA / f"{name}.jsonl")


def rows(path):
    with path.open(encoding="utf8") as f:
        value = json.load(f) if path.suffix == ".json" else list(map(json.loads,f))
    if not value or not all(isinstance(r["text"], str) for r in value):
        raise ValueError("Expected a nonempty partition with text")
    return value


def pilot(model, tok, data, batch):
    indices = np.linspace(0,len(data)-1,num=min(64,len(data)),dtype=int)
    subset = [data[i]["text"] for i in indices]
    # Warm up both dtypes outside the timer. Include actual mining-length examples.
    timings, reference = {}, {}
    for mode in ("fp32","bf16"):
        if mode == "bf16" and not torch.cuda.is_bf16_supported():
            break
        predict(model,tok,subset[:2],batch,mode=="bf16")
        torch.cuda.synchronize()
        t0 = time.perf_counter()
        pred = predict(model,tok,subset,batch,mode=="bf16")
        duration = time.perf_counter()-t0
        timings[mode] = dict(seconds=duration, documents_s=len(subset)/duration, **budget())
        reference[mode] = np.asarray([r["score"] for r in pred])
        print("Pilot",mode,timings[mode],flush=True)
    result = dict(n=len(subset),batch_size=batch, timing=timings, bf16_ok=False)
    if "bf16" in reference:
        delta = 100*np.abs(reference["fp32"]-reference["bf16"])
        result.update(mean_pp=float(delta.mean()),max_pp=float(delta.max()),
                      flips=int(np.sum((reference["fp32"]>=.5)!=(reference["bf16"]>=.5))),
                      bf16_ok=bool(delta.mean()<=.5 and delta.max()<=2.5))
    print("Pilot summary",result,flush=True)
    return result


def score(model, tok, path, name, data, batch, bf16=False):
    """Atomic, restartable chunks. Cache key covers input, checkpoint, precision and implementation."""
    adapter = OUT / "adapter.safetensors"
    provenance = dict(source_sha256=sha(path), base=PINS["model.safetensors"],
                      adapter=None if name=="mine" else sha(adapter), bf16=bf16, batch_size=batch,
                      implementation=sha(Path(__file__).with_name("sg31_desklib_model.py")),
                      cleaner=sha(Path(__file__).with_name("sg3_clean.py")))
    key = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
    cache = OUT / "cache" / key
    cache.mkdir(parents=True, exist_ok=True)
    target = OUT / f"{name}.jsonl"
    tmp = target.with_suffix(".tmp")
    t0 = time.perf_counter()
    count = windows = omitted = alerts = 0
    step = 256 if name=="mine" else 512
    with tmp.open("w",encoding="utf8",newline="\n") as f:
        for start in range(0,len(data),step):
            texts = [r["text"] for r in data[start:start+step]]
            chunk = cache / f"{start}.json"
            if chunk.exists():
                predictions = json.loads(chunk.read_text(encoding="utf8"))
            else:
                predictions = predict(model,tok,texts,batch,bf16,start=start)
                write(chunk, predictions)
            for i,(text,pred) in enumerate(zip(texts,predictions,strict=True),start):
                if pred["index"] != i or pred["text_sha256"] != hashlib.sha256(text.encode()).hexdigest():
                    raise ValueError("Reference order changed")
                f.write(json.dumps(pred,allow_nan=False)+"\n")
                count += 1
                windows += pred["windows"]
                omitted += int(pred["omitted"]>0)
                alerts += int(pred["score"]>=.5)
            status = budget()
            if count == len(data) or not start%2048:
                elapsed = time.perf_counter()-t0
                print(name,count,"/",len(data),round(elapsed,1),"s",round(count/elapsed,1),"docs/s",
                      status,flush=True)
    tmp.replace(target)
    summary = dict(**provenance,rows=count,windows=windows,omitted_documents=omitted,
                   alerts_at_half=alerts,sha256=sha(target),seconds=time.perf_counter()-t0,**budget())
    write(OUT / f"{name}.meta.json",summary)
    print(name,summary,flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["mine","train","resume","score","check"])
    parser.add_argument("names",nargs="*")
    parser.add_argument("--input",type=Path)
    parser.add_argument("--batch",type=int,default=16)
    parser.add_argument("--fp32",action="store_true")
    args = parser.parse_args()
    if args.action == "check":
        check()
        return
    if args.action != "score" and (args.names or args.input):
        parser.error("Only score accepts partition names and --input")
    torch.manual_seed(SEED)
    gpu()
    if args.action == "mine":
        path = DATA / "mine.jsonl"
        data = rows(path)
        if any(r["level"] != 0 for r in data):
            raise ValueError("Mining requires human negatives")
        model, tok = load_detector(BASE, device="cuda")
        report = pilot(model, tok, data, args.batch)
        write(OUT / "pilot.json",report)
        score(model, tok, path, "mine", data, args.batch, False)
    elif args.action in ("train","resume"):
        from sg31_desklib_train import train
        train(sys.modules[__name__],args.action=="resume")
    else:
        if not args.names or (args.input and len(args.names)!=1):
            parser.error("Specify one or more score partitions, or one partition and --input")
        model, tok = load_detector(BASE,OUT,"cuda")
        report = json.loads((OUT / "config.json").read_text())
        for name in args.names:
            if not name.isidentifier() or name in ("mine","train","valid","config","pilot"):
                raise ValueError("Reserved partition name")
            path = args.input or default_path(name)
            score(model,tok,path,name,rows(path),args.batch,report["bf16_ok"] and not args.fp32)


def check():
    """No GPU, model evaluation, input partitions or training involved."""
    from tokenizers import Tokenizer
    for name,digest in PINS.items():
        if sha(BASE / name)!=digest:
            raise ValueError("Snapshot hash changed for "+name)
    tok = Tokenizer.from_file(str(BASE/"tokenizer.json"))
    for n in (0,1,510,511,1020,1021):
        ids = list(range(n))
        chunks = list(edge_windows(ids))
        assert len(chunks)==1+int(n>510)
        assert chunks[0]==[1,*ids[:510],2] and chunks[-1]==[1,*ids[-510:],2]
        x,m = padded(chunks,"cpu")
        assert x.shape[1]<=512 and m.sum().item()==sum(map(len,chunks))
    assert tok.encode("hello world").ids == [1,12018,447,2]
    print("Model hashes, token boundaries and masked padding passed")


if __name__ == "__main__":
    main()
