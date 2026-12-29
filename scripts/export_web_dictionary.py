"""Compile the verified local WordNet + Moby index into one static browser asset.

Run scripts/dictionaries.py first. No prose, profiles or other databases are read.
Format SGW1: gzip(header, credits, offsets, entries). The little-endian header
holds magic, credit byte count and vocabulary count. Offsets are uint32 byte
positions relative to entries. Each entry contains the UTF-8 term, a zero byte,
then one sorted list of related vocabulary IDs per grammatical role. Each list
is stored as a varint count followed by unsigned varint ID differences.
"""
from __future__ import annotations

from contextlib import closing
import gzip
import json
import os
from pathlib import Path
import sqlite3
import struct
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.getenv("SPYGLASS_DATA", ROOT / "data")).resolve() / "thesaurus.sqlite3"
OUTPUT = ROOT / "frontend" / "public" / "dictionary"
ROLES = ("noun", "verb", "adjective", "adverb", "related")


def write_int(buf: bytearray, n: int) -> None:
    while n >= 128:
        buf.append((n & 127) | 128)
        n >>= 7
    buf.append(n)


def records(db: sqlite3.Connection):
    for head, pos, words in db.execute("SELECT head,pos,lemmas FROM senses"):
        yield head, ROLES.index(pos), json.loads(words)
    for head, words in db.execute("SELECT head,candidates FROM related"):
        yield head, ROLES.index("related"), [item.strip() for item in words.split(",")]


def make_index(db: sqlite3.Connection) -> tuple[bytes, str]:
    notices = dict(db.execute("SELECT name,notice FROM credits"))
    notice = (
        "SpyGlass English dictionary, edition 1\n\n"
        "Princeton WordNet 3.0 (lexical entries grouped by part of speech)\n"
        "https://wordnet.princeton.edu/license-and-commercial-use\n"
        "Source archive via https://github.com/nltk/nltk_data\n\n"
        + notices["Princeton WordNet 3.0"].rstrip("\n")
        + "\n\nMoby Thesaurus II (associated terms)\n"
        + notices["Moby Thesaurus II"]
        + "\nhttps://www.gutenberg.org/ebooks/3202\n\n"
        "SpyGlass groups related words and compresses them for local lookup.\n"
        "Keep this notice with the data when distributing copies.\n"
    )
    terms = set()
    for head, _, words in records(db):
        terms.add(head)
        terms.update(words)
    terms.discard("")
    if len(terms) < 145_000 or any("\0" in term for term in terms):
        raise ValueError("The source dictionary is incomplete or invalid.")
    ids = {word: i for i, word in enumerate(sorted(terms))}

    # Aggregate overlapping senses. Numeric IDs avoid repeating millions of
    # strings. Only populate role maps for headwords with nontrivial entries.
    groups: dict[int, dict[int, set[int]]] = {}
    for head, pos, words in records(db):
        values = {ids[word] for word in words if word and word.casefold() != head}
        if values:
            groups.setdefault(ids[head], {}).setdefault(pos, set()).update(values)
    offsets, data = bytearray(), bytearray()
    for word, index in ids.items():
        offsets.extend(struct.pack("<I", len(data)))
        data.extend(word.encode("utf-8"))
        data.append(0)
        rows = groups.get(index, {})
        for role in range(len(ROLES)):
            related = sorted(rows.get(role, ()))
            write_int(data, len(related))
            last = 0
            for ref in related:
                write_int(data, ref - last)
                last = ref
    credits = notice.encode("utf-8")
    header = struct.pack("<4sII", b"SGW1", len(credits), len(ids))
    payload = header + credits + offsets + data
    print(f"{len(ids):,} terms, {len(groups):,} heads with alternatives, {len(payload):,} bytes raw")
    return gzip.compress(payload, compresslevel=9, mtime=0), notice


def main():
    with closing(sqlite3.connect(SOURCE.as_uri() + "?mode=ro", uri=True)) as db:
        packed, credits = make_index(db)
    OUTPUT.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=OUTPUT) as temp:
        blob = Path(temp) / "english-v1.bin"
        blob.write_bytes(packed)
        if gzip.decompress(blob.read_bytes())[:4] != b"SGW1":
            raise ValueError("Failed to verify the web dictionary.")
        blob.replace(OUTPUT / blob.name)
    (OUTPUT / "NOTICES.txt").write_bytes(credits.encode("utf-8"))
    print(f"Stored {len(packed):,} compressed bytes and notices in {OUTPUT}")


if __name__ == "__main__":
    main()
