"""Build one local, self-contained read-only report from the aggregate matrices."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ('eligible_fpr','overall_fpr','eligible_abstention','abstention','eligible_any_ai_recall',
          'any_ai_recall','eligible_exact_class_recall','exact_class_recall','eligible','n','auc','raw_auc','confusion')


def build():
    data = {}
    for model in ('3A','3B','3C'):
        report = json.loads((ROOT/f'eval/results/v3-modes-{model.lower()}.json').read_text(encoding='utf8'))
        data[model] = {key:{'checks':run['checks'],'matrix':{
            name:{k:r.get(k) for k in FIELDS} for name,r in run['matrix'].items()}}
            for key,run in report['modes'].items() if key in ('strict','balanced','conservative')}
    safe=json.dumps(data,separators=(',',':'),ensure_ascii=False).replace('<',r'\u003c')
    html=(ROOT/'eval/v3_explorer.template.html').read_text(encoding='utf8')
    (ROOT/'docs/V3_EXPLORER.html').write_text(html.replace('/*aggregate*/{}',safe),encoding='utf8',newline='\n')


if __name__=='__main__':
    build()
