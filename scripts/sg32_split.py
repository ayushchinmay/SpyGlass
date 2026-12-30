"""Build isolated 3.2 development families. No benchmark predictions enter this job."""
import csv,json,random,re,sys
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
import pyarrow.parquet as pq
from prepare_v3 import ROOT,OUT as BASE,SRC,N,P,R,lines,canonical,digest,sha,row,hashes,terms
from sg3_strict_data import exclusion,guard_docs
from sg3_clean import clean
from backend.detection.stats import english_supported,WORD

WORK=ROOT/'data/sg32'
OLD=ROOT/'data/sg31'
REPORT=ROOT/'eval/results'
MAGE='07b95008964d6be412aa764aa1e515d652c345305cebc522a7612c6015ba373a'
SEED=320624


def read(p):return json.loads(p.read_text(encoding='utf8'))


def ids(r):
    for k in ('group','prompt','tree','cluster','original'):
        if r.get(k):yield r[k]
    yield from r.get('authors',[])
    for t in guard_docs([r]):
        if t:yield digest(canonical(t))


def valid(t):
    t=clean(t)
    return 80<=len(WORD.findall(t))<=900 and english_supported(t)


def lock():
    """One-way veto for training, validation, evaluation, probes and underlying drafts."""
    reserved=set()
    known=set()
    pinned=read(REPORT/'v31-splits.json')
    roles=read(OLD/'local/calibration.json')['roles']
    assert sha(OLD/'local/calibration.json')==read(REPORT/'v31-fit.json')['calibration_sha256']
    assert sha(BASE/'test.jsonl')==pinned['sealed_test_sha256']
    assert sha(BASE/'strict/style.jsonl')==pinned['sealed_style_sha256']
    sources={}
    def block(r):
        for k in ('group','prompt','tree','cluster','original'):
            if r.get(k):known.add(r[k])
        known.update(r.get('authors',[]))
        t=r['text']
        raw=canonical(t)
        if raw in reserved:return
        known.add(digest(raw))
        reserved.add(raw)
        masked=canonical(clean(t))
        if masked and masked!=raw:
            known.add(digest(masked))
            reserved.add(masked)
    for path in [BASE/(p+'.jsonl') for p in ('test','fit','train','strict/train','strict/style','strict/shortcal')]+[
            OLD/(p+'.jsonl') for p in ('train','valid','tune','mine')]+[
            ROOT/'eval/rows'/(p+'.jsonl') for p in ('fit','train')]:
        sources[path.relative_to(ROOT).as_posix()]=sha(path)
        for r in lines(path):block(r)
        print(path.relative_to(ROOT),len(reserved),flush=True)
    for path in (BASE/'screens.json',BASE/'blind.json',ROOT/'data/sg22/fixtures.json'):
        sources[path.relative_to(ROOT).as_posix()]=sha(path)
        for r in read(path):block(r)
    available=[]
    if sha(BASE/'cal.jsonl')!=pinned['calibration_source']:raise ValueError('Upstream calibration changed')
    for r,role in zip(lines(BASE/'cal.jsonl'),roles,strict=True):
        if role!='threshold':block(r)
        else:available.append(r)
    # Include whole train and test parquet sources, even rows omitted from the benchmark.
    origins={}
    for name in ('train','validation','test'):
        path=SRC/(name+'.parquet')
        sources[path.relative_to(ROOT).as_posix()]=sha(path)
        for batch in pq.ParquetFile(path).iter_batches(1024,columns=['text','human_source_text']):
            for r in batch.to_pylist():
                src=r['human_source_text'] or r['text']
                g=digest(canonical(src))
                if name=='validation' and g not in known:
                    origins[g]=src
                    continue
                known.add(g)
                reserved.add(canonical(src))
                reserved.add(canonical(r['text']))
    for r in pq.read_table(SRC/'beemo.parquet',columns=['prompt_id','prompt']).to_pylist():
        if digest(r['prompt_id']) in known:reserved.add(canonical(r['prompt']))
    print('Veto pool',len(reserved),len(known),flush=True)
    return available,origins,known,reserved,sources


def candidates(available,origins,known):
    rng=random.Random(SEED)
    rng.shuffle(available)
    counts=Counter()
    for r in available:
        if not valid(r['text']):continue
        src=r['source']
        level=r['level']
        g=r['group']
        if level==0:
            if src in ('BEEMO','Re3','GRADTEX','OASST','Ghostbuster','SciDet'):yield [r]
        elif src=='GRADTEX' and level in (1,2):
            t=origins.get(g)
            if not t or not valid(t) or canonical(t)==canonical(r['text']):continue
            k=r['scenario']
            if level==2 and k!='rewrite_style_informal' and counts[k]>=80:continue
            counts[k]+=1
            human=row(t,g,src,r['register'],0,'paired_original',prompt=g)
            yield [human,r]
        elif src=='GRADTEX' and level==3:yield [r]
    # Use original MAGE train labels, never a GRADTEX test row.
    mage=WORK/'mage-train.csv'
    if sha(mage)!=MAGE:raise ValueError('MAGE snapshot changed')
    reservoirs=defaultdict(list)
    with mage.open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            m=re.fullmatch(r'(\w+)_machine_(specified|topical)_(gpt-3.5-trubo|text-davinci-00[23])',r['src'])
            if m and r['label']=='0':reservoirs[m.groups()].append(r['text'])
    for (domain,kind,model),texts in sorted(reservoirs.items()):
        rng.shuffle(texts)
        n=0
        for text in texts:
            if not valid(text):continue
            reg=P if domain=='xsum' else R if domain=='eli5' else N
            yield [row(text,digest(canonical(text)),'MAGE',reg,3,kind+'_prompt',
                       model.replace('trubo','turbo'),domain=domain)]
            n+=1
            if n>=30:break
    # Independent groups of actual early GPT-4 and GPT-3.5 completions.
    counts.clear()
    with (BASE/'ultrachat.slice').open('rb') as stream:
        for line in stream:
            if not line.endswith(b'\n'):break
            q=json.loads(line)
            g=digest(canonical(q['instruction']))
            if g in known:continue
            for c in q['completions']:
                model,t=c['model'],c['response']
                if model not in ('gpt-4','gpt-3.5-turbo') or counts[model]>=160:continue
                if not valid(t) or re.search(r'https?://|@|\x60{3}',t):continue
                counts[model]+=1
                yield [row(t,g,'UltraFeedback',R,3,'ultrachat',model,prompt=q['instruction'])]
                break
    counts.clear()
    for q in lines(SRC/'maabench_id.jsonl'):
        if q['role']!='train' or q['split']!='train':continue
        seed=q['seed_id']
        g=digest('maa-'+seed)
        key=q['domain'],q['model']
        if g in known or counts[key]>=18 or not valid(q['text']):continue
        counts[key]+=1
        yield [row(q['text'],g,'MAABench',N if q['domain']=='comment' else P,3,
                   q['domain'],q['model'],prompt='maa/'+seed)]


def assemble():
    if (WORK/'freeze.json').exists():raise RuntimeError('Calibration already locked')
    available,origins,known,reserved,sources=lock()
    groups={}
    rejected=Counter()
    for items in candidates(available,origins,known):
        g=items[0]['group']
        if g in groups:continue
        if any(k in known for r in items for k in ids(r)):
            rejected['identity']+=1
            continue
        groups[g]=items
    print('Candidates',len(groups),flush=True)
    # Index every sliding 20-token candidate block, probe every 20th reference.
    postings=defaultdict(set)
    for g,items in groups.items():
        for t in guard_docs(items):
            for h in hashes(terms(t),1):postings[h].add(g)
    blocked=set()
    for t in reserved:
        for h in hashes(terms(t),20):
            if h in postings:blocked.update(postings[h])
    del postings
    print('Quotation vetoes',len(blocked),flush=True)
    clusters,veto,info=exclusion(groups,sorted(reserved))
    parents={g:g for g in groups}
    def root(g):
        while parents[g]!=g:
            parents[g]=parents[parents[g]]
            g=parents[g]
        return g
    seen={}
    for g,items in groups.items():
        for k in [clusters[g],*(k for r in items for k in ids(r))]:
            a,b=root(g),root(seen.setdefault(k,g))
            parents[max(a,b)]=min(a,b)
    ban={root(g) for g in groups if g in blocked or clusters[g] in veto}
    rows=[]
    for g,items in groups.items():
        if root(g) in ban:continue
        # Fold 0 is reserved for the disagreement decision. Fit four OOF models on 1..4.
        fold=int(digest('sg32-'+root(g))[:8],16)%5
        for r in items:
            rows.append(dict(r,fold=fold,unit=root(g)))
    rng=random.Random(SEED)
    rng.shuffle(rows)
    out=WORK/'development.jsonl'
    tmp=out.with_suffix('.tmp')
    with tmp.open('w',encoding='utf8',newline='\n') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    if out.exists() and sha(out)!=sha(tmp):raise ValueError('Refuse to change an existing calibration split')
    tmp.replace(out)
    ids_by_fold=[{k for r in rows if r['fold']==i for k in ids(r)} for i in range(5)]
    collisions=sum(len(a&b) for a,b in combinations(ids_by_fold,2))
    overlaps=sum(len(a&known) for a in ids_by_fold)
    if collisions or overlaps:raise RuntimeError('Calibration overlap')
    counts=Counter(r['scenario'] for r in rows)
    summary=dict(seed=SEED,rows=len(rows),units=len({r['unit'] for r in rows}),sha256=sha(out),
                 old_calibration=sha(BASE/'cal.jsonl'),prior_roles=sha(OLD/'local/calibration.json'),
                 source=Counter(r['source'] for r in rows),scenario=counts,
                 generators=Counter(r['generator'] for r in rows if r['level']==3),
                 by_fold={str(i):Counter(str(r['level']) for r in rows if r['fold']==i) for i in range(5)},
                 tracked_sources=sources,mage_sha256=MAGE,calibration_fold_intersections=collisions,
                 exclusion_intersections=overlaps,excluded_identities=rejected,quote_veto=len(blocked),
                 similarity=info,excluded_components=len(ban),reference_vectors=len(reserved),
                 note='3.1 operating-point partition only, no old training, tuning or temperature rows. MAGE has no prompt or author ID.')
    if summary['source']['BEEMO']<60 or not all(counts[k] for k in ['specified_prompt','topical_prompt','polish_token','rewrite_style_informal','human_revision']):
        raise ValueError('Missing a required stratum')
    (REPORT/'v32-development.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf8',newline='\n')
    print(len(rows),summary['source'],summary['scenario'],summary['generators'],flush=True)


if __name__=='__main__':assemble()
