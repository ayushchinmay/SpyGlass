import { test, expect, type Page, type Locator } from '../../frontend/node_modules/@playwright/test'
import { avg, fixtures, legacy, paired, pairedManifest, modelFiles, measured, persist, round, site, styles,
  casualFixtures, strictFixtures, type Detection, type Fixture, type Revision } from './corpus'

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const editor = (page: Page) => page.getByLabel('Document text', { exact: true })

async function paste(page: Page, text: string) {
  await button(page, 'New').click()
  // Use the app's paste handler without overwriting the system clipboard.
  const accepted = await page.evaluate(value => {
    const data = new DataTransfer()
    data.setData('text/plain', value)
    return !document.body.dispatchEvent(new ClipboardEvent('paste', {
      bubbles: true, cancelable: true, clipboardData: data,
    }))
  }, text)
  expect(accepted).toBe(true)
  expect((await editor(page).inputValue()) === text, 'Paste must preserve every character').toBe(true)
  await button(page,'Analyze text').first().click()
  await page.locator('.score-area').waitFor()
}

async function readScores(page: Page, item: Fixture): Promise<Detection> {
  const card = await page.locator('.overview').evaluate(el => {
    const get = (s:string) => el.querySelector(s)
    const parse = (s?:string|null) => Number.parseFloat((s ?? '').replace(/[<>]/g,''))
    const ring = get('.score-gauge'), metrics = el.querySelectorAll('.metrics > div strong')
    return {
      verdict:get('.score-area h2')?.textContent || '',
      displayed:parse(get('.score-gauge strong')?.textContent),
      exact:parse(ring?.getAttribute('data-score')),
      binary:parse(get('.score-area')?.getAttribute('data-binary')),
      extent:parse(get('.score-area')?.getAttribute('data-extent')),
      mode:get('.score-area')?.getAttribute('data-mode'),
      probabilities:Array.from(el.querySelectorAll('.class-probs meter'),m => (m as HTMLMeterElement).value),
      intensity:parse(metrics[0]?.textContent), disagreement:parse(metrics[1]?.textContent),
      engines:Array.from(el.querySelectorAll('.engine-row summary'), node => ({
        name:node.querySelector('.engine-name')?.textContent || '',
        contribution:parse(node.querySelector('strong')?.textContent),
      })),
      scores:Array.from(el.querySelectorAll('.heat-strip button'), node =>
        parse(node.getAttribute('aria-label')?.split(',').at(-1))),
    }
  })
  const spans = await page.locator('.mirror [data-line]').evaluateAll(nodes => nodes.map(n => {
    const range = document.createRange()
    range.setStart(n.closest('.mirror')!,0)
    range.setEndBefore(n)
    const start = range.toString().length
    return { start, end:start+(n.textContent?.length ?? 0),
      band:['sage','gold','orange','coral','neutral','excluded'].find(c => n.classList.contains(c)) }
  }))
  const headline = legacy ? card.displayed : round(card.exact * 100)
  const anyAI = legacy ? card.displayed : round(card.binary * 100)
  if (paired) {
    await expect(button(page,'Analysis model settings')).toContainText('SG-3.0 Neural')
    await expect(page.getByRole('group',{name:'Writing register'})).toBeVisible()
    expect(card.probabilities).toHaveLength(4)
    expect(card.probabilities.reduce((s,p)=>s+p,0)).toBeCloseTo(1,6)
    expect(1-card.probabilities[0]).toBeCloseTo(card.binary,6)
    expect(Math.abs(card.intensity - anyAI)).toBeLessThanOrEqual(1)
    expect(card.mode).toBe('strict')
    expect(card.exact).toBeCloseTo(Math.max(card.extent,card.binary),7)
    if(card.binary>=.35) expect(card.verdict).not.toBe('Human Written')
    if(card.binary>=.65 || card.extent>=.50)
      expect(['Moderately AI-Assisted','AI-Generated']).toContain(card.verdict)
    card.intensity=card.extent
  }
  expect(['Human Written','Lightly AI-Assisted','Moderately AI-Assisted','AI-Generated','Inconclusive']).toContain(card.verdict)
  for (const value of [headline, anyAI, card.disagreement, card.displayed, card.intensity * 100]) {
    expect(value).toBeGreaterThanOrEqual(0)
    expect(value).toBeLessThanOrEqual(100)
  }
  expect(Math.abs(card.displayed - headline)).toBeLessThanOrEqual(1)
  expect(spans.length).toBeGreaterThan(0)
  expect(card.scores.length).toEqual(spans.length)
  const logOdds = Object.fromEntries(card.engines.filter(row => Number.isFinite(row.contribution))
    .map(row => [row.name,row.contribution]))
  if (!paired) for (const name of ['Word patterns','Character patterns','Sentence structure']) expect(logOdds).toHaveProperty(name)
  const bands = { human:0, light:0, moderate:0, generated:0, uncertain:0, excluded:0 }
  const mapping = {sage:'human',gold:'light',orange:'moderate',coral:'generated',neutral:'uncertain',excluded:'excluded'} as const
  const generated:number[] = [], human:number[] = []
  let hits=0, falseAlerts=0
  for (const [i, span] of spans.entries()) {
    const band = mapping[span.band as keyof typeof mapping]
    expect(band).toBeTruthy()
    bands[band]++
    if (item.ai_start != null && band !== 'excluded') {
      const inGenerated = (span.start+span.end)/2 >= item.ai_start
      const flagged = ['light','moderate','generated'].includes(band)
      expect(Number.isFinite(card.scores[i])).toBe(true)
      if (inGenerated) { generated.push(card.scores[i]); if (flagged) hits++ }
      else { human.push(card.scores[i]); if (flagged) falseAlerts++ }
    }
  }
  const result:Detection = {
    id:item.id, label:item.label, polished:item.polished, verdict:card.verdict, headline, anyAI,
    intensity:card.intensity, disagreement:card.disagreement, lines:spans.length,
    highlighted:bands.light+bands.moderate+bands.generated, bands, logOdds,
  }
  if (item.ai_start != null) {
    expect(Math.min(generated.length,human.length)).toBeGreaterThan(0)
    result.localization = { generatedLines:generated.length, hits, falseAlerts,
      humanMean:round(avg(human)), generatedMean:round(avg(generated)) }
  }
  return result
}

// Mechanical regression checks. Preserving selected surface features cannot
// certify that an arbitrary rewrite preserves meaning or is grammatical.
function issues(before: string, after: string): string[] {
  const found:string[] = []
  const numbers = (s:string) => s.match(/[+\-−]?\p{N}+(?:[.,:/]\p{N}+)*(?:[%‰])?/gu) ?? []
  if (JSON.stringify(numbers(before)) !== JSON.stringify(numbers(after))) found.push('numbers')
  const quotes = before.match(/“[^”\n]+”|"[^"\n]+"|\[[^\]\n]+\]|(?:https?:\/\/|www\.)\S+/gu) ?? []
  if (quotes.some(q => !after.includes(q))) found.push('quotation-or-link')
  const names = before.match(/\b(?:[A-Z][A-Za-z’'-]+ ){1,3}[A-Z][A-Za-z’'-]+\b|\b[A-Z]{2,}\d*\b/g) ?? []
  if (names.some(n => !after.includes(n))) found.push('capitalized-phrase')
  const content = (s:string) => new Set(s.toLowerCase().match(/[\p{L}]{5,}/gu) ?? [])
  const source = content(before), target = content(after)
  const retained = [...source].filter(w => target.has(w)).length
  if (source.size && retained / source.size < .75) found.push('content-retention')
  const patterns:Record<string,RegExp> = {
    'token-artifact': /(?:<\|[^>]+\|>|<\/?think>|[�▁Ġ]|##[a-z]|[\u0000-\u0008\u000b\u000c\u000e-\u001f])/g,
    'duplicate-word': /\b(the|an?|of|and|for|to|in|with|is|are)\s+\1\b/gi,
    'orphan-punctuation': /(?:\s+[,;:]|[,;:]\s*[,;:]|^[,;:]|[.!?]\s+[,;:])/gm,
    'broken-contraction': /\b(?:do|is|was|can|will|would|have|could|should)(?:n['’]t){2}|\b(?:we|they|I|you|he|she)['’](?:ll|d|ve|re|m)\s+(?:will|would|have|are|am)\b/gi,
    'agreement': /\b(?:they is|we is|he are|she are|it are|I is|doesn't has|don't has|has went)\b/gi,
  }
  for (const [key,re] of Object.entries(patterns))
    if ((after.match(re)?.length ?? 0) > (before.match(re)?.length ?? 0)) found.push(key)
  return found
}

async function delta(row: Locator) {
  const values = await row.evaluate(node => ['before','after','change'].map(k =>
    Number.parseFloat(node.getAttribute('data-' + k) ?? '')))
  const [before,after,change] = values
  expect(change).toBeCloseTo((after-before)*100, 7)
  return [100*before,100*after]
}
async function headline(page: Page) {
  await button(page,'Overview').click()
  const node = page.locator('.score-gauge')
  await node.waitFor()
  return legacy ? parseFloat((await node.locator('strong').innerText()).replace(/[<>]/g,'')) :
    100 * parseFloat((await node.getAttribute('data-score')) ?? '')
}

function revision(row:Fixture, edit:string, after:string, beforePct:number, afterPct:number):Revision {
  const changed = row.text !== after
  const delta = round(afterPct-beforePct)
  expect(after.trim().length).toBeGreaterThan(0)
  expect(Number.isFinite(delta)).toBe(true)
  if (!changed) expect(delta).toBe(0)
  return { id:row.id, edit, changed, before:round(beforePct), after:round(afterPct), delta, issues:issues(row.text,after) }
}

async function runStyles(page:Page, row:Fixture, score:number, out:Revision[]) {
  await button(page,'Paraphrase').click()
  for (const style of styles) {
    await button(page,style).click()
    await button(page,'Paraphrase text').click()
    await button(page,'Re-roll').waitFor()
    const original = await page.locator('.comparison > div').nth(2).textContent()
    const replacement = await page.locator('.comparison > div').nth(3).textContent() ?? ''
    expect(original === row.text, 'Diff must be based on the unmodified source').toBe(true)
    let before:number, after:number
    if (legacy) {
      const scores = page.locator('.paraphrase .scope b')
      await scores.nth(1).waitFor()
      ;[before,after] = (await scores.allTextContents()).map(s => parseFloat(s.replace(/[<>]/g,'')))
    } else [before,after] = await delta(page.getByTestId('rewrite-delta'))
    expect(Math.abs(before-score)).toBeLessThan(legacy ? 1.01 : .001)
    out.push(revision(row,style,replacement,before,after))
    const changed = replacement !== row.text
    expect(await button(page,'Replace').isEnabled()).toBe(changed)
    if (changed) {
      await button(page,'Replace').click()
      expect(await editor(page).inputValue() === replacement, 'Applied diff must equal preview').toBe(true)
      const actual = await headline(page)
      expect(Math.abs(after-actual)).toBeLessThan(legacy ? 1.01 : .001)
      await button(page,'Undo (Ctrl+Z)').click()
      expect(await editor(page).inputValue() === row.text, 'Undo must restore the source').toBe(true)
      await page.locator('.score-area').waitFor()
      await button(page,'Paraphrase').click()
    }
  }
}

async function topEdit(page:Page, row:Fixture, score:number, out:Revision[]) {
  await page.locator('.tabs button').filter({hasText:/^Humanize$/}).click()
  await page.locator('.suggestion').or(page.getByText('No more suggestions',{exact:true})).first().waitFor()
  if (paired) await page.locator('.suggestion .delta-pending').first().waitFor({state:'hidden'})
  const apply = page.locator('.suggestion').filter({has:button(page,'Apply')}).first()
  if (!await apply.count()) return // Missing coverage is reported and fails the quality gate.
  let preview:number|undefined
  if (!legacy) {
    const [before,after] = await delta(apply.getByTestId('edit-delta'))
    expect(before).toBeCloseTo(score,3)
    preview=after
    expect((await apply.locator('.edit-evidence').innerText()).length).toBeGreaterThan(0)
  }
  await apply.getByRole('button',{name:'Apply',exact:true}).click()
  const after = await editor(page).inputValue()
  expect(after === row.text,'The top applicable suggestion must change the document').toBe(false)
  const actual = await headline(page)
  if (preview !== undefined) expect(actual).toBeCloseTo(preview,3)
  out.push(revision(row,'Humanize',after,score,actual))
}

async function directEdit(page:Page) {
  const prefix = 'Detroit Grand Prix, 2025. ', suffix = ' The Nikon D850 stayed in its case.'
  const part = 'Moreover, it is important to note that we tested 12 cameras before the race.'
  const original = prefix+part+suffix
  await paste(page,original)
  await editor(page).evaluate((el:HTMLTextAreaElement,range) => {
    el.focus()
    el.setSelectionRange(range[0],range[1])
    el.dispatchEvent(new MouseEvent('mouseup',{bubbles:true, clientX:310,clientY:320}))
  },[prefix.length,prefix.length+part.length])
  await button(page,'Open Humanize').click()
  await page.getByTestId('humanize-selection').click()
  await page.getByText('Selection replaced and re-scanned').waitFor()
  const current = await editor(page).inputValue()
  expect(current.startsWith(prefix) && current.endsWith(suffix)).toBe(true)
  expect(current !== original).toBe(true)
  const selected = await editor(page).evaluate((el:HTMLTextAreaElement) => el.value.slice(el.selectionStart,el.selectionEnd))
  expect(selected === current.slice(prefix.length,-suffix.length)).toBe(true)
  expect(issues(original,current)).toEqual([])
  await button(page,'Undo edit').click()
  expect(await editor(page).inputValue() === original).toBe(true)
}

test('@functional offline writing and detector matrix', async ({page,context}) => {
  const server = await site()
  const cases:Detection[] = [], rewrites:Revision[] = []
  const errors:string[] = []
  page.on('pageerror',() => errors.push('page error'))
  page.on('dialog',dialog => dialog.accept())
  context.on('request',r => { if (!r.url().startsWith(server.url)) errors.push('unexpected request') })
  try {
    if (paired) await page.addInitScript(()=>localStorage.setItem('spyglass.sensitivity.v1','strict'))
    await page.goto(server.url)
    await button(page,'Offline ready').waitFor({timeout:30000})
    await page.waitForFunction(() => Boolean(navigator.serviceWorker.controller))
    if (paired) {
      expect(page.viewportSize()?.width).toBe(Number(test.info().project.name))
      await button(page,'Analysis model settings').click()
      await page.getByLabel('SG-3.0 model files').setInputFiles(modelFiles)
      await page.getByText(/Verified for offline use/).first().waitFor({timeout:120000})
      await expect(page.locator('input[name=detector][value=paired]')).toBeChecked()
    }
    await context.setOffline(true)
    // Chromium can report navigator.onLine=true for loopback pages. Also stop
    // the static origin and drop open sockets before reloading from cache.
    if (paired) server.close()
    await page.reload()
    if (paired) {
      const installed = await page.evaluate(async () => {
        const root = new URL('.', document.baseURI).href
        const scope = localStorage.getItem('spyglass-paired:' + root + ':active')
        if (!scope) throw Error('No active neural model after offline reload')
        const cache = await caches.open(scope)
        const metadata = await cache.match(new URL('paired-local/manifest.json',root).href)
        if (!metadata) throw Error('Missing offline model manifest')
        const digest = await crypto.subtle.digest('SHA-256',await metadata.arrayBuffer())
        return Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,'0')).join('')
      })
      expect(installed).toBe(pairedManifest)
    }
    await page.locator('.score-area').waitFor()
    const probes:Detection[]=[]
    if(paired){
      for(const item of [...strictFixtures(),...casualFixtures()]){
        await paste(page,item.text)
        const result=await readScores(page,item)
        probes.push(result)
        console.log(test.info().project.name,item.id,result.verdict,result.headline)
        if(item.id==='S04'){
          await paste(page,item.text.split('\n')[0])
          const clean=await readScores(page,item)
          expect(clean.anyAI).toBe(result.anyAI)
          expect(clean.headline).toBe(result.headline)
          expect(clean.verdict).toBe(result.verdict)
        }
      }
    }
    for (const item of fixtures) {
      await test.step(item.id,async () => {
        const start = Date.now()
        await paste(page,item.text)
        const baseline = await readScores(page,item)
        cases.push(baseline)
        if (item.label === 'generated') {
          await runStyles(page,item,baseline.headline,rewrites)
          await topEdit(page,item,baseline.headline,rewrites)
        }
        if (paired) console.log(test.info().project.name,item.id,baseline.verdict,Date.now()-start,'ms')
      })
    }
    if (!legacy) await directEdit(page)
    if (paired) {
      await paste(page, 'The library will open on Friday after the painters finish the stairs.')
      await expect(page.locator('.score-area h2')).toHaveText('Inconclusive')
    }
    expect(errors).toEqual([])
    expect(cases).toHaveLength(30)
    expect(rewrites.filter(r => r.edit !== 'Humanize')).toHaveLength(50)
    persist(cases,rewrites,probes)
  } finally { server.close() }
})

if(paired){
  test('@quality Strict detects the four reported AI examples',()=>{
    const rows=measured().probes.filter(r=>r.id.startsWith('S'))
    expect(rows.map(r=>r.id)).toEqual(['S01','S02','S03','S04'])
    for(const r of rows) expect.soft(['Lightly AI-Assisted','Moderately AI-Assisted','AI-Generated'],r.id).toContain(r.verdict)
  })
  test('@quality at least 75% of new casual AI samples receive alerts',()=>{
    const rows=measured().probes.filter(r=>r.id.startsWith('C'))
    expect(rows).toHaveLength(16)
    expect(rows.filter(r=>!['Human Written','Inconclusive'].includes(r.verdict)).length/rows.length).toBeGreaterThanOrEqual(.75)
  })
}
test('@quality human verdicts and polished narrative scores', () => {
  const {cases,summary} = measured()
  expect.soft(summary.humanCorrect).toBeGreaterThanOrEqual(9)
  expect.soft(summary.humanAsGenerated).toBe(0)
  expect(cases.filter(c => c.polished)).toHaveLength(2)
  for (const c of cases.filter(c => c.polished)) {
    expect.soft(c.headline,c.id).toBeLessThan(25)
    expect.soft(c.verdict,c.id).toBe('Human Written')
  }
})
test('@quality mixed paragraph localization and 30–70% involvement', () => {
  const rows = measured().cases.filter(c => c.label === 'moderate')
  expect(rows).toHaveLength(5)
  for (const row of rows) {
    expect.soft(row.headline,row.id).toBeGreaterThanOrEqual(30)
    expect.soft(row.headline,row.id).toBeLessThanOrEqual(70)
    expect.soft(row.localization?.hits,row.id + ' generated-side highlights').toBeGreaterThan(0)
    expect.soft(row.localization?.generatedMean,row.id + ' generated-side line scores')
      .toBeGreaterThan(row.localization!.humanMean)
  }
})
test('@quality generated verdicts and mean headline', () => {
  const {summary} = measured()
  expect.soft(summary.generatedCorrect).toBeGreaterThanOrEqual(9)
  expect.soft(summary.generatedMeanPct).toBeGreaterThan(75)
})
test('@quality rewrite integrity, coverage and score reduction', () => {
  const {rewrites} = measured()
  for (const edit of [...styles, 'Humanize']) {
    const rows = rewrites.filter(r => r.edit === edit)
    expect.soft(rows.length,edit+' coverage').toBe(10)
    expect.soft(rows.filter(r => r.issues.length).map(r => [r.id,r.issues]), edit+' integrity').toEqual([])
    expect.soft(rows.filter(r => !r.changed || r.delta > -.01).map(r => r.id),
      edit+' needs at least 0.01 pp reduction in every case').toEqual([])
  }
})
