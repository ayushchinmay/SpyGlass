"""Pinned, local-only Apache-2.0 Fakespot inference with resumable per-split results."""
import hashlib,json,sys,time
from pathlib import Path
import sg31_desklib as env
from sg3_clean import clean
from transformers import RobertaForSequenceClassification
from tokenizers import Tokenizer

torch=env.torch
FILES=env.DATA/'fakespot'
REV='f9cdb14d1f8b105f597d80fa7b56f20c6ea0e9db'
PINS={'model.safetensors':'adc87ded15a8fbea26dec51a747adfd59ad1e9021073287e7e5e29209564e56c',
      'config.json':'cfc0f1a55ef60f93db504a9a9d97fc392330d819e21772f55f50b74b7f7d8a25',
      'tokenizer.json':'ebea7a057f31d0c355148f865d22538337d0209d3abf1b21a0336879bf927308',
      'README.md':'819ab22b5626d59e59279c0017d51e881bd273b9cb357e177eef0096caa7faa5'}


def load(device):
    for name,expected in PINS.items():
        if env.sha(FILES/name)!=expected:raise ValueError('Changed secondary file '+name)
    if 'license: apache-2.0' not in (FILES/'README.md').read_text(encoding='utf8'):raise ValueError('Missing Apache notice')
    tok=Tokenizer.from_file(str(FILES/'tokenizer.json'))
    tok.no_truncation()
    tok.no_padding()
    model,info=RobertaForSequenceClassification.from_pretrained(str(FILES),local_files_only=True,
                        use_safetensors=True,output_loading_info=True)
    if any(info.get(k) for k in ['missing_keys','mismatched_keys','error_msgs']):raise ValueError(info)
    if model.config.id2label!={0:'Human',1:'AI'}:raise ValueError('Unexpected labels')
    return model.to(device).eval(),tok


@torch.inference_mode()
def predict(model,tok,texts,start=0,batch=32):
    device=next(model.parameters()).device
    encoded=tok.encode_batch([clean(t) for t in texts],add_special_tokens=False)
    work=[]
    for i,row in enumerate(encoded):
        ids=row.ids
        work.append((i,[0,*ids[:510],2]))
        if len(ids)>510:work.append((i,[0,*ids[-510:],2]))
    work.sort(key=lambda item:len(item[1]))
    collector=[[] for _ in texts]
    for j in range(0,len(work),batch):
        examples=work[j:j+batch]
        length=max(len(r) for _,r in examples)
        ids=torch.tensor([r+[1]*(length-len(r)) for _,r in examples],device=device)
        mask=torch.arange(length,device=device)[None,:]<torch.tensor([len(r) for _,r in examples],device=device)[:,None]
        logits=model(input_ids=ids,attention_mask=mask.long()).logits.float()
        for (i,_),margin in zip(examples,(logits[:,1]-logits[:,0]).tolist(),strict=True):
            collector[i].append(margin)
    return [dict(index=i+start,text_sha256=hashlib.sha256(text.encode()).hexdigest(),
                 logit=sum(collector[i])/len(collector[i]) if len(encoded[i].ids) else 0.,
                 omitted=max(0,len(encoded[i].ids)-1020)) for i,text in enumerate(texts)]


def score(name,model,tok):
    if name not in ('valid','tune','cal','test','screens','style','blind'): raise ValueError(name)
    path=env.SG3/'blind.json' if name=='blind' else env.default_path(name)
    data=env.rows(path)
    tag=env.sha(path)+'-'+env.sha(Path(__file__))[:18]
    location=FILES/'cache'/tag
    location.mkdir(parents=True,exist_ok=True)
    t=time.monotonic()
    out=FILES/(name+'.jsonl')
    with out.with_suffix('.tmp').open('w',encoding='utf8',newline='\n') as h:
        for start in range(0,len(data),768):
            target=location/f'{start}.json'
            texts=[r['text'] for r in data[start:start+768]]
            if not target.exists():
                env.write(target,predict(model,tok,texts,start))
            batch=json.loads(target.read_text())
            for j,(text,p) in enumerate(zip(texts,batch,strict=True)):
                if p['index']!=start+j or hashlib.sha256(text.encode()).hexdigest()!=p['text_sha256']:raise ValueError('Cache mismatch')
                h.write(json.dumps(p,allow_nan=False)+'\n')
            check=env.budget()
            if not start%3072 or start+len(texts)==len(data):
                print(name,start+len(texts),len(data),round(time.monotonic()-t,2),check,flush=True)
    out.with_suffix('.tmp').replace(out)
    env.write(out.with_suffix('.meta.json'),dict(revision=REV,pins=PINS,source=env.sha(path),sha256=env.sha(out),
        rows=len(data),seconds=time.monotonic()-t,dtype='FP32',preprocessing='clean-v1',**check))


if __name__=='__main__':
    env.gpu()
    model,tok=load('cuda')
    for name in sys.argv[1:]:
        score(name,model,tok)
