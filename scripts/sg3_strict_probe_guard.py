"""Veto blind and screenshot probes independently of the larger exclusion graph."""
import json
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sg3_strict_data import BASE, OUT, sha, guard_docs, canonical, terms, hashes, lines


def run():
    docs = []
    for name in ("blind", "screens"):
        docs.extend(json.loads((BASE / f"{name}.json").read_text(encoding="utf8")))
    veto = {canonical(text) for text in guard_docs(docs)}
    values = sorted(veto)
    n = len(values)
    search = {k for text in values for k in hashes(terms(text), 1)}
    for part, directory in (("train", OUT), ("fit", BASE), ("cal", BASE),
                            ("style", OUT), ("shortcal", OUT)):
        for text in guard_docs(lines(directory / (part + ".jsonl"))):
            if canonical(text) in veto or any(key in search for key in hashes(terms(text),20)):
                raise ValueError("Probe quotation overlap in " + part)
            values.append(canonical(text))
    matrix = TfidfVectorizer(sublinear_tf=True, max_df=.02, norm="l2", lowercase=False).fit_transform(values)
    similarity = (matrix[:n] @ matrix[n:].T).tocoo()
    if np.any(similarity.data >= .85):
        raise ValueError("Probe similarity overlap")
    report = dict(probes=len(docs), max_cosine=float(similarity.data.max()), exact=0,
                  quoted=0, train=sha(OUT / "train.jsonl"),
                  **{name:sha(BASE / (name+".json")) for name in ("blind", "screens")})
    print("Independent probe checks", report, flush=True)
    (OUT / "probe-veto.json").write_text(json.dumps(report, indent=2), encoding="utf8")


if __name__ == "__main__":
    run()
