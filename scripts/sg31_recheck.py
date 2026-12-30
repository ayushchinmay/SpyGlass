"""Repeat the historic twelve-document comparison entirely on CPU. No remote calls."""
from sg31_local import analyze,offline,runner
from sg31_stack import read,write,sha,digest,PRIOR,REPORT,LOCAL
from backend.detection.teacher31 import BANDS


def run():
    path=PRIOR/'blind.json'
    if sha(path)!=read(PRIOR/'strict/probe-veto.json')['blind']:raise ValueError('Changed comparison cases')
    cases=read(path)
    old=read(REPORT/'v3-comparison.json')['results']
    if len(cases)!=12:raise ValueError('Incomplete comparison')
    for case,ref in zip(cases,old,strict=True):
        if (case['id'],digest(case['text']),case['label'])!=(ref['id'],ref['sha256'],ref['truth']):
            raise ValueError('Unverified comparison input')
    metrics={'human':0,'generated':0,'exact_generated':0,'review':0,'abstain':0}
    results=[]
    signal=analyze([case['text'] for case in cases],'cpu')
    for case,p in zip(cases,signal,strict=True):
        label=p['bands']['strict']
        metrics[case['label']]+=int(label in BANDS[1:4])
        metrics['exact_generated']+=int(label==BANDS[3] and case['label']=='generated')
        metrics['review']+=int(label==BANDS[5])
        metrics['abstain']+=int(label==BANDS[4])
        if not p['eligible']:raise ValueError('Eligibility changed')
        results.append(dict(id=case['id'],reference=case['label'],raw=p['raw'],score=p['score'],strict=label))
    output=dict(model_sha256=sha(LOCAL/'model.json'),inputs_sha256=sha(path),runtime='CPU FP32',
                human_false_alerts=metrics['human'],generated_hits=metrics['generated'],
                exact_generated=metrics['exact_generated'],reviews=metrics['review'],
                abstentions=metrics['abstain'],results=results)
    write(REPORT/'v31-recheck.json',output)
    print(metrics)


if __name__=='__main__':
    with offline():run()
