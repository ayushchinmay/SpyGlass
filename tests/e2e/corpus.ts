import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { extname, resolve, sep } from 'node:path'
import type { AddressInfo } from 'node:net'
import { test } from '../../frontend/node_modules/@playwright/test'

export const version = process.env.SPYGLASS_UI_VERSION || '2.3'
if (!['2.1', '2.3','3.0'].includes(version)) throw Error('Expected SG 2.1, 2.3 or 3.0. Use the v2.2.0 tag for 2.2.')
export const legacy = version === '2.1'
export const paired = version === '3.0'
const run = process.env.SPYGLASS_UI_RUN || ''
if (run && !/^[a-z0-9][a-z0-9_-]{0,39}$/i.test(run)) throw Error('Invalid SPYGLASS_UI_RUN')
const folder = process.env.SPYGLASS_UI_EXPORT || (run ? run + '/export' : 'export')
if (paired && !run && folder !== 'export') throw Error('Set SPYGLASS_UI_RUN to keep the initial results')
const root = resolve(__dirname, '../..')
const build = resolve(root, legacy ? 'data/sg22/site21' : 'frontend/' + (process.env.SPYGLASS_UI_SITE || 'dist-pages'))
export const modelFiles = ['manifest.json','calibration.json','tokenizer_config.json','tokenizer.json','model.onnx']
  .map(name => resolve(root, 'data/sg30', folder, name))
const results = () => resolve(root, 'eval/results/ui-v' + version +
  (run ? '-' + run : '') + (paired ? '-' + test.info().project.name : '') + '.json')
const manifest = readFileSync(resolve(root, 'tests/fixtures/eval_corpus.json'))
const sha = (input: Buffer | string) => createHash('sha256').update(input).digest('hex')
export const pairedManifest = paired ? sha(readFileSync(modelFiles[0])) : undefined
const schema = 1
const identity = {
  schema, version, manifest: sha(JSON.stringify(JSON.parse(manifest.toString()))),
  ...(paired && { pairedManifest, run }),
  serviceWorker: sha(readFileSync(resolve(build, 'sw.js'))),
  detector: sha(readFileSync(resolve(build, 'model/spyglass.bin'))),
  tests: sha(['corpus.ts','detection-and-rewrite.spec.ts'].map(name =>
    readFileSync(resolve(__dirname, name), 'utf8').replace(/\r\n/g, '\n')).join('\n')),
}

export type Fixture = {
  id: string; label: 'human' | 'light' | 'moderate' | 'generated'; sha256: string
  text: string; polished: boolean; ai_start?: number; ai_fraction?: number
}
export const fixtures: Fixture[] = JSON.parse(readFileSync(resolve(root, 'data/sg22/fixtures.json'), 'utf8'))
const expected = JSON.parse(manifest.toString()).filter((r:{suite?:string})=>r.suite!=='strict')
export function strictFixtures():Fixture[] {
  const supplied = JSON.parse(readFileSync(resolve(root,'data/sg30/screens.json'),'utf8'))
  const extra = JSON.parse(manifest.toString()).filter((r:{suite?:string})=>r.suite==='strict')
  if(extra.length!==4) throw Error('Expected exactly four held-out regressions')
  return extra.map((r:Fixture)=>{
    const text = supplied.find((s:Fixture)=>s.id===r.id)?.text
    if(!text || sha(text)!==r.sha256) throw Error('Missing or changed local regression '+r.id)
    return {...r,text}
  })
}
export function casualFixtures():Fixture[] {
  const path=resolve(root,'data/sg30/strict/style.jsonl')
  return readFileSync(path,'utf8').trim().split(/\r?\n/).map(line=>JSON.parse(line))
    .filter(r=>r.source==='LocalQwen' && r.level===3 && r.text.trim().split(/\s+/).length>=80)
    .slice(0,16).map(({text},i)=>({id:'C'+String(i+1).padStart(2,'0'),text,
      label:'generated',polished:false,sha256:sha(text)}))
}
if (fixtures.length !== 30 || expected.length !== 30 || fixtures.some(({text,...meta}, i) =>
    meta.sha256 !== sha(text) || JSON.stringify(meta) !== JSON.stringify(expected[i])))
  throw Error('Local materialization does not match the frozen manifest.')

export type Detection = {
  id: string; label: Fixture['label']; verdict: string; headline: number; anyAI: number; polished: boolean
  intensity: number; disagreement: number; lines: number; highlighted: number
  bands: Record<string,number>; logOdds: Record<string, number>
  localization?: { generatedLines: number; hits: number; falseAlerts: number; humanMean: number; generatedMean: number }
}
export type Revision = {
  id: string; edit: string; changed: boolean; before: number; after: number; delta: number; issues: string[]
}
export const styles = ['Creative', 'Concise', 'Technical', 'Academic', 'Conversational']
export const avg = (xs: number[]) => xs.length ? xs.reduce((a,b) => a+b,0) / xs.length : 0
export const round = (n: number) => Math.round(n * 10000) / 10000

export function summarize(cases: Detection[], rewrites: Revision[]) {
  const human = cases.filter(c => c.label === 'human')
  const generated = cases.filter(c => c.label === 'generated')
  const light = cases.filter(c => c.label === 'light')
  const moderate = cases.filter(c => c.label === 'moderate')
  const positive = (r:Detection) => r.verdict.includes('AI')
  const exact = {human:'Human Written',light:'Lightly AI-Assisted',moderate:'Moderately AI-Assisted',generated:'AI-Generated'}
  const metrics = (rows:Detection[]) => {
    const humans = rows.filter(r=>r.label==='human'), ai = rows.filter(r=>r.label!=='human')
    const rate = (k:number,n:number) => ({k,n,rate:n?k/n:null})
    return {
      // Frozen fixtures are English and at least 80 words. Short controls run separately.
      eligibleFPR:rate(humans.filter(positive).length,humans.length),
      overallFPR:rate(humans.filter(positive).length,humans.length),
      abstention:rate(rows.filter(r=>r.verdict==='Inconclusive').length,rows.length),
      anyAIRecall:rate(ai.filter(positive).length,ai.length),
      exactClassRecall:rate(rows.filter(r=>r.verdict===exact[r.label]).length,rows.length),
    }
  }
  const localized = (r:Detection) => r.localization && r.localization.hits > 0 &&
    r.localization.generatedMean > r.localization.humanMean
  const byEdit = Object.fromEntries([...styles, 'Humanize'].map(edit => {
    const rows = rewrites.filter(r => r.edit === edit)
    return [edit, { attempted: 10, measured: rows.length,
      changed: rows.filter(r => r.changed).length, reduced: rows.filter(r => r.delta <= -.01).length,
      flagged: rows.filter(r => r.issues.length).length,
      meanChangePP: rows.length ? round(avg(rows.map(r => r.delta))) : null }]
  }))
  return {
    ...(paired && { metrics:{all:metrics(cases), human:metrics(human), light:metrics(light),
      moderate:metrics(moderate), generated:metrics(generated)} }),
    humanCorrect:human.filter(c => c.verdict === 'Human Written').length,
    humanAsGenerated:human.filter(c => c.verdict === 'AI-Generated').length,
    humanFlagged:human.filter(positive).length,
    polishedBelow25:human.filter(c => c.polished && c.headline < 25).length,
    lightFlagged:light.filter(positive).length, moderateFlagged:moderate.filter(positive).length,
    moderateInRange:moderate.filter(c => c.headline >= 30 && c.headline <= 70).length,
    moderateLocalized:moderate.filter(localized).length,
    generatedCorrect:generated.filter(c => ['AI-Generated','Moderately AI-Assisted'].includes(c.verdict)).length,
    generatedMeanPct:round(avg(generated.map(c => c.headline))),
    byEdit,
  }
}

export function persist(cases: Detection[], rewrites: Revision[], probes:Detection[] = []) {
  const summary = summarize(cases,rewrites)
  const report = { ...identity, offline: true, provider:'rules',
    ...(paired && {width:Number(test.info().project.name), selectionEditAndUndo:true}),
    scale:legacy ? 'Any AI signal, displayed percent rounded by SG-2.1' : paired ? 'Strict review score, percent' : 'Quick Balanced involvement, percent',
    summary, cases, rewrites, probes }
  writeFileSync(results(), JSON.stringify(report,null,2) + '\n')
  console.log('SG-' + version, JSON.stringify(summary))
}

export function measured() {
  const report = JSON.parse(readFileSync(results(),'utf8'))
  if(paired && report.width !== Number(test.info().project.name)) throw Error('Wrong viewport')
  for (const [k,v] of Object.entries(identity)) if (v !== report[k]) throw Error('Stale results. Run @functional first.')
  const cases:Detection[] = report.cases, rewrites:Revision[] = report.rewrites
  if (cases.length !== fixtures.length || cases.some((row,i) => row.id !== fixtures[i].id))
    throw Error('Incomplete results. Run @functional first.')
  return { cases, rewrites, probes:report.probes as Detection[], summary:summarize(cases,rewrites) }
}

const mime: Record<string,string> = {
  '.js':'text/javascript', '.mjs':'text/javascript', '.html':'text/html', '.css':'text/css',
  '.svg':'image/svg+xml', '.woff2':'font/woff2', '.webmanifest':'application/manifest+json',
  '.txt':'text/plain', '.wasm':'application/wasm',
}

// No open proxy, external requests, disk logging or access to the corpus via HTTP.
export async function site() {
  const server = createServer((req,res) => {
    try {
      const u = new URL(req.url ?? '', 'http://127.0.0.1')
      if (!u.pathname.startsWith('/SpyGlass/') || req.method !== 'GET') throw Error()
      const file = resolve(build, decodeURIComponent(u.pathname.slice(10)) || 'index.html')
      if (!file.startsWith(build + sep)) throw Error()
      const data = readFileSync(file)
      res.writeHead(200, {'Content-Type': mime[extname(file)] || 'application/octet-stream'})
      res.end(data)
    } catch { res.writeHead(404); res.end() }
  })
  await new Promise<void>((ok,fail) => server.once('error',fail).listen(0,'127.0.0.1',ok))
  const { port } = server.address() as AddressInfo
  return { url:'http://127.0.0.1:' + port + '/SpyGlass/', close() {
    if (!server.listening) return
    server.close()
    server.closeAllConnections()
  } }
}
