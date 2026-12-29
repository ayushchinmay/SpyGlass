"""Optional end-to-end check. Uses installed local weights only, isolated loopback and CPU."""
import os
import sys
import subprocess
from contextlib import contextmanager
import time
import socket
from pathlib import Path
import shutil
import json
import httpx
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from fastapi.testclient import TestClient
from backend.main import app

@contextmanager
def dedicated():
    binary=shutil.which("ollama")
    if not binary: raise RuntimeError("Install Ollama for the optional generation test.")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0))
        port=listener.getsockname()[1]
    env=dict(os.environ,OLLAMA_HOST=f"127.0.0.1:{port}",OLLAMA_NO_CLOUD="1",
             CUDA_VISIBLE_DEVICES="-1",GGML_VK_VISIBLE_DEVICES="-1",OLLAMA_NUM_PARALLEL="1",
             OLLAMA_KEEP_ALIVE="0",OLLAMA_MAX_LOADED_MODELS="1")
    with subprocess.Popen([binary,"serve"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as proc:
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}",trust_env=False) as http:
                for _ in range(60):
                    if proc.poll() is not None: raise RuntimeError("Local Ollama process stopped.")
                    try:
                        http.get("/api/version",timeout=1).raise_for_status()
                        break
                    except httpx.HTTPError: time.sleep(.25)
                else: raise RuntimeError("Local Ollama did not start.")
                print("Ollama loopback ready",port,flush=True)
                yield port
        finally:
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=8)
                except subprocess.TimeoutExpired: proc.kill()

def main():
    results=[]
    with dedicated() as port,TestClient(app) as client:
        for style in ("concise","creative","technical","academic","conversational"):
            t=time.perf_counter()
            resp=client.post("/api/paraphrase/stream",json={
                "text":"It is important to note that the sensor sent 17 readings to the control room in order to check the water level. When I checked the river after the rain, the bottom step had disappeared. I could still see the brass handrail above the water.",
                "style":style,"model":"qwen3.5:4b","port":port,"provider":"ollama"})
            rows=[json.loads(line[5:]) for line in resp.text.splitlines() if line.startswith("data:")]
            if not rows or rows[-1]["type"]!="done": raise RuntimeError(rows[-1] if rows else resp.status_code)
            output="".join(item.get("text","") for item in rows)
            results.append(output)
            print(style,len(rows)-1,"chunks",round(time.perf_counter()-t,2),"s",ascii(output)[:240],flush=True)
            assert output.strip() and ("17" in output or "seventeen" in output.lower())
    assert len(set(results))==5
if __name__=="__main__": main()
