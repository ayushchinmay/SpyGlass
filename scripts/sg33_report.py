"""Produce the side-by-side gate and workload tables without exporting passages."""
from collections import Counter
from sg33_fit import ROOT,REPORT,read,WORK,BASE,lines,sha


def floor_slices(run):
    rows=BASE/'test.jsonl'
    predictions=WORK/'a/test.predictions.jsonl'
    pin=run['inputs']['test']
    if sha(rows)!=pin['source'] or sha(predictions)!=pin['output']:raise ValueError('Changed floor inputs')
    counts=Counter()
    for r,p in zip(lines(rows),lines(predictions),strict=True):
        if r['level'] or not p['consensus']:continue
        u=p['tracks']['union'][2][0]
        if u!=4:counts[r['source'],u]+=1
    return counts


def report(stages):
    versions=['3.2']+[f'3.3{s}' for s in stages]
    runs=[read(REPORT/'v32-audit.json')]+[read(REPORT/f'v33{s}-audit.json') for s in stages]
    models=[r['models']['union'] for r in runs]
    parts=['# SpyGlass 3.3 Local audit','',
           'Local research only. Publication remains blocked. The same 45,456 benchmark documents, '
           '306 style-challenge passages and four live examples were replayed with a fifth URL control. '
           'The benchmark was already examined in earlier rounds. It measures regressions, with no claim '
           'of fresh blind validation. No evaluation row was used to fit a cutoff.','']
    def table(title,head,rows):
        parts.extend(['## '+title,'','| '+' | '.join(head)+' |','|'+'|'.join(['---']*len(head))+'|'])
        parts.extend('| '+' | '.join(str(x) for x in row)+' |' for row in rows)
        parts.append('')
    def fmt(k,v):
        if 'auc' in k:return f'{v:.4f}'
        if 'fpr' in k or 'any_ai' in k:return f'{v:.2%}'
        return str(v)
    if stages=='ab':
        parts.extend(['**3.3b passed 12 of 18 gates. Keep 2.3 live.** Stage 1 recovered 566 net older-GPT '
                      'detections. Editing-only refinement then gained 622 net assisted detections, including '
                      '113 light edits, and lost four older-GPT hits. The frozen generation path made exactly '
                      'the same decisions. These four net losses came from editing-only coverage.','',
                      'The strongest remaining reliability problems are light edits, casual imitation and '
                      'severity. The separate two-family safety check failed on human answers. '
                      'The five ordinary false-alert gates all passed, but 11 of 231 eligible BEEMO controls '
                      'were flagged. One extra positive would cross 5%. Raising response alerts to fill a '
                      'budget without accounting for those overlapping controls would be unsafe.',''])
    rows=[]
    for k,item in models[0]['checks'].items():
        values=[m['checks'][k] for m in models]
        rows.append([k,item['operator']+' '+fmt(k,item['target']),
                     *[fmt(k,q['measured'])+(' **fail**' if q['status']!='pass' else '') for q in values]])
    table('Detection gates',['Gate','Target',*versions],rows+[['Passed','18',*[r['passed'] for r in runs]]])
    parts.extend(['Rates use eligible documents. Any-AI recall counts light, moderate or generated. Review '
                  'counts as neither a hit nor a false alert. Raw metrics use the unshifted union. '
                  'The Strict score is an operating margin mapped to 0–1, not an authorship probability. '
                  'The last four checks use counts or a 0/1 indicator.',''])
    table('Live examples',['Example',*versions],[[label,*[f"{m['screens'][i]['verdict']} ({m['screens'][i]['score']:.1%})"
        for m in models]] for i,label in enumerate(['Casual','Style imitation','Technical','Short with URL','Short without URL'])])
    parts.extend(['Parentheses give the Strict score. The short example is assessed provisionally. '
                  'The URL control must match to within 0.00001.',''])
    def count(d):return f"{d['k']:,}/{d['n']:,} ({d['rate']:.2%})"
    details=[]
    for g in ('Generated','Older GPT','Assisted','Light','Style','All human','GRADTEX human','BEEMO human','Prompt responses',
              'OpenAssistant','Matched responses','Human revisions','ESL/L2 essays'):
        for version,m in zip(versions,models):
            d=m['matrix']['strict'][g]['eligible']
            if not d['n']:continue
            details.append([g,version,count(d['any_ai'] if d['any_ai']['n'] else d['fpr']),count(d['review']),count(d['exact'])])
    table('Workload and severity',['Cohort','Run','Flagged','Review','Exact verdict'],details)
    parts.extend(['Cohorts overlap. Exact means the original four-class label was recovered. '
                  'A review of human prose adds work even though the FPR excludes reviews.',''])
    table('Replay of the 398 high-signal misses',['Run','Human','Review','Light','Moderate','Generated'],
          [[v,*[r['verdicts_398'].get(k,0) for k in ('Human Written','Possible AI / Review','Lightly AI-Assisted',
           'Moderately AI-Assisted','AI-Generated')]] for v,r in zip(versions[1:],runs[1:])])
    parts.extend(['See the [individual 3.2 score replays](V3_3_DIAGNOSIS.md). The old response cutoff cost 6.49 '
                  'log-odds. The new Strict policy fits separate bounded logit offsets to the two tracks. A '
                  'human-register logistic model divides predicted responses by a 0.75 answer-likeness threshold. '
                  'It uses 23 existing functional and structural cues. For fixed context the score increases '
                  'monotonically in its own logit. Raw A at 0.90 or raw B at 0.50 reaches at least Review. '
                  'The A and B positive thresholds are optimized separately. Balanced and Conservative '
                  'require both the legacy flag and the same specialist’s Strict flag.',''])
    floor=read(WORK/'a/model.json')['tail']
    parts.extend(['## Two-family floor','',
        'A development pilot fired on 1/126 held-out human answers (0.79%) and was rejected. '
        'The revised rule used all development folds and therefore requires separate verification. '
        f"Fakespot logit ≥ {floor['fake']:.5f} and at least one Desklib logit ≥ {floor['desklib']:.5f} "
        'guarantee at least Review on supported Strict inputs. The two Desklib versions alone never qualify. '
        'There is no disagreement bonus. Development had 0/609 human response fires.',''])
    table('Floor verification',['Group','Fires','Rate','A reviews below 0.90 raw among fires'],
          [[k,f'{j}/{n}',f'{j/n:.3%}',m] for k,(j,n,m) in runs[1]['tail'].items()])
    failures=floor_slices(runs[1])
    if failures!=Counter({('OASST',5):45,('OASST',3):1}):raise ValueError('Review changed failure mix')
    parts.extend(['**The floor failed the separate <0.5% requirement.** All 46 human cases came from the 840 eligible '
                  'OpenAssistant responses. In 3.3a, 45 received Review and one received a positive. '
                  'These counts measure agreement events, including cases the other rules would already have caught. '
                  'They are not 46 extra positive verdicts. The experiment preserves the same floor for the frozen '
                  'A comparison. Promotion is blocked even if all 18 ordinary gates later pass. '
                  'There are only 65 OpenAssistant humans in development. '
                  'An expanded independent human-answer panel is needed before a new threshold is selected.',''])
    for s,run in zip(stages,runs[1:]):
        fit=read(REPORT/f'v33{s}-fit.json')
        policy=read(WORK/s/'model.json')
        counts=fit['counts']
        table(f'3.3{s} development budgets',['Eligible human group','A','B','Both','Union','Target'],
              [[name,a,b,c,f'{u}/{n} ({u/n:.2%})',target] for (a,b,c,u,n),name,target in zip(counts['control'],
              ['GRADTEX','BEEMO','Responses'],['2.9–3.1%','4.2–4.5%','4.0–4.3%'])])
        parts.extend([f"The prompt-response grid ceiling was {counts['prompt_grid_ceiling']}/609 subject to all "
                      'three caps. The joint solver rewards recall and budget use. Four of 108 BEEMO controls '
                      'is the largest integer count within 4.5%. Five would be 4.63%.',''])
        table(f'3.3{s} operating cutoffs',['Register tier','Generation logit','Editing logit'],
            [[k,f'{x:.2f}',f'{y:.2f}'] for k,(x,y) in zip(['Narrative','Professional','Response','Response, high confidence'],policy['cut'])])
        parts.extend([f"Policy SHA-256 `{run['model_sha256']}`. [Calibration](../eval/results/v33{s}-fit.json) · "
                      f"[Full matrices and checks](../eval/results/v33{s}-audit.json). Branch **{run['branch']}**.",''])
    if 'b' in stages:
        training=read(REPORT/'v33b-training.json')
        selected=training['history'][training['selected']-1]
        if not all(runs[1]['inputs'][k]['track_a']==runs[2]['inputs'][k]['track_a'] for k in ('test','style','screens')):
            raise ValueError('A mismatch')
        parts.extend(['## Remaining misses','',
            'At the same eligible denominators, reaching the recall gates would require at least 81 more '
            'generated detections, 202 more assisted detections and 161 more light-edit detections. '
            'Light edits also count toward assisted recall. Of 1,482 light cases, 614 received Human and '
            '362 went to Review. Token polishing was particularly hard at 357/1,166 detected (30.62%).','',
            'The 76.31% assisted recall measures any positive. Only 4,417/11,942 (36.99%) received the correct '
            'light or moderate verdict, down from 4,626 in 3.2. The generation-first rule called 3,514 of '
            'those assisted passages generated. The editing head estimates the amount of change, which '
            'does not identify the author of a passage.','',
            'The casual live example had weak signals before thresholding. Its generation signal was 0.115% and its '
            'raw editing signal fell from 25.67% to 14.26%. Neither track reached its raw caution point. '
            'Lowering a high-tail cutoff cannot correct this case. The three live-example checks overlap. '
            'The style slice contains 181 eligible AI passages among 306 challenge documents. Its 96.69% '
            'recall does not establish generalization to this different style of imitation.','',
            'A future experiment should reserve more human answer families, independently authored casual '
            'controls and matched low-intensity edits from other generators. Evaluate severity separately '
            'for cases where both tracks fire. Do not choose thresholds from this opened benchmark.','',
            '## Conditional editing experiment','',
            'Light editing, assisted detection and the casual example each triggered the second stage. '
            'A preliminary readout copy inherited frozen parameters. Its heads-only pilot was excluded before '
            'benchmark scoring. The corrected run updated the copied SG-3C pooling layers and trained two heads. '
            f"The largest absolute pooling weight change was {training['pool_max_change']:.6f}. "
            'The encoder and the entire generation path stayed frozen. Ordered digests of generation scores, '
            'verdicts in all three modes, register tiers and consensus flags matched 3.3a on all three splits.','',
            f"Local Qwen supplied {training['pairs']['generated']} candidates. {training['pairs']['accepted']} survived "
            f"the quality and overlap checks. After length and identity filtering the mix contained "
            f"{training['groups']['mirror']} new mirrors and {training['groups']['informal']} existing first-person informal pairs, "
            f"{training['groups']['light']:,} light pairs and {training['groups']['moderate']:,} moderate pairs. "
            f"The internal training fold had {training['fitted_casual']} casual pairs. Spaced hyphens occurred on "
            f"{training['spaced_hyphen'][0]} human and {training['spaced_hyphen'][1]} AI sides. "
            f"The full mix covered {training['windows']:,} windows and {training['edit_targets']:,} distinct edit fractions.",'',
            f"Epoch {training['selected']} had mean absolute intensity error {selected['mae']:.4f} on "
            f"{training['validation_pairs']} paired internal validation examples. "
            'This estimates token changes on a training-family selection split. It does not measure AI authorship. '
            '[Training metrics](../eval/results/v33b-training.json).',''])
    diagnostics=REPORT/'v33-diagnostics.json'
    if 'b' in stages and diagnostics.exists():
        extra=read(diagnostics)
        if extra['audit']!=sha(REPORT/'v33b-audit.json'):raise ValueError('Stale paired report')
        shifts=[]
        for k,v in extra['paired'].items():
            lo,hi=v['interval']
            shifts.append([k,v['clusters'],*v['a_to_b'],f"{v['delta']*100:+.2f}",
                           f"{lo*100:+.2f} to {hi*100:+.2f}"])
        table('Paired changes',['Cohort','Clusters','New flags vs 3.3a','Lost flags vs 3.3a',
              'Net pp vs 3.2','95% interval, pp'],shifts)
        parts.extend(['New and lost flags compare the two 3.3 stages on the same documents. The final '
                      'columns compare 3.3b with 3.2 in percentage points. Positive changes mean better '
                      'recall on AI rows and more false alerts on human rows. Intervals use 2,000 paired '
                      'resamples of available clusters or source families, with singletons where unavailable. '
                      'Missing writer IDs and repeated benchmark use limit interpretation. '
                      '[Paired results](../eval/results/v33-diagnostics.json).',''])
        if 'cpu' in extra:
            c=extra['cpu']
            parts.extend(['## Offline replay','',
                          f"The independent CPU command covered all {c['rows']} live and control inputs, "
                          f"with {c['verdict_differences']} differences across {c['comparisons']} track and mode "
                          f"verdicts. The maximum absolute raw or Strict signal difference was {c['max_signal_delta']:.6g}. "
                          'This does not test a browser model.',''])
    parts.extend(['[Protocol, local commands, resource limits and licensing](V3_3_LOCAL.md). '
                  'Browser distillation, UI integration and Playwright sign-off were not triggered. '
                  'GitHub Pages remains on the prior 2.3 release.',''])
    (ROOT/'docs/V3_3_AUDIT.md').write_text('\n'.join(parts).rstrip()+'\n',encoding='utf8',newline='\n')


if __name__=='__main__':report('ab' if (REPORT/'v33b-audit.json').exists() else 'a')
