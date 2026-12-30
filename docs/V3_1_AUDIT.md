# SpyGlass 3.1 Local audit

**Release blocked. The frozen teacher passed 9 of 18 detection checks.** It reduced false alerts and improved raw ranking. Strict missed 1,992 of 3,721 eligible generated documents, including 1,970 older GPT examples. It also lost assisted recall. The casual example still received a human verdict. Keep GitHub Pages at 2.3. No student was trained.

[Complete matrix and gate decisions](V3_1_MATRIX.md) · [Counts and confusion matrices](../eval/results/v31-audit.json) · [Teacher comparison](../eval/results/v31-diagnostics.json) · [Run evidence](../eval/results/v31-run.json) · [Local command](V3_1_LOCAL.md)

## What changed

The main benchmark has 45,456 documents. Evaluation also covered an independent 306-document style challenge and four reported AI passages with one URL control. Rows below use eligible documents only. The [matrix](V3_1_MATRIX.md) includes full denominators, ineligible cases, abstentions, reviews and all three modes. FP means a human document assigned a positive AI label. Positive labels include light, moderate and generated.

| Measure | 2.3 | 3C | 3.1 Local | 3.1 Browser | Local target |
| --- | ---: | ---: | ---: | ---: | ---: |
| GRADTEX AUC | 0.8974 | 0.9291 | 0.9446 | Unrun | ≥ 0.94 |
| Pooled human FP at 0.50 | 6.92% | 31.49% | 3.69% (451/12237) | Unrun | ≤ 15% |
| Generated | 29.40% | 44.93% | 46.47% (1729/3721) | Unrun | ≥ 90% |
| Older GPT combined | 2.13% | 18.36% | 20.69% (514/2484) | Unrun | ≥ 75% |
| Older specified prompt | 1.96% | 22.06% | 24.38% (274/1124) | Unrun | ≥ 75% |
| Older topical prompt | 2.28% | 15.29% | 17.65% (240/1360) | Unrun | ≥ 75% |
| All assisted | 45.03% | 67.52% | 65.82% (7860/11942) | Unrun | ≥ 78% |
| Light edits | 14.71% | 24.29% | 23.35% (346/1482) | Unrun | ≥ 45% |
| Moderate edits | 49.32% | 73.64% | 71.84% (7514/10460) | Unrun | — |
| Style imitation | 44.20% | 95.03% | 91.71% (166/181) | Unrun | ≥ 80% |
| GRADTEX human FP | 0.26% | 3.97% | 3.10% (192/6202) | Unrun | ≤ 3.5% |
| BEEMO human FP | 3.46% | 4.76% | 4.33% (10/231) | Unrun | ≤ 5% |
| Prompt responses FP | 1.52% | 1.21% | 1.07% (24/2236) | Unrun | ≤ 5% |
| Conservative GRADTEX FP | — | 1.18% | 0.61% (38/6202) | Unrun | ≤ 1% |
| Conservative BEEMO FP | — | 0.87% | 0.87% (2/231) | Unrun | ≤ 2.5% |

The local AUC target is 0.94. The untested browser target is 0.92. The 2.3 baseline has one operating point. Its raw signal is statistical. The 3C comparison uses register temperature before the older decision shifts. Its pure unscaled AUC was 0.92936. The prior 47.04% human false-alert figure used a different combined signal and extent rule. It cannot serve as a raw 0.50 baseline.

Of 12,237 eligible human documents, Strict flagged 312 (2.55%) and routed another 657 (5.37%) to Review. On GRADTEX generated drafts, 1,714 received the exact generated label, 14 moderate and one light. Another 550 went to Review and 1,442 received a human label. The high miss count therefore comes mostly from human calls and reviews. On light edits, 346 triggered any alert but just 128 received the exact light label. The style challenge broke down into 72/72 generated and 94/109 edited positives.

## Why older GPT was missed

The [scenario counts](../eval/results/v31-diagnostics.json) show a domain gap. All 250 fully generated GRADTEX training rows, 75 validation rows, 335 tuning rows and 657 calibration rows used `generate_topic`. In the final benchmark, `specified_prompt` and `topical_prompt` together supplied 2,484 of 3,721 eligible generated cases. The replay pool included GPT-3.5 Turbo and GPT-4 from UltraFeedback, but it provided no GRADTEX examples of those test tasks.

| Generated task | Eligible | Desklib | 3C raw | Fakespot | Stack raw | Strict |
|---|---:|---:|---:|---:|---:|---:|
| Generate topic | 1,237 | 1,187 | 1,234 | 1,226 | 1,229 | 1,215 |
| Specified prompt | 1,124 | 1,112 | 957 | 1,124 | 718 | 274 |
| Topical prompt | 1,360 | 1,346 | 1,148 | 1,359 | 832 | 240 |
| Older GPT combined | 2,484 | 2,458 | 2,105 | 2,483 | 1,550 | 514 |

Each cell counts positive calls. Raw columns use 0.50. Strict uses the frozen register adjustments and its 0.55 cutoff. The last row combines the preceding two rows. Both large teachers flagged **1,947 older drafts that Strict missed**. The combiner put substantial weight on 3C, and the human-weighted intercept reduced the signal on weaker positives. The second loss occurred in calibration. Of 2,484 older examples, 2,297 were routed to prompt response. In this register, 1,419 raw positives became just 374 Strict positives. The other two registers gained nine alerts in total.

At a fixed raw cutoff of 0.50, the stack detected 2,779/3,721 generated cases (74.68%). Strict retained 1,729 positives. Even bypassing operating adjustments would fall short of the 90% target. Desklib-SG31 alone reached 97.96% generated recall at 0.50, alongside 7.37% GRADTEX human false alerts. Fakespot reached 99.68% with 33.20% false alerts. Neither is a drop-in replacement at that cutoff.

### Ranking and reliability

| Eligible GRADTEX | AUC | Light vs human | Moderate vs human | Generated vs human | Brier | 10-bin ECE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Desklib-SG31 | 0.8965 | 0.7120 | 0.8882 | 0.9933 | 0.1669 | 0.1953 |
| SG-3C any AI | 0.9294 | 0.8254 | 0.9494 | 0.9144 | 0.0978 | 0.0186 |
| Fakespot RoBERTa | 0.8753 | 0.6456 | 0.8663 | 0.9920 | 0.1559 | 0.1279 |
| Stack raw | 0.9446 | 0.8301 | 0.9561 | 0.9579 | 0.1393 | 0.1710 |
| Strict score | 0.9016 | 0.7800 | 0.9323 | 0.8638 | 0.1965 | 0.2281 |

Here each teacher’s binary margin is clipped to ±14 before conversion to a signal. These metrics use the same 21,865 eligible GRADTEX rows. Lower Brier score and expected calibration error (ECE) are better. ECE uses ten fixed bins and depends on this benchmark’s class mix. The pooled AUC rewards good ranking of the many moderate edits. It hides losses on generated text. The raw stack ranks moderately edited writing well, but trails both larger teachers on generation. Register shifts further reduce AUC from 0.9446 to 0.9016. A shifted number like 96% is unsuitable as a verified personal probability.

### How stable were the changes?

| 3.1 Local minus 3C | Families | Change in points | 95% interval in points |
| --- | ---: | ---: | ---: |
| Generated | 3712 | 1.53 | 1.02 to 2.04 |
| Older GPT | 2484 | 2.33 | 1.69 to 3.06 |
| Assisted | 11798 | -1.70 | -2.16 to -1.26 |
| Light | 1479 | -0.94 | -2.37 to 0.67 |
| Moderate | 10350 | -1.81 | -2.25 to -1.37 |
| Human FP | 6201 | -0.87 | -1.19 to -0.55 |
| BEEMO FP | 230 | -0.43 | -1.74 to 0.87 |
| Prompt FP | 1526 | -0.13 | -0.39 to 0.09 |

Positive recall differences mean more detections. Negative FP differences mean fewer false alerts. Intervals use 1,000 paired bootstrap draws by available cluster or family. Missing identities, repeated authors across sources and historical reuse make these descriptive. The light-edit interval crosses zero. The broader assisted decline is more consistent.

## Real writing and model disagreements

| Case | Desklib-SG31 | 3C raw | Fakespot | Stack raw | Strict | Verdict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Casual | 30.99% | 54.83% | 0.91% | 13.60% | 3.84% | Human Written |
| Style imitation | 85.21% | 99.35% | 98.54% | 94.22% | 96.02% | Moderately AI-Assisted |
| Technical | 1.85% | 99.99% | 51.75% | 99.62% | 99.93% | AI-Generated |
| Short definition | 96.01% | 6.06% | 99.97% | 2.70% | 1.01% | Possible AI / Review |

These are detector signals. The four-case rule failed on all three checks. One example received a human call, two reached moderate or generated, and the casual sample fell below Review. The definition retained fewer than 80 words after source removal. Its provisional Review came from the short-input policy despite agreement between the two larger teachers. Removing the URL changed the combined score by less than 0.0001 percentage points. SG-3C dominated the binary stack on this example. Its technical-text signal also rescued a Desklib miss. The CPU command and GPU benchmark agreed on all five Strict verdicts, with a maximum score difference of 0.008 percentage points.

On the [earlier twelve examples](V3_COMPARISON.md), the [3.1 CPU recheck](../eval/results/v31-recheck.json) flagged all six AI drafts, three exactly as generated. It raised no positive alerts on six historical human excerpts and placed two in Review. 3C had one miss and one false alert. The small sample contains no assisted drafts and cannot outweigh the full audit.

## Human controls and historical drift

| Human cohort | 2.3 FP | 3C FP | 3.1 FP | 3.1 Review |
| --- | ---: | ---: | ---: | ---: |
| ESL/L2 essays | 0.00% | 0.00% | 0.00% (0/2031) | 0.00% (0/2031) |
| ELLIPSE | 0.00% | 0.00% | 0.00% (0/1944) | 0.00% (0/1944) |
| TOEFL | 0.00% | 0.00% | 0.00% (0/87) | 0.00% (0/87) |
| US grade 8 | 0.00% | 0.00% | 0.00% (0/88) | 0.00% (0/88) |
| Human date · Before 2020 | 0.14% | 3.17% | 4.00% (29/725) | 10.90% (79/725) |
| Re3 date · Before 2020 | 0.78% | 1.56% | 0.78% (1/128) | 3.91% (5/128) |
| Human date · 2020–2022 | 0.00% | 0.00% | 0.00% (0/34) | 0.00% (0/34) |
| OpenAssistant | 2.14% | 1.90% | 1.67% (14/840) | 5.71% (48/840) |
| Human revisions | 0.62% | 1.23% | 0.62% (1/162) | 3.09% (5/162) |
| Style human | 0.00% | 4.90% | 4.90% (5/102) | 5.88% (6/102) |
| Matched responses | 2.50% | 4.17% | 4.17% (5/120) | 7.50% (9/120) |

No false alerts were observed among the 2,031 eligible ESL/L2 essays. This finding cannot establish fairness across language, dialect or education groups. The date comparison is also limited. Of 14,427 human documents, 12,790 lacked verified dates. Before filtering for eligibility, 737 were from before 2020, 45 from 2020–2022 and 855 were later. The 2020–2022 eligible cohort contains only 34 Re3 revisions. The before-2020 cohort mixes historical literature and technical writing. Comparing Re3 within the same source reduces that mismatch. The data do not establish whether the base models memorized a passage. The [matrix](V3_1_MATRIX.md) links the version-specific Crossref and publisher records.

## How this run was built

The [plan and failure triage](V3_1_PLAN.md) were committed before adaptation in `a8de3b6`. [Reproduction instructions](V3_1_LOCAL.md) cover the research environment, input requirements and command order. The terminal command can analyze one local document without a server or online model. It is independent of the released app.

### Pair mining and replay

The [split manifest](../eval/results/v31-splits.json) separates mining, experience replay, adaptation validation, ensemble tuning, calibration and the unused distillation reserve. The final test, style set and user examples were closed during fitting. Selection of SG-3C and the research question used historical audits of these same benchmarks. They therefore measure regression against known challenges.

Desklib flagged 98 of 234 deliberately difficult source-labeled human documents at 0.50. These were 41 of 78 BEEMO responses, 35 of 40 OpenAssistant responses, 13 of 92 GRADTEX documents and 9 of 24 Re3 revisions. These fractions describe the mining sample only. A source’s human label cannot rule out undisclosed assistance.

The local Qwen model generated one [matched counterpart](../eval/results/v31-mirrors.json) for each false alert. Thirty-four continued the opening sentence. Mean absolute relative length error was 7.16%. After a URL interrupted generation, 61 completed results were preserved. Subsequent prompts explicitly excluded links and personal identifiers. Both prompt versions and per-row seeds are verifiable locally. No mirror exceeded the 0.85 TF-IDF veto or matched an excluded passage exactly. Maximum cosine similarity was 0.596. The overlap filter was allowed only to reject candidates. It returned no benchmark labels or model scores to training.

The 3,656 training rows contained 1,508 human negatives, 390 light edits, 360 moderate edits and 1,398 generated documents. The 848 matched pairs included the 98 synthetic pairs and 750 human/edit pairs. Replay included real human revisions, 195 GPT-3.5 Turbo and 205 GPT-4 outputs, newer families, technical and other writing. RAID itself was held out. This is partial coverage of attack styles. The synthetic generator is a single local model. Copies of first sentences retain a human-written prefix even though the generated continuation is supervised as AI.

### Adaptation

The [adapter code](../scripts/sg31_desklib_model.py) freezes the original classifier and backbone. It adds rank-8 query and value adapters to the last eight layers and a residual classification head. [Training](../scripts/sg31_desklib_train.py) used one epoch, 115 AdamW steps and 263,169 trainable parameters. Peak learning rates were 0.00008 for the adapters and 0.00002 for the residual head. The binary objective used 0.20 label smoothing, loss multipliers of 1.2 for human and 0.8 for light edits and a paired ordering penalty. Smoothing was fixed for this run. It was not selected by trying multiple schedules.

| Independent validation, 510 documents | AUC | False alerts at 0.50 | AI hits at 0.50 |
|---|---:|---:|---:|
| Original Desklib | 0.8145 | 48/220 | 200/290 |
| Desklib-SG31 | 0.8421 | 30/220 | 189/290 |

The adapter improved ranking while losing 11 positive decisions at this cutoff. The local training run peaked at 5.92 GiB of allocated GPU memory. On a 64-document check, adapted Desklib BF16 differed from FP32 by 0.087 percentage points on average and 0.374 at maximum, with zero label flips at 0.50. This is a precision pilot for one teacher. Browser parity still requires a real ONNX graph and at least 500 stratified documents.

### Combining teachers and selecting thresholds

Three sources of evidence were evaluated on identical text. Desklib-SG31 and Fakespot used the first and last 510 tokens when necessary. SG-3C combined overlapping 190-token windows with weights that account for repeated coverage. URLs, email addresses and citation lines were masked consistently. The new ensemble uses the unshifted SG-3C logits. No previous Strict penalty is carried over.

The [combiner](../scripts/sg31_stack.py) fits nonnegative logistic weights with twice as much total loss on human documents as on AI documents. It caps margins at ±14. The 13,685-row calibration set was divided by connected family into 4,827 coefficient-fitting, 2,307 temperature and 6,551 cutoff rows. Only eligible documents contributed. A separate 2,300-row tuning set chose among three penalties by ranking and joined the coefficient refit. The 510 adapter-validation rows stayed apart. Temperatures and cutoffs used separate families.

The [frozen fit](../eval/results/v31-fit.json) retained Desklib, the SG-3C any-AI and generation features, and a small contribution from Fakespot. The reply-framing heuristic had a 0.57% false-alert rate at one half-point of evidence on the temperature fold and weak ranking. It received zero coefficient, as did the direct extent feature. SG-3C extent still informs the predicted severity of a positive result. Scores in different units cannot be compared by coefficient magnitude alone.

The [first development rule](../eval/results/v31-fit.first.json) applied severe shifts to unrelated registers because a few BEEMO controls were misrouted. It caught only 3/244 light edits. Before opening the final test, I replaced that rule with a joint search in 0.10-logit steps. It maximized the mean of light, moderate and generated recall under simultaneous source budgets, keeping coefficients and temperatures fixed. The final rule caught 69/244 light edits, 1,345/1,738 moderate edits and 242/250 generated drafts on the cutoff fold. Those are in-sample operating-point results. Both fits are preserved. The same narrative threshold was selected for Strict and Balanced. They differ for other registers.

Supported Strict scores below 30% yield a human call only on eligible documents. Scores from 30% up to 55% go to Review. Scores at or above 55% trigger a positive verdict. Supported 60–79 word passages can only receive Review or a positive verdict in Strict. Other unsupported cases abstain. Review and abstention both count as misses for any-AI recall. A shifted score encodes an operating decision. It should not be interpreted as the probability that a particular person used AI or as the percentage of machine-written words.

## Verification and release

- [Python and browser dependency inventory](../eval/results/v31-inventory.json) covered 55 Python distributions including the local CUDA wheel, 40 browser packages, four browser binaries, nine fitting sources and four teacher or generation model declarations. No missing declarations were found in that scope. The inventory does not establish rights to every upstream training passage. The [research notice](V3_1_MODEL_LICENSE.md) separates MIT application code from noncommercial trained parameters. All new weights and passages remain outside Git.
- Zero intersections were detected on supplied family, author, prompt, tree, source, cluster and normalized-text keys across the final references and seven development partitions. The earlier 0.85 near-duplicate checks were inherited, with additional exclusions on the new mirrors. Missing GRADTEX writer IDs and original prompts, missing BEEMO writer IDs, dissimilar paraphrases and inaccessible teacher pretraining corpora limit these guarantees.
- The failure triage covered all 16 previous Playwright failures across four widths. The last 3.0 preview passed 12/28. No 3.1 browser build, parity run, UI switch, rewrite update or 3.1 Playwright result exists. No EditLens token, cloud inference, user-document uploads or paid services were used.
- The [verification record](../eval/results/v31-run.json) shows 101/101 Python tests passed. There was one Starlette dependency deprecation warning about the AnyIO BlockingPortal alias. Desklib scored the main set in 583.5 seconds and Fakespot in 194.1 seconds. They omitted some interior tokens for 932 and 1,105 documents respectively. Local research storage used approximately 0.87 GiB, excluding previously installed dependencies and prior experiments.
- The first audit returned exit status 1 as expected for a blocked release. After adding scenario diagnostics, the repeat audit confirmed the same 9 passes, 9 failures and zero Strict policy violations. The scores and thresholds were unchanged.

## What to test next

1. Keep these test cases out of fitting. Acquire independent, licensed examples of older prompted generations and human responses to comparable prompts. Include informal continuations, technical writing, dated human controls and authentic light edits. Reserve new families for confirmation before changing the model.
2. Evaluate separate nonnegative heads for generation and editing. Compare a frozen Desklib control, the adapted encoder and the combined heads on each task at matched human false-alert rates. Measure how often agreement between the two larger models is discarded. A universal override based on agreement would need its own human-error audit.
3. Measure reliability before applying sensitivity thresholds. Keep a probability estimate and a review decision separate. Compare per-register false alerts, recall, review load and calibration error on fresh families. Do not justify a release by counting Review as a detection.
4. Distill only after a new frozen Local run passes every required detection check. Hold the browser size, weight-only quantization, FP32 activation, parity, rewrite, 28/28 Playwright, attribution and approval requirements unchanged.
