/** Regression checks for the SG-2.3 Balanced document and sentence rule.
 * With a private scoring directory, also replay all saved pre-calibration
 * results and verify each decision without running detector inference again.
 */
import { build } from 'esbuild'
import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import { join } from 'node:path'
import { readFileSync } from 'node:fs'
const { outputFiles }=await build({stdin:{
  resolveDir:fileURLToPath(new URL('./src/local/',import.meta.url)),
  contents:"export * from './pairedCore'; export {personalBand} from './personal'; export {draftChanges} from './draftReview'"
},write:false,bundle:true,format:'esm',platform:'node'})
const {instantMode,balancedAlert,balancedEvidence,personalBand,draftChanges}=await import(
  'data:text/javascript;base64,'+Buffer.from(outputFiles[0].contents).toString('base64'))
const thresholds={'0.05':.9030681928039626,'0.02':.9255077835014844,'0.005':.9968760865777182}
const base={thresholds,version:'SG-2.3',score:.8,span_fraction:.5,band:'Inconclusive',
  intensity:.42,calibrated:true,involvement:.38,confidence:'Low',lines:[{words:120}]}
const convert=(patch={})=>instantMode({...base,...patch},'balanced')
const light=convert()
assert.equal(light.band,'Lightly AI-Assisted')
assert.equal(light.confidence,'Low')
assert.equal(light.score,base.score)
assert.equal(light.lines,base.lines)
assert.equal(balancedEvidence(light),.8*.8+.2*.5)
assert.equal(personalBand(light,.6),'Inconclusive')
assert.equal(personalBand(convert({score:.6}),.8),'Lightly AI-Assisted')
assert.equal(balancedEvidence(base),null) // Old history does not inherit a new explanation.
assert.equal(balancedAlert(base),false)
assert.equal(convert({span_fraction:.10}).band,'Inconclusive')
for(const patch of [{calibrated:false},{span_fraction:null},{involvement:null},{version:'old'},
                    {lines:[{words:79},{words:40,excluded:true}]},{paired:{}}]){
  assert.equal(convert(patch).band,'Inconclusive')
  assert.equal(convert(patch).balancedPolicy,undefined)
}
for(const mode of ['strict','conservative']){
  const other=instantMode(light,mode)
  assert.equal(other.balancedPolicy,undefined)
  assert.equal(other.band,instantMode(base,mode).band)
  assert.equal(instantMode(other,'balanced').band,light.band)
}
for(const band of ['Lightly AI-Assisted','Moderately AI-Assisted','AI-Generated']){
  assert.equal(convert({band,score:.998,span_fraction:0}).band,band)
}
console.log('Balanced policy, prior alerts, confidence, profiles, history and mode switching passed.')
if(process.argv[2]){
  const rows=name=>readFileSync(join(process.argv[2],name+'.jsonl'),'utf8').trim().split('\n').map(JSON.parse)
  const controls=[0,1,2,3].flatMap(n=>rows('test-control-'+n))
  const samples=rows('test')
  const originals=new Map(samples.filter(r=>r.label==='human').map(r=>[r.pair,r.text]))
  const seen=new Set()
  let comparisons=0
  for(const r of controls){
    assert.ok(!seen.has(r.id))
    seen.add(r.id)
    const patch={score:r.d,span_fraction:r.span,band:r.band,intensity:r.int,calibrated:r.cal,
      involvement:r.keep?r.extent:null,lines:[{words:r.words}]}
    const next=convert(patch)
    const extra=r.keep&&r.cal&&.8*r.d+.2*r.span>.707&&!r.band.includes('AI-')
    assert.equal(next.band,extra?'Lightly AI-Assisted':r.band)
    if(extra)assert.equal(next.confidence,'Low')
  }
  assert.equal(samples.length,controls.length)
  for(const r of samples){
    assert.ok(seen.has(r.id))
    if(r.label!=='single')continue
    const earlier=originals.get(r.pair)
    assert.ok(earlier && earlier!==r.text)
    const diff=draftChanges(earlier,r.text,[{start:0,end:r.text.length}])
    assert.ok(diff?.changes.some(c=>c.added||c.removed))
    assert.ok(diff.changes.filter(c=>!c.removed).map(c=>c.value).join('')===r.text)
    assert.ok(diff.changes.filter(c=>!c.added).map(c=>c.value).join('')===earlier)
    comparisons++
  }
  console.log('Verified stored decisions',controls.length,'single-edit draft reconstructions',comparisons)
}
