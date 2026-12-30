"""Window encoder and trainable Track B readout. Track A is never loaded here."""
import numpy as np
from sg32_features import env,torch,load,encode,windows,clean
from rapidfuzz.distance import Levenshtein
from torch import nn
from torch.nn import functional as F


def changes(src,dst):
    """Token edit distance / longer sequence. Attribute deletions to the nearest survivor."""
    counts=np.zeros(max(1,len(dst)),dtype=np.float32)
    ops=Levenshtein.editops(src,dst)
    for op in ops:counts[min(op.dest_pos,len(counts)-1)]+=1
    return len(ops)/max(len(src),len(dst),1),counts


def local_targets(ids,src):
    starts=[0] if len(ids)<=190 else [*range(0,len(ids)-190,128),len(ids)-190]
    value,counts=changes(src,ids) if src is not None else (0.,np.zeros(max(1,len(ids))))
    return value,[min(1.,float(counts[i:i+190].mean())) for i in starts]


class Reader(nn.Module):
    """Initialize from the paired encoder's own SG-3C pool and edit logits."""
    def __init__(self,base):
        super().__init__()
        import copy
        self.pool=copy.deepcopy(base.pool)
        self.edit=nn.Linear(384,1)
        self.size=nn.Linear(384,1)
        with torch.no_grad():
            for target,source in zip(self.edit.parameters(),base.classes.parameters()):
                target.copy_((source[1:3].mean(0)-source[0]).unsqueeze(0)*.5)
            self.size.weight.copy_(base.extent.weight*.25)
            self.size.bias.fill_(-2.)

    def forward(self,x,mask):
        hidden=self.pool(x)
        local=self.edit(hidden).squeeze(-1)
        change=self.size(hidden).squeeze(-1).sigmoid()
        n=mask.sum(1).clamp(min=1)
        # Top two scores emphasize local edits. Mask padding before ranking and averaging.
        top=local.masked_fill(~mask,-1e4).topk(min(2,local.shape[1]),dim=1).values
        best=top[:,0]
        second=torch.where(n>1,top[:,-1],best)
        margin=.50*best+.25*second+.25*(local*mask).sum(1)/n
        extent=(change*mask).sum(1)/n
        return margin,extent,local,change


@torch.no_grad()
def extract(base,tok,texts,parents=None):
    chunks=[]
    lengths=[]
    targets=[]
    fraction=[]
    codes=list(encode(tok,[dict(text=clean(t)) for t in texts]))
    for i,ids in enumerate(codes):
        parent=None if parents is None or parents[i]<0 else codes[parents[i]]
        frac,values=local_targets(ids,parent)
        blocks=[block for block,_ in windows(ids)]
        if len(blocks)!=len(values):raise ValueError('Window mismatch')
        lengths.append(len(blocks))
        chunks.extend(blocks)
        targets.extend(values)
        fraction.append(frac)
    cached=[]
    hook=base.pool.register_forward_pre_hook(lambda layer,args:cached.append(args[0].detach().float().cpu()))
    device=next(base.parameters()).device
    try:
        for i in range(0,len(chunks),80):
            x=torch.as_tensor(np.stack(chunks[i:i+80]),device=device,dtype=torch.long)
            mask=(x!=0).flip(1).cumsum(1).flip(1)>0
            base(x,mask.long())
    finally:hook.remove()
    return dict(features=torch.cat(cached).numpy(),lengths=np.array(lengths),
                local=np.array(targets,dtype=np.float32),extent=np.array(fraction,dtype=np.float32))


def batches(data,device):
    x=torch.as_tensor(data['features'],device=device)
    lengths=data['lengths']
    start=np.cumsum(lengths)-lengths
    local=torch.as_tensor(data['local'],device=device)
    extent=torch.as_tensor(data['extent'],device=device)
    def take(idx):
        offsets=np.arange(lengths[idx].max())[None,:]
        mask=offsets<lengths[idx,None]
        pick=torch.as_tensor(start[idx,None]+offsets*mask,device=device)
        return x[pick],torch.as_tensor(mask,device=device),extent[idx],local[pick]
    return take


@torch.no_grad()
def predict(net,data,device):
    take=batches(data,device)
    net.eval()
    result=[]
    for i in range(0,len(data['lengths']),96):
        x,mask,_,_=take(np.arange(i,min(i+96,len(data['lengths']))))
        z,level,local,_=net(x,mask)
        result.append(torch.stack([z,level,local.masked_fill(~mask,-1.e4).amax(1)],dim=1).cpu().numpy())
    values=torch.from_numpy(np.vstack(result)).double().numpy()
    if not np.isfinite(values).all():raise ValueError('Non-finite Track B')
    return values
