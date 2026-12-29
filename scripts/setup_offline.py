"""One-time connected setup. To use hosted SpyGlass just open the Pages link."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import venv

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/"frontend"
VENV=ROOT/".venv"
PYTHON=VENV/("Scripts/python.exe" if os.name=="nt" else "bin/python")
DATA=Path(os.environ.get("SPYGLASS_DATA",ROOT/"data")).resolve()

def run(*args,cwd=ROOT):
    subprocess.run([str(a) for a in args],cwd=cwd,check=True)

def npm(*args):
    node=shutil.which("node")
    cli=shutil.which("npm.cmd" if os.name=="nt" else "npm")
    if os.name=="nt":
        default=Path(os.environ["ProgramFiles"])/"nodejs"
        if not node: node=str(default/"node.exe")
        if not cli: cli=str(default/"npm.cmd")
    if not node or not cli:
        raise SystemExit("Install Node 22.13 or newer with npm. Node 24 is recommended.")
    version=subprocess.check_output([node,"-p","process.versions.node"],text=True)
    if tuple(int(t) for t in version.strip().split(".")[:2])<(22,13):
        raise SystemExit("Use Node 22.13 or newer. Node 24 is recommended.")
    target=Path(cli).parent/"node_modules/npm/bin/npm-cli.js"
    if target.is_file(): run(node,target,*args,cwd=WEB)
    else: run(cli,*args,cwd=WEB)

def install(*packages):
    if subprocess.run([str(PYTHON),"-m","pip","--version"],capture_output=True).returncode==0:
        run(PYTHON,"-m","pip","install","--disable-pip-version-check",*packages)
    elif shutil.which("uv"):
        run("uv","pip","install","--python",PYTHON,*packages)
    else:
        run(PYTHON,"-m","ensurepip")
        run(PYTHON,"-m","pip","install",*packages)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pages",action="store_true",help="Build only the standalone browser version.")
    ap.add_argument("--neural",action="store_true",help="Also install PyTorch and the five open CPU model files, about 2.9 GB of weights.")
    ap.add_argument("--eval",action="store_true",help="Add evaluation packages. Does not download corpora.")
    ap.add_argument("--verify",action="store_true",help="Check local files only. No installs, downloads or rebuilds.")
    args=ap.parse_args()
    site=WEB/("dist-pages" if args.pages else "dist")
    if not args.verify:
        os.environ.update(npm_config_cache=str(WEB/".npm-cache"),npm_config_audit="false",npm_config_fund="false")
        npm("ci","--ignore-scripts","--no-audit","--no-fund")
        npm("run","build:pages" if args.pages else "build")
    if not (site/"index.html").exists(): raise SystemExit(f"Missing frontend build at {site}.")
    if args.pages:
        for f in ("sw.js","model/spyglass.bin","model/NOTICE.txt","dictionary/english-v1.bin","dictionary/NOTICES.txt"):
            if not (site/f).is_file(): raise SystemExit("Missing "+f)
        print("Static bundle ready", site)
        return
    if not args.verify:
        if sys.version_info<(3,11): raise SystemExit("Use Python 3.11 or newer.")
        if not PYTHON.exists(): venv.create(VENV,with_pip=True)
        install("-r","requirements-eval.txt" if args.eval else "requirements.txt")
        if not (DATA/"thesaurus.sqlite3").is_file(): run(PYTHON,"scripts/dictionaries.py")
        if args.neural:
            if sys.platform!="darwin":
                install("torch==2.9.1","--index-url","https://download.pytorch.org/whl/cpu")
            install("-r","requirements-neural.txt")
            run(PYTHON,"scripts/models.py","style","luar","desklib","fastdetect","binoculars")
    if not (DATA/"thesaurus.sqlite3").is_file(): raise SystemExit("Rebuild the offline dictionary.")
    art=ROOT/"backend/detection/artifacts"
    for file,digest in json.loads((art/"calibration.json").read_text(encoding="utf8"))["sha256"].items():
        if hashlib.sha256((art/file).read_bytes()).hexdigest()!=digest: raise SystemExit("Model file mismatch "+file)
    run(PYTHON,"-c","from backend.main import app; from backend.detection import analyze; print(app.title, analyze('A quick check.')['version'])")
    print("Research edition ready. See scripts/start.ps1 or scripts/dev.sh.")

if __name__=="__main__": main()
