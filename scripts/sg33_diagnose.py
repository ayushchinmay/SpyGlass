"""Replay the exact 3.2 tail misses. No text, prompts or author IDs in the report."""
from collections import Counter
import numpy as np
from scipy.special import expit,logit,logsumexp
from sg32_fit import ROOT,WORK,REPORT,sha,read,digest,lines,REGISTERS,OLD
from sg32_split import BASE


def diagnose():
    baseline=read(REPORT/'v32-audit.json')
    pin=baseline['inputs']['test']
    rows=BASE/'test.jsonl'
    preds=WORK/'test.predictions.jsonl'
    model=read(WORK/'model.json')
    for path,h in [(rows,pin['source_sha256']),(preds,pin['output_sha256']),
                   (WORK/'test.npz',pin['features_sha256']),(WORK/'model.json',baseline['model_sha256'])]:
        if sha(path)!=h:raise ValueError(path)
    assert model['boost']==0
    cut=np.array(model['cutoffs']['strict'])
    with np.load(WORK/'test.npz') as x:
        s=x['small']
        raw=expit(np.column_stack([x['adapt'],x['base'],x['fake'],logsumexp(s[:,2:5],axis=1)-s[:,1]]))
        order=x['order']
    cases=[]
    counts=Counter()
    for i,(r,p,h) in enumerate(zip(lines(rows),lines(preds),order,strict=True)):
        assert h==p['text_sha256']==digest(r['text'])
        t=p['tracks']
        u=t['union']
        if not (r['source']=='GRADTEX' and r['scenario'] in OLD and p['eligible']
                and u['raw']>.9 and u['bands'][0]==0):continue
        j=REGISTERS.index(p['register'])
        assert j==np.argmax(s[i,5:8])
        a,b=[t[k]['raw'] for k in ('generation','editing')]
        adjusted=expit(logit([a,b])-cut[j]+logit(.55))
        assert abs(max(adjusted)-u['score'])<1e-8 and u['score']<.30 and max(a,b)==u['raw']
        counts[p['register']]+=1
        cases.append('| '+str(i+1)+' | '+p['register']+' | '+' | '.join(
            f'{v:.7f}' for v in (*raw[i],a,b,*adjusted))+' |')
    assert len(cases)==398
    parts=['# SpyGlass 3.3 diagnosis of the 3.2 Strict misses','',
        'All 398 eligible older GPT rows below had raw union above 0.90 and received Human Written. '
        'I verified the original benchmark, feature, policy and prediction hashes and replayed the scores '
        'to within 1e-8 before any refit. This is a retrospective diagnostic. No row below enters calibration.','',
        '| Predicted register | Misses | A shift | B shift | A raw needed for positive | B raw needed for positive |',
        '|---|---:|---:|---:|---:|---:|']
    for name,(a,b) in zip(REGISTERS,cut):
        parts.append(f'| {name} | {counts[name]} | {a:.2f} | {b:.2f} | {expit(a):.6f} | {expit(b):.6f} |')
    parts+=['','## How evidence became a human verdict','',
        'The highest SG-3C register logit selected the route. The frozen 3.2 track fits and temperatures '
        'yielded A and B. The loss occurred in the operating shifts in '
        '[teacher32.decide](../backend/detection/teacher32.py). Each track used '
        '`strict = sigmoid(logit(raw) − shift + logit(0.55))`. The union took the larger shifted '
        'score. The disagreement coefficient was zero. On the prompt route, even a raw A of 0.99 '
        f'became {expit(logit(.99)-cut[2,0]+logit(.55)):.4f}. '
        'Both scores fell below the 0.30 review boundary on every listed row. A positive required 0.55.','',
        'The two Desklib versions share ancestry. Their joint agreement alone cannot justify a two-family floor. '
        'The [3.2 audit](V3_2_AUDIT.md) also found 123 human controls in this high-raw, human-verdict region.','',
        '## Row replay','',
        f'One-based row in the sealed test file with SHA-256 `{pin["source_sha256"]}`. '
        'Values are on a 0–1 scale. The first three are sigmoid outputs of the individual teacher logits. '
        'SG-3C is one minus its human softmax. A and B are raw track scores. The final two columns show '
        'each track after its operating shift. No source prose is reproduced.','',
        '| Row | Register | Desklib-SG31 | Desklib | Fakespot | SG-3C | A | B | Strict A | Strict B |',
        '|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|',*cases]
    (ROOT/'docs/V3_3_DIAGNOSIS.md').write_text('\n'.join(parts)+'\n',encoding='utf8',newline='\n')
    print(counts)


if __name__=='__main__':diagnose()
