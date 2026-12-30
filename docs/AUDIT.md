# SpyGlass 2.3 user and accuracy audit

[Open SpyGlass](https://ayushchinmay.github.io/SpyGlass/) · [Guide and FAQ](https://ayushchinmay.github.io/SpyGlass/#guide) · [Test records](VERIFICATION.md) · [Licenses](LICENSES.md)

**Recommendation.** Use this experimental release to compare drafts. Ignore a verdict when deciding whether someone wrote a document. No tested combination reliably detects lightly edited prose and generated responses across domains at a low false alert rate.

## First-use review

This was a task walkthrough and a browser regression audit. There was no user study. The checks used demonstration text, archived examples with known origins and simulated touch in Chromium. Safari, Firefox, mobile OS selection handles, real assistive technology and live local generation providers still need testing.

| Task | What a new user could misread | Action and remaining gap |
| --- | --- | --- |
| Start a draft | The preloaded example looks like saved work. An empty or short scan can look broken. | The guide opens from the header. It explains New, paste, the 80-word minimum, supported files, saving and offline status. The sample stays available. Consider a first-use choice between a blank page and the example. |
| Interpret a result | A 50% ring beside Inconclusive looks contradictory. | The overview explains extent versus the signal for any AI use. A direct guide link and a short next step accompany uncertain results. The extent remains a rough proxy. |
| Read highlights | Color alone is difficult to interpret. Adjacent sentences share evidence. | Use the labeled Lines list or select a heatmap bar. Short spans borrow context. The guide explains all colors. Improve the accessibility of long heatmaps and verify with screen readers. |
| Choose a synonym | A long floating dictionary obscured the paragraph. The first click of a double click could change panels. | Up to four anchored suggestions, More, Escape, Tab and Alt + Down. The replacement preview includes article changes. A single click waits 300 ms before opening Lines. Senses still need review. |
| Change only a selection | A rewrite could seem to ignore the spelling preference. | Humanize selection applies mechanical preferences in the web rules engine and keeps the revision selected. Verify the original against the replacement. Optional punctuation changes remain reviewable. Undo was checked. |
| Evaluate an edit | A smaller detector score can be mistaken for a better edit. | All five styles show a comparison. New checks catch changed units, removed uncertainty and negations. Rules compare focused sentence edits with structural and wording passes. The checks cannot establish entailment. |
| Use models safely | A second opinion might look like a vote, or identify a model with confidence. | Desklib has zero weight. The MAA1 selector requires explicit consent. The five-family comparison can confidently mislabel GPT as Llama. Additional model downloads remain separate. |
| Keep a private draft | Cached software can be mistaken for durable storage of a draft. | The guide explains explicit Save, local history, site data, external model hosts and local providers. Keep a separate backup. No remote inference service is required. |

## Why generated recall trails assisted recall

The inversion is real under both definitions. **Any alert** includes light, moderate and generated verdicts. **Exact class** accepts either assistance level on an assisted reference and only Generated on a generated reference. Short or unsupported inputs and abstentions stay in the full denominators. A 30-passage UI check uses a different, narrower success condition for generated texts.

| GRADTEX measure | 2.1 | 2.2 | 2.3 |
| --- | ---: | ---: | ---: |
| Assisted, any alert | 52.62% | 36.50% | 37.18% |
| Assisted, exact class | 48.74% | 34.69% | 35.37% |
| Generated, any alert | 29.61% | 22.08% | 22.08% |
| Generated, exact class | 16.79% | 10.68% | 10.68% |
| All AI-involved, any alert | 46.75% | 32.82% | 33.32% |

[2.1](../eval/results/benchmark-v2.1.json) · [2.2](../eval/results/benchmark-v2.2.json) · [2.3](../eval/results/benchmark-v2.3.json)

| Reference | Called human | Called assisted | Called generated | Inconclusive |
| --- | ---: | ---: | ---: | ---: |
| Human | 5,851 | 16 | 0 | 2,319 |
| Assisted | 3,218 | 5,115 | 262 | 5,868 |
| Generated | 1,652 | 565 | 529 | 2,209 |

On the 4,955 generated passages, underestimating severity explains 565 classifications. A further 3,861 got no alert. Among eligible cases, 1,041/1,237 topic generations triggered an alert, compared with 22/1,124 specified prompts and 31/1,360 topical prompts. The latter two groups contain older Davinci and GPT-3.5 outputs absent from the generated GRADTEX training rows. Those training rows use Gemma and Mistral on the first prompt type. Prompt, generator and domain are confounded. The split cannot establish a single cause. The imbalance predates the 2.2 response model. See [GRADTEX](https://huggingface.co/datasets/elisabeth-pl-pl/GRADTEX) and [RAID on unseen generators](https://arxiv.org/abs/2405.07940).

## Repair and trade-offs

The 2.3 statistical model reuses 2.2's lexical weights, response interpolation, sentence estimator and extent coefficients. It checks two contrasts between the word and character classifiers trained on nested levels of assistance. A mild edit may have stronger evidence for any editing than for substantial editing. Heavier revision may have stronger editing than pure generation evidence. The model subtracts an allowance for response-like prose. It requires at least one positive lexical channel for the first contrast, both for the second and at least 80 words. The bounded adjustment adds at most 1.35 log-odds, split between the two lexical contributions. It cannot promote a passage to fully generated. [Implementation](../backend/detection/wave2.py)

The boundaries 3.4 and 5.7 round up the high observed margins on unflagged eligible human development examples subject to the lexical checks. The development process inspected the 2.2 benchmarks, compared several alternatives and checked the 2.3 results on these same corpora. The results are regression measurements. They need independent replication. Alternative regressions, small boosted trees and classifiers trained on 39,521 matched revision pairs did not provide a convincing recall gain under conservative calibration. Their weights are excluded.

The change recovered 98 assisted GRADTEX examples and nine APT-Eval examples. Of the 98, four were light edits. Eligible GRADTEX recall is 45.03% on assisted and 29.40% on generated text. Coverage is 62.34% across all 27,604 documents. At the first sentence threshold on 42,173 synthetic spans, recall was 27.64% and false alerts 2.36%. Sentence ROC-AUC was 0.717. [Sentence results](../eval/results/lines-v2.3.json)

| Human false alerts | 2.2 | 2.3 |
| --- | ---: | ---: |
| GRADTEX, all | 16/8,186 (0.20%) | 16/8,186 (0.20%) |
| GRADTEX, eligible | 16/6,202 (0.26%) | 16/6,202 (0.26%) |
| BEEMO, all | 8/362 (2.21%) | 8/362 (2.21%) |
| BEEMO, eligible | 8/231 (3.46%) | 8/231 (3.46%) |

The BEEMO all-document Wilson 95% interval is 1.12–4.30%. **The 2.5% goal is unmet on eligible BEEMO text.** The stricter existing cutoff of 0.92551 gives 5/231 (2.16%) but reduces all-document assisted detections from 5,377 to 4,820 and generated detections from 1,094 to 1,048. We retained the original operating point. The same test set cannot establish a population guarantee.

## Neural checks

[The local experiment](../eval/results/neural-comparison-v2.3.json) sampled 680 eligible examples by deterministic hash. It used 120 human prose and 120 human response calibration texts, independent test groups of the same sizes, 40 mild edits, 40 heavier edits and 40 generations per prompt type. Desklib used the first 512 tokens, CPU FP32. The statistical model used whole documents. These stratified rows differ from the full benchmark.

| Detector | Human prose alerts /120 | Human response alerts /120 | Light /40 | Other edits /40 | Generated /120 |
| --- | ---: | ---: | ---: | ---: | ---: |
| SG-2.3 | 1 | 3 | 6 | 17 | 37 |
| Desklib FP32 at 0.5 | 9 | 70 | 8 | 26 | 120 |
| Desklib at calibration cutoff | 0 | 5 | 0 | 1 | 56 |
| Equal average of log-odds at calibration cutoff | 0 | 6 | 0 | 5 | 59 |

The last two rows use the higher of the two finite-sample 97.5% human reference cutoffs. Scores saturate close to one. Neither option met the human response target, and both lost sensitivity on edits. Desklib stays an independent diagnostic with zero verdict weight. A promising next experiment is response-specific calibration with much larger, independent human reference groups and unseen generators. Use paired source documents and hold out authors, prompt families and model generations before training. Evaluate human revisions of machine drafts separately from machine revisions of human drafts.

The [ONNX converter](https://huggingface.co/anusreevjn/ai-detector-onnx) reports a maximum probability difference of 0.0087 on 24 cases and large false increases with dynamic activation quantization. We verified the two pinned parts, the assembled digest and both original tokenizer files. The browser uses compressed weights with FP32 activations. The Python classification models now keep FP32 activations even when experimental dynamic CPU quantization is requested for other engines. See [ONNX Runtime quantization validation](https://onnxruntime.ai/docs/performance/quantization). The prior browser TMR file contains dynamic activation quantization operators. There is insufficient evidence to blame that alone for its errors.

[EditLens RoBERTa](https://huggingface.co/pangram/editlens_roberta-large) is access-controlled under CC BY-NC-SA 4.0. An [independent browser comparison](https://s.sunxiunan.com/article/636?db=2) reports 56.06% detection and 2.484% false alerts. Its data and operating point differ. We did not run EditLens, transfer those numbers to SpyGlass, or redistribute its weights.

## Editing evaluation

The three original failed Playwright checks covered human verdicts, generated verdicts and score reduction. The mixed-section localization and functional checks passed. All 60 revisions changed text without triggering the tested integrity checks. In 2.3, 31/50 paraphrases and 6/10 top Humanize suggestions reduced estimated involvement by at least 0.01 percentage points. See the [browser matrix](VERIFICATION.md). The tests exercise the offline rules engine. Live generative quality remains unmeasured.

Future evaluation should blind reviewers to both engine and detector score. Score meaning, fluent grammar, appropriate voice and style change separately on multiple alternatives. Include counterexamples with reversed claims, changed units, dropped qualifiers, modified names and quotations. The [style-transfer evaluation literature](https://aclanthology.org/N19-1049/) and [metric meta-evaluation](https://arxiv.org/abs/2502.15022) support separating these criteria. Score reduction alone rewards superficial edits and cannot show an improvement in writing.
