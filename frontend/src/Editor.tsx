import {
  useEffect, useLayoutEffect, useRef, useState, memo,
  type DragEvent, type RefObject,
} from 'react'
import {
  BookOpen, Check, ClipboardPaste, Copy, FilePlus2, FileText, Highlighter,
  LoaderCircle, Plus, Redo2, RefreshCw, Save, ScanText, SlidersHorizontal,
  Sparkles, SpellCheck, Square, Undo2, Upload, WandSparkles, X, ZoomIn, ZoomOut,
} from 'lucide-react'
import { ACCEPT, LIMIT, api, count, errorText, normal, signalPct, stream, tone,
  type Config, type Doc, type Line, type Notify, type Report, type Span, type Synonyms } from './api'
import { Busy, IconButton, Toggle } from './ui'

export type Selection = Span & { x: number; y: number; show: boolean }

function Thesaurus({ selection, word, preceding, swap, close, rewrite, humanize, config, profileId }: {
  selection: Selection; word: string; preceding: string; swap: (word: string, extend?: number) => void; close: () => void
  rewrite: () => void; humanize: () => void; config: Config; profileId: string | null
}) {
  const [syn, setSyn] = useState<Synonyms>()
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [phrase, setPhrase] = useState('')
  const [loaded, setLoaded] = useState(false)
  const controller = useRef<AbortController | null>(null)
  const pop = useRef<HTMLDivElement>(null)

  useEffect(() => {
    function outside(e: Event) { if (!pop.current?.contains(e.target as Node)) close() }
    function escape(e: KeyboardEvent) { if (e.key === 'Escape') close() }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [close])

  useEffect(() => {
    const abort = new AbortController()
    if (word.length <= 120)
      api<Synonyms>('thesaurus?q=' + encodeURIComponent(word), undefined, abort.signal)
        .then(setSyn).catch(err => { if (!abort.signal.aborted) setError(errorText(err)) })
    return () => { abort.abort(); controller.current?.abort() }
  }, [word])

  async function alternative() {
    const abort = new AbortController()
    controller.current = abort
    setError(''); setLoading(true); setPhrase(''); setLoaded(false)
    const { provider, model, port } = config
    try {
      await stream('paraphrase/stream', {
        provider, model, port, style: 'concise', text: word, phrase: true, profile_id: profileId,
      }, abort.signal, ev => {
        if (ev.type === 'token') setPhrase(s => s + ev.text)
        if (ev.type === 'done') setLoaded(true)
      })
    } catch (err) { if (!abort.signal.aborted) setError(errorText(err)) }
    finally { setLoading(false) }
  }
  const width = Math.min(370, innerWidth - 24)
  const above = innerHeight - selection.y < 350 && selection.y > innerHeight / 2
  const style = {
    width,
    left: Math.min(innerWidth - width - 12, Math.max(12, selection.x - width / 2)),
    ...(above ? { bottom: innerHeight - selection.y + 16 } : { top: selection.y + 16 }),
    maxHeight: Math.min(400, (above ? selection.y : innerHeight - selection.y) - 28),
  }
  const matchCase = (s: string) => word === word.toUpperCase() && word.length > 1 ? s.toUpperCase()
    : /^[A-Z]/.test(word) ? s.charAt(0).toUpperCase() + s.slice(1) : s
  // Show any proposed change to the preceding article on the button itself.
  const article = preceding.match(/\b(an?)([ \t]+)$/i)
  function contextual(w: string) {
    const value = matchCase(w)
    if (!article || !/^[a-z]/i.test(w) || /^(?:h|u|eu|one|[A-Z]{2})/.test(w)) return { value, extra: 0 }
    let next = /^[aeio]/i.test(w) ? 'an' : 'a'
    if (next === article[1].toLowerCase()) return { value, extra: 0 }
    if (article[1].charAt(0) === 'A') next = next.charAt(0).toUpperCase() + next.slice(1)
    return { value: next + article[2] + value, extra: article[0].length }
  }
  return <div role="dialog" aria-label="Thesaurus" ref={pop} className="thesaurus" style={style}>
    <div className="flex items-center gap-2">
      <BookOpen /><strong className="truncate">{word}</strong>
      <IconButton className="ml-auto" label="Close thesaurus" icon={X} onClick={close} />
    </div>
    {word.length <= 120 && <>
      {!syn && !error && <Busy label="Finding synonyms" />}
      {syn?.groups.map((group, i) => <div key={i} className="synonyms">
        <div className="eyebrow">{group.pos} · {group.tone}</div>
        <div className="flex flex-wrap gap-1">
          {group.words.map(({ word: w, overused }, j) => {
            const { value, extra } = contextual(w)
            return <button className="pill" key={j} onClick={() => swap(value, extra)}>
              {value}{overused && <small>AI-overused</small>}
            </button>
          })}
        </div>
      </div>)}
      {syn && !syn.groups.length && <p className="muted small">No exact entry in the local dictionary.</p>}
      {syn && syn.groups.length > 0 && <p className="micro muted">{syn.source} · Check the meaning in context.</p>}
      {/\s/.test(word) && <>
        <button className="text-btn" disabled={loading} onClick={alternative}>
          {loading ? <LoaderCircle className="animate-spin" /> : <RefreshCw />}Suggest another phrase
        </button>
        {phrase && <button className="pill phrase" disabled={!loaded} onClick={() => swap(phrase.trim())}>{phrase}</button>}
      </>}
      {error && <p className="notice error">{error}</p>}
    </>}
    <div className="flex flex-wrap gap-2">
      <button className="btn secondary flex-1" onClick={humanize}><Sparkles />Open Humanize</button>
      <button className="btn secondary flex-1" onClick={rewrite}><WandSparkles />Paraphrase selection</button>
    </div>
  </div>
}

const Mirror = memo(function Mirror({ text, lines, selected, highlights, mirrorRef, zoom, preview }: {
  text: string; lines?: Line[]; selected: number | null; highlights: boolean
  mirrorRef: RefObject<HTMLDivElement | null>; zoom: number; preview: Span | null
}) {
  let cursor = 0
  function segment(start: number, end: number) {
    if (!preview || preview.start >= end || preview.end <= start) return text.slice(start, end)
    const a = Math.max(start, preview.start), b = Math.min(end, preview.end)
    return <>{text.slice(start, a)}<span className="target">{text.slice(a, b)}</span>{text.slice(b, end)}</>
  }
  return <div ref={mirrorRef} className="manuscript mirror" style={{ fontSize: zoom }} aria-hidden>
    {lines?.map((line, i) => {
      const gap = segment(cursor, line.start)
      cursor = line.end
      const css = ['highlight', line.excluded ? 'excluded' : tone(line.band), highlights && 'paint',
        highlights && line.short && 'low', selected === i && 'current'].filter(Boolean).join(' ')
      const confidence = Math.min(1, Math.abs(line.score - .5) * 2)
      const wash = line.excluded ? .22 : line.short ? .23 + .48 * confidence : .72
      return <span key={i}>{gap}<span data-line={i} className={css}
        style={{ '--wash': Math.round(wash * 100) + '%' } as React.CSSProperties}>
        {segment(line.start, line.end)}</span></span>
    })}
    {segment(cursor, text.length)}{'\u200b'}
  </div>
})

export function Editor(props: {
  doc: Doc; setTitle: (val: string) => void; edit: (text: string, rescan?: boolean) => void
  isDirty: boolean; openDocument: (file?: File) => void; save: () => void
  scan: () => void; cancel: () => void; scanning: boolean; report: Report | null
  history: (dir: number) => void; canUndo: boolean; canRedo: boolean
  inspect: (i: number, focus?: boolean) => void; viewLine: () => void; active: number | null
  selection: Selection | null; select: (sel: Selection | null) => void
  replace: (span: Span, value: string) => void; paraphrase: () => void; humanize: () => void
  editor: RefObject<HTMLTextAreaElement | null>; profileId: string | null
  config: Config; notify: Notify; context: () => void; hasContext: boolean
  preview: Span | null; example: () => void
}) {
  const { doc, edit, report, selection, select, editor, notify, scanning, active, preview } = props
  const mirror = useRef<HTMLDivElement>(null)
  const upload = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const [highlights, setHighlights] = useState(true)
  const [zoom, setZoom] = useState(19)
  const [overflow, setOverflow] = useState(false)
  const [hover, setHover] = useState<{ x: number; y: number; index: number } | null>(null)
  const lines = report?.lines
  const words = report?.words ?? count(doc.text)
  const characters = Array.from(doc.text).length
  const over = characters > LIMIT
  const close = () => { if (selection?.show) select({ ...selection, show: false }) }
  const sync = () => {
    const el = editor.current
    if (!mirror.current || !el) return
    mirror.current.scrollTop = el.scrollTop
    setOverflow(el.scrollTop + el.clientHeight + 5 < el.scrollHeight)
  }
  useLayoutEffect(() => {
    sync()
    const el = editor.current!
    const watcher = new ResizeObserver(sync)
    watcher.observe(el)
    document.fonts.ready.then(sync)
    return () => watcher.disconnect()
  }, [editor, doc.text, zoom, lines])
  useEffect(() => {
    if (!selection?.show) return
    const dismiss = () => select({ ...selection, show: false })
    window.addEventListener('resize', dismiss)
    window.addEventListener('scroll', dismiss)
    return () => { window.removeEventListener('resize', dismiss); window.removeEventListener('scroll', dismiss) }
  }, [selection, select])
  function selectWords(x?: number, y?: number) {
    const el = editor.current!
    let { selectionStart: start, selectionEnd: end } = el
    if (start !== end) {
      while (start < end && /\s/.test(doc.text[start])) start++
      while (end > start && /\s/.test(doc.text[end - 1])) end--
      if (start !== end) {
        const box = el.getBoundingClientRect()
        select({ start, end, x: x ?? (box.left + box.width / 2), y: y ?? (box.top + 70), show: true })
        return
      }
    }
    select(null)
    if (x && lines) {
      const i = lines.findIndex(line => start >= line.start && start <= line.end)
      if (i >= 0) props.inspect(i, false)
    }
  }
  function overLine(x: number, y: number) {
    if (!lines?.length || !highlights || selection?.show || !mirror.current) return
    // Use the mirrored text boxes, so hovering does not change the caret or selection.
    const spans = mirror.current.querySelectorAll<HTMLElement>('[data-line]')
    let lo = 0, hi = spans.length - 1
    while (lo <= hi) {
      const mid = Math.floor((lo + hi) / 2), span = spans[mid]
      const rects = Array.from(span.getClientRects())
      if (!rects.length) break
      if (rects.some(r => x >= r.left && x <= r.right && y >= r.top && y <= r.bottom)) {
        setHover({ x, y, index: mid })
        return
      }
      const last = rects[rects.length - 1]
      if (y > last.bottom || (x > last.right && y >= last.top)) lo = mid + 1
      else hi = mid - 1
    }
    setHover(null)
  }
  const hovered = hover && lines?.[hover.index]
  const paste = async () => {
    try {
      const text = normal(await navigator.clipboard.readText())
      if (!text.trim()) return notify('Your clipboard has no text.', true)
      if (doc.example || !doc.text.trim()) edit(text)
      else {
        const el = editor.current!
        const start = el.selectionStart, end = el.selectionEnd
        edit(doc.text.slice(0, start) + text + doc.text.slice(end))
        requestAnimationFrame(() => { el.focus(); el.setSelectionRange(start + text.length, start + text.length) })
      }
    } catch { notify('Click in the document and use Ctrl or ⌘ + V to paste.', true) }
  }
  function drop(e: DragEvent) {
    if (!e.dataTransfer.files.length) return
    e.preventDefault(); setDragging(false); props.openDocument(e.dataTransfer.files[0])
  }
  return <section aria-label="Document" className="paper editor-card"
    onDragOver={e => { if (e.dataTransfer.types.includes('Files')) { e.preventDefault(); setDragging(true) } }}
    onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false) }}
    onDrop={drop}>
    <div className="document-head">
      <FileText className="doc-icon" />
      <input className="doc-name" aria-label="Document title" value={doc.title} maxLength={150}
        placeholder="Untitled document" onChange={e => props.setTitle(e.target.value)} />
      {doc.example && <span className="sample-tag" title="AI-written demonstration with different writing styles">Example</span>}
      <button className="btn text new" onClick={() => props.openDocument()}><FilePlus2 />New</button>
      <button className="btn secondary save" disabled={!doc.text.trim() || over} title="Save to local history (Ctrl+S)" onClick={props.save}>
        {props.isDirty || doc.example ? <Save /> : <Check />}<span>{props.isDirty || doc.example ? 'Save' : 'Saved'}</span>
      </button>
    </div>
    <div className="toolbar">
      <IconButton icon={Undo2} label="Undo (Ctrl+Z)" disabled={!props.canUndo} onClick={() => props.history(-1)} />
      <IconButton icon={Redo2} label="Redo (Ctrl+Y)" disabled={!props.canRedo} onClick={() => props.history(1)} />
      <i className="divider" />
      <button className="btn text" title="Paste text" aria-label="Paste text" onClick={paste}><ClipboardPaste /><span>Paste</span></button>
      <button className="btn text" title="Import file" aria-label="Import file" onClick={() => upload.current?.click()}><Upload /><span>Import</span></button>
      <input ref={upload} type="file" aria-label="Upload document" accept={ACCEPT} hidden onChange={e => {
        const file = e.target.files?.[0]; if (file) props.openDocument(file); e.target.value = ''
      }} />
      <IconButton icon={Copy} label="Copy document" disabled={!doc.text} onClick={() =>
        navigator.clipboard.writeText(doc.text).then(() => notify('Document copied.')).catch(() => notify('Select the text and use Ctrl or ⌘ + C.', true))} />
      <div className="zoom flex items-center"><i className="divider" />
        <IconButton icon={ZoomOut} label="Decrease font size" disabled={zoom <= 15} onClick={() => setZoom(zoom - 2)} />
        <IconButton icon={ZoomIn} label="Increase font size" disabled={zoom >= 27} onClick={() => setZoom(zoom + 2)} />
      </div>
      <div className="highlight-toggle ml-auto flex items-center gap-2">
        <Highlighter /><span className="toggle-label">Highlights</span>
        <Toggle label="Show highlights" value={highlights} change={setHighlights} />
      </div>
    </div>
    <div className={'writing-area' + (overflow ? ' continues' : '')}>
      <Mirror text={doc.text} lines={lines} selected={active} highlights={highlights} mirrorRef={mirror} zoom={zoom} preview={preview} />
      <textarea ref={editor} className="manuscript" style={{ fontSize: zoom }} value={doc.text} spellCheck={false}
        autoComplete="off" autoCapitalize="off" autoCorrect="off" aria-label="Document text"
        placeholder="Type or paste your writing here…"
        onChange={e => edit(e.currentTarget.value)}
        onPaste={e => {
          if (!doc.example || selection) return
          const text = normal(e.clipboardData.getData('text/plain'))
          if (text) { e.preventDefault(); edit(text) }
        }}
        onScroll={() => { sync(); close(); setHover(null) }}
        onMouseMove={e => { if (!e.buttons) overLine(e.clientX, e.clientY) }}
        onMouseDown={() => setHover(null)} onMouseLeave={() => setHover(null)}
        onMouseUp={e => selectWords(e.clientX, e.clientY)}
        onKeyUp={e => {
          if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a') selectWords()
          else if (/^(?:Arrow|Home|End|PageUp|PageDown)/.test(e.key)) e.shiftKey ? selectWords() : select(null)
        }}
        onKeyDown={e => { if (e.key === 'Escape') select(null) }}
        onTouchEnd={() => requestAnimationFrame(() => selectWords())}
      />
      {!doc.text && <div className="blank-links">
        <button className="btn secondary" onClick={paste}><ClipboardPaste />Paste text</button>
        <button className="btn secondary" onClick={() => upload.current?.click()}><Upload />Import file</button>
        <button className="text-btn" onClick={props.example}>Try an example</button>
        <p className="small muted">Drop a .txt, .md, .docx or .pdf file here.</p>
      </div>}
      {hover && hovered && !selection?.show && <div className="line-tooltip" style={{
        left: Math.max(8, Math.min(innerWidth - 285, hover.x - 48)), top: hover.y - 49,
      }}>{hovered.excluded ? 'Source match · Excluded' :
        'Line ' + (hover.index + 1) + ' · ' + signalPct(hovered.score) + ' signal · ' + hovered.confidence + ' confidence'}</div>}
    </div>
    {selection?.show && <Thesaurus key={selection.start + ':' + selection.end} selection={selection}
      word={doc.text.slice(selection.start, selection.end)} preceding={doc.text.slice(0, selection.start)}
      swap={(w, extra = 0) => props.replace({ ...selection, start: selection.start - extra }, w)}
      close={close} rewrite={() => { close(); props.paraphrase() }} humanize={() => { close(); props.humanize() }}
      config={props.config} profileId={props.profileId} />}
    {lines?.length && highlights ? <div className="legend">
      <span><i className="sage" />Human</span><span><i className="gold" />Light assist</span>
      <span><i className="orange" />Moderate</span><span><i className="coral" />AI-generated</span>
        {lines.some(line => line.band === 'Inconclusive') && <span><i className="neutral" />Uncertain</span>}
      <span><i className="under" />Short span</span>
    </div> : <div className="legend advice"><SpellCheck />Select a word for synonyms or a passage to paraphrase.</div>}
    <div className="editor-foot">
      <div className={'counts' + (over ? ' error-text' : '') + (active != null ? ' line-selected' : '')}>
        <span>{words.toLocaleString()} words</span><span>{characters.toLocaleString()}{over ? ' / 60,000' : ''} characters</span>
      </div>
      {active != null && lines?.[active] && <button className="text-btn view-line" onClick={props.viewLine}>
        Line {active + 1} · {lines[active].excluded ? 'Excluded' : signalPct(lines[active].score)} ↓
      </button>}
      <button className={'btn secondary context-button' + (props.hasContext ? ' active' : '')}
        aria-label="Scan context" title="Scan context" onClick={props.context}>{props.hasContext ? <SlidersHorizontal /> : <Plus />}<span>Context</span></button>
      <button className="btn primary analyze" disabled={!scanning && (!doc.text.trim() || over)}
        onClick={scanning ? props.cancel : props.scan} title={scanning ? 'Stop analysis' : 'Analyze text (Ctrl+Enter)'}>
        {scanning ? <><Square />Stop</> : <><ScanText />Analyze text</>}
      </button>
    </div>
    {dragging && <div className="drop-hint"><Upload />Drop to open in SpyGlass</div>}
  </section>
}
