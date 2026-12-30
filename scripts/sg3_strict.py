"""Isolated third candidate, initialized from the first frozen FP32 checkpoint."""
import argparse
import json
import os
from pathlib import Path
import sys
from collections import Counter

os.environ["SG3_EXPERIMENT"] = "refined"  # Single extra epoch, paragraph-v1 capability.
import sg3_model as core
from sg3_clean import clean
from sg3_model import SOURCE as BASE

DATA = BASE / "strict"
EXPORT = DATA / "export"
EXPORT.mkdir(exist_ok=True, parents=True)
assert DATA.resolve().parent == BASE.resolve()
core.DATA, core.EXPORT = DATA, EXPORT
for key, item in (("TEMP","tmp"), ("TMP","tmp"), ("HF_HOME","hf"), ("TORCH_HOME","torch")):
    os.environ[key] = str(DATA / item)
(DATA / "tmp").mkdir(exist_ok=True)

import sg3_train as train
from sg3_refine import changed_pair
from sg3_model import sha, torch, np, Paired, encode, verify, init_gpu, tokenizer, write_json, monitor
from backend.detection.stats import WORD, english_supported
from safetensors.torch import load_file
from safetensors import safe_open
from tokenizers import Tokenizer
import torch.nn.functional as F


def verify_strict():
    manifest = json.loads((DATA / "strict-splits.json").read_text())
    for part, report in manifest["parts"].items():
        if sha(DATA / f"{part}.jsonl") != report["sha256"]:
            raise ValueError("Additional rows changed")
    if any(manifest["fresh_intersections"].values()) or manifest["checkpoint"] != sha(BASE / "final.safetensors"):
        raise ValueError("Invalid candidate ancestry")
    return manifest


def initialize(model, manifest):
    base = BASE / "final.safetensors"
    with safe_open(base, framework="pt") as f:
        if f.metadata()["manifest"] != manifest:
            raise ValueError("Unexpected initial model")
    model.load_state_dict(load_file(base))
    lineage = dict(parent=sha(base), frozen_split=manifest, additions=sha(DATA / "strict-splits.json"),
                   recipe=sha(Path(__file__)))
    path = DATA / "lineage.json"
    if path.exists() and json.loads(path.read_text()) != lineage:
        raise ValueError("Frozen candidate lineage changed")
    if not path.exists():
        write_json(path, lineage)


def training_rows(part):
    if part != "train":
        raise ValueError("Only train rows allowed in this loader")
    with (DATA / "train.jsonl").open(encoding="utf8") as stream:
        return [{**r, "text":clean(r["text"])} for r in map(json.loads, stream)]


def transform(data, ids, units, tokens, weights, rng):
    for i, r in enumerate(data):
        source, level = r["source"], r["level"]
        if source == "LocalQwen":
            weights[i] *= 2.2
        if source == "UltraFeedback":
            weights[i] *= 1.75 if r.get("style") == "plain_request" else 1.35
        if level == 1:
            weights[i] *= 1.2
        if level == 0 and source in ("OASST", "BEEMO"):
            weights[i] *= 1.45
    for j, (a,b,paired) in enumerate(units):
        if paired and data[b]["level"] == 1 and data[b]["source"] == "GRADTEX":
            source, edit = changed_pair(ids[a], ids[b], rng)
            tokens[2*j:2*j+2] = [source, edit]
            if np.array_equal(source, edit):
                weights[b] = 0.
                units[j, 2] = 0
    weights /= weights.mean()


def build(data, ids, epoch):
    return train.build_epoch(data, ids, 3+epoch, transform=transform)


def loss(logits, labels, registers, extent, weights, pairs):
    base = train.objective(logits, labels, registers, extent, weights, pairs)
    gap = torch.logsumexp(logits[:, 2:5], dim=1) - logits[:, 1]
    # Hard examples on both sides, to avoid shifting the whole scale against AI.
    sign = torch.where(labels == 0, -1., 1.)
    hardness = (-sign * gap.detach()).sigmoid()
    tilted = (weights * hardness * F.softplus(.75 - sign*gap)).mean()
    margin = torch.where(labels[1::2] == 1, 1.5, 2.5)
    order = F.softplus(margin - (gap[1::2] - gap[::2]))
    return base + .4*tilted + .16*(pairs*order).sum()/pairs.sum().clamp_min(1)


def start(resume):
    train.rows = training_rows
    train.run(resume, recipe=sys.modules[__name__])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["train","resume","score","export","audit"])
    action = parser.parse_args().action
    verify_strict()
    if action in ("train","resume"):
        start(action == "resume")
    elif action == "export":
        import sg3_export
        sg3_export.run()
    else:
        from sg3_strict_score import run, audit
        (run if action == "score" else audit)()


if __name__ == "__main__":
    main()
