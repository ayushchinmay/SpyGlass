"""Run the frozen SpyGlass document benchmark offline. Optional --reuse checks all input hashes."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from eval.score import HERE, CACHE, config, prepare, version_tag
from eval.metrics import summary, fairness, group

RESULTS=HERE/"results"


def aggregate(info):
    with (CACHE/("scores"+version_tag()+".jsonl")).open(encoding="utf8") as f:
        rows=[json.loads(line) for line in f]
    cfg=config()
    cuts=cfg["thresholds"]
    stages=group(rows,"stage")
    test, audit = stages["test"], stages.get("audit",[])
    def split(r,k,detailed=False):
        return {key:summary(sub,cuts,detailed) for key,sub in group(r,k).items()}
    for r in rows:
        r["length"] = next(label for boundary,label in [(50,"<50"),(80,"50-79"),(150,"80-149"),
                                                          (300,"150-299"),(float("inf"),"300+")]
                           if r["words"]<boundary)
    result=dict(
        version=cfg["version"],run=info,thresholds=cuts, human_calibration=cfg["human_tails"],
        definitions={
            "target":"Any machine involvement (assisted or generated).",
            "intensity":"Mean of three nested scores from ordinal training labels.",
            "confusion":"Rows human, assisted, AI. Columns human, assisted, AI, inconclusive.",
            "proxy_level_confusion":"Rows human, polish, other edits, AI. Columns human, light, moderate, AI, inconclusive.",
            "coverage":"All documents receiving a substantive decision / all documents.",
            "any_ai_recall":"Any assistance or generation alert on all assisted and generated documents, including abstentions.",
            "ai_flag_rate":"Any alert on generated documents. ai_generated_recall requires the exact generated bucket.",
            "assisted_flag_rate":"Any alert on assisted documents. assisted_exact_recall requires light or moderate assistance.",
            "eligible":"Eligible-only rates require supported language and at least 80 words. Unprefixed rates include short texts.",
            "macro_f1":"Unweighted 3-class F1. Abstentions cause false negatives for their true class.",
            "macro_f1_decided":"Same metric on decisions only. Null if fewer than three true classes.",
            "operating_points":"Score strictly above frozen cutoff on supported documents with at least 80 words. No additional intensity requirement.",
            "fpr_any":"Human flagged assisted or generated / all human, including abstentions.",
            "fpr_generated":"Human flagged fully generated / all human, including abstentions.",
            "assisted_flag_rate":"Assisted flagged assisted or generated / all assisted.",
            "ai_flag_rate":"Generated flagged assisted or generated / all generated.",
            "ece_10":"Expected calibration error of any-involvement score. Ten fixed equal-width bins.",
            "ci95":"Descriptive row-wise Wilson 95% interval. Correlated rows can understate uncertainty. Gaps use unpaired Newcombe intervals."
        },
        test=summary(test,cuts),test_domains=split(test,"domain",True),test_lengths=split(test,"length",True),
        test_scenarios=split(test,"scenario"),test_generators=split(test,"generator"),
        audit=split(audit,"source",True),fairness=fairness(audit,cuts),
        challenges={name:split(part,k) for name,part in group(audit,"source").items()
                    for k in ["domain" if name in {"Gutenberg","Liang","Books-2"} else "scenario"]},
        external_domains={name:split(part,"domain") for name,part in group(audit,"source").items()
                          if name in {"SlopBench","SlopBench-Hard","SciDet"}},
        raid_generators=split([r for r in audit if r["source"]=="RAID"],"generator"),
    )
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse",action="store_true",help="Reuse matching local score cache.")
    args=parser.parse_args()
    result=aggregate(prepare(reuse=args.reuse))
    RESULTS.mkdir(exist_ok=True)
    output=RESULTS/"benchmark.json"
    output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    (RESULTS/("benchmark"+version_tag()+".json")).write_bytes(output.read_bytes())
    test=result["test"]
    print(json.dumps(test,indent=1))
    for name,a in result["audit"].items():
        print(name,a["n"],"any FPR",a["fpr_any"]["rate"],"generated FPR",a["fpr_generated"]["rate"],
              "AI flagged",a["ai_flag_rate"]["rate"],"edits flagged",a["assisted_flag_rate"]["rate"])
    if result["fairness"]: print("TOEFL minus US grade 8",result["fairness"]["any_gap"])


if __name__=="__main__":
    main()
