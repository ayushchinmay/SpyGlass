// Exercise the actual browser rules without a server or any model downloads.
import { build } from 'esbuild'
import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'

const { outputFiles } = await build({
  stdin: {
    contents: "export * from './editingEvidence'; export {humanizeSelection,ruleRewrite} from './editing'",
    resolveDir: fileURLToPath(new URL('./src/local/',import.meta.url)),
  },
  bundle: true, write: false, platform: 'node', format: 'esm',
})
const { preservationIssues, humanizeSelection, ruleRewrite } =
  await import('data:text/javascript;base64,' + Buffer.from(outputFiles[0].contents).toString('base64'))
for (const [before,after] of [
  ['Mix 5 mg into the solution.', 'Mix 5 g into the solution.'],
  ['Speed was 5 m/s.', 'Speed was 5 m.'],
  ['Check 12 mW.', 'Check 12 MW.'],
  ['It may reduce the cost.', 'It reduces the cost.'],
  ['We did not find a link.', 'We found a link.'],
  ['The site recorded 28 visits.', 'The site recorded 82 visits.'],
  ['Keep “this text”.', 'Keep “that text”.'],
]) assert.ok(preservationIssues(before,after).length, before)
assert.deepEqual(preservationIssues('It did not rise.', "It didn’t rise."),[])
const voice={ whitelist:['the blue color'],notes:'',traits:[],snippets:[] }
const prefs={contractions:false,casual:false,relaxed:false,region:'UK'}
assert.equal(humanizeSelection('We made a choice to keep the blue color and measure color.',voice,prefs),
  'We chose to keep the blue color and measure colour.')
for (const style of ['creative','academic','technical','concise','conversational']) {
  const text='We measured 40 mg. She wrote “in order to” in the margin [2].'
  assert.equal(ruleRewrite(text,style),text)
}
console.log('Units, numbers, negation, uncertainty, quotations, protected terms and five styles passed.')
