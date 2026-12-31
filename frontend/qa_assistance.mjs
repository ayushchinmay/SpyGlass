/** Recheck frozen, private controls before aggregating review diagnostics.
 * Run from repo root. Supply a directory with sample.json and quick.jsonl.
 * Never save source passages, snippets or identifying keys in public results.
 */
import { build } from 'esbuild'
import {createHash} from 'node:crypto'
import {readFileSync,existsSync,appendFileSync} from 'node:fs'
import {resolve,join} from 'node:path'
import assert from 'node:assert/strict'
import { freemem } from 'node:os'
const path=process.argv[2]
assert.ok(path && (path==='--splices'||!path.startsWith('-')),'Supply the private evaluation directory or --splices')
const sha=x=>createHash('sha256').update(x).digest('hex')
const bundle=await build({stdin:{resolveDir:resolve('frontend/src/local'),contents:
  "export {detectQuick,setBase} from './detector';export {instantMode} from './pairedCore';export * from './draftReview'"
},bundle:true,write:false,platform:'node',format:'esm'})
const api=await import('data:text/javascript;base64,'+Buffer.from(bundle.outputFiles[0].contents).toString('base64'))
const bin=readFileSync('frontend/public/model/spyglass.bin')
assert.equal(sha(bin),'d0a341b8f7b401e5d42e1e09f58f4ef8d6e051e737d316b0535b783801586141')
globalThis.fetch=async()=>new Response(bin)
api.setBase('https://offline.invalid/')
// Independent, already labeled splice fixtures. Use the sentence midpoint
// convention of tests/e2e/detection-and-rewrite.spec.ts. Count misses too.
if (path==='--splices') {
  const cases=JSON.parse(readFileSync('data/sg22/fixtures.json','utf8')).filter(r=>r.ai_start!=null)
  assert.equal(cases.length,5)
  for(const {id,text,sha256,ai_start} of cases){
    assert.equal(sha(text),sha256)
    const r=api.instantMode(await api.detectQuick(text),'balanced')
    const peaks=api.localPeaks(r.lines)
    const inAI=p=>{
      const line=r.lines[p.focus]
      assert.ok(text.slice(line.start,line.end)===line.text)
      return (line.start+line.end)/2>=ai_start
    }
    console.log(id,peaks.length?'Top focus in '+(inAI(peaks[0])?'AI':'human'):'No peak',
      'All focuses in AI',peaks.filter(inAI).length,'of',peaks.length)
  }
  process.exit(0)
}
function rows(file){
  const values=readFileSync(file,'utf8').trim().split('\n').filter(Boolean).map(l=>JSON.parse(l))
  const byId=new Map(values.map(r=>[r.id,r]))
  assert.equal(byId.size,values.length)
  return byId
}
const dest=join(path,'passages.jsonl')
const prior=existsSync(dest)?rows(dest):new Map()
const quick=rows(join(path,'quick.jsonl'))
const sample=JSON.parse(readFileSync(join(path,'sample.json'),'utf8'))
assert.equal(quick.size,sample.length)
const seen=new Set()
for(const {id,text,source,level,group,cluster,unit} of sample){
  assert.equal(id,sha(text.normalize('NFKC').toLowerCase().replace(/\s+/gu,' ').trim()))
  const keys=new Set([id,group,cluster,unit].filter(Boolean))
  for(const key of keys){assert.ok(!seen.has(key),'Repeated group or ID');seen.add(key)}
  assert.equal(quick.get(id).source,source)
  assert.equal(quick.get(id).level,level)
}
const t=performance.now()
for(const {id,text} of sample){
  const ref=quick.get(id)
  if(prior.has(id)){
    assert.equal(prior.get(id).band,ref.band)
    assert.equal(prior.get(id).digest,sha(text))
    continue
  }
  assert.ok(freemem()>12*1024**3 && performance.now()-t<180000,'Budget exceeded')
  // Reproduce the historical control before verifying the calibrated decision.
  // Preserve the historical label in the earlier study's score log.
  const raw=await api.detectQuick(text)
  const cutoff=(raw.thresholds['0.05']+raw.thresholds['0.02'])/2
  const old=raw.score<=cutoff&&raw.band!=='Human Written'?'Inconclusive':raw.band
  assert.equal(old,ref.band)
  const report=api.instantMode(raw,'balanced')
  assert.equal(report.version,'SG-2.3')
  const extra=!old.includes('AI-')&&.8*raw.score+.2*raw.span_fraction>.707
  assert.equal(report.band,extra?'Lightly AI-Assisted':old)
  assert.ok(report.involvement!=null)
  report.lines.forEach((l,i)=>{assert.equal(l.index,i);assert.ok(l.text===text.slice(l.start,l.end))})
  const snapshot=JSON.stringify(report)
  const peaks=api.localPeaks(report.lines)
  const style=api.styleBreaks(report.lines)
  const diff=api.draftChanges(text,text,report.lines)
  assert.ok(diff && !diff.touched.length && !diff.added && !diff.removed)
  assert.ok(snapshot===JSON.stringify(report),'Original detector report changed')
  const row={id,digest:sha(text),band:old,peaks:peaks.length,shifts:style.shifts.length,comparisons:style.comparisons}
  appendFileSync(dest,JSON.stringify(row)+'\n')
  prior.set(id,row)
  if(process.argv.includes('--pilot')) break
}
console.log('Unchanged reports and identical drafts verified',prior.size,'of',sample.length)
