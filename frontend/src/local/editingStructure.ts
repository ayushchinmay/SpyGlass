import type { Style, Suggestion } from '../api'
import { spans, words } from './detectorFeatures'

type Locked = (start: number, end: number) => boolean
type Register = Style | 'advisor'
const initial = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
const count = (s: string) => s.match(words)?.length ?? 0

// Keep tense and subject agreement. Target the whole light-verb construction,
// never a bare noun such as "analysis" that may be the subject of a sentence.
const actions: Record<string, [string, string, string]> = {
  analysis: ['analyze', 'analyzes', 'analyzed'],
  assessment: ['assess', 'assesses', 'assessed'],
  comparison: ['compare', 'compares', 'compared'],
  evaluation: ['evaluate', 'evaluates', 'evaluated'],
  examination: ['examine', 'examines', 'examined'],
  inspection: ['inspect', 'inspects', 'inspected'],
  investigation: ['investigate', 'investigates', 'investigated'],
  measurement: ['measure', 'measures', 'measured'],
  review: ['review', 'reviews', 'reviewed'],
  test: ['test', 'tests', 'tested'],
  decision: ['decide', 'decides', 'decided'],
  attempt: ['try', 'tries', 'tried'],
  reduction: ['reduce', 'reduces', 'reduced'],
}
const lightVerb = /\b(?:(conducts?|conducted|performs?|performed|carry out|carries out|carried out) an? (analysis|assessment|comparison|evaluation|examination|inspection|investigation|measurement|review|test) of|(makes?|made) an? (decision|attempt)(?= to\b)|(brings? about|brought about) a (reduction) in)\b/gi
const preamble = /^(?:(?:moreover|furthermore|additionally|in conclusion|to conclude|in summary|in addition),[ \t]+){0,4}(?:(?:it is|it['’]s) (?:worth noting|important to (?:note|recognize|acknowledge)) that[ \t]+)?/i
const opening = /^(We|I|They|She|He|It|You|The (?:team|project|system|study|report|company|program|model|tool|analysis|researchers|authors|participants)) ([a-z][a-z']*)\b/
const simpleVerb = /^(?:use|test|record|check|compare|find|see|note|save|collect|observe|measure|run|choose|chose|made|make|found|saw|ran|read|write|wrote|take|took|build|built|show|add|track|log|report|monitor|improve|help|reduce|support|provide|allow|focus|offer|promote|design|create|increase|work|respond|process|analy[sz]e|conduct|perform|evaluate|assess|handle|examine|send|receive|gather|study|plan|[a-z]+ed)(?:s|es)?$/
const joiner = /(?:;|,[ \t]+(and|but|yet))[ \t]+((?:we|I|you|he|she|they|it|this|that|these|those|the|a|an|there)\b)/gi

function finiteClause(subject: string, rest: string) {
  // "and a spare battery" is a list item. Be conservative with noun phrases.
  const tokens = rest.slice(0, 70).toLowerCase().match(words) ?? []
  const noun = /^(?:a|the|an)$/i.test(subject)
  return tokens.slice(noun ? 1 : 0, noun ? 4 : 2).some(token =>
    /^(?:will|would|can|could|should|may|might|is|was|are|were|has|have|had|did|does|do|must|became)$/.test(token)
    || simpleVerb.test(token))
}

export function discourse(text: string, style: Register, locked: Locked, average = 0): Suggestion[] {
  const edits: Suggestion[] = []
  function add(start: number, end: number, replacement: string, category: string, reason: string) {
    if (locked(start, end)) return
    edits.push({ start, end, original: text.slice(start, end), replacement, category, reason })
  }
  const sentences = spans(text).map(({ start, end }) => {
    const source = text.slice(start, end)
    return { start, end, source, n: count(source) }
  })
  const maxLength = { creative: 25, concise: 30, technical: 24, academic: 36, conversational: 21, advisor: 27 }[style]
  const limit = average ? Math.round((maxLength + Math.max(18, Math.min(42, average * 1.5))) / 2) : maxLength

  let merged = -1
  for (const [i, sentence] of sentences.entries()) {
    const { source, start, n } = sentence
    // Preserve the scope of the modifier. Restrict this to a single,
    // declarative clause and time phrases that do not contain names.
    const time = source.match(/^(Today|Yesterday|Recently|Last (?:week|month|year)|This (?:week|month|year)|In recent years|Over time), (the|we|they|she|he|it|a|an) ([^,;:!?.\n]{12,160})\.$/)
    if (time && !/\b(?:if|while|before|after|and|or|since|unless|that|when|because|as|during|until|which|who)\b/i.test(time[3])) {
      add(start, start + source.length, initial(time[2]) + ' ' + time[3] + ' ' + time[1].toLowerCase() + '.',
        'Cadence', 'Lead with the subject and put the time at the end of this short clause.')
    }
    // A sentence-initial purpose clause can often follow its action.
    const goal = source.match(/^(To (?:help|improve|reduce|avoid|measure|test|assess|evaluate|compare|limit|prevent|protect|understand|find|check|identify|verify) [a-z -]{3,70}), (we|they|the team|the researchers|the authors|the company) ([a-z -]{6,100})\.$/)
    if (goal && !/\b(?:not|never|and|or|because|that|when|if|to)\b/i.test(goal[3])) {
      add(start,start+source.length, initial(goal[2])+' '+goal[3]+' '+goal[1].toLowerCase()+'.',
        'Cadence','Put the action before its purpose so the reader encounters the subject first.')
    }
    for (const m of source.matchAll(/\b(there (?:is|are)) (no|many|several|a few|two|three|four|five|some) ((?:[a-z-]+ ){1,3})(?:that|which|who) (?=(?:can|could|will|have|has|need|require|support|help|provide|allow|use|offer|show)\b)/gi)) {
      if (m.index !== 0) continue
      add(start,start+m[0].length,initial(m[2])+' '+m[3],
        'Direct verbs','Start with the subject and keep the action in the main clause.')
    }
    // Keep the first substantive word visible in the preview. Proper names
    // and initialisms need no change, so remove only the redundant prefix.
    const lead = source.match(preamble)?.[0] ?? ''
    if (lead && !locked(start, start + lead.length)) {
      const first = source.slice(lead.length).match(/^[\p{L}\p{N}][\p{L}\p{N}'’-]*/u)?.[0]
      if (first) {
        const end = start + lead.length + first.length
        const unchanged = initial(first) === first || locked(end - first.length, end)
        if (!unchanged || initial(first) === first) {
          add(start, unchanged ? end - first.length : end, unchanged ? '' : initial(first),
            'Transitions', 'Start with the substantive claim. This opening adds no evidence or qualification.')
        }
      }
    }
    if (n >= limit && source.length <= 4096 && !/^(?:if|unless|whether|while|although|because|when|until|as long as)\b/i.test(source)) {
      const cuts = [...source.matchAll(joiner)].filter(m => {
        const left = source.slice(0, m.index)
        const right = source.slice(m.index + m[0].length)
        return count(left) >= 7 && count(right) >= 5 && finiteClause(m[2], right) &&
          !/\b(?:both|either|neither|not only|between|if|whether)\b/i.test(left) &&
          !/[([{"“][^)\]}"”]*$/.test(left) &&
          !locked(start + m.index, start + m.index + m[0].length)
      })
      const cut = cuts.sort((a, b) => Math.abs(a.index / source.length - .5) - Math.abs(b.index / source.length - .5))[0]
      if (cut) {
        const contrast = /^(?:but|yet)$/i.test(cut[1] ?? '')
        const link = contrast ? (style === 'academic' ? 'However, ' : 'But ') : ''
        add(start + cut.index, start + cut.index + cut[0].length,
          '. ' + link + (link ? cut[2] : initial(cut[2])), 'Cadence',
          'This sentence has ' + n + ' words. Give the second clause its own sentence and keep the connection.')
      }
    }
    const previous = sentences[i - 1]
    if (!previous || i - 1 === merged || n + previous.n > Math.min(limit, 24) ||
        Math.min(n, previous.n) < 3 || !previous.source.endsWith('.') ||
        !source.endsWith('.') || !/^[ \t]+$/.test(text.slice(previous.end, start)) ||
        /[,;:—]|\b(?:not|never|no|if|unless|because|when|after|before|only)\b/i.test(previous.source + ' ' + source)) continue
    const a = previous.source.match(opening), b = source.match(opening)
    if (!a || !b || a[1] !== b[1] || !simpleVerb.test(a[2]) || !simpleVerb.test(b[2])) continue
    add(previous.end - 1, start + b[1].length, ' and', 'Repeated opening',
      'Two short sentences start with “' + b[1] + '”. Let the same subject carry both actions.')
    merged = i
  }
  for (const m of text.matchAll(/\bthe (implementation|utilization|adoption|evaluation|integration|development) of (?=[\w -]{2,80} (?:can|could|may|might|will|would|helps|improves|reduces)\b)/gi)) {
    const direct: Record<string, string> = { implementation: 'implementing', utilization: 'using',
      adoption: 'adopting', evaluation: 'evaluating', integration: 'integrating', development: 'developing' }
    const value = direct[m[1].toLowerCase()]
    add(m.index, m.index + m[0].length, m[0].startsWith('T') ? initial(value) + ' ' : value + ' ',
      'Direct verbs', 'Name the activity directly instead of opening with an abstract noun.')
  }
  for (const m of text.matchAll(lightVerb)) {
    const verb = (m[1] ?? m[3] ?? m[5]).toLowerCase()
    const noun = (m[2] ?? m[4] ?? m[6]).toLowerCase()
    const tense = /ed(?: out)?$|^made$|^brought/.test(verb) ? 2 : /s(?: out| about)?$/.test(verb) ? 1 : 0
    const replacement = actions[noun][tense]
    add(m.index, m.index + m[0].length, /^[A-Z]/.test(m[0]) ? initial(replacement) : replacement,
      'Direct verbs', 'Let the verb carry the action. The subject and tense stay the same.')
  }
  return edits.sort((a, b) => a.start - b.start || b.end - a.end)
}

export function reviseStructure(text: string, style: Style, locked: Locked, average: number, leads: boolean): string {
  const chunks: string[] = []
  let cursor = 0
  for (const { start, end, replacement, category } of discourse(text, style, locked, average)) {
    if (leads !== (category === 'Transitions')) continue
    if (start < cursor || replacement === null) continue
    chunks.push(text.slice(cursor, start), replacement)
    cursor = end
  }
  return chunks.join('') + text.slice(cursor)
}
