"""One register-conditioning ablation on development data only, before any 3.2 benchmark run."""
import shutil
import numpy as np
from sklearn.metrics import roc_auc_score
from sg32_fit import (WORK,ROOT,REPORT,read,write,lines,sha,inputs,cohorts,probability_fit,allocate,
                      rates,MODES,LIMITS,clean,decide,disagreement,BOOST)
from backend.detection.register32 import conditioned


def utility(result):
    counts=result['recall']
    return sum(w*r[3]/r[4] for r,w in zip(counts,[.17,.15,.30,.25,.13],strict=True))


def select():
    previous=read(WORK/'freeze.json')
    if any((WORK/(name+'.npz')).exists() for name in ('test','style','screens')) or 'context' in previous:
        raise ValueError('Closed')
    if any(sha(ROOT/key)!=v for key,v in previous['lineage'].items()):raise ValueError('First fit changed')
    if sha(WORK/'model.json')!=previous['model_sha256']:raise ValueError('First model changed')
    rows=list(lines(WORK/'development.jsonl'))
    a,b,reg,s=inputs('cal',rows)
    a,b=conditioned(a,b,s,[clean(r['text']) for r in rows])
    y=np.array([r['level'] for r in rows])
    fold=np.array([r['fold'] for r in rows])
    controls,slices=cohorts(rows,y)
    model,margins=probability_fit(rows,a,b,reg,s,fold,y)
    mask=fold!=0
    z=margins[:,:2]
    results={}
    lower=np.full((3,2),-1.2)
    cuts={}
    for mode in MODES:
        lower=allocate(z,reg,mask,controls,slices,LIMITS[mode],lower)
        cuts[mode]=lower.tolist()
        results[mode]={}
        for strength in (0.,BOOST):
            q=disagreement(z,strength)
            hit=(q>=lower[reg]).any(axis=1)&~mask
            results[mode][str(strength)]=dict(oof=rates(q,lower,reg,mask,controls,slices),
                check=rates(q,lower,reg,~mask,controls,slices),check_fp=int((hit&(y==0)).sum()),
                check_hits=int((hit&(y>0)).sum()))
    # The independent disagreement fold plays no role in selecting the register calibration.
    current=utility(previous['counts']['strict']['0.0']['oof'])
    candidate=utility(results['strict']['0.0']['oof'])
    chosen=candidate>current
    accept=all(c['0.6']['check_fp']==c['0.0']['check_fp'] and
               all(r[3]<=r[4]*lim for r,lim in zip(c['0.6']['oof']['control'],LIMITS[k],strict=True))
               for k,c in results.items())
    accept &= results['strict']['0.6']['check_hits']>results['strict']['0.0']['check_hits']
    model.update(context=True,cutoffs=cuts,boost=BOOST if accept else 0.,version='SG-3.2 Local',license='CC BY-NC 4.0')
    decide(model,margins,reg,s,np.ones(len(y),bool),np.zeros(len(y),bool))
    shutil.copyfile(WORK/'model.json',WORK/'basic-model.json')
    write(REPORT/'v32-basic.json',previous)
    comparison=dict(basic=current,conditioned=candidate,selected=chosen,strict=results['strict'])
    if chosen:
        write(WORK/'model.json',model)
        previous.update(model_sha256=sha(WORK/'model.json'),counts=results,boost_accepted=bool(accept),
                        oof_auc=roc_auc_score(y[mask]>0,z[mask].max(axis=1)),
                        check_auc=roc_auc_score(y[~mask]>0,z[~mask].max(axis=1)))
    previous.update(context=bool(chosen),context_comparison=comparison)
    for path in ('scripts/sg32_refine.py','backend/detection/register32.py'):
        previous['lineage'][path]=sha(ROOT/path)
    write(WORK/'freeze.json',previous)
    write(REPORT/'v32-fit.json',previous)
    print('Frozen',previous['model_sha256'],comparison,'boost',previous['boost_accepted'])


if __name__=='__main__':select()
