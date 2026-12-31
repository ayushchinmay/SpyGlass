import type { Report } from '../api'
import type { Mode, Register } from './pairedCore'
import { alertBand, balancedAlert } from './pairedCore'

export type Target='human'|'assisted'|'generated'|'review'
export type Features={
  engine:'quick'|'paired'|'local34'|'python'
  mode:Mode
  register:Register|'unknown'
  signal:number
  extent:number
  generation?:number
  editing?:number
}
export type Rating=Features & {correction:Target}
export type Ledger={rows:Rating[];start:number}
export type Action={action:'read'|'reset'|'clear'}|{action:'rate';row:Rating}

export function same(a:Features,b:Features){
  return a.engine===b.engine && a.mode===b.mode && a.register===b.register &&
    a.signal===b.signal && a.extent===b.extent && a.generation===b.generation && a.editing===b.editing
}
export function update(old:Ledger,cmd:Action):Ledger{
  if(cmd.action==='clear')return {rows:[],start:0}
  if(cmd.action==='reset')return {...old,start:old.rows.length}
  if(cmd.action!=='rate')return old
  const row=cmd.row
  const rows=old.rows.slice()
  const i=rows.findIndex(r=>same(r,row))
  if(i>=0)rows.splice(i,1)
  rows.push(row)
  return {rows,start:old.start-Number(i>=0 && i<old.start)}
}

export function features(r:Report):Features {
  return {engine:r.paired?'paired':r.sensitivity?'quick':'python', mode:r.sensitivity??'balanced',
    register:r.paired?.register??'unknown',signal:r.score,extent:r.extent??r.involvement??r.intensity}
}
export function target(label:string):Target{
  return label==='Human Written'?'human':label==='AI-Generated'?'generated':
    label.endsWith('AI-Assisted')?'assisted':'review'
}

// Intercept-only L2 logistic calibration. Never learn from an adjusted score.
// A confirmed abstention records no direction. Reset archives previous observations.
function shift(p:number,b:number){
  return p/(p+(1-p)*Math.exp(-b))
}
export function personal(ledger:Ledger,x:Features){
  const rows=ledger.rows.slice(ledger.start).filter(r=>r.engine===x.engine && r.mode===x.mode)
  let offset=0
  if(rows.length>=5)for(let i=0;i<6;i++){
    let gradient=6*offset, curvature=6
    for(const row of rows){
      if(row.correction==='review')continue
      const p=shift(row.signal,offset)
      gradient+=p-Number(row.correction!=='human')
      curvature+=p*(1-p)
    }
    offset=Math.min(.35,Math.max(-.35,offset-gradient/curvature))
  }
  return {n:rows.length,offset,signal:offset===0?x.signal:shift(x.signal,offset),
    saved:rows.find(r=>same(r,x))?.correction}
}

export function personalBand(r:Report,p:number){
  if(r.score===p || r.involvement==null || r.provisional)return r.band
  if(r.sensitivity==='strict'||r.paired?.shifts){
    return alertBand(p,r.extent??r.intensity,r.paired ? r.band==='AI-Generated' : r.intensity>=.70)
  }
  // Preserve the underlying verdict and severity unless the alert boundary is crossed.
  const above=(score:number)=>r.sensitivity==='balanced' ? balancedAlert(r,score) :
    score>r.thresholds[r.sensitivity==='conservative'?'0.02':'0.05']
  if(above(p) && !above(r.score))return 'Lightly AI-Assisted'
  if(!above(p) && above(r.score) && target(r.band)!=='human')return 'Inconclusive'
  return r.band
}

export function localBand(label:string,raw:number,p:number,proposal:string){
  if(p>=.55 && raw<.55)return proposal
  if(p<.55 && raw>=.55)return 'Possible AI / Review'
  if(p>=.30 && raw<.30)return 'Possible AI / Review'
  return label
}
