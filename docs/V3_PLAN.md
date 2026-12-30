# SpyGlass 3.0 plan and diagnostic record

## Revised policy after the first two trials

The high-recall request supersedes the original default below. Keep the public build frozen. Require audit review, all unchanged engineering and quality gates, and the updated sensitivity tests before distribution.

**Baseline before the new training pass.** Four user-confirmed AI drafts were transcribed locally from screenshots. The manifest contains hashes, lengths and labels only. Screen layout cannot identify whitespace perfectly. The visible counts agree with the transcriptions. The first three share a topic and are correlated. No passage, topic-specific feature or per-case override may enter fitting. Chromium ran the installed Desklib weight-only model offline via WASM on the original inputs. At a 50% cutoff it detected two. See [unrounded scores](../eval/results/v3-desklib-screens.json).

| Case | Words shown | SG-2.3 signal | Old ring | Desklib signal | Desklib alert |
|---|---:|---:|---:|---:|---|
| S01 casual | 216 | 8.6% | 3% | 41.24% | No |
| S02 style imitation | 203 | 39.9% | 5% | 99.58% | Yes |
| S03 technical | 209 | 88.5% | 64% | 0.16% | No |
| S04 plain with URL | 85 | 12.2% | 3% | 99.42% | Yes |
| S04 without URL, same passage | 76 | — | — | 99.95% | Yes |

S05 in the result file is the last control, never a fifth independent sample. Original SG-2.3 values were read off the screenshots. S04 has only 76 words after removing the URL. Keep the official eligible denominator at 80 supported words. In Strict, allow provisional low-confidence alerts at 60–79 words and abstain from short human verdicts. Report shorter inputs separately. Ignore links, addresses and citation lines before feature extraction without modifying the editor.

Strict is the default. Use calibrated decision signals with a light alert at 35%, at least moderate at 65% or 50% adjusted involvement, and a ring showing the higher of the two signals. Distinguish this review score from the estimated share of edited text. Target a 5–8% human alert budget subject to stricter source caps. Balanced aims for 3–4%, Conservative for at most 2% pooled. Learn register shifts only on calibration controls. Scores describe statistical patterns, never a probability of misconduct.

Use fresh casual generation with informal, regional, short and plain prompt families alongside older GPT, light edits and human controls. Keep distinct generation topics and prompts for the style test. In Strict require eligible any-AI recall of at least 92% generated, 80% on the old categories, 80% assisted, 55% light and 75% style imitation. Show all-row rates as well. Require human false positives at most 8% BEEMO, 4% GRADTEX and 10% human answers. Retain the original low false-positive gates under Conservative and the 3% human revision guard. Require all four regressions to receive positive verdicts offline and preserve every original quality test. No publication on partial success.

## Gate 0 · diagnosis before changes

The starting point is 5808c81 (released 2.3). The original five-test Playwright run was repeated on the existing Pages build with a separate output directory. The 30-document functional and mixed-localization tests passed. All three failures below are assertions on completed measurements. No wait, retry or timing adjustment can fix them.

* Human classification missed the nine-of-ten minimum with eight human verdicts and abstentions on H01 and H04. Both polished percentages passed. H01 violated the separate requirement of a human verdict. The binary score and extent use different decision rules.
* Generation missed the nine-of-ten minimum with eight. G09 and G10 are emails. One received a human verdict and one an abstention. The 77.3966% mean passed.
* All 60 rewrites changed text and passed existing integrity assertions. Nineteen paraphrases and four Humanize suggestions did not reduce the measured extent by at least 0.01 percentage points. G08 missed all styles and the top suggestion. The rules and detector must be tested independently for meaning, tone and score behavior.

### Failure slices

The two older GPT categories contain **53 hits and 2,431 misses** among 2,484 eligible generated texts. Every hit was moderate. 1,621 misses were classified human and 810 were inconclusive. Specified prompts had 22/1,124 hits and topical prompts had 31/1,360. Davinci-002 had 0/571, Davinci-003 6/871 and GPT-3.5 47/1,042. These generators and prompt categories were absent from the generated GRADTEX training rows. This is a strong prompt and era shift with confounded factors.

The original FP32 Desklib 0.5 cutoff falsely flagged 70/120 verified BEEMO human responses. Open QA accounted for 12/14, generation prompts 32/51, rewrite prompts 22/40 and summaries 4/15. Only two false positives reached 512 tokens. The prompt category describes the task given to the human. It does not label the response as machine generated. The diagnostic must stay isolated.

### Unmodified assertion tracebacks

The absolute checkout prefix is removed and whitespace at line ends is normalized. The private replay log is under data/sg30/playwright23.log.

~~~text
  1) tests\e2e\detection-and-rewrite.spec.ts:251:1 › @quality human verdicts and polished narrative scores

    Error: expect(received).toBeGreaterThanOrEqual(expected)

    Expected: >= 9
    Received:    8

      251 | test('@quality human verdicts and polished narrative scores', () => {
      252 |   const {cases,summary} = measured()
    > 253 |   expect.soft(summary.humanCorrect).toBeGreaterThanOrEqual(9)
          |                                     ^
      254 |   expect.soft(summary.humanAsGenerated).toBe(0)
      255 |   expect(cases.filter(c => c.polished)).toHaveLength(2)
      256 |   for (const c of cases.filter(c => c.polished)) {
        at tests\e2e\detection-and-rewrite.spec.ts:253:37

    Error: H01

    expect(received).toBe(expected) // Object.is equality

    Expected: "Human Written"
    Received: "Inconclusive"

      256 |   for (const c of cases.filter(c => c.polished)) {
      257 |     expect.soft(c.headline,c.id).toBeLessThan(25)
    > 258 |     expect.soft(c.verdict,c.id).toBe('Human Written')
          |                                 ^
      259 |   }
      260 | })
      261 | test('@quality mixed paragraph localization and 30–70% involvement', () => {
        at tests\e2e\detection-and-rewrite.spec.ts:258:33

    Error Context: data\sg30\trace-results\detection-and-rewrite--qua-c92d1-d-polished-narrative-scores\error-context.md

  2) tests\e2e\detection-and-rewrite.spec.ts:272:1 › @quality generated verdicts and mean headline ─

    Error: expect(received).toBeGreaterThanOrEqual(expected)

    Expected: >= 9
    Received:    8

      272 | test('@quality generated verdicts and mean headline', () => {
      273 |   const {summary} = measured()
    > 274 |   expect.soft(summary.generatedCorrect).toBeGreaterThanOrEqual(9)
          |                                         ^
      275 |   expect.soft(summary.generatedMeanPct).toBeGreaterThan(75)
      276 | })
      277 | test('@quality rewrite integrity, coverage and score reduction', () => {
        at tests\e2e\detection-and-rewrite.spec.ts:274:41

    Error Context: data\sg30\trace-results\detection-and-rewrite--qua-fa6ab--verdicts-and-mean-headline\error-context.md

  3) tests\e2e\detection-and-rewrite.spec.ts:277:1 › @quality rewrite integrity, coverage and score reduction

    Error: Creative needs at least 0.01 pp reduction in every case

    expect(received).toEqual(expected) // deep equality

    - Expected  - 1
    + Received  + 5

    - Array []
    + Array [
    +   "G05",
    +   "G08",
    +   "G09",
    + ]

      282 |     expect.soft(rows.filter(r => r.issues.length).map(r => [r.id,r.issues]), edit+' integrity').toEqual([])
      283 |     expect.soft(rows.filter(r => !r.changed || r.delta > -.01).map(r => r.id),
    > 284 |       edit+' needs at least 0.01 pp reduction in every case').toEqual([])
          |                                                               ^
      285 |   }
      286 | })
      287 |
        at tests\e2e\detection-and-rewrite.spec.ts:284:63

    Error: Concise needs at least 0.01 pp reduction in every case

    expect(received).toEqual(expected) // deep equality

    - Expected  - 1
    + Received  + 6

    - Array []
    + Array [
    +   "G01",
    +   "G05",
    +   "G06",
    +   "G08",
    + ]

      282 |     expect.soft(rows.filter(r => r.issues.length).map(r => [r.id,r.issues]), edit+' integrity').toEqual([])
      283 |     expect.soft(rows.filter(r => !r.changed || r.delta > -.01).map(r => r.id),
    > 284 |       edit+' needs at least 0.01 pp reduction in every case').toEqual([])
          |                                                               ^
      285 |   }
      286 | })
      287 |
        at tests\e2e\detection-and-rewrite.spec.ts:284:63

    Error: Technical needs at least 0.01 pp reduction in every case

    expect(received).toEqual(expected) // deep equality

    - Expected  - 1
    + Received  + 7

    - Array []
    + Array [
    +   "G01",
    +   "G04",
    +   "G05",
    +   "G08",
    +   "G09",
    + ]

      282 |     expect.soft(rows.filter(r => r.issues.length).map(r => [r.id,r.issues]), edit+' integrity').toEqual([])
      283 |     expect.soft(rows.filter(r => !r.changed || r.delta > -.01).map(r => r.id),
    > 284 |       edit+' needs at least 0.01 pp reduction in every case').toEqual([])
          |                                                               ^
      285 |   }
      286 | })
      287 |
        at tests\e2e\detection-and-rewrite.spec.ts:284:63

    Error: Academic needs at least 0.01 pp reduction in every case

    expect(received).toEqual(expected) // deep equality

    - Expected  - 1
    + Received  + 6

    - Array []
    + Array [
    +   "G01",
    +   "G04",
    +   "G05",
    +   "G08",
    + ]

      282 |     expect.soft(rows.filter(r => r.issues.length).map(r => [r.id,r.issues]), edit+' integrity').toEqual([])
      283 |     expect.soft(rows.filter(r => !r.changed || r.delta > -.01).map(r => r.id),
    > 284 |       edit+' needs at least 0.01 pp reduction in every case').toEqual([])
          |                                                               ^
      285 |   }
      286 | })
      287 |
        at tests\e2e\detection-and-rewrite.spec.ts:284:63

    Error: Conversational needs at least 0.01 pp reduction in every case

    expect(received).toEqual(expected) // deep equality

    - Expected  - 1
    + Received  + 5

    - Array []
    + Array [
    +   "G01",
    +   "G08",
    +   "G09",
    + ]

      282 |     expect.soft(rows.filter(r => r.issues.length).map(r => [r.id,r.issues]), edit+' integrity').toEqual([])
      283 |     expect.soft(rows.filter(r => !r.changed || r.delta > -.01).map(r => r.id),
    > 284 |       edit+' needs at least 0.01 pp reduction in every case').toEqual([])
          |                                                               ^
      285 |   }
      286 | })
      287 |
        at tests\e2e\detection-and-rewrite.spec.ts:284:63

    Error: Humanize needs at least 0.01 pp reduction in every case

    expect(received).toEqual(expected) // deep equality

    - Expected  - 1
    + Received  + 6

    - Array []
    + Array [
    +   "G01",
    +   "G05",
    +   "G06",
    +   "G08",
    + ]

      282 |     expect.soft(rows.filter(r => r.issues.length).map(r => [r.id,r.issues]), edit+' integrity').toEqual([])
      283 |     expect.soft(rows.filter(r => !r.changed || r.delta > -.01).map(r => r.id),
    > 284 |       edit+' needs at least 0.01 pp reduction in every case').toEqual([])
          |                                                               ^
      285 |   }
      286 | })
      287 |
        at tests\e2e\detection-and-rewrite.spec.ts:284:63

    Error Context: data\sg30\trace-results\detection-and-rewrite--qua-dca18-overage-and-score-reduction\error-context.md

  3 failed
    tests\e2e\detection-and-rewrite.spec.ts:251:1 › @quality human verdicts and polished narrative scores
    tests\e2e\detection-and-rewrite.spec.ts:272:1 › @quality generated verdicts and mean headline ──
    tests\e2e\detection-and-rewrite.spec.ts:277:1 › @quality rewrite integrity, coverage and score reduction
  2 passed (28.6s)
~~~

## Gate 0 · removal verification

The prior integration offered a conversion without a separate license declaration. The tracked tree did not contain its model weights. This change removes the discovery path, model library, browser package and lock entries, worker, settings controls, build integration, transitive notices and cache path. Existing public releases and browser storage are outside this local change. The isolated Pages build passed TypeScript, package review (40 reviewed browser packages), dictionary, embedded notices and generated notices. The clean base cache contained 26 files (16.22 MB). The provider smoke test passed with simulated Ollama and llama.cpp streams, selected-text editing, Undo and remote model rejection. The measured instant binary is about 6.69 MB. The full offline shell has additional assets.

## Gate 1 · frozen inputs

[Diagnostic aggregates](../eval/results/v3-diagnosis.json) are reproducible with `python -m eval.v3_diagnose`. Turning off the response blend recovered 75 old-generator hits and lost one. It increased false alarms from 3 to 7 on the same 120 human answers. It cannot explain the recall ceiling alone. Both lexical signals were nonpositive on 1,378 misses and no hits.

The [split manifest](../eval/results/v3-splits.json) is the source of counts, input and output SHA-256 checksums, exclusions and all six pairwise intersection reports. Run `python scripts/prepare_v3.py` with guarded 2.3 rows and local corpora. Use only train for gradients, fit for temperature and development, cal for operating thresholds and test for reporting. The test set includes all 27,604 original GRADTEX rows and BEEMO fold 4. Do not use the labeled audits, the 30 UI fixtures or private writing for fitting. Store only aggregates in Git.

### Data and permissions

* [GRADTEX](https://huggingface.co/datasets/elisabeth-pl-pl/GRADTEX) (CC BY 4.0, MAGE ancestry) supplies source drafts from the actual edited record. A random human control is not its paired original. The fixed group sample rates for light, moderate and generated examples are 75%, 13% and 40%. The intensity targets 0, .20, .62 and 1 are weak ordinal supervision, not measurements of percent tokens written by a model.
* [BEEMO](https://huggingface.co/datasets/toloka/beemo) binds every human answer, model answer and expert revision to the source prompt ID, with an additional normalized prompt-text key. Folds 0–2 supply training, fold 3 calibration, fold 4 evaluation. Only the three generators in [the license review](LICENSES.md) and permitted human fields enter fitting. Expert revision of a machine draft is the reverse of machine editing human prose. Keep that direction in the scenario field. Treat it as mixed authorship. No Robots human responses carry CC BY-NC 4.0.
* [Re3-Sci v1](https://tudatalib.ulb.tu-darmstadt.de/items/0efbf7de-67b2-4581-9736-ab86994f941c), Qian Ruan, Ilia Kuznetsov and Iryna Gurevych, ACL 2024, CC BY-NC 4.0. Store [the archive](https://tudatalib.ulb.tu-darmstadt.de/server/api/core/bitstreams/d3cba11b-8c2d-406a-b380-21dc8b24344c/content) locally as `data/sg30/re3.zip`. Require both article versions to carry CC BY 3.0 or 4.0 and named contributors. Use revised paragraphs with actual changes and a human Modify annotation. Retain local DOI, article license and node IDs. Use documents and all coauthors as isolation keys. This is evidence of revision, not proof of the tools used by a writer.
* [UltraFeedback](https://huggingface.co/datasets/openbmb/UltraFeedback) by Cui et al. (MIT). Store the first 67,108,864 bytes of [this synthetic UltraChat shard](https://huggingface.co/datasets/openbmb/UltraFeedback/resolve/40b436560ca83a8dba36114c22ab3c66e43f6d5e/ultrachat.jsonl) in `data/sg30/ultrachat.slice`. Parse complete lines, cap at 420 responses per GPT-3.5 Turbo and GPT-4, and withhold instructions from model input. This adds era coverage but does not reproduce the Davinci models.
* [MAABench](https://huggingface.co/datasets/ming9999/maabench) contributes only official training seeds from the in-distribution subset for five families. Keep [the credits and noncommercial terms](../MODEL_LICENSE). [OpenAssistant](https://huggingface.co/datasets/OpenAssistant/oasst1), [SciDet-Bench](https://huggingface.co/datasets/SpeedAI-Lab/SciDet-Bench) including Qwen, and [Ghostbuster](https://huggingface.co/datasets/polsci/ghostbuster-essay-cleaned) follow [the existing source review](LICENSES.md). The original application remains MIT. Proposed research weights are separate under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) with retained upstream terms and attribution. No distribution of these outputs is authorized by this plan.

### Identity and similarity safeguards

A document key is the normalized original, prompt family, paper, essay, conversation or seed, depending on the source. The guard reserves the external benchmark first, then calibration, development and training. A collision disqualifies the lower-priority group. It checks exact normalized content, known prompts, IDs, and authors, plus every rolling 20-word span against disjoint 20-word reference blocks in higher-priority sets. This catches exact contiguous copies of at least 39 normalized words. Fixture vetoes never remove benchmark rows.

Use [the similarity graph](../scripts/v3_clusters.py) exclusively for exclusion. L2-normalized word TF-IDF uses sublinear term frequency, a maximum document frequency of 2% and a cosine threshold of 0.85 inclusive. Compute sparse all-pairs in blocks. Union matches transitively across corpora, including source drafts, retained variations, BEEMO prompts and fixture texts. Lock each component to one retained partition even if a document connecting two others is dropped. No fit coefficients, labels or thresholds from this graph enter the detector.

**Limits on provenance.** GRADTEX exposes original texts, domains and transformation names but no stable writer IDs or original prompts. BEEMO exposes prompt IDs and strings but no globally linkable writer or editor IDs. SciDet uses paper IDs, Ghostbuster uses filenames and prompts and MAABench uses seed IDs. They do not establish independent human identities. OpenAssistant provides pseudonymous account and conversation IDs. Re3 contributor strings can contain spelling variants and namesakes. Other external tests also have incomplete provenance. Dataset names recur because original documents and their families are the split unit. TF-IDF can miss semantic paraphrases with different words. Zero measured intersections is limited to observed keys and the specified similarity rule. The user authorized local research with these gaps and requires audit review before publication.

The external named-author check uses Project Gutenberg classics 11, 84, 1342, 1661 and 2701, all reserved for test with their names from file headers and the classic literature domain. No books enter fitting. Also report the independent Re3 held-out coauthor groups in scientific writing and OpenAssistant's withheld contributors. None can establish writer independence on the anonymous corpora.

### Frozen checks before fitting

The build retained 27,714 train, 12,562 development, 13,685 calibration and 45,456 test observations. The 9,040 GRADTEX training pairs each have their actual source text. The graph compared 101,669 unique normalized inputs and produced 7,471 similarity edges, 37 components connecting different source groups, and a largest component of 15 groups. Six inputs had no retained TF-IDF terms and used only the identity, family and quotation checks. The guard dropped 99 training rows, 234 development rows, four calibration rows and zero test rows. Run `python scripts/verify_v3.py` independently. All six partition comparisons had zero document/ID, known author, prompt and component intersections. All five named authors were confined to the external test.


## Gate 2 · frozen research interface

Use [Microsoft DeBERTa-v3-xsmall](https://huggingface.co/microsoft/deberta-v3-xsmall) (MIT). Estimate 71M parameters, 75–85 MB weight-only INT8 graph, plus tokenizer and a shared 28.75 MB runtime. The graph limit is 150 MB. Estimated single-thread WASM latency is 0.4–3 seconds per 192-token window and 2–8 seconds for a cold start. These are planning estimates. Measure actuals. Budget at most 10 GiB allocated VRAM with 2.5 GiB free headroom, 16 GiB host RAM and 10 GiB new disk for the trainer. Use a timed pilot, recoverable checkpoints and at most two initial epochs. No paid services.

* Read `data/sg30/{train,fit,cal,test}.jsonl`. Fields include text, group, source, scenario, generator, level (0–3), intensity and register. Supervise regression, class and register heads and paired ordering. Balance generator, class and register representation. Never use provenance features as model inputs.
* Export to `data/sg30/export/`. Files are model.onnx, tokenizer.json, tokenizer_config.json, calibration.json and manifest.json. Manifest version is SG-3.0-ONNX with files keyed by basename, each with size in bytes and sha256. Keep the manifest and all model data local. Import only explicitly selected files, verify fingerprints and cache on this origin. No redistribution, automatic remote loading or telemetry.
* ONNX inputs input_ids and attention_mask are int64 [batch,192]. Use CLS 1, SEP 2, right padding 0. Output logits are FP32 [batch,8] ordered intensity logit, human, light, moderate, generated, narrative_prose, professional_writing, prompt_response. INT8 weights only. Preserve FP32 activations and head computations. Use a worker with WebGPU and WASM fallback.
* Split untruncated tokenizer IDs into 190-token windows with stride 128 and a final end-aligned window. Give each window its token coverage divided by multiplicity, summed over its tokens. Average logits by that mass. Smooth overlapping window evidence across sentence boundaries. A single-window document has shared evidence. Do not pretend an individual line was independently classified.
* Auto register is the argmax of the final three aggregate logits. Manual overrides reuse the raw evidence. Calibration JSON has version SG-3.0-ONNX and registers keyed by those three names. Each has temperature, alert, quantile, nHuman and n. Apply temperature to the four class logits. Score is one minus human probability. Extent is sigmoid of intensity logit. On eligible humans use the upper order statistic ceil((nHuman+1) × .975), with a conservative 1 if unsupported. Store the 95% split conformal true-class nonconformity cutoff as quantile. Flag only if score exceeds alert and a nonhuman class is in the set. Otherwise call Human only if Human is included and has the highest probability. Abstain on all other cases, insufficient evidence, unsupported language and fewer than 80 words. The alert threshold is a risk target under exchangeability. Measure it separately for every register.
* Keep SG-2.3 available instantly. Desklib is a separate opinion with a response-register warning. The optional research server must distinguish the Binoculars cross-perplexity ratio from a probability-curvature test. Neither establishes authorship. Bridge rewriting only to explicitly enabled loopback services. Preserve the offline rules path, selection and factual checks.

## Gate 3 and release hold

Report eligible-only and overall human false positives, abstentions, any-AI and exact recall together by source, register, generator, prompt category, edit depth, length and L2 status. Freeze all quality assertions. Require eligible FPR at most 2.5% BEEMO, 1% GRADTEX, 5% human responses and 3% human revisions, plus 2.5% per register. Require GRADTEX AUC at least .93, assisted recall at least 65%, light at least 35%, generated at least 85% and both old prompt categories at least 70%. Check browser against PyTorch FP32 on at least 500 stratified cases with mean absolute error at most .50 pp and maximum at most 2.50 pp. Require all Playwright cases and widths offline, including all three original assertions. Require zero undeclared dependencies or weights. Record misses, run any refinements on development data and disclose repeat exposure of benchmark cohorts. Publication remains blocked pending all checks and audit review.
