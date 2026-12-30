"""Local 3.4 token training and scoring with a frozen neural feature extractor."""
import argparse,time
from collections import Counter
from sg34_encode import torch,device,budget,text_rows,offline,ENCODER,STORE
from sg34_tokens import Dataset,TokenReader,chunks,predict,F
from sg34_data import WORK,ROOT,REPORT,np,read,write,sha,digest
from safetensors.torch import save_file,load_file
from sklearn.metrics import roc_auc_score,average_precision_score
SEED=34037
WEIGHTS=WORK/'token.safetensors'


def train():
    if WEIGHTS.exists() or (WORK/'token-freeze.json').exists():raise ValueError('Already fitted')
    rows=text_rows('train')
    valid=np.array([int(digest(str(q['cluster']))[:8],16)%12==0 for q in rows])
    is_edit=np.array([q['parent']>=0 for q in rows])
    for i,q in enumerate(rows):
        if is_edit[i] and valid[i]!=valid[q['parent']]:raise ValueError('Broken family')
    data=Dataset(chunks('train'))
    if len(data.parts)!=len(rows):raise ValueError('Training order')
    print('Training tokens',data.sizes.sum(),budget(),flush=True)
    # All training rows receive labels, including the family-held-out selection split.
    token_counts=Counter()
    for i,(_,y,_,_) in enumerate(data.parts):
        if not is_edit[i] and y.any():raise ValueError('Human labeled as edited')
        token_counts['positive']+=int(y.sum())
        token_counts['unchanged']+=int(len(y)-y.sum())
        if not is_edit[i]:token_counts['human']+=len(y)
    train_idx=np.flatnonzero(~valid)
    val_idx=np.flatnonzero(valid)
    weights=np.array([{'light':2.,'mirror':1.75,'BEEMO':1.7,'OASST':1.4,'Re3':1.3}.get(q['kind'],1.)
                      for q in rows],dtype=np.float32)
    torch.manual_seed(SEED)
    rng=np.random.default_rng(SEED)
    model=TokenReader().cuda()
    opt=torch.optim.AdamW(model.parameters(),lr=.0012,weight_decay=.01)
    start=time.monotonic()
    history=[]
    best=-np.inf
    for epoch in range(7):
        model.train()
        if epoch==4:
            for g in opt.param_groups:g['lr']=.0004
        for idx in data.batches(train_idx,rng):
            args,y,real=data.batch(idx,'cuda')
            tok,det,mean,aux=model(*args)
            mask=args[1]
            n=mask.sum(1).clamp(min=1)
            binary=torch.as_tensor(is_edit[idx],device='cuda',dtype=torch.float)
            weight=torch.as_tensor(weights[idx],device='cuda')
            # Actual word labels are the primary objective. Stabilize localized detection
            # with an auxiliary document target and supervise both extent estimates.
            word=(F.binary_cross_entropy_with_logits(tok,y,reduction='none')*mask).sum(1)/n
            binary_loss=F.binary_cross_entropy_with_logits(det,binary,reduction='none')
            fraction=(y*mask).sum(1)/n
            loss=(weight*(word+.19*binary_loss+.45*F.smooth_l1_loss(mean,fraction,beta=.08,reduction='none')+
                          .75*F.smooth_l1_loss(aux,real,beta=.08,reduction='none'))).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True)
            opt.step()
        model.eval()
        preds=np.zeros((len(rows),3))
        probs=[]
        gold=[]
        with torch.no_grad():
            for idx in data.batches(val_idx):
                args,y,_=data.batch(idx,'cuda')
                tok,det,mean,aux=model(*args)
                preds[idx]=torch.stack([det,mean,aux],1).cpu().numpy()
                probs.append(tok.sigmoid()[args[1]].cpu().numpy())
                gold.append(y[args[1]].cpu().numpy())
        p=np.concatenate(probs)
        t=np.concatenate(gold)
        light=valid&np.array([q['kind'] in ('light','GRADTEX','BEEMO','OASST','Re3') for q in rows])
        auc=float(roc_auc_score(is_edit[valid],preds[valid,0]))
        low=float(roc_auc_score(is_edit[light],preds[light,0],max_fpr=.05))
        ap=float(average_precision_score(t,p))
        mae=float(np.mean([abs(preds[i,2]-data.parts[i][3]) for i in val_idx if is_edit[i]]))
        metric=auc+low+.4*ap-.5*mae
        row=dict(epoch=epoch+1,auc=auc,partial_light_auc=low,token_ap=ap,baseline=float(t.mean()),mae=mae)
        history.append(row)
        if metric>best:
            best=metric
            selected=epoch+1
            save_file(model.state_dict(),WORK/'best.safetensors')
        print(row,'seconds',round(time.monotonic()-start),budget(),flush=True)
        if time.monotonic()-start>1500:raise TimeoutError('Training budget')
    (WORK/'best.safetensors').replace(WEIGHTS)
    files=[ROOT/'scripts'/f'sg34_{k}.py' for k in ('data','train','encode','tokens')]
    result=dict(sha256=sha(WEIGHTS),base=sha(ENCODER),seed=SEED,selected=selected,history=history,
                token_counts=token_counts,train_documents=len(train_idx),validation_documents=len(val_idx),
                train_mix=Counter(q['kind'] for q,v in zip(rows,valid) if not v),
                vector_index=sha(STORE/'train/index.json'),budget=budget(),
                lineage={p.relative_to(ROOT).as_posix():sha(p) for p in files})
    write(WORK/'token-freeze.json',result)
    write(REPORT/'v34-token.json',result)


def verify_token():
    pin=read(WORK/'token-freeze.json')
    if (pin!=read(REPORT/'v34-token.json') or sha(WEIGHTS)!=pin['sha256'] or sha(ENCODER)!=pin['base'] or
        any(sha(ROOT/p)!=s for p,s in pin['lineage'].items())):raise ValueError('Token lineage drift')


def score(name):
    verify_token()
    if name!='cal':
        from sg34_fit import verify_policy
        verify_policy()
    rows=text_rows(name)
    net=TokenReader().cuda()
    net.load_state_dict(load_file(WEIGHTS))
    scores=[]
    heatmaps=[]
    for i,chunk in enumerate(chunks(name)):
        values,probs=predict(net,Dataset([chunk]),'cuda',keep=name=='screens')
        scores.append(values)
        if name=='screens':heatmaps.extend(probs)
        if i%32==0:print(name,i*256,budget(),flush=True)
    path=WORK/(name+'.token.npz')
    tmp=path.with_suffix('.part')
    if len(rows)!=sum(map(len,scores)):raise ValueError('Token alignment')
    with tmp.open('wb') as stream:
        np.savez(stream,values=np.vstack(scores),order=[digest(q['text']) for q in rows],weights=sha(WEIGHTS),
                 **{f'heat{i}':p for i,p in enumerate(heatmaps)})
    if path.exists() and sha(path)!=sha(tmp):raise RuntimeError('Evidence drift')
    tmp.replace(path)
    write(WORK/(name+'.token.json'),dict(rows=len(rows),sha256=sha(path),index=sha(STORE/name/'index.json')))


def main():
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['fit','audit'])
    args=p.parse_args()
    device()
    if args.stage=='fit':
        if not (WORK/'token-freeze.json').exists():train()
        score('cal')
    else:
        for name in ['test','style','screens']:score(name)


if __name__=='__main__':
    with offline():main()
