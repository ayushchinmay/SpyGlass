# Recalibrating Quick Balanced

**Local result.** This study compares the browser engine at `7b2c554` with a new Balanced boundary. More fully generated documents triggered an alert. Assistance detection is still weak, especially when one sentence changes. The six original AI drafts and six single-sentence revisions were missed again. Neither the Python research models nor public GitHub Pages changed.

## What changed

On eligible English SG-2.3 scans without a reference profile, retain all original alerts. For a document that would otherwise be human or inconclusive, add a **low-confidence light alert** if 0.80 × document signal + 0.20 × word-weighted sentence signal exceeds 0.707. This quantity ranks cases for review. It is neither a probability of authorship nor the percentage of words edited. A new alert uses the least severe existing label. It does not establish the amount of assistance.

The original score, edit extent, sentence scores and text highlighting remain intact. Engine breakdown explains the decision. Short or unsupported inputs, profile scans, paired detectors, Aggressive and Conservative keep their prior paths. Personal feedback can still shift the document component. The optional Ettin signal has no vote. No new model download or inference server is required.

For a human verdict, **Compare with original** opens the in-memory comparison. The word differences and affected lines are evidence of revision. They cannot tell who edited the text.

## Held-out browser-engine comparison

A hit means any light, moderate or generated label. Inconclusive remains a miss for recall. All sample counts are documents, including paired versions of the same human source. These rows are correlated. The test contains 3,620 eligible documents.

| Ground truth | N | Prior alerts | Recalibrated alerts | Prior → new inconclusive |
| --- | ---: | ---: | ---: | ---: |
| Human | 993 | 2 (0.20%) | 11 (1.11%) | 95 → 86 |
| One AI-revised sentence | 471 | 0 | 9 (1.91%) | 32 → 23 |
| Light editing | 405 | 1 (0.25%) | 8 (1.98%) | 22 → 15 |
| Moderate editing | 471 | 6 (1.27%) | 29 (6.16%) | 93 → 70 |
| Assisted, combined | 1,347 | 7 (0.52%) | 46 (3.41%) | 147 → 108 |
| Fully generated | 1,280 | 583 (45.55%) | 898 (70.16%) | 580 → 265 |

No existing alert was removed. All new alerts came from the inconclusive group. The exact **AI-Generated** label remained at 58/1,280 (4.53%). Reporting only the higher any-AI recall would hide the poor severity classification.

**Paired check.** Of the nine single-sentence hits, four human originals already triggered the recalibrated rule. Only five pairs changed from clear to flagged, with zero changes in the opposite direction (two-sided paired exact p = 0.0625). Light revisions had four edit-only hits and zero original-only hits (p = 0.125). Moderate revisions had 26 versus one. The single and light results do not establish reliable discrimination. All nine single-sentence hits were abstracts. There were none in essays or news. Direct comparison reconstructed both drafts for 471/471 single-sentence pairs.

### Fully generated texts by model family

Each of 320 prompt seeds contributed one text per family. Two corpus-labeled model versions per family contributed 160 texts each. These are benchmarks of any AI detection, separate from identification by the optional fingerprint classifier.

| Family and model labels | Prior | Recalibrated |
| --- | ---: | ---: |
| OpenAI GPT-5 and GPT-5.2 | 74/320 (23.1%) | 160/320 (50.0%) |
| Claude Opus 4.6 and 4.7 | 84/320 (26.3%) | 169/320 (52.8%) |
| Gemini 2.5 Flash and 3 Flash Preview | 222/320 (69.4%) | 297/320 (92.8%) |
| Mistral Small 24B 2501 and Small 3.1 2503 | 203/320 (63.4%) | 272/320 (85.0%) |

The generator names are supplied by the corpus. OpenAI GPT labels do not confirm use of a particular ChatGPT interface. There were no requests to live model providers. Format, task, text length and model version matter. Differences here do not rank all writing from these services.

### Human controls and historical regressions

| Human source | Prior false alerts | Recalibrated |
| --- | ---: | ---: |
| Wikipedia | 1/361 | 6/361 |
| Books | 1/161 | 1/161 |
| Research abstracts | 0/185 | 4/185 |
| Essays | 0/170 | 0/170 |
| News | 0/116 | 0/116 |

The earlier [1,988-document review](ASSISTANCE_REVIEW.md) and [784-document confirmation](ASSISTANCE_CONFIRMATION.md) were replayed after the calibration was locked. These are historical controls, excluded from fitting.

| Previous set | Human false alerts | Assisted hits | Generated hits |
| --- | ---: | ---: | ---: |
| 1,988 | 3 → 16 of 750 | 140 → 233 of 659 | 162 → 251 of 579 |
| 784 | 0 → 2 of 264 | 60 → 98 of 277 | 57 → 101 of 243 |

In the first replay OASST rose from 2 to 7 flags per 100 and Ghostbuster from 1 to 5 per 76. Both exceed 5% in those subgroups. Both new false alerts in the second replay were Liang human texts. Earlier corpora have different definitions of assistance. Do not compare these recall percentages as though they sampled the same population. No fairness or unseen-writer guarantee follows.

## Data and isolation

* The [HAT-Bench source](https://huggingface.co/datasets/HAT-Baselines/HAT-Bench/tree/3a278fa232d2f9bc48d41863c95dad9d9706e83e) provided original essays, news and abstracts plus GPT-5.4 revisions. The first 90,000,000 bytes of the Gemini 2.5 Flash essays file supplied complete test families where available. Each group uses a single generator. Single edits substitute one changed, labeled v1 sentence with aligned sentence counts into the original, selected deterministically before scoring. Light uses the actual v1 revision with a positive labeled token ratio up to 35%. Moderate takes the available v1–v6 revision closest to 50%, between 35% and 75%. Duplicate variants were removed. The release card identifies the corpus as Apache-2.0.
* [WikiText-2 raw](https://huggingface.co/datasets/Salesforce/wikitext/tree/b08601e04326c79dfdd32d625aee71d232d685c3/wikitext-2-raw-v1) contributed historical Wikipedia prose. The study split the corpus training file by article, selected one paragraph per article and normalized punctuation spacing. This corpus predates modern chat assistants. It does not establish the provenance of current Wikipedia edits.
* Project Gutenberg supplied 21 books assigned by work and author to calibration, development and test. Up to 18 excerpts per work were selected by hash. The nine test books were [The Jungle Book](https://www.gutenberg.org/ebooks/236), [Little Women](https://www.gutenberg.org/ebooks/514), [The Legend of Sleepy Hollow](https://www.gutenberg.org/ebooks/41), [The Mysterious Affair at Styles](https://www.gutenberg.org/ebooks/863), [The Moccasin Maker](https://www.gutenberg.org/ebooks/6600), [The Brothers Karamazov](https://www.gutenberg.org/ebooks/28054), [The Secret Garden](https://www.gutenberg.org/ebooks/113), [Dubliners](https://www.gutenberg.org/ebooks/2814), [Gulliver's Travels into Several Remote Nations of the World](https://www.gutenberg.org/ebooks/829). Unknown exposure in pretraining or other projects cannot be ruled out.
* [MAABench](https://huggingface.co/datasets/ming9999/maabench/tree/1d92517f263cf56a75424fd4bcdae504dd9a7770), CC BY-NC 4.0, supplied test-only generated texts from its ID test and version test-1 partitions, using different seeds. Its data never entered the calibration search. This study did not use MAA1 to assign labels. See [attribution](../MODEL_LICENSE). No sample texts or checkpoints accompany the results.

The study kept English passages of 90–425 whitespace-delimited words and applied the existing detector eligibility check. It grouped prompt siblings, original/edit variants, books and articles before scoring. Beginning, middle and end 24-word probes removed 15 groups matching previous data and two sharing probes. TF-IDF cosine similarity at 0.85 across retained variants found no further cross-group matches. Partial overlap outside probes and missing author IDs remain limitations.

## Reproduction and boundaries

The [selection code](../eval/calibrate_balanced.py) uses 1,696 calibration rows and 1,183 development rows. A fixed grid considered the document signal alone and simple blends with sentence evidence, local peaks, intensity or extent. It capped additional calibration alerts at 2% overall and 3% per human source. Development limits were 3.5% overall and 5% per source. Selection rewards additional hits over the matched originals, with weights 40%, 40% and 20% for single, light and moderate edits. Development showed zero net gain on single and light revisions. The moderate-edit gain broke the tie. The chosen rule was hash-locked before test scoring. There was no tuning on either earlier challenge.

The fresh test required higher assisted and generated any-AI recall, retention of prior alerts, pooled human false alerts at most 3.5%, and at most 5% on each human source with at least 40 examples. Those criteria passed. The [aggregate audit](../eval/results/balanced-calibration.json) contains source counts, model identifiers, split hashes and the locked parameters.

The browser TypeScript engine ran in Node. The resulting scores were replayed through the actual browser decision function. Playwright separately checked fresh completed scans, exact editor content, offline reload, the original challenge and model-labeled examples. The UI comparison shows that changing the cutoff did not solve the original twelve misses.

With the private study directory, run `python eval/calibrate_balanced.py <study-directory>` to reconstruct the candidate and `node frontend/qa_balanced.mjs <study-directory>` to check locked outputs and paired draft reconstruction. Without the directory, the latter runs synthetic boundary and mode tests. The local research inputs are excluded from Git.
