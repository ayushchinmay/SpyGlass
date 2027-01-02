/** Offline browser regression. Existing source-separated fixtures only. */
import { build } from 'esbuild'
import { chromium } from '@playwright/test'
import { readFileSync as read, mkdirSync } from 'node:fs'
import { resolve } from 'node:path'
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { setTimeout as sleep } from 'node:timers/promises'

const script=await build({stdin:{resolveDir:resolve('frontend/src/local'),
  contents:"export * from './bookPlan';export * from './bookScan';export * from './detector';export * from './maa'"},
  bundle:true,write:false,format:'esm',platform:'node'})
const api=await import('data:text/javascript;base64,'+Buffer.from(script.outputFiles[0].contents).toString('base64'))
const {chapters,suggestBook,units,summarize}=api
const cases=JSON.parse(read('data/sg22/fixtures.json','utf8'))
const sample=id=>cases.find(t=>t.id===id).text.trim()
const human=sample('H10'), ai=sample('G08')
assert.equal(api.familyInput('  '+ai+'\n\nhttps://example.org'),ai)
assert.equal(api.familyInput('🚲 Hi. Excluded. Two lines.\nMore.',[{start:7,end:16}]).replace(/ +/g,' '),'🚲 Hi. Two lines.\nMore.')
const book=['CHAPTER I','Chapter Two — Travel','## A different voice','Part IV: Home'].map((title,i)=>
  title+'\n\n'+Array.from({length:16},(_,j)=>i===2&&j===8?ai:human).join('\n\n')).join('\n\n')
assert.ok(book.length>60000)
assert.equal(chapters(book).length,4)
assert.equal(suggestBook('One plain paragraph.'),false)
assert.equal(suggestBook('Chapter 1\ntext\nChapter II\ntext'),true)
assert.equal(suggestBook('Chapter one discusses the problem.\nChapter two discusses the solution.'),false)
assert.equal(chapters('I.\n\nOpening.\n\nTHE NEXT STOP\n\nClosing.').length,2)
assert.equal(chapters('Chapter 1 A New Place\n\nHello.\n\nChapter 2 A Way Home\n\nGoodbye.').length,2)
assert.deepEqual(chapters('LONG CAPITALIZED\n    TITLE\n\nBody.\n\nA SHORTER TITLE\n_An italic subtitle_\n\nText.')
  .map(x=>x.title),['LONG CAPITALIZED TITLE','A SHORTER TITLE An italic subtitle'])
const huge=('A short sentence with ordinary English words and a 🪴 plant. ').repeat(1800)
const auto=chapters(huge)
assert.ok(auto.length>4)
assert.equal(auto.map(c=>huge.slice(c.start,c.end)).join(''),huge)
for(const chapter of auto){
  const spans=[...units(huge,chapter)].filter(p=>!p.detail)
  assert.equal(spans.map(p=>huge.slice(p.start,p.end)).join('').trim(),huge.slice(chapter.start,chapter.end).trim())
}
const primary={signal:.1,words:180,bands:{balanced:'Human Written'}}
const alert={signal:.9,words:120,bands:{balanced:'AI-Generated'}}
for(const band of ['Lightly AI-Assisted','Moderately AI-Assisted','AI-Generated']){
  const passage={...alert,bands:{balanced:band,conservative:'Inconclusive'}}
  assert.equal(api.canFingerprint({...passage,words:79},'balanced'),false)
  for(const words of [80,97,99,100,622])assert.equal(api.canFingerprint({...passage,words},'balanced'),true)
  assert.equal(api.canFingerprint(passage,'conservative'),false)
  assert.equal(api.familyComparison(622,band),band==='Lightly AI-Assisted'?'light':'full')
}
assert.equal(api.canFingerprint(primary,'balanced'),false)
assert.equal(api.canFingerprint({...alert,bands:null},'balanced'),false)
const stats=summarize([primary,alert,{signal:.98,words:40,bands:null,detail:true}], 'balanced')
assert.equal(stats.words,300)
assert.equal(stats.covered,120)
assert.equal(stats.peak.signal,.98)
assert.equal(stats.mean,.42)
const originalFetch=globalThis.fetch
globalThis.fetch=async u=>{
  assert.equal(u.href,'https://offline.invalid/model/spyglass.bin')
  return new Response(read('frontend/public/model/spyglass.bin'))
}
api.setBase('https://offline.invalid')
const small=await api.scanBook('Chapter 1\n\n'+human+'\n\n'+ai+'\n\n'+human,'',null,()=>{})
assert.equal(small.model,'SG-2.3')
const peaks=small.sections[0].passages
assert.equal(peaks.length,3)
assert.equal(peaks[1].bands.balanced,'AI-Generated')
assert.equal(peaks[1].signal,(await api.detectQuick(ai)).score)
assert.equal(peaks[0].bands.balanced,'Human Written')
const smallParts=ai.split(' ').slice(0,120)
const grouped=await api.scanBook([0,40,80].map(i=>smallParts.slice(i,i+40).join(' ')).join('\n\n'),'',null,()=>{})
const mixed=grouped.sections[0].passages
assert.ok(mixed.some(p=>p.detail && p.signal!=null && !p.bands))
assert.equal(summarize(mixed,'balanced').assessed,1)
const context=await api.scanBook(human+'\n\n'+ai,ai,null,()=>{})
assert.equal(context.sections[0].passages[1].words,0)
globalThis.fetch=originalFetch
console.log('Chapter, fallback, weighting, context and isolated paragraph checks passed')
if(process.argv.includes('--core'))process.exit(0)

const download=process.argv.includes('--download')
const site=download?'frontend/dist-download':'frontend/dist-pages'
const url='http://127.0.0.1:8747/'
const server=spawn(resolve('.venv/Scripts/python.exe'),['-B','-m','http.server','8747','-b','127.0.0.1','-d',site],{windowsHide:true,stdio:'ignore'})
let browser
try{
  for(let i=0;i<50;i++){
    if(server.exitCode!==null)throw Error('Port busy')
    try{if((await fetch(url)).ok)break}catch{}
    await sleep(150)
  }
  browser=await chromium.launch({executablePath:resolve('frontend/.playwright/browsers/chromium_headless_shell-1200/chrome-headless-shell-win64/chrome-headless-shell.exe'),args:['--disable-gpu','--disable-background-networking']})
  const ctx=await browser.newContext({viewport:{width:1440,height:940},reducedMotion:'reduce'})
  const page=await ctx.newPage(),errors=[]
  page.setDefaultTimeout(13000)
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',r=>{if(!r.url().startsWith(url)||r.method()!=='GET')errors.push(r.url())})
  page.on('dialog',d=>{
    if(d.type()==='confirm' && d.message().startsWith('Replace this document?'))return d.accept()
    errors.push(d.type());return d.dismiss()
  })
  const button=name=>page.getByRole('button',{name,exact:true}).first()
  const editor=page.getByLabel('Document text',{exact:true})
  const ready=page.getByRole('heading',{name:'Book report',exact:true})
  const out='.release/book-check/'
  mkdirSync(out,{recursive:true})
  await page.goto(url)
  await button('Offline ready').waitFor({timeout:65000})
  await page.waitForFunction(()=>!!navigator.serviceWorker.controller)
  await ctx.setOffline(true)
  await page.reload()
  await page.locator('.score-area').waitFor()
  await button('Fingerprint').click()
  await page.getByText('AI fingerprinting',{exact:true}).first().waitFor()
  await button('New').click()
  await page.getByLabel('Upload document').setInputFiles({name:'Mixed manuscript.txt',mimeType:'text/plain',buffer:Buffer.from(book)})
  await page.waitForFunction(length=>document.querySelector('textarea.manuscript').value.length===length,book.length)
  assert.ok(await editor.inputValue()===book)
  await button('Analyze book').click()
  await ready.waitFor()
  await page.getByText(/SG-2.3 Quick scan/).waitFor()
  const event=page.waitForEvent('download')
  await button('Export book report').click()
  const exported=JSON.parse(read(await (await event).path(),'utf8'))
  assert.equal(exported.sections.length,4)
  assert.equal(exported.summary.alerts,1)
  assert.equal(exported.summary.assessed,64)
  const peak=exported.summary.peak
  assert.equal(book.slice(peak.start,peak.end),ai)
  assert.equal(peak.signal,peaks[1].signal)
  assert.ok(exported.summary.mean<peak.signal)
  assert.ok(!JSON.stringify(exported).includes(ai.slice(0,60)))
  console.log('Offline manuscript',book.length,'characters, mean',exported.summary.mean,'peak',peak.signal)
  await page.screenshot({path:out+'book.png'})
  await page.locator('.book-row').first().click()
  const target=page.locator('.mirror .target')
  await target.waitFor({state:'attached'})
  assert.equal(await target.textContent(),ai)
  await page.waitForFunction(()=>{
    const box=document.querySelector('textarea.manuscript').getBoundingClientRect()
    const target=document.querySelector('.mirror .target').getBoundingClientRect()
    return target.top<box.bottom&&target.bottom>box.top
  })
  await button('AI fingerprinting').click()
  const families=page.getByRole('region',{name:'Model family comparison'})
  await families.getByText(/Non-Commercial Research/).waitFor()
  if(!download)await families.getByText('Already have the offline file?').click()
  await button('Import maa.bin & compare').waitFor()
  await page.locator('input[accept=".bin"]').setInputFiles('data/sg22/maa/maa.bin')
  await families.getByRole('status',{name:'AI family style scores'}).waitFor()
  assert.equal(await families.locator('.rank').count(),5)
  const bookScores=await families.locator('.rank').allTextContents()
  await page.screenshot({path:out+'fingerprint.png'})
  for(const width of [320,390,768,1440]){
    await page.setViewportSize({width,height:950})
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&
      [...document.querySelectorAll('.inspector,.tabs')].every(e=>e.scrollWidth<=e.clientWidth+1)),'Overflow at '+width)
  }
  await button('Book report').click()
  await ready.waitFor()
  await button('Save').click()
  await button('Saved').waitFor()
  await button('New').click()
  await button('History').click()
  await page.getByText('Mixed manuscript',{exact:true}).first().click()
  await ready.waitFor()
  assert.ok(await editor.inputValue()===book)
  await button('New').click()
  await editor.fill(ai)
  assert.equal(await editor.inputValue(),ai)
  assert.equal(await page.locator('.score-area').count(),0)
  await button('Analyze text').click()
  await page.locator('.score-area .detector-link').filter({hasText:'SG-2.3'}).waitFor()
  await button('Fingerprint').click()
  await families.getByRole('status',{name:'AI family style scores'}).waitFor()
  assert.deepEqual(await families.locator('.rank').allTextContents(),bookScores)
  console.log('Document and book family scores agree',bookScores)
  await button('New').click()
  await editor.fill(huge)
  await button('Analyze book').click()
  await button('Stop').click()
  await button('Analyze book').waitFor()
  await button('Analyze book').click()
  await ready.waitFor()
  await editor.fill('Replaced draft')
  assert.equal(await ready.count(),0)
  if(process.argv.includes('--volume')){
    const text=read('data/sg22/pg75287.txt','utf8').replace(/\r\n?/g,'\n')
    const started=performance.now()
    await page.getByLabel('Upload document').setInputFiles({name:'Volume.txt',mimeType:'text/plain',buffer:Buffer.from(text)})
    await page.waitForFunction(length=>document.querySelector('textarea.manuscript').value.length===length,text.length)
    assert.ok(await editor.inputValue()===text)
    await button('Analyze book').click()
    await ready.waitFor({timeout:115000})
    const save=page.waitForEvent('download')
    await button('Export book report').click()
    const file=await save
    await file.saveAs(out+'volume.json')
    const v=JSON.parse(read(out+'volume.json','utf8'))
    assert.equal(v.model,'SG-2.3')
    assert.equal(v.sections.length,chapters(text).length)
    let end=0
    for(const s of v.sections){
      for(const p of s.passages.filter(p=>!p.detail)){
        assert.ok(end<=p.start&&s.body<=p.start&&p.start<p.end&&p.end<=s.end&&s.end<=text.length)
        end=p.end
      }
    }
    assert.ok(v.summary.words>10000)
    console.log('Whole volume',text.length,'characters',v.sections.length,'sections',v.summary.words,'words',
      v.summary.alerts,'alerts of',v.summary.assessed,'eligible passages',Math.round(performance.now()-started),'ms')
  }
  assert.deepEqual(errors,[])
  console.log('PASS offline book, highlight, local MAA, export, responsive layout, history, cancellation and invalidation')
}finally{await browser?.close();server.kill()}
