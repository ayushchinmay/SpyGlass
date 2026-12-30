import type { Line, Report, Span, Suggestion } from '../api'

export type Target = {
  edit: Suggestion; line: Line; reason: string; key: string; flagged: boolean
}
export type ComparisonScore = {
  before: number; after: number; calibrated: boolean
}

export const extent = (r: Report) => r.involvement ?? r.score
export function compare(before: Report, after: Report): ComparisonScore {
  return { before: extent(before), after: extent(after), calibrated: before.calibrated && after.calibrated }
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
    reason: hint ?? (line.reasons.find(s => s.startsWith('Surrounding passage estimate')) || line.band),
    relevant: Boolean(related),
  }
}

/** Rank by evidence in the original passage. Never choose edits based on the score they produce. */
export function targets(text: string, report: Report, edits: Suggestion[], selection: Span | null): Target[] {
  const ranked = []
  for (const edit of edits) {
    if (selection && (edit.start < selection.start || edit.end > selection.end)) continue
    if (text.slice(edit.start, edit.end) !== edit.original) continue
    const touched = report.lines.filter(l => edit.start < l.end && edit.end > l.start)
    if (!touched.length || touched.some(l => l.excluded)) continue
    const line = touched.reduce((best, next) => next.score > best.score ? next : best)
    const { reason, flagged, relevant } = evidence(line, edit)
    const key = JSON.stringify([edit.start, edit.end, edit.replacement])
    const priority = Number(flagged) * 8 + Number(edit.replacement !== null) * 4 +
      Number(relevant) + line.score + (/Cadence|Transitions|Direct verbs|Repeated opening/.test(edit.category) ? .2 : 0)
    ranked.push({ edit, line, reason, flagged, key, priority })
  }
  return ranked.sort((a, b) => b.priority - a.priority || a.edit.start - b.edit.start)
}

export const numbers = (s: string) => s.match(/[+\-−]?\p{N}+(?:[.,:/]\p{N}+)*(?:[%‰])?/gu) ?? []
export function preservationIssues(before: string, after: string): string[] {
  const warnings = []
  const digits = numbers(before), revised = numbers(after)
  if (digits.length !== revised.length || digits.some((s, i) => revised[i] !== s)) {
    warnings.push('Numbers or their order changed.')
  }
  // Preserve the unit attached to each quantity, including case (mW vs MW).
  const units = (s: string) => Array.from(s.matchAll(/\d\s*(km\/h|m\/s|[kMGmµμn]?(?:g|s|m|l|L|W|Wh|Hz|Pa|A|V|J|B|b|mol)|°[CF]|mph|rpm|hours?|minutes?|seconds?|days?|weeks?|months?|years?)\b/gu), m => m[1])
  if (JSON.stringify(units(before)) !== JSON.stringify(units(after))) warnings.push('Check the measurement units.')
  const negatives = (s: string) => s.match(/(?:\b(?:no|not|never|nothing|nobody|without|cannot|neither|nor)|n['’]t)\b/gi)?.length ?? 0
  if (negatives(before) !== negatives(after)) warnings.push('A negative statement may have changed meaning.')
  const hedges = (s: string) => s.match(/\b(?:may|might|could|possibly|probably|perhaps|apparently|roughly|approximately|estimated|likely|unlikely)\b/gi)?.length ?? 0
  if (hedges(before) > hedges(after)) warnings.push('A qualifier was removed. Check how certain the claim sounds.')
  const phrases = before.match(/“[^”\n]+”|"[^"\n]+"|\x60[^\x60\n]+\x60|\[[^\]\r\n]+\]|(?:https?:\/\/|www\.)\S+/gu) ?? []
  if (phrases.some(s => !after.includes(s))) warnings.push('A quote, citation, code sample or URL changed.')
  const names = new Set<string>()
  for (const m of before.matchAll(/\b[A-Z][\p{L}\d’'-]*\b/gu)) {
    if (m[0].length < 2 || /^I['’]/.test(m[0])) continue
    const prefix = before.slice(Math.max(0, m.index - 64), m.index)
    if (/^[A-Z]{2}|[a-z][A-Z]|\d/.test(m[0]) ||
        (prefix.trim() && !/[.!?\n]["'’”)]*[ \t]*$/.test(prefix))) names.add(m[0])
  }
  const missing = [...names].filter(n => !after.includes(n))
  if (missing.length) warnings.push('Check these names or capitalized terms — ' + missing.slice(0, 5).join(', ') + '.')
  return warnings
}
