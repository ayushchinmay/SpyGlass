/** Offline browser counterpart to detection/stats.py, localize.py and scan.py. */
import type { Band, Engine, Line, Report, Span, Tier } from '../api'
import { factVersion, plainQuotes, quickInput } from './noise'
import { dimension, fingerprint, mean, normalize, project, spans, supported, words } from './detectorFeatures'

type Thresholds = Record<string, number>
type Model = {
  gate: Int8Array; response_weights: number[][]; evidence:number[]; extent:number[]; edit_contrast: number[]
  register_scale:number; register_bias:number; human_max:number
  version: string; k: number; weights: number[][]; thresholds: Thresholds
  line: { offset: number; coef: number[]; k: number; thresholds: Thresholds }
  center: number[]; spread: number[]; baseline: number[]; initial: number; trees: number[][][]
  fold: Record<string, string>; extraDigits: string
  word: Float32Array; char: Float32Array
}
export type DetectorProfile = {
  refs: (string | number[])[]; weights?: number[]; discount?: boolean
  calibration?: Record<string, number[]> | null
}
let base = ''
let cached: Promise<Model> | null = null

export function setBase(url: string) {
  if (base !== url) cached = null
  base = url
}

async function load(): Promise<Model> {
  const response = await fetch(new URL('model/spyglass.bin', base), { mode: 'same-origin', redirect: 'error' })
  if (!response.ok) throw new Error('SpyGlass could not load its local model. Refresh the page to retry.')
  const data = await response.arrayBuffer()
  const header = new DataView(data)
  const size = 3 * (dimension + 1)
  const invalid = new Error('The SpyGlass model was incomplete or out of date. Refresh the page to retry.')
  if (data.byteLength < 40 || header.getUint32(0) !== 0x53473232) throw invalid
  const length = header.getUint32(4, true)
  const offset = 40 + length
  if (offset % 4 !== 0 || data.byteLength !== offset + 8 * size + 65536) throw invalid
  if (globalThis.crypto?.subtle) {
    const checksum = await crypto.subtle.digest('SHA-256', new Uint8Array(data, 40))
    if (new Uint8Array(checksum).some((v, i) => v !== header.getUint8(8 + i))) throw invalid
  }
  const meta = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 40, length)))
  if (meta.version !== 'SG-2.3') throw invalid
  return {
    ...meta,
    gate: new Int8Array(data, offset + 8 * size, 65536),
    word: new Float32Array(data, offset, size),
    char: new Float32Array(data, offset + 4 * size, size),
  }
}

function model() {
  return cached ??= load().catch(e => { cached = null; throw e })
}
export async function alertThreshold() { return (await model()).thresholds['0.005'] }

const clip = (n: number, a: number, b: number) => Math.max(a, Math.min(b, n))
const sigmoid = (x: number) => 1 / (1 + Math.exp(-x))
const logit = (x: number) => Math.log(x / (1 - x))
const signed = (x: number) => (x >= 0 ? '+' : '') + x.toFixed(2)
const stride = dimension + 1
const descriptors = [
  ['words', 'Word patterns', 'Word and phrase evidence across edit levels, including half of any corroborating edit signal.'],
  ['characters', 'Character patterns', 'Four-character evidence across edit levels, including half of any corroborating edit signal.'],
  ['structure', 'Sentence structure', 'Rhythm and function words. Paragraph spacing is ignored and this contribution is capped at ±0.60.'],
  ['variance', 'Disagreement', 'Variance across the three model outputs. Its fitted effect is shown in log odds.'],
]

function predict(text: string, cfg: Model) {
  text = text.replace(/[\p{White_Space}\x1c-\x1f]+/gu,' ').replace(/^ | $/g,'')
  const { features, histogram, count } = fingerprint(text, cfg.extraDigits)
  const word = project(text, cfg.word, false, cfg.gate)
  const char = project(text, cfg.char, true, cfg.gate)
  const t = Math.sqrt(sigmoid((word[3]+char[3])*cfg.register_scale + cfg.register_bias))
  const theta = cfg.weights.map((row,i)=>row.map((x,j)=>x*(1-t)+cfg.response_weights[i][j]*t))
  let structure = cfg.initial
  for (const tree of cfg.trees) {
    let node = tree[0]
    for (let j = 0; !node[5] && j < tree.length; j++) {
      node = tree[features[node[1]] <= node[2] ? node[3] : node[4]]
    }
    structure += node[0]
  }
  const r = count / (count + cfg.k)
  const raw = cfg.weights.map((_, i) => {
    const engines = [Math.fround(word[i] + cfg.word[i * stride]),
      Math.fround(char[i] + cfg.char[i * stride]), structure].map(v => clip(v, -9, 9))
    const probabilities = engines.map(sigmoid)
    const mu = mean(probabilities)
    return [...engines, mean(probabilities.map(v => (v - mu) ** 2))]
  })
  const gap = [0,1].map(j=>raw[0][j]-raw[1][j])
  const pieces = raw.map((row,i)=>{
    const w = theta[i]
    const lexical = gap.map((delta,j)=>clip(
      row[j]*w[1+j] + delta*w[5+j] + (raw[2][j]+4)*w[7+j] + .5*Math.max(0,mean(gap)-1.5)*w[9],
      -4, Math.max(row[0],row[1])<=0 ? 0 : 4))
    const variance = row[3]*w[4]
    let st = clip(row[2],-1.5,1.5)*w[3]
    if (Math.max(...lexical)<=0) st = Math.min(st,Math.max(0,-.35*(w[0]+variance+lexical[0]+lexical[1])))
    return [...lexical,st,variance].map(x=>x*r)
  })
  // The three nested targets represent any assistance, substantial edits, and generation.
  const logits = pieces.map((row, i) => row.reduce((s,x)=>s+x,0)+theta[i][0]*r)
  const ps = logits.map(sigmoid)
  for (let i = 1; i < ps.length; i++) ps[i] = Math.min(ps[i], ps[i - 1])
  if (count>=80 && Math.max(raw[0][0],raw[0][1])>0) {
    const boost = (mean(gap)>1.8 ? cfg.evidence[0]:0) + (ps[2]>.5 && ps[0]>.65 ? cfg.evidence[1]:0)
    pieces[0][0] += boost*.5
    pieces[0][1] += boost*.5
    ps[0]=sigmoid(logits[0]+boost)
    // Same capped lexical contrasts as backend/detection/wave2.py.
    const [a,b,c] = raw.map(row => (row[0]+row[1])/2)
    const margin = Math.max(a-b-t-cfg.edit_contrast[0], Math.min(raw[0][0],raw[0][1])>0
      ? a-.5*c-2*t-cfg.edit_contrast[1] : -Infinity)
    const target = Math.min(logit(cfg.thresholds['0.02']), logit(cfg.thresholds['0.05'])+2*margin)
    const extra = clip(target-logit(ps[0]),0,1.35)
    if (extra>0) {
      pieces[0][0] += extra*.5
      pieces[0][1] += extra*.5
      ps[0]=sigmoid(logit(ps[0])+extra)
    }
  }
  return {
    ps, features, histogram, count, raw: raw[0], pieces: pieces[0],
    intercept: r * theta[0][0], disagreement: Math.sqrt(raw[0][3]),
    design: [1, ...raw[0].map(x => clip(x, -3, 3))],
    z: standardize(features, cfg), match: null as number | null, adjustment: 0,
  }
}

export async function example(text: string) {
  const cfg = await model()
  const { ps, features, design } = predict(quickInput(text), cfg)
  return { version: factVersion, score: ps[0], features, design }
}

// Document-only reference pass for the offline audit. Skips sentence localization.
export async function referenceScores(masked: string) {
  return predict(masked, await model()).ps
}

type Prediction = ReturnType<typeof predict>
function standardize(x: number[], m: Model) {
  return x.map((v, i) => clip((v - m.center[i]) / Math.max(.001, m.spread[i]), -4, 4))
}

function styleSimilarity(samples: DetectorProfile['refs'], m: Model) {
  const refs = samples.map(ref => standardize(
    typeof ref === 'string' ? fingerprint(ref, m.extraDigits).features : ref, m))
  const n = refs.length
  const center = m.center.map((_, i) => mean(refs.map(v => v[i])))
  const scaleSq = center.map((u, i) => (5 + refs.reduce((s, a) => s + (a[i] - u) ** 2, 0)) / (5 + n))
  return (z: number[]) => Math.exp(-.5 * mean(z.map((v, i) => (v - center[i]) ** 2 / scaleSq[i])))
}

export async function matches(features: number[], refs: number[][]): Promise<number | null> {
  if (!refs.length) return null
  const cfg = await model()
  return styleSimilarity(refs, cfg)(standardize(features, cfg))
}

function adjust(outputs: Prediction[], profile: DetectorProfile, m: Model) {
  const n = profile.refs.length
  const similarity = styleSimilarity(profile.refs, m)
  for (const out of outputs) {
    let change = clip(out.design.reduce((s, x, i) => s + x * (profile.weights?.[i] ?? 0), 0), -.85, 0)
    if (n) {
      out.match = similarity(out.z)
      if (profile.discount !== false) change -= .65 * clip((out.match - .35) / .65, 0, 1) * n / (n + 3)
    }
    out.adjustment = change
    if (change) out.ps = out.ps.map(p => Math.min(p, sigmoid(logit(clip(p, 1e-10, 1 - 1e-10)) + change)))
  }
}

function conformal(calibration: DetectorProfile['calibration'], score: number) {
  if (!calibration || !Object.keys(calibration).length || Object.values(calibration).some(p => !p.length)) return null
  const labels: string[] = [], support: number[] = []
  const alpha = .05
  for (const [label, values] of Object.entries(calibration)) {
    const trial = label === 'Human' ? score : 1 - score
    const p = (1 + values.filter(v => v >= trial).length) / (1 + values.length)
    if (p > alpha) labels.push(label)
    support.push(values.length)
  }
  return { labels, alpha, n: Math.min(...support), support }
}

function band(score: number, intensity: number, n: number, cut: Thresholds, invalid = false,humanMax=.35): Band {
  if (invalid || n < 80) return 'Inconclusive'
  if (score > cut['0.005'] && intensity >= .70) return 'AI-Generated'
  if (humanMax > .35 && score > cut['0.05'] && intensity >= .70) return 'Moderately AI-Assisted'
  if (score > cut['0.02'] && intensity >= .46) return 'Moderately AI-Assisted'
  if (score > cut['0.05']) return 'Lightly AI-Assisted'
  if (score <= humanMax) return 'Human Written'
  return 'Inconclusive'
}

function tier(count: number, disagreement: number, label: Band): Tier {
  if (count < 80 || disagreement > .30 || label === 'Inconclusive') return 'Low'
  return count >= 220 && disagreement < .13 ? 'High' : 'Medium'
}

// Weight by Unicode code points as in Python while retaining the original UTF-16 editor offsets.
function positions(text: string) {
  const index = new Int32Array(text.length + 1)
  let offset = 0, count = 0
  for (const c of text) {
    index[offset] = count++
    offset += c.length
  }
  index[offset] = count
  return index
}

function passages(text: string, context: string, cfg: Model) {
  const previous = normalize(context, cfg.fold)
  const original = positions(text)
  let offset = 0
  const parts: string[] = []
  const sentences = spans(text).map(({ start, end }) => {
    const part = text.slice(start, end)
    const count = part.match(words)?.length ?? 0
    const excluded = !!previous && count >= 4 && previous.includes(normalize(part, cfg.fold))
    const a = original[start], b = original[end]
    if (excluded) {
      parts.push(text.slice(offset, start), ' '.repeat(b - a))
      offset = end
    }
    return { start, end, a, b, text: part, count, excluded }
  })
  if (sentences.length > 3000) throw new Error('Use up to 3,000 sentences per scan.')
  parts.push(text.slice(offset))
  const masked = parts.join('')
  const index = offset ? positions(masked) : original
  const matches = Array.from(masked.matchAll(words))
  const starts = [0]
  for (let i = 55; i + 120 <= matches.length; i += 55) starts.push(i)
  if (starts[starts.length - 1] + 120 < matches.length) starts.push(matches.length - 120)
  const windows = starts.map(i => {
    const start = i === 0 ? 0 : matches[i].index
    const end = i + 120 >= matches.length ? masked.length : matches[i + 119].index + matches[i + 119][0].length
    return { start: index[start], end: index[end], text: masked.slice(start, end) }
  })
  return { sentences, masked, windows, count: matches.length }
}

function overlap(a: number, b: number, windows: Span[]) {
  let nearest = 0, distance = Infinity, total = 0
  const hits: { i: number; weight: number }[] = []
  for (let i = 0; i < windows.length; i++) {
    const { start, end } = windows[i]
    const size = Math.min(b, end) - Math.max(a, start)
    if (size > 0) {
      hits.push({ i, weight: size })
      total += size
    }
    const d = Math.abs(start + end - a - b)
    if (d < distance) { nearest = i; distance = d }
  }
  if (!hits.length) return [{ i: nearest, weight: 1 }]
  return hits.map(({ i, weight }) => ({ i, weight: weight / total }))
}

function localize(text: string, p: number, n: number, cfg: Model) {
  const w = project(text, cfg.word, false), c = project(text, cfg.char, true)
  const x = [logit(clip(p, 1e-5, 1 - 1e-5)), w[0], w[2], c[0], c[2]]
  const damping = n / (n + cfg.line.k)
  const parts = x.map((v, i) => v * cfg.line.coef[i] * damping)
  return { estimate: sigmoid(parts.reduce((s, v) => s + v, 0) + cfg.line.offset * damping), parts }
}

// The router masks links first. Normalize quotes only on the scoring copy.
export async function detectQuick(text: string, context = '', profile?: DetectorProfile | null): Promise<Report> {
  const input=plainQuotes(text)
  const result=await detect(input,plainQuotes(context),profile)
  if(input!==text){
    for(const line of result.lines)line.text=text.slice(line.start,line.end)
  }
  return result
}

// Core for already preprocessed inputs and the historical replay.
export async function detect(text: string, context = '', profile?: DetectorProfile | null): Promise<Report> {
  const start = performance.now()
  const cfg = await model()
  const { sentences, masked, windows, count } = passages(text, context, cfg)
  const unsupported = !supported(masked)
  const warnings: string[] = []
  if (sentences.some(s => s.excluded)) warnings.push('Sentences matching the supplied context were excluded from scoring.')
  if (count < 80) warnings.push('Low confidence. Fewer than 80 original words are available.')
  if (unsupported && count) warnings.push('The reference model is for English prose. Treat this result as inconclusive.')
  if (!count) warnings.push('No original words to analyze.')
  const doc = predict(masked, cfg)
  const passagesOut = windows.length > 1 ? windows.map(w => predict(w.text, cfg)) : [doc]
  const all = windows.length > 1 ? [doc, ...passagesOut] : [doc]
  const valid = !!count && !unsupported
  const engines: Engine[] = descriptors.map(([id, name, detail], j) => ({
    id, name, detail: valid ? detail : 'Insufficient supported text.',
    score: valid ? (j < 3 ? sigmoid(doc.raw[j]) : doc.raw[j]) : null,
    weight: valid ? cfg.weights[0][j + 1] : 0, raw: valid ? doc.raw[j] : null,
    contribution: valid ? doc.pieces[j] : 0,
  }))
  if (!valid) {
    for (const out of all) out.ps = [.5, .5, .5]
    doc.intercept = 0
  } else if (profile) {
    adjust(all, profile, cfg)
    if (all.some(out => out.adjustment)) {
      engines.push({ id: 'profile', name: 'Profile adjustment', score: doc.match,
        weight: 1, contribution: doc.adjustment, detail: 'Bounded local adjustment. A mismatch cannot raise the global score.' })
    }
  }
  const score = doc.ps[0], intensity = mean(doc.ps)
  const predictionSet = valid ? conformal(profile?.calibration, score) : null
  if (predictionSet && predictionSet.n < 19) warnings.push('Too few held-out examples for a narrow profile prediction set.')
  const decision = band(score, intensity, count, cfg.thresholds, unsupported,cfg.human_max)
  if (decision === 'Inconclusive' && count >= 80 && !unsupported) {
    warnings.push('The evidence is too mixed for a verdict. Open Lines to see which passages differ.')
  }
  const shifts = passagesOut.map((w, i) => i === 0 ? 0 :
    1 - Math.exp(-.6 * Math.sqrt(mean(w.z.map((x, k) => (x - passagesOut[i - 1].z[k]) ** 2)))))
  const lines: Line[] = sentences.map((sentence, index) => {
    const { a, b, text: part, excluded, count: n } = sentence
    const invalid = excluded || unsupported || !n
    const hits = overlap(a, b, windows)
    const avg = (get: (row: Prediction, i: number) => number) =>
      hits.reduce((s, h) => s + h.weight * get(passagesOut[h.i], h.i), 0)
    const p = [0, 1, 2].map(k => avg(row => row.ps[k]))
    const disagreement = avg(row => row.disagreement)
    const drift = invalid ? 0 : avg((_, i) => shifts[i])
    const match = invalid || doc.match === null ? null : avg(row => row.match!)
    const short = n < 80
    let lineScore = .5, label: Band = 'Inconclusive'
    const reasons: string[] = []
    if (excluded) reasons.push('Matched supplied context. This sentence does not count toward the document score.')
    else if (invalid) reasons.push('Insufficient supported text for a local estimate.')
    else {
      const { estimate, parts } = localize(part, p[0], n, cfg)
      lineScore = count < 80 ? .5 + (estimate - .5) * (count / (count + cfg.k)) : estimate
      label = band(lineScore, mean(p), windows.length > 1 ? Math.max(n, 120) : count, cfg.line.thresholds)
      const contributions = [0, 1, 2].map(j => avg(row => row.pieces[j]))
      const main = contributions.reduce((best, x, i) => Math.abs(x) > Math.abs(contributions[best]) ? i : best, 0)
      reasons.push(
        n + ' words in ' + hits.length + ' overlapping window(s). Short spans shrink toward 50%.',
        'Surrounding passage estimate ' + Math.round(p[0] * 100) + '%.',
        'Context ' + signed(parts[0]) + ', local word patterns ' + signed(parts[1] + parts[2]) +
          ', character patterns ' + signed(parts[3] + parts[4]) + ' log odds. The local model was fitted on joined human and generated paragraphs.',
        (part.split(',').length - 1) + ' commas, ' + (part.split(';').length - 1) + ' semicolons and ' +
          (part.split('—').length - 1) + ' long dashes. Punctuation alone cannot identify an author.',
        descriptors[main][1] + ' contributed ' + signed(contributions[main]) + ' log odds in this context.',
      )
      if (short) reasons.push('Low confidence (short span).')
      if (drift > .35) reasons.push('The surrounding writing style changes here. A topic change can have the same effect.')
    }
    return {
      index, start: sentence.start, end: sentence.end, text: part, words: n, score: lineScore,
      confidence: tier(n, disagreement, label), band: label, short, excluded, voice_match: match,
      drift, reasons, curvature: null, disagreement, tokens: [],
    }
  })
  const assessed = lines.filter(l=> !l.excluded && l.words)
  const support = assessed.reduce((sum,l)=>sum+l.score*l.words,0) / Math.max(1,assessed.reduce((s,l)=>s+l.words,0))
  const [a,b,c,d,e,f] = cfg.extent
  const total = assessed.reduce((s,l)=>s+l.words,0)
  const strong = assessed.reduce((s,l)=>s+(l.score>cfg.line.thresholds['0.05'] ? l.words : 0),0)/Math.max(1,total)
  let gap=0, fraction=0, high=0, low=0, mass=0, sum=0
  for(let i=0;i<assessed.length-3;i++){
    const line=assessed[i]
    mass+=line.words
    sum+=line.words*line.score
    if(i<2 || Math.min(mass,total-mass)<Math.max(50,.2*total)) continue
    const left=sum/mass,right=(support*total-sum)/(total-mass)
    if(Math.abs(left-right)>gap){
      gap=Math.abs(left-right)
      high=Math.max(left,right)
      low=Math.min(left,right)
      fraction=(left>right?mass:total-mass)/total
    }
  }
  const ramp=(x:number)=>Math.min(1,Math.max(0,5*x))
  const shift=ramp(gap-.4)*ramp(.5-low)*ramp(high-.5)
  const continuous=sigmoid(a+b*score+(c+f*intensity)*intensity+d*support+e*strong)
  const humanShare = assessed.filter(l=>l.score<=.35).length / Math.max(assessed.length,1)
  const enough = valid && count>=80 && assessed.length>0
  const involvement = enough ? Math.min(1-.7*humanShare, continuous*(1-shift)+shift*(support+fraction)/2) : null
  const id = Array.from(crypto.getRandomValues(new Uint8Array(16)), v => v.toString(16).padStart(2, '0')).join('')
  return {
    id, score, intensity, involvement, span_fraction: enough?support:null, band: decision, confidence: tier(count, doc.disagreement, decision),
    quickEvidence: enough ? { substantial: doc.ps[1], generation: doc.ps[2] } : undefined,
    calibrated: count >= 80 && !unsupported && !profile, words: text.match(words)?.length ?? 0,
    lines, engines, warnings, elapsed_ms: Math.round((performance.now() - start) * 10) / 10,
    voice_match: doc.match, disagreement: doc.disagreement, intercept: doc.intercept,
    thresholds: cfg.thresholds, conformal: predictionSet, histogram: fingerprint(masked,cfg.extraDigits).histogram,
    baseline: cfg.baseline, ranks: null, version: cfg.version,
  }
}
