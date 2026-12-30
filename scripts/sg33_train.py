"""Stage b. Fine-tune a private copy of the paired readout on aligned training families."""
import argparse,time,random,re
from collections import Counter,defaultdict
import numpy as np
from sg33_mil import Reader,extract,batches,predict,torch,env,load,F
from sg33_pairs import OUT,TRAIN,authorize,BASE,PRE,ROOT,REPORT,lines,read,write,sha,digest
from sg32_features import path_for,verify
from safetensors.torch import save_file,load_file
from eval.score import offline
from sklearn.metrics import roc_auc_score

SEED=33097
WEIGHTS=OUT/'reader.safetensors'


def regional(t):
    # Apply to both members of a casual pair. Never leak a class through spelling.
    words={'learned':'learnt','realize':'realise','realized':'realised','organize':'organise',
           'organized':'organised','color':'colour','favorite':'favourite','center':'centre',
           'behavior':'behaviour','neighbors':'neighbours','neighbor':'neighbour','traveling':'travelling',
           'traveled':'travelled','math':'maths','humor':'humour','gray':'grey','apologize':'apologise'}
    t=re.sub(r'\b[a-z]+\b',lambda m:words.get(m[0],m[0]),t)
    return re.sub(r'\s*[—–]\s*|;\s+|, (?=(?:but|and|so|or)\b)',' - ',t,count=1)


def samples():
    mirrors=read(OUT/'extra.json')
    meta=read(OUT/'pairs.json')
    if meta['mirrors']!=sha(OUT/'extra.json') or meta['gate']!=sha(REPORT/'v33a-audit.json'):
        raise ValueError('Changed mirrors')
    groups=defaultdict(dict)
    for r in lines(TRAIN):groups[r['group']][r['level']]=r
    order=sorted(groups,key=lambda g:digest('33b'+g))
    pairs=[]
    kinds=Counter()
    for g in order:
        q=groups[g]
        if 0 not in q:continue
        orig=q[0]
        if g in mirrors:
            target=mirrors[g]
            role='mirror'
        elif (2 in q and q[2]['scenario']=='rewrite_style_informal'
              and all(len(re.findall(r'\b(I|me|my)\b',t))>=2 for t in [orig['text'],q[2]['text']])):
            role='informal'
            target=q[2]['text']
        elif orig['source']=='GRADTEX' and 1 in q and kinds['light']<3200:
            target=q[1]['text']
            role='light'
        elif orig['source']=='GRADTEX' and 2 in q and kinds['moderate']<1400:
            target=q[2]['text']
            role='moderate'
        elif orig['source'] in ('Re3','BEEMO','OASST') and kinds[orig['source']]<240:
            target=None
            role=orig['source']
        else:continue
        if target and (target==orig['text'] or len(target.split())>950):continue
        if len(orig['text'].split())>950:continue
        src=orig['text']
        if role in ('informal','mirror') and int(digest(g)[0],16)%2:
            src,target=regional(src),regional(target)
        kinds[role]+=1
        cluster=orig.get('cluster') or g
        pairs.append((src,target,role,int(digest(str(cluster))[:8],16)%10==0))
    if kinds['light']<2000 or kinds['mirror']<40:raise ValueError(kinds)
    texts=[]
    parents=[]
    units=[]
    for source,target,role,val in pairs:
        i=len(texts)
        texts.append(source)
        parents.append(-1)
        if target:
            parents.append(i)
            texts.append(target)
        units.append(([i,i+1] if target else [i],role,val))
    return texts,parents,units,kinds


def encode_split(base,tok,texts,tag,parents=None):
    # Atomic, order-bound chunks permit resumption after a GPU interruption.
    directory=OUT/'vectors'/tag
    directory.mkdir(exist_ok=True,parents=True)
    start=time.monotonic()
    recipe=sha(ROOT/'scripts/sg33_mil.py'),sha(BASE/'strict/final.safetensors')
    i=0
    blocks=[]
    while i<len(texts):
        end=min(i+512,len(texts))
        if parents and end<len(texts) and parents[end]>=0:end-=1
        p=None if parents is None else [v-i if v>=0 else -1 for v in parents[i:end]]
        sub=texts[i:end]
        stamp=digest(repr((list(map(digest,sub)),p,recipe)))
        path=directory/f'{i}.npz'
        if not path.exists():
            values=extract(base,tok,sub,p)
            tmp=path.with_suffix('.part')
            with tmp.open('wb') as f:np.savez(f,stamp=stamp,**values)
            tmp.replace(path)
        with np.load(path,allow_pickle=False) as cache:
            if str(cache['stamp'])!=stamp:raise ValueError('Stale cache')
            blocks.append({k:cache[k] for k in ('features','lengths','extent','local')})
        i=end
        budget=env.budget()
        if len(blocks)%8==1 or i==len(texts):
            print(tag,i,'of',len(texts),round(time.monotonic()-start,1),budget,flush=True)
        if time.monotonic()-start>1500:raise TimeoutError('Encoding budget')
    return {k:np.concatenate([block[k] for block in blocks]) for k in blocks[0]}


def train(base,tok):
    if WEIGHTS.exists() or (OUT/'freeze.json').exists():raise RuntimeError('Already trained')
    texts,parents,units,kinds=samples()
    print('Training mix',kinds,flush=True)
    data=encode_split(base,tok,texts,'train',parents)
    eligible=[i for i in range(len(texts)) if parents[i]>=0]
    true=data['extent']
    train_units=[u for u in units if not u[2] and (len(u[0])==1 or true[u[0][1]]>0)]
    val=np.array([i for unit,_,valid in units if valid for i in unit])
    hold=[i for i in val if parents[i]>=0]
    torch.manual_seed(SEED)
    rng=random.Random(SEED)
    # The private copy inherits requires_grad=False from the locked feature extractor.
    net=Reader(base).to('cuda').requires_grad_(True)
    if any(p.requires_grad for p in base.parameters()):raise RuntimeError('Encoder thawed')
    initial=net.pool[1].weight.detach().clone()
    optimizer=torch.optim.AdamW([{'params':net.pool.parameters(),'lr':.00018},
                                {'params':[*net.size.parameters(),*net.edit.parameters()],'lr':.001}],weight_decay=.01)
    take=batches(data,'cuda')
    history=[]
    best=-1e9
    for epoch in range(10):
        net.train()
        rng.shuffle(train_units)
        for start in range(0,len(train_units),48):
            batch=train_units[start:start+48]
            idx=np.array([i for unit,_,_ in batch for i in unit])
            weights=torch.tensor([4. if role=='mirror' else 1. for unit,role,_ in batch for _ in unit],device='cuda')
            x,mask,extent,local=take(idx)
            positive=torch.as_tensor([parents[i]>=0 for i in idx],device='cuda')
            pos=positive.nonzero().ravel()
            z,size,window,amount=net(x,mask)
            binary=(F.binary_cross_entropy_with_logits(z,positive.float(),reduction='none')*weights).mean()
            ranking=F.softplus(.4+z[pos-1]-z[pos]).mean() if len(pos) else 0.
            regression=F.smooth_l1_loss(size,extent,beta=.08)
            local_size=F.smooth_l1_loss(amount[mask],local[mask],beta=.08)
            localized=F.binary_cross_entropy_with_logits(window[mask],(local[mask]>0).float())
            loss=binary+.35*ranking+2.*regression+local_size+.25*localized
            if not torch.isfinite(loss):raise ValueError('Non-finite loss')
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
            optimizer.step()
        scores=predict(net,data,'cuda')
        auc=roc_auc_score([parents[i]>=0 for i in val],scores[val,0])
        mae=float(np.mean(np.abs(scores[hold,1]-true[hold])))
        rank=float(np.mean([scores[i,0]>scores[parents[i],0] for i in hold]))
        metric=auc+.25*rank-.5*mae
        history.append(dict(epoch=epoch+1,auc=float(auc),mae=mae,rank=rank))
        print(history[-1],flush=True)
        if metric>best:
            best=metric
            best_epoch=epoch+1
            save_file(net.state_dict(),OUT/'candidate.safetensors')
    (OUT/'candidate.safetensors').replace(WEIGHTS)
    delta=(load_file(WEIGHTS,device='cuda')['pool.1.weight']-initial).abs().max().item()
    if not delta>0:raise RuntimeError('Pool did not train')
    casual=[u for u,kind,val in units if kind in ('informal','mirror') and not val]
    summary=dict(sha256=sha(WEIGHTS),source=sha(TRAIN),base=sha(BASE/'strict/final.safetensors'),
                 fitted_casual=len(casual),spaced_hyphen=[sum(' - ' in texts[p[j]] for p in casual) for j in (0,1)],
                 seed=SEED,pool_max_change=delta,pairs=read(OUT/'pairs.json'),history=history,selected=best_epoch,
                 groups=kinds,windows=len(data['features']),train_families=len(train_units),
                 validation_pairs=len(hold),edit_targets=len(np.unique(true[eligible])),
                 budget=env.budget(),script=sha(ROOT/'scripts/sg33_train.py'))
    write(OUT/'training.json',summary)
    write(REPORT/'v33b-training.json',summary)


def score(base,tok,name):
    if name!='cal':
        from eval.v33_audit import verify as verify_policy
        verify_policy('b')
    if sha(WEIGHTS)!=read(OUT/'training.json')['sha256']:raise ValueError('Reader changed')
    source=verify(name)
    rows=read(path_for(name)) if name=='screens' else list(lines(path_for(name)))
    texts=[r['text'] for r in rows]
    net=Reader(base).to('cuda')
    net.load_state_dict(load_file(WEIGHTS))
    data=encode_split(base,tok,texts,name)
    values=predict(net,data,'cuda')
    path=OUT/(name+'.npz')
    tmp=path.with_suffix('.part')
    with tmp.open('wb') as f:
        np.savez(f,values=values,order=[digest(t) for t in texts],weights=sha(WEIGHTS),source=source)
    if path.exists() and sha(path)!=sha(tmp):raise ValueError('Rescore drift')
    tmp.replace(path)
    write(OUT/(name+'.meta.json'),dict(sha256=sha(path),windows=len(data['features']),budget=env.budget()))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('phase',choices=['fit','audit'])
    args=parser.parse_args()
    authorize()
    env.gpu()
    base,tok=load('small','cuda')
    base.requires_grad_(False)
    if args.phase=='fit':
        if not (OUT/'training.json').exists():train(base,tok)
        score(base,tok,'cal')
    else:
        for name in ('test','style','screens'):score(base,tok,name)


if __name__=='__main__':
    with offline():main()
