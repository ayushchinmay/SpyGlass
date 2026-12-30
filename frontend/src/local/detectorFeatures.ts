// Counterparts of backend/detection/features.py and HashingVectorizer.
// RegExp indices and strings stay in UTF-16 for editor selections.
import type { Span } from '../api'

export const words = /[\p{L}\p{N}]+(?:[’'][\p{L}\p{N}]+)*/gu
const whitespace = /[\p{White_Space}\x1c-\x1f]+/gu
const space = /[\p{White_Space}\x1c-\x1f]/u
const boundary = /(?<![.!?])[.!?]+["'’”)\]]*(?=[\p{White_Space}\x1c-\x1f]|$)|\r?\n+/gu
const abbrev = /(?<![\p{L}\p{N}_])(?:(?:Mr|Mrs|Ms|Dr|Prof|St|Jr|Sr|vs|etc|e\.g|i\.e)|(?:[A-Z]\.)+[A-Z])\.$/iu
const functionWords = 'the a an and or but if that to of in on for by with as at from this it i we you they is was be have not can'.split(' ')
const punctuation = [',', ':', ';', '?', '!', '-', '—', '(', '\n', '"']
const english = new Set('a an the with is was we i who or what have had and of are but they their would should could be were you then for which that not'.split(' '))
const codepoints = (s: string) => Array.from(s).length

export function spans(text: string) {
  const parts: Span[] = []
  let offset = 0
  function add(end: number) {
    let start = offset, right = end
    while (start < right && space.test(text[start])) start++
    while (right > start && space.test(text[right - 1])) right--
    if (right > start) parts.push({ start, end: right })
    offset = end
  }
  for (const m of text.matchAll(boundary)) {
    const end = m.index + m[0].length
    if (m[0] === '.' && end < text.length && !/[\r\n]/.test(text[end]) &&
        abbrev.test(Array.from(text.slice(Math.max(0, end - 20), end)).slice(-10).join(''))) continue
    add(end)
  }
  add(text.length)
  return parts
}

export function normalize(text: string, fold: Record<string, string>) {
  return Array.from(text, c => fold[c] ?? c.toLowerCase()).join('').replace(whitespace, ' ').replace(/^ | $/g, '')
}

export function supported(text: string) {
  const alphabet = text.match(/\p{L}/gu) ?? []
  if (!alphabet.length || (text.match(/[a-zA-Z]/g)?.length ?? 0) < .8 * alphabet.length) return false
  const terms = text.toLowerCase().match(words) ?? []
  return terms.length < 50 || terms.some(w => english.has(w))
}

export function mean(seq: number[]) {
  return seq.reduce((s, x) => s + x, 0) / Math.max(1, seq.length)
}

function moments(seq: number[]) {
  const mu = mean(seq)
  return [mu, Math.sqrt(Math.max(0, mean(seq.map(x => x * x)) - mu * mu))]
}

export function fingerprint(text: string, extraDigits: string) {
  const lengths: number[] = []
  const starts = new Set<string>()
  const pairs = new Set<string>()
  const counts = new Map<string, number>()
  const sizes: number[] = []
  let last = '', short = 0, long = 0, numeric = 0, contractions = 0, capitals = 0
  for (const { start, end } of spans(text)) {
    const seq = text.slice(start, end).match(words)
    if (!seq) continue
    lengths.push(seq.length)
    starts.add(seq[0].toLowerCase())
    for (const s of seq) {
      const word = s.toLowerCase()
      const size = codepoints(word)
      sizes.push(size)
      if (size <= 3) short++
      if (size >= 8) long++
      if (/^\p{N}/u.test(s) && Array.from(s).every(c => /\p{Nd}/u.test(c) || extraDigits.includes(c))) numeric++
      if (/['’]/.test(s)) contractions++
      if (/^\p{Uppercase}/u.test(s)) capitals++
      counts.set(word, (counts.get(word) ?? 0) + 1)
      if (last) pairs.add(last + ' ' + word)
      last = word
    }
  }
  const n = Math.max(1, sizes.length)
  const m = Math.max(1, lengths.length)
  const x = [
    ...moments(sizes), counts.size / n, ...moments(lengths), short / n, long / n, numeric / n,
    contractions / n, capitals / n, 1 - starts.size / m, (text.match(/[,;:]/g)?.length ?? 0) / m,
    1 - pairs.size / Math.max(1, n - 1), lengths.filter(k => k < 10).length / m,
    ...punctuation.map(p => (text.split(p).length - 1) / n),
    ...functionWords.map(w => (counts.get(w) ?? 0) / n),
  ]
  const bins = [0, 0, 0, 0, 0]
  for (const k of lengths) bins[Math.min(Math.floor(k / 10), 4)]++
  return { features: x, histogram: bins.map(v => v / m), count: sizes.length }
}

const encoder = new TextEncoder()
const scratch = new Uint8Array(128)
const mix = (v: number) => {
  const a = Math.imul(v, 0xcc9e2d51)
  return Math.imul((a << 15) | (a >>> 17), 0x1b873593)
}

// MurmurHash3 x86_32, seed zero, signed output over UTF-8 bytes.
function hash(feature: string) {
  let bytes = scratch
  let n: number
  if (feature.length * 3 <= scratch.length) n = encoder.encodeInto(feature, scratch).written
  else { bytes = encoder.encode(feature); n = bytes.length }
  let h = 0, i = 0
  for (; i + 3 < n; i += 4) {
    h ^= mix(bytes[i] | bytes[i + 1] << 8 | bytes[i + 2] << 16 | bytes[i + 3] << 24)
    h = (Math.imul((h << 13) | (h >>> 19), 5) + 0xe6546b64) | 0
  }
  let tail = 0
  if (n - i === 3) tail |= bytes[i + 2] << 16
  if (n - i >= 2) tail |= bytes[i + 1] << 8
  if (n > i) h ^= mix(tail | bytes[i])
  h ^= n
  h = Math.imul(h ^ (h >>> 16), 0x85ebca6b)
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35)
  return h ^ (h >>> 16)
}

export const dimension = 1 << 18
const f32 = Math.fround

export function project(text: string, coefficients: Float32Array, char: boolean, gate?: Int8Array) {
  const bins = new Map<number, number>()
  function add(s: string) {
    const signed = hash(s)
    const index = Math.abs(signed) & (dimension - 1)
    bins.set(index, (bins.get(index) ?? 0) + (signed < 0 ? -1 : 1))
  }
  if (char) {
    const letters = Array.from(text.replace(/[\p{White_Space}\x1c-\x1f]{2,}/gu, ' '))
    for (let i = 3; i < letters.length; i++) {
      add(letters[i - 3] + letters[i - 2] + letters[i - 1] + letters[i])
    }
  } else {
    const terms = text.toLowerCase().match(/[\p{L}\p{N}_]+|[^\p{L}\p{N}_\p{White_Space}\x1c-\x1f]/gu) ?? []
    for (let i = 0; i < terms.length; i++) {
      add(terms[i])
      if (i) add(terms[i - 1] + ' ' + terms[i])
    }
  }
  // Sparse CSR combines collisions, normalizes, then multiplies in ascending index order.
  let squares = 0
  for (const v of bins.values()) squares += v * v
  const norm = Math.sqrt(squares) || 1
  const scores = [0, 0, 0]
  const stride = dimension + 1
  for (const index of Array.from(bins.keys()).sort((x, y) => x - y)) {
    const value = f32(bins.get(index)! / norm)
    for (let j = 0; j < 3; j++) {
      const weight = coefficients[j * stride + 1 + index]
      scores[j] = f32(scores[j] + f32(weight * value))
    }
  }
  if (gate) {
    const small = new Map<number, number>()
    for (const [i, x] of bins) small.set(i & 32767, (small.get(i & 32767) ?? 0) + x)
    let squares = 0, z = 0
    for (const v of small.values()) squares += v * v
    const den = Math.sqrt(squares) || 1
    for (const i of [...small.keys()].sort((a,b) => a-b)) {
      z = f32(z + f32(f32(small.get(i)! / den) * gate[i + (char ? 32768 : 0)]))
    }
    scores.push(z)
  }
  return scores
}
