# Editing with SpyGlass

## Website

The [hosted studio](https://ayushchinmay.github.io/SpyGlass/) caches a compact WordNet and Moby dictionary with the app. Select text and choose a suggestion to preview or replace it. The settings panel offers instant rules and, on compatible devices, an optional on-device model. Generation can require an additional download through the browser's [built-in AI interface](https://developer.chrome.com/docs/ai/prompt-api). Prepare that model while online if you want to use it offline. The rules operate locally even when the browser lacks a model.

The release test exercised all five rule styles after disconnecting the browser. The browser model integration was checked using a simulated provider. Output quality and actual hardware availability for that option need separate testing.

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

## Paraphrasing

**Rules** uses deterministic phrase substitutions. It works entirely in process, preserves protected spans and can return unchanged text if no matching expression occurs. Repeating a rules request is deterministic. Use a local model for substantive revision. All five styles have independent model instructions, with greater variation for creative writing and tighter wording for technical, academic and concise prose.

**Ollama** uses the loopback [chat API](https://docs.ollama.com/api/chat) on port 11434. Download the desired model during one-time setup, or select one already installed. Before starting a dedicated server on Windows, set its [local-only option](https://docs.ollama.com/faq) in that PowerShell session.

    $env:OLLAMA_NO_CLOUD = '1'
    ollama serve

Changing the variable will not reconfigure an already running Ollama process. The default model is qwen3.5:4b. SpyGlass sends the model name alone to the [show endpoint](https://docs.ollama.com/api/show), checks the model metadata and rejects remote models or missing weights before sending text. It requests immediate unload after each generation to reduce memory use. Long manuscripts use multiple generation requests and may take longer.

**llama.cpp** uses a [single-model server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) with a local GGUF. For example, supply the path to your existing instruction model.

    llama-server -m "E:\Models\instruct.gguf" --host 127.0.0.1 --port 8080 -c 4096

The client checks GET /props for a local file and sends chat requests to /v1/chat/completions. One local server at a time is sufficient. SpyGlass never downloads a missing model while editing, accepts no remote URLs, ignores proxy settings, refuses redirects and reports incomplete responses. Use only a trusted server at the selected port. Loopback cannot prevent independent programs from logging or forwarding their own traffic. For strict isolation, run with external network access disabled.

The local model receives the manuscript or selection and, when active, bounded profile notes, traits, relevant protected terms and two short writing examples. Long selections are split at natural boundaries where possible. A short selected phrase requests one replacement. Inspect any model output for factual drift, invented details, quotation changes, omitted text and prompt instructions embedded in the original. Independently rescoring a rewrite can help compare the classifier's behavior. Optimizing prose for its score is unreliable.
