"""Render the public audit and anonymous heatmap. No private passages in the build."""
from sg34_data import REPORT,ROOT,WORK,PRE,BASE,np,read,write,sha,tokenize
from backend.detection.teacher34 import LABELS
import html
old=[read(REPORT/f'v{k}-audit.json')['models']['union'] for k in ('32','33b')]
run=read(REPORT/'v34-audit.json')
ablation=read(REPORT/'v34-prompt-audit.json')['groups']
train=read(REPORT/'v34-token.json')
data=read(REPORT/'v34-training-data.json')
web=[]
checks=[]
for k,v in run['checks'].items():
    values=[x['checks'][k]['measured'] for x in old]+[v['measured']]
    fmt=lambda n:f'{n:.2%}' if 'fpr' in k or 'any_ai' in k else f'{n:.4f}' if 'auc' in k else str(n)
    title=k.replace('any_ai','recall').replace('raw_auc','raw AUC').replace('fpr','false alerts')
    goal=v['operator'].replace('>=','≥').replace('<=','≤')+fmt(v['target'])
    checks.append([title,*map(fmt,values),goal,v['status']])
    if k.startswith('Strict') and k.split()[1] in ['Generated','Older','Assisted','Light','Style','BEEMO','Prompt','GRADTEX'] and 'auc' not in k:
        web.append({'name':title.replace('Strict ','').replace(' human','').replace('Prompt responses','Response'),
            'before':fmt(values[1]),'after':fmt(values[2]),'goal':goal,'pass':v['status']=='pass'})
severity=run['additional']['severity']
web.append({'name':'Exact severity','before':'36.99%','after':f"{severity['measured']:.2%}",'goal':'≥60%','pass':severity['status']=='pass'})
write(ROOT/'frontend/src/results34.json',dict(rows=web,passed=run['passed']))
parts=['# SpyGlass 3.4 Local benchmark','',
       '[Interactive results](https://ayushchinmay.github.io/SpyGlass/#results) · [Machine-readable results](../eval/results/v34-audit.json) · [Consensus replay](V3_4_DIAGNOSIS.md)','',
       '**Experimental. 11/18 detection checks passed.** The two additional conditions were a disabled or verified floor (passed) and exact assisted severity of at least 60% (failed). The new local model improves severity and reduces pooled false alerts, but loses assisted, light and style recall. It is unsuitable for automated authorship decisions.','',
       'The public editor runs a separate statistical Quick scan or a model the user installs. The Cedar Street word map is a saved result of the local 3.4 model. This report does not describe the accuracy of Quick scan. No 3.4 browser distillation or parity claim is made.','',
       'The replay covered 45,456 benchmark documents, 306 style challenges, four live examples and a URL ablation. Eligible English prose starts at 80 cleaned words. Reviews are neither detections nor false alerts. The repeatedly examined benchmark measures regressions. It cannot establish fresh blind performance.','']
def table(title,head,rows):
    parts.extend(['## '+title,'','| '+' | '.join(head)+' |','|'+'|'.join(['---']*len(head))+'|'])
    parts.extend('| '+' | '.join(str(x) for x in row)+' |' for row in rows)
    parts.append('')
table('Detection checks',['Check','3.2','3.3b','3.4','Target','Result'],checks)
table('Isolating the prompt adjustment',['Group','Eligible','3.3b flags','New A with old B','New flags','Lost flags'],
      [[k,v['n'],v['before'],f"{v['after']} ({v['after']/v['n']:.2%})",v['new'],v['lost']] for k,v in ablation.items()])
parts.extend(['The prompt-only fit changed the operating margin on predicted responses. It used bounded shifts for perspective, reference words and length. The unchanged neural teachers were verified against their earlier hashes. GRADTEX and BEEMO development flags stayed fixed. Response flags reached only 10/609 in development. The response target of 3.5–4.0% was missed. The ablation gained 57 net generated detections while adding two BEEMO false alerts. Generated recall remained 24 detections short. No post-benchmark adjustment was made to that rule.',''])
table('Assisted severity',['Engine','Exact light or moderate','Eligible','Accuracy'],[
    [name,q['k'],q['n'],f"{q['rate']:.2%}"] for name,m in zip(['3.2','3.3b','3.4'],old+[run])
    for q in [m['matrix']['strict']['Assisted']['eligible']['exact']]])
parts.extend(['A conditional classifier distinguishes generation from editing after an alert. Only then does the severity rule use calibrated token mean and a Huber distance head. The lower boundary was selected on paired development data. The benchmark has no distinct heavy label. A 75% change boundary is an explicit research convention. Heavy calls on moderate examples count as exact misses.',''])
table('Live examples',['Case','3.2','3.3b','3.4','3.4 operating score'],[
    [name,*[m['screens'][i]['verdict'] for m in old+[run]],f"{run['screens'][i]['score']:.2%}"] for i,name in enumerate(
        ['Casual','Style imitation','Technical','Short plus URL','Short without URL'])])
parts.extend(['The first live text still received Human Written. It was not used for fitting. The three example gates overlap.',''])
def cohort(k):
    s=run['matrix']['strict'][k]['eligible']
    row=s['any_ai'] if s['any_ai']['n'] else s['fpr']
    return [k,row['n'],row['k'],f"{row['rate']:.2%}" if row['n'] else '—',s['review']['k']]
table('Unseen writing and generator slices',['Cohort','Eligible','Alerts','Alert rate','Reviews'],
    [cohort(k) for k in ['All human','Human revisions','OpenAssistant','Style human','First-person style humans',
    'First-person test humans','ESL/L2 essays','Generated','Light','Assisted','Style']+
    [k for k in run['matrix']['strict'] if k.startswith('Informal ')]])
parts.extend(['First-person means at least two occurrences of I, me or my. These are text-level holdouts. Missing author IDs limit writer-level conclusions. A low false-alert count cannot establish zero overfitting.','',
    '## Training and limitations','',
    'The implementation follows the source–revision alignment idea in [MixDetect](https://arxiv.org/abs/2609.32625) with an independent local architecture. The token labels come from minimal edit paths over words and punctuation. Insertions and replacements receive one. All unchanged and human-only tokens receive zero, including 789 Re3 human revisions and 1,111 BEEMO human answers. Deletions affect document distance. Human corrections to generated BEEMO drafts are not valid human-source AI edit pairs and were excluded.','',
    'The pool contains 10,018 aligned GRADTEX edits and 99 Qwen mirrors. The informal training pool spans Mistral, Gemma and Qwen. These are the available families, not new frontier-model data. A family-grouped selection partition was excluded from gradient updates. All original 3.3 neural weights stayed fixed. The new classifier uses contextual token vectors with overlapping 16-word spans and a soft weighting of the top five spans. No extent feature enters the alert threshold.','',
    f"Across the internal selection split, token average precision was {train['history'][train['selected']-1]['token_ap']:.3f} at epoch {train['selected']}. This is not independent generalization evidence because the frozen encoder previously saw training families.",'',
    'The local model still misses subtle edits and makes false accusations on some human writing. One fewer BEEMO alert would be needed to reach the new ceiling. The evidence supports keeping the 3.3 editing signal as a comparator in any future evaluation. Test localized detection and extent labeling separately on fresh, author-disjoint data before making reliability claims.','',
    '## Reliability decision','',
    'Do not make this local detector the sole judge of a draft. In the held-out informal-edit group, GPT-5.4-mini was detected only 27/158 times (17.09%), compared with 166/182 (91.21%) for Qwen3.5-27B. The 88.40% style-challenge recall masks this failure. These are dataset-specific comparisons and the prompts and sources may differ. Prioritize naturally written human answers and author-isolated edits across generator families over any further global threshold change. Keep generation and extent separate. Evaluate the prior editing detector against the token head on the same fresh pairs before replacing it.','',
    'The [separate Quick scan check](../eval/results/v34-browser.json) verified every pasted input before scoring. Offline, 7/10 human cases were cleared and 3/10 were flagged. All 10 generated cases and 9/10 assisted cases received a positive. The first browser harness failed to accept the replace-document confirmation and its repeated scores were discarded. The corrected check validates a cleared editor, exact input and score variation. The deployed site passed offline reload at four viewport sizes. This does not constitute 28/28 neural browser sign-off.','',
    '## Reproduction','',
    'The private research checkout uses the [3.3 dependencies and terms](V3_3_LOCAL.md) and the [model notices](V3_1_MODEL_LICENSE.md). The repository excludes checkpoints, documents, the private word map and caches. With those dependencies available, run the stages below in a fresh output directory. The audit returns exit 1 for failed quality gates.','',
    '~~~powershell','python scripts/sg34_diagnose.py','python scripts/sg34_prompt.py','python -m eval.v34_prompt',
    'python scripts/sg34_data.py','python scripts/sg34_encode.py fit','python scripts/sg34_train.py fit',
    'python scripts/sg34_fit.py','python scripts/sg34_encode.py audit','python scripts/sg34_train.py audit','python -m eval.v34_audit',
    'python scripts/sg34_report.py','~~~'])
(ROOT/'docs/V3_4_AUDIT.md').write_text('\n'.join(parts)+'\n',encoding='utf8',newline='\n')
x=np.load(PRE/'screens.npz')
tok=np.load(WORK/'screens.token.npz')
v=tok['heat0']
raw=[float(x[k][0,0]) for k in ('adapt','base','fake')]
s=x['small'][0]
words=tokenize(read(BASE/'screens.json')[0]['text'])
assert len(v)==len(words)
heat=''.join(f'<mark title="{p:.1%}" style="background:rgba(237,149,44,{p:.3f})">{html.escape(t.group())}</mark> ' for t,p in zip(words,v))
(WORK/'casual.html').write_text('<!doctype html><meta charset="utf-8"><title>SpyGlass · Private S01</title><main style="max-width:720px;margin:3rem auto;font:19px/1.9 Georgia"><h2>Casual example 1</h2>Hover for the token score. Darker amber indicates higher model evidence.<p>'+heat+'</p></main>',encoding='utf8')
diag=ROOT/'docs/V3_4_DIAGNOSIS.md'
base=diag.read_text(encoding='utf8').split('## Casual example 1')[0].rstrip()
blocks='▁▂▃▄▅▆▇█'
extra=['','## Casual example 1','',
       f"Raw logits were {raw[0]:.6f} for Desklib-SG31, {raw[1]:.6f} for base Desklib and {raw[2]:.6f} for Fakespot. SG-3C four-way logits in human, light, moderate and generated order were "+', '.join(f'{n:.6f}' for n in s[1:5])+'.','',
       f"Token detector logit {tok['values'][0,0]:.6f}. Mean edit score {v.mean():.2%}. The anonymized map below shows each token in order, in eight equal bins from ▁ (low) to █ (high). The labeled map is private in data/sg34/casual.html.",'','~~~']
for i in range(0,len(v),60):extra.append(f'{i+1:03} '+''.join(blocks[min(7,int(p*8))] for p in v[i:i+60]))
diag.write_text(base+'\n'+'\n'.join(extra+['~~~'])+'\n',encoding='utf8',newline='\n')
