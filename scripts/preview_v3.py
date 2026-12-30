"""Serve the static local preview on one stable browser origin. No inference API."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import webbrowser

SITE = Path(__file__).resolve().parents[1] / "frontend" / "dist-pages"
HOST = "127.0.0.1"
PORT = 8730


class Preview(SimpleHTTPRequestHandler):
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
