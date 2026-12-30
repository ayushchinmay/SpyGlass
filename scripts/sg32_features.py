"""Frozen feature extraction. Only the calibration command may run before freeze."""
import gc,json,os,sys,time,hashlib,shutil
from pathlib import Path
import sg31_desklib as env
os.environ.pop('SG3_TORCH_SITE',None)
from sg31_local import Paired,encode,load_file,Tokenizer,load_secondary,secondary,PINNED,BASE as SMALL
from sg3_score import windows
from sg32_split import BASE,WORK,REPORT,OLD,read,sha,digest,lines
from sg3_clean import clean
import numpy as np
from scipy.special import expit,softmax

torch=env.torch
HOLD=('test','style','screens')


def path_for(name):
    if name=='cal':return WORK/'development.jsonl'
    if name not in HOLD:raise ValueError('Unknown split')
    return env.default_path(name)


def verify(name):
    path=path_for(name)
    if name=='cal':
        expected=read(REPORT/'v32-development.json')['sha256']
    else:
        f=read(WORK/'freeze.json')
        if sha(WORK/'model.json')!=f['model_sha256']:raise ValueError('Fusion changed')
        if any(sha(env.ROOT/s)!=v for s,v in f['lineage'].items()):raise ValueError('Frozen code changed')
        expected=read(OLD/'local/manifest.json')['splits'][name]['source_sha256']
    if sha(path)!=expected:raise ValueError('Source changed')
    return expected


def load(kind,device):
    if kind=='small':
        for k,h in PINNED.items():
            if sha(SMALL/k)!=h:raise ValueError(k)
        model=Paired()
        model.load_state_dict(load_file(BASE/'strict/final.safetensors'))
        tok=Tokenizer.from_file(str(BASE/'strict/export/tokenizer.json'))
        return model.to(device).eval(),tok
    if kind=='fake':return load_secondary(device)
    return env.load_detector(env.BASE,env.OUT if kind=='adapt' else None,device)


@torch.inference_mode()
def paired(model,tok,texts):
    """Preserve the document head. Pool peak signals across all overlapping windows."""
    chunks=[];weights=[];owners=[]
    for i,ids in enumerate(encode(tok,[dict(text=clean(t)) for t in texts])):
        for block,w in windows(ids):
            chunks.append(block)
            weights.append(w)
            owners.append(i)
    x=torch.as_tensor(np.stack(chunks),device=next(model.parameters()).device,dtype=torch.long)
    outputs=[]
    for block in x.split(64):
        mask=(block!=0).flip(1).cumsum(1).flip(1)>0
        outputs.append(model(block,mask.long()).cpu().numpy())
    a=np.concatenate(outputs)
    vectors=np.zeros((len(texts),12))
    np.add.at(vectors[:,:8],owners,a*np.array(weights)[:,None])
    # The probability of a light/moderate edit and the extent head supply complementary evidence.
    prob=softmax(a[:,1:5].astype(float),axis=1)
    evidence=.65*prob[:,1:3].sum(axis=1)+.35*expit(a[:,0])
    bounds=np.r_[0,np.cumsum(np.bincount(owners))]
    for i,(lo,hi) in enumerate(zip(bounds,bounds[1:])):
        z=np.sort(evidence[lo:hi])
        vectors[i,8:]=[z[-1],z[-2:].mean(),np.quantile(z,.9),len(z)]
    return vectors


def compute(kind,model,tok,texts):
    if kind=='small':return paired(model,tok,texts)
    if kind=='fake':pred=secondary(model,tok,texts,batch=24)
    else:pred=env.predict(model,tok,texts,24,True)
    return np.array([[p['logit']] for p in pred])


def snapshot():
    frozen=read(REPORT/'v31-fit.json')['lineage']
    for path,h in frozen.items():
        if sha(env.ROOT/path)!=h:raise ValueError('Previous model or source changed: '+path)
    return {**frozen,'scripts/sg32_features.py':sha(Path(__file__))}


def cached(kind,name,data,source,device,tag):
    cache=WORK/'cache'/tag/kind/source
    cache.mkdir(parents=True,exist_ok=True)
    start=time.monotonic()
    arrays=[]
    model=tok=None
    old=OLD/('desklib' if kind=='adapt' else 'fakespot')/(name+'.jsonl')
    if name!='cal' and kind in ('adapt','fake'):
        key='desklib' if kind=='adapt' else 'fakespot'
        if sha(old)!=read(OLD/'local/manifest.json')['splits'][name][key]:raise ValueError('Previous evidence changed')
        values=[]
        for i,(row,q) in enumerate(zip(data,lines(old),strict=True)):
            if q['index']!=i or digest(row['text'])!=q['text_sha256']:raise ValueError('Cache order mismatch')
            values.append([q['logit']])
        return np.asarray(values)
    for i in range(0,len(data),512):
        texts=[r['text'] for r in data[i:i+512]]
        target=cache/(str(i)+'.npz')
        identity=digest(''.join(map(digest,texts)))
        if not target.exists():
            if model is None:model,tok=load(kind,device)
            matrix=compute(kind,model,tok,texts)
            tmp=target.with_suffix('.part.npz')
            np.savez(tmp,values=matrix,order=identity)
            tmp.replace(target)
        with np.load(target,allow_pickle=False) as c:
            if str(c['order'])!=identity:raise ValueError('Chunk order mismatch')
            v=c['values']
            if not np.isfinite(v).all() or len(v)!=len(texts):raise ValueError('Bad features')
            arrays.append(v)
        mem=env.budget()
        if not i%4096 or i+len(texts)==len(data):
            print(name,kind,i+len(texts),len(data),round(time.monotonic()-start,1),mem,flush=True)
    return np.concatenate(arrays)


def run(names):
    env.gpu()
    if not torch.cuda.is_bf16_supported():raise RuntimeError('BF16 CUDA required for this run')
    if shutil.disk_usage(WORK).free<25*2**30:raise RuntimeError('Disk reserve')
    pins=snapshot()
    tag=digest(json.dumps(pins,sort_keys=True))
    for name in names:
        source=verify(name)
        data=env.rows(path_for(name))
        arrays={}
        for kind in ('base','adapt','fake','small'):
            arrays[kind]=cached(kind,name,data,source,'cuda',tag)
            gc.collect()
            torch.cuda.empty_cache()
        if name!='cal':
            prior=np.load(BASE/'strict'/(name+'.logits.npy'),allow_pickle=False)
            diff=float(np.abs(prior-arrays['small'][:,:8]).max())
            if diff>1e-3:raise ValueError(f'Document head drift {diff}')
            print(name,'SG-3C max logit drift',diff)
        target=WORK/(name+'.npz')
        tmp=target.with_suffix('.part.npz')
        np.savez(tmp,**arrays,source=source,tag=tag,order=np.array([digest(r['text']) for r in data]))
        if target.exists() and sha(target)!=sha(tmp):raise RuntimeError('Refusing to replace frozen features')
        tmp.replace(target)
        env.write(WORK/(name+'.meta.json'),dict(source=source,sha256=sha(target),rows=len(data),
                  versions=pins,device='cuda',desklib='bfloat16',paired='float32',fakespot='float32',
                  windows=int(arrays['small'][:,-1].sum()),**env.budget()))


if __name__=='__main__':run(sys.argv[1:])
