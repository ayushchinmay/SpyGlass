"""Build the self-contained Windows launcher with the platform C# compiler.
Run the frontend build:download script first. The ZIP also works as a static site.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile

source = Path(__file__).resolve().parent
root = source.parents[1]
web = root / "frontend/.qa-offline-setup"
out = root / ".release/offline-setup"
out.mkdir(exist_ok=True,parents=True)
worker = (web/"sw.js").read_text(encoding="utf-8")
precache = set(json.loads(re.search(r"const urls = new Set\((\[.+\])\.map\(", worker)[1]))
allow = {"LICENSE.txt", "THIRD_PARTY_NOTICES.txt", "model/NOTICE.txt", "model/SG3-RESEARCH.txt",
         "dictionary/NOTICES.txt", "optional-models/MODEL_LICENSE.txt", "index.html", "sw.js",
         "manifest.webmanifest", "spyglass.svg", "model/spyglass.bin", "dictionary/english-v1.bin"}
files = {}
for entry in web.rglob("*"):
    if not entry.is_file() or entry.name==".nojekyll":
        continue
    name = entry.relative_to(web).as_posix()
    if entry.is_symlink() or not entry.resolve().is_relative_to(web.resolve()):
        raise ValueError("Unexpected link")
    if name not in allow and not re.fullmatch(r"assets/[\w.-]+\.(?:m?js|css|woff2|wasm)", name):
        raise ValueError(name)
    files[name]=entry.read_bytes()
if not allow<=files.keys() or not precache<files.keys() or not any("OfflineSetup-" in n for n in precache):
    raise RuntimeError("Incomplete offline build")
if hashlib.sha256(files["model/spyglass.bin"]).hexdigest()!="d0a341b8f7b401e5d42e1e09f58f4ef8d6e051e737d316b0535b783801586141":
    raise RuntimeError("Detector needs review")
manifest = out/"files.txt"
manifest.write_text("".join(hashlib.sha256(files[name]).hexdigest().upper()+" "+name+"\n"
                            for name in sorted(files)),encoding="ascii")
launcher = out/"Start SpyGlass.exe"
compiler = Path(os.environ["SystemRoot"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
subprocess.run([str(compiler),"/nologo","/target:winexe","/optimize+","/platform:anycpu",
                "/out:"+str(launcher),"/resource:"+str(manifest)+",Files",
                "/reference:System.Windows.Forms.dll",str(source/"StartSpyGlass.cs")],check=True)
zip_path = out/"SpyGlass-Offline-Setup.zip"
entries = {"studio/"+k:v for k,v in files.items()}
entries[launcher.name]=launcher.read_bytes()
entries["START-HERE.txt"]=(source/"START-HERE.txt").read_bytes()
with zipfile.ZipFile(zip_path,"w",zipfile.ZIP_DEFLATED) as archive:
    for name in sorted(entries):
        archive.writestr(name,entries[name])
with zipfile.ZipFile(zip_path) as archive:
    if set(archive.namelist())!=set(entries) or any(archive.read(k)!=v for k,v in entries.items()):
        raise ValueError("Corrupt archive")
print(zip_path.name,len(entries),"files",zip_path.stat().st_size,"bytes",hashlib.sha256(zip_path.read_bytes()).hexdigest())
