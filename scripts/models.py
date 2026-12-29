"""Download only explicitly selected weights. This module is never imported by the API."""
import argparse
from getpass import getpass
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

# Setup works before installing the backend, torch, or even a hub client.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend" / "detection" / "neural"))
from catalog import ENGINES, REQUIRED, SNAPSHOTS, model_root


class _HubRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        destination = urlsplit(newurl)
        if destination.scheme != "https":
            raise ValueError("Unexpected insecure download redirect.")
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        auth = req.get_header("Authorization")
        if redirected and auth and destination.netloc == "huggingface.co":
            redirected.add_unredirected_header("Authorization", auth)
        return redirected


def files(key):
    extra = ("spm.model", "added_tokens.json") if key == "desklib" else ("vocab.json", "merges.txt")
    return (*REQUIRED[:-1], "special_tokens_map.json", *extra, "model.safetensors")


def download(key, token):
    snapshot = SNAPSHOTS[key]
    client = build_opener(_HubRedirect)
    dest = model_root() / key
    dest.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for filename in files(key):
        target = dest / filename
        weights = filename == "model.safetensors"
        if weights and target.is_file() and target.stat().st_size == snapshot.size:
            with target.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if actual == snapshot.sha256:
                hashes[filename] = actual
                print(f"{key}: existing weights verified", flush=True)
                continue
        if weights and shutil.disk_usage(dest).free < snapshot.size + 256 * 1024**2:
            raise ValueError(f"Insufficient disk for {key}. Leave 256 MiB of free space after setup.")
        url = f"https://huggingface.co/{snapshot.repo}/resolve/{snapshot.revision}/{filename}"
        request = Request(url)
        if token:
            # Never send the token along a redirect to external blob storage.
            request.add_unredirected_header("Authorization", f"Bearer {token}")
        print(f"{key}: downloading {filename}", flush=True)
        digest = hashlib.sha256()
        size = 0
        limit = snapshot.size if weights else 32 * 1024**2
        temp = None
        try:
            with client.open(request, timeout=90) as response, NamedTemporaryFile(
                dir=dest, prefix=filename, suffix=".part", delete=False
            ) as stream:
                temp = Path(stream.name)
                while chunk := response.read(1024**2):
                    size += len(chunk)
                    if size > limit:
                        raise ValueError(f"Oversized response for {key}/{filename}")
                    digest.update(chunk)
                    stream.write(chunk)
                    if weights and size % (128 * 1024**2) == 0:
                        print(f"{key}: {size / snapshot.size:.0%}", flush=True)
            if weights and (size != snapshot.size or digest.hexdigest() != snapshot.sha256):
                raise ValueError(f"Weight integrity check failed for {key}")
            if filename.endswith(".json"):
                json.loads(temp.read_text(encoding="utf-8"))
            hashes[filename] = digest.hexdigest()
            temp.replace(target)
        finally:
            if temp:
                temp.unlink(missing_ok=True)
    (dest / "spyglass-manifest.json").write_text(json.dumps({
        "repository": snapshot.repo, "revision": snapshot.revision, "sha256": hashes,
    }, indent=2), encoding="utf-8")
    print(f"{key}: ready in {dest}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engines", nargs="+", choices=list(ENGINES))
    args = parser.parse_args()
    keys = dict.fromkeys(k for e in args.engines for k in ENGINES[e].files)
    if "modernbert" in keys:
        parser.error("Supply trained ModernBERT files and validation.json locally. See docs/MODELS.md.")
    for key in keys:
        token = None
        if key == "editlens":
            print("EditLens is CC BY-NC-SA 4.0, for noncommercial use only. Review terms and request access at")
            print("https://huggingface.co/pangram/editlens_roberta-large")
            token = os.environ.get("HF_TOKEN")
            if not token and sys.stdin.isatty():
                token = getpass("Hugging Face read token (hidden): ").strip()
            if not token:
                parser.error("EditLens requires a token from the approved account.")
        try:
            download(key, token)
        except HTTPError as exc:
            hint = " Check account access and token scope." if exc.code in {401, 403} else ""
            parser.exit(1, f"Failed to download {key} (HTTP {exc.code}).{hint}\n")
        except (URLError, OSError, ValueError) as exc:
            parser.exit(1, f"Setup failed for {key}: {exc}\n")


if __name__ == "__main__":
    main()
