"""Preflight and score held-out documents without exporting their contents."""
import os
import sys
from pathlib import Path
import hashlib
from contextlib import contextmanager
from hashlib import sha256
from itertools import islice
import json
import socket
from time import perf_counter
import unicodedata
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
for var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[var] = "2"
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_DATASETS_OFFLINE="1",
                  HF_HUB_DISABLE_TELEMETRY="1", DO_NOT_TRACK="1")
import numpy as np
import psutil
import sklearn
from backend.detection import stats
CODE = Path(stats.__file__).resolve().parent
if os.getenv("SPYGLASS_BUILD"):
    stats.ART=Path(os.environ["SPYGLASS_BUILD"]).resolve()
from backend.detection.stats import ART, WORD, BANDS, band, batch_predict, config, english_supported

HERE = Path(__file__).resolve().parent
ROWS = Path(os.getenv("SPYGLASS_ROWS", HERE/"rows")).resolve()
CACHE = HERE / "cache"
SPLITS = ("train", "fit", "cal", "test", "audit")


def version_tag():
    return "-v"+config()["version"].split("-")[-1].removesuffix(".0")


@contextmanager
def offline():
    """Block Python socket connections and name resolution, without changing host networking."""
    attempts = []
    def deny(*args, **kwargs):
        attempts.append(1)
        raise AssertionError("Unexpected socket access while offline")
    with patch.object(socket.socket, "connect", deny), patch.object(socket.socket, "connect_ex", deny), \
         patch.object(socket, "getaddrinfo", deny), patch.object(socket.socket, "sendto", deny):
        yield
    if attempts:
        raise AssertionError("A network attempt was made and suppressed")


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inspect_splits(root=ROWS):
    """Detect duplicate normalized documents and shared source identifiers across splits."""
    owners, seen, splits = {}, set(), {}
    for split in SPLITS:
        path = root / (split + ".jsonl")
        groups = set()
        n = 0
        with path.open(encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                normalized = " ".join(unicodedata.normalize("NFKC", r["text"]).casefold().split())
                doc = sha256(normalized.encode("utf8")).hexdigest()
                group = r["group"]
                if not group or not normalized or doc in seen:
                    raise ValueError(f"Missing key or duplicate document in {split} at row {n+1}")
                for key in (group, doc):
                    owner = owners.setdefault(key, split)
                    if owner != split:
                        raise ValueError(f"Split overlap between {owner} and {split} at row {n+1}")
                groups.add(group)
                seen.add(doc)
                n += 1
        splits[split] = dict(rows=n, groups=len(groups), sha256=checksum(path))
    return splits


def environment():
    cfg=config()
    for file, digest in cfg["sha256"].items():
        if checksum(ART / file) != digest:
            raise ValueError("Unexpected statistical engine checksum")
    return dict(python=sys.version.split()[0], sklearn=sklearn.__version__, numpy=np.__version__,
                calibration_sha256=checksum(ART / "calibration.json"),
                source_hashes={p.name: checksum(p) for p in
                               (CODE/"features.py", CODE/"stats.py", CODE/"wave2.py", HERE/"score.py")})


def score_rows(stage, batch_size=256):
    if stage not in {"test", "audit"}:
        raise ValueError("Only held-out rows can be scored")
    with (ROWS/(stage+".jsonl")).open(encoding="utf-8") as f:
        n = 0
        while batch := list(islice(f, batch_size)):
            rows = list(map(json.loads, batch))
            if fold:=config().get("beemo"):
                rows=[r for r in rows if r["source"]!="BEEMO" or int(r["group"][:8],16)%5==fold["test_fold"]]
                if not rows: continue
            texts = [r["text"] for r in rows]
            probs = batch_predict(texts)[0]
            if (not np.isfinite(probs).all() or (probs>1).any() or (probs<0).any()
                    or (np.diff(probs, axis=1)>1e-10).any()):
                raise ValueError("Invalid nested score")
            for row, text, p in zip(rows,texts,probs):
                count = len(WORD.findall(text))
                english = english_supported(text)
                score, intensity = float(p[0]), float(p.mean())
                if not english or not count:
                    score=intensity=.5
                verdict = band(score, intensity, count, unsupported=not english)
                yield dict(stage=stage, words=count, eligible=count>=80 and english,
                           predicted=BANDS.index(verdict), score=score, intensity=intensity,
                           **{k:row.get(k) for k in ("label","level","domain","source","esl","scenario","generator")})
            n+=len(rows)
            if n%(batch_size*20)==0:
                print(stage, n, flush=True)


def prepare(reuse=False):
    with offline():
        env = environment()
        splits = inspect_splits()
        cfg = config()
        if cfg["fit_rows"] != splits["fit"]["rows"]:
            raise ValueError("Fit split does not match calibration")
        print("Verified split keys and checksums", {k:v["rows"] for k,v in splits.items()}, flush=True)
        CACHE.mkdir(parents=True,exist_ok=True)
        file = CACHE/("scores"+version_tag()+".jsonl")
        meta = CACHE/("manifest"+version_tag()+".json")
        if reuse and file.exists() and meta.exists():
            info = json.loads(meta.read_text(encoding="utf8"))
            if env==info["environment"] and splits==info["splits"] and info["scores_sha256"]==checksum(file):
                return info
        start = perf_counter()
        process = psutil.Process()
        peak = 0
        temp = file.with_suffix(".part")
        with temp.open("w",encoding="utf-8",newline="\n") as dest:
            for stage in ("test","audit"):
                for i,r in enumerate(score_rows(stage)):
                    dest.write(json.dumps(r,allow_nan=False)+"\n")
                    if i%256==0:
                        mem=process.memory_info()
                        peak=max(peak,getattr(mem,"peak_wset",mem.rss))
        elapsed = perf_counter()-start
        if environment()!=env:
            raise RuntimeError("Model or source changed during audit")
        temp.replace(file)
        info=dict(splits=splits,environment=env,scores_sha256=checksum(file),
                  seconds=round(elapsed,3),rss_mib=round(peak/1024**2,1),cpu_only=True,batch_size=256)
        meta.write_text(json.dumps(info,indent=2),encoding="utf8")
        print("Finished", elapsed, "seconds",flush=True)
        return info


if __name__=="__main__":
    prepare()
