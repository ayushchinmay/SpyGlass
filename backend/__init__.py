"""SpyGlass offline application."""
import os
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                  HF_HUB_DISABLE_TELEMETRY="1", HF_DATASETS_OFFLINE="1",
                  TOKENIZERS_PARALLELISM="false", DO_NOT_TRACK="1")
ROOT = Path(__file__).resolve().parents[1]
def data_dir():
    return Path(os.getenv("SPYGLASS_DATA", ROOT / "data")).resolve()
