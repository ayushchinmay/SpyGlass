"""One bounded low-rank pass on human/AI pairs and independent experience replay."""
from collections import Counter, defaultdict
import json
import math
import time

import numpy as np
import torch
import torch.nn.functional as F
from safetensors.torch import load_file, save_file
from sklearn.metrics import roc_auc_score

from sg31_desklib_model import ADAPTER, encode, padded, predict, sha


def units(data, tokenizer, seed):
    """Match same-group examples within batches, then bucket by crop length."""
    rng = np.random.default_rng(seed)
    ids = list(encode(tokenizer, [r["text"] for r in data]))
    if not all(ids):
        raise ValueError("Empty training passage after cleaning")
    groups = defaultdict(list)
    for i,row in enumerate(data):
        groups[row["group"]].append(i)
    pairs, leftovers = [], []
    for examples in groups.values():
        human = [i for i in examples if data[i]["level"] == 0]
        positive = [i for i in examples if data[i]["level"] > 0]
        rng.shuffle(human)
        rng.shuffle(positive)
        while human and positive:
            pairs.append((human.pop(), positive.pop(), True))
        leftovers.extend(human + positive)
    rng.shuffle(leftovers)
    leftovers.sort(key=lambda i:len(ids[i]))
    for i in range(0,len(leftovers),2):
        pairs.append((leftovers[i],leftovers[i+1] if i+1<len(leftovers) else None,False))
    crops = []
    for a,b,paired in pairs:
        # Both members of a long matched pair see the same end.
        use_tail = rng.random() < .5
        examples = []
        for j in (a,b):
            if j is None:
                continue
            tokens = ids[j][-510:] if use_tail else ids[j][:510]
            examples.append(([1,*tokens,2], data[j]["level"]))
        crops.append((examples, paired))
    rng.shuffle(crops)
    crops.sort(key=lambda pair:max(len(x[0]) for x in pair[0]))
    batches = []
    for i in range(0,len(crops),4):
        batch = crops[i:i+4]
        # Single leftover, if any, follows all complete pairs.
        batches.append(sorted(batch, key=lambda pair:-len(pair[0])))
    rng.shuffle(batches)
    return batches


def objective(model, batch, bf16):
    rows = [row for examples,_ in batch for row in examples]
    x,m = padded([tokens for tokens,_ in rows], "cuda")
    level = torch.tensor([level for _,level in rows],device="cuda")
    logit = model(x,m,bf16=bf16)
    # Binary targets with symmetric 0.20 label smoothing. Give human negatives
    # extra mass and temper the influence of uncertain light-edit supervision.
    target = .1 + .8 * (level>0).float()
    weight = torch.where(level==0,1.20,torch.where(level==1,.80,1.))
    base = F.binary_cross_entropy_with_logits(logit,target,weight=weight)
    selected = [2*i for i,(_,paired) in enumerate(batch) if paired]
    if not selected:
        return base
    source = torch.tensor(selected,device="cuda")
    margin = F.softplus(1.5 + logit[source] - logit[source+1]).mean()
    return base + .12 * margin


def evaluate(data, preds):
    labels = np.asarray([r["level"]>0 for r in data])
    score = np.asarray([r["score"] for r in preds])
    return dict(auc=float(roc_auc_score(labels,score)), human_fpr=float((score[~labels]>=.5).mean()),
                recall=float((score[labels]>=.5).mean()), n=len(data))


def train(api, resume):
    train_path, valid_path = api.DATA / "train.jsonl", api.DATA / "valid.jsonl"
    train_data, valid_data = api.rows(train_path), api.rows(valid_path)
    if {r["group"] for r in train_data} & {r["group"] for r in valid_data}:
        raise ValueError("Training/validation groups overlap")
    recovery = api.OUT / "resume.pt"
    if recovery.exists() != resume:
        raise ValueError("Existing checkpoint requires resume")
    lineage = dict(train=sha(train_path),valid=sha(valid_path),base=ADAPTER["base_sha256"],seed=api.SEED,
                   recipe=sha(__file__),model_code=sha(api.ROOT / "scripts/sg31_desklib_model.py"),
                   clean=sha(api.ROOT / "scripts/sg3_clean.py"))
    model, tok = api.load_detector(api.BASE, device="cuda", training=True)
    model.eval()
    pilot = json.loads((api.OUT / "pilot.json").read_text())
    base_valid = predict(model,tok,[r["text"] for r in valid_data],16,bf16=False)
    baseline = evaluate(valid_data, base_valid)
    print("FP32 base validation",baseline,flush=True)
    trainable = [p for p in model.parameters() if p.requires_grad]
    print("Trainable",sum(p.numel() for p in trainable),"of",sum(p.numel() for p in model.parameters()),flush=True)
    from sg31_desklib_model import LoRA
    for sub in model.modules():
        if isinstance(sub,LoRA):
            sub.dropout.train()
    batches = units(train_data, tok, api.SEED)
    pair_count = sum(p for batch in batches for _,p in batch)
    print("Microbatches",len(batches),"pairs",pair_count,
          "classes",dict(Counter(r["level"] for r in train_data)),flush=True)
    groups = [batches[i:i+4] for i in range(0,len(batches),4)]
    optim = torch.optim.AdamW([{"params":[p for n,p in model.named_parameters() if p.requires_grad and not n.startswith("residual.")],
                                "lr":8e-5},{"params":model.residual.parameters(),"lr":2e-5}],weight_decay=.01,fused=True)
    def decay(i):
        frac = (i+1)/max(1,len(groups))
        return min(1.,frac/.08) if frac<.08 else .15 + .85*(.5 + .5*math.cos(math.pi*(frac-.08)/.92))
    schedule = torch.optim.lr_scheduler.LambdaLR(optim,decay)
    start, logs = 0,[]
    if resume:
        saved = torch.load(recovery, map_location="cpu", weights_only=True)
        if saved["lineage"] != lineage:
            raise RuntimeError("Recovery data mismatch")
        model.apply_adapter(saved["params"])
        optim.load_state_dict(saved["optim"])
        schedule.load_state_dict(saved["schedule"])
        torch.cuda.set_rng_state(saved["cuda_rng"])
        start, logs = saved["step"],saved["logs"]
    t0 = time.perf_counter()
    bf16 = torch.cuda.is_bf16_supported()
    for step, subgroups in enumerate(groups[start:],start+1):
        optim.zero_grad(set_to_none=True)
        total = torch.zeros((),device="cuda")
        for batch in subgroups:
            loss = objective(model,batch,bf16)/len(subgroups)
            loss.backward()
            total += loss.detach()
        grad = torch.nn.utils.clip_grad_norm_(trainable,1.,error_if_nonfinite=True)
        optim.step()
        schedule.step()
        if step in (1,5) or step%10==0 or step==len(groups):
            stat = dict(step=step,steps=len(groups),loss=round(total.item(),5),grad=round(grad.item(),3),
                        seconds=round(time.perf_counter()-t0,2),**api.budget())
            print(stat,flush=True)
            logs.append(stat)
            tmp = recovery.with_suffix(".tmp")
            torch.save(dict(lineage=lineage,step=step,params=model.adapter_state(),optim=optim.state_dict(),
                            schedule=schedule.state_dict(),cuda_rng=torch.cuda.get_rng_state(),logs=logs),tmp)
            tmp.replace(recovery)
    model.eval()
    weights = api.OUT / "adapter.safetensors"
    tmp = weights.with_suffix(".tmp")
    params = model.adapter_state()
    save_file(params,tmp, metadata=dict(train=lineage["train"],base=lineage["base"]))
    restored = load_file(tmp)
    if restored.keys()!=params.keys() or any(not torch.equal(restored[k], p) for k,p in params.items()):
        raise RuntimeError("Adapter did not round-trip exactly")
    model.apply_adapter(restored)
    del restored,params
    tmp.replace(weights)
    drift = api.pilot(model,tok,valid_data,16)
    settings = dict(**ADAPTER,sha256=sha(weights),bf16_ok=bool(pilot["bf16_ok"] and drift["bf16_ok"]),
                    precision_validation=drift,training=lineage)
    api.write(api.OUT / "config.json",settings)
    api.score(model,tok,valid_path,"valid",valid_data,16,False)
    with (api.OUT / "valid.jsonl").open(encoding="utf8") as f:
        result = evaluate(valid_data,list(map(json.loads,f)))
    print("FP32 adapted validation",result,flush=True)
    api.write(api.OUT / "training.json",dict(before=baseline,after=result,stats=logs,
              trainable=sum(p.numel() for p in trainable), pairs=pair_count, steps=len(groups),
              smoothing=.2, max_lr=8e-5, residual_lr=2e-5, warmup=.08, bf16_training=bf16,
              adapter_sha256=sha(weights), torch=str(torch.__version__)))
