"""Counterfactual SG-2.1 tree audit on shared held-out human documents.

Run from the repo root as python -m eval.structure_audit. Only aggregates leave eval/rows.
"""

import json
import subprocess
import numpy as np

from .score import ROOT, ROWS, offline, stats, checksum
from backend.detection.features import NAMES


def old_config():
    asset = "backend/detection/artifacts/calibration.json"
    cfg = json.loads(
        subprocess.check_output(
            ["git", "show", "c9780c18a71fe99f897c6aefb920d76ddb69db43:" + asset], cwd=ROOT
        )
    )
    assert cfg["version"] == "SG-2.1"
    for name in ("structure.npz", "words.npz", "characters.npz"):
        assert cfg["sha256"][name] == checksum(stats.ART / name)
    return cfg


def audit(rows, cfg):
    text = [r["text"] for r in rows]
    counts = np.asarray([len(stats.WORD.findall(t)) for t in text])
    eligible = np.asarray([stats.english_supported(t) for t in text]) & (counts >= 80)
    raw, features = stats.raw_features(text)
    p, parts, _ = stats.meta(raw, counts, cfg)
    alerts = eligible & (p[:, 0] > cfg["thresholds"]["0.05"])
    x = features[eligible]
    ref = stats.parameters()[0]["center"]
    factor = cfg["weights"][0][3] * counts[eligible] / (counts[eligible] + cfg["k"])
    base = stats.structure(x)
    impacts = []
    for i, name in enumerate(NAMES):
        alt = x.copy()
        alt[:, i] = ref[i]
        delta = factor * (np.clip(base, -9, 9) - np.clip(stats.structure(alt), -9, 9))
        impacts.append(
            dict(
                feature="line breaks" if name == "\n" else name,
                mean=float(delta.mean()),
                mean_positive=float(np.maximum(0, delta).mean()),
            )
        )
    flat = stats.raw_features([" ".join(t.split()) for t in text])[0]
    q = stats.meta(flat, counts, cfg)[0][:, 0]
    updated = stats.batch_predict(text)
    return dict(
        n=len(rows),
        eligible=int(eligible.sum()),
        alerts_before=int(alerts.sum()),
        alerts_flat=int(sum(eligible & (q > cfg["thresholds"]["0.05"]))),
        alerts_after=int(sum(eligible & (updated[0][:, 0] > stats.config()["thresholds"]["0.05"]))),
        structure_before=float(parts[eligible, 0, 2].mean()),
        structure_after=float(updated[3][eligible, 0, 2].mean()),
        top=sorted(impacts, key=lambda r: -r["mean_positive"])[:6],
    )


def main():
    cfg = old_config()
    entries = [json.loads(s) for s in (ROWS / "audit.jsonl").open(encoding="utf8")]
    h = [r for r in entries if r["label"] == "human"]
    blocks = dict(
        BEEMO=[r for r in h if r["source"] == "BEEMO" and int(r["group"][:8], 16) % 5 == 4],
        admissions=[r for r in h if r["source"] == "Liang" and "college" in r["domain"].lower()],
    )
    if not blocks["admissions"]:
        raise ValueError(sorted({r["domain"] for r in h if r["source"] == "Liang"}))
    result = {name: audit(rows, cfg) for name, rows in blocks.items()}
    for name, r in result.items():
        print(name, r["n"], r["alerts_before"], r["alerts_flat"], r["alerts_after"], r["top"][:2])
    result["method"] = (
        "Replace one structure input with its training center. Mean positive drop in weighted log odds includes zeros on eligible humans. Correlated effects do not add. Flat uses whitespace normalization on all engines."
    )
    (ROOT / "eval/results/structure-v2.2.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    with offline():
        main()
