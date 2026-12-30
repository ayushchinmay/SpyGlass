"""Post-freeze analysis only. Never select a model or a threshold from test results."""
from collections import Counter,defaultdict
import json
import numpy as np
from scipy.special import expit
from sklearn.metrics import roc_auc_score

from backend.detection.teacher31 import FEATURES, BANDS
from eval.v31_audit import WORK,RESULTS,SOURCES,read,stream,checksum,digest,pos,check,offline


def difference(rows,seed=314159):
    """Paired document-weighted differences with whole source families resampled."""
    totals=defaultdict(lambda:[0,0,0])
    for group,old,current in rows:
        a=totals[group]
        a[0]+=1
        a[1]+=int(old)
        a[2]+=int(current)
    if not totals:return None
    data=np.array(list(totals.values()))
    n,before,after=data.sum(axis=0)
    rng=np.random.default_rng(seed)
    out=[]
    for _ in range(20):
        sample=data[rng.integers(len(data),size=(50,len(data)))].sum(axis=1)
        out.extend((sample[:,2]-sample[:,1])/sample[:,0])
    return dict(families=len(data),n=int(n),old=int(before),new=int(after),
                delta=float((after-before)/n),interval95=np.quantile(out,[.025,.975]).tolist())


def calibration(y,p):
    """Ten fixed equal-width bins. Include 1.0 in the last bin."""
    p=np.asarray(p,dtype=float)
    y=np.asarray(y,dtype=float)
    if p.shape!=y.shape or not len(y) or not np.isfinite(p).all() or ((p<0)|(p>1)).any():
        raise ValueError('Invalid score array')
    assignment=np.minimum((p*10).astype(int),9)
    bins=[]
    err=0.
    for i in range(10):
        k=assignment==i
        if not k.any():continue
        avg,rate=float(p[k].mean()),float(y[k].mean())
        err+=k.sum()*abs(avg-rate)
        bins.append(dict(index=i,n=int(k.sum()),mean_score=avg,observed=rate))
    return dict(n=len(p),base_rate=float(y.mean()),ece=float(err/len(p)),brier=float(np.mean((y-p)**2)),bins=bins)


def coverage_audit():
    """Report the scenario mix, not a justification for moving any test rows."""
    out={}
    for part in ('sg31/train','sg31/valid','sg31/tune','sg30/cal','sg30/test'):
        out[part]=Counter(r['scenario'] for r in stream(WORK.parent/(part+'.jsonl'))
                          if r['source']=='GRADTEX' and r['level']==3)
    return out


def track(counter,p):
    features=p['features']
    raw=p['raw']>=.5
    flag=pos(p['bands']['strict'])
    counter.update(dict(rows=1,desklib=int(features[0]>=0),paired=int(features[1]>=0),
                        fakespot=int(features[4]>=0),raw=int(raw),strict=int(flag),
                        lost=int(raw and not flag),gained=int(flag and not raw),
                        both_large_missed_by_stack=int(features[0]>=0 and features[4]>=0 and not flag)))


def run():
    from eval.v31_audit import frozen,attach_paired,predicted
    report=read(RESULTS/'v31-audit.json')
    manifest=report['provenance']['backends']['local']
    folder=WORK/'local'
    check(manifest['manifest_sha256']==checksum(folder/'manifest.json'),'sealed manifest')
    for name,entry in manifest['splits'].items():
        check(checksum(folder/(name+'.predictions.jsonl'))==entry['predictions_sha256'],'sealed predictions')
    test=frozen('test')
    attach_paired(test,'test')
    groups=defaultdict(list)
    routes=defaultdict(Counter)
    gold=[]
    signals=[]
    for row,p in zip(test,stream(folder/'test.predictions.jsonl'),strict=True):
        current=predicted(p,row)
        if not current.eligible:continue
        names=[]
        level=row['level']
        if row['source']=='GRADTEX':
            gold.append(level)
            if level==3:
                track(routes[row['scenario']],p)
                if row['scenario'] in ('specified_prompt','topical_prompt'):
                    track(routes['Older GPT'],p)
                    track(routes['Older GPT · '+p['register']],p)
            signals.append([*expit(np.array(p['features'])[[0,1,4]]),current.raw,current.score])
            names.append(('Human FP','Light','Moderate','Generated')[level])
            if level in (1,2):names.append('Assisted')
            if row['scenario'] in ('specified_prompt','topical_prompt'):names.append('Older GPT')
        if not level and row['source']=='BEEMO':names.append('BEEMO FP')
        if not level and row['register']=='prompt_response':names.append('Prompt FP')
        for name in names:
            groups[name].append((row.get('cluster') or row['group'],pos(row['3C'].bands[0]),pos(current.bands[0])))
    y=np.asarray(gold)
    matrix=np.array(signals)
    check(len(gold)==report['models']['local']['matrix']['strict']['GRADTEX']['eligible']['n'],'eligible count')
    comparison={}
    for name,scores in zip((FEATURES[0],FEATURES[1],FEATURES[4],'Stack raw','Strict score'),matrix.T,strict=True):
        # Single teacher scores are frozen features after the +/-14 margin limit.
        def auc(mask):return float(roc_auc_score(y[mask]>0,scores[mask]))
        comparison[name]=dict(auc=auc(y>=0),auc_light=auc(y<=1),auc_moderate=auc((y==0)|(y==2)),
                              auc_generated=auc((y==0)|(y==3)),calibration=calibration(y>0,scores),
                              rates_at_half=[float(np.mean(scores[y==k]>=.5)) for k in range(4)])
    screens=list(stream(folder/'screens.predictions.jsonl'))
    summaries=[]
    for r,p in zip(read(SOURCES['screens']),screens,strict=True):
        check(digest(r['text'])==p['text_sha256'],'screen linkage')
        summaries.append(dict(id=r['id'],route=p['register'],teachers=expit(np.array(p['features'])[[0,1,4]]).tolist(),
                              raw=p['raw'],score=p['score'],strict=BANDS[p['bands']['strict']],eligible=p['eligible']))
    check(abs(screens[3]['score']-screens[4]['score'])<1e-6,'URL changed output')
    cli=folder/'cpu-check.json'
    parity=None
    if cli.exists():
        check([p['text_sha256'] for p in read(cli)]==[p['text_sha256'] for p in screens],'CPU sample order')
        diffs=[100*abs(p['score']-q['score']) for p,q in zip(screens,read(cli),strict=True)]
        parity=dict(n=len(diffs),mean_pp=float(np.mean(diffs)),max_pp=float(max(diffs)),
                    label_changes=sum(BANDS[p['bands']['strict']]!=q['bands']['strict']
                                      for p,q in zip(screens,read(cli),strict=True)))
    out=dict(audit_sha256=checksum(RESULTS/'v31-audit.json'),eligible_gradtex=comparison,
             generated_scenarios_all_rows=coverage_audit(),eligible_generated_routes=routes,
             paired={name:difference(rows) for name,rows in groups.items()},screens=summaries,
             cpu_vs_gpu_screens=parity,
             limitations='Family bootstrap, 1000 draws per cohort. Unknown authors and source dependence remain. '
                         'Ten-bin ECE and Brier depend on the artificial benchmark mix. No refitting.')
    (RESULTS/'v31-diagnostics.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    print('Paired cohorts',len(groups),'eligible GRADTEX',len(gold),'CPU vs GPU',parity)


if __name__=='__main__':
    with offline():run()
