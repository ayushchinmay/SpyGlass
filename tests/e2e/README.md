# Offline detector checks

The browser defaults to Balanced. The paired research matrix explicitly selects Aggressive (formerly Strict) to preserve its original protocol. Use `SPYGLASS_UI_RUN=strict` for candidate 3C. The original two trial reports were recorded before the mode control was added. Preserve them as historical results. For later reruns, set a new run name and point `SPYGLASS_UI_EXPORT` at `strict/export`.

The frozen manifest lists 30 materialized ordinary cases and four private screenshot regressions. Store the latter in the ignored `data/sg30/screens.json` as an array of objects with `id` and `text` fields, S01 through S04. The browser verifies their hashes. S05 in the separate Desklib check is S04 without its URL. The private inputs cannot be reconstructed from the repository. The style test uses the first 16 qualifying local Qwen generations in the separately frozen `data/sg30/strict/style.jsonl`. All cases are scored before evaluating the quality assertions. The URL ablation, 16 casual cases and four difficult examples supplement the original 30. No raw passages are included in the reports.

With the model artifacts, fitted policies and browser runtime installed, the local final checks from the project root are

~~~powershell
$env:VITE_PUBLISH_MAA = 'true'
npm --prefix frontend run build:pages
$env:SPYGLASS_UI_VERSION = '3.0'
$env:SPYGLASS_UI_RUN = 'strict'
node frontend/node_modules/@playwright/test/cli.js test --config tests/e2e/playwright.config.ts --workers=4
python frontend/qa_paired.py --workers 4 --export strict/export --fp32 strict/predictions.jsonl --result v3-parity-strict.json
python frontend/qa_detector_controls.py --build frontend/dist-pages --export data/sg30/strict/export
python frontend/qa_matched.py
python -m eval.v3_explorer
~~~

The matched check uses the locally retained, public-domain and newly generated comparison texts and the recorded service labels. It makes no remote submissions. Run the license inventory separately with `python scripts/sg3_licenses.py`. No command above publishes the site.

Run from the repository root with a local Pages build, Chromium, the evaluation environment and the [frozen fixtures](../fixtures/eval_corpus.json). See [verification](../../docs/VERIFICATION.md) for initial setup. After the reference book and test partitions are present, `python tests/fixtures/materialize.py` verifies the manifest and reconstructs the passages offline. Keep the resulting `data/sg22/fixtures.json` and Playwright failure snapshots private.

The default project exercises SG-2.3. The SG-3.0 research run additionally requires the local model, tokenizer, tokenizer config, calibration and manifest in `data/sg30/export`. It runs at 320, 390, 768 and 1440 pixels. These PowerShell examples use two CPU workers.

~~~powershell
$env:SPYGLASS_UI_VERSION = '3.0'
node frontend/node_modules/@playwright/test/cli.js test --config tests/e2e/playwright.config.ts --workers=2
~~~

To preserve those reports while testing a second model and build, give the run a distinct name. This example reads the model from `data/sg30/refined/export`. Set `SPYGLASS_UI_EXPORT` to override that path relative to `data/sg30`. Set `SPYGLASS_UI_SITE` to the build directory relative to `frontend`, which defaults to `dist-pages`.

~~~powershell
$env:SPYGLASS_UI_RUN = 'refined'
node frontend/node_modules/@playwright/test/cli.js test --config tests/e2e/playwright.config.ts --workers=2 --output=data/sg30/refined/test-results
~~~

The functional test imports local files through Settings. It switches the browser offline, shuts down the loopback server, reloads and verifies neural evidence for all 30 documents. It exercises five paraphrase styles and the highest-ranked applicable Humanize suggestion for each generated fixture. Two additional controls check instant selection replacement with Undo and abstention on a short passage.

Reports in `eval/results/ui-v3.0[-run]-WIDTH.json` record fixture IDs, fingerprints and numerical diagnostics without passage text. The quality tests consume those measurements. The original minimum verdict counts, polished narrative checks, mixed-section checks and 0.01 percentage-point rewrite threshold still apply. A lower detector score alone cannot establish meaning, fluency or improved writing. Repeated screen widths test the interface on the same passages. Count each passage once when discussing accuracy.

Use `--project=390` to rerun one width. Keep the build, manifest and test sources fixed until the checks finish. To compare the full held-out corpus separately, run `python -m eval.v3_benchmark`, or `python -m eval.v3_benchmark --run-dir data/sg30/refined --output eval/results/v3-benchmark-refined.json` for the second candidate. This command writes the report before returning exit code 1 if a detection gate fails.
