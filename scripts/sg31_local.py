"""Research-only teacher inference on one UTF-8 document from stdin. No saving or HTTP."""
import argparse
import json
import os
import sys
import sg31_desklib as runner

# Torch has already been initialized by the detector runner. Do not initialize
# the optional wheel again when importing the paired-edit functions.
os.environ.pop('SG3_TORCH_SITE',None)
from sg3_model import Paired,encode,BASE,PINNED
from sg3_score import windows
from sg31_secondary import load as load_secondary,predict as secondary
from sg31_stack import check_frozen,coverage,clean,PRIOR,design,decisions,REGISTERS,FEATURES,sha
from backend.detection.teacher31 import BANDS
from eval.score import offline
import numpy as np
from scipy.special import expit
from tokenizers import Tokenizer
from safetensors.torch import load_file

torch=runner.torch


@torch.inference_mode()
def paired_logits(model,tok,texts,device):
    result=np.zeros((len(texts),8))
    for i,ids in enumerate(encode(tok,[{'text':clean(s)} for s in texts])):
        chunks,weights=zip(*windows(ids))
        x=torch.as_tensor(np.stack(chunks),device=device,dtype=torch.long)
        for j,block in enumerate(x.split(16)):
            mask=(block!=0).flip(1).cumsum(1).flip(1)>0
            logits=model(block,mask.long()).cpu().numpy()
            result[i]+=np.asarray(weights[j*16:j*16+len(block)])@logits
    return result


def analyze(texts,device):
    f,m=check_frozen()
    for name,expected in PINNED.items():
        if sha(BASE/name)!=expected:raise ValueError('SG-3 base changed')
    bf16=bool(f['inputs']['cal']['bf16'] and device=='cuda' and torch.cuda.is_bf16_supported())
    desk,tok=runner.load_detector(runner.BASE,runner.OUT,device)
    d=runner.predict(desk,tok,texts,bf16=bf16)
    del desk
    roberta,tok=load_secondary(device)
    r=secondary(roberta,tok,texts,batch=8)
    del roberta
    paired=Paired()
    paired.load_state_dict(load_file(PRIOR/'strict/final.safetensors'))
    tok=Tokenizer.from_file(str(PRIOR/'strict/export/tokenizer.json'))
    a=paired_logits(paired.eval().to(device),tok,texts,device)
    cues,ok,short=coverage(texts)
    x,reg=design([v['logit'] for v in d],a,[v['logit'] for v in r],cues)
    raw,score,bands=decisions(m,x,reg,a,ok,short)
    for i,s in enumerate(score):
        evidence={name:dict(value=float(x[i,k]),contribution=float(x[i,k]*w),
                  **({'signal':float(expit(x[i,k]))} if k in (0,1,2,4) else {}))
                  for k,(name,w) in enumerate(zip(FEATURES,m['weights'],strict=True))}
        supported=ok[i] or short[i]
        yield dict(research_only=True,engine='SpyGlass Local 3.1',device=device,
                   desklib_precision='bf16' if bf16 else 'fp32',
                   eligible=bool(ok[i]),provisional=bool(short[i]),register=REGISTERS[reg[i]],
                   raw=float(raw[i]) if supported else None,score=float(s) if supported else None,
                   bands={mode:BANDS[band[i]] for mode,band in bands.items()},
                   omitted_interior_tokens={'Desklib':d[i]['omitted'],'Fakespot':r[i]['omitted']},
                   logit_intercept=m['intercept'],evidence=evidence if supported else {})


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    ap.add_argument('--check-screens',action='store_true',
                    help='Reproduce the CPU cross-check of the five sealed local fixtures.')
    args=ap.parse_args()
    with offline():
        if args.check_screens:
            if args.device!='cpu':ap.error('Cross-check requires CPU')
            from sg31_stack import read,digest,LOCAL
            cases=read(PRIOR/'screens.json')
            if len(cases)!=5 or sha(PRIOR/'screens.json')!=read(PRIOR/'strict/probe-veto.json')['screens']:
                raise ValueError('Changed fixture set')
            results=list(analyze([r['text'] for r in cases],'cpu'))
            for result,row in zip(results,cases,strict=True):
                result['text_sha256']=digest(row['text'])
            runner.write(LOCAL/'cpu-check.json',results)
            print('Checked',len(results),'fixtures offline')
            raise SystemExit(0)
        text=sys.stdin.buffer.read(1000001)
        if not text.strip() or len(text)>1000000:ap.error('Provide 1–1,000,000 UTF-8 bytes on stdin')
        if args.device=='cuda':
            from contextlib import redirect_stdout
            with redirect_stdout(sys.stderr):runner.gpu()
        print(json.dumps(next(analyze([text.decode('utf-8-sig')],args.device)),indent=2,allow_nan=False))
