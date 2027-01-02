/** MAA1 is an independent, noncommercial five-family model. It never changes the detector. */
import { dimension, project, words } from './detectorFeatures'
import { maskSources } from './noise'
import type { Band, Span } from '../api'

// Light assistance supports a style comparison, never a named match.
// A match also needs enough prose for two checks of at least 50 words each.
export const minFamilyWords = 80
export const minMatchWords = 100
export function familyComparison(count: number, band?: Band) {
  if (!Number.isFinite(count) || count < minFamilyWords) return 'off'
  if (band === 'Lightly AI-Assisted') return 'light'
  if (band === 'Moderately AI-Assisted' || band === 'AI-Generated') {
    return count < minMatchWords ? 'short' : 'full'
  }
  return 'off'
}

// Preserve the same character patterns in a standalone scan and in a book.
// Exclusion offsets in both reports are relative to the supplied passage.
export function familyInput(text: string, excluded: Span[] = []) {
  const clean = maskSources(text)
  const parts: string[] = []
  let start = 0
  for (const span of excluded) {
    parts.push(clean.slice(start, span.start))
    start = span.end
  }
  parts.push(clean.slice(start))
  return parts.join(' ').trim()
}

const labels = ['GPT', 'Claude', 'Gemini', 'Mistral', 'Llama']
const block = 1024
const groups = 2 * labels.length * dimension / block
const stride = dimension + 1
const dataSize = groups * (4 + block)
export const maxAttributionBytes = dataSize + 4096
const incompatible = 'This is not a valid SpyGlass MAA1 file. Choose the exported maa.bin file.'
type Params = { bias: number[]; floor: number[]; temperature: number; confidence: number; margin: number }
type FamilyModel = { params: Params; word: Float32Array; char: Float32Array }

export async function decodeAttribution(data: ArrayBuffer): Promise<FamilyModel> {
  if (data.byteLength < dataSize + 40 || data.byteLength > maxAttributionBytes) throw Error(incompatible)
  const view = new DataView(data)
  const length = view.getUint32(4, true)
  const start = 40 + length
  if (view.getUint32(0) !== 0x4d414131 || start % 4 || start + dataSize !== data.byteLength) throw Error(incompatible)
  const digest = await crypto.subtle.digest('SHA-256', new Uint8Array(data, 40))
  if (new Uint8Array(digest).some((b, i) => b !== view.getUint8(8 + i))) throw Error(incompatible)
  const meta = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 40, length)))
  const series = (v: number[]) => Array.isArray(v) && v.length === 5 && v.every(x => Number.isFinite(x) && Math.abs(x) < 1e5)
  if (meta.dataset !== 'ming9999/maabench' || meta.license !== 'CC BY-NC 4.0' ||
      JSON.stringify(meta.families) !== JSON.stringify(labels.map(s => s.toLowerCase())) ||
      !series(meta.bias) || !series(meta.floor) || !Number.isFinite(meta.temperature) ||
      !(meta.temperature >= .1 && meta.temperature <= 5) || meta.confidence !== .8 || meta.margin !== .65) {
    throw Error(incompatible)
  }
  const scales = new Float32Array(data, start, groups)
  const q = new Int8Array(data, start + scales.byteLength)
  if (scales.some(x => !Number.isFinite(x) || x <= 0 || x > 1e4)) throw Error(incompatible)
  // Reuse the exact trained core feature transforms. Padding a sixth row lets
  // each of the two groups of three projections run through the same function.
  const word = new Float32Array(6 * stride)
  const char = new Float32Array(6 * stride)
  for (let k = 0; k < labels.length; k++) {
    for (let kind = 0; kind < 2; kind++) {
      const dst = kind ? char : word
      let j = k * stride + 1
      for (let i = (k * 2 + kind) * dimension; i < (k * 2 + kind + 1) * dimension; i++) {
        dst[j++] = q[i] * scales[Math.floor(i / block)]
      }
    }
  }
  return { params: meta, word, char }
}

function rank(text: string, model: FamilyModel) {
  const { params, word, char } = model
  function five(weights: Float32Array, chars: boolean) {
    return [...project(text, weights, chars), ...project(text, weights.subarray(3 * stride), chars).slice(0, 2)]
  }
  const a = five(word, false), b = five(char, true)
  const scores = labels.map((_, i) => a[i] + b[i] + params.bias[i])
  const maximum = Math.max(...scores)
  const exp = scores.map(v => Math.exp((v - maximum) / params.temperature))
  const total = exp.reduce((x, y) => x + y, 0)
  const ranked = labels.map((family, i) => ({ family, i, score: exp[i] / total })).sort((x, y) => y.score - x.score)
  return { ranked, maximum }
}

export function attribute(text: string, model: FamilyModel, scan?: {count: number; band: Band}) {
  const starts = Array.from(text.matchAll(words), m => m.index)
  const count = Math.min(scan?.count ?? starts.length, starts.length)
  // Raw classifier evaluations omit the detector. Product calls always pass the scan.
  const mode = scan ? familyComparison(count, scan.band) : count < minMatchWords ? 'short' : 'full'
  if (mode === 'off') return null
  const { params } = model
  const { ranked, maximum } = rank(text, model)
  const first = ranked[0]
  const margin = first.score - ranked[1].score
  let reason = first.score < params.confidence ? 'The leading score is below 80%.'
    : margin < params.margin ? 'The two highest scores are less than 65 percentage points apart.'
    : maximum < params.floor[first.i] ? 'The text has too few distinctive patterns to support the leading score.'
    : null
  // A single distinctive passage can dominate the pooled scores. Check both
  // halves independently before naming a family. Never alter the five shares.
  const halves: (typeof ranked)[] = []
  if (count >= minMatchWords) {
    const cut = starts[Math.floor(starts.length / 2)]
    halves.push(rank(text.slice(0, cut).trim(), model).ranked, rank(text.slice(cut).trim(), model).ranked)
    const stable = halves.every(([top]) => top.i === first.i && top.score >= .9)
    if (!stable) reason ??= 'The same family needs at least 90% of the style score in both halves of the passage.'
  }
  if (mode === 'light') {
    reason = 'The scan flagged only light assistance. These scores compare the entire passage. They cannot tell which words were edited or which tool was used.'
  } else if (mode === 'short') {
    const missing = minMatchWords - count
    reason = `Short samples can give misleading scores. Include ${missing} more original word${missing === 1 ? '' : 's'} and analyze again to reach the ${minMatchWords}-word minimum for a family match.`
  }
  return { ranked, accepted: mode === 'full' && reason === null, mode, margin, reason, halves }
}
