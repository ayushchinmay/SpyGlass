"""Create exact word labels from training families. Pure generation is not an aligned edit."""
from collections import Counter,defaultdict
import re
import numpy as np
from rapidfuzz.distance import Levenshtein
from sg34_diagnose import WORK,REPORT,ROOT,BASE,LAST,PRE,lines,sha,read,write,digest
from sg3_clean import clean

TRAIN=BASE/'strict/train.jsonl'
TOKEN=re.compile(r"\w+(?:['’]\w+)*|[^\w\s]",re.UNICODE)
SPAN=16


def tokenize(text):
    return list(TOKEN.finditer(clean(text)))


def alignment(src,dst):
    """Do not label a retained neighbour as changed when a token is deleted."""
    target=np.zeros(len(dst),np.float32)
    if src is None:return target,0.
    ops=Levenshtein.editops(src,dst)
    for op in ops:
        if op.tag!='delete':target[op.dest_pos]=1.
    return target,len(ops)/max(len(src),len(dst),1)


def span_ends(words):
    # Each interval begins at a lexical word and contains 16 words plus punctuation.
    lexical=np.flatnonzero([w[0].isalnum() or w[0]=='_' for w in words])
    if len(lexical)<=SPAN:return np.array([[0,len(words)]],dtype=np.int32)
    start=lexical[:len(lexical)-SPAN+1].copy()
    start[0]=0
    return np.column_stack([start,np.r_[lexical[SPAN:],len(words)]]).astype(np.int32)


def training():
    prior=read(REPORT/'v33b-training.json')
    if sha(TRAIN)!=prior['source'] or sha(LAST/'b/extra.json')!=prior['pairs']['mirrors']:
        raise ValueError('Unverified training inputs')
    groups=defaultdict(list)
    for q in lines(TRAIN):groups[q['group']].append(q)
    mirrors=read(LAST/'b/extra.json')
    rows=[]
    def add(q,kind,parent=-1,family='human'):
        rows.append(dict(text=q['text'],cluster=q.get('cluster') or q['group'],kind=kind,parent=parent,family=family))
    for g,group in sorted(groups.items()):
        human=-1
        for q in group:
            if q['level']==0:
                human=len(rows)
                add(q,q['source'])
        for q in group:
            if q['source']=='GRADTEX' and q['level'] in (1,2):
                if human<0 or rows[human]['kind']!='GRADTEX':raise ValueError('Missing source')
                family=q['generator'].split('-')[0]
                kind='informal' if q['scenario']=='rewrite_style_informal' else 'light' if q['level']==1 else 'moderate'
                add(q,kind,human,family)
        if g in mirrors:
            if human<0:raise ValueError('Orphan mirror')
            add(dict(group=g,text=mirrors[g],cluster=rows[human]['cluster']),'mirror',human,'qwen')
    return rows


def prepare():
    if (WORK/'token-freeze.json').exists():raise RuntimeError('Frozen')
    rows=training()
    kinds=Counter(q['kind'] for q in rows)
    assert kinds['light']==4552 and kinds['informal']+kinds['moderate']==5466
    summary=dict(rows=len(rows),counts=kinds,casual=Counter(q['family'] for q in rows if q['kind'] in ('mirror','informal')),
                 source=sha(TRAIN),mirrors=sha(LAST/'b/extra.json'),order=digest(repr([digest(q['text']) for q in rows])))
    write(REPORT/'v34-training-data.json',summary)
    print(summary)


if __name__=='__main__':prepare()
