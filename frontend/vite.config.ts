import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'
import { webllmAssets } from './webllm-assets'

// The prebundled Transformers.js 4.4 entry registers every architecture.
// Import just the modules needed for the pinned encoder in browser workers.
function robertaOnly(): Plugin {
  return {
    name: 'spyglass-roberta', enforce: 'pre',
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
        export { Tensor } from '../src/utils/tensor.js'
        export { RobertaTokenizer } from '../src/models/roberta/tokenization_roberta.js'
        import { RobertaForSequenceClassification } from '../src/models/roberta/modeling_roberta.js'
        import { MODEL_TYPES, MODEL_TYPE_MAPPING, MODEL_CLASS_TO_NAME_MAPPING, MODEL_NAME_TO_CLASS_MAPPING } from '../src/models/modeling_utils.js'
        const name='RobertaForSequenceClassification'
        MODEL_TYPE_MAPPING.set(name,MODEL_TYPES.EncoderOnly)
        MODEL_CLASS_TO_NAME_MAPPING.set(RobertaForSequenceClassification,name)
        MODEL_NAME_TO_CLASS_MAPPING.set(name,RobertaForSequenceClassification)
        export { RobertaForSequenceClassification }
      `
    },
  }
}

// Preserve the browser's Host and Origin for the server's same-origin check.
const proxy = { '/api': { target: 'http://127.0.0.1:8715', changeOrigin: false } }
export default defineConfig(({ mode }) => ({
  base: './',
  define: { 'import.meta.env.VITE_STANDALONE': JSON.stringify(mode === 'pages' ? 'true' : 'false') },
  plugins: [react(), tailwind()],
  server: { host: '127.0.0.1', proxy },
  preview: { host: '127.0.0.1', proxy },
  worker: { format: 'es', plugins: () => [webllmAssets(),robertaOnly()] },
  build: { outDir: mode === 'pages' ? 'dist-pages' : 'dist', target: 'es2022', assetsInlineLimit: 0 },
}))
