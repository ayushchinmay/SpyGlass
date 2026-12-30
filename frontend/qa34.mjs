/** Browser Quick smoke benchmark. Never sends private inputs to the hosted site. */
import { chromium } from '@playwright/test'
import { readFileSync as read, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { setTimeout as sleep } from 'node:timers/promises'
const live=process.argv.includes('--live')
const local=process.argv.includes('--local')
const url=live?'https://ayushchinmay.github.io/SpyGlass/':local?'http://127.0.0.1:8730/':'http://127.0.0.1:8743/'
const server=live?null:spawn(resolve('.venv/Scripts/python.exe'),local?['-B','scripts/preview_v3.py','--no-open']:['-B','-m','http.server','8743','-b','127.0.0.1','-d','frontend/dist-pages'],{windowsHide:true,stdio:'ignore'})
let browser
try{
  if(server)for(let i=0;i<50;i++){if(server.exitCode!==null)throw Error('Failed to start test server')
    try{if((await fetch(url)).ok)break}catch{}
    await sleep(150)}
  browser=await chromium.launch({executablePath:resolve('frontend/.playwright/browsers/chromium_headless_shell-1200/chrome-headless-shell-win64/chrome-headless-shell.exe'),args:['--disable-gpu','--disable-background-networking']})
  const context=await browser.newContext({reducedMotion:'reduce'})
  const page=await context.newPage()
  page.setDefaultTimeout(18000)
  const errors=[]
  page.on('dialog',dialog=>{
    if(dialog.type()==='confirm'&&dialog.message().startsWith('Replace this document?'))return dialog.accept()
    errors.push('Unexpected '+dialog.type())
    return dialog.dismiss()
  })
  page.on('pageerror', e=>errors.push(e.message))
  await page.goto(url+'#results',{waitUntil:'domcontentloaded',timeout:60000})
  const dialog=page.locator('dialog.research34')
  await dialog.waitFor()
  const btn=name=>page.getByRole('button',{name,exact:true}).first()
  await btn('Offline ready').waitFor({timeout:65000})
  await page.waitForFunction(()=>!!navigator.serviceWorker.controller)
  if(!local){
    await context.setOffline(true)
    await page.reload()
    await dialog.waitFor()
    assert.equal(await dialog.locator('mark').count(),270)
    for(const width of [320,390,768,1440]){
      await page.setViewportSize({width,height:950})
      const sizes=await page.evaluate(()=>{
        const d=document.querySelector('dialog.research34'),h=document.querySelector('.head-content')
        return [d.scrollWidth-d.clientWidth,h.scrollWidth-h.clientWidth,document.documentElement.scrollWidth-innerWidth]})
      console.log('layout',width,sizes)
      assert.ok(sizes.every(x=>x<=1))
    }
  }
  await btn('Close results').click()
  await btn('3.4 Local results').click()
  await dialog.waitFor()
  if(local){
    const scan=btn('Analyze current document')
    await scan.waitFor()
    if(await scan.isDisabled()){
      await btn('Close results').click()
      const text=JSON.parse(read('data/sg22/fixtures.json'))[0].text
      await page.getByLabel('Document text',{exact:true}).fill(text)
      await btn('3.4 Local results').click()
    }
    await scan.click()
    await page.getByText('YOUR DOCUMENT / STRICT',{exact:false}).waitFor({timeout:250000})
    console.log('Local model',await dialog.locator('h3').first().textContent(),await dialog.locator('mark').count())
  }else{
    await btn('Close results').click()
    const inputs=live?[{id:'public',text:'The park is three streets from my house. I walked there this morning. '.repeat(9)}]:JSON.parse(read('data/sg22/fixtures.json'))
    const records=[]
    for(const item of inputs){
      await btn('New').click()
      const input=page.getByLabel('Document text',{exact:true})
      assert.equal(await input.inputValue(),'')
      assert.equal(await page.locator('.score-area').count(),0)
      await page.evaluate(text=>{const clipboardData=new DataTransfer();clipboardData.setData('text/plain',text);document.body.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,cancelable:true,clipboardData}))},item.text)
      assert.equal((await input.inputValue())===item.text,true,'Paste did not exactly match the requested item')
      await btn('Analyze text').click()
      await page.locator('.score-area').waitFor()
      assert.equal(await page.locator('.score-area').getAttribute('data-mode'),'balanced')
      assert.match(await page.locator('.score-area .detector-link').innerText(),/SG-2\.3/i)
      const verdict=await page.locator('.score-area h2').textContent()
      const signal=await page.locator('.score-gauge strong').textContent()
      records.push({id:item.id,verdict,signal})
    }
    if(!live){
      assert.ok(new Set(records.map(r=>r.signal)).size>1)
      const draft='“We’re due at six,” she said. There’s no point in arguing about who took the last train. I’ll meet you at the station after work. '.repeat(5).trim()
      const pairs=[]
      for(const text of [draft,draft.replace(/[“”]/gu,'"').replace(/’/gu,"'")]){
        await btn('New').click()
        const input=page.getByLabel('Document text',{exact:true})
        assert.equal(await input.inputValue(),'')
        const area=page.locator('.score-area')
        assert.equal(await area.count(),0)
        await input.fill(text)
        assert.equal(await input.inputValue(),text)
        await btn('Analyze text').click()
        await area.waitFor()
        assert.match(await area.locator('.detector-link').innerText(),/SG-2\.3/i)
        const data=[]
        for(const mode of ['balanced','strict','conservative','balanced']){
          await page.locator('.sensitivity-compact select').selectOption(mode)
          await page.locator('.score-area[data-mode="'+mode+'"]').waitFor()
          const meters=page.getByTestId('quick-evidence').locator('meter')
          await meters.first().waitFor()
          const scores=await meters.evaluateAll(nodes=>nodes.map(n=>n.value))
          assert.equal(scores.length,3)
          assert.equal(scores[0],Number(await area.getAttribute('data-binary')))
          assert.ok(scores[0]>=scores[1]&&scores[1]>=scores[2])
          data.push([await area.locator('h2').textContent(),scores])
        }
        assert.deepEqual(data[0],data.at(-1))
        assert.equal(await input.inputValue(),text)
        pairs.push(data)
      }
      assert.deepEqual(pairs[0],pairs[1])
      writeFileSync('eval/results/quick-typography-browser.json',JSON.stringify({engine:'Quick scan, Balanced',offline:true,records},null,2)+'\n')
    }
    console.log('offline scans',records.length)
  }
  assert.deepEqual(errors,[])
  console.log('PASS',url)
}finally{await browser?.close();server?.kill()}
