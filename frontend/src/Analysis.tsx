import { useState } from 'react'
import { arc } from 'd3-shape'
import { scaleLinear } from 'd3-scale'
import {
  Activity, AlignLeft, BarChart3, ChartNoAxesColumn, ChevronLeft, ChevronRight,
  Fingerprint, Info, ListFilter, ScanLine, SlidersHorizontal, Tags, TriangleAlert,
} from 'lucide-react'
import {
  api, decimal, errorText, pct, signalPct, standalone, tone,
  type Band, type Engine, type Line, type Notify, type Profile, type Report, type Suggestion,
} from './api'
import { Badge, Disclosure, IconButton, Toggle } from './ui'
import { Attribution } from './Attribution'

export function Feedback({ text, scope, profile, profiles, update, notify }: {
  text: string; scope: 'line' | 'document'; profile?: Profile
  profiles: () => void; update: (p: Profile) => void; notify: Notify
}) {
  const [tag, setTag] = useState('')
  const [pending, setPending] = useState(false)
  async function record(label: string) {
    setPending(true)
    try {
      const saved = await api<Profile>('feedback', { profile_id: profile?.id, text, scope, label, tag })
      update(saved)
      notify(label === 'skip' ? 'Marked uncertain.' : 'Verification recorded in ' + saved.name + '.')
    } catch (err) { notify(errorText(err), true) }
    finally { setPending(false) }
  }
  return <Disclosure title={'Verify ' + (scope === 'line' ? 'this line' : 'this document')} icon={Tags}>
    {profile ? <>
      <p>Use only known authorship. Your label is saved in <strong>{profile.name}</strong>. {scope === 'line'
        ? 'Line labels are kept out of document training.' : 'Run another scan to use updated references.'}</p>
      <input className="field" value={tag} maxLength={80} aria-label="Feedback tool tag" placeholder="Writing tool (optional)"
        onChange={e => setTag(e.target.value)} />
      <div className="grid grid-cols-2 gap-2">
        {[['human', 'Confirm human'], ['assisted', 'Confirm AI-assisted'], ['ai', 'Confirm AI'], ['skip', 'Skip / uncertain']].map(([value, label]) =>
          <button key={value} disabled={pending} className="btn secondary" onClick={() => record(value)}>{label}</button>)}
      </div>
    </> : <><p>Choose a local profile to store verified examples.</p>
      <button className="btn secondary" onClick={profiles}>Choose profile</button></>}
  </Disclosure>
}

function Ring({ score, band, legacy }: { score: number | null; band: Band; legacy:boolean }) {
  const curve = arc().innerRadius(48).outerRadius(58).cornerRadius(5)
  const path = (amount: number) => curve({
    startAngle: 0, endAngle: amount * Math.PI * 2, innerRadius: 48, outerRadius: 58,
  }) ?? undefined
  return <div className={'score-gauge ' + tone(band)} data-score={score} title={legacy ? 'Original binary score' : 'Estimated extent of AI involvement based on document and sentence evidence'}>
    <svg aria-hidden viewBox="-60 -60 120 120">
      <path d={path(1)} fill="var(--track)" />
      <path className="meter" d={path(score??0)} fill="var(--swatch)" />
    </svg>
    <div><strong>{score===null?'—':<>{signalPct(score).slice(0, -1)}<span>%</span></>}</strong><small>{legacy?'AI signal':'AI involvement'}</small></div>
  </div>
}

function Heatmap({ lines, inspect, active }: {
  lines: Line[]; inspect: (index: number) => void; active: number | null
}) {
  const [drift, setDrift] = useState(false)
  const [hover, setHover] = useState<number | null>(null)
  const i = hover ?? active
  const focus = i == null ? null : lines[i]
  return <div className="section heatmap">
    <div className="section-head">
      <h3>Document heatmap</h3>
      <div className="flex items-center gap-2 muted small">Author drift<Toggle label="Author drift" value={drift} change={setDrift} /></div>
    </div>
    <div className="heat-strip" onMouseLeave={() => setHover(null)}>
      {lines.map((line, n) => {
        const val = drift ? line.drift : line.score
        return <button key={n} onClick={() => inspect(n)} aria-label={'Inspect line ' + (n + 1) + ', ' + (line.excluded ? 'excluded' : drift ? pct(val) : signalPct(val))}
          onFocus={() => setHover(n)} onBlur={() => setHover(null)} onMouseEnter={() => setHover(n)}
          className={(line.excluded ? 'neutral' : drift ? 'drift' : tone(line.band)) + (n === i ? ' focus' : '')}>
          <span style={{ opacity: line.excluded ? .24 : .28 + .72 * Math.min(1, val), height: 32 + val * 68 + '%' }} />
        </button>
      })}
    </div>
    <div className="heat-caption micro muted">
      {focus && i != null ? <>
        <strong>Line {i + 1}</strong><span className="truncate">{focus.text}</span>
        <b>{focus.excluded ? 'Excluded' : drift ? pct(focus.drift) : signalPct(focus.score)}</b>
      </> : <><span>Start</span><span>{drift ? 'Adjacent style distance' : lines.length + (lines.length === 1 ? ' line' : ' lines') + ' · Click to inspect'}</span><span>End</span></>}
    </div>
  </div>
}

export function EngineRow({ engine, max }: { engine: Engine; max: number }) {
  const amount = engine.contribution
  const width = scaleLinear().domain([0, max || 1]).range([0, 50])(Math.abs(amount))
  const diagnostic = engine.weight === 0
  return <details className="engine-row">
    <summary>
      <span className="engine-name">{engine.name}</span>
      <span className="engine-bar" aria-hidden>
        <i style={{ width: width + '%', left: (amount < 0 ? 50 - width : 50) + '%' }}
          className={amount < 0 ? 'sage' : 'coral'} />
      </span>
      <strong>{diagnostic ? '—' : (amount >= .005 ? '+' : '') + (Math.abs(amount) < .005 ? '0.00' : amount.toFixed(2))}</strong>
    </summary>
    <div className="small">
      <div className="flex flex-wrap gap-3"><b>Signal {pct(engine.score, 1)}</b>
        {engine.raw != null && <b>Raw {decimal(engine.raw, 3)}</b>}<b>Contribution {decimal(amount, 3)}</b></div>
      <p>{engine.detail} {diagnostic && 'Diagnostic only. Zero weight in this score.'}</p>
    </div>
  </details>
}

function Distribution({ histogram, baseline }: Pick<Report, 'histogram' | 'baseline'>) {
  const units = scaleLinear().domain([0, Math.max(.01, ...histogram, ...baseline)]).range([0, 94])
  return <div>
    <p>Share of sentences by word count</p>
    <div className="histogram">
      {['1–9', '10–19', '20–29', '30–39', '40+'].map((label, i) =>
        <div key={label} className="pair" title={label + ' words · Document ' + pct(histogram[i]) + ' · Reference ' + pct(baseline[i])}>
          <div><i style={{ height: units(histogram[i] ?? 0) + '%' }} /><i style={{ height: units(baseline[i] ?? 0) + '%' }} /></div>
          <small>{label}</small>
        </div>)}
    </div>
    <div className="key"><span>Document</span><span>Human reference</span></div>
  </div>
}

export function Overview({ report, inspect, active, settings, feedback, guide }: {
  report: Report; inspect: (i: number) => void; active: number | null
  settings: () => void; feedback: React.ReactNode; guide: () => void
}) {
  const { score, band, confidence, engines, warnings, voice_match, conformal, ranks } = report
  const max = Math.max(...engines.map(e => Math.abs(e.contribution)))
  return <div className="overview">
    <div className="score-area" data-binary={score}>
      <Ring score={report.involvement===undefined?score:report.involvement} band={band} legacy={report.involvement===undefined} />
      <div>
        <div className="eyebrow">Writing analysis</div>
        <h2>{band}</h2>
        <div className="confidence">
          <span className={'strength ' + confidence.toLowerCase()}><i /><i /><i /></span>
          {confidence} confidence
        </div>
      </div>
    </div>
    <div className="metrics">
      <div title="Estimated AI editing intensity on a scale of 0 to 1."><span>AI edit intensity</span><strong>{decimal(report.intensity)} <small>/ 1</small></strong></div>
      <div title="Variation between engine estimates. Higher values indicate less agreement.">
        <span>Disagreement</span><strong>{pct(report.disagreement, 1)}</strong>
      </div>
      {voice_match != null && <div title="Style similarity to your human references"><span>Voice match</span><strong>{pct(voice_match)}</strong></div>}
    </div>
    <div className="score-notes">
      <p className="small muted"><Info />{report.involvement===null
        ? 'An extent estimate needs at least 80 words of original English prose.'
        : report.involvement===undefined ? 'This saved scan used an earlier binary score. Analyze again to estimate involvement.'
        : 'Experimental preview. The ring estimates how much may have changed. The verdict uses a separate signal for any AI use. Neither proves authorship.'}</p>
      <button className="text-btn small mt-2" onClick={guide}>How to read these results</button>
      {warnings.length > 0 && <details className="warning-list" open>
        <summary><TriangleAlert />{warnings.length === 1 ? 'Analysis caution' : warnings.length + ' analysis cautions'}</summary>
        {warnings.map((w, i) => <p key={i}>{w}</p>)}
      </details>}
    </div>
    {report.lines.length > 0 && <Heatmap lines={report.lines} active={active} inspect={inspect} />}
    <Disclosure title="Engine breakdown" icon={BarChart3} expanded>
      <div className="section-head"><b>Signal for any AI use</b><b>{signalPct(score,1)}</b></div>
      <p>This separate score determines the verdict. It can respond to even a small edit.</p>
      {report.span_fraction!=null && <p>Sentence evidence, weighted by length <b>{pct(report.span_fraction,1)}</b></p>}
      {!standalone && <button className="text-btn small" onClick={settings}><SlidersHorizontal />Models</button>}
      <div className="micro muted axis-labels"><span>Detector</span><span>Human ← → AI</span><span>Log-odds</span></div>
      {engines.map((engine, i) => <EngineRow key={engine.id + i} engine={engine} max={max} />)}
      <p className="micro muted">Intercept {decimal(report.intercept)} · Expand a row for its contribution.</p>
    </Disclosure>
    <Attribution report={report} />
    <Disclosure title="Sentence rhythm" icon={BarChart3}>
      <Distribution histogram={report.histogram} baseline={report.baseline} />
    </Disclosure>
    {(!standalone || ranks) && <Disclosure title="Token predictability" icon={ChartNoAxesColumn}>
      {ranks ? <>
        <p>Next-token rank distribution. A lower rank means the language model expected that token more often.</p>
        {['Top 10', '11–100', '101–1,000', 'Over 1,000'].map((label, i) =>
          <div className="rank" key={label}><span>{label}</span><div><i style={{ width: pct(ranks[i], 1) }} /></div><b>{pct(ranks[i], 1)}</b></div>)}
        <p>Open a line to see token surprisal when available.</p>
      </> : <><p>Token ranks need a local language model. Enable a compatible metric engine, then analyze the document again.</p>
        <button className="btn secondary" onClick={settings}>Manage models</button></>}
    </Disclosure>}
    <Disclosure title="Calibration details" icon={Activity}>
      <p>{report.version} · {Math.round(report.elapsed_ms).toLocaleString()} ms</p>
      <p>The ring combines the binary score, edit intensity and sentence evidence. A sustained change between sections gives more weight to their relative lengths. The estimate uses word changes in paired drafts as a proxy. It can miss generated passages or overstate small edits.</p>
      {['SG-2.2','SG-2.3'].includes(report.version) && <p>Human range through 50% binary signal. A signal above 50% through {pct(report.thresholds['0.05'],2)} is inconclusive. Short or unsupported inputs also receive no verdict.</p>}
      <p>Confidence summarizes document length and engine agreement. Both can be high when a prediction is wrong.</p>
      <p>Human reference thresholds. The target false-positive rates describe the calibration sample. Rates can change for other writing.</p>
      {Object.entries(report.thresholds).map(([tail, threshold]) =>
        <div className="flex justify-between" key={tail}>
          <span>{Number(tail) * 100}% target</span><b>{pct(threshold, 2)}</b>
        </div>)}
      {conformal ? <p>Profile prediction set at {pct(1 - conformal.alpha)} nominal coverage · {conformal.labels.join(', ') || 'Empty set'} · {conformal.n} calibration items. Coverage depends on comparable samples.</p>
        : <p>Profile prediction set unavailable. A separate set of verified examples is required for conformal calibration.</p>}
    </Disclosure>
    {feedback}
  </div>
}

export function LineInspector({ report, index, inspect, feedback, suggestions, humanize }: {
  report: Report; index: number; inspect: (i: number) => void; feedback: React.ReactNode
  suggestions: Suggestion[]; humanize: () => void
}) {
  const lines = report.lines
  const line = lines[index]
  if (!line) return null
  const flags = suggestions.filter(s => s.start < line.end && s.end > line.start)
  const surprise = scaleLinear().domain([0, Math.max(1, ...(line.tokens ?? []).map(t => t.surprisal))]).range([0, 100])
  return <div className="line-panel">
    <div className="section">
      <div className="section-head">
        <h3>Line inspector</h3>
        <div className="flex items-center gap-2">
          <IconButton icon={ChevronLeft} label="Previous line" disabled={index === 0} onClick={() => inspect(index - 1)} />
          <select aria-label="Line number" value={index} onChange={e => inspect(Number(e.target.value))}>
            {lines.map((_, i) => <option key={i} value={i}>Line {i + 1} / {lines.length}</option>)}
          </select>
          <IconButton icon={ChevronRight} label="Next line" disabled={index === lines.length - 1} onClick={() => inspect(index + 1)} />
        </div>
      </div>
      <blockquote className={tone(line.band)}>{line.text}</blockquote>
      {line.excluded ? <p className="notice">Source overlap. This line is excluded from the decision.</p> : <>
        <div className="flex items-center justify-between gap-2">
          <Badge band={line.band} /><b>{signalPct(line.score)} signal</b>
        </div>
        <p className="small muted mt-3">{line.words} words · {line.confidence} confidence{line.short && ' (short span)'}</p>
        <p className="small muted">Fitted on joined human and AI paragraphs. A short line does not establish authorship.</p>
      </>}
    </div>
    <div className="section">
      <h3>Evidence in context</h3>
      {line.reasons.map((reason, i) => <p key={i} className="reason"><ScanLine />{reason}</p>)}
      <div className="stat-list">
        <span><Activity />Disagreement <b>{pct(line.disagreement, 1)}</b></span>
        <span><Fingerprint />Author voice match <b>{pct(line.voice_match)}</b></span>
        <span><ListFilter />Style drift <b>{pct(line.drift)}</b></span>
        {(!standalone || line.curvature != null) && <span><ChartNoAxesColumn />Local curvature <b>{decimal(line.curvature, 3)}</b></span>}
      </div>
      {!standalone && line.curvature == null && <p className="micro muted">Curvature needs a local metric engine.</p>}
      {flags.length > 0 && <div className="line-flags">
        <h4>Writing advice</h4>
        <p className="small muted">These style checks carry no detector weight.</p>
        {flags.slice(0, 3).map((flag, i) => <p className="small mt-2" key={i}><b>{flag.category}</b> · {flag.reason}</p>)}
        <button className="text-btn mt-3" onClick={humanize}>Open Humanize <ChevronRight /></button>
      </div>}
    </div>
    {line.tokens?.length ? <Disclosure title="Token surprisal" icon={ChartNoAxesColumn} expanded>
      <p>Longer bars indicate a less expected token in this line. Values are negative log probabilities in nats.</p>
      <div className="token-list">
        <div><b>Token</b><b>Rank</b><b>Surprisal</b></div>
        {line.tokens.map((token, i) => <div key={i}>
          <code>{token.text}</code><span>{token.rank}</span><span className="surprise">
            <i style={{ width: surprise(token.surprisal) + '%' }} />{decimal(token.surprisal, 2)}
          </span>
        </div>)}
      </div>
    </Disclosure> : null}
    {feedback}
    <Disclosure title="All line scores" icon={AlignLeft}>
      <p>Choose a sentence to inspect its context. The percentage measures AI signal. Confidence reflects the strength of the evidence.</p>
      <div className="line-scores">
        {lines.map((value, n) => <button key={n} className={tone(value.band)} aria-pressed={index === n} onClick={() => inspect(n)}>
          <span>{n + 1}</span><span className="truncate">{value.text}</span>
          <b>{value.excluded ? '—' : signalPct(value.score)}</b><small>{value.excluded ? 'Excluded' : value.confidence}</small>
        </button>)}
      </div>
    </Disclosure>
    <Heatmap lines={lines} inspect={inspect} active={index} />
  </div>
}
