import type { Synonyms } from '../api'
import { starter, casual, formal, vivid } from './editingLexicon'

// Data format SGW1 is documented in scripts/export_web_dictionary.py. Keep
// only the compact index in memory. Binary search decodes a handful of words,
// even though the dictionary contains millions of associations.
const roles = ['noun', 'verb', 'adjective', 'adverb', 'related']
type Candidates = Array<[string, string[]]>
const decoder = new TextDecoder('utf-8', { fatal: true })

class Dictionary {
  private readonly data: Uint8Array
  private readonly header: DataView
  private readonly offsets: number
  private readonly count: number
  private readonly base: number

  constructor(bytes: ArrayBuffer) {
    this.data = new Uint8Array(bytes)
    this.header = new DataView(bytes)
    this.offsets = 12 + this.header.getUint32(4, true)
    this.count = this.header.getUint32(8, true)
    this.base = this.offsets + this.count * 4
    if (decoder.decode(this.data.subarray(0, 4)) !== 'SGW1' || this.base >= this.data.length) {
      throw new Error('Invalid dictionary header.')
    }
  }

  private offset(id: number) {
    if (id >= this.count) throw new Error('Invalid word reference.')
    return this.base + this.header.getUint32(this.offsets + 4 * id, true)
  }

  private term(start: number) {
    const end = this.data.indexOf(0, start)
    if (end < 0) throw new Error('Truncated dictionary.')
    return decoder.decode(this.data.subarray(start, end))
  }

  find(key: string): Candidates {
    let lo = 0, hi = this.count
    while (lo < hi) {
      const mid = (lo + hi) >>> 1
      const start = this.offset(mid)
      const term = this.term(start)
      if (key < term) hi = mid
      else if (key > term) lo = mid + 1
      else return this.entries(this.data.indexOf(0, start) + 1)
    }
    return []
  }

  private entries(cursor: number): Candidates {
    const read = () => {
      let n = 0
      for (let shift = 0; shift < 28; shift += 7) {
        const byte = this.header.getUint8(cursor++)
        n |= (byte & 127) << shift
        if (byte < 128) return n
      }
      throw new Error('Invalid dictionary entry.')
    }
    return roles.map(pos => {
      const n = read()
      if (n > this.count) throw new Error('Invalid synonym count.')
      let id = 0
      const words = []
      for (let i = 0; i < n; i++) {
        id += read()
        words.push(this.term(this.offset(id)))
      }
      return [pos, words]
    })
  }
}

let loading: Promise<Dictionary> | undefined
async function load() {
  // Every term, language profile and user visits exactly the same URL. No
  // prefix, selected passage or style information ever enters this request.
  const url = new URL('dictionary/english-v1.bin', document.baseURI)
  const response = await fetch(url, {
    mode: 'same-origin', redirect: 'error', credentials: 'omit', referrerPolicy: 'no-referrer',
  })
  if (!response.ok || !response.body) throw new Error('Dictionary asset unavailable.')
  const stream = response.body.pipeThrough(new DecompressionStream('gzip'))
  return new Dictionary(await new Response(stream).arrayBuffer())
}

const overused = /\b(?:delv(?:e[sd]?|ing)|tapestry|testament|pivotal|seamless(?:ly)?|robust|transformative|underscore[ds]?|leverage[ds]?|utiliz(?:e[ds]?|ing)|moreover|furthermore|comprehensive|multifaceted|in conclusion|realm|paramount)\b/i

function register(word: string, curated: boolean) {
  if (casual.has(word)) return 'casual'
  if (formal.has(word)) return 'formal'
  if (vivid.has(word)) return 'vivid'
  return curated ? 'plain' : 'unmarked'
}

export async function lookup(q: string): Promise<Synonyms> {
  const query = q.trim().replace(/\s+/g, ' ')
  const key = query.toLowerCase().replaceAll('’', "'")
  const groups: Synonyms['groups'] = []
  const seen = new Set<string>()
  const direct = new Set<string>()
  function add(pos: string, word: string, curated = false) {
    const lower = word.toLowerCase()
    const id = pos + ':' + lower
    if (!word || key === lower || seen.has(id) || seen.size >= 36 || word.length > 60) return
    if (pos === 'related' && (direct.has(lower) || word.length < 2)) return
    const tone = register(lower, curated)
    let group = groups.find(g => g.pos === pos && g.tone === tone)
    if (!group) {
      group = { pos, tone, words: [] }
      groups.push(group)
    }
    if (group.words.length === 8) return
    if (pos !== 'related') direct.add(lower)
    seen.add(id)
    if (/^[A-Z][A-Z -]+$/.test(query)) word = word.toUpperCase()
    else if (/^[A-Z]/.test(query)) word = word[0].toUpperCase() + word.slice(1)
    group.words.push({ word, overused: overused.test(word) })
  }
  if (Object.hasOwn(starter, key)) {
    const [pos, words] = starter[key]
    for (const word of words.split('|')) add(pos, word, true)
  }
  let source = 'SpyGlass starter dictionary'
  if (key.length && key.length <= 160) {
    try {
      const index = await (loading ??= load())
      const score = (s: string) => (s.includes(' ') ? 100 : 0) + Math.abs(key.length - s.length)
      for (const [pos, words] of index.find(key)) {
        // Prefer concise candidates of comparable length, without asserting
        // contextual suitability or inventing POS tags for Moby terms.
        words.sort((a, b) => score(a) - score(b))
        for (const word of words) add(pos, word)
      }
      source = 'WordNet 3.0 · Moby Thesaurus II · SpyGlass'
    } catch {
      // Browsers without gzip streams and uncached offline sessions still
      // have the starter lexicon. A later lookup can retry an interrupted load.
      loading = undefined
      source += ' · full dictionary unavailable'
    }
  }
  return { query, groups, source }
}
