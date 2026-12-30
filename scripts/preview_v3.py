"""Serve SpyGlass locally. A verified research checkout also provides 3.4 Strict."""
import argparse
import json,subprocess,sys,threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import webbrowser
if __package__:
    from .personal_feedback import ledger
else:
    from personal_feedback import ledger

SITE = Path(__file__).resolve().parents[1] / "frontend" / "dist-pages"
HOST = "127.0.0.1"
PORT = 8730
ROOT=SITE.parents[1]
LOCK=threading.Lock()


class Preview(SimpleHTTPRequestHandler):
    def do_POST(self):
        if self.path not in ('/local34','/feedback34'):
            return self.send_error(501)
        host=f"{HOST}:{self.server.server_port}"
        if self.headers.get("Host")!=host or self.headers.get("Origin")!="http://"+host:
            return self.send_error(403)
        if self.headers.get_content_type()!='application/json':
            return self.send_error(404)
        def respond(result):
            body=json.dumps(result,allow_nan=False).encode()
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        if self.path=='/feedback34':
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=1024:return self.send_error(413)
                return respond(ledger(ROOT/'data/private/ratings.json',json.loads(self.rfile.read(size))))
            except (ValueError,KeyError,TypeError):
                return self.send_error(400)
            except OSError:
                return self.send_error(503)
        if not (ROOT/'data/sg34/freeze.json').is_file():return self.send_error(404)
        if not LOCK.acquire(blocking=False):return self.send_error(429)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=100000:return self.send_error(413)
            doc=json.loads(self.rfile.read(n))
            if doc is None:return respond(dict(ready=True))
            if not isinstance(doc,str) or len(doc)>20000:return self.send_error(413)
            job=subprocess.run([sys.executable,'-B','scripts/sg34_local.py'],cwd=ROOT,
                input=json.dumps([doc]).encode(),capture_output=True,timeout=240,check=True)
            respond(json.loads(job.stdout)[0])
        except (ValueError,subprocess.SubprocessError,OSError):
            return self.send_error(503)
        finally:LOCK.release()
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript",
                      ".mjs": "text/javascript", ".wasm": "application/wasm"}

    def send_head(self):
        if self.headers.get("Host") != f"{HOST}:{self.server.server_port}":
            return self.send_error(403)
        file = Path(self.translate_path(self.path)).resolve()
        root = Path(self.directory).resolve()
        if file == root:
            self.path = "/index.html"
            file = (root / "index.html").resolve()
        if not file.is_relative_to(root) or not file.is_file():
            return self.send_error(404)
        return super().send_head()

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    if not (SITE / "sw.js").is_file():
        raise SystemExit("Build the preview first with npm --prefix frontend run build:pages")
    with ThreadingHTTPServer((HOST, PORT), partial(Preview, directory=str(SITE))) as server:
        url = f"http://{HOST}:{PORT}/"
        print(f"SpyGlass local research preview at {url}\nPress Ctrl+C to stop.", flush=True)
        if not args.no_open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
