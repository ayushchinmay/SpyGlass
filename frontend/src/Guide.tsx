import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, BookOpen, ChevronDown, FileText, ScanLine, Search, WandSparkles } from 'lucide-react'
import './guide.css'

const topics = [
  ['Results', 'What does Inconclusive mean?', 'SpyGlass is withholding a verdict. The evidence may be mixed, or there may be too little supported prose. Inspect the highlighted passages in Lines. For a short excerpt, add surrounding paragraphs by the same writer. An uncertain result is no basis for an accusation.'],
  ['Results', 'Why can the ring and verdict disagree?', 'The ring estimates how much writing may have changed, using paired drafts and sentence patterns. It can overstate or miss edits. The verdict asks whether the document clears a separate threshold for any assistance. A 50% ring can coexist with an inconclusive verdict. It does not mean half the sentences are proven AI.'],
  ['Results', 'What do the colors and confidence mean?', 'Green indicates a human-like pattern. Yellow, orange and red indicate increasing levels of suspected assistance. Gray means uncertain or excluded. Short sentences borrow evidence from nearby text. Confidence reflects length and agreement between methods. Even a high-confidence result can be wrong. Use Lines for the labels without relying on color.'],
  ['Results', 'What are intensity, disagreement and log-odds?', 'Intensity averages three signals for any editing, substantial editing and generation. Disagreement measures how far apart the engines’ estimates are. Expand Engine breakdown to see which patterns pushed the score higher (+) or lower (−). A contribution of zero has no effect.'],
  ['Results', 'Can SpyGlass identify GPT, Claude, Gemini, Mistral or Llama?', 'For moderate or generated alerts with at least 100 original words, look for Model family comparison. The optional download compares five families and can decline a match. Unseen models and human edits can produce confident errors. Relative scores cannot identify a writer.'],
  ['Editing', 'How do I use the thesaurus for a word or phrase?', 'Select a word in the editor to see quick synonyms. More shows additional senses and related words that may have a different part of speech. The preview includes any change to a or an. Check the sentence before choosing. Press Escape to dismiss or Alt + Down to reopen. Select several words to work on a phrase. Undo restores the original.'],
  ['Editing', 'When should I use Humanize or Paraphrase?', 'Humanize selection changes the selected text directly. Use Undo to revert it. Paraphrase lets you preview a version in one of five styles before replacing the selection or full draft. Clear the selection to work on the whole document. Check names, facts, tone and negation after every revision.'],
  ['Editing', 'Why did my score rise or my text stay the same?', 'A useful edit can raise the estimate. Compare clarity and meaning first. Offline rules only change patterns they recognize. For broader revisions, select a complete sentence or choose a compatible local model in Settings.'],
  ['Editing', 'How do profiles and Context work?', 'Use Context for quoted or supplied source material so matches can be excluded from analysis. A profile compares writing with examples you provide. Use verified writing by one person in a similar setting. Neither style similarity nor a sudden change in style establishes authorship.'],
  ['Privacy', 'Can I use SpyGlass offline?', 'On the web, wait for Offline ready before disconnecting. Reopen this address in the same browser. Clearing site data removes cached files. Optional models need separate setup. The offline ZIP can also be served from your computer without internet access.'],
  ['Privacy', 'Where do my drafts go?', 'The web edition analyzes drafts in this browser. Save keeps a local copy in History. The Python edition stores local data on the computer running it. Optional desktop providers receive text on your computer. Back up work separately before deleting history or clearing site data.'],
  ['Privacy', 'Can I use this at work or for grading?', 'The source code is MIT. The included detector and optional family classifier have noncommercial terms. Check the notices below before reuse. Do not use a score to grade, discipline or make decisions about people. Formal prose, language background, genre and unfamiliar models can affect results.'],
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
      <p className="muted">From a first scan to a careful revision. Your draft stays open while you read.</p>
      <div className="guide-steps">{steps.map(([Icon, title, body]) =>
        <section key={title}><Icon /><h3>{title}</h3><p>{body}</p></section>)}</div>
      <label className="guide-search"><Search /><input type="search" aria-label="Search the guide" value={search}
        onChange={e => setSearch(e.target.value)} placeholder="Search questions, scores, editing…" /></label>
      <div className="guide-tabs">{['All', 'Results', 'Editing', 'Privacy'].map(name =>
        <button key={name} aria-pressed={filter === name} onClick={() => setFilter(name)}>{name}</button>)}</div>
      <span className="sr-only" role="status">{results.length} questions</span>
      {results.map(([group, title, body]) => <details key={title}>
        <summary><small>{group}</small>{title}<ChevronDown /></summary><p>{body}</p>
      </details>)}
      {!results.length && <p>No matching questions. <button className="text-btn"
        onClick={() => { setSearch(''); setFilter('All') }}>Clear filters</button></p>}
      <footer><b>Licenses &amp; credits</b>{[
        ['Code', 'LICENSE.txt'], ['Detector', 'model/NOTICE.txt'], ['Dictionary', 'dictionary/NOTICES.txt'],
        ['Third-party notices', 'THIRD_PARTY_NOTICES.txt'],
      ].map(([label, url]) => <a key={label} href={'./' + url} target="_blank" rel="noopener noreferrer">{label}</a>)}</footer>
    </article>
  </dialog>
}
