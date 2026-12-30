# Paraphrase and Fingerprint follow-up

**Browser preview** · final build `42f38c0ba2f16111` · SG-2.3 Quick · Balanced · optional MAA1

The revised offline rules produced more editable previews. On fresh writing, more than half the requests still returned the original. Fingerprinting now withholds some unreliable names. The classifier still routinely mistakes older GPT writing for other families.

[100 before-and-after comparisons](../eval/results/rewrites-341-review.csv) · [Model scope and credits](ATTRIBUTION.md)

## Paraphrase

| Set | Old first preview changed | Revised first preview changed | Distinct second option | Successful apply and undo |
|---|---:|---:|---:|---:|
| Original diagnostic cases | 8/50 | 50/50 | 44/50 | 50/50 |
| Fresh cases | 8/50 | 22/50 | 6/50 | 22/22 |
| Combined | 16/100 | 72/100 | 50/100 | 72/72 |

| Style | Original set, before → after | Fresh set, before → after |
|---|---:|---:|
| Creative | 1 → 10 | 1 → 4 |
| Concise | 1 → 10 | 1 → 4 |
| Technical | 2 → 10 | 1 → 4 |
| Academic | 2 → 10 | 1 → 4 |
| Conversational | 2 → 10 | 4 → 6 |

Each cell in the style table covers ten inputs. The original cases were known during development. Ten more synthetic passages were set aside before implementation. Both sets include five selections inside surrounding text and five complete inputs, each run in all five styles. These are 20 texts, with five related attempts per text. Some requests need only a light edit. One fresh input contains three fragments and little room for safe rephrasing.

A change can be as small as one contraction. This test does not establish that a change preserves nuance, improves prose or captures the requested voice. Five of the six fresh inputs with changes produced only one unique changed first preview across styles. Four fresh inputs did not change in any style. The old Re-roll repeated its preview in every case. The new button offered a different result in all 50 cases where it was enabled. The other 50 comprised 22 single-option cases and 28 with no change.

The [revised rules](../frontend/src/local/rewriteOptions.ts) can move or split clauses, recast requests, relocate time expressions and change phrasing. The app checks the alternatives against the entire draft, filters duplicate wording and rescans the selected preview. It no longer uses a lower detector score to select wording. The original stays unchanged until Replace. The browser still uses deterministic editing rules by default. No language model was installed or trained.

For example, the earlier rules left “After we moved the chairs into the hall, the musicians unpacked their instruments.” unchanged. The new preview reads “The musicians unpacked their instruments after we moved the chairs into the hall.” The review caught a stranded article in a time expression and a substitution that changed a negated claim. Both have targeted regression checks. The next priority is generalization to ordinary prose and clearer distinctions among styles, with independent judgments of meaning and tone.

## Fingerprint

The browser still shows all five whole-passage style shares. When MAA1 would ordinarily name a family, it now checks the two halves separately. Both must favor that family with at least 90% of their respective five-way score. These are correlated readings from one classifier. The model weights and AI detection thresholds are unchanged.

| Held-out measure | Original | With consistency check |
|---|---:|---:|
| Eligible MAABench passages on new domains and versions | 3,442 | 3,442 |
| Named matches | 1,012 (29.40%) | 724 (21.03%) |
| Correct names | 839 | 606 |
| Wrong names | 173 | 118 |
| Correct among named matches | 82.91% | 83.70% |
| Names assigned to human controls | 76/400 | 63/400 |
| Names assigned to out-of-family controls | 93/400 | 71/400 |

The extra check withheld 55 wrong names and 233 correct ones. The forced first choice and the five percentages are unchanged. Among named matches, accuracy improved by less than one percentage point. Human and outside-family controls bypassed the main detector to measure the classifier in isolation. Those rates cannot be used as end-to-end detector false-positive rates.

**The five originally wrong cases** were part of a separate offline Playwright replay of 25 previously eligible alerts. The revised check abstained twice and still named Llama twice and Mistral once on GPT-labeled examples. None of those five was correctly identified. Overall, 19 of 22 generated texts and all three human texts received no clear match. This small set was selected by the detector and includes older or unsupported generators. No threshold was chosen from these cases.

### Calibration and verification

- The [CPU audit](../scripts/audit_maa_stability.py) used the existing MAA1 weights and a deterministic seed-group sample of eligible MAABench validation data. It kept training seeds and exact normalized training repeats out. The held-out run checked new-domain/new-version seeds against training and validation and excluded exact normalized repeats. Human and outside-family control groups came from separate calibration and test partitions.
- The additional check was chosen using 2,768 in-family validation passages and 667 controls. No candidate met the desired 5% pooled control rate. Requiring 90% support in each half reduced control matches from 119 to 92 of 667 while retaining 1,682 of 2,178 validation names. An additional raw-score requirement on each half lost more than half the validation names and was rejected. The selected rule was frozen before the held-out run. Reproduction with the local research data uses `python scripts/audit_maa_stability.py` followed by `python scripts/audit_maa_stability.py --test 0.90`.
- Browser checks verified the editor input, model identity, fresh previews, rescoring, replacement and exact undo. Where a second option existed the test applied it. After a selection-scope mismatch in the initial harness, the affected cases were repeated with matching scopes. Time-expression fixes were rechecked. All 100 final first previews and first alternatives matched the collected results in a separate rules replay.
- The local Pages build passed TypeScript, license assembly, offline browser checks, book and document score parity, model opt-in, mobile editing, and 12 synthetic teacher tests. Ollama and llama.cpp streams were simulated. Their actual rewrite quality and the separate research backend were outside this comparison.
