"""Offline SG-3 mode audit. Fit on calibration only, then evaluate locked shifts.

python -m eval.v3_modes --candidate 3a
python -m eval.v3_modes --candidate 3b
python -m eval.v3_modes --candidate 3c
No model, raw text, input row ID or per-document prediction is exported.
"""
import argparse
from collections import Counter, defaultdict
import json
from math import floor, log
from pathlib import Path

from eval.v3_benchmark import (DATA, OLD, REGISTERS, RESULTS, check, checksum, metrics, offline,
                               probe_key, read, stats, stream)
import numpy as np
from scipy.special import expit, logsumexp, softmax
from sklearn.metrics import roc_auc_score
from eval.score import CACHE

CANDIDATES = {'3a':DATA, '3b':DATA/'refined', '3c':DATA/'strict'}
# Training targets, distinct from the locked evaluation gates.
LIMITS = {
    'strict': (.038,.070,.070,.070,.030,.060),
    'balanced': (.025,.035,.035,.035,.025,.035),
    'conservative': (.009,.020,.020,.020,.020,.020),
}
CONTROL_NAMES = ('GRADTEX','BEEMO','OASST','prompt_response','Re3','all')
LOGIT_LIGHT = log(.35/.65)
EPS = 1e-9


def write(path, obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+'\n',
                    encoding='utf8',newline='\n')


def inputs(run, split, path):
    """Read the output logits and verify their order independently of mode."""
    tag = next(k for k,v in CANDIDATES.items() if v==run)
    pred_path = run/('predictions.jsonl' if split=='test' else f'{split}.predictions.jsonl')
    if split in ('style','shortcal') and tag!='3c':
        pred_path = path.with_name(f'{split}.{tag.upper()}.predictions.jsonl')
    if split in ('cal','test'):
        check(checksum(path)==read(RESULTS/'v3-splits.json')['parts'][split]['sha256'],split)
    else:
        check(checksum(path)==read(path.with_name('strict-splits.json'))['parts'][split]['sha256'],split)
    rows = list(stream(path))
    pred = list(stream(pred_path))
    check(len(rows)==len(pred)>0, f'row count for {split}')
    logits = np.asarray([p['logits'] for p in pred], dtype=float)
    check(logits.shape==(len(rows),8) and np.isfinite(logits).all(), 'FP32 logits')
    logits_path = (pred_path.with_name(pred_path.name.replace('.predictions.jsonl','.logits.npy'))
                   if split!='test' else run/'test.logits.npy')
    check(np.array_equal(logits,np.load(logits_path,allow_pickle=False)), 'FP32 ordering')
    for r,p in zip(rows,pred,strict=True):
        r['original_ok'] = p['eligible']
        r['raw_signal'] = p['score']
        if tag=='3c':
            r['clean_words'] = p['clean_words']
            r['clean_english'] = p['clean_english']
            check(p['clean_eligible']==(p['clean_words']>=80 and p['clean_english']), 'clean eligibility')
    ok = np.asarray([p['clean_eligible'] if tag=='3c' else p['eligible'] for p in pred], dtype=bool)
    auto = np.asarray(REGISTERS)[logits[:,5:].argmax(1)]
    check(all(r==p['register'] for r,p in zip(auto,pred,strict=True)), 'register')
    curves = read(run/'export/calibration.json')['registers']
    temp = np.asarray([curves[r]['temperature'] for r in auto])
    z = logits[:,1:5]/temp[:,None]
    check(np.allclose(1-softmax(z,axis=1)[:,0],[p['score'] for p in pred],rtol=0,atol=1e-8),
          'original score')
    check(np.allclose(expit(logits[:,0]),[p['intensity'] for p in pred],rtol=0,atol=1e-8),
          'original intensity')
    return rows, ok, auto, z, logits[:,0], pred_path


def joint_margin(z, extent):
    """An alert is equivalent to joint_margin >= shift, for both heads together."""
    return np.maximum(logsumexp(z[:,1:],axis=1)-z[:,0]-LOGIT_LIGHT, extent)


def choose_shifts(margin, auto, controls, positive, limits, previous):
    """Exact finite search across three register cutoffs.

    Sources constrain calibration false positives in aggregate, without fitting
    tiny source × register cells. Pick only from human order statistics plus
    the previous mode shift. Prefer calibration sensitivity with equal weight
    for each edit depth. Break ties toward smaller overall shifts.
    """
    budget = np.array([max(0,floor(alpha*(int(mask.sum())+1))-1)
                       for alpha,mask in zip(limits,controls,strict=True)])
    options = []
    for reg in REGISTERS:
        here = auto==reg
        humans = margin[here & controls[-1]]
        check(len(humans)>=39, f'calibration humans for {reg}')
        cuts = np.unique(np.maximum(np.r_[0.,humans+EPS],previous.get(reg,0.)))[::-1]
        def hits(mask):
            x = np.sort(margin[here & mask])
            return len(x)-np.searchsorted(x,cuts,side='left')
        cost = np.stack([hits(mask) for mask in controls],axis=1)
        gain = sum(hits(mask)/mask.sum() for mask in positive)/len(positive)
        keep = (cost<=budget).all(1)
        options.append((cuts[keep],cost[keep],gain[keep]))
    # Costs and gains increase monotonically down each list of cutoffs. For
    # each pair of cutoffs, the last feasible third cutoff weakly dominates.
    (ca,ha,ga),(cb,hb,gb),(cc,hc,gc) = options
    optimum = None
    for a in range(len(ca)):
        remaining = budget-ha[a]-hb
        last = np.min([np.searchsorted(hc[:,j],remaining[:,j],side='right')-1
                       for j in range(len(budget))],axis=0)
        b = np.flatnonzero(last>=0)
        if not b.size:
            continue
        c = last[b]
        gains = ga[a]+gb[b]+gc[c]
        squares = ca[a]**2 + cb[b]**2 + cc[c]**2
        j = np.lexsort((squares,-gains))[0]
        candidate = (float(gains[j]),-float(squares[j]),
                     (float(ca[a]),float(cb[b[j]]),float(cc[c[j]])))
        if optimum is None or candidate>optimum:
            optimum = candidate
    check(optimum is not None, 'infeasible calibration')
    shifts = dict(zip(REGISTERS,optimum[2],strict=True))
    alert = margin>=np.array([shifts[v] for v in auto])
    details = {}
    for name,mask,limit,cap in zip(CONTROL_NAMES,controls,limits,budget,strict=True):
        k,n = int((alert&mask).sum()),int(mask.sum())
        check(k<=cap,f'calibration budget {name}')
        details[name] = dict(target=limit,maxAlerts=int(cap),alerts=k,n=n)
    return shifts, dict(controls=details,balancedCalibrationRecall=optimum[0])


def fit(run, cal_path):
    rows,ok,auto,z,extent,pred_path = inputs(run,'cal',cal_path)
    margin = joint_margin(z,extent)
    level = np.array([r['level'] for r in rows])
    src = np.array([r['source'] for r in rows])
    reg = np.array([r['register'] for r in rows])
    human = ok & (level==0)
    controls = [human & mask for mask in (src=='GRADTEX',src=='BEEMO',src=='OASST',
                                          reg=='prompt_response',src=='Re3',human)]
    positive = [ok & (level==n) for n in (1,2,3)]
    check(all(mask.any() for mask in controls+positive), 'missing calibration stratum')
    modes,diagnostics,previous = {},{},{}
    for key,limits in LIMITS.items():
        previous,diagnostics[key] = choose_shifts(margin,auto,controls,positive,limits,previous)
        modes[key] = previous
    folder = run/'export'
    manifest = folder/'manifest.json'
    files = read(manifest)['files']
    for file,spec in files.items():
        check(Path(file).name==file and checksum(folder/file)==spec['sha256']
              and (folder/file).stat().st_size==spec['size'], 'model manifest entry')
    policy = dict(version='SG-3.0-policy-v1',manifestSha256=checksum(manifest),
                  modelSha256=files['model.onnx']['sha256'],calibrationSha256=files['calibration.json']['sha256'],
                  calibrationRowsSha256=checksum(cal_path),calibrationPredictionsSha256=checksum(pred_path),
                  modes=modes)
    return policy,diagnostics


def classify(z, extent, shift, ok, short, strict):
    """The raw four-class logits have already been temperature scaled."""
    scores = z.copy()
    scores[:,1:] -= shift[:,None]
    signal = 1-softmax(scores,axis=1)[:,0]
    intensity = expit(extent-shift)
    generated = (z[:,1:].argmax(axis=1)==2)&(signal>=.65)&(intensity>=.50)
    moderate = (signal>=.65)|(intensity>=.50)
    bands = np.select([generated,moderate,signal>=.35], [3,2,1],default=0)
    bands[~ok & ~(strict & short & (bands>0))] = 4
    return bands,signal,intensity


def score(run, split, policy):
    path = (DATA if split=='test' else CANDIDATES['3c'])/(split+'.jsonl')
    rows,ok,auto,z,extent,pred = inputs(run,split,path)
    matched = {p['key'] for p in stream(CACHE/'desklib-512-fp32-v1.jsonl') if p['group']=='response_test'}
    for i,r in enumerate(rows):
        text = r.pop('text')
        n = r.get('clean_words')
        if n is None:
            n = len(stats.WORD.findall(text))
        short = 60<=n<80 and (r['clean_english'] if 'clean_english' in r else stats.english_supported(text))
        # The old metrics validator forbids decisions on unsupported rows. The
        # permitted decision set now includes provisional controls. Recompute
        # every >=80 denominator separately in summarize().
        r.update(auto=str(auto[i]), main=bool(ok[i]), eligible=bool(ok[i] or short),
                 short=short, words=n, matched=probe_key(text) in matched)
    provisional = np.array([r['short'] for r in rows])
    previous = np.ones(len(rows),dtype=bool)
    for mode,offset in policy['modes'].items():
        shift = np.asarray([offset[r] for r in auto])
        bands,s,_ = classify(z,extent,shift,ok,provisional,mode=='strict')
        alerts = (bands>0)&(bands<4)
        check(not (alerts & ~previous).any(),'mode nesting')
        previous = alerts
        for r,b,p in zip(rows,bands,s,strict=True):
            r[mode] = (int(b),float(p))
    if run==CANDIDATES['3c']:
        # Diagnostic only. Hold temperature, source mask and short rules fixed.
        b,s,_ = classify(z,extent,np.zeros(len(rows)),ok,provisional,True)
        for row,band,signal in zip(rows,b,s,strict=True):
            row['unshifted'] = (int(band),float(signal))
    return rows, dict(rows=len(rows),data=checksum(path),predictions=checksum(pred),
                      rawEligible=sum(r['original_ok'] for r in rows),cleanOrOriginalEligible=int(ok.sum()),
                      changedEligibility=sum(r['original_ok']!=r['main'] for r in rows))


def subset(rows,mode,field):
    supported = [r for r in rows if r[field]]
    h = [r for r in supported if r['level']==0]
    ai = [r for r in supported if r['level']!=0]
    def proportion(records, fn):
        k = sum(fn(r[mode][0],r['level']) for r in records)
        return dict(k=k,n=len(records),rate=k/len(records) if records else None)
    return dict(n=len(supported),
                fpr=proportion(h,lambda b,y:0<b<4),
                any_ai_recall=proportion(ai,lambda b,y:0<b<4),
                exact_class_recall=proportion(supported,lambda b,y:b==y),
                abstention=proportion(supported,lambda b,y:b==4))


def summarize(rows,mode):
    m = metrics(rows,mode)
    primary = subset(rows,mode,'main')
    raw_auc = (float(roc_auc_score([r['level']>0 for r in rows],[r['raw_signal'] for r in rows]))
               if m['auc'] is not None else None)
    return dict(eligible_fpr=primary['fpr'],overall_fpr=m['overall_fpr'],
                eligible_abstention=primary['abstention'],abstention=m['abstention'],
                eligible_any_ai_recall=primary['any_ai_recall'],any_ai_recall=m['any_ai_recall'],
                eligible_exact_class_recall=primary['exact_class_recall'],exact_class_recall=m['exact_class_recall'],
                eligible=primary['n'], n=len(rows), raw_auc=raw_auc,auc=m['auc'],confusion=m['confusion'],
                original_eligibility=subset(rows,mode,'original_ok'),
                provisional_candidates=sum(r['short'] for r in rows),
                provisional_alerts=sum(r['short'] and 0<r[mode][0]<4 for r in rows))


def cohorts(rows,style=None,shortcal=None):
    def source(name):
        return [r for r in rows if r['source']==name]
    grad = source('GRADTEX')
    humans = [r for r in rows if r['level']==0]
    older = [r for r in grad if r['scenario'] in OLD]
    out = {
        'Combined':rows, 'GRADTEX':grad,'GRADTEX human':[r for r in grad if r['level']==0],
        'BEEMO human':[r for r in source('BEEMO') if r['level']==0],
        'Prompt responses, human':[r for r in humans if r['register']=='prompt_response'],
        'Matched responses':[r for r in humans if r['matched']],
        'Human revisions':source('Re3'),
        'GRADTEX assisted':[r for r in grad if r['level'] in (1,2)],
        'GRADTEX light':[r for r in grad if r['level']==1],
        'Token polish':[r for r in grad if r['scenario']=='polish_token'],
        'GRADTEX moderate':[r for r in grad if r['level']==2],
        'GRADTEX generated':[r for r in grad if r['level']==3],
        'Older GPT':older,
        **{name:[r for r in older if r['scenario']==name] for name in OLD},
        'Current prompt':[r for r in grad if r['scenario']=='generate_topic'],
        'Human references excluding Re3':[r for r in humans if r['source']!='Re3'],
        'Light edits':[r for r in rows if r['level']==1],
        'Moderate edits':[r for r in rows if r['level']==2],
        'Generated':[r for r in rows if r['level']==3],
        'TOEFL':[r for r in source('Liang') if r['level']==0 and r['esl'] is True],
        'US grade 8':[r for r in source('Liang') if r['level']==0 and r['esl'] is False],
        'ELLIPSE':source('ELLIPSE'), 'Gutenberg':source('Gutenberg'), 'OpenAssistant':source('OASST'),
        'Under 60':[r for r in rows if r['words']<60],
        '60–79':[r for r in rows if 60<=r['words']<80],
        '60–79 human':[r for r in humans if r['short']],
        '60–79 assisted':[r for r in rows if r['short'] and r['level'] in (1,2)],
        '60–79 generated':[r for r in rows if r['short'] and r['level']==3],
        '80–149':[r for r in rows if 80<=r['words']<150],
        '150–299':[r for r in rows if 150<=r['words']<300],
        '300+':[r for r in rows if r['words']>=300],
    }
    check(len(out['Matched responses'])==120, 'matched human responses')
    def group(prefix,data,key):
        groups = defaultdict(list)
        for r in data:
            groups[str(r[key])].append(r)
        for name,g in sorted(groups.items()):
            out[prefix+' · '+name] = g
    group('Register',rows,'register')
    group('Automatic register',rows,'auto')
    group('Named author',source('Gutenberg'),'author_name')
    group('Older GPT',older,'generator')
    group('Response task',out['BEEMO human'],'domain')
    group('GRADTEX task',grad,'scenario')
    group('Source',rows,'source')
    if style:
        positive = [r for r in style if r['level']>0]
        out['Style imitation'] = positive
        out['Style generated'] = [r for r in positive if r['level']==3]
        out['Style assisted'] = [r for r in positive if r['level']==2]
        out['Style human controls'] = [r for r in style if r['level']==0]
        out['Style 60–79'] = [r for r in positive if r['short']]
        group('Style generated',out['Style generated'],'style')
    if shortcal:
        out['Reserved short controls'] = shortcal
        group('Reserved short depth',shortcal,'level')
    return {k:g for k,g in out.items() if g}


def gates(matrix,mode):
    """Descriptive targets for Balanced, hard model gates for the other two."""
    thresholds = {'strict':(.04,.08,.10), 'balanced':(.025,.035,.035), 'conservative':(.01,.025,.05)}
    grad,beemo,response = thresholds[mode]
    specs = [('GRADTEX human','eligible_fpr',grad),('BEEMO human','eligible_fpr',beemo),
             ('Prompt responses, human','eligible_fpr',response),('Matched responses','eligible_fpr',response),
             ('Human revisions','eligible_fpr',.03), ('GRADTEX','auc',.93)]
    if mode=='strict':
        specs.extend((name,'eligible_any_ai_recall',target) for name,target in
                     [('GRADTEX generated',.92),('Older GPT',.80),('specified_prompt',.80),
                      ('topical_prompt',.80),('GRADTEX assisted',.80),('GRADTEX light',.55),
                      ('Token polish',.55),('Style imitation',.75)])
    out = {}
    for name,metric,threshold in specs:
        result = matrix.get(name,{}).get(metric)
        val = result.get('rate') if isinstance(result,dict) else result
        cap = metric=='eligible_fpr'
        passed = val is not None and (val<=threshold if cap else val>=threshold)
        out[name] = dict(metric=metric,operator='<=' if cap else '>=',target=threshold,measured=val,
                         status='missing' if val is None else ('pass' if passed else 'fail'))
    return out


def markdown(result):
    def fmt(x):
        if not x['n']:
            return '—'
        return f"{100*x['rate']:.2f}% ({x['k']}/{x['n']})"
    lines = [f"# SG-{result['candidate'].upper()} sensitivity comparison",'',*result['notes'],'']
    columns = ('eligible_fpr','overall_fpr','eligible_abstention','abstention','eligible_any_ai_recall',
               'any_ai_recall','eligible_exact_class_recall','exact_class_recall')
    for mode,table in result['modes'].items():
        lines += ['## '+mode.capitalize(), '',
                  '| Slice | FPR eligible | FPR all | Abstain eligible | Abstain all | Any-AI eligible | Any-AI all | Exact eligible | Exact all | Raw AUC | Adjusted AUC | Target |',
                  '|---|---|---|---|---|---|---|---|---|---|---|---|']
        for k in dict.fromkeys([*table['matrix'],'Style imitation'] if mode=='strict' else table['matrix']):
            gate = table['checks'].get(k)
            target = ''
            if gate:
                threshold = str(gate['target']) if gate['metric']=='auc' else f"{gate['target']*100:g}%"
                name = {'auc':'AUC','eligible_fpr':'Eligible FPR','eligible_any_ai_recall':'Eligible any-AI'}[gate['metric']]
                target = f"{gate['status'].upper()} {name} {gate['operator']} {threshold}"
            if k not in table['matrix']:
                lines.append('| '+k+' | '+'— | '*10+target+' |')
                continue
            m = table['matrix'][k]
            auc = [f"{m[x]:.5f}" if m[x] is not None else '—' for x in ('raw_auc','auc')]
            lines.append('| '+' | '.join([k,*(fmt(m[c]) for c in columns),*auc,target])+' |')
        lines += ['']
    if 'sensitivity' in result:
        lines += ['## What happens without the decision shifts?', '',
                  'Each cell compares the fitted Strict mode (left) with zero shifts (right). '
                  'Both use the same cleaned inputs, automatic register, class temperature, cutoffs and short-screen rule. '
                  'The second result is a diagnostic. It does not replace the fitted policy or change any gate.', '',
                  '| Slice | FPR eligible | FPR all | Abstain eligible | Abstain all | Any-AI eligible | Any-AI all | Exact eligible | Exact all | Extra human alerts eligible | Extra human alerts all |',
                  '|---|---|---|---|---|---|---|---|---|---|---|']
        for name,entry in result['sensitivity'].items():
            before,after=entry['strict'],entry['unshifted']
            cells=[f"{fmt(before[c])} → {fmt(after[c])}" if before[c]['n'] else '—' for c in columns]
            extra=[str(entry[x]) if entry[x] is not None else '—'
                   for x in ('extra_human_alerts_eligible','extra_human_alerts_all')]
            lines.append('| '+' | '.join([name,*cells,*extra])+' |')
        lines += ['']
    return '\n'.join(lines)


def sensitivity(groups,strict):
    """Compare count differences without refitting or altering any mode."""
    report = {}
    for name,rows in groups.items():
        before,after = strict[name],summarize(rows,'unshifted')
        entry = dict(strict=before,unshifted=after)
        for label,field in [('eligible','eligible_fpr'),('all','overall_fpr')]:
            a,b = before[field],after[field]
            check(a['n']==b['n'] and b['k']>=a['k'], 'paired sensitivity comparison')
            entry['extra_human_alerts_'+label] = b['k']-a['k'] if a['n'] else None
        report[name] = entry
    return report


def run(candidate,fit_only=False):
    folder = CANDIDATES[candidate]
    policy,calibration = fit(folder,DATA/'cal.jsonl')
    policy_path = RESULTS/f'v3-policy-{candidate}.json'
    if not policy_path.is_file() or read(policy_path)!=policy:
        write(policy_path,policy)
    if fit_only:
        return True
    rows,test_info = score(folder,'test',policy)
    provenance = dict(policy=checksum(policy_path),test=test_info)
    extra = {}
    for split in ('style','shortcal'):
        suffix = '' if candidate=='3c' else '.'+candidate.upper()
        if (CANDIDATES['3c']/f'{split}{suffix}.predictions.jsonl').exists():
            extra[split],provenance[split] = score(folder,split,policy)
    groups = cohorts(rows,**extra)
    modes = {}
    passed = True
    for mode in LIMITS:
        mat = {k:summarize(g,mode) for k,g in groups.items()}
        checks = gates(mat,mode)
        modes[mode] = dict(matrix=mat,checks=checks)
        if mode!='balanced':
            passed &= all(test['status']=='pass' for test in checks.values())
        print(candidate,mode,Counter(t['status'] for t in checks.values()))
    notes = [
        'The same frozen observations are scored in each mode. Auxiliary style and short controls are separate from the combined benchmark.',
        'Eligible means supported English with at least 80 words. All includes ineligible and abstaining rows. The Strict short-screen rule can flag supported 60–79 word passages provisionally. It never assigns them a human label.',
        'All rates count abstentions in their denominators. Any-AI counts light, moderate or generated. Exact uses the four reference levels. A dash means no relevant references. Both AUC columns use all scores. The AUC target applies to the adjusted signal.',
        'Scores are adjusted decision signals. The policy subtracts one register-specific offset from each temperature-scaled nonhuman class logit and the intensity logit. Within each register all sources use the same shift.',
        'A finite search maximizes equal-weight sensitivity across light, moderate and generated calibration documents while limiting human alerts. Each subsequent mode can only raise the shifts. Test documents do not set cutoffs.',
        'Any-AI signal ≥35% triggers at least light assistance. Signal ≥65% or extent ≥50% triggers at least moderate assistance. Both thresholds and a leading generated subtype are needed for a generated label.',
        'Strict and Conservative checks use the indicated limits. Balanced checks are descriptive. Missing style evidence cannot pass. This comparison does not assess the browser, licenses or release readiness.',
        'Style imitation combines fully generated local model outputs and machine-edited informal prose. The human originals are reported separately.',
        'The JSON preserves secondary counts under the original unmasked eligibility rule. The source, register and author groups overlap.',
        '3C masks source noise before scoring. The historical 3A and 3B predictions remain unchanged.',
    ]
    doc = dict(candidate=candidate,notes=notes,provenance=provenance,calibration=calibration,modes=modes)
    if candidate=='3c':
        doc['sensitivity'] = sensitivity(groups,modes['strict']['matrix'])
    path = RESULTS/f'v3-modes-{candidate}.json'
    write(path,doc)
    path.with_suffix('.md').write_text(markdown(doc),encoding='utf8',newline='\n')
    return passed


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate',choices=tuple(CANDIDATES),required=True)
    parser.add_argument('--fit-only',action='store_true')
    args = parser.parse_args()
    with offline():
        success = run(args.candidate,args.fit_only)
    if not success:
        raise SystemExit(1)
