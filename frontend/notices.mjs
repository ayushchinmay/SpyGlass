// Bundle exact installed license texts alongside the static distribution.
import { readFile, writeFile, readdir } from 'node:fs/promises'

const read = path => readFile(new URL(path, import.meta.url), 'utf8')
const output = process.argv[2] ?? 'dist'
if (!['dist', 'dist-pages','dist-download'].includes(output)) throw new Error('Unknown build destination')
const { packages } = JSON.parse(await read('./package-lock.json'))
const notices = ['SpyGlass dashboard · Third-party notices']
const included=new Set()
function visit(name){
  if (included.has(name) || ['onnxruntime-node','sharp'].includes(name) || name.startsWith('@types/')) return
  const item = packages['node_modules/'+name]
  if (!item) throw Error('Check browser package: '+name)
  included.add(name)
  for (const dep of Object.keys(item.dependencies??{})) visit(dep)
}
for (const dep of [...Object.keys(packages[''].dependencies),'tailwindcss']) visit(dep)
for (const [name, info] of Object.entries(packages)) {
  if (!included.has(name.slice('node_modules/'.length))) continue
  if (!name || (info.dev && name !== 'node_modules/tailwindcss')) continue
  // PDF.js only uses the native canvas packages in Node. No native binary is shipped.
  if (info.optional && name.startsWith('node_modules/@napi-rs/canvas')) continue
  if (!/^node_modules\/(?:@[\w.-]+\/)?[\w.-]+$/.test(name) || name.includes('..')) {
    throw new Error('Review the bundled dependency path: ' + name)
  }
  const pkg = JSON.parse(await read(name + '/package.json'))
  if (pkg.version !== info.version) throw new Error('Reinstall locked ' + pkg.name)
  const files = await readdir(new URL(name + '/',import.meta.url))
  const filename=files.find(f=>/^license(\.txt|\.md|-MIT)?$/i.test(f))
  let license = filename ? await read(name+'/'+filename) : null
  if (!license && pkg.license === 'Apache-2.0' && pkg.name.startsWith('@mlc-ai/')) {
    license = pkg.repository.url + '\nApache License 2.0, reproduced with @mlc-ai/web-llm in this file.'
  }
  if (!license && pkg.license === 'MIT' && pkg.name.startsWith('onnxruntime-')) {
    license = (await read('../LICENSE')).replace(/Copyright[^\n]*/,'Copyright (c) Microsoft Corporation.')
  }
  if (!license && pkg.name === 'guid-typescript') {
    license = 'Copyright (c) nicolas\nPermission to use, copy, modify, and/or distribute this software for any purpose with or without fee is hereby granted, provided that the above copyright notice and this permission notice appear in all copies.\nTHE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.'
  }
  if (!license) throw Error('Missing browser license for '+pkg.name)
  notices.push(pkg.name + ' ' + info.version + ' (' + pkg.license + ')\n\n' + license.trim())
}
await writeFile(new URL(output + '/THIRD_PARTY_NOTICES.txt', import.meta.url), notices.join('\n\n' + '-'.repeat(64) + '\n\n') + '\n')
