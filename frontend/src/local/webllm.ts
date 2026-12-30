import workerURL from './webllm.worker.ts?worker&url'
import type { Style } from '../api'
import type { RewriteMessages } from './rewriteLLM'

type Status = 'idle' | 'loading' | 'ready' | 'writing' | 'unloading' | 'error'
type State = { status: Status; progress?: number; error?: string }
let state: State = { status: 'idle' }
const observers = new Set<() => void>()
export function subscribeWebLLM(fn: () => void) {
  observers.add(fn)
  return () => { observers.delete(fn) }
}
export const webLLMState = () => state
export function webLLMSupported() {
  try { return Boolean(isSecureContext && 'gpu' in navigator && window.caches) }
  catch { return false }
}
function update(next: State) {
  state = next
  observers.forEach(fn => fn())
}

let worker: Worker | undefined
let setup: AbortController | undefined
let job: { emit: (token: string) => void; finish: (error?: Error) => void } | undefined
let timeout: number | undefined

function terminate(error?: string) {
  clearTimeout(timeout)
  setup?.abort()
  setup = undefined
  worker?.terminate()
  worker = undefined
  job?.finish(Error(error ?? 'WebGPU model unloaded.'))
  update(error ? { status: 'error', error } : { status: 'idle' })
}

export function unloadWebLLM() {
  if (state.status !== 'ready' || !worker) return terminate()
  update({ status: 'unloading' })
  worker.postMessage({ op: 'unload' })
  timeout = window.setTimeout(() => terminate(), 3000)
}

const loadError = 'WebGPU setup failed. Check graphics support, storage and connectivity, or choose Rules.'
const generationError = 'WebGPU generation stopped unexpectedly. Try a shorter passage or reload the model.'

// Called only by the explicit setup control. Keep the large runtime outside
// the base offline cache, even for devices with native WebGPU support.
export async function prepareWebLLM() {
  if (state.status !== 'idle' && state.status !== 'error') return
  if (!webLLMSupported()) return terminate(loadError)
  const c = new AbortController()
  setup = c
  update({ status: 'loading', progress: 0 })
  try {
    if (import.meta.env.PROD) {
      const runtime = new URL(workerURL, document.baseURI)
      if (runtime.origin !== location.origin) throw Error()
      const cache = await caches.open('spyglass-webllm-runtime-v1')
      if (!await cache.match(runtime)) {
        const response = await fetch(runtime, { credentials: 'omit', redirect: 'error', signal: c.signal })
        if (!response.ok) throw Error()
        await cache.put(runtime, response)
      }
    }
    c.signal.throwIfAborted()
    const instance = new Worker(workerURL, { name: 'SpyGlass Qwen', type: 'module' })
    worker = instance
    instance.onerror = () => { if (worker === instance) terminate(state.status === 'loading' ? loadError : generationError) }
    instance.onmessage = ({ data }) => {
      if (worker !== instance) return
      switch (data.op) {
        case 'progress':
          update({ status: 'loading', progress: Math.max(0, Math.min(1, Number(data.progress) || 0)) })
          break
        case 'ready':
          setup = undefined
          update({ status: 'ready' })
          break
        case 'token':
          try { job?.emit(data.token) } catch (err) {
            job?.finish(err instanceof Error ? err : Error(generationError))
            instance.postMessage({ op: 'stop' })
          }
          break
        case 'complete': case 'incomplete':
          clearTimeout(timeout)
          job?.finish(data.op === 'complete' ? undefined : Error('Incomplete rewrite. Select a shorter passage.'))
          update({ status: 'ready' })
          break
        case 'unloaded': terminate(); break
        case 'failed': terminate(state.status === 'loading' ? loadError : generationError); break
      }
    }
    instance.postMessage({ op: 'load' })
  } catch {
    if (!c.signal.aborted) terminate(loadError)
  }
}

export function webLLMChunk(messages: RewriteMessages, style: Style, signal: AbortSignal, emit: (token: string) => void) {
  signal.throwIfAborted()
  const instance = worker
  if (!instance || state.status !== 'ready') throw Error(state.status === 'writing'
    ? 'A rewrite is already in progress.' : 'Load the WebGPU model in Settings or select Rules.')
  update({ status: 'writing' })
  return new Promise<void>((resolve, reject) => {
    const stop = () => {
      instance.postMessage({ op: 'stop' })
      job?.finish(new DOMException('Canceled','AbortError'))
      timeout = window.setTimeout(() => terminate(), 5000)
    }
    job = { emit, finish(error) {
      signal.removeEventListener('abort', stop)
      job = undefined
      if (error) reject(error)
      else resolve()
    } }
    signal.addEventListener('abort', stop, { once: true })
    instance.postMessage({ op: 'rewrite', messages, style })
  })
}
