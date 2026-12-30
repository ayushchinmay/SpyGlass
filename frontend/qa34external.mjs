/** Replay only public benchmark rows in the offline browser build. From repo root. */
import { chromium } from '@playwright/test'
import { readFileSync as read, appendFileSync as append, existsSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { resolve } from 'node:path'
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { setTimeout as sleep } from 'node:timers/promises'
const mode=process.argv.find(x=>['balanced','conservative'].includes(x))??'strict'
const dir='data/sg34/comparison/', out=dir+(mode==='strict'?'browser':mode)+'.jsonl'
const cases=JSON.parse(read(dir+'eligible.json')).filter(r=>mode==='strict'||r.matched)
assert.equal(cases.length,mode==='strict'?1485:299)
const sha=x=>createHash('sha256').update(x).digest('hex')
const build=sha(read('frontend/dist-pages/index.html'))
const saved=existsSync(out)?read(out,'utf8').trim().split('\n').filter(Boolean).map(JSON.parse):[]
for(const [i,r] of saved.entries()){
  assert.equal(r.id,cases[i].id)
  assert.equal(r.sha256,cases[i].text_sha256)
  assert.equal(r.build,build)
}
const url='http://127.0.0.1:8744/'
const server=spawn(resolve('.venv/Scripts/python.exe'),['-B','-m','http.server','8744','-b','127.0.0.1','-d','frontend/dist-pages'],{windowsHide:true,stdio:'ignore'})
let browser
try{
  for(let i=0;i<50;i++){
    if(server.exitCode!==null)throw Error('Failed to start server')
    try{if((await fetch(url)).ok)break}catch{}
    await sleep(150)
  }
  browser=await chromium.launch({executablePath:resolve('frontend/.playwright/browsers/chromium_headless_shell-1200/chrome-headless-shell-win64/chrome-headless-shell.exe'),args:['--disable-gpu','--disable-background-networking']})
  const context=await browser.newContext({reducedMotion:'reduce'})
  await context.addInitScript(value=>localStorage.setItem('spyglass.sensitivity.v1',value),mode)
  const page=await context.newPage()
  const errors=[]
  page.on('dialog',async d=>{
    if(d.type()==='confirm'&&d.message()==='Replace this document? Save a draft first to keep unsaved changes.') await d.accept()
    else {errors.push(d.message());await d.dismiss()}
  })
  page.on('pageerror',e=>errors.push(e.message))
  const btn=name=>page.getByRole('button',{name,exact:true}).first()
  await page.goto(url)
  await btn('Offline ready').waitFor({timeout:65000})
  await page.waitForFunction(()=>!!navigator.serviceWorker.controller)
  await context.setOffline(true)
  await page.reload()
  const input=page.getByLabel('Document text',{exact:true})
  const area=page.locator('.score-area')
  for(let i=saved.length;i<cases.length;i++){
    const r=cases[i]
    assert.equal(sha(r.text),r.text_sha256)
    await btn('New').click()
    assert.equal(await input.inputValue(),'')
    await area.waitFor({state:'detached'})
    await page.evaluate(text=>{const clipboardData=new DataTransfer();clipboardData.setData('text/plain',text);document.body.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,cancelable:true,clipboardData}))},r.text)
    assert.equal(sha(await input.inputValue()),sha(r.text.replace(/\r\n?/g,'\n')),r.id)
    await btn('Analyze text').click()
    await page.locator('.score-area[data-mode="'+mode+'"]').waitFor()
    assert.equal(await page.locator('.quick-scan strong').textContent(),'Quick statistical scan')
    const verdict=await area.locator('h2').textContent()
    const model=await area.locator('.detector-link').textContent()
    assert.equal(model.trim().toLowerCase(),'sg-2.3 · '+(mode==='strict'?'aggressive (higher false alerts)':mode))
    assert.deepEqual(errors,[])
    append(out,JSON.stringify({id:r.id,sha256:r.text_sha256,build,model,verdict})+'\n')
    if(i===0||(i+1)%100===0)console.log(i+1,r.id,model,verdict)
    if(i===2&&process.argv.includes('--smoke')) break
  }
}finally{await browser?.close();server.kill()}
