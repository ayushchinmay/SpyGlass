"""Shared local training and FP32 inference primitives for SG-3.0-ONNX."""
from __future__ import annotations

import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/sg30"
REFINED = os.environ.get("SG3_EXPERIMENT") == "refined"
DATA = SOURCE / "refined" if REFINED else SOURCE
DATA.mkdir(exist_ok=True)
BASE = SOURCE / "base"
EXPORT = DATA / "export"
EXPORT.mkdir(exist_ok=True)
(DATA / "tmp").mkdir(exist_ok=True)
sys.path[:0] = [str(ROOT), str(SOURCE / "python")]
sys.dont_write_bytecode = True
os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", HF_HOME=str(DATA / "hf"),
                  TEMP=str(DATA / "tmp"), TMP=str(DATA / "tmp"), TORCH_HOME=str(DATA / "torch"),
                  RAYON_NUM_THREADS="6")

# Optional read-only CUDA wheel, without importing other libraries from that environment.
if "SG3_TORCH_SITE" in os.environ:
    spec = importlib.machinery.PathFinder.find_spec("torch", [os.environ["SG3_TORCH_SITE"]])
    torch = sys.modules["torch"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(torch)

import numpy as np
import psutil
import torch
from torch import nn
from transformers import DebertaV2Model, DebertaV2TokenizerFast

VERSION = "SG-3.0-ONNX"
REVISION = "4b419818330868dff6a60ad3e6b1c730f8b8c0c6"
REGISTERS = ("narrative_prose", "professional_writing", "prompt_response")
PINNED = {
    "config.json": "dec93c511390776d961b33e560ccbb8505f8bb11e04fc0428eac55f562231c04",
    "tokenizer_config.json": "3f3978e0c036f2c2588cac34a6047cbb0af0b0dc1814254e291028529805496d",
    "spm.model": "c679fbf93643d19aab7ee10c0b99e460bdbc02fedf34b92b05af343b4af586fd",
    "pytorch_model.bin": "e96369113d0ea430d5827a651182f3079438ef1191b608a312b893ce98052c0a",
}
GIB = 2**30
torch.set_num_threads(6)
torch.backends.cuda.matmul.allow_tf32 = False
torch.backends.cudnn.allow_tf32 = False


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf8")
    tmp.replace(path)


def verify():
    path = ROOT / "eval/results/v3-splits.json"
    manifest = json.loads(path.read_text())
    for name, expected in PINNED.items():
        if sha(BASE / name) != expected:
            raise ValueError(f"Unexpected Microsoft file {name}")
    for part in ("train", "fit", "cal", "test"):
        if sha(SOURCE / f"{part}.jsonl") != manifest["parts"][part]["sha256"]:
            raise ValueError(f"Split hash mismatch {part}")
    pairs = manifest["observed_key_intersections"]
    if len(pairs) != 6 or any(any(v.values()) for v in pairs.values()):
        raise ValueError("Unverified split isolation")
    print("Verified Microsoft revision", REVISION, "and split manifest", sha(path), flush=True)
    return sha(path)


def init_gpu():
    if not torch.cuda.is_available():
        raise RuntimeError("Training requires a CUDA installation")
    free, total = torch.cuda.mem_get_info()
    if free < 6*GIB:
        raise RuntimeError("Insufficient free GPU memory")
    torch.cuda.set_per_process_memory_fraction(min(10*GIB, free-2.5*GIB) / total)
    print("CUDA", torch.__version__, torch.cuda.get_device_name(), "free GiB", free/GIB, flush=True)
    return monitor(disk=True)


def monitor(disk=False):
    free = torch.cuda.mem_get_info()[0]/GIB
    peak = torch.cuda.max_memory_allocated()/GIB
    rss = psutil.Process().memory_info().rss/GIB
    if free < 2.5 or peak > 10 or rss > 16:
        raise RuntimeError(f"Memory budget exceeded: free={free} peak={peak} rss={rss}")
    info = dict(gpu_free=round(free, 2), gpu_peak=round(peak, 2), rss=round(rss, 2))
    if disk:
        # Count all SG3 data, including original partitions, conservatively.
        size = sum(p.stat().st_size for p in SOURCE.rglob("*") if p.is_file())/GIB
        if size > 10 or shutil.disk_usage(SOURCE).free < 5*GIB:
            raise RuntimeError("Disk budget exceeded")
        info["disk"] = round(size, 2)
    return info


def tokenizer():
    tok = DebertaV2TokenizerFast.from_pretrained(BASE, local_files_only=True)
    if (tok.pad_token_id, tok.cls_token_id, tok.sep_token_id) != (0, 1, 2):
        raise ValueError("Tokenizer special tokens changed")
    tok.backend_tokenizer.save(str(EXPORT / "tokenizer.json"))
    write_json(EXPORT / "tokenizer_config.json",
               dict(tokenizer_class="DebertaV2Tokenizer", do_lower_case=False, model_max_length=512,
                    cls_token="[CLS]", sep_token="[SEP]", unk_token="[UNK]", pad_token="[PAD]", mask_token="[MASK]"))
    return tok.backend_tokenizer


def rows(part):
    with (SOURCE / f"{part}.jsonl").open(encoding="utf8") as file:
        return [json.loads(line) for line in file]


def encode(tok, data):
    for i in range(0, len(data), 512):
        sub = tok.encode_batch([r["text"] for r in data[i:i+512]], add_special_tokens=False)
        for enc in sub:
            yield np.asarray(enc.ids, dtype=np.int32)


def window(ids):
    out = np.zeros(192, dtype=np.int32)
    out[0], out[len(ids)+1] = 1, 2
    out[1:len(ids)+1] = ids
    return out


class Paired(nn.Module):
    """A common CLS/content readout and three separately supervised linear heads."""
    def __init__(self):
        super().__init__()
        self.encoder, details = DebertaV2Model.from_pretrained(
            BASE, local_files_only=True, weights_only=True, output_loading_info=True)
        if details["missing_keys"] or details["mismatched_keys"]:
            raise ValueError(details)
        self.encoder.embeddings.word_embeddings.requires_grad_(False)
        self.pool = nn.Sequential(nn.LayerNorm(768), nn.Linear(768, 384), nn.GELU(), nn.Dropout(0.1))
        self.extent = nn.Linear(384, 1)
        self.classes = nn.Linear(384, 4)
        self.register = nn.Linear(384, 3)

    def forward(self, input_ids, attention_mask):
        h = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        weight = attention_mask.unsqueeze(-1).float()
        mean = (h * weight).sum(1) / weight.sum(1).clamp(min=1)
        readout = self.pool(torch.cat((h[:, 0], mean), dim=-1))
        return torch.cat((self.extent(readout), self.classes(readout), self.register(readout)), dim=-1).float()
