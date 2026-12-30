"""Descriptive statistics for a completed frozen 3.2 run. No model selection or refitting."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
import numpy as np

from eval.v31_audit import SOURCES,check,pos
from eval.v31_diagnostics import difference,calibration
from eval.score import ROOT,offline
sys.path.insert(0,str(ROOT/'scripts'))
from sg32_split import WORK,BASE,OLD,REPORT,read,sha,lines,digest
from sg32_fit import write,OLD as OLDER
from backend.detection.teacher32 import BANDS,TRACKS


def screens():
    rows=list(lines(WORK/'screens.predictions.jsonl'))
    cpu=read(WORK/'cpu-screens.json')
    changes=0
    deltas=[]
    for ref,current in zip(cpu,rows,strict=True):
        check(ref['text_sha256']==current['text_sha256'],'CPU source alignment')
        for track in TRACKS:
            a,b=ref['tracks'][track],current['tracks'][track]
            deltas.append(abs(a['strict_score']-b['score'])*100)
            changes+=int(a['decisions']['strict']!=BANDS[b['bands'][0]])
    return dict(cases=len(cpu),comparisons=len(deltas),changes=changes,
                mean_pp=float(np.mean(deltas)),max_pp=float(np.max(deltas)))


def verify():
    suites=list(ET.parse(WORK/'pytest.xml').getroot().iter('testsuite'))
    tests={k:sum(int(s.get(k,'0')) for s in suites) for k in ['tests','skipped','failures','errors']}
    check(tests['tests'] and not any(tests[k] for k in ('skipped','failures','errors')),'tests')
    source=read(WORK/'mage-meta.json')
    check(source['sha']=='342663f0a2b775455c023f5d36a1341ff0ec5402' and
          source['cardData']['license']=='apache-2.0','MAGE source declaration')
    check(sha(WORK/'mage-train.csv')==read(REPORT/'v32-development.json')['mage_sha256'],'MAGE SHA')
    tests.update(xml_sha256=sha(WORK/'pytest.xml'))
    return dict(python=tests,prior_declarations=sha(REPORT/'v31-inventory.json'),
                mage_revision=source['sha'],mage_declaration=source['cardData']['license'],
                python_packages_added=0,publication_authorized=False)


def analyze():
    report=read(REPORT/'v32-audit.json')
    count=defaultdict(Counter)
    paired=defaultdict(list)
    calibration_rows=[]
    routes=defaultdict(Counter)
    for name in ('test','style'):
        path=WORK/(name+'.predictions.jsonl')
        check(sha(path)==report['inputs'][name]['output_sha256'],'3.2 outputs')
        old=OLD/'local'/(name+'.predictions.jsonl')
        check(sha(old)==read(OLD/'local/manifest.json')['splits'][name]['predictions_sha256'],'3.1 outputs')
        for r,b,p in zip(lines(SOURCES[name]),lines(old),lines(path),strict=True):
            check(p['text_sha256']==b['text_sha256']==digest(r['text']),'document order')
            check(p['eligible']==b['eligible'],'eligibility')
            if not p['eligible']:continue
            level=r['level']
            g=name=='test' and r['source']=='GRADTEX'
            groups=[]
            if g:
                groups.append(('GRADTEX human','Light','Moderate','Generated')[level])
                if level in [1,2]:groups.append('Assisted')
                if r['scenario'] in OLDER:groups.append('Older GPT')
            if name=='style' and level:groups.append('Style')
            if name=='test' and not level:
                groups.append('All human')
                if r['register']=='prompt_response':groups.append('Human responses')
                if r['source']=='BEEMO':groups.append('BEEMO')
            a,e,u=(p['tracks'][key] for key in TRACKS)
            label=u['bands'][0]
            fire=pos(label)
            orig=pos(b['bands']['strict'])
            high_a=a['raw']>=.5
            high_e=e['raw']>=.5
            if g:calibration_rows.append((level>0,u['raw'],u['score']))
            for k in groups:
                changes=dict(n=1,previous=int(orig),current=int(fire),new_hits=int(fire and not orig),
                             lost=int(orig and not fire),raw=int(u['raw']>=.5),
                             at_half_to_human=int(u['raw']>=.5 and label==0),
                             high_to_human=int(u['raw']>=.90 and label==0),
                             at_half_to_review=int(u['raw']>=.5 and label==5),
                             both_at_half=int(high_a and high_e),only_a_at_half=int(high_a and not high_e),
                             only_b_at_half=int(high_e and not high_a),review=int(label==5),human=int(label==0))
                count[k].update(changes)
                routes[k+' / '+p['register']].update(changes)
                paired[k].append((r.get('cluster') or r['group'],orig,fire))
    y,raw,shifted=np.transpose(calibration_rows)
    doc=read(REPORT/'v32-development.json')
    for name,totals in count.items():
        cohort={'BEEMO':'BEEMO human','Human responses':'Prompt responses'}.get(name,name)
        for key,column in [('local','previous'),('union','current')]:
            ref=report['models'][key]['matrix']['strict'][cohort]['eligible']
            check(totals['n']==ref['n'] and totals[column]==ref['fpr']['k']+ref['any_ai']['k'],
                  'alert and denominator mismatch for '+name)
    record=dict(audit_sha256=sha(REPORT/'v32-audit.json'),cohorts=count,by_predicted_register=routes,
                delta={k:difference(v) for k,v in paired.items()},screens_cpu_gpu=screens(),
                raw_reliability=calibration(y,raw),strict_reliability=calibration(y,shifted),verification=verify(),
                source_count=len(doc['source']),new_local_bytes=sum(p.stat().st_size for p in WORK.rglob('*') if p.is_file()))
    write(REPORT/'v32-diagnostics.json',record)
    print('Verified',record['screens_cpu_gpu'],record['verification']['python'])


if __name__=='__main__':
    with offline():analyze()
