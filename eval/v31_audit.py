"""Sealed, offline SG-3.1 audit. No fitting or model selection.

Run python -m eval.v31_audit --local after the teacher is frozen, or
python -m eval.v31_audit --local --browser when real browser scores exist.
Read only frozen inputs and exports. Write aggregate JSON and Markdown.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
import math
import re
import zipfile

from eval.score import ROOT, CACHE, offline, checksum
from eval.v3_benchmark import (DATA, RESULTS, OLD, REGISTERS, check, legacy_cache, predict_revisions,
                               probe_key, read, stream)
from eval.v3_modes import classify
from eval.v31_re3_dates import DOI, ARTICLE
import numpy as np
from sklearn.metrics import roc_auc_score

WORK = ROOT/'data/sg31'
SOURCES = {'test':DATA/'test.jsonl', 'style':DATA/'strict/style.jsonl', 'screens':DATA/'screens.json'}
MODES = ('strict','balanced','conservative')
LABELS = ('Human Written','Lightly AI-Assisted','Moderately AI-Assisted','AI-Generated',
          'Inconclusive','Possible AI / Review')
SCREEN_IDS = ('S01','S02','S03','S04')
SCREEN_NAMES = ('Casual','Style imitation','Technical','Definition')
REVIEW,ABSTAIN = 5,4
TITLES = {'2.3':'SG-2.3','3C':'SG-3C','local':'3.1 Local','browser':'3.1 Browser'}
# Book numbers identify works whose authors all died before 1950. Never use
# digitization dates as composition dates, particularly for post-2020 scans.
BOOKS = {'Gutenberg':{11,84,1342,1661,2701},'Books-2':{64317,23,215,45}}


def digest(text):
    return sha256(text.encode('utf8')).hexdigest()


def label(value):
    if type(value) is int and 0<=value<len(LABELS):
        return value
    if isinstance(value,str):
        normalized = value.strip().casefold()
        for i,name in enumerate(LABELS):
            if name.casefold()==normalized:
                return i
        if normalized in {'review','possible ai / review'}:
            return REVIEW
    raise ValueError('Unrecognized SpyGlass verdict')


def probability(x):
    return type(x) in (int,float) and math.isfinite(x) and 0<=x<=1


def pos(band):
    return 1<=band<=3


@dataclass(frozen=True,slots=True)
class Prediction:
    raw:float
    score:float
    eligible:bool
    bands:tuple[int,...]


def predicted(p,row):
    check(p.get('text_sha256')==digest(row['text']), 'prediction and source order')
    check(probability(p.get('score')) and probability(p.get('raw')), 'probabilities')
    check(type(p.get('eligible')) is bool and p['eligible']==row['eligible'], 'eligibility mismatch')
    check(isinstance(p.get('bands'),dict) and set(p['bands'])==set(MODES),'mode coverage')
    return Prediction(p['raw'],p['score'],p['eligible'],tuple(label(p['bands'][k]) for k in MODES))


def strict_violation(p,short):
    """Return counts for actual policy failures, never rewrite supplied bands."""
    band = p.bands[0]
    expected = (REVIEW if p.score<.55 and (short or p.score>=.30) else
                0 if p.score<.30 else None)
    if not (p.eligible or short):
        return band!=ABSTAIN
    return not pos(band) if expected is None else band!=expected


def load_manifest(folder,backend,sources):
    """Validate lineage before taking any prediction into the comparison."""
    m = read(folder/'manifest.json')
    check(m.get('version')=='SG-3.1' and m.get('backend')==backend,'backend manifest')
    for key in ('model_sha256','calibration_sha256'):
        check(bool(re.fullmatch('[0-9a-f]{64}',m.get(key,''))),key)
    if backend=='browser':
        check(m.get('runtime')=='onnxruntime-web' and m.get('provider') in ('wasm','webgpu'),
              'browser evidence unavailable')
    for key,src in sources.items():
        f=m['splits'][key]
        check(f['source_sha256']==checksum(src),f'{key} source hash')
        check(f['predictions_sha256']==checksum(folder/f'{key}.predictions.jsonl'),f'{key} prediction hash')
    # Explicit allowlist. Do not publish paths, local fields, tokens or strings
    # from an arbitrary score exporter.
    return {**{k:m[k] for k in ('version','backend','model_sha256','calibration_sha256')},
            **({k:m[k] for k in ('runtime','provider')} if backend=='browser' else {}),
            'manifest_sha256':checksum(folder/'manifest.json'),
            'splits':{k:{name:m['splits'][k][name] for name in ('rows','source_sha256','predictions_sha256')}
                      for k in sources}}


def parse_date(value):
    """Exact ISO calendar dates only. Ignore year-like strings in text/IDs."""
    if isinstance(value,str):
        try:
            return date.fromisoformat(value.split('T')[0].split(' ')[0])
        except ValueError:
            pass
    return None


def piece_date(meta):
    """Only publication fields attached to the matched article version count."""
    dates=set()
    for name in ('pub-date','publication_date','publication-date','published','published_at'):
        raw = meta.get(name)
        if isinstance(raw,dict) and all(k in raw for k in ('year','month','day')):
            try:
                dates.add(date(*(int(raw[k]) for k in ('year','month','day'))))
            except (TypeError,ValueError):
                pass
        elif d:=parse_date(raw):
            dates.add(d)
    return next(iter(dates)) if len(dates)==1 else None


def period(d):
    if d is None:
        return 'Unknown'
    return 'Before 2020' if d.year<2020 else '2020–2022' if d.year<=2022 else 'After 2022'


def source_verified(path,hashes):
    check(checksum(path)==hashes[path.relative_to(ROOT).as_posix()],'provenance source')


def date_books(rows,hashes):
    used = {}
    for r in rows:
        if r['source'] not in BOOKS or r['level']!=0:
            continue
        kind = r['source']
        no = int(str(r['domain']).removeprefix('classic-'))
        if no not in BOOKS[kind]:
            continue
        stem = ('classic-' if kind=='Gutenberg' else 'book-')+str(no)
        if no not in used:
            src = ROOT/'data/corpora'/f'{stem}.txt'
            source_verified(src,hashes)
            body = re.split(r'\*\*\* (?:START|END) OF [^\n]*',src.read_text(encoding='utf-8-sig'),flags=re.I)
            check(len(body)>=3,'book delimiters')
            used[no]=' '.join(body[1].split())
        check(r['group']==digest(stem) and r['text'] in used[no],'book fragment provenance')
        r.update(era='Before 2020',dating='Gutenberg work')
    return sorted(used)


def version_date(doi,article,records):
    """Validate both archive coordinates against the public date index."""
    if not doi:
        return None
    key=doi.strip().lower()
    if key not in records:
        return None
    check(bool(DOI.fullmatch(key) and ARTICLE.fullmatch(article)) and
          records[key]['article']==article,'DOI or version path mismatch')
    return date.fromisoformat(records[key]['published_online'])


def date_revisions(rows,hashes,index=None):
    papers=defaultdict(list)
    for r in rows:
        if r['source']=='Re3' and not r['level']:
            papers[r['group']].append(r)
    if not papers:
        return
    archive=DATA/'re3.zip'
    source_verified(archive,hashes)
    records={}
    if index is not None:
        check(index['archive_sha256']==checksum(archive),'date index archive hash')
        records=index['records']
    with zipfile.ZipFile(archive) as z:
        for path in z.namelist():
            found=re.fullmatch(r'Re3-Sci_v1/docs/([^/]+)/v2\.json',path)
            if not found or not (targets:=papers.get(digest('re3-'+found[1]))):
                continue
            paper=json.loads(z.read(path))
            meta=paper['meta']
            stamp=piece_date(meta)
            deposited=version_date(meta['doi'],found[1],records)
            check(not (stamp and deposited and stamp!=deposited),'conflicting article dates')
            date_v2=deposited or stamp
            nodes={n['ix']:n['content'] for n in paper['nodes']}
            for r in targets:
                check(r['doi']==meta['doi'] and nodes[r['paragraph']]==r['text'],'revision version')
                if date_v2:
                    r.update(era=period(date_v2),dating='F1000 version 2' if deposited else 'Re3 version 2')


def date_responses(rows,hashes):
    """Resolve exact OASST messages by author, conversation and text."""
    import pyarrow.parquet as pq
    def identity(text,group,tree):
        return digest(text),group,tree
    subset={identity(r['text'],r['group'],r['tree']):r for r in rows
            if r['source']=='OASST' and not r['level']}
    dates=defaultdict(set)
    if not subset:
        return
    fields=['text','user_id','message_tree_id','created_date','role','lang','synthetic','deleted']
    for part in ('train','validation'):
        path=ROOT/'data/corpora'/f'assistant-{part}.parquet'
        source_verified(path,hashes)
        source=pq.ParquetFile(path)
        if 'created_date' not in source.schema.names:
            continue
        for chunk in source.iter_batches(512,columns=fields):
            for item in chunk.to_pylist():
                if item['role']!='assistant' or item['lang']!='en' or item['synthetic'] or item['deleted']:
                    continue
                key=identity(item['text'],digest('author-'+item['user_id']),digest(item['message_tree_id']))
                if key in subset:
                    dates[key].add(parse_date(str(item['created_date'])))
    for key,ds in dates.items():
        if len(ds)==1 and None not in ds:
            subset[key].update(era=period(next(iter(ds))),dating='OpenAssistant message')


def dates(rows):
    hashes=read(RESULTS/'v3-splits.json')['inputs']
    for r in rows:
        if not r['level']:
            r.update(era='Unknown',dating='No verified date')
    books=date_books(rows,hashes)
    index_path=RESULTS/'v31-re3-dates.json'
    date_revisions(rows,hashes,read(index_path))
    date_responses(rows,hashes)
    humans=[r for r in rows if r['level']==0]
    return dict(books=books, rows=len(humans), dates=Counter(r['era'] for r in humans),
                re3_date_index_sha256=checksum(index_path),evidence=Counter(r['dating'] for r in humans),
                by_source={name:Counter(r['era'] for r in humans if r['source']==name)
                           for name in sorted({r['source'] for r in humans})})


def attach_baseline(rows,split):
    """Reproduce SG-2.3 at its actual operating point. It had no mode switch."""
    run=read(RESULTS/'benchmark-v2.3.json')['run']
    old=legacy_cache(run,'2.3') if split=='test' else {}
    uncached=[r for r in rows if split!='test' or r['source']=='Re3']
    fresh=predict_revisions(uncached,run,'2.3')
    for row in rows:
        if split!='test' or row['source']=='Re3':
            b,p,ok,_=next(fresh)
        else:
            key,b,p,ok,_=old.pop((row['origin'],row['index']))
            check(key==probe_key(row['text']),'SG-2.3 content order')
        row['2.3']=Prediction(p,p,ok,(b,))
    check(not old and next(fresh,None) is None,'SG-2.3 coverage')


def attach_paired(rows,split):
    """Replay SG-3C policies from the frozen logits. No threshold estimation."""
    folder=DATA/'strict'
    report=read(RESULTS/'v3-modes-3c.json')['provenance']
    policy=RESULTS/'v3-policy-3c.json'
    check(checksum(policy)==report['policy'],'SG-3C policy')
    policy=read(policy)
    calibration=folder/'export/calibration.json'
    check(checksum(calibration)==policy['calibrationSha256'],'SG-3C calibration')
    curves=read(calibration)['registers']
    path=folder/('predictions.jsonl' if split=='test' else f'{split}.predictions.jsonl')
    if split!='screens':
        check(checksum(path)==report[split]['predictions'],'SG-3C frozen predictions')
    pred=list(stream(path))
    check(len(rows)==len(pred),'SG-3C predictions')
    logits=np.asarray([p['logits'] for p in pred])
    auto=np.asarray(REGISTERS)[logits[:,5:].argmax(1)]
    z=logits[:,1:5]/np.array([curves[k]['temperature'] for k in auto])[:,None]
    ok=np.asarray([p['clean_eligible'] for p in pred],dtype=bool)
    short=np.asarray([p['clean_english'] and 60<=p['clean_words']<80 for p in pred])
    signals,bands=[],[]
    for mode in MODES:
        shift=np.asarray([policy['modes'][mode][k] for k in auto])
        b,s,_=classify(z,logits[:,0],shift,ok,short,mode=='strict')
        bands.append(b)
        signals.append(s)
    for i,(r,p) in enumerate(zip(rows,pred,strict=True)):
        if split=='screens':
            check(r['id']==p['id'],'screen order')
        r.update(eligible=bool(ok[i]),short=bool(short[i]),words=p['clean_words'])
        r['3C']=Prediction(p['score'],float(signals[0][i]),r['eligible'],tuple(int(b[i]) for b in bands))


def frozen(split):
    filename=SOURCES[split]
    if split=='screens':
        screen_source=read(DATA/'strict/probe-veto.json')
        check(checksum(filename)==screen_source['screens'],'screen integrity')
        examples=read(filename)
        check(len(examples)==5 and tuple(e['id'] for e in examples[:4])==SCREEN_IDS,'screen identities')
        return [dict(id=e['id'],text=e['text'],source='Screens',level=3) for e in examples]
    meta=read(RESULTS/'v3-modes-3c.json')['provenance'][split]
    check(checksum(filename)==meta['data'],'frozen source')
    rows=list(stream(filename))
    check(len(rows)==meta['rows'],'frozen count')
    return rows


def load(backends):
    audit={'inputs':{},'date_coverage':{},'backends':{},'policy_failures':{}}
    for name in backends:
        audit['backends'][name]=load_manifest(WORK/name,name,SOURCES)
        audit['policy_failures'][name]=0
    sources={}
    matched={r['key'] for r in stream(CACHE/'desklib-512-fp32-v1.jsonl') if r['group']=='response_test'}
    for split,file in SOURCES.items():
        rows=frozen(split)
        if split=='test':
            audit['date_coverage']=dates(rows)
            for r in rows:
                r['matched']=probe_key(r['text']) in matched
            check(sum(r['matched'] for r in rows)==120,'matched responses')
        attach_baseline(rows,split)
        attach_paired(rows,split)
        for name in backends:
            info=audit['backends'][name]['splits'][split]
            check(info['rows']==len(rows),'exporter row count')
            pred=stream(WORK/name/f'{split}.predictions.jsonl')
            for row,p in zip(rows,pred,strict=True):
                row[name]=predicted(p,row)
                audit['policy_failures'][name]+=int(strict_violation(row[name],row['short']))
        audit['inputs'][split]=dict(rows=len(rows),sha256=checksum(file))
        for row in rows:
            del row['text']
        sources[split]=rows
    return sources,audit


def cohorts(sources):
    rows,style=sources['test'],sources['style']
    grad=[r for r in rows if r['source']=='GRADTEX']
    human=[r for r in rows if r['level']==0]
    groups={
        'All documents':rows,'All human':human,'GRADTEX':grad,
        'GRADTEX human':[r for r in grad if not r['level']],
        'BEEMO human':[r for r in human if r['source']=='BEEMO'],
        'Prompt responses':[r for r in human if r['register']=='prompt_response'],
        'Matched responses':[r for r in human if r['matched']],
        'Human revisions':[r for r in human if r['source']=='Re3'],
        'Generated':[r for r in grad if r['level']==3],
        'Older GPT':[r for r in grad if r['scenario'] in OLD],
        **{k:[r for r in grad if r['scenario']==k] for k in (*sorted(OLD),'generate_topic','polish_token')},
        'Assisted':[r for r in grad if r['level'] in (1,2)],
        'Light':[r for r in grad if r['level']==1],
        'Moderate':[r for r in grad if r['level']==2],
        'Style':[r for r in style if r['level']>0],
        'Style generated':[r for r in style if r['level']==3],
        'Style assisted':[r for r in style if r['level']==2],
        'Style human':[r for r in style if not r['level']],
        'Reported AI examples':sources['screens'][:4],
        'ESL/L2 essays':[r for r in human if r.get('esl') is True],
        'ELLIPSE':[r for r in human if r['source']=='ELLIPSE'],
        'TOEFL':[r for r in human if r['source']=='Liang' and r['esl'] is True],
        'US grade 8':[r for r in human if r['source']=='Liang' and r['esl'] is False],
        'Under 60':[r for r in rows if r['words']<60],
        '60–79 supported':[r for r in rows if r['short']],
        'Gutenberg':[r for r in human if r['source']=='Gutenberg'],
        'OpenAssistant':[r for r in human if r['source']=='OASST'],
    }
    for k in ('Before 2020','2020–2022','After 2022','Unknown'):
        groups['Human date · '+k]=[r for r in human if r['era']==k]
        if k in ('Before 2020','2020–2022'):
            groups['Re3 date · '+k]=[r for r in human if r['era']==k and r['source']=='Re3']
    for k in REGISTERS:
        groups['Register · '+k]=[r for r in rows if r['register']==k]
    for author in sorted({r['author_name'] for r in groups['Gutenberg']}):
        groups['Author · '+author]=[r for r in groups['Gutenberg'] if r['author_name']==author]
    return groups


def ratio(success,support):
    k,n=int((success&support).sum()),int(support.sum())
    return dict(k=k,n=n,rate=k/n if n else None)


def summary(rows,backend,mode):
    """Review is its own decision. It is neither a positive nor an abstention."""
    index=MODES.index(mode)
    gold=np.array([r['level'] for r in rows],dtype=int)
    predictions=[r[backend] for r in rows]
    raw=np.asarray([p.raw for p in predictions],dtype=float)
    calibrated=np.asarray([p.score for p in predictions],dtype=float)
    bands=np.array([p.bands[index] for p in predictions],dtype=int)
    eligible=np.array([p.eligible for p in predictions],dtype=bool)
    flag=(bands>=1)&(bands<=3)
    machine=gold>0
    def calculate(mask):
        human=mask & ~machine
        ai=mask & machine
        def auc(scores):
            if not (human.any() and ai.any()):
                return None
            return float(roc_auc_score(machine[mask],scores[mask]))
        table=np.zeros((4,6),dtype=int)
        np.add.at(table,(gold[mask],bands[mask]),1)
        return dict(n=int(mask.sum()),fpr=ratio(flag,human),abstention=ratio(bands==ABSTAIN,mask),
                    review=ratio(bands==REVIEW,mask),any_ai=ratio(flag,ai),exact=ratio(bands==gold,mask),
                    raw_fpr_05=ratio(raw>=.5,human),raw_recall_05=ratio(raw>=.5,ai),
                    raw_auc=auc(raw),score_auc=auc(calibrated) if index==0 else None,
                    confusion=table.tolist())
    return dict(eligible=calculate(eligible),all=calculate(np.ones(len(rows),dtype=bool)))


def metric(table,cohort,key):
    value=table[cohort]['eligible'][key]
    return value['rate'] if isinstance(value,dict) else value


def result(measured,op,target):
    check(op in ('<=','>=','=='),'operator')
    check(measured is None or (type(measured) in (float,int) and math.isfinite(measured) and measured>=0),
          'invalid gate value')
    passed=measured is not None and {'<=':measured<=target,'>=':measured>=target,'==':measured==target}[op]
    return dict(measured=measured,operator=op,target=target,
                status='missing' if measured is None else ('pass' if passed else 'fail'))


def gates(matrix,backend,screens,violations):
    strict=matrix['strict']
    values=[
        ('GRADTEX','raw_auc','>=',.94 if backend=='local' else .92),
        ('All human','raw_fpr_05','<=',.15),
        ('Generated','any_ai','>=',.90),('Older GPT','any_ai','>=',.75),
        *((k,'any_ai','>=',.75) for k in sorted(OLD)),
        ('Assisted','any_ai','>=',.78),('Light','any_ai','>=',.45),('Style','any_ai','>=',.80),
        ('GRADTEX human','fpr','<=',.035),('BEEMO human','fpr','<=',.05),
        ('Prompt responses','fpr','<=',.05),
    ]
    tests={f'Strict {k} {what}':result(metric(strict,k,what),op,target) for k,what,op,target in values}
    for k,limit in [('GRADTEX human',.01),('BEEMO human',.025)]:
        tests[f'Conservative {k} fpr']=result(metric(matrix['conservative'],k,'fpr'),'<=',limit)
    check(len(screens)==4,'screen gate count')
    tests['Human verdicts on four AI examples']=result(screens.count(0),'==',0)
    tests['Moderate or generated on four AI examples']=result(sum(b in (2,3) for b in screens),'>=',3)
    tests['Casual example at least Review']=result(int(screens[0] in (1,2,3,REVIEW)),'==',1)
    tests['Strict decision rule violations']=result(violations,'==',0)
    return tests


def verification(record):
    """A missing measurement blocks readiness. Never assume a browser result."""
    py,pw,parity,licenses=(record.get(k,{}) for k in ('python','playwright','parity','licenses'))
    complete=py.get('total')
    if type(complete) is not int or complete<=0:
        complete=None
    return {
        'All Python tests pass':result(py.get('passed') if complete else None,'==',complete or 0),
        'Playwright total':result(pw.get('total'),'==',28),
        'Playwright passed':result(pw.get('passed'),'==',28),
        'Stratified parity documents':result(parity.get('n'),'>=',500),
        'Mean ONNX difference in percentage points':result(parity.get('mean_pp'),'<=',.50),
        'Maximum ONNX difference in percentage points':result(parity.get('max_pp'),'<=',2.50),
        'Licenses checked':result(licenses.get('checked'),'>=',1),
        'Undeclared licenses':result(licenses.get('undeclared'),'==',0),
    }


def fmt(rate):
    return f"{100*rate['rate']:.2f}% ({rate['k']}/{rate['n']})" if rate['n'] else '—'


def pair(m,key):
    return ' / '.join(fmt(m[field][key]) for field in ('eligible','all'))


def auc(m,key):
    return ' / '.join(f"{m[field][key]:.5f}" if m[field][key] is not None else '—'
                      for field in ('eligible','all'))


def state(status):
    x=status['measured']
    if x is None:
        return 'unverified'
    return f"{status['status']} ({x:.6g} {status['operator']} {status['target']:g})"


def markdown(report):
    lines=['# SpyGlass 3.1 held-out comparison','',
           '**Release blocked.**' if not report['passed'] else '**Measured gates passed. Publication still requires approval.**','',
           'The paired columns show **eligible / all**, in that order. Each rate includes its count and denominator. '
           'Eligible means supported English with at least 80 assessed words. Strict can give provisional decisions at 60–79 words. '
           'Those decisions appear in the all-document rates. Missing denominators are marked with a dash.','',
           'Review, abstention and a human verdict are separate outcomes. Only light, moderate and generated count as AI alerts. '
           'Both Review and abstention count as misses for AI recall and exact accuracy. Exact accuracy uses the four reference levels. '
           'AUC and the inclusive 0.50 test use the unadjusted score for each new model. For SG-2.3 they use its statistical signal. '
           'For SG-3C they use the temperature-scaled signal before the decision shifts. The earlier 47.04% figure used a different rule, with a 35% signal threshold and a second test on extent.','']
    coverage=report['provenance']['date_coverage']
    lines+=['## Date and language coverage','',
            f"Of {coverage['rows']:,} human references, {coverage['dates'].get('Unknown',0):,} lack a verified date. "
            'Unresolved references remain in the main benchmark. The 2020–2022 band includes 2022. A date alone cannot establish whether a pretraining corpus contained a passage.','',
            'Classic passages are matched to the text of the identified work. Author dates in the Project Gutenberg catalog place the original works before 2020. '
            'Web release dates are ignored. '+', '.join(f'[Book {i}](https://www.gutenberg.org/ebooks/{i})' for i in coverage['books'])+'.','',
            'For Re3, [F1000Research](https://f1000research.com/glossary) assigns a separate DOI to each version. '
            'The [public DOI index](../eval/results/v31-re3-dates.json) matches 162 version-two DOIs, publisher URLs and '
            'online publication dates in [Crossref metadata](https://www.crossref.org/documentation/retrieve-metadata/rest-api/). '
            'For two DOIs Crossref returned version one, so the index uses the version-two dates in the publisher’s '
            '[3-67](https://f1000research.com/articles/3-67) and [3-126](https://f1000research.com/articles/3-126) histories. '
            'We also require an exact match to the paragraph and its identifier in the source archive. '
            'OpenAssistant dates require matching message text, author and conversation. '
            'Dataset publication years and year-like identifiers do not supply missing dates. Topic, register, publisher and writer can all differ between cohorts. '
            'ESL/L2 combines the ELLIPSE and TOEFL reference groups. Differences from US grade-eight essays cannot isolate the effect of language background.','']
    for name,dates_by_period in coverage['by_source'].items():
        lines.append(f"- {name} — "+', '.join(f'{key} {n:,}' for key,n in sorted(dates_by_period.items())))
    lines+=['','## Detection decisions','']
    for name in ('local','browser'):
        lines+=['### '+TITLES[name],'']
        if name not in report['models']:
            lines+=['Unverified. No measurements for this backend were substituted.','']
            continue
        lines.extend(f'- {key} — {state(status)}' for key,status in report['models'][name]['checks'].items())
        lines.append('')
    lines+=['## Other release checks','']
    lines.extend(f'- {key} — {state(v)}' for key,v in report['verification'].items())
    lines+=['','## Four reported examples','',
            'The URL control is scored separately and excluded from the four-example gate. The gate inspects actual verdicts, including provisional labels.','']
    for name,model in report['models'].items():
        lines.append(f"- {TITLES[name]} — "+', '.join(f"{row['name']} {row['label']} ({100*row['score']:.2f}%)"
                                                        for row in model['screens']))
    lines+=['','## Reading the cohorts','',
            'Generated, assisted and older GPT recall refer to GRADTEX. Style combines local generated drafts and informal machine edits. Their paired human controls are reported separately. '
            'These challenge sets and the four examples are separate from the main combined benchmark. The legacy detector has one operating point. '
            'The same passages recur in multiple comparisons, including prior development audits. Prior results are regression checks and do not establish performance on unseen writers.','']
    for i,mode in enumerate(MODES):
        lines += ['## '+mode.capitalize(),'',
                  '| Cohort | Detector | Human FPR | Review | Abstention | Any-AI recall | Exact | Raw FPR at 0.50 | Raw recall at 0.50 | Raw AUC |',
                  '|---|---|---|---|---|---|---|---|---|---|']
        for key in report['models']['3C']['matrix'][mode]:
            for name,model in report['models'].items():
                if i and name=='2.3':
                    continue
                m=model['matrix'][mode][key]
                cells=[pair(m,field) for field in ('fpr','review','abstention','any_ai','exact','raw_fpr_05','raw_recall_05')]
                lines.append('| '+' | '.join([key,TITLES[name],*cells,auc(m,'raw_auc')])+' |')
        lines.append('')
    lines += ['[Machine-readable counts, confusion matrices and input checksums](../eval/results/v31-audit.json)','']
    return '\n'.join(lines)


def seal():
    """Recheck frozen family and source identifiers independently after unsealing."""
    from scripts.prepare_rows import canonical
    from scripts.sg3_clean import clean
    def keys(row):
        yield 'identity',digest(canonical(row['text']))
        normalized=canonical(clean(row['text']))
        if normalized:
            yield 'identity',digest(normalized)
        for name in ('group','cluster','tree','original','prompt'):
            if row.get(name):
                yield 'identity',row[name]
        for author in row.get('authors',[]):
            yield 'author',author
    # Existing semantic/quotation vetoes are documented separately and inherited
    # through the frozen input hashes. No universal claim about absent author IDs.
    manifest=read(RESULTS/'v31-splits.json')
    check(manifest['sealed_test_sha256']==checksum(SOURCES['test']) and
          manifest['sealed_style_sha256']==checksum(SOURCES['style']),'training/test manifest')
    check(not any(manifest['family_intersections'].values()),'training family overlap')
    hold=set()
    for part,path in SOURCES.items():
        if part=='screens':
            for r in read(path):
                hold.update(keys(r))
        else:
            for r in stream(path):
                hold.update(keys(r))
    mirror_manifest=read(RESULTS/'v31-mirrors.json')
    check(mirror_manifest['leakage']['threshold']<=.85,'mirror similarity veto')
    overlaps={}
    for part,desc in {**manifest['parts'],'train':mirror_manifest['training']}.items():
        src=WORK/(part+'.jsonl')
        check(checksum(src)==desc['sha256'],'SG31 '+part)
        overlaps[part]=sum(any(k in hold for k in keys(r)) for r in stream(src))
    check(checksum(DATA/'cal.jsonl')==manifest['calibration_source'],'calibration hash')
    overlaps['cal']=sum(any(k in hold for k in keys(r)) for r in stream(DATA/'cal.jsonl'))
    check(not any(overlaps.values()),'held-out source or identity overlap')
    return dict(manifest_sha256=checksum(RESULTS/'v31-splits.json'),
                mirror_manifest_sha256=checksum(RESULTS/'v31-mirrors.json'),held_out_intersections=overlaps)


def audit(backends):
    isolation=seal()
    sources,provenance=load(backends)
    if 'local' in backends:
        fit=read(RESULTS/'v31-fit.json')
        for field in ('model','calibration'):
            check(checksum(WORK/'local'/(field+'.json'))==fit[field+'_sha256']==
                  provenance['backends']['local'][field+'_sha256'],'frozen '+field)
        check(all(checksum(ROOT/k)==v for k,v in fit['lineage'].items()),'teacher lineage')
        check(bool(fit.get('joint_cut')),'development fit is not final')
        provenance['fit_sha256']=checksum(RESULTS/'v31-fit.json')
    provenance['isolation']=isolation
    groups=cohorts(sources)
    models={}
    for backend in ('2.3','3C',*backends):
        modes=MODES if backend!='2.3' else ('strict',)
        matrix={mode:{k:summary(rows,backend,mode) for k,rows in groups.items()} for mode in modes}
        screens=[]
        for example,r in zip((*SCREEN_NAMES,'URL control'),sources['screens'],strict=True):
            p=r[backend]
            screens.append(dict(name=example,score=p.score,label=LABELS[p.bands[0]],eligible=p.eligible))
        checks={}
        if backend in backends:
            labels=[r[backend].bands[0] for r in sources['screens'][:4]]
            checks=gates(matrix,backend,labels,provenance['policy_failures'][backend])
        models[backend]=dict(matrix=matrix,screens=screens,checks=checks)
    evidence=WORK/'verification.json'
    verify=verification(read(evidence) if evidence.exists() else {})
    if evidence.exists():
        provenance['verification_sha256']=checksum(evidence)
    passed=all(name in models and all(t['status']=='pass' for t in models[name]['checks'].values())
               for name in ('local','browser')) and all(v['status']=='pass' for v in verify.values())
    return dict(passed=passed,provenance=provenance,models=models,verification=verify,
                confusion_labels=dict(rows=LABELS[:4],columns=LABELS))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local',required=True,action='store_true')
    parser.add_argument('--browser',action='store_true')
    args=parser.parse_args()
    backends=('local','browser') if args.browser else ('local',)
    with offline():
        report=audit(backends)
    out=RESULTS/'v31-audit.json'
    md=ROOT/'docs/V3_1_MATRIX.md'
    out.write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    md.write_text(markdown(report),encoding='utf8',newline='\n')
    for name in backends:
        outcomes=Counter(v['status'] for v in report['models'][name]['checks'].values())
        print(name,dict(outcomes))
    if not report['passed']:
        raise SystemExit(1)


if __name__=='__main__':
    main()
