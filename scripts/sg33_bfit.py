"""Stage b only. Use the existing fixed A alarms as already-spent budget."""
from copy import deepcopy
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit,logit
from sg33_fit import development,adjusted,allocate,freeze,signals,routing,WORK,ROOT,REPORT,read,sha
from sg33_pairs import OUT,authorize,PRE,digest


def values_for(name,rows):
    path=OUT/(name+'.npz')
    meta=read(OUT/(name+'.meta.json'))
    with np.load(path,allow_pickle=False) as x:
        if (x['weights']!=sha(OUT/'reader.safetensors') or x['source']!=read(PRE/(name+'.meta.json'))['source']
            or sha(path)!=meta['sha256'] or not np.array_equal(x['order'],[digest(r['text']) for r in rows])):
            raise ValueError('Window evidence mismatch')
        values=x['values']
        if values.shape!=(len(rows),3) or not np.isfinite(values).all():raise ValueError('Invalid reader evidence')
        return values


def design(z,values):
    mil,extent,peak=values.T
    return np.column_stack([np.ones(len(z)),z[:,1],mil,logit(extent.clip(.001,.999)),peak])


def apply_b(policy,z,values):
    out=z.copy()
    fit=policy['reader']
    x=design(z,values)
    # Average family-held-out models for deployment. The generation logit is immutable.
    out[:,1]=np.mean(x@np.array(fit['fits']).T,axis=1)
    return out,values[:,1]


def fit_b(x,y,train):
    # Equal emphasis on light and other edits. Negatives include human revisions and responses.
    w=np.zeros(len(y))
    for label,share in [(0,.65),(1,.175),(2,.175)]:
        g=train&(y==label)
        w[g]=share/g.sum()
    prior=np.array([-.3,.85,.25,0.,0.])
    def objective(v):
        u=x@v
        penalty=.012*(v-prior)
        return (w@(np.logaddexp(0,u)-(y>0)*u)+.5*penalty@(v-prior),
                x.T@(w*(expit(u)-(y>0)))+penalty)
    res=minimize(objective,prior,jac=True,method='L-BFGS-B',
                 bounds=[(-3,3),(.25,2),(.02,2),(0,1),(0,1)])
    if not res.success:raise ValueError(res.message)
    return res.x


def heldout(name,rows,policy,z,extent):
    return apply_b(policy,z,values_for(name,rows))


def fit():
    authorize()
    checkpoint=read(OUT/'training.json')
    if (checkpoint.get('pool_max_change',0)<=0 or checkpoint['sha256']!=sha(OUT/'reader.safetensors')
        or checkpoint['script']!=sha(ROOT/'scripts/sg33_train.py')):
        raise ValueError('Unverified editing readout')
    rows,y,fold,a,r,z,controls,slices=development()
    old=read(WORK/'a/model.json')
    policy=deepcopy(old)
    policy['version']='SG-3.3b Local'
    values=values_for('cal',rows)
    x=design(z,values)
    fits=[]
    mod=z.copy()
    for k in range(5):
        coef=fit_b(x,y,fold!=k)
        fits.append(coef.tolist())
        mod[fold==k,1]=x[fold==k]@coef
    policy['reader']=dict(fits=fits,sha256=sha(OUT/'reader.safetensors'))
    # Reuse A's exact shifts and independent B conditioning. Adjust B's threshold only.
    tier=routing(old,a,r)
    v=adjusted(policy,mod,a,r)
    policy['cut'],stats=allocate(v,tier,controls,slices,locked=old['cut'])
    if (not np.array_equal(np.array(old['cut'])[:,0],np.array(policy['cut'])[:,0])
        or not np.array_equal(signals(old,z,a,r)[:,0],signals(policy,mod,a,r)[:,0])):
        raise ValueError('Track A changed')
    print('Editing coefficients',np.mean(fits,axis=0))
    print('Cutoffs',policy['cut'],'Counts',stats,flush=True)
    lineage=[OUT/k for k in ['reader.safetensors','cal.npz','training.json','pairs.json','extra.json']]
    lineage+=[ROOT/'scripts'/f'sg33_{k}.py' for k in ['bfit','train','mil','pairs']]
    lineage.extend([WORK/'a/model.json',REPORT/'v33a-audit.json'])
    freeze('b',policy,stats,dict(frozen_a=sha(WORK/'a/model.json'),oof_folds=5),lineage)


if __name__=='__main__':fit()
