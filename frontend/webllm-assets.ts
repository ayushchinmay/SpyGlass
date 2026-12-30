import { createHash } from 'node:crypto'
import { Buffer } from 'node:buffer'
import type { Plugin } from 'vite'

// WebLLM 0.2.89 embeds two complete Emscripten modules as very large
// JavaScript literals. Ship the original WASM files as content-addressed
// binary assets. Fail closed on upstream packaging or byte changes.
const pinned = [
  '80eb86a9e61e8148a45d60973ec29ffb85077a3e42cee8f042e1452fffd63774',
  'f261cfa549b857d50c67d052be66814beefce2ec17fdc96370a051a03ad66665',
]

// This function is included only in the optional worker. The worker has
// access to these binaries only during explicit WebGPU model setup.
const loadAsset = `async function loadSpyGlassWasm(name, hash) {
  const url = new URL(name, self.location.href)
  const cache = await caches.open('spyglass-webllm-runtime-v1')
  const cached = await cache.match(url)
  const response = cached || await fetch(url, {credentials:'omit', mode:'same-origin', redirect:'error'})
  if (!response.ok) throw Error('Missing WebLLM runtime')
  const data = await response.arrayBuffer()
  const digest = await crypto.subtle.digest('SHA-256', data)
  const hex = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2,'0')).join('')
  if (hex !== hash) {
    if (cached) await cache.delete(url)
    throw Error('Unexpected WebLLM runtime')
  }
  if (!cached) await cache.put(url, new Response(data, {headers:{'Content-Type':'application/wasm'}}))
  return new Uint8Array(data)
}`

export function webllmAssets(): Plugin {
  return {
    name: 'spyglass-webllm-assets', enforce: 'pre', apply: 'build',
    transform(code, id) {
      if (!id.replaceAll('\\','/').endsWith('/@mlc-ai/web-llm/lib/index.js')) return
      const emitted = new Set<string>()
      const pattern = /wasmBinaryFile="data:application\/octet-stream;base64,([A-Za-z0-9+/=]+)";if\(!isDataURI\(wasmBinaryFile\)\)\{wasmBinaryFile=locateFile\(wasmBinaryFile\);\}function getBinarySync\(file\)\{[^"]+throw "both async and sync fetching of the wasm failed"\}function getBinaryPromise\(binaryFile\)\{return Promise\.resolve\(\)\.then\(\(\)=>getBinarySync\(binaryFile\)\)\}/g
      const transformed = code.replace(pattern, (_, encoded: string) => {
        const bytes = Buffer.from(encoded, 'base64')
        const hash = createHash('sha256').update(bytes).digest('hex')
        if (!pinned.includes(hash) || !WebAssembly.validate(new Uint8Array(bytes))) this.error('Unknown WebLLM WASM file')
        const name = 'webllm-' + hash.slice(0, 16) + '.wasm'
        emitted.add(name)
        this.emitFile({type:'asset', fileName:'assets/'+name, source:bytes})
        return 'wasmBinaryFile="' + name + '";function getBinaryPromise(binaryFile){return loadSpyGlassWasm(binaryFile,"'+hash+'")}'
      })
      if (emitted.size !== pinned.length) this.error('WebLLM packaging changed. Review the optional binary assets.')
      return {code:loadAsset + '\n' + transformed, map:null}
    },
  }
}
