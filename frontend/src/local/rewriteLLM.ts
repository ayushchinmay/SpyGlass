import type { Config, Style } from '../api'
import type { Voice } from './editing'
import { desktop, desktopChunk, verifyDesktop } from './desktopAI'
import { rewritePrompt, rewriteContext } from './editingPrompts'
import { factualRuns } from './editingEvidence'

export type RewriteMessages = [{ role: 'system'; content: string }, { role: 'user'; content: string }]
type Request = Pick<Config, 'provider' | 'model' | 'port'> & { text: string; style: Style; phrase?: boolean; paraphrase?: boolean }

// Prefer paragraph and sentence boundaries. Keep surrounding whitespace outside
// the prompt so adjacent pieces cannot accidentally run together.
function* pieces(text: string, limit: number) {
  while (text.length > limit) {
    const head = text.slice(0, limit)
    let end = -1
    for (const re of [/\n/g, /(?<=[.!?])\s/g, /\s/g]) {
      end = [...head.matchAll(re)].pop()?.index ?? -1
      if (end >= limit / 3) break
    }
    if (end < 0) throw Error('Select a shorter passage without long unbroken strings.')
    yield text.slice(0,end + 1)
    text = text.slice(end + 1)
  }
  yield text
}

export async function rewriteLLM(request: Request, voice: Voice, signal: AbortSignal, emit: (token: string) => void) {
  const { provider, model, text, style, phrase } = request
  if (!desktop(provider)) throw Error('Select a local provider in Settings.')
  const context = await verifyDesktop(request, provider, signal)
  const system = rewritePrompt(style, phrase, voice.traits, request.paraphrase)
  const limit=Math.min(2100,Math.floor(context/2))
  const runs=factualRuns(text,voice.whitelist).flatMap(run=>run.keep ? [run] :
    Array.from(pieces(run.text,limit),part=>({text:part,keep:false})))
  for (const {text:part,keep} of runs) {
    signal.throwIfAborted()
    if(keep){ emit(part); continue }
    const input = part.trim()
    if (!input) { emit(part); continue }
    const profile = rewriteContext(voice, input)
    const messages: RewriteMessages = [
      { role: 'system', content: system },
      { role: 'user', content: JSON.stringify({ profile, manuscript: input }) },
    ]
    let output = ''
    const append = (token: string) => {
      signal.throwIfAborted()
      output += token
      if (output.length > Math.max(6000, input.length * 6)) throw Error('Unusually long rewrite. Try a shorter passage.')
      if (/<\/?think>|<\|(?:im_start|im_end|endoftext)\|>/i.test(output))
        throw Error('Model formatting leaked into the rewrite. Try another model.')
      emit(token)
    }
    emit(part.slice(0,part.indexOf(input)))
    await desktopChunk(provider, model, context, messages, style, signal, append)
    if (!output.trim()) throw Error('The local model returned no text.')
    emit(part.slice(part.trimEnd().length))
  }
}
