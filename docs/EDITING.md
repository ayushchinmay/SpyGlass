# Editing with SpyGlass

## Editing workflow

The website starts with **Fast Offline Rules**. For a different sentence structure, open **Paraphrase → Find a local model for broader rewrites**. Choose a model you already have running through Ollama or llama.cpp. Discovery checks model metadata only. Click **Paraphrase text** or **Paraphrase selection** to send the writing to your local server. This choice lasts while the panel is open. Use Settings to configure the provider for the tab. SpyGlass does not install a model for you.

* **Change a selection directly.** Highlight the passage, choose **Open Humanize**, check the selection shown in the inspector and click **Humanize selection**. SpyGlass replaces only that range, keeps the revision selected and rescans the document. Review the inline differences or use **Undo edit** to restore it. **Use all** clears the selection. If a check detects an altered name, number or quotation, the original stays in place. These checks can miss errors.
* **Apply one suggestion.** Humanize ranks flagged sentences by the line signal times its word count. The active detector provides those scores. Nearby sentences can share evidence. With a connected model, **Preview line revision** sends just the highest-ranked flagged sentence and bounded profile context for review. No automatic provider call is made when you open the panel. Each visible replacement triggers a fresh document scan with just that edit applied. **Apply** commits it. Advice requiring your own wording has no score preview. A signal for a passage does not prove that a particular word caused it.
* **Review a full rewrite first.** Paraphrase works on a selection or the full draft. Choose **Creative**, **Concise**, **Technical**, **Academic** or **Conversational**. Review the side-by-side diff and the rescan before choosing **Replace** or **Copy**.

Before and after scans use the same document context and active profile. The delta shows the change in estimated AI involvement in percentage points. When involvement is unavailable, both sides use the detector’s raw signal and are labeled accordingly. Comparisons across different detector versions are blocked. With the instant detector, Humanize prioritizes edits that lower the estimate within a visible group. For neural scans, it starts with up to three suggestions and shows each measurement as soon as it finishes. Changing detector or register clears the previous previews. For full documents of up to 6,000 characters, the browser can try two narrower passes (structure and wording) if the combined rules raise the estimate. A lower score cannot establish that a revision sounds natural. Verify meaning, attribution, grammar and citations yourself.

**What blocks an edit?** Applying or copying requires a completed rescan. The editor checks the full document for changes to numbers, units, currencies, negations, qualifiers, quoted text, links, recognizable names and protected terms. It also screens model output for stray formatting and large omissions. These are text checks. They can miss semantic changes, and a valid revision can fail a check. Verify every claim.

## Website providers and privacy

The [hosted studio](https://ayushchinmay.github.io/SpyGlass/) caches a compact WordNet and Moby dictionary. Lookup uses the same dictionary asset for every query. Selected words stay in the browser.

* **Fast Offline Rules (Basic)** requires no model download. It can remove empty openings, join repeated subjects, split long independent clauses and convert some noun phrases to active verbs. It can leave unfamiliar constructions unchanged. The five styles can produce the same result on short passages.
* **Local models** require a trusted Ollama or llama.cpp server and installed instruction weights. In Settings under **Humanize & Paraphrase**, **Detect local models** checks Ollama on localhost port 11434 and llama.cpp on port 8080. Select an installed instruction model, choose **Test connection** and then **Apply settings**. Discovery and testing check metadata without sending a draft or starting a generation. Metadata alone cannot establish output quality or prevent a service from forwarding data. Disable cloud features. The website remembers the connection only in the current tab.
* SpyGlass supplies no neural rewrite weights or browser conversion. Use the local connection for neural revisions, or choose rules for a self-contained offline experience.

With a profile active, local model prompts can include domain notes, protected terms, sentence length mean and variance, estimated contraction rate and up to two short human writing samples. Use only references you are comfortable sharing with the chosen local provider.

### Local network and CORS

A browser can block access to localhost from an HTTPS page. Allow local network permission only for a trusted site. Keep services bound to loopback. For [Ollama](https://docs.ollama.com/faq), set `OLLAMA_ORIGINS` to the single origin shown in Settings and `OLLAMA_NO_CLOUD` to `1` before starting the server. Restart if it was already running. An origin includes protocol, host and port. Access applies to every page on it. Prefer a dedicated local origin for confidential documents. Do not use a wildcard. For [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md), serve one local file. If cross-origin connections fail, use the Python research edition or offline rules.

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
