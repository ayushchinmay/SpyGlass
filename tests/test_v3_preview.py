from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

from scripts.preview_v3 import HOST, Preview
from scripts.sg3_clean import clean


def test_scoring_text_hides_sources_preserves_prose():
    assert clean("Visible text.\n\nhttps://example.org/chatgpt") == "Visible text."
    assert clean("Visible text.\nReferences\n[1] A. Researcher. 2011. Book.") == "Visible text."
    assert clean("Visible text.\nSource: https://example.org/a?q=1") == "Visible text."
    assert "@" not in clean("Send news to moderator@example.org soon.")
    assert clean("The report cited three sources in 2024.") == "The report cited three sources in 2024."


def test_preview_uses_read_only_local_origin(tmp_path):
    root = tmp_path / "static"
    root.mkdir()
    (root/"index.html").write_text("ready")
    (root/"assets").mkdir()
    (root/"assets"/"app.wasm").write_bytes(b"runtime")
    (tmp_path/"private.txt").write_text("outside")
    with ThreadingHTTPServer((HOST, 0),partial(Preview, directory=str(root))) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        def request(path, headers=None, method="GET"):
            c = HTTPConnection(HOST, server.server_port, timeout=3)
            try:
                c.request(method, path, headers=headers or {})
                r = c.getresponse()
                return r.status, r.read(), r.getheader("Content-Type")
            finally:
                c.close()
        try:
            assert request("/")[:2] == (200,b"ready")
            assert request("/assets/app.wasm") == (200,b"runtime","application/wasm")
            assert request("/assets/")[0] == request("/%2E%2E/private.txt")[0] == 404
            assert request("/", {"Host":"somewhere.example"})[0] == 403
            assert request("/",method="POST")[0] == 501
            assert request("/local34",method="POST")[0] == 403
            assert request("/local34",{"Origin":"https://example.org"},method="POST")[0] == 403
        finally:
            server.shutdown()
            thread.join(timeout=3)
