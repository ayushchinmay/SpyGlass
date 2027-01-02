# Reading a book report

Open [SpyGlass](https://ayushchinmay.github.io/SpyGlass/) or run **SpyGlass Local.cmd** in a current built checkout. After **Offline ready** appears you can disconnect. All book scoring runs in a browser worker using the bundled SG-2.3 Quick model. Book scans need no model downloads.

1. Paste or import TXT, Markdown, DOCX or a PDF containing extractable text. Use up to 3 million UTF-16 units per manuscript, 32 MiB per import and 2,000 PDF pages. The main DOCX text XML must fit in 24 MiB. Use OCR first for image-only PDFs.
2. Choose **Analyze book**. SpyGlass suggests this automatically above 60,000 units or when it finds at least two headings. For shorter writing, **Analyze by section** runs the same inspection. **Stop** cancels the worker. Edits invalidate the previous scan. Select a passage for rewriting in a long manuscript.
3. Read the map from left to right. Height shows peak signal. Amber means at least one eligible passage raised an alert. Above 48 sections, neighboring sections share a bar. Choose a bar to inspect its peak, or use **Highest peak first** for the full list.
4. Click any passage to highlight it in the original text. Use **Passages** to move through sections. **Fingerprint** lists passages with at least 80 original words and a light, moderate or generated alert for a separate [five-family comparison](ATTRIBUTION.md). Light alerts and passages of 80–99 words show experimental style scores only. A family match needs a moderate or generated alert, at least 100 words in that passage and consistent evidence in both halves. Optional MAA1 weights have separate noncommercial terms and require consent.
5. **Export** creates a JSON report with headings, scores, verdicts and zero-based editor offsets. The end position is exclusive. Passage bodies are omitted, but headings can contain private information. **Save** stores the full manuscript and report in browser history in the static edition. Saving is subject to browser storage limits.

## How the scores work

Headings include numbered chapters, parts, Roman numerals, Markdown headings and isolated uppercase titles. The scanner can misread headings, running headers, tables of contents and back matter. Unheaded manuscripts are divided into numbered sections at natural boundaries where possible. Heading labels stay out of the prose scores.

Passages are evaluated independently. Long paragraphs split near sentence boundaries, usually within 240 words. Short neighbors can share a group. Individual readings of at least 20 words within those groups are available as short detail rows. Short readings have no authorship verdict. A passage needs 80 original words of supported English to count toward the mean or an alert. Recognized source noise and matching context are excluded.

- **Mean signal** weights each eligible passage by its assessed word count. Short detail rows never count a second time.
- **Peak signal** is the strongest local reading, including short review-only passages.
- **Alerts** count eligible passages with an assisted or generated verdict. Inconclusive passages stay in the denominator. Words in a flagged passage may include human writing.

Switching sensitivity reuses the measured evidence. The static browser edition can apply an active author profile at scan time. Personal rating offsets and optional neural detectors are excluded from book scans. The Python research interface uses the browser book scanner without server-side profiles. The separate 3.4 Local comparison remains limited to shorter inputs.

## Offline checks

Run `node frontend/qa_books.mjs --core` from the project root with the existing local fixture files. Use `node frontend/qa_books.mjs` for the Pages build or add `--download` for the ZIP build. The optional `--volume` check uses the existing local copy of Project Gutenberg book 75287, *Bird Studies with a Camera*.

- A 77,929-character test manuscript used 63 repetitions of one human fixture and one generated paragraph. The editor surfaced the generated passage as the only alert. Its signal exceeded 99.9% and matched its standalone score. The word-weighted mean was 30.9%. The link highlighted the exact original range.
- The 294,514-character Gutenberg file produced 31 detected sections including front and back matter. On this machine the offline scan and report export took about 2.5 seconds. Balanced raised zero alerts among 382 eligible passages totaling 43,308 words.

These are functional checks. Repetition and a single historical work cannot establish detection accuracy. A large volume gives the detector more opportunities to raise a false alert. Review flagged text in context before drawing conclusions.
