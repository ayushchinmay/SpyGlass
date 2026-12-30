"""Gate 0. Reinspect the frozen v2.3 failure cohorts without exporting passages.

Run python -m eval.v3_diagnose using the v2.3 splits, score and Desklib caches.
The response-blending ablation is a diagnostic on labeled test cohorts only.
It does not fit parameters or change model files, release thresholds or labels.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import re
from statistics import median

from eval.score import CACHE, HERE, ROWS, checksum, offline
from backend.detection import stats
from backend.detection.wave2 import combine, region
import numpy as np

OLD = {"specified_prompt", "topical_prompt"}
FIELDS = ("source", "domain", "generator", "level", "label", "scenario")
RESULTS = HERE / "results"


def items(file):
    with file.open(encoding="utf8") as f:
        yield from map(json.loads, f)


def require(ok, name):
    if not ok:
        raise ValueError(f"Missing or mismatched v2.3 reference: {name}")


def cohorts():
    frozen = json.loads((RESULTS / "benchmark-v2.3.json").read_text(encoding="utf8"))
    run = frozen["run"]
    verify = {"scores": run["scores_sha256"], "model": run["environment"]["calibration_sha256"]}
    require(checksum(stats.ART / "calibration.json") == verify["model"], "calibration")
    scorefile = CACHE / "scores-v2.3.jsonl"
    require(checksum(scorefile) == verify["scores"], "score cache")
    scores = items(scorefile)
    old, modern, human = [], [], {}
    for split in ("test", "audit"):
        file = ROWS / f"{split}.jsonl"
        verify[split] = run["splits"][split]["sha256"]
        require(checksum(file) == verify[split], split)
        for row in items(file):
            if row["source"] == "BEEMO" and int(row["group"][:8], 16) % 5 != 4:
                continue
            score = next(scores)
            require(score["stage"] == split and all(row.get(f) == score[f] for f in FIELDS), "row alignment")
            if split == "test" and row["label"] == "ai":
                require(row["scenario"] in OLD | {"generate_topic"}, "prompt category")
                (old if row["scenario"] in OLD else modern).append({**row, **score})
            if split == "audit" and row["source"] == "BEEMO" and row["label"] == "human" and score["eligible"]:
                key = sha256(("spyglass-fp32-v1"+row["text"]).encode("utf8")).hexdigest()
                human[key] = {**row, **score}
    require(next(scores, None) is None, "trailing score rows")
    probe = CACHE / "desklib-512-fp32-v1.jsonl"
    subset = [r for r in items(probe) if r["group"] == "response_test"]
    require(sorted(r["key"] for r in subset) == sorted(human)[:120], "Desklib response sample")
    verify["desklib"] = checksum(probe)
    for r in subset:
        human[r["key"]].update(secondary=r["value"], tokens=r["tokens"])
    train = ROWS / "train.jsonl"
    verify["train"] = run["splits"]["train"]["sha256"]
    require(checksum(train) == verify["train"], "training provenance")
    seen = Counter(f"{r['scenario']} / {r['generator']}" for r in items(train)
                   if r["source"] == "GRADTEX" and r["label"] == "ai")
    return verify, seen, old, modern, [human[k] for k in sorted(human)[:120]]


def enrich(rows):
    """Reproduce scores, then evaluate the same heads with response routing disabled."""
    cfg = stats.config()
    for i in range(0, len(rows), 256):
        part = rows[i:i+256]
        text = [" ".join(r["text"].split()) for r in part]
        raw = stats.raw_features(text)[0]
        g = region(text, stats.ART, cfg, stats.vectorizer)
        n = [r["words"] for r in part]
        p = combine(raw, n, cfg, g)[0]
        prose = combine(raw, n, cfg, np.zeros_like(g))[0]
        for j, r in enumerate(part):
            if not r["eligible"]:
                continue
            require(abs(p[j, 0] - r["score"]) < 1e-5, "recomputed binary signal")
            r["response_mix"] = float(np.sqrt(g[j]))
            r["both_nonpositive"] = bool(max(raw[j, 0, :2]) <= 0)
            r["prose_only_alert"] = bool(prose[j, 0] > cfg["thresholds"]["0.05"])


def ratio(k, n):
    return {"k": k, "n": n, "rate": k/n if n else None}


def measures(rows, secondary=False):
    """Homogeneous slices. Desklib is binary and does not abstain on these eligible responses."""
    human = rows[0]["label"] == "human"
    require(all(r["label"] == rows[0]["label"] for r in rows), "mixed labels in single-class slice")
    require(not secondary or human, "Desklib slice")
    calls = Counter((int(r["secondary"] > .5) if secondary else r["predicted"]) for r in rows)
    n = len(rows)
    eligible = sum(r["eligible"] for r in rows)
    flagged = calls[1]+calls[2]+calls[3]
    return {
        "eligible_fpr": ratio(flagged, eligible) if human else None,
        "overall_fpr": ratio(flagged, n) if human else None,
        "abstention": ratio(calls[4], n),
        "any_ai_recall": None if human else ratio(flagged, n),
        "exact_class_recall": ratio(calls[0 if human else 3], n),
        "n": n, "eligible": eligible, "human_calls": calls[0],
        "assisted_calls": None if secondary else calls[1]+calls[2],
        "light_calls": None if secondary else calls[1],
        "moderate_calls": None if secondary else calls[2],
        "generated_calls": None if secondary else calls[3],
        "binary_alerts": flagged,
        "median_words": median(r["words"] for r in rows),
        "median_score": round(median(r["secondary" if secondary else "score"] for r in rows), 6),
    }


def slices(rows, field, secondary=False):
    groups = defaultdict(list)
    for r in rows:
        groups[r[field]].append(r)
    return {k: measures(group, secondary) for k, group in sorted(groups.items())}


def patterns(rows):
    """Count overlapping surface cues in every text. Counts do not establish causality."""
    indicators = {
        "first_person": r"\b(?:I|my|me|we|our|us)\b",
        "second_person": r"\b(?:you|your|yours)\b",
        "multiline": r"\n",
        "list_like": r"^\s*(?:\d+[.)]|[-*])\s",
        "question_mark": r"\?",
    }
    return {
        "n": len(rows),
        "median_words": median(r["words"] for r in rows),
        **{k: sum(bool(re.search(p, r["text"], re.I | re.M)) for r in rows)
           for k, p in indicators.items()},
        "median_response_mixing_weight": round(median(r["response_mix"] for r in rows), 6),
        "both_any_ai_lexical_logits_nonpositive": sum(r["both_nonpositive"] for r in rows),
        "would_alert_without_response_mix": sum(r["prose_only_alert"] for r in rows),
        "desklib_at_512_token_limit": sum(r["tokens"] == 512 for r in rows) if "tokens" in rows[0] else None,
    }


def run():
    verification, seen, all_old, all_modern, responses = cohorts()
    old = [r for r in all_old if r["eligible"]]
    modern = [r for r in all_modern if r["eligible"]]
    enrich(old + modern + responses)
    missed = [r for r in old if r["predicted"] in (0, 4)]
    hits = [r for r in old if 0 < r["predicted"] < 4]
    wrong = [r for r in responses if r["secondary"] > .5]
    require((len(old), len(missed), len(hits), len(responses), len(wrong)) ==
            (2484, 2431, 53, 120, 70), "published errors")
    return {
        "version": "SG-2.3 retrospective, v3 gate 0",
        "notes": [
            "Older GPT means GRADTEX specified_prompt and topical_prompt. 53 are hits, not misses.",
            "Rates include abstentions unless the slice says eligible. Null metrics have no relevant reference class.",
            "Exact class is the reference label. Desklib has only binary labels and uses >0.5 on eligible gold human answers.",
            "Generation and Rewrite in the BEEMO domain field describe tasks. All response references here are human.",
            "512 tokens indicates a full window. The cached length alone cannot show truncation.",
            "Surface indicators overlap. Prompt type, era, domain and generator are confounded.",
            "The prose-only counterfactual fixes the same threshold and all other inputs. It is not a candidate model.",
        ],
        "sha256": verification,
        "gradtex_generated_training": seen,
        "older_gpt": {
            "all": measures(all_old), "eligible": measures(old),
            "eligible_by_generator": slices(old,"generator"),
            "eligible_by_prompt": slices(old,"scenario"),
            "eligible_by_domain": slices(old,"domain"),
            "eligible_by_word_band": slices([dict(r, size="80-149" if r["words"]<150 else
                "150-299" if r["words"]<300 else "300+") for r in old], "size"),
            "misses": patterns(missed), "hits": patterns(hits),
        },
        "generate_topic": {"all": measures(all_modern), "eligible": measures(modern),
                           "patterns": patterns(modern)},
        "response_test": {
            "desklib": measures(responses, True),
            "desklib_by_task": slices(responses, "domain", True),
            "statistical_same_rows": measures(responses),
            "false_positives": patterns(wrong),
            "correct_negatives": patterns([r for r in responses if r["secondary"] <= .5]),
            "above_90pct": sum(r["secondary"] > .90 for r in responses),
            "above_99pct": sum(r["secondary"] > .99 for r in responses),
        },
    }


if __name__ == "__main__":
    with offline():
        report = run()
    out = RESULTS / "v3-diagnosis.json"
    out.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf8", newline="\n")
    print("Verified older GPT and Desklib response cohorts. Aggregate-only report written.")
