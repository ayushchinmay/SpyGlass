"""Compare baseline and refinement on development partitions only. No threshold search."""
from collections import defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.v3_benchmark import metrics, stream

DATA = ROOT / "data/sg30"
REFINED = DATA / "refined"


def compare(part):
    path = f"{part}.predictions.jsonl"
    groups = defaultdict(list)
    for row, base, candidate in zip(stream(DATA / f"{part}.jsonl"), stream(DATA / path),
                                    stream(REFINED / path), strict=True):
        if base["eligible"] != candidate["eligible"]:
            raise ValueError("Eligibility drift")
        level = row["level"]
        out = {"eligible":base["eligible"], "level":level}
        for name, result in [("base", base), ("refined", candidate)]:
            out[name] = (4 if result["band"] == -1 else result["band"], result["score"])
        groups["all"].append(out)
        groups[row["source"]].append(out)
        groups[row["register"]].append(out)
        if row["source"] == "GRADTEX":
            groups[("human", "light", "moderate", "generated")[level]].append(out)
            if level in (1, 2):
                groups["assisted"].append(out)
    return {name:{version:metrics(rows, version) for version in ("base", "refined")}
            for name, rows in groups.items()}


def run():
    report = {part:compare(part) for part in ("fit", "cal")}
    (REFINED / "development.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf8")
    measures = ("eligible_fpr", "overall_fpr", "abstention", "any_ai_recall", "exact_class_recall")
    def fmt(v):
        return f"{100*v:.2f}" if v is not None else "-"
    print("All rates as percentages. Each column is base/refined.")
    print("part cohort", *measures, "auc")
    for part, table in report.items():
        for name, pair in table.items():
            values = ["/".join(fmt(result[key]["rate"]) for result in pair.values()) for key in measures]
            print(part, name, *values, "/".join(fmt(result["auc"]) for result in pair.values()))


if __name__ == "__main__":
    run()
