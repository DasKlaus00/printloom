/* Panels, die erst nach dem Laden dazukommen, und Rollbalken in den Panels. */
import { describe, it, expect } from 'vitest'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createElement } from 'react'
import GridLayout from 'react-grid-layout'
import { onlyShown, IPAD_LAYOUTS, FARM_COLS } from './dashboardLayout'

const src = (p) => fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', p), 'utf8')

/* Die echte Rechnung von react-grid-layout: erst ohne das Panel „Drucker“, dann mit. */
function drucker(layoutFor) {
  const children = (ids) => ids.map(id => createElement('div', { key: id }))
  const props = (ids) => ({ layout: layoutFor(ids), children: children(ids), cols: FARM_COLS.lg,
    compactType: 'vertical', allowOverlap: false })
  const first = ['rack', 'step', 'todo', 'queue']
  let state = GridLayout.getDerivedStateFromProps(props(first), { activeDrag: null, compactType: 'vertical' })
  state = { ...state, ...GridLayout.getDerivedStateFromProps(props([...first, 'printers']), state) }
  const { w, h } = state.layout.find(l => l.i === 'printers')
  return { w, h }
}

describe('Spät geladene Panels', () => {
  const { w, h } = IPAD_LAYOUTS.lg.find(l => l.i === 'printers')

  it('mit der ganzen Anordnung bekäme es nur 1×1: der leere Mini-Kasten', () => {
    expect(drucker(() => IPAD_LAYOUTS.lg)).toEqual({ w: 1, h: 1 })
  })
  it('mit der Anordnung der gezeigten Panels behält es seine Größe', () => {
    expect(drucker(ids => onlyShown(IPAD_LAYOUTS, ids).lg)).toEqual({ w, h })
  })
  it('das Raster benutzt genau das', () => {
    expect(src('components/DashboardGrid.jsx')).toContain('layouts={onlyShown(layouts, ids)}')
  })
  it('die gespeicherte Anordnung bleibt dabei unverändert', () => {
    const before = JSON.stringify(IPAD_LAYOUTS)
    onlyShown(IPAD_LAYOUTS, ['rack'])
    expect(JSON.stringify(IPAD_LAYOUTS)).toBe(before)
  })
})

describe('Rollbalken und Breite', () => {
  it('im Panel rollt nur das Panel, nicht noch einmal das Regal', () => {
    expect(src('index.css')).toMatch(/\.panel-fill \.rack-scroll \{ max-height: none; \}/)
  })
  it('die Reiter der Regal-Seite rollen in sich, die Seite wird nicht breiter', () => {
    expect(src('pages/RackManager.jsx')).toContain('className="roll"')
    expect(src('index.css')).toMatch(/\.segmented\.roll \{ max-width: 100%; overflow-x: auto;/)
  })
})
