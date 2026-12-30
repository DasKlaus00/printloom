/* „Rückgängig“ muss überall sichtbar sein, wo „Entnommen“ angeboten wird, auch auf der
   Fehlerkarte ohne bedienbares Regal. Deshalb steht die Liste einmal in App.jsx. */
import { describe, it, expect, vi } from 'vitest'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

vi.mock('../services/taken', async (original) => ({
  ...await original(),
  takenList: () => OPEN,
}))
const OPEN = [{ slot: '1-5', token: 'abc', until: Date.now() + 10000 }]

const { TakenUndoList } = await import('./Taken')

const src = join(__dirname, '..')
const uses = readdirSync(src, { recursive: true })
  .filter(f => /\.jsx$/.test(f))
  .flatMap(f => (readFileSync(join(src, f), 'utf8').match(/<TakenUndoList\b/g) || []).map(() => String(f)))

describe('Rückgängig nach „Entnommen“', () => {
  it('die Liste ist genau einmal eingebaut, in App.jsx', () => {
    expect(uses).toEqual(['App.jsx'])
  })

  it('zeigt die offene Entnahme mit Fach und Knopf', () => {
    const html = renderToStaticMarkup(createElement(TakenUndoList))
    expect(html).toContain('1-5')
    expect(html).toContain('<button')
  })
})
