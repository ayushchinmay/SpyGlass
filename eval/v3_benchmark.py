"""Offline, document-aligned audit for SG-2.2, SG-2.3 and the SG-3.0 FP32 candidate.

Run python -m eval.v3_benchmark from a checkout containing the frozen caches,
595f9cd and local model predictions. Only aggregate results leave data/sg30.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from unittest.mock import patch

from eval.score import CACHE, HERE, ROOT, ROWS, checksum, offline, stats
from eval.metrics import rate
import numpy as np
from sklearn.metrics import roc_auc_score

DATA = ROOT / 'data/sg30'
RESULTS = HERE / 'results'
VERSIONS = ('2.2', '2.3', '3.0')
REGISTERS = ('narrative_prose', 'professional_writing', 'prompt_response')
OLD = ('specified_prompt', 'topical_prompt')


def read(file):
    return json.loads(file.read_text(encoding='utf8'))


def stream(file):
    with file.open(encoding='utf8') as f:
        yield from map(json.loads, f)


def check(ok, name):
    if not ok:
        raise ValueError('Unverified benchmark input: ' + name)


def probe_key(text):
    return sha256(('spyglass-fp32-v1'+text).encode()).hexdigest()


def legacy_cache(run, version):
    """Source indices are zero-based before the fixed BEEMO fold filter."""
    scores = CACHE / f'scores-v{version}.jsonl'
    check(checksum(scores) == run['scores_sha256'], version+' score cache')
    frozen = stream(scores)
    lookup = {}
    for phase in ('test', 'audit'):
        path = ROWS / (phase+'.jsonl')
        check(checksum(path) == run['splits'][phase]['sha256'], phase)
        for i, row in enumerate(stream(path)):
            if row['source']=='BEEMO' and int(row['group'][:8],16)%5!=4:
                continue
            p = next(frozen)
            check(p['stage']==phase and all(p[k]==row.get(k) for k in
                  ('source','label','level','scenario','generator','domain','esl')), version+' alignment')
            lookup[phase,i] = (probe_key(row['text']), p['predicted'], p['score'], p['eligible'], p['words'])
    check(next(frozen, None) is None, 'extra scores')
    return lookup


def predict_revisions(rows, run, version):
    """Re3 was absent from v2. Shared heads and router, version-specific calibration."""
    config = (subprocess.check_output(['git','show','595f9cd:backend/detection/artifacts/calibration.json'],
                                      cwd=ROOT) if version=='2.2' else (stats.ART/'calibration.json').read_bytes())
    check(sha256(config).hexdigest()==run['environment']['calibration_sha256'], 'calibration '+version)
    cfg = json.loads(config)
    for key, value in cfg['sha256'].items():
        check(checksum(stats.ART/key)==value, key)
    # v2.3 added only an optional edit_contrast branch, inactive with v2.2 calibration.
    with patch.object(stats, 'config', return_value=cfg):
        probs = stats.batch_predict([r['text'] for r in rows])[0]
        for row, p in zip(rows, probs, strict=True):
            ok = stats.english_supported(row['text'])
            n = len(stats.WORD.findall(row['text']))
            score, intensity = (float(p[0]), float(p.mean())) if ok and n else (.5,.5)
            band = stats.band(score, intensity, n, unsupported=not ok)
            yield stats.BANDS.index(band), score, n>=80 and ok, n


def inputs(predictions, curves):
    test = DATA/'test.jsonl'
    frozen = read(RESULTS/'v3-splits.json')['parts']['test']
    check(checksum(test)==frozen['sha256'], 'test digest')
    rows = list(stream(test))
    check(len(rows)==frozen['rows'], 'test row count')
    hashes = {'test':checksum(test), 'fp32':checksum(predictions), 'calibration':checksum(curves)}
    for r in rows:
        r['key'] = probe_key(r['text'])
    for version in VERSIONS[:2]:
        run = read(RESULTS/f'benchmark-v{version}.json')['run']
        hashes[version] = run['scores_sha256']
        cache = legacy_cache(run,version)
        revisions = predict_revisions([r for r in rows if r['source']=='Re3'],run,version)
        for r in rows:
            if r['source']=='Re3':
                b,s,ok,n = next(revisions)
            else:
                key,b,s,ok,n = cache.pop((r['origin'],r['index']))
                check(key==r['key'], 'test content mismatch')
            check(r.get('eligible',ok)==ok and r.get('words',n)==n, 'v2 eligibility mismatch')
            r.update(eligible=ok, words=n)
            r[version] = (b,s)
        check(not cache and next(revisions,None) is None, 'unmatched observations')
    del cache
    calibration = read(curves)['registers']
    raw = predictions.with_name('test.logits.npy')
    if raw.is_file():
        hashes['test_logits'] = checksum(raw)
        reference = np.load(raw, allow_pickle=False, mmap_mode='r')
        check(reference.shape==(len(rows),8), 'ordered test logits')
    else:
        reference = None
    for i,(r,p) in enumerate(zip(rows,stream(predictions),strict=True)):
        del r['text']
        logits = np.asarray(p['logits'])
        check(logits.shape==(8,) and np.isfinite(logits).all() and p['eligible']==r['eligible'], 'FP32 row')
        if reference is not None:
            check(np.array_equal(logits,reference[i]), 'prediction order')
        reg = REGISTERS[logits[5:].argmax()]
        c = calibration[reg]
        labels = logits[1:5]/c['temperature']
        probs = np.exp(labels-labels.max())
        probs /= probs.sum()
        check(reg==p['register'] and abs(p['score']-(1-probs[0]))<1e-7 and
              abs(p['intensity']-1/(1+np.exp(-logits[0])))<1e-7, 'wrong scores or calibration')
        b = -1
        if p['eligible'] and c['nHuman']>=39:
            ai = int(probs[1:].argmax()+1)
            if p['score']>c['alert'] and 1-probs[ai]<=c['quantile']:
                b = ai
            elif probs.argmax()==0 and 1-probs[0]<=c['quantile']:
                b = 0
        check(b==p['band'], 'classification contract')
        r['3.0'] = (4 if b==-1 else b,p['score'])
        r['auto'] = reg
    probe = CACHE/'desklib-512-fp32-v1.jsonl'
    probes = {r['key']:r for r in stream(probe) if not r['group'].endswith('cal')}
    hashes['desklib'] = checksum(probe)
    for r in rows:
        if p := probes.pop(r['key'],None):
            check(r['eligible'], 'ineligible probe')
            r['probe'] = p['group']
            r['Desklib'] = (int(p['value']>.5),p['value'])
    check(not probes, 'unmatched probes')
    return rows, hashes


def metrics(rows, version):
    """Keep abstentions in every applicable denominator, including on eligible inputs."""
    y = np.fromiter((r['level'] for r in rows), dtype=int)
    ok = np.fromiter((r['eligible'] for r in rows), dtype=bool)
    b,s = np.asarray([r[version] for r in rows]).T
    ai,h = y>0,y==0
    flag = (b>0)&(b<4)
    def proportion(success, cohort):
        k,n = int((success&cohort).sum()),int(cohort.sum())
        return dict(k=k,n=n,rate=k/n if n else None)
    exact = proportion(y==b, y>=0) if version!='Desklib' or not ai.any() else None
    check((b[~ok]==4).all(), 'ineligible decision')
    ceiling = dict(any_ai_recall=proportion(ok,ai),
                   exact_class_recall=proportion(ok,y>=0) if exact else None)
    coarse = (b==y) | ((b>=1)&(b<=2)&(y>=1)&(y<=2))
    confusion = np.zeros((4,5),dtype=int)
    np.add.at(confusion,(y,b.astype(int)),1)
    return dict(eligible_fpr=proportion(flag,h&ok), overall_fpr=proportion(flag,h),
                abstention=proportion(b==4,y>=0), any_ai_recall=proportion(flag,ai),
                exact_class_recall=exact, n=len(y), eligible=int(ok.sum()),
                eligible_any_ai_recall=proportion(flag,ai&ok),
                eligible_exact_class_recall=proportion(y==b,ok) if exact else None,
                three_class_recall=proportion(coarse,y>=0) if exact else None,
                eligible_abstention=proportion(b==4,ok), eligibility_ceiling=ceiling,
                auc=float(roc_auc_score(ai,s)) if h.any() and ai.any() else None,
                confusion=confusion.tolist() if version!='Desklib' else None)


def matrix(rows, probes=False):
    return {v:metrics(rows,v) for v in (*VERSIONS,'Desklib') if probes or v!='Desklib'}


def group(rows, field):
    groups = defaultdict(list)
    for r in rows:
        groups[str(r[field])].append(r)
    return {k:matrix(g) for k,g in sorted(groups.items())}


def benchmark(rows):
    def source(name):
        return [r for r in rows if r['source']==name]
    grad, revision, book, contributors = map(source, ('GRADTEX','Re3','Gutenberg','OASST'))
    older = [r for r in grad if r['scenario'] in OLD]
    generated = [r for r in grad if r['level']==3]
    eligible_old = [r for r in older if r['eligible']]
    controls = [r for r in rows if r['level']==0]
    check(len(eligible_old)==2484 and len({r['author_name'] for r in book})==5, 'required controls')
    probes = defaultdict(list)
    for r in rows:
        if 'probe' in r:
            probes[r['probe']].append(r)
        r['length'] = ('<40' if r['words']<40 else '40-79' if r['words']<80 else
                       '80-149' if r['words']<150 else '150-299' if r['words']<300 else '300+')
        r['depth'] = ('human_revision' if r['source']=='Re3' else
                      ('human_reference','light','moderate','generated')[r['level']])
    check(len(probes['response_test'])==120 and len(probes['human'])==120, 'matched Desklib sample')
    probes['generated'] = [r for r in rows if 'probe' in r and r['level']==3]
    probes['assisted'] = probes['light']+probes['substantial']
    check(len(probes['generated'])==120, 'matched generated probe')
    cohorts = {
        'combined': rows, 'GRADTEX': grad, 'GRADTEX_human': [r for r in grad if not r['level']],
        'BEEMO_human': [r for r in source('BEEMO') if not r['level']],
        'response_human': [r for r in controls if r['register']=='prompt_response'],
        'response_120': probes['response_test'], 'human_revisions':revision,
        'GRADTEX_assisted': [r for r in grad if r['level'] in (1,2)],
        'GRADTEX_light': [r for r in grad if r['level']==1],
        'GRADTEX_polish_token': [r for r in grad if r['scenario']=='polish_token'],
        'GRADTEX_generated':generated, 'older_GPT':older, 'older_GPT_eligible':eligible_old,
        **{name:[r for r in eligible_old if r['scenario']==name] for name in OLD},
        'Gutenberg':book, 'OASST':contributors,
        'ELLIPSE':source('ELLIPSE'),
        'TOEFL': [r for r in source('Liang') if not r['level'] and r['esl'] is True],
        'US_grade8': [r for r in source('Liang') if not r['level'] and r['esl'] is False],
    }
    summary = {k:matrix(g) for k,g in cohorts.items()}
    for matched in summary.values():
        for measures in matched.values():
            for value in measures.values():
                if isinstance(value, dict) and value.keys() == {'k','n','rate'}:
                    value['ci95'] = rate(value['k'],value['n'])['ci95']
    # Thresholds and denominators follow the original brief. Both light definitions
    # are reported because the 9.41% baseline describes polish_token alone.
    specs = [
        ('GRADTEX_human','eligible_fpr',.01), ('BEEMO_human','eligible_fpr',.025),
        ('response_human','eligible_fpr',.05), ('response_120','eligible_fpr',.05),
        ('human_revisions','eligible_fpr',.03), ('GRADTEX','auc',.93),
        ('GRADTEX_assisted','any_ai_recall',.65), ('GRADTEX_light','any_ai_recall',.35),
        ('GRADTEX_polish_token','any_ai_recall',.35), ('GRADTEX_generated','any_ai_recall',.85),
        ('older_GPT_eligible','any_ai_recall',.70),
        *((name,'any_ai_recall',.70) for name in OLD),
    ]
    gates = {}
    for name,metric,target in specs:
        value = summary[name]['3.0'][metric]
        measured = value if metric=='auc' else value['rate']
        ceiling = metric=='eligible_fpr'
        gates[name] = dict(metric=metric, measured=measured, operator='<=' if ceiling else '>=',
                           target=target, passed=measured<=target if ceiling else measured>=target)
    check(summary['GRADTEX']['2.3']['any_ai_recall']['k']==6471 and
          summary['older_GPT_eligible']['2.3']['any_ai_recall']['k']==53, 'v2.3 replication')
    authors = {}
    for family in (book,revision,contributors):
        authors[family[0]['source']] = dict(rows=len(family), groups=len({r['group'] for r in family}),
                                        author_keys=len({a for r in family for a in r['authors']}))
    registers, auto = (group(rows,k) for k in ('register','auto'))
    targets = {key:{name:by_version['3.0']['eligible_fpr']['rate']<=.025
                    for name,by_version in groups.items()}
               for key,groups in [('by_register',registers),('by_auto_register',auto)]}
    return dict(
        summary=summary, detection_gates=gates,
        by_source=group(rows,'source'), by_register=registers,
        by_auto_register=auto, register_eligible_fpr_at_most_025=targets,
        register_routing={g:Counter(r['auto'] for r in rows if r['register']==g) for g in REGISTERS},
        by_length=group(rows,'length'), by_depth=group(rows,'depth'),
        by_depth_gradtex=group(grad,'depth'),
        by_prompt_gradtex=group(grad,'scenario'), by_generator_gradtex_generated=group(generated,'generator'),
        by_generator_older_eligible=group(eligible_old,'generator'),
        by_domain_older_eligible=group(eligible_old,'domain'),
        by_prompt_beemo_human=group(cohorts['BEEMO_human'],'domain'),
        by_author_gutenberg=group(book,'author_name'), authors=authors,
        desklib_matched={name:matrix(g,True) for name,g in sorted(probes.items())},
    )


NOTES = [
    'FP32 model predictions on held-out documents. Browser parity, license and UI gates are separate.',
    'Eligible means supported English and at least 80 words. Eligible abstentions remain in the eligible FPR denominator.',
    'Overall FPR and any-AI recall use all relevant references within the named slice, including ineligible documents.',
    'Eligibility ceilings are the maximum possible unconditional recall if all eligible rows were correct. Conditional any-AI and exact recall have a ceiling of 1 whenever their eligible denominator is positive.',
    'Exact-class recall is micro recall on the four edit-depth labels. Confusion rows and columns follow human, light, moderate, generated. The final column is abstention.',
    'Three-class recall additionally considers light and moderate to be the same AI-assisted class, matching the v2 coarse benchmark.',
    'Null rates have zero denominator. Desklib has no four-way predictions. Its exact recall is only defined here on human references.',
    'AUC uses unthresholded scores including ineligible rows. Register is corpus-derived. Auto register is the candidate routing decision applied to all models for matched comparisons.',
    'The two older prompts are also tested separately at 70%. The 9.41% light baseline is token polishing. The full light cohort also includes sentence polish.',
    'Human revisions are Re3 scientific second drafts. BEEMO human_edits starts from generated text. The remaining human references have varying editorial history.',
    'Gutenberg author names are from headers. Re3 contributor keys include coauthors. OpenAssistant users are pseudonymous. Other sources lack complete reliable writer identities.',
    'Documents and variants are correlated. Author, generator, domain and time effects can be confounded.',
    'Summary intervals use descriptive 95% Wilson limits at document level and ignore within-author and within-source correlation.',
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir',type=Path,default=DATA,help='Folder with predictions and export, e.g. data/sg30/refined')
    parser.add_argument('--predictions',default='predictions.jsonl')
    parser.add_argument('--calibration',default='export/calibration.json')
    parser.add_argument('--output',type=Path,default=RESULTS/'v3-benchmark.json')
    args = parser.parse_args()
    if args.run_dir.resolve()!=DATA and args.output.resolve()==RESULTS/'v3-benchmark.json':
        parser.error('Use a distinct --output for additional candidates to preserve the original report')
    with offline():
        rows,hashes = inputs(args.run_dir/args.predictions,args.run_dir/args.calibration)
        result = dict(notes=NOTES, sha256=hashes, **benchmark(rows))
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    for name,g in result['detection_gates'].items():
        print(name,g['metric'],round(g['measured'],6),'pass' if g['passed'] else 'FAIL')
    if not all(g['passed'] for g in result['detection_gates'].values()):
        raise SystemExit(1)


if __name__=='__main__':
    main()
