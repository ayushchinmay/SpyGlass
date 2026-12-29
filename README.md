# SpyGlass

[**Open the writing studio**](https://ayushchinmay.github.io/SpyGlass/) · [Read the evaluation](eval/README.md) · [Explore the methods and sources](docs/RESEARCH_AND_ARCHITECTURE.md)

SpyGlass analyzes English writing and helps you revise it. It highlights sentences, shows which patterns influenced each score, and offers edits you can review before applying. The website runs the detector in your browser. No account, API key, server installation or paid service is required.

**Research preview.** Text alone cannot prove who wrote a passage or how they edited it. The detector misses many edited passages and sometimes flags human writing. Never use a score to accuse, grade, hire or discipline someone.

[![SpyGlass showing an example about a neighborhood park, with highlighted sentences, an inconclusive result, a heatmap and contributions to the score](docs/dashboard.png)](https://ayushchinmay.github.io/SpyGlass/)

## Try it

1. Visit [SpyGlass](https://ayushchinmay.github.io/SpyGlass/) in a current desktop browser. Wait for **Offline ready**. The first visit caches about 15.6 MB of files. Bookmark the link. You can reopen it offline while the browser retains site data.
2. Explore the example or choose **New**. Paste English prose or import TXT, Markdown, DOCX or text-based PDF. Documents under 80 words receive an inconclusive result. Use several paragraphs when possible.
3. Choose **Analyze text**. Click a colored sentence or a bar in the heatmap to inspect its context, evidence and confidence. Short spans get extra caution. The score measures a model signal. A 78% signal does **not** mean 78% of the words came from a model.
4. Select a word or phrase for the offline thesaurus. **Humanize** checks repetition, stock language, sentence rhythm, spelling, punctuation and hyphenation. **Paraphrase** offers creative, concise, technical, academic and conversational styles. Compare the draft and revision, check the facts, and accept or undo edits.
5. Optionally create a profile for a writer or domain. Add verified references, protect terminology and review style drift. Label a scan only when you know its origin. You can inspect, roll back or reset local learning.

Instant rewrites use rules and can leave text unchanged. On supported browsers, optional on-device generation requires a separate model preparation step. Availability and speed depend on the browser and hardware. The default detector works independently of any language model. [Editing details and licenses](docs/EDITING.md)

## What happens to your text

The website serves static files from GitHub Pages. The app processes text and files on your device. There is no analytics script, cloud inference service or remote document database. GitHub handles ordinary requests for the site and browser update checks. The offline cache contains app assets only.

Saving documents, submitting feedback and adding reference samples writes to local browser storage. Records are unencrypted and may persist after you close a tab. Pages under the same web origin can share access to browser storage. Use a separate local origin or a dedicated browser profile for sensitive material. Clearing site data removes saved work and may require another online visit. The optional research edition uses a local SQLite database.

## How well does detection work?

SG-2.1 combines word patterns, character patterns, sentence structure and disagreement between models. The underlying classifiers use hashed features, linear models and boosted trees. Separate fitted stages combine their outputs and estimate edit intensity. A conservative decision rule can return human, light assistance, moderate assistance, generated or inconclusive. A separate sentence model combines local features with overlapping context. Its evaluation used artificial joins of human and generated paragraphs.

The [SG-2.1 report](eval/results/benchmark-v2.1.json) covers **27,604 GRADTEX documents and 22,300 additional challenges**. An alert in the table includes any level of assistance or generation. All denominators include inconclusive results.

| Reference group | Any AI alert | Interpretation |
|---|---:|---|
| GRADTEX human | 75 / 8,186 (0.92%) | False alerts |
| BEEMO human | 177 / 1,843 (9.60%) | False alerts on a different source |
| GRADTEX assisted | 7,611 / 14,463 (52.62%) | Detected involvement |
| GRADTEX token polishing | 144 / 1,530 (9.41%) | Small edits are particularly difficult |
| GRADTEX generated | 1,467 / 4,955 (29.61%) | Only 832 received the strongest label |

On GRADTEX the classifier decided 65.60% of cases. Three-class macro F1 was 0.5096 counting abstentions and 0.6503 among decisions. Binary ranking AUC was 0.8778. Calibration error was 0.1777 across ten bins. The [sentence study](eval/results/lines.json) measured AUC 0.7132 over 42,173 spans. These results show substantial uncertainty. The percentages are unsuitable as real-world authorship probabilities.

The [evaluation guide](eval/README.md) includes subgroup checks, overlap filtering, an early failed model, examples of domain shift, performance and limitations. Later iterations reused some evaluation sources. Independent replication, stronger performance on light rewriting and better matched multilingual-writer controls remain open work. No fairness or universal false-positive guarantee is established.

## Run your own copy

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

Activate the project virtual environment created with `--eval`. Run `python -m pytest -q`. After a Pages build, use `python scripts/export_web_model.py --check --verify` for Python and TypeScript parity. Browser tests use Python Playwright with Edge or a Playwright Chromium installation. Run `python frontend/qa_pages.py` against the local Pages build or add `--production` to check the deployed copy. Run `python frontend/qa.py` for the research edition.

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
python eval/longitudinal.py
python eval/latency.py
~~~

On Unix, prefix just the preparation command with `SPYGLASS_ROWS=data/candidates`. The guard drops entire source families when it finds shared passages across partitions. External sources can change. Compare the split hashes with the published report before comparing scores. See the [evaluation guide](eval/README.md) for flags and caveats.

For intentional retraining in a separate working copy, run `scripts/train_base.py`, `scripts/calibrate.py`, `scripts/calibrate_lines.py` and `scripts/export_web_model.py` in that order with Python. These commands replace learned artifacts. Repeat the checks before publishing a changed detector.

## License and credits

Original source code is [MIT licensed](LICENSE). The contributors' statistical parameters in `backend/detection/artifacts` and the browser export have [separate CC BY 4.0 attribution terms and dataset credits](frontend/public/model/NOTICE.txt). [Princeton WordNet and Moby notices](frontend/public/dictionary/NOTICES.txt) apply to dictionary data. The web build includes third-party notices. Upstream resources retain their own terms. SpyGlass is an independent project, with no affiliation with Pangram.
