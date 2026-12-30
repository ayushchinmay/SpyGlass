"""Run all frozen 3.1/3.2 cohorts and gates. A failed gate returns exit 1."""
import argparse,json,hashlib
from collections import Counter
import numpy as np
from eval.v32_audit import previous as prior,verify_freeze,offline,check,summarize_overlap,TRACKS,MODES,BANDS
from sg33_fit import WORK,PRE,ROOT,REPORT,read,sha,write,inputs,clean,conditioned,logits
from sg32_split import digest
from backend.detection.teacher32 import decide as legacy_decide
from backend.detection.teacher33 import decide,consensus,routing


def branch(stage,gates,verified):
    if len(gates)!=18 or any(g['status'] not in ('pass','fail') for g in gates.values()):return 'blocked'
    misses={name for name,g in gates.items() if g['status']=='fail'}
    if not misses and verified:return 'distill'
    if stage=='a' and misses&{'Strict Light any_ai','Strict Assisted any_ai','Casual example at least Review'}:
        return 'track-b'
    return 'blocked'


def verify(stage):
    dest=WORK/stage
    freeze=read(dest/'freeze.json')
    check(freeze==read(REPORT/f'v33{stage}-fit.json'),'3.3 manifest changed')
    check(freeze['model_sha256']==sha(dest/'model.json'),'3.3 model changed')
    check(all(sha(ROOT/k)==v for k,v in freeze['lineage'].items()),'3.3 dependency changed')
    return read(dest/'model.json')


def audit(stage):
    verify_freeze()
    model=read(PRE/'model.json')
    policy=verify(stage)
    dest=WORK/stage
    inputs_meta={}
    violations=Counter()
    sources,_=prior.load(())
    baseline=read(REPORT/'v32-audit.json')
    for name,src in prior.SOURCES.items():
        pin=baseline['inputs'][name]
        check(sha(src)==pin['source_sha256'] and sha(PRE/(name+'.npz'))==pin['features_sha256'],'input changed')
        rows=prior.frozen(name)
        group=sources[name]
        eligible=np.asarray([q['eligible'] for q in group])
        short=np.asarray([q['short'] for q in group])
        print('Replaying',name,len(rows),flush=True)
        a,b,reg,small=inputs(name,rows)
        a,b=conditioned(a,b,small,[clean(q['text']) for q in rows])
        margins=logits(model,a,b,reg)
        legacy,extent=legacy_decide(model,margins,reg,small,eligible,short)
        z=margins[:,:2].copy()
        if stage=='b':
            from sg33_bfit import heldout
            z,extent=heldout(name,rows,policy,z,extent)
        out=decide(policy,z,a,reg,extent,eligible,short,legacy)
        floor=consensus(a,policy['tail'])
        tiers=routing(policy,a,reg)
        target=dest/(name+'.predictions.jsonl')
        temp=target.with_suffix('.tmp')
        fixed=hashlib.sha256()
        with temp.open('w',encoding='utf8',newline='\n') as file:
            for i,(old,row) in enumerate(zip(group,rows,strict=True)):
                record=dict(text_sha256=digest(row['text']),tier=int(tiers[i]),consensus=bool(floor[i]),
                            extent=float(extent[i]),tracks={})
                p=legacy['union']
                old['baseline']=prior.Prediction(float(p['raw'][i]),float(p['score'][i]),bool(eligible[i]),
                                                 tuple(int(p['bands'][m][i]) for m in MODES))
                old.update(floor=bool(floor[i]),prompt=reg[i]==2)
                for k in TRACKS:
                    t=out[k]
                    pred=prior.Prediction(float(t['raw'][i]),float(t['score'][i]),bool(eligible[i]),
                                          tuple(int(t['bands'][m][i]) for m in MODES))
                    check(prior.probability(pred.score) and prior.probability(pred.raw),'score')
                    old[k]=pred
                    violations[k]+=int(prior.strict_violation(pred,short[i]))
                    record['tracks'][k]=[pred.raw,pred.score,pred.bands]
                fixed.update(json.dumps([record['text_sha256'],record['tier'],record['consensus'],
                                         record['tracks']['generation']]).encode())
                for m in range(3):
                    x,y,u=(old[k].bands[m] for k in TRACKS)
                    check(prior.pos(u)==(prior.pos(x) or prior.pos(y)) and (u!=0 or x==y==0),'veto')
                if eligible[i] and (floor[i] or old['editing'].raw>=.50 or old['generation'].raw>=.90):
                    check(old['union'].bands[0]!=0,'suppressed review')
                file.write(json.dumps(record,allow_nan=False)+'\n')
        if target.exists():check(sha(temp)==sha(target),'prediction drift')
        temp.replace(target)
        inputs_meta[name]=dict(rows=len(group),output=sha(target),track_a=fixed.hexdigest(),source=sha(src))
        if stage=='b':
            check(fixed.hexdigest()==read(REPORT/'v33a-audit.json')['inputs'][name]['track_a'],'A drift')
    groups=prior.cohorts(sources)
    models={}
    for k in TRACKS:
        matrix={m:{g:prior.summary(rows,k,m) for g,rows in groups.items()} for m in MODES}
        labels=[q[k].bands[0] for q in sources['screens'][:4]]
        screens=[dict(raw=q[k].raw,score=q[k].score,verdict=BANDS[q[k].bands[0]]) for q in sources['screens']]
        models[k]=dict(matrix=matrix,screens=screens,checks=prior.gates(matrix,'local',labels,violations[k]))
    union=models['union']
    check(abs(union['screens'][3]['score']-union['screens'][4]['score'])<1e-5,'URL drift')
    checks=union['checks']
    for g in ('All documents','Older GPT','Light','Prompt responses'):
        check(prior.summary(groups[g],'baseline','strict')==baseline['models']['union']['matrix']['strict'][g],
              'baseline drift')
    def fires(group):
        h=[q for q in group if q['eligible']]
        f=[q for q in h if q['floor']]
        return [len(f),len(h),sum(q['generation'].raw<.9 and q['generation'].bands[0]==5 for q in f)]
    tail={k:fires(groups[k]) for k in ('Prompt responses','All human','Generated','Older GPT')}
    tail['routed']=fires([q for q in groups['All human'] if q['prompt']])
    verified=policy['tail']['active'] and all(tail[k][0]/tail[k][1]<.005 for k in ('routed','Prompt responses'))
    missed=[q for q in groups['Older GPT'] if q['eligible'] and q['baseline'].raw>.90 and q['baseline'].bands[0]==0]
    check(len(missed)==398,'tail slice drift')
    overlap={g:summarize_overlap(rows,'strict') for g,rows in groups.items()}
    report=dict(branch=branch(stage,checks,verified),passed=sum(g['status']=='pass' for g in checks.values()),
                inputs=inputs_meta,model_sha256=sha(dest/'model.json'),models=models,overlap=overlap,
                verdicts_398=Counter(BANDS[q['union'].bands[0]] for q in missed),tail=tail,
                verified=verified,prior=sha(REPORT/'v32-audit.json'),evaluator=sha(ROOT/'eval/v33_audit.py'))
    write(REPORT/f'v33{stage}-audit.json',report)
    for key,c in checks.items():print(key,c['status'],c['measured'])
    print(report['passed'],report['branch'],report['verdicts_398'],tail)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=['a','b'])
    with offline():report=audit(parser.parse_args().stage)
    if report['branch']!='distill':raise SystemExit(1)
