import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { diffWordsWithSpace } from 'diff'
import {
  ArrowRight, Check, CircleCheck, ClipboardCopy, FileText, Focus, LoaderCircle,
  RefreshCw, Replace, SlidersHorizontal, Sparkles, Square, TextCursorInput, TriangleAlert, WandSparkles, X,
} from 'lucide-react'
import {
  api, count, errorText, signalPct, splice, stream, standalone, type Config, type Notify,
  type Options, type Profile, type Report, type Span, type Style, type Suggestion,
} from './api'
import { compare, distinctRewrites, flaggedLines, numbers, preservationIssues, revisionIssues, targets, type ComparisonScore } from './local/editingEvidence'
import { focusedRules } from './local/editing'
import { discover, ports, type Desktop } from './local/desktopAI'
import { getPaired, subscribePaired } from './local/paired'
import { Busy, Disclosure, Empty, IconButton, Setting, Toggle } from './ui'
import './editing.css'

type Edits = { replace: (span: Span, value: string) => void; profile?: Profile; text: string }
type Measured = (ComparisonScore & { issues?: string[] }) | string
const blockedEdit = (result?: Measured) => typeof result === 'string' || Boolean(result?.issues?.length)
type HumanizeProps = Edits & {
  suggestions: Suggestion[]; pending: boolean; options: Options; change: (v: Options) => void
  highlight: (span: Span | null) => void; error: string; context: string
  selection: Span | null; clearSelection: () => void; config: Config; report: Report | null
  replaceSelection: (span: Span, value: string) => void
}

// Remount the editing state on a detector or calibration change. Aborting
// old requests also prevents a late reply from overwriting the new preview.
function useEditingDetector(report: Report | null) {
  const { ready, enabled, busy, choice } = useSyncExternalStore(subscribePaired, getPaired)
  const paired = standalone && ready && enabled && !busy
  const key = paired ? 'paired-' + choice : busy ? 'installing' : 'instant'
  const compatible = report?.paired ? paired && report.paired.choice === choice :
    !paired || report?.engines[0]?.score == null
  return { key, paired, report: compatible ? report : null }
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
    <span>{result.signalOnly ? 'Raw signal · involvement unavailable' : result.review ? 'Aggressive review score' : result.calibrated ? 'AI involvement' : 'AI involvement · estimate'}</span>
    <b>{signalPct(result.before, 2)}</b><ArrowRight aria-label="after" /><b>{signalPct(result.after, 2)}</b>
    <strong>{label}</strong>
    {!!result.issues?.length && <p role="alert" className="small error-text">Edit blocked. {result.issues.join(' ')}</p>}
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
    if (!report && text.trim() && !pending) {
      scan(text, signal).then(value => { if (!signal.aborted) setBaseline(value) })
        .catch(err => { if (!signal.aborted) setError(errorText(err)) })
    }
    return () => controller.abort()
  }, [report, text, pending, scan, suggestions])
  const ranked = useMemo(() => {
    if (!baseline || pending) return []
    const extra = scope || config.provider !== 'rules' ? [] :
      focusedRules(flaggedLines(text, baseline), props.options, profile?.whitelist)
    const unique = new Set<string>()
    return targets(text, baseline, [...extra, ...suggestions], scope).filter(({ key }) => {
      if (unique.has(key)) return false
      unique.add(key)
      return true
    })
  }, [text, baseline, pending, suggestions, scope, config.provider, props.options, profile])
  // A flagged tip without a proposed replacement should not hide all the
  // actionable copyedits on other lines.
  const flagged = ranked.some(s => s.flagged && s.edit.replacement !== null)
    ? ranked.filter(s => s.flagged).length : 0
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
    const batch = before.paired || config.engines.length || text.length > 6000 ? 1 : 2
    async function measure() {
      for (let i = 0; i < jobs.length && !signal.aborted; i += batch) {
        await Promise.all(jobs.slice(i, i + batch).map(async ({ edit, key }) => {
          try {
            const next = splice(text, edit, edit.replacement!)
            const issues = preservationIssues(text, next, profile?.whitelist)
            const after = await scan(next, signal)
            if (!signal.aborted) cache.set(key, { ...compare(before, after), issues })
          } catch (err) { if (!signal.aborted) cache.set(key, 'Preview unavailable. ' + errorText(err)) }
        }))
        if (!signal.aborted) setResults(new Map(cache))
      }
    }
    const start = setTimeout(measure, 30)
    return () => { clearTimeout(start); controller.abort() }
  }, [baseline, pending, scan, config.engines, cache, visible, show, text, profile])
  // Prefer an edit with a measured drop among equally relevant suggestions.
  // Keep the order stable while the visible batch is being measured.
  const batch=visible.slice(0,show)
  const incremental = Boolean(baseline?.paired || config.engines.length)
  const ready=incremental || batch.every(s=>s.edit.replacement===null || results.has(s.key))
  const reduced=(key:string)=>{
    const m=results.get(key)
    return Number(m && typeof m!=='string' && m.before-m.after>=.0001 || false)
  }
  // Neural previews arrive one at a time. Keep a measured edit in place
  // while later scans complete so the button cannot shift under the cursor.
  if(ready && !incremental) batch.sort((a,b)=>Number(blockedEdit(results.get(a.key)))-Number(blockedEdit(results.get(b.key)))
    || Number(b.flagged)-Number(a.flagged) || reduced(b.key)-reduced(a.key))
  return { baseline, visible:batch.concat(visible.slice(show)), results, error, flagged, all: ranked.length, ready, incremental }
}

type Reviewed = { before: string; after: string; scores: ComparisonScore; issues: string[] }
type Applied = Reviewed & { document: string; original: string; start: number; scope: string }

function SelectionAction({ selection, text, clearSelection, replace, replaceSelection, config, profile, context, options, report }: HumanizeProps) {
  const [applied, setApplied] = useState<Applied>()
  const [preview, setPreview] = useState<Reviewed>()
  const [error, setError] = useState('')
  const [running, setRunning] = useState(false)
  const controller = useRef<AbortController | null>(null)
  // Never submit a whole manuscript just because someone opened Humanize.
  const focus = !selection && report && config.provider !== 'rules' ? flaggedLines(text, report)[0] : undefined
  const span = selection ?? focus
  const start = span?.start, end = span?.end
  const scope = JSON.stringify([context, profile?.id, profile?.version, config.engines])
  const input = span && span.end <= text.length && span.start >= 0 ? text.slice(span.start, span.end) : ''
  const active = applied?.document === text && applied.start === start && input === applied.after && scope === applied.scope
    ? applied : null
  useEffect(() => {
    setError(''); setRunning(false); setPreview(undefined)
    return () => controller.current?.abort()
  }, [text, start, end, scope, config, options])
  if (!span || !input.trim()) return null
  const cancel = () => { controller.current?.abort(); setRunning(false) }
  async function humanize() {
    if (!span || !input.trim() || running || text.slice(span.start, span.end) !== input) return
    controller.current?.abort()
    const job = new AbortController()
    controller.current = job
    setRunning(true); setError(''); setPreview(undefined)
    try {
      const { model, port, provider } = config
      let result = ''
      await stream('paraphrase/stream', {
        text: input.trim(), model, provider, port, profile_id: profile?.id ?? null,
        ...(standalone && provider === 'rules' ? { humanize: true, options } : {}),
        style: options.contractions ? 'conversational' : 'concise', phrase: count(input) < 7,
      }, job.signal, ev => { if (ev.type === 'token') result += ev.text })
      job.signal.throwIfAborted()
      result = result.trim().replace(/\r\n?/g, '\n')
      if (!result || result === input.trim()) throw Error('No safe change found. Try a complete sentence or another local model.')
      const replacement = input.slice(0, input.indexOf(input.trim())) + result + input.slice(input.trimEnd().length)
      const next = splice(text, span, replacement)
      if (Array.from(next).length > 60000) throw Error('This edit exceeds the scan limit. Select a shorter passage.')
      const issues = revisionIssues(text, span, replacement, profile?.whitelist)
      const article = text.slice(Math.max(0, span.start - 20), span.start).match(/\ban?\s+$/i)
      if (article && /^[aeiou]/i.test(input.trim()) !== /^[aeiou]/i.test(result)) {
        issues.push('Include the preceding article so the wording stays grammatical.')
      }
      const scan = (value: string) => api<Report>('analyze',
        { text: value, profile_id: profile?.id ?? null, context, save: false, engines: config.engines }, job.signal)
      const baseline = report ?? await scan(text)
      const revised = await scan(next)
      job.signal.throwIfAborted()
      const review = { before: input, after: replacement, scores: compare(baseline, revised), issues }
      if (!selection || issues.length) { setPreview(review); return }
      setApplied({ ...review, document: next, original: text, start: selection.start, scope })
      replaceSelection(selection, replacement)
    } catch (err) { if (!job.signal.aborted) setError(errorText(err)) }
    finally { if (!job.signal.aborted) setRunning(false) }
  }
  return <div className="selection-edit" data-testid="humanize-scope">
    <div className="section-head">
      <b>{focus ? 'Flagged line ' + (focus.index + 1) : 'Selection'} · {count(input)} words</b>
      {selection && <button className="text-btn" onClick={clearSelection}>Use all</button>}
    </div>
    <blockquote>{input}</blockquote>
    <div className="small muted">{focus
      ? 'Highest word-weighted line signal. Preview a revision before applying.'
      : 'Only your selection will change.'} {providerLabel[config.provider]} · {options.contractions ? 'Conversational' : 'Concise'}</div>
    {running ? <button className="btn secondary w-full" onClick={cancel}><Square />Stop rewrite</button> :
      <button data-testid={focus ? 'humanize-line' : 'humanize-selection'} className="btn primary w-full" onClick={humanize}>
        <WandSparkles />{focus ? 'Preview line revision' : 'Humanize selection'}
      </button>}
    {preview && <div>
      <Comparison before={preview.before} after={preview.after} finished />
      <Delta result={preview.scores} rewrite />
      <PreservationCheck input={input} output={preview.after} issues={preview.issues} />
      {focus && !preview.issues.length && <button className="btn primary" onClick={() => replace(focus, preview.after)}>
        <Check />Apply to line {focus.index + 1}
      </button>}
    </div>}
    {active && selection && !preview && <div role="status" className="small">
      <div className="section-head">
        <span>Selection replaced and re-scanned</span>
        <button className="text-btn" onClick={() => {
          if (splice(text, selection, active.before) === active.original) {
            setApplied(undefined); replaceSelection(selection, active.before)
          }
        }}>Undo edit</button>
      </div>
      <Delta result={active.scores} rewrite />
      <Comparison before={active.before} after={input} finished />
    </div>}
    {error && <p role="alert" className="notice error">{error}</p>}
  </div>
}

export function Humanize(props: HumanizeProps) {
  const detector = useEditingDetector(props.report)
  return <HumanizePanel key={detector.key} {...props} report={detector.report}
    pageSize={detector.paired || props.config.engines.length ? 3 : 12} />
}

function HumanizePanel(props: HumanizeProps & { pageSize: number }) {
  const { suggestions, pending, options, change, replace, highlight, profile, text, error, selection, replaceSelection } = props
  const [dismissed, setDismissed] = useState<string[]>([])
  const [show, setShow] = useState(props.pageSize)
  const [extra, setExtra] = useState(false)
  useEffect(() => { setDismissed([]); setShow(props.pageSize); setExtra(false) }, [suggestions, props.pageSize, selection?.start, selection?.end])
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
      <SelectionAction {...props} report={measured.baseline} />
      <p className="small muted">{flagged ? 'Flagged lines first.' : 'Review clarity, structure and rhythm.'} Each preview measures one change in the full document. {measured.incremental ? 'Neural previews appear as each scan finishes.' : 'Edits that reduce the estimate appear first within each group.'} Changes are in percentage points (pp).</p>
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
      pending || (!measured.baseline && text.trim()) ? <Busy label="Checking wording and line signals" /> :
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
              {s.replacement !== null && !blockedEdit(results.get(key)) && <button className="btn primary small" disabled={!measured.ready || !results.has(key) || text.slice(s.start, s.end) !== s.original}
                onClick={() => apply(s)}><Check />Apply</button>}
              <button className="text-btn" onClick={() => highlight(s)}><Focus />Locate</button>
            </div>
          </section>)}
    {show < visible.length && <button className="btn secondary m-4" onClick={() => setShow(show + props.pageSize)}>Show more suggestions</button>}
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
export const providerLabel = { ollama: 'Ollama', llamacpp: 'llama.cpp', rules: 'Fast Offline Rules (Basic)' }

function PreservationCheck({ input, output, issues }: { input: string; output: string; issues: string[] }) {
  if (!issues.length) return null
  const changedNumbers=issues.some(s=>s.startsWith('Numbers '))
  return <div role="alert" className="notice error number-warning">
    <strong className="flex items-center gap-2"><TriangleAlert />{changedNumbers?'Numbers changed':'Review changes carefully'}</strong>
    {changedNumbers && <>
      <p><b>Original</b> {numbers(input).join(' · ') || 'None'}</p>
      <p><b>Rewrite</b> {numbers(output).join(' · ') || 'None'}</p>
    </>}
    {issues.map(s => <p key={s}>{s}</p>)}
    <p>Blocked. The original is unchanged.</p>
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

type ParaphraseProps = Edits & {
  selection: Span | null; clearSelection: () => void; config: Config; settings: () => void
  notify: Notify; context: string; report: Report | null; useRules: () => void
}

export function Paraphrase(props: ParaphraseProps) {
  const detector = useEditingDetector(props.report)
  return <ParaphrasePanel key={detector.key} {...props} report={detector.report} />
}

type RewriteEngine = { provider: Desktop; model: string; port: number }

function LocalRewritePicker({ active, change, disabled }: {
  active: RewriteEngine | null; change: (value: RewriteEngine | null) => void; disabled: boolean
}) {
  const [found, setFound] = useState<RewriteEngine[]>()
  const [searching, setSearching] = useState(false)
  const discovery = useRef<AbortController | null>(null)
  useEffect(() => () => discovery.current?.abort(), [])
  async function find() {
    const c = new AbortController()
    discovery.current = c
    setSearching(true)
    try {
      const models = await discover(c.signal)
      if (c.signal.aborted) return
      const options = (['ollama','llamacpp'] as const).flatMap(provider =>
        models[provider].map(model => ({provider,model,port:ports[provider]})))
      setFound(options)
      if (active && !options.some(x => x.model === active.model && x.provider === active.provider)) change(null)
    } catch {
      if (!c.signal.aborted) setFound([])
    } finally { if (!c.signal.aborted) setSearching(false) }
  }
  return <div className="mt-3 grid gap-2 min-w-0">
    <button type="button" className="text-btn" disabled={searching || disabled} onClick={find}>
      <RefreshCw className={searching ? 'animate-spin' : ''}/>{searching ? 'Looking on this device…' : found ? 'Check again' : 'Find a local model for broader rewrites'}
    </button>
    {found?.length ? <label className="small grid gap-1 min-w-0">Rewrite engine for this tab
      <select className="field w-full min-w-0" disabled={searching || disabled}
        value={active ? found.findIndex(x => x.model === active.model && x.provider === active.provider) : -1}
        onChange={e => change(found[Number(e.target.value)] ?? null)}>
        <option value="-1">Fast Offline Rules (Basic)</option>
        {found.map((x,i) => <option key={x.provider+x.model} value={i}>{providerLabel[x.provider]} · {x.model}</option>)}
      </select>
    </label> : null}
    <p className="small muted" role={found ? 'status' : undefined}>
      {!found ? 'Checks Ollama and llama.cpp on this computer. No text is sent during discovery.' :
        !found.length ? 'No compatible local model found. Start Ollama or llama.cpp and check browser permissions in Settings.' :
        active ? 'Paraphrase sends the selected writing and any active voice examples to this local model. Your saved settings stay the same.' :
        'Choose an installed model for sentence-level rewrites. No download required.'}
    </p>
  </div>
}

function ParaphrasePanel({ text, replace, profile, selection, clearSelection, config, settings, notify,
  context, report, useRules }: ParaphraseProps) {
  const [style, setStyle] = useState<Style>('concise')
  const [output, setOutput] = useState('')
  const [pending, setPending] = useState(false)
  const [finished, setFinished] = useState(false)
  const [versions, setVersions] = useState<string[]>([])
  const [error, setError] = useState('')
  const [comparing, setComparing] = useState(false)
  const [scores, setScores] = useState<ComparisonScore>()
  const abort = useRef<AbortController | null>(null)
  const span = selection ?? { start: 0, end: text.length }
  const input = text.slice(span.start, span.end)
  const [localChoice, setLocalChoice] = useState<RewriteEngine | null>(null)
  const canChoose = standalone && config.provider === 'rules'
  const { provider, model, port } = canChoose && localChoice ? localChoice : config
  const { engines } = config
  useEffect(() => { setLocalChoice(null) }, [config.provider])
  const offlineRules = standalone && provider === 'rules'
  const issues = useMemo(() => finished && output ? revisionIssues(text, span, output, profile?.whitelist) : [],
    [finished, text, span.start, span.end, output, profile])
  const blocked = !scores || comparing || !finished || issues.length > 0

  useEffect(() => {
    setError(''); setOutput(''); setVersions([]); setScores(undefined); setPending(false); setComparing(false); setFinished(false)
    return () => abort.current?.abort()
  }, [text, span.start, span.end, style, config, profile?.id, profile?.version, context, localChoice])

  function cancel() {
    abort.current?.abort()
    setPending(false); setComparing(false)
    if (!finished) setOutput('')
    else setError('Check cancelled. Re-roll to verify a new candidate before replacing or copying.')
  }

  async function generate(version?:string) {
    abort.current?.abort()
    const controller = new AbortController(), signal = controller.signal
    abort.current = controller
    setOutput(''); setError(''); setPending(true); setFinished(false); setComparing(false); setScores(undefined)
    const profile_id = profile?.id ?? null
    let candidate = version ?? ''
    let alternatives:string[] = []
    try {
      if (!version) await stream('paraphrase/stream', { text: input, provider, model, port, style, profile_id,
        ...(standalone ? {paraphrase:true, terminal: text[span.end]} : {}),
        ...(standalone && !selection ? {context,whole:true} : {}),
        phrase: count(input)<7 && !/[.!?]$/.test(input) && !/[.!?]/.test(text[span.end] ?? '') }, signal, ev => {
        if (ev.type === 'token') candidate += ev.text
        if (ev.type === 'done') alternatives = ev.alternatives ?? []
      })
      if (signal.aborted) return
      if (!offlineRules && !candidate.trim()) throw new Error('The local provider returned no text.')
      // Wait for the complete reply. An identical prefix is common in a real
      // rewrite and a provider can also echo the entire request.
      const distinct = distinctRewrites(input, [candidate, ...alternatives].map(v => v.replace(/\r\n?/g, '\n')))
      if (offlineRules && !version) {
        // Selections can be inside a protected quote or measurement. Check
        // every option in its full context before offering it in the editor.
        const choices = distinct.filter(v => !revisionIssues(text,span,v,profile?.whitelist).length)
        setVersions(choices)
        candidate = choices[0] ?? ''
      } else candidate = distinct[0] ?? ''
      setOutput(candidate)
      setFinished(true)
      if (!candidate) return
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
      {canChoose && <LocalRewritePicker active={localChoice} change={setLocalChoice} disabled={pending || comparing}/>}
      {provider === 'rules' ? <p className="notice">Offline rules adjust clauses and wording. {offlineRules && 'Re-roll cycles through distinct options when available. '}Check the meaning before applying an edit.</p>
        : <p className="small muted mt-2">{model} · Local port {port}
          {standalone && ' · Sentences containing numbers, negations and qualifications may stay unchanged to protect the facts.'}</p>}
      {profile && <p className="small accent mt-2">Using {profile.name} voice references.</p>}
      {!output && !pending && <button className="btn primary w-full mt-4" disabled={!input.trim()} onClick={()=>generate()}>
        <WandSparkles />Paraphrase {selection ? 'selection' : 'text'}
      </button>}
      {pending && <button className="btn secondary w-full mt-4" onClick={cancel}><Square />Stop rewrite</button>}
      {error && <div className="notice error" role="alert">
        <p>{error}</p>
        {!finished && <div className="flex items-center gap-3 mt-2">
          <button className="text-btn" onClick={settings}>Open settings</button>
          {provider !== 'rules' && <button className="text-btn" onClick={() => localChoice ? setLocalChoice(null) : useRules()}>Use Fast Offline Rules (Basic)</button>}
        </div>}
      </div>}
    </section>
    {pending && <Busy label={provider === 'rules' ? 'Finding alternatives' : 'Waiting for the local model'} />}
    {finished && !output && <section className="section" role="status" data-testid="no-rewrite">
      <h3>{provider === 'rules' ? 'No safe change found' : 'The model repeated the original wording'}</h3>
      <p className="small muted mt-2">Your text is unchanged. {selection
        ? 'Try selecting a complete sentence with its punctuation, or choose another style.'
        : 'Try a shorter passage or choose another style.'}</p>
      {provider !== 'rules' && <button className="text-btn mt-2" onClick={() => localChoice ? setLocalChoice(null) : useRules()}>
        Use Fast Offline Rules (Basic)
      </button>}
    </section>}
    {output ? <section className="section">
      <div className="section-head"><h3>Review changes</h3>
        {finished && <button className="text-btn" disabled={offlineRules && versions.length < 2}
          onClick={()=>generate(offlineRules ? versions[(versions.indexOf(output)+1)%versions.length] : undefined)}><RefreshCw />Re-roll</button>}
      </div>
      {finished && offlineRules && <p className="small muted mb-2" role="status">{versions.length > 1 ?
        'Option '+(versions.indexOf(output)+1)+' of '+versions.length :
        'One option available. Try another style for a different revision.'}</p>}
      <Comparison before={input} after={output} finished={finished} />
      {comparing && <div className="scope"><LoaderCircle className="animate-spin" />Re-scanning rewrite
        <button className="text-btn ml-auto" onClick={cancel}>Stop</button></div>}
      {scores && <><p className="small muted mb-2">{selection && selection.start===0 && selection.end===text.length?'Selected passage':'Full document'} · change in percentage points</p><Delta result={scores} rewrite /></>}
      {finished && <><PreservationCheck input={input} output={output} issues={issues} />
        <p className="small muted my-3">Check names, numbers, citations and meaning before accepting.</p>
        <div className="flex gap-2">
          <button className="btn primary" disabled={blocked || input === output} onClick={() => replace(span, output)}><Replace />Replace</button>
          <button className="btn secondary" disabled={blocked} onClick={() => navigator.clipboard.writeText(output)
            .then(() => notify('Rewrite copied.')).catch(() => notify('Clipboard access unavailable.', true))}><ClipboardCopy />Copy</button>
        </div></>}
    </section> : !pending && !finished && !error && <Empty icon={Sparkles} title="Review before replacing">
      <p>Your original and rewrite will appear side by side with a new scan of the edited document.</p>
    </Empty>}
  </div>
}
