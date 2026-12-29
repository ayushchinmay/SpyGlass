"""Networked setup only. No private data or credentials. Files are not for redistribution."""
import argparse
import hashlib
import shutil
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data" / "corpora"
GRAD = "https://huggingface.co/datasets/elisabeth-pl-pl/GRADTEX/resolve/553d859da0255d75a39c385c208f7522a2007f53/"
BEEMO = "https://huggingface.co/datasets/toloka/beemo/resolve/9c014107fe9b85c4c784c1ce3a43b0b7b0a6d162/"
APT = "https://huggingface.co/datasets/smksaha/apt-eval/resolve/1a183126ec24791c14c3a3254e8cdb5c58935d27/"
LIANG = "https://raw.githubusercontent.com/Weixin-Liang/ChatGPT-Detector-Bias/1d05ed8242d4694a0ed7b73a79c52be8864470f9/Data_and_Results/Human_Data/"
SOURCES = {
    "ellipse.csv": ("https://raw.githubusercontent.com/scrosseye/ELLIPSE-Corpus/710963bbf1acf23a28e40643d9f937d06f047dd4/ELLIPSE_Final_github_train.csv", "782344e99668a3ff508d7410c0eb6e36da70f3b28f81c96e367f1ca04924b06c"),
    "train.parquet": (GRAD + "train.parquet", "9553946a708e51d5458766827c28e18f3e4fb5fb452848fc8b52a81f4eec10da"),
    "validation.parquet": (GRAD + "validation.parquet", "ef361623e147a3a82b3af9d74d1f999383100f2d1f5a3a98703d851253c03a03"),
    "test.parquet": (GRAD + "test.parquet", "6d31068152743cf91601280e32443c1ed76ea6303a9e337e4e28c9206eae2b16"),
    "beemo.parquet": (BEEMO + "data/train-00000-of-00001.parquet", "5df88f7941e873db3c6e2be4e4085db50fa824f7fc626685f0e317e935a188db"),
    "apt.csv": (APT + "merged_apt_eval_dataset.csv", "262669af2d103720aa1377a44ca82ca4cf86d14ebe5baa3f0d13452791c74e47"),
}
for group in ["TOEFL_real_91", "HewlettStudentEssay_real_88", "CS224N_real_145", "CollegeEssay_real_70", "TOEFL_gpt4polished_91"]:
    SOURCES[group+".json"] = (LIANG + group + "/data.json", None)
for book in [1342, 11, 2701, 1661, 84]:
    SOURCES[f"classic-{book}.txt"] = (f"https://www.gutenberg.org/cache/epub/{book}/pg{book}.txt", None)

def fetch(name, url, expected):
    dest = ROOT / name
    tmp = dest.with_suffix(dest.suffix + ".part")
    if dest.exists() and (not expected or hashlib.sha256(dest.read_bytes()).hexdigest() == expected):
        return
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as data, tmp.open("wb") as f:
                shutil.copyfileobj(data, f, length=1024*1024)
            checksum = hashlib.sha256(tmp.read_bytes()).hexdigest()
            if expected and checksum != expected:
                raise RuntimeError(f"Checksum mismatch for {name}")
            tmp.replace(dest)
            print(name, dest.stat().st_size, checksum, flush=True)
            return
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit",action="store_true",help="Download research-only challenge data and Gutenberg texts in addition to GRADTEX.")
    args = parser.parse_args()
    ROOT.mkdir(exist_ok=True,parents=True)
    if shutil.disk_usage(ROOT).free < 3 * 1024**3:
        raise RuntimeError("Allow at least 3 GiB for data, derived splits and calibration.")
    for name, (url, sha) in SOURCES.items():
        if args.audit or url.startswith(GRAD):
            fetch(name, url, sha)
