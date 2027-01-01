import { test, expect } from '@playwright/test'
import { PAGES } from '../src/services/pages.js'
import { SETUP_DONE_KEY } from '../src/services/constants.js'

/* Jede Seite einmal öffnen. Rot bei: Absturz, JS-Fehler, abgelehnter Anfrage, Aufruf nach
   außen, seitlichem Überlauf. Nicht erreichbare Geräte (502/503) sind hier normal. */

const SIZES = {
  handy: { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true },
  ipad: { viewport: { width: 820, height: 1180 }, hasTouch: true, isMobile: true },
  breit: { viewport: { width: 2560, height: 1080 } },
}

/* Antworten ab 400, die zu den Testdaten gehören. Alles andere ist ein Fehler. */
const EXPECTED = {
  leer: ['400 GET /api/control/klipper/position'],       // kein Arm eingerichtet
  farm: [],
}

/* Warten, bis 1,3 s lang keine Abfrage lief (die Geräteliste fragt bei leerer Antwort im
   Sekundentakt nach), höchstens 8 s: Manche Seiten fragen ständig ab. */
const settle = async (page, api) => {
  const start = Date.now()
  api.last = start
  while ((api.open.size || Date.now() - api.last < 1300) && Date.now() - start < 8000) await page.waitForTimeout(100)
}

/* Seitlicher Überlauf: <main> rollt selbst, darum zählt seine Breite und nicht nur die der Seite.
   Was eine Karte mit overflow-hidden abschneidet, erkennt das nicht.
   Die Kopfleiste wird abgeschnitten statt gerollt, dort zählt jedes Element. */
const tooWide = () => {
  const main = document.querySelector('main')
  const describe = (el) => `${el.tagName.toLowerCase()} „${(el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 40)}“ ` +
    `bis ${Math.round(el.getBoundingClientRect().right)} px [${String(el.getAttribute('class')).slice(0, 80)}]`
  const beyond = (root, limit) => [...root.querySelectorAll('*')].filter(el =>
    el.checkVisibility() && el.getBoundingClientRect().width > 1 && el.getBoundingClientRect().right > limit + 1)
  const found = beyond(document.querySelector('header'), document.documentElement.clientWidth).slice(0, 2).map(el => `Kopfleiste: ${describe(el)}`)
  const extra = Math.max(main.scrollWidth - main.clientWidth, document.documentElement.scrollWidth - document.documentElement.clientWidth)
  if (extra > 1) {
    const edge = main.getBoundingClientRect().left + main.clientWidth
    found.push(`Inhalt ${extra} px breiter als die Seite`, ...beyond(main, edge).slice(0, 4).map(describe))
  }
  return found
}

for (const [size, use] of Object.entries(SIZES)) {
  test.describe(size, () => {
    test.use(use)
    for (const { id, path, title } of PAGES) {
      test(`${title} (${path})`, async ({ page, baseURL }, info) => {
        const problems = []
        const api = { open: new Set(), last: 0 }
        const done = (r) => { if (api.open.delete(r)) api.last = Date.now() }
        page.on('request', r => {
          if (!new URL(r.url()).pathname.startsWith('/api/') || r.url().includes('/camera/')) return   // Kamera: endloser Stream
          api.open.add(r)
          api.last = Date.now()
        })
        page.on('requestfinished', done)
        page.on('requestfailed', r => {
          done(r)
          const url = new URL(r.url())
          // Abgebrochen wird auch beim Verlassen einer Ansicht; alles andere heißt: Server weg.
          if (url.origin === baseURL && r.failure()?.errorText !== 'net::ERR_ABORTED') {
            problems.push(`Keine Antwort: ${url.pathname} (${r.failure()?.errorText})`)
          }
        })
        page.on('websocket', ws => {
          if (new URL(ws.url()).host !== new URL(baseURL).host) problems.push(`WebSocket nach außen: ${new URL(ws.url()).host}`)
        })
        await page.route(url => url.origin !== baseURL && url.protocol.startsWith('http'), route => {
          problems.push(`Aufruf nach außen: ${new URL(route.request().url()).origin}`)
          return route.abort()
        })
        page.on('pageerror', e => problems.push(`JS-Fehler: ${e.message}`))
        page.on('console', m => {
          // Fehlantworten nennt der Browser hier ohne Status; die prüft „response" genauer.
          if (m.type() === 'error' && !m.text().startsWith('Failed to load resource')) problems.push(`Konsole: ${m.text().slice(0, 300)}`)
        })
        const answers = []
        page.on('response', r => {
          const url = new URL(r.url())
          if (r.status() < 400 || url.origin !== baseURL) return
          answers.push((async () => {
            const broken = r.status() === 503 && (await r.text().catch(() => '')).includes('DATEI_UNLESBAR')
            if ([502, 503].includes(r.status()) && !broken) return
            const line = `${r.status()} ${r.request().method()} ${url.pathname}`
            if (!EXPECTED[info.project.name].includes(line)) problems.push(`Anfrage abgelehnt: ${line}`)
          })())
        })
        // Nur das Dashboard leitet ohne Gerät zum Setup um. Sonst nicht setzen: Mit dem Schlüssel
        // wartet die Geräteliste bei leerer Antwort mehrere Sekunden, bevor die Seite Daten zeigt.
        if (id === 'dashboard') await page.addInitScript(key => localStorage.setItem(key, '1'), SETUP_DONE_KEY)

        await page.goto(path)
        await expect(page.locator('main')).toBeVisible()
        await settle(page, api)
        await Promise.all(answers)
        expect.soft(new URL(page.url()).pathname, `${id} leitet um`).toBe(path)
        await expect.soft(page.getByText('Fehler auf dieser Seite')).toHaveCount(0)
        await expect.soft(page.getByText('Neue Version verfügbar')).toHaveCount(0)
        expect.soft((await page.locator('main').innerText()).trim().length, 'Seite ist leer').toBeGreaterThan(40)
        problems.push(...(await page.evaluate(tooWide)).map(x => `Überlauf: ${x}`))
        if (process.env.PRINTLOOM_UI_SHOTS) {
          await page.screenshot({ path: `${process.env.PRINTLOOM_UI_SHOTS}/${info.project.name}-${size}-${id}.png` })
        }
        expect([...new Set(problems)]).toEqual([])
      })
    }
  })
}
