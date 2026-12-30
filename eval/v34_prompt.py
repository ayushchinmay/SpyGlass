"""Prompt-only ablation, prior Track B and other operating points fixed."""
import numpy as np
from eval.v33_audit import prior,verify,verify_freeze,offline,check,clean,conditioned,inputs,logits
from sg33_fit import adjusted,routing
from sg32_split import digest,lines
from sg34_prompt import WORK,PRE,LAST,ROOT,REPORT,read,sha,write,margin,operating
from sg33_bfit import apply_b,values_for


def verify_prompt():
    freeze=read(REPORT/'v34-prompt-fit.json')
    check(all(sha(ROOT/k)==h for k,h in freeze['lineage'].items()),'Prompt fit dependency')
    check(sha(WORK/'prompt.json')==freeze['model'],'Prompt policy')
    return read(WORK/'prompt.json')


def replay():
    verify_freeze()
    model=read(PRE/'model.json')
    old=verify('b')
    policy=verify_prompt()
    baseline=read(REPORT/'v33b-audit.json')
    result=dict(inputs={},fit=sha(REPORT/'v34-prompt-fit.json'))
    for name,src in prior.SOURCES.items():
        pin=baseline['inputs'][name]
        pred=LAST/('b/'+name+'.predictions.jsonl')
        check(sha(src)==pin['source'] and sha(pred)==pin['output'],'Baseline drift')
        print('Replaying',name,flush=True)
        rows=prior.frozen(name)
        before=list(lines(pred))
        a,b,r,s=inputs(name,rows)
        a,b=conditioned(a,b,s,[clean(row['text']) for row in rows])
        z=logits(model,a,b,r)
        z,_=apply_b(old,z[:,:2],values_for(name,rows))
        tier=routing(old,a,r)
        q=adjusted(old,z,a,r)-np.array(old['cut'])[tier]
        m=margin(policy,a,s,z,r,q)
        p=operating(m,z[:,0],.90)
        flags=np.array([[v['tracks'][k][2][0] in (1,2,3) for k in ('generation','editing','union')] for v in before])
        eligible=np.array([v['tracks']['union'][2][0]!=4 for v in before])
        check(np.array_equal((q[eligible]>=0),flags[eligible,:2]),'Baseline flags')
        check(np.all(m[r!=2]==q[r!=2,0]),'Cross-register drift')
        path=WORK/(name+'.prompt.npz')
        order=[digest(row['text']) for row in rows]
        check(order==[v['text_sha256'] for v in before],'Order')
        stable=np.array([[v['tracks'][k][2][j] for j in (1,2) for k in ('generation','editing')] for v in before])
        np.savez(path,a=a,r=r,z=z,tier=tier,s=s,m=m,p=p,stable=stable,order=order)
        result['inputs'][name]=dict(rows=len(rows),source=sha(src),cache=sha(path))
        if name!='test':continue
        # Use exactly the old eligibility, including removal of provisional inputs.
        prior.attach_paired(rows,name)
        groups={}
        def measure(g):
            idx=[i for i,row in enumerate(rows) if row['eligible'] and g(row)]
            prev=flags[idx,2]
            current=(p[idx]>=.55)|flags[idx,1]
            return dict(n=len(idx),before=int(prev.sum()),after=int(current.sum()),
                        new=int((~prev&current).sum()),lost=int((prev&~current).sum()))
        for key in ('GRADTEX human','BEEMO human','Prompt responses','Generated','Older GPT','Assisted','Light'):
            def select(row):
                typ=row['source']
                level=row['level']
                if key.endswith('human'):return level==0 and typ==key.split()[0]
                if key=='Prompt responses':return level==0 and row['register']=='prompt_response'
                if typ!='GRADTEX':return False
                if key=='Generated':return level==3
                if key=='Older GPT':return row['scenario'] in prior.OLD
                return level in (1,2) if key=='Assisted' else level==1
            d=measure(select)
            expected=baseline['models']['union']['matrix']['strict'][key]['eligible']
            check(d['n']==expected['n'] and d['before']==expected['fpr']['k']+expected['any_ai']['k'],'Cohort')
            print(key,d,flush=True)
            groups[key]=d
        result['groups']=groups
    write(REPORT/'v34-prompt-audit.json',result)


if __name__=='__main__':
    with offline():replay()
