"""Build a frozen, score-blind UI corpus without redistributing reference prose.

Run after preparing the filtered GRADTEX and audit partitions. This script does
not import SpyGlass, read predictions or open training, fit or calibration rows.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "data/sg22"
MANIFEST = ROOT / "tests/fixtures/eval_corpus.json"
BOOK = "https://www.gutenberg.org/cache/epub/75287/pg75287.txt"
LINKS = {
    "GRADTEX": "https://huggingface.co/datasets/elisabeth-pl-pl/GRADTEX/tree/553d859da0255d75a39c385c208f7522a2007f53",
    "Liang": "https://github.com/Weixin-Liang/ChatGPT-Detector-Bias/tree/1d05ed8242d4694a0ed7b73a79c52be8864470f9/Data_and_Results/Human_Data",
    "ELLIPSE": "https://github.com/scrosseye/ELLIPSE-Corpus",
    "Ghostbuster": "https://huggingface.co/datasets/polsci/ghostbuster-essay-cleaned/tree/953b44b7b1d8278a5c955ba0649846900cab4285",
    "OASST": "https://huggingface.co/datasets/OpenAssistant/oasst1/tree/fdf72ae0827c1cda404aff25b6603abec9e3399b",
    "Gutenberg": "https://www.gutenberg.org/ebooks/1661",
    "Chapman": "https://www.gutenberg.org/ebooks/75287",
    "original": "materialize.py",
}

# Synthetic, original GPT writing for this evaluation. No personal details or
# unpublished user drafts. The MBA continuation is a splice, not an application.
MBA = """At Ross, I would like to test those assumptions through a consulting project with a regional manufacturer. My first question would be how often a late order actually costs the plant a customer. To answer it, I would compare service records with renewal data, then ask the sales team to review the exceptions. Moreover, I would spend a shift with the people who schedule the machines. A recommendation that looks sensible in a spreadsheet can make a difficult week on the shop floor even worse.

I want my classmates to challenge the way I present those tradeoffs. When I return to consulting, I hope to give each client a practical way to decide which improvement deserves its next dollar and how to tell whether the investment worked."""
EMAILS = [
    """Hi Jordan,

Thank you for sharing the preliminary evaluation of the new intake process. I reviewed the submissions from all 12 service centers, and it is worth noting that the overall improvement in response time was concentrated in the three largest locations. The smaller sites still experienced a significant delay between receipt of a request and assignment to a reviewer.

In order to better understand this discrepancy, please send me a breakdown of the open cases by location, the date of the most recent update and the team responsible for the next step. Moreover, I would appreciate a short explanation of any changes to local staffing arrangements that may have affected the results. Please remove customer names and contact information before sharing the file.

I will use the information to prepare a recommendation for Thursday’s planning meeting. If the data is not available by Wednesday afternoon, a brief summary of the outstanding items will be sufficient. We can schedule a follow-up discussion once the remaining records have been verified.

Thanks for your help,
Avery""",
    """Hello team,

I am writing to provide an update on the upcoming migration of the research archive. The first transfer is scheduled for October 14, and the archive will remain available in read-only mode throughout the maintenance window. This approach will allow the team to verify the integrity of each collection while minimizing disruption to ongoing projects.

Before the migration begins, please review the permissions on your shared folders and confirm that each collection has an assigned owner. Furthermore, please make sure that any temporary exports are clearly labeled so the migration team can distinguish them from permanent records. It is important to note that files stored exclusively on individual workstations will not be included in the transfer.

After the migration, we will conduct a review of the access logs and compare the file counts against the original inventory. If you encounter a missing document or an unexpected permissions error, please report the collection identifier and the approximate time of the incident to the help desk.

Thank you for your cooperation and for your continued commitment to the quality of our research data.

Best regards,
Robin""",
]


def digest(text):
    return sha256(text.encode("utf8")).hexdigest()


def normal(text):
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def read_rows(split):
    with (ROOT / "eval/rows" / (split + ".jsonl")).open(encoding="utf8") as handle:
        for line in handle:
            r = json.loads(line)
            if r["source"] in LINKS:
                r["text"] = normal(r["text"])
                r.update(split=split, sha256=digest(r["text"]))
                yield r


def chapter(fetch):
    path = PRIVATE / "pg75287.txt"
    if not path.exists() and fetch:
        with urlopen(BOOK, timeout=45) as response:
            raw = response.read(2_000_000)
        if b"Chickadee" not in raw:
            raise RuntimeError("Unexpected Gutenberg response.")
        path.write_bytes(raw)
    if not path.exists():
        raise SystemExit("Run with --fetch-book to download Gutenberg #75287 into ignored storage.")
    text = path.read_text(encoding="utf-8-sig")
    start = text.index("A few moments’ search revealed a stub")
    end = text.index("[Illustration: 27.", start)
    body = text[start:end].replace("^{27}", "")
    return "\n\n".join(" ".join(p.split()) for p in body.strip().split("\n\n"))


def cut(text, target, tail=False):
    stops = [m.end() for m in re.finditer(r"""[.!?]["”’']?(?=\s)""", text)]
    if not stops:
        return ""
    chunks = [text[i:].strip() if tail else text[:i].strip() for i in stops]
    return min(chunks, key=lambda s: abs(len(s.split()) - target))


def generate(fetch):
    test, audit = list(read_rows("test")), list(read_rows("audit"))
    results, used = [], set()

    def add(code, label, description, text, sources, *, ai_start=None, polished=False):
        inputs = []
        for r in sources:
            if isinstance(r, str):
                inputs.append(dict(source=r, url=LINKS[r]))
            else:
                used.add(r["group"])
                entry = {k:r[k] for k in ("source", "split", "domain", "scenario", "generator", "group", "sha256")}
                entry["url"] = LINKS[r["source"]]
                inputs.append(entry)
        result = dict(id=code, label=label, description=description, polished=polished,
                      inputs=inputs, words=len(text.split()), sha256=digest(text), text=text)
        if ai_start is not None:
            # Browser selection offsets and highlighted DOM ranges use UTF-16 code units.
            result["ai_start"] = len(text[:ai_start].encode("utf-16-le")) // 2
            result["ai_fraction"] = round(len(text[ai_start:].split()) / len(text.split()), 5)
            assert .35 <= result["ai_fraction"] <= .65
        results.append(result)

    def order(rows, code):
        return sorted(rows, key=lambda r: digest("spyglass-wave2/" + code + "/" + r["sha256"]))

    def pick(code, label, description, source, domain, scenario, generator=None, bounds=(210,400),
             *, polished=False, requires=None):
        candidates = test if source == "GRADTEX" else audit
        q = [r for r in candidates if r["source"] == source and r["domain"] == domain
             and r["group"] not in used and r["scenario"] == scenario
             and (generator is None or r["generator"] == generator)
             and bounds[0] <= len(r["text"].split()) <= bounds[1]
             and (not requires or re.search(requires, r["text"], re.I))
             and "http" not in r["text"] and "***" not in r["text"]]
        if not q:
            raise ValueError("Missing eligible source for " + code)
        r = order(q, code)[0]
        assert r["label"] == {"light": "assisted", "generated": "ai"}.get(label, label)
        add(code, label, description, r["text"], [r], polished=polished)

    add("H01", "human", "Frank M. Chapman, 1900. Photographing a chickadee. Reflowed, illustration marker removed.",
        chapter(fetch), ["Chapman"], polished=True)
    pick("H02", "human", "Polished college admissions essay", "Liang", "CollegeEssay", "human",
         bounds=(250,500), polished=True)
    pick("H03", "human", "Student natural language processing report", "Liang", "CS224N", "human", bounds=(180,500))
    pick("H04", "human", "TOEFL learner essay", "Liang", "TOEFL", "human", bounds=(90,175))
    pick("H05", "human", "English learner argument", "ELLIPSE", "essay", "human")
    pick("H06", "human", "Contributor conversation", "OASST", "conversation", "contributor", bounds=(180,400))
    pick("H07", "human", "Student essay", "Ghostbuster", "essay", "human", bounds=(180,500))
    pick("H08", "human", "Conan Doyle, classic fiction excerpt", "Gutenberg", "classic-1661", "classic")
    pick("H09", "human", "First-person narrative", "GRADTEX", "fiction", "human", requires=r"\bI\b")
    pick("H10", "human", "Technical science prose", "GRADTEX", "science", "human", bounds=(180,400))

    pick("L01", "light", "GPT-4 polished TOEFL essay", "Liang", "TOEFL", "polish", bounds=(90,175))
    pick("L02", "light", "Token-level science polish", "GRADTEX", "science", "polish_token", "gpt-5.4-mini")
    pick("L03", "light", "Token-level review polish", "GRADTEX", "reviews", "polish_token", "gemini-3.5-flash")
    pick("L04", "light", "Sentence-level fiction polish", "GRADTEX", "fiction", "polish_sentence", "gemma-4-31b-it")
    pick("L05", "light", "Sentence-level news polish", "GRADTEX", "news", "polish_sentence", "mistral-small-3.2-24b-instruct")

    # True synthetic boundaries, independent of the classifier's segmentation.
    humans = {r["group"]: r for r in test if r["label"] == "human"}
    for n, domain in enumerate(["news", "reviews", "conversations", "news"], 1):
        code = f"M{n:02}"
        eligible = [r for r in test if r["scenario"] == "generate_topic" and r["domain"] == domain
                    and r["group"] in humans and r["group"] not in used]
        for ai in order(eligible, code):
            human = humans[ai["group"]]
            target = min(170, min(len(human["text"].split()), len(ai["text"].split())) // 2)
            if target < 95:
                continue
            prefix = cut(human["text"], target)
            suffix = cut(ai["text"], target, tail=True)
            a, b = len(prefix.split()), len(suffix.split())
            if a + b < 190 or not .4 <= b / (a + b) <= .6:
                continue
            add(code, "moderate", "Same-source human opening and generated ending, " + domain,
                prefix + "\n\n" + suffix, [human, ai], ai_start=len(prefix) + 2)
            break
        else:
            raise ValueError("Missing matched pair for " + code)
    business = [r for r in audit if r["domain"] == "CollegeEssay" and r["label"] == "human"
                and r["group"] not in used and len(re.findall(r"\bbusiness\b", r["text"], re.I)) >= 3]
    source = order(business, "M05")[0]
    prefix = cut(source["text"], len(MBA.split()))
    add("M05", "moderate", "Business essay opening joined to a new GPT-written Ross consulting continuation",
        prefix + "\n\n" + MBA, [source, "original"], ai_start=len(prefix) + 2)

    for i, (family, domains) in enumerate([
        ("gpt-5.4-mini", ["news","science"]), ("claude-sonnet-4.6", ["science","knowledge"]),
        ("gemini-3.5-flash", ["news","reviews"]), ("qwen3.5-27b", ["knowledge","science"]),
    ]):
        for j, domain in enumerate(domains):
            pick(f"G{2*i+j+1:02}", "generated", f"{family} topic generation, {domain}",
                 "GRADTEX", domain, "generate_topic", family)
    for code, text, title in zip(["G09","G10"], EMAILS, ["Intake evaluation", "Archive migration"]):
        add(code, "generated", "Original GPT email, " + title, text, ["original"])

    assert Counter(r["label"] for r in results) == dict(human=10, light=5, moderate=5, generated=10)
    assert len({r["sha256"] for r in results}) == len(results)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch-book", action="store_true", help="Fetch public-domain Gutenberg #75287 only if missing.")
    parser.add_argument("--freeze", action="store_true", help="Create the original manifest. Never overwrites an existing file.")
    args = parser.parse_args()
    PRIVATE.mkdir(exist_ok=True, parents=True)
    fixtures = generate(args.fetch_book)
    manifest = [{k:v for k,v in row.items() if k != "text"} for row in fixtures]
    if args.freeze:
        with MANIFEST.open("x", encoding="utf8", newline="\n") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
            f.write("\n")
    public = [r for r in json.loads(MANIFEST.read_text(encoding="utf8")) if r.get("suite") != "strict"]
    if public != manifest:
        raise SystemExit("Corpus hash or provenance changed. Check inputs against the frozen manifest.")
    (PRIVATE / "fixtures.json").write_text(json.dumps(fixtures, ensure_ascii=False), encoding="utf8")
    print("Materialized 30 frozen cases. Manifest SHA-256", digest(json.dumps(manifest, sort_keys=True)))
