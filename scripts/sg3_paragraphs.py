"""FP32 reference for the refined model's optional paragraph extent path.

The full-document classifier logits, eligibility and verdict remain unchanged.
Use the same seeded 540-document browser suite and verify the per-run hashes.
"""
from collections import defaultdict
import json
import os
import re
import sys

os.environ['SG3_EXPERIMENT']='refined'
from sg3_model import DATA, ROOT, SOURCE, Paired, sha, torch, write_json
from sg3_score import windows
from safetensors.torch import load_file
import numpy as np
from scipy.special import expit
sys.path.insert(0,str(ROOT/'frontend'))


def paragraphs(text):
    start=0
    chunks=[]
    for end in [*(m.end() for m in re.finditer(r'\n\s*\n',text)),len(text)]:
        block=text[start:end].strip()
        if len(block.split())>=65:
            chunks.append((start,block))
            start=end
    if len(chunks)<2:
        return []
    return [s for _,s in chunks[:-1]]+[text[chunks[-1][0]:].strip()]


@torch.inference_mode()
def run():
    # Shared sampling function is pure and does not need Playwright here.
    from sg3_cases import cases
    from tokenizers import Tokenizer
    torch.set_num_threads(2)
    ckpt=DATA/'final.safetensors'
    model=Paired()
    model.load_state_dict(load_file(ckpt))
    model.eval()
    tok=Tokenizer.from_file(str(DATA/'export/tokenizer.json'))
    blocks=[]
    for item in cases(SOURCE):
        for block in paragraphs(item['text']):
            blocks.append((item['id'],len(block.split()),block))
    inputs, refs=[],[]
    for index,(_,_,block) in enumerate(blocks):
        token_ids=tok.encode(block,add_special_tokens=False).ids
        for ids,weight in windows(token_ids):
            inputs.append(ids)
            refs.append((index,weight))
    raw=np.zeros(len(blocks))
    for pos in range(0,len(inputs),16):
        x=torch.from_numpy(np.stack(inputs[pos:pos+16])).long()
        for (idx,w),logit in zip(refs[pos:pos+16],model(x,(x!=0).long())[:,0].tolist(),strict=True):
            raw[idx]+=w*logit
    numer=defaultdict(float)
    denom=defaultdict(int)
    for (key,count,_),logit in zip(blocks,raw,strict=True):
        numer[key]+=count*expit(logit)
        denom[key]+=count
    result=dict(checkpoint=sha(ckpt),test=sha(SOURCE/'test.jsonl'),blocks=len(blocks),
                intensity={str(k):float(numer[k]/denom[k]) for k in numer})
    write_json(DATA/'paragraphs.json',result)
    print('Scored',len(blocks),'blocks in',len(numer),'multi-block cases')


if __name__=='__main__':
    run()
