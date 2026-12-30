import type { Style } from '../api'
import { spans } from './detectorFeatures'
import { protectedText, ruleRewrite, type Voice } from './editing'
import { revisionIssues } from './editingEvidence'

const upper = (s:string) => s[0].toUpperCase() + s.slice(1)
const lower = (s:string) => /^I\b/.test(s) ? s : s[0].toLowerCase() + s.slice(1)
const formal = (style:Style) => style === 'technical' || style === 'academic'

// A move requires two short clauses with no embedded qualifiers. Keep the
// connector so the reader can still tell a condition from a cause or a time.
const nested = /\b(?:unless|until|since|during|only|except|if|when|before|after|because|although|while|that|who|which|whether|not|never|nor|neither|or)\b/i
const subject = /^(?:the|a|an|we|they|she|he|it|you|our|his|her|their|my|this|these|both|I)\b/i
const auxiliary = /\b(?:is|are|was|were|will|would|can|could|may|might|should|must|have|has|had|did|does|do)\b/i
const dependent = (s:string) => subject.test(s) || /^[a-z]+ (?:are|were|have|had|will|must) [a-z]/.test(s)
function clauses(s:string, style:Style, alternate:boolean) {
  if (s.length > 320 || /[\r\n:;"“”()[\]]/.test(s)) return s
  const start = /^(If|When|Before|After|Although|Because|By the time) ([^,!.?]{3,125}), ([^,!.?]{5,155})\.$/.exec(s)
  if (start && dependent(start[2]) && subject.test(start[3]) &&
      !nested.test(start[2]+' '+start[3]) && !/\band\b/i.test(start[3])) {
    const [,link,condition,main] = start
    if (alternate && link === 'Although') return upper(condition)+', but '+main+'.'
    if (alternate && link === 'Because') return upper(condition)+', so '+main+'.'
    if (/^(?:it|they|she|he)\b/i.test(main) && /^(?:the|a|an)\b/.test(condition)) return s
    return upper(main)+(link === 'Although' ? ', ' : ' ')+lower(link)+' '+condition+'.'
  }
  const end = /^([^,!.?]{5,130}) (because|if|when|before|after|although) ([^,!.?]{4,125})\.$/.exec(s)
  if (end && subject.test(end[1]) && dependent(end[3]) && !nested.test(end[1]+' '+end[3])
    && !/\b(?:and|but|can|may|might|could|would|to)\b/i.test(end[1])
    && !/\b(?:them|him|her|it|they|he|she|their)\b/i.test(end[3])) {
    if (end[2] === 'because' && (alternate !== (style === 'conversational'))) return upper(end[3])+', so '+lower(end[1])+'.'
    return upper(end[2])+' '+end[3]+', '+lower(end[1])+'.'
  }
  const pair = /^([^,!.?]{6,155}), (but|so|and) ([^,!.?]{5,150})\.$/.exec(s)
  if (pair && subject.test(pair[1]) && subject.test(pair[3]) &&
      !/^(?:the|a|an|our|their|my) (?:first|second|third|last)\b/i.test(pair[3]) &&
      !/\b(?:if|when|unless|because|although|until|whether|while|that)\b/i.test(pair[1])) {
    const [,a,link,b] = pair
    // Don't split an object's list as if the last item were a new sentence.
    if (!/^(?:we|they|she|he|it|you|I)\b/i.test(b) && !auxiliary.test(b)) return s
    if (link === 'but') {
      if (alternate) return a+', yet '+b+'.'
      if (style === 'academic') return 'Although '+lower(a)+', '+b+'.'
      if (style === 'technical') return a+'. However, '+b+'.'
      if (style === 'creative') return a+'. Yet '+b+'.'
      return a+'. But '+b+'.'
    }
    if (link === 'so') return alternate ? 'Because '+lower(a)+', '+b+'.' : a+'. '+(formal(style)?'As a result, ':'So ')+b+'.'
    return a+'. '+upper(b)+'.'
  }
  return s
}

// These alternatives depend on the surrounding construction. Avoid a general
// synonym substitution pass, which would change word senses and proper names.
function phrasing(s:string, style:Style, alt:boolean) {
  const register = (plain:string, spoken:string, research:string, technical:string, vivid:string) =>
    ({concise:plain,conversational:spoken,academic:research,technical,creative:vivid})[style]
  const replace = (pattern:RegExp, value:string) => {
    s = s.replace(pattern, term => /^[A-Z]/.test(term) ? upper(value) : value)
  }
  replace(/\ba (?:different|alternative) (?:way|method) to\b/gi, alt ? 'an alternative way to' :
    register('another way to','another way to','an alternative method to','another method to','a new way to'))
  replace(/\bthe amount of time (?:that )?it takes to\b/gi, alt?'the time required to':'the time it takes to')
  replace(/\bthe time (?:needed|required) to\b/gi, alt?'the time it takes to':
    register('the time to','the time it takes to','the time required to','the time needed to','the time it takes to'))
  replace(/\bat this point in time\b/gi,'now')
  replace(/\b(?:in order to|so as to)\b/gi,'to')
  replace(/\b(?:due to the fact that|for the reason that)\b/gi,'because')
  replace(/\b(?:despite the fact that|even though)\b/gi,'although')
  replace(/\bin the event that\b/gi,'if')
  replace(/\b(?:look into|investigate) (?=whether|how|why|what)/gi,alt?'examine ':formal(style)?'investigate ':'look into ')
  replace(/\bfind out (?=how|why|whether|what|where|when)/gi,
    alt?'learn ':register('learn ','figure out ','determine ','determine ','discover '))
  replace(/\b(?:in the course of|over the course of)\b/gi,'during')
  replace(/\b(?:on a daily basis|each and every day)\b/gi,'daily')
  replace(/\b(?:as a result of|on account of)\b/gi,'because of')
  replace(/\bwant to (?=(?:review|verify|check|confirm|discuss|ask|explain|share|clarify|know|understand)\b)/gi,
    alt?'want to ':formal(style)?'would like to ':'want to ')
  replace(/\b(?:take|have) a look at\b/gi, formal(style)?'examine':'look at')
  replace(/\b(?:check|review) the (?=numbers|figures|details|results|data|report|calculations|records|totals|measurements)\b/gi,
    alt?'go over the ':register('check the ','look over the ','examine the ','review the ','go over the '))
  replace(/\bin (?:groups of two|pairs)\b/gi,alt?'in pairs':formal(style)?'in groups of two':'in pairs')
  replace(/\b(?:the most recent|the latest) (?=reading|result|version|report|data|record|update)\b/gi,alt?'the latest ':'the most recent ')
  replace(/\b(?:start|begin) (?=[a-z]{3,}ing\b)/gi,alt?'start ':'begin ')
  replace(/\b(?:stops responding|becomes unresponsive)\b/gi,
    formal(style) !== alt ? 'becomes unresponsive' : 'stops responding')
  replace(/\bthe last (?=(?:reading|measurement|value|record) (?:until|while|when)\b)/gi,
    alt?'the latest ':'the most recent ')
  replace(/\b(?:the rest of|the remainder of) the\b/gi,formal(style) !== alt?'the remainder of the':'the rest of the')
  replace(/\b(?:nearly|almost) the same(?=[.!?,]|$)/gi,alt?'nearly identical':'almost identical')
  // Reorder requests without changing the recipient or dropping a modal.
  s = s.replace(/^(Could|Would|Can) you (?:please )?(send|give|show|bring|forward|mail|lend) (me|us) ((?:the|a|an|your) [^,;:!?]{1,110})\?$/,
    (_, modal:string, verb:string, who:string, object:string) => {
      const split = object.search(/ (?:by|before|after|for|on|at|with|when|if|once|so|during|in|to|from) /)
      const item = split < 0 ? object : object.slice(0,split)
      const tail = object.slice(item.length)
      if (/\b(?:and|or|that|which|to)\b/.test(object)) return _
      return modal+' you '+(alt?'please ':'')+verb+' '+item+' to '+who+tail+'?'
    })
  if (formal(style) && !alt) {
    s = s.replace(/\b(we|you|they|I)['’]ll\b/gi,'$1 will').replace(/\b(we|you|they|I)['’]ve\b/gi,'$1 have')
  }
  if (style === 'conversational' && !alt) {
    s = s.replace(/\b(we|you|they|I) will (?=[a-z])/gi,"$1'll ")
         .replace(/\b(we|you|they|I) have (?=been |[a-z]+ed )/gi,"$1've ")
  }
  return s
}

// Move a single time adjunct only inside a short, unqualified main clause.
function timeShift(s:string) {
  const m = /^((?:The|A|An|We|They|I|He|She|It|My|Our|You) [^,;:!?.]{5,110}?) ((?:this|last|next|every|the next|the previous) (?:morning|evening|week|month|year|day|afternoon|weekend)|(?:on|by) (?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)|(?:before|after) (?:breakfast|lunch|dinner|noon|midnight|sunset|dark))\.$/.exec(s)
  if (!m || nested.test(m[1]) || /\b(?:and|but|to|for|from|about|by|later|earlier|than)\b/i.test(m[1])
      || /\b(?:the|an?|in|on|at|of|through|over|with|into|throughout|each|per|is|was|be|were|are|has|have|had|will|would|could|should|can|may|might|must)$/i.test(m[1])) return s
  // "The next day" can be a direct object ("We discussed the next
  // day"). Move this form only after a complete copular predicate.
  if (/^the /.test(m[2]) && !/\b(?:was|were|is|are|remained|stayed) (?:still |quite |very )?[a-z-]+$/i.test(m[1])) return s
  return upper(m[2])+', '+lower(m[1])+'.'
}

// Only convert simple past passives with an explicit human agent. A time
// ("by noon") or instrument ("by hand") must never become the actor.
const agent = /^(The|A|An|Our|Their|My) ([a-z-]+(?: [a-z-]+){0,3}) (?:was|were) ([a-z]{3,}ed|written|built|sent|taken|seen|given|chosen|made|found|held|led|kept|read|paid) by (us|them|him|her|me|you|(?:the|our|their|an?|my) (?:[a-z-]+ )?(?:staff|team|teams|committee|board|group|crew|panel|jury|agency|company|department|management|(?:researcher|engineer|reviewer|editor|author|writer|technician|analyst|scientist|student|teacher|supervisor|coordinator|manager|organizer|designer|consultant|auditor|inspector|architect|director|investigator|developer|operator|nurse|doctor|worker|resident|volunteer|participant)s?))\.$/
const actor:Record<string,string> = {us:'We',them:'They',him:'He',her:'She',me:'I',you:'You'}
const past:Record<string,string> = {written:'wrote',taken:'took',seen:'saw',given:'gave',chosen:'chose'}
function activeVoice(s:string) {
  const m = agent.exec(s)
  if (!m || /\b(?:and|or|not|never|no|only|all|each|every|by|as|with|to|from|in|on)\b/.test(m[2])) return s
  const [,article,item,verb,person] = m
  if (/^(?:me|him|her|them|us)$/.test(person) && /^(?:Our|Their|My)$/.test(article)) return s
  return (actor[person] ?? upper(person))+' '+(past[verb] ?? verb)+' '+lower(article)+' '+item+'.'
}

function variants(text:string, style:Style, voice:Voice) {
  const locked = protectedText(text, voice)
  const chunks:string[][] = [[],[],[],[]]
  let cursor = 0
  for (const {start,end} of spans(text)) {
    const source = text.slice(start,end)
    if (source.length > 500 || source.length < 5 || /^([#>*-]|\d+[.)])/.test(source)) continue
    // Any protected token touched by a move must survive the full revision
    // comparison. Never run transformations inside quotes, links or code.
    if (/[\x60“”‘"<>[\]]|https?:|www\.|@|(?:^|\s)'[^']+'/i.test(source)) continue
    const gap = text.slice(cursor,start)
    const direct = activeVoice(source)
    const a = clauses(direct,style,false)
    const b = clauses(source,style,true)
    const c = timeShift(source)
    const opts = [
      phrasing(a === source && style === 'creative' ? c : a,style,false),
      phrasing(b === source ? c : b,style,true),
      phrasing(source,style,false),
      a === source ? c : a,
    ]
    for (let i=0;i<chunks.length;i++) {
      const v = opts[i]
      const safe = v === source || !locked(start,end) || !revisionIssues(source,{start:0,end:source.length},v,voice.whitelist).length
      chunks[i].push(gap, safe ? v : source)
    }
    cursor = end
  }
  return chunks.map(parts => parts.join('') + text.slice(cursor))
}

/** Keep a bounded set of real alternatives. The detector only evaluates the
 * selected preview. It does not decide which wording is best. */
export function ruleOptions(text:string, style:Style, voice:Voice):string[] {
  const base = ruleRewrite(text,style,voice)
  const [first, second, words, structure] = variants(text, style, voice)
  const combined = first === text ? base : base === text ? first : ruleRewrite(first,style,voice)
  const candidates = [combined, second, words, structure, base, first]
  if (base !== text) candidates.push(ruleRewrite(text,style,voice,'structure'),ruleRewrite(text,style,voice,'wording'))
  if (style === 'concise') candidates.sort((a,b) => a.length - b.length)
  const normalized = (s:string) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim()
  // "Did not explain" and "did not describe" negate different claims.
  // A contraction may change the auxiliary, but keep its predicate intact.
  const negated = (s:string) => Array.from(s.toLowerCase().matchAll(
    /(?:\b(?:not|never|cannot)|n['’]t)\s+((?:(?:be|have|been|being|to|[a-z]+ly)\s+){0,3}\p{L}+)/gu
  ), m => m[1]).join('|')
  const claims = negated(text)
  const seen = new Set([normalized(text)])
  const results:string[] = []
  for (const v of candidates) {
    const key = normalized(v)
    if (!key || seen.has(key) || negated(v) !== claims || revisionIssues(text,{start:0,end:text.length},v,voice.whitelist).length) continue
    seen.add(key)
    results.push(v)
    if (results.length >= 5) break
  }
  return results
}
