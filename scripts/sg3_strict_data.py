"""Assemble the third local candidate. All additions are vetoed against frozen inputs."""
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import json
from itertools import combinations
from pathlib import Path
import re
import sys

import numpy as np
import pyarrow.parquet as pq
from sklearn.feature_extraction.text import TfidfVectorizer
from prepare_v3 import (ROOT, SRC, OUT as BASE, row, sha, lines, keys, canonical,
                        digest, hashes, terms, N, P, R)
from sg3_clean import clean
from sg3_strict_generate import plans, DIGEST, MODEL

sys.path.insert(0, str(ROOT))
from backend.detection.stats import WORD, english_supported

OUT = BASE / "strict"
PARTS = ("test", "cal", "fit", "train")
PROSE = {"Yelp", "ROCStories", "Writing_Prompts_Reddit", "Change_My_View", "tldr"}


def save_rows(part, data):
    path = OUT / (part + ".jsonl")
    tmp = path.with_suffix(".part")
    with tmp.open("w", encoding="utf8", newline="\n") as stream:
        for item in data:
            stream.write(json.dumps(item, ensure_ascii=False) + "\n")
    tmp.replace(path)
    return dict(rows=len(data), sha256=sha(path), source=Counter(r["source"] for r in data),
                classes=Counter(r["level"] for r in data), scenario=Counter(r["scenario"] for r in data),
                short60_79=Counter(r["level"] for r in data if 60 <= len(WORD.findall(clean(r["text"]))) < 80))


def sentence_proxy(a, b):
    """Replace one close, aligned sentence using a real machine paraphrase."""
    sentences = lambda t:list(re.finditer(r"\S.*?(?:[.!?](?=\s|$)|$)", t))
    src, dst = sentences(a), sentences(b)
    if len(src) != len(dst) or len(src) < 3:
        return
    candidates = []
    for x, y in zip(src, dst):
        if len(x.group().split()) < 8:
            continue
        sim = SequenceMatcher(None, canonical(x.group()), canonical(y.group()), autojunk=False).ratio()
        if .60 <= sim <= .95:
            candidates.append((sim, x, y))
    if candidates:
        _, x, y = min(candidates, key=lambda tup:abs(tup[0]-.75))
        return a[:x.start()] + y.group() + a[x.end():]


def grad(seen):
    limits = {"polish_token":1000, "generate_topic":1500, "rewrite_style_informal":1250,
              "rewrite_style_emotional":220, "paraphrase":450}
    count = Counter()
    for batch in pq.ParquetFile(SRC / "train.parquet").iter_batches(1024):
        for sample in batch.to_pylist():
            task = sample["scenario"]
            if task not in limits or not sample["human_source_text"]:
                continue
            text, src = sample["text"], sample["human_source_text"]
            group = digest(canonical(src))
            if group in seen or canonical(src) == canonical(text):
                continue
            a, b = len(WORD.findall(src)), len(WORD.findall(text))
            if min(a,b) < 60 or max(a,b) > 650:
                continue
            if not english_supported(src) or not english_supported(text):
                continue
            phase = "extra"
            if task == "rewrite_style_informal" and count["style"] < 120:
                phase = "style"
            elif task in ("polish_token", "generate_topic", "rewrite_style_informal") and max(a,b) < 80 and count["short-"+task] < 80:
                phase = "shortcal"
            elif count[task] >= limits[task]:
                continue
            label = 3 if task == "generate_topic" else 1 if task in ("paraphrase","polish_token") else 2
            if task == "paraphrase":
                text = sentence_proxy(src, text)
                if not text or canonical(src) == canonical(text):
                    continue
            sub = sample["sub_source"]
            reg = N if sub in PROSE else R if sub == "ELI5" else P
            info = dict(prompt=group, sub_source=sub, domain=sample["domain"])
            source = row(src, group, "GRADTEX", reg, 0, "paired_original", style="human", **info)
            edit = row(text, group, "GRADTEX", reg, label,
                       "sentence_proxy" if task == "paraphrase" else task,
                       sample["generator_model"], style="informal" if "informal" in task else task, **info)
            count["style" if phase == "style" else "short-"+task if phase == "shortcal" else task] += 1
            seen.add(group)
            yield phase, [source, edit]


def extra(seen):
    with (BASE / "ultrachat.slice").open("rb") as stream:
        for line in stream:
            if not line.endswith(b"\n"):
                break
            sample = json.loads(line)
            group = digest(canonical(sample["instruction"]))
            if group in seen:
                continue
            found = []
            for completion in sample["completions"]:
                text, model = completion["response"], completion["model"]
                if model not in ("gpt-3.5-turbo","gpt-4") or not 60 <= len(WORD.findall(text)) <= 500:
                    continue
                if re.search(r"https?://|@|[0-9]{7,}|`{3}", text) or not english_supported(text):
                    continue
                plain = bool(re.search(r"plain|simpl|convers|informal|casual|friend|person|style|tone|voice",
                                       sample["instruction"], flags=re.I))
                found.append(row(text, group, "UltraFeedback", R, 3, "ultrachat", model,
                                 prompt=sample["instruction"], style="plain_request" if plain else "legacy"))
            if found:
                seen.add(group)
                yield "extra", found
    seeds = defaultdict(list)
    for item in lines(SRC / "maabench_id.jsonl"):
        if item["split"] != "train" or item["role"] != "train" or item["domain"] != "comment":
            continue
        g = digest("maa-"+item["seed_id"])
        if g in seen or (g not in seeds and len(seeds) >= 200):
            continue
        if 60 <= len(WORD.findall(item["text"])) <= 500 and english_supported(item["text"]):
            seeds[g].append(row(item["text"], g, "MAABench", N, 3, "comment", item["model"],
                                prompt="maa/"+item["seed_id"], style="comment"))
    for group, values in seeds.items():
        seen.add(group)
        yield "extra", values
    for plan in plans():
        item = json.loads((OUT / "generation" / (plan["key"] + ".json")).read_text())
        if item["model"] != MODEL or item["digest"] != DIGEST or any(item[k]!=v for k,v in plan.items()):
            raise ValueError("Local model or prompt plan changed")
        if item["stop"] != "stop" or not english_supported(item["text"]) or len(WORD.findall(item["text"])) < 50:
            continue
        g = digest(canonical(item["prompt_text"]))
        yield "style" if plan["part"] == "style" else "extra", [
            row(item["text"], g, "LocalQwen", N, 3, "style_instructed", MODEL, prompt=item["prompt_text"],
                style=item["style"], brief=item["brief"], seed=item["seed"], short_target=item["short_target"])]


def guard_docs(items):
    """Treat both unmodified and masked texts as possible copies."""
    for r in items:
        yield r["text"]
        if canonical(clean(r["text"])) != canonical(r["text"]):
            yield clean(r["text"])


def exclusion(groups, reserved):
    """All new-to-old and new-to-new comparisons in sparse blocks. No predictor inputs."""
    refs, labels, candidates = [], [], []
    for g, items in groups.items():
        for t in guard_docs(items):
            refs.append(canonical(t))
            labels.append(g)
    n = len(labels)
    refs.extend(reserved)
    matrix = TfidfVectorizer(sublinear_tf=True, max_df=.02, norm="l2", lowercase=False).fit_transform(refs)
    refs.clear()
    parents = {g:g for g in groups}
    def root(g):
        while parents[g] != g:
            parents[g] = parents[parents[g]]
            g = parents[g]
        return g
    excluded = set()
    trans = matrix.T.tocsr()
    edges = 0
    for start in range(0,n,128):
        sim = (matrix[start:min(n,start+128)] @ trans).tocoo()
        mask = (sim.data >= .85) & (sim.row + start < sim.col)
        for i, j in zip(sim.row[mask]+start, sim.col[mask]):
            edges += 1
            if j >= n:
                excluded.add(labels[i])
            else:
                a, b = sorted((root(labels[i]), root(labels[j])))
                parents[b] = a
    veto = {root(g) for g in excluded}
    return {g:root(g) for g in groups}, veto, dict(vectors=matrix.shape[0], candidates=n,
                candidate_edges=edges, excluded_components=len(veto), cosine=.85, max_df=.02)


def run():
    OUT.mkdir(exist_ok=True)
    if (OUT / "lineage.json").exists():
        raise RuntimeError("Strict inputs already bound to a checkpoint")
    manifest = json.loads((ROOT / "eval/results/v3-splits.json").read_text())
    frozen = {}
    reserved, known, blocks, index = set(), set(), set(), set()
    def lock(r):
        known.update(keys(r))
        for text in guard_docs([r]):
            canonical_text = canonical(text)
            reserved.add(canonical_text)
            known.add(("identity",digest(canonical_text)))
            blocks.update(hashes(terms(text),20))
    for p in PARTS:
        if sha(BASE / f"{p}.jsonl") != manifest["parts"][p]["sha256"]:
            raise ValueError("Frozen split changed")
        for r in lines(BASE / f"{p}.jsonl"):
            lock(r)
            index.add(r["group"])
    # Also veto full prompts and underlying GRADTEX source texts.
    for r in pq.read_table(SRC / "beemo.parquet", columns=["prompt"]).to_pylist():
        reserved.add(canonical(r["prompt"]))
    for name in ("train","validation","test"):
        for batch in pq.ParquetFile(SRC/(name+".parquet")).iter_batches(2048,columns=["human_source_text","text"]):
            for r in batch.to_pylist():
                orig = canonical(r["human_source_text"] or r["text"])
                if digest(orig) in index:
                    reserved.update((orig,canonical(r["text"])))
    for file in (ROOT / "data/sg22/fixtures.json", BASE / "screens.json"):
        for r in json.loads(file.read_text(encoding="utf8")):
            lock(row(r["text"], digest(canonical(r["text"])), "veto", N, 0, "veto"))
    print("Frozen vetoes", len(reserved), len(known), len(blocks), flush=True)
    pending, groups, dropped = {}, {}, Counter()
    for stream in (grad, extra):
        for phase, items in stream(index):
            g = items[0]["group"]
            if g in groups:
                raise ValueError("Repeated group")
            ids = {k for r in items for k in keys(r)}
            if ids & known or any(h in blocks for t in guard_docs(items) for h in hashes(terms(t),1)):
                dropped["frozen"] += len(items)
                continue
            groups[g], pending[g] = items, phase
    print("Candidate groups", len(groups), flush=True)
    roots, veto, stats = exclusion(groups, reserved)
    owners, final, claimed = {}, defaultdict(list), {}
    for phase in ("style","shortcal","extra"):
        kept, quotes = set(), set()
        for g, items in groups.items():
            if pending[g] != phase:
                continue
            ids = {k for r in items for k in keys(r)}
            for text in guard_docs(items):
                ids.add(("identity", digest(canonical(text))))
            component = roots[g]
            ids.add(("cluster", component))
            if component in veto or ids & known or any(h in blocks for t in guard_docs(items) for h in hashes(terms(t),1)):
                dropped["component_or_shared"] += len(items)
                continue
            if len({canonical(r["text"]) for r in items}) != len(items):
                dropped["duplicate"] += len(items)
                continue
            for r in items:
                r["cluster"] = component
                final[phase].append(r)
            kept.update(ids)
            for text in guard_docs(items):
                quotes.update(hashes(terms(text),20))
        claimed[phase] = kept
        known.update(kept)
        blocks.update(quotes)
    overlaps = {a+"-"+b:len(claimed[a] & claimed[b]) for a,b in combinations(claimed,2)}
    if any(overlaps.values()):
        raise ValueError("New partitions overlap")
    for phase, minimum in (("style",64), ("extra",96)):
        if sum(r["source"] == "LocalQwen" for r in final[phase]) < minimum:
            raise RuntimeError("Insufficient local style rows")
    if len(final["extra"]) % 2:
        i = next(i for i, r in enumerate(final["extra"]) if r["source"] == "UltraFeedback")
        final["extra"].pop(i)
    train = list(lines(BASE / "train.jsonl")) + final["extra"]
    if len(train) > 40000:
        raise RuntimeError("Training budget exceeded")
    final["train"] = train
    report = dict(parts={part:save_rows(part, data) for part,data in final.items()}, added_exclusions=dropped,
                  original_sha256={p:manifest["parts"][p]["sha256"] for p in PARTS}, fresh_intersections=overlaps,
                  clustering=stats, full_writer_and_prompt_identity_verified=False, checkpoint=sha(BASE / "final.safetensors"),
                  generation_plan=sha(Path(__file__).with_name("sg3_strict_generate.py")), local_digest=DIGEST)
    (OUT / "strict-splits.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    for p, sub in report["parts"].items():
        print(p, sub["rows"], sub["source"], sub["short60_79"], flush=True)
    print("Exclusions", dropped, stats, flush=True)


if __name__ == "__main__":
    run()
