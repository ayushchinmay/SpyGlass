# Getting started with SpyGlass offline

[Back to SpyGlass](../README.md) · [Download the setup prerelease](https://github.com/ayushchinmay/SpyGlass/releases/download/v3.4.2-setup.1/SpyGlass-Offline-Setup.zip) · [Try the live demo](https://ayushchinmay.github.io/SpyGlass/) · [Stable v3.4.1](https://github.com/ayushchinmay/SpyGlass/releases/tag/v3.4.1)

## Which download do I have?

The **guided setup edition** has a file called `START-HERE.txt`, a `studio` folder and a Windows launcher. The earlier **v3.4.1 ZIP** opens directly into the studio and uses [manual startup](#manual-startup). Both can use a model you already have.

### Windows with guided setup

1. Right-click the downloaded ZIP, choose **Extract All** and open the extracted folder.
2. Double-click **Start SpyGlass.exe**. Keep the small window open while you work. This launcher is unsigned. If your computer blocks it, use [manual startup](#manual-startup) or the [browser app](https://ayushchinmay.github.io/SpyGlass/).
3. Choose **Use built-in tools** for instant offline writing, PDF imports, book reports and the thesaurus. Choose **Set up a writing model** for broader revisions.

![The first-run screen offers built-in tools or optional model setup](gallery/offline-welcome.png)

## Set up a writing model

**Already have one?** Open Ollama or run a single local model in llama.cpp. Choose **Set up a writing model** and select the model under **Already on this computer**. SpyGlass checks the model's details before offering **Use this model**. This check does not send your draft.

**First time?** Follow these steps while connected to the internet.

1. Choose **Get Ollama**. This opens the [official download page](https://ollama.com/download). Install and open the app.
2. Come back to SpyGlass and choose **Check again**. Allow local network access only if you trust the app.
3. Pick **one** model. Start small if you are unsure. The sizes below are approximate downloads. Running a model also requires available memory.
4. Select **Download** and keep Ollama and the browser tab open. After verification, choose **Use this model**.
5. Select one sentence in the editor and try **Paraphrase**. Review the result before replacing anything.

| Choice | Download | When to choose it |
| --- | ---: | --- |
| [Small · Qwen 2.5 1.5B](https://ollama.com/library/qwen2.5:1.5b) | 986 MB | Start here for the smallest download. |
| [Standard · Qwen 2.5 7B](https://ollama.com/library/qwen2.5:7b) | 4.7 GB | Try this for everyday revisions. |
| [Large · Qwen 2.5 14B](https://ollama.com/library/qwen2.5:14b) | 9 GB | Try this if you have more memory and can wait longer for a reply. |

![Download choices in the offline setup tour](gallery/offline-choices.png)

Ollama [downloads and stores the model](https://docs.ollama.com/api/pull) on this computer. SpyGlass includes neither the model weights nor Ollama or llama.cpp. Your writing model works with **Humanize** and **Paraphrase**. It does not make the detector more sensitive.

**Next time** · Keep Ollama running. Open **Settings → Open setup tour** and select the installed model again. This grants access for the current tab. You do not have to download it again. If a download fails, check disk space and your connection, then choose **Check again**. Ollama may retain partial files after cancellation.

## What stays private?

The launcher serves the verified studio files at `127.0.0.1:8790` on your own computer. Model discovery checks Ollama at port 11434 and llama.cpp at 8080. When you ask for a rewrite, the selected service receives your text and may receive examples from an active writing profile. Use a trusted local service. For sensitive work, [disable cloud features](https://docs.ollama.com/faq) and disconnect from the internet after setup.

## Manual startup

On macOS or Linux, open a terminal in the extracted folder and run this with Python 3 installed.

~~~sh
python3 -m http.server 8790 --bind 127.0.0.1 --directory studio
~~~

On Windows, replace `python3` with `py`. For the older **v3.4.1 ZIP**, start in the folder containing `index.html` and omit `--directory studio`. Open [SpyGlass on this computer](http://127.0.0.1:8790/). Stop the server with Ctrl+C.

**Using v3.4.1 or the live demo?** Start your installed model service and choose **Settings → Humanize & Paraphrase → Detect local models**. Select a model, choose **Test connection** and **Apply settings**. See [local network permissions](EDITING.md#local-network-and-cors) if your browser cannot find it.

**Using llama.cpp?** The tour can reuse a running [llama.cpp server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md). Use one local GGUF instruction model, give it a short alias and keep it on this computer. For example, replace the filename below with your own.

~~~sh
llama-server -m "writer.gguf" --alias writer --host 127.0.0.1 --port 8080 -c 4096
~~~

[How to build and test the ZIP](DEVELOPMENT.md#offline-setup-edition) · [Licenses and credits](LICENSES.md)
