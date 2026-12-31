# SpyGlass browser comparison

**Decision.** Choose [main at c44836d](https://github.com/ayushchinmay/SpyGlass/commit/c44836d67697ac94aab4fada1e62a59801d98bd8) for the website. Its offline paraphraser produced 70 usable revisions across 100 requests. The [previous Pages build](https://github.com/ayushchinmay/SpyGlass/commit/b39a7efaaa57b30ffde3c4999adfc63efeedf153) produced 31. All 31 earlier successes kept the same wording.

| First preview on an editable selection | Previous Pages | Main |
|---|---:|---:|
| Changed wording, applied to the exact range and undone | 31/100 | 71/100 |
| Also passed a meaning check | 31/100 | 70/100 |
| Presented the original as a rewrite | 69/100 | 0/100 |
| Reported no alternative | 0/100 | 29/100 |
| Selections with at least one usable revision | 7/20 | 15/20 |

| Usable first previews by style | Previous Pages | Main |
|---|---:|---:|
| Concise | 6/20 | 13/20 |
| Technical | 6/20 | 14/20 |
| Academic | 6/20 | 14/20 |
| Conversational | 7/20 | 15/20 |
| Creative | 6/20 | 14/20 |

The [paired results](../eval/results/browser-selection-review.csv) contain the synthetic selections and the first preview from each build. The test selected each passage in a scanned document, including cases where the final period or question mark lay immediately outside the highlighted range. Both builds preserved the three additional controls inside quotation marks, inline code and a bracketed reference. The older UI showed identical previews for those controls.

## Scoring and limitations

The cases were written after the code was frozen. For each of 20 selections, Playwright requested all five styles in Chromium with the network disabled after first load. Each run verified the editor content, fresh SG-2.3 Balanced scan, selection and Fast Offline Rules provider. Changed proposals had to alter the words, support Replace without changing surrounding text, and round-trip through Undo. A separate qualitative review checked the distinct first previews for changes to meaning, qualifications and details. One Concise option replaced “essential” with “key” in a safety requirement. It lost the sense of necessity and scored a miss. No rewrites were chosen by detector score.

The 100 requests share 20 inputs. Only four inputs produced more than one distinct changed first preview across styles on main. The results measure coverage of this selection workflow. They cannot establish general paraphrasing accuracy or style quality. No external model or paid inference was used.

## Browser build and detector tradeoffs

The test used Pages build `7348edda96df052d` and a clean build of main, `042f0783b787ba57`, with the same opt-in MAA1 asset. Each build matched all 29 cached files after installation. No fingerprint model was requested during the comparison. Both 390 and 1440 pixel widths were exercised.

The [separate 3,620-document browser detector comparison](BALANCED_CALIBRATION.md) found more alerts on generated documents (45.55% to 70.16%) and on AI-assisted drafts (0.52% to 3.41%). Human false alerts also increased (0.20% to 1.11%). The exact AI-Generated label remained at 4.53%. These figures describe the browser detector. The local research models were unchanged. Editing assistance remains particularly difficult to detect, and no verdict proves authorship.
