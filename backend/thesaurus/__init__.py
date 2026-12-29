"""Read-only dictionary search. No package, model, or remote data lookup."""
from __future__ import annotations

from collections import defaultdict
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3

ROOT = Path(__file__).resolve().parents[2]

# Editorial suggestions for common queries, also useful before setup. Most
# lexicon entries have no reliable register annotation. Mark those explicitly.
CURATED = {
    "important": ("adjective", "key|essential|significant|vital|pivotal|critical"),
    "key": ("adjective", "main|central|essential|important|pivotal"),
    "pivotal": ("adjective", "key|central|decisive|critical"),
    "simple": ("adjective", "plain|clear|straightforward|uncomplicated"),
    "good": ("adjective", "sound|strong|fine|excellent|solid"),
    "bad": ("adjective", "poor|weak|harmful|dreadful"),
    "beautiful": ("adjective", "lovely|striking|elegant|gorgeous|radiant"),
    "happy": ("adjective", "glad|pleased|delighted|joyful|cheerful"),
    "sad": ("adjective", "unhappy|downcast|gloomy|melancholy"),
    "large": ("adjective", "big|substantial|vast|enormous"),
    "small": ("adjective", "little|tiny|minor|modest"),
    "big": ("adjective", "large|great|huge|substantial"),
    "strong": ("adjective", "firm|powerful|sturdy|robust"),
    "robust": ("adjective", "strong|reliable|sturdy|durable"),
    "quick": ("adjective", "fast|swift|rapid|prompt|brisk"),
    "fast": ("adjective", "quick|swift|rapid|speedy"),
    "quickly": ("adverb", "fast|swiftly|rapidly|promptly"),
    "slow": ("adjective", "gradual|leisurely|sluggish"),
    "clear": ("adjective", "plain|obvious|unambiguous|lucid"),
    "interesting": ("adjective", "engaging|unusual|intriguing|compelling"),
    "unique": ("adjective", "distinctive|unusual|singular"),
    "use": ("verb", "apply|employ|draw on|utilize"),
    "utilize": ("verb", "use|apply|employ"),
    "help": ("verb", "aid|support|assist|guide"),
    "improve": ("verb", "refine|strengthen|enhance|sharpen"),
    "show": ("verb", "reveal|illustrate|demonstrate|display"),
    "shows": ("verb", "reveals|illustrates|demonstrates|displays"),
    "explain": ("verb", "describe|clarify|illustrate|spell out"),
    "say": ("verb", "state|tell|mention|remark"),
    "start": ("verb", "begin|open|launch|commence"),
    "end": ("verb", "finish|close|conclude"),
    "find": ("verb", "locate|discover|identify|spot"),
    "highlight": ("verb", "stress|emphasize|point out|underscore"),
    "underscore": ("verb", "stress|emphasize|highlight|point out"),
    "delve": ("verb", "dig|investigate|explore"),
    "explore": ("verb", "study|examine|investigate|look into"),
    "explores": ("verb", "studies|examines|investigates|looks into"),
    "examine": ("verb", "study|inspect|analyze|explore"),
    "analyze": ("verb", "study|examine|assess|evaluate"),
    "enhance": ("verb", "improve|strengthen|sharpen"),
    "tapestry": ("noun", "weave|fabric|mix|mosaic"),
    "testament": ("noun", "evidence|proof|sign"),
    "world": ("noun", "earth|globe|sphere"),
    "text": ("noun", "passage|writing|prose"),
    "writing": ("noun", "prose|composition|work"),
    "idea": ("noun", "thought|notion|concept|insight"),
    "problem": ("noun", "issue|difficulty|obstacle"),
    "change": ("noun", "shift|alteration|transition"),
    "example": ("noun", "case|instance|illustration"),
    "moreover": ("adverb", "also|further|besides|in addition"),
    "furthermore": ("adverb", "also|besides|in addition"),
    "however": ("adverb", "still|yet|nevertheless"),
    "delve into": ("phrase", "examine|study|explore|look into"),
    "in conclusion": ("phrase", "in short|to sum up|ultimately"),
    "in order to": ("phrase", "to|so as to"),
    "due to the fact that": ("phrase", "because|since"),
    "a lot of": ("phrase", "many|much|plenty of|numerous"),
    "for example": ("phrase", "for instance|as an example|to illustrate"),
    "very important": ("phrase", "essential|critical|vital|crucial"),
    "take a look at": ("phrase", "check|inspect|examine|review"),
    "in today's world": ("phrase", "today|now|these days"),
}
FORMAL = set("significant substantial illustrate illustrates demonstrate demonstrates employ "
             "utilize commence conclude assist analyze evaluate assess numerous investigate "
             "investigates nevertheless unambiguous singular pivotal underscore".split())
VIVID = set("radiant mosaic enormous sharp sharpen swift swiftly brisk joyful delighted striking "
            "gorgeous gigantic gloomy sluggish downcast dreadful intriguing vivid".split())
CASUAL = {"big", "huge", "tiny", "dig", "glad", "spot", "plenty of", "these days",
          "spell out", "point out", "look into", "looks into", "to sum up", "pretty"}
OVERUSED = re.compile(
    r"\b(?:delv(?:e[sd]?|ing)|tapestry|testament|pivotal|seamless(?:ly)?|robust|"
    r"transformative|underscore[ds]?|leverage[ds]?|utiliz(?:e[ds]?|ing)|moreover|"
    r"furthermore|comprehensive|multifaceted|in conclusion|realm|paramount)\b", re.I)


def _tone(word: str, edited: bool) -> str:
    if word in CASUAL:
        return "casual"
    if word in FORMAL:
        return "formal"
    if word in VIVID:
        return "vivid"
    return "plain" if edited else "unmarked"


def _entries(path: Path, q: str):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)) as db:
        for pos, words in db.execute("SELECT pos,lemmas FROM senses WHERE head=?", (q,)):
            for word in json.loads(words):
                yield pos, word
        # Moby also contains related terms, so keep its suggestions separate.
        rows = db.execute("SELECT candidates FROM related WHERE head=?", (q,))
        for (line,) in rows:
            words = {s.strip() for s in line.split(",") if 1 < len(s.strip()) <= 45}
            for word in sorted(words, key=lambda w: (len(w.split()), abs(len(q) - len(w)), w)):
                yield "related", word


def lookup(q: str) -> dict:
    original = " ".join(q.split())
    key = original.casefold().replace("’", "'")
    path = Path(os.getenv("SPYGLASS_DATA", ROOT / "data")).resolve() / "thesaurus.sqlite3"
    groups = defaultdict(list)
    seen = set()
    source = "SpyGlass starter dictionary"

    def add(pos, word, edited=False):
        lower = word.casefold()
        identity = (pos, lower)
        if lower == key or not word or identity in seen or len(seen) >= 36:
            return
        if pos == "related" and any(lower == existing for _, existing in seen):
            return
        bucket = groups[pos, _tone(lower, edited)]
        if len(bucket) >= 8:
            return
        if original.isupper():
            word = word.upper()
        elif original[:1].isupper():
            word = word[:1].upper() + word[1:]
        seen.add(identity)
        bucket.append({"word": word, "overused": bool(OVERUSED.search(lower))})

    if key in CURATED:
        pos, words = CURATED[key]
        for word in words.split("|"):
            add(pos, word, True)
    if path.is_file() and 0 < len(key) <= 160:
        try:
            for pos, word in _entries(path, key):
                add(pos, word)
            source = "WordNet 3.0 · Moby Thesaurus II · SpyGlass"
        except (sqlite3.Error, ValueError):
            source = "SpyGlass starter dictionary (rebuild local index)"
    return {"query": original, "source": source, "groups": [
        {"pos": pos, "tone": tone, "words": words}
        for (pos, tone), words in groups.items() if words
    ]}
