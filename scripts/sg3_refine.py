"""Isolated one-epoch candidate. No labels or learned outputs from test enter training."""
import argparse
from collections import Counter
from difflib import SequenceMatcher
import os
import sys

os.environ["SG3_EXPERIMENT"] = "refined"
from sg3_model import DATA, SOURCE, encode, np, rows, sha, tokenizer, torch, verify, window, write_json
import sg3_train as original
from safetensors import safe_open
from safetensors.torch import load_file
import torch.nn.functional as F


def initialize(model, manifest):
    base = SOURCE / "final.safetensors"
    with safe_open(base, framework="pt") as f:
        if f.metadata()["manifest"] != manifest:
            raise ValueError("Base checkpoint and frozen split differ")
    model.load_state_dict(load_file(base))
    line = dict(parent=sha(base), split=manifest, recipe=sha(DATA.parents[2] / "scripts/sg3_refine.py"))
    provenance = DATA / "lineage.json"
    if provenance.exists():
        import json
        if json.loads(provenance.read_text()) != line:
            raise ValueError("Refinement lineage changed")
    else:
        write_json(provenance, line)


def changed_pair(a, b, rng):
    """Choose a changed region on train only so a light label has visible evidence."""
    if max(len(a), len(b)) <= 190:
        return window(a), window(b)
    changes = [op for op in SequenceMatcher(None, a.tolist(), b.tolist(), autojunk=False).get_opcodes()
               if op[0] != "equal"]
    if not changes:
        return window(a[:190]), window(b[:190])
    _, lo, hi, start, end = changes[int(rng.integers(len(changes)))]
    left = int(rng.integers(32, 159))
    def crop(tokens, center):
        i = max(0, min(len(tokens)-190, center-left))
        return window(tokens[i:i+190])
    return crop(a, (lo+hi)//2), crop(b, (start+end)//2)


def transform(data, token_ids, units, tokens, weights, rng):
    counts = Counter()
    for i, row in enumerate(data):
        if row["level"] == 0 and row["register"] == "prompt_response":
            weights[i] *= {"BEEMO":1.9, "OASST":1.5}.get(row["source"], 1.15)
            counts["human_prompt"] += 1
        if row["level"] == 1:
            weights[i] *= 1.35
        if row["level"] == 3 and row["source"] in ("UltraFeedback", "Ghostbuster"):
            weights[i] *= 1.35
            counts["legacy_proxies"] += 1
    for j, (a, b, paired) in enumerate(units):
        if paired and data[b]["scenario"] == "polish_token" and data[b]["source"] == "GRADTEX":
            assert data[b]["level"] == 1 and data[a]["level"] == 0 and data[a]["group"] == data[b]["group"]
            source, edit = changed_pair(token_ids[a], token_ids[b], rng)
            tokens[2*j:2*j+2] = [source, edit]
            if np.array_equal(source, edit):
                # Suppress the contradictory gradient only. Preserve source supervision.
                weights[b] = 0.
                units[j, 2] = 0
                counts["indistinguishable"] += 1
            else:
                counts["light_pairs"] += 1
    weights /= weights.mean()
    print("Training-only refinement", dict(counts), flush=True)


def build(data, token_ids, epoch, device="cuda"):
    return original.build_epoch(data, token_ids, 2+epoch, transform=transform, device=device)


def loss(logits, labels, registers, extent, weights, pairs):
    base = original.objective(logits, labels, registers, extent, weights, pairs)
    # log(p(any AI) / p(human)) before register calibration.
    gap = torch.logsumexp(logits[:, 2:5], dim=1) - logits[:, 1]
    hardness = gap.detach().sigmoid()
    human_loss = (weights * (labels == 0) * hardness * F.softplus(gap + .5)).mean()
    light = pairs * (labels[1::2] == 1)
    contrast = F.softplus(1.5 - (gap[1::2] - gap[::2]))
    light_loss = (light * contrast).sum() / light.sum().clamp_min(1)
    return base + .65 * human_loss + .22 * light_loss


def check():
    # No model forward, CUDA initialization or optimizer step.
    verify()
    data = rows("train")
    ids = list(encode(tokenizer(), data))
    x, labels, reg, extent, weights, pairs = build(data, ids, 0, device="cpu")
    assert x.shape == (len(data), 192) and (x[:, 0] == 1).all()
    assert (weights >= 0).all() and abs(weights.mean().item()-1) < 1e-5
    light = ((labels[1::2] == 1) & pairs.bool()).sum()
    assert light >= 3000
    assert torch.isfinite(loss(torch.zeros((len(data), 8)), labels, reg, extent, weights, pairs))
    print("CPU recipe check passed", len(data), "rows", int(light), "paired light examples")


def run():
    if DATA != SOURCE / "refined" or DATA.resolve().parent != SOURCE.resolve():
        raise RuntimeError("Invalid refinement directory")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "train", "resume", "develop", "score", "export", "audit"])
    action = parser.parse_args().action
    if action == "check":
        check()
    elif action in ("train", "resume"):
        original.run(action == "resume", recipe=sys.modules[__name__])
    elif action in ("develop", "score"):
        import sg3_score
        sg3_score.run(development_only=action == "develop")
    elif action == "export":
        import sg3_export
        sg3_export.run()
    else:
        import sg3_check
        sg3_check.check_math()
        sg3_check.check_artifacts()


if __name__ == "__main__":
    run()
