import { describe, it, expect } from 'vitest'
import { fmtSec } from './format'
import {
  FARM_LAYOUTS, FARM_COLS, DEFAULT_LAYOUT, STANDARD_LAYOUTS, IPAD_LAYOUTS, viewState,
} from './dashboardLayout'

describe('Schrittdauer', () => {
  it('Sekunden lesbar, erst runden, dann teilen', () => {
    expect(fmtSec(0)).toBe('0 s')
    expect(fmtSec(8.4)).toBe('8 s')
    expect(fmtSec(59.7)).toBe('1:00 min')
    expect(fmtSec(83)).toBe('1:23 min')
    expect(fmtSec(3725)).toBe('1 h 2 min')
    expect(fmtSec(null)).toBe('—')
  })

  it('das neue Panel steht in jeder fertigen Anordnung ganz unten', () => {
    for (const layouts of [STANDARD_LAYOUTS, IPAD_LAYOUTS]) {
      for (const [bp, items] of Object.entries(layouts)) {
        const others = items.filter(l => l.i !== 'times')
        expect(items.find(l => l.i === 'times'), bp).toMatchObject({
          x: 0, w: FARM_COLS[bp], y: Math.max(...others.map(l => l.y + l.h)),
        })
      }
    }
  })

  it('gespeicherte Anordnung bleibt, das neue Panel kommt darunter', () => {
    // Form wie bis v1.1.106 gespeichert: die sechs Panels, groß gezogen
    const old = DEFAULT_LAYOUT.map(l => (l.i === 'queue' ? { ...l, h: 90 } : { ...l }))
    const xs = FARM_LAYOUTS.xs.map(l => ({ ...l, h: 60, y: l.y * 3 }))
    for (const data of [{ layouts: { xl: old, lg: old, xs }, grid_v: 3 }, { layout: old, grid_v: 2 }]) {
      const { layouts } = viewState(data, 'custom')
      for (const bp of data.layouts ? ['xl', 'lg', 'xs'] : ['xl', 'lg']) {
        const items = layouts[bp]
        const shift = items.find(l => l.i === 'printers').h      // der Drucker-Balken kommt nach oben
        for (const l of bp === 'xs' ? xs : old) {
          expect(items.find(x => x.i === l.i)).toMatchObject({ x: l.x, y: l.y + shift, w: l.w, h: l.h })
        }
        const above = items.filter(l => l.i !== 'times').map(l => l.y + l.h)
        expect(items.find(l => l.i === 'times').y).toBeGreaterThanOrEqual(Math.max(...above))
      }
    }
  })
})
