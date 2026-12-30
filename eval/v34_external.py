"""Offline matched replay. Run from repository root with the September parquet in data/sg34/comparison."""
import hashlib,json,sys
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
P=ROOT/'data/sg34/comparison'
REV='b9b05ea7923bbbcf54856a853eb3963da0fd9b4e'
SHA='aa57e91849693e99b2cb468360aaa8b082c91708e66a2a469c7ddbb4c07b8b5a'
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT)]
def digest(data):return hashlib.sha256(data).hexdigest()
def read(name):return json.loads((P/name).read_text(encoding='utf8'))
def write(name,value):
    path=P/name
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value,allow_nan=False),encoding='utf8')
    tmp.replace(path)

def data():
    import pyarrow.parquet as pq
    path=P/'benchmark.parquet'
    assert digest(path.read_bytes())==SHA
    rows=pq.read_table(path).to_pylist()
    assert len(rows)==2572 and len({r['id'] for r in rows})==2572
    rows=[r for r in rows if r['text_available'] and r['lang']=='en']
    assert len(rows)==len(set(r['text_sha256'] for r in rows))==1561
    for r in rows:
        assert digest(r['text'].encode())==r['text_sha256']
        assert not r['in_pangram_subset'] or (r['pangram_label'] and r['gptzero_label'] and r['zerogpt_label'])
    return sorted(rows,key=lambda r:not r['in_pangram_subset'])

def prepare():
    from sg31_stack import coverage
    rows=data()
    _,eligible,_=coverage([r['text'] for r in rows])
    cases=[dict(id=r['id'],text=r['text'],text_sha256=r['text_sha256'],matched=r['in_pangram_subset'])
           for r,e in zip(rows,eligible,strict=True) if e]
    for flag in (True,False):
        print('Matched only' if flag else 'English',Counter(r['label'] for r,e in zip(rows,eligible) if e and (not flag or r['in_pangram_subset'])))
    print('Eligible',len(cases),'max chars',max(len(x['text']) for x in cases),'CR',sum('\r' in x['text'] for x in cases))
    assert len(cases)>250
    write('eligible.json',cases)

def replay():
    from sg34_local import torch,analyze,offline
    import shutil,time,math
    from sg31_desklib import psutil
    gb=1024**3
    free,total=torch.cuda.mem_get_info()
    if free<10.5*gb:raise RuntimeError('Insufficient reserve')
    torch.cuda.set_per_process_memory_fraction(8*gb/total)
    def check():
        free=torch.cuda.mem_get_info()[0]/gb
        mem=psutil.Process().memory_info().rss/gb
        peak=torch.cuda.max_memory_allocated()/gb
        if free<2.5 or mem>16 or shutil.disk_usage(P).free<30*gb:raise RuntimeError('Resource stop')
        print('GiB free GPU, peak GPU, RSS',round(free,2),round(peak,2),round(mem,2),flush=True)
    def run(rows):
        check()
        start=time.monotonic()
        with offline():
            batch=list(analyze([r['text'] for r in rows],device='cuda'))
        for y,r in zip(batch,rows,strict=True):
            assert 'error' not in y and not y['provisional']
            assert all(math.isfinite(y[k]) for k in ('editing','generation','extent'))
            y.pop('tokens')
            y.update(id=r['id'],sha256=digest(r['text'].encode()))
        print(len(rows),'cases in',round(time.monotonic()-start,1),'s',flush=True)
        check()
        return batch
    refs=read('local.json')
    pilot=read('inputs.json')
    indices=[0,3,7,23,34,36]
    preds=run([pilot[i] for i in indices])
    for i,r in zip(indices,preds,strict=True):
        assert r['sha256']==refs[i]['sha256'] and r['verdict']==refs[i]['verdict'],r['id']
    print('Pilot matches CPU',flush=True)
    rows=read('eligible.json')
    for i in range(0,len(rows),300):
        part=rows[i:i+300]
        name=f'local-{i:04d}.json'
        if (P/name).exists():
            for r,s in zip(part,read(name),strict=True):
                assert (r['id'],r['text_sha256'])==(s['id'],s['sha256'])
            continue
        write(name,run(part))
        print(name,'saved',flush=True)
        torch.cuda.empty_cache()

def overlaps(cases):
    def key(t):return digest(' '.join(t.casefold().split()).encode())
    ids={key(r['text']):r['id'] for r in cases}
    files=['sg30/train','sg30/strict/train','sg30/fit','sg30/cal','sg31/train','sg31/tune',
           'sg31/valid','sg32/development']
    results={}
    for name in files:
        with (ROOT/'data'/(name+'.jsonl')).open(encoding='utf8') as f:
            hits={ids[h] for line in f if (h:=key(json.loads(line)['text'])) in ids}
            results[name]=sorted(hits)
    results['sg33/b/extra']=sorted({ids[h] for text in read('../../sg33/b/extra.json').values() if (h:=key(text)) in ids})
    return results

def report():
    cases=read('eligible.json')
    allrows={r['id']:r for r in data()}
    assert len(cases)==len(set(r['id'] for r in cases))==1485
    matched=[r for r in cases if r['matched']]
    assert len(matched)==299
    for r in cases:
        ref=allrows[r['id']]
        assert (ref['text_sha256'],ref['in_pangram_subset'])==(digest(r['text'].encode()),r['matched'])
        assert r['text_sha256']==ref['text_sha256']
    flags={'Lightly AI-Assisted':'mixed','Moderately AI-Assisted':'mixed','Heavily AI-Assisted':'mixed',
           'AI-Generated':'ai','Possible AI / Review':'review','Inconclusive':'review','Human Written':'human'}
    build=digest((ROOT/'frontend/dist-pages/index.html').read_bytes())
    models={}
    for name,filename,inputs in [('strict','browser',cases),('balanced','balanced',matched),
                                 ('conservative','conservative',matched),('local','local',cases)]:
        if name=='local':
            rows=[r for i in range(0,len(cases),300) for r in read(f'local-{i:04d}.json')]
        else:
            rows=[json.loads(line) for line in (P/(filename+'.jsonl')).read_text(encoding='utf8').splitlines()]
            assert all(r['model'].strip().lower() in ({'sg-2.3 · strict','sg-2.3 · aggressive (higher false alerts)'} if name=='strict' else {'sg-2.3 · '+name}) and r['build']==build for r in rows)
        for x,y in zip(inputs,rows,strict=True):
            assert (x['id'],x['text_sha256'])==(y['id'],y['sha256'])
        models[name]={r['id']:r['verdict'] for r in rows}
    result=[]
    for x in cases:
        r=allrows[x['id']]
        item={k:r[k] for k in ('id','text_sha256','label','group','vendor')}
        item['slice']=r['group'] if r['label']=='ai' else r['label']
        item['verdicts']={name:s[r['id']] for name,s in models.items() if r['id'] in s}
        item['votes']={k:flags[v] for k,v in item['verdicts'].items()}
        for ext in ('pangram','gptzero','zerogpt'):
            vote=r[ext+'_label']
            if vote is not None:
                assert vote in ('ai','mixed','human')
                item['votes'][ext]=vote
        result.append(item)
    def counts(rows):
        stats={}
        for model in ('strict','balanced','conservative','local','pangram','gptzero','zerogpt'):
            if not all(model in r['votes'] for r in rows):continue
            table={}
            for group in sorted(set(r['slice'] for r in rows)):
                votes=[r['votes'][model] for r in rows if r['slice']==group]
                table[group]={'n':len(votes),'any_ai':sum(v in ('ai','mixed') for v in votes),
                              **{k:votes.count(k) for k in ('ai','mixed','human','review')}}
            stats[model]=table
        return stats
    summaries={k:counts([r for r in result if k in r['votes']]) for k in ('pangram','gptzero','zerogpt')}
    assert sum(c['n'] for c in summaries['pangram']['local'].values())==299
    print('Matched counts (any AI, AI only, reviews, n)')
    for model,a in summaries['pangram'].items():
        print(model, {k:(g['any_ai'],g['ai'],g['review'],g['n']) for k,g in a.items()})
    for subset in ('gptzero','zerogpt'):
        for m,g in summaries[subset].items():
            print(subset,m,{k:(a['any_ai'],a['n']) for k,a in g.items()})
    overlap=overlaps(cases)
    print('Casefold, whitespace-normalized matches',overlap)
    path=ROOT/'eval/results/v34-external.json'
    path.write_text(json.dumps(dict(source='https://github.com/wasitaigenerated/ai-text-detection-benchmark/tree/'+REV+'/2026-09',
        attribution='WasItAIGenerated, September 2026. Results CC BY 4.0, https://creativecommons.org/licenses/by/4.0/. English available eligible subset, regrouped with SpyGlass labels. No texts.',
        parquet_sha256=SHA,index_sha256=build,overlap=overlap,summaries=summaries,rows=result),
        ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8')

if __name__=='__main__':
    {'prepare':prepare,'replay':replay,'report':report}[sys.argv[1]]()
