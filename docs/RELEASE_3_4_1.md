# SpyGlass 3.4.1 · Book Analysis and AI Fingerprinting

[Open SpyGlass](https://ayushchinmay.github.io/SpyGlass/) · [Guide & FAQ](https://ayushchinmay.github.io/SpyGlass/#guide) · [Download the offline ZIP](https://github.com/ayushchinmay/SpyGlass/releases/download/v3.4.1/SpyGlass-3.4.1-offline.zip) · [Complete license notices](https://github.com/ayushchinmay/SpyGlass/releases/download/v3.4.1/SpyGlass-3.4.1-LICENSES.txt)

SpyGlass is an experimental, private screening and rewriting studio. **Results are statistical estimates and can be wrong. Do not use as definitive proof of authorship.** This release brings the book report and dedicated Fingerprint tab to the offline ZIP and refreshes the Guide and local credits on both editions. It keeps the deployed SG-2.3 Quick model, Balanced default and existing thresholds.

## Analyze a book

1. Paste a manuscript or import TXT, Markdown, DOCX or a text PDF. Choose **Analyze book** when SpyGlass recognizes multiple headings or the text exceeds 60,000 characters. For shorter drafts, choose **Analyze by section** after scanning.
2. Chapter detection recognizes numbered chapters, parts, Roman numerals, Markdown headings and isolated uppercase titles. Long unheaded documents use numbered sections. Quick scan evaluates paragraphs independently, splitting long paragraphs and grouping short neighbors.
3. Follow the heatmap in reading order. Height shows the strongest local signal. Amber indicates at least one eligible alert. Choose a bar or open **Passages** to inspect the text. Short readings can create a peak without an alert.
4. **Export** saves a JSON report with chapter headings, scores, verdicts and editor offsets. It omits passage bodies. Review headings for private information before sharing. [Book report reference](https://github.com/ayushchinmay/SpyGlass/blob/v3.4.1/docs/BOOKS.md)

## Compare model families

Open **Fingerprint** next to **Lines** or **Passages**. Select one eligible passage for a book. Comparison needs at least 100 original words and a Moderately AI-Assisted or AI-Generated verdict. Select **SpyGlass MAA1** and confirm noncommercial use.

- On Pages, **Download & compare** fetches 2.63 MB on request. The model stays outside the default cache.
- In the ZIP, choose **Import maa.bin & compare** with the [separately distributed model](https://github.com/ayushchinmay/SpyGlass/releases/download/v2.2.0/maa.bin). The archive includes the license and credits only for this optional classifier. **Remove family model** clears the cached weights.

MAA1 compares GPT, Claude, Gemini, Mistral and Llama. It can decline a match or confidently choose the wrong family. Comparison never changes the detection verdict. [Method and limitations](https://github.com/ayushchinmay/SpyGlass/blob/v3.4.1/docs/ATTRIBUTION.md)

## Update or run offline

**Returning visitors** should open the site online, save drafts, close every SpyGlass tab and installed window, then reopen and wait for **Offline ready**. The updated service worker retires the old app cache when the last old tab closes. Keep browser site data to preserve profiles and drafts.

**Offline ZIP** users should extract to a new folder. In the folder containing index.html, run `python -m http.server 8790 --bind 127.0.0.1` with Python 3. Open [the local studio](http://127.0.0.1:8790/). Stop the server with Ctrl+C. Site storage is specific to the address and port.

## Verification and limitations

The Python suite passed 127 tests. Offline imports, export, heatmap navigation, the Guide, consent, license access and local model import passed. The existing 30-case Playwright matrix passed workflow and mixed localization. Three quality groups still missed their targets. Seven of ten human cases received human verdicts, eight of ten generated cases reached moderate assistance or higher, and 37 of 60 revisions reduced detector scores. Lower scores do not establish better writing.

In a separate 240-document replay of this browser detector, Balanced flagged 17 of 80 assisted texts, 22 of 80 generated texts and 3 of 80 human texts. In a small fingerprinting check, all five returned matches on 22 eligible generated drafts were wrong. The classifier declined the other 17. Treat model names as experimental clues. The [historical 3.4 comparison](https://github.com/ayushchinmay/SpyGlass/blob/v3.4.1/docs/V3_4_COMPARISON.md) and the separate 3.4 Local research engine use different protocols.

## Licenses

Original application code is MIT. The bundled Quick detector and separate MAA1 research model have their own CC BY-NC 4.0 terms. SpyGlass contributors trained MAA1 on MAABench by Minseok Ko, Hyunseok Lee, Woomin Song, Beomjun Kim, Jinwoo Shin and Kunwoong Kim (KAIST). See **Settings → Licenses & credits → MAA1 credits**. The attached notices include the application, detector, research, dictionary, font and third-party licenses. Keep applicable notices with redistributed copies.
