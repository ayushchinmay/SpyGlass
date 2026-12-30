/**
 * Plain-text extraction for the static site. Only the requested page contents
 * or the main Word XML part are read. Nothing is inserted as markup.
 */
import { BOOK_LIMIT as MAX_CHARS } from './local/bookPlan'
const MAX_BYTES = 32 * 1024 * 1024
const MAX_XML = 24 * 1024 * 1024
const MAX_PAGES = 2000

class ImportError extends Error {}

function decode(bytes: Uint8Array) {
  const code = bytes[0] === 0xff && bytes[1] === 0xfe ? 'utf-16le'
    : bytes[0] === 0xfe && bytes[1] === 0xff ? 'utf-16be' : 'utf-8'
  return new TextDecoder(code, { fatal: true }).decode(bytes)
}

function checkLength(size: number) {
  if (size > MAX_CHARS) throw new ImportError('Split this manuscript into volumes of up to 3,000,000 characters.')
}

async function docxText(bytes: Uint8Array) {
  const { unzipSync } = await import('fflate')
  let entries = 0, expected = -1
  const xml = unzipSync(bytes, {
    filter({ name, size, originalSize, compression }) {
      if (++entries > 8192) throw new ImportError('This DOCX contains too many parts.')
      if (name !== 'word/document.xml') return false
      if (expected >= 0 || originalSize > MAX_XML || size > MAX_BYTES || ![0, 8].includes(compression))
        throw new ImportError('Unsupported or oversized DOCX text data.')
      expected = originalSize
      return true
    },
  })['word/document.xml']
  if (!xml || xml.length !== expected) throw new ImportError('The main Word document is missing or incomplete.')
  const content = decode(xml)
  if (/<!DOCTYPE|<!ENTITY|<\?xml-stylesheet/i.test(content)) throw new ImportError('Unsupported DOCX declarations.')
  const root = new DOMParser().parseFromString(content, 'application/xml')
  if (root.querySelector('parsererror')) throw new ImportError('The Word document is malformed.')
  const ns = root.documentElement.namespaceURI
  if (!ns || ![
    'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'http://purl.oclc.org/ooxml/wordprocessingml/main',
  ].includes(ns)) throw new ImportError('Unsupported DOCX format.')
  const walker = root.createTreeWalker(root, NodeFilter.SHOW_ELEMENT)
  let text = '', first = true
  while (walker.nextNode()) {
    const element = walker.currentNode as Element
    if (element.namespaceURI !== ns) continue
    switch (element.localName) {
      case 'p':
        if (!first) text += '\n'
        first = false
        break
      case 't': text += element.textContent ?? ''; break
      case 'tab': text += '\t'; break
      case 'cr': case 'br': text += '\n'; break
    }
    if (text.length > MAX_CHARS * 2) checkLength(text.length)
  }
  return text
}

async function pdfText(bytes: Uint8Array) {
  const [pdf, worker] = await Promise.all([
    import('pdfjs-dist/legacy/build/pdf.mjs'),
    import('pdfjs-dist/legacy/build/pdf.worker.min.mjs?url'),
  ])
  pdf.GlobalWorkerOptions.workerSrc = worker.default
  const task = pdf.getDocument({
    data: bytes, enableXfa: false, disableFontFace: true, useSystemFonts: false, useWasm: false,
    useWorkerFetch: false, disableAutoFetch: true, disableRange: true, disableStream: true,
    isImageDecoderSupported: false, isOffscreenCanvasSupported: false,
    maxImageSize: 8_000_000, verbosity: pdf.VerbosityLevel.ERRORS,
  })
  try {
    const doc = await task.promise
    if (doc.numPages > MAX_PAGES) throw new ImportError('Use a PDF with at most 2,000 pages.')
    const pages: string[] = []
    let units = 0
    for (let pageNumber = 1; pageNumber <= doc.numPages; pageNumber++) {
      const page = await doc.getPage(pageNumber)
      const reader = page.streamTextContent().getReader()
      const pieces: string[] = []
      try {
        for (;;) {
          const { done, value } = await reader.read()
          if (done) break
          for (const item of value.items) {
            if (!('str' in item)) continue
            const piece = item.str + (item.hasEOL ? '\n' : '')
            units += piece.length
            if (units > MAX_CHARS * 2) checkLength(units)
            pieces.push(piece)
          }
        }
      } finally {
        await reader.cancel().catch(() => {})
        page.cleanup()
      }
      pages.push(pieces.join('').trim())
    }
    return pages.join('\n\n')
  } finally {
    await task.destroy()
  }
}

export async function importLocal(file: File): Promise<{ text: string; title: string }> {
  if (file.size > MAX_BYTES) throw new ImportError('Choose a file up to 32 MiB.')
  const extension = file.name.match(/\.(txt|md|docx|pdf)$/i)?.[1].toLowerCase()
  if (!extension) throw new ImportError('Use TXT, MD, DOCX or PDF.')
  try {
    const data = new Uint8Array(await file.arrayBuffer())
    const raw = extension === 'docx' ? await docxText(data) : extension === 'pdf' ? await pdfText(data) : decode(data)
    const text = raw.replace(/\r\n?/g, '\n')
    if (!text.trim() || text.includes('\0')) throw new ImportError('No readable text. Scanned PDFs need OCR first.')
    checkLength(text.length)
    return { text, title: file.name.slice(0, -(extension.length + 1)).slice(0, 150) || 'Untitled document' }
  } catch (err) {
    if (err instanceof ImportError) throw err
    throw new ImportError('Could not read the file. Use UTF-8 or UTF-16 text, a DOCX or an unlocked text PDF.')
  }
}
