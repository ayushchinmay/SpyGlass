# SpyGlass 3.2 Local research protocol

This experiment reuses the frozen 3.1 encoders. The only learned changes are calibration functions, track coefficients and decision thresholds. Model parameters and source texts remain local. The current browser and Pages deployment are separate.

## Run a local analysis

Use a prepared research checkout containing the private checkpoints and frozen model. The public source checkout does not include those files. Pipe a UTF-8 document into the research command.

```powershell
$OutputEncoding = [Text.UTF8Encoding]::new($false)
Get-Content -Raw -Encoding utf8 .\example.txt | .venv\Scripts\python.exe -B scripts/sg32_local.py
```

The command defaults to CPU FP32. A compatible CUDA build with `--device cuda` enables the mixed-precision Desklib path. The program reads standard input and writes JSON to standard output. It blocks Python socket access during inference. It has no web server or external model provider.

The generation and editing tracks each return an unshifted signal, a Strict score relative to the relevant operating cutoff and verdicts for all three modes. The union takes the larger normalized score. A signal of 80% does not mean that 80% of the text is synthetic. The editing extent is separate. Review is an uncertainty category. No output establishes authorship or misconduct.

## Calibration data and terms

The [3.1 notice](V3_1_MODEL_LICENSE.md) and [3C acknowledgments](../frontend/public/model/SG3-RESEARCH.txt) apply. Application code remains MIT. The new calibration parameters are designated for noncommercial research under CC BY-NC 4.0 subject to the original terms. No weights, source passages, local caches or credentials are part of this change.

The additional direct data source is [MAGE by Li and colleagues](https://huggingface.co/datasets/yaful/MAGE/tree/342663f0a2b775455c023f5d36a1341ff0ec5402), declared [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0). The research script reads only the original training CSV. It selects English topical and specified generations, normalizes the source's GPT-3.5 spelling in metadata, and groups and deduplicates examples. MAGE retains its original attribution and license. No corpus text is distributed. The [development manifest](../eval/results/v32-development.json) records the file checksum and exclusions.

The new calibration collection has 5,706 eligible documents across 4,787 connected groups. It includes 1,174 MAGE generations from GPT-3.5 and Davinci 002/003, 149 UltraFeedback responses including 65 early GPT-4 generations, 240 GRADTEX generations from Gemma and Mistral and 72 GPT-5 generations from MAABench. Its 918 paired edits include 236 token polishes and 219 informal style rewrites. Informal examples measure edited style mimicry. They cannot represent every casual generation strategy. Human controls include 108 BEEMO responses, 65 OpenAssistant responses, 21 Re3 human revisions and the original drafts paired with their edits.

The source families include eligible documents from the 3.1 cutoff-selection partition. Prior exposure to operating-point selection is disclosed. That partition was never used to fit the neural weights. The 2.3 audit file included BEEMO rows later partitioned for 3.x. A preliminary filter that rejected all of this older audit left no usable BEEMO controls and was rejected before model fitting. The final exclusion checks use the complete 45,456-document benchmark, style set, live probes, all relevant training folds, the earlier fitting and validation data, 3.1 mining, coefficient fitting and temperature fitting, and the full original GRADTEX training and test files. Prompt IDs, available authors, families, message trees, source hashes, normalized text, quotation blocks and 0.85 TF-IDF similarity enter the checks. Twenty-eight candidate groups failed the quotation check. Connected groups stay together. MAGE lacks prompt and writer IDs. GRADTEX and BEEMO also have documented metadata gaps. Unknown shared prompts, identities and upstream model training membership cannot be certified from these sources.

## Architecture

- **Generation** uses frozen Desklib-SG31, the original Desklib detector and Fakespot. It includes minimum margins for both Desklib variants against Fakespot plus an additional high-agreement feature. All generation evidence coefficients are nonnegative.
- **Editing** uses SG-3C edit and involvement contrasts, edit extent, Desklib-SG31 and textual features. Desklib-SG31 has one binary logit. A one-dimensional fractional logistic calibrator projects it onto extent from human/edit pairs. SG-3C provides the actual neural extent output. No new neural head was trained.
- **Window peaks** combine the light-plus-moderate probability with the extent signal at weights 0.65 and 0.35. The editing model receives the maximum, mean of the two largest scores, 90th percentile, peak above that percentile and window count. Full-document SG-3C heads use inverse overlap weighting for 190-token windows at stride 128. A one-window document has identical maximum, top-two mean and 90th percentile. The two larger detectors read the first and last 510 tokens. A very long document can therefore contain edits outside their coverage.
- **Probability fits** use four held-out folds for out-of-fold scores, separate track objectives and register-specific temperature scaling. The fifth fold is reserved for the disagreement decision. At inference the four logit predictions are averaged within each specialist. Generation examples never enter the editing fit. Edits never enter the generation fit. Each track learns against the same human controls.
- **Register comparison** contrasts a three-route intercept with additional continuous offsets for audience, tense, formatting, function-word categories, length and the register head's margin. These offsets are learned separately in each track. They use no source names, prompt IDs, document hashes, test outputs or topic n-grams. The selection metric is the weighted union recall on folds 1–4. Fold 0 stays outside the selection calculation. The [first calibration](../eval/results/v32-basic.json) and [selected calibration](../eval/results/v32-fit.json) are preserved. Neither pass updates the encoders.
- **Budget search** uses a grid of two cutoff margins per register. An integer program selects one pair for each route, maximizing weighted recall while counting the actual union of human alerts against simultaneous source budgets. A detection on both tracks spends one alert. The objective gives light edits 30%, other moderate edits 25%, informal edits 13%, older generation 17% and other generation 15%. Each contribution rewards union detection at 78% and the corresponding specialist at 22%. A small squared-margin penalty discourages extreme cutoffs. The realized shares of false alerts are measured directly. The model does not assume independent errors.
- **Disagreement check** adds 0.60 times the absolute probability gap to the leading logit only when the leader reaches 0.70 and the gap reaches 0.35. Acceptance requires strictly more Strict positives on held-out AI documents, zero additional held-out human alerts across modes and compliance with every out-of-fold budget.
- **Decision** subtract each route’s selected cutoff from its own margin. Map a zero difference to 55% and take the maximum across tracks. A generation alert yields Generated. Editing alone uses the estimated extent to separate light and moderate at 0.40. The below-threshold band from 30% up to 55% routes to Review. Strict allows provisional Review or AI calls for supported 60–79 word documents. Shorter or unsupported inputs abstain. Neither Review nor abstention earns recall credit.

## Reproduce the run

The [prior environment](V3_1_LOCAL.md) supplies the frozen checkpoints, source files and earlier evaluation caches. Store the pinned MAGE training CSV in `data/sg32/mage-train.csv`. Use a separate experiment directory for a fresh run and preserve prior evidence. A completed freeze refuses refitting. Cached chunks are keyed by source, code and model signatures and checked against ordered text digests.

```powershell
.venv\Scripts\python.exe -B scripts/sg32_split.py
.venv\Scripts\python.exe -B scripts/sg32_features.py cal
.venv\Scripts\python.exe -B scripts/sg32_fit.py
.venv\Scripts\python.exe -B scripts/sg32_refine.py
.venv\Scripts\python.exe -B scripts/sg32_features.py test style screens
.venv\Scripts\python.exe -B scripts/sg32_local.py --check-screens
.venv\Scripts\python.exe -B -m eval.v32_audit
.venv\Scripts\python.exe -B -m pytest -q tests --junitxml=data/sg32/pytest.xml
.venv\Scripts\python.exe -B -m eval.v32_diagnostics
```

The held-out jobs verify the freeze before scoring. The two unchanged 3.1 prediction streams are reused only after hash and order validation. The original Desklib and all SG-3C windows are scored afresh. The audit checks the union rule on every document and mode, verifies the earlier comparison rows and writes aggregate results. Exit code 1 with a completed audit means the detection gate is still closed. A traceback means execution failed. The diagnostic command also checks the original [MAGE snapshot metadata](https://huggingface.co/api/datasets/yaful/MAGE/revision/342663f0a2b775455c023f5d36a1341ff0ec5402) saved as `data/sg32/mage-meta.json`. See the [full audit](V3_2_AUDIT.md) for the decision and remaining limitations.
