"""Render aggregate SG3 comparison tables. Never put raw benchmark writing in docs."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT/'eval/results'
HEADER = ('| Cohort | Detector | N | Eligible | Eligible human FPR | Overall human FPR | Abstain | '
          'Any AI | Exact | Eligible any AI | Eligible exact | AUC |\n'
          '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
SUMMARY = dict(GRADTEX='GRADTEX',BEEMO_human='BEEMO human',response_human='Human responses',
               response_120='Matched human responses',human_revisions='Re3 revisions',
               GRADTEX_assisted='Assisted',GRADTEX_light='Light',GRADTEX_polish_token='Token polish',
               GRADTEX_generated='Generated',older_GPT_eligible='Older GPT eligible',
               specified_prompt='Specified eligible',topical_prompt='Topical eligible',
               Gutenberg='Named authors',OASST='Contributor responses',ELLIPSE='ELLIPSE',
               TOEFL='TOEFL',US_grade8='US grade 8')


def read(name):
    return json.loads((RESULTS/name).read_text(encoding='utf8'))


def pct(r):
    return f"{r['rate']*100:.2f}%" if r and r['n'] else '—'


def display(label,version,row):
    auc = '—' if row.get('auc') is None else f"{row['auc']:.4f}"
    cells = [label,version,str(row['n']),str(row['eligible'])]
    cells += [pct(row.get(key)) for key in ('eligible_fpr','overall_fpr','abstention','any_ai_recall',
             'exact_class_recall','eligible_any_ai_recall','eligible_exact_class_recall')]
    return '| '+' | '.join(cells+[auc])+' |'


def main():
    first=read('v3-benchmark.json')
    second=read('v3-benchmark-refined.json')
    out=['# SpyGlass research comparison', '',
         'Read [the audit](V3_AUDIT.md) for the release decision and experimental limits. '
         'The statistical baselines use their frozen decisions. Neural results are PyTorch FP32. '
         'The final column is ROC-AUC over all human and AI references in that row, including ineligible '
         'observations where a continuous score is available. A dash means no applicable denominator.',
         '',
         'Eligible means supported English with at least 80 words. Human false-positive rates count any AI verdict. '
         'Any AI measures the share of known AI-involved inputs that received any AI verdict. Exact is the share '
         'of all rows in that cohort matching the correct one of four labels, including human. Abstentions count as '
         'misses. The eligible columns use the same definitions on eligible rows. For human-only cohorts exact '
         'counts explicit human verdicts. Samples from the same document or contributor may be correlated.',
         '',
         'The labels 3A and 3B denote the original paired model and its one-epoch refinement. '
         'Neither is a public release. Both runs reuse the same test set. Full counts, confusion matrices '
         'and eligibility ceilings are in [3A](../eval/results/v3-benchmark.json) and '
         '[3B](../eval/results/v3-benchmark-refined.json).',
         '', '## Matched outcomes', '', HEADER]
    for key,label in SUMMARY.items():
        for version in ('2.2','2.3','3.0'):
            out.append(display(label,'3A' if version=='3.0' else version,first['summary'][key][version]))
        out.append(display(label,'3B',second['summary'][key]['3.0']))
    for title,section in [
        ('Known register','by_register'), ('Automatic register','by_auto_register'),
        ('External named authors in classic literature','by_author_gutenberg'),
        ('Input length in words','by_length'), ('Edit depth','by_depth'),
        ('GRADTEX by generated model','by_generator_gradtex_generated'),
        ('GRADTEX by transformation and prompt','by_prompt_gradtex'),
        ('BEEMO human task','by_prompt_beemo_human'),('Evaluation source','by_source')]:
        out.extend(['','## '+title,'',HEADER])
        for key in sorted(first[section]):
            label=key.replace('_',' ')
            for version,run in [('3A',first),('3B',second)]:
                out.append(display(label,version,run[section][key]['3.0']))
    out.extend(['','## Stricter calibration experiment','',
                'These offline simulations leave scores and class estimates unchanged. Each predicted register '
                'uses the highest supported cutoff among its original curve and calibration humans from '
                'GRADTEX (99th percentile), BEEMO and OpenAssistant (97.5th). An unsupported subgroup has no '
                'additional cutoff. This illustrates the sensitivity cost of more abstentions. '
                'The interface uses the original curves for each model.','',HEADER])
    for file,version in [('v3-guardrail.json','3A'),('v3-guardrail-refined.json','3B')]:
        run=read(file)
        for key in ['GRADTEX','BEEMO_human','response_120','GRADTEX_assisted','GRADTEX_light',
                    'GRADTEX_generated','older_GPT_eligible']:
            out.append(display(SUMMARY[key],version+' strict',run['summary'][key]))
    out.extend(['','## Browser fixture results','',
                'One view per screen width. The same 30 fixed documents are repeated. Do not pool these rows '
                'as independent observations. The headline graphic shows intensity, separate from the calibrated '
                'signal used by the verdict.','',HEADER])
    for version,tag in [('3A',''),('3B','-refined')]:
        for width in (320,390,768,1440):
            doc=read(f'ui-v3.0{tag}-{width}.json')
            for key,row in doc['summary']['metrics'].items():
                r=dict(n=row['abstention']['n'],eligible=row['abstention']['n'],
                       eligible_fpr=row['eligibleFPR'],overall_fpr=row['overallFPR'],
                       abstention=row['abstention'],any_ai_recall=row['anyAIRecall'],
                       exact_class_recall=row['exactClassRecall'],
                       eligible_any_ai_recall=row['anyAIRecall'],eligible_exact_class_recall=row['exactClassRecall'])
                out.append(display(f'{width} px {key}',version,r))
    (ROOT/'docs/V3_RESULTS.md').write_text('\n'.join(out)+'\n',encoding='utf8',newline='\n')


if __name__=='__main__':
    main()
