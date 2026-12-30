"""Run SG3 scoring contract checks offline. Optional --artifacts validates a completed run."""
import argparse
import json
import math

from sg3_model import DATA, EXPORT, REFINED, REGISTERS, SOURCE, VERSION, np, sha, verify
from sg3_score import classify, eligible, upper_statistic, windows


def check_math():
    for n in (1, 189, 190, 191, 317, 318, 319, 447, 2048):
        ids = np.arange(3, n+3)
        parts = list(windows(ids))
        assert len(parts) == 1 + math.ceil(max(0, n-190)/128)
        assert math.isclose(sum(w for _, w in parts), 1.)
        counts = np.zeros(n)
        for chunk, weight in parts:
            assert len(chunk) == 192 and chunk[0] == 1
            assert chunk[min(n, 190)+1] == 2 and weight > 0
            start = chunk[1]-3
            counts[start:start+190] += 1
        assert np.all(counts > 0)
        for chunk, weight in parts:
            start = chunk[1]-3
            assert math.isclose(weight, (1/counts[start:start+190]).sum()/n)
    assert upper_statistic([.3]*38, .975) == 1
    assert upper_statistic([.3]*38+[.85], .975) == .85
    assert upper_statistic([.3]*78+[.85], .975) == .3
    assert not eligible(dict(text="the word " * 39))
    assert eligible(dict(text="the word " * 40))
    assert not eligible(dict(text="漢字 " * 100))
    curves = {name:dict(temperature=1., alert=.9, quantile=.75, nHuman=39) for name in REGISTERS}
    ai = np.array([2., 0., 1., 2., 6., 0., 0., 1.])
    human = np.array([-2., 6., 0., 0., 0., 0., 1., 0.])
    assert classify(ai, True, curves)["band"] == 3
    assert classify(ai, False, curves)["band"] == -1
    assert classify(human, True, curves)["band"] == 0
    assert classify(ai, True, curves)["register"] == "prompt_response"
    curve = curves["prompt_response"]
    curve["nHuman"] = 38
    assert classify(ai, True, curves)["band"] == -1
    curve["nHuman"] = 39
    curve["alert"] = classify(ai, True, curves)["score"]
    assert classify(ai, True, curves)["band"] == -1
    curve.update(alert=.1, quantile=0.)
    assert classify(ai, True, curves)["band"] == -1
    print("Window mass, eligibility, finite sample cutoffs and abstentions passed")


def check_artifacts():
    verify()
    manifest = json.loads((EXPORT / "manifest.json").read_text())
    calibration = json.loads((EXPORT / "calibration.json").read_text())
    assert manifest["version"] == calibration["version"] == VERSION
    assert manifest.get("localization") == ("paragraph-v1" if REFINED else None)
    assert set(manifest["files"]) == {"tokenizer.json", "tokenizer_config.json", "model.onnx", "calibration.json"}
    for name, item in manifest["files"].items():
        f = EXPORT / name
        assert item["size"] == f.stat().st_size and sha(f) == item["sha256"]
    assert manifest["files"]["model.onnx"]["size"] <= 150_000_000
    for part in ("fit", "cal", "test"):
        raw = np.load(DATA / f"{part}.logits.npy", allow_pickle=False)
        pred = DATA / ("predictions.jsonl" if part == "test" else f"{part}.predictions.jsonl")
        with pred.open(encoding="utf8") as out, (SOURCE / f"{part}.jsonl").open(encoding="utf8") as src:
            for original, logits, result in zip(src, raw, out, strict=True):
                expected = classify(logits, eligible(json.loads(original)), calibration["registers"])
                assert json.loads(result) == expected
        print(part, len(raw), "aligned document scores")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", action="store_true")
    args = parser.parse_args()
    check_math()
    if args.artifacts:
        check_artifacts()
