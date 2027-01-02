# SpyGlass

[**Open SpyGlass**](https://ayushchinmay.github.io/SpyGlass/) · [Download 3.4.1 for offline use](https://github.com/ayushchinmay/SpyGlass/releases/download/v3.4.1/SpyGlass-3.4.1-offline.zip) · [UI gallery](docs/GALLERY.md) · [3.4 results](https://ayushchinmay.github.io/SpyGlass/#results) | [Audit](docs/V3_4_AUDIT.md)

SpyGlass is a private, offline screening and rewriting studio for English prose. **Results are statistical estimates and can be wrong. Do not use as definitive proof of authorship.** Paste a draft, see which sentences drew the detector's attention, inspect the evidence and try a revision. The default tools run in the browser. There is no account, API key or inference server to set up.

**On GitHub Pages** · After a scan, open **Overview → Passage review** for changes in local scores and style. Choose **Compare drafts** to see exact additions and deletions. **Settings → Check inconclusive scans** offers a separate, optional Ettin check on this device. It leaves the verdict alone. The [fresh comparison](docs/ASSISTANCE_CONFIRMATION.md) found the inserted section first in 47 of 88 mixed documents. The browser missed many light edits and full drafts. See the [original regression report](docs/ASSISTANCE_REVIEW.md) for the underlying tradeoffs. The existing 3.4.1 ZIP predates these tools.

**Browser update** · Paraphrase can use an installed model directly from its panel. Fingerprint shows which reference versions it compares and how the two halves of your passage scored. [Read the follow-up tests](docs/POST_RELEASE_CHECKS.md) and the [earlier browser review](docs/REWRITE_FINGERPRINT_REVIEW.md). The downloadable 3.4.1 ZIP predates these changes.

## SpyGlass 3.4.1 · Book Analysis and AI Fingerprinting

[Open the Guide & FAQ](https://ayushchinmay.github.io/SpyGlass/#guide) · [Release notes](docs/RELEASE_3_4_1.md) · [Book reports](docs/BOOKS.md) · [MAA1 and its limitations](docs/ATTRIBUTION.md)

The website and offline ZIP now have the same book report and dedicated **Fingerprint** tab. To update a previously cached copy, visit while online, save your draft, close all SpyGlass tabs and installed windows, then reopen. Wait for **Offline ready** before disconnecting.

**Balanced** is the browser default. It favors fewer false alerts and can miss subtle edits. A saved sensitivity choice is preserved. **Aggressive (higher false alerts)** is the former Quick Strict mode. The third option is Conservative. [Read the release notes and license notices](https://github.com/ayushchinmay/SpyGlass/releases/tag/v3.4.1).

**Browser reliability update.** The [3,095-passage audit](docs/QUICK_RELIABILITY.md) compares the original 3.4.0 release, two rejected decision rules and the current formatting fix. The new scoring copy treats curly and straight quotes consistently across all three Quick modes. The editor preserves the original text. Human alerts rose from 6 to 11 of 1,180 while exact matches across the four categories fell from 1,216 to 1,209.

In the original 3.4.0 [matched comparison with Pangram, GPTZero and ZeroGPT](docs/V3_4_COMPARISON.md), Balanced flagged 0 of 71 human passages and caught 54 of 144 raw AI drafts. Aggressive flagged 13 of 71 human passages and caught 129 of 144 raw AI drafts. Zero observed errors in a small sample does not establish a zero error rate. These figures use the original settings without personal feedback.

### Local Feedback

Use **Accurate** to confirm an eligible document verdict. Use **Inaccurate** to mark the correct category. The browser stores scores, mode, detector, register when available and correction in IndexedDB. The Windows local launcher stores those fields in `data/private/ratings.json` on the same computer. Ratings contain no draft text, URLs, identity or tokens. Saving a document or a profile example separately can retain its text.

Five distinct ratings for the same detector and mode activate an L2-regularized logistic offset on the AI signal, capped at ±0.35 log-odds. It can change borderline verdicts. The original scores remain visible. A repeated score set updates the previous answer. Feedback reflects your judgment and can introduce bias. **Settings → Local Feedback** exports JSON, clears ratings or resets calibration while retaining an inactive archive. No rating trains the base model.

### Which model runs?

Open **3.4 Results** to explore a saved token map, the generation and editing signals, and the [full benchmark](docs/V3_4_AUDIT.md). The examples and metrics are available offline after the first visit.

| Where | What runs |
|---|---|
| GitHub Pages and the offline ZIP | Quick scan with the bundled SG-2.3 statistical model, improved text cleaning and sensitivity modes. A separately installed compatible model can also run locally. |
| Research checkout with the frozen files | Launch **SpyGlass Local.cmd**, open **3.4 Results** and select **Analyze current document**. This additional CPU comparison stays on the same computer. It uses 3.4 Local in Strict mode. |

**3.4 Local passed 11 of 18 detection checks.** Exact assisted severity rose from 36.99% to 51.75%, while light-edit recall dropped to 28.34%. The unsafe consensus floor was removed. [See the 46 original failure traces and anonymized token map](docs/V3_4_DIAGNOSIS.md). These measurements apply only to the research model. Its private checkpoints are excluded from the public release. There is no distilled 3.4 ONNX model in this build.

**Browser check.** [Balanced verification](eval/results/ui-v2.3-34-balanced.json) passed the workflow and localization groups. Human and generated verdict targets and the all-rewrites score reduction check still failed. The earlier [30-case offline Quick Strict scan](eval/results/v34-browser.json) returned Human Written for 7 of 10 human passages and detected some AI involvement in 10 of 10 generated and 9 of 10 assisted cases. It assigned the exact generation label to 8 of 10 generated cases. This small fixture set is a regression test, not a population accuracy estimate. Across 320, 390, 768 and 1440 pixel layouts the published results panel fit without horizontal scrolling. Full neural browser parity and 28-check sign-off remain open.

## Using the studio

1. Use the existing local build or install the locked packages with `npm --prefix frontend ci` and build with `npm --prefix frontend run build:pages`.
2. Double-click [SpyGlass Local.cmd](SpyGlass%20Local.cmd) on Windows or run `python scripts/preview_v3.py` with Python 3.10 or newer. This serves the studio on your computer at [127.0.0.1:8730](http://127.0.0.1:8730/). Close the console to stop. The app can reload offline once cached.
3. **Balanced** is the default browser sensitivity. A quick statistical scan works immediately. For local researchers with an authorized export, open **Settings → Import SG-3.0 files** and select all five files under `data/sg30/strict/export`. Neural becomes the primary detector in that browser. Switch back or remove it in Settings. The research weights and corpora are excluded from Git.
4. Read **Review score** as a flag for closer review. In Aggressive it shows the higher of two values, the signal for any AI involvement and the adjusted editing intensity. A score of 70% does not mean 70% of the words were written by AI. Use **Engine breakdown** to see the underlying measurements. Switch between Aggressive, Balanced and Conservative without running the model again.
5. Select a phrase or a paragraph and choose **Humanize** to edit that selection. Undo restores it. For broader rewrites, open **Paraphrase → Find a local model for broader rewrites** and choose an installed Ollama or llama.cpp model. The browser may ask for local network access. [Connection instructions](docs/EDITING.md#local-network-and-cors) explain how to allow the website to reach the local server. Without a connection the five styles use basic offline rules. Review the highlighted changes and check the meaning yourself.

See the [plan and data gaps](docs/V3_PLAN.md), [training and scoring steps](scripts/sg3-research.md), [browser test protocol](tests/e2e/README.md) and [research license notice](frontend/public/model/SG3-RESEARCH.txt). The historical 2.3 measurements below describe the earlier public preview.

**SG-2.3 is an experimental preview.** Human writing can trigger alerts, and edited or generated text often goes undetected. A score cannot prove authorship. Avoid using it to grade, accuse, hire or discipline people. The [source](LICENSE) is MIT. The bundled [detector](frontend/public/model/NOTICE.txt) and optional [model family classifier](MODEL_LICENSE) have separate noncommercial terms.

[![SpyGlass editor with highlighted paragraphs, AI involvement, confidence and a clickable sentence heatmap](docs/dashboard.png)](https://ayushchinmay.github.io/SpyGlass/)

[Guide and FAQ](https://ayushchinmay.github.io/SpyGlass/#guide) · [Usability and accuracy audit](docs/AUDIT.md) · [License inventory](docs/LICENSES.md)

## First scan

1. Open [the web app](https://ayushchinmay.github.io/SpyGlass/) and wait for **Offline ready**. The first visit caches about 16.63 MB. Bookmark the page or install it from your browser. Reopen it without a connection while the site data is retained.
2. Choose **New**, paste several paragraphs or import TXT, Markdown, DOCX or a text-based PDF. Add quoted source material under **Context** to exclude matching text. The detector needs at least 80 original words of supported English.
3. Choose **Analyze text**. Click a highlighted sentence or a bar in the heatmap to inspect the local estimate, confidence and evidence. Short spans rely heavily on surrounding text.
4. Open **Engine breakdown** for the separate binary signal and contributions in log odds. **Inconclusive** means the detector abstained. It can happen when evidence is mixed, the sample is short or the language is unsupported.

## What you can do

### Book Analysis

1. Paste a manuscript or import TXT, Markdown, DOCX or a text PDF. Choose **Analyze book** when SpyGlass finds multiple chapter headings or more than 60,000 characters. For shorter drafts choose **Analyze by section** after a scan.
2. Chapter detection recognizes numbered chapters, parts, Roman numerals, Markdown headings and isolated uppercase titles. Long text without headings falls back to numbered sections. Quick scan scores paragraphs independently, splitting long ones and grouping short neighbors.
3. Use the heatmap to find local peaks. An amber bar marks at least one eligible alert. Click a bar to inspect the passage in context. **Export** downloads JSON with headings, offsets, verdicts and scores. Review the headings for private information before sharing. [How book scores work](docs/BOOKS.md)

### AI Fingerprinting

Open **Fingerprint** beside **Lines** or **Passages** to see how closely the writing resembles **OpenAI (GPT), Claude, Gemini, Mistral and Llama**. On the website, a document or book passage with at least 80 original words and a light, moderate or generated alert can show all five relative scores. Light alerts and passages of 80–99 words show **Style scores only**. A named match needs a moderate or generated alert, at least 100 original words and consistent evidence in both halves. The older 3.4.1 ZIP still requires 100 words and a moderate or generated alert to show any scores. A 20% Claude score is a share of the comparison. It cannot tell you whether Claude was used or how many words it wrote.

For noncommercial use on Pages, choose **Enable & show scores** once. The site saves a 2.63 MB classifier in your browser, with no manual installation or text upload. Reopening Fingerprint on an eligible scan reuses it offline. In the ZIP, use **Import maa.bin & compare** with the [separate classifier](https://github.com/ayushchinmay/SpyGlass/releases/download/v2.2.0/maa.bin). **Remove family model** clears the cached weights.

To name a family, MAA1 also checks that the same family leads with at least 90% of the style score in each half of the text. MAA1 can still give a confident but wrong family name, particularly on older models. It never changes the detection verdict. Find [MAABench credit and terms](MODEL_LICENSE) under **Settings → Licenses & credits → MAA1 credits**.

### Studio tools

| Tool | How to use it |
|---|---|
| Sentence analysis | Browse individual scores, confidence, highlights and rhythm. Inspect which patterns pushed the prediction in either direction. |
| Humanize | Select a passage, open **Humanize** and choose **Humanize selection**. The replacement stays selected. Compare the versions or undo it. Individual suggestions show measured changes in percentage points. |
| Thesaurus | Select a word for a floating list of quick synonyms. Use More for additional senses or select a phrase. Check the sense before replacing it. |
| Paraphrase | Preview Creative, Concise, Technical, Academic and Conversational edits. Browser rules offer Re-roll only when they find distinct options. Review facts, tone and meaning before accepting. [See the measured limitations](docs/REWRITE_FINGERPRINT_REVIEW.md). |
| Profiles and history | Save a draft or add verified examples to a local author profile. Inspect changes and roll back feedback. A style match is only a comparison to the supplied samples. |
| Model authorship attribution | Open **Fingerprint** on an eligible scan. The optional [MAA1 classifier](docs/ATTRIBUTION.md) ranks five families by writing style and explains when the evidence is too weak for a match. |

[![Side-by-side revision and full-document rescan](docs/gallery/rewrite.png)](docs/GALLERY.md)

## How the detector works

```mermaid
flowchart LR
  A[English text] --> B[Exclude supplied context]
  B --> C[Word and character patterns]
  B --> D[Sentence structure]
  C --> E[Calibrated document model]
  D --> E
  E --> F[Binary signal and verdict]
  E --> G[Ordinal edit intensity]
  B --> H[Overlapping passages and sentence evidence]
  H --> I[Estimated AI involvement]
  G --> I
  F --> I
  H --> J[Highlights and heatmap]
```

The ring answers **how much of the writing may have changed**. We estimated that fraction using paired drafts and the words they retained in order. A sustained change between two sections also contributes their relative lengths. The separate binary signal asks **whether there is any evidence of assistance**. A small edit can raise that signal without affecting most of the document. Neither measure is a count of AI-written words.

We built the statistical pipeline in Python with scikit-learn, NumPy and SciPy, grouped related samples to reduce leakage, then exported numerical weights for a TypeScript worker. A React and Vite interface keeps the editor responsive. IndexedDB stores saved work, and a service worker caches static resources. A parity test compared 111 documents and 1,444 sentence spans across Python and the browser implementation.

The first version sometimes reacted strongly to paragraph breaks and formal prose. SG-2.2 normalizes whitespace, limits the influence of structure and blends a general writing model with a response model. We measured the tradeoffs in the [feature audit](eval/results/structure-v2.2.json) and [evaluation guide](eval/README.md). See [methodology, datasets and research](docs/RESEARCH_AND_ARCHITECTURE.md) for details.

## How well does it work?

| Measure | SG-2.1 | SG-2.2 | SG-2.3 |
|---|---:|---:|---:|
| GRADTEX ROC-AUC, any involvement | 0.8778 | 0.8793 | 0.8793 |
| Human false alerts on GRADTEX | 0.92% | 0.20% | 0.20% |
| Human false alerts on the same BEEMO fold | 9.12% | 2.21% | 2.21% |
| Token-level polish detected | 9.41% | 9.22% | 9.41% |
| Assisted documents flagged | 52.62% | 36.50% | 37.18% |
| Generated documents flagged | 29.61% | 22.08% | 22.08% |
| Generated documents called generated | 16.79% | 10.68% | 10.68% |
| Three-class macro F1 including abstentions | 0.510 | 0.434 | 0.437 |

SG-2.3 adds bounded evidence from the differences between editing and generation signals. It recovered 98 additional assisted cases on GRADTEX without another human alert. The table includes short inputs. On eligible BEEMO human text alone, the rate remains **8/231 (3.46%)**. The [audit](docs/AUDIT.md) includes all denominators, exact and any-alert recall, and limitations.

Lower false alerts came with **more missed AI writing**. On the fixed 30-passage browser test, 8/10 human texts received a human verdict and two were inconclusive. All five mixed examples were localized and scored in the requested 30–70% range, but all five document verdicts were inconclusive. Eight of ten generated samples triggered a moderate or generated verdict. Both business emails were missed. The strict human, generated and rewrite gates remain open. Read the [complete verification report](docs/VERIFICATION.md) before interpreting these small samples.

## Editing models and privacy

The zero-download rules engine can simplify transitions, vary sentence rhythm, repair inconsistent spelling and suggest more direct verbs. This source build offers **Fast Offline Rules (Basic)** and [optional local Ollama or llama.cpp connections](docs/EDITING.md). It includes no neural rewrite weights. The optional Desklib detector downloads about 562 MB including its runtime. It provides an independent second opinion. Its high false alert rate in our test keeps it out of the verdict.

The standard Pages app analyzes drafts locally. The host receives ordinary file requests. Optional downloads contact their providers during setup. Desktop generation sends selected text and any permitted profile context to the configured loopback service. Only use a trusted offline model server. Browser storage can be cleared or evicted. Keep independent copies of important drafts. See [editing and privacy](docs/EDITING.md).

## Download and run

**Ready-built application.** Download [SpyGlass-3.4.1-offline.zip](https://github.com/ayushchinmay/SpyGlass/releases/download/v3.4.1/SpyGlass-3.4.1-offline.zip) and extract it. In the folder containing `index.html`, start a static file server with Python 3.

```sh
python -m http.server 8790 --bind 127.0.0.1
```

Open [SpyGlass on this computer](http://127.0.0.1:8790/). The server only delivers files. Opening the HTML by double-clicking can block workers and offline storage. The ZIP includes the worker runtimes. It excludes optional checkpoints and the separately distributed [maa.bin](https://github.com/ayushchinmay/SpyGlass/releases/download/v2.2.0/maa.bin). Import MAA1 from local storage after reviewing the [license](MODEL_LICENSE).

**From source.** [Download the source ZIP](https://github.com/ayushchinmay/SpyGlass/archive/refs/heads/main.zip) or clone the repository.

### Standalone website

The hosted version needs no manual setup. For a private local copy, clone this repository and run these commands from the root with Node 22.13+ and Python 3.11+ installed. Node 24 and Python 3.12 were used in development.

~~~shell
python scripts/setup_offline.py --pages
python scripts/setup_offline.py --pages --verify
python -m http.server 8790 --bind 127.0.0.1 --directory frontend/dist-pages
~~~

Open [the local website](http://127.0.0.1:8790/). This server only serves files. You can also run `npm ci --ignore-scripts` and `npm run build:pages` from `frontend`, then serve `frontend/dist-pages` on HTTPS or loopback. Publish that directory including `.nojekyll` for GitHub Pages. The site uses relative paths and a service worker scoped to its own directory.

### Optional research edition

The Python edition adds local neural diagnostics, loopback generation through Ollama or llama.cpp, SQLite persistence and an experimental profile adapter. Its [HTTP API](docs/API_CONTRACT.md) is limited to localhost. From the repository root, run `python scripts/setup_offline.py` once with internet access and `python scripts/setup_offline.py --verify` to check installed files offline. Launch with `.\scripts\start.ps1` on Windows or `sh scripts/dev.sh` on Unix. Open [the research dashboard](http://127.0.0.1:8715/).

Add `--eval` during setup for the evaluation tools. Add `--neural` only if you want PyTorch and about 2.9 GB of optional model weights. [Model identifiers, licenses and setup](docs/MODELS.md) cover StyleDistance, LUAR, Desklib, Fast-DetectGPT and Binoculars. Their diagnostics have zero weight in the published statistical score. No gated EditLens weights or third-party neural checkpoints are bundled. EditLens requires individual approval and separate terms.

The profile adapter applies a rank-one correction to the statistical classifier. It needs 500 distinct verified documents, a user-initiated training step and the locked evaluation controls. Profile corrections can only reduce an alert. This can increase missed detections. The shipped model stays frozen.

## Reproduce the checks

Activate the project virtual environment created with `--eval`. Run `python -m pytest -q`. After a Pages build, use `python scripts/export_web_model.py --check --verify` for Python and TypeScript parity. Browser tests use Python Playwright with Edge or a Playwright Chromium installation. See [release verification](docs/VERIFICATION.md) for test commands, observed results and limits.

For the full benchmark, review [source terms and references](docs/RESEARCH_AND_ARCHITECTURE.md) first. The following PowerShell commands acquire datasets for local research and require several GB of free disk space. The RAID fetch uses a bounded sample from the public training partition. Corpus contents are excluded from Git.

~~~powershell
python scripts/fetch_eval.py --audit
python scripts/fetch_raid.py
python scripts/fetch_controls.py
$env:SPYGLASS_ROWS = 'data/candidates'
python scripts/prepare_rows.py
Remove-Item Env:SPYGLASS_ROWS
python scripts/guard_splits.py data/candidates eval/rows
python eval/run_benchmark.py
python eval/overlap.py
python -m eval.neural_probe  # optional, requires local Desklib
python -m eval.neural_compare  # optional, uses the completed probe
~~~

On Unix, prefix just the preparation command with `SPYGLASS_ROWS=data/candidates`. The guard drops entire source families when it finds shared passages across partitions. External sources can change. Compare the split hashes with the published report before comparing scores. See the [evaluation guide](eval/README.md) for flags and caveats.

For intentional retraining in a separate working copy, run `scripts/train_base.py`, `scripts/fit_wave2.py`, `scripts/calibrate_lines.py`, `scripts/fit_extent.py`, `scripts/upgrade_wave23.py` and `scripts/export_web_model.py` in that order with Python. These commands replace learned artifacts. Repeat the checks before publishing a changed detector.


## License and credits

* [MIT](LICENSE) covers the original application source. [The detector notice](frontend/public/model/NOTICE.txt) covers original base parameters under CC BY 4.0 and the SG-2.2 combined model under CC BY-NC 4.0. This preview uses [BEEMO](https://huggingface.co/datasets/toloka/beemo#licensing-information), including noncommercial No Robots human material.
* [MAA1](MODEL_LICENSE) is a separate opt-in CC BY-NC 4.0 research asset trained on [MAABench](https://huggingface.co/datasets/ming9999/maabench). See [ATLAS](https://komseok0109.github.io/ATLAS/) for the original research.
* [Dictionary notices](frontend/public/dictionary/NOTICES.txt) apply to WordNet and Moby. Dependency notices ship with the build. Upstream assets keep their respective terms.

SpyGlass is an independent project. [Pangram’s writing guide](https://www.pangram.com/blog/comprehensive-guide-to-spotting-ai-writing-patterns) and [Open Pangram](https://www.pangram.com/blog/introducing-open-pangram) informed the research. Their product outputs are not training labels or ground truth for SpyGlass.
