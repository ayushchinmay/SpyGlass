# SpyGlass

Review English writing, explore possible AI edits and compare drafts privately in your browser.

[![Open live demo](docs/assets/live-demo.svg)](https://ayushchinmay.github.io/SpyGlass/) [![Download offline ZIP](docs/assets/download.svg)](https://github.com/ayushchinmay/SpyGlass/releases/download/v3.4.2-setup.1/SpyGlass-Offline-Setup.zip)

[Guide & FAQ](https://ayushchinmay.github.io/SpyGlass/#guide) · [Screenshots](docs/GALLERY.md) · [Accuracy](#how-reliable-is-it) · [Stable v3.4.1](https://github.com/ayushchinmay/SpyGlass/releases/tag/v3.4.1)

The [offline setup prerelease](https://github.com/ayushchinmay/SpyGlass/releases/tag/v3.4.2-setup.1) includes a first-run tour and an unsigned Windows launcher. Windows may show a warning. [Other systems and manual startup](docs/OFFLINE_SETUP.md#manual-startup) use Python 3.

**New here?** Open the demo. You can try the sample immediately, without an account, API key or model download. Wait for **Offline ready** before disconnecting. Keep the site data and reopen the same link in that browser.

> [!IMPORTANT]
> Results are statistical estimates and can be wrong. Do not use them as definitive proof of authorship, to grade students or to make decisions about people.

[![SpyGlass editor with highlighted sentences and a document heatmap](docs/dashboard.png)](docs/GALLERY.md)

## Your first scan

1. Choose **New**, then paste a few paragraphs or **Import** a TXT, Markdown, DOCX or PDF file. Put quoted source material in **Context** to exclude matching passages.
2. Leave sensitivity on **Balanced** and select **Analyze text**. Choose a highlighted sentence or a bar in the heatmap to see the evidence behind it.
3. If the result is unclear, open **Engine breakdown** to review the score. Check the original draft before drawing conclusions.

## How much text should I use?

These are conservative planning estimates for English prose. Word counts vary with formatting and vocabulary. **SpyGlass enforces character and file limits. No length guarantees an accurate result.**

| Your text | Suggested approach |
| --- | --- |
| Under 80 original words | Include more prose from the same author. A short quote provides too little evidence. |
| 80–149 words | Read cautiously. One sentence can have a large effect. |
| 150–500 words | A practical starting point for a connected passage. |
| 501–10,000 words | Scan the draft together or choose **Analyze by section** to find local changes. |
| More than about 10,000 words | Use **Analyze book** for independent passage scores and a chapter heatmap. |

| Input | Maximum |
| --- | --- |
| Single scan | 60,000 characters or 3,000 sentences, whichever comes first |
| Book or pasted manuscript | 3,000,000 characters per volume, roughly 500,000 English words |
| Imported file | 32 MiB, including pictures and formatting |
| PDF | 2,000 pages, subject to both the file and extracted text limits |

**PDF tip** · Use an unlocked PDF with selectable text. Scans and images need text recognition (OCR) first. Check the imported text for scrambled columns, page headers and missing paragraphs.

**Reading a book** · SpyGlass offers Book Analysis above 60,000 characters or when it finds two chapter headings. If there are no headings, it divides long manuscripts into sections. Select a bar to inspect the passage. **Export** saves a JSON report with headings, offsets and scores. Check the headings before sharing. [How book reports work](docs/BOOKS.md)

## What can I do with a draft?

| Goal | Where to start |
| --- | --- |
| Find unusual passages | Open **Lines** to compare sentence scores, or use **Analyze by section** to compare paragraphs. |
| Find a better word | Select a word to open the thesaurus. Check the meaning before replacing it. |
| Edit a passage | **Humanize selection** changes the selected text. **Undo** restores it. |
| Try another voice | **Paraphrase** previews Creative, Concise, Technical, Academic and Conversational edits. Check facts, names and tone before applying. |
| Explore model similarities | **Fingerprint** compares GPT, Claude, Gemini, Mistral and Llama patterns. The percentages show relative similarity. They cannot identify the author or the fraction written by each model. [Requirements and limits](docs/ATTRIBUTION.md) |
| Personalize future scans | Rate an eligible result. Five distinct ratings for the same detector and mode activate a small local adjustment. Export, clear or reset it in **Settings → Local Feedback**. |

## Download and run

1. [Download the setup ZIP](https://github.com/ayushchinmay/SpyGlass/releases/download/v3.4.2-setup.1/SpyGlass-Offline-Setup.zip) and **Extract All**. On Windows, open **Start SpyGlass.exe** and keep the small window open.
2. Choose **Use built-in tools** to start immediately, or **Set up a writing model** for broader rewrites. No automatic model downloads.
3. Return to **Settings → Open setup tour** whenever you want to change your choice.

<img src="docs/gallery/offline-welcome.png" width="420" alt="First launch with a choice between built-in tools and optional model setup">

[Illustrated setup guide](docs/OFFLINE_SETUP.md) · [Source and checksums](https://github.com/ayushchinmay/SpyGlass/releases/tag/v3.4.2-setup.1) · [Manual setup for macOS, Linux and the earlier stable ZIP](docs/OFFLINE_SETUP.md#manual-startup)

### Do I need a larger model?

No. The detector, thesaurus and basic edits work immediately. A larger model can help with **rewriting**. It does not change the detector.

* **Already using Ollama or llama.cpp?** Open the service, then choose **Settings → Humanize & Paraphrase → Detect local models**. Select a model, test the connection and apply the settings.
* **Starting from scratch?** The guided setup edition can walk you through installing [Ollama](https://ollama.com/download) and choosing a model. It asks before downloading. SpyGlass ships without llama.cpp, Ollama or their model weights.
* **Using Fingerprint?** Its separate 2.63 MB [noncommercial research classifier](MODEL_LICENSE) is optional. Choose **Enable & show scores** on the website or import [maa.bin](https://github.com/ayushchinmay/SpyGlass/releases/download/v2.2.0/maa.bin) in the ZIP.

[Editing, permissions and privacy](docs/EDITING.md) · [Model setup](docs/OFFLINE_SETUP.md)

## How reliable is it?

**Inconclusive** means the evidence is mixed or insufficient. In Balanced mode, **Edit extent** estimates how much may have changed. **AI signal** estimates whether the writing resembles assisted text. Neither percentage counts AI-written words. Aggressive raises more alerts. Conservative can miss more edits.

In an [earlier check of 3,095 samples](docs/QUICK_RELIABILITY.md), this version of the Balanced detector raised an AI alert on the following passages.

| Known source | Passages flagged |
| --- | ---: |
| Human | 11 of 1,180 |
| Lightly edited with AI | 47 of 377 |
| Other AI-assisted writing | 132 of 600 |
| Fully AI-generated | 317 of 938 |

The detector missed most light edits and many generated drafts. Human writing can trigger alerts, too. Check passages in context before trusting any verdict.

<details>
<summary>How the browser detector works and where to find the research</summary>

The browser uses the bundled SG-2.3 statistical model. It combines word patterns, character patterns and sentence structure. Overlapping passages supply evidence for the highlights. Training used Python, scikit-learn, NumPy and SciPy. The exported weights run in a TypeScript worker alongside a React editor. A service worker caches the app and IndexedDB stores local drafts and feedback.

Desklib provides an optional second opinion. The SG-3.0 paired model requires an authorized export. The **3.4 Results** panel describes a separate research engine. Its private checkpoints are excluded from public downloads. The 3.4 Local engine passed 11 of 18 original checks.

[Methods and datasets](docs/RESEARCH_AND_ARCHITECTURE.md) · [Formatting audit](docs/QUICK_RELIABILITY.md) · [Online tool comparison](docs/V3_4_COMPARISON.md) · [3.4 Local audit](docs/V3_4_AUDIT.md) · [Rewrite and fingerprint checks](docs/POST_RELEASE_CHECKS.md)

</details>

## Privacy and licenses

Default analysis runs on your device. The website receives requests for app files. Optional downloads contact their providers. If you connect a writing model, your chosen local service receives the text for revision and may receive examples from the active profile. Save separate copies of important work.

[MIT](LICENSE) covers original source code. The [bundled SG-2.3 detector](frontend/public/model/NOTICE.txt) and optional [MAA1 classifier](MODEL_LICENSE) have separate **CC BY-NC 4.0** terms. See the [license inventory](docs/LICENSES.md) and [dictionary credits](frontend/public/dictionary/NOTICES.txt) before reuse.

## Reproduce the checks

[Build and test the app](docs/DEVELOPMENT.md) · [Browser tests](tests/e2e/README.md) · [Evaluation guide](eval/README.md) · [Verification history](docs/VERIFICATION.md)
