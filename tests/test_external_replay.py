"""Audit public predictions without source prose, model downloads or training data."""
import json
from collections import Counter
from pathlib import Path


def test_external_comparison():
    results=json.loads((Path(__file__).resolve().parents[1]/'eval/results/v34-external.json').read_text(encoding='utf8'))
    rows=results['rows']
    assert len(rows)==len({r['id'] for r in rows})==len({r['text_sha256'] for r in rows})==1485
    assert not any('text' in r for r in rows)
    for subset,n in [('pangram',299),('gptzero',584),('zerogpt',1485)]:
        group=[r for r in rows if subset in r['votes']]
        assert len(group)==n
        for tool,table in results['summaries'][subset].items():
            assert sum(g['n'] for g in table.values())==n
            for label,cell in table.items():
                sample=[r for r in group if r['slice']==label]
                assert cell['n']==len(sample)>0
                if tool in ('strict','balanced','conservative','local'):
                    labels=Counter(r['verdicts'][tool] for r in sample)
                    assert cell['any_ai']==sum(v for k,v in labels.items() if k.endswith('AI-Assisted') or k=='AI-Generated')
                    assert cell['ai']==labels['AI-Generated']
                    assert cell['review']==labels['Inconclusive']+labels['Possible AI / Review']
                else:
                    labels=Counter(r['votes'][tool] for r in sample)
                    assert cell['any_ai']==labels['ai']+labels['mixed']
                assert cell['n']==cell['any_ai']+cell['review']+cell['human']
    main=results['summaries']['pangram']
    assert set(main)=={'pangram','gptzero','zerogpt','local','strict','balanced','conservative'}
    assert {k:v['n'] for k,v in main['pangram'].items()}=={'human':71,'ai_raw':144,'ai_paraphrase':10,'humanized':74}
    assert all('ai_edited' not in table for table in main.values())
