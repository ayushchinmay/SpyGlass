export type Band = 'Human Written' | 'Lightly AI-Assisted' | 'Moderately AI-Assisted' | 'AI-Generated' | 'Inconclusive'
export type Tier = 'Low' | 'Medium' | 'High'
export type Span = { start: number; end: number }
export type Line = Span & {
  index: number; text: string; words: number; score: number; confidence: Tier; band: Band
  short: boolean; excluded: boolean; voice_match: number | null; drift: number
  reasons: string[]; curvature: number | null; disagreement: number
  tokens?: { text: string; surprisal: number; rank: number }[]
}
export type Engine = {
  id: string; name: string; score: number | null; weight: number; contribution: number
  detail: string; raw?: number | null
}
export type Report = {
  balancedPolicy?: 'document-span-v1'
  ettin?: { score:number; tokens:number; truncated:boolean }
  quickEvidence?: { substantial:number; generation:number }
  sensitivity?: import('./local/pairedCore').Mode
  provisional?:boolean
  extent?:number
  instantBase?:{band:Band; involvement:number|null; confidence:Tier}
  paired?: import('./local/pairedCore').Paired
  involvement?: number | null; span_fraction?: number | null
  id: string; score: number; intensity: number; band: Band; confidence: Tier; calibrated: boolean
  words: number; lines: Line[]; engines: Engine[]; warnings: string[]; elapsed_ms: number
  voice_match: number | null; disagreement: number; intercept: number
  thresholds: Record<string, number>; conformal: null | { labels: string[]; alpha: number; n: number }
  histogram: number[]; baseline: number[]; ranks: number[] | null; version: string
}
export type Audit = {
  version: number; action: string; created_at: string; count: number
  brier_before: number | null; brier_after: number | null; fpr_before: number | null; fpr_after: number | null
}
export type Profile = {
  id: string; name: string; notes: string; esl: boolean; whitelist: string[]
  human: number; ai: number; assisted: number; count: number; version: number; tier: number; audit: Audit[]
}
export type Model = {
  id: string; name: string; installed: boolean; description: string; license: string; size_mb: number
}
export type Status = { models: Model[]; offline: boolean; version: string }
export type HistoryItem = {
  chapters?:number
  id: string; title: string; words: number; score: number | null
  band: Band | null; created_at: string; profile_id: string | null
}
export type SavedDoc = { id: string; title: string; text: string; profile_id: string | null; result: Report | null; book?: import('./local/bookPlan').BookReport }
export type Suggestion = Span & { original: string; replacement: string | null; reason: string; category: string }
export type Options = { contractions: boolean; casual: boolean; region: 'US' | 'UK' | 'keep'; relaxed: boolean }
export type Synonyms = {
  query: string; groups: { pos: string; tone: string; words: { word: string; overused: boolean }[] }[]; source: string
}
export type Style = 'creative' | 'concise' | 'technical' | 'academic' | 'conversational'
export const standalone = import.meta.env.VITE_STANDALONE === 'true'
export type Provider = 'ollama' | 'llamacpp' | 'rules'
export type Config = { provider: Provider; model: string; port: number; engines: string[]; history: boolean }
export type Doc = { title: string; text: string; example?: boolean }
export type Notify = (message: string, error?: boolean) => void
export type Panel = 'overview' | 'lines' | 'fingerprint' | 'humanize' | 'paraphrase' | 'history'
export type StreamMessage =
  | { type: 'engine'; engine: Engine } | { type: 'progress'; message: string }
  | { type: 'result'; result: Report } | { type: 'error'; message: string }
  | { type: 'token'; text: string } | { type: 'done'; provider: string; alternatives?: string[] }

async function request(path: string, payload?: unknown, signal?: AbortSignal, method?: string) {
  const isFile = payload instanceof FormData
  let res: Response
  try {
    res = await fetch('/api/' + path, {
      method: method ?? (payload !== undefined ? 'POST' : 'GET'),
      signal, cache: 'no-store', redirect: 'error',
      headers: !isFile && payload !== undefined ? { 'Content-Type': 'application/json' } : {},
      body: isFile ? payload : JSON.stringify(payload),
    })
  } catch (err) {
    if (signal?.aborted) throw err
    throw new Error('SpyGlass could not reach the local server. Check that it is running.')
  }
  if (!res.ok) {
    const detail = (await res.json().catch(() => null))?.detail
    const message = Array.isArray(detail) ? detail.map(v => v.msg).join(' · ') : detail
    throw new Error(typeof message === 'string' ? message : 'Local request failed (' + res.status + ').')
  }
  return res
}

export async function api<T>(path: string, payload?: unknown, signal?: AbortSignal, method?: string): Promise<T> {
  if (standalone) {
    const { localRequest } = await import('./local/router')
    return await localRequest(path, payload, signal, method) as T
  }
  return (await request(path, payload, signal, method)).json()
}

export async function stream(
  path: string, payload: unknown, signal: AbortSignal, receive: (ev: StreamMessage) => void,
) {
  if (standalone) {
    const { localStream } = await import('./local/router')
    return localStream(path, payload, signal, receive)
  }
  const response = await request(path, payload, signal)
  const reader = response.body?.pipeThrough(new TextDecoderStream()).getReader()
  if (!reader) throw new Error('The local server sent an empty response.')
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (signal.aborted) return
      buffer += value ?? ''
      const lines = buffer.split(/\r?\n/)
      buffer = done ? '' : lines.pop() ?? ''
      for (const line of lines) {
        if (!line.startsWith('data:')) continue
        const event: StreamMessage = JSON.parse(line.slice(5))
        if (event.type === 'error') throw new Error(event.message)
        receive(event)
        if (event.type === 'done' || event.type === 'result') return
      }
      if (done) throw new Error('The local stream ended early. Try again.')
    }
  } finally { await reader.cancel().catch(() => {}) }
}

export async function readFile(file: File) {
  return (await import('./fileImport')).importLocal(file)
}

export const pct = (v: number | null, decimals = 0) => v == null ? '—' : (v * 100).toFixed(decimals) + '%'
export const signalPct = (v: number | null, decimals = 0) => {
  const limit = .01 / 10 ** decimals
  if (v == null) return '—'
  if (v > 1 - limit) return '>' + pct(1 - limit, decimals)
  if (v < limit) return '<' + pct(limit, decimals)
  return pct(v, decimals)
}
export const decimal = (v: number | null, places = 2) => v == null ? '—' : v.toFixed(places)
export const errorText = (err: unknown) => err instanceof Error ? err.message : 'Something went wrong.'
export const dateLabel = (s: string) => new Date(s).toLocaleString(undefined,
  { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
export const count = (s: string) => s.trim().match(/\S+/g)?.length ?? 0
export const normal = (s: string) => s.replace(/\r\n?/g, '\n')
export function splice(text: string, range: Span, replacement: string) {
  return text.slice(0, range.start) + replacement + text.slice(range.end)
}
export function tone(band: Band | undefined) {
  switch (band) {
    case 'AI-Generated': return 'coral'
    case 'Moderately AI-Assisted': return 'orange'
    case 'Lightly AI-Assisted': return 'gold'
    case 'Human Written': return 'sage'
    default: return 'neutral'
  }
}
export { SCAN_LIMIT as LIMIT } from './local/bookPlan'
export const ACCEPT = '.txt,.md,.docx,.pdf'
export const defaultConfig: Config = {
  provider: standalone ? 'rules' : 'ollama', port: 11434, model: 'qwen3.5:4b', engines: [], history: false,
}
export function savedSetting<T>(key: string, fallback: T): T {
  try { return JSON.parse(localStorage.getItem('spyglass.' + (standalone ? 'pages.' : '') + key) ?? 'null') ?? fallback }
  catch { return fallback }
}
export function remember(key: string, value: unknown) {
  try { localStorage.setItem('spyglass.' + (standalone ? 'pages.' : '') + key, JSON.stringify(value)) }
  catch { /* Some private windows disable storage. Keep settings in memory. */ }
}
