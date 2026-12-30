import workerAsset from './neural.worker.ts?worker&url'
import wasmAsset from 'onnxruntime-web/ort-wasm-simd-threaded.asyncify.wasm?url'
import type { Report } from '../api'
import { cacheName, files, ettinFiles, ettinScope, type Job, type Reply, type Score } from './neuralFiles'

const root = new URL('.', document.baseURI).href
const workerURL = new URL(workerAsset, document.baseURI).href
const runtime = new URL(wasmAsset, document.baseURI).href

export function needsReview(report: Report) {
  return !report.paired && report.sensitivity === 'balanced' && report.band === 'Inconclusive' &&
    report.involvement != null && !report.provisional && report.version === 'SG-2.3'
}

function diagnostic(compact:boolean) {
  const scope = compact ? ettinScope(root) : cacheName(root)
  const preference = scope + ':enabled'
  const supported = globalThis.isSecureContext && !!globalThis.caches && !!globalThis.crypto?.subtle && !!globalThis.Worker
  const listeners = new Set<() => void>()
  let pending: AbortController | null = null

  function optedIn() {
    try { return localStorage.getItem(preference) === 'yes' } catch { return false }
  }
  let state = {
    enabled: supported && optedIn(), supported, busy: false, scanning: false,
    ready: false, partial: false, progress: 0, message: '', error: '',
  }
  const getNeural = () => state
  function subscribeNeural(listener: () => void) {
    listeners.add(listener)
    return () => { listeners.delete(listener) }
  }
  function update(changes: Partial<typeof state>) {
    state = { ...state, ...changes }
    for (const listener of listeners) listener()
  }
  function enableNeural(enabled: boolean) {
    if (!enabled) pending?.abort()
    try { localStorage.setItem(preference, enabled ? 'yes' : 'no') } catch { /* Private session only. */ }
    update({ enabled, error: '', message: '' })
  }

  const previousScope = 'spyglass-neural:' + root + ':tmr-b9aa251e-ort-1311'
  async function cacheState() {
    if (!supported || !await caches.has(scope)) return { ready: false, partial: !compact && supported && await caches.has(previousScope) }
    const cache = await caches.open(scope)
    const keys = new Set((await cache.keys()).map(r => r.url))
    return { ready: [workerURL, runtime, ...(compact ? ettinFiles : files).map(f => f.url)].every(url => keys.has(url)), partial: keys.size > 0 }
  }

  async function checkNeural() {
    try { update(await cacheState()) }
    catch { update({ supported: false, enabled: false, error: 'This browser does not permit offline model storage.' }) }
  }

  function run(job: Job, signal: AbortSignal) {
    signal.throwIfAborted()
    return new Promise<Score>((resolve, reject) => {
      const worker = new Worker(workerURL, { type: 'module', name: compact ? 'SpyGlass Ettin review' : 'SpyGlass local Desklib' })
      const abort = () => { finish(); reject(signal.reason) }
      const timer = setTimeout(() => {
        finish()
        reject(Error('Neural processing timed out. The default detector is still available.'))
      }, job.action === 'install' ? 900_000 : 120_000)
      function finish() {
        signal.removeEventListener('abort', abort)
        clearTimeout(timer)
        worker.terminate() // Release both the model and its WebGPU/WASM allocation.
      }
      signal.addEventListener('abort', abort, { once: true })
      worker.onmessage = ({ data }: MessageEvent<Reply>) => {
        if (data.type === 'progress') {
          update({ message: data.message, progress: data.progress })
          return
        }
        finish()
        if (data.type === 'error') reject(Error(data.message))
        else resolve(data)
      }
      worker.onerror = event => {
        event.preventDefault()
        finish()
        reject(Error('The neural worker could not start. Refresh its files in Settings.'))
      }
      worker.postMessage({...job,ettin:compact})
    })
  }

  function cancelNeural() { pending?.abort() }

  async function installNeural() {
    if (pending || !supported) return
    const active = pending = new AbortController()
    const { signal } = active
    update({ busy: true, progress: 0, message: 'Preparing local detector', error: '' })
    try {
      const cache = await caches.open(scope)
      // Only this explicit action fetches the optional worker. The site service
      // worker serves this copy on later offline scans, even after a restart.
      const worker = await fetch(workerURL, { signal, credentials: 'omit', mode: 'same-origin', redirect: 'error' })
      if (!worker.ok || !worker.headers.get('content-type')?.includes('javascript')) {
        throw Error('The neural worker could not be loaded. Reopen SpyGlass and retry.')
      }
      await cache.put(workerURL, worker)
      const result = await run({ action: 'install', root, runtime }, signal)
      enableNeural(true)
      update({ ready: true, message: 'Verified for offline analysis · ' + result.device })
    } catch (error) {
      if (signal.aborted) update({ message: 'Setup canceled. Verified files can be reused.' })
      else update({ message: '', error: error instanceof Error ? error.message : 'Neural model setup failed.' })
    } finally {
      await checkNeural()
      pending = null
      update({ busy: false })
    }
  }

  async function removeNeural() {
    if (pending) return
    enableNeural(false)
    try {
      await caches.delete(scope)
      if (!compact) await caches.delete(previousScope)
      update({ ready: false, partial: false, progress: 0, message: 'Neural files removed from this browser.' })
    } catch { update({ error: 'The browser could not clear these files.' }) }
  }

  /** Optional independent diagnostic for explicit manual scans only. */
  async function enhance(report: Report, signal?: AbortSignal) {
    if (!state.enabled || (compact && !needsReview(report))) return
    signal?.throwIfAborted()
    const original = report.lines.filter(line => !line.excluded && line.words)
    if (original.reduce((n, line) => n + line.words, 0) < 80 || report.engines[0]?.score == null) {
      if (!compact) report.warnings.push('The Desklib second opinion needs at least 80 original words of supported English prose.')
      return
    }
    if (pending) {
      report.warnings.push((compact ? 'Ettin' : 'Desklib') + ' was busy. The scan completed without its second opinion.')
      return
    }
    const start = performance.now()
    const active = pending = new AbortController()
    const abort = () => active.abort()
    signal?.addEventListener('abort', abort, { once: true })
    update({ scanning: true })
    try {
      const status = await cacheState()
      if (!status.ready) {
        update(status)
        throw Error('Optional neural files are missing. Refresh them in Settings to enable this diagnostic.')
      }
      const text = original.map(line => line.text).join('\n')
      const r = await run({ action: 'scan', root, runtime, text }, active.signal)
      if (compact) {
        report.ettin = {score:r.score,tokens:r.tokens!,truncated:!!r.truncated}
        return
      }
      const scopeText = r.used === r.windows ? r.used + (r.used === 1 ? ' window' : ' windows') :
        r.used + ' evenly spaced windows of ' + r.windows
      report.engines.push({
        id: 'desklib', name: 'Desklib DeBERTa', score: r.score, raw: r.score, weight: 0, contribution: 0,
        detail: 'Experimental binary classifier · ' + r.device + ' · ' + scopeText +
          '. Human responses to prompts are especially prone to false alerts. This uncalibrated score has no effect on involvement, highlights or verdict.',
      })
    } catch (error) {
      signal?.throwIfAborted()
      report.warnings.push(active.signal.aborted ? 'Neural diagnostic canceled.' :
        error instanceof Error ? error.message : 'Optional neural diagnostic unavailable.')
    } finally {
      signal?.removeEventListener('abort', abort)
      pending = null
      update({ scanning: false })
      report.elapsed_ms += Math.round(performance.now() - start)
    }
  }
  return {getNeural, subscribeNeural, enableNeural, checkNeural, installNeural, cancelNeural, removeNeural, enhance}
}

export const ettin = diagnostic(true)
export const desklib = diagnostic(false)
export async function enhance(report:Report,signal?:AbortSignal) {
  await ettin.enhance(report,signal)
  await desklib.enhance(report,signal)
}
