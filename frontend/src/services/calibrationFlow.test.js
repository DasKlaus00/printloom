import { describe, it, expect } from 'vitest'
import { FLOW, farSlot, farmOps, nextStep, signed, stagesOf, stepPoint } from './calibrationFlow'

// Antwortform von GET /control/ottoeject/calibration
const point = (at) => ({ pos: { x: 1, y: 2, z: 3 }, calibrated: at ? { at } : null })
const data = (over = {}) => ({
  compact: true, slots: 23, magazine_slot: 0, pitch: 16, pitch_calibrated: null,
  racks: [{ nr: 1, slot: 1, calibrated: { at: 'x', slot: 1 } }, { nr: 2, slot: 1, calibrated: null }],
  path: { on: true, entry: null, values: {}, calibrated: { grab_in: { at: 'x' } },
          steps: { grab: [{ id: 'travel', x: 1, y: 280, z: null }], store: [{ id: 'carry', x: 1, y: 25, z: 9 }] } },
  printers: [{ id: 'printer-1', enclosed: true, door: true, use: { eject: true },
               points: { eject: point('x'), load: point(), move: point(), door_open: point(), door_close: point() } }],
  use: { grab: true, store: true }, ...over,
})

describe('Kalibrierung: Reihenfolge und Stand', () => {
  it('Kompakt-Regal: alle Stufen, mit Fortschritt', () => {
    const s = stagesOf(data())
    expect(s.map(x => x.id)).toEqual(['racks', 'grab', 'store', 'printer', 'door', 'test', 'fine'])
    expect(s.map(x => `${x.done}/${x.total}`)).toEqual(['1/3', '1/2', '0/4', '1/2', '0/2', '0/0', '0/0'])
  })
  it('Original-Regal und offener Drucker: keine Stufen, die es dort nicht gibt', () => {
    const d = data({ compact: false, path: undefined })
    d.printers[0].enclosed = false
    expect(stagesOf(d).map(x => x.id)).toEqual(['racks', 'printer', 'test', 'fine'])
  })
  it('ohne Daten leer', () => { expect(stagesOf(null)).toEqual([]) })
  it('Ablegen folgt der beschriebenen Reihenfolge', () => {
    expect(FLOW.store.map(s => s.id)).toEqual(['carry', 'entry', 'level', 'push', 'release', 'leave'])
    expect(FLOW.grab.map(s => s.id)).toEqual(['travel', 'height', 'front', 'in', 'lift', 'out'])
    expect(nextStep('store', 0)).toBe(1)
    expect(nextStep('store', 5)).toBe(5)
  })
  it('ein nicht eingemessener Punkt ist null, nicht 0', () => {
    expect(stepPoint(data(), 'store', 'entry')).toBeNull()
    expect(stepPoint(data(), 'store', 'carry').z).toBe(9)
  })
  it('Fachabstand am weitesten entfernten Fach', () => {
    expect(farSlot(data(), 1)).toBe(23)
    expect(farSlot(data({ racks: [{ nr: 1, slot: 20 }] }), 1)).toBe(1)
  })
  it('Farm-Schalter: Kompakt-Regal fährt immer mit den Werten, der Rest ist wählbar', () => {
    expect(farmOps(data()).map(o => o.op)).toEqual(['open_door', 'close_door', 'move_to_printer', 'eject', 'place'])
    expect(farmOps(data({ compact: false, magazine_slot: 7 })).map(o => o.op).slice(0, 3)).toEqual(['grab', 'grab_magazine', 'store'])
    expect(farmOps(data()).find(o => o.op === 'eject').on).toBe(true)
  })
  it('Vorzeichen', () => { expect([signed(0.4), signed(-0.4), signed(0)]).toEqual(['+0.4', '−0.4', '0']) })
})
