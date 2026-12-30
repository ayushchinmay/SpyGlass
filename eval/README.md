# SpyGlass evaluation

This suite measures the statistical **document** classifier. A highlighted sentence combines local evidence and overlapping windows. Its score has a separate synthetic benchmark. Optional neural engines are diagnostics. They have no fitted weight in this benchmark.

## SG-2.3 experimental preview

[Audit and denominator checks](../docs/AUDIT.md) · [Document results](results/benchmark-v2.3.json) · [Playwright](results/ui-v2.3.json) · [Sentence results](results/lines-v2.3.json) · [CPU neural comparison](results/neural-comparison-v2.3.json)

The exact and any-alert recall fields include abstentions. See eligible_assisted_flag_rate and eligible_ai_flag_rate for the supported subset. The first fpr entry under operating_points uses eligible humans only. Desklib comparison commands are documented in [Verification](../docs/VERIFICATION.md).

## Earlier SG-2.2 experimental preview

[Current verification and failed checks](../docs/VERIFICATION.md) · [Document results](results/benchmark-v2.2.json) · [Browser results](results/ui-v2.2.json) · [Sentence results](results/lines-v2.2.json) · [Estimated extent](results/extent-v2.2.json)

The [old detector](results/benchmark-v2.1.json) used all 1,843 BEEMO human controls for evaluation. The new response model reserves entire prompt groups. The first eight hex digits of the group digest modulo five assign groups 0–2 to fitting, 3 to human reference calibration and 4 to evaluation. Only permitted sources enter the fit. The [matched comparison](results/structure-v2.2.json) reruns the old scorer on group 4. The public comparison is 33/362 versus 8/362. The latter estimate is 2.21% with a descriptive 95% Wilson interval of 1.12–4.30%. Below 3% on this set does not imply that the population rate is below 3%. The team inspected this benchmark during development, so independent replication is needed.

The BEEMO test includes 405 raw machine outputs and 382 expert revisions of machine output. The detector flagged 20 and 19 respectively. Those revisions run in the opposite direction to AI polishing human prose. On GRADTEX, the detector flagged 141 of 1,530 token-polished samples. The conservative operating point sacrifices many true positives.

The extent targets proxy word changes. In 400 examples per group the mean estimate was 4.7% on human samples, 12.3% on light edits, 44.6% on heavier edits and 38.1% on generated samples. On 400 synthetic joins it averaged 14.8% against a true generated word share of 49.1%. This failure on unfamiliar writing is substantially worse than the five mixed examples in the UI test. On 42,173 sentence spans from 3,745 synthetic joins the localizer reached 0.717 ROC-AUC. At the first line threshold its false positive rate was 2.36% and recall was 27.64%. These scores are unreliable as sentence-level evidence of authorship.

For reproduction, follow the [current build and evaluation commands](../README.md#reproduce-the-checks). The notes below preserve earlier results and methods for comparison.

## SG-2.1 findings

The [filtered SG-2.1 evaluation](results/benchmark-v2.1.json) covered 27,604 GRADTEX documents and 22,300 challenge documents. **A score cannot establish who wrote a document.** This is particularly important for small edits. Only 144/1,530 token-polished passages and 110/436 sentence-polished passages triggered an assistance or generation flag.

The GRADTEX AUC for any involvement was 0.8778, macro F1 was 0.5096 and coverage was 65.60%. F1 among decisions was 0.6503. The ten-bin ECE was 0.1777 and the Brier score was 0.1762. The following confusion counts include all 5,738 passages shorter than 80 words. The model abstained on each of them.

| Reference label | Called human | Called assisted | Called generated | Inconclusive |
|---|---:|---:|---:|---:|
| Human | 5,420 | 75 | 0 | 2,691 |
| Assisted | 2,235 | 7,049 | 562 | 4,617 |
| Generated | 1,300 | 635 | 832 | 2,188 |

| Calibration target | Score threshold | False alerts on eligible humans | Hits on eligible assisted or generated |
|---|---:|---:|---:|
| 5% | 0.78327 | 75/6,202 (1.21%) | 9,078/15,663 (57.96%) |
| 2% | 0.91511 | 14/6,202 (0.23%) | 7,519/15,663 (48.00%) |
| 0.5% | 0.98672 | 1/6,202 (0.016%) | 4,947/15,663 (31.58%) |

Thresholds do not transfer reliably between domains. The overall GRADTEX human false alert rate was 75/8,186 (0.92%). BEEMO had 177/1,843 (9.60%), including 14 fully generated calls. On 835 labeled generated RAID samples, just 153 were flagged for any involvement. This convenience sample uses the publicly labeled training partition for external evaluation only. It does not estimate performance on the official RAID test population.

In the ELLIPSE holdout, 5/1,952 human essays triggered a flag. In the smaller Liang comparison, TOEFL essays had 1/90 flags and US grade-eight essays had 0/88. The gap was +1.11 percentage points (approximate 95% interval −3.17 to +6.03 points). This observation cannot establish parity. Five of 242 original Gutenberg passages and three of 355 additional book passages triggered flags. Zero false positives on classic writing remains unmet.

The [post-filter passage check](results/overlap-v2.1.json) found no remaining shared 40-word anchors between splits. The [separate line benchmark](results/lines.json) scored 42,173 spans from 3,745 constructed pairs of human and generated passages in the same domain. AUC was 0.7132, ECE 0.2025 and Brier 0.2583. At the nominal 0.5% cutoff, the observed human span flag rate was 0.18% and the hit rate was 11.91%. Almost all spans were shorter than 80 words. This exercise assesses localization in artificial joins. It cannot validate the probability that any individual sentence was edited by AI in a real draft.

## Run locally

Use Python from the project environment with requirements-eval.txt installed. The tests require no external connections. The benchmark also requires prepared rows from the setup steps in the [project README](../README.md). Run from the project root.

~~~shell
python -m pytest -q tests
python eval/run_benchmark.py
python eval/overlap.py
python eval/longitudinal.py
python eval/latency.py
~~~

Add --neural to the latency command to run installed neural diagnostics on CPU. It checks the presence of real token ranks and curvature when Fast-DetectGPT is enabled. The latency figures exclude browser rendering and network transport. They include engine loading in the cold case. Each warm band takes the first 40 matching documents in the first 1,100 test rows. RSS is process peak working set on Windows, sampled resident memory elsewhere. VRAM was not measured during these CPU-only tests.

SPYGLASS_ROWS selects a separate directory of train, fit, cal, test and audit JSONL files. SPYGLASS_BUILD selects a directory of statistical artifacts for evaluation. SPYGLASS_DATA is the application data folder. Tests and the profile study use temporary storage. A training set is never opened by the inference server.

The benchmark checks hashes of the three numerical model files, the calibration row count and all split identifiers and normalized text digests. It stops if an identifier or normalized document crosses a split. It processes up to 256 documents at a time. The local score cache contains numerical outputs and corpus categories only. The --reuse option accepts it only after input, scorer and cache hashes match. Aggregated reports go in results. Avoid publishing source corpora, per-user samples or model setup credentials.

## Read the results

* A document is positive for the binary task if its corpus label says assisted or generated. ROC AUC, Brier score and expected calibration error (10 equal bins) use the continuous score across all documents. AUC measures ranking. ECE and Brier depend on the corpus mix. An alert threshold percentile does not describe a posterior probability.
* The three categories are human, assisted and generated. Macro F1 counts an inconclusive result as a missed true class. The decided-only version removes inconclusive results from both numerator and denominator. Read it alongside coverage. Four-level confusion matrices additionally compare polish and other assistance as scenario proxies for severity.
* The 5%, 2% and 0.5% operating points use the frozen score cutoffs from calibration. Their denominators contain supported documents of at least 80 words. Actual assisted or generated classifications also use intensity. The overall human false-positive rate uses all human documents, including abstentions. For example, an inconclusive assessment of a human document lowers coverage and is not a positive flag.
* Wilson intervals use individual documents as units. Shared prompts, common sources and repeated author excerpts mean that true uncertainty can exceed these nominal intervals. The TOEFL versus US grade-eight gap compares cohorts with different topics, ages, lengths and backgrounds. It does not measure a causal effect of first language.
* The profile simulation reserves the same 20 unseen excerpts per book across all reference counts. Every reference comes from the first 20 other excerpts. ELLIPSE and CS224N measure mixed-author domain behavior. They lack the repeated author labels required to verify student-level voice matching. A noise test deliberately mislabels half of 20 human documents. No global score increases are allowed during this check. A one-sided correction can still harm recall.
* The socket guard rejects Python DNS, outbound connections and sendto calls during scoring and in-process client tests. Provider tests use synthetic HTTP responses to exercise streaming and failures. These checks do not establish operating-system or third-party model-server isolation.

## Early audit and failure analysis

The [initial SG-1.0 audit](results/benchmark-v1.json) tested 28,135 GRADTEX documents and 14,575 external challenges. AUC was 0.8971. Three-class macro F1 was 0.5294 across all rows and 0.7220 among the 60.16% that received decisions. ECE was 0.1462 and Brier 0.1530. None of the 5,741 short GRADTEX documents received a decision. The model flagged just 19 of 8,490 GRADTEX human documents, yet flagged 92 of 242 classic book passages and 507 of 1,843 BEEMO human responses. BEEMO alone included 40 false fully generated calls. Only 110 of 1,580 token-level polish cases and 1,326 of 4,955 generated documents received any positive flag. These failures motivated a broader training and calibration mix. This initial audit must not be represented as independent final evidence after that decision.

The secondary [SG-1.0 passage check](results/overlap-v1.json) compared three 40-word anchors per document. Despite disjoint normalized documents, GRADTEX sometimes repeats passages. Removing 416 affected test rows reduced AUC by 0.00162 and macro F1 by 0.00250. The check also identified 266 fit rows and 253 calibration rows with fragments from earlier stages. Anchors do not catch every overlap or paraphrase. A sensitivity analysis does not correct the original fit.

The [initial profile study](results/longitudinal-v1.json) reduced alerts from 36/100 to 35/100 on five authors with 20 disjoint examples per author. The [initial local latency run](results/latency-neural-v1.json) completed 150–299 word default scans in 9.62 ms median, 13.46 ms p95. A single 108-word cold diagnostic run using StyleDistance, LUAR, Desklib, Fast-DetectGPT and Binoculars on CPU took 20.03 seconds with a first engine event in 5.21 ms and a 2,229 MiB peak working set. These timings are local observations.

## Broader controls

The [SG-2.0 diagnostic run](results/benchmark-v2.json) kept the earlier main test documents and evaluated additional controls reserved by book, essay family, paper or contributor where identifiers were available. It improved human false-positive rates on several shifted corpora. Classic passages fell from 92 to 5 flags out of 242. ELLIPSE fell from 91 to 6 out of 1,976. BEEMO fell from 507 to 177 out of 1,843, including 14 fully generated calls. On GRADTEX, coverage improved from 60.16% to 65.89% but the human false-positive rate rose from 0.22% to 0.88%. AUC declined to 0.8794, macro F1 to 0.5122 and ECE worsened to 0.1765. The classifier flagged 147 of 1,580 token-polished documents. Both training mix and human threshold data changed together.

| Additional SG-2.0 cohort | Human given any positive flag | Generated given any positive flag | AUC |
|---|---:|---:|---:|
| Books-2 | 4/460 | — | — |
| Ghostbuster | 24/406 | 2,258/2,436 | 0.9782 |
| SciDet | 0/122 | 143/246 | 0.9425 |
| OASST | 49/855 | — | — |
| SlopBench | 62/1,289 | 796/1,290 | 0.9127 |
| SlopBench-Hard | — | 283/387 | — |

SlopBench-Hard also contains 363 assisted passages, of which 150 were flagged. OASST uses contributor metadata and may include unreported model assistance. Its three fully generated calls merit follow-up. The [profile study](results/longitudinal-v2.json) had one fewer false alert after ten references on the 100 fixed held-out passages. This difference alone is too small for a general claim about the effectiveness of profile learning.

The [SG-2.0 overlap check](results/overlap-v2.json) found the same initial GRADTEX fragments. The subsequent SG-2.1 procedure keeps the trained engines and refits the meta-model and operating thresholds after filtering. The guard indexes each earlier document's non-overlapping blocks of 20 normalized words. It tests every 20-word window from later documents and drops all members of any matched source group. Thus any consecutive 39 equal whitespace-delimited words necessarily contain an indexed block, regardless of alignment. Even a shorter exact match can drop a group. This precaution cannot rule out shorter reuse, paraphrases or shared unknown authors.

The guard removed 346 fit rows, 326 cutoff calibration rows, 531 GRADTEX test rows and 129 external challenge rows. One whole book containing a match was removed. SG-2.1 reuses most examples assessed previously, so its results are regression and contamination checks. A new independent evaluation would require a further unseen cohort.
