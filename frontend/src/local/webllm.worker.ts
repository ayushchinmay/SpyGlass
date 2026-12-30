// One private worker per loaded model. The entry chunk itself is optional and
// the main thread never imports WebLLM or starts GPU discovery during a scan.
import { CreateMLCEngine, prebuiltAppConfig, type MLCEngine } from '@mlc-ai/web-llm'
import type { RewriteMessages } from './rewriteLLM'
import type { Style } from '../api'

const model = 'Qwen2.5-1.5B-Instruct-q4f32_1-MLC'
let engine: MLCEngine | undefined
type Message = { op: 'load' | 'stop' | 'unload' } |
  { op: 'rewrite'; messages: RewriteMessages; style: Style }
const temperatures: Record<Style,number> = { creative:.65, concise:.3, technical:.2, academic:.3, conversational:.5 }

async function load() {
  const record = prebuiltAppConfig.model_list.find(m => m.model_id === model)
  if (!record || record.model !== 'https://huggingface.co/mlc-ai/' + model
    || !record.model_lib.startsWith('https://raw.githubusercontent.com/mlc-ai/binary-mlc-llm-libs/')) throw Error()
  // Cache immutable revisions so a change on either upstream main branch
  // cannot mix new runtime files with a partially cached installation.
  const pinned = {
    ...record,
    model: record.model + '/resolve/a822ee410075710c9673005eafa017b90136b85d/',
    model_lib: record.model_lib.replace('/main/', '/031aa891fe09882276f106a580f29161fc1968e2/'),
  }
  engine = await CreateMLCEngine(model, {
    appConfig: { model_list: [pinned], cacheBackend: 'cache' },
    logLevel: 'ERROR',
    initProgressCallback: ({ progress }) => postMessage({ op: 'progress', progress }),
  })
  // Weight setup must finish before any document enters the worker.
  // Disallow subsequent fetches during generation, even if a cache entry expires.
  globalThis.fetch = async () => { throw Error('Network unavailable during rewriting.') }
  postMessage({ op: 'ready' })
}

async function rewrite(messages: RewriteMessages, style: Style) {
  if (!engine) throw Error()
  let finished = false
  try {
    const chunks = await engine.chat.completions.create({
      model, messages, stream: true, temperature: temperatures[style], max_tokens: 1800,
      repetition_penalty: 1.06,
    })
    for await (const chunk of chunks) {
      const choice = chunk.choices[0]
      if (choice?.delta.content) postMessage({ op: 'token', token: choice.delta.content })
      if (choice?.finish_reason === 'stop') finished = true
    }
  } finally { await engine.resetChat() }
  postMessage({ op: finished ? 'complete' : 'incomplete' })
}

self.onmessage = async ({ data }: MessageEvent<Message>) => {
  try {
    switch (data.op) {
      case 'load': await load(); break
      case 'rewrite': await rewrite(data.messages, data.style); break
      case 'stop': await engine?.interruptGenerate(); break
      case 'unload': await engine?.unload(); postMessage({ op: 'unloaded' }); break
    }
  } catch {
    // The runtime's raw error may include prompt data and must not be surfaced.
    postMessage({ op: 'failed' })
  }
}
