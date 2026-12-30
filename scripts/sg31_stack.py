"""Development-only fitting, then one sealed export. No teacher updates or network access."""
import hashlib
import json
from pathlib import Path
import sys
from collections import Counter
import numpy as np
from scipy.optimize import minimize, minimize_scalar
from scipy.special import expit,logit
from sklearn.metrics import roc_auc_score

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sg31_splits import ROOT,OUT,PRIOR,lines,ids,sha
from sg3_clean import clean
from backend.detection.stats import WORD,english_supported
from backend.detection.teacher31 import FEATURES,REGISTERS,MODES,structural,design,decisions

LOCAL=OUT/'local'
REPORT=ROOT/'eval/results'
FROZEN=REPORT/'v31-fit.json'
HOLD=('test','style','screens')
DEV=('tune','cal')
# Operating point budgets for GRADTEX, BEEMO and prompt responses, respectively.
LIMITS=((.029,.039,.039),(.016,.028,.028),(.006,.015,.015))


def read(path):return json.loads(path.read_text(encoding='utf8'))


def write(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    tmp.replace(path)


def digest(t):return hashlib.sha256(t.encode('utf8')).hexdigest()


def partitions(rows):
    """Split connected components, never individual documents, across roles."""
    parents=list(range(len(rows)))
    seen={}
    def root(i):
        while parents[i]!=i:
            parents[i]=parents[parents[i]]
            i=parents[i]
        return i
    for i,r in enumerate(rows):
        for k in ids(r):
            a,b=root(i),root(seen.setdefault(k,i))
            parents[max(a,b)]=min(a,b)
    code=np.array([int(digest('sg31-v1-'+str(root(i)))[:8],16)%100 for i in range(len(rows))])
    return np.where(code<35,'stack',np.where(code<51,'temperature','threshold'))


def source(name):
    if name=='screens':return PRIOR/'screens.json'
    return (OUT if name=='tune' else PRIOR/'strict' if name=='style' else PRIOR)/(name+'.jsonl')


def coverage(texts):
    t=[clean(s) for s in texts]
    n=np.array([len(WORD.findall(s)) for s in t])
    english=np.array([english_supported(s) for s in t],dtype=bool)
    return np.array([structural(s) for s in t]),english&(n>=80),english&(n>=60)&(n<80)


def fetch(name,freeze=None):
    spec=read(REPORT/'v31-splits.json')
    if name in HOLD and not freeze:raise ValueError('Freeze before final scoring')
    key={'test':spec['sealed_test_sha256'],'cal':spec['calibration_source'],
         'tune':spec['parts']['tune']['sha256'],'style':spec['sealed_style_sha256'],
         'screens':read(PRIOR/'strict/probe-veto.json')['screens']}[name]
    path=source(name)
    if sha(path)!=key:raise ValueError(f'Bad source {name}')
    rows=read(path) if name=='screens' else list(lines(path))
    hashes=[digest(r['text']) for r in rows]
    inputs={'source_sha256':key,'rows':len(rows)}
    evidence=[]
    for teacher in ('desklib','fakespot'):
        pred=OUT/teacher/(name+'.jsonl')
        info=read(pred.with_suffix('.meta.json'))
        if (info.get('source_sha256',info.get('source'))!=key or
                info['sha256']!=sha(pred) or info['rows']!=len(rows)):
            raise ValueError('Stale cache '+teacher)
        if teacher=='desklib':
            if info['adapter']!=sha(OUT/teacher/'adapter.safetensors') or info['cleaner']!=sha(ROOT/'scripts/sg3_clean.py'):
                raise ValueError('Adapter mismatch')
            inputs['bf16']=info['bf16']
            if freeze and inputs['bf16']!=freeze['inputs']['cal']['bf16']:raise ValueError('Precision changed')
        elif info['pins']['model.safetensors']!=sha(OUT/teacher/'model.safetensors'):
            raise ValueError('Secondary snapshot mismatch')
        inputs[teacher]=sha(pred)
        vals=[]
        for i,(h,p) in enumerate(zip(hashes,lines(pred),strict=True)):
            if p['text_sha256']!=h or p['index']!=i:raise ValueError('Order mismatch')
            vals.append(p['logit'])
        evidence.append(vals)
    part='fit' if name=='tune' else name
    cache=PRIOR/'strict'/(part+'.logits.npy')
    inputs['paired']=sha(cache)
    a=np.load(cache,allow_pickle=False)
    original=PRIOR/'fit.jsonl' if name=='tune' else path
    signature=sha(original)+sha(PRIOR/'strict/final.safetensors')+sha(ROOT/'scripts/sg3_clean.py')
    directory=PRIOR/'strict/fp32'/digest(signature)
    for i in range(0,len(a),2048):
        with np.load(directory/f'{i}.npz',allow_pickle=False) as verified:
            if not np.array_equal(a[i:i+2048],verified['logits']):raise ValueError('3C cache mismatch')
    if name=='tune':
        fit=list(lines(PRIOR/'fit.jsonl'))
        if sha(PRIOR/'fit.jsonl')!=read(REPORT/'v3-splits.json')['parts']['fit']['sha256']:
            raise ValueError('Fit changed')
        idx=[r['sg31_index'] for r in rows]
        if [digest(fit[i]['text']) for i in idx]!=hashes:raise ValueError('Paired order mismatch')
        a=a[idx]
    if a.shape!=(len(rows),8):raise ValueError('Paired count mismatch')
    structure,ok,short=coverage([r['text'] for r in rows])
    X,reg=design(evidence[0],a,evidence[1],structure)
    return rows,inputs,X,reg,a,ok,short


def logistic(X,y,l2):
    """Nonnegative weights with a free intercept. Give humans twice the aggregate loss."""
    y=np.asarray(y,dtype=float)
    mass=np.where(y==1,1/y.sum(),2/(1-y).sum())/3
    def loss(v):
        margin=X@v[1:]+v[0]
        grad=mass*(expit(margin)-y)
        return (float(mass@(np.logaddexp(0,margin)-margin*y)+l2*(v[1:]@v[1:])/2),
                np.r_[grad.sum(),X.T@grad+l2*v[1:]])
    res=minimize(loss,np.zeros(X.shape[1]+1),jac=True,bounds=[(None,None)]+[(0,None)]*X.shape[1],
                 method='L-BFGS-B',options={'gtol':1e-9,'ftol':1e-12})
    if not res.success:raise ValueError(res.message)
    return res.x


def diagnostics(z,y,mask,grad):
    g=grad&mask
    def auc(selected):
        if len(np.unique(y[selected]))<2:return None
        return float(roc_auc_score(y[selected]>0,z[selected]))
    def at(t):
        return float(np.mean(z[t&mask]>=0)) if (t&mask).any() else None
    return dict(auc=auc(mask),gradtex_auc=auc(g),human_fp=at(y==0),light_recall=at((y==1)&grad),
                generated_recall=at((y==3)&grad),assisted_recall=at((y==1)|(y==2)))


def thresholds(z,reg,human,groups,limits,minimum):
    """Raise the cutoff in the routes with the most excess false alerts.
    Caps apply to the full source, including misrouted examples. Ties move together.
    """
    result=minimum.copy()
    for group,limit in zip(groups,limits,strict=True):
        use=group&human
        if use.sum()<30:raise ValueError('Insufficient human controls')
        budget=int(limit*use.sum())
        while True:
            flagged=use&(z>=result[reg])
            if flagged.sum()<=budget:break
            # Equalize alert rates across routes without sacrificing tiny cells.
            n=np.bincount(reg[use],minlength=3)
            fp=np.bincount(reg[flagged],minlength=3)
            k=(fp/(n+12)).argmax()
            result[k]=np.min(z[flagged&(reg==k)])+1e-6
    return result


def calibrate(z,reg,y,temp,op,groups):
    temps=[]
    for k in range(3):
        use=temp&(reg==k)
        logits=z[use]
        truth=y[use]>0
        if len(np.unique(truth))!=2:raise ValueError('Missing register classes')
        res=minimize_scalar(lambda t:np.mean(np.logaddexp(0,logits/t)-truth*(logits/t)),
                            method='bounded',bounds=(.25,5.))
        if not res.success:raise ValueError('Temperature fit failed')
        temps.append(float(res.x))
    temps=np.asarray(temps)
    # The cost-sensitive intercept favors humans. Permit the Strict cut to
    # move down as well as up, bounded below by a 30% pre-shift signal.
    mins=logit(.30)*temps
    cuts=[]
    for limits in LIMITS:
        mins=thresholds(z,reg,op&(y==0),groups,limits,mins)
        cuts.append(mins)
    bias=logit(.55)-cuts[0]/temps
    curves={}
    for i,key in enumerate(REGISTERS):
        curves[key]=dict(temperature=temps[i],bias=bias[i],
            balanced=max(.55,float(expit(cuts[1][i]/temps[i]+bias[i]))),
            conservative=max(.55,float(expit(cuts[2][i]/temps[i]+bias[i]))))
    return curves


def lineage():
    files=['data/sg31/desklib/adapter.safetensors','data/sg31/desklib/config.json',
           'data/models/desklib/model.safetensors','data/sg31/fakespot/model.safetensors',
           'data/sg30/strict/final.safetensors','data/sg30/strict/export/tokenizer.json',
           'scripts/sg31_desklib_model.py','scripts/sg31_secondary.py','scripts/sg3_clean.py',
           'scripts/sg3_model.py','scripts/sg3_score.py','backend/detection/stats.py',
           'backend/detection/teacher31.py','scripts/sg31_stack.py']
    return {f:sha(ROOT/f) for f in files}



def fit():
    if FROZEN.exists() or (LOCAL/'manifest.json').exists():raise RuntimeError('Fit already frozen')
    LOCAL.mkdir(exist_ok=True,parents=True)
    inputs={}
    rows,inputs['cal'],x,reg,a,ok,short=fetch('cal')
    tune,inputs['tune'],tx,tr,ta,tok,ts=fetch('tune')
    if inputs['tune']['bf16']!=inputs['cal']['bf16']:raise ValueError('Inconsistent dtype')
    roles=partitions(rows)
    if set(k for r in rows for k in ids(r)).intersection(k for r in tune for k in ids(r)):
        raise ValueError('Calibration family leak')
    t_y=np.array([r['level'] for r in tune])
    t_grad=np.array([r['source']=='GRADTEX' for r in tune])
    y=np.array([r['level'] for r in rows])
    grad=np.array([r['source']=='GRADTEX' for r in rows])
    groups=[grad,np.array([r['source']=='BEEMO' for r in rows]),
                 np.array([r['register']==REGISTERS[2] for r in rows])]
    train=(roles=='stack')&ok
    temp=(roles=='temperature')&ok
    op=(roles=='threshold')&ok
    # Choose regularization by ranking on entirely different families before
    # seeing any threshold-fold scores. No sensitivity modes in this decision.
    trials=[]
    for penalty in (.0001,.002,.02):
        b=logistic(x[train],y[train]>0,penalty)
        trial=diagnostics(tx@b[1:]+b[0],t_y,tok,t_grad)
        trials.append(dict(l2=penalty,**trial))
    best=max(trials,key=lambda r:(r['gradtex_auc']+r['auc'],-r['human_fp']))
    b=logistic(np.concatenate([x[train],tx[tok]]),np.r_[y[train],t_y[tok]]>0,best['l2'])
    z=x@b[1:]+b[0]
    info={name:diagnostics(x[:,i]-(.5 if name=='Structural cues' else 0.),y,temp,grad)
          for i,name in enumerate(FEATURES)}
    info['stack']=diagnostics(z,y,temp,grad)
    curves=calibrate(z,reg,y,temp,op,groups)
    model=dict(version='3.1-local',features=list(FEATURES),weights=b[1:].tolist(),intercept=b[0],
               license='CC BY-NC 4.0, local research',curves=curves)
    _,score,bands=decisions(model,x,reg,a,ok,short)
    calibration={}
    for mode,band in bands.items():
        hit=(band>0)&(band<4)
        calibration[mode]={}
        for key,mask in zip(('GRADTEX FP','BEEMO FP','prompt FP','generated','light','moderate'),
                            [g&(y==0) for g in groups]+[grad&(y==k) for k in (3,1,2)],strict=True):
            calibration[mode][key]=[int((op&mask&hit).sum()),int((op&mask).sum())]
    write(LOCAL/'model.json',model)
    write(LOCAL/'calibration.json',dict(curves=curves,limits=LIMITS,roles=roles.tolist(),inputs=inputs))
    report=dict(inputs=inputs,roles=Counter(roles.tolist()),eligible=Counter(roles[ok].tolist()),
                eligible_tune=int(tok.sum()),split_sha256=digest('\n'.join(roles)),
                tuning=trials,l2=best['l2'],temperature_fold_diagnostics=info,
                active_features=[name for name,v in zip(FEATURES,b[1:],strict=True) if v>0],
                threshold_fold_counts=calibration,model_sha256=sha(LOCAL/'model.json'),
                calibration_sha256=sha(LOCAL/'calibration.json'),lineage=lineage())
    write(FROZEN,report)
    print('Frozen',report['model_sha256'],info['stack'],report['active_features'],calibration['strict'])


def joint_cut(z,reg,op,y,groups,limits,minimum):
    """Enumerate cutoffs in 0.10 logit increments. Maximize macro recall
    under simultaneous source budgets. Do not impose a budget on tiny cells.
    """
    negatives=[op&(y==0)&g for g in groups]
    positives=[op&groups[0]&(y==level) for level in (1,2,3)]
    if any(s.sum()<30 for s in negatives+positives):raise ValueError('Not enough examples')
    caps=np.array([int(m.sum()*t) for m,t in zip(negatives,limits,strict=True)])
    candidates=[]
    for k in range(3):
        possible=[]
        prior=None
        for cut in np.arange(np.ceil(10*minimum[k]),np.ceil(10*z[op].max())+3)/10:
            hit=(reg==k)&(z>=cut)
            fp=np.array([(hit&m).sum() for m in negatives])
            if (fp>caps).any() or np.array_equal(fp,prior):continue
            utility=sum((hit&m).sum()/m.sum() for m in positives)
            possible.append((cut,fp,utility))
            prior=fp
        candidates.append(possible)
    best=None
    for x,a,u in candidates[0]:
        for w,b,v in candidates[1]:
            if (a+b>caps).any():continue
            for t,c,h in candidates[2]:
                if (a+b+c>caps).any():continue
                candidate=(u+v+h,-x-w-t,x,w,t)
                if best is None or candidate>best:best=candidate
                break
    if best is None:raise ValueError('No feasible cut')
    return np.array(best[-3:])


def refine():
    # A first development pass spent nearly all its alert budget on answers,
    # applying extreme cutoffs to unrelated writing. Keep the first fit
    # intact. Revisit the threshold fold only before opening any holdouts.
    if any((OUT/teacher/(part+'.jsonl')).exists() for teacher in ('desklib','fakespot') for part in HOLD):
        raise RuntimeError('Holdout already open')
    f=read(FROZEN)
    if 'joint_cut' in f:raise ValueError('Already refined')
    original={k:sha(ROOT/k) for k in f['lineage'] if k!='scripts/sg31_stack.py'}
    if any(v!=f['lineage'][k] for k,v in original.items()):raise ValueError('Changed inputs')
    import shutil
    for p,key in [(LOCAL/'model.json','model_sha256'),(LOCAL/'calibration.json','calibration_sha256'),(FROZEN,None)]:
        if key and sha(p)!=f[key]:raise ValueError('Stale fit')
        backup=p.with_suffix('.first.json')
        if backup.exists() and sha(backup)!=sha(p):raise ValueError('Changed first fit')
        shutil.copyfile(p,backup)
    model=read(LOCAL/'model.json')
    record=read(LOCAL/'calibration.json')
    rows,inputs,x,reg,a,ok,short=fetch('cal')
    if inputs!=f['inputs']['cal']:raise ValueError('Changed calibration rows')
    op=(np.array(record['roles'])=='threshold')&ok
    z=x@model['weights']+model['intercept']
    y=np.array([r['level'] for r in rows])
    groups=[np.array([r['source']==name for r in rows]) for name in ('GRADTEX','BEEMO')]
    groups.append(np.array([r['register']==REGISTERS[2] for r in rows]))
    temps=np.array([model['curves'][key]['temperature'] for key in REGISTERS])
    lower=logit(.30)*temps
    cuts=[]
    for limits in LIMITS:
        lower=joint_cut(z,reg,op,y,groups,limits,lower)
        cuts.append(lower)
    bias=logit(.55)-cuts[0]/temps
    for i,key in enumerate(REGISTERS):
        model['curves'][key].update(bias=bias[i],
            balanced=max(.55,float(expit(cuts[1][i]/temps[i]+bias[i]))),
            conservative=max(.55,float(expit(cuts[2][i]/temps[i]+bias[i]))))
    _,_,bands=decisions(model,x,reg,a,ok,short)
    for mode,band in bands.items():
        hit=(band>0)&(band<4)
        for key,mask in zip(('GRADTEX FP','BEEMO FP','prompt FP','generated','light','moderate'),
                            [g&(y==0) for g in groups]+[groups[0]&(y==k) for k in (3,1,2)],strict=True):
            f['threshold_fold_counts'][mode][key]=[int((op&mask&hit).sum()),int((op&mask).sum())]
    record['curves']=model['curves']
    write(LOCAL/'model.json',model)
    write(LOCAL/'calibration.json',record)
    f.update(joint_cut='macro recall, 0.1 logit spacing',model_sha256=sha(LOCAL/'model.json'),
             calibration_sha256=sha(LOCAL/'calibration.json'),lineage=lineage())
    write(FROZEN,f)
    print('Final freeze',f['model_sha256'],f['threshold_fold_counts'])


def check_frozen():
    f=read(FROZEN)
    if 'joint_cut' not in f:raise ValueError('Missing final operating point')
    if f['lineage']!=lineage():raise ValueError('Frozen teacher changed')
    for file in ('model','calibration'):
        if sha(LOCAL/(file+'.json'))!=f[file+'_sha256']:raise ValueError('Frozen '+file+' changed')
    return f,read(LOCAL/'model.json')


def export():
    frozen,model=check_frozen()
    manifest=dict(version='SG-3.1',backend='local',model_sha256=frozen['model_sha256'],
                  calibration_sha256=frozen['calibration_sha256'],splits={})
    for name in HOLD:
        rows,inputs,x,reg,a,ok,short=fetch(name,frozen)
        raw,score,bands=decisions(model,x,reg,a,ok,short)
        path=LOCAL/(name+'.predictions.jsonl')
        tmp=path.with_suffix('.tmp')
        with tmp.open('w',encoding='utf8',newline='\n') as h:
            for i,row in enumerate(rows):
                pred=dict(text_sha256=digest(row['text']),raw=raw[i],score=score[i],eligible=bool(ok[i]),
                          bands={k:int(v[i]) for k,v in bands.items()},register=REGISTERS[reg[i]],
                          features=x[i].tolist())
                h.write(json.dumps(pred,allow_nan=False)+'\n')
        if path.exists() and sha(path)!=sha(tmp):raise ValueError('Would overwrite a sealed result')
        tmp.replace(path)
        manifest['splits'][name]=dict(**inputs,predictions_sha256=sha(path))
        print('Sealed',name,len(rows))
    write(LOCAL/'manifest.json',manifest)


if __name__=='__main__':
    if sys.argv[1:]==['fit']:fit()
    elif sys.argv[1:]==['refine']:refine()
    elif sys.argv[1:]==['export']:export()
    else:raise SystemExit('Expected fit, refine or export')
