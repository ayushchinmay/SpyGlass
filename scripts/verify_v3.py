"""Independent, text-free local preflight. Abort on split drift or overlap."""
from collections import Counter
from itertools import combinations
import json
from prepare_v3 import OUT, ROOT, ROWS, lines, sha, digest, canonical, ALLOWED


def require(value, message):
    if not value:
        raise ValueError(message)


def verify():
    report = json.loads((ROOT/'eval/results/v3-splits.json').read_text(encoding='utf8'))
    cache = json.loads((OUT/'cluster-cache.json').read_text(encoding='utf8'))
    require(report['clustering']==cache['stats'], 'Similarity audit changed')
    for f,wanted in report['inputs'].items():
        require(sha(ROOT/f)==wanted, 'Source changed '+f)
    sets = {}
    for phase in ('train','fit','cal','test'):
        f = OUT/(phase+'.jsonl')
        require(sha(f)==report['parts'][phase]['sha256'], 'Split changed '+phase)
        ids, strings, writers, clusters = set(),set(),set(),set()
        counts, books, paired = Counter(), set(), set()
        originals = set()
        for r in lines(f):
            t = digest(canonical(r['text']))
            require(t not in strings,'Duplicate content')
            strings.add(t)
            ids.update(r.get(k) for k in ('original','prompt','tree','group'))
            writers.update(r['authors'])
            g, src = r['group'], r['source']
            counts[src]+=1
            if src in ('BEEMO','GRADTEX'):
                require(r['cluster']==cache['roots'][g],'Invalid cluster')
                clusters.add(r['cluster'])
                if phase!='test':
                    require(r['cluster']!=cache['roots']['fixture'],'Fixture leak')
            if src=='BEEMO':
                require(phase==('train','train','train','cal','test')[int(g[:8],16)%5], 'Prompt split')
                if phase!='test' and r['level']:
                    require(r['generator'] in ALLOWED,'Unlicensed generator')
            if src=='GRADTEX' and phase=='train':
                if r['level']==0:
                    require(t==g,'Unmatched source')
                    originals.add(g)
                else:
                    paired.add(g)
            if src=='Gutenberg':
                require(phase=='test' and r['genre']=='classic literature','External holdout changed')
                books.add(r['author_name'])
            if src=='Re3':
                require(r['authors'] and r['original']!=t and r['doi'],'Revision provenance')
        require(paired==originals, 'Orphaned GRADTEX training examples')
        if phase=='test':
            require(len(books)==5, 'External author set missing')
            expected=Counter(r['source'] for name in ('test','audit') for r in lines(ROWS/(name+'.jsonl'))
                             if r['source']!='BEEMO' or int(r['group'][:8],16)%5==4)
            require(all(counts[k]==v for k,v in expected.items()),'Frozen cohort shrank')
        ids.discard(None)
        sets[phase] = ids|strings, writers, clusters
        print(phase, len(strings), 'pairs',len(paired), 'author keys',len(writers),'components',len(clusters))
    for a,b in combinations(sets,2):
        for first,second in zip(sets[a],sets[b]):
            require(not first.intersection(second), 'Overlap '+a+' / '+b)
    print('All six comparisons passed for supplied keys. Anonymous authors remain unverifiable.')


if __name__=='__main__':
    verify()
