import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, BookOpen, ChevronDown, FileText, ScanLine, Search, WandSparkles } from 'lucide-react'
import './guide.css'

const topics = [
  ['Results', 'Where are localized edits and style changes?', 'Open Passage review below the document heatmap in Overview. A peak compares one to three lines with nearby prose. A style shift compares common words, sentence length and changes in length between adjacent sentences. Select a result to inspect the original line. Dialogue, topic changes and ordinary revision can produce these patterns. They do not change your verdict.'],
  ['Results', 'How can I compare two drafts?', 'Analyze the revised text as a single document. In Overview open Compare drafts, paste the earlier version and select Compare versions. Underlining shows insertions and strikeout shows deletions. Select a changed line to see its current evidence. The comparison cannot identify the editor. The earlier draft stays in memory until you clear it, switch documents or close the page.'],
  ['Models', 'When does Ettin run?', 'In Settings, choose Download & enable Ettin under Check inconclusive scans. The optional download is about 110 MB, including the browser runtime. Click Analyze text with Instant Offline and Balanced selected. Only an inconclusive base result on at least 80 original English words runs Ettin. The first 512 tokens are checked offline. Its separate signal can be wrong and never changes the verdict. Book analysis, automatic scans and rewrite previews skip it.'],
  ['Results', 'How do I start Book Analysis?', 'Paste a manuscript or import TXT, Markdown, DOCX or a text PDF. Choose Analyze book when SpyGlass detects two headings or more than 60,000 characters. For shorter drafts, use Analyze by section. Manuscripts can contain up to 3 million characters. Imports support 32 MiB and up to 2,000 PDF pages. Scanned images need OCR first.'],
  ['Results', 'How does chapter detection work?', 'SpyGlass looks for numbered chapters, parts, Roman numerals, Markdown headings and isolated uppercase titles. It divides long unheaded text into numbered sections. Quick scan scores paragraphs independently. Long paragraphs split into passages and short neighbors can share a score. Only passages with at least 80 original English words count toward alerts and the weighted mean.'],
  ['Results', 'How do I read the book heatmap and export JSON?', 'Read from left to right. Taller bars show stronger peaks. Amber means an eligible passage raised an alert. Choose a bar to inspect its peak, then open Passages to check the context. A peak can come from a short passage without a verdict. Export saves headings, scores, verdicts and text positions as JSON. It omits passage bodies. Check headings for private information before sharing.'],
  ['Results', 'What does Inconclusive mean?', 'SpyGlass is withholding a verdict. The evidence may be mixed, or there may be too little supported prose. Inspect the highlighted passages in Lines. For a short excerpt, add surrounding paragraphs by the same writer. An uncertain result is no basis for an accusation.'],
  ['Results', 'How does sensitivity work?', 'Balanced is the browser default. It can miss subtle edits. Aggressive (higher false alerts), previously Quick Strict, flags weaker evidence. Conservative aims to reduce false alerts and can miss more AI writing. Change the mode in Settings, or use the desktop header. Switching modes reuses this scan. Never rely on a detector alone for academic or editorial decisions.'],
  ['Results', 'Which detector am I using in 3.4?', 'The browser includes the SG-2.3 Quick scan. Check the detector name beside the score. The 3.4 Results panel shows a saved research example on the public site. In a local research installation with the required files, choose Analyze current document there to run 3.4 Local separately. Its benchmark does not describe Quick scan.'],
  ['Privacy', 'How does Local Feedback change my verdict?', 'Rate an eligible scan Accurate or choose Inaccurate and the correct category. Five distinct ratings for one detector and sensitivity mode start a small adjustment to its AI signal. It can change a borderline verdict. The ring, track values and sentence evidence keep their original measurements. Ratings can introduce personal bias. Confirming an uncertain verdict adds no direction. Repeat ratings for matching scores replace the earlier answer.'],
  ['Privacy', 'Where can I export, reset or delete my ratings?', 'Settings → Local Feedback shows the saved count and exports JSON. Browser ratings use IndexedDB. SpyGlass Local stores them in data/private/ratings.json. Only detector and mode, register when known, scores and corrections are saved. Reset personal calibration keeps an inactive archive. Clear feedback deletes it. Saved drafts, history and author profiles use separate controls.'],
  ['Results', 'What does Quick scan measure?', 'Quick scan estimates any AI help, substantial editing or generation, and generation alone. Their average gives the edit intensity. On eligible scans without a writing profile, Balanced also combines the document signal (80%) and sentence evidence (20%). A result above 70.7% can trigger a low-confidence light alert. Earlier alerts still apply. The combined score is a screening rule. It cannot measure the share of AI-written words. Single-sentence edits often go undetected. Use Compare drafts when you have the original.'],
  ['Results', 'Why can the ring and verdict disagree?', 'Aggressive displays the higher of the any-AI signal and adjusted involvement. A signal of 35% triggers at least light assistance. A signal of 65% or involvement of 50% triggers at least moderate assistance. In other modes the ring estimates the extent of editing. The AI signal measures how strongly the draft resembles AI writing. These scores cannot tell you how many words a person wrote. Engine breakdown separates the component signals and the passage estimate.'],
  ['Results', 'What happens to short text or links?', 'Links, email addresses and recognized citation lines remain in the editor and are ignored during scoring. Use 80 or more original English words. Aggressive can give a provisional alert on 60–79 words. Below that range SpyGlass abstains. Short results are especially unreliable.'],
  ['Results', 'What do the colors and confidence mean?', 'Green indicates a human-like pattern. Yellow, orange and red indicate increasing levels of suspected assistance. Gray means uncertain or excluded. Short sentences borrow evidence from nearby text. Confidence reflects how much evidence supports the verdict and how well the estimates agree. Even a high-confidence result can be wrong. Use Lines for the labels without relying on color.'],
  ['Results', 'What are intensity, disagreement and log-odds?', 'Instant Offline averages three signals for intensity. Expand Engine breakdown to see patterns that pushed the score higher (+) or lower (−). Enhanced Neural estimates intensity separately and shows scores for the four classes. Its disagreement is the gap between the statistical and neural signals for any AI involvement.'],
  ['Results', 'Where is AI Fingerprinting?', 'Open Fingerprint beside Lines or Passages. For a book, choose a single passage. With at least 80 original words, Lightly AI-Assisted, Moderately AI-Assisted and AI-Generated scans can show five style scores. Light alerts and 80–99 word samples show scores only. A family match needs at least 100 original words, a moderate or generated alert and consistent results in both halves. Excluded context and links do not count.'],
  ['Models', 'Why does Fingerprint need a separate classifier?', 'The main detector looks for signs of AI involvement. MAA1 compares writing styles. For noncommercial use, open Fingerprint and choose Enable & show scores once while online. The site saves 2.63 MB in your browser. No installation or upload is needed. Reopen Fingerprint offline to compare another eligible passage. In the offline ZIP, use Import maa.bin & compare with a separately obtained file. Remove family model clears the saved classifier. See Settings → Licenses & credits for MAABench attribution and CC BY-NC 4.0 terms.'],
  ['Results', 'Can SpyGlass identify GPT, Claude, Gemini, Mistral or Llama?', 'Fingerprint ranks the writing patterns of five model families. Their relative scores add up to 100% before rounding. A 20% Claude score is a share of the comparison. It cannot tell you how many words Claude wrote or the probability you used Claude. A match also needs the same family to reach 90% in each half. No clear family match means the evidence is weak or mixed. Even a strong match can be wrong, especially for edited text or models outside the five. Scores never change your detection verdict.'],
  ['Models', 'Which detector should I choose?', 'Instant Offline uses the included SG-2.3 statistical detector. Enhanced Neural uses the opt-in SG-3.0 paired-edit research model and adds writing registers. Choose the primary detector in Settings, then analyze again. The Desklib second opinion and local writing tools have no vote in the verdict.'],
  ['Models', 'How do I import SG-3.0?', 'In Settings choose Import SG-3.0 files. Select manifest.json, model.onnx, tokenizer.json, tokenizer_config.json and calibration.json together from a trusted export. The manifest can identify damaged files. It cannot identify who provided them. Setup needs access to this site or your local server to prepare the runtime. Once verified, the detector is enabled and cached in this browser. Return to Settings to switch back or remove it. The research files are not bundled.'],
  ['Models', 'How do I change the writing register?', 'After an eligible Enhanced Neural scan, Overview shows the detected register. Try Narrative prose for a personal story, Professional writing for a report, or Prompt response for an answer. A choice immediately recalculates the class scores and adjusted involvement from the same scan. The raw passage estimate stays fixed. Your choice persists for future scans. Select Auto to restore automatic detection.'],
  ['Models', 'What data does SG-3.0 use?', 'The original research set includes 9,040 matched GRADTEX pairs, BEEMO and No Robots responses, human revisions from Re3, OpenAssistant, Ghostbuster, SciDet, UltraFeedback and MAABench. An expanded trial adds older GPT outputs, informal edits, lightly polished drafts and local Qwen examples. Similar passages are grouped before fitting. Some corpora omit writer IDs and original prompts, so overlap cannot be ruled out. The source notice below covers planned transformations and licenses.'],
  ['Models', 'How should I read eligible-only benchmarks?', 'The eligible-only false alert rate divides human texts flagged for AI by all supported human texts with at least 80 assessed words, including eligible abstentions. The overall rate also includes short or unsupported texts. SG-2.3 flagged 8 of 231 eligible human BEEMO responses (3.46%) and 8 of 362 overall (2.21%). The first SG-3.0 research model flagged 25 of those 231 eligible responses (10.82%). These historical measurements precede the sensitivity modes. Neither model can establish authorship.'],
  ['Models', 'What do recall and abstention measure?', 'Any-AI recall counts AI-involved texts that received any assistance or generation alert. Exact-class recall counts only those assigned the correct class. Abstention is the share left inconclusive. A detector can have few false alarms and miss many edited passages, so compare these rates together.'],
  ['Models', 'Why is there a warning for Desklib?', 'Frequent false alarms make this an optional second opinion. With a 50% cutoff, the original model flagged 70 out of 120 human answers. The browser conversion can also make mistakes. A high score on a prompt response deserves particular caution.'],
  ['Models', 'Where can I run Binoculars?', 'The Python research edition has a separate Local Research Server panel. Binoculars compares the predictions of two local language models. Its result is a diagnostic. The Ollama and llama.cpp connections in the web edition are for rewriting.'],
  ['Editing', 'How do I connect a local writing model?', 'Under Humanize & Paraphrase in Settings, choose Detect local models. SpyGlass checks Ollama on port 11434 and llama.cpp on 8080 on this computer. Select a trusted installed model, test the connection, then apply settings. Use Fast Offline Rules (Basic) without a server. Browser rewrite downloads have been removed.'],
  ['Editing', 'How do I use the thesaurus for a word or phrase?', 'Select a word in the editor to see quick synonyms. More shows additional senses and related words that may have a different part of speech. The preview includes any change to a or an. Check the sentence before choosing. Press Escape to dismiss or Alt + Down to reopen. Select several words to work on a phrase. Undo restores the original.'],
  ['Editing', 'When should I use Humanize or Paraphrase?', 'Humanize selection changes the selected text directly. Use Undo to revert it. Paraphrase lets you preview a version in one of five styles before replacing the selection or full draft. Clear the selection to work on the whole document. Check names, facts, tone and negation after every revision.'],
  ['Editing', 'Why did my score rise or my text stay the same?', 'A useful edit can raise the estimate. Compare clarity and meaning first. In the browser, offline rules generate alternatives from sentence structure and wording. Re-roll cycles through distinct previews and is disabled when there is only one option or no safe change. Each preview is scored against the original draft. For broader revisions, select a complete sentence or choose a compatible local model in Settings.'],
  ['Editing', 'How do profiles and Context work?', 'Use Context for quoted or supplied source material so matches can be excluded from analysis. A profile compares writing with examples you provide. Use verified writing by one person in a similar setting. Neither style similarity nor a sudden change in style establishes authorship.'],
  ['Privacy', 'Can I use SpyGlass offline?', 'On the web, wait for Offline ready before disconnecting. Reopen this address in the same browser. Clearing site data removes cached files. Optional models need separate setup. The offline ZIP can also be served from your computer without internet access.'],
  ['Privacy', 'Where do my drafts go?', 'The web edition analyzes drafts in this browser. Save keeps a local copy in History. The Python edition stores local data on the computer running it. Optional desktop providers receive text on your computer. Back up work separately before deleting history or clearing site data.'],
  ['Privacy', 'Can I use this at work or for grading?', 'The source code is MIT. The bundled detector, optional family classifier and paired-edit research model have CC BY-NC 4.0 noncommercial terms. Check the notices below before reuse. Do not use a score to grade, discipline or make decisions about people. Formal prose, language background, genre and unfamiliar models can affect results.'],
] as const

const steps = [
  [FileText, 'Start a draft', 'Choose New and paste at least 80 words of English. Import accepts TXT, Markdown, DOCX and text-based PDF.'],
  [ScanLine, 'Read the evidence', 'Choose Analyze text or press Ctrl + Enter (⌘ + Enter on Mac). Open a heatmap bar to inspect a sentence.'],
  [WandSparkles, 'Try an edit', 'Select a word for synonyms or a sentence for revisions. Review changes and use Save to keep a local copy.'],
] as const

export function Guide({ close }: { close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const [filter, setFilter] = useState('All')
  const [search, setSearch] = useState('')
  const words = search.trim().toLowerCase().split(/\s+/)
  const results = topics.filter(t => (filter === 'All' || filter === t[0]) &&
    words.every(w => t.join(' ').toLowerCase().includes(w)))
  useEffect(() => {
    const el = ref.current!
    const old = document.title
    document.title = 'Guide & FAQ · SpyGlass'
    el.showModal()
    el.scrollTop = 0
    return () => { el.close(); document.title = old }
  }, [])
  return <dialog ref={ref} className="sg-guide" aria-labelledby="guide-title"
    onKeyDown={e => { if (e.key === 'Escape') { e.preventDefault(); close() } }}
    onCancel={e => { e.preventDefault(); close() }}>
    <div className="guide-nav"><div>
      <button className="text-btn" onClick={close}><ArrowLeft /> Back to editor</button>
      <span><BookOpen /> SpyGlass</span>
    </div></div>
    <article>
      <h1 id="guide-title">Guide &amp; FAQ</h1>
      <p className="muted">SpyGlass is a private, offline screening and rewriting studio. Use highlights to review a draft. A score cannot establish authorship or justify an accusation.</p>
      <div className="guide-steps">{steps.map(([Icon, title, body]) =>
        <section key={title}><Icon /><h3>{title}</h3><p>{body}</p></section>)}</div>
      <label className="guide-search"><Search /><input type="search" aria-label="Search the guide" value={search}
        onChange={e => setSearch(e.target.value)} placeholder="Search questions, scores, editing…" /></label>
      <div className="guide-tabs">{['All', 'Results', 'Models', 'Editing', 'Privacy'].map(name =>
        <button key={name} aria-pressed={filter === name} onClick={() => setFilter(name)}>{name}</button>)}</div>
      <span className="sr-only" role="status">{results.length} questions</span>
      {results.map(([group, title, body]) => <details key={title}>
        <summary><small>{group}</small>{title}<ChevronDown /></summary><p>{body}</p>
      </details>)}
      {!results.length && <p>No matching questions. <button className="text-btn"
        onClick={() => { setSearch(''); setFilter('All') }}>Clear filters</button></p>}
      <footer><b>Licenses &amp; credits</b>{[
        ['Code', 'LICENSE.txt'], ['Detector', 'model/NOTICE.txt'], ['SG-3.0 research', 'model/SG3-RESEARCH.txt'], ['Dictionary', 'dictionary/NOTICES.txt'],
        ...(import.meta.env.PROD && import.meta.env.VITE_STANDALONE === 'true' ? [['MAA1 credits', 'optional-models/MODEL_LICENSE.txt']] : []),
        ['Third-party notices', 'THIRD_PARTY_NOTICES.txt'],
      ].map(([label, url]) => <a key={label} href={'./' + url} target="_blank" rel="noopener noreferrer">{label}</a>)}</footer>
    </article>
  </dialog>
}
