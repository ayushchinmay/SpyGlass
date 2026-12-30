# Reviewing possible AI assistance in the browser

**Status** · Tested development build `2e2eecc30b545c21` against a fresh build of `a68ac30`. This covers Instant Offline SG-2.3 in Balanced mode, with an empty profile and no personal ratings. It does not measure SpyGlass Local, the optional paired model, or a live deployment.

**Decision** · Keep the base score and verdict fixed. The tested automatic rule would have increased false alerts on human passages from 3 to 34 out of 750. The optional model can supply a second reading. No retraining, threshold change, or new release gate was used.

## What to use

1. Scan the current version as one document. Open **Overview → Passage review** to compare nearby scores or inspect a change in sentence rhythm. Select a card to see the corresponding line. The rest of the document can still have a low score.
2. For a known original, open **Compare drafts**. Paste it or take the previous edit when available. This shows the actual insertions and deletions and links to affected lines in the current document. It cannot tell who made an edit. The comparison input stays in memory until cleared, the document changes, or the page closes. A draft previously saved separately may still exist in history. Very different drafts may need to be compared in sections.
3. Optional **Settings → Check inconclusive scans → Download & enable Ettin** installs about 110 MB on that browser, including the runtime. The [Ettin 68M export](https://huggingface.co/Deckard618/textdet/tree/8b677e1bd3bc6421ae710352cda13ca65502147b/ettin-68m) is a binary classifier. Its score cannot establish the extent of assistance, the author or the generator family. It has no vote. A supported, manual, inconclusive Balanced scan with at least 80 original English words can invoke it. Book scans, automatic revisions, other sensitivities and the paired detector skip it. Only the first 512 tokens are checked. Each installation verifies pinned files. Writing stays in the browser. No model weights were added to the default download.

## Regression results

A flag means any light, moderate or generated label. Inconclusive counts as a miss for recall and is reported separately from a human verdict. Exact requires the corresponding class. All percentages use eligible documents in that row. The last column is hypothetical and **was rejected**.

| Known class | N | Human verdict | Inconclusive | Current flags | Exact | Flags if Ettin ≥ 50% promoted reviews |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Human | 750 | 672 | 75 | 3 (0.40%) | 672 | 34 (4.53%) |
| Light edit | 259 | 131 | 89 | 39 (15.06%) | 17 | 95 (36.68%) |
| Moderate edit | 400 | 154 | 145 | 101 (25.25%) | 91 | 188 (47.00%) |
| Fully generated | 579 | 223 | 194 | 162 (27.98%) | 24 | 306 (52.85%) |

The browser caught 140 of 659 assisted passages (21.24%). Automatically flagging a positive second opinion would have caught 283 (42.94%) and added 144 generated hits. Of 503 reviews, 318 would have turned into alerts, including 31 human passages. One moderate edit was truncated. The rule would remove no existing alert by construction. The predeclared requirement was a gain in assisted detection with zero additional human alerts or lost detections. The human control failed, ending that experiment. No further cutoff was tried.

**The underlying detector still misses many edits.** Neither new panel raises measured recall. Across 1,988 records the Quick band matched its saved control and opening the review calculations left the serialized report unchanged. Playwright separately compared all 30 private UI fixtures to a clean build of the prior commit. There were zero score, extent, confidence, verdict, heatmap or editor-highlight changes. The real optional worker ran for 11 inconclusive cases and skipped 19 definitive cases. The comparison also matched the [quote-normalized control](../eval/results/ui-v2.3-quote-stability.json). The earlier `341-balanced` file predates that normalization. Its seven curly-quote cases have different scores, including two different verdicts, H02 and G09.

## Do the new cues favor one group?

| Known class | At least one peak | Peak without a document alert | At least one shift | Enough context to compare style |
| --- | ---: | ---: | ---: | ---: |
| Human | 197 / 750 | 195 | 327 | 598 |
| Light edit | 123 / 259 | 101 | 62 | 173 |
| Moderate edit | 216 / 400 | 170 | 131 | 312 |
| Fully generated | 310 / 579 | 242 | 145 | 450 |

A peak compares one to three sentences (at least 10 words) to adjacent scored prose (at least 35 words). The local word-weighted signal must reach 55% and exceed the surroundings by at least 20 points. Style compares 3–5 sentences and at least 40 words per side. Two changes are required among average length (8 words), successive sentence length differences (7 words) and common-word use (5 per 100). Excluded sentences break comparisons. The panel lists at most three non-overlapping regions per method. These are reading cues. Neither method changes the scan, trains on the passage or contributes to personal calibration.

Peaks help locate differences, but 26.3% of human controls had one. Ordinary human writing showed more style shifts than assisted text in this sample. The summary does not display warning counts. Inside the panel the human comparison is visible before any examples.

For the five separate, previously labeled mixed fixtures M01–M05, the highest-ranked peak pointed into the generated portion in 5/5 cases. All ten focus sentences fell on the generated side, using the existing sentence-midpoint convention. These examples have roughly half a document inserted. They cannot establish localization precision for small edits. No draft-to-draft claim is inferred from a single text.

### Differences by source and language background

* Human prompt responses in OASST would go from 2 to 16 alerts per 100. Ghostbuster would go from 1 to 10 per 76, BEEMO from 0 to 6 per 79, GRADTEX from 0 to 1 per 100 and Re3 from 0 to 1 per 23. All other human sources added zero.
* Current flags on generated documents range from 2/100 on BEEMO to 36/53 on Ghostbuster. For light edits they range from 3/100 on APT-Eval to 16/59 on Liang. Aggregate accuracy would hide these differences.
* On human prose, source-specific peak rates included 59/76 in Ghostbuster and 3/100 in ELLIPSE. The new style panel found changes on 74/100 ELLIPSE documents. High variability across sources is a reason to keep these cues separate from the decision.
* Only 122 human rows carry a positive English-learner tag and 24 carry a negative one. Neither subset had human alerts. The other 604 human rows lack that metadata. Across all classes 1,783 rows lack it. The labels are sparse and confounded with source. This cannot demonstrate demographic fairness.

[Aggregate counts by source, class and available language metadata](../eval/results/assistance-review.json) contain no text or document identifiers.

## How the check was run

* The sample came from the existing SG30 test partition, restricted to supported English passages with 80–360 words after masking. Order was SHA-256 of `review-1/` plus the normalized text key, capped at 100 per source and level. One representative per available group, cluster, unit and text key was retained. Exclusions used the existing train, fit, calibration, BEEMO development folds, SG32 development and earlier 30 and 240 checks, where keys were available. These are regression data. Missing author metadata, reuse of the test partition in prior research, source imbalance and unknown third-party pretraining overlap preclude a blind generalization claim.
* Quick used the browser TypeScript scorer in Node, with [the same binary](../frontend/src/local/detector.ts) checked by SHA-256. The production scan worker in both builds hashed to `5e0ea7a9254387b48b2d8ad6791cba27819bb71f3266549ddab8bda45f740a9e`. The 503 eligible second opinions ran in offline Playwright Chromium workers with the pinned tokenizer, runtime and ONNX export. Each result was joined by ID and checked against a digest of the exact scored text. The other 1,485 records were never run through Ettin.
* The 30-case UI comparison used the production Pages bundle under a static subpath. It verified exact input identity, fresh results and model identity. The installer received the three previously downloaded model files from a test route and verified their digests. The test then disconnected Chromium and reloaded. It exercised removal afterward. It did not check a new live Hugging Face transfer or another physical device.
* The browser tests also covered narrow screens at 320, 390, 768 and 1440 pixels, both directions of draft reconstruction, document switching, line navigation, offline storage, guide, import, editing, model selection and fingerprint consent. The 12 synthetic teacher tests passed. No training job was run.

### Rechecking with the private fixtures

Use the existing Pages build process. From the repo root, run the reference capture first, then the candidate. The prior and candidate builds must have the same frozen detector. Keep the model files, evaluation texts and intermediate logs outside version control.

```text
node frontend/qa_draft_review.mjs
node frontend/qa_assistance.mjs --splices
python frontend/qa_review.py --reference <previous-dist-pages> --out <private-ui-dir>
python frontend/qa_review.py --model-dir <ettin-68m-directory> --out <private-ui-dir>
python frontend/qa_passages.py --out <private-ui-dir>
```

For the preserved research records, `node frontend/qa_assistance.mjs <private-run-dir>` verifies the frozen sample and resumes missing passage checks. The directory needs `sample.json` and `quick.jsonl`. Run `python eval/assistance_review.py <private-run-dir> <aggregate-output.json>` to join the resulting `passages.jsonl` with the original `scores.jsonl`. These commands reuse the saved model outputs. They do not fetch training data or regenerate the comparison sample.
