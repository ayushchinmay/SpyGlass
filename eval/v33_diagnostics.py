"""Paired changes on fixed documents and optional offline CPU replay. No model selection."""
import argparse
from collections import defaultdict
import numpy as np
from eval.v33_audit import prior,offline,check,BANDS,TRACKS,MODES
from sg33_fit import WORK,REPORT,PRE,BASE,read,sha,write,lines
from sg32_split import digest


def change(items,rng):
    matrix=np.array([x[1:] for x in items],dtype=int)
    grouped=defaultdict(lambda:np.zeros(4,dtype=int))
    for g,x,a,b in items:grouped[g]+=np.array([1,x,a,b])
    vec=np.array(list(grouped.values()))
    draws=[]
    for _ in range(20):
        selected=rng.integers(len(vec),size=(100,len(vec)))
        counts=vec[selected].sum(axis=1)
        draws.extend((counts[:,3]-counts[:,1])/counts[:,0])
    low,high=np.quantile(draws,[.025,.975])
    def flips(x,y):
        return [int(((x==0)&(y==1)).sum()),int(((x==1)&(y==0)).sum())]
    x,a,b=matrix.T
    return dict(n=len(items),clusters=len(vec),flagged=matrix.sum(0).tolist(),a_to_b=flips(a,b),
                baseline_to_b=flips(x,b),delta=float((b-x).mean()),interval=[float(low),float(high)])


def paired():
    runs=[read(REPORT/k) for k in ('v32-audit.json','v33a-audit.json','v33b-audit.json')]
    groups=defaultdict(list)
    for name,path in [('test',BASE/'test.jsonl'),('style',BASE/'strict/style.jsonl')]:
        preds=[p/(name+'.predictions.jsonl') for p in (PRE,WORK/'a',WORK/'b')]
        for j,run in enumerate(runs):
            pin=run['inputs'][name]
            check(sha(preds[j])==pin['output_sha256' if j==0 else 'output'],'row evidence')
            check(sha(path)==pin['source_sha256' if j==0 else 'source'],'group evidence')
        for i,(q,x,a,b) in enumerate(zip(lines(path),*map(lines,preds),strict=True)):
            check(digest(q['text'])==x['text_sha256']==a['text_sha256']==b['text_sha256'],'order')
            if not x['eligible']:continue
            flags=[int(prior.pos(y)) for y in [x['tracks']['union']['bands'][0],
                   a['tracks']['union'][2][0],b['tracks']['union'][2][0]]]
            g=q.get('cluster') or q.get('group') or f'{name}/{i}'
            def put(label):groups[label].append((g,*flags))
            if name=='style':
                if q['level']:put('Style')
                continue
            if q['source']=='GRADTEX':
                if q['level']==3:put('Generated')
                if q['scenario'] in prior.OLD:put('Older GPT')
                if q['level'] in (1,2):put('Assisted')
                if q['level']==1:put('Light')
            if q['level']==0:
                if q['source'] in ('BEEMO','GRADTEX'):put(q['source']+' human')
                if q['register']=='prompt_response':put('Prompt responses')
    rng=np.random.default_rng(3303)
    stats={}
    for label in ('Generated','Older GPT','Assisted','Light','Style','GRADTEX human','BEEMO human','Prompt responses'):
        entry=change(groups[label],rng)
        for j,run in enumerate(runs):
            row=run['models']['union']['matrix']['strict'][label]['eligible']
            check(row['n']==entry['n'] and row['fpr']['k']+row['any_ai']['k']==entry['flagged'][j],'gate mismatch')
        stats[label]=entry
    return stats


def cpu():
    from sg33_local import analyze
    rows=prior.frozen('screens')
    with offline():
        output=list(analyze([row['text'] for row in rows],'b','cpu'))
    expected=WORK/'b/screens.predictions.jsonl'
    check(sha(expected)==read(REPORT/'v33b-audit.json')['inputs']['screens']['output'],'screen evidence')
    deltas=[]
    differences=0
    for q,v in zip(output,lines(expected),strict=True):
        for k in TRACKS:
            p=q['tracks'][k]
            raw,score,bands=v['tracks'][k]
            deltas.extend([abs(p['raw']-raw),abs(p['strict']-score)])
            differences+=sum(p['verdicts'][m]!=BANDS[bands[j]] for j,m in enumerate(MODES))
    return dict(rows=len(output),comparisons=len(output)*len(TRACKS)*len(MODES),
                max_signal_delta=max(deltas),verdict_differences=differences)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--cpu',action='store_true')
    args=p.parse_args()
    result=dict(paired=paired(),audit=sha(REPORT/'v33b-audit.json'))
    if args.cpu:result['cpu']=cpu()
    write(REPORT/'v33-diagnostics.json',result)
    print(result.get('cpu','Paired check complete'))
