"""Sensitivity analysis only. Fit stricter source safeguards on calibration humans.

Observe the same aggregate metrics on the unchanged benchmark. Never mutate
the primary model, export, predictions, release gates, scores or eligibility.
"""
import argparse
from collections import defaultdict
import json
from math import ceil

from eval.v3_benchmark import DATA, RESULTS, read, stream, check, inputs, benchmark, checksum


def fit(run):
    path=DATA/'cal.jsonl'
    declared=read(RESULTS/'v3-splits.json')['parts']['cal']
    check(checksum(path)==declared['sha256'],'Calibration split changed')
    by_source=defaultdict(list)
    curves=read(run/'export/calibration.json')['registers']
    predictions=run/'cal.predictions.jsonl'
    for r,p in zip(stream(path),stream(predictions),strict=True):
        if r['level']==0 and p['eligible']:
            by_source[p['register'],r['source']].append(p['score'])
    out={}
    for reg,curve in curves.items():
        limits={}
        for corpus, alpha in [('GRADTEX',.01),('BEEMO',.025),('OASST',.025)]:
            x=sorted(by_source[reg,corpus])
            k=ceil((len(x)+1)*(1-alpha))
            limits[corpus]=dict(n=len(x),target=alpha,limit=x[k-1] if k<=len(x) else None)
        cut=max([curve['alert']]+[m['limit'] for m in limits.values() if m['limit'] is not None])
        out[reg]=dict(base=curve['alert'],alert=cut,reference=limits)
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir',type=type(DATA),default=DATA)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    cfg=fit(args.run_dir)
    rows,hashes=inputs(args.run_dir/'predictions.jsonl',args.run_dir/'export/calibration.json')
    for row in rows:
        b,s=row['3.0']
        # The original positive test enforces conformal membership of
        # the highest-scoring AI class. A stricter cutoff can only abstain
        # on additional positives (all thresholds here are above 0.75).
        check(cfg[row['auto']]['base']>.75,'Cannot assume non-human argmax')
        if b in (1,2,3) and s<=cfg[row['auto']]['alert']:
            row['3.0']=(4,s)
    result=benchmark(rows)
    name=RESULTS/args.output
    doc=dict(alternative='Calibration-only source safeguards, never used by the interface',
             thresholds=cfg,sha256=hashes,summary={s:d['3.0'] for s,d in result['summary'].items()},
             gates=result['detection_gates'])
    name.write_text(json.dumps(doc,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    for k,row in doc['gates'].items():
        print(k,round(row['measured'],4),row['passed'])


if __name__=='__main__':
    main()
