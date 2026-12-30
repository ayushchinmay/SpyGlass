"""One-document local research command. No model downloads or input logging."""
import argparse
import gc
import json
import sys
import numpy as np
from scipy.special import expit
from sg32_features import compute,env,load,torch
from sg32_split import ROOT,WORK,BASE,REPORT,read,sha,digest
from sg31_stack import coverage
from sg3_clean import clean
from backend.detection.teacher32 import TRACKS,REGISTERS,MODES,BANDS,style,evidence,logits,decide
from eval.score import offline


def analyze(texts,device='cpu'):
    freeze=read(WORK/'freeze.json')
    if sha(WORK/'model.json')!=freeze['model_sha256'] or freeze!=read(REPORT/'v32-fit.json'):
        raise ValueError('Frozen 3.2 model changed')
    for name,d in freeze['lineage'].items():
        if sha(ROOT/name)!=d:raise ValueError('Changed dependency '+name)
    model=read(WORK/'model.json')
    data={}
    for kind in ('base','adapt','fake','small'):
        network,tok=load(kind,device)
        data[kind]=compute(kind,network,tok,texts)
        del network,tok
        gc.collect()
        if device=='cuda':torch.cuda.empty_cache()
    small=data['small']
    a,b,register=evidence(data['base'],data['adapt'],data['fake'],small,[style(clean(t)) for t in texts])
    _,eligible,short=coverage(texts)
    if model.get('context'):
        from backend.detection.register32 import conditioned
        a,b=conditioned(a,b,small,[clean(t) for t in texts])
    z=logits(model,a,b,register)
    outputs,extent=decide(model,z,register,small,eligible,short)
    for i in range(len(texts)):
        supported=bool(eligible[i] or short[i])
        results={}
        for name,out in outputs.items():
            results[name]=dict(signal=float(out['raw'][i]) if supported else None,
                               strict_score=float(out['score'][i]) if supported else None,
                               decisions={m:BANDS[out['bands'][m][i]] for m in MODES})
        yield dict(engine='SpyGlass 3.2 Local',research_only=True,device=device,eligible=bool(eligible[i]),
                   provisional=bool(short[i]),register=REGISTERS[register[i]] if supported else None,
                   tracks=results,edit_extent=float(extent[i]) if supported else None,
                   evidence=dict(base_desklib=float(expit(a[i,1])),adapted_desklib=float(expit(a[i,0])),
                       fakespot=float(expit(a[i,2])),consensus=float(expit(a[i,3])),
                       window_peak=float(small[i,8]),top_two_mean=float(small[i,9]),
                       p90=float(small[i,10]),windows=int(small[i,11])) if supported else {})


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--device',choices=['cuda','cpu'],default='cpu')
    ap.add_argument('--check-screens',action='store_true')
    args=ap.parse_args()
    if args.check_screens:
        if args.device!='cpu':ap.error('Reference check requires CPU')
        ref=BASE/'screens.json'
        if sha(ref)!=read(BASE/'strict/probe-veto.json')['screens']:raise ValueError('Fixture mismatch')
        samples=read(ref)
        result=list(analyze([r['text'] for r in samples]))
        for q,r in zip(result,samples,strict=True):q['text_sha256']=digest(r['text'])
        env.write(WORK/'cpu-screens.json',result)
        print('Scored',len(result),'offline controls')
        return
    text=sys.stdin.buffer.read(1000001)
    if not text.strip() or len(text)>1000000:ap.error('Supply one UTF-8 document of at most 1 MB')
    if args.device=='cuda':
        from contextlib import redirect_stdout
        with redirect_stdout(sys.stderr):env.gpu()
    print(json.dumps(next(analyze([text.decode('utf-8-sig')],args.device)),indent=2,allow_nan=False))


if __name__=='__main__':
    with offline():main()
