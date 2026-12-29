import { useEffect, useMemo, useRef, useState } from 'react'
import { diffWordsWithSpace } from 'diff'
import {
  ArrowRight, Check, CircleCheck, ClipboardCopy, FileText, Focus, LoaderCircle,
  RefreshCw, Replace, SlidersHorizontal, Sparkles, Square, TextCursorInput, TriangleAlert, WandSparkles, X,
} from 'lucide-react'
import {
  api, count, errorText, signalPct, splice, stream, type Config, type Notify,
  type Options, type Profile, type Report, type Span, type Style, type Suggestion,
} from './api'
import { Busy, Disclosure, Empty, IconButton, Setting, Toggle } from './ui'

type Edits = { replace: (span: Span, value: string) => void; profile?: Profile; text: string }

function Delta({ text, context, profileId, suggestion }: {
  text: string; context: string; profileId?: string; suggestion: Suggestion
}) {
  const [scores, setScores] = useState<number[]>()
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const active = useRef<AbortController | null>(null)
  useEffect(() => {
    setScores(undefined); setLoading(false); setError('')
    return () => active.current?.abort()
  }, [text, context, profileId, suggestion])
  async function calculate() {
    if (suggestion.replacement == null) return
    const controller = new AbortController()
    active.current = controller
    setLoading(true)
    const scan = (value: string) => api<Report>('analyze',
      { text: value, context, profile_id: profileId, save: false, engines: [] }, controller.signal)
    try {
      const before = await scan(text)
      const after = await scan(splice(text, suggestion, suggestion.replacement))
      if (!controller.signal.aborted) setScores([before.score, after.score])
    } catch (err) { if (!controller.signal.aborted) setError(errorText(err)) }
    finally { if (!controller.signal.aborted) setLoading(false) }
  }
  if (scores) return <span className="small muted">Statistical signal {signalPct(scores[0], 1)} → {signalPct(scores[1], 1)}</span>
  if (error) return <span className="small error-text">{error}</span>
  return <button disabled={loading} className="text-btn" onClick={calculate}>
    {loading && <LoaderCircle className="animate-spin" />}Preview effect
  </button>
}

export function Humanize({ suggestions, pending, options, change, replace, highlight, profile, text, error, context }: Edits & {
  suggestions: Suggestion[]; pending: boolean; options: Options; change: (v: Options) => void
  highlight: (span: Span | null) => void; error: string; context: string
}) {
  const [dismissed, setDismissed] = useState<Suggestion[]>([])
  const [show, setShow] = useState(12)
  const visible = suggestions.filter(s => !dismissed.includes(s))
  const settings = [
    ['contractions', 'Casual contractions'],
    ['casual', 'Informal sentence openings'],
    ['relaxed', 'Relax punctuation'],
  ] as const
  return <div className="humanize">
    <div className="section">
      <div className="section-head"><h3>Humanize</h3><span className="muted small">{visible.length} suggestions</span></div>
      <p className="small muted">Edit for clarity and a natural rhythm. These style suggestions do not determine authorship.</p>
      {profile && <p className="small accent mt-2">Using voice and terms from {profile.name}.</p>}
    </div>
    <Disclosure title="Editing preferences" icon={SlidersHorizontal}>
      {settings.map(([key, label]) =>
        <Setting key={key} title={label}><Toggle label={label} value={options[key]}
          change={v => change({ ...options, [key]: v })} /></Setting>)}
      <Setting title="Spelling"><select aria-label="Spelling" value={options.region}
        onChange={e => change({ ...options, region: e.target.value as Options['region'] })}>
        <option value="keep">Follow text</option><option>US</option><option>UK</option>
      </select></Setting>
    </Disclosure>
    {pending ? <Busy label="Checking wording and rhythm" /> : error ? <p className="notice error">{error}</p> :
      !text.trim() ? <Empty icon={FileText} title="Add some writing"><p>Type, paste or import a document for editing advice.</p></Empty> :
        !visible.length ? <Empty icon={CircleCheck} title="No more suggestions"><p>These editing checks found nothing else to review.</p></Empty> :
          visible.slice(0, show).map((s, i) => <section key={i} className="suggestion" onMouseEnter={() => highlight(s)}
            onMouseLeave={() => highlight(null)}>
            <div className="section-head">
              <span className="eyebrow">{s.category}</span>
              <IconButton label="Dismiss suggestion" icon={X} onClick={() => { setDismissed([...dismissed, s]); highlight(null) }} />
            </div>
            <div className="inline-diff">
              {s.replacement == null ? <q>{s.original}</q> : <>
                <del>{s.original}</del><ArrowRight /><ins>{s.replacement || 'Remove'}</ins>
              </>}
            </div>
            <p>{s.reason}</p>
            <div className="flex flex-wrap items-center gap-3">
              {s.replacement != null && <button className="btn primary small" disabled={text.slice(s.start, s.end) !== s.original}
                onClick={() => replace(s, s.replacement!)}><Check />Apply</button>}
              <button className="text-btn" onClick={() => highlight(s)}><Focus />Locate</button>
              {s.replacement != null && <Delta text={text} context={context} profileId={profile?.id} suggestion={s} />}
            </div>
          </section>)}
    {show < visible.length && <button className="btn secondary m-4" onClick={() => setShow(show + 12)}>Show more suggestions</button>}
  </div>
}

const styles: Record<Style, string> = {
  creative: 'More vivid language and variety in sentence rhythm.',
  concise: 'Tighter wording and fewer repeated ideas.',
  technical: 'Direct statements and precise terminology.',
  academic: 'Careful claims in a formal scholarly register.',
  conversational: 'A more relaxed, spoken cadence with contractions.',
}
export const providerLabel = { ollama: 'Ollama', llamacpp: 'llama.cpp', rules: 'Rules', browser: 'Browser AI' }

function NumberCheck({ input, output }: { input: string; output: string }) {
  const values = (s: string) => s.match(/[+\-−]?\p{N}+(?:[.,:/]\p{N}+)*(?:[%‰])?/gu) ?? []
  const before = values(input), after = values(output)
  if (before.length === after.length && before.every((v, i) => v === after[i])) return null
  return <div role="alert" className="notice error number-warning">
    <strong className="flex items-center gap-2"><TriangleAlert />Numbers changed</strong>
    <p>Check the values, formatting and order before replacing.</p>
    <p><b>Original</b> {before.join(' · ') || 'None'}</p>
    <p><b>Rewrite</b> {after.join(' · ') || 'None'}</p>
  </div>
}

function Comparison({ before, after, finished }: { before: string; after: string; finished: boolean }) {
  const parts = useMemo(() => finished && before.length + after.length < 40_000
    ? diffWordsWithSpace(before, after, { maxEditLength: 1200, timeout: 150 }) : undefined,
  [before, after, finished])
  return <div className="comparison">
    <div className="eyebrow">Original</div><div className="eyebrow">Rewrite</div>
    <div>{parts ? parts.map((p, i) => p.added ? null : p.removed ? <del key={i}>{p.value}</del> : p.value) : before}</div>
    <div>{parts ? parts.map((p, i) => p.removed ? null : p.added ? <ins key={i}>{p.value}</ins> : p.value) : after}</div>
  </div>
}

export function Paraphrase({ text, replace, profile, selection, clearSelection, config, settings, notify,
  context, report, useRules }: Edits & {
  selection: Span | null; clearSelection: () => void; config: Config; settings: () => void
  notify: Notify; context: string; report: Report | null; useRules: () => void
}) {
  const [style, setStyle] = useState<Style>('concise')
  const [output, setOutput] = useState('')
  const [pending, setPending] = useState(false)
  const [finished, setFinished] = useState(false)
  const [error, setError] = useState('')
  const [comparing, setComparing] = useState(false)
  const [scores, setScores] = useState<number[]>()
  const [isCalibrated, setIsCalibrated] = useState(false)
  const abort = useRef<AbortController | null>(null)
  const span = selection ?? { start: 0, end: text.length }
  const input = text.slice(span.start, span.end)
  const { provider, model, port, engines } = config

  useEffect(() => {
    setError(''); setOutput(''); setScores(undefined); setPending(false); setComparing(false); setFinished(false)
    return () => abort.current?.abort()
  }, [text, span.start, span.end, style, config, profile?.id, profile?.version, context])

  function cancel() {
    abort.current?.abort()
    setPending(false); setComparing(false)
    if (!finished) setOutput('')
  }

  async function generate() {
    abort.current?.abort()
    const controller = new AbortController(), signal = controller.signal
    abort.current = controller
    setOutput(''); setError(''); setPending(true); setFinished(false); setComparing(false); setScores(undefined)
    const profile_id = profile?.id ?? null
    let candidate = ''
    try {
      await stream('paraphrase/stream', { text: input, provider, model, port, style, profile_id }, signal, ev => {
        if (ev.type === 'token') { candidate += ev.text; setOutput(candidate) }
      })
      if (signal.aborted) return
      if (!candidate.trim()) throw new Error('The local provider returned no text.')
      setFinished(true)
    } catch (err) {
      if (!signal.aborted) { setError(errorText(err)); setOutput('') }
      return
    } finally { if (!signal.aborted) setPending(false) }
    setComparing(true)
    const analyze = (value: string) => api<Report>('analyze', {
      text: value, save: false, context, engines, profile_id,
    }, signal)
    try {
      const before = report ?? await analyze(text)
      const after = await analyze(splice(text, span, candidate))
      if (!signal.aborted) { setScores([before.score, after.score]); setIsCalibrated(before.calibrated && after.calibrated) }
    } catch (err) { if (!signal.aborted) setError('Comparison unavailable. ' + errorText(err)) }
    finally { if (!signal.aborted) setComparing(false) }
  }

  return <div className="paraphrase">
    <section className="section">
      <div className="section-head"><h3>Paraphrase</h3>
        <button className="text-btn" onClick={settings}><SlidersHorizontal />{providerLabel[provider]}</button>
      </div>
      <div className="scope">
        {selection ? <TextCursorInput /> : <FileText />}
        {selection ? 'Selection' : 'Entire document'} · {count(input)} words
        {selection && <button className="text-btn ml-auto" onClick={clearSelection}>Use all</button>}
      </div>
      {selection && <blockquote className="neutral mt-2">{input}</blockquote>}
      <div className="styles flex flex-wrap gap-2">
        {(Object.keys(styles) as Style[]).map(key => <button key={key} aria-pressed={style === key}
          className="pill" onClick={() => setStyle(key)}>{key[0].toUpperCase() + key.slice(1)}</button>)}
      </div>
      <p className="muted small">{styles[style]}</p>
      {provider === 'rules' ? <p className="notice">Rules apply limited phrase edits. Some passages may stay unchanged.</p>
        : provider === 'browser' ? <p className="small muted mt-2">On-device rewrite using your browser’s built-in model.</p>
          : <p className="small muted mt-2">{model} · Local port {port}</p>}
      {profile && <p className="small accent mt-2">Using {profile.name} voice references.</p>}
      {!output && !pending && <button className="btn primary w-full mt-4" disabled={!input.trim()} onClick={generate}>
        <WandSparkles />Paraphrase {selection ? 'selection' : 'text'}
      </button>}
      {pending && <button className="btn secondary w-full mt-4" onClick={cancel}><Square />Stop rewrite</button>}
      {error && <div className="notice error" role="alert">
        <p>{error}</p>
        {!finished && <div className="flex items-center gap-3 mt-2">
          <button className="text-btn" onClick={settings}>Open settings</button>
          {provider !== 'rules' && <button className="text-btn" onClick={useRules}>Use limited rules</button>}
        </div>}
      </div>}
    </section>
    {pending && !output && <Busy label="Waiting for the local model" />}
    {output ? <section className="section">
      <div className="section-head"><h3>Review changes</h3>
        {finished && <button className="text-btn" onClick={generate}><RefreshCw />Re-roll</button>}
      </div>
      <Comparison before={input} after={output} finished={finished} />
      {comparing && <div className="scope"><LoaderCircle className="animate-spin" />Re-scanning rewrite
        <button className="text-btn ml-auto" onClick={cancel}>Stop</button></div>}
      {scores && <div className="scope">
        {isCalibrated ? 'Document signal' : 'Uncalibrated signal'} <b>{signalPct(scores[0])}</b><ArrowRight /><b>{signalPct(scores[1])}</b>
      </div>}
      {finished && <><NumberCheck input={input} output={output} />
        <p className="small muted my-3">{input === output ? 'No changes were made.' :
        'Check names, numbers, citations and meaning before accepting.'}</p>
        <div className="flex gap-2">
          <button className="btn primary" disabled={input === output} onClick={() => replace(span, output)}><Replace />Replace</button>
          <button className="btn secondary" onClick={() => navigator.clipboard.writeText(output)
            .then(() => notify('Rewrite copied.')).catch(() => notify('Clipboard access unavailable.', true))}><ClipboardCopy />Copy</button>
        </div></>}
    </section> : !pending && !error && <Empty icon={Sparkles} title="Review before replacing">
      <p>Your original and rewrite will appear side by side with a new scan of the edited document.</p>
    </Empty>}
  </div>
}
