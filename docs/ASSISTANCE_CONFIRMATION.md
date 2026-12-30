# Does passage review work on different texts?

**Yes for finding some inserted passages. The browser still misses many AI edits and full drafts.** This is a paired regression check of the review tools in `12462dd` against `a68ac30`. The browser build is `2e2eecc30b545c21`. SG-2.3 Balanced, its model file and thresholds stayed frozen. There was no training or cutoff selection. None of these measurements apply to the separate Local research detector.

## Finding an inserted passage

The [first review](ASSISTANCE_REVIEW.md) found the inserted section in five of five examples. A larger test gave a more cautious estimate.

Each of 88 trials used three human passages from one source. In a second version we replaced one of them with a generated passage within 15% of its word count, preferring a similar length and domain. The insertion position came from a seeded hash before scoring. The other two passages were identical across versions. No source passage was reused across trials. The target position in each all-human control stayed the same. A hit required the midpoint of the highest-ranked peak's focus sentence to be inside the target. Missing peaks count as misses.

| Location | Mixed documents with a top hit | Matched human controls with a top hit |
| --- | ---: | ---: |
| Beginning | 12/29 | 2/29 |
| Middle | 19/32 | 5/32 |
| End | 16/27 | 3/27 |
| **Total** | **47/88 (53.4%)** | **10/88 (11.4%)** |
| Subset with same domain for both alternatives | 17/30 | 2/30 |

In 41 pairs only the generated replacement drew the strongest peak. In four pairs only the human control did. A two-sided exact paired sign test gives p ≈ 9.3 × 10⁻⁹ under exchangeable outcomes within independent pairs. This describes the constructed sample. Shared domains, different topics and writing registers can affect the result. A hit in a control means a reading cue at the same position. It has no effect on the verdict.

* Looking through up to three peaks located the generated section in 61/88 documents. The tool produced no peak anywhere in 22 mixed documents. It showed at least one peak in 34 human controls.
* The direction held in four of five human source groups. OASST was tied at 3/8 in each arm. The mixed documents received 72 human, 15 inconclusive and one AI-assisted verdict. The corresponding controls had 87 human verdicts and one inconclusive. Passage review is useful precisely because an isolated section can disappear in a whole-document scan.
* Draft comparison reconstructed both versions in 86/88 replacements. Two reached the bounded comparison fallback. No partial diff was treated as successful. For very different drafts, compare smaller sections.
* This tests document splices. It does not establish reliable detection of individual word changes or uninterrupted, topic-matched edits.

## Independent regression sample

We selected 784 eligible English documents, 80–360 words, from the existing SG30 test partition. We excluded available group, cluster, unit and normalized text matches with the earlier 1,988 documents, previous 30 and 240 checks, known training and calibration folds and development data. Selection used SHA-256 order with the prefix `confirmation-12462dd/`, one representative per available group and at most 60 per source and level. Some prior sources were exhausted. These are different examples from a previously used research split. Author and third-party pretraining independence cannot be verified. The paired tests above reuse a subset of these passages.

| Known class | N | Human verdict | Inconclusive | Any AI flag | Exact class | Documents with a peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Human | 264 | 256 | 8 | 0 (0%) | 256 | 41 |
| Light edit | 120 | 78 | 32 | 10 (8.3%) | 3 | 44 |
| Moderate edit | 157 | 39 | 68 | 50 (31.8%) | 39 | 88 |
| Generated | 243 | 84 | 102 | 57 (23.5%) | 10 | 147 |

A flag means any assisted or generated verdict. Inconclusive counts as a recall miss. Combined assisted recall was 60/277 (21.7%), previously 140/659 (21.2%). Light-edit recall fell from 15.1% and generated recall from 28.0% across samples. Even when weighting the earlier within-source rates by this sample's counts, the earlier light and generated rates were 11.5% and 26.7%. Neither run changed the detector. Zero alerts in 264 human controls cannot guarantee a zero false-positive rate. Only three human controls had an explicit negative English-learner tag, 63 had a positive tag and 198 lacked one.

The Quick TypeScript scorer ran in Node. All 784 reports retained their verdicts and were unchanged after running review calculations. The optional Ettin browser worker ran offline on the 210 inconclusive cases. At the previously tested 50% boundary, it would have added 45 assisted flags, 71 generated flags and three false human alerts. The model remains an optional second opinion with zero weight. [Counts by class, source and reported language background](../eval/results/assistance-confirmation.json) use the same schema as the first review.

## Fresh browser comparison

Playwright ran both production builds on 58 identical inputs after an offline restart. We verified exact editor text, a cleared previous result, SG-2.3 identity, Balanced mode and a completed scan. All 58 verdicts, binary scores, extents, confidence labels, heatmap entries and editor highlight classes matched. These included 32 sample documents, four matched pairs and a separate 18-case challenge.

For that challenge we chose one passage by deterministic hash from each of six Project Gutenberg books. The human sources were [Franklin](https://www.gutenberg.org/ebooks/148), [Thoreau](https://www.gutenberg.org/ebooks/205), [Carlyle](https://www.gutenberg.org/ebooks/1091), [Douglass](https://www.gutenberg.org/ebooks/202), [Keller](https://www.gutenberg.org/ebooks/2397) and [Gilman](https://www.gutenberg.org/ebooks/1952). We replaced one sentence in each with an AI rewrite. Six additional AI passages were written for this check in casual, professional, explanatory and narrative styles.

| Challenge | Both builds |
| --- | --- |
| Six historical human passages | Six human verdicts |
| Same passages with one sentence rewritten | Six human verdicts, all missed. Draft comparison reproduced every original and revision. |
| Six freshly generated passages | Four human and two inconclusive verdicts, all missed |

We found no matches for 44 non-overlapping 30-word probes from the 12 independent originals when searching the available training, calibration, development and test files. Shorter overlaps are possible. The six edits intentionally share material with their human originals.

This small challenge is a warning about generalization. A reassuring verdict is weak evidence of human authorship. Use the actual draft comparison when a previous version is available. No private texts or per-document predictions are included here.
