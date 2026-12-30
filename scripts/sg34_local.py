"""Private CPU replay of the frozen 3.4 teacher. No download or text persistence."""
import gc,json,sys
from sg34_encode import torch,load,contextual,offline
from sg34_tokens import Dataset,TokenReader,predict
from sg34_data import WORK,PRE,LAST,read,tokenize,span_ends,clean,np
from sg34_train import verify_token,load_file,WEIGHTS
from sg34_fit import verify_policy
from sg34_prompt import margin,operating
from sg32_features import compute
from sg31_stack import coverage
from sg33_fit import adjusted,routing,conditioned,logits
from backend.detection.teacher32 import style,evidence
from backend.detection.teacher34 import LABELS,score
from backend.detection.teacher31 import REGISTERS
from eval.v34_prompt import verify_prompt,verify_freeze


def analyze(texts, *, device='cpu'):
    verify_freeze()
    policy=verify_policy()
    verify_token()
    prompt=verify_prompt()
    previous=read(LAST/'b/model.json')
    model=read(PRE/'model.json')
    tokens=[tokenize(t) for t in texts]
    inputs={}
    for kind in ('base','adapt','fake','small'):
        net,tok=load(kind,device)
        inputs[kind]=compute(kind,net,tok,texts)
        if kind=='small':
            hidden,_=contextual(net,tok,texts,tokens)
        del net,tok
        gc.collect()
    spans=[span_ends([w.group() for w in words]) for words in tokens]
    batch=dict(x=hidden,y=np.zeros(len(hidden)),spans=np.vstack(spans),
               sizes=list(map(len,tokens)),lengths=list(map(len,spans)),extent=np.zeros(len(tokens)))
    head=TokenReader()
    head.load_state_dict(load_file(WEIGHTS))
    values,probs=predict(head,Dataset([batch]),'cpu',True)
    s=inputs['small']
    a,b,r=evidence(inputs['base'],inputs['adapt'],inputs['fake'],s,[style(clean(t)) for t in texts])
    a,b=conditioned(a,b,s,[clean(t) for t in texts])
    z=logits(model,a,b,r)[:,:2]
    tier=routing(previous,a,r)
    q=adjusted(previous,z,a,r)-np.array(previous['cut'])[tier]
    m=margin(prompt,a,s,z,r,q)
    p=operating(m,z[:,0],.9)
    _,eligible,short=coverage(texts)
    # This local comparison panel exposes only Strict.
    result=score(policy,a,r,z,tier,s,m,p,values,eligible,short,np.zeros((len(texts),4)))
    for i,text in enumerate(texts):
        if not eligible[i] and not short[i]:
            yield dict(error='Use at least 80 words of English prose for a reliable comparison.')
            continue
        masked=clean(text)
        start=text.replace('\r\n','\n').find(masked)
        light,heavy=policy['boundaries']
        degree=1 if result['extent'][i]<light else 2 if result['extent'][i]<heavy else 6
        proposal=LABELS[3 if result['p_gen'][i]>=.5 else degree]
        yield dict(register=REGISTERS[r[i]],proposal=proposal,verdict=LABELS[result['bands'][i,0]],generation=float(p[i]),editing=float(result['editing'][i]),
                   extent=float(result['extent'][i]),provisional=bool(short[i]),
                   tokens=[[start+t.start(),start+t.end(),round(float(v),4)] for t,v in zip(tokens[i],probs[i],strict=True)])


if __name__=='__main__':
    with offline():
        docs=json.loads(sys.stdin.buffer.read().decode('utf8'))
        print(json.dumps(list(analyze(docs)),allow_nan=False))
