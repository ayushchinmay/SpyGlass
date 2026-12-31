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
import { setRegister } from './local/paired'
import { balancedCut, balancedEvidence, reviewCut, recalibrate, classify, policyScores, registers, type RegisterChoice } from './local/pairedCore'
import { RatingBar, usePersonal } from './PersonalFeedback'
import { features, personalBand } from './local/personal'
import { modeName } from './local/sensitivity'
import { needsReview } from './local/neural'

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

function Ring({ score, band, legacy, strict }: { score: number | null; band: Band; legacy:boolean; strict:boolean }) {
  const curve = arc().innerRadius(48).outerRadius(58).cornerRadius(5)
  const path = (amount: number) => curve({
    startAngle: 0, endAngle: amount * Math.PI * 2, innerRadius: 48, outerRadius: 58,
  }) ?? undefined
  return <div className={'score-gauge ' + tone(band)} data-score={score} title={legacy ? 'Original binary score' : strict?'Higher of the AI signal and adjusted involvement':'Estimated extent of AI involvement'}>
    <svg aria-hidden viewBox="-60 -60 120 120">
      <path d={path(1)} fill="var(--track)" />
      <path className="meter" d={path(score??0)} fill="var(--swatch)" />
    </svg>
    <div><strong>{score===null?'—':<>{signalPct(score).slice(0, -1)}<span>%</span></>}</strong><small>{legacy?'AI signal':strict?'Review score':'Edit extent'}</small></div>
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

const registerNames:Record<RegisterChoice, string> = {
  auto: 'Auto', narrative_prose: 'Narrative prose',
  professional_writing: 'Professional writing', prompt_response: 'Prompt response',
}

function RegisterPicker({ report, updateReport }: { report: Report; updateReport: (next: Report) => void }) {
  const paired = report.paired!
  function select(choice:RegisterChoice) {
    setRegister(choice)
    updateReport(recalibrate(report,choice))
  }
  return <div className="register-picker">
    <div className="register-title"><strong>Writing register</strong>
      <span>Detected · {registerNames[paired.auto]}</span>
    </div>
    <div className="register-options" role="group" aria-label="Writing register">
      {(['auto', ...registers] as const).map(key =>
        <button type="button" key={key} aria-pressed={paired.choice === key}
          onClick={() => select(key)}>{registerNames[key]}</button>)}
    </div>
    <p className="micro muted">Switch registers to recalculate the signal from this scan.</p>
    <span className="sr-only" role="status">{registerNames[paired.register]} · {report.band} · Signal {signalPct(report.score,1)}</span>
  </div>
}

function QuickEvidence({report}:{report:Report}){
  if(!report.quickEvidence)return null
  const {substantial,generation}=report.quickEvidence
  return <>
    <div className="class-probs" data-testid="quick-evidence">
      {Object.entries({'Any AI help':report.score,'Substantial edits or generation':substantial,'Generation':generation})
        .map(([label,value])=><div key={label}><span>{label}</span>
          <meter min={0} max={1} value={value} aria-label={label}/><b>{signalPct(value,1)}</b></div>)}
    </div>
    <p>These overlapping signals share evidence. Their average gives the edit intensity ({decimal(report.intensity)}). They are measured before personal feedback and can underestimate fully generated drafts.</p>
  </>
}

function PairedEvidence({ report }: { report:Report }) {
  const p = report.paired!
  const curve = p.curves[p.register]
  const base = classify(p.logits,curve)
  const shift=report.sensitivity && p.shifts?.[report.sensitivity][p.register]
  const { probs } = shift==null?base:policyScores(p.logits,curve,shift)
  return <>
    {shift!=null ? <p>Mode-adjusted scores. A 35% signal flags possible help. At 65% signal or 50% adjusted involvement the verdict is at least moderate. Short texts need extra caution.</p> :
      p.eligible ? <p>{registerNames[p.register]} · Alert threshold {pct(curve.alert,2)}. A positive verdict also requires a plausible AI class.</p> :
      <p>Under 80 assessed words. These raw signals are for comparison only. No calibrated verdict is available.</p>}
    <div className="class-probs">
      {['Human','Light assistance','Moderate assistance','Generated'].map((label,i) =>
        <div key={label}><span>{label}</span><meter min={0} max={1} value={probs[i]} aria-label={label} />
          <b>{signalPct(probs[i],1)}</b></div>)}
    </div>
    <p>The three AI scores add up to the signal above, subject to rounding.</p>
    {shift!=null && <>
      <div className="section-head"><b>Before sensitivity adjustment</b><b>{signalPct(base.score,1)}</b></div>
      <p>Raw intensity {signalPct(base.intensity,1)} · Register adjustment {decimal(-shift)} log odds.
      {' '}Passage estimate {signalPct(report.intensity,1)} from highlighted lines. This estimate can differ from the review score.</p>
    </>}
    <div className="section-head"><b>SG-2.3 comparison</b><b>{signalPct(p.instant,1)}</b></div>
    <p>The statistical score is for comparison only. Disagreement measures the gap between the two signals.</p>
  </>
}

function SecondOpinionResult({ report }: { report:Report }) {
  const engine = report.engines.find(e => e.id === 'desklib')
  if (!engine) return null
  const response = report.paired?.auto === 'prompt_response' || report.paired?.register === 'prompt_response'
  return <div className="desklib-result">
    <div className="section-head"><strong>Desklib second opinion</strong><b>{signalPct(engine.score,1)}</b></div>
    {response && <div className="notice"><strong>Prompt response · High false alert risk</strong>
      <div>The original Desklib model flagged 70 of 120 human responses at a 50% cutoff.</div></div>}
    <p>{engine.detail}</p>
  </div>
}

export function Overview({ report, updateReport, inspect, active, settings, feedback, guide, bookScan, fingerprint, review }: {
  review: React.ReactNode
  updateReport: (next: Report) => void
  report: Report; inspect: (i: number) => void; active: number | null
  settings: () => void; feedback: React.ReactNode; guide: () => void; bookScan:()=>void; fingerprint:()=>void
}) {
  const { score, engines, voice_match, conformal, ranks } = report
  const x=features(report)
  const adjusted=usePersonal(x)
  const eligible=report.involvement!=null && !report.provisional
  const band=eligible?personalBand(report,adjusted.signal):report.band
  const warnings=report.warnings.filter(w=>band==='Inconclusive'||!w.startsWith('The evidence is too mixed'))
  const quickBalanced=eligible && !report.paired && report.sensitivity==='balanced'
  const combined=quickBalanced ? balancedEvidence(report, adjusted.signal) : null
  const shortLines=report.lines.filter(l=>!l.excluded && l.words>0)
  const verseLike=eligible && shortLines.length>=12 && shortLines.filter(l=>l.words<=9).length>=.8*shortLines.length
  const confidence=band===report.band && !verseLike?report.confidence:'Low'
  const { paired } = report
  const baseEngines = engines.filter(e => e.id !== 'desklib')
  const max = Math.max(...baseEngines.map(e => Math.abs(e.contribution)))
  return <div className="overview">
    {standalone && !paired && <button className="quick-scan" type="button" onClick={settings}>
      <strong>Quick statistical scan</strong> Optional neural checks <SlidersHorizontal />
    </button>}
    {paired && <RegisterPicker report={report} updateReport={updateReport} />}
    <div className="score-area" data-binary={score} data-mode={report.sensitivity} data-extent={report.extent}>
      <Ring score={report.involvement===undefined?score:report.involvement} band={band} legacy={report.involvement===undefined} strict={report.sensitivity==='strict'} />
      <div>
        <button type="button" onClick={settings} className="detector-link eyebrow" aria-label="Analysis model settings">
          {paired ? 'SG-3.0 Neural' : report.version}{report.sensitivity?' · '+modeName[report.sensitivity]:''} <SlidersHorizontal />
        </button>
        <h2>{band}</h2>
        <div className="confidence">
          <span className={'strength ' + confidence.toLowerCase()}><i /><i /><i /></span>
          {confidence} confidence
        </div>
      </div>
    </div>
    {eligible&&<RatingBar key={report.id+x.mode+x.register} x={x} label={band} base={report.band}/>}
    <div className="metrics">
      {paired || report.sensitivity==='strict' ? <div title="Signal for any AI assistance"><span>Any AI signal</span><strong>{signalPct(score,1)}</strong></div>
        : <div title="Estimated AI editing intensity on a scale of 0 to 1."><span>AI edit intensity</span><strong>{decimal(report.intensity)} <small>/ 1</small></strong></div>}
      <div title={paired ? 'Absolute gap between neural and statistical AI signals.' : 'Variation between engine estimates. Higher values indicate less agreement.'}>
        <span>Disagreement</span><strong>{pct(report.disagreement, 1)}</strong>
      </div>
      {report.extent!=null && (paired||report.sensitivity==='strict'
        ? <div><span>Involvement</span><strong>{signalPct(report.extent,1)}</strong></div>
        : <div title="Strength of writing patterns associated with AI use"><span>AI signal</span><strong>{signalPct(adjusted.signal,1)}</strong></div>)}
      {voice_match != null && <div title="Style similarity to your human references"><span>Voice match</span><strong>{pct(voice_match)}</strong></div>}
    </div>
    <div className="score-notes">
      <p className="small muted"><Info />{report.provisional?'Provisional result. Only 60–79 words remain after exclusions. Add more prose before drawing conclusions.'
        : report.involvement===null
        ? 'An extent estimate needs at least 80 words of original English prose.'
        : report.involvement===undefined ? 'This saved scan used an earlier binary score. Analyze again to estimate involvement.'
        : verseLike ? 'Many short lines make this estimate less reliable. Poetry and lists can resemble AI writing. Review the text in context.'
        : quickBalanced && band==='Human Written' ? 'A low signal can miss entire AI drafts and small edits. If you have an earlier version, compare the drafts to see exactly what changed.'
        : quickBalanced && band==='Inconclusive' ? 'The signal alone is too weak for a verdict, or the supporting evidence is mixed. Open Engine breakdown to see why.'
        : combined!=null && combined>reviewCut && adjusted.signal<=balancedCut(report)
        ? 'The combined signal triggered a low-confidence alert. “Lightly” indicates a reason to review. The amount of editing is unknown.'
        : report.sensitivity==='strict' ? 'Aggressive shows the higher of the two AI measures. This review score can flag human writing. It cannot prove authorship or measure the share of AI words.'
        : paired ? 'The ring estimates editing intensity. The verdict uses the separate signal for any AI use. Neither proves authorship.'
        : 'Screening only. The ring estimates editing extent. The verdict uses a separate AI signal. Neither proves authorship.'}</p>
      <button className="text-btn small mt-2" onClick={guide}>How to read these results</button>
      <button className="text-btn small mt-2 ml-3" onClick={bookScan}>Analyze by section</button>
      {review && quickBalanced && band==='Human Written' &&
        <button className="text-btn small mt-2 ml-3" onClick={event=>{
          const panel=event.currentTarget.closest('.overview')?.querySelector<HTMLDetailsElement>('details[data-compare]')
          if(!panel)return
          panel.open=true
          panel.querySelector('textarea')?.focus({preventScroll:true})
          panel.scrollIntoView({block:'nearest'})
        }}>Compare with original</button>}
      {standalone && band==='Inconclusive' && needsReview(report) && (
        report.ettin ? <div className="ettin-review" aria-label="Ettin review" role="status">
          <b>Ettin 68M · {signalPct(report.ettin.score,1)} AI signal</b>
          The verdict remains inconclusive. This score cannot measure how much was edited. Even high scores can occur on human writing.
          {report.ettin.truncated ? ' Only the first 512 tokens were checked.' : ' Checked '+report.ettin.tokens+' tokens.'}
        </div> : <button className="text-btn small mt-2" onClick={settings}>Ettin second opinion settings</button>
      )}
      {warnings.length > 0 && <details className="warning-list" open>
        <summary><TriangleAlert />{warnings.length === 1 ? 'Analysis caution' : warnings.length + ' analysis cautions'}</summary>
        {warnings.map((w, i) => <p key={i}>{w}</p>)}
      </details>}
    </div>
    {report.lines.length > 0 && <Heatmap lines={report.lines} active={active} inspect={inspect} />}
    {review}
    <Disclosure title="Engine breakdown" icon={BarChart3} expanded>
      <div className="section-head"><b>Signal for any AI use</b><b>{signalPct(score,1)}</b></div>
      {paired ? <PairedEvidence report={report} /> : <>
        {combined!=null ? <div data-testid="balanced-evidence" data-span={report.span_fraction} data-combined={combined}>
          <p>Balanced combines the {adjusted.signal!==score?'personal':'document'} signal ({signalPct(adjusted.signal,1)}, weighted 80%) with sentence evidence (20%).</p>
          <p><b>{signalPct(combined,1)}</b> combined · {combined>reviewCut?'above':'at or below'} the {signalPct(reviewCut,1)} alert threshold.</p>
          <p>The original alert above {signalPct(balancedCut(report),1)} still applies. A combined alert alone has low confidence and cannot establish how much was edited.</p>
        </div> : quickBalanced && <p>The {adjusted.signal!==score?'personal':'original'} signal is {adjusted.signal>balancedCut(report)?'above':'at or below'} the Balanced alert threshold of {signalPct(balancedCut(report),1)}. A result below the threshold can still be uncertain.</p>}
        {report.quickEvidence && <QuickEvidence report={report} />}
        {!report.quickEvidence && <p>This is the original signal before personal feedback. Even a small edit can affect it.</p>}
        {report.span_fraction!=null && <p>Sentence evidence, weighted by length <b>{pct(report.span_fraction,1)}</b></p>}
        <div className="micro muted axis-labels"><span>Detector</span><span>Human ← → AI</span><span>Log-odds</span></div>
        {baseEngines.map((engine, i) => <EngineRow key={engine.id + i} engine={engine} max={max} />)}
        <p className="micro muted">Intercept {decimal(report.intercept)} · Expand a row for its contribution.</p>
      </>}
      <SecondOpinionResult report={report} />
      <button className="text-btn small" onClick={settings}><SlidersHorizontal />Analysis models</button>
    </Disclosure>
    <div className="section">
      <button className="text-btn" onClick={fingerprint}><Fingerprint/>Compare AI model families<ChevronRight/></button>
    </div>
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
      {paired ? <>
      <p>{paired.device} · {paired.windows} {paired.windows === 1 ? 'document window' : 'overlapping windows'}.
        {paired.segments ? ' For highlights, '+paired.segments+' paragraph groups were also scored separately.' : ''}
        {' '}The passage estimate is the word-weighted average of the assessed line scores. Nearby lines share evidence.</p>
        <p>{registerNames[paired.register]} calibration uses {paired.curves[paired.register].nHuman.toLocaleString()} eligible human references. Changing the register reuses cached evidence.</p>
      </> : <p>The ring combines the binary score, edit intensity and sentence evidence. A sustained change between sections gives more weight to their relative lengths. The estimate uses word changes in paired drafts as a proxy. It can miss generated passages or overstate small edits.</p>}
      {report.sensitivity==='strict' && !paired && <p>Aggressive starts a light alert at 35% signal. A 65% signal or 50% involvement warrants at least moderate review.</p>}
      <p>{paired ? 'Confidence reflects how many classes remain plausible and how closely the two detectors agree.' : 'Confidence summarizes document length and engine agreement.'} Confident predictions can still be wrong.</p>
      <p>Human reference thresholds. The target false-positive rates describe the calibration sample. Rates can change for other writing.</p>
      {Object.entries(report.thresholds).map(([tail, threshold]) =>
        <div className="flex justify-between" key={tail}>
          <span>{Number.isFinite(+tail)?Number(tail)*100+'% reference':tail+' signal'}</span><b>{pct(threshold, 2)}</b>
        </div>)}
      {conformal ? <p>{paired ? 'Register' : 'Profile'} prediction set at {pct(1 - conformal.alpha)} nominal coverage · {conformal.labels.join(', ') || 'Empty set'} · {conformal.n} calibration items. Coverage depends on comparable samples.</p>
        : paired ? <p>Register prediction sets require 80 assessed words.</p> : <p>Profile prediction set unavailable. A separate set of verified examples is required for conformal calibration.</p>}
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
        <p className="small muted">{report.paired ? 'This estimate uses surrounding text. Nearby sentences share evidence.' : 'Fitted on joined human and AI paragraphs.'} A short line does not establish authorship.</p>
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
