"""Single pass from frozen inputs. Keep the original gates, add severity and floor checks."""
import json,re
from sklearn.metrics import roc_auc_score
from eval.v34_prompt import verify_prompt,prior,offline,check,verify_freeze
from sg34_fit import verify_policy,load_scores
from sg34_data import BASE,PRE,ROOT,WORK,REPORT,read,sha,write,np,digest,tokenize
from backend.detection.teacher34 import score,LABELS,MODES


def summary(rows,mode):
    y=np.array([q['level'] for q in rows])
    m=np.array([q['eligible'] for q in rows],bool)
    raw=np.array([q['raw34'] for q in rows])
    b=np.array([q['bands34'][mode] for q in rows])
    def metrics(valid):
        h=(y==0)&valid
        ai=(y>0)&valid
        pos=np.isin(b,[1,2,3,6])
        table=np.zeros((4,7),int)
        np.add.at(table,(y[valid].astype(int),b[valid].astype(int)),1)
        return dict(n=int(valid.sum()),any_ai=prior.ratio(pos,ai),fpr=prior.ratio(pos,h),
                    exact=prior.ratio(b==y,valid),review=prior.ratio(b==5,valid),
                    raw_fpr_05=prior.ratio(raw>=.5,h),confusion=table.tolist(),
                    raw_auc=float(roc_auc_score(y[valid]>0,raw[valid])) if h.any() and ai.any() else None)
    return dict(eligible=metrics(m),all=metrics(np.ones(len(rows),bool)))


def audit():
    verify_freeze()
    verify_prompt()
    policy=verify_policy()
    pins=read(REPORT/'v34-prompt-audit.json')['inputs']
    sources,_=prior.load(())
    violations=0
    evidence={}
    for name,path in prior.SOURCES.items():
        group=sources[name]
        rows=prior.frozen(name)
        values=load_scores(name,rows)
        cached=WORK/(name+'.prompt.npz')
        check(pins[name]['cache']==sha(cached) and sha(path)==pins[name]['source'],'input hash')
        with np.load(cached,allow_pickle=False) as x:
            check(np.array_equal(x['order'],[digest(q['text']) for q in rows]),'prompt order')
            args=[x[k] for k in ('a','r','z','tier','s','m','p')]
            eligible=np.array([q['eligible'] for q in group])
            short=np.array([q['short'] for q in group])
            out=score(policy,*args,values,eligible,short,x['stable'])
        target=WORK/(name+'.verdicts.npz')
        np.savez(target,**out)
        evidence[name]=dict(output=sha(target),documents=len(group),tokens=read(WORK/f'vectors/{name}/index.json')['tokens'])
        for i,q in enumerate(group):
            bands=out['bands'][i].tolist()
            q.update(raw34=float(out['raw'][i]),bands34=bands,signal=float(out['score'][i]),
                     first_person=len(re.findall(r'\b(?:I|me|my)\b',rows[i]['text']))>=2)
            pred=prior.Prediction(q['raw34'],q['signal'],q['eligible'],tuple(2 if j==6 else j for j in bands))
            violations+=int(prior.strict_violation(pred,q['short']))
        print(name,evidence[name],flush=True)
    groups=prior.cohorts(sources)
    groups['First-person style humans']=[q for q in groups['Style human'] if q['first_person']]
    groups['First-person test humans']=[q for q in groups['All human'] if q['first_person']]
    groups['Informal edits']=[q for q in groups['Assisted'] if q['scenario']=='rewrite_style_informal']
    for family in sorted(set(q['generator'] for q in groups['Informal edits'])):
        groups['Informal '+family]=[q for q in groups['Informal edits'] if q['generator']==family]
    matrix={m:{g:summary(rows,j) for g,rows in groups.items()} for j,m in enumerate(MODES)}
    screens=[dict(raw=q['raw34'],score=q['signal'],verdict=LABELS[q['bands34'][0]]) for q in sources['screens']]
    checks=prior.gates(matrix,'local',[2 if q['bands34'][0]==6 else q['bands34'][0] for q in sources['screens'][:4]],violations)
    checks['Strict BEEMO human fpr']=prior.result(prior.metric(matrix['strict'],'BEEMO human','fpr'),'<=',.042)
    check(len(checks)==18,'gate count')
    check(abs(screens[3]['score']-screens[4]['score'])<.0001,'URL parity')
    extra=dict(severity=prior.result(prior.metric(matrix['strict'],'Assisted','exact'),'>=',.60),
               floor=prior.result(int(policy['floor'] or read(REPORT/'v34-floor.json')['active']),'==',0))
    passed=sum(g['status']=='pass' for g in checks.values())
    result=dict(model='3.4 Local',checks=checks,additional=extra,passed=passed,screens=screens,inputs=evidence,
                promote=passed==18 and all(q['status']=='pass' for q in extra.values()),
                matrix=matrix,labels=LABELS,freeze=sha(WORK/'freeze.json'))
    write(REPORT/'v34-audit.json',result)
    print('Passed',passed,'promote',result['promote'],extra)
    for k,c in checks.items():print(k,c['measured'],c['status'])


if __name__=='__main__':
    with offline():audit()
