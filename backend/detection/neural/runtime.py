"""Lazy local safetensors loading and bounded residency for optional diagnostics."""
from collections import OrderedDict
from contextlib import contextmanager
import gc
import hashlib
import json
import math
import os
from pathlib import Path
from threading import RLock

from .catalog import SNAPSHOTS, model_root, present


_lock = RLock()
_cache = OrderedDict()
_torch = None


def tensor_lib():
    global _torch
    if _torch is None:
        os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                          HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")
        import torch
        torch.set_num_threads(max(1, min(16, int(os.getenv("SPYGLASS_THREADS", "4")))))
        _torch = torch
    return _torch


def _collect():
    gc.collect()
    if _torch is not None and _torch.cuda.is_initialized():
        _torch.cuda.empty_cache()
    if _torch is not None and _torch.backends.mps.is_available():
        _torch.mps.empty_cache()


def release():
    """Drop all references before a local rewrite server allocates memory."""
    with _lock:
        if _cache:
            _cache.clear()
            _collect()


def _choose_device(keys):
    choice = os.getenv("SPYGLASS_DEVICE", "cpu").lower()
    if choice not in ("cpu", "cuda", "mps", "auto"):
        raise ValueError("SPYGLASS_DEVICE must be cpu, auto, cuda or mps.")
    torch = tensor_lib()
    if choice in ("cuda", "auto") and torch.cuda.is_available():
        needed = sum(SNAPSHOTS[k].reserve_gib if k in SNAPSHOTS else 5.0 for k in keys)
        guard = max(1.0, float(os.getenv("SPYGLASS_RESERVE_GIB", "2")))
        if torch.cuda.mem_get_info()[0] / 2**30 < needed + guard:
            release()
        if torch.cuda.mem_get_info()[0] / 2**30 >= needed + guard:
            return "cuda"
    if choice in ("mps", "auto") and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def check_modernbert(folder: Path):
    """Reject the untrained base head and require recorded held-out validation."""
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    validation = json.loads((folder / "validation.json").read_text(encoding="utf-8"))
    if (config.get("model_type") != "modernbert"
            or "ModernBertForSequenceClassification" not in config.get("architectures", [])
            or config.get("id2label") != {"0": "human", "1": "ai"}):
        raise ValueError("Expected a trained ModernBERT classifier with labels human, ai.")
    if (not validation.get("dataset") or int(validation.get("n_human", 0)) < 200
            or int(validation.get("n_ai", 0)) < 200
            or not 0 <= float(validation.get("fpr", 1)) <= .05
            or not .5 < float(validation.get("auc", 0)) <= 1):
        raise ValueError("A ModernBERT validation record with supported metrics is required.")
    with (folder / "model.safetensors").open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != validation.get("sha256"):
            raise ValueError("ModernBERT weight digest differs from its validation record.")


def _custom_encoder(key, folder):
    """Recreate the two known heads locally. No hub-provided Python executes."""
    from safetensors.torch import load_file
    from transformers import DebertaV2Config, DebertaV2Model, RobertaConfig, RobertaModel
    torch = tensor_lib()
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    net = torch.nn.Module()
    if key == "desklib":
        encoder = DebertaV2Config.from_dict(config)
        net.model = DebertaV2Model(encoder)
        net.classifier = torch.nn.Linear(encoder.hidden_size, 1)
    else:
        encoder = RobertaConfig.from_dict(config["backbone_config"])
        net.transformer = RobertaModel(encoder)
        net.linear = torch.nn.Linear(encoder.hidden_size, config["embedding_size"])
    weights = load_file(str(folder / "model.safetensors"), device="cpu")
    net.load_state_dict(weights, strict=True, assign=True)
    return net


def _load(key, folder, device, quantized):
    from transformers import AutoModel, AutoModelForCausalLM, AutoModelForSequenceClassification, AutoTokenizer
    torch = tensor_lib()
    local = dict(trust_remote_code=False, local_files_only=True)
    if key == "modernbert":
        check_modernbert(folder)
    tokenizer = AutoTokenizer.from_pretrained(folder, use_fast=True, **local)
    if key in ("desklib", "luar"):
        net = _custom_encoder(key, folder)
    else:
        if key.startswith("smol-"):
            cls = AutoModelForCausalLM
        elif key == "style":
            cls = AutoModel
        else:
            cls = AutoModelForSequenceClassification
        net, info = cls.from_pretrained(folder, use_safetensors=True, output_loading_info=True, **local)
        if info["missing_keys"] or info["mismatched_keys"] or info["error_msgs"]:
            raise ValueError("Checkpoint and network differ. Refusing an untrained head.")
        if key == "editlens" and (net.config.model_type != "roberta" or net.config.num_labels < 2):
            raise ValueError("Expected an EditLens RoBERTa classification head.")
    net.eval()
    if quantized:
        net = torch.ao.quantization.quantize_dynamic(
            net.float(), {torch.nn.Linear}, dtype=torch.qint8, inplace=True)
    elif device == "cuda" and key not in ("desklib", "editlens", "modernbert"):
        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        net.to(device, dtype=dtype)
    else:
        net.to(device, dtype=torch.float32)
    return net, tokenizer


@contextmanager
def resident(*keys):
    """At most one active family. Only the two small causal LMs may coexist."""
    with _lock:
        for key in keys:
            if not present(key):
                raise FileNotFoundError(f"Missing local {key} files. Run the model setup command.")
        torch = tensor_lib()
        device = _choose_device(keys)
        # Classification thresholds are sensitive to activation quantization.
        quantized = (device == "cpu" and os.getenv("SPYGLASS_INT8") == "1"
                     and not any(k.startswith("smol-large-") for k in keys)
                     and not set(keys).intersection({"desklib", "editlens", "modernbert"}))
        folder = model_root()
        requests = [(folder / k, device, quantized) for k in keys]
        keep = set(requests)
        if keys == ("smol-base",):
            keep.add((folder / "smol-instruct", device, quantized))
        evicted = False
        for item in list(_cache):
            if item not in keep:
                del _cache[item]
                evicted = True
        if evicted:
            _collect()
        try:
            for key, request in zip(keys, requests):
                if request not in _cache:
                    _cache[request] = _load(key, *request)
                _cache.move_to_end(request)
            with torch.inference_mode():
                yield device, [_cache[k] for k in requests]
        except Exception:
            release()
            raise


def _chunks(tokenizer, text, width, device):
    rows = tokenizer(text, truncation=True, max_length=width, return_overflowing_tokens=True,
                     return_token_type_ids=False)
    for ids in rows["input_ids"]:
        x = tensor_lib().tensor([ids], dtype=tensor_lib().long, device=device)
        yield {"input_ids": x, "attention_mask": tensor_lib().ones_like(x)}


def classify(texts, key):
    scores = []
    with resident(key) as (device, models):
        net, tokenizer = models[0]
        width = 512
        if key == "modernbert":
            width = min(8192, net.config.max_position_embeddings, max(
                128, int(os.getenv("SPYGLASS_MODERNBERT_TOKENS", "1024"))))
        for text in texts:
            total = mass = 0
            for batch in _chunks(tokenizer, text, width, device):
                n = batch["input_ids"].size(1)
                if key == "desklib":
                    # With one unpadded input, every token participates in mean pooling.
                    hidden = net.model(**batch).last_hidden_state.mean(dim=1)
                    value = net.classifier(hidden).float().sigmoid().item()
                else:
                    p = net(**batch).logits[0].float().softmax(-1)
                    bucket = tensor_lib().linspace(0, 1, len(p), device=device)
                    value = p.dot(bucket).item()
                if not math.isfinite(value):
                    raise ValueError("Invalid classifier output.")
                total += n * min(1., max(0., value))
                mass += n
            scores.append(total / mass)
    return scores


def embed(texts: list[str], engine: str = "style") -> list[list[float]]:
    """One length-normalized vector per input, pooling every passage of long inputs."""
    if engine not in ("style", "luar"):
        raise ValueError("Unknown style encoder.")
    vectors = []
    with resident(engine) as (device, models):
        torch = tensor_lib()
        net, tokenizer = models[0]
        encoder = net if engine == "style" else net.transformer
        for text in texts:
            if not text.strip():
                raise ValueError("A blank sample cannot establish voice.")
            parts = []
            for batch in _chunks(tokenizer, text, 512, device):
                h = encoder(**batch, output_hidden_states=False).last_hidden_state
                parts.append(h[0].mean(dim=0))
            x = torch.stack(parts).float()
            if engine == "luar":
                weights = torch.softmax(x @ x.T / math.sqrt(x.size(-1)), dim=-1)
                vector = net.linear((weights @ x).amax(0).to(net.linear.weight.dtype)).float()
            else:
                vector = x.mean(0)
            if not torch.isfinite(vector).all() or vector.norm().item() < 1e-12:
                raise ValueError("Invalid style embedding.")
            vectors.append(torch.nn.functional.normalize(vector, dim=0).tolist())
    return vectors
