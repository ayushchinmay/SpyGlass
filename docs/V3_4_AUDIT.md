# SpyGlass 3.4 Local benchmark

[Interactive results](https://ayushchinmay.github.io/SpyGlass/#results) · [Machine-readable results](../eval/results/v34-audit.json) · [Consensus replay](V3_4_DIAGNOSIS.md)

**Experimental. 11/18 detection checks passed.** The two additional conditions were a disabled or verified floor (passed) and exact assisted severity of at least 60% (failed). The new local model improves severity and reduces pooled false alerts, but loses assisted, light and style recall. It is unsuitable for automated authorship decisions.

The public editor runs a separate statistical Quick scan or a model the user installs. The Cedar Street word map is a saved result of the local 3.4 model. This report does not describe the accuracy of Quick scan. No 3.4 browser distillation or parity claim is made.

The replay covered 45,456 benchmark documents, 306 style challenges, four live examples and a URL ablation. Eligible English prose starts at 80 cleaned words. Reviews are neither detections nor false alerts. The repeatedly examined benchmark measures regressions. It cannot establish fresh blind performance.

## Detection checks

| Check | 3.2 | 3.3b | 3.4 | Target | Result |
|---|---|---|---|---|---|
| Strict GRADTEX raw AUC | 0.9519 | 0.9596 | 0.9575 | ≥0.9400 | pass |
| Strict All human raw_false alerts_05 | 12.93% | 9.50% | 6.72% | ≤15.00% | pass |
| Strict Generated recall | 71.57% | 87.83% | 87.58% | ≥90.00% | fail |
| Strict Older GPT recall | 60.75% | 83.37% | 85.39% | ≥75.00% | pass |
| Strict specified_prompt recall | 58.99% | 81.49% | 83.90% | ≥75.00% | pass |
| Strict topical_prompt recall | 62.21% | 84.93% | 86.62% | ≥75.00% | pass |
| Strict Assisted recall | 69.22% | 76.31% | 72.83% | ≥78.00% | fail |
| Strict Light recall | 23.55% | 34.14% | 28.34% | ≥45.00% | fail |
| Strict Style recall | 95.03% | 96.69% | 88.40% | ≥80.00% | pass |
| Strict GRADTEX human false alerts | 2.45% | 3.16% | 2.39% | ≤3.50% | pass |
| Strict BEEMO human false alerts | 3.46% | 4.76% | 4.33% | ≤4.20% | fail |
| Strict Prompt responses false alerts | 1.03% | 2.15% | 2.95% | ≤5.00% | pass |
| Conservative GRADTEX human false alerts | 0.66% | 0.58% | 0.50% | ≤1.00% | pass |
| Conservative BEEMO human false alerts | 0.87% | 0.87% | 0.87% | ≤2.50% | pass |
| Human verdicts on four AI examples | 1 | 1 | 1 | ==0 | fail |
| Moderate or generated on four AI examples | 2 | 2 | 2 | ≥3 | fail |
| Casual example at least Review | 0 | 0 | 0 | ==1 | fail |
| Strict decision rule violations | 0 | 0 | 0 | ==0 | pass |

## Isolating the prompt adjustment

| Group | Eligible | 3.3b flags | New A with old B | New flags | Lost flags |
|---|---|---|---|---|---|
| GRADTEX human | 6202 | 196 | 196 (3.16%) | 0 | 0 |
| BEEMO human | 231 | 11 | 13 (5.63%) | 2 | 0 |
| Prompt responses | 2236 | 48 | 74 (3.31%) | 28 | 2 |
| Generated | 3721 | 3268 | 3325 (89.36%) | 89 | 32 |
| Older GPT | 2484 | 2071 | 2127 (85.63%) | 86 | 30 |
| Assisted | 11942 | 9113 | 9146 (76.59%) | 36 | 3 |
| Light | 1482 | 506 | 508 (34.28%) | 2 | 0 |

The prompt-only fit changed the operating margin on predicted responses. It used bounded shifts for perspective, reference words and length. The unchanged neural teachers were verified against their earlier hashes. GRADTEX and BEEMO development flags stayed fixed. Response flags reached only 10/609 in development. The response target of 3.5–4.0% was missed. The ablation gained 57 net generated detections while adding two BEEMO false alerts. Generated recall remained 24 detections short. No post-benchmark adjustment was made to that rule.

## Assisted severity

| Engine | Exact light or moderate | Eligible | Accuracy |
|---|---|---|---|
| 3.2 | 4626 | 11942 | 38.74% |
| 3.3b | 4417 | 11942 | 36.99% |
| 3.4 | 6180 | 11942 | 51.75% |

A conditional classifier distinguishes generation from editing after an alert. Only then does the severity rule use calibrated token mean and a Huber distance head. The lower boundary was selected on paired development data. The benchmark has no distinct heavy label. A 75% change boundary is an explicit research convention. Heavy calls on moderate examples count as exact misses.

## Live examples

| Case | 3.2 | 3.3b | 3.4 | 3.4 operating score |
|---|---|---|---|---|
| Casual | Human Written | Human Written | Human Written | 18.17% |
| Style imitation | Moderately AI-Assisted | Moderately AI-Assisted | Moderately AI-Assisted | 89.01% |
| Technical | Moderately AI-Assisted | Moderately AI-Assisted | Moderately AI-Assisted | 97.77% |
| Short plus URL | Possible AI / Review | Possible AI / Review | Possible AI / Review | 46.92% |
| Short without URL | Possible AI / Review | Possible AI / Review | Possible AI / Review | 46.92% |

The first live text still received Human Written. It was not used for fitting. The three example gates overlap.

## Unseen writing and generator slices

| Cohort | Eligible | Alerts | Alert rate | Reviews |
|---|---|---|---|---|
| All human | 12237 | 305 | 2.49% | 524 |
| Human revisions | 162 | 3 | 1.85% | 0 |
| OpenAssistant | 840 | 50 | 5.95% | 84 |
| Style human | 102 | 2 | 1.96% | 4 |
| First-person style humans | 54 | 0 | 0.00% | 2 |
| First-person test humans | 5381 | 147 | 2.73% | 237 |
| ESL/L2 essays | 2031 | 1 | 0.05% | 4 |
| Generated | 3721 | 3259 | 87.58% | 267 |
| Light | 1482 | 420 | 28.34% | 229 |
| Assisted | 11942 | 8697 | 72.83% | 1289 |
| Style | 181 | 160 | 88.40% | 20 |
| Informal edits | 1308 | 970 | 74.16% | 225 |
| Informal claude-sonnet-4.6 | 190 | 150 | 78.95% | 39 |
| Informal gemini-3.5-flash | 182 | 148 | 81.32% | 34 |
| Informal gemma-4-31b-it | 246 | 179 | 72.76% | 61 |
| Informal gemma-4-e4b-it | 176 | 159 | 90.34% | 17 |
| Informal gpt-5.4-mini | 158 | 27 | 17.09% | 26 |
| Informal mistral-small-3.2-24b-instruct | 174 | 141 | 81.03% | 32 |
| Informal qwen3.5-27b | 182 | 166 | 91.21% | 16 |

First-person means at least two occurrences of I, me or my. These are text-level holdouts. Missing author IDs limit writer-level conclusions. A low false-alert count cannot establish zero overfitting.

## Training and limitations

The implementation follows the source–revision alignment idea in [MixDetect](https://arxiv.org/abs/2609.32625) with an independent local architecture. The token labels come from minimal edit paths over words and punctuation. Insertions and replacements receive one. All unchanged and human-only tokens receive zero, including 789 Re3 human revisions and 1,111 BEEMO human answers. Deletions affect document distance. Human corrections to generated BEEMO drafts are not valid human-source AI edit pairs and were excluded.

The pool contains 10,018 aligned GRADTEX edits and 99 Qwen mirrors. The informal training pool spans Mistral, Gemma and Qwen. These are the available families, not new frontier-model data. A family-grouped selection partition was excluded from gradient updates. All original 3.3 neural weights stayed fixed. The new classifier uses contextual token vectors with overlapping 16-word spans and a soft weighting of the top five spans. No extent feature enters the alert threshold.

Across the internal selection split, token average precision was 0.756 at epoch 5. This is not independent generalization evidence because the frozen encoder previously saw training families.

The local model still misses subtle edits and makes false accusations on some human writing. One fewer BEEMO alert would be needed to reach the new ceiling. The evidence supports keeping the 3.3 editing signal as a comparator in any future evaluation. Test localized detection and extent labeling separately on fresh, author-disjoint data before making reliability claims.

## Reliability decision

Do not make this local detector the sole judge of a draft. In the held-out informal-edit group, GPT-5.4-mini was detected only 27/158 times (17.09%), compared with 166/182 (91.21%) for Qwen3.5-27B. The 88.40% style-challenge recall masks this failure. These are dataset-specific comparisons and the prompts and sources may differ. Prioritize naturally written human answers and author-isolated edits across generator families over any further global threshold change. Keep generation and extent separate. Evaluate the prior editing detector against the token head on the same fresh pairs before replacing it.

The [separate Quick scan check](../eval/results/v34-browser.json) verified every pasted input before scoring. Offline, 7/10 human cases were cleared and 3/10 were flagged. All 10 generated cases and 9/10 assisted cases received a positive. The first browser harness failed to accept the replace-document confirmation and its repeated scores were discarded. The corrected check validates a cleared editor, exact input and score variation. The deployed site passed offline reload at four viewport sizes. This does not constitute 28/28 neural browser sign-off.

## Reproduction

The private research checkout uses the [3.3 dependencies and terms](V3_3_LOCAL.md) and the [model notices](V3_1_MODEL_LICENSE.md). The repository excludes checkpoints, documents, the private word map and caches. With those dependencies available, run the stages below in a fresh output directory. The audit returns exit 1 for failed quality gates.

~~~powershell
python scripts/sg34_diagnose.py
python scripts/sg34_prompt.py
python -m eval.v34_prompt
python scripts/sg34_data.py
python scripts/sg34_encode.py fit
python scripts/sg34_train.py fit
python scripts/sg34_fit.py
python scripts/sg34_encode.py audit
python scripts/sg34_train.py audit
python -m eval.v34_audit
python scripts/sg34_report.py
~~~
