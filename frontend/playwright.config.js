import { existsSync } from 'node:fs'
import { defineConfig } from '@playwright/test'

/* Oberflächen-Test: `npm run build`, dann `npm run test:ui`. Startet zwei eigene
   Printloom-Server mit Temp-Datenordner (e2e/serve.py), nie eine laufende Installation.
   Browser: das installierte Edge, es wird keiner geladen (anders: PRINTLOOM_UI_BROWSER=chrome). */
const venv = process.platform === 'win32' ? '../.venv-build/Scripts/python.exe' : '../.venv-build/bin/python'
const python = process.env.PRINTLOOM_UI_PYTHON || (existsSync(venv) ? venv : 'python')
const server = (port, kind) => ({
  command: `"${python}" -X utf8 e2e/serve.py ${port} ${kind}`,
  url: `http://127.0.0.1:${port}/api/health`,
  reuseExistingServer: false,      // belegter Port = Abbruch, nie gegen einen fremden Server testen
  timeout: 60_000,
})

const SIZES = {
  handy: { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true },
  ipad: { viewport: { width: 820, height: 1180 }, hasTouch: true, isMobile: true },
  breit: { viewport: { width: 2560, height: 1080 } },
}
const SERVERS = { leer: 8797, farm: 8798 }

export default defineConfig({
  testDir: 'e2e',
  testMatch: '*.e2e.js',           // nicht *.test.js/*.spec.js, die nimmt sonst vitest
  outputDir: 'node_modules/.cache/ui-test',
  workers: 2,
  timeout: 30_000,
  reporter: 'list',
  use: {
    channel: process.env.PRINTLOOM_UI_BROWSER || 'msedge',
    locale: 'de-DE',
    serviceWorkers: 'block',
    screenshot: 'only-on-failure',
  },
  projects: Object.entries(SERVERS).flatMap(([kind, port]) =>
    Object.entries(SIZES).map(([size, use]) => ({
      name: `${kind}-${size}`,
      use: { ...use, baseURL: `http://127.0.0.1:${port}` },
    }))),
  webServer: Object.entries(SERVERS).map(([kind, port]) => server(port, kind)),
})
