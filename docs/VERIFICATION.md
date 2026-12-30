# SpyGlass 3.4 verification

The [3.4 comparison](V3_4_COMPARISON.md) and [local research audit](V3_4_AUDIT.md) cover different engines and samples. Balanced is the default for a fresh browser. The [30-case run](../eval/results/ui-v2.3-34-balanced.json) passed the functional and mixed-localization groups. Three quality groups missed their existing targets. The human verdict rate was 8/10 with two abstentions. Eight of ten generated passages were moderate or generated. All 60 rewrites changed the draft, but only 31/50 paraphrases and 6/10 Humanize edits reduced the signal by the requested minimum.

The project Python suite passed 127 tests. Offline Playwright checked browser controls and the Guide at 320, 390, 768 and 1440 pixels. The browser feedback check exercised correction, five-rating activation, mode separation, reload, JSON export, reset and clear with network access disabled. The local launcher accepted numeric ratings, rejected a request containing document text and cleared its JSON store in an isolated temporary directory. The research checkout completed a local 3.4 scan on the example. The release does not include the private research checkpoints.

## Historical SG-2.3 release verification

[Open the experimental preview](https://ayushchinmay.github.io/SpyGlass/) · [Methods](RESEARCH_AND_ARCHITECTURE.md) · [Model family results](ATTRIBUTION.md)

**This release has known quality failures.** The default offline workflows passed. Two of five Playwright test groups passed, including the complete functional run and mixed-section localization. The three remaining groups failed strict accuracy or score reduction targets. No case was removed to make a gate pass.

See the [user and accuracy audit](AUDIT.md) for the full confusion matrix, false alerts, response tests, prompt comparison and original failures. The [previous report](https://github.com/ayushchinmay/SpyGlass/blob/v2.2.0/docs/VERIFICATION.md) preserves the 2.2 results.

## Browser quality matrix

The [30-case manifest](../tests/fixtures/eval_corpus.json) stores provenance, construction details and hashes. A script materializes full passages locally to keep third-party prose out of the public repository. Cases include an early photography narrative, an admissions essay, technical and learner writing, classic prose, edited human passages, mixed paragraphs, GPT, Claude, Gemini and Qwen generations, and two original generated emails. No private user text is in these fixtures.

| Check | SG-2.1 | SG-2.3 | Result |
|---|---:|---:|---|
| Human verdict on at least 9/10 | 7 | 8 | Missed. Two abstentions |
| Human called fully generated | 0 | 0 | Passed |
| Both polished examples below 25% | 0 | 2 | Passed on scores, 22.9% and 13.1%. First verdict still inconclusive |
| Light edits flagged | 1/5 | 1/5 | Weak |
| Mixed headline in 30–70% range | 0/5 | 5/5 | Passed |
| Stronger signals and alerts in the generated section | 5/5 | 5/5 | Passed |
| Mixed documents flagged for any assistance | 5/5 | 0/5 | All five now inconclusive |
| Generated called moderate or generated | 8/10 | 8/10 | Missed the 9/10 target. Both emails missed |
| Mean generated headline above 75% | 91.4% | 77.4% | Passed |

The headline changed from binary signal to estimated extent. Comparing percentages across versions does not measure a change in probability. This suite was used during development. It is a regression check, separate from broader [evaluation results](../eval/README.md). See the [old](../eval/results/ui-v2.1.json) and [new](../eval/results/ui-v2.3.json) browser records.

## Rewrites on the 10 generated examples

| Action | Changed | Lower by at least 0.01 percentage points | Mean change in points |
|---|---:|---:|---:|
| Creative | 10 | 7 | −0.79 |
| Concise | 10 | 6 | +0.72 |
| Technical | 10 | 5 | −0.24 |
| Academic | 10 | 6 | +0.45 |
| Conversational | 10 | 7 | −1.07 |
| Top Humanize suggestion | 10 | 6 | +0.16 |

All 60 revisions changed text and passed automated integrity checks, including numeric and text corruption checks. Those checks cannot certify semantic preservation, correct grammar or natural style. **31/50 paraphrases and 6/10 Humanize actions reduced the score.** The number of score reductions rose from 26/50 for 2.2 paraphrases. The top Humanize result stayed at 6/10. The test retains the requested reduction requirement for every case. An edit that sounds better can still trigger a higher score.

## Technical checks

* The Python suite passed 55 tests. The export comparison matched 111 documents and 1,444 lines with maximum absolute document and line differences below 10⁻¹⁵.
* Isolated Chromium checked 27 core cache entries against the Pages build and 26 against the standalone download, then switched offline and reloaded. The checks covered desktop, mobile, themes, history, profiles, context, feedback, rollback, WordNet, TXT, Markdown, DOCX and PDF. Core requests were static same-site GETs.
* The separate MAA1 test verified no initial weight download, required consent, a single download, cached offline comparison, removal, rejection of an invalid file and local import. The [example](GALLERY.md#model-family-comparison) shows why even a large relative score requires caution.
* The [Desklib weight-only WASM worker](../eval/results/neural-v2.3.json) ran in Chromium on all 30 fixtures with locally staged, pinned files. At a 50% cutoff it flagged 2/10 human, 2/5 light, 4/5 mixed and 10/10 generated cases. Against the [FP32 reference](../eval/results/desklib-fp32-v2.3.json) using the same windowing, the mean absolute gap was 0.155 percentage points and the maximum was 2.080 points on L05. No score crossed 50% between implementations. This exceeds the maximum reported by the converter on a different sample. Live model hosting, GPU execution and live LLM generation are outside these tests. Discovery, streaming, local model checks, setup cancellation, unload and selection replacement were exercised with simulated providers.
* The optional Python edition previously passed loopback browser tests with a temporary database, including an injected rewrite that changed a year. The warning showed both values.

## Reproduce

Start with the [setup and corpus commands](../README.md#reproduce-the-checks). Install Playwright for the Python environment used for UI checks and its Chromium runtime. The frontend lockfile includes the TypeScript test runner. In the project root run the following commands.

~~~sh
python -m pytest tests -q
python scripts/export_web_model.py --verify --check
python tests/fixtures/materialize.py --fetch-book
node frontend/node_modules/@playwright/test/cli.js test --config tests/e2e/playwright.config.ts
python frontend/qa_pages.py --chromium
python frontend/qa_providers.py
python frontend/qa_thesaurus.py
python frontend/qa_guide.py
node frontend/qa_editing.mjs
node frontend/notices.mjs --check
~~~

Use `--grep @functional` with the TypeScript command to isolate workflow tests. Running the full suite also evaluates quality and returns a failure while gates remain unmet. The historical SG-2.1 comparison requires its frozen build under `data/sg22/site21` and `SPYGLASS_UI_VERSION=2.1`.

For MAA1 testing, install the separate model as `data/sg22/maa/maa.bin` under its [terms](../MODEL_LICENSE), build Pages with `VITE_PUBLISH_MAA=true` and run `python frontend/qa_attribution.py`. Add `--production` to the Pages and attribution scripts to check the public site against that build. The neural check uses `python frontend/qa_neural.py` with the pinned files in `data/sg23/desklib` following [the file manifest](../frontend/src/local/neuralFiles.ts). With the local FP32 Desklib model installed, run `python -m eval.check_browser_neural` for the matched windows and `python -m eval.neural_probe` followed by `python -m eval.neural_compare` for the separate 680-example study. The probe resumes using a private ignored cache. The Python dashboard has its own `python frontend/qa.py` check.

To reproduce the ready-built ZIP, clear the MAA environment flag, run these commands from the frontend directory and then return to the root.

~~~sh
node node_modules/vite/bin/vite.js build --mode pages --outDir dist-download
node notices.mjs dist-download
node offline.mjs dist-download
cd ..
python scripts/package_web.py
~~~

---

## Earlier SG-2.1 report

The SG-2.1 site previously ran at [ayushchinmay.github.io/SpyGlass](https://ayushchinmay.github.io/SpyGlass/). The deployed [website commit](https://github.com/ayushchinmay/SpyGlass/commit/ebd2ef65caa853d1bd5ffafbcd9d3ea47edd2d24) was built from [this source](https://github.com/ayushchinmay/SpyGlass/commit/c78979350d35e3b4a31ae6d944d12340ca8965ec). Its service worker identifies build `18dc5e709319f601`.

### Browser checks

Build the website from the root as described in the [README](../README.md). In a Python environment with Playwright, run the following commands. The test uses a fresh browser context and synthetic documents. All browser tests require a local production build for comparison.

~~~shell
python -m pip install playwright
python -m playwright install chromium --only-shell
python frontend/qa_pages.py --chromium
python frontend/qa_pages.py --production --chromium
~~~

Omit `--chromium` to run the local system Edge browser when available. The production check expects the same version as the local build. It compares the entry page and the SHA-256 of every cached asset, monitors HTTP methods, paths, origins, queries and request bodies, then disconnects the browser context and reloads. It exercises analysis, sentence inspection, mobile layouts, themes, thesaurus, advice, five styles, revisions, profiles, rollback, feedback, file import and clearing saved history.

**Published build.** Direct HTTPS downloads of the home page and the 27 public files matched the tested artifacts byte for byte. In Playwright Chromium, 26 precached files matched their local hashes. All 60 observed requests including cache reads were same-site static GETs. The tests observed no offsite requests, queries, document uploads or page errors. Analysis and editing worked after the offline reload. On localhost, the same workflows passed with Edge.

**Browser environment matters.** A separate live Edge run saw an extra script in the initial HTML on a connection inspected by a local web protection product. The strict request check failed in that environment. Direct retrieval with the same user agent and a separate Chromium session returned the expected HTML. Browser extensions, web filters and other software on a computer can modify pages independently of the site. Do not assume a test on one machine guarantees privacy on another. For sensitive drafts, consider running a reviewed copy on its own local origin in a dedicated browser profile.

These checks observe the page and its service worker. They cannot inspect all browser services, OS processes, optional model downloads or other software. Storage eviction can remove the cached site. Revisit online to restore it.

### Statistical and optional research checks

From the root, install the research edition with `python scripts/setup_offline.py --eval` and activate the environment. Use Playwright as above for the UI test.

~~~shell
python -m pytest tests -q
python scripts/export_web_model.py --check --verify
python frontend/qa.py
~~~

* **39 tests passed.** The research dashboard passed UI regression checks with an isolated local database and no external page requests. Tests cover score invariants, API behavior, profile isolation, rejection, undo, reset, editing and local providers.
* **Scorer parity.** With the evaluation rows available, 111 documents and 1,444 spans were compared. The largest observed differences were 3.33 × 10⁻¹⁶ on documents and 1.67 × 10⁻¹⁵ on spans. Without those rows the checker runs a smaller synthetic suite.
* **Personalization.** A trial with 500 distinct development examples reserved 100 for profile checks and evaluated 1,157 locked external controls. Calibration got worse. The adapter was rejected. This tests the safeguard, without establishing that training improves accuracy. In the [separate profile simulation](../eval/results/longitudinal-v2.1.json), one of 100 book excerpts triggered a false alert with zero, five or ten reference passages. With twenty references it fell to zero. One changed prediction cannot establish a general benefit for any population.
* **Neural models.** The five optional [CPU diagnostics](../eval/results/latency-neural-v2.1.json) completed together in 25.8 seconds on one 108-word cold run. The process peaked around 2,228 MiB. Diagnostics left the primary score unchanged. CUDA, Apple MPS, gated EditLens and real browser-native generation remain unverified. See [model setup](MODELS.md) and [editing notes](EDITING.md).

Functional checks are distinct from detection quality. Read the [calibration, domain and subgroup results](../eval/README.md) before interpreting a score.
