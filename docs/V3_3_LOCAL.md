# SpyGlass 3.3 Local research protocol

Use the [gate audit](V3_3_AUDIT.md) to assess readiness and the [individual replays](V3_3_DIAGNOSIS.md) to inspect the earlier failure. These commands require the private research checkout and its frozen [3.2 dependencies](V3_2_LOCAL.md). A source checkout alone has no local teacher weights. The [3.1 model notices](V3_1_MODEL_LICENSE.md), [3C acknowledgments](../frontend/public/model/SG3-RESEARCH.txt) and additional 3.2 source terms still apply. Calibration, the adapted reader and derived data stay local for noncommercial research. No browser model or release asset is produced by this workflow.

## Inspect a document offline

Supply a UTF-8 text file. The command uses the frozen research decision rule including any failed experimental component. The JSON includes a separate floor verification flag. Both stages are unsuitable for automated authorship decisions.

~~~powershell
$OutputEncoding = [Text.UTF8Encoding]::new($false)
Get-Content -Raw -Encoding utf8 .\example.txt | .venv\Scripts\python.exe -B scripts/sg33_local.py --stage a
Get-Content -Raw -Encoding utf8 .\example.txt | .venv\Scripts\python.exe -B scripts/sg33_local.py --stage b
~~~

The CPU path loads the teachers sequentially. The alternative `--device cuda` requires a compatible local PyTorch build. Inference uses the project’s offline context. It does not store the document. The review floor applies to supported Strict inputs. Short English examples with 60–79 cleaned words remain provisional. Eligibility begins at 80 words. Unsupported inputs abstain.

## Protocol

1. Check the frozen 3.2 policy, feature and source hashes. Replay the eligible older-generation misses using the recorded 3.2 decisions. The one-based indices refer to the local sealed test order.
2. Compute calibration logits from the 3.2 teacher outputs. Each of folds 1–4 uses its own held-out model. Fold 0 uses the original four-fit ensemble. All five folds now participate in development. The original holdout role of fold 0 ended after the rejected pilot.
3. For each track, fit a bounded response-specific logit offset with regularized logistic loss. A second register model fit only to training human register labels uses fixed functional and structural cues to distinguish highly answer-like text within the predicted response route. It receives no author or source identifiers at inference.
4. Search separate A/B logit cutoffs on a 0.05 grid with an integer program. Count the union of flags once within each overlapping human population. Weight older generation, other generation, light editing, moderate editing and informal rewriting by 22%, 14%, 32%, 22% and 10%. Reward the correct specialist, with small penalties on extreme shifts and preferences for budget use. A second solve computes the largest feasible response spend on that grid. The search is empirical. It cannot ensure future FPR bounds.
5. With the document’s context fixed, the Strict score is the sigmoid of logit(0.55) plus a positive slope times the adjusted margin above the relevant cutoff. The slope is the smaller of one and the logit gap between 0.55 and 0.30 divided by the positive distance from the raw caution point to the effective cutoff. This keeps raw evidence at or above 0.90 for generation or 0.50 for editing out of the Human category. Consensus can additionally raise A to Review. It cannot create a positive on its own. If A fires, it takes severity precedence. Otherwise a B alert uses an extent boundary of 0.40. Review begins at 0.30 and a positive begins at 0.55.
6. Freeze before evaluating. Reconstruct the baseline predictions, compare the earlier cohort metrics and require the union rule for every mode. Check the two-family predicate separately on true and routed human responses. Failure of either 0.5% check blocks promotion independently of the 18 gates.
7. Only a failed light, assisted or casual-example gate authorizes Stage B. Preserve the generation model, register rule, floor, A cutoffs and all teacher outputs. Compare a digest of row identity, tier, floor, raw and adjusted A scores and all three generation verdicts across stages for each split.

## Track B training

The local Ollama process is loopback only. It verifies the pinned Qwen3.5 4B digest, disables cloud use and generates casual first-person mirrors from training prose. Cached completions are keyed to source and model. Quality checks reject obvious preambles, long deviations, missing first person and several stock phrases. Exact, sliding quotation and TF-IDF cosine checks at 0.85 exclude candidate copies of reserved material. Text is never embedded in the aggregate reports. These filters do not guarantee semantic equivalence, dialect authenticity or absence of every stock phrase.

The training mix includes paired GRADTEX token polishes, sentence replacements, moderate rewrites, first-person informal pairs and additional human controls from Re3, OASST and BEEMO. A deterministic subset of casual pairs gets the same regional spelling and spaced-hyphen transformations on both sides to reduce shortcut learning. Development and benchmark labels never enter neural training. The early-stopping partition is grouped inside training. The original encoder has seen those training families, so these internal selection metrics cannot measure unseen-author generalization.

The frozen SG-3C encoder processes 190 content tokens at stride 128 with a final end-aligned window. A private copy of its pooling layers is fine-tuned along with a window classifier and continuous sigmoid regression head. Normalized Levenshtein distance over the paired tokenizer sequences supervises document extent. Local edits are assigned to output windows, with deleted tokens credited to the closest surviving position. Window target values are capped at one. Human controls have zero AI edit targets even if a person revised the text.

The detection margin weights the best window by 0.50, the second by 0.25 and the window mean by 0.25. A single window supplies all three. Extent is averaged separately. Training combines document and window classification, matched-pair ranking and two smooth L1 regression losses. The saved epoch maximizes validation AUC plus 0.25 times pair accuracy minus 0.50 times edit MAE. A five-fold nonnegative logistic calibration combines the previous editing logit, pooled margin, extent logit and peak. Only B can spend the budget left by fixed A. The generation track has no access to the adapted reader.

## Replay from prepared 3.2 assets

Fit commands require a fresh output area. Preserve an existing freeze and use the audit commands directly to verify it. The CUDA commands use a local compatible PyTorch installation. The optional `SG3_TORCH_SITE` points to the site-packages directory of that build if it is separate from the project environment.

~~~powershell
.venv\Scripts\python.exe -B scripts/sg33_diagnose.py
.venv\Scripts\python.exe -B scripts/sg33_fit.py
.venv\Scripts\python.exe -B -m eval.v33_audit a
.venv\Scripts\python.exe -B scripts/sg33_report.py
~~~

A completed audit with exit 1 means promotion is blocked. A traceback means the job failed. Check the actual branch in the audit before the conditional run.

~~~powershell
.venv\Scripts\python.exe -B scripts/sg33_pairs.py
.venv\Scripts\python.exe -B scripts/sg33_train.py fit
.venv\Scripts\python.exe -B scripts/sg33_bfit.py
.venv\Scripts\python.exe -B scripts/sg33_train.py audit
.venv\Scripts\python.exe -B -m eval.v33_audit b
.venv\Scripts\python.exe -B -m eval.v33_diagnostics --cpu
.venv\Scripts\python.exe -B scripts/sg33_report.py
.venv\Scripts\python.exe -B -m pytest -q tests -p no:cacheprovider
~~~

Reader extraction uses resumable batches of up to 512 documents. It checks a 30 GiB disk reserve, limits CUDA allocations to 12 GiB or less and checks a 2.5 GiB free GPU reserve and 16 GiB process-RAM ceiling. Source texts, row outputs, model weights, local logs and intermediate vectors live under the ignored data directory. Publication still requires a successful independent browser audit, all 28 Playwright checks and explicit approval.
