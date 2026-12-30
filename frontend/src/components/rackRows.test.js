/* Kompakt-Regal: jedes Fach seine eigene Zeile, ein hoher Druck bleibt ein Block. */
import { describe, it, expect } from 'vitest'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import RackBoard from './RackBoard'
import { plateBlocked } from './PlateTarget'

// Wie GET /api/rack-manager/ für ein Kompakt-Regal (Auszug)
const daten = () => ({
  num_racks: 1, slots_per_rack: 23, num_slots: 23, mixed: false, rack_type: 'compact', magazine_slot: 0,
  slot_height_mm: 16, magazine_counts: [0], covered: { '1-3': '1-5', '1-4': '1-5' },
  racks: [{ nr: 1, rack_type: 'compact', content: 'both', slots: 23, slot_height_mm: 16, magazine_slot: 0 }],
  slots: Object.fromEntries(Array.from({ length: 23 }, (_, i) => [`1-${i + 1}`,
    i + 1 === 5 ? { status: 'done', file_name: 'Vase.3mf', object_height_mm: 40 }
      : i + 1 === 7 ? { status: 'off' } : { status: 'free', empty_plate: i + 1 >= 20 }])),
})
const html = (props) => renderToStaticMarkup(createElement(RackBoard, { rackData: daten(), jobs: [], ...props }))
const namen = (h) => [...h.matchAll(/<button[^>]*aria-label="([^"]*)"/g)].map(m => m[1])

describe('RackBoard, Kompakt-Regal', () => {
  it('jedes Fach ist eine eigene Taste mit eigenem Namen', () => {
    const alle = namen(html({ onClear: () => {} }))
    for (let n = 1; n <= 23; n++) expect(alle.filter(a => a.startsWith(`Regal 1, Fach ${n}:`))).toHaveLength(1)
    expect(alle).toContain('Regal 1, Fach 7: Gesperrt')
    expect(alle).toContain('Regal 1, Fach 21: Leerplatte')
  })

  it('ein hoher Druck bleibt eine Gruppe über seine Fächer', () => {
    const h = html({ onClear: () => {} })
    const gruppe = h.slice(h.indexOf('aria-label="Regal 1, Fach 3–5: Fertig'), h.indexOf('aria-label="Regal 1, Fach 6'))
    expect(namen(gruppe).filter(a => a.startsWith('Regal'))).toEqual([3, 4, 5].map(n => `Regal 1, Fach ${n}: Fertig · Vase`))
  })

  it('„Entnommen“ steht direkt am fertigen Druck', () => {
    expect(html({ onClear: () => {} })).toContain('aria-label="Fach 1-5: Druck entnommen"')
    expect(html({})).not.toContain('Druck entnommen')
  })

  it('nennt das Zielfach der leeren Platte und hebt es hervor', () => {
    const d = { ...daten(), plates_open: 2, plate_target: '1-19' }
    const h = html({ onClear: () => {}, rackData: d })
    expect(h).toContain('Leere Platte hier einlegen: Regal 1, Fach 19')
    expect(namen(h)).toContain('Regal 1, Fach 19: Leer, Leere Platte hier einlegen')
    expect(h.match(/rack-target/g)).toHaveLength(1)
    // Solange der Farm-Status unbekannt ist, bleibt „Liegt drin“ gesperrt.
    expect(h).toMatch(/<button[^>]*disabled=""[^>]*>(?:(?!<\/button>).)*Liegt drin/s)
  })

  it('„Liegt drin“ nur, wenn der Arm sicher steht und es ein Ziel gibt', () => {
    expect([plateBlocked(false, '1-1'), plateBlocked(true, '1-1'), plateBlocked(null, '1-1'), plateBlocked(false, null)])
      .toEqual(['', 'moving', 'unknown', 'full'])
  })

  it('die reine Anzeige fasst weiter zusammen', () => {
    const h = html({})
    expect(h).toContain('Fach 8–19')
    expect(h).not.toContain('rack-row')
  })
})
