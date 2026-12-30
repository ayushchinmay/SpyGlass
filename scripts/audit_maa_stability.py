"""Compare MAA1 whole-document matches with corroboration by both halves.

Offline research. Reads pinned local MAABench and review controls, prints counts
only. The calibration run never reads the held-out joint or test folds.
"""
import argparse
import json
import re
from collections import Counter
from hashlib import sha256

from train_maa import FAMILIES, ROOT, OUT, WORD, rows, key, read_model, logits, decisions, np

# The browser splits at a word boundary and preserves the original whitespace inside each half.
def halves(t):
    indices = [m.start() for m in WORD.finditer(t)]
    pos = indices[len(indices) // 2]
    return t[:pos].strip(), t[pos:].strip()


def score(samples, model):
    meta, weights, bias = model
    parts = [s for text, _ in samples for s in (text, *halves(text))]
    z = logits(parts, weights, bias)
    proba, pred, accepted = decisions(z, meta)
    which = pred[::3]
    values = proba.reshape(-1, 3, 5)
    agrees = (values[:, 1:].argmax(axis=2) == which[:, None]).all(axis=1)
    support = values[:, 1:].max(axis=2).min(axis=1)
    label = np.array([label for _, label in samples])
    return which == label, accepted[::3], agrees, support


def summarize(scores, cut):
    correct, base, agrees, support = scores
    keep = base if cut < 0 else base & agrees & (support >= cut)
    return dict(n=len(base), named=int(keep.sum()), correct=int((correct & keep).sum()),
                wrong=int((~correct & keep).sum()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--test', type=float, help='Frozen minimum support in each half')
    parser.add_argument('--pilot', action='store_true')
    args = parser.parse_args()
    dev = args.test is None
    model = read_model(OUT / 'maa.bin')
    assert sha256((OUT / 'maa.bin').read_bytes()).hexdigest() == json.loads((OUT / 'audit.json').read_text())['sha256']
    seen, seeds = set(), set()
    candidates = []
    for x in rows('id'):
        if x['split'] in ('train', 'val'):
            if dev and x['split'] == 'val':
                candidates.append(x)
            else:
                seeds.add(x['seed_id'])
                seen.add(key(x['text']))
    if not dev:
        candidates = list(rows('joint'))
    assert not seeds.intersection(x['seed_id'] for x in candidates)
    labeled = []
    for x in candidates:
        # Sample complete seed groups prior to checking the predictions.
        if int(sha256(x['seed_id'].encode()).hexdigest()[:8], 16) % (4 if dev else 6):
            continue
        t = x['text'].strip()
        if len(WORD.findall(t)) >= 100 and key(t) not in seen:
            labeled.append((t, FAMILIES.index(x['source'])))
    seen.update(key(t) for t, _ in labeled)
    negatives = {'human': [], 'outside': []}
    groups = set()
    if not dev:
        with (ROOT/'eval/rows/cal.jsonl').open('rb') as f:
            for line in f:
                x = json.loads(line)
                groups.add(x['group'])
                seen.add(key(x['text']))
    with (ROOT/'eval/rows'/('cal.jsonl' if dev else 'test.jsonl')).open('rb') as f:
        for line in f:
            r = json.loads(line)
            kind = r['label']
            if kind == 'ai' and re.search('gemma|qwen|deepseek', str(r.get('generator')), re.I):
                kind = 'outside'
            if kind not in negatives or len(negatives[kind]) >= 400 or r['group'] in groups:
                continue
            t = r['text'].strip()
            if key(t) in seen or len(WORD.findall(t)) < 100:
                continue
            negatives[kind].append((t, -1))
            seen.add(key(t))
            groups.add(r['group'])
    print('Calibration' if dev else 'Test', Counter(label for _, label in labeled), flush=True)
    sets = {'families': labeled, **negatives}
    totals = {name: score(items[:8] if args.pilot else items, model) for name,items in sets.items()}
    for cut in ([-1, 0, .5, .65, .8, .9] if dev else [-1, args.test]):
        print(json.dumps(dict(half_support=cut, **{k:summarize(v,cut) for k,v in totals.items()})))


if __name__ == '__main__':
    main()
