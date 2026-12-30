# SpyGlass follow-up after 9def02c

The [published browser build](https://ayushchinmay.github.io/SpyGlass/) is `42f38c0ba2f16111`. Its [review](REWRITE_FINGERPRINT_REVIEW.md) covers the prior 100 rewrite attempts. All 29 precached assets matched the tested files by SHA-256 on Pages. The changes below belong to local preview `7348edda96df052d`. No detector thresholds, datasets or model weights changed. These checks do not evaluate the separate SpyGlass Local detector.

## Paraphrase

Open Paraphrase and click **Find a local model for broader rewrites**. The browser checks Ollama and llama.cpp on the same machine for installed models. Pick a model for this panel or keep Fast Offline Rules. The saved default stays the same. Discovery sends no writing. The explicit rewrite action sends the selected writing or document and applicable voice examples to the selected local server. No model gets installed. The server must be running and accept the browser origin.

The prompt now asks for sentence-level changes while Humanize retains its copyediting prompt. Short, mixed drafts get the same protection as long ones when they contain a substantive editable sentence alongside a sensitive one. The rules can convert simple past passive constructions with an explicit actor to active voice.

### Two separate checks

- **Rules only.** On 12 additional short synthetic passages across five styles, the published rules returned a changed option for 2 of 60 requests. The preview returned one for 7 of 60. All five gains came from the same passage with a passive construction. This is limited coverage. These are direct JavaScript checks of the first option. The 60 attempts represent only 12 independent texts.
- **Installed model.** Playwright used the real locally installed Qwen 3.5 4B via Ollama on five of those passages with no rule option. The test used CPU only, four threads, seed 123, a 60-second warm cache and no cloud access. These test overrides do not change runtime defaults. The test checked the draft, selected model, prompt, fresh result, Replace and Undo. One passage per style cannot establish a success rate.

| Style | Seconds | Manual review of preview | Final guard replay |
| --- | ---: | --- | --- |
| Creative | 9.6 | The first pilot dropped a qualifier. After protecting short passages, the original second sentence survived. The rewrite interprets dawn as sunrise. | Allowed |
| Concise | 6.5 | Condensed a request while retaining the deadline. | Allowed |
| Technical | 6.5 | Combined two observations, but changed a single option to plural. Review before use. | Allowed |
| Conversational | 6.6 | Changed a temporary closure to a permanent one and lost the first-person framing. | Blocked |
| Academic | 6.0 | Preserved approval despite the expense. | Allowed |

All five previews initially passed the application controls. After manual review, a duration and permanence check blocked the bad conversational output in a replay of the five saved results. A separate simulated-provider browser test confirmed Replace is disabled for that class of change. The replay is a regression check. It does not establish semantic fidelity. The short-passage pilot was reused after the bug fix. The temporary Ollama service was stopped.

## Fingerprinting

MAA1 learned from one version per family in the pinned MAABench training data. The preview lists the actual versions and independently scores the two halves of an eligible draft, even when the whole passage is ambiguous. Whole-document shares and acceptance rules are unchanged. The classifier remains opt-in and noncommercial.

### Frozen model experiment

With fixed weights and cutoffs, compare the published word plus character score against a centered blend with word weight 1.4 and character weight 0.6. A grid in 0.2 increments from 0.6 to 1.4 was evaluated on 1,189 MAABench validation examples and 403 older or alternative examples from the separate fit partition. The chosen variant improved macro first choice on the latter from 28.39% to 29.59% while losing 0.59 percentage points on validation.

The following aggregate counts come from offline classifier replay, independent of whether the browser detector would display the results. Passages have at least 100 words. The MAABench joint sample uses held-out seed groups with the first eight SHA-256 hex digits of the seed ID modulo six equal to three. Training and validation IDs and matching normalized text were excluded. GRADTEX uses explicit generator labels from the test split, omitting prior replay texts, fit group matches and matching training or development text. These filters do not prove author independence. Outside-family controls are the first 400 eligible Qwen, Gemma or DeepSeek examples.

| Evaluation group | Documents | First choice correct, published → candidate | Correct names, published → candidate | Wrong names, published → candidate |
| --- | ---: | ---: | ---: | ---: |
| MAABench joint | 3,639 | 2,342 → 2,260 | 610 → 595 | 116 → 121 |
| GRADTEX GPT‑3.5 | 904 | 2 → 2 | 0 → 0 | 188 → 177 |
| GRADTEX newer supported families | 588 | 333 → 316 | 69 → 58 | 18 → 20 |
| Outside the five families | 400 | — | 0 → 0 | 71 → 67 |

First choice always picks a leader. A named match must pass the published confidence, margin, family floor and two-half agreement checks. All remaining cases abstain. On GPT‑3.5 the published classifier abstained on 716 passages. The alternative recovered zero correct names and reduced first-choice performance on both newer groups. **Rejected.** No second variant was chosen on these outcomes. GPT‑3.5 identification remains unreliable. Expanding reference coverage would require distinct, licensed version-specific examples and a new independent evaluation.

## Checks

TypeScript, the Pages build, license assembly and the rewrite unit tests passed. Chromium checked metadata-only discovery, model identity, remote-weight rejection, the temporary model picker, protection against duration changes, offline reload, mobile rewrites, MAA1 consent, offline reuse, removal and invalid imports. The fingerprint table fit at 320, 390, 768 and 1,440 CSS pixels. The provider tests simulate local servers except for the explicitly identified Qwen run above.

For the browser checks use a Pages build with the optional MAA1 asset staged locally. From the project root run `node frontend/qa_editing.mjs`, `python frontend/qa_rule_options.py`, `python frontend/qa_providers.py` and `python frontend/qa_attribution.py` with Playwright installed.
