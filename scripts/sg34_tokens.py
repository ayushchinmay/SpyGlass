"""Trainable token readout over a frozen SG-3C encoder. No document severity in detection."""
from sg34_encode import torch,np,STORE,sha,read,env
from torch import nn
import torch.nn.functional as F


class TokenReader(nn.Module):
    def __init__(self):
        super().__init__()
        self.project=nn.Sequential(nn.LayerNorm(384),nn.Linear(384,96),nn.GELU(),nn.Dropout(.12))
        self.context=nn.Conv1d(96,96,5,padding=2)
        self.token=nn.Sequential(nn.LayerNorm(96),nn.Linear(96,1))
        self.distance=nn.Sequential(nn.Linear(96,32),nn.GELU(),nn.Linear(32,1))
        self.detector_scale=nn.Parameter(torch.tensor(1.2))
        self.detector_bias=nn.Parameter(torch.tensor(1.5))

    def forward(self,x,mask,spans,valid):
        h=self.project(x)*mask[:,:,None]
        h=(h+F.gelu(self.context(h.transpose(1,2)).transpose(1,2)))*mask[:,:,None]
        token=self.token(h).squeeze(-1)
        prob=token.sigmoid()*mask
        n=mask.sum(1).clamp(min=1)
        # Detection receives only local edit probabilities. Adjacent spans overlap by 15 words.
        cdf=F.pad(prob.cumsum(1),(1,0))
        left,right=spans.unbind(2)
        local=(cdf.gather(1,right)-cdf.gather(1,left))/(right-left).clamp(min=1)
        top=local.masked_fill(~valid,-1e4).topk(min(5,local.shape[1]),dim=1).values
        pooled=(top*torch.softmax(12.*top,dim=1)).sum(1)
        detect=F.softplus(self.detector_scale)*torch.logit(pooled.clamp(1e-6,1-1e-6))+self.detector_bias
        mean=prob.sum(1)/n
        aux=self.distance(h.sum(1)/n[:,None]).squeeze(-1).sigmoid()
        return token,detect,mean,aux


def chunks(name):
    folder=STORE/name
    index=read(folder/'index.json')
    for i,h in enumerate(index['files']):
        path=folder/f'{i*256:05d}.npz'
        if sha(path)!=h:raise ValueError('Changed representation')
        with np.load(path,allow_pickle=False) as f:yield {k:f[k] for k in ['x','y','sizes','spans','lengths','extent']}


class Dataset:
    def __init__(self,items):
        self.parts=[]
        self.sizes=[]
        for item in items:
            positions=np.r_[0,np.cumsum(item['sizes'])]
            ranges=np.r_[0,np.cumsum(item['lengths'])]
            for j,(n,t) in enumerate(zip(item['sizes'],item['extent'])):
                window=slice(positions[j],positions[j+1])
                spans=item['spans'][ranges[j]:ranges[j+1]]
                self.parts.append((item['x'][window],item['y'][window],spans,t))
                self.sizes.append(int(n))
        self.sizes=np.asarray(self.sizes)

    def batch(self,idx,device):
        sub=[self.parts[i] for i in idx]
        h=len(sub)
        w=max(1,max(len(row[0]) for row in sub))
        p=max(len(row[2]) for row in sub)
        x=np.zeros((h,w,384),np.float16)
        y=np.zeros((h,w),np.float32)
        mask=np.zeros((h,w),bool)
        spans=np.zeros((h,p,2),np.int64)
        valid=np.zeros((h,p),bool)
        t=np.zeros(h,np.float32)
        for i,(state,labels,windows,target) in enumerate(sub):
            n=len(state)
            x[i,:n]=state
            y[i,:n]=labels
            mask[i,:n]=True
            spans[i,:len(windows)]=windows
            valid[i,:len(windows)]=True
            t[i]=target
        X,M,S,V,Y,T=[torch.as_tensor(v,device=device) for v in (x,mask,spans,valid,y,t)]
        return (X.float(),M,S,V),Y,T

    def batches(self,idx,rng=None):
        # Bound padding and memory even for unusually long documents.
        order=idx[np.argsort(self.sizes[idx],kind='stable')]
        groups=[]
        i=0
        while i<len(order):
            count=min(64,len(order)-i)
            while count>1 and self.sizes[order[i+count-1]]*count>24576:count=max(1,count//2)
            groups.append(order[i:i+count])
            i+=count
        if rng is not None:rng.shuffle(groups)
        return groups


@torch.no_grad()
def predict(net,data,device,keep=False):
    net.eval()
    result=np.empty((len(data.parts),3))
    raw=[None]*len(data.parts)
    for idx in data.batches(np.arange(len(data.parts))):
        args,_,_=data.batch(idx,device)
        token,detect,mean,aux=net(*args)
        result[idx]=torch.stack([detect,mean,aux],1).cpu().numpy()
        if keep:
            values=token.sigmoid().cpu().numpy()
            for i,vec in zip(idx,values):raw[i]=vec[:data.sizes[i]].copy()
    if not np.isfinite(result).all():raise ValueError('Nonfinite token evidence')
    return result,raw
