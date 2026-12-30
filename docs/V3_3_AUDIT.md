# SpyGlass 3.3 Local audit

Local research only. Publication remains blocked. The same 45,456 benchmark documents, 306 style-challenge passages and four live examples were replayed with a fifth URL control. The benchmark was already examined in earlier rounds. It measures regressions, with no claim of fresh blind validation. No evaluation row was used to fit a cutoff.

**3.3b passed 12 of 18 gates. Keep 2.3 live.** Stage 1 recovered 566 net older-GPT detections. Editing-only refinement then gained 622 net assisted detections, including 113 light edits, and lost four older-GPT hits. The frozen generation path made exactly the same decisions. These four net losses came from editing-only coverage.

The strongest remaining reliability problems are light edits, casual imitation and severity. The separate two-family safety check failed on human answers. The five ordinary false-alert gates all passed, but 11 of 231 eligible BEEMO controls were flagged. One extra positive would cross 5%. Raising response alerts to fill a budget without accounting for those overlapping controls would be unsafe.

## Detection gates

| Gate | Target | 3.2 | 3.3a | 3.3b |
|---|---|---|---|---|
| Strict GRADTEX raw_auc | >= 0.9400 | 0.9519 | 0.9519 | 0.9596 |
| Strict All human raw_fpr_05 | <= 15.00% | 12.93% | 12.93% | 9.50% |
| Strict Generated any_ai | >= 90.00% | 71.57% **fail** | 86.86% **fail** | 87.83% **fail** |
| Strict Older GPT any_ai | >= 75.00% | 60.75% **fail** | 83.53% | 83.37% |
| Strict specified_prompt any_ai | >= 75.00% | 58.99% **fail** | 81.67% | 81.49% |
| Strict topical_prompt any_ai | >= 75.00% | 62.21% **fail** | 85.07% | 84.93% |
| Strict Assisted any_ai | >= 78.00% | 69.22% **fail** | 71.10% **fail** | 76.31% **fail** |
| Strict Light any_ai | >= 45.00% | 23.55% **fail** | 26.52% **fail** | 34.14% **fail** |
| Strict Style any_ai | >= 80.00% | 95.03% | 95.58% | 96.69% |
| Strict GRADTEX human fpr | <= 3.50% | 2.45% | 2.85% | 3.16% |
| Strict BEEMO human fpr | <= 5.00% | 3.46% | 3.90% | 4.76% |
| Strict Prompt responses fpr | <= 5.00% | 1.03% | 1.79% | 2.15% |
| Conservative GRADTEX human fpr | <= 1.00% | 0.66% | 0.66% | 0.58% |
| Conservative BEEMO human fpr | <= 2.50% | 0.87% | 0.87% | 0.87% |
| Human verdicts on four AI examples | == 0 | 1 **fail** | 1 **fail** | 1 **fail** |
| Moderate or generated on four AI examples | >= 3 | 2 **fail** | 2 **fail** | 2 **fail** |
| Casual example at least Review | == 1 | 0 **fail** | 0 **fail** | 0 **fail** |
| Strict decision rule violations | == 0 | 0 | 0 | 0 |
| Passed | 18 | 9 | 12 | 12 |

Rates use eligible documents. Any-AI recall counts light, moderate or generated. Review counts as neither a hit nor a false alert. Raw metrics use the unshifted union. The Strict score is an operating margin mapped to 0–1, not an authorship probability. The last four checks use counts or a 0/1 indicator.

## Live examples

| Example | 3.2 | 3.3a | 3.3b |
|---|---|---|---|
| Casual | Human Written (1.6%) | Human Written (23.0%) | Human Written (12.9%) |
| Style imitation | Moderately AI-Assisted (97.2%) | Moderately AI-Assisted (96.0%) | Moderately AI-Assisted (97.3%) |
| Technical | Moderately AI-Assisted (97.9%) | Moderately AI-Assisted (97.2%) | Moderately AI-Assisted (100.0%) |
| Short with URL | Possible AI / Review (5.1%) | Possible AI / Review (41.3%) | Possible AI / Review (41.3%) |
| Short without URL | Possible AI / Review (5.1%) | Possible AI / Review (41.3%) | Possible AI / Review (41.3%) |

Parentheses give the Strict score. The short example is assessed provisionally. The URL control must match to within 0.00001.

## Workload and severity

| Cohort | Run | Flagged | Review | Exact verdict |
|---|---|---|---|---|
| Generated | 3.2 | 2,663/3,721 (71.57%) | 427/3,721 (11.48%) | 2,398/3,721 (64.45%) |
| Generated | 3.3a | 3,232/3,721 (86.86%) | 326/3,721 (8.76%) | 3,029/3,721 (81.40%) |
| Generated | 3.3b | 3,268/3,721 (87.83%) | 259/3,721 (6.96%) | 3,029/3,721 (81.40%) |
| Older GPT | 3.2 | 1,509/2,484 (60.75%) | 377/2,484 (15.18%) | 1,455/2,484 (58.57%) |
| Older GPT | 3.3a | 2,075/2,484 (83.53%) | 257/2,484 (10.35%) | 2,063/2,484 (83.05%) |
| Older GPT | 3.3b | 2,071/2,484 (83.37%) | 229/2,484 (9.22%) | 2,063/2,484 (83.05%) |
| Assisted | 3.2 | 8,266/11,942 (69.22%) | 1,086/11,942 (9.09%) | 4,626/11,942 (38.74%) |
| Assisted | 3.3a | 8,491/11,942 (71.10%) | 1,799/11,942 (15.06%) | 4,722/11,942 (39.54%) |
| Assisted | 3.3b | 9,113/11,942 (76.31%) | 1,313/11,942 (10.99%) | 4,417/11,942 (36.99%) |
| Light | 3.2 | 349/1,482 (23.55%) | 273/1,482 (18.42%) | 172/1,482 (11.61%) |
| Light | 3.3a | 393/1,482 (26.52%) | 486/1,482 (32.79%) | 199/1,482 (13.43%) |
| Light | 3.3b | 506/1,482 (34.14%) | 362/1,482 (24.43%) | 428/1,482 (28.88%) |
| Style | 3.2 | 172/181 (95.03%) | 7/181 (3.87%) | 160/181 (88.40%) |
| Style | 3.3a | 173/181 (95.58%) | 7/181 (3.87%) | 162/181 (89.50%) |
| Style | 3.3b | 175/181 (96.69%) | 6/181 (3.31%) | 164/181 (90.61%) |
| All human | 3.2 | 249/12,237 (2.03%) | 518/12,237 (4.23%) | 11,470/12,237 (93.73%) |
| All human | 3.3a | 285/12,237 (2.33%) | 1,079/12,237 (8.82%) | 10,873/12,237 (88.85%) |
| All human | 3.3b | 373/12,237 (3.05%) | 930/12,237 (7.60%) | 10,934/12,237 (89.35%) |
| GRADTEX human | 3.2 | 152/6,202 (2.45%) | 347/6,202 (5.59%) | 5,703/6,202 (91.95%) |
| GRADTEX human | 3.3a | 177/6,202 (2.85%) | 615/6,202 (9.92%) | 5,410/6,202 (87.23%) |
| GRADTEX human | 3.3b | 196/6,202 (3.16%) | 487/6,202 (7.85%) | 5,519/6,202 (88.99%) |
| BEEMO human | 3.2 | 8/231 (3.46%) | 10/231 (4.33%) | 213/231 (92.21%) |
| BEEMO human | 3.3a | 9/231 (3.90%) | 34/231 (14.72%) | 188/231 (81.39%) |
| BEEMO human | 3.3b | 11/231 (4.76%) | 37/231 (16.02%) | 183/231 (79.22%) |
| Prompt responses | 3.2 | 23/2,236 (1.03%) | 29/2,236 (1.30%) | 2,184/2,236 (97.67%) |
| Prompt responses | 3.3a | 40/2,236 (1.79%) | 250/2,236 (11.18%) | 1,946/2,236 (87.03%) |
| Prompt responses | 3.3b | 48/2,236 (2.15%) | 200/2,236 (8.94%) | 1,988/2,236 (88.91%) |
| OpenAssistant | 3.2 | 14/840 (1.67%) | 17/840 (2.02%) | 809/840 (96.31%) |
| OpenAssistant | 3.3a | 30/840 (3.57%) | 182/840 (21.67%) | 628/840 (74.76%) |
| OpenAssistant | 3.3b | 29/840 (3.45%) | 135/840 (16.07%) | 676/840 (80.48%) |
| Matched responses | 3.2 | 3/120 (2.50%) | 5/120 (4.17%) | 112/120 (93.33%) |
| Matched responses | 3.3a | 4/120 (3.33%) | 16/120 (13.33%) | 100/120 (83.33%) |
| Matched responses | 3.3b | 5/120 (4.17%) | 18/120 (15.00%) | 97/120 (80.83%) |
| Human revisions | 3.2 | 3/162 (1.85%) | 0/162 (0.00%) | 159/162 (98.15%) |
| Human revisions | 3.3a | 3/162 (1.85%) | 1/162 (0.62%) | 158/162 (97.53%) |
| Human revisions | 3.3b | 3/162 (1.85%) | 3/162 (1.85%) | 156/162 (96.30%) |
| ESL/L2 essays | 3.2 | 0/2,031 (0.00%) | 0/2,031 (0.00%) | 2,031/2,031 (100.00%) |
| ESL/L2 essays | 3.3a | 0/2,031 (0.00%) | 5/2,031 (0.25%) | 2,026/2,031 (99.75%) |
| ESL/L2 essays | 3.3b | 1/2,031 (0.05%) | 3/2,031 (0.15%) | 2,027/2,031 (99.80%) |

Cohorts overlap. Exact means the original four-class label was recovered. A review of human prose adds work even though the FPR excludes reviews.

## Replay of the 398 high-signal misses

| Run | Human | Review | Light | Moderate | Generated |
|---|---|---|---|---|---|
| 3.3a | 0 | 189 | 0 | 0 | 209 |
| 3.3b | 0 | 189 | 0 | 0 | 209 |

See the [individual 3.2 score replays](V3_3_DIAGNOSIS.md). The old response cutoff cost 6.49 log-odds. The new Strict policy fits separate bounded logit offsets to the two tracks. A human-register logistic model divides predicted responses by a 0.75 answer-likeness threshold. It uses 23 existing functional and structural cues. For fixed context the score increases monotonically in its own logit. Raw A at 0.90 or raw B at 0.50 reaches at least Review. The A and B positive thresholds are optimized separately. Balanced and Conservative require both the legacy flag and the same specialist’s Strict flag.

## Two-family floor

A development pilot fired on 1/126 held-out human answers (0.79%) and was rejected. The revised rule used all development folds and therefore requires separate verification. Fakespot logit ≥ 9.70000 and at least one Desklib logit ≥ 11.45571 guarantee at least Review on supported Strict inputs. The two Desklib versions alone never qualify. There is no disagreement bonus. Development had 0/609 human response fires.

## Floor verification

| Group | Fires | Rate | A reviews below 0.90 raw among fires |
|---|---|---|---|
| Prompt responses | 46/2236 | 2.057% | 28 |
| All human | 46/12237 | 0.376% | 28 |
| Generated | 148/3721 | 3.977% | 0 |
| Older GPT | 114/2484 | 4.589% | 0 |
| routed | 46/6421 | 0.716% | 28 |

**The floor failed the separate <0.5% requirement.** All 46 human cases came from the 840 eligible OpenAssistant responses. In 3.3a, 45 received Review and one received a positive. These counts measure agreement events, including cases the other rules would already have caught. They are not 46 extra positive verdicts. The experiment preserves the same floor for the frozen A comparison. Promotion is blocked even if all 18 ordinary gates later pass. There are only 65 OpenAssistant humans in development. An expanded independent human-answer panel is needed before a new threshold is selected.

## 3.3a development budgets

| Eligible human group | A | B | Both | Union | Target |
|---|---|---|---|---|---|
| GRADTEX | 7 | 86 | 4 | 89/2884 (3.09%) | 2.9–3.1% |
| BEEMO | 2 | 3 | 1 | 4/108 (3.70%) | 4.2–4.5% |
| Responses | 3 | 6 | 1 | 8/609 (1.31%) | 4.0–4.3% |

The prompt-response grid ceiling was 21/609 subject to all three caps. The joint solver rewards recall and budget use. Four of 108 BEEMO controls is the largest integer count within 4.5%. Five would be 4.63%.

## 3.3a operating cutoffs

| Register tier | Generation logit | Editing logit |
|---|---|---|
| Narrative | 0.60 | 1.10 |
| Professional | 2.50 | 1.25 |
| Response | 4.55 | 2.90 |
| Response, high confidence | 4.80 | 2.85 |

Policy SHA-256 `cf841cb040ff03d1ccd1130ad13b6d452f2bf2ea72576c5d95b34415f8a9ff27`. [Calibration](../eval/results/v33a-fit.json) · [Full matrices and checks](../eval/results/v33a-audit.json). Branch **track-b**.

## 3.3b development budgets

| Eligible human group | A | B | Both | Union | Target |
|---|---|---|---|---|---|
| GRADTEX | 7 | 85 | 3 | 89/2884 (3.09%) | 2.9–3.1% |
| BEEMO | 2 | 3 | 1 | 4/108 (3.70%) | 4.2–4.5% |
| Responses | 3 | 7 | 1 | 9/609 (1.48%) | 4.0–4.3% |

The prompt-response grid ceiling was 15/609 subject to all three caps. The joint solver rewards recall and budget use. Four of 108 BEEMO controls is the largest integer count within 4.5%. Five would be 4.63%.

## 3.3b operating cutoffs

| Register tier | Generation logit | Editing logit |
|---|---|---|
| Narrative | 0.60 | 0.55 |
| Professional | 2.50 | 0.35 |
| Response | 4.55 | 2.40 |
| Response, high confidence | 4.80 | 1.55 |

Policy SHA-256 `c6a05bc9488cae48a7e063c3a87542994eefb99f1d05e3797c68db0121ff9eec`. [Calibration](../eval/results/v33b-fit.json) · [Full matrices and checks](../eval/results/v33b-audit.json). Branch **blocked**.

## Remaining misses

At the same eligible denominators, reaching the recall gates would require at least 81 more generated detections, 202 more assisted detections and 161 more light-edit detections. Light edits also count toward assisted recall. Of 1,482 light cases, 614 received Human and 362 went to Review. Token polishing was particularly hard at 357/1,166 detected (30.62%).

The 76.31% assisted recall measures any positive. Only 4,417/11,942 (36.99%) received the correct light or moderate verdict, down from 4,626 in 3.2. The generation-first rule called 3,514 of those assisted passages generated. The editing head estimates the amount of change, which does not identify the author of a passage.

The casual live example had weak signals before thresholding. Its generation signal was 0.115% and its raw editing signal fell from 25.67% to 14.26%. Neither track reached its raw caution point. Lowering a high-tail cutoff cannot correct this case. The three live-example checks overlap. The style slice contains 181 eligible AI passages among 306 challenge documents. Its 96.69% recall does not establish generalization to this different style of imitation.

A future experiment should reserve more human answer families, independently authored casual controls and matched low-intensity edits from other generators. Evaluate severity separately for cases where both tracks fire. Do not choose thresholds from this opened benchmark.

## Conditional editing experiment

Light editing, assisted detection and the casual example each triggered the second stage. A preliminary readout copy inherited frozen parameters. Its heads-only pilot was excluded before benchmark scoring. The corrected run updated the copied SG-3C pooling layers and trained two heads. The largest absolute pooling weight change was 0.074453. The encoder and the entire generation path stayed frozen. Ordered digests of generation scores, verdicts in all three modes, register tiers and consensus flags matched 3.3a on all three splits.

Local Qwen supplied 120 candidates. 99 survived the quality and overlap checks. After length and identity filtering the mix contained 98 new mirrors and 765 existing first-person informal pairs, 3,200 light pairs and 1,400 moderate pairs. The internal training fold had 771 casual pairs. Spaced hyphens occurred on 303 human and 371 AI sides. The full mix covered 22,466 windows and 4,214 distinct edit fractions.

Epoch 8 had mean absolute intensity error 0.0829 on 557 paired internal validation examples. This estimates token changes on a training-family selection split. It does not measure AI authorship. [Training metrics](../eval/results/v33b-training.json).

## Paired changes

| Cohort | Clusters | New flags vs 3.3a | Lost flags vs 3.3a | Net pp vs 3.2 | 95% interval, pp |
|---|---|---|---|---|---|
| Generated | 3712 | 40 | 4 | +16.26 | +15.10 to +17.42 |
| Older GPT | 2484 | 0 | 4 | +22.62 | +21.01 to +24.28 |
| Assisted | 11798 | 791 | 169 | +7.09 | +6.54 to +7.64 |
| Light | 1479 | 145 | 32 | +10.59 | +8.75 to +12.58 |
| Style | 181 | 3 | 1 | +1.66 | -0.55 to +4.42 |
| GRADTEX human | 6201 | 67 | 48 | +0.71 | +0.34 to +1.08 |
| BEEMO human | 230 | 3 | 1 | +1.30 | -0.43 to +3.46 |
| Prompt responses | 1526 | 12 | 4 | +1.12 | +0.51 to +1.66 |

New and lost flags compare the two 3.3 stages on the same documents. The final columns compare 3.3b with 3.2 in percentage points. Positive changes mean better recall on AI rows and more false alerts on human rows. Intervals use 2,000 paired resamples of available clusters or source families, with singletons where unavailable. Missing writer IDs and repeated benchmark use limit interpretation. [Paired results](../eval/results/v33-diagnostics.json).

## Offline replay

The independent CPU command covered all 5 live and control inputs, with 0 differences across 45 track and mode verdicts. The maximum absolute raw or Strict signal difference was 0.00144403. This does not test a browser model.

[Protocol, local commands, resource limits and licensing](V3_3_LOCAL.md). Browser distillation, UI integration and Playwright sign-off were not triggered. GitHub Pages remains on the prior 2.3 release.
