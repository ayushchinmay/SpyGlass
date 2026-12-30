# SpyGlass 3.0 research audit

**Hold publication.** The current site stays on 2.3. The new detector finds many more edits in some genres, but misses known AI prose and can mistake polished human writing for AI. Strict is the local default requested for review. None of the modes is suitable for proving authorship, grading or disciplinary decisions. Even a passing benchmark would still require review of the data and licenses.

[Open the offline reliability explorer](V3_EXPLORER.html) · [Plan, assumptions and original tracebacks](V3_PLAN.md) · [External comparison](V3_COMPARISON.md)

## Which results apply?

- [2.2 → 2.3 → 3A → 3B](V3_RESULTS.md) compares frozen statistical verdicts and the two pre-policy neural trials. A and B used the original alert and abstention rules. These figures explain the development path.
- The [3A](../eval/results/v3-modes-3a.md), [3B](../eval/results/v3-modes-3b.md) and [3C](../eval/results/v3-modes-3c.md) matrices compare all three sensitivity modes on the same benchmark. 3C is the expanded training run. Use these matrices for the current policy. The local explorer renders these aggregate values without a server or any input texts.
- The primary denominator is supported English at 80 or more assessed words. “Overall” includes short and unsupported writing. An abstention on AI text is a miss. A positive finding in the wrong AI category counts toward any-AI recall and fails exact classification. A human false alert is any positive verdict on human writing. This prevents a low alert count obtained by abstaining from looking like high human accuracy.
- Model scores come from PyTorch FP32 unless specifically identified as browser results. The 45,456 records include 27,604 GRADTEX examples. The 306 style records, 480 reserved short controls, four screenshot cases and 12 service comparisons are separate checks. They must not be added together as independent samples.

## 3C release checks

Strict passed **6 of 14** benchmark checks. It meets the three requested human rate caps on these observations. Uncertainty is material. For example, approximate 95% Wilson intervals are 3.51–4.48% on GRADTEX and 2.68–8.32% on BEEMO. Both extend above their respective limits. These intervals treat rows as independent and can understate uncertainty for repeated prompts or authors.

| Strict cohort | Eligible human FPR | Overall human FPR | Abstain overall | Eligible any AI | Overall any AI | Eligible exact | Overall exact |
|---|---:|---:|---:|---:|---:|---:|---:|
| All benchmark rows | 3.18% | 2.94% | 11.96% | 61.30% | 55.98% | 56.19% | 49.67% |
| GRADTEX | 3.97% | 3.41% | 17.47% | 62.15% | 54.68% | 57.52% | 47.79% |
| BEEMO human | 4.76% | 3.31% | 35.91% | — | — | 95.24% | 60.77% |
| Human answers | 1.21% | 1.14% | 11.82% | — | — | 98.79% | 87.04% |
| Human revisions | 1.23% | 1.08% | 12.43% | — | — | 98.77% | 86.49% |
| GRADTEX generated | — | — | 22.16% | 44.93% | 36.49% | 31.39% | 25.15% |
| Older GPT | — | — | 24.28% | 18.36% | 14.86% | 3.99% | 3.09% |
| GRADTEX assisted | — | — | 12.27% | 67.52% | 60.91% | 45.65% | 41.41% |
| GRADTEX light | — | — | 22.43% | 24.29% | 20.50% | 15.92% | 13.02% |
| Token polish | — | — | 21.90% | 21.18% | 18.04% | 14.92% | 12.29% |
| Extra style challenge | — | — | 1.04% | 95.03% | 94.30% | 71.27% | 69.43% |

Among the 3,721 eligible generated samples, 1,168 received the exact label, 504 landed in assisted categories and 2,049 were missed. So the inversion between generated and assisted recall has two causes. The old prompt families are hard to separate and the detector also underestimates edit depth. It caught only 248/1,124 specified and 208/1,360 topical cases. Dropping short documents from the denominator cannot explain those failures. The two family targets and the 92%, 80% and 55% recall gates remain open.

The extra style challenge includes 72 eligible locally generated Qwen drafts and 109 eligible informal machine edits. Strict flagged 72 and 100 respectively, with 41 and 88 exact labels. It flagged 5 of 102 matched human controls. Qwen was also used to produce training examples with different prompts. This is a within-family check. It cannot validate Gemini or ChatGPT coverage.

Conservative met the BEEMO cap at 0.87% but missed the GRADTEX cap at 1.18%. Pooled eligible human false alerts were 3.18% Strict, 1.92% Balanced and 0.82% Conservative. The first two are below the requested approximate operating ranges. Do not increase them by treating a held-out score as a tuning target.

**Why the 35% rule alone fails.** Before adjustment the raw GRADTEX AUC was 0.9089. Register-dependent adjustment reduces it to 0.8463, below the 0.93 gate. Applying the Strict rule directly to the unshifted estimates would find 95.89% of generated samples and 92.71% of light edits. It would also flag 5,756 of 12,237 eligible human texts, including 146/231 BEEMO answers. The [sensitivity experiment](../eval/results/v3-modes-3c.md) records this unadopted alternative. The next useful experiment is a new development split with same-prompt human and machine responses, especially short factual explanations and older outputs. Evaluate the discrimination loss from routing a personal narrative as a prompt response before training again.

## Browser observations

The [four reported examples](V3_PLAN.md) are private regression inputs. Their true labels were supplied by the user. The fourth has 76 assessed words. The independent Desklib control used the pasted text before masking. The [statistical fallback and 12 matched cases](../eval/results/v3-browser-comparison.json) were checked separately in Chromium.

| AI example | Original ring | Strict statistical | Strict 3C | 3C verdict | Desklib |
|---|---:|---:|---:|---|---:|
| Casual first person | 3% | 8.63% | 1.64% | Human Written | 41.24% |
| Style imitation | 5% | 39.91% | 81.14% | Moderately AI-Assisted | 99.58% |
| Technical | 64% | 88.47% | 99.34% | AI-Generated | 0.16% |
| Short definition | 3% | 9.04% | 0.12% | Inconclusive | 99.42% |

The first case shows a continuing calibration risk. The automatic prompt-response route reduced an approximately 56.6% pre-adjustment signal to a 1.64% review score. An authentic-looking false negative can still reach the user. Removing the link in the last case produced identical normalized scores and verdicts. The prose itself remains difficult for this detector.

**Playwright passed 12 of 28 checks.** The same three checks passed at 320, 390, 768 and 1440 px. The offline workflow worked, all 16 fresh casual drafts drew alerts and the ten generated fixtures averaged 97.57%. All 10 human verdicts were correct, but H01 scored 28.3% against a strict limit below 25%. Only one of five mixed cases fell within 30–70%, despite the generated side ranking higher in all five. Two of four screenshot regressions were missed. All 60 rule revisions changed the input and passed the automated integrity checks. Only 34/50 paraphrases and 5/10 Humanize edits reduced the score by at least 0.01 points. Repeating the same fixtures at several widths does not increase the sample size.

[320 px](../eval/results/ui-v3.0-strict-320.json) · [390 px](../eval/results/ui-v3.0-strict-390.json) · [768 px](../eval/results/ui-v3.0-strict-768.json) · [1440 px](../eval/results/ui-v3.0-strict-1440.json)

The 12 new comparison inputs returned identical verdicts in Chromium and FP32. Five of six AI drafts were caught and one of six human excerpts was falsely flagged. The 95% Wilson interval for 5/6 spans roughly 44–97%. Neither the small count nor the age of those human controls supports a claim of superiority over another service.

### Numerical parity

The [540-case browser test](../eval/results/v3-parity-strict.json) sampled 45 documents per source-register and edit-depth combination. Browser inference used Chromium WASM with FP32 PyTorch references. All automatic register choices matched. Median document time was 1.47 seconds during the concurrent tests. These results do not verify WebGPU. The [3A](../eval/results/v3-parity.json) and [3B](../eval/results/v3-parity-refined.json) checks measure the preceding pipelines.

| 3C output | Mean absolute difference in percentage points | Maximum difference in percentage points |
|---|---:|---:|
| Unadjusted signal | 0.0493 | 0.4427 |
| Passage intensity | 0.0683 | 0.4702 |
| Strict signal | 0.0362 | 0.3468 |
| Strict adjusted involvement | 0.0310 | 0.3453 |
| Strict ring | 0.0363 | 0.3468 |
| Balanced ring | 0.0227 | 0.4082 |
| Conservative ring | 0.0167 | 0.3290 |

All measured outputs met the 0.50 mean and 2.50 maximum limits. The policy calculations in the bulk parity test use the browser worker outputs and the same local shifts. The separate Playwright checks exercise the rendered interface, register and mode changes, link removal, model import and removal, offline cache, selection replacement and undo.

## How the model changed

SG-2.3 combines word, character and sentence evidence. The 22.08% generated figure already counted every positive verdict. In the two old prompt categories, 2,431 of 2,484 eligible cases had no AI verdict at all. Misclassification into another AI bucket could not explain that failure. Overall generated recall also has a length ceiling. Only 3,721 of 4,955 generated samples were eligible under the original rule. The current audit reports both denominators.

3A starts from [DeBERTa-v3-xsmall](https://huggingface.co/microsoft/deberta-v3-xsmall). It learns edit intensity with binary cross-entropy against continuous targets, four edit classes and a writing register. A paired ranking loss compares related drafts. 3B adds an epoch emphasizing light edits and changes paragraph localization. Light recall improved but older generation suffered. 3C starts again from 3A and adds 10,040 rows, including 8,336 GRADTEX examples, 592 earlier GPT responses, 1,000 MAABench outputs and 112 fresh local Qwen generations. Its extra 1,180 optimizer steps used 14,518 paired examples and peaked at 3.64 GiB of allocated GPU memory.

The initial intensity estimator sometimes assigned a high fraction to a document with one generated paragraph. In a [96-pair exploratory check](../eval/results/v3-boundaries.json), reversing the two halves changed results. Estimating substantial paragraphs separately cut mean absolute error from 24.82 points in human-first order to 10.88. The last two candidates therefore preserve paragraph-based line estimates, reconciled by word weight. Short lines borrow evidence from surrounding windows. A line highlight is contextual evidence, never an independent authorship judgment.

## Sensitivity and the numbers shown

Temperature scaling and register-specific plausibility sets are fit separately. For the three new policies, an additional shift is learned on calibration data for each detected register, constrained by human alert budgets. Subtract that shift from each nonhuman class logit after temperature scaling and from the intensity logit. Softmax produces a human component and three AI components. Their AI sum is the adjusted signal. The sigmoid of adjusted intensity gives adjusted involvement. The original conformal set remains a diagnostic for the unshifted model. It does not guarantee coverage for the new decision policy or unseen genres.

Strict shows the larger of the two adjusted values as the review score. A 35% adjusted signal triggers light assistance, a 65% signal or 50% adjusted involvement triggers at least moderate assistance, and a generated verdict requires both strong conditions and the generated subtype. Short supported passages of 60–79 words can receive provisional alerts only. The other modes require 80 words. Human and AI proportions in training differ from real usage. A displayed percentage is a review signal, never a verified share of machine-written words. Engine breakdown exposes the original scores, register adjustment and separate passage evidence.

The 6.69 MB deployed statistical file is smaller than the estimates in the original brief. Its Strict view uses the unmodified binary signal and existing extent as the two review inputs. Balanced and Conservative use its supplied reference thresholds. Neural calibration results cannot be applied to that fallback. The 119,349,950-byte neural graph uses quantized weights and floating-point activations. Tokenizer files add about 8.66 MB, and the optional runtime is about 28.75 MB. The browser verifies the local files and matches the model and calibration hashes to the reviewed policy. Hash checks provide integrity only. They do not verify the identity of the supplier.

## Data isolation and limitations

[Split manifest](../eval/results/v3-splits.json) · [Expanded trial](../eval/results/v3-strict-splits.json) · [Reproduction notes](../scripts/sg3-research.md)

The first trial used 27,714 training records, 12,562 development records, 13,685 calibration records and 45,456 test observations. BEEMO prompt families stay together. Supplied writers, source families, prompts, normalized passages and copied runs were checked before training. The similarity graph connects passages transitively at a TF-IDF cosine of 0.85. It covered 101,669 initial vectors and 139,999 vectors with the expansion. A separate veto checked the 17 screenshot, URL-control and comparison inputs. The highest observed similarity was 0.44134 with no exact or long-quotation matches. This lexical test can miss paraphrases.

GRADTEX and BEEMO do not supply the necessary writer identifiers, and GRADTEX lacks all original prompt strings. Universal writer or prompt independence remains unverified. External checks use five named Gutenberg authors and held-out Re3 scientific papers with contributor metadata. Classic fiction does not represent modern applicants. The benchmark was viewed during development and repeated across trials. Treat these results as regression measurements. Before claiming generalization, freeze the entire system and run a fresh contemporary writer-disjoint and generator-disjoint test.

## Editing and optional research tools

The application can discover local Ollama and llama.cpp models and display a diff before replacement. Selection edits preserve surrounding text. Rules remain available offline. A [live local Qwen check](../eval/results/v3-local-rewrite-before.json) initially blocked all five style drafts on a protected test passage. Retaining risky sentences verbatim when the other sentences can be revised allowed [all five styles plus selection and undo](../eval/results/v3-local-rewrite.json) on that input. Only two style outputs lowered the measured score. Three shortened drafts required raw-signal comparisons. This is a smoke test on the first paired detector, not a fluency benchmark. The guards can miss changed meaning, and reducing a detector score cannot demonstrate better writing.

The optional Python research edition exposes a local observer/performer comparison using SmolLM2 and a separate probability-curvature diagnostic. [Three offline Binoculars runs](../eval/results/v3-binoculars.json) returned finite ratios without changing the baseline. They do not establish detection of future models. The browser needs no Python inference process. Desklib stays an independent, opt-in opinion. Its 70 false alerts on 120 matched human responses remain a warning against using it as an unrestricted tie-breaker.

## Release and license decision

[Inventory](../eval/results/v3-inventory.json) · [Training notices](../frontend/public/model/SG3-RESEARCH.txt) · [License review](LICENSES.md)

The original unlicensed conversion path was removed. The browser audit verified 40 package declarations, four declared binary assets, three research export manifests and nine fitting-source acknowledgments. No unknown asset was found by that check. This inventory does not clear downstream rights to all training material. Keep MIT application code separate from the proposed CC BY-NC 4.0 research weights. Retain the existing attribution model's separate terms. No corpora, conversion binaries, trained research weights or user passages belong in the release. Publication remains blocked by both the empirical misses and the requested audit review.
