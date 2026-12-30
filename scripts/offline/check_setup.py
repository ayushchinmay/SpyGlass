"""Verify a packaged launcher from a clean extraction without opening desktop windows."""
from pathlib import Path
import tempfile
from subprocess import Popen, PIPE, CREATE_NO_WINDOW
import sys
import time
from urllib.error import HTTPError
from urllib.request import build_opener,ProxyHandler
from zipfile import ZipFile

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/"frontend"))
from qa_offline_setup import check

work=root/".release/offline-setup"
base="http://127.0.0.1:8790/"
opener=build_opener(ProxyHandler({}))
with tempfile.TemporaryDirectory(dir=work) as tmp:
    folder=Path(tmp)
    with ZipFile(work/"SpyGlass-Offline-Setup.zip") as z:
        z.extractall(tmp)
    with Popen([str(folder/"Start SpyGlass.exe"),"--test"],cwd=folder,stdin=PIPE,
               creationflags=CREATE_NO_WINDOW) as process:
        try:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("Could not start the test launcher. Check port 8790.")
                try:
                    with opener.open(base,timeout=2) as page:
                        assert page.read()==(folder/"studio/index.html").read_bytes()
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("The launcher did not start")
            for entry in (folder/"studio").rglob("*"):
                if entry.is_file():
                    with opener.open(base+entry.relative_to(folder/"studio").as_posix(),timeout=6) as response:
                        assert response.read()==entry.read_bytes()
            for path in ["START-HERE.txt","files.txt","../START-HERE.txt","optional-models/maa.bin"]:
                try:
                    opener.open(base+path,timeout=2)
                except HTTPError as error:
                    assert error.code==404
                else:
                    raise AssertionError(path)
            print("Clean extraction and static file allowlist passed.",flush=True)
            check(base,work/"screens",False)
        finally:
            if process.poll() is None:
                process.stdin.close()
                process.wait(timeout=10)
        assert process.returncode==0
