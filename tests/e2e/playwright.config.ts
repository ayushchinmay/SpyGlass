import { defineConfig } from '../../frontend/node_modules/@playwright/test'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'

const binary = resolve(__dirname, '../../frontend/.playwright/browsers/chromium_headless_shell-1200/chrome-headless-shell-win64/chrome-headless-shell.exe')
const paired = process.env.SPYGLASS_UI_VERSION === '3.0'
const run = paired ? process.env.SPYGLASS_UI_RUN : ''
if (run && !/^[a-z0-9][a-z0-9_-]{0,39}$/i.test(run)) throw Error('Invalid SPYGLASS_UI_RUN')
export default defineConfig({
  testDir: '.',
  testMatch: 'detection-and-rewrite.spec.ts',
  outputDir: resolve(__dirname, paired ? '../../data/sg30' : '../../data/sg22', run || '', 'test-results'),
  projects: paired ? [320,390,768,1440].map(width => ({
    name: String(width), use: { viewport: { width, height: 950 } },
  })) : undefined,
  timeout: paired ? 1_200_000 : 480_000,
  workers: 1,
  retries: 0,
  reporter: 'list',
  use: {
    browserName: 'chromium',
    headless: true,
    viewport: { width: 1440, height: 950 },
    reducedMotion: 'reduce',
    screenshot: 'off', video: 'off', trace: 'off',
    actionTimeout: paired ? 60_000 : 6000,
    launchOptions: {
      executablePath: process.env.SPYGLASS_BROWSER || (existsSync(binary) ? binary : undefined),
      args: ['--disable-gpu', '--disable-background-networking', '--disable-sync'],
    },
  },
})
