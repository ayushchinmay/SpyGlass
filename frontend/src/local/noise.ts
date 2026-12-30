// Keep UTF-16 positions stable for highlights and selection replacements.
const citation = /^[ \t]*(?:references|bibliography|works cited|sources|citations)[ \t]*:?[ \t]*$|^[ \t]*(?:(?:source|sources|citation|references?|retrieved from|available at|accessed)[ \t]*:[ \t]*|\[\d{1,3}\][ \t]+)(?=[^\r\n]*(?:https?:\/\/|www\.|doi:|10\.\d{4,9}\/|\b(?:19|20)\d{2}\b))[^\r\n]*/gim
const link = /(?:https?:\/\/|www\.)[^\s<>"“”\[\]]+|[\p{L}\p{N}_.%+-]+@[\p{L}\p{N}_.-]+\.[a-z]{2,}/giu
const blank = (s:string) => ' '.repeat(s.length)
// A word processor can change these without changing the words. Keep the
// mapping one UTF-16 code unit to one so all highlights retain their offsets.
export const plainQuotes = (text:string) => text.replace(/[‘’]/gu,"'").replace(/[“”]/gu,'"')
export const quickInput = (text:string) => maskSources(plainQuotes(text)).trimEnd()
export const factVersion = 'SG-2.3/plain-quotes-1'
export function maskSources(text:string){
  return text.replace(citation,blank).replace(link,blank)
}
