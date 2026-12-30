"""Replay 3.3b consensus and screen the two independent pairs using human controls only."""
import numpy as np
from scipy.stats import beta
from sg33_fit import PRE,WORK as LAST,REPORT,ROOT,read,sha,lines,write,BASE
from sg32_split import digest
WORK=ROOT/'data/sg34'


def upper(k,n):
    if not 0<=k<=n or not n:raise ValueError('Missing or invalid control count')
    return 1. if k==n else float(beta.ppf(.95,k+1,n-k))


def evidence(name,rows):
    path=PRE/(name+'.npz')
    meta=read(PRE/(name+'.meta.json'))
    if sha(path)!=meta['sha256']:raise ValueError('Evidence changed')
    with np.load(path,allow_pickle=False) as data:
        if not np.array_equal(data['order'],[digest(q['text']) for q in rows]):raise ValueError('Order changed')
        return np.column_stack([data[k] for k in ('adapt','base','fake')])


def screen():
    rows=list(lines(PRE/'development.jsonl'))
    raw=evidence('cal',rows)
    prompt=np.array([r['register']=='prompt_response' and r['level']==0 for r in rows])
    held=np.array([r['fold']==0 for r in rows])
    result={}
    for j,k in enumerate(['adapted','base']):
        # Rectangular conjunction using only human control logits. Neither family can substitute for the other.
        pair=raw[:,[j,2]]
        fit=pair[prompt&~held]
        cut=np.maximum(4.6,np.nextafter(fit.max(0),np.inf))
        fires=(pair>=cut).all(1)
        measures=[]
        for m in (~held,held):
            x=int((fires&prompt&m).sum())
            n=int((prompt&m).sum())
            measures.append(dict(k=x,n=n,upper=upper(x,n)))
        result[k]=dict(cut=cut.tolist(),counts=measures,certified=all(
            t['k']/t['n']<=.004 and t['upper']<=.005 for t in measures))
    return result


def run():
    WORK.mkdir(exist_ok=True,parents=True)
    source=BASE/'test.jsonl'
    pred=LAST/'b/test.predictions.jsonl'
    refs=read(REPORT/'v33b-audit.json')
    pin=refs['inputs']['test']
    assert sha(source)==pin['source'] and sha(pred)==pin['output']
    assert sha(LAST/'b/model.json')==refs['model_sha256']
    policy=read(LAST/'b/model.json')['tail']
    rows=list(lines(source))
    raw=evidence('test',rows)
    details=[]
    for i,(q,p,(d,b,f)) in enumerate(zip(rows,lines(pred),raw,strict=True)):
        assert digest(q['text'])==p['text_sha256']
        base=b>=policy['desklib'] and f>=policy['fake']
        adapted=d>=policy['desklib'] and f>=policy['fake']
        assert (base or adapted)==p['consensus']
        if q['level'] or not p['consensus'] or p['tracks']['union'][2][0]==4:continue
        assert q['source']=='OASST' and q['register']=='prompt_response' and base and not adapted
        details.append(f"| {i+1} | {d:.6f} | {b:.6f} | {f:.6f} |")
    assert len(details)==46
    screening=screen()
    if any(s['certified'] for s in screening.values()):raise RuntimeError('Reassess floor')
    write(REPORT/'v34-floor.json',dict(active=False,pairs=screening,reason='Independent upper bound exceeds 0.50%'))
    intro=['# SpyGlass 3.4 consensus diagnosis','',
        'All 46 of the 2,236 eligible human prompt responses that triggered the 3.3b floor came from '
        'OpenAssistant. All 46 met the **base Desklib and Fakespot** conjunction. None met the '
        'Desklib-SG31 and Fakespot conjunction. The two Desklib variants were never counted as separate families. '
        'The issue was the base model branch of the OR. In the final 3.3b union these were agreement events, '
        'not necessarily new false alerts. The floor could elevate a case to Review.','',
        f"The 3.3b logit cutoffs were {policy['desklib']:.6f} for either Desklib variant and {policy['fake']:.6f} for Fakespot. "
        'The observed firing rate was 2.057%. This replay used the original ordered logits. No test value '
        'entered the 3.4 cutoff fit.','',
        '## Decision for 3.4','',
        'The independent floor is **disabled**. For each cross-family combination, thresholds were set just '
        'above each marginal maximum on human prompt responses in development folds 1–4. Fold 0 was excluded '
        'from that fit. These families were held out of backbone training, but the development pool had '
        'previously been examined in 3.3. No new blind sample is implied. The upper bounds below use '
        'the one-sided 95% exact binomial interval assuming independent rows. Shared families reduce '
        'the effective sample size.','',
        '| Fakespot partner | Partner cut | Fakespot cut | Fit fires | Upper 95% | Check fires | Upper 95% |',
        '|---|---:|---:|---:|---:|---:|---:|']
    for k,v in screening.items():
        x,y=v['counts']
        intro.append(f"| {k} | {v['cut'][0]:.6f} | {v['cut'][1]:.6f} | {x['k']}/{x['n']} | {x['upper']:.2%} | "
                     f"{y['k']}/{y['n']} | {y['upper']:.2%} |")
    intro+=['','Even zero fires on 126 check rows cannot certify 0.50%. A minimum of 598 independent '
            'zero-fire checks would be needed for that bound. Combining the fitting and check sets would '
            'invalidate the independent check. Smooth calibration remains active without either floor.','',
            '## Replay of all 46 human triggers','',
            'One-based positions in the sealed benchmark. Columns are logits. No text or author IDs are included.','',
            '| Row | Desklib-SG31 | Base Desklib | Fakespot |','|---:|---:|---:|---:|',*details]
    (ROOT/'docs/V3_4_DIAGNOSIS.md').write_text('\n'.join(intro)+'\n',encoding='utf8',newline='\n')
    print(len(details),screening)


if __name__=='__main__':run()
