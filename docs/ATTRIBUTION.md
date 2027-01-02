# Model authorship attribution

[SpyGlass](https://ayushchinmay.github.io/SpyGlass/) can compare a document with writing produced by **GPT, Claude, Gemini, Mistral and Llama**. It cannot identify an individual, a particular product version, or whether the writer used a model at all. An unseen model may resemble one of the five candidates.

## Try it

The **Fingerprint** tab is always visible between Lines (or Passages) and Humanize. For a manuscript, choose an eligible passage in the selector or use **AI fingerprinting** beneath that passage. The comparison uses that passage alone. A family estimate for one paragraph cannot establish which tools were used elsewhere in a book.

1. Analyze at least 80 words of original English prose. **Lightly AI-Assisted**, **Moderately AI-Assisted** and **AI-Generated** verdicts unlock comparison in **Fingerprint**. Excluded context, recognized citations and links stay out of the comparison.
2. For noncommercial use, review the terms and choose **Enable & show scores** on the website. SpyGlass saves the 2.63 MB MAA1 classifier in this browser. No manual installation or text upload is needed. In the offline ZIP, choose **Import maa.bin & compare** and select the [separate file](https://github.com/ayushchinmay/SpyGlass/releases/download/v2.2.0/maa.bin).
3. **Style scores only** shows five experimental scores for **light assistance at any eligible length** and for **80–99 original words**. These scores describe the entire passage and cannot isolate edits. At 100 or more words you can also compare the two halves. Only a moderate assistance or generated alert can qualify for a named match, and only if the whole passage and both halves pass the evidence checks. **No clear family match** explains when those checks fail.

Future visits to Fingerprint can reuse the saved classifier offline. Select **Remove family model** to clear the weights and turn comparison off. The detector and local history are separate.

The default cache excludes the weights. The published site serves a same-origin copy of the release asset so browser downloads work on GitHub Pages. The [source repository](https://github.com/ayushchinmay/SpyGlass) and standalone ZIP exclude these weights. Import validates the model format, an embedded content digest and its declared terms. Verify the complete file against the published SHA-256 before sideloading from another location.

```text
852e711b4fe2d054c8f80e546976dd58ce0ef3dcc2f81924662f6184abfe0b1e
```

## How to read a match

The five scores share a total of 100% before rounding. A 20% Claude score means one fifth of the relative score went to Claude. It cannot tell you the probability of using Claude or the fraction of words Claude wrote. **A 99% share can still be wrong.** A human author, mixed edits or an unrepresented model can get a strong match. In an [earlier example](gallery/attribution.png), a passage written by a GPT assistant matched Llama.

Document and book comparisons use the original passage spacing, with source links and excluded context removed. A previous document-only path inserted a newline after each sentence, which could change character patterns and flip the result for identical writing.

The comparison uses signed hashed word and character patterns, five linear classifiers, quantized coefficients and a validation-fitted temperature. It requires a leading share of at least 80%, a lead of at least 65 percentage points and a minimum raw score for the leading class. The revised browser also requires that family to lead with at least 90% in each half, split at the middle word. The five displayed scores always use the complete input. This calculation never feeds back into the involvement estimate. Family attribution on partially edited text is particularly uncertain because the training target was complete model output.

## Measured performance

The following table describes the original MAA1 implementation before the extra consistency check. See the [new held-out results](REWRITE_FINGERPRINT_REVIEW.md) for its effect on wrong and correct matches.

The model used 149,760 training examples spanning 29,952 seed groups and 9,990 validation examples. The first accuracy column measures the forced top choice. Coverage measures how often SpyGlass returned a family after applying the length and evidence checks.

| MAABench condition | Examples | Top choice correct | Coverage | Correct among matches |
|---|---:|---:|---:|---:|
| Familiar topics and versions | 9,985 | 97.9% | 77.9% | 99.7% |
| New topics | 7,470 | 84.1% | 53.7% | 95.5% |
| New versions | 29,700 | 72.8% | 31.1% | 91.5% |
| Both changed | 21,615 | 64.1% | 27.9% | 82.4% |

A separate evaluation bypassed the detector to isolate the classifier. It returned a family on 550/3,000 human texts and 305/1,498 texts from outside the five families. It matched 472/3,000 assisted texts, for which coverage says nothing about whether the editor was identified correctly. See [aggregate results and confusion matrices](../eval/results/attribution-maa1.json).

## Credit, license and reproduction

[ATLAS — Who’s Behind the Text?](https://komseok0109.github.io/ATLAS/) by Minseok Ko, Hyunseok Lee, Woomin Song, Beomjun Kim, Jinwoo Shin and Kunwoong Kim (KAIST) introduced [MAABench](https://huggingface.co/datasets/ming9999/maabench). See the [paper](https://arxiv.org/abs/2610.19583) and [authors’ implementation](https://github.com/komseok0109/ATLAS). SpyGlass trained its own compact classifier. All values above refer to that implementation.

The [MODEL_LICENSE](../MODEL_LICENSE) applies to MAA1 and includes changes and attribution. [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) allows noncommercial reuse under its conditions. The application source remains [MIT](../LICENSE). For research reproduction, prepare the evaluation environment and controls in the [README](../README.md), review the dataset terms and run the following in a separate checkout.

```sh
python scripts/fetch_maa.py
python scripts/train_maa.py
python scripts/train_maa.py --evaluate-only
```

The scripts pin the source revision and retain raw inputs locally. The output directory is `data/sg22/maa`. Only the separately licensed model and aggregate results are intended for publication.
