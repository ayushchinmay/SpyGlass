"""Clause- and sentence-level English editing passes shared by both tools."""
from __future__ import annotations

import re

from backend.detection.features import spans, WORD

_PREFIX = re.compile(
    r"^(?:(?:moreover|furthermore|additionally|in conclusion|to conclude|in summary|in addition),[ \t]+){0,4}"
    r"(?:(?:it is|it['’]s) (?:worth noting|important to (?:note|recognize|acknowledge)) that[ \t]+)?", re.I)
_VERB = re.compile(
    r"\b(?:(conducts?|conducted|performs?|performed|carry out|carries out|carried out) an? "
    r"(analysis|assessment|comparison|evaluation|examination|inspection|investigation|measurement|review|test) of"
    r"|(makes?|made) an? (decision|attempt)(?= to\b)|(brings? about|brought about) a (reduction) in)\b", re.I)
_FORMS = {
    "analysis": ("analyze", "analyzes", "analyzed"), "assessment": ("assess", "assesses", "assessed"),
    "comparison": ("compare", "compares", "compared"), "evaluation": ("evaluate", "evaluates", "evaluated"),
    "examination": ("examine", "examines", "examined"), "inspection": ("inspect", "inspects", "inspected"),
    "investigation": ("investigate", "investigates", "investigated"), "measurement": ("measure", "measures", "measured"),
    "review": ("review", "reviews", "reviewed"), "test": ("test", "tests", "tested"),
    "decision": ("decide", "decides", "decided"), "attempt": ("try", "tries", "tried"),
    "reduction": ("reduce", "reduces", "reduced"),
}
_SUBJECT = re.compile(r"^(We|I|They|She|He|It|You|The (?:team|project|system|study|report|company|program|model|tool|"
                      r"analysis|researchers|authors|participants)) ([a-z][a-z']*)\b")
_SIMPLE = re.compile(r"(?:use|test|record|check|compare|find|see|note|save|collect|observe|measure|run|choose|chose|"
                     r"made|make|found|saw|ran|read|write|wrote|take|took|build|built|show|add|track|log|report|monitor|"
                     r"improve|help|reduce|support|provide|allow|focus|offer|promote|design|create|increase|work|respond|"
                     r"process|analy[sz]e|conduct|perform|evaluate|assess|handle|examine|send|receive|gather|study|plan|[a-z]+ed)(?:s|es)?")
_CONNECTIVE = re.compile(r"(?:;|,[ \t]+(and|but|yet))[ \t]+(we|I|you|he|she|they|it|this|that|these|those|the|a|an|there)\b", re.I)
_GERUND = {"implementation": "implementing", "utilization": "using", "adoption": "adopting",
           "evaluation": "evaluating", "integration": "integrating", "development": "developing"}
_SUBJECT_NOUN = re.compile(r"\bthe (implementation|utilization|adoption|evaluation|integration|development) of "
                          r"(?=[\w -]{2,80} (?:can|could|may|might|will|would|helps|improves|reduces)\b)", re.I)
_AUX = set("will would can could should may might is was are were has have had did does do must became".split())


def _initial(text):
    return text[:1].upper() + text[1:]


def _independent(subject, rest):
    terms = WORD.findall(rest[:70].lower())
    verbs = terms[1:4] if subject.lower() in ("the", "a", "an") else terms[:2]
    return any(t in _AUX or _SIMPLE.fullmatch(t) for t in verbs)


def discourse(text, locked, voice, style="advisor"):
    """Yield non-destructive proposals in original Python code-point offsets."""
    maximum = {"creative": 25, "concise": 30, "technical": 24, "academic": 36, "conversational": 21, "advisor": 27}[style]
    mean = re.search(r"(\d+(?:\.\d+)?) words", " ".join(voice.get("traits", [])))
    if mean:
        maximum = round((maximum + max(18, min(42, 1.5 * float(mean[1])))) / 2)
    parts = [(a, b, text[a:b], len(WORD.findall(text[a:b]))) for a, b in spans(text)]
    merged = -1
    for i, (a, b, sentence, n) in enumerate(parts):
        lead = _PREFIX.match(sentence)[0]
        if lead:
            first = WORD.match(sentence, len(lead))
            if first:
                initial = _initial(first[0])
                if initial == first[0]:
                    yield (a, a + len(lead)), "", "Start with the substantive claim and remove empty framing.", "Transitions"
                else:
                    yield (a, a + first.end()), initial, "Start with the substantive claim and remove empty framing.", "Transitions"
        if n >= maximum and len(sentence) <= 4096 and not re.match(r"(?:if|unless|whether|while|although|because|when|until)\b", sentence, re.I):
            cuts = []
            for m in _CONNECTIVE.finditer(sentence):
                left, right = sentence[:m.start()], sentence[m.end():]
                if not _independent(m[2], right) or any(locked[a + m.start():a + m.end()]):
                    continue
                if len(WORD.findall(left)) < 7 or len(WORD.findall(right)) < 5:
                    continue
                if re.search(r"\b(?:both|either|neither|not only|between|if|whether)\b", left, re.I):
                    continue
                if re.search(r'[(\[{"“][^)\]}"”]*$', left):
                    continue
                cuts.append(m)
            if cuts:
                cut = min(cuts, key=lambda m: abs(m.start() - len(sentence) / 2))
                contrast = (cut[1] or "").lower() in {"but", "yet"}
                link = ("However, " if style == "academic" else "But ") if contrast else ""
                value = ". " + link + (cut[2] if link else _initial(cut[2]))
                yield (a + cut.start(), a + cut.end()), value, f"This sentence has {n} words. Give the second clause its own sentence.", "Cadence"
        if i == 0 or i - 1 == merged:
            continue
        _, end, previous, k = parts[i-1]
        if n + k > min(maximum, 24) or min(n, k) < 3 or not previous.endswith(".") or not sentence.endswith("."):
            continue
        if not re.fullmatch(r"[ \t]+", text[end:a]) or re.search(r"[,;:—]|\b(?:not|never|no|if|unless|because|when|after|before|only)\b", previous + " " + sentence, re.I):
            continue
        one, two = _SUBJECT.match(previous), _SUBJECT.match(sentence)
        if one and two and one[1] == two[1] and _SIMPLE.fullmatch(one[2]) and _SIMPLE.fullmatch(two[2]):
            merged = i
            yield (end - 1, a + len(two[1])), " and", "Let the same subject carry the two actions.", "Repeated opening"
    for m in _SUBJECT_NOUN.finditer(text):
        value = _GERUND[m[1].lower()] + " "
        yield m.span(), _initial(value) if m[0][0].isupper() else value, "Name the activity directly.", "Direct verbs"
    for m in _VERB.finditer(text):
        verb, noun = [v.lower() for v in m.groups() if v]
        tense = 2 if re.search(r"ed(?: out)?$|^made$|^brought", verb) else 1 if re.search(r"s(?: out| about)?$", verb) else 0
        value = _FORMS[noun][tense]
        yield m.span(), _initial(value) if m[0][0].isupper() else value, "Let the verb carry the action. The subject and tense stay the same.", "Direct verbs"


def revise(text, style, voice, protect):
    # Re-segment after stripping opener text so nearby nominalizations and
    # repeated subjects remain eligible and every offset still matches.
    for leads in (True, False):
        mask = protect(text, voice)
        chunks, last = [], 0
        for (a, b), value, _, category in sorted(discourse(text, mask, voice, style)):
            if (category == "Transitions") != leads or a < last or any(mask[a:b]):
                continue
            chunks.extend((text[last:a], value))
            last = b
        text = "".join(chunks) + text[last:]
    return text
