"""Research-only CLI for reproducing the gated 3.3 runs. No publishing or network."""
import gc,json,sys,argparse
from contextlib import redirect_stdout
import numpy as np
from sg32_features import env,load,compute,torch
from sg31_stack import coverage
from sg33_fit import WORK,PRE,REPORT,read,sha,logits,clean,conditioned
from backend.detection.teacher32 import style,evidence,decide as previous,BANDS,MODES,REGISTERS
from backend.detection.teacher33 import decide,consensus,routing
from eval.v33_audit import offline,verify,verify_freeze


def analyze(texts,stage,device):
    verify_freeze()
    policy=verify(stage)
    validation=read(REPORT/f'v33{stage}-audit.json')
    if validation['model_sha256']!=sha(WORK/stage/'model.json'):raise ValueError('Unverified run')
    model=read(PRE/'model.json')
    data={}
    for kind in ('base','adapt','fake','small'):
        net,tok=load(kind,device)
        data[kind]=compute(kind,net,tok,texts)
        if kind=='small' and stage=='b':
            from sg33_mil import Reader,predict,extract
            from safetensors.torch import load_file
            head=Reader(net).to(device)
            head.load_state_dict(load_file(WORK/'b/reader.safetensors'))
            values=predict(head,extract(net,tok,texts),device)
            del head
        del net,tok
        gc.collect()
        if device=='cuda':torch.cuda.empty_cache()
    cleaned=[clean(t) for t in texts]
    s=data['small']
    a,b,r=evidence(data['base'],data['adapt'],data['fake'],s,[style(t) for t in cleaned])
    a,b=conditioned(a,b,s,cleaned)
    _,eligible,short=coverage(texts)
    margins=logits(model,a,b,r)
    legacy,extent=previous(model,margins,r,s,eligible,short)
    z=margins[:,:2]
    if stage=='b':
        from sg33_bfit import apply_b
        z,extent=apply_b(policy,z,values)
    output=decide(policy,z,a,r,extent,eligible,short,legacy)
    floor=consensus(a,policy['tail'])
    tier=routing(policy,a,r)
    for i in range(len(texts)):
        ok=bool(eligible[i] or short[i])
        tracks={k:dict(raw=float(v['raw'][i]) if ok else None,strict=float(v['score'][i]) if ok else None,
                       verdicts={m:BANDS[v['bands'][m][i]] for m in MODES}) for k,v in output.items()}
        yield dict(engine=policy['version'],research_only=True,release_blocked=True,
                   caution='Experimental scores cannot establish authorship. Review is not a positive.',
                   floor_verified=validation['verified'],floor_fired=bool(floor[i]) if ok else None,
                   eligible=bool(eligible[i]),provisional=bool(short[i]),register=REGISTERS[r[i]] if ok else None,
                   operating_tier=int(tier[i]) if ok else None,tracks=tracks,edit_extent=float(extent[i]) if ok else None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stage',choices=['a','b'],required=True)
    p.add_argument('--device',choices=['cpu','cuda'],default='cpu')
    args=p.parse_args()
    text=sys.stdin.buffer.read(1000001)
    if len(text)>1000000 or not text.strip():p.error('Supply one UTF-8 document of at most 1 MB')
    with redirect_stdout(sys.stderr):
        if args.device=='cuda':env.gpu()
        result=next(analyze([text.decode('utf-8-sig')],args.stage,args.device))
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=='__main__':
    with offline():main()
