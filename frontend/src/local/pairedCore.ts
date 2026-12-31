import type { Band, Report } from '../api'

export const version = 'SG-3.0-ONNX'
export const registers = ['narrative_prose','professional_writing','prompt_response'] as const
export type Register = typeof registers[number]
export type RegisterChoice = Register | 'auto'
export type Mode = 'strict'|'balanced'|'conservative'
export type Shifts = Record<Mode,Record<Register,number>>
export type Curve = { temperature:number; alert:number; quantile:number; nHuman:number; n:number }
type Curves = Record<Register,Curve>
export type Evidence = { logits:number[]; lineLogits:number[][]; curves:Curves; windows:number; device:string;
  segmentIntensity?:number; segments?:number; shifts?:Shifts; modelHash?:string; calibrationHash?:string }
export type Paired = Evidence & { register:Register; choice:RegisterChoice; auto:Register; instant:number; eligible:boolean }
const labels:Band[] = ['Human Written','Lightly AI-Assisted','Moderately AI-Assisted','AI-Generated']
const sigmoid = (x:number) => 1 / (1 + Math.exp(-x))
const best = (xs:number[]) => xs.indexOf(Math.max(...xs))

export function alertBand(score:number,extent:number,generated:boolean):Band {
  if(score>=.65 || extent>=.5) return generated && score>=.65 && extent>=.5
    ? 'AI-Generated' : 'Moderately AI-Assisted'
  return score>=.35?'Lightly AI-Assisted':'Human Written'
}
const countWords=(r:Report)=>r.lines.reduce((n,l)=>n+(l.excluded?0:l.words),0)
export const balancedCut=(r:Report)=>(r.thresholds['0.05']+r.thresholds['0.02'])/2

// Frozen on calibration/development groups only. Keep the previous decision
// path for profiles, unsupported input, old reports and other detectors.
export const reviewCut = .707
export function balancedEvidence(r:Report, signal=r.score){
  return r.balancedPolicy==='document-span-v1' && r.span_fraction!=null
    ? .8*signal + .2*r.span_fraction : null
}
export function balancedAlert(r:Report, signal=r.score){
  const evidence=balancedEvidence(r,signal)
  return signal>balancedCut(r) || (evidence!=null && evidence>reviewCut)
}

export function instantMode(r:Report,mode:Mode):Report {
  const base=r.instantBase??{band:r.band,involvement:r.involvement??null,confidence:r.confidence}
  const n=countWords(r)
  const provisional=mode==='strict' && n>=60 && n<80 && r.engines[0]?.score!=null
  const eligible=base.involvement!=null
  const extent=base.involvement??r.intensity
  const high=alertBand(r.score,extent,r.intensity>=.70)
  const cutoff=mode==='balanced'?balancedCut(r):r.thresholds['0.02']
  const band=mode==='strict' && (eligible||provisional)
    ? provisional && high==='Human Written' ? 'Inconclusive' : high
    : eligible && r.score<=cutoff && base.band!=='Human Written' ? 'Inconclusive' : base.band
  const involvement=mode==='strict' && (eligible||provisional)?Math.max(r.score,extent):base.involvement
  const result:Report={...r,instantBase:base,sensitivity:mode,provisional,band,involvement,extent:eligible||provisional?extent:undefined,
    balancedPolicy:undefined,
    confidence:band!==base.band||provisional?'Low':base.confidence}
  if(mode==='balanced' && eligible && n>=80 && !r.paired && r.calibrated &&
     r.version==='SG-2.3' && r.span_fraction!=null && Number.isFinite(r.span_fraction)){
    result.balancedPolicy='document-span-v1'
    if((band==='Inconclusive'||band==='Human Written') && balancedAlert(result)){
      result.band='Lightly AI-Assisted'
      result.confidence='Low'
    }
  }
  return result
}

export function policyScores(logits:number[],curve:Curve,shift:number){
  const adjusted=logits.map((v,i)=>i===0?v-shift:i>=2&&i<=4?v-shift*curve.temperature:v)
  const p=classify(adjusted,curve)
  return {...p,band:alertBand(p.score,p.intensity,best(p.probs.slice(1))===2)}
}

export function readCurves(data:{version:string;registers:Curves}):Curves {
  if(data.version!==version) throw Error('Unexpected calibration version')
  for(const name of registers){
    const c = data.registers[name]
    if(!c || !Number.isFinite(c.temperature) || c.temperature<=0 ||
      ![c.alert,c.quantile].every(x=>Number.isFinite(x)&&x>=0&&x<=1) ||
      ![c.n,c.nHuman].every(x=>Number.isSafeInteger(x)&&x>=0) || c.nHuman>c.n)
      throw Error('Invalid calibration curve')
  }
  return data.registers
}

export function classify(logits:number[], curve:Curve) {
  const scaled = logits.slice(1,5).map(x=>x/curve.temperature)
  const weights = scaled.map(x=>Math.exp(x-Math.max(...scaled)))
  const sum = weights.reduce((a,b)=>a+b,0)
  const probs = weights.map(x=>x/sum)
  const score = 1-probs[0]
  const plausible = labels.filter((_,i)=>1-probs[i]<=curve.quantile)
  const ai = labels[best(probs.slice(1))+1]
  const band:Band = curve.nHuman<39 ? 'Inconclusive'
    : score>curve.alert && plausible.includes(ai) ? ai
    : best(probs)===0 && plausible.includes(labels[0]) ? labels[0] : 'Inconclusive'
  return { band, score, intensity:sigmoid(logits[0]), plausible, probs }
}

// Divide the vote for each covered token equally across overlapping windows.
// Approximate sentence boundaries from tokenizer lengths, never from gold labels.
export function aggregate(n:number, starts:number[], windows:number[][], lengths:number[]) {
  const coverage = new Uint16Array(n)
  for(const s of starts) for(let i=s;i<Math.min(n,s+190);i++) coverage[i]++
  const prefix = new Float64Array(n+1)
  for(let i=0;i<n;i++) prefix[i+1]=prefix[i]+1/coverage[i]
  const average = (from:number,to:number) => {
    const result = Array(8).fill(0) as number[]
    if(to<=from) return []
    for(let j=0;j<starts.length;j++){
      const a=Math.max(from,starts[j]), b=Math.min(to,starts[j]+190)
      if(a>=b) continue
      const weight = (prefix[b]-prefix[a])/(to-from)
      for(let k=0;k<8;k++) result[k]+=weight*windows[j][k]
    }
    return result
  }
  const logits=average(0,n)
  const total=lengths.reduce((a,b)=>a+b,0)
  let count=0, start=0
  const lineLogits=lengths.map(len=>{
    count+=len
    const end=Math.round(count*n/Math.max(total,1))
    const raw=average(start,end)
    start=end
    return raw.length ? raw : logits
  })
  return {logits,lineLogits}
}

export function recalibrate(report:Report, choice:RegisterChoice, mode:Mode=report.sensitivity??'balanced'):Report {
  const raw=report.paired
  if(!raw) return report
  const register=choice==='auto'?raw.auto:choice
  const curve=raw.curves[register]
  const shift=raw.shifts?.[mode][register]
  const base=classify(raw.logits,curve)
  const decision=shift===undefined ? base : policyScores(raw.logits,curve,shift)
  const {band,score,probs}=decision
  const {plausible}=base
  const provisional=shift!==undefined && mode==='strict' && countWords(report)>=60 && countWords(report)<80
  const display=raw.eligible||provisional
  const intensity=raw.segmentIntensity??sigmoid(raw.logits[0])
  const ring=shift===undefined?intensity:mode==='strict'?Math.max(score,decision.intensity):decision.intensity
  const disagreement=Math.abs(score-raw.instant)
  // A common logit offset reconciles word-weighted spans to the extent head
  // while preserving sentence order and [0,1] bounds.
  const used=report.lines.map(l=>l.excluded?0:l.words)
  const mass=used.reduce((x,y)=>x+y,0)
  let lo=-64,hi=64
  for(let k=0;k<42;k++){
    const mid=(lo+hi)/2
    const total=raw.lineLogits.reduce((s,v,i)=>s+used[i]*sigmoid(v[0]+mid),0)
    if(total<intensity*mass) lo=mid
    else hi=mid
  }
  const lines=report.lines.map((line,i)=>{
    if(!used[i]) return line
    const row=raw.lineLogits[i]
    const local=shift===undefined?classify(row,curve):policyScores(row,curve,shift)
    const reasons=[
      raw.segments?'Nearby paragraphs are scored separately to limit spillover across blank lines.':
        raw.windows===1?'All sentences share one neural window.':
        'Nearby tokens contribute through overlapping windows. Sentence boundaries are approximate.',
      'The word-weighted mean of line scores matches the passage estimate in Engine breakdown.',
      'This is contextual evidence. The sentence has no independent authorship verdict.',
    ]
    return {...line,band:display?local.band:'Inconclusive' as Band,score:sigmoid(row[0]+(lo+hi)/2),reasons,
      confidence:'Low' as const,disagreement}
  })
  return {...report,paired:{...raw,choice,register},lines,score,intensity,
    sensitivity:shift===undefined?undefined:mode,provisional,extent:display?decision.intensity:undefined,
    involvement:display?ring:null,span_fraction:display?intensity:null,
    band:display&&!(provisional&&band==='Human Written')?band:'Inconclusive',
    calibrated:raw.eligible&&curve.nHuman>=39,disagreement,intercept:0,
    confidence:!raw.eligible||band==='Inconclusive'||plausible.length!==1||disagreement>.3?'Low':'Medium',
    thresholds:shift===undefined?{'0.025':curve.alert}:{'review':.35,'strong':.65},conformal:raw.eligible?{labels:plausible,alpha:.05,n:curve.n}:null,
    version,engines:[{id:'paired',name:'Paired-edit classifier',score,weight:1,contribution:0,
      detail:'Register-adjusted decision signal. Class scores in increasing edit order '+
        probs.map(v=>(100*v).toFixed(1)+'%').join(' / ')+'.'},
      {id:'instant',name:'SG-2.3 statistical comparison',score:raw.instant,weight:0,contribution:0,
        detail:'Independent baseline. It does not change the neural verdict.'},
      ...report.engines.filter(x=>x.id==='desklib')]}
}

export function withEvidence(report:Report, raw:Evidence, choice:RegisterChoice) {
  const auto=registers[best(raw.logits.slice(5))]
  const warnings=report.warnings.filter(w=>!w.startsWith('The evidence is too mixed')&&!w.includes('profile prediction'))
  warnings.push('Research model. Nearby sentences share evidence and can be falsely flagged.')
  return recalibrate({...report,warnings,paired:{...raw,instant:report.score,choice,auto,register:auto,
    eligible:report.involvement!=null}},choice)
}
