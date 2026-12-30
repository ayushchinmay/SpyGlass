"""Join private offline review logs and emit aggregate counts only."""
from pathlib import Path
import argparse
from collections import Counter
import hashlib
import json


def read_rows(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines() if line.strip()]
    index = {r["id"]: r for r in rows}
    assert len(index) == len(rows)
    return index


def aggregate(directory):
    quick = read_rows(directory / "quick.jsonl")
    scores = read_rows(directory / "scores.jsonl")
    checks = read_rows(directory / "passages.jsonl")
    assert set(quick) == set(checks)
    assert set(scores) == {key for key,row in quick.items() if "review" in row}
    result = {"class": {}, "source": {}, "esl": {}}
    classes = ["human", "light", "moderate", "generated"]
    labels = ["Human Written", "Lightly AI-Assisted", "Moderately AI-Assisted", "AI-Generated"]
    for key, row in quick.items():
        level, band = row["level"], row["band"]
        category = classes[level]
        review = band == "Inconclusive"
        assert band in labels or review
        assert band == checks[key]["band"] and review == (key in scores)
        decision = band in labels[1:]
        if review:
            assert hashlib.sha256(row["review"].encode()).hexdigest() == scores[key]["digest"]
            assert 0 <= scores[key]["score"] <= 1 and 0 < scores[key]["tokens"] <= 512
        extra = review and scores[key]["score"] >= .5
        counts = dict(n=1, humanVerdict=band==labels[0], flagged=decision, exact=band==labels[level],
                      inconclusive=review, extraIfPromoted=extra, truncated=review and scores[key]["truncated"],
                      withPeak=checks[key]["peaks"]>0, withShift=checks[key]["shifts"]>0,
                      styleEligible=checks[key]["comparisons"]>0,
                      peakWithoutFlag=checks[key]["peaks"]>0 and not decision)
        esl = {True:"yes", False:"no", None:"unknown"}[row.get("esl")]
        for group, name in [("class",category),("source",row["source"]+"/"+category),("esl",esl+"/"+category)]:
            result[group].setdefault(name,Counter()).update(counts)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    stats = aggregate(args.directory)
    print(json.dumps(stats["class"],indent=2))
    args.output.write_text(json.dumps(stats,indent=2,sort_keys=True)+"\n",encoding="utf8")
