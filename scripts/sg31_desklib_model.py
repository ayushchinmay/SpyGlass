"""Offline Desklib reference and local adapter. No hub access or remote model code."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import torch
from torch import nn
from safetensors.torch import load_file
from tokenizers import Tokenizer
from transformers import DebertaV2Config, DebertaV2Model

if __package__:
    from .sg3_clean import clean
else:
    from sg3_clean import clean

REVISION = "5fdea974cd4287c61674951ec78803aa274e2fb7"
PINS = {
    "model.safetensors":"c024a1704c65f5a4bffeda58745c58fc0ed67d6ca07b158b068a257238815265",
    "config.json":"a9512ad54a256ca2e26bb16336cfcaa7c93d071a8667c659044003ef3973a9e2",
    "tokenizer.json":"5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964",
}
ADAPTER = dict(version="Desklib-SG31", revision=REVISION, base_sha256=PINS["model.safetensors"],
               rank=8, alpha=16, layers=list(range(16,24)), projections=["query_proj","value_proj"],
               max_length=512, aggregation="edges-mean-logit", preprocessing="clean-v1",
               license="CC BY-NC 4.0", usage="Local research only")


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class LoRA(nn.Module):
    def __init__(self, layer):
        super().__init__()
        self.layer = layer
        self.down = nn.Linear(layer.in_features, ADAPTER["rank"], bias=False)
        self.up = nn.Linear(ADAPTER["rank"], layer.out_features, bias=False)
        nn.init.zeros_(self.up.weight)
        self.dropout = nn.Dropout(.05)
        self.scale = ADAPTER["alpha"]/ADAPTER["rank"]

    def forward(self, x):
        return self.layer(x) + self.scale*self.up(self.down(self.dropout(x)))


class Detector(nn.Module):
    def __init__(self, folder):
        super().__init__()
        config = DebertaV2Config.from_dict(json.loads((folder / "config.json").read_text()))
        # Allocate the exact architecture, then bind every parameter from the pinned
        # safetensors file. No transformers.from_pretrained() resolution is required.
        self.model = DebertaV2Model(config)
        self.classifier = nn.Linear(config.hidden_size, 1)
        self.load_state_dict(load_file(folder / "model.safetensors"), strict=True, assign=True)
        self.requires_grad_(False)
        self.residual = None

    def adapt(self):
        if self.residual is not None:
            raise ValueError("Double adapter application")
        for i in ADAPTER["layers"]:
            att = self.model.encoder.layer[i].attention.self
            for attr in ADAPTER["projections"]:
                setattr(att, attr, LoRA(getattr(att, attr)))
        self.residual = nn.Linear(self.classifier.in_features, 1)
        nn.init.zeros_(self.residual.weight)
        nn.init.zeros_(self.residual.bias)

    def adapter_state(self):
        return {name:p.detach().cpu().contiguous() for name,p in self.named_parameters() if p.requires_grad}

    @torch.no_grad()
    def apply_adapter(self, params):
        trainable = {name:p for name,p in self.named_parameters() if p.requires_grad}
        if not trainable or trainable.keys() != params.keys():
            raise ValueError("Unexpected adapter parameters")
        for name, p in trainable.items():
            if p.shape != params[name].shape or not torch.isfinite(params[name]).all():
                raise ValueError(f"Invalid tensor {name}")
            p.copy_(params[name])

    def forward(self, input_ids, attention_mask, bf16=False):
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=bf16):
            h = self.model(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        # This is the upstream masked-mean representation including CLS and SEP.
        mask = attention_mask.unsqueeze(-1).float()
        mean = (h.float() * mask).sum(1)/mask.sum(1).clamp_min(1)
        out = self.classifier(mean)
        if self.residual is not None:
            out = out + self.residual(mean)
        return out.squeeze(-1)


def load_detector(base_dir, adapter_dir=None, device="cpu", *, training=False):
    base = Path(base_dir)
    for name, digest in PINS.items():
        if sha(base / name) != digest:
            raise RuntimeError("Unexpected Desklib file: " + name)
    tok = Tokenizer.from_file(str(base / "tokenizer.json"))
    tok.no_padding()
    tok.no_truncation()
    if [tok.token_to_id(s) for s in ("[PAD]", "[CLS]", "[SEP]")] != [0,1,2]:
        raise ValueError("Tokenizer special token mismatch")
    model = Detector(base)
    if training or adapter_dir is not None:
        model.adapt()
    if adapter_dir is not None:
        folder = Path(adapter_dir)
        config = json.loads((folder / "config.json").read_text())
        path = folder / "adapter.safetensors"
        if any(config.get(k) != v for k,v in ADAPTER.items()) or sha(path) != config["sha256"]:
            raise ValueError("Adapter manifest mismatch")
        model.apply_adapter(load_file(path))
    model.to(device).eval()
    if training:
        # Frozen backbone dropout stays disabled. Only adapter dropout is active.
        for module in model.modules():
            if isinstance(module, LoRA):
                module.dropout.train()
    else:
        model.requires_grad_(False)
    return model, tok


def encode(tokenizer, texts):
    for item in tokenizer.encode_batch([clean(t) for t in texts], add_special_tokens=False):
        yield item.ids


def edge_windows(ids):
    yield [1, *ids[:510], 2]
    if len(ids) > 510:
        yield [1, *ids[-510:], 2]


def padded(batch, device):
    length = 32*math.ceil(max(map(len,batch))/32)
    x = torch.tensor([row + [0]*(length-len(row)) for row in batch], dtype=torch.long, device=device)
    sizes = torch.tensor(list(map(len,batch)), device=device)
    mask = torch.arange(length, device=device).unsqueeze(0) < sizes.unsqueeze(1)
    return x, mask.long()


@torch.inference_mode()
def predict(model, tokenizer, texts, batch_size=8, bf16=False, *, start=0):
    """Bounded first/last 510-token windows. Batch independently by length, restore source order."""
    if batch_size < 1:
        raise ValueError("Batch size must be positive")
    device = model.classifier.weight.device
    bf16 = bool(bf16 and device.type == "cuda")
    arrays, windows = [], []
    for i, ids in enumerate(encode(tokenizer, texts)):
        arrays.append(len(ids))
        windows.extend((i,row) for row in edge_windows(ids))
    windows.sort(key=lambda pair:len(pair[1]))
    out = [[] for _ in arrays]
    for j in range(0,len(windows),batch_size):
        batch = windows[j:j+batch_size]
        x, mask = padded([r for _,r in batch], device)
        logits = model(x, mask, bf16=bf16).tolist()
        for (index,_), logit in zip(batch, logits, strict=True):
            if not math.isfinite(logit):
                raise ValueError("Non-finite classifier output")
            out[index].append(logit)
    results = []
    for i, (tokens, logits) in enumerate(zip(arrays, out, strict=True)):
        # Masked-away input carries no evidence and receives a neutral logit.
        value = sum(logits)/len(logits) if tokens else 0.
        results.append(dict(index=start+i, score=1/(1+math.exp(-value)), logit=value,
                            tokens=tokens, windows=len(logits), omitted=max(0,tokens-1020),
                            text_sha256=hashlib.sha256(texts[i].encode("utf8")).hexdigest()))
    return results
