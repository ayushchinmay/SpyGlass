"""Compare frozen public API labels with local decisions. Never submit user writing."""
from pathlib import Path
import hashlib
import json
import math

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'data/sg30'
OUT = ROOT/'eval/results'


def records(path):
    return [json.loads(x) for x in path.read_text(encoding='utf8').splitlines()]


def local(candidate):
    mode = json.loads((OUT/f'v3-policy-{candidate.lower()}.json').read_text())['modes']['strict']
    suffix = '' if candidate == '3C' else '.'+candidate
    rows = records(DATA/f'strict/blind{suffix}.predictions.jsonl')
    result = {}
    for row in rows:
        assert row['clean_eligible']
        shift = mode[row['register']]
        p = row['score']
        signal = p/(p+(1-p)*math.exp(shift))
        extent = 1/(1+math.exp(shift-row['logits'][0]))
        verdict = 3 if (signal>=.65 and extent>=.5 and row['logits'][4]>max(row['logits'][2:4])) else (
            2 if signal>=.65 or extent>=.5 else int(signal>=.35))
        result[row['id']] = dict(signal=signal, extent=extent, label=verdict)
    return result


def main():
    inputs = json.loads((DATA/'blind.json').read_text(encoding='utf8'))
    api = {r['id']:r for r in records(DATA/'hf-results.jsonl')}
    outcomes = {k:local(k) for k in ('3A','3B','3C')}
    decision = {'Hello-SimpleAI':{}, 'OpenAI RoBERTa':{}}
    assert len(inputs)==len(api)==12
    rows = []
    for source in inputs:
        i = source['id']
        ref = api[i]
        assert ref['sha256']==hashlib.sha256(source['text'].encode()).hexdigest()
        values = {}
        for model,x in ref['results'].items():
            name,negative,positive = {'model2':('Hello-SimpleAI','Human','ChatGPT'),
                                      'model3':('OpenAI RoBERTa','Real','Fake')}[model]
            assert x['label'] in (negative,positive)
            decision[name][i] = 3*int(x['label']==positive)
            values[name] = dict(model=x['model_name'], label=x['label'],confidence=x['score'])
        rows.append(dict(id=i, sha256=ref['sha256'], source=source['source'], truth=source['label'],
                         external=values, strict={k:v[i] for k,v in outcomes.items()}))
    for model,result in outcomes.items():
        decision[model+' Strict']={k:v['label'] for k,v in result.items()}
    summary = {}
    for name,labels in decision.items():
        assert len(labels)==12
        summary[name] = dict(false_alerts=sum(v>0 for i,v in labels.items() if i.startswith('D')),
                             hits=sum(v>0 for i,v in labels.items() if i.startswith('A')),
                             exact_generated=sum(v==3 for i,v in labels.items() if i.startswith('A')))
    data = dict(endpoint='https://huggingface.co/spaces/aaappp7878/ai-text-detector',
                revision='2e3fe2e250298b5492f4f8581c262e4029aabcfd',
                inputs='Six public-domain Gutenberg excerpts and six new ChatGPT drafts. No private text.',
                notes='Use individual API labels. The host composite can invert the Fake label. Strict scores use PyTorch FP32.',
                results=rows, summary=summary)
    (OUT/'v3-comparison.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf8',newline='\n')
    report=['# Twelve matched writing samples','',
            'This is a small diagnostic. One error moves a rate by 16.7 percentage points. The six public-domain book samples and six new ChatGPT passages are not representative of current student work. The books are historical and may have been seen in pretraining. There are no assisted examples in this comparison.','',
            'The [public prediction endpoint](https://huggingface.co/spaces/aaappp7878/ai-text-detector) returned two individual classifier labels. We use Human versus ChatGPT for [Hello-SimpleAI](https://huggingface.co/Hello-SimpleAI/chatgpt-detector-roberta) and Real versus Fake for [OpenAI RoBERTa](https://huggingface.co/openai-community/roberta-base-openai-detector), which was designed for GPT-2. We discarded the host’s composite score because its code does not count the Fake label as AI. See [individual labels, hashes and local scores](../eval/results/v3-comparison.json).',
            '', 'No private drafts were uploaded. [Pangram section 10](https://www.pangram.com/terms-of-service) restricts third-party agents. [ZeroGPT sections 9 and 10](https://www.zerogpt.com/terms-of-use) restrict automated access and competitive benchmarking. Neither service was used.','',
            'All twelve inputs meet the length and language requirement. Exact counts the six generated samples assigned the generated label. External services are binary. Local values use FP32 and the same Strict rule as the browser.','',
            '| Detector | Eligible human FPR | Overall human FPR | Abstain | Any AI recall | Exact generated |',
            '|---|---:|---:|---:|---:|---:|']
    for name,v in summary.items():
        fp=v['false_alerts']
        report.append(f"| {name} | {fp}/6 | {fp}/6 | 0/12 | {v['hits']}/6 | {v['exact_generated']}/6 |")
    report.extend(['','## Per-input verdicts','',
                   '| ID | Source | Hello-SimpleAI | OpenAI RoBERTa | 3A | 3B | 3C |','|---|---|---|---|---|---|---|'])
    for r in rows:
        values = ['Human','Light','Moderate','Generated']
        report.append('| '+' | '.join([r['id'],r['source']]+[values[dec[r['id']]] for dec in decision.values()])+' |')
    (ROOT/'docs/V3_COMPARISON.md').write_text('\n'.join(report)+'\n',encoding='utf8',newline='\n')
    print(summary)


if __name__=='__main__':
    main()
