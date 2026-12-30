# SpyGlass against Pangram, GPTZero and ZeroGPT

This report records 3.4.0. The [unreleased decision rule](V3_4_1_BALANCED.md) was replayed on the same inputs and removed after a [broader audit](QUICK_RELIABILITY.md).

**Quick scan catches more AI at a substantial cost to human writers.** In the 299-document comparison, Quick Strict found 11 more raw AI drafts than Pangram did and falsely flagged 13 more human texts. SpyGlass 3.4 Local reduced those 13 false alerts to two, but found 40 fewer raw drafts than Pangram. Neither SpyGlass engine is ready to establish authorship.

Quick Strict is labeled **Aggressive (higher false alerts)** in SpyGlass 3.4. **Balanced** is now the browser default. The tables use the original model outputs with no personal adjustments.

## What was tested

We replayed the [September 2026 WasItAIGenerated dataset](https://github.com/wasitaigenerated/ai-text-detection-benchmark/tree/b9b05ea7923bbbcf54856a853eb3963da0fd9b4e/2026-09). Its [dataset card](https://huggingface.co/datasets/wasitaigeneratedcom/ai-detector-benchmark-2026-09) dates third-party readings to September 24–25. These are archived verdicts from the benchmark provider. We ran SpyGlass afresh offline. This cannot establish performance of newer implementations such as [Pangram 4.2](https://www.pangram.com/blog/is-pangram-accurate). No account, paid API, or private text was used.

Of 2,572 records, 1,595 included text, 1,561 included English text and 1,485 met the 3.4 English check and 80 cleaned word minimum. Of the 513 with Pangram results, 307 supplied English text and 299 met the same eligibility check. The 299 rows had outputs for every comparator. Filtering used availability, language and length before looking at SpyGlass predictions. Every supplied text used in the replay matched its published SHA-256.

## Same 299 documents for all tools

The primary measure is any AI involvement. A commercial AI or mixed label and a SpyGlass generated or assisted verdict count as flags. Review and Inconclusive stay in the denominator and count as neither a detection nor a false alert. The categories have different definitions across products. These figures compare alerts a reader sees, without assuming that scores are interchangeable.

| Detector | Human false alerts ↓ (71) | Raw AI caught ↑ (144) | Humanized AI caught ↑ (74) | Paraphrased AI caught ↑ (10) | Reviews (299) |
|---|---:|---:|---:|---:|---:|
| Pangram | 0 (0%) | 118 (81.9%) | 37 (50.0%) | 7 (70%) | 0 |
| GPTZero | 0 (0%) | 124 (86.1%) | 20 (27.0%) | 6 (60%) | 0 |
| ZeroGPT | 9 (12.7%) | 77 (53.5%) | 22 (29.7%) | 6 (60%) | 0 |
| Quick Strict | 13 (18.3%) | 129 (89.6%) | 41 (55.4%) | 4 (40%) | 0 |
| Quick Balanced | 0 (0%) | 54 (37.5%) | 7 (9.5%) | 1 (10%) | 83 |
| Quick Conservative | 0 (0%) | 52 (36.1%) | 6 (8.1%) | 1 (10%) | 86 |
| 3.4 Local Strict | 2 (2.8%) | 78 (54.2%) | 17 (23.0%) | 4 (40%) | 42 |

Zero false alerts in 71 is compatible with a population rate up to about 5.1% under a two-sided 95% Wilson interval for independent observations. Source clustering, text availability and selection limit generalization further. A single error changes the paraphrased result by 10 points. The benchmark operator sells a competing detector. The table excludes its in-house systems.

### What each product actually called the raw AI drafts

| Detector | Generated or AI | Assisted or mixed | Review or inconclusive | Human |
|---|---:|---:|---:|---:|
| Pangram | 61 | 57 | 0 | 26 |
| GPTZero | 88 | 36 | 0 | 20 |
| ZeroGPT | 31 | 46 | 0 | 67 |
| Quick Strict | 60 | 69 | 0 | 15 |
| Quick Balanced | 12 | 42 | 59 | 31 |
| Quick Conservative | 12 | 40 | 61 | 31 |
| 3.4 Local Strict | 36 | 42 | 33 | 33 |

The high Quick recall includes 69 raw generations labeled as assisted. Under the source benchmark’s narrower AI-only rule, GPTZero leads with 88/144 (61.1%), followed by Pangram at 61/144 (42.4%) and Quick Strict at 60/144 (41.7%). Under that rule, all seven rows flagged zero of 71 humans as fully AI-generated. Twelve of Quick’s 13 human alerts were light assistance. That distinction matters to anyone reading a verdict about a real person.

## Wider cross-check

These larger subsets include the 299 cases. Each group below shares inputs across its listed tools. Pangram lacks scores for the additional texts.

| Subset | Tool | Human false alerts | Raw AI caught | Humanized AI caught | Paraphrased AI caught |
|---|---|---:|---:|---:|---:|
| 584 | GPTZero | 0/72 | 159/189 | 75/279 | 35/44 |
| 584 | ZeroGPT | 9/72 | 101/189 | 86/279 | 27/44 |
| 584 | Quick Strict | 14/72 | 168/189 | 155/279 | 31/44 |
| 584 | 3.4 Local | 2/72 | 100/189 | 59/279 | 31/44 |
| 1,485 | ZeroGPT | 43/355 | 354/675 | 123/406 | 27/44 |
| 1,485 | Quick Strict | 64/355 | 588/675 | 244/406 | 31/44 |
| 1,485 | 3.4 Local | 3/355 | 350/675 | 95/406 | 31/44 |

**Assisted writing remains unresolved.** Humanized text starts with AI. A human draft polished by AI is a different task. The 1,485 include only five such drafts, none scored by Pangram or GPTZero. Quick flagged one, 3.4 Local flagged zero, and ZeroGPT flagged two. The [internal regression audit](V3_4_AUDIT.md) measured 420/1,482 (28.3%) on light editing. Those samples have no matched commercial readings.

## Where reliability breaks

- **False assistance labels.** Quick Strict flagged 23/70 human speeches, 14/83 learner texts and 1/78 essays. Of its 64 false alerts, 55 were light. Evaluate the light label separately on a fresh development set with genuine light edits, speeches, technical prose and learner writing. Measure the loss of true edits alongside any reduction in false alerts.
- **Local missed generations.** On 144 common raw drafts, Pangram flagged 51 missed by Local and Local flagged 11 missed by Pangram. Pangram flagged 29 of Local’s 33 reviews. Even promoting every review to an alert would reach only 111/144 and raise human alerts to 5/71. The models need better discrimination beyond a threshold change.
- **Generator coverage.** On the wider raw set, Quick and Local respectively flagged 214 and 118 of 239 OpenAI outputs, 74 and 57 of 77 Google outputs, and 104 and 60 of 122 Anthropic outputs. These are source-provided generator labels. The groups differ in length and topic. Prioritize independent tests by generator, domain and length.
- **Practical use.** Treat Quick Strict as a screening aid. Check source notes, drafts and revision history before acting. Balanced sharply reduces alerts but leaves 59 of 144 raw drafts inconclusive. No threshold or model was changed during this comparison.

## Reproduction and limits

The [row-level results](../eval/results/v34-external.json) contain identifiers, hashes, verdicts, group summaries and the overlap check. No source paragraphs are included. The original benchmark and results are by WasItAIGenerated under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with source-specific text licenses. This analysis filters English rows, groups labels and adds SpyGlass predictions.

Place the [pinned parquet](https://raw.githubusercontent.com/wasitaigenerated/ai-text-detection-benchmark/b9b05ea7923bbbcf54856a853eb3963da0fd9b4e/2026-09/benchmark_2026-09.parquet) at `data/sg34/comparison/benchmark.parquet`. Run from the repository root with the existing research checkpoints, development files, CUDA PyTorch, PyArrow, Chromium and built Pages bundle. Keep each run’s output directory separate. This is a research replay, and weights and training data are excluded from the public app.

```powershell
.venv\Scripts\python.exe -B eval/v34_external.py prepare
node frontend/qa34external.mjs
node frontend/qa34external.mjs balanced
node frontend/qa34external.mjs conservative
.venv\Scripts\python.exe -B eval/v34_external.py replay
.venv\Scripts\python.exe -B eval/v34_external.py report
.venv\Scripts\python.exe -B -m pytest -q tests/test_external_replay.py
```

Playwright used an offline reload, checked each pasted document against its input, required the preceding score to disappear, and verified Quick SG-2.3 and the displayed sensitivity. The 3.4 run used the frozen research model with CUDA backbone inference and CPU token readout. Six pilot verdicts agreed with CPU. This is a smoke check, not a numerical parity claim. The published web editor defaults to Quick.

No case- and whitespace-normalized full-document matches appeared against the nine available local training, calibration and mirror files listed in the JSON. That check cannot exclude partial matches, pretraining exposure, or overlap with other data sources. Keep this benchmark separate from future fitting.
