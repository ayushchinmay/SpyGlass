# SpyGlass 3.1 Local model notice

Copyright © 2026 SpyGlass contributors. The [application source](../LICENSE) remains MIT. The contributors designate their separate adapter and learned ensemble parameters for **non-commercial research** under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/legalcode.en). No model or corpus files are distributed here. Attribution, indication of changes and the applicable original terms must accompany any permitted reuse. No author or provider endorses this detector.

## Models and changes

- [Desklib AI Text Detector v1.01](https://huggingface.co/desklib/ai-text-detector-v1.01/tree/5fdea974cd4287c61674951ec78803aa274e2fb7), Desklib, [MIT](https://opensource.org/license/mit). Uses Microsoft DeBERTa-v3-large. SpyGlass freezes the base and trains low-rank adapters on the top eight layers plus a residual classification head. Uses local safetensors and tokenizer files, masked-mean pooling and first/last windows.
- [RoBERTa-base AI Text Detector](https://huggingface.co/fakespot-ai/roberta-base-ai-text-detection-v1/tree/f9cdb14d1f8b105f597d80fa7b56f20c6ea0e9db), Fakespot AI Labs, [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0). The checkpoint uses [FacebookAI RoBERTa-base](https://huggingface.co/FacebookAI/roberta-base). No changes to the weights. SpyGlass tests the mean of the first and last window logit margins as ensemble evidence.
- [Microsoft DeBERTa-v3-xsmall](https://huggingface.co/microsoft/deberta-v3-xsmall), MIT. Use the frozen SG-3C fine-tune for register, extent and authorship logits. The [SG-3 notices](../frontend/public/model/SG3-RESEARCH.txt) form part of this notice.
- [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B), Qwen Team, Apache 2.0. The local Ollama model generated topic-matched training examples based on source documents. Keep the same credit and research restrictions on those derivatives. No runtime dependence on Qwen for scoring.
- The ensemble fits nonnegative logistic coefficients and separate operating curves on held-out families. See the [plan](V3_1_PLAN.md), [split record](../eval/results/v31-splits.json) and [mirror record](../eval/results/v31-mirrors.json). No EditLens token or weights are used.

## Training and calibration material

The [source credits, terms and links](../frontend/public/model/SG3-RESEARCH.txt) cover GRADTEX and its MAGE origin, BEEMO and its prompt sources, Re3-Sci, UltraFeedback, MAABench, OpenAssistant, SciDet-Bench and Ghostbuster. The local manifests retain the article DOIs and license references for Re3 training examples. The new processing selects subsets, joins paired edits, normalizes citation noise, tokenizes excerpts, creates local mirrors and fits detector parameters. MAABench and Re3-Sci carry noncommercial terms. Charging nothing for access cannot by itself determine permitted use.

The [historical comparison](V3_1_MATRIX.md) includes separate evaluation-only data. No benchmark documents, third-party weights, personal samples or generated passages are included in this repository change. The license inventory checks declarations and notices, not ownership of every upstream training example. Keep distribution blocked until a separate rights review, the release gates and explicit approval are complete.
