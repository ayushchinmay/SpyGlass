"""Seeded stratified cases shared by PyTorch and the browser audit."""
from collections import defaultdict
import json
import random


def cases(DATA):
    strata = defaultdict(list)
    with (DATA/'test.jsonl').open(encoding='utf8') as f:
        for i,line in enumerate(f):
            row=json.loads(line)
            if row['source'] in {'GRADTEX','BEEMO','OASST','Re3'} and len(row['text'].split())>=80:
                strata[row['register']+str(row['level'])].append(dict(text=row['text'],id=i))
    rng=random.Random(300)
    samples=[r for s in sorted(strata) for r in rng.sample(strata[s],45)]
    assert len(samples)==540
    rng.shuffle(samples)
    return samples
