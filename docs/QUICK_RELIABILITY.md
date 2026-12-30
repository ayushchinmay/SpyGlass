# Quick scan reliability audit

The original 3.4.0 browser editor used SG-2.3. We tested two alternatives to its Balanced decision policy. Neither is part of the browser editor. The only change to the inputs scored by the new Quick scan is formatting and source handling. No new weights, prompts, datasets or passage exceptions are involved. The separate 3.4 Local research engine keeps its own preprocessing and calibration.

## What changed in the browser editor

Quick scan now treats smart quotes and their plain keyboard equivalents consistently in the scoring copy, including contractions, source boundaries, context matching and saved profile references. The document, selection offsets and displayed text keep the original punctuation. Profile reference features are recomputed locally on read when their preprocessing version changes. Existing saved results are historical. Rerun a scan to apply the new handling.

Engine breakdown exposes the three existing document scores. Evidence for generation is included in the broader score for substantial editing or generation, which in turn is included in the score for any AI help. Their mean gives the model's intensity. They are correlated and cannot be added as votes or interpreted as percentages of words.

## Same drafts, different typography

Among the 3,095 sampled documents, 557 contained a smart quote or apostrophe. We compared each with an otherwise identical plain-quote copy. The table counts pairs with different verdicts. Each mode used the same text pairs. The check also requires matching document scores, edit extent and line scores, and checks highlight offsets against the original text.

| Quick mode | Published handling | Local handling |
|---|---:|---:|
| Balanced | 111 / 557 | 0 / 557 |
| Aggressive | 118 / 557 | 0 / 557 |
| Conservative | 103 / 557 | 0 / 557 |

Stability under typography changes does not guarantee correctness. In an earlier one-in-five check, doubling spaces and appending a source line caused no verdict changes on 619 pairs each. [Formatting counts](../eval/results/quick-typography.json)

## Detection tradeoffs

A flag includes any assisted or generated verdict. The exact generation row counts only AI-Generated. Reviews stay in the denominator. All columns use the same 3,095 documents with profiles and feedback off. The two experimental policies used the original inputs. The last column uses the published decision policy with consistent quote handling.

| Measure | 3.4.0 Balanced | Hand-set rule | Empirical calibration | Local Quick fix |
|---|---:|---:|---:|---:|
| Human false flags / 1,180 ↓ | 6 (0.51%) | 27 (2.29%) | 18 (1.53%) | 11 (0.93%) |
| Light edits flagged / 377 | 47 | 48 | 62 | 47 |
| Other assisted flagged / 600 | 122 | 146 | 114 | 132 |
| Generated flagged / 938 | 291 | 363 | 307 | 317 |
| Exact generation / 938 | 53 | 53 | 198 | 58 |
| Inconclusive / 3,095 | 801 | 683 | 780 | 820 |
| Exact four-class matches / 3,095 | 1,216 | 1,233 | 1,363 | 1,209 |

The local fix caught 36 more AI-involved drafts than 3.4.0. It also added five human alerts, gave 21 fewer correct Human Written verdicts and lost seven exact matches overall. Light-edit recall was unchanged at 12.47%. This is a consistency fix. The results do not support a general improvement in exact classification.

The [hand-set rule](V3_4_1_BALANCED.md) was informed by six screenshot examples. It left 347 generated passages labeled human, gained one light-edit flag and added 21 human alerts. On Ghostbuster human excerpts, false flags increased from 0 to 6 of 150. It has been removed from the app and retained for replay in the audit.

The second alternative used the frozen model's nested outputs. It checked the upper tails for any help, the difference between any help and substantial help, and generation. A shared empirical percentile constrained the union to the midpoint of the existing 2% and 5% reference budgets, using 2% and 4% for BEEMO. A generation verdict also required exceeding the 0.5% human and 2% assisted tails. Other flags used the larger of light-only and substantial evidence. Only the original calibration partitions supplied the 7,568 human and 4,149 assisted references. Test scores never set a cutoff.

This alternative improved exact generation classification overall, but 108 of its 198 correct generation calls came from Ghostbuster. It classified just 2 of 150 BEEMO generations and 1 of 150 RAID generations exactly. It missed more assisted and generated texts than the hand-set rule and tripled false flags relative to 3.4.0. We did not promote it or adjust its cutoffs after the test. [Full source-by-label counts](../eval/results/quick-reliability.json)

## Private regression check

All six screenshot transcriptions were checked locally, with no personal adjustments. Quick scan called both historical human essays human. It left two generated texts inconclusive, assigned one light assistance and called one fully generated. On those same inputs, 3.4 Local Strict called both historical essays human. Among the four generated texts, it returned two human verdicts, one review and one heavy-assistance alert. This small set informed the earlier rule, so it cannot establish generalization. Neither the passages nor personal details are in the reports.

## Scope and reproduction

The audit starts with the 45,456 existing test rows. The browser eligibility check removed 6,402 short or unsupported texts. We removed three more with group or normalized text overlap against the original fit, training and calibration data or the 3.2 development file. Only BEEMO fold 4 is eligible for testing. Within each source and label, the sample selects up to 150 clusters by deterministic hash and one passage per cluster. GRADTEX and BEEMO have cluster IDs. The other 12 sources use the supplied group ID. A group can appear in different label rows. This does not verify unseen authors, rule out all paraphrases or measure real-world prevalence. The benchmark has been inspected in earlier development. Treat these as regression results.

The [audit program](../frontend/qa_reliability.mjs) runs offline from the repository root with the existing licensed research files and frontend dependencies. The public app does not require the research files. Only aggregate counts and fingerprints are in the reports. The cache stays ignored. The selection digest identifies the exact ordered sample.

```powershell
node frontend/qa_reliability.mjs --smoke
node --max-old-space-size=1152 frontend/qa_reliability.mjs --pilot
node --max-old-space-size=1152 frontend/qa_reliability.mjs
node --max-old-space-size=1152 frontend/qa_reliability.mjs --verify-quotes
node frontend/qa_paired_core.mjs
node frontend/qa34.mjs
```

Playwright confirmed the offline workflow, the visible score breakdown, mode changes and the quote pair. The [30-case quality matrix](../eval/results/ui-v2.3-quote-stability.json) passed the workflow and mixed-localization groups. Three groups failed. Only 7 of 10 human texts received a human verdict, with 3 inconclusive. Only 8 of 10 generated cases reached the required severity. Score reduction occurred for 31 of 50 paraphrases and 6 of 10 Humanize cases. A lower detector score is not a measure of writing quality.
