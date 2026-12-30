"""Pre-register disjoint Desklib adaptation inputs. Never open held-out test writing here."""
from collections import defaultdict,Counter
from itertools import combinations
from pathlib import Path
import json, random, re
from prepare_v3 import ROOT, OUT as PRIOR, lines, keys, sha, digest, canonical, N,P,R
from sg3_clean import clean

OUT=ROOT/'data/sg31'
SEED=3107001

def ids(r):
    yield from keys(r)
    if r.get('cluster'):
        yield 'identity',r['cluster']
    yield 'identity',digest(canonical(clean(r['text'])))


def write_rows(path,rows):
    temp=path.with_suffix('.tmp')
    with temp.open('w',encoding='utf8',newline='\n') as f:
        for row in rows:
            f.write(json.dumps(row,ensure_ascii=False)+'\n')
    if path.exists() and sha(temp)!=sha(path):
        raise ValueError('Would replace a frozen split '+path.name)
    temp.replace(path)
    return dict(rows=len(rows),sha256=sha(path),source=Counter(r['source'] for r in rows),
                level=Counter(r['level'] for r in rows),register=Counter(r['register'] for r in rows))


def run():
    OUT.mkdir(parents=True,exist_ok=True)
    old=json.loads((ROOT/'eval/results/v3-splits.json').read_text())
    exp=json.loads((ROOT/'eval/results/v3-strict-splits.json').read_text())
    for file,entry in [(PRIOR/'strict/train.jsonl',exp['parts']['train'])]+[
            (PRIOR/(part+'.jsonl'),old['parts'][part]) for part in ('fit','cal')]:
        if sha(file)!=entry['sha256']:raise ValueError(file)
    rng=random.Random(SEED)
    data=list(lines(PRIOR/'strict/train.jsonl'))
    for i,r in enumerate(data):r['sg31_index']=i
    fit=list(lines(PRIOR/'fit.jsonl'))
    for i,r in enumerate(fit):r['sg31_index']=i
    cal=list(lines(PRIOR/'cal.jsonl'))
    rng.shuffle(data)
    rng.shuffle(fit)
    # Route whole connected components, including shared authors and prompts.
    combined=data+fit+cal
    parents=list(range(len(combined)))
    def find(i):
        while parents[i]!=i:
            parents[i]=parents[parents[i]]
            i=parents[i]
        return i
    seen={}
    for i,r in enumerate(combined):
        for k in ids(r):
            a,b=find(i),find(seen.setdefault(k,i))
            if a!=b:parents[max(a,b)]=min(a,b)
    groups=defaultdict(list)
    for i,r in enumerate(combined):
        r['_id']=find(i)
        groups[find(i)].append(r)
    locked={r['_id'] for r in cal}
    pool={r['_id'] for r in fit}-locked
    mine=[]
    taken=locked|pool
    def add(s,n,predicate):
        selected=0
        for r in data:
            if selected>=n:break
            if r['_id'] in taken or not predicate(r):continue
            taken.add(r['_id'])
            s.append(r)
            selected+=1
        if selected!=n:raise ValueError((source,n,selected))
    for source,reg,n in [('BEEMO',R,78),('OASST',R,40),('GRADTEX',N,60),('GRADTEX',P,32),('Re3',P,24)]:
        def allowed(r):
            t=clean(r['text'])
            return (r['level']==0 and r['source']==source and r['register']==reg and
                    85<=len(t.split())<=175 and not re.search(r'@|<[^>]+>|[0-9]{7,}',t) and
                    (reg!=N or re.search(r'\b(?:I|my|we|our|me)\b',t,re.I)))
        add(mine,n,allowed)
    replay=[]
    # Keep one genuine human draft paired with each sampled edit.
    for level,n in [(1,390),(2,360)]:
        pairs=0
        for r in data:
            if pairs>=n:break
            if r['_id'] in taken or r['level']!=level:continue
            human=next((v for v in groups[r['_id']] if v['level']==0 and v['group']==r['group']),None)
            if not human:continue
            replay.extend([human,r])
            taken.add(r['_id'])
            pairs+=1
        if pairs!=n:raise ValueError('Missing pairs')
    for source,level,n in [('Re3',0,50),('OASST',0,150),('BEEMO',0,210),('GRADTEX',0,250),
                           ('UltraFeedback',3,400),('MAABench',3,320),('GRADTEX',3,250),
                           ('BEEMO',3,90),('SciDet',3,80),('Ghostbuster',3,80),('LocalQwen',3,80)]:
        add(replay,n,lambda r:r['source']==source and r['level']==level)
    # Distillation candidates are a separate reserve. No teacher targets yet.
    reserve=[r for r in data if r['_id'] not in taken]
    valid=[]; tune=[]; used=set()
    for subset,counts in [(valid,[220,75,100,115]),(tune,[950,300,650,400])]:
        for level,n in enumerate(counts):
            for r in fit:
                if not n:break
                if r['level']!=level or r['_id'] in used or r['_id'] not in pool:continue
                if len(clean(r['text']).split())<80:continue
                subset.append(r)
                used.add(r['_id'])
                n-=1
            if n:raise RuntimeError(('fit unavailable',level,n))
    subsets=dict(mine=mine,replay=replay,valid=valid,tune=tune,distill_reserve=reserve,cal=cal)
    mapping={p:{r['_id'] for r in rows} for p,rows in subsets.items()}
    counters={f'{p}/{q}':len(mapping[p]&mapping[q]) for p,q in combinations(mapping,2)}
    if any(counters.values()):raise RuntimeError(counters)
    record=dict(seed=SEED,parts={},family_intersections=counters,
        inherited_vetoes=['v3-splits.json','v3-strict-splits.json'],calibration_source=old['parts']['cal']['sha256'],
        sealed_test_sha256=old['parts']['test']['sha256'],sealed_style_sha256=exp['parts']['style']['sha256'],
        caveat='No training on final test rows. Prior SG-3C has seen the adaptation pool. Missing writers cannot be verified.')
    for name,rows in subsets.items():
        if name=='cal':continue
        for r in rows:del r['_id']
        record['parts'][name]=write_rows(OUT/(name+'.jsonl'),rows)
        print(name,len(rows),record['parts'][name]['source'])
    record['replay_generators']=Counter(r.get('generator') or 'unspecified' for r in replay if r['level']==3)
    (ROOT/'eval/results/v31-splits.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf8',newline='\n')


if __name__=='__main__':
    run()
