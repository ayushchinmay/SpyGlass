# Offline paraphrase review

The local browser candidate preserves the requirement in “The final inspection is essential for safe operation.” Concise now proposes “necessary”. The [published version](BROWSER_SELECTION_REVIEW.md) chose “key”, which could mean important without being necessary. The candidate checks for changes in the strength of instructions before offering alternatives. It can also rearrange simple conditions, reported requests and pairs of complete schedule statements.

## Offline browser comparison

| First preview | Published build `042f0783b787ba57` | Local build `881df10cd90b3076` |
|---|---:|---:|
| Usable on additional selections | 4/24 | 11/24 |
| No suggestion on additional selections | 20/24 | 13/24 |
| Repeated requirement preserved in Concise | 0/1 | 1/1 |
| Protected selections left alone | 3/3 | 3/3 |
| Original shown as a rewrite | 0/28 | 0/28 |

The [paired results](../eval/results/paraphrase-meaning-review.csv) include each selected passage, surrounding boundaries, style, first preview and review outcome. The 24 additional selections were written for this feature and fixed before the code changes. Each got one style. A usable preview had to change the wording, preserve the meaning on review, replace just the selection and undo exactly. The repeated requirement and three controls were scored separately.

Playwright checked both Pages builds locally in Chromium. All 29 cached assets matched each build. After offline reload, the test verified the document, fresh SG-2.3 Balanced scan, selected range and Fast Offline Rules provider at 390 or 1440 pixels. No fingerprint model was requested. The detector was unchanged.

## Earlier examples

A separate code replay used the [previous 20 selections across five styles](../eval/results/browser-selection-review.csv). It matched all published first previews, then ran the candidate through the same selection checks. It did not repeat the browser actions. The candidate retained all 70 usable first previews verbatim, corrected the weaker term and supplied 20 additional previews across four sentences. That gives 91 usable requests out of 100, across 19 of 20 inputs. The three protected controls stayed intact.

These are small synthetic coverage checks. Repeated styles over the same input are correlated. Only three selections produced different candidate wording across styles, down from four because all styles now preserve the requirement the same way. The rules still skip many ordinary sentences. They cannot establish semantic equivalence in general. Provider tests used simulated model responses. No neural model quality or detector accuracy was measured here.
