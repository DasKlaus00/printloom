import { test, expect } from '@playwright/test'
import { PAGES } from '../src/services/pages.js'
import { SETUP_DONE_KEY } from '../src/services/constants.js'

/* Jede Seite einmal öffnen. Rot bei: Absturz, JS-Fehler, Serverfehler 500, Aufruf nach
   außen, seitlichem Überlauf. Nicht erreichbare Geräte (502/503) sind hier normal. */

/* Seitlicher Überlauf: <main> rollt selbst, darum zählt seine Breite und nicht nur die der Seite.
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

for (const { id, path, title } of PAGES) {
  test(`${title} (${path})`, async ({ page, baseURL }, info) => {
    const problems = []
    await page.route(url => url.origin !== baseURL && url.protocol.startsWith('http'), route => {
      problems.push(`Aufruf nach außen: ${new URL(route.request().url()).origin}`)
      return route.abort()
    })
    page.on('pageerror', e => problems.push(`JS-Fehler: ${e.message}`))
    page.on('console', m => {
      // Fehlantworten nennt der Browser hier ohne Status; die prüft „response" genauer.
      if (m.type() === 'error' && !m.text().startsWith('Failed to load resource')) problems.push(`Konsole: ${m.text().slice(0, 300)}`)
    })
    page.on('response', r => {
      if (r.status() === 500) problems.push(`Serverfehler 500: ${new URL(r.url()).pathname}`)
    })
    await page.addInitScript(key => localStorage.setItem(key, '1'), SETUP_DONE_KEY)

    await page.goto(path)
    await expect(page.locator('main')).toBeVisible()
    await page.waitForTimeout(1500)           // Chunk, erste Abfragen und Einblendung
    expect(new URL(page.url()).pathname, `${id} leitet um`).toBe(path)
    await expect(page.getByText('Fehler auf dieser Seite')).toHaveCount(0)
    await expect(page.getByText('Neue Version verfügbar')).toHaveCount(0)
    expect((await page.locator('main').innerText()).trim().length, 'Seite ist leer').toBeGreaterThan(40)
    problems.push(...(await page.evaluate(tooWide)).map(x => `Überlauf: ${x}`))
    if (process.env.PRINTLOOM_UI_SHOTS) {
      await page.screenshot({ path: `${process.env.PRINTLOOM_UI_SHOTS}/${info.project.name}-${id}.png` })
    }
    expect([...new Set(problems)]).toEqual([])
  })
}
