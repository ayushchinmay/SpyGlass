"""Frozen contextual representation per lexical token. No Track A inference or training."""
import time,shutil,argparse,subprocess
from sg32_features import torch,env,load,windows,verify,path_for
from sg34_data import WORK,REPORT,ROOT,BASE,read,write,lines,sha,digest,training,tokenize,clean,alignment,span_ends,np
from eval.score import offline

ENCODER=BASE/'strict/final.safetensors'
STORE=WORK/'vectors'
GIB=2**30


def budget():
    free,total=torch.cuda.mem_get_info()
    rss=env.psutil.Process().memory_info().rss/GIB
    peak=torch.cuda.max_memory_allocated()/GIB
    if free/GIB<2.5 or peak>1.20 or rss>16 or shutil.disk_usage(WORK).free<30*GIB:
        raise RuntimeError(f'Resource reserve reached {free/GIB:.2f} GPU free, {peak:.2f} peak, {rss:.2f} RAM')
    return [round(peak,3),round(rss,3),round(free/GIB,3)]


def device():
    # Small-footprint run. Keep the encoder and reader in separate processes.
    free,total=torch.cuda.mem_get_info()
    if free/GIB<3.25:raise RuntimeError('Less than 3.25 GiB free')
    torch.cuda.set_per_process_memory_fraction(min(1.35*GIB,free-2.5*GIB)/total)
    print('CUDA budget',budget(),flush=True)


def text_rows(name):
    if name=='train':
        rows=training()
        if digest(repr([digest(q['text']) for q in rows]))!=read(REPORT/'v34-training-data.json')['order']:
            raise ValueError('Training order changed')
    else:
        verify(name)
        rows=read(path_for(name)) if name=='screens' else list(lines(path_for(name)))
    return rows


def layout(tokens,encoded):
    # Use the subword containing each token midpoint. For overlapping windows,
    # choose the view with greatest left/right context. No token is double counted.
    ids=np.array(encoded.ids,dtype=np.int32)
    if len(ids)==0 and tokens:raise ValueError('Unencoded token')
    blocks=[v for v,_ in windows(ids)]
    starts=np.array([0] if len(ids)<=190 else [*range(0,len(ids)-190,128),len(ids)-190])
    if not tokens:return blocks,np.empty((0,2),int)
    mids=np.array([(t.start()+t.end()-1)//2 for t in tokens])
    end=np.maximum.accumulate(np.asarray(encoded.offsets)[:,1])
    pos=np.minimum(np.searchsorted(end,mids,side='right'),len(ids)-1)
    boundaries=(starts[1:]+starts[:-1]+189)/2
    owner=np.searchsorted(boundaries,pos)
    local=pos-starts[owner]+1
    if np.any((local<1)|(local>190)):raise ValueError('Window edge')
    return blocks,np.column_stack([owner,local])


@torch.no_grad()
def contextual(base,tokenizer,texts,tokens,batch=32):
    blocks=[]
    gather=[]
    for enc,words in zip(tokenizer.encode_batch([clean(t) for t in texts],add_special_tokens=False),tokens,strict=True):
        chunks,idx=layout(words,enc)
        idx[:,0]+=len(blocks)
        gather.append(idx)
        blocks.extend(chunks)
    idx=np.vstack(gather)
    assert not np.any(np.diff(idx[:,0])<0)
    out=np.empty((len(idx),384),np.float16)
    dev=next(base.parameters()).device
    for i in range(0,len(blocks),batch):
        ids=torch.as_tensor(np.stack(blocks[i:i+batch]),device=dev,dtype=torch.long)
        mask=(ids!=0).flip(1).cumsum(1).flip(1)>0
        state=base.encoder(input_ids=ids,attention_mask=mask.long()).last_hidden_state
        lo,hi=np.searchsorted(idx[:,0],[i,i+batch])
        sel=idx[lo:hi]
        out[lo:hi]=state[sel[:,0]-i,sel[:,1]].half().cpu().numpy()
    return out,len(blocks)


def encode_split(name,base,tok):
    rows=text_rows(name)
    folder=STORE/name
    folder.mkdir(exist_ok=True,parents=True)
    start=time.monotonic()
    signature=[sha(ENCODER),sha(ROOT/'scripts/sg34_data.py'),sha(ROOT/'scripts/sg34_encode.py')]
    total=0
    windows_seen=0
    files=[]
    for i in range(0,len(rows),256):
        part=rows[i:i+256]
        path=folder/f'{i:05d}.npz'
        texts=[r['text'] for r in part]
        stamp=digest(repr((signature,[digest(t) for t in texts])))
        if not path.exists():
            tokens=[tokenize(t) for t in texts]
            x,n=contextual(base,tok,texts,tokens)
            ends=[]
            target=[]
            extent=[]
            for q,matches in zip(part,tokens):
                words=[w.group() for w in matches]
                parent=q.get('parent',-1)
                src=[t.group() for t in tokenize(rows[parent]['text'])] if name=='train' and parent>=0 else None
                y,frac=alignment(src,words)
                target.append(y)
                ends.append(span_ends(words))
                extent.append(frac)
            tmp=path.with_suffix('.part')
            with tmp.open('wb') as f:
                np.savez(f,stamp=stamp,x=x,n=n,y=np.concatenate(target).astype(np.uint8),
                         sizes=list(map(len,tokens)),spans=np.vstack(ends),lengths=list(map(len,ends)),extent=extent)
            tmp.replace(path)
        with np.load(path,allow_pickle=False) as v:
            if str(v['stamp'])!=stamp:raise ValueError('Stale vectors')
            total+=int(v['sizes'].sum())
            windows_seen+=int(v['n'])
        state=budget()
        files.append(sha(path))
        if i%4096==0 or i+256>=len(rows):
            print(name,i+len(part),'of',len(rows),'tokens',total,'seconds',round(time.monotonic()-start),state,flush=True)
        if time.monotonic()-start>2400:raise TimeoutError('Encoder budget exhausted')
    write(folder/'index.json',dict(files=files,rows=len(rows),tokens=total,windows=windows_seen,signature=signature))


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('stage',choices=['fit','audit'])
    args=ap.parse_args()
    if sha(ENCODER)!=read(REPORT/'v33b-training.json')['base']:raise ValueError('Encoder changed')
    if args.stage=='audit':
        if not (WORK/'token-freeze.json').exists():raise RuntimeError('Must freeze the token head')
        if not (WORK/'freeze.json').exists():raise RuntimeError('Must freeze the operating policy')
    device()
    base,tok=load('small','cuda')
    base.requires_grad_(False)
    for name in (['train','cal'] if args.stage=='fit' else ['test','style','screens']):encode_split(name,base,tok)


if __name__=='__main__':
    with offline():main()
