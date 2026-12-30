# Editing with SpyGlass

## Wave 2 editing workflow

* **Change a selection directly.** Highlight the passage, choose **Open Humanize**, check the selection shown in the inspector and click **Humanize selection**. SpyGlass replaces only that range, keeps the revision selected and rescans the document. Use **Compare versions** or **Undo edit** to review or restore it. **Use all** clears the selection. If a check detects an altered name, number or quotation, the original stays in place. These checks can miss errors.
* **Apply one suggestion.** Humanize prioritizes edits on lines with a positive detector signal, shows the line and its measured evidence, and separates other copyedits. Each visible replacement triggers a fresh document scan with just that edit applied. **Apply** commits it. Advice requiring your own wording has no score preview. A signal for a passage does not prove that a particular word caused it.
* **Review a full rewrite first.** Paraphrase works on a selection or the full draft. Choose **Creative**, **Concise**, **Technical**, **Academic** or **Conversational**. Review the side-by-side diff and the rescan before choosing **Replace** or **Copy**.

Before and after use the same document context and active profile. The delta is the change in estimated AI involvement, in percentage points. Within a visible group, Humanize lists edits that lower the estimate first. For full documents of up to 6,000 characters, the browser can try two narrower passes (structure and wording) if the combined rules raise the estimate. A lower score cannot establish that a revision sounds natural. Verify meaning, attribution, grammar and citations yourself.

## Website providers and privacy

The [hosted studio](https://ayushchinmay.github.io/SpyGlass/) caches a compact WordNet and Moby dictionary. Lookup uses the same dictionary asset for every query. Selected words stay in the browser.

* **Rules** needs no model download. It can remove empty openings, join repeated subjects, split long independent clauses and convert some noun phrases to active verbs. It can leave unfamiliar constructions unchanged. The five styles can produce the same result on short passages.
* **WebGPU** runs a quantized Qwen2.5 1.5B Instruct model in a browser worker. Use **Load or download WebGPU model** while online. Setup retrieves missing assets from Hugging Face, its delivery network and GitHub. Unloading frees the running model and keeps cached files. **Browser AI** uses a compatible browser’s [built-in model](https://developer.chrome.com/docs/ai/prompt-api) and can require separate preparation. Device support and cache retention vary.
* **Desktop providers** require an installed model. In Settings, **Detect local models** checks Ollama on port 11434 and llama.cpp on port 8080 without sending manuscript text. Select a trusted server for this tab. A browser may block the connection. Desktop generation sends the text being rewritten to that server, which may log it. Disable cloud features before use.

With a profile active, local model prompts can include domain notes, protected terms, average sentence length, contraction rate and up to two short human writing samples. Use only references you are comfortable sharing with the chosen local provider.

## Research edition setup

Run the following once in the project root with internet available.

    python scripts/dictionaries.py

The script verifies both source archives with SHA-256 and builds an indexed SQLite database. The default folder is data. Set SPYGLASS_DATA before setup and launch to move all files together. Rebuild later without network access with the following command.

    python scripts/dictionaries.py --offline

For air-gapped transfer, copy the generated thesaurus.sqlite3 and WordNet-LICENSE.txt together into the same data folder on the target. Keep this local installation state out of Git. The test installation produced 147,306 distinct WordNet and 30,195 distinct Moby headwords in a 46.8 MB index. The cached archives take an additional 20.7 MB. The small built-in dictionary works without either archive.

* [Princeton WordNet 3.0](https://wordnet.princeton.edu/license-and-commercial-use) © 2006 Princeton University, supplied via [NLTK Data](https://github.com/nltk/nltk_data/blob/gh-pages/packages/corpora/wordnet.zip). The installer copies its full license into the data folder and credits table. Include that notice with any redistribution of the dictionary.
* [Grady Ward, Moby Thesaurus II](https://www.gutenberg.org/ebooks/3202), released into the public domain by the author in January 2001 as recorded in the [documentation](https://www.gutenberg.org/files/3202/3202-0.txt). The installer reads only files/mthesaur.txt from the [archive](https://www.gutenberg.org/files/3202/files.zip).

## Reviewing edits

Select a word or phrase to look up candidates. WordNet provides part of speech. Moby suggestions marked **related** have a broader meaning and may require rephrasing. Register hints and overuse flags are editorial annotations on a curated subset. Unmarked entries have no register annotation. The lookup does not infer which sense, tense or plurality is correct in your sentence. Review agreement and meaning before accepting.

The advisor checks cadence, repeated openings, formulaic transitions, long sentences, lists, vague claims, hyphenation and spelling. A proposed change is optional. Advice without a replacement calls for judgment or a verifiable example. Set a regional preference to suggest one spelling across the text. The default only raises inconsistent pairs. Casual openings, contraction edits and relaxed punctuation require opting in. Mark domain terms as protected in a profile. The rules skip recognized code, URLs and quotations. They cannot parse every citation format. A style suggestion carries no authorship weight.

## Research edition model setup

**Ollama** uses the loopback [chat API](https://docs.ollama.com/api/chat) on port 11434. Download the desired model during one-time setup, or select one already installed. Before starting a dedicated server on Windows, set its [local-only option](https://docs.ollama.com/faq) in that PowerShell session.

    $env:OLLAMA_NO_CLOUD = '1'
    ollama serve

Changing the variable will not reconfigure an already running Ollama process. The default model is qwen3.5:4b. SpyGlass sends the model name alone to the [show endpoint](https://docs.ollama.com/api/show), checks the model metadata and rejects remote models or missing weights before sending text. It requests immediate unload after each generation to reduce memory use. Long manuscripts use multiple generation requests and may take longer.

**llama.cpp** uses a [single-model server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) with a local GGUF. For example, supply the path to your existing instruction model.

    llama-server -m "E:\Models\instruct.gguf" --host 127.0.0.1 --port 8080 -c 4096

The client checks GET /props for a local file and sends chat requests to /v1/chat/completions. One local server at a time is sufficient. SpyGlass never downloads a missing model while editing, accepts no remote URLs, ignores proxy settings, refuses redirects and reports incomplete responses. Use only a trusted server at the selected port. Loopback cannot prevent independent programs from logging or forwarding their own traffic. For strict isolation, run with external network access disabled.

The local model receives the manuscript or selection and, when active, bounded profile notes, traits, relevant protected terms and two short writing examples. Long selections are split at natural boundaries where possible. A short selected phrase requests one replacement. Inspect any model output for factual drift, invented details, quotation changes, omitted text and prompt instructions embedded in the original. Independently rescoring a rewrite can help compare the classifier's behavior. Optimizing prose for its score is unreliable.
