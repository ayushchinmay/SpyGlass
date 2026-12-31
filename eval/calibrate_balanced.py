"""Reconstruct the frozen Balanced operating point from private Quick scores.

No test partition or attributed model outputs enter this search. The input
directory contains train.jsonl, dev.jsonl and their *-control-N.jsonl shards.
Only numeric scores, group keys and ground-truth labels enter the calculation.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path


def load_fold(directory, fold):
    if fold not in {"train", "dev"}:
        raise ValueError("Only calibration and development rows may be used")
    keys = {}
    for line in (directory / f"{fold}.jsonl").read_text(encoding="utf8").splitlines():
        source = json.loads(line)
        key = source.pop("id")
        text = source.pop("text")
        if key in keys or key != hashlib.sha256(text.encode()).hexdigest():
            raise ValueError("Duplicate or invalid text key")
        keys[key] = source
    accepted = []
    for shard in sorted(directory.glob(f"{fold}-control-*.jsonl")):
        for line in shard.read_text(encoding="utf8").splitlines():
            row = json.loads(line)
            meta = keys.pop(row["id"])
            if row["fold"] != fold or any(row[k] != v for k, v in meta.items()):
                raise ValueError("Score and source metadata differ")
            if row["keep"]:
                accepted.append(row)
    if keys:
        raise ValueError("Missing control scores")
    return accepted


def prior(row):
    return "AI-" in row["band"]


def value(row, feature, weight):
    return ((1 - weight) * row["d"] + weight * row[feature]) if row["d"] > .35 else 0


def cutoff(controls, feature, weight, cap):
    # Use a strict comparison at inference. Ties on the cutoff do not fire.
    scores = sorted((0 if prior(r) else value(r, feature, weight) for r in controls), reverse=True)
    return scores[math.floor(cap * len(scores))]


def select(directory):
    calibration = load_fold(directory, "train")
    development = load_fold(directory, "dev")
    for field in ("id", "group", "pair"):
        if {r[field] for r in calibration}.intersection(r[field] for r in development):
            raise ValueError(f"Shared {field} across folds")

    def humans(rows, source=None):
        return [r for r in rows if r["label"] == "human" and (source is None or r["source"] == source)]

    sources = sorted({r["source"] for r in humans(calibration)})
    originals = {r["pair"]: r for r in humans(development)}
    grid = [("d", 0)] + [(k, w) for w in (.2, .4, .6) for k in ("top", "span", "int", "extent")]
    ranked = []
    for k, w in grid:
        for cap in (.005, .01, .015, .02):
            threshold = max(cutoff(humans(calibration), k, w, cap),
                            *(cutoff(humans(calibration, s), k, w, .03) for s in sources))
            threshold = math.ceil(threshold * 1000) / 1000

            def alert(row):
                return prior(row) or value(row, k, w) > threshold

            def rate(rows):
                return sum(map(alert, rows)) / len(rows)

            fp = rate(humans(development))
            by = {s: rate(humans(development, s)) for s in sources}
            if fp > .035 or max(by.values()) > .05:
                continue

            def net_gain(label):
                # Discount alerts also introduced on the corresponding original.
                matched = [(r, originals[r["pair"]]) for r in development if r["label"] == label]
                return sum((alert(e)-prior(e)) - (alert(h)-prior(h)) for e, h in matched) / len(matched)

            labels = ("single", "light", "moderate")
            net = [net_gain(label) for label in labels]
            counts = [sum(alert(r) for r in development if r["label"] == label) for label in ("human", *labels)]
            merit = round(.4*net[0] + .4*net[1] + .2*net[2], 7)
            ranked.append(dict(k=k, w=w, cut=threshold, counts=counts, net=net, merit=merit, devFpr=fp, by=by))
    if not ranked:
        raise ValueError("No candidate within human controls")
    return min(ranked, key=lambda v: (-v["merit"], v["devFpr"], v["w"], -v["cut"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    result = select(parser.parse_args().directory)
    print(json.dumps(result, indent=2))
