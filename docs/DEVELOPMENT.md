# Building and testing SpyGlass

[Start with the user guide](../README.md) for the demo, file limits and writing tools. These instructions are for contributors.

**From source.** [Download the source ZIP](https://github.com/ayushchinmay/SpyGlass/archive/refs/heads/main.zip) or clone the repository.

## Standalone website

The hosted version needs no manual setup. For a private local copy, clone this repository and run these commands from the root with Node 22.13+ and Python 3.11+ installed. Node 24 and Python 3.12 were used in development.

~~~shell
python scripts/setup_offline.py --pages
python scripts/setup_offline.py --pages --verify
python -m http.server 8790 --bind 127.0.0.1 --directory frontend/dist-pages
~~~

Open [the local website](http://127.0.0.1:8790/). This server only serves files. You can also run `npm ci --ignore-scripts` and `npm run build:pages` from `frontend`, then serve `frontend/dist-pages` on HTTPS or loopback. Publish that directory including `.nojekyll` for GitHub Pages. The site uses relative paths and a service worker scoped to its own directory.

## Offline setup edition

Use a Windows computer with the .NET Framework 4.x compiler for the optional launcher. Install the locked frontend dependencies first. Run these commands from the repository root with `VITE_PUBLISH_MAA` unset.

~~~shell
npm --prefix frontend run build:download
python scripts/offline/package_setup.py
python scripts/offline/check_setup.py
~~~

The isolated build uses `frontend/.qa-offline-setup`. The packager creates `.release/offline-setup/SpyGlass-Offline-Setup.zip` with `START-HERE.txt`, the standalone studio and a small, unsigned Windows launcher. The [launcher source](../scripts/offline/StartSpyGlass.cs) checks the static file hashes and serves only those files on loopback. It does not install models. The Python fallback serves the studio directory on other systems.

The first-run tour is specific to the download build. During setup the browser can ask a running local Ollama instance to [pull a model](https://docs.ollama.com/api/pull) from a fixed list. Setup makes no model requests before the user chooses that option. A model pull requires a separate download click. The [browser tests](../frontend/qa_offline_setup.py) simulate the providers and verify setup without fetching weights. Install Python Playwright and its Chromium runtime before testing.

## Optional research edition

The Python edition adds local neural diagnostics, loopback generation through Ollama or llama.cpp, SQLite persistence and an experimental profile adapter. Its [HTTP API](API_CONTRACT.md) is limited to localhost. From the repository root, run `python scripts/setup_offline.py` once with internet access and `python scripts/setup_offline.py --verify` to check installed files offline. Launch with `.\scripts\start.ps1` on Windows or `sh scripts/dev.sh` on Unix. Open [the research dashboard](http://127.0.0.1:8715/).

Add `--eval` during setup for the evaluation tools. Add `--neural` only if you want PyTorch and about 2.9 GB of optional model weights. [Model identifiers, licenses and setup](MODELS.md) cover StyleDistance, LUAR, Desklib, Fast-DetectGPT and Binoculars. Their diagnostics have zero weight in the published statistical score. No gated EditLens weights or third-party neural checkpoints are bundled. EditLens requires individual approval and separate terms.

The profile adapter applies a rank-one correction to the statistical classifier. It needs 500 distinct verified documents, a user-initiated training step and the locked evaluation controls. Profile corrections can only reduce an alert. This can increase missed detections. The shipped model stays frozen.

## Reproduce the checks

Activate the project virtual environment created with `--eval`. Run `python -m pytest -q`. After a Pages build, use `python scripts/export_web_model.py --check --verify` for Python and TypeScript parity. Browser tests use Python Playwright with Edge or a Playwright Chromium installation. See [release verification](VERIFICATION.md) for test commands, observed results and limits.

For the full benchmark, review [source terms and references](RESEARCH_AND_ARCHITECTURE.md) first. The following PowerShell commands acquire datasets for local research and require several GB of free disk space. The RAID fetch uses a bounded sample from the public training partition. Corpus contents are excluded from Git.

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

On Unix, prefix just the preparation command with `SPYGLASS_ROWS=data/candidates`. The guard drops entire source families when it finds shared passages across partitions. External sources can change. Compare the split hashes with the published report before comparing scores. See the [evaluation guide](../eval/README.md) for flags and caveats.

For intentional retraining in a separate working copy, run `scripts/train_base.py`, `scripts/fit_wave2.py`, `scripts/calibrate_lines.py`, `scripts/fit_extent.py`, `scripts/upgrade_wave23.py` and `scripts/export_web_model.py` in that order with Python. These commands replace learned artifacts. Repeat the checks before publishing a changed detector.
