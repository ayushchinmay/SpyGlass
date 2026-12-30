# SpyGlass 3.1 research plan

**Gate 0 precedes adaptation.** Keep GitHub Pages at 2.3 and the research branch local. No distribution of third-party weights or corpus examples. The existing local audit exception for incomplete writer IDs remains in force. The teacher must pass the specified quality checks before any distillation, browser upgrade or attempt to close the release suite.

## Why the third trial regressed

I compared the [3.0 audit](V3_AUDIT.md), previous predictions and loss implementations. The earlier report calls the register-temperature signal “raw” because it precedes sensitivity adjustment. I also computed pure model separation directly from the frozen class logits, using logsumexp of the three AI classes minus the human logit. These are three different quantities.

| Run | Pure logit AUC, eligible GRADTEX | Pure logit AUC, all | Temperature only, all | Strict signal AUC, all |
|---|---:|---:|---:|---:|
| [3A](../eval/results/v3-modes-3a.md) | 0.92635 | 0.90599 | 0.90499 | 0.8444 |
| [3B](../eval/results/v3-modes-3b.md) | 0.91514 | 0.89407 | 0.89345 | 0.8717 |
| [3C](../eval/results/v3-modes-3c.md) | 0.92936 | 0.90945 | 0.90891 | 0.8463 |

Use **3C** for paired-edit evidence. The [original loss](../scripts/sg3_train.py) combines four-way cross-entropy, 0.65 intensity BCE, 0.22 register cross-entropy and a 0.25 paired ranking term. [3B](../scripts/sg3_refine.py) added 0.65 hard-human and 0.22 paired-light terms. [3C](../scripts/sg3_strict.py) restarted at 3A, added 0.40 two-sided hardness and 0.16 paired ordering, and changed the data and source weights. The 3B trial lost raw separation. The 3C trial improved it. Because the corpus and loss both changed, these observations cannot establish which factor caused a regression. The old reading of 47.04% false positives used a 35% signal **or** 50% involvement rule. It does not measure 3.1's 0.5 probability gate.

On [six new AI and six historical human samples](V3_COMPARISON.md), 3C made two errors versus none for 3A/B. The third checkpoint ranks well globally but shows an important route-dependent failure. The first user example was routed to prompt response. Its 56.6% pre-adjustment signal became 1.64%. Desklib's 41.24% would also miss at a 50% cutoff. This warrants a review band. A four-case override would contaminate evaluation.

## All sixteen failures

The same four assertions failed once each at [320](../eval/results/ui-v3.0-strict-320.json), [390](../eval/results/ui-v3.0-strict-390.json), [768](../eval/results/ui-v3.0-strict-768.json) and [1440 px](../eval/results/ui-v3.0-strict-1440.json). These are repeated tests on the same documents.

| Check | 320 | 390 | 768 | 1440 | Diagnosis |
|---|---|---|---|---|---|
| AI regressions | Fail | Fail | Fail | Fail | Detector. S01 human at 1.643% and S04 inconclusive at 0.1248%. |
| Polished writing | Fail | Fail | Fail | Fail | Detector. H01 human at 28.304%, above the required score below 25%. |
| Mixed passages | Fail | Fail | Fail | Fail | Extent. M01 72.08%, M03 16.19%, M04 17.54% and M05 76.67% outside 30–70%. All five localized correctly. |
| Rewrite deltas | Fail | Fail | Fail | Fail | Sixteen of 50 paraphrases and five of ten Humanize attempts missed the 0.01 point reduction. All changed and passed integrity checks. |

Creative missed G01, G02, G04 and G06. Concise and Technical each missed G02–G04. Academic missed G01–G04. Conversational missed G02 and G06. Humanize missed G02, G03, G04, G06 and G10. No state or UI failure accounts for these misses. Leave the original 28 checks intact.

## License gate

- [Desklib v1.01](https://huggingface.co/desklib/ai-text-detector-v1.01/tree/5fdea974cd4287c61674951ec78803aa274e2fb7) declares MIT. The existing local safetensors file matches the official SHA-256 c024a1704c65f5a4bffeda58745c58fc0ed67d6ca07b158b068a257238815265. Use the documented masked-mean head. Load no remote code.
- [Fakespot RoBERTa](https://huggingface.co/fakespot-ai/roberta-base-ai-text-detection-v1/tree/f9cdb14d1f8b105f597d80fa7b56f20c6ea0e9db) explicitly declares Apache-2.0. The local safetensors SHA-256 is adc87ded15a8fbea26dec51a747adfd59ad1e9021073287e7e5e29209564e56c. Use its Human/AI label map and local tokenizer. No provider code or hosted predictions. Admit only with a nonnegative fitted weight.
- Preserve the [3C training notices](../frontend/public/model/SG3-RESEARCH.txt), including Microsoft DeBERTa, MAABench, GRADTEX, BEEMO, No Robots, Re3, Ghostbuster, UltraFeedback, SciDet and OpenAssistant. [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) declares Apache-2.0. Use the installed digest from the prior trial for local fictionalized mirrors. Use the licensed replay sources to cover reviews, news, technical writing and essays. Keep the RAID benchmark itself sealed.
- [DeBERTa-v3-base](https://huggingface.co/microsoft/deberta-v3-base) declares MIT and [ModernBERT-base](https://huggingface.co/answerdotai/ModernBERT-base) declares Apache-2.0. Neither is needed before teacher acceptance. No EditLens access or token is needed. Exclude gated, undeclared or incompatible artifacts. Code stays MIT. New research weights are designated CC BY-NC 4.0 subject to upstream obligations. A declared model license cannot clear all underlying corpus rights.

## Data and resources

The [split manifest](../eval/results/v31-splits.json) freezes hashes, sizes, registers, generator counts and supplied-family intersections. [Preparation](../scripts/sg31_splits.py) inherits the 3.0 source and 0.85 TF-IDF vetoes, joins groups transitively by known author, prompt, instance family, cluster, source and cleaned text, then reserves independent partitions. The mining partition is unseen by Desklib adaptation. It comes from earlier 3C training sources, so it cannot serve as an independent estimate of 3C accuracy. No test text, live example or service label is a training source.

1. Run frozen Desklib on the reserved human rows. Mirror every false positive at 0.5 using the same subject, length and register, including first-sentence continuations and plain or informal prompts. Preserve row lineage. Filter copied or unsafe generations. Only an isolated overlap check may compare new text with sealed passages for exclusion. It returns vetoes, never labels or scores.
2. Join matched pairs with disjoint replay, including genuine human revisions, light and moderate pairs, GPT-3.5, GPT-4, modern families and multiple domains. Use low-rate rank-8 LoRA on the top eight query/value projections and a small head adjustment. Check numerical drift before considering mixed precision. Use validation for model choice, never the final references.
3. Use held-out calibration families for nonnegative logistic stacking of Desklib-SG31, frozen 3C, Fakespot and high-precision structural indicators. Keep model fitting, temperature fitting and operating-point selection disjoint. Use raw logit separation as a diagnostic before applying register temperatures or mode thresholds. Test once after freezing all choices. The legacy writer and prompt gaps still prevent a universal independence claim.
4. The reserved distillation pool remains inactive. If the teacher passes, add independently cleared L2, dated human and unlabeled controls after overlap checks. Fit soft-target KL, Huber intensity and register supervision. Require a graph under 280 MB, weight-only INT8 and floating activations, then verify browser parity across at least 500 inputs. UI wiring and final browser comparisons depend on that gate.

Use one GPU job at a time on the 16 GB local card. Keep training under 12 GiB and retain free headroom for the desktop. Limit new storage to 10 GiB, preserve all prior runs, verify hashes before reuse and keep interrupted outputs until checked. No paid inference or publication. Check a 64-row numerical and throughput pilot before long runs.

## Locked decision rules

For supported eligible Strict inputs, scores below 30% may be human, 30% through just under 55% go to Possible AI / Review, and 55% or higher must receive an AI category. Review is distinct from a positive verdict and counts as a miss in any-AI recall. Short supported 60–79 word passages can be reviewed or flagged but cannot receive confident human decisions. Report eligible and overall denominators separately, including abstentions, reviews and exact class accuracy.

Apply the requested eligible gates separately to Local and Browser. Require unadjusted AUC of 0.94 and 0.92 respectively and raw pooled eligible human false alerts at 0.5 of at most 15%. Require generated recall of 90%, each older category and pooled older recall of 75%, assisted 78%, light 45% and style 80%. Strict human caps are 3.5% GRADTEX, 5% BEEMO and 5% responses. Conservative caps are 1% GRADTEX and 2.5% BEEMO. None of four live cases may be human, at least three must be moderate or generated and casual must reach review. Preserve 100% Python tests, 28/28 offline browser checks, mean parity at most 0.50 points and max 2.50, verified terms and approval. Mark unrun stages as unevaluated.
