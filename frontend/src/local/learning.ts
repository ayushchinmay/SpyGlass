import type { Sample, Fact } from './storage'
import { matches, alertThreshold } from './detector'

export type State = {refs:number[][];weights:number[];discount:boolean;calibration?:Record<string,number[]>}
type Document = Sample & {fact:Fact}
const mean=(values:number[])=>values.reduce((a,b)=>a+b,0)/values.length
const positive=(doc:Document)=>Number(doc.label!=='human')
const sigmoid=(z:number)=>1/(1+Math.exp(-z))
function logit(p:number){
  const q=Math.min(1-1e-10,Math.max(1e-10,p))
  return Math.log(q/(1-q))
}
const dot=(x:number[],w:number[])=>x.reduce((acc,v,i)=>acc+v*w[i],0)

// Penalize every departure from the frozen global prediction. Recompute from verified
// documents on every change, so rollback is exact and a repeated label has no extra weight.
function fit(rows:Document[]){
  const ridge=12/(1+rows.length/60)
  const rate=1/(ridge+.25*rows.reduce((total,{fact})=>total+dot(fact.design,fact.design),0))
  const low=[-.6,-.25,-.25,-.25,-.25]
  let w=[0,0,0,0,0]
  for(let i=0;i<400;i++){
    const gradient=w.map(v=>v*ridge)
    for(const row of rows){
      const {score,design}=row.fact
      const error=sigmoid(logit(score)+dot(design,w))-positive(row)
      for(let j=0;j<5;j++) gradient[j]+=design[j]*error
    }
    const updated=w.map((v,j)=>Math.max(low[j],Math.min(j ? .25 : .6,v-rate*gradient[j])))
    const diff=Math.max(...w.map((v,j)=>Math.abs(v-updated[j])))
    w=updated
    if(diff<1e-8) break
  }
  return w
}
async function adjusted(doc:Document,state:State){
  const {score,features,design}=doc.fact
  const match=await matches(features,state.refs)
  const n=state.refs.length
  const discount=match==null||!state.discount?0:-.65*Math.min(1,Math.max(0,(match-.35)/.65))*n/(n+3)
  return Math.min(score,sigmoid(logit(score)+Math.min(0,Math.max(-.85,dot(design,state.weights)))+discount))
}

export async function learn(rows:Sample[]) {
  const docs=rows.filter((r):r is Document=>!!r.fact)
  const groups=[0,1].map(n=>docs.filter(d=>positive(d)===n).sort((a,b)=>a.key<b.key?-1:a.key>b.key?1:0))
  const enough=docs.length>=10 && groups.every(g=>g.length>=3)
  const train:Document[]=[],validation:Document[]=[],cal:Document[]=[]
  for(const g of groups){
    const k=enough?Math.max(1,Math.floor(g.length/5)):0
    validation.push(...g.slice(0,k));cal.push(...g.slice(k,2*k));train.push(...g.slice(2*k))
  }
  const state:State={refs:train.filter(d=>!positive(d)).map(d=>d.fact.features),weights:[0,0,0,0,0],discount:true}
  const metrics={brier_before:null as number|null,brier_after:null as number|null,fpr_before:null as number|null,fpr_after:null as number|null}
  if(!enough) return {tier:docs.length?1:0,metrics,state,accepted:null}
  state.weights=fit(train)
  const before=validation.map(d=>d.fact.score),after=await Promise.all(validation.map(d=>adjusted(d,state)))
  const brier=(ps:number[])=>mean(ps.map((p,i)=>(p-positive(validation[i]))**2))
  const threshold=await alertThreshold()
  const fpr=(ps:number[])=>mean(ps.filter((_,i)=>!positive(validation[i])).map(p=>Number(p>threshold)))
  metrics.brier_before=brier(before); metrics.brier_after=brier(after)
  metrics.fpr_before=fpr(before); metrics.fpr_after=fpr(after)
  const accepted=metrics.brier_after<=metrics.brier_before && metrics.fpr_after<=metrics.fpr_before
  if(!accepted){state.weights.fill(0);state.discount=false}
  state.calibration={Human:[],'Assisted or generated':[]}
  for(const doc of cal){
    const p=await adjusted(doc,state)
    if(positive(doc)) state.calibration['Assisted or generated'].push(1-p)
    else state.calibration.Human.push(p)
  }
  return {tier:accepted?2:1,metrics,state,accepted}
}
