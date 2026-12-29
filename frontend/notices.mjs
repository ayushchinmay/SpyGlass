// Bundle exact installed license texts alongside the static distribution.
import { readFile, writeFile } from 'node:fs/promises'

const read = path => readFile(new URL(path, import.meta.url), 'utf8')
const output = process.argv[2] ?? 'dist'
if (!['dist', 'dist-pages'].includes(output)) throw new Error('Unknown build destination')
const { packages } = JSON.parse(await read('./package-lock.json'))
const notices = ['SpyGlass dashboard · Third-party notices']
for (const [name, info] of Object.entries(packages)) {
  if (!name || (info.dev && name !== 'node_modules/tailwindcss')) continue
  // PDF.js only uses the native canvas packages in Node. No native binary is shipped.
  if (info.optional && name.startsWith('node_modules/@napi-rs/canvas')) continue
  if (!/^node_modules\/(?:@[\w.-]+\/)?[\w.-]+$/.test(name) || name.includes('..')) {
    throw new Error('Review the bundled dependency path: ' + name)
  }
  const pkg = JSON.parse(await read(name + '/package.json'))
  if (pkg.version !== info.version) throw new Error('Reinstall locked ' + pkg.name)
  const license = await read(name + '/LICENSE')
  notices.push(pkg.name + ' ' + info.version + ' (' + pkg.license + ')\n\n' + license.trim())
}
await writeFile(new URL(output + '/THIRD_PARTY_NOTICES.txt', import.meta.url), notices.join('\n\n' + '-'.repeat(64) + '\n\n') + '\n')
