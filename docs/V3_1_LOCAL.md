# SpyGlass 3.1 Local research run

The local teacher is a research command. It does not replace the dashboard. The [release audit](V3_1_AUDIT.md) explains why deployment is blocked. Keep the [model notice](V3_1_MODEL_LICENSE.md) and [source acknowledgments](../frontend/public/model/SG3-RESEARCH.txt) with the local research artifacts.

## Use the frozen teacher

From a prepared Windows research checkout with the Python dependencies and private checkpoints already present, send one UTF-8 document to standard input. The CPU path works without Ollama, a web server or a Hugging Face token.

```powershell
$env:PYTHONUTF8 = '1'
$OutputEncoding = [Text.UTF8Encoding]::new($false)
Get-Content -Raw -Encoding utf8 .\example.txt | .venv\Scripts\python.exe -B scripts/sg31_local.py
```

The command checks the frozen input hashes and blocks Python socket access during inference. It writes a JSON result to standard output. It does not log the document. Use `--device cuda` with a compatible CUDA build of PyTorch to reproduce mixed-precision Desklib inference. The local training run used a separate preinstalled CUDA wheel via `SG3_TORCH_SITE`. A normal CUDA-enabled research environment can leave that optional variable unset.

- **raw** gives the ensemble signal before temperature or operating adjustment. **score** gives the shifted signal used for Strict. Both are experimental scores. They cannot tell you the fraction of words written by AI.
- **bands** contains a verdict for each operating point. Review means insufficient evidence for either a human or a positive AI call. Strict reviews or flags supported passages of 60–79 assessed words. Shorter or unsupported writing receives no score. The benchmark uses supported writing with at least 80 assessed words.
- **evidence** lists the features and their contributions in log-odds. Add the contributions to the intercept, then apply the logistic function to reproduce the raw score. A score of zero contribution means that feature adds no evidence in that document. Generation versus human is a logit contrast. The structural count has no probability interpretation.
- **omitted_interior_tokens** reports tokens outside the edge windows of the two larger teachers. On texts over 1,020 model tokens, the middle can contain evidence those teachers never see. SG-3C reads the complete passage in overlapping windows.

The public repository does not supply private training documents, trained adapters, the frozen ensemble file or the third-party model snapshots. A fresh source checkout cannot reproduce an existing private model by launching this command alone. Keep the browser preview separate.

## Reproduce the research protocol

Use an isolated working directory. Preserve the frozen run and its caches. The [3.0 plan](V3_PLAN.md) and [audit](V3_AUDIT.md) cover the required source partitions, SG-3C FP32 chunks, tokenizer, historical predictions and regression fixtures. Install the versions in [requirements-eval](../requirements-eval.txt) and [requirements-neural](../requirements-neural.txt), using an appropriate PyTorch build. The [inventory](../eval/results/v31-inventory.json) records the observed distributions. Use a single CUDA job at a time. The run used a 16 GB GPU and constrained each process to at most 12 GiB with 2.5 GiB reserved.

The [Gate 0 plan](V3_1_PLAN.md) records model revisions and the development split. Place the pinned Desklib files in `data/models/desklib` and the pinned Fakespot files in `data/sg31/fakespot`. Both loaders require local safetensors. The mirror command uses the already-installed Qwen3.5 4B digest through a temporary loopback Ollama server with cloud features disabled.

### Development only

Check the first command against the frozen split hashes before adaptation. The mining command must use the original Desklib weights. The generator validates cached records and resumes unfinished rows. Revisit the split and mirror evidence before running the training command. Only the training command has a separate `resume` action. Never mix an old checkpoint with changed data or code.

```powershell
.venv\Scripts\python.exe scripts/sg31_splits.py
.venv\Scripts\python.exe scripts/sg31_desklib.py mine
.venv\Scripts\python.exe scripts/sg31_mirrors.py generate
.venv\Scripts\python.exe scripts/sg31_mirrors.py prepare
.venv\Scripts\python.exe scripts/sg31_desklib.py train
.venv\Scripts\python.exe scripts/sg31_desklib.py score tune cal --batch 24
.venv\Scripts\python.exe scripts/sg31_secondary.py tune cal
.venv\Scripts\python.exe scripts/sg31_stack.py fit
.venv\Scripts\python.exe scripts/sg31_stack.py refine
```

The first pass assigns operating points greedily. The refinement searches the three registers jointly on the threshold partition. Both passes use the same coefficients and temperature parameters. The first report is preserved. The second pass refuses to run after final score files exist. The tracked reports document this particular run. In a new experiment preserve them and use a distinct experiment directory and report paths. Parallel generation and GPU reductions may vary across machines.

### Final evaluation after freezing

Verify the final hashes before opening the held-out files. Source and teacher order must match. The audit also requires the baseline caches, original Re3 archive, the exact public DOI index and the earlier build for notice verification. The optional metadata refresh in [v31_re3_dates.py](../eval/v31_re3_dates.py) accesses only public identifiers. It is separate from evaluation.

```powershell
.venv\Scripts\python.exe scripts/sg31_desklib.py score test style screens --batch 24
.venv\Scripts\python.exe scripts/sg31_secondary.py test style screens
.venv\Scripts\python.exe scripts/sg31_stack.py export
.venv\Scripts\python.exe scripts/sg31_local.py --check-screens
.venv\Scripts\python.exe scripts/sg31_recheck.py
.venv\Scripts\python.exe scripts/sg31_verify.py
.venv\Scripts\python.exe -m eval.v31_audit --local
.venv\Scripts\python.exe -m eval.v31_diagnostics
```

The audit produces a matrix and exits with status 1 when release checks fail or remain unmeasured. A traceback or missing report is an execution failure. The diagnostic command reads the sealed predictions without changing model parameters. Missing browser evidence remains unverified. Do not substitute the earlier Playwright or ONNX results. Once opened, this benchmark can serve as a regression set. A future model needs a fresh confirmatory holdout.
