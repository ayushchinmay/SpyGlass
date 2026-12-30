/** Seal the static deployment. Cache names are both site- and build-specific. */
import { createHash } from 'node:crypto'
import { readFileSync as read, writeFileSync as write, existsSync, readdirSync, mkdirSync } from 'node:fs'
import { join } from 'node:path'

const dir = process.argv[2] ?? 'dist-pages'
if (!['dist-pages','dist-download','.qa-offline-setup','.qa-v3','.qa-ui3','.qa-rewrite3','.qa-paired3'].includes(dir)) throw Error('Unknown browser destination')
if (['dist-download','.qa-offline-setup'].includes(dir) && process.env.VITE_PUBLISH_MAA==='true') throw Error('Download must exclude MAA1')
// Keep the model credits readable offline even when only file import is offered.
mkdirSync(join(dir,'optional-models'),{recursive:true})
write(join(dir,'optional-models/MODEL_LICENSE.txt'),read('../MODEL_LICENSE'))
if (process.env.VITE_PUBLISH_MAA === 'true') {
  const data = read('../data/sg22/maa/maa.bin')
  if(createHash('sha256').update(data).digest('hex')!=='852e711b4fe2d054c8f80e546976dd58ce0ef3dcc2f81924662f6184abfe0b1e') throw Error('Review changed MAA1 model before releasing.')
  write(join(dir,'optional-models/maa.bin'),data)
}
write(join(dir,'LICENSE.txt'),read('../LICENSE'))
const mustHave = ['index.html','THIRD_PARTY_NOTICES.txt','model/spyglass.bin','model/NOTICE.txt','dictionary/english-v1.bin','dictionary/NOTICES.txt']
for (const path of mustHave) if (!existsSync(join(dir,path))) throw Error('Missing browser resource '+path)
write(join(dir,'.nojekyll'),'')
write(join(dir,'manifest.webmanifest'),JSON.stringify({
  name:'SpyGlass Writing Studio',short_name:'SpyGlass',start_url:'./',scope:'./',display:'standalone',
  theme_color:'#126654',background_color:'#f5f5ef',
  icons:[{src:'spyglass.svg',type:'image/svg+xml',sizes:'any'}],
}))
const page = join(dir,'index.html')
const csp = "default-src 'self'; connect-src 'self' http://localhost:11434 http://localhost:8080; worker-src 'self' blob:; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; object-src 'none'; form-action 'none'; base-uri 'none'; frame-src 'none'"
write(page, read(page,'utf8').replace('<head>', '<head>\n    <meta http-equiv="Content-Security-Policy" content="'+csp+'">\n    <link rel="manifest" href="./manifest.webmanifest">'))
function list(d,pre=''){
  return readdirSync(d,{withFileTypes:true}).flatMap(f=>f.isDirectory()?list(join(d,f.name),pre+f.name+'/'):[pre+f.name])
}
const optional = /^assets\/(?:neural\.worker-|ort-wasm-)/
const assets = list(dir).filter(a=>!['.nojekyll','sw.js','optional-models/maa.bin'].includes(a) && !optional.test(a)).sort()
const hash = createHash('sha256').update('SpyGlass 3.4.1')
let bytes = 0
for (const f of assets) {
  if (/(\.map|\.jsonl|\.sqlite|\.db|\.safetensors|\.parquet|\.env)$/i.test(f)) throw Error('Unexpected file '+f)
  const source=read(join(dir,f))
  hash.update(f).update(source)
  bytes+=source.length
}
const worker = read('offline-worker.js','utf8')
const version=hash.update(worker).digest('hex').slice(0,16)
write(join(dir,'sw.js'),worker.replace('__BUILD__',version).replace('__FILES__',JSON.stringify(assets)))
console.log('Precache:',assets.length,'files,',(bytes/1e6).toFixed(2),'MB, build',version)
