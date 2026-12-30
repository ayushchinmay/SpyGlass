# Archived 3.4.1 Balanced experiment

**Rejected before release.** This page describes the candidate as tested. The [broader audit](QUICK_RELIABILITY.md) found 21 additional false alerts, one extra light edit detected and no change in exact generation calls. The rule is confined to evaluation code.

The candidate checked for agreement across longer drafts before returning Inconclusive. This increases sensitivity, including some false alerts. The model weights, datasets, raw signals, Aggressive and Conservative decision rules, and 3.4 Local remain unchanged.

## Measured tradeoff

The same 1,485 English passages used for the [3.4 comparison](V3_4_COMPARISON.md) were replayed with the browser scoring code without profiles or personal calibration. A flag includes any assisted or generated verdict. Inconclusive stays in the denominator. Each percentage below is a fraction of its own row.

| Passage type | Count | 3.4.0 flags | 3.4.1 flags |
|---|---:|---:|---:|
| Human writing, lower is better | 355 | 2 (0.56%) | 5 (1.41%) |
| Raw generation | 675 | 234 (34.67%) | 304 (45.04%) |
| AI text run through a humanizer | 406 | 32 (7.88%) | 56 (13.79%) |
| Paraphrased AI text | 44 | 20 (45.45%) | 24 (54.55%) |
| Human drafts edited by AI | 5 | 0 | 0 |

All 70 additional raw generation flags were assisted verdicts. **Exactly 58 of 675 raw drafts received the AI-Generated label in each version.** All three additional human alerts were light flags in the same source group. The sample has only five human drafts edited by AI. These results do not establish improved detection of light edits.

For the 299 documents with archived Pangram results, Playwright confirmed every Balanced verdict from the scoring code. Human alerts stayed at 0/71. Raw generation flags rose from 54/144 to 69/144, humanized flags from 7/74 to 12/74 and paraphrased flags from 1/10 to 3/10. The original comparison table remains a record of 3.4.0.

Six user-provided examples were transcribed from screenshots and replayed privately in offline Chromium. The two historical human essays stayed human. The four generated passages produced one light, two moderate and one fully generated label. The screenshot text is absent from the repository. Some whitespace and characters differ from the originals. The examples informed the change and the public set has been examined before. Treat both as regression checks.

## Decision rule

The usual Balanced cutoff remains the midpoint of the model's 5% and 2% reference thresholds, about 91.4% on SG-2.3. At or below that cutoff, an otherwise inconclusive draft can receive a low-confidence alert only when all of these conditions hold.

- At least 160 assessed words and a document signal of at least 60%.
- Positive contributions from at least two of word patterns, character patterns and sentence structure.
- Edit intensity at least 0.45, length-weighted sentence evidence at least 40%, and disagreement at most 15%.

A light flag becomes moderate when both estimated edit extent and sentence evidence reach 45%. The added rule cannot assign AI-Generated. The scores are correlated. Detector agreement does not establish authorship. The overview separates the AI signal from estimated edit extent and warns about many short lines, including verse.

The existing [30-case Playwright matrix](../eval/results/ui-v2.3-341-balanced.json) still misses three quality groups covering human verdicts, generated verdicts and rewrite score reduction. The functional and mixed-localization groups pass. [Browser smoke results](../eval/results/v341-browser-balanced.json) cover the same fixtures.

Source credit goes to the [September 2026 WasItAIGenerated benchmark](https://github.com/wasitaigenerated/ai-text-detection-benchmark/tree/b9b05ea7923bbbcf54856a853eb3963da0fd9b4e/2026-09) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We filtered to eligible available English passages and recomputed aggregate results. Per-row text licenses remain with the source.
