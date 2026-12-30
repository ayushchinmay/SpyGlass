"""Compare statistical, neural and blended signals on identical response and prose samples."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.special import expit, logit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.detection.stats import batch_predict, config
from eval.metrics import rate
from eval.neural_probe import cases
from eval.score import offline


def main():
    cache = ROOT / "eval/cache/desklib-512-fp32-v1.jsonl"
    probe = {r["key"]: r for r in map(json.loads, cache.read_text().splitlines())}
    sample = list(cases())
    assert len(sample) == len(probe) == 680
    assert all(probe[key]["group"] == group for group,key,_ in sample)
    names = np.array([group for group,_,_ in sample])
    neural = np.array([probe[key]["value"] for _,key,_ in sample])
    statistical = batch_predict([t for _,_,t in sample])[0][:,0]
    # Diagnostic only. Use a predeclared equal-log-odds blend and select
    # the upper of two reference quantiles. No test labels select cutoffs.
    blend = expit((logit(np.clip(neural,1e-7,1-1e-7))+logit(statistical))/2)
    def cutoff(x):
        return max(np.sort(x[names==group])[int(np.ceil(121*.975))-1]
                   for group in ("cal","response_cal"))
    def tally(signal,t):
        return dict(threshold=float(t),counts={
            name: rate(np.sum(signal[names==name]>t), np.sum(names==name))
            for name in sorted(set(names))})
    results={
        "design":"Eligible texts chosen by deterministic content hash. 512 tokens for Desklib, full documents for SG. Separate calibration rows.",
        "SG":tally(statistical,config()["thresholds"]["0.05"]),
        "FP32":tally(neural,.5),
        "FP32_calibrated":tally(neural,cutoff(neural)),
        "blend_calibrated":tally(blend,cutoff(blend)),
    }
    for name, row in list(results.items())[1:]:
        print(name,row["threshold"],{k:v["k"] for k,v in row["counts"].items()})
    path=ROOT/"eval/results/neural-comparison-v2.3.json"
    path.write_text(json.dumps(results,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")


if __name__=="__main__":
    with offline():
        main()
