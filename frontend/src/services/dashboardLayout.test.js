import { describe, it, expect } from 'vitest'
import {
  mergeLayout, mergeHomeLayouts, migrateLayout, acceptWidth, mergeChange, mergeVisible,
  shouldPersist, DEFAULT_LAYOUT, HOME_LAYOUTS, GRID_VERSION,
  FARM_LAYOUTS, FARM_COLS, FARM_BREAKPOINTS, migrateFarmLayout, breakpointFor, sanitizeLayout,
  PANELS, STANDARD_LAYOUTS, IPAD_LAYOUTS, IPAD_BREAKPOINTS, IPAD_HIDDEN,
  viewState, pickView, hasOwnLayout, savePayload, resetPayload, applyPayload,
} from './dashboardLayout'

describe('Raster-Layouts', () => {
  it('Version 1 (ohne grid_v) wird ×2 gehoben', () => {
    // So stand es bis v1.0.x in dashboard_layout.json
    const v1 = { layout: [{ i: 'queue', x: 3, y: 0, w: 6, h: 23, moved: false, static: false }], hidden: [] }
    const q = mergeLayout(migrateLayout(v1.layout, v1.grid_v)).find(l => l.i === 'queue')
    expect(q).toMatchObject({ x: 6, w: 12, h: 46 })
  })

  it('Version 2 bleibt, fehlende Panels kommen aus dem Standard', () => {
    // Form, wie system.py sie schreibt
    const v2 = { layout: [{ i: 'queue', x: 6, y: 0, w: 12, h: 40 }], layouts: {}, hidden: [], grid_v: GRID_VERSION }
    const out = mergeLayout(migrateLayout(v2.layout, v2.grid_v))
    expect(out.map(l => l.i)).toEqual(DEFAULT_LAYOUT.map(l => l.i))
    expect(out.find(l => l.i === 'queue').h).toBe(40)
  })

  it('kaputte Werte werden zum Standard bzw. geklemmt, Unbekanntes fällt weg', () => {
    const out = mergeLayout([
      { i: 'camera', x: 0, y: 0, w: null, h: 'abc' },
      { i: 'rack', x: 20, y: 0, w: 10, h: 2 },        // ragt über 24 Spalten, zu niedrig
      { i: 'gibtsnicht', x: 0, y: 0, w: 4, h: 4 },
    ])
    const cam = out.find(l => l.i === 'camera')
    expect(cam).toMatchObject({ w: 6, h: 30 })
    const rack = out.find(l => l.i === 'rack')
    expect(rack.x + rack.w).toBeLessThanOrEqual(24)
    expect(rack.h).toBe(10)                              // minH
    expect(out.some(l => l.i === 'gibtsnicht')).toBe(false)
  })

  it('Startseite je Breite', () => {
    const out = mergeHomeLayouts({ lg: [{ i: 'queue', x: 18, y: 0, w: 99, h: 22 }] })
    const q = out.lg.find(l => l.i === 'queue')
    expect(q.w).toBeLessThanOrEqual(24)
    expect(q.x + q.w).toBeLessThanOrEqual(24)          // nie über den rechten Rand
    expect(out.xs).toEqual(HOME_LAYOUTS.xs)
  })

  it('Breite 0 (versteckte Seite) wird nicht übernommen', () => {
    expect(acceptWidth(1280, 0)).toBe(1280)
    expect(acceptWidth(1280, Number.NaN)).toBe(1280)
    expect(acceptWidth(1280, 900)).toBe(900)
  })

  it('ausgeblendete Panels behalten ihre Position', () => {
    const prev = [{ i: 'a', x: 0 }, { i: 'b', x: 5 }]
    expect(mergeVisible(prev, [{ i: 'a', x: 2 }])).toEqual([{ i: 'a', x: 2 }, { i: 'b', x: 5 }])
    expect(mergeChange({ lg: prev }, { lg: [{ i: 'b', x: 9 }] }).lg[1].x).toBe(9)
  })

  it('gespeichert wird nur im Bearbeiten-Modus nach dem Laden', () => {
    expect(shouldPersist({ editing: false, loaded: true })).toBe(false)
    expect(shouldPersist({ editing: true, loaded: false })).toBe(false)
    expect(shouldPersist({ editing: true, loaded: true })).toBe(true)
  })
})


describe('Auto Farm je Breite', () => {
  it('Rasterbreite → Fassung', () => {
    expect(breakpointFor(351, FARM_BREAKPOINTS)).toBe('xs')
    expect(FARM_COLS.xs).toBe(1)
    expect(breakpointFor(766, FARM_BREAKPOINTS)).toBe('md')
    expect(breakpointFor(1108, FARM_BREAKPOINTS)).toBe('lg')   // Laptop 1366 mit offener Leiste
    expect(breakpointFor(1662, FARM_BREAKPOINTS)).toBe('xl')
  })
  it('altes EINES Layout gilt für xl und lg, md/xs Standard', () => {
    const v1 = { layout: [{ i: 'queue', x: 3, y: 0, w: 6, h: 23 }], hidden: [] }          // 12 Spalten
    const out = migrateFarmLayout(v1)
    expect(out.xl.find(l => l.i === 'queue')).toMatchObject({ x: 6, w: 12, h: 46 })
    expect(out.lg).toEqual(out.xl)
    expect(out.md).toEqual(FARM_LAYOUTS.md)
    expect(out.xs).toEqual(FARM_LAYOUTS.xs)
    const v2 = { layout: [{ i: 'rack', x: 18, y: 6, w: 6, h: 30 }], grid_v: 2 }
    expect(migrateFarmLayout(v2).lg.find(l => l.i === 'rack').h).toBe(30)
  })
  it('Version 3 nimmt die Fassungen', () => {
    const v3 = { layouts: { md: [{ i: 'queue', x: 0, y: 0, w: 12, h: 50 }] }, layout: [], grid_v: 3 }
    expect(migrateFarmLayout(v3).md.find(l => l.i === 'queue').h).toBe(50)
  })
  it('jeder Standard übersteht die Bereinigung unverändert', () => {
    for (const bp of Object.keys(FARM_LAYOUTS)) {
      expect(sanitizeLayout(FARM_LAYOUTS[bp], FARM_LAYOUTS[bp], FARM_COLS[bp])).toEqual(FARM_LAYOUTS[bp])
    }
  })
})

/* Form, wie system.py sie bis v1.1.106 geschrieben hat: vier Breiten, `layout` = lg. */
const altEigen = () => {
  const layouts = {}
  for (const bp of Object.keys(FARM_LAYOUTS)) {
    layouts[bp] = FARM_LAYOUTS[bp].map(({ i, x, y, w, h }) => ({ i, x, y, w, h }))
  }
  // Kamera und Regal getauscht, wie selbst gezogen
  layouts.xl = layouts.xl.map(l => (l.i === 'camera' ? { ...l, x: 18, y: 0, h: 24 }
    : l.i === 'rack' ? { ...l, x: 0, y: 0, h: 30 } : l.i === 'step' ? { ...l, y: 24 } : l))
  return { layout: layouts.lg, layouts, hidden: ['phases'], grid_v: 3 }
}
const places = (list, ids) => Object.fromEntries(list.filter(l => !ids || ids.includes(l.i))
  .map(l => [l.i, [l.x, l.y, l.w, l.h]]))
const overlaps = (list) => list.flatMap((a, n) => list.slice(n + 1)
  .filter(b => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h)
  .map(b => `${a.i}/${b.i}`))

describe('Fertige Anordnungen', () => {
  for (const [name, set] of [['Standard', STANDARD_LAYOUTS], ['iPad', IPAD_LAYOUTS]]) {
    for (const bp of Object.keys(set)) {
      it(`${name} ${bp}: alle Panels, nichts überdeckt, nichts über den Rand, keine Lücke`, () => {
        const list = set[bp]
        expect(list.map(l => l.i)).toEqual(PANELS.map(p => p.id))
        expect(overlaps(list)).toEqual([])
        expect(list.filter(l => l.x < 0 || l.x + l.w > FARM_COLS[bp])).toEqual([])
        expect(sanitizeLayout(list, list, FARM_COLS[bp])).toEqual(list)
        // Das Raster rückt nach oben: Eine Lücke würde es selbst anders legen.
        const floating = list.filter(a => a.y > 0 && !list.some(b => b.y + b.h === a.y
          && b.x < a.x + a.w && a.x < b.x + b.w))
        expect(floating.map(l => l.i)).toEqual([])
      })
    }
  }
  it('16:9: Kamera, Regal und Warteschlange nebeneinander; 21:9: vierte Spalte', () => {
    const xl = places(STANDARD_LAYOUTS.xl)
    expect([xl.camera[0], xl.rack[0], xl.queue[0]]).toEqual([0, 7, 15])
    expect(xl.camera[1] + xl.rack[1]).toBe(0)
    // 1920, 2560x1080 und 3440 ohne Breitengrenze (Fenster minus Menü und Rand)
    expect(breakpointFor(1640, FARM_BREAKPOINTS)).toBe('xl')
    expect(breakpointFor(2280, FARM_BREAKPOINTS)).toBe('uw')
    expect(breakpointFor(3160, FARM_BREAKPOINTS)).toBe('uw')
    expect(new Set(STANDARD_LAYOUTS.uw.map(l => l.x))).toEqual(new Set([0, 6, 12, 18]))
  })
  it('iPad: quer und hochkant zwei Spalten, Regal links und groß', () => {
    for (const width of [520, 700, 880, 1040, 1230]) {
      const bp = breakpointFor(width, IPAD_BREAKPOINTS)
      const p = places(IPAD_LAYOUTS[bp])
      expect(p.rack[0]).toBe(0)
      expect(p.step[0]).toBeGreaterThanOrEqual(p.rack[2])
      expect(p.queue[0]).toBe(p.step[0])
    }
  })
})

describe('Ansichten', () => {
  it('eine alte eigene Anordnung bleibt genau stehen und ist vorgewählt', () => {
    const data = altEigen()
    expect(hasOwnLayout(data)).toBe(true)
    expect(pickView(null, data)).toBe('custom')
    const { layouts, hidden } = viewState(data, 'custom')
    expect(hidden).toEqual(['phases'])
    // Drucker-Balken wie bisher oben, darunter alles unverändert
    expect(places(layouts.xl).printers).toEqual([0, 0, 24, 5])
    for (const l of data.layouts.xl) expect(places(layouts.xl)[l.i]).toEqual([l.x, l.y + 5, l.w, l.h])
    // Breiter Schirm: bisher galt dort die xl-Anordnung
    expect(layouts.uw).toEqual(layouts.xl)
    for (const bp of Object.keys(layouts)) expect(overlaps(layouts[bp])).toEqual([])
  })
  it('auch das eine alte Layout (Raster-Version 1) gilt als eigenes', () => {
    const v1 = { layout: [{ i: 'queue', x: 3, y: 0, w: 6, h: 23 }], hidden: [] }
    expect(pickView(null, v1)).toBe('custom')
    expect(places(viewState(v1, 'custom').layouts.xl).queue).toEqual([6, 5, 12, 46])
  })
  it('nichts oder nur der gespeicherte alte Standard: „Standard“', () => {
    const reset = { layouts: FARM_LAYOUTS, layout: FARM_LAYOUTS.lg, hidden: [], grid_v: 3 }
    for (const data of [{}, reset, null]) {
      expect(pickView(null, data)).toBe('standard')
      expect(viewState(data, 'custom').layouts).toEqual(STANDARD_LAYOUTS)
    }
  })
  it('die Wahl des Geräts geht vor, Unsinn nicht', () => {
    expect(pickView('ipad', altEigen())).toBe('ipad')
    expect(pickView('standard', altEigen())).toBe('standard')
    expect(pickView('quatsch', {})).toBe('standard')
  })
  it('je Ansicht getrennt: iPad speichern lässt „Eigene“ stehen und umgekehrt', () => {
    let data = altEigen()
    const before = viewState(data, 'custom')
    const ipad = viewState(data, 'ipad')
    expect(ipad.hidden).toEqual(IPAD_HIDDEN)
    const payload = savePayload('ipad', ipad.layouts, ['camera'])
    expect(Object.keys(payload)).toEqual(['views'])       // nur der eigene Teil geht zum Server
    data = applyPayload(data, payload)
    expect(viewState(data, 'custom')).toEqual(before)
    expect(viewState(data, 'ipad').hidden).toEqual(['camera'])

    const custom = savePayload('custom', before.layouts, ['queue'])
    expect(custom.views).toBeUndefined()
    data = applyPayload(data, custom)
    expect(viewState(data, 'ipad').hidden).toEqual(['camera'])
    expect(viewState(data, 'custom').layouts).toEqual(before.layouts)   // zweimal lesen = gleich
  })
  it('„↺ Standard“ setzt nur die gewählte Ansicht zurück', () => {
    let data = applyPayload(altEigen(), savePayload('ipad', IPAD_LAYOUTS, ['rack']))
    data = applyPayload(data, resetPayload('custom'))
    expect(viewState(data, 'custom').layouts).toEqual(STANDARD_LAYOUTS)
    expect(viewState(data, 'ipad').hidden).toEqual(['rack'])
    data = applyPayload(applyPayload(altEigen(), savePayload('ipad', IPAD_LAYOUTS, ['rack'])), resetPayload('ipad'))
    expect(viewState(data, 'ipad').hidden).toEqual(IPAD_HIDDEN)
    expect(viewState(data, 'custom').hidden).toEqual(['phases'])
    expect(savePayload('standard', STANDARD_LAYOUTS, [])).toBeNull()
    expect(resetPayload('standard')).toBeNull()
  })
  it('ein später dazugekommenes Panel hängt unten, der Rest bleibt', () => {
    const layouts = { xl: STANDARD_LAYOUTS.xl.filter(l => l.i !== 'activity') }
    const out = viewState({ layouts, hidden: ['x'], grid_v: 3 }, 'custom').layouts.xl
    expect(places(out, layouts.xl.map(l => l.i))).toEqual(places(layouts.xl))
    expect(places(out).activity[1]).toBe(Math.max(...layouts.xl.map(l => l.y + l.h)))
  })
})

describe('Panel „Zu tun“', () => {
  it('liegt in jeder fertigen Anordnung direkt unter „Aktueller Schritt“, die Warteschlange darunter', () => {
    for (const layouts of [STANDARD_LAYOUTS, IPAD_LAYOUTS]) {
      for (const items of Object.values(layouts)) {
        const by = Object.fromEntries(items.map(l => [l.i, l]))
        expect([by.todo.x, by.todo.y]).toEqual([by.step.x, by.step.y + by.step.h])
        if (by.queue.x === by.todo.x) expect(by.queue.y).toBeGreaterThanOrEqual(by.todo.y + by.todo.h)
      }
    }
  })
  it('eine gespeicherte Anordnung bekommt es unten dazu und bleibt sonst stehen', () => {
    const saved = Object.fromEntries(Object.entries(STANDARD_LAYOUTS)
      .map(([bp, items]) => [bp, items.filter(l => l.i !== 'todo')]))
    const data = { layouts: saved, hidden: [], grid_v: 3 }
    const xl = viewState(data, 'custom').layouts.xl
    for (const l of saved.xl) expect(xl.find(x => x.i === l.i)).toMatchObject({ x: l.x, y: l.y, w: l.w, h: l.h })
    expect(xl.find(x => x.i === 'todo').y).toBe(Math.max(...saved.xl.map(l => l.y + l.h)))
  })
})
