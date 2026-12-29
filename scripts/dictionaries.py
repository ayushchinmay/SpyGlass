"""Build SpyGlass's local English dictionaries. Never imported by the app."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import urllib.request
import zipfile
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("SPYGLASS_DATA", ROOT / "data")).resolve()
SOURCES = {
    "wordnet.zip": (
        "https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/wordnet.zip",
        "cbda5ea6eef7f36a97a43d4a75f85e07fccbb4f23657d27b4ccbc93e2646ab59",
    ),
    "moby.zip": (
        "https://www.gutenberg.org/files/3202/files.zip",
        "3a54e61dd3b4153313e00c3113bda1e939af505d1336a350a0fd93a80538a6d8",
    ),
}
POS = {"noun": "noun", "verb": "verb", "adj": "adjective", "adv": "adverb"}


def acquire(name: str, offline: bool) -> Path:
    cache = DATA / "dictionaries-cache"
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / name
    url, expected = SOURCES[name]
    if not path.exists():
        if offline:
            raise FileNotFoundError(f"Provide {path} from {url}, then retry.")
        print(f"Fetching {name} from {url}", flush=True)
        with urllib.request.urlopen(url, timeout=90) as response:
            content = response.read(16_000_000)
        if hashlib.sha256(content).hexdigest() != expected:
            raise ValueError(f"Unexpected {name} checksum. Existing dictionary is unchanged.")
        path.write_bytes(content)
    with path.open("rb") as archive:
        if hashlib.file_digest(archive, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected {name} checksum. Check {path} before retrying.")
    return path


def wordnet_entries(z: zipfile.ZipFile):
    # The fourth field is the hexadecimal lemma count. Ignore relation edges
    # (e.g. antonyms), adjective syntactic markers and usage examples.
    for suffix, pos in POS.items():
        with z.open("wordnet/data." + suffix) as stream:
            for line in stream:
                if not line[:1].isdigit():
                    continue
                cols = line.partition(b"|")[0].decode("ascii").split()
                lemmas = [re.sub(r"\((?:a|p|ip)\)$", "", value.replace("_", " "))
                          for value in cols[4:4 + 2 * int(cols[3], 16):2]]
                group = json.dumps(lemmas, ensure_ascii=False)
                for head in dict.fromkeys(s.casefold() for s in lemmas):
                    yield head, pos, group


def moby_entries(z: zipfile.ZipFile):
    for row in z.read("files/mthesaur.txt").decode("latin-1").splitlines():
        word, _, related = row.partition(",")
        if word and related:
            yield word.strip().casefold(), related


def build(offline: bool = False):
    wn, moby = (acquire(name, offline) for name in SOURCES)
    target = DATA / "thesaurus.sqlite3"
    with tempfile.TemporaryDirectory(dir=DATA) as tmpdir:
        tmp = Path(tmpdir) / "thesaurus.sqlite3"
        with closing(sqlite3.connect(tmp)) as db, zipfile.ZipFile(wn) as w, zipfile.ZipFile(moby) as m:
            db.executescript("""
                CREATE TABLE senses (head TEXT NOT NULL, pos TEXT NOT NULL, lemmas TEXT NOT NULL);
                CREATE TABLE related (head TEXT NOT NULL, candidates TEXT NOT NULL);
                CREATE TABLE credits (name TEXT PRIMARY KEY, notice TEXT NOT NULL);
            """)
            license_text = w.read("wordnet/LICENSE").decode("ascii")
            db.executemany("INSERT INTO credits VALUES (?,?)", [
                ("Princeton WordNet 3.0", license_text),
                ("Moby Thesaurus II", "Grady Ward. Public domain grant, January 2001."),
            ])
            db.executemany("INSERT INTO senses VALUES (?,?,?)", wordnet_entries(w))
            db.executemany("INSERT INTO related VALUES (?,?)", moby_entries(m))
            db.executescript("""
                CREATE INDEX senses_head ON senses(head);
                CREATE INDEX related_head ON related(head);
                PRAGMA user_version = 1;
            """)
            n = db.execute("SELECT count(DISTINCT head) FROM senses").fetchone()[0]
            k = db.execute("SELECT count(DISTINCT head) FROM related").fetchone()[0]
            if n < 100_000 or k < 30_000 or db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("Incomplete dictionary. Existing dictionary is unchanged.")
            db.commit()
        (DATA / "WordNet-LICENSE.txt").write_text(license_text, encoding="ascii")
        tmp.replace(target)
    print(f"{target} | {n:,} WordNet + {k:,} Moby headwords | {target.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Only use locally cached source files.")
    build(parser.parse_args().offline)
