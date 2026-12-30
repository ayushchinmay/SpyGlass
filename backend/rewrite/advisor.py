"""Conservative English editorial rules. These signals never score authorship."""
from __future__ import annotations

from collections import Counter
import re
from .structure import discourse

PLAIN = {
    "delve into": "examine", "delves into": "examines", "delved into": "examined",
    "delving into": "examining", "delve deeper into": "look more closely at",
    "a rich tapestry of": "a mix of", "a tapestry of": "a mix of",
    "the rich tapestry of": "the mix of", "the tapestry of": "the mix of",
    "stands as a testament to": "is evidence of", "is a testament to": "is evidence of",
    "a testament to": "a sign of", "pivotal": "key", "paramount": "essential",
    "underscores": "highlights", "underscore": "emphasize", "underscored": "highlighted",
    "utilize": "use", "utilizes": "uses", "utilized": "used", "utilizing": "using",
    "multifaceted": "complex", "in the realm of": "in", "in the context of": "in",
    "in order to": "to", "due to the fact that": "because", "at this point in time": "now",
    "in the event that": "if", "in spite of the fact that": "although",
    "a large number of": "many", "on a daily basis": "daily",
    "in today's fast-paced world": "today", "in today's world": "today",
    "in the ever-evolving landscape of": "in", "in today's digital age": "today",
    "plays a crucial role in": "is central to", "plays a pivotal role in": "is key to",
    "it is important to note that": "note that", "it is worth noting that": "note that",
    "a wide range of": "many",
    "play a pivotal role in": "are key to", "play a crucial role in": "are central to",
    "the demands of everyday life": "daily pressures",
    "in the absence of": "without", "for the purpose of": "for",
    "take into consideration": "consider", "as a consequence of": "because of",
    "in light of the fact that": "given that", "on the grounds that": "because",
    "despite the fact that": "although", "in a manner that": "in a way that",
    "leveraging the power of": "using", "leverage the power of": "use",
    "serves as a testament to": "is evidence of", "helps to improve": "helps improve",
    "in today's rapidly changing world": "today", "in today's digital landscape": "today",
    "a considerable number of": "many", "in an effort to": "to try to",
    "in the not too distant future": "soon", "on a weekly basis": "weekly",
}
CONTRACTIONS = {
    "it is": "it's", "that is": "that's", "we are": "we're", "you are": "you're",
    "they are": "they're", "i am": "I'm", "i will": "I'll", "i have": "I've",
    "we will": "we'll", "we have": "we've", "do not": "don't", "does not": "doesn't",
    "did not": "didn't", "will not": "won't", "would not": "wouldn't", "cannot": "can't",
    "could not": "couldn't", "was not": "wasn't", "were not": "weren't",
    "is not": "isn't", "are not": "aren't", "should not": "shouldn't",
    "have not": "haven't", "has not": "hasn't",
}
US_TO_UK = {
    "color": "colour", "colors": "colours", "favorite": "favourite",
    "behavior": "behaviour", "behaviors": "behaviours", "honor": "honour",
    "labor": "labour", "flavor": "flavour", "neighbor": "neighbour",
    "center": "centre", "centers": "centres", "theater": "theatre",
    "analyze": "analyse", "analyzed": "analysed", "analyzing": "analysing",
    "organize": "organise", "organized": "organised", "organization": "organisation",
    "recognize": "recognise", "recognized": "recognised", "modeling": "modelling",
    "labeled": "labelled", "traveled": "travelled", "traveling": "travelling",
    "defense": "defence", "gray": "grey", "catalog": "catalogue",
}
WORDS = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*")
SENTENCES = re.compile(r"""[^\s.!?][^.!?\r\n]*[.!?]*["”’]?""")


def pattern(mapping):
    pieces = sorted(mapping, key=len, reverse=True)
    return re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(k).replace("'", "['’]")
                      for k in pieces) + r")(?![\w-])", re.I)


def case_like(original, new):
    if original.isupper() and len(original) > 1:
        return new.upper()
    return new[:1].upper() + new[1:] if original[:1].isupper() else new


def article(prefix, new):
    """Adjust an adjacent indefinite article for the fixed English replacement vocabulary."""
    match=re.search(r"\b(an?)([ \t]+)$",prefix,re.I)
    if not match or not new: return prefix
    lower=new.lower()
    vowel=lower.startswith(("honest","hour")) or (lower[0] in "aeiou" and not lower.startswith(("use","uni","eu","one")))
    return prefix[:match.start()]+case_like(match[1],"an" if vowel else "a")+match[2]


def protected(text: str, voice: dict) -> bytearray:
    mask = bytearray(len(text))
    # Literal quotations, code, e-mail addresses and URLs should
    # never be changed by mechanical edits. Preserve indices in the original.
    spans = [re.compile(r'''(?s)\x60\x60\x60.*?(?:\x60\x60\x60|\Z)|\x60[^\x60\n]*\x60|“[^”\n]+”|"[^"\n]+"|(?:https?://|www\.)\S+|[\w.+-]{1,64}@[\w.-]+''')]
    spans.extend([
        re.compile(r"(?<!\w)'[^'\n]+'(?!\w)|‘[^’\n]+’|^[ \t]*>[^\n]+", re.M),
        re.compile(r"\b(?:[A-Z]{2,}[A-Za-z\d]*|[a-zA-Z]+\d+[\w.-]*|[a-z]+[A-Z]\w*)\b"),
        re.compile(r"\b[A-Z][a-z]+(?:[ \t]+(?:of[ \t]+|and[ \t]+|the[ \t]+)?[A-Z][\w’-]*)+\b"),
        re.compile(r"\[[^\]\r\n]{1,120}\]|\b\d+(?:[.,:/-]\d+)*(?:[%‰]|[a-zA-Z]+)?"),
    ])
    for match in re.finditer(r"\b[A-Z][a-z]+\b", text):
        prefix = text[max(0, match.start() - 48):match.start()]
        if prefix.strip() and not re.search(r"""[.!?\n]["'’”)]*[ \t]*$""", prefix):
            mask[match.start():match.end()] = b"\1" * len(match[0])
    terms = [s.strip() for s in voice.get("whitelist", []) if isinstance(s, str) and s.strip()]
    if terms:
        spans.append(pattern(terms))
    for rx in spans:
        for match in rx.finditer(text):
            mask[match.start():match.end()] = b"\1" * len(match[0])
    return mask


def suggest(text: str, options: dict | None = None, voice: dict | None = None) -> list[dict]:
    options, voice = options or {}, voice or {}
    locked = protected(text, voice)
    occupied = bytearray(len(text))
    items = []

    def note(span, replacement, reason, category):
        start, end = span
        if start >= end or len(items) >= 240 or any(locked[start:end]):
            return
        if replacement is not None:
            if any(occupied[start:end]) or text[start:end] == replacement:
                return
            occupied[start:end] = b"\1" * (end - start)
        items.append(dict(start=start, end=end, original=text[start:end], replacement=replacement,
                          reason=reason, category=category))

    def substitutions(mapping, reason, category):
        if mapping:
            for m in pattern(mapping).finditer(text):
                value = mapping[m[0].lower().replace("’", "'")]
                start,end=m.span()
                prefix=text[max(0,start-12):start]
                repaired=article(prefix,value)
                change=case_like(m[0],value)
                if repaired!=prefix:
                    boundary=re.search(r"\b(an?)[ \t]+$",prefix,re.I).start()
                    start-=len(prefix)-boundary
                    change=repaired[boundary:]+change
                note((start,end),change,reason,category)

    for span, value, reason, category in discourse(text, locked, voice):
        if category == "Transitions" and options.get("casual") and re.match(r"(?:moreover|additionally|furthermore),", text[slice(*span)], re.I):
            continue
        note(span, value, reason, category)
    substitutions(PLAIN, "A more direct expression can make the claim easier to follow.", "Plain language")
    region = options.get("region")
    if region == "US":
        spell = {uk: us for us, uk in US_TO_UK.items()}
    elif region == "UK":
        spell = US_TO_UK
    else:
        # Where both appear, suggest following the first occurrence.
        positions = {}
        for word in WORDS.finditer(text):
            if not any(locked[word.start():word.end()]):
                positions.setdefault(word[0].lower(), word.start())
        spell = {}
        for us, uk in US_TO_UK.items():
            if us in positions and uk in positions:
                a, b = sorted((us, uk), key=positions.get)
                spell[b] = a
    substitutions(spell, "Match your selected spelling convention." if region in ("US", "UK")
                  else "Two spellings appear. This follows the first one.", "Spelling")
    if options.get("contractions"):
        substitutions(CONTRACTIONS, "A contraction can soften the rhythm. Keep the full form for emphasis.",
                      "Contractions")
    elif voice.get("snippets"):
        samples = " ".join(voice["snippets"])
        if re.search(r"\b\w+['’](?:t|re|ve|ll|m)\b", samples, re.I):
            m = pattern(CONTRACTIONS).search(text)
            if m:
                note(m.span(), None, "Your samples use contractions. Enable them if this piece calls for the same register.", "Voice")

    lead = re.compile(r'''(?im)(?:^|(?<=[.!?])|(?<=[.!?]["”]))[ \t]*(?P<word>moreover|furthermore|additionally|in conclusion|to conclude|however|in summary),[ \t]+(?P<first>[a-z])''')
    for m in lead.finditer(text):
        if occupied[m.start("word")]:
            continue
        transition = m["word"].lower()
        if options.get("casual") and transition in ("however", "moreover", "furthermore", "additionally"):
            value = ("But " if transition == "however" else "And ") + m["first"]
        elif transition == "however":
            continue
        else:
            value = m["first"].upper()
        if occupied[m.end() - 1] or locked[m.end() - 1]:
            # Handle an adjacent suggestion without also replacing its first letter.
            if value.endswith(" " + m["first"]):
                note((m.start("word"), m.end("word") + 1), value[:-2], "Try a shorter transition.", "Transitions")
            else:
                note(m.span("word"), None, "Consider opening with the claim and removing this transition.", "Transitions")
        else:
            note((m.start("word"), m.end()), value, "Lead with the claim if the connection is already clear.", "Transitions")

    for m in re.finditer(r"\b(?:well known|long term|short term|high quality|real time|evidence based|state of the art)(?= (?:model|study|result|data|strategy|impact|plan|effect|change|analysis|tool|system|solution|policy|approach|method|process|service|product|decision)s?\b)", text, re.I):
        note(m.span(), m[0].replace(" ", "-"), "Join the compound modifier before the noun.", "Hyphenation")
    for m in re.finditer(r"\b(?:highly|widely|closely|carefully|strongly|fully|newly|poorly|publicly)-(?=\w)", text, re.I):
        note(m.span(), m[0][:-1] + " ", "An adverb ending in -ly rarely needs this hyphen.", "Hyphenation")

    for m in re.finditer(r"\b(?:countless|many people|various factors|some people|a variety of things|"
                         r"significant impact|numerous benefits|a lot of things|studies show|research suggests|"
                         r"experts agree|in many ways|game.changer|transformative|revolutionary|tapestry|"
                         r"testament|delve|robust)\b", text, re.I):
        if not any(occupied[m.start():m.end()]):
            note(m.span(), None, "Which specific example, observation or source supports this? Add one only if you can verify it.", "Specificity")
    for m in re.finditer(r"\b(?:it['’]s|it is|this is) not (?:just |only )?(?:about )?[^.!?\n]{1,120}?(?:,\s*|;\s*|—\s*)(?:but |it['’]s |it is |this is )", text, re.I):
        note(m.span(), None, "Try opening with the second claim. Keep the contrast only if it changes the meaning.", "Structure")
    for m in re.finditer(r"\b(?:[\w-]+ ){0,2}[\w-]+, [\w-]+(?: [\w-]+){0,2}(,?) and [\w-]+\b", text):
        note(m.span(), None, "This three-part list has a regular beat. Keep each item if it supplies a distinct detail.", "Cadence")
        if m[1] and options.get("relaxed") and text.count(", and ") >= 3:
            note(m.span(1), "", "Optional house style. Retain the serial comma if omission could confuse the list.", "Punctuation")
    bullets = list(re.finditer(r"(?m)^[ \t]*(?:[-*•]|\d+\.)[ \t]+\S[^\n]*", text))
    if len(bullets) >= 5:
        note(bullets[0].span(), None, "Consider combining related bullets into a short paragraph. Keep steps and checklists scannable.", "Structure")
    dashes = list(re.finditer(r"[ \t]?—[ \t]?", text))
    if len(dashes) >= 3:
        for m in dashes[1::2]:
            note(m.span(), ", " if options.get("relaxed") else None,
                 "Repeated dashes interrupt the rhythm. Try a comma for an aside or a full stop between complete thoughts.", "Punctuation")

    sentences = [m for m in SENTENCES.finditer(text) if WORDS.search(m[0])]
    counts = [len(WORDS.findall(m[0])) for m in sentences]
    last = -3
    for i, m in enumerate(sentences):
        if counts[i] >= 38:
            note(m.span(), None, "This sentence has %d words. Try splitting it where the subject or claim changes." % counts[i], "Cadence")
        trio = counts[i:i + 3]
        if len(trio) == 3 and i - last >= 3 and min(trio) >= 4 and max(trio) - min(trio) <= 2:
            note(m.span(), None, "Three sentences use %s words. Try a shorter opening or join two closely related ideas." % ", ".join(map(str, trio)), "Cadence")
            last = i
    if len(sentences) >= 4:
        openings = [tuple(WORDS.findall(m[0].lower())[:2]) for m in sentences]
        for phrase, freq in Counter(openings).most_common(3):
            if freq >= 3 and len(phrase) == 2:
                note(sentences[openings.index(phrase)].span(), None, "This opening repeats %d times. Try naming the actor or action first." % freq, "Structure")
        first, end = ({w for w in WORDS.findall(m[0].lower()) if len(w) > 3}
                      for m in (sentences[0], sentences[-1]))
        if len(first & end) >= 4 and len(first & end) / len(first | end) >= .55:
            note(sentences[-1].span(), None, "The ending closely echoes the opening. Consider closing with a consequence or next step.", "Structure")
    return sorted(items, key=lambda x: (x["start"], x["replacement"] is None, x["end"]))
