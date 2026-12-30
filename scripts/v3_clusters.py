"""Cross-corpus exclusion graph. Features never enter training or model calibration."""
from collections import Counter
import json
import numpy as np
import pyarrow.parquet as pq
from sklearn.feature_extraction.text import TfidfVectorizer

from prepare_rows import canonical, digest, SRC


def clusters(pools, fixtures, out):
    parents, owner, values = {}, {}, []

    def root(x):
        while parents[x] != x:
            parents[x] = parents[parents[x]]
            x = parents[x]
        return x

    def link(a, b):
        a, b = sorted((root(a),root(b)))
        parents[b] = a

    def include(group, text):
        parents.setdefault(group,group)
        if text:
            s = canonical(text)
            k = digest(s)
            if k in owner:
                link(group,owner[k])
            else:
                owner[k] = group
                values.append(s)

    wanted = {g for pool in pools.values() for g,items in pool.items()
              if items[0]['source'] in ('GRADTEX','BEEMO')}
    for name in ('train','validation','test'):
        cols = ['text','human_source_text']
        for b in pq.ParquetFile(SRC/(name+'.parquet')).iter_batches(1024,columns=cols):
            for r in b.to_pylist():
                original = r['human_source_text'] or r['text']
                g = digest(canonical(original))
                if g in wanted:
                    include(g,original)
                    include(g,r['text'])
    # Use every BEEMO prompt as an exclusion key, even for answers too short
    # to use. Index only responses included by the licensed train/eval filters.
    for r in pq.read_table(SRC/'beemo.parquet',columns=['prompt_id','prompt']).to_pylist():
        include(digest(r['prompt_id']), r['prompt'])
    for pool in pools.values():
        for group,items in pool.items():
            if group in wanted:
                for r in items:
                    include(group,r['text'])
    for r in fixtures:
        include('fixture',r['text'])
    groups = list(owner.values())
    key = digest('sg3-unigram-002-v1'+''.join(k+v for k,v in owner.items()))
    cache = out/'cluster-cache.json'
    if cache.exists():
        record = json.loads(cache.read_text(encoding='utf8'))
        if record['key']==key:
            return record['roots'], record['stats']
    print('TF-IDF', len(groups), 'documents',flush=True)
    vectorizer = TfidfVectorizer(max_df=.02, sublinear_tf=True, norm='l2', lowercase=False)
    x = vectorizer.fit_transform(values)
    del values
    edges = 0
    # All pairs at or above the threshold, including within-split links for
    # transitive closure. Sparse blocks avoid an N by N dense similarity grid.
    trans = x.T.tocsr()
    for start in range(0,len(groups),256):
        sim = (x[start:start+256] @ trans).tocoo()
        hits = (sim.data >= .85) & (sim.row + start < sim.col)
        edges += int(hits.sum())
        for i,j in zip(sim.row[hits]+start,sim.col[hits]):
            link(groups[i],groups[j])
    roots = {g:root(g) for g in parents}
    sizes = Counter(roots.values())
    stats = dict(vectors=x.shape[0],features=x.shape[1],cosine_min=.85,
                 zero_vectors=int(np.sum(np.diff(x.indptr)==0)),max_df=.02,
                 edges=edges,groups=len(roots),components=len(sizes),
                 multi_group_components=sum(n>1 for n in sizes.values()),largest=max(sizes.values()))
    cache.write_text(json.dumps(dict(key=key,roots=roots,stats=stats)),encoding='utf8')
    print(stats,flush=True)
    return roots,stats
