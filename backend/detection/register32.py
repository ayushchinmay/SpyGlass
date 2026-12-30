"""Optional register conditioning for 3.2. No word n-grams, IDs, domain labels or external metadata."""
import re
import numpy as np
from .teacher32 import WORDS,SPLIT

CUES=[
    r'you|yours?|yourself|yourselves',
    r'i|me|my|mine|myself',
    r'we|our|us|ours',
    r'they|them|he|she|his|her|their|him',
    r'can|should|could|must|need|try|recommend|consider|ensure',
    r'to|for|first|then|also|if|when|after|before|while|once',
    r'was|were|did|had|said|went|got|saw|told|came',
    r'is|are|am|do|does|have|has|be',
    r'this|these|that|those|it|its',
    r'the|a|an',
    r'and|but|or|as|so|yet|nor',
    r'in|of|on|with|at|from|by|about|into|over|under',
]
SETS=[set(s.split('|')) for s in CUES]
LIST=re.compile(r'(?m)^\s*(?:[0-9]{1,2}[.)]|[-*#])\s+')
ADDRESS=re.compile(r'^(?:[Yy]ou|[Tt]o|[Ii]f|[Hh]ere|[Tt]ry|[Tt]here|[Ss]ure|[Ff]irst)\b')


def context(text):
    words=WORDS.findall(text.lower())
    n=max(len(words),1)
    sent=[s.strip() for s in SPLIT.split(text) if s.strip()]
    m=max(1,len(sent))
    # Fixed function-word categories distinguish audience, perspective and tense.
    return ([sum(t in group for t in words)/n for group in SETS]+
            [min(3,len(LIST.findall(text))),sum(bool(ADDRESS.match(s)) for s in sent)/m,
             sum("'" in t or '’' in t for t in words)/n, sum(t.isdigit() for t in words)/n,
             sum(len(t)>7 for t in words)/n, min(12,text.count('\n'))/n,
             (text.count('"')+text.count('“'))/n,text.count('?')/n,text.count('!')/n,
             np.log1p(n),n/m])


def conditioned(a,b,small,texts):
    """Continuous offsets within the three register routes, with bounded leverage."""
    c=np.asarray([context(t) for t in texts])
    s=small[:,5:8]
    c=np.column_stack([c,s[:,2]-s[:,:2].max(axis=1),s[:,0]-s[:,1]])
    # Use fixed caps and fixed units, never target-batch standardization.
    caps=np.array([.15]*12+[3,1,.10,.12,.50,.09,.10,.04,.04,8,50,9,9])
    c=np.clip(c/caps,-1,1)*10
    return np.column_stack([a,c]),np.column_stack([b,c])
