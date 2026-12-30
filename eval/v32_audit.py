"""Frozen comparison across 3C, 3.1 and the 3.2 operating points. No training."""
from collections import Counter
import json
from pathlib import Path
import sys
import numpy as np

from eval import v31_audit as previous
from eval.score import ROOT,offline
sys.path.insert(0,str(ROOT/'scripts'))
from sg32_fit import inputs,write
from sg32_split import WORK,OLD,REPORT,read,sha,lines,ids,digest
from backend.detection.teacher32 import logits,decide,TRACKS,MODES,BANDS,REGISTERS

check=previous.check


def branch(checks):
    if len(checks)!=18 or any(v['status'] not in ('pass','fail') for v in checks.values()):return 'blocked'
    misses={key for key,v in checks.items() if v['status']!='pass'}
    if not misses:return 'distill'
    if misses<={'Strict Assisted any_ai','Strict Light any_ai'}:return 'track-b'
    return 'blocked'


def verify_freeze():
    frozen=read(WORK/'freeze.json')
    check(frozen==read(REPORT/'v32-fit.json'),'frozen policy manifest')
    check(all(sha(ROOT/k)==v for k,v in frozen['lineage'].items()),'frozen lineage')
    check(sha(WORK/'model.json')==frozen['model_sha256'],'frozen model')
    split=read(REPORT/'v32-development.json')
    check(split['exclusion_intersections']==0 and split['calibration_fold_intersections']==0,'isolation')
    check(split['similarity']['cosine']<=.85,'similarity ceiling')
    check(all(sha(ROOT/k)==v for k,v in split['tracked_sources'].items()),'veto input')
    check(sha(OLD/'local/calibration.json')==split['prior_roles'],'old partition')
    check(sha(WORK/'mage-train.csv')==split['mage_sha256'],'historical source')
    return frozen


def summarize_overlap(rows,mode):
    m=MODES.index(mode)
    flags=np.array([[previous.pos(r[key].bands[m]) for key in TRACKS] for r in rows if r['eligible']],bool).reshape(-1,3)
    a,b,union=flags.T
    check(np.array_equal(a|b,union),'union decision')
    return dict(n=len(a),gen_only=int((a&~b).sum()),edit_only=int((b&~a).sum()),
                both=int((a&b).sum()),union=int(union.sum()))


def audit():
    frozen=verify_freeze()
    model=read(WORK/'model.json')
    original=read(REPORT/'v31-audit.json')
    sources,prior=previous.load(('local',))
    check(original['provenance']['backends']['local']==prior['backends']['local'],'3.1 manifest')
    development={k for r in lines(WORK/'development.jsonl') for k in ids(r)}
    evidence={}
    violations=Counter()
    for name,path in previous.SOURCES.items():
        meta=read(WORK/(name+'.meta.json'))
        check(meta['source']==sha(path) and all(frozen['lineage'][k]==v for k,v in meta['versions'].items()),
              'evidence lineage')
        rows=previous.frozen(name)
        check(not any(k in development for r in rows for k in ids(r)),'source intersection')
        a,b,reg,s=inputs(name,rows)
        if model.get('context'):
            from backend.detection.register32 import conditioned
            from sg3_clean import clean
            a,b=conditioned(a,b,s,[clean(r['text']) for r in rows])
        margins=logits(model,a,b,reg)
        prior_rows=sources[name]
        eligible=np.asarray([r['eligible'] for r in prior_rows])
        short=np.asarray([r['short'] for r in prior_rows])
        result,extent=decide(model,margins,reg,s,eligible,short)
        target=WORK/(name+'.predictions.jsonl')
        tmp=target.with_suffix('.tmp')
        with tmp.open('w',encoding='utf8',newline='\n') as f:
            for i,(row,old) in enumerate(zip(rows,prior_rows,strict=True)):
                record=dict(text_sha256=digest(row['text']),register=REGISTERS[reg[i]],
                            eligible=bool(eligible[i]),extent=float(extent[i]),tracks={})
                for key in TRACKS:
                    track=result[key]
                    p=previous.Prediction(float(track['raw'][i]),float(track['score'][i]),bool(eligible[i]),
                                          tuple(int(track['bands'][mode][i]) for mode in MODES))
                    check(previous.probability(p.raw) and previous.probability(p.score),'invalid score')
                    violations[key]+=int(previous.strict_violation(p,short[i]))
                    old[key]=p
                    record['tracks'][key]=dict(raw=p.raw,score=p.score,bands=p.bands)
                for j in range(3):
                    x,y,u=(old[k].bands[j] for k in TRACKS)
                    check(previous.pos(u)==(previous.pos(x) or previous.pos(y)),'specialist veto')
                    check(u!=0 or (x==0 and y==0),'caution suppressed')
                f.write(json.dumps(record,allow_nan=False)+'\n')
        if target.exists():check(sha(tmp)==sha(target),'prediction drift')
        tmp.replace(target)
        evidence[name]=dict(source_sha256=meta['source'],features_sha256=meta['sha256'],rows=len(rows),
                            windows=meta['windows'],output_sha256=sha(target),identity_overlap=0)
        print(name,evidence[name],flush=True)
    groups=previous.cohorts(sources)
    models={}
    for key in ('3C','local',*TRACKS):
        matrix={mode:{cohort:previous.summary(rows,key,mode) for cohort,rows in groups.items()} for mode in MODES}
        if key in ('3C','local'):
            check(matrix['strict']==original['models'][key]['matrix']['strict'],'legacy metric mismatch')
        labels=[r[key].bands[0] for r in sources['screens'][:4]]
        screens=[dict(raw=r[key].raw,score=r[key].score,verdict=BANDS[r[key].bands[0]]) for r in sources['screens']]
        checks=previous.gates(matrix,'local',labels,violations[key]) if key in TRACKS else {}
        models[key]=dict(matrix=matrix,screens=screens,checks=checks)
    check(abs(models['union']['screens'][3]['score']-models['union']['screens'][4]['score'])<1e-5,'URL drift')
    overlap={mode:{name:summarize_overlap(rows,mode) for name,rows in groups.items()} for mode in MODES}
    checks=models['union']['checks']
    report=dict(branch=branch(checks),passed=sum(g['status']=='pass' for g in checks.values()),
                inputs=evidence,model_sha256=frozen['model_sha256'],models=models,overlap=overlap,
                dates=prior['date_coverage'],violations=violations,legacy=sha(REPORT/'v31-audit.json'),
                confusion_labels=original['confusion_labels'])
    write(REPORT/'v32-audit.json',report)
    print('Detection gates',report['passed'],'of',len(checks),'branch',report['branch'])
    for key,c in checks.items():print(key,c['status'],c['measured'])
    return report


if __name__=='__main__':
    with offline():report=audit()
    if report['branch']!='distill':raise SystemExit(1)
