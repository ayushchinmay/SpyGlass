/** Pure advisory checks. The release detector and the source drafts stay immutable. */
import { build } from 'esbuild'
import { fileURLToPath } from 'node:url'
import assert from 'node:assert/strict'
const {outputFiles}=await build({stdin:{
  resolveDir:fileURLToPath(new URL('./src/local/',import.meta.url)),contents:"export * from './draftReview'"
},write:false,bundle:true,format:'esm',platform:'node'})
const {localPeaks,styleBreaks,draftChanges}=await import('data:text/javascript;base64,'+Buffer.from(outputFiles[0].contents).toString('base64'))

const lines=Array.from({length:10},(_,index)=>({index,words:15,score:0.14,text:'I walked home and I stopped at the field before I went to the shops.'}))
assert.deepEqual(localPeaks(lines),[])
assert.deepEqual(styleBreaks(lines).shifts,[])
lines[4].score=.88
const snapshot=JSON.stringify(lines)
assert.equal(localPeaks(lines)[0].focus,4)
assert.equal(JSON.stringify(lines),snapshot)
lines[4].excluded=true
assert.deepEqual(localPeaks(lines),[])
assert.equal(styleBreaks(lines).comparisons,0)
lines[4].excluded=false
for(const l of lines.slice(5)){
  l.words=31
  l.text='Ministers approved the revised policy after several delegates identified missing cost estimates during the final review of contracts for monitoring stations near the northern coast last Tuesday in early spring.'
}
const shifts=styleBreaks(lines)
assert.ok(shifts.comparisons>0 && shifts.shifts.length>0)
assert.ok(Math.abs(shifts.shifts[0].boundary-5)<=1)
assert.deepEqual(styleBreaks(lines.slice(0,5)).shifts,[])
assert.deepEqual(localPeaks([{words:45,score:.2},{excluded:true,words:1},{words:15,score:.9}]),[])

const source='🌱 Plant one tree.\nWait a very long time!'
const current='🌱 Plant two trees.\nWait a long time.'
const i=current.indexOf('\n')
const spans=[{start:0,end:i},{start:i+1,end:current.length}]
const edits=draftChanges(source,current,spans)
assert.equal(edits.changes.filter(p=>!p.removed).map(p=>p.value).join(''),current)
assert.equal(edits.changes.filter(p=>!p.added).map(p=>p.value).join(''),source)
assert.equal(edits.added,2)
assert.equal(edits.removed,3)
assert.deepEqual(edits.touched,[0,1])
assert.deepEqual(draftChanges(current,current,spans).touched,[])
assert.deepEqual(draftChanges(current.replace('a long','a very long'),current,spans).touched,[1])
assert.deepEqual(draftChanges('Old sentence.\n'+current,current,spans).touched,[])
assert.deepEqual(draftChanges(source,current,[spans[0],{...spans[1],excluded:true}]).touched,[0])
console.log('Passage ranking, style, context boundaries, immutable input and Unicode draft alignment passed.')
