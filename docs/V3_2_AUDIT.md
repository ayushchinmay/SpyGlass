# SpyGlass 3.2 Local audit

**Release blocked. The union passed 9 of 18 detection gates.** With the neural weights frozen, decoupling recovered 934 net generated alerts and 406 net assisted alerts over 3.1. It recovered only three net light-edit cases. Human false alerts fell from 312 to 249 in the main eligible human set. The casual example was still called human.

The benchmark comprised 45,456 documents, 306 separate style challenges and four reported AI examples plus a URL control. The 3.2 parameters were frozen before the benchmark was scored. These are regression results on known tasks. Earlier audits of the same benchmark motivated the architecture, so a new independent confirmation would still be needed.

[Local protocol and source credits](V3_2_LOCAL.md) · [Development manifest](../eval/results/v32-development.json) · [Frozen calibration](../eval/results/v32-fit.json) · [Full matrices and gates](../eval/results/v32-audit.json) · [Paired diagnostics](../eval/results/v32-diagnostics.json)

## Side-by-side detection

Rates use eligible English passages of at least 80 assessed words. Strict is the default except where indicated. A positive verdict includes light, moderate or generated. Review and abstention receive no detection credit. FP means false positive. The track-only columns count all alerts from that specialist, including cases both specialists flagged. The target column applies to the union.

| Eligible measure | SG-3C | 3.1 Local | 3.2 A only | 3.2 B only | 3.2 union | Target |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GRADTEX raw AUC | 0.9291 | 0.9446 | 0.8648 | 0.9421 | 0.9519 | ≥ 0.94 |
| Pooled raw human FP at 0.50 | 31.49% | 3.69% | 4.36% | 10.12% | 12.93% (1,582/12,237) | ≤ 15% |
| Generated | 44.93% | 46.47% | 64.45% | 47.00% | 71.57% (2,663/3,721) | ≥ 90% |
| Older GPT | 18.36% | 20.69% | 58.57% | 24.15% | 60.75% (1,509/2,484) | ≥ 75% |
| Specified prompt | 22.06% | 24.38% | 56.49% | 26.96% | 58.99% (663/1,124) | ≥ 75% |
| Topical prompt | 15.29% | 17.65% | 60.29% | 21.84% | 62.21% (846/1,360) | ≥ 75% |
| Assisted | 67.52% | 65.82% | 28.51% | 67.87% | 69.22% (8,266/11,942) | ≥ 78% |
| Light edits | 24.29% | 23.35% | 2.29% | 22.94% | 23.55% (349/1,482) | ≥ 45% |
| Moderate edits | 73.64% | 71.84% | 32.23% | 74.24% | 75.69% (7,917/10,460) | — |
| Style imitation | 95.03% | 91.71% | 45.30% | 95.03% | 95.03% (172/181) | ≥ 80% |
| GRADTEX human FP | 3.97% | 3.10% | 0.34% | 2.24% | 2.45% (152/6,202) | ≤ 3.5% |
| BEEMO human FP | 4.76% | 4.33% | 0.43% | 3.46% | 3.46% (8/231) | ≤ 5% |
| Response FP | 1.21% | 1.07% | 0.36% | 0.76% | 1.03% (23/2,236) | ≤ 5% |
| All human FP | 3.18% | 2.55% | 0.33% | 1.81% | 2.03% (249/12,237) | — |
| Conservative GRADTEX FP | 1.18% | 0.61% | 0.29% | 0.40% | 0.66% (41/6,202) | ≤ 1% |
| Conservative BEEMO FP | 0.87% | 0.87% | 0.43% | 0.43% | 0.87% (2/231) | ≤ 2.5% |

**Nine passes** cover raw AUC, pooled raw human FP, style recall, the three Strict and two Conservative human caps, and the decision invariant. **Nine failures** cover generated recall, older GPT pooled and its two constituent tasks, assisted and light-edit recall, and the three live-example gates. The three example failures overlap. They are not three additional documents. The 3C baseline uses the earlier temperature-scaled signal before sensitivity shifts, matching the [3.1 audit](V3_1_AUDIT.md).

## Which track contributed?

| Cohort | Eligible | A alone fires | B alone fires | Both fire | Union | Review | Human call |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GRADTEX human | 6202 | 13 | 131 | 8 | 152 | 347 | 5703 |
| BEEMO human | 231 | 0 | 7 | 1 | 8 | 10 | 213 |
| Prompt responses | 2236 | 6 | 15 | 2 | 23 | 29 | 2184 |
| Generated | 3721 | 914 | 265 | 1484 | 2663 | 427 | 631 |
| Older GPT | 2484 | 909 | 54 | 546 | 1509 | 377 | 598 |
| Assisted | 11942 | 161 | 4861 | 3244 | 8266 | 1086 | 2590 |
| Light | 1482 | 9 | 315 | 25 | 349 | 273 | 860 |
| Style | 181 | 0 | 90 | 82 | 172 | 7 | 2 |
| Style human | 102 | 0 | 2 | 0 | 2 | 8 | 92 |
| ESL/L2 essays | 2031 | 0 | 0 | 0 | 0 | 0 | 2031 |
| Human revisions | 162 | 2 | 1 | 0 | 3 | 0 | 159 |

These columns are mutually exclusive until the Union subtotal. A-only alerts rescued 909 older generations that B missed. B-only alerts recovered 4,861 assisted drafts that A missed. Among GRADTEX human controls, 21 generation alerts plus 139 editing alerts minus eight overlaps produced 152 union alerts. Across all eligible humans there were 249 positive alerts and another 518 reviews. Cohorts overlap and must not be summed.

The standalone track columns in the first table hold each track's cutoffs fixed. No retuning to the test set occurred. The audit verified the logical OR and preservation of either track's normalized caution band on all 45,767 inputs in all three modes. Zero policy violations occurred.

## What the thresholds cost

| Cohort | Raw A at 0.50 | Raw B at 0.50 | Raw union at 0.50 | Strict union | Exact level |
| --- | ---: | ---: | ---: | ---: | ---: |
| Generated | 95.00% | 88.12% | 98.12% | 71.57% | 64.45% |
| Older GPT | 96.62% | 82.65% | 97.54% | 60.75% | 58.57% |
| Assisted | 47.11% | 85.53% | 86.79% | 69.22% | 38.74% |
| Light | 8.37% | 58.91% | 60.46% | 23.55% | 11.61% |
| Style | 49.17% | 99.45% | 99.45% | 95.03% | 88.40% |

The unadjusted 3.2 score is the maximum of the two calibrated track signals. The Strict score is the maximum after register-specific shifts. These are different quantities. At 0.50 the raw union caught 3,651 of 3,721 generated passages, 2,423 of 2,484 older generations, 10,364 of 11,942 assisted passages and 896 of 1,482 light edits. But that same decision falsely flagged 865/6,202 GRADTEX humans (13.95%), 50/231 BEEMO humans (21.65%) and 404/2,236 human prompt responses (18.07%). Turning off operating adjustments would violate all three Strict caps.

The largest remaining loss was in the prompt-response route. Of 2,297 older examples routed there, 2,249 exceeded the raw 0.50 cutoff and 1,351 received a positive Strict verdict. The generation cutoff in this route was 6.49 log-odds, about 99.85% before normalization. Across all routes, **398 older AI examples with a raw union score of at least 90% were called human**. The same pattern occurred on 123 real human controls. The score shown at a cutoff is an operating signal and can conceal strong model evidence. This is a serious limitation even though the formal decision invariant passed.

The ten-bin expected calibration error on eligible GRADTEX was 2.92 percentage points for the raw maximum versus 19.47 for the shifted score. These measurements depend on the benchmark class mix. Neither value validates a probability for a particular user. In a future interface keep unshifted track evidence visible alongside the decision rule.

Any-AI recall also hides severity errors. The union assigned 2,398 of 3,721 generated passages the exact generated label. It recognized 8,266 assisted cases as AI-involved, but only 4,626 received their precise light or moderate category. A fired on 3,405 assisted cases and took precedence over B. This deserves a separate severity check.

## Matched changes from 3.1

| Cohort | New alerts | Lost alerts | Net points | 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Generated | 1028 | 94 | 25.10 | 23.47 to 26.66 |
| Older GPT | 1024 | 29 | 40.06 | 38.16 to 42.07 |
| Assisted | 771 | 365 | 3.40 | 2.83 to 3.96 |
| Light | 76 | 73 | 0.20 | -1.35 to 1.82 |
| Style | 8 | 2 | 3.31 | 0.00 to 6.63 |
| GRADTEX human | 50 | 90 | -0.64 | -1.00 to -0.29 |
| BEEMO | 2 | 4 | -0.87 | -3.03 to 0.87 |
| Human responses | 10 | 11 | -0.04 | -0.38 to 0.31 |

New and lost alerts compare the same documents. A negative change on human rows is an improvement. The intervals use 1,000 paired resamples of available source families or clusters. They are descriptive given missing writer metadata and benchmark reuse. The light-edit gain is too small to distinguish from noise. Style challenge rows are isolated from the main GRADTEX and human totals.

## The four examples

| Example | SG-3C | 3.1 Local | Generation | Editing | 3.2 verdict |
| --- | ---: | ---: | ---: | ---: | ---: |
| Casual | Human Written | Human Written | <0.01% | 1.61% | Human Written |
| Style imitation | Moderately AI-Assisted | Moderately AI-Assisted | 12.86% | 97.24% | Moderately AI-Assisted |
| Technical | AI-Generated | AI-Generated | 0.15% | 97.87% | Moderately AI-Assisted |
| Short definition | Inconclusive | Possible AI / Review | 5.14% | 1.22% | Possible AI / Review |

Generation and Editing are normalized Strict scores. The first example fell below both caution bands. The style and technical samples passed through B. The technical verdict lost exact severity compared with 3C. For the short example the unshifted generation signal was 96.69%, but the prompt-response adjustment reduced it to 5.14%. The short-input rule sent it to Review. Removing the URL produced the same verdict and a difference below 0.0001 percentage points. Only two of four reached moderate or generated. One was human and the casual example failed its own gate.

## Calibration choices and controls

- The [first fit](../eval/results/v32-basic.json) used register intercepts. The final fit also used continuous, source-independent register features. Weighted out-of-fold recall improved from 55.45% to 61.10%. This choice helped light edits on calibration (36 to 62 out of 191) but lost some older positives (479 to 464 out of 949). Fold 0 played no role in that selection.
- A grid and integer program allocated the two tracks' budgets jointly. It constrained the union including its overlap. The Strict out-of-fold GRADTEX allocation used 6 A and 63 B alerts with 5 shared, or 64/2,304 total. BEEMO had 1 and 3 with 1 shared, or 3/84 total. Responses had 1 and 4 with 1 shared, or 4/483 total. The corresponding design caps were 2.8%, 4.0% and 3.9%.
- **Disagreement boost rejected.** On the independent check fold it raised AI hits from 301 to 319 of 501 and human alerts from 24 to 26 of 642. It also exceeded out-of-fold budgets. No boost was applied to the benchmark.
- The local calibration pool retained 5,706 documents across 4,787 connected groups. The earlier cutoff controls were used for calibration only. There were zero observed training or test intersections on available keys. The 0.85 similarity screen and quotation veto reduce risk. MAGE, BEEMO and GRADTEX lack some author or prompt identifiers, so complete independence cannot be proven.
- Desklib-SG31 is binary. A separate scalar calibration maps its score to an editing extent proxy. The actual neural extent signal comes from SG-3C. No new neural head or backbone was trained. The specialist windows were evaluated together with the rest of B. These results do not isolate the causal effect of adding peaks.

## Verification and branch decision

The 107,802 main-set windows reproduced SG-3C's earlier document logits to a maximum absolute difference of 0.000006. The style and example sets had zero difference. CPU and GPU agreed on all 15 Strict example decisions across A, B and the union. The maximum score difference was 0.156 percentage points. This check does not establish browser parity.

All **114 Python tests passed** with one dependency deprecation warning. The [source declarations](V3_2_LOCAL.md) add Apache-2.0 MAGE to the previous inventory, with no new Python package or distributed model. The application code remains MIT. The offline research weights remain subject to the [noncommercial model notice](V3_1_MODEL_LICENSE.md). No documents, credentials or checkpoints were committed.

The 18/18 prerequisite failed. Generated recall, both older tasks and the live examples also missed, so the condition for editing-only fine-tuning was not met. No retraining, browser distillation, UI integration, ONNX parity or new Playwright run was triggered. GitHub Pages remains at 2.3 pending all gates and explicit approval.

The next experiment should measure prompt-response calibration on independent human answers and older generations, with more than the current 84 out-of-fold BEEMO controls. Test a separate caution rule for high raw evidence on that independent set. Evaluate severity separately from the binary union. Do not select a new operating point from the opened benchmark.
