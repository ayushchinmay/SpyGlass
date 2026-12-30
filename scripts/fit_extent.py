"""Calibrate the displayed extent on aligned final/reference prose, keeping source families together."""

import json
import sys
from pathlib import Path
from collections import defaultdict
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.score import offline, ART, ROWS, checksum, CACHE
from backend.detection.scan import windows, weights
from backend.detection.stats import config, batch_predict, WORD
from backend.detection.features import spans
from backend.detection.localize import design, line_model, predict
from backend.detection.wave2 import segment_stats, blend_extent
import numpy as np
from scipy.special import expit
from scipy.optimize import minimize
from rapidfuzz.distance import LCSseq
import pyarrow.parquet as pq


def observations(stage, limit):
    # Source text is private to evaluation. Never export prose or its n-grams.
    groups = defaultdict(list)
    for line in (ROWS / (stage + ".jsonl")).open(encoding="utf8"):
        r = json.loads(line)
        if r["source"] != "GRADTEX" or not 100 <= len(WORD.findall(r["text"])) <= 650:
            continue
        groups[r["level"]].append(r)
    references = {}
    file = "test" if stage == "test" else "validation"
    for batch in pq.ParquetFile(ROOT / f"data/corpora/{file}.parquet").iter_batches(
        512, columns=["text", "human_source_text"]
    ):
        for item in batch.to_pylist():
            if item["human_source_text"]:
                references[item["text"]] = item["human_source_text"]
    for level in range(4):
        rows = sorted(groups[level], key=lambda r: sha256((r["group"] + "extent").encode()).digest())
        used = set()
        for r in rows:
            if len(used) >= limit:
                break
            if r["group"] in used:
                continue
            text = r["text"]
            target = float(level == 3)
            if level in (1, 2):
                if text not in references:
                    continue
                before = WORD.findall(references[text].casefold())
                after = WORD.findall(text.casefold())
                target = 1 - LCSseq.similarity(before, after) / max(1, len(after))
            used.add(r["group"])
            yield text, level, target


def matrix(rows):
    blocks = []
    for text, level, target in rows:
        wins = windows(text)
        indices = list(spans(text))
        inputs = [text] + [text[a:b] for a, b in wins]
        blocks.append((text, indices, wins, inputs))
    probs = batch_predict([t for _, _, _, inputs in blocks for t in inputs])[0]
    p = 0
    local = []
    counts = []
    context = []
    groups = []
    for text, indices, wins, inputs in blocks:
        first = len(local)
        for a, b in indices:
            count = len(WORD.findall(text[a:b]))
            if not count:
                continue
            local.append(text[a:b])
            counts.append(count)
            context.append(weights(a, b, wins) @ probs[p + 1 : p + len(inputs), 0])
        groups.append((probs[p], slice(first, len(local))))
        p += len(inputs)
    score = predict(design(local, context), counts, line_model())[0]
    for (doc, i), (_, level, target) in zip(groups, rows):
        w = np.asarray(counts[i])
        avg = np.average(score[i], weights=w)
        human = (score[i] <= 0.35).mean()
        metrics = segment_stats(score[i], w, line_model()["thresholds"]["0.05"])
        yield [doc[0], doc.mean(), avg, human, *metrics, level, target]


def run(stage, limit):
    digest = sha256(
        (
            checksum(ART / "calibration.json")
            + checksum(ART / "lines.json")
            + checksum(ROWS / (stage + ".jsonl"))
        ).encode()
    ).hexdigest()
    path = CACHE / ("segment-" + stage + "-" + digest[:14] + ".npy")
    if path.exists() and (stage, limit) in (("cal", 420), ("test", 400)):
        return np.load(path)
    rows = list(observations(stage, limit))
    from calibrate_lines import pairs

    for _, text, cut, human_first in list(pairs(stage))[:limit]:
        mass = len(WORD.findall(text[:cut])) / len(WORD.findall(text))
        rows.append((text, 4, 1 - mass if human_first else mass))
    vals = []
    for j in range(0, len(rows), 24):
        vals.extend(matrix(rows[j : j + 24]))
        if not j % 480:
            print(stage, j, len(rows), flush=True)
    arr = np.asarray(vals)
    if (stage, limit) in (("cal", 420), ("test", 400)):
        np.save(path, arr)
    return arr


def fit(arr):
    # Soft cross-entropy against the proportion of words absent from the
    # longest common subsequence. The endpoints are pure human and pure AI.
    # Synthetic joins test the separate change-point estimator. They do
    # not supply regression targets for continuously edited prose.
    arr = arr[arr[:, -2] != 4]
    # Intensity is an ordinal estimate. The fraction of changed words
    # accelerates as edits move from polishing to complete generation.
    X = np.column_stack([np.ones(len(arr)), arr[:, [0, 1, 2, 4]], arr[:, 1] ** 2])
    y = arr[:, -1]

    def loss(w):
        z = X @ w
        return (
            np.mean(np.logaddexp(0, z) - y * z) + 0.00005 * w[1:] @ w[1:],
            X.T @ (expit(z) - y) / len(y) + 0.0001 * np.r_[0, w[1:]],
        )

    out = minimize(
        loss,
        [-4, 1, 3, 3, 1, 1],
        jac=True,
        bounds=[(-20, 0), (0.2, 10), (1, 20), (0.25, 20), (0, 10), (0, 10)],
        method="SLSQP",
        tol=1e-9,
    )
    if not out.success:
        raise ValueError(out.message)
    return out.x


def check(arr, w):
    p = np.array([blend_extent(w, *row[:9]) for row in arr])
    return [
        dict(
            level=j,
            n=int(sum(m)),
            mean=float(p[m].mean()),
            target=float(arr[m, -1].mean()),
            mae=float(np.abs(p[m] - arr[m, -1]).mean()),
        )
        for j in range(5)
        if (m := arr[:, -2] == j).any()
    ]


if __name__ == "__main__":
    with offline():
        cal = run("cal", 420)
        w = fit(cal)
        model = dict(
            version=config()["version"], coefficients=w.tolist(), cal_n=int(sum(cal[:, -2] != 4))
        )
        (ART / "extent.json").write_text(
            json.dumps(model, indent=2) + "\n", encoding="utf8", newline="\n"
        )
        print("Fitted", model, flush=True)
        audit = check(run("test", 400), w)
        result = dict(
            **model,
            audit=audit,
            reference="Final words outside a case-folded longest common subsequence, or known endpoints.",
        )
        (ROOT / "eval/results/extent-v2.2.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf8", newline="\n"
        )
        print(audit)
