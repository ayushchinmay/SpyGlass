import type { Options, Style, Suggestion, Line } from '../api'
import { plain, styles, contractions, regional, type Glossary } from './editingLexicon'
import { discourse, reviseStructure } from './editingStructure'
export { lookup } from './editingDictionary'

export type Voice = { notes: string; whitelist: string[]; traits: string[]; snippets: string[] }

const defaultOptions: Options = { contractions: false, casual: false, relaxed: false, region: 'keep' }
const defaultVoice: Voice = { notes: '', whitelist: [], traits: [], snippets: [] }
const words = /[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*/gu
const sentences = /[^\s.!?][^.!?\r\n]*[.!?]*["”’]?/gu
const initial = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
const normalize = (s: string) => s.toLowerCase().replaceAll('’', "'")

function matchCase(before: string, after: string) {
  if (before.length > 1 && before.toUpperCase() === before) return after.toUpperCase()
  return /^[A-Z]/.test(before) ? initial(after) : after
}

// Treat every profile phrase literally, even if it contains regex syntax.
function terms(list: string[]) {
  const alternatives = list
    .sort((a, b) => b.length - a.length)
    .map(s => s.replace(/[.*+?^\x24{}()|[\]\\]/g, '\\$&').replace(/['’]/g, "['’]"))
  return new RegExp('(?<![\\p{L}\\p{N}_-])(?:' + alternatives.join('|') + ')(?![\\p{L}\\p{N}_-])', 'giu')
}

export function protectedText(text: string, voice: Voice) {
  // All indexes are native JS UTF-16 offsets into the unmodified manuscript.
  const mask = new Uint8Array(text.length)
  const spans = [
    /\x60{3}[\s\S]*?(?:\x60{3}|$)|\x60[^\x60\n]*\x60|“[^”\n]+”|"[^"\n]+"|‘[^’\n]+’|(?<!\w)'[^'\n]+'(?!\w)|(?:https?:\/\/|www\.)\S+|[\w.+-]{1,64}@[\w.-]+/gu,
    /^[ \t]*>[^\n]+/gmu,
    /\b(?:[A-Z]{2,}[A-Za-z\d]*|[a-zA-Z]+\d+[\w.-]*|[a-z]+[A-Z]\w*)\b/g,
    /\b[A-Z][a-z]+(?:[ \t]+(?:of[ \t]+|and[ \t]+|the[ \t]+)?[A-Z][\w’-]*)+\b/g,
    /\[[^\]\r\n]{1,120}\]|\b\d+(?:[.,:/-]\d+)*(?:[%‰]|\p{L}+)?/gu,
  ]
  const whitelist = voice.whitelist.map(s => s.trim()).filter(Boolean)
  if (whitelist.length) spans.push(terms(whitelist))
  for (const pattern of spans) {
    for (const match of text.matchAll(pattern)) mask.fill(1, match.index, match.index + match[0].length)
  }
  for (const m of text.matchAll(/\b[A-Z][a-z]+\b/g)) {
    const preceding = text.slice(Math.max(0, m.index - 48), m.index)
    // A capitalized ordinary word in the middle of a sentence can be a
    // surname, organization or product. Prefer to leave its spelling intact.
    if (preceding.trim() && !/[.!?\n]["'’”)]*[ \t]*$/.test(preceding)) {
      mask.fill(1, m.index, m.index + m[0].length)
    }
  }
  return (start: number, end: number) => mask.subarray(start, end).includes(1)
}

/** Adjust the adjacent article only for replacements with a known initial sound. */
function withArticle(text: string, start: number, value: string) {
  if (!value || !/^[a-z]/i.test(value)) return { start, value }
  const previous = text.slice(Math.max(0, start - 32), start).match(/\b(an?)([ \t]+)$/i)
  if (!previous) return { start, value }
  const vowel = /^(?:honest|hour|heir|honou?r|[aeiou](?!$))/i.test(value)
    && !/^(?:us[ei]|uni|eu|one|once|usual|user|util)/i.test(value)
  const article = vowel ? 'an' : 'a'
  if (previous[1].toLowerCase() === article) return { start, value }
  return {
    start: start - previous[0].length,
    value: matchCase(previous[1], article) + previous[2] + value,
  }
}

function safeContraction(key: string, following: string) {
  // Avoid "Yes, we're." and "I've a dog." in an automatic revision.
  if (/^(it is|that is|i am|we are|they are|you are|i will|we will)$/.test(key)
      && /^\s*(?:[.!?,;:]|$)/.test(following)) return false
  if (key === 'i have' || key === 'we have') {
    return /^\s+(?:been|seen|had|made|done|got|found|read|used|shown|\w+ed)\b/i.test(following)
  }
  return true
}

function spelling(text: string, region: Options['region'], locked: (a: number, b: number) => boolean) {
  const pairs = Object.entries(regional)
  if (region === 'UK') return regional
  if (region === 'US') return Object.fromEntries(pairs.map(([us, uk]) => [uk, us]))
  const seen = new Map<string, number>()
  for (const m of text.matchAll(words)) {
    const word = normalize(m[0])
    if (!seen.has(word) && !locked(m.index, m.index + m[0].length)) seen.set(word, m.index)
  }
  const fixes: Glossary = {}
  for (const [us, uk] of pairs) {
    const a = seen.get(us), b = seen.get(uk)
    if (a !== undefined && b !== undefined) {
      if (a < b) fixes[uk] = us
      else fixes[us] = uk
    }
  }
  return fixes
}

export function suggest(text: string, options: Options = defaultOptions, voice: Voice = defaultVoice): Suggestion[] {
  if (!text.trim()) return []
  const locked = protectedText(text, voice)
  const changed = new Uint8Array(text.length)
  const suggestions: Suggestion[] = []

  function add(start: number, end: number, replacement: string | null, category: string, reason: string) {
    if (start >= end || suggestions.length >= 240 || locked(start, end)) return
    const original = text.slice(start, end)
    if (replacement !== null) {
      if (original === replacement || changed.subarray(start, end).includes(1)) return
      changed.fill(1, start, end)
    }
    suggestions.push({ start, end, original, replacement, category, reason })
  }
  function tip(m: RegExpExecArray, category: string, reason: string) {
    let end = Math.min(m.index + m[0].length, m.index + 300)
    if (/[\uD800-\uDBFF]/.test(text[end - 1])) end--
    add(m.index, end, null, category, reason)
  }
  function substitute(mapping: Glossary, category: string, reason: string) {
    const keys = Object.keys(mapping)
    if (!keys.length) return
    for (const m of text.matchAll(terms(keys))) {
      const key = normalize(m[0])
      const end = m.index + m[0].length
      if (!Object.hasOwn(mapping, key) || !safeContraction(key, text.slice(end, end + 48))) continue
      const { start, value } = withArticle(text, m.index, matchCase(m[0], mapping[key]))
      add(start, end, value, category, reason)
    }
  }
  for (const s of discourse(text, 'advisor', locked, sentenceTarget(voice))) {
    if (options.casual && s.category === 'Transitions' && /^(?:moreover|additionally|furthermore),/i.test(s.original)) continue
    add(s.start, s.end, s.replacement, s.category, s.reason)
  }
  substitute(plain, 'Plain language', 'This more direct expression can make the claim easier to follow.')
  substitute(spelling(text, options.region, locked), 'Spelling',
    options.region === 'keep' ? 'Two spellings appear. This follows the first one.' : 'Match your selected spelling convention.')
  if (options.contractions) {
    substitute(contractions, 'Contractions', 'A contraction can soften the rhythm. Keep the full form for emphasis.')
  } else if (/\b\w+['’](?:t|re|ve|ll|m)\b/i.test(voice.snippets.join(' '))) {
    const m = terms(Object.keys(contractions)).exec(text)
    if (m) tip(m, 'Voice', 'Your reference samples use contractions. Enable them if that register fits this piece.')
  }

  const leads = /(?:^|(?<=[.!?])|(?<=[.!?]["”]))[ \t]*(moreover|furthermore|additionally|in conclusion|to conclude|however|in summary),[ \t]+([a-z][a-z’'-]*)/gim
  for (const m of text.matchAll(leads)) {
    const start = m.index + m[0].indexOf(m[1]), end = m.index + m[0].length
    if (changed[start]) continue
    const lead = normalize(m[1])
    if (options.casual && /^(?:however|moreover|furthermore|additionally)$/.test(lead)) {
      add(start, start + m[1].length + 1, lead === 'however' ? 'But' : 'And', 'Transitions',
        'A shorter opening can make the connection feel conversational.')
    } else if (lead !== 'however') {
      // Capitalize the following word as part of the edit, avoiding overlap.
      if (changed[end - m[2].length] || locked(end - m[2].length, end)) {
        add(start, start + m[1].length, null, 'Transitions', 'Consider opening with the claim and removing this transition.')
      } else {
        add(start, end, initial(m[2]), 'Transitions', 'Lead with the claim if the connection is already clear.')
      }
    }
  }
  const compounds = /\b(?:well known|long term|short term|high quality|real time|evidence based|state of the art)(?= (?:model|study|result|data|strategy|impact|plan|effect|change|analysis|tool|system|solution|policy|approach|method|process|service|product|decision)s?\b)/gi
  for (const m of text.matchAll(compounds)) {
    add(m.index, m.index + m[0].length, m[0].replaceAll(' ', '-'), 'Hyphenation', 'Join the compound modifier before the noun.')
  }
  for (const m of text.matchAll(/\b(?:highly|widely|closely|carefully|strongly|fully|newly|poorly|publicly)-(?=\w)/gi)) {
    add(m.index, m.index + m[0].length, m[0].slice(0, -1) + ' ', 'Hyphenation', 'An adverb ending in -ly rarely needs this hyphen.')
  }
  const vague = /\b(?:countless|many people|various factors|some people|a variety of things|significant impact|numerous benefits|a lot of things|studies show|research suggests|experts agree|in many ways|game[- ]changer|transformative|revolutionary|tapestry|testament|delve|robust)\b/gi
  for (const m of text.matchAll(vague)) {
    if (!changed[m.index]) tip(m, 'Specificity', 'Which concrete example, observation or source supports this claim? Add one you can verify.')
  }
  const contrasts = /\b(?:it['’]s|it is|this is) not (?:just |only )?(?:about )?[^.!?\n]{1,120}?(?:,|;|—)[ \t]*(?:but |it['’]s |it is |this is )/gi
  for (const m of text.matchAll(contrasts)) {
    tip(m, 'Structure', 'Try opening with the second claim. Keep the contrast only if it changes the meaning.')
  }
  const serial = (text.match(/, and /g) ?? []).length
  for (const m of text.matchAll(/\b(?:[\w-]+ ){0,2}[\w-]+, [\w-]+(?: [\w-]+){0,2}(,?) and [\w-]+\b/g)) {
    tip(m, 'Cadence', 'This three-part list has a regular beat. Keep each item if it supplies a distinct detail.')
    if (m[1] && options.relaxed && serial >= 3) {
      const comma = m.index + m[0].lastIndexOf(',')
      add(comma, comma + 1, '', 'Punctuation', 'Optional house style. Retain the serial comma if omission could confuse the list.')
    }
  }
  const bullets = [...text.matchAll(/^[ \t]*(?:[-*•]|\d+\.)[ \t]+\S[^\n]*/gm)]
  if (bullets.length >= 5) tip(bullets[0], 'Structure', 'Consider combining related bullets into a short paragraph. Keep checklists scannable.')
  const dashes = [...text.matchAll(/[ \t]?—[ \t]?/g)]
  if (dashes.length >= 3) {
    for (let i = 1; i < dashes.length; i += 2) {
      const m = dashes[i]
      add(m.index, m.index + m[0].length, options.relaxed ? ', ' : null, 'Punctuation',
        'Repeated dashes interrupt the rhythm. Try a comma for an aside or a full stop between complete thoughts.')
    }
  }
  const parts = [...text.matchAll(sentences)]
    .map(m => ({ m, tokens: m[0].toLowerCase().match(words) ?? [] as string[] }))
    .filter(s => s.tokens.length)
  const openings = new Map<string, { count: number; first: RegExpExecArray }>()
  let previous = -3
  parts.forEach(({ m, tokens }, i) => {
    if (tokens.length >= 38) tip(m, 'Cadence', 'This sentence has ' + tokens.length + ' words. Try splitting it where the subject or claim changes.')
    if (i - previous >= 3 && i + 2 < parts.length) {
      const trio = parts.slice(i, i + 3).map(p => p.tokens.length)
      if (Math.min(...trio) >= 4 && Math.max(...trio) - Math.min(...trio) <= 2) {
        tip(m, 'Cadence', 'Three sentences use ' + trio.join(', ') + ' words. Try a shorter opening or join two closely related ideas.')
        previous = i
      }
    }
    if (tokens.length >= 2) {
      const key = tokens.slice(0, 2).join(' ')
      const entry = openings.get(key) ?? { count: 0, first: m }
      entry.count++
      openings.set(key, entry)
    }
  })
  if (parts.length >= 4) {
    for (const { count, first } of openings.values()) {
      if (count >= 3) tip(first, 'Structure', 'This opening repeats ' + count + ' times. Try naming the actor or action first.')
    }
    const last = parts[parts.length - 1]
    const firstWords = new Set(parts[0].tokens.filter(w => w.length > 3))
    const lastWords = new Set(last.tokens.filter(w => w.length > 3))
    const shared = [...firstWords].filter(w => lastWords.has(w)).length
    if (shared >= 4 && shared / (firstWords.size + lastWords.size - shared) >= .55) {
      tip(last.m, 'Structure', 'The ending closely echoes the opening. Consider closing with a consequence or next step.')
    }
  }
  return suggestions.sort((a, b) => a.start - b.start || Number(a.replacement === null) - Number(b.replacement === null) || a.end - b.end)
}

function sentenceTarget(voice: Voice) {
  return Number(voice.traits.join(' ').match(/(\d+(?:\.\d+)?) words(?: per sentence)?\b/i)?.[1] ?? 0)
}

/** Restructure first so lexical edits can see the revised clause boundaries. */
export function ruleRewrite(text: string, style: Style, voice: Voice = defaultVoice,
  pass: 'combined' | 'structure' | 'wording' = 'combined'): string {
  const british = /\b(?:analyse|analysed|colour|behaviour|centre|British English|UK spelling)\b/i
    .test([voice.notes, ...voice.traits, ...voice.snippets].join(' '))
  // Strip framing before identifying nominalizations and repeated subjects.
  const average = sentenceTarget(voice)
  if (pass !== 'wording') {
    text = reviseStructure(text, style, protectedText(text, voice), average, true)
    text = reviseStructure(text, style, protectedText(text, voice), average, false)
  }
  if (pass === 'structure') return text
  const locked = protectedText(text, voice)
  const edits = { ...plain, ...styles[style] }
  const parts: string[] = []
  let cursor = 0, capitalize = false
  for (const m of text.matchAll(terms(Object.keys(edits)))) {
    const key = normalize(m[0])
    // Mid-sentence occurrences may carry the argument ("she said it is
    // important to note that …"). Only discourse() removes lead-ins.
    if (/^(?:moreover,|furthermore,|in conclusion,|it is (?:worth noting|important to note) that)/.test(key)) continue
    let end = m.index + m[0].length
    if (m.index < cursor || locked(m.index, end) || !Object.hasOwn(edits, key)) continue
    if (!safeContraction(key, text.slice(end, end + 48))) continue
    let replacement = edits[key]
    if (/\bimprove\b/i.test(replacement) && /\bimprove\b[^.!?\n]*$/i.test(text.slice(Math.max(0, m.index - 80), m.index))) continue
    if (/^(show|shows)$/.test(key) && !/(?:data|studies|study|survey|findings|results|evidence|figures?|measurements?|reports?|charts?|experiments?)\s+$/i.test(text.slice(Math.max(0, m.index - 24), m.index))) continue
    if (!replacement) {
      if (!/[ \t]/.test(text[end] ?? '')) continue
      while (text[end] === ' ' || text[end] === '\t') end++
      if (end === text.length || locked(end, end + 1)) continue
    }
    if (british) replacement = replacement.replace('analyze', 'analyse')
    const { start, value } = withArticle(text, m.index, matchCase(m[0], replacement))
    if (start < cursor || locked(start, end)) continue
    const before = text.slice(cursor, start)
    parts.push(capitalize ? initial(before) : before)
    if (before) capitalize = false
    if (!value) capitalize ||= /^[A-Z]/.test(m[0])
    else {
      parts.push(capitalize ? initial(value) : value)
      capitalize = false
    }
    cursor = end
  }
  const tail = text.slice(cursor)
  parts.push(capitalize ? initial(tail) : tail)
  return parts.join('')
}

/** Apply only explicit editing preferences and mechanical fixes to the selected range.
 * Leave optional punctuation suggestions for individual review when ambiguous. */
export function humanizeSelection(text: string, voice: Voice, options: Options) {
  let candidate = text
  for (const edit of suggest(text, options, voice).reverse()) {
    if (edit.replacement === null) continue
    if (!['Spelling', 'Hyphenation', 'Contractions'].includes(edit.category) &&
        !(options.casual && edit.category === 'Transitions' && /^(And|But)$/.test(edit.replacement))) continue
    candidate = candidate.slice(0, edit.start) + edit.replacement + candidate.slice(edit.end)
  }
  const revised = ruleRewrite(candidate, options.contractions ? 'conversational' : 'concise', voice)
  // The first pass may have introduced a US spelling in a UK passage.
  let output = revised
  for (const edit of suggest(revised, options, voice).reverse()) {
    if (edit.category === 'Spelling' && edit.replacement !== null)
      output = output.slice(0, edit.start) + edit.replacement + output.slice(edit.end)
  }
  return output
}

/** Offer sentence edits where the active report places the most evidence.
 * Recheck against the full document separately, including quotes that cross
 * a line boundary. Never send background requests to a rewrite provider. */
export function focusedRules(lines: Line[], options: Options, whitelist: string[] = []) {
  const edits: Suggestion[] = []
  for (const line of lines.slice(0, 4)) {
    if (line.words < 6 || line.text.length > 1200) continue
    const replacement = humanizeSelection(line.text, { ...defaultVoice, whitelist }, options)
    if (line.text !== replacement) edits.push({
      start: line.start, end: line.end, original: line.text, replacement,
      category: 'Sentence edit', reason: 'Review the wording and rhythm of this flagged sentence together.',
    })
  }
  return edits
}
