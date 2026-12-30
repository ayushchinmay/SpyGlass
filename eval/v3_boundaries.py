"""Check sensitivity of the intensity head to cross-paragraph windows.

Exploratory only. Use frozen synthetic same-domain splices, in both orders.
This does not alter the classifier, calibration, user-facing results or parity suite.
"""
from pathlib import Path
import hashlib
import json
import numpy as np
import onnxruntime as ort
from scipy.special import expit
from tokenizers import Tokenizer

from scripts.calibrate_lines import pairs
from backend.detection.stats import WORD

ROOT = Path(__file__).resolve().parents[1]


def run():
    export = ROOT/'data/sg30/export'
    cfg=ort.SessionOptions()
    cfg.intra_op_num_threads=2
    classifier=ort.InferenceSession(str(export/'model.onnx'),sess_options=cfg,providers=['CPUExecutionProvider'])
    tokenizer=Tokenizer.from_file(str(export/'tokenizer.json'))
    def estimate(text):
        ids=tokenizer.encode(text,add_special_tokens=False).ids
        n=len(ids)
        starts=[*range(0,n-190,128),max(0,n-190)]
        inputs=np.zeros((len(starts),192),dtype=np.int64)
        count=np.zeros(n)
        for i,start in enumerate(starts):
            tokens=[1,*ids[start:start+190],2]
            inputs[i,:len(tokens)]=tokens
            count[start:start+190]+=1
        mass=[np.sum(1/count[start:start+190])/n for start in starts]
        logits,=classifier.run(['logits'],dict(input_ids=inputs,attention_mask=(inputs!=0).astype(np.int64)))
        return float(expit(mass@logits[:,0]))
    sample=sorted(pairs('test'),key=lambda r:hashlib.sha256(r[0].encode()).hexdigest())[:96]
    runs=[]
    for _,text,cut,human_first in sample:
        left,right=text[:cut].strip(),text[cut:].strip()
        h,a=(left,right) if human_first else (right,left)
        nh,na=len(WORD.findall(h)),len(WORD.findall(a))
        gold=na/(nh+na)
        ph,pa=estimate(h),estimate(a)
        first,second=estimate(h+'\n\n'+a),estimate(a+'\n\n'+h)
        separate=(nh*ph+na*pa)/(nh+na)
        runs.append([abs(first-gold),abs(second-gold),abs(separate-gold),abs(first-second),pa>ph])
        if len(runs)%24==0:
            print(len(runs),'pairs',flush=True)
    x=np.mean(runs,axis=0)
    result=dict(protocol='96 same-domain synthetic GRADTEX test pairs in both orders, with known word fractions',
                source='Original SG3 ONNX on CPU, no fitted correction', pairs=len(runs),
                human_first_mae_pp=x[0]*100,ai_first_mae_pp=x[1]*100,paragraph_mae_pp=x[2]*100,
                order_sensitivity_pp=x[3]*100,generated_side_higher=x[4])
    print(result)
    (ROOT/'eval/results/v3-boundaries.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')


if __name__=='__main__':
    run()
