"""Train and audit an independent five-family MAABench classifier on CPU.

Run scripts/fetch_maa.py first. The corpus and derived weights are noncommercial.
The default output lives outside the app bundle. No SpyGlass detector is fitted here.
"""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import sys
from time import perf_counter

for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[name] = "1"

import numpy as np
from joblib import parallel_backend
from scipy import sparse
from scipy.optimize import minimize_scalar
from scipy.special import log_softmax, softmax
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import confusion_matrix, f1_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.detection.features import vectorizer, WORD
from fetch_maa import FILES, REVISION

OUT = ROOT / "data" / "sg22" / "maa"
FAMILIES = ("gpt", "claude", "gemini", "mistral", "llama")
N = 1 << 18
BLOCK = 1024
SEED = 22179
START = perf_counter()


def note(message):
    print(f"[{perf_counter()-START:6.1f}s] {message}", flush=True)


def rows(name):
    file = ROOT / "data" / "corpora" / f"maabench_{name}.jsonl"
    with file.open("rb") as f:
        if __import__("hashlib").file_digest(f, "sha256").hexdigest() != FILES[name]:
            raise ValueError(f"Unexpected digest for {file.name}. Check the pinned revision.")
    with file.open(encoding="utf8") as f:
        for line in f:
            yield json.loads(line)


def key(text):
    return sha256(" ".join(text.casefold().split()).encode()).digest()


def encode(texts):
    return sparse.hstack([vectorizer(n).transform(texts) for n in ("words", "characters")], format="csr")


def batches(samples, n=2048):
    for i in range(0, len(samples), n):
        yield samples[i : i + n]


def fit(samples):
    chunks = []
    for i, batch in enumerate(batches(samples)):
        chunks.append(encode([r["text"] for r in batch]))
        if i % 10 == 0:
            note(f"Vectorized {min((i+1)*2048,len(samples)):,}/{len(samples):,} training texts")
    matrix = sparse.vstack(chunks, format="csr")
    del chunks
    labels = np.asarray([FAMILIES.index(r["source"]) for r in samples])
    note(f"Training five independent heads on {matrix.nnz:,} nonzero entries, two CPU threads")
    classifier = SGDClassifier(
        loss="log_loss", alpha=2e-6, max_iter=12, average=True, n_jobs=2, tol=None, random_state=SEED
    )
    with parallel_backend("threading", n_jobs=2):
        classifier.fit(matrix, labels)
    # Block-wise symmetric 8-bit quantization. Calibrate only after quantization.
    blocks = classifier.coef_.astype("<f4").reshape((5, 2, N // BLOCK, BLOCK))
    scales = np.maximum(1e-12, np.max(np.abs(blocks), axis=-1) / 127).astype("<f4")
    codes = np.rint(blocks / scales[..., None]).clip(-127, 127).astype(np.int8)
    return codes, scales, classifier.intercept_.astype("<f4")


def decode(codes, scales):
    return (codes * scales[..., None]).reshape(5, -1).T.copy()


def logits(texts, weights, offset):
    return np.vstack([encode(t) @ weights + offset for t in batches(texts)]).astype(np.float64)


def calibrate(scores, y):
    idx = np.arange(len(y))
    loss = lambda t: -log_softmax(scores / t, axis=1)[idx, y].mean()
    temperature = float(minimize_scalar(loss, method="bounded", bounds=(0.1, 5)).x)
    # Retain only high-margin family matches. Require positive absolute evidence
    # for that family as well as relative confidence among the five candidates.
    pred = scores.argmax(1)
    floors = [float(np.quantile(scores[(y == j) & (pred == j), j], 0.20)) for j in range(5)]
    return dict(temperature=temperature, floor=floors, confidence=0.8, margin=0.65)


def decisions(scores, meta):
    p = softmax(scores / meta["temperature"], axis=1)
    pred = p.argmax(1)
    top = p.max(1)
    gap = top - np.sort(p, axis=1)[:, -2]
    accept = (
        (top >= meta["confidence"])
        & (gap >= meta["margin"])
        & (scores.max(1) >= np.array(meta["floor"])[pred])
    )
    return p, pred, accept


def metrics(scores, labels, meta, eligible):
    p, pred, accept = decisions(scores, meta)
    accept &= np.array(eligible)
    result = dict(
        n=len(pred),
        eligible=sum(eligible),
        accepted=int(accept.sum()),
        coverage=float(accept.mean()),
        assigned=Counter(FAMILIES[i] for i in pred[accept]),
    )
    if labels is not None:
        ok = pred == labels
        result.update(
            accuracy=float(ok.mean()),
            macro_f1=float(f1_score(labels, pred, average="macro")),
            selective_accuracy=float(ok[accept].mean()) if accept.any() else None,
            confusion=confusion_matrix(labels, pred).tolist(),
        )
        bins = np.minimum(9, (10 * p.max(1)).astype(int))
        result["ece"] = float(
            sum(abs((ok[bins == i] - p.max(1)[bins == i]).sum()) for i in range(10)) / len(ok)
        )
    return result


def write_model(meta, codes, scales):
    raw = json.dumps(meta, separators=(",", ":"), allow_nan=False).encode("utf8")
    raw += b" " * (-len(raw) % 4)
    payload = raw + scales.tobytes() + codes.tobytes()
    path = OUT / "maa.bin"
    temp = path.with_suffix(".part")
    temp.write_bytes(b"MAA1" + struct.pack("<I", len(raw)) + sha256(payload).digest() + payload)
    temp.replace(path)
    return sha256(path.read_bytes()).hexdigest()


def read_model(path):
    data = path.read_bytes()
    if data[:4] != b"MAA1" or sha256(data[40:]).digest() != data[8:40]:
        raise ValueError("Invalid MAA1 artifact")
    size = struct.unpack_from("<I", data, 4)[0]
    meta = json.loads(data[40 : 40 + size])
    scales = np.frombuffer(data, dtype="<f4", count=5 * 2 * N // BLOCK, offset=40 + size).reshape(
        (5, 2, -1)
    )
    codes = np.frombuffer(data, dtype=np.int8, offset=40 + size + scales.nbytes).reshape(
        (5, 2, -1, BLOCK)
    )
    return meta, decode(codes, scales), np.array(meta["bias"], dtype=np.float32)


def controls():
    out = {"human": [], "assisted": [], "outside": []}
    seen = set()
    for source in ("test", "audit"):
        path = ROOT / "eval" / "rows" / f"{source}.jsonl"
        if not path.is_file():
            continue
        with path.open(encoding="utf8") as stream:
            for line in stream:
                r = json.loads(line)
                gen = str(r.get("generator", "")).lower()
                lab = r["label"]
                if lab == "ai":
                    if not any(w in gen for w in ("qwen", "deepseek", "gemma")):
                        continue
                    lab = "outside"
                if lab not in out or len(out[lab]) >= 3000:
                    continue
                text = r["text"]
                k = key(text)
                if k in seen or len(WORD.findall(text)) < 100:
                    continue
                seen.add(k)
                out[lab].append(text)
    return out


def run(evaluate_only):
    OUT.mkdir(exist_ok=True, parents=True)
    partitions = {name: [] for name in ("train", "val", "test")}
    for row in rows("id"):
        partitions[row["split"]].append(row)
    train = partitions["train"]
    train_seeds = {r["seed_id"] for r in train}
    train_hashes = {key(r["text"]) for r in train}
    val = partitions["val"]
    assert len(train) == 149760 and len(val) == 9990
    assert not train_seeds.intersection(r["seed_id"] for r in val)
    val = [r for r in val if key(r["text"]) not in train_hashes]
    path = OUT / "maa.bin"
    if not evaluate_only:
        codes, scales, bias = fit(train)
        weights = decode(codes, scales)
        note("Fitting temperature and abstention cutoffs on ID validation")
        scores = logits([r["text"] for r in val], weights, bias)
        targets = np.array([FAMILIES.index(r["source"]) for r in val])
        params = calibrate(scores, targets)
        meta = dict(
            families=FAMILIES,
            bias=bias.tolist(),
            revision=REVISION,
            license="CC BY-NC 4.0",
            dataset="ming9999/maabench",
            **params,
        )
        note(f"Wrote {write_model(meta,codes,scales)}")
    fitted_seeds = train_seeds | {r["seed_id"] for r in val}
    fitted_hashes = train_hashes | {key(r["text"]) for r in val}
    meta, weights, bias = read_model(path)
    report = dict(
        train=len(train),
        val=len(val),
        train_seeds=len(train_seeds),
        conditions={},
        sha256=sha256(path.read_bytes()).hexdigest(),
        metadata=meta,
    )
    for part in ("id", "domain", "version", "joint"):
        samples = partitions["test"] if part == "id" else list(rows(part))
        if fitted_seeds.intersection(r["seed_id"] for r in samples):
            raise ValueError(f"Seed leakage in {part}")
        test = [r for r in samples if key(r["text"]) not in fitted_hashes]
        texts = [r["text"] for r in test]
        scores = logits(texts, weights, bias)
        y = np.array([FAMILIES.index(r["source"]) for r in test])
        info = metrics(scores, y, meta, [len(WORD.findall(t)) >= 100 for t in texts])
        info.update(excluded=len(samples) - len(test), seeds=len({r["seed_id"] for r in test}))
        report["conditions"][part] = info
        note(
            f"{part}: {info['accuracy']:.3f} all, {info['coverage']:.3f} coverage, "
            f"{info['selective_accuracy']:.3f} retained"
        )
    report["controls"] = {}
    for name, texts in controls().items():
        texts = [t for t in texts if key(t) not in fitted_hashes]
        if not texts:
            continue
        info = metrics(logits(texts, weights, bias), None, meta, [True] * len(texts))
        report["controls"][name] = info
        note(f"{name} control: assigned {info['coverage']:.3f} of {info['n']}")
    (OUT / "audit.json").write_text(json.dumps(report, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluate-only", action="store_true")
    run(parser.parse_args().evaluate_only)
