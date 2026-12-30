/** Run from repo root. Offline, development references only for calibration.
 * Run --pilot first. Full output contains counts and model fingerprints, never text. */
import { build } from 'esbuild'
import { createHash } from 'node:crypto'
import assert from 'node:assert/strict'
import { appendFileSync, existsSync, mkdirSync, readFileSync as read, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { performance } from 'node:perf_hooks'

const pilot = process.argv.includes('--pilot')
const sha = x => createHash('sha256').update(x).digest('hex')
function* rows(path) {
  for(const line of read(path,'utf8').split('\n')) if(line.trim()) yield JSON.parse(line)
}
const bundle = await build({stdin:{resolveDir:resolve('frontend/src/local'),
  contents:"export * from './detector'; export * from './noise'; export * from './pairedCore'; export {key} from './storage'; export {supported,words} from './detectorFeatures'"},
  bundle:true,write:false,platform:'node',format:'esm'})
const js = bundle.outputFiles[0].contents
const api = await import('data:text/javascript;base64,'+Buffer.from(js).toString('base64'))
const binary = read('frontend/public/model/spyglass.bin')
globalThis.fetch = async url => {
  assert.equal(url.href,'https://offline.invalid/model/spyglass.bin')
  return new Response(binary)
}
api.setBase('https://offline.invalid')
// Small regression test with no licensed corpus dependency.
const quote='“You’re on the wrong platform,” said the conductor.\n'
const suffix='I packed my suitcase and checked the board at the far end of the station. '.repeat(7).trim()
const smart=quote+suffix, plain=api.plainQuotes(smart)
assert.equal(smart.length,plain.length)
assert.equal(await api.key(smart),await api.key(plain))
assert.deepEqual(await api.example(smart),await api.example(plain))
assert.equal(api.quickInput('“https://example.org” next'),api.quickInput('"https://example.org" next'))
const withContext=await api.detectQuick(smart,api.plainQuotes(quote))
assert.equal(withContext.lines[0].text,quote.trim())
assert.equal(withContext.lines[0].excluded,true)
assert.equal(withContext.lines[1].excluded,false)
assert.equal(withContext.score,(await api.detectQuick(plain,quote)).score)
if(process.argv.includes('--smoke')){
  console.log('Offline Quick quote, context and profile checks passed.')
  process.exit(0)
}
const stamp = {model:sha(binary),code:sha(js),protocol:sha(read(import.meta.filename))}
function saveReport(path, result){
  if(!existsSync(path)){
    writeFileSync(path,JSON.stringify(result,null,2)+'\n',{flag:'wx'})
    return
  }
  // Preserve the original benchmark. Replays check the values even if the
  // source has since been reorganized. Don't replace an earlier run silently.
  const prior=JSON.parse(read(path,'utf8'))
  assert.equal(prior.stamp.model,result.stamp.model)
  assert.deepEqual({...result,stamp:prior.stamp},prior)
  console.log('Reproduced',path)
}
const cacheDir = 'eval/cache/reliability'
mkdirSync(cacheDir,{recursive:true})
const cacheFile = cacheDir+'/'+sha(JSON.stringify(stamp))+'.jsonl'
const cache = new Map(existsSync(cacheFile) ? rows(cacheFile) : [])
async function cached(key,compute){
  if(cache.has(key)) return cache.get(key)
  const v = await compute()
  appendFileSync(cacheFile,JSON.stringify([key,v])+'\n')
  cache.set(key,v)
  return v
}
const fold = r => parseInt(r.group.slice(0,8),16)%5
const clean = t => api.maskSources(t).trimEnd()
const key = t => sha(t.normalize('NFKC').toLowerCase().replace(/\s+/gu,' ').trim())
const eligible = t => api.supported(t) && (t.match(api.words)?.length??0)>=80
const prohibited = new Set(), hashes = new Set()
function exclude(r){
  for(const id of [r.group,r.cluster,r.unit]) if(id) prohibited.add(id)
  hashes.add(key(clean(r.text)))
}
const reference = []
for(const file of ['train','fit','cal','audit']){
  for(const r of rows('eval/rows/'+file+'.jsonl')){
    if(file==='audit' && (r.source!=='BEEMO'||fold(r)===4)) continue
    exclude(r)
    if(file==='cal' || file==='audit' && fold(r)===3 && r.level===0){
      const text=clean(r.text)
      if(r.level!==3 && eligible(text)) reference.push({source:r.source,level:r.level,text})
    }
  }
}
for(const r of rows('data/sg32/development.jsonl')) exclude(r)
const groups = new Map()
let overlaps=0, ineligible=0
for(const r of rows('data/sg30/test.jsonl')){
  assert.ok(r.group && [0,1,2,3].includes(r.level))
  // Only GRADTEX and BEEMO include an additional near-duplicate cluster.
  const cluster=r.cluster??r.group
  if(r.source==='BEEMO')assert.equal(fold(r),4)
  const text=clean(r.text)
  if(!eligible(text)){ineligible++;continue}
  if(prohibited.has(r.group)||prohibited.has(cluster)||hashes.has(key(text))){overlaps++;continue}
  const cell=r.source+'/'+r.level
  if(!groups.has(cell))groups.set(cell,new Map())
  const members=groups.get(cell)
  const order=sha('sg-reliability-1/'+cluster), tie=sha(text)
  if(!members.has(order)||members.get(order).tie>tie)
    members.set(order,{order,tie,text,cell,level:r.level})
}
const sample = [...groups.values()].flatMap(g=>[...g.values()]
  .sort((a,b)=>a.order.localeCompare(b.order)).slice(0,pilot?1:150))
console.log({pilot,references:reference.length,cells:groups.size,n:sample.length,overlaps,ineligible})
assert.ok(groups.size>0 && sample.length)
const started=performance.now()
const selection=sha(sample.map(t=>t.tie).join(''))
const labels=['Human Written','Lightly AI-Assisted','Moderately AI-Assisted','AI-Generated','Inconclusive']
if(process.argv.includes('--verify-quotes')){
  const archive=JSON.parse(read('eval/results/quick-reliability.json','utf8'))
  assert.equal(archive.stamp.model,stamp.model)
  assert.equal(archive.selection,selection)
  assert.deepEqual(archive.labels,labels)
  const totals=Object.fromEntries(Object.entries(archive.totals).map(([k,v])=>[k,[...v.baseline]]))
  const modes=['balanced','strict','conservative']
  const changed=Object.fromEntries(modes.map(m=>[m,{before:0,after:0}]))
  let pairs=0
  for(const {level,text} of sample){
    const plain=api.plainQuotes(text)
    if(plain===text)continue
    pairs++
    const before=await api.detect(text), after=await api.detectQuick(text), control=await api.detectQuick(plain)
    for(const r of [after,control]){
      assert.ok(r.involvement!=null && r.version==='SG-2.3')
      assert.ok(r.lines.every(l=>l.text===(r===after?text:plain).slice(l.start,l.end)))
    }
    assert.equal(after.score,control.score)
    assert.deepEqual(after.quickEvidence,control.quickEvidence)
    assert.equal(after.involvement,control.involvement)
    assert.deepEqual(after.lines.map(l=>l.score),control.lines.map(l=>l.score))
    for(const m of modes){
      const band=r=>api.instantMode(r,m).band
      const a=band(before), b=band(after), c=band(control)
      changed[m].before+=Number(a!==c)
      changed[m].after+=Number(b!==c)
      if(m==='balanced'){
        totals[level][labels.indexOf(a)]--
        totals[level][labels.indexOf(b)]++
      }
    }
  }
  assert.ok(pairs>0)
  assert.ok(modes.every(m=>changed[m].after===0))
  const result={selection,stamp,pairs,changed,labels,totals}
  saveReport('eval/results/quick-typography.json',result)
  console.log(result)
  process.exit(0)
}

// Compare equal upper-tail percentiles for any involvement, light-only evidence
// and generation. Budget the actual union in each of the original populations.
const features = ([p,q,g]) => [p,p-q,g]
const partition = s => ['BEEMO','GRADTEX','ELLIPSE'].includes(s)?s:'external'
const human = {}, edits=[]
const seen = new Set()
for(const r of reference){
  const label=r.source+'/'+r.level
  if(pilot && seen.has(label))continue
  seen.add(label)
  const heads=await cached('ref/'+sha(r.text),()=>api.referenceScores(r.text))
  assert.ok(heads.length===3 && heads.every(v=>Number.isFinite(v)&&v>=0&&v<=1))
  if(r.level===0)(human[partition(r.source)]??=[]).push(features(heads))
  else edits.push(heads[2])
}
const ascending=(a,b)=>a-b
const domains=Object.entries(human).map(([source,h])=>({
  source,h,columns:[0,1,2].map(i=>h.map(v=>v[i]).sort(ascending)),
  budget:Math.floor(h.length*(source==='BEEMO'?.03:.035))
}))
assert.equal(domains.length,4)
const upper = (sorted,alpha)=>sorted[Math.ceil((sorted.length+1)*(1-alpha))-1]??1
const limits = a => [0,1,2].map(j=>Math.max(...domains.map(d=>upper(d.columns[j],a))))
const exceeds=(v,c)=>v.some((x,i)=>x>c[i])
const count=(d,c)=>d.h.filter(v=>exceeds(v,c)).length
// Only consider empirical order statistics. Ties at the cutoff abstain.
const rates=[0,...domains.flatMap(d=>d.h.map((_,i)=>(i+1)/(d.h.length+1)))].sort(ascending)
let lo=0,hi=rates.length
while(lo+1<hi){
  const mid=(lo+hi)>>1, c=limits(rates[mid])
  if(domains.every(d=>count(d,c)<=d.budget))lo=mid
  else hi=mid
}
const cuts=limits(rates[lo])
const generated=Math.max(limits(.005)[2],upper(edits.sort(ascending),.02))
const calibration={cuts,generated,edits:edits.length,
  human:domains.map(d=>({source:d.source,n:d.h.length,budget:d.budget,flagged:count(d,cuts)}))}
console.log(calibration)
// Historical candidate evaluated only here. Never imported by the editor.
function historicalRule(r,baseline){
  const promote=r.involvement>=.45&&r.span_fraction>=.45
  if(r.score>api.balancedCut(r))return baseline===1&&promote?2:baseline
  if(baseline===0)return 0
  const positive=r.engines.filter(e=>['words','characters','structure'].includes(e.id)&&e.contribution>0).length
  const n=r.lines.reduce((s,l)=>s+(l.excluded?0:l.words),0)
  return r.score>=.60&&n>=160&&positive>=2&&r.intensity>=.45&&r.span_fraction>=.40&&r.disagreement<=.15
    ? promote?2:1 : 4
}
function decide(r){
  assert.equal(r.version,'SG-2.3')
  assert.ok(r.score>=0 && r.score<=1)
  assert.ok(r.involvement!=null && r.quickEvidence)
  const {substantial:q,generation:g}=r.quickEvidence,p=r.score
  const index=b=>{const n=labels.indexOf(b);assert.ok(n>=0);return n}
  const baseline=p<=(r.thresholds['0.05']+r.thresholds['0.02'])/2 && r.band!==labels[0]?4:index(r.band)
  const rule=historicalRule(r,baseline)
  const calibrated=exceeds(features([p,q,g]),cuts) ? g>generated ? 3 : p-q>q ? 1 : 2
    : r.band===labels[0]?0:4
  return {baseline,rule,calibrated}
}
const flagged=i=>i>0&&i<4
const cells={}, totals={}, formats={}
let i=0
for(const t of sample){
  const readBands=async text=>{
    const r=await api.detect(text)
    const v=decide(r)
    if(pilot)assert.deepEqual(await api.referenceScores(text),[r.score,r.quickEvidence.substantial,r.quickEvidence.generation])
    return v
  }
  const predict=text=>cached(sha(JSON.stringify(calibration))+'/'+sha(text),()=>readBands(text))
  const actual=await predict(t.text)
  for(const [name,b] of Object.entries(actual)){
    for(const obj of [cells[t.cell]??={},totals[t.level]??={}]) (obj[name]??=[0,0,0,0,0])[b]++
  }
  if(i++%5===0)for(const [name,text] of [
    ['spacing',t.text.replace(/[ \t]+/g,'  ')],
    ['quotes',t.text.replace(/[‘’]/gu,"'").replace(/[“”]/gu,'"')],
    ['citation',clean(t.text+'\nSource: https://example.org/2020/test')]
  ]){
    if(text===t.text && name!=='citation')continue
    const other=await predict(text)
    for(const [method,b] of Object.entries(other)){
      const stat=((formats[name]??={})[method]??={n:0,verdictChanges:0,flagChanges:0})
      stat.n++;stat.verdictChanges+=Number(b!==actual[method]);stat.flagChanges+=Number(flagged(b)!==flagged(actual[method]))
    }
  }
  if(i%500===0)console.log('scored',i,Math.round((performance.now()-started)/1000),'s')
}
const result={stamp,selection,n:sample.length,overlaps,ineligible,
  labels,calibration,totals,cells,formats}
console.log({totals,formats,seconds:Math.round((performance.now()-started)/1000)})
if(!pilot)saveReport('eval/results/quick-reliability.json',result)
