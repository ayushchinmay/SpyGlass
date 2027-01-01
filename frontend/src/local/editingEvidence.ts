import type { Line, Report, Span, Suggestion } from '../api'

export type Target = {
  edit: Suggestion; line: Line; reason: string; key: string; flagged: boolean
}
export type ComparisonScore = {
  before: number; after: number; calibrated: boolean; signalOnly: boolean; review?:boolean
}

export function compare(before: Report, after: Report): ComparisonScore {
  if (before.version !== after.version || Boolean(before.paired) !== Boolean(after.paired) ||
      before.sensitivity!==after.sensitivity || before.paired?.modelHash!==after.paired?.modelHash ||
      before.paired?.choice !== after.paired?.choice)
    throw Error('The active detector changed. Scan the original again before applying this edit.')
  // Never mix an involvement estimate with the raw signal when a revision
  // moves across the minimum length threshold.
  const signalOnly = before.involvement == null || after.involvement == null
  const left = signalOnly ? before.score : before.involvement!
  const right = signalOnly ? after.score : after.involvement!
  if (![left, right].every(x => Number.isFinite(x) && x >= 0 && x <= 1)) throw Error('Invalid detector score.')
  return { before: left, after: right, signalOnly, calibrated: before.calibrated && after.calibrated,
    ...(before.sensitivity==='strict'?{review:true}:{}) }
}

// Rank only observed, non-excluded spans. This is a prioritization proxy,
// not a causal claim about what changing a word will do.
export function flaggedLines(text: string, report: Report) {
  return report.lines.filter(l => !l.excluded && l.words > 0 && l.text === text.slice(l.start, l.end)
    && /AI/.test(l.band)).sort((a, b) => b.score * b.words - a.score * a.words || a.index - b.index)
}

function evidence(line: Line, edit: Suggestion) {
  // These are the detector's actual signed log-odds terms, not a guessed
  // attribution to an individual word. Other report versions may omit them.
  const local = line.reasons.find(s => s.includes('local word patterns')) ?? ''
  const word = local.match(/local word patterns ([+-]\d+(?:\.\d+)?)/i)?.[1]
  const chars = local.match(/character patterns ([+-]\d+(?:\.\d+)?)/i)?.[1]
  const context = local.match(/context ([+-]\d+(?:\.\d+)?)/i)?.[1]
  const structure = line.reasons.find(s => /^Sentence structure contributed \+\d/.test(s))
  const mechanical = /Spelling|Punctuation|Hyphenation/.test(edit.category)
  const rhythm = /Cadence|Repeated opening|Structure/.test(edit.category)
  const wordHint = Number(word) > 0 ? 'Word patterns ' + word + ' log odds' : ''
  const charHint = Number(chars) > 0 ? 'Character patterns ' + chars + ' log odds' : ''
  const contextHint = Number(context) > 0 ? 'Passage context ' + context + ' log odds' : ''
  const related = rhythm ? (structure || contextHint) : mechanical ? charHint : wordHint
  const hint = related || wordHint || charHint || contextHint || structure
  const flagged = /AI/.test(line.band) || Boolean(related && line.score > .5)
  return {
    flagged,
    reason: hint ?? (line.reasons.find(s => s.startsWith('Surrounding passage estimate')) || line.reasons[0] || line.band),
    relevant: Boolean(related),
  }
}

/** First pass ranks by evidence in the original passage, before measuring any changes. */
export function targets(text: string, report: Report, edits: Suggestion[], selection: Span | null): Target[] {
  const ranked = []
  const focus = new Set(flaggedLines(text, report).slice(0, 4).map(l => l.index))
  for (const edit of edits) {
    if (selection && (edit.start < selection.start || edit.end > selection.end)) continue
    if (text.slice(edit.start, edit.end) !== edit.original) continue
    const touched = report.lines.filter(l => edit.start < l.end && edit.end > l.start)
    if (!touched.length || touched.some(l => l.excluded)) continue
    const line = touched.reduce((best, next) => next.score > best.score ? next : best)
    const { reason, flagged, relevant } = evidence(line, edit)
    const key = JSON.stringify([edit.start, edit.end, edit.replacement])
    const priority = Number(edit.replacement !== null) * 8 + Number(flagged) * 4 +
      Number(focus.has(line.index)) * 1.5 + Number(relevant) + line.score + (/Cadence|Transitions|Direct verbs|Repeated opening/.test(edit.category) ? .2 : 0)
    ranked.push({ edit, line, reason, flagged, key, priority })
  }
  return ranked.sort((a, b) => b.priority - a.priority || a.edit.start - b.edit.start)
}

export const numbers = (s: string) => s.match(/[+\-−]?\p{N}+(?:[.,:/]\p{N}+)*(?:[%‰])?/gu) ?? []
function same(a: string[], b: string[]) {
  return a.length === b.length && a.every((value, i) => value === b[i])
}

// Keep each unit and currency bound to its original number, even when a
// passage contains several equal quantities or both unitless and unitful values.
function units(s: string) {
  const unit = /^\s*(km\/h|m\/s(?:²|\^2)?|[kKMGmµμnuT]?(?:Wh|Hz|Pa|mol|g|s|m|l|L|W|A|V|J|B|b|N|K|Ω)(?:[²³]|\/(?:s|hr|kg|mL|L|day))?|°[CF]|mph|rpm|psi|lbs?|oz|ft|inches|feet|miles?|pounds?|kilograms?|grams?|lit(?:re|er)s?|met(?:re|er)s?|hours?|minutes?|seconds?|days?|weeks?|months?|years?|percent|dollars?|euros?|million|billion|trillion)(?![\p{L}\p{N}])/u
  return [...s.matchAll(/[+\-−]?\p{N}+(?:[.,:/]\p{N}+)*(?:[%‰])?/gu)].map(m => {
    const prefix = s.slice(Math.max(0, m.index - 12), m.index).match(/([\p{Sc}<>≤≥≈~]=?)\s*$/u)?.[1] ?? ''
    return prefix + (s.slice(m.index + m[0].length, m.index + m[0].length + 30).match(unit)?.[1] ?? '')
  })
}

function negatives(s: string) {
  return [...s.toLowerCase().matchAll(/(?:\b(?:no|not|never|nothing|nobody|without|cannot|neither|nor|none|nowhere)|n['’]t)\b/gu)]
    .map(m => /^(?:cannot|n['’]t)$/.test(m[0]) ? 'not' : m[0])
}

function shiftedNegation(before: string, after: string) {
  const claims = (s: string) => Array.from(s.toLowerCase().matchAll(/(?:\b(?:not|never|cannot)|n['’]t)\s+(\p{L}+)/gu), m => m[1])
  const a = claims(before), b = claims(after)
  const words = (s: string) => new Set(s.toLowerCase().match(/\p{L}+/gu))
  if (!a.length || same(a, b)) return false
  // The original predicate is still present but a different existing predicate
  // now carries the negative. Leave true synonym replacements alone.
  const oldWords = words(before), newWords = words(after)
  return a.some((w, i) => b[i] && b[i] !== w && newWords.has(w) && oldWords.has(b[i]))
}

function hedges(s: string) {
  return s.toLowerCase().match(/\b(?:may|might|could|possibly|probably|perhaps|apparently|roughly|approximately|estimated|likely|unlikely|potentially|allegedly|at least|at most|up to|more than|less than|fewer than)\b/gu) ?? []
}

// Keep the force and order of explicit instructions. In particular, "must
// not" prohibits an action, while "not required" leaves the choice open.
// These markers are a guardrail, not a general test of semantic equivalence.
function obligations(s: string) {
  const normalized = s.toLowerCase().replace(/n['’]t\b/g, ' not').replace(/\s+/g, ' ')
  const markers = normalized.match(/\b(?:must not|must|(?:not )?(?:essential|necessary|indispensable|mandatory|compulsory|obligatory|required|(?:need|needs|have|has) to)|should(?: not)?|ought (?:not )?to|optional|voluntary|forbidden|prohibited)\b/g) ?? []
  return markers.map(word => {
    if (/^(?:should|ought )/.test(word)) return word.includes('not') ? 'advise against' : 'advise'
    if (/^(?:must not|forbidden|prohibited)$/.test(word)) return 'prohibit'
    if (/^(?:optional|voluntary|not )/.test(word)) return 'optional'
    return 'require'
  })
}

// Keep time limits distinct from permanence, even when neither sentence
// contains a numeric duration. Accept common equivalent ways of saying each.
function timeLimits(s: string) {
  const terms = s.toLowerCase().replace(/\s+/g, ' ').match(
    /\b(?:permanent(?:ly)?|forever|for good(?=[.,;!?]|$)|indefinitely|temporar(?:y|ily)|for now|for the time being|for (?:the (?:rest of the )?|this |that |a |one )(?:hour|day|night|morning|afternoon|evening|weekend|week|month|year)|until further notice)\b/g
  ) ?? []
  return terms.map(term => {
    if (/^(?:permanent|forever|for good)/.test(term)) return 'permanent'
    if (/^(?:temporar|for now|for the time being)/.test(term)) return 'temporary'
    return term.replace(/^for (?:one|a) /,'for one ')
  })
}

function protectedPhrases(s: string) {
  return s.match(/“[^”\n]+”|"[^"\n]+"|‘[^’\n]+’|(?<!\w)'[^'\n]+'(?!\w)|\x60{3}[\s\S]*?\x60{3}|\x60[^\x60\n]+\x60|\[[^\]\r\n]+\]|(?:https?:\/\/|www\.)\S+|[\w.+-]{1,64}@[\w.-]+/gu) ?? []
}

function names(s: string) {
  const result = new Set<string>()
  for (const m of s.matchAll(/\b[A-Z][\p{L}\d’'-]*\b/gu)) {
    if (m[0].length < 2 || /^I['’]/.test(m[0])) continue
    const prefix = s.slice(Math.max(0, m.index - 64), m.index)
    if (/^[A-Z]{2}|[a-z][A-Z]|\d/.test(m[0]) ||
        (prefix.trim() && !/[.!?\n]["'’”)]*[ \t]*$/.test(prefix))) result.add(m[0])
  }
  for (const phrase of s.match(/\b(?:[A-Z][\w’'-]+[ \t]+){1,3}[A-Z][\w’'-]+\b/g) ?? []) result.add(phrase)
  return result
}

// A small model can preserve a number while reversing a qualification around
// it. For multi-sentence drafts keep high-risk sentences intact whenever
// there is also substantive prose to revise. All candidates are still checked.
export function factualRuns(input:string, terms:string[]=[]){
  const plain=[{text:input,keep:false}]
  if(!Intl.Segmenter) return plain
  const parts=Array.from(new Intl.Segmenter('en',{granularity:'sentence'}).segment(input),s=>s.segment)
  if(parts.length<2) return plain
  const runs:{text:string;keep:boolean}[]=[]
  for(const text of parts){
    const keep=Boolean(numbers(text).length || negatives(text).length || hedges(text).length ||
      protectedPhrases(text).length || terms.some(t=>t.length && text.includes(t)))
    const prev=runs.at(-1)
    if(prev && prev.keep===keep) prev.text+=text
    else runs.push({text,keep})
  }
  return runs.some(r=>!r.keep && r.text.trim().split(/\s+/).length>=7) ? runs : plain
}

export function preservationIssues(before: string, after: string, protectedTerms: string[] = []): string[] {
  if (before === after) return []
  const warnings = []
  if (!same(numbers(before), numbers(after))) warnings.push('Numbers or their order changed.')
  if (!same(units(before), units(after))) warnings.push('A measurement, currency or comparison sign changed.')
  if (!same(negatives(before), negatives(after)) || shiftedNegation(before, after)) warnings.push('A negative statement may have changed meaning.')
  if (!same(hedges(before), hedges(after))) warnings.push('A qualifier changed. Check how certain the claim sounds.')
  if (!same(obligations(before), obligations(after))) warnings.push('A requirement, recommendation or permission may have changed.')
  if (!same(timeLimits(before), timeLimits(after))) warnings.push('A time limit changed. Check the duration and whether the change is permanent.')
  if (!same(protectedPhrases(before), protectedPhrases(after))) warnings.push('A quote, citation, code sample or link changed.')
  const missing = [...names(before)].filter(n => !after.includes(n))
  const added = [...names(after)].filter(n => !before.includes(n))
  if (missing.length || added.length) warnings.push('Check names or capitalized terms — ' + [...missing, ...added].slice(0, 5).join(', ') + '.')
  const terms = protectedTerms.filter(t => t.length && before.includes(t) && before.split(t).length !== after.split(t).length)
  if (terms.length) warnings.push('A protected term changed — ' + terms.slice(0, 4).join(', ') + '.')
  return warnings
}

// Compare words, not formatting. Use the same test for model replies, rule
// alternatives and the editor popover. Never normalize the actual replacement.
export function rewriteKey(value: string) {
  return value.normalize('NFKC').toLowerCase().replace(/[’']/g, '').match(/[\p{L}\p{M}\p{N}]+/gu)?.join(' ') ?? ''
}

export function distinctRewrites(source: string, options: string[]) {
  const seen = new Set([rewriteKey(source), ''])
  return options.filter(option => {
    const key = rewriteKey(option)
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })
}

export function revisionIssues(text: string, span: Span, value: string, terms?: string[]) {
  const before = text.slice(span.start, span.end)
  // Full-document checks catch accidental changes inside protected material
  // even when a selection starts in the middle of a quote or measurement.
  const issues = preservationIssues(text, text.slice(0, span.start) + value + text.slice(span.end), terms)
  // A selected word cannot silently change the article just outside the range.
  const article = text.slice(Math.max(0,span.start-12),span.start).match(/\b(an?)\s+$/i)
  if (article && /^[a-z]/.test(before) && /^[a-z]/.test(value)) {
    const needsAn = (s:string) => /^(?:hour|honest|heir|honou?r|[aeiou])/i.test(s)
      && !/^(?:us[ei]|uni|eu|one|once|usual|util)/i.test(s)
    if (needsAn(before) !== needsAn(value) && needsAn(before) === (article[1].length === 2))
      issues.push('Include the preceding article in your selection so it can change with the word.')
  }
  const artifacts = /^\s*(?:here(?:’s|'s| is) (?:a|the|your) (?:rewrite|revised)|rewritten text:|\x60\x60\x60)|<\/?think>|<\|[^>]+\|>|[\u0000-\u0008\u000b\u000c\u000e-\u001f]/i
  if (artifacts.test(value) && !artifacts.test(before)) issues.push('The provider added formatting or commentary.')
  const size = (s: string) => s.match(/[\p{L}\p{N}]+/gu)?.length ?? 0
  const words = size(before)
  if (words >= 12 && (size(value) < words / 3 || size(value) > words * 2)) {
    issues.push('The length changed enough to suggest missing or added content.')
  }
  return issues
}
