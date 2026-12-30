import { defineConfig } from '../../frontend/node_modules/@playwright/test'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'

const binary = resolve(__dirname, '../../frontend/.playwright/browsers/chromium_headless_shell-1200/chrome-headless-shell-win64/chrome-headless-shell.exe')
export default defineConfig({
  testDir: '.',
  testMatch: 'detection-and-rewrite.spec.ts',
  outputDir: resolve(__dirname, '../../data/sg22/test-results'),
  timeout: 480_000,
  workers: 1,
  retries: 0,
  reporter: 'list',
  use: {
    browserName: 'chromium',
    headless: true,
    viewport: { width: 1440, height: 950 },
    reducedMotion: 'reduce',
    screenshot: 'off', video: 'off', trace: 'off',
    actionTimeout: 6000,
    launchOptions: {
      executablePath: process.env.SPYGLASS_BROWSER || (existsSync(binary) ? binary : undefined),
      args: ['--disable-gpu', '--disable-background-networking', '--disable-sync'],
    },
  },
})
