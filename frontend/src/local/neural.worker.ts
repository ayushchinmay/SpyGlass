// Desklib DeBERTa classifier with weight-only INT8 compression and FP32 activations.
import { DebertaV2Tokenizer, env, LogLevel } from '@huggingface/transformers'
import * as ort from 'onnxruntime-web/webgpu'
import { cacheName, files, ettinScope, ettinFiles, wasm, type Job, type Reply, type Score } from './neuralFiles'
import { openEttin } from './ettinCore'

const send = (message: Reply) => self.postMessage(message)
const progress = (n: number, message: string) => send({ type: 'progress', progress: n, message })
type Resource = { url: string; sha: string; size: number }
const installFetch = globalThis.fetch.bind(globalThis)
// Inference runs in a fresh dedicated worker with no ordinary network capability.
// The only use of installFetch below is in the installation path, which receives no text.
globalThis.fetch = async () => { throw Error('Unexpected network request') }

async function verify(bytes: ArrayBuffer, file: Resource) {
  if (bytes.byteLength !== file.size) throw Error('Wrong asset size')
  const digest = await crypto.subtle.digest('SHA-256', bytes)
  const sha = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('')
  if (sha !== file.sha) throw Error('File verification failed')
}

async function cached(cache: Cache, file: Resource) {
  const hit = await cache.match(file.url)
  if (!hit) return null
  const bytes = await hit.arrayBuffer()
  try {
    await verify(bytes, file)
    return bytes
  } catch {
    await cache.delete(file.url)
    return null
  }
}

async function install(cache: Cache, runtime: Resource, compact:boolean) {
  const assets = [runtime, ...(compact ? ettinFiles : files)]
  const totalBytes = assets.reduce((sum,f)=>sum+f.size,0)
  let done = 0
  for (const file of assets) {
    const message = file === runtime ? 'Preparing ONNX runtime' : compact ? 'Downloading Ettin' : 'Downloading Desklib'
    progress(done / totalBytes, message)
    if (!await cached(cache, file)) {
      const response = await installFetch(file.url, {
        credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store',
        redirect: file === runtime ? 'error' : 'follow',
        mode: file === runtime ? 'same-origin' : 'cors',
      })
      if (response.status !== 200 || !response.body) throw Error('Unavailable file')
      if (file !== runtime) {
        const redirect = new URL(response.url)
        if (redirect.protocol !== 'https:' || !(redirect.host === 'huggingface.co' || redirect.host.endsWith('.hf.co'))) {
          throw Error('Unexpected asset origin')
        }
      }
      const buffer = new Uint8Array(file.size)
      const reader = response.body.getReader()
      let filled = 0, previous = 0
      for (;;) {
        const { done: finished, value } = await reader.read()
        if (finished) break
        if (filled + value.length > file.size) {
          await reader.cancel()
          throw Error('Oversize file')
        }
        buffer.set(value, filled)
        filled += value.length
        if (filled - previous >= 512 * 1024) {
          progress((done + filled) / totalBytes, message)
          previous = filled
        }
      }
      if (filled !== file.size) throw Error('Incomplete file')
      await verify(buffer.buffer, file)
      await cache.put(file.url, new Response(buffer, { headers: { 'Content-Length': String(file.size) } }))
    }
    done += file.size
  }
  progress(1, 'Verifying the local model')
}

async function configure(cache: Cache, runtime: Resource) {
  const binary = await cached(cache, runtime)
  const backend = ort.env.wasm
  if (!backend || !binary) throw Error('WASM unavailable')
  // ORT Web 1.31.1 embeds its asyncify module in the WebGPU build. Supplying
  // the matching binary avoids network lookups for JS and WASM in both modes.
  env.useWasmCache = false
  backend.wasmPaths = undefined
  backend.wasmBinary = binary
  backend.proxy = false
  backend.numThreads = 1
  env.allowRemoteModels = false
  env.allowLocalModels = true
  env.useBrowserCache = false
  env.useCustomCache = false
  env.useFSCache = false
  env.hfToken = null
  env.logLevel = LogLevel.NONE
  env.localModelPath = '/spyglass-offline/'
  env.fetch = async input => {
    const file = files.find(x => env.localModelPath + 'desklib/' + x.path === String(input))
    const data = file && await cached(cache, file)
    return data ? new Response(data) : new Response(null, { status: 404 })
  }
}

async function infer(ids: number[], cache: Cache, device: 'webgpu' | 'wasm'): Promise<Score> {
  // Reassemble only the two pinned, individually verified halves, in order.
  const parts = files.filter(f => f.path.startsWith('model.onnx.part'))
  const model = new Uint8Array(parts.reduce((sum, f) => sum + f.size, 0))
  let offset = 0
  for (const file of parts) {
    const part = await cached(cache, file)
    if (!part) throw Error('Missing weights')
    model.set(new Uint8Array(part), offset)
    offset += part.byteLength
  }
  const classifier = await ort.InferenceSession.create(model, {
    executionProviders: [device], graphOptimizationLevel: 'all', logSeverityLevel: 3,
  })
  try {
    // Balanced windows of up to 510 content tokens between CLS and SEP.
    const windows = Math.ceil(ids.length / 510)
    const used = Math.min(8, windows)
    let weighted = 0, mass = 0
    for (let j = 0; j < used; j++) {
      const i = used === 1 ? 0 : Math.round(j * (windows - 1) / (used - 1))
      const part = ids.slice(Math.floor(i * ids.length / windows), Math.floor((i + 1) * ids.length / windows))
      const row = BigInt64Array.from([1, ...part, 2], BigInt)
      const dims = [1, row.length]
      const { logits } = await classifier.run({
        input_ids: new ort.Tensor('int64', row, dims),
        attention_mask: new ort.Tensor('int64', new BigInt64Array(row.length).fill(1n), dims),
      })
      const value = Number(logits.data[0])
      if (logits.data.length !== 1 || !Number.isFinite(value)) throw Error('Unexpected classifier output')
      weighted += part.length / (1 + Math.exp(-value))
      mass += part.length
    }
    if (!mass) throw Error('No tokens')
    return { type: 'result', score: weighted / mass, device: device === 'webgpu' ? 'WebGPU' : 'WASM', used, windows }
  } finally {
    await classifier.release()
  }
}

self.onmessage = async ({ data }: MessageEvent<Job>) => {
  self.onmessage = null
  let preparing = data.action === 'install'
  try {
    const url = new URL(data.runtime)
    if (url.origin !== location.origin || new URL(data.root).origin !== location.origin ||
        !/\/ort-wasm-simd-threaded\.asyncify(?:-[\w-]+)?\.wasm$/.test(url.pathname)) throw Error('Unexpected runtime')
    const runtime = { ...wasm, url: url.href }
    const cache = await caches.open(data.ettin ? ettinScope(data.root) : cacheName(data.root))
    if (data.action === 'install') await install(cache, runtime, !!data.ettin)
    preparing = false
    const text = data.action === 'install' ? 'The train arrived this morning.' : data.text
    if (data.ettin) {
      const read = async (file?:Resource) => {
        const value = file && await cached(cache,file)
        if (!value) throw Error('Missing or invalid Ettin file')
        return value
      }
      const model = await openEttin(await read(runtime), name=>read(ettinFiles.find(f=>f.path===name)))
      try {
        send({type:'result',device:'WASM',used:1,windows:1,...await model.score(text)})
      } finally { await model.close() }
      return
    }
    await configure(cache, runtime)
    const tokenizer = await DebertaV2Tokenizer.from_pretrained('desklib', { local_files_only: true })
    const ids = tokenizer.encode(text, { add_special_tokens: false })
    if ('gpu' in navigator) {
      try { send(await infer(ids, cache, 'webgpu')); return }
      catch { /* Quantized operators or WebGPU may be unavailable. Retry locally. */ }
    }
    send(await infer(ids, cache, 'wasm'))
  } catch (err) {
    const quota = err instanceof DOMException && err.name === 'QuotaExceededError'
    send({ type: 'error', message: quota ? 'Browser storage is full. Free some space and retry.' :
      preparing ? 'Could not download or verify the neural files. Check your connection and retry.' :
        'The local neural model could not run. Check browser support and refresh its files in Settings.' })
  }
}
