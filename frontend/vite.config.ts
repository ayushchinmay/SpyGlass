import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'
import { webllmAssets } from './webllm-assets'

// Preserve the browser's Host and Origin for the server's same-origin check.
const proxy = { '/api': { target: 'http://127.0.0.1:8715', changeOrigin: false } }
export default defineConfig(({ mode }) => ({
  base: './',
  define: { 'import.meta.env.VITE_STANDALONE': JSON.stringify(mode === 'pages' ? 'true' : 'false') },
  plugins: [react(), tailwind()],
  server: { host: '127.0.0.1', proxy },
  preview: { host: '127.0.0.1', proxy },
  worker: { format: 'es', plugins: () => [webllmAssets()] },
  build: { outDir: mode === 'pages' ? 'dist-pages' : 'dist', target: 'es2022', assetsInlineLimit: 0 },
}))
