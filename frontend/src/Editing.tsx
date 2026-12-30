import { useEffect, useMemo, useRef, useState } from 'react'
import { diffWordsWithSpace } from 'diff'
import {
  ArrowRight, Check, CircleCheck, ClipboardCopy, FileText, Focus, LoaderCircle,
  RefreshCw, Replace, SlidersHorizontal, Sparkles, Square, TextCursorInput, TriangleAlert, WandSparkles, X,
} from 'lucide-react'
import {
  api, count, errorText, signalPct, splice, stream, standalone, type Config, type Notify,
  type Options, type Profile, type Report, type Span, type Style, type Suggestion,
} from './api'
import { compare, numbers, preservationIssues, targets, type ComparisonScore } from './local/editingEvidence'
import { Busy, Disclosure, Empty, IconButton, Setting, Toggle } from './ui'
import './editing.css'

type Edits = { replace: (span: Span, value: string) => void; profile?: Profile; text: string }
type Measured = ComparisonScore | string
type HumanizeProps = Edits & {
  suggestions: Suggestion[]; pending: boolean; options: Options; change: (v: Options) => void
  highlight: (span: Span | null) => void; error: string; context: string
  selection: Span | null; clearSelection: () => void; config: Config; report: Report | null
  replaceSelection: (span: Span, value: string) => void
}

function Delta({ result, rewrite = false }: { result?: Measured; rewrite?: boolean }) {
  if (!result) return <span className="delta-pending small muted"><LoaderCircle className="animate-spin" />Checking edit</span>
  if (typeof result === 'string') return <p className="small error-text">{result}</p>
  const difference = 100 * (result.after - result.before)
  const label = difference === 0 ? 'No change' : (difference > 0 ? '+' : '−') +
    (Math.abs(difference) < .005 ? '<0.01' : Math.abs(difference).toFixed(2)) + ' pp'
  return <div className="edit-delta" data-testid={rewrite ? 'rewrite-delta' : 'edit-delta'}
    data-before={result.before} data-after={result.after} data-change={difference}
    title={'Before ' + (result.before * 100).toFixed(4) + '%, after ' + (result.after * 100).toFixed(4) + '%. The change is in percentage points.'}>
    <span>{result.calibrated ? 'AI involvement' : 'AI involvement · estimate'}</span>
    <b>{signalPct(result.before, 2)}</b><ArrowRight aria-label="after" /><b>{signalPct(result.after, 2)}</b>
    <strong>{label}</strong>
  </div>
}

function useMeasurements(props: HumanizeProps, show: number, dismissed: string[], extra: boolean) {
  const { text, context, report, config, suggestions, pending, selection, profile } = props
  const [baseline, setBaseline] = useState<Report | null>(report)
  const [error, setError] = useState('')
  const [results, setResults] = useState<Map<string, Measured>>(new Map())
  const scope = useMemo(() => selection && { start: selection.start, end: selection.end }, [selection?.start, selection?.end])
  const scan = useMemo(() => (value: string, signal: AbortSignal) => api<Report>('analyze',
    { text: value, save: false, context, engines: config.engines, profile_id: profile?.id ?? null }, signal),
  [context, profile?.id, profile?.version, config.engines])
  useEffect(() => {
    const controller = new AbortController(), { signal } = controller
    setError('')
    setBaseline(report)
    if (!report && text.trim() && !pending && suggestions.length) {
      scan(text, signal).then(value => { if (!signal.aborted) setBaseline(value) })
        .catch(err => { if (!signal.aborted) setError(errorText(err)) })
    }
    return () => controller.abort()
  }, [report, text, pending, scan, suggestions])
  const ranked = useMemo(() => baseline && !pending ? targets(text, baseline, suggestions, scope) : [],
    [text, baseline, pending, suggestions, scope])
  const flagged = ranked.filter(s => s.flagged).length
  const visible = useMemo(() => ranked.filter(s => (s.flagged || extra || !flagged) && !dismissed.includes(s.key)),
    [ranked, extra, dismissed, flagged])
  // One baseline per text/profile. Share it across all visible candidates.
  // Keep only numeric results, and stop scheduling work on any stale selection.
  const cache = useMemo(() => new Map<string, Measured>(), [text, scan, baseline, suggestions])
  useEffect(() => {
    const controller = new AbortController(), { signal } = controller
    setResults(new Map(cache))
    if (!baseline || pending) return
    const before = baseline
    const jobs = visible.slice(0, show).filter(({ edit, key }) => edit.replacement !== null && !cache.has(key))
    const batch = config.engines.length || text.length > 6000 ? 1 : 2
    async function measure() {
      for (let i = 0; i < jobs.length && !signal.aborted; i += batch) {
        await Promise.all(jobs.slice(i, i + batch).map(async ({ edit, key }) => {
          try {
            const after = await scan(splice(text, edit, edit.replacement!), signal)
            if (!signal.aborted) cache.set(key, compare(before, after))
          } catch (err) { if (!signal.aborted) cache.set(key, 'Preview unavailable. ' + errorText(err)) }
        }))
        if (!signal.aborted) setResults(new Map(cache))
      }
    }
    const start = setTimeout(measure, 30)
    return () => { clearTimeout(start); controller.abort() }
  }, [baseline, pending, scan, config.engines, cache, visible, show, text])
  // Prefer an edit with a measured drop among equally relevant suggestions.
  // Keep the order stable while the visible batch is being measured.
  const batch=visible.slice(0,show)
  const ready=batch.every(s=>s.edit.replacement===null || results.has(s.key))
  const reduced=(key:string)=>{
    const m=results.get(key)
    return Number(m && typeof m!=='string' && m.before-m.after>=.0001 || false)
  }
  if(ready) batch.sort((a,b)=>Number(b.flagged)-Number(a.flagged) || reduced(b.key)-reduced(a.key))
  return { baseline, visible:batch.concat(visible.slice(show)), results, error, flagged, all: ranked.length, ready }
}

type Applied = { before: string; after: string; document: string; original: string; start: number; scope: string; baseline: Report }

function SelectionAction({ selection, text, clearSelection, replaceSelection, config, profile, context, options, report }: HumanizeProps) {
  const [applied, setApplied] = useState<Applied>()
  const [error, setError] = useState('')
  const [running, setRunning] = useState(false)
  const controller = useRef<AbortController | null>(null)
  const start = selection?.start, end = selection?.end
  const scope = JSON.stringify([context, profile?.id, profile?.version, config.engines])
  const input = selection && selection.end <= text.length && selection.start >= 0
    ? text.slice(selection.start, selection.end) : ''
  const active = applied?.document === text && applied.start === start && input === applied.after && scope === applied.scope
    ? applied : null
  useEffect(() => {
    setError(''); setRunning(false)
    return () => controller.current?.abort()
  }, [text, start, end, scope, config, options])
  if (!selection || !input.trim()) return null
  const cancel = () => { controller.current?.abort(); setRunning(false) }
  async function humanize() {
    if (!selection || !input.trim() || running || text.slice(selection.start, selection.end) !== input) return
    controller.current?.abort()
    const job = new AbortController()
    controller.current = job
    setRunning(true); setError('')
    try {
      const { model, port, provider } = config
      let result = ''
      await stream('paraphrase/stream', {
        text: input.trim(), model, provider, port, profile_id: profile?.id ?? null,
        ...(standalone && provider === 'rules' ? { humanize: true, options } : {}),
        style: options.contractions ? 'conversational' : 'concise', phrase: count(input) < 7,
      }, job.signal, ev => { if (ev.type === 'token') result += ev.text })
      if (job.signal.aborted) return
      result = result.trim().replace(/\r\n?/g, '\n')
      if (!result || result === input.trim()) throw Error('No safe change found. Try selecting a complete sentence or choose another local model.')
      const issues = preservationIssues(input, result)
      if (issues.length) throw Error(issues.join(' ') + ' Original kept. Review the rewrite in Paraphrase.')
      if (/^\s*(?:here(?:’s|'s| is) (?:a|the|your) (?:rewrite|revised)|rewritten text:|<think>|\x60\x60\x60)/i.test(result)) {
        throw Error('The provider added commentary. Review it in Paraphrase before replacing.')
      }
      const replacement = input.slice(0, input.indexOf(input.trim())) + result + input.slice(input.trimEnd().length)
      const next = splice(text, selection, replacement)
      if (Array.from(next).length > 60000) throw Error('This edit exceeds the scan limit. Select a shorter passage.')
      const article = text.slice(Math.max(0, selection.start - 20), selection.start).match(/\ban?\s+$/i)
      if (article && /^[aeiou]/i.test(input.trim()) !== /^[aeiou]/i.test(result)) {
        throw Error('Include the preceding article in your selection so the wording stays grammatical.')
      }
      const baseline = report ?? await api<Report>('analyze',
        { text, profile_id: profile?.id ?? null, context, save: false, engines: config.engines }, job.signal)
      if (job.signal.aborted) return
      setApplied({ before: input, after: replacement, document: next, original: text, start: selection.start, scope, baseline })
      replaceSelection(selection, replacement)
    } catch (err) { if (!job.signal.aborted) setError(errorText(err)) }
    finally { if (!job.signal.aborted) setRunning(false) }
  }
  return <div className="selection-edit" data-testid="humanize-scope">
    <div className="section-head">
      <b>Selection · {count(input)} words</b>
      <button className="text-btn" onClick={clearSelection}>Use all</button>
    </div>
    <blockquote>{input}</blockquote>
    <div className="small muted">Only your selection will change. {providerLabel[config.provider]} · {options.contractions ? 'Conversational' : 'Concise'}</div>
    {running ? <button className="btn secondary w-full" onClick={cancel}><Square />Stop rewrite</button> :
      <button data-testid="humanize-selection" className="btn primary w-full" onClick={humanize}><WandSparkles />Humanize selection</button>}
    {active && <div role="status" className="small">
      <div className="section-head">
        <span>Selection replaced{report ? ' and re-scanned' : ' · re-scanning'}</span>
        <button className="text-btn" onClick={() => {
          if (splice(text, selection, active.before) === active.original) {
            setApplied(undefined); replaceSelection(selection, active.before)
          }
        }}>Undo edit</button>
      </div>
      {report && <Delta result={compare(active.baseline, report)} rewrite />}
      <details><summary>Compare versions</summary><Comparison before={active.before} after={input} finished /></details>
    </div>}
    {error && <p role="alert" className="notice error">{error}</p>}
  </div>
}

export function Humanize(props: HumanizeProps) {
  const { suggestions, pending, options, change, replace, highlight, profile, text, error, selection, replaceSelection } = props
  const [dismissed, setDismissed] = useState<string[]>([])
  const [show, setShow] = useState(12)
  const [extra, setExtra] = useState(false)
  useEffect(() => { setDismissed([]); setShow(12); setExtra(false) }, [suggestions, selection?.start, selection?.end])
  const measured = useMeasurements(props, show, dismissed, extra)
  const { visible, results, flagged, all } = measured
  const failure = error || measured.error
  const settings = [
    ['contractions', 'Casual contractions'],
    ['casual', 'Informal sentence openings'],
    ['relaxed', 'Relax punctuation'],
  ] as const
  function apply(edit: Suggestion) {
    if (edit.replacement === null || text.slice(edit.start, edit.end) !== edit.original) return
    highlight(null)
    if (selection) {
      if (edit.start < selection.start || edit.end > selection.end) return
      const replacement = text.slice(selection.start, edit.start) + edit.replacement + text.slice(edit.end, selection.end)
      replaceSelection(selection, replacement)
    } else replace(edit, edit.replacement)
  }
  return <div className="humanize">
    <div className="section">
      <div className="section-head"><h3>Humanize</h3><span className="muted small">{visible.length} suggestions</span></div>
      <SelectionAction {...props} />
      <p className="small muted">{flagged ? 'Flagged lines first.' : 'Review clarity, structure and rhythm.'} Each preview measures one change in the full document. Edits that reduce the estimate appear first within each group. Changes are in percentage points (pp).</p>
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
    {failure ? <p className="notice error">{failure}</p> :
      pending || (!measured.baseline && suggestions.length > 0) ? <Busy label="Checking wording and line signals" /> :
      !text.trim() ? <Empty icon={FileText} title="Add some writing"><p>Type, paste or import a document for editing advice.</p></Empty> :
      !visible.length ? <Empty icon={CircleCheck} title="No more suggestions"><p>{selection ? 'No other edits fit entirely inside this selection.' : 'These editing checks found nothing else to review.'}</p></Empty> :
        visible.slice(0, show).map(({ edit: s, line, reason, key, flagged }) =>
          <section key={key} className="suggestion" onMouseEnter={() => highlight(s)}
            onMouseLeave={() => highlight(null)} data-line={line.index + 1}>
            <div className="section-head">
              <span className="eyebrow">{s.category} · Line {line.index + 1}</span>
              <IconButton label="Dismiss suggestion" icon={X} onClick={() => { setDismissed([...dismissed, key]); highlight(null) }} />
            </div>
            <div className="inline-diff">
              {s.replacement === null ? <q>{s.original}</q> : <>
                <del>{s.original}</del><ArrowRight /><ins>{s.replacement || 'Remove'}</ins>
              </>}
            </div>
            <p>{s.reason}</p>
            <div className="edit-evidence small">
              <b>{flagged ? 'Line signal' : 'Copyedit · line signal'} {signalPct(line.score, 1)}</b>{line.short && ' · Short span'}
              <div>{reason}</div>
            </div>
            {s.replacement !== null && <Delta result={measured.ready ? results.get(key) : undefined} />}
            <div className="flex flex-wrap items-center gap-3">
              {s.replacement !== null && <button className="btn primary small" disabled={text.slice(s.start, s.end) !== s.original}
                onClick={() => apply(s)}><Check />Apply</button>}
              <button className="text-btn" onClick={() => highlight(s)}><Focus />Locate</button>
            </div>
          </section>)}
    {show < visible.length && <button className="btn secondary m-4" onClick={() => setShow(show + 12)}>Show more suggestions</button>}
    {flagged > 0 && flagged < all && <button className="text-btn m-4" onClick={() => setExtra(!extra)}>
      {extra ? 'Hide other copyedits' : 'Show ' + (all - flagged) + ' other copyedits'}</button>}
  </div>
}

const styles: Record<Style, string> = {
  creative: 'More vivid language and variety in sentence rhythm.',
  concise: 'Tighter wording and fewer repeated ideas.',
  technical: 'Direct statements and precise terminology.',
  academic: 'Careful claims in a formal scholarly register.',
  conversational: 'A more relaxed, spoken cadence with contractions.',
}
export const providerLabel = { ollama: 'Ollama', llamacpp: 'llama.cpp', rules: 'Rules', browser: 'Browser AI', webllm: 'WebGPU' }

function PreservationCheck({ input, output }: { input: string; output: string }) {
  const issues = preservationIssues(input, output)
  if (!issues.length) return null
  const changedNumbers=issues.some(s=>s.startsWith('Numbers '))
  return <div role="alert" className="notice error number-warning">
    <strong className="flex items-center gap-2"><TriangleAlert />{changedNumbers?'Numbers changed':'Review changes carefully'}</strong>
    {changedNumbers && <>
      <p><b>Original</b> {numbers(input).join(' · ') || 'None'}</p>
      <p><b>Rewrite</b> {numbers(output).join(' · ') || 'None'}</p>
    </>}
    {issues.map(s => <p key={s}>{s}</p>)}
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
  const [scores, setScores] = useState<ComparisonScore>()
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
      await stream('paraphrase/stream', { text: input, provider, model, port, style, profile_id,
        ...(standalone && !selection ? {context,whole:true} : {}), phrase: count(input)<7 }, signal, ev => {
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
      if (!signal.aborted) setScores(compare(before, after))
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
      {provider === 'rules' ? <p className="notice">Offline rules adjust openings, clauses and wording. {standalone && !selection && text.length<=6000 && 'If needed, SpyGlass compares narrower revisions. '}Check the meaning even if the score falls. Some passages stay unchanged.</p>
        : provider === 'browser' ? <p className="small muted mt-2">On-device rewrite using your browser’s built-in model.</p>
          : provider === 'webllm' ? <p className="small muted mt-2">On-device rewrite using the downloaded WebGPU model.</p>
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
      {scores && <><p className="small muted mb-2">Full document · change in percentage points</p><Delta result={scores} rewrite /></>}
      {finished && <><PreservationCheck input={input} output={output} />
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
