// Node 22.13+ with --experimental-strip-types, or Node 24.
import assert from 'node:assert/strict'
import { paragraphs } from './src/local/paragraphs.ts'
import { maskSources } from './src/local/noise.ts'
import { alertBand, instantMode, policyScores } from './src/local/pairedCore.ts'
import { aggregate, classify, readCurves, recalibrate, version, withEvidence } from './src/local/pairedCore.ts'

const base = {nHuman:400,n:800,quantile:.95,alert:.7,temperature:1}
assert.equal(alertBand(.35,.049,false),'Lightly AI-Assisted')
assert.equal(alertBand(.649,.5,false),'Moderately AI-Assisted')
assert.equal(alertBand(.65,.49,true),'Moderately AI-Assisted')
assert.equal(alertBand(.65,.50,true),'AI-Generated')
const source='One café.\nSource: https://news.test/abc?x=y\n[2] D. Example. 2011.\nContact joe@example.org to ask.\nFinal paragraph.'
const clean=maskSources(source)
assert.equal(clean.length,source.length)
assert.equal(clean.indexOf('Final'),source.indexOf('Final'))
assert.ok(!clean.includes('https')&&!clean.includes('@')&&!clean.includes('2011'))
assert.equal(maskSources('I used two sources in 2011.'),'I used two sources in 2011.')
assert.equal(maskSources('Keep this sentence.\n\nhttps://example.org/test').trim(),'Keep this sentence.')
for(const [score,extent,verdict] of [[.399,.05,'Lightly AI-Assisted'],[.885,.64,'Moderately AI-Assisted']]){
  const r=instantMode({lines:[{words:96}],engines:[{score}],involvement:extent,score,intensity:.3,thresholds:{},band:'Human Written'},'strict')
  assert.equal(r.band,verdict)
  assert.equal(r.involvement,score)
}
// Changing the review mode must use the original result, even across round trips.
const medium={lines:[{words:160}],score:.7,involvement:.3,intensity:.5,span_fraction:.42,
  band:'Inconclusive',confidence:'Low',disagreement:.12,thresholds:{'0.05':.90,'0.02':.93},
  engines:['words','characters','structure'].map((id,i)=>({id,score:.6,contribution:i===0?-.1:.3}))}
for(const words of [159,160,300]){
  const r={...medium,lines:[{words}]}
  const original=instantMode(r,'balanced')
  assert.equal(original.band,'Inconclusive')
  assert.equal(original.score,r.score)
  assert.equal(original.involvement,r.involvement)
  assert.deepEqual(instantMode(instantMode(original,'strict'),'balanced'),original)
}
const high={...medium,score:.96,band:'Moderately AI-Assisted'}
assert.equal(instantMode(high,'balanced').band,high.band)
assert.equal(instantMode({...high,score:.91},'balanced').band,'Inconclusive')
const block='test '.repeat(65).trim()
assert.deepEqual(paragraphs(block+'\n\nHeading'),[])
assert.deepEqual(paragraphs('Heading\n\n'+block+'\r\n\r\n'+block+'\n\nEnd.').map(x=>x.words),[66,66])
const curves = readCurves({version, registers:{
  professional_writing:base, prompt_response:{...base,temperature:3,alert:.9999}, narrative_prose:base,
}})
assert.throws(()=>readCurves({version,registers:{...curves,narrative_prose:{...base,temperature:0}}}))
const result=aggregate(319,[0,128,129],[-2,1,3].map(x=>[x,0,1,3,0,0,5,1]),[120,0,50,149])
assert.ok(Math.abs(result.logits[0]-(-2*(128+.5+61/3)+(0.5+61/3+128/2)+3*(61/3+128/2+1))/319)<1e-10)
assert.equal(classify(result.logits,{...base,nHuman:38}).band,'Inconclusive')
assert.equal(classify(result.logits,{...base,quantile:0}).band,'Inconclusive')
const report={lines:[{words:80},{words:20,excluded:true,score:0},{words:10},{words:95}],
  warnings:[],engines:[],score:.52,involvement:.48}
const raw={...result,curves,windows:3,device:'test'}
const auto=withEvidence(report,raw,'auto')
assert.equal(auto.paired.auto,'professional_writing')
assert.equal(auto.band,'Moderately AI-Assisted')
assert.equal(auto.lines[1],report.lines[1])
assert.ok(auto.lines[0].score<auto.lines[2].score && auto.lines[2].score<auto.lines[3].score)
const avg=auto.lines.reduce((sum,l)=>sum+(l.excluded?0:l.score*l.words),0)/185
assert.ok(Math.abs(avg-auto.involvement)<1e-10)
const manual=recalibrate(auto,'prompt_response')
assert.equal(manual.band,'Inconclusive')
assert.notEqual(manual.score,auto.score)
assert.equal(manual.involvement,auto.involvement)
assert.equal(manual.paired.logits,auto.paired.logits)
assert.deepEqual(recalibrate(manual,'auto'),auto)
const short=withEvidence({...report,involvement:null},raw,'auto')
assert.equal(short.band,'Inconclusive')
assert.equal(short.involvement,null)
assert.equal(short.calibrated,false)
assert.equal(recalibrate(short,'prompt_response').band,'Inconclusive')
assert.equal(short.version,auto.version)
const segmented=withEvidence(report,{...raw,segmentIntensity:.61,segments:2},'auto')
assert.equal(segmented.score,auto.score)
assert.equal(segmented.band,auto.band)
assert.equal(segmented.involvement,.61)
assert.equal(recalibrate(segmented,'narrative_prose').involvement,.61)
console.log('Overlap, excluded lines, calibration, abstention and extent reconciliation passed.')
const shifts=Object.fromEntries(['strict','balanced','conservative'].map((mode,i)=>[mode,
  Object.fromEntries(Object.keys(curves).map(k=>[k,i+1]))]))
const strict=withEvidence({...report,sensitivity:'strict'},{...raw,shifts},'auto')
const balanced=recalibrate(strict,'auto','balanced')
const conservative=recalibrate(strict,'auto','conservative')
assert.ok(strict.score>balanced.score && balanced.score>conservative.score)
assert.equal(strict.involvement,Math.max(strict.score,strict.extent))
assert.equal(strict.score,policyScores(raw.logits,base,1).score)
assert.equal(recalibrate(conservative,'auto','strict').score,strict.score)
console.log('Strict boundaries, nested modes and source exclusion passed.')
