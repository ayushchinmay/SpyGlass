// Offline license assembly. Read each installed license and the additional
// notices the npm tarballs omit. Fail on changes that require a new review.
import { readFile, writeFile, readdir } from 'node:fs/promises'
import { createHash } from 'node:crypto'
import { gunzipSync } from 'node:zlib'

const read = path => readFile(new URL(path, import.meta.url), 'utf8')
const output = process.argv[2] ?? 'dist'
if (!['dist', 'dist-pages','dist-download','--check','.qa-licenses'].includes(output)) throw new Error('Unknown build destination')
const { packages } = JSON.parse(await read('./package-lock.json'))
const reviewed = JSON.parse(await read('./licenses/reviewed.json'))
const notices = [`SpyGlass dashboard · Third-party notices

The original application code is covered by LICENSE.txt. Keep this file,
model/NOTICE.txt and dictionary/NOTICES.txt with redistributed builds.
The optional MAA1 terms below only apply to that model.

SpyGlass bundles and minifies JavaScript and CSS. The browser builds include
Vite preload helpers and use the font files as distributed by Fontsource.
The neural worker selects the DeBERTa tokenizer of Transformers.js and stubs
Node-only imports. The WebLLM worker loads the two embedded WebAssembly
modules as separate verified files. The WebAssembly bytes are unchanged.
The original projects retain their copyrights and license terms.

This inventory includes dependencies of optional engines. Some upstream
notices cover multiple platforms and include unused components.`]
const extra = async (file, digest) => {
  const data = await read('./licenses/' + file)
  if (createHash('sha256').update(data).digest('hex') !== digest) {
    throw Error('Review changed license source ' + file)
  }
  return data
}
const included = new Set()
function visit(name, parent) {
  if (parent && packages['node_modules/'+parent+'/node_modules/'+name]) {
    throw Error('Review nested browser dependency ' + parent + '/' + name)
  }
  if (included.has(name) || ['onnxruntime-node','sharp'].includes(name) || name.startsWith('@types/')) return
  const item = packages['node_modules/'+name]
  if (!item || !Object.hasOwn(reviewed, name)) throw Error('Review browser package ' + name)
  included.add(name)
  for (const dep of Object.keys(item.optionalDependencies ?? {})) {
    if (name !== 'pdfjs-dist' || dep !== '@napi-rs/canvas') throw Error('Review optional dependency ' + dep)
  }
  for (const dep of Object.keys({...item.dependencies, ...item.peerDependencies})) visit(dep, name)
}
for (const dep of [...Object.keys(packages[''].dependencies),'tailwindcss']) visit(dep)
included.add('vite') // only its browser helpers ship, not its build toolchain
if (Object.keys(reviewed).length !== included.size) throw Error('Review removed browser dependencies')
for (const dep of [...included].sort()) {
  const name = 'node_modules/' + dep
  const info = packages[name]
  if (!/^node_modules\/(?:@[\w.-]+\/)?[\w.-]+$/.test(name) || name.includes('..')) {
    throw new Error('Review the bundled dependency path: ' + name)
  }
  const pkg = JSON.parse(await read(name + '/package.json'))
  if (pkg.name !== dep || pkg.version !== info.version) throw new Error('Reinstall locked ' + dep)
  if (reviewed[dep] !== pkg.version + ' ' + pkg.license) throw new Error('Review changed terms or version for ' + dep)
  const files = await readdir(new URL(name + '/',import.meta.url))
  const filename=files.find(f=>/^license(\.txt|\.md|-MIT)?$/i.test(f))
  let license = filename ? await read(name+'/'+filename) : null
  if (pkg.name === 'vite' && license) license = license.split('# Licenses of bundled dependencies')[0]
  if (pkg.name === '@fontsource-variable/source-serif-4' && license) {
    // The supplied text credits Google. Also retain the copyright and
    // reserved name in the name table of all six delivered WOFF2 files.
    license = '© 2014 - 2021 Adobe Systems Incorporated (http://www.adobe.com/), with Reserved Font Name ‘Source’.\n' +
      'Copyright 2014 The Source Serif 4 Project Authors (https://github.com/adobe-fonts/source-serif)\n' + license
  }
  if (!license && pkg.license === 'Apache-2.0' && pkg.name.startsWith('@mlc-ai/')) {
    license = pkg.repository.url + '\nApache License 2.0, reproduced with @mlc-ai/web-llm in this file.'
  }
  if (!license && pkg.license === 'MIT' && pkg.name.startsWith('onnxruntime-')) {
    license = await extra('onnxruntime-MIT.txt', '2f07c72751aed99790b8a4869cf2311df85a860b22ded05fa22803587a48922c')
  }
  if (!license && pkg.name === 'guid-typescript') {
    // Both the release and its source omit a standalone license. Identify
    // the ISC template explicitly, with the author's npm attribution.
    license = 'Copyright (c) nicolas\nPermission to use, copy, modify, and/or distribute this software for any purpose with or without fee is hereby granted, provided that the above copyright notice and this permission notice appear in all copies.\nTHE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.'
    license = 'Standard ISC terms based on the npm declaration by nicolas.\nhttps://github.com/NicolasDeveloper/guid-typescript\n\n' + license
  }
  if (!license) throw Error('Missing browser license for '+pkg.name)
  notices.push(pkg.name + ' ' + info.version + ' (' + pkg.license + ')\n\n' + license.trim())
  for (const extraNotice of files.filter(f => /^(copyrightnotice|notice)(\.txt|\.md)?$/i.test(f))) {
    notices.push(pkg.name + ' · ' + extraNotice + '\n\n' + await read(name + '/' + extraNotice))
  }
}
notices.push('PDF.js worker · Copyright 2024 Mozilla Foundation\nMurmurHash3 · Copyright 2014 Opera Software ASA\nApache License 2.0. See pdfjs-dist above.')
for (const name of ['JBIG2','OPENJPEG','QCMS','PDFJS_JBIG2','PDFJS_OPENJPEG','PDFJS_QCMS']) {
  notices.push('PDF.js · ' + name + '\n\n' + await read('node_modules/pdfjs-dist/wasm/LICENSE_' + name))
}
notices.push(await extra('embedded.txt','6950765478ae6c0e5c6130c660b539a39cfda52ce2b169b886354937a6a7e15f'))
notices.push('Unicode data · https://www.unicode.org/license.txt\n\n' + await extra('unicode.txt','e7a93b009565cfce55919a381437ac4db883e9da2126fa28b91d12732bc53d96'))
notices.push(await read('../MODEL_LICENSE'))
notices.push(`Eigen source for the ONNX Runtime Web binary

Eigen source is covered by MPL 2.0, reproduced below. Obtain the source and
the two upstream build patches at no charge from these revision-pinned URLs.

https://github.com/eigen-mirror/eigen/archive/1d8b82b0740839c0de7f1242a3585e3390ff5f33.zip
https://raw.githubusercontent.com/microsoft/onnxruntime/v1.31.1/cmake/patches/eigen/s390x-build.patch
https://raw.githubusercontent.com/microsoft/onnxruntime/v1.31.1/cmake/patches/eigen/s390x-build-werror.patch

The upstream build instructions are in
https://github.com/microsoft/onnxruntime/blob/v1.31.1/cmake/external/eigen.cmake
SpyGlass makes no changes to these sources or the ONNX Runtime WASM file.`)
notices.push('ONNX Runtime 1.31.1 · https://github.com/microsoft/onnxruntime/blob/v1.31.1/ThirdPartyNotices.txt\n\n' +
  await extra('onnxruntime-1.31.1.txt', '143764b952fdb1a7c69ce653bfba74a7744d6a8a573bfb73e235fba356c83de3'))
const result = notices.join('\n\n' + '-'.repeat(64) + '\n\n') + '\n'
// WordNet requires the notice on every copy. Check both representations.
const assets = output === '--check' ? 'public' : output
const dictionary = gunzipSync(await readFile(new URL(assets + '/dictionary/english-v1.bin', import.meta.url)))
const credits = await read(assets + '/dictionary/NOTICES.txt')
if (dictionary.toString('ascii',0,4) !== 'SGW1' || !credits.includes('WordNet 3.0 Copyright 2006 by Princeton University') ||
    !credits.includes('Moby Thesaurus II') || dictionary.toString('utf8',12,12 + dictionary.readUInt32LE(4)) !== credits) {
  throw Error('WordNet and Moby notices are incomplete or differ from the embedded notice')
}
if (output !== '--check') {
  for (const file of await readdir(new URL(output + '/assets/', import.meta.url))) {
    if (!file.endsWith('.js')) continue
    const source = await read(output + '/assets/' + file)
    const required = file.startsWith('webllm.worker-') ? 'Modified WebLLM'
      : file.startsWith('neural.worker-') ? 'Modified Transformers.js' : 'SpyGlass build.'
    if (!source.includes(required)) throw Error('Missing modification notice in ' + file)
  }
  await writeFile(new URL(output + '/THIRD_PARTY_NOTICES.txt', import.meta.url), result)
  await writeFile(new URL(output + '/LICENSE.txt', import.meta.url), await read('../LICENSE'))
}
console.log('Notices verified for', included.size, 'packages plus embedded components and dictionary')
