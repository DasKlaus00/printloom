import { describe, it, expect } from 'vitest'
import { fmtSec } from './format'
import {
  FARM_LAYOUTS, FARM_COLS, DEFAULT_LAYOUT, PANELS, migrateFarmLayout, mergeFarmLayouts,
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

  it('das neue Panel steht in jeder Fassung', () => {
    expect(PANELS.some(p => p.id === 'times')).toBe(true)
    for (const bp of Object.keys(FARM_LAYOUTS)) expect(FARM_LAYOUTS[bp].some(l => l.i === 'times')).toBe(true)
  })

  it('gespeicherte Anordnung bleibt, das neue Panel kommt darunter', () => {
    // Form wie bis v1.1.106 gespeichert: die sechs Panels, groß gezogen
    const old = DEFAULT_LAYOUT.filter(l => l.i !== 'times').map(l => (l.i === 'queue' ? { ...l, h: 90 } : { ...l }))
    for (const out of [mergeFarmLayouts({ xl: old, lg: old }),
      migrateFarmLayout({ layouts: { xl: old, lg: old }, grid_v: 3 }),
      migrateFarmLayout({ layout: old, grid_v: 2 })]) {
      for (const bp of ['xl', 'lg']) {
        for (const l of old) expect(out[bp].find(x => x.i === l.i)).toMatchObject({ x: l.x, y: l.y, w: l.w, h: l.h })
        expect(out[bp].find(x => x.i === 'times').y).toBeGreaterThanOrEqual(90)
      }
    }
  })

  it('auch am Handy unter allem, was schon da ist', () => {
    const xs = FARM_LAYOUTS.xs.filter(l => l.i !== 'times').map(l => ({ ...l, h: 60, y: l.y * 3 }))
    const out = mergeFarmLayouts({ xs }).xs
    const bottom = Math.max(...out.filter(l => l.i !== 'times').map(l => l.y + l.h))
    expect(out.find(l => l.i === 'times')).toMatchObject({ y: bottom, w: FARM_COLS.xs })
  })
})
