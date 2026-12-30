# SpyGlass licenses and redistribution

**The application code is MIT. The complete download contains components with additional terms.** Keep the notices with redistributed copies. If you plan to sell or use the detector commercially, obtain the necessary permissions or replace the restricted models and review your chosen components. A free download alone does not establish a [noncommercial purpose](https://creativecommons.org/licenses/by-nc/4.0/legalcode.en#s1).

## What ships

| Component | Terms and action |
| --- | --- |
| Original application code | [MIT](../LICENSE). Keep the copyright and permission notice. |
| Statistical detector and fitted parameters | Read [the model notice](../frontend/public/model/NOTICE.txt) for each component and the data credits. The combined detector is offered under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Retain attribution, license information and a record of changes. Include the [Unicode notice](../frontend/licenses/unicode.txt) with the case-folding data. |
| MAA1 five-family classifier | Separate [noncommercial terms and MAABench credits](../MODEL_LICENSE). The hosted app can fetch the weights after consent. The offline ZIP includes the notice and omits the weights. If sharing the model, keep the notice with the file. |
| English thesaurus | [WordNet 3.0](https://wordnet.princeton.edu/license-and-commercial-use) requires the notice and disclaimer on every copy. The dictionary embeds the [notice](../frontend/public/dictionary/NOTICES.txt) and includes it beside the file. The associated terms come from [Grady Ward's public-domain Moby list](https://www.gutenberg.org/ebooks/3202). Neither source endorses the app. |
| Fonts and icons | [SIL OFL 1.1](https://openfontlicense.org/open-font-license-official-text/) applies to DM Sans and Source Serif 4. SpyGlass distributes Fontsource's WOFF2 files unchanged. Retain the copyrights, reserved font names and license text. Lucide's ISC and Feather's MIT terms both appear in its package notice. |
| Browser code and WASM | Keep [the generated notices](https://ayushchinmay.github.io/SpyGlass/THIRD_PARTY_NOTICES.txt) with the distribution. They include the npm package texts, font notices, modifications and additional embedded components. Use the copy inside your release for its specific dependency versions. |

The production dashboard links to the notices in **Settings**. The offline application includes `LICENSE.txt`, `THIRD_PARTY_NOTICES.txt`, `model/NOTICE.txt` and `dictionary/NOTICES.txt`. Retain the applicable notices when copying assets out of the application. Distributors of adapted Creative Commons materials should identify their changes and retain links to the applicable licenses.

## Training data review

The [model notice](../frontend/public/model/NOTICE.txt) records source links, transformations and which criteria used each corpus. Raw training documents, private examples and original third-party model checkpoints are excluded from the project distributions. The new 2.3 contrasts adjust previously trained statistical evidence. The contributors offer the combined detector for noncommercial use, separately from the application code. That choice does not establish that every possible model trained on a dataset automatically inherits its terms.

* [BEEMO](https://huggingface.co/datasets/toloka/beemo#licensing-information) licenses individual fields differently. The human examples from [No Robots](https://huggingface.co/datasets/HuggingFaceH4/no_robots) carry CC BY-NC 4.0. The training filter accepts human answers and only Zephyr-7B-beta, Mistral-7B-Instruct-v0.1 and Mixtral-8x7B-Instruct-v0.1 generation or expert revision rows. No prompts enter the fitted features. The model notice links the three original model cards.
* [GRADTEX](https://huggingface.co/datasets/elisabeth-pl-pl/GRADTEX) declares CC BY 4.0 on its extension of [MAGE](https://huggingface.co/datasets/yaful/MAGE), Apache 2.0. [Cleaned Ghostbuster essays](https://huggingface.co/datasets/polsci/ghostbuster-essay-cleaned) declare CC BY 3.0. [SciDet-Bench](https://huggingface.co/datasets/SpeedAI-Lab/SciDet-Bench) declares MIT and [OpenAssistant](https://huggingface.co/datasets/OpenAssistant/oasst1) declares Apache 2.0.
* The [ELLIPSE authors](https://github.com/scrosseye/ELLIPSE-Corpus/blob/main/README.md) state CC BY 4.0. The release uses aggregate reference statistics. Public-domain book selections are identified by Project Gutenberg ID in the detector notice. Check territorial public-domain status before reusing book passages.
* [MAABench](https://huggingface.co/datasets/ming9999/maabench) declares CC BY-NC 4.0. MAA1 is independently fitted. Keep [MODEL_LICENSE](../MODEL_LICENSE) with the separate asset. The ZIP omits these weights. The browser can import them locally.
* The test manifest lists sources and hashes. Test-only corpora have their own terms. Do not assume permission to republish individual documents, user writing or model-generated passages based solely on a repository license.

## Browser runtime review

* The [reviewed inventory](../frontend/licenses/reviewed.json) includes runtime packages, Tailwind and the Vite preload helper. The npm license label alone can omit information. We retain the actual license files, check the fonts' embedded copyright records and include a separate credit for Adobe from Source Serif 4.
* The builds preserve modification notices on the JavaScript files under [Apache 2.0 section 4](https://www.apache.org/licenses/LICENSE-2.0#redistribution). SpyGlass selects the DeBERTa tokenizer and omits server-only imports. The [embedded notices](../frontend/licenses/embedded.txt) cover PDF.js's Brotli decoder and the Emscripten runtime. PDF.js decoder notices are also read from the installed package.
* ONNX Runtime Web and Common 1.31.1 omit the full upstream texts from their npm packages. The application includes Microsoft's [MIT license](https://github.com/microsoft/onnxruntime/blob/v1.31.1/LICENSE) and [complete third-party notice](https://github.com/microsoft/onnxruntime/blob/v1.31.1/ThirdPartyNotices.txt), which covers additional platforms. Under [MPL 2.0 section 3.2](https://www.mozilla.org/en-US/MPL/2.0/#distribution-of-executable-form), the Eigen source for that release is available as a [free source archive](https://github.com/eigen-mirror/eigen/archive/1d8b82b0740839c0de7f1242a3585e3390ff5f33.zip) with the upstream [build patch](https://raw.githubusercontent.com/microsoft/onnxruntime/v1.31.1/cmake/patches/eigen/s390x-build.patch) and [warning patch](https://raw.githubusercontent.com/microsoft/onnxruntime/v1.31.1/cmake/patches/eigen/s390x-build-werror.patch). See [the upstream build recipe](https://github.com/microsoft/onnxruntime/blob/v1.31.1/cmake/external/eigen.cmake). SpyGlass makes no changes to Eigen.
* [guid-typescript 1.0.9](https://registry.npmjs.org/guid-typescript/1.0.9) declares ISC without a standalone license file. The inventory explicitly identifies the standard ISC terms and npm author used in that case.

## Optional downloads and local tools

These checkpoints and engines are outside the browser ZIP and source tree. Check the terms of the actual files you install before using or sharing them.

| Optional resource | Upstream declaration |
| --- | --- |
| [Desklib ONNX conversion](https://huggingface.co/anusreevjn/ai-detector-onnx/tree/405494a4c3b9fdb6ceb49ddffcaa9850ad39190d) | MIT according to the converter and [original card](https://huggingface.co/desklib/ai-text-detector-v1.01). The browser retrieves the two unmodified parts and tokenizer directly from the converter on request. No checkpoint in source or ZIP. The previous TMR conversion was MIT and is no longer loaded. |
| [Desklib](https://huggingface.co/desklib/ai-text-detector-v1.01) and [StyleDistance](https://huggingface.co/StyleDistance/styledistance) | MIT |
| [SmolLM2](https://huggingface.co/HuggingFaceTB/SmolLM2-135M), [its instruction variant](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) and [LUAR-CRUD](https://huggingface.co/rrivera1849/LUAR-CRUD) | Apache 2.0 |
| [EditLens](https://huggingface.co/pangram/editlens_roberta-large) | Gated, CC BY-NC-SA 4.0. Obtain individual access and follow [the setup instructions](MODELS.md). |
| Ollama, llama.cpp and user-installed models | The application bundles no neural rewrite model. Check the separate runtime, original weights and conversion terms before use or redistribution. |

The Python edition installs packages locally from [runtime](../requirements.txt), [evaluation](../requirements-eval.txt) and [optional neural](../requirements-neural.txt) requirements. The release includes no Python interpreter, environment, wheels or desktop provider. The direct packages in the reviewed environment declared MIT, BSD, PSF or Apache terms. Native wheels such as SciPy, NumPy and PyTorch can contain additional libraries and notices. If you ship an environment or installer, review every installed distribution and its bundled libraries for the actual platform. The website's license inventory only covers its browser distribution.

## External comparison

The [September comparison](V3_4_COMPARISON.md) and [derived results](../eval/results/v34-external.json) credit [WasItAIGenerated](https://github.com/wasitaigenerated/ai-text-detection-benchmark/tree/b9b05ea7923bbbcf54856a853eb3963da0fd9b4e/2026-09) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The analysis selects eligible English rows, adds SpyGlass verdicts and recomputes summaries. The source passages have separate per-row terms and are excluded from this distribution.

## Check a release

The [local 3.0 research notice](../frontend/public/model/SG3-RESEARCH.txt) adds the pinned MIT DeBERTa-v3-xsmall backbone and describes the training data, transformations and attribution. The expanded local trial includes drafts generated with [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) under the published Apache 2.0 model terms. The user-installed runtime and weights remain separate. The source code is MIT. SpyGlass designates its own research weights CC BY-NC 4.0 subject to upstream rights. Free access alone does not establish redistribution permission.

The [local inventory check](../scripts/sg3_licenses.py) checks declared runtime assets, training source links, per-version Re3 records, local weight hashes and sensitivity policies. See [the inventory](../eval/results/v3-inventory.json). It cannot verify who owns all underlying passages or grant permission to publish. Raw datasets, examples supplied in screenshots, private per-document predictions, temporary models and trained exports remain local. The undeclared MLC conversion and loading code were removed. No neural browser rewriter is offered in this build.

From the repository root, after installing the locked frontend dependencies, run

```sh
node frontend/notices.mjs --check
npm --prefix frontend run build:pages
```

The first command runs offline. It verifies the installed npm declarations against the reviewed inventory, checks the stored supplemental notices by SHA-256 and compares the dictionary's embedded credits with its adjacent notice. The build also checks the modification notices in generated JavaScript and writes the license files before the service worker computes its cache version.

After a dependency change, inspect the installed package, upstream license, any NOTICE file, generated source maps and native or WASM dependencies. Review the [inventory](../frontend/licenses/reviewed.json), [pinned supplemental texts](../frontend/licenses/) and [build checks](../frontend/notices.mjs) together. Revalidate all source links, confirm the WordNet notice and compare the generated files to the packaged release. Never publish local caches, corpora, checkpoints, personal writing samples or environment directories.

**Scope of this review.** This inventory documents the identifiable components of the reviewed build. Precompiled upstream artifacts can include code absent from npm metadata or symbol tables. No independent source rebuild of those toolchains was performed. The inventory does not certify rights to third-party data, specific user material or every future distribution.
