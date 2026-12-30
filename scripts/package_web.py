"""Pack the static app for offline use, excluding the attribution weights and user data."""

from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
build = root / "frontend" / "dist-download"
out = root / ".release" / "SpyGlass-local-preview-offline.zip"
out.parent.mkdir(exist_ok=True)
required = {
    "index.html",
    "sw.js",
    "model/NOTICE.txt",
    "model/SG3-RESEARCH.txt",
    "model/spyglass.bin",
    "dictionary/english-v1.bin",
    "dictionary/NOTICES.txt",
    "LICENSE.txt",
    "THIRD_PARTY_NOTICES.txt",
}
paths = {p.relative_to(build).as_posix(): p for p in build.rglob("*") if p.is_file()}
if not required <= paths.keys():
    raise SystemExit("Build dist-download first.")
for name, path in paths.items():
    if path.resolve().parent not in (build, build / "model", build / "assets", build / "dictionary"):
        raise ValueError(name)
    if (
        name not in required
        and name not in [".nojekyll", "manifest.webmanifest", "spyglass.svg"]
        and not (
            name.startswith("assets/") and path.suffix in {".css", ".js", ".mjs", ".woff2", ".wasm"}
        )
    ):
        raise ValueError(name)
with ZipFile(out, "w", compression=ZIP_DEFLATED) as z:
    for name in sorted(paths):
        z.write(paths[name], name)
with ZipFile(out) as z:
    assert not z.testzip() and set(z.namelist()) == paths.keys()
    for name, path in paths.items():
        assert z.read(name) == path.read_bytes()
print(out.name, out.stat().st_size, sha256(out.read_bytes()).hexdigest())
