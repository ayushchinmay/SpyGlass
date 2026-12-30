"""Manifest shared by the offline runtime and the separate, online setup command."""
from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class Snapshot:
    repo: str
    revision: str
    size: int
    sha256: str
    reserve_gib: float


SNAPSHOTS = {
    "smol-large-base": Snapshot(
        "HuggingFaceTB/SmolLM2-1.7B", "effd688a12921b4cc83e3312b6feb579f70f9c71",
        3422777952, "1193528982f4ac0c0b707ce36fd7dc03a0ef6f3e1a432deb886dce2e90c300c0", 4.5),
    "smol-large-instruct": Snapshot(
        "HuggingFaceTB/SmolLM2-1.7B-Instruct", "31b70e2e869a7173562077fd711b654946d38674",
        3422777952, "f55217be716b6a997b97b9d8d7eb6fad02e00858f5010ec24f64603c3a98a0e8", 4.5),
    "desklib": Snapshot(
        "desklib/ai-text-detector-v1.01", "5fdea974cd4287c61674951ec78803aa274e2fb7",
        1736100972, "c024a1704c65f5a4bffeda58745c58fc0ed67d6ca07b158b068a257238815265", 3.5),
    "editlens": Snapshot(
        "pangram/editlens_roberta-large", "f93e1ace74528cfb48f337ab2fe946fb71a728cb",
        1421503560, "869f33df7928c447bbd150d3b5192b4ea90b1cbd2ee4aad97f5d51d59dfc8cfb", 3.0),
    "smol-base": Snapshot(
        "HuggingFaceTB/SmolLM2-135M", "93efa2f097d58c2a74874c7e644dbc9b0cee75a2",
        269060552, "80521b40281d6ce74e35c9282c22539e75aa0ac8578892b2a59955ef78d55da1", 1.3),
    "smol-instruct": Snapshot(
        "HuggingFaceTB/SmolLM2-135M-Instruct", "12fd25f77366fa6b3b4b768ec3050bf629380bac",
        269060552, "5af571cbf074e6d21a03528d2330792e532ca608f24ac70a143f6b369968ab8c", 1.3),
    "style": Snapshot(
        "StyleDistance/styledistance", "b7df5f0b0480773c097ba3121d83ca32b71015ca",
        249313784, "6cd0908217a8110f068a1502f7e7157303bffbf965427f4a0b88a48b1b6544b1", 1.5),
    "luar": Snapshot(
        "rrivera1849/LUAR-CRUD", "27c903cfaaa8d8f8dc40df42b21e3aa96bfdc4ab",
        330061440, "bd895662b8a553eed0270423b8cd7f0ba4d16c92f223a33b081973e1bfd805e4", 1.5),
}


@dataclass(frozen=True)
class Engine:
    name: str
    description: str
    license: str
    files: tuple[str, ...]


ENGINES = {
    "desklib": Engine("Desklib", "DeBERTa · English binary classifier", "MIT", ("desklib",)),
    "editlens": Engine("EditLens", "RoBERTa · estimated editing intensity, gated access",
                       "CC BY-NC-SA 4.0", ("editlens",)),
    "fastdetect": Engine("Fast-DetectGPT", "SmolLM2 · conditional probability curvature and token ranks",
                         "Apache-2.0", ("smol-base",)),
    "binoculars": Engine("Binoculars", "SmolLM2 135M · next-token loss ratio and token ranks",
                         "Apache-2.0", ("smol-base", "smol-instruct")),
    "binoculars17": Engine("Binoculars 1.7B", "SmolLM2 base + instruct · zero-shot loss ratio and curvature",
                           "Apache-2.0", ("smol-large-base", "smol-large-instruct")),
    "style": Engine("StyleDistance", "Compare style with verified human references", "MIT", ("style",)),
    "luar": Engine("LUAR-CRUD", "Compare multi-passage writing style", "Apache-2.0", ("luar",)),
    "modernbert": Engine("ModernBERT", "Requires your own fine-tuned binary classifier",
                         "Local model terms", ("modernbert",)),
}

REQUIRED = ("config.json", "tokenizer.json", "tokenizer_config.json", "model.safetensors")


def model_root() -> Path:
    default = Path(__file__).resolve().parents[3] / "data"
    return Path(os.environ.get("SPYGLASS_DATA") or default).resolve() / "models"


def present(key: str) -> bool:
    folder = model_root() / key
    if not all((folder / f).is_file() for f in REQUIRED):
        return False
    if key in SNAPSHOTS:
        return (folder / "model.safetensors").stat().st_size == SNAPSHOTS[key].size
    return key == "modernbert" and (folder / "validation.json").is_file()
