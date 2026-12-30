import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'
import { webllmAssets } from './webllm-assets'

// The prebundled Transformers.js 4.4 entry registers every architecture.
// Import just the modules needed for the pinned encoder in browser workers.
function tokenizerOnly(): Plugin {
  return {
    name: 'spyglass-deberta', enforce: 'pre',
    resolveId(source, importer) {
      if(source.startsWith('node:') && importer?.replaceAll('\\','/').includes('/@huggingface/transformers/src/')) {
        return '\0spyglass-browser-only'
      }
    },
    load(id) {
      if(id==='\0spyglass-browser-only') return 'export default {}; export const Readable=null, pipeline=null'
      const file=id.replaceAll('\\','/')
      if(file.endsWith('/@huggingface/transformers/src/backends/onnx-node.js')) return 'export default null'
      if(!file.endsWith('/@huggingface/transformers/dist/transformers.web.js')) return
      return `
        export { env, LogLevel } from '../src/env.js'
        export { DebertaV2Tokenizer } from '../src/models/deberta_v2/tokenization_deberta_v2.js'
      `
    },
  }
}

// Preserve the browser's Host and Origin for the server's same-origin check.
const proxy = { '/api': { target: 'http://127.0.0.1:8715', changeOrigin: false } }
// Keep Apache 2.0 modification notices on the distributed files after minification.
const rollupOptions = {
  output: {
    banner: ({ name }: { name: string }) => {
      const changes = name.startsWith('webllm.worker') ? 'Modified WebLLM to load separate WASM files.'
        : name.startsWith('neural.worker') ? 'Modified Transformers.js for browser-only DeBERTa tokenization.'
        : 'Bundled and minified browser code.'
      return '/*! SpyGlass build. ' + changes + ' See ../THIRD_PARTY_NOTICES.txt */'
    },
  },
}
export default defineConfig(({ mode }) => ({
  base: './',
  esbuild: { legalComments: 'inline' },
  define: { 'import.meta.env.VITE_STANDALONE': JSON.stringify(mode === 'pages' ? 'true' : 'false') },
  plugins: [react(), tailwind()],
  server: { host: '127.0.0.1', proxy },
  preview: { host: '127.0.0.1', proxy },
  worker: { format: 'es', plugins: () => [webllmAssets(),tokenizerOnly()], rollupOptions },
  build: { outDir: mode === 'pages' ? 'dist-pages' : 'dist', target: 'es2022', assetsInlineLimit: 0, rollupOptions },
}))
