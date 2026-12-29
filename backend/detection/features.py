"""Shared, versioned transforms for training, serving and the profile fingerprint."""
import collections
import math
import re

import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer

WORD = re.compile(r"[^\W_]+(?:[’'][^\W_]+)*")
# Preserve all original offsets. A paragraph break is always a boundary.
BOUNDARY = re.compile(r"(?:[.!?]+[\"'’”\)\]]*(?=\s|$)|\r?\n+)")
ABBREV = re.compile(r"(?:\b(?:Mr|Mrs|Ms|Dr|Prof|St|Jr|Sr|vs|etc|e\.g|i\.e)|(?:\b[A-Z]\.)+[A-Z])\.$",re.I)
FUNCTION = ("the","a","an","and","or","but","if","that","to","of","in","on","for","by","with",
            "as","at","from","this","it","i","we","you","they","is","was","be","have","not","can")
PUNCT = (",",":",";","?","!","-","—","(","\n",'"')
NAMES = ["word length","word length SD","lexical diversity","sentence length","sentence SD",
         "short words","long words","numeric words","contractions","capitals","repeated openings",
         "clauses","repeated bigrams","short sentences"] + list(PUNCT) + list(FUNCTION)
assert len(NAMES)==54

def spans(text):
    start=0
    for m in BOUNDARY.finditer(text):
        end=m.end()
        if m.group()=="." and end<len(text) and text[end] not in "\r\n" and ABBREV.search(text[max(0,end-10):end]):
            continue
        s=text[start:end]
        left = start + len(s)-len(s.lstrip())
        right = start + len(s.rstrip())
        if right>left: yield left,right
        start=end
    if text[start:].strip(): yield len(text)-len(text[start:].lstrip()),len(text.rstrip())

def mean_sd(seq):
    if not seq: return 0.,0.
    mu=sum(seq)/len(seq)
    return mu, math.sqrt(max(0.,sum(v*v for v in seq)/len(seq)-mu*mu))

def fingerprint(text):
    sentences = [WORD.findall(text[a:b]) for a,b in spans(text)]
    lengths=[len(s) for s in sentences if s]
    starts=[s[0].lower() for s in sentences if s]
    seq=[w for s in sentences for w in s]
    tokens=[w.lower() for w in seq]
    n=max(1,len(seq))
    m=max(1,len(lengths))
    counts=collections.Counter(tokens)
    sizes=list(map(len,tokens))
    feats=[*mean_sd(sizes),len(counts)/n,*mean_sd(lengths),
           sum(v<=3 for v in sizes)/n,sum(v>=8 for v in sizes)/n,
           sum(t.isdigit() for t in seq)/n,sum("'" in t or "’" in t for t in seq)/n,
           sum(t[0].isupper() for t in seq)/n,1-len(set(starts))/m,
           (text.count(",")+text.count(";")+text.count(":"))/m,
           1-len(set(zip(tokens,tokens[1:])))/max(1,n-1),
           sum(v<10 for v in lengths)/m]
    return feats + [text.count(p)/n for p in PUNCT] + [counts[w]/n for w in FUNCTION]

def vectorizer(name):
    kwargs=dict(n_features=2**18, dtype=np.float32, norm="l2", alternate_sign=True)
    if name=="words":
        return HashingVectorizer(token_pattern=r"(?u)\b\w+\b|[^\w\s]",ngram_range=(1,2),**kwargs)
    # Word affixes and local punctuation in their real context.
    return HashingVectorizer(analyzer="char",ngram_range=(4,4),lowercase=False,**kwargs)

def histogram(text):
    lengths=[len(WORD.findall(text[a:b])) for a,b in spans(text)]
    bins=[0]*5
    for n in lengths:
        if n: bins[min(n//10,4)]+=1
    return [i/max(sum(bins),1) for i in bins]
