"""Optional offline diagnostics. Importing this module never imports a model framework."""
from importlib.util import find_spec
import math

from .catalog import ENGINES, SNAPSHOTS, model_root, present
from .metrics import metrics
from .runtime import classify, embed, release

__all__ = ["status", "evaluate", "embed", "release"]


def status():
    available = all(find_spec(p) is not None for p in ("torch", "transformers", "safetensors"))
    rows = []
    for key, item in ENGINES.items():
        ready = all(present(k) for k in item.files)
        mb = sum(SNAPSHOTS[k].size for k in item.files if k in SNAPSHOTS) / 1e6
        if key == "modernbert" and ready:
            mb = (model_root() / key / "model.safetensors").stat().st_size / 1e6
        description = item.description
        if not available:
            description += " · Install requirements-neural.txt"
        rows.append(dict(id=key, name=item.name, installed=ready and available, description=description,
                         license=item.license, size_mb=round(mb, 2)))
    return rows


def _reason(exc):
    # Do not expose request text, drive paths, exceptions from native kernels or secrets.
    if isinstance(exc, ImportError):
        return "Neural dependencies unavailable. Install requirements-neural.txt."
    if isinstance(exc, FileNotFoundError):
        return "Local model files missing. Run the separate setup command."
    if isinstance(exc, MemoryError) or "out of memory" in str(exc).lower():
        return "Memory limit reached. Retry a shorter scan on CPU."
    return f"Local inference failed ({type(exc).__name__}). Check the model files and runtime."


def evaluate(texts: list[str], engines: list[str]):
    """One diagnostic per engine. Never count a model failure as a neutral vote."""
    requested = list(dict.fromkeys(engines))
    shared = None
    for key in requested:
        model = ENGINES.get(key)
        row = dict(id=key, name=model.name if model else key)
        try:
            if not model:
                error = "Unknown engine."
            elif not texts or any(not t.strip() for t in texts):
                error = "Nothing to score in this passage."
            elif key in ("style", "luar"):
                error = "Style comparison requires a profile with verified human samples."
            elif key == "binoculars17":
                z, ratios, tokens = metrics(texts, pair=True, large=True)
                yield {**row, "values": [1 / (1 + r) for r in ratios], "raw": ratios,
                       "tokens": tokens, "curvatures": z,
                       "detail": "SmolLM2 1.7B · 1 / (1 + loss ratio). Lower raw ratios suggest greater "
                                 "predictability. Curvature is a separate base-model diagnostic. "
                                 "Neither measure is calibrated for authorship."}
                continue
            elif key in ("fastdetect", "binoculars"):
                pair = "binoculars" in requested and present("smol-instruct")
                if key == "binoculars" and not pair:
                    raise FileNotFoundError()
                if shared is None:
                    try:
                        shared = metrics(texts, pair)
                    except Exception:
                        # Preserve independent base-only diagnostics if the paired LM fails.
                        if not pair or key != "fastdetect":
                            raise
                        shared = metrics(texts)
                z, ratios, tokens = shared
                if key == "fastdetect":
                    raw = z
                    bounded = [0.5 * (1 + math.erf(v / math.sqrt(2))) for v in z]
                    detail = "SmolLM2 base · curvature z, displayed on a normal CDF scale. Diagnostic only."
                else:
                    if any(r is None for r in ratios):
                        raise ValueError("Second LM unavailable.")
                    raw = ratios
                    bounded = [1 / (1 + r) for r in ratios]
                    detail = "SmolLM2 pair · 1 / (1 + loss ratio). Diagnostic only."
                yield {**row, "values": bounded, "raw": raw, "tokens": tokens,
                       "curvatures": z, "detail": detail}
                continue
            else:
                scores = classify(texts, key)
                detail = {
                    "desklib": "DeBERTa · raw binary score, outside the calibrated ensemble.",
                    "editlens": "RoBERTa · estimated editing intensity, not an authorship probability.",
                    "modernbert": "Local ModernBERT · raw binary score, outside the calibrated ensemble.",
                }[key]
                yield {**row, "values": scores, "raw": scores, "detail": detail}
                continue
        except Exception as exc:
            error = _reason(exc)
        yield {**row, "values": [], "error": error, "detail": error}
