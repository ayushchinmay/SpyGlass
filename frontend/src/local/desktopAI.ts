import { api, standalone, type Config, type Style } from '../api'
import type { RewriteMessages } from './rewriteLLM'

export type Desktop = 'ollama' | 'llamacpp'
export type Installed = Record<Desktop, string[]>
export const ports = { ollama: 11434, llamacpp: 8080 } as const
const hosts = { ollama: 'http://localhost:11434', llamacpp: 'http://localhost:8080' }
const names = { ollama: 'Ollama', llamacpp: 'llama.cpp' }
const unsupported = 'Check local network permission and CORS in Settings or choose Fast Offline Rules (Basic).'
const discoveryTimeout = 4500

export function desktop(provider: string): provider is Desktop {
  return provider === 'ollama' || provider === 'llamacpp'
}

function localName(name: unknown): name is string {
  return typeof name === 'string' && name.length <= 160 && !name.includes('..') && !/cloud/i.test(name)
    && /^[\w.-]+(?:\/[\w.-]+){0,2}(?::[\w.+-]+)?$/.test(name)
}

// Addresses, endpoints and methods never come from a document, setting or model response.
async function connect(provider: Desktop, path: string, signal: AbortSignal, body?: object) {
  let res: Response
  try {
    res = await fetch(hosts[provider] + path, {
      method: body ? 'POST' : 'GET', mode: 'cors', credentials: 'omit', redirect: 'error',
      cache: 'no-store', referrerPolicy: 'no-referrer', signal,
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    signal.throwIfAborted()
    throw Error('Cannot reach ' + names[provider] + '. ' + unsupported)
  }
  if (!res.ok || !res.body) throw Error(names[provider] + ' returned HTTP ' + res.status + '. Check the local model.')
  return res.body.pipeThrough(new TextDecoderStream()).getReader()
}

async function metadata(provider: Desktop, path: string, signal: AbortSignal, body?: object) {
  const reader = await connect(provider, path, AbortSignal.any([signal, AbortSignal.timeout(discoveryTimeout)]), body)
  try {
    let raw = ''
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      raw += value
      if (raw.length > 2_000_000) throw Error('Local model metadata is too large.')
    }
    return JSON.parse(raw)
  } catch {
    throw Error('Invalid model metadata. No writing was sent.')
  } finally { await reader.cancel().catch(() => {}) }
}

async function list(provider: Desktop, signal: AbortSignal): Promise<string[]> {
  const ollama = provider === 'ollama'
  const data = await metadata(provider, ollama ? '/api/tags' : '/v1/models', signal)
  const records = ollama ? data?.models : data?.data
  if (!Array.isArray(records)) throw Error('Invalid local model list.')
  const result = new Set<string>()
  for (const row of records) {
    const name = ollama ? row?.name ?? row?.model : row?.id
    if (!localName(name) || row?.remote_host || row?.remote_model ||
        /(?:^|[\/_.:-])(?:embeddinggemma|embedding|embed|embeddings|rerank|reranker)(?:$|[\/_.:-])/i.test(name)) continue
    result.add(name)
    if (result.size >= 512) break
  }
  return [...result]
}

// Setup distinguishes an empty model list from an unreachable provider.
export { list as listDesktopModels }

// Discovery runs only on a deliberate button click. Failure on one port does
// not turn a CORS block on that port into a failure for the other provider.
export async function discover(signal: AbortSignal): Promise<Installed> {
  if (!standalone) return api<Installed>('models/installed', undefined, signal)
  const [ollama, llamacpp] = await Promise.all([
    list('ollama', signal).catch(() => []), list('llamacpp', signal).catch(() => []),
  ])
  signal.throwIfAborted()
  return { ollama, llamacpp }
}

export async function verifyDesktop(config: Pick<Config, 'model' | 'port'>, provider: Desktop, signal: AbortSignal) {
  const { model, port } = config
  if (!standalone) {
    const result = await api<{ context: number }>('models/test', { provider, model, port }, signal)
    return result.context
  }
  if (!localName(model) || port !== ports[provider] || !(await list(provider, signal)).includes(model))
    throw Error('Choose an installed local model in Settings. No writing was sent.')
  if (provider === 'ollama') {
    const info = await metadata(provider, '/api/show', signal, { model })
    const format = String(info?.details?.format ?? '').toLowerCase()
    if (!info || info.remote_host || info.remote_model || !['gguf','safetensors'].includes(format)
        || !info.model_info || typeof info.model_info !== 'object' || !Object.keys(info.model_info).length)
      throw Error('Ollama did not confirm local weights. No writing was sent.')
    if (Array.isArray(info.capabilities) && !info.capabilities.includes('completion'))
      throw Error('Select a text generation model. No writing was sent.')
    return 4096
  }
  const props = await metadata(provider, '/props', signal)
  const path = props?.model_path
  if (typeof path !== 'string' || !path.trim() || path.includes('://') || /^[\\/]{2}/.test(path))
    throw Error('llama.cpp must serve a local file in single-model mode. No writing was sent.')
  const context = props.default_generation_settings?.n_ctx ?? 4096
  if (!Number.isInteger(context) || context < 2048) throw Error('Set a local context of at least 2,048 tokens.')
  return Math.min(context, 8192)
}

const temperatures: Record<Style,number> = { creative: .65, concise: .3, technical: .2, academic: .3, conversational: .5 }
export async function desktopChunk(provider: Desktop, model: string, context: number,
  messages: RewriteMessages, style: Style, signal: AbortSignal, emit: (token: string) => void) {
  const ollama = provider === 'ollama'
  const temperature = temperatures[style]
  const limit = Math.min(2048, Math.floor(context / 2))
  const body = { model, messages, stream: true, ...(
    ollama ? { think: false, keep_alive: 0, options: { temperature, num_ctx: context, num_predict: limit } }
      : { temperature, max_tokens: limit, chat_template_kwargs: { enable_thinking: false } }
  ) }
  const reader = await connect(provider, ollama ? '/api/chat' : '/v1/chat/completions',
    AbortSignal.any([signal, AbortSignal.timeout(300000)]), body)
  try {
    let buffer = ''
    for (;;) {
      const { done, value } = await reader.read()
      signal.throwIfAborted()
      buffer += value ?? ''
      if (buffer.length > 1_000_000) throw Error('Unexpectedly large local response.')
      const lines = buffer.split(/\r?\n/)
      buffer = done ? '' : lines.pop() ?? ''
      for (const line of lines) {
        if (!line.trim() || (!ollama && !line.startsWith('data:'))) continue
        const json = ollama ? line : line.slice(5).trim()
        if (!ollama && json === '[DONE]') return
        let item
        try { item = JSON.parse(json) } catch { throw Error('The local model returned an invalid stream.') }
        if (item.error) throw Error('Local generation failed. Check memory and context limits.')
        const choice = item.choices?.[0]
        const reason = ollama ? item.done_reason : choice?.finish_reason
        if (reason && reason !== 'stop') throw Error('The model stopped early. Choose a shorter passage.')
        const token = ollama ? item.message?.content : choice?.delta?.content
        if (typeof token === 'string' && token) emit(token)
        if (ollama ? item.done === true : reason === 'stop') return
      }
      if (done) throw Error('The local stream ended early. Try again.')
    }
  } finally { await reader.cancel().catch(() => {}) }
}
