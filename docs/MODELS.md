# Optional neural analysis

See [browser editing models](EDITING.md), [family attribution](ATTRIBUTION.md) and [the browser detector notice](../frontend/public/model/NOTICE.txt) for the website. The optional [Desklib conversion](https://huggingface.co/anusreevjn/ai-detector-onnx) is experimental. It needs about 562 MB including the runtime. The [audit](AUDIT.md) compares the FP32 reference against the primary detector. The [prior browser test](../eval/results/neural-v2.2.json) evaluated TMR, which is retired.

This page describes the optional Python research edition. The public website uses the SG-2.3 statistical classifiers and has no dependency on these downloads.

SpyGlass can scan without these downloads. Optional models provide additional measurements. Their raw numbers have no fitted weight in the baseline probability. A higher editing estimate, stronger next-token predictability or a change in style cannot independently establish how a text was written.

## Installation

Use an activated Python environment for the app. These commands need internet once. A CPU installation on Windows can use the following commands.

```powershell
python -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements-neural.txt
python scripts/models.py desklib fastdetect binoculars style luar
```

Select only the engines needed. Together these downloads require about 2.9 GB plus the Python environment. Fast-DetectGPT shares its base model with Binoculars. The script reads pinned revisions, allows an explicit list of files, checks the size and SHA-256 of each weight file, and renames downloads on success. Rerun the command to recover from a failed transfer. A valid existing weight file is reused. The [manifest](../backend/detection/neural/catalog.py) contains exact revisions, digests and working-memory estimates.

Files live under `data/models/` or `$SPYGLASS_DATA/models/`. These are local assets. Keep them, access tokens, generated reports containing prose, and private references out of a public repository. The original program and downloaded models have independent licenses. See the [research inventory](RESEARCH_AND_ARCHITECTURE.md) for terms and sources.

### Optional EditLens approval

1. Sign in to Hugging Face, read the [RoBERTa checkpoint conditions](https://huggingface.co/pangram/editlens_roberta-large), and request access for the individual account you will use. This separate model has [CC BY-NC-SA 4.0 terms](https://creativecommons.org/licenses/by-nc-sa/4.0/).
2. Once approved, make a [fine-grained access token](https://huggingface.co/settings/tokens) with read access to this repository. Do not send it to a chat or place it in a launch script.
3. Run `python scripts/models.py editlens` in an interactive terminal. Enter the token at the hidden local prompt. A pre-existing `HF_TOKEN` also works for unattended setup. The script does not store credentials or send them to external blob storage. The server needs no token.

The CLI downloads only the RoBERTa edition. The separate Llama adapter has additional base-model and implementation requirements. A free public release of SpyGlass does not relicense gated material. Never include that material in an MIT source distribution.

## Measurement definitions

* [Desklib](https://huggingface.co/desklib/ai-text-detector-v1.01) uses masked mean pooling on DeBERTa and a learned sigmoid head. [EditLens](https://github.com/pangramlabs/EditLens/blob/main/scripts/inference.py) uses the expected ordered bucket divided by the highest bucket index. Both process up to 512 tokens at once. Overlong windows use a token-count weighted mean across contiguous chunks.
* [Fast-DetectGPT](https://github.com/baoguangsheng/fast-detect-gpt/blob/main/scripts/fast_detect_gpt.py) uses the SmolLM2 base model for both sampling and scoring. The analytic z statistic is the sum of observed minus expected log probabilities divided by the square root of the summed conditional variances. The normal CDF used for its display is a monotonic transformation. It does not measure AI probability.
* [Binoculars](https://github.com/ahans30/Binoculars) uses SmolLM2 base as observer P and Instruct as performer Q with identical token IDs. Divide mean observed next-token loss under Q by mean cross entropy H(P,Q) over the same observed target positions. The display maps the ratio r to 1/(1+r). This small pair has different weights and alignment from the original Falcon implementation. Do not import the paper's thresholds.
* [GLTR-style ranks](https://aclanthology.org/P19-3019/) count one plus the number of tokens with higher conditional probability. Surprisal is negative natural log probability in nats. Each causal chunk scores up to 448 fresh targets with up to 64 preceding context tokens. The first target is conditioned on a beginning-of-sequence token. Offsets map back to the source text. A single Unicode character can span multiple byte tokens.
* [StyleDistance](https://huggingface.co/StyleDistance/styledistance) uses mean pooling and unit normalization. [LUAR-CRUD](https://huggingface.co/rrivera1849/LUAR-CRUD) uses the checkpoint's RoBERTa backbone, passage self-attention, max pooling and projection, then unit normalization. Both use passages of up to 512 tokens. The implementation loads plain weights and local architectures without downloading or running custom Python from the model repository.
* [ModernBERT-base](https://huggingface.co/answerdotai/ModernBERT-base) by itself has no learned authorship head. For the local classifier slot, provide a trained ModernBertForSequenceClassification folder at `data/models/modernbert` with a fast tokenizer, safetensors and labels `{"0":"human","1":"ai"}`. Include a `validation.json` containing the held-out dataset name in `dataset`, `n_human` and `n_ai` of at least 200 each, `auc` above 0.5, `fpr` at most 0.05 and the weight file's `sha256`. These are minimum metadata checks. A supplied record cannot verify independence or generalization. Default chunk size is 1024. Increase `SPYGLASS_MODERNBERT_TOKENS` up to 8192 only with extra memory headroom.

## Resource and offline behavior

CPU FP32 is the default. `SPYGLASS_THREADS` defaults to 4. On supported PyTorch builds, set `SPYGLASS_DEVICE` to `auto`, `cuda` or `mps` to opt in. CUDA allocation checks estimated working space and `SPYGLASS_RESERVE_GIB` (default 2, minimum 1) and falls back to CPU when headroom is insufficient. This estimate cannot protect against other processes consuming memory mid-scan. Heavy work is serialized, with one resident model family and eviction before changing families. Only the small metric pair runs together. Inference errors produce unavailable diagnostics.

`SPYGLASS_INT8=1` requests experimental dynamic CPU quantization only for non-classification engines. Desklib, EditLens and ModernBERT classification run in FP32. It can change the outputs substantially, especially on short text. Keep it disabled for reproducible FP32 comparisons. The API uses local files only and never accepts download credentials.

On this Windows host with PyTorch CPU 2.9.1, local socket connection and DNS calls blocked in the test process, the ungated classifiers and causal measurements returned finite results. The test checked token spans, positive ranks and nonnegative surprisal on short, Unicode and multi-chunk passages. StyleDistance returned 768-dimensional normalized embeddings and LUAR returned 512. Cache eviction and release were observed. These checks establish execution, not reliability. Gated EditLens, a fine-tuned ModernBERT, CUDA and MPS need separate verification.

## Local 1.7B research diagnostic

Run `python scripts/models.py binoculars17` to install the separate [SmolLM2 1.7B base](https://huggingface.co/HuggingFaceTB/SmolLM2-1.7B) and [instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-1.7B-Instruct) checkpoints. Both are Apache 2.0. Allow about 6.85 GB for weights plus tokenizer files. They stay in local storage. No model files are included in the website. Choose **Binoculars 1.7B** in the Python edition after setup. The CPU path loads FP32 weights and needs more than 13.7 GB of available RAM. GPU selection requires at least 9 GiB free plus the configured reserve. The smaller 135M pair remains available.

The [Binoculars method](https://github.com/ahans30/Binoculars) compares the loss for observed text under the instruct model with the cross-entropy between the two models at the same token positions. The independent base-model curvature diagnostic measures deviation from expected log probability. Neither has a calibrated operating point for this pair. Scores do not affect the primary detector. A model released after training can still be missed.

The [offline integration check](../eval/results/v3-binoculars.json) used three inputs, a cold start first, on CPU. It checked finite raw ratios, token ranks, curvature and unchanged baseline scores. These timings include model setup and concurrent work. The check cannot estimate recall or false-positive rates.
