import { describe, it, expect } from 'vitest'
import { compactRacks, FLOW, farSlot, farmOps, fixJump, nextStep, pitchGroups, quickStops, rackSlots, realRacks,
         signed, stagesOf, stepPoint } from './calibrationFlow'
import { askSection, takeSection } from './pageTarget'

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
  it('Schnelltest: erstes, letztes Fach und Magazin, geschätzte und fehlende Regale nicht', () => {
    const d = data({ mixed: true, compact: false, racks: [
      { nr: 1, content: 'both', compact: false, slots: 6, magazine_slot: 7 },
      { nr: 2, content: 'none', slots: 6 },
      { nr: 3, content: 'empty', compact: true, slots: 23, magazine_slot: 0 },
      { nr: 4, content: 'both', compact: true, slots: 23, estimated: true }] })
    expect(quickStops(d, 'printer-1').map(s => s.key === 'move' ? 'drucker' : `${s.rack}-${s.slot}`))
      .toEqual(['1-1', '1-6', '1-7', '3-1', '3-23', 'drucker'])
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

describe('Kalibrierung: verschieden gebaute Regale', () => {
  const mixed = (over = {}) => data({
    mixed: true, compact: false, slots: 6, magazine_slot: 7, use: { grab: false, grab_magazine: true, store: true },
    racks: [
      { nr: 1, slot: 1, content: 'both', compact: false, slots: 6, magazine_slot: 7, pitch: 55, calibrated: { at: 'x' }, pitch_calibrated: null },
      { nr: 2, slot: 1, content: 'none', compact: false, slots: 6, magazine_slot: 7, pitch: 55, calibrated: null, pitch_calibrated: null },
      { nr: 3, slot: 1, content: 'empty', compact: true, slots: 23, magazine_slot: 0, pitch: 16, calibrated: null, pitch_calibrated: null },
    ], ...over })
  it('ein Platz ohne Regal zählt nirgends mit', () => {
    expect(realRacks(mixed()).map(r => r.nr)).toEqual([1, 3])
    expect(stagesOf(mixed())[0]).toMatchObject({ id: 'racks', done: 1, total: 4 })
  })
  it('Nehmen und Ablegen gehören zum Kompakt-Regal, auch wenn Regal 1 ein Original ist', () => {
    expect(compactRacks(mixed()).map(r => r.nr)).toEqual([3])
    expect(stagesOf(mixed()).map(s => s.id).slice(0, 4)).toEqual(['racks', 'grab', 'store', 'printer'])
  })
  it('der Fachabstand wird je Bauart gemessen', () => {
    expect(pitchGroups(mixed())).toEqual([
      { racks: [1], nr: 1, pitch: 55, done: false }, { racks: [3], nr: null, pitch: 16, done: false }])
    expect(pitchGroups(data())).toEqual([{ racks: null, nr: 1, pitch: 16, done: false }])
  })
  it('Fächer und weitestes Fach gelten je Regal', () => {
    expect(rackSlots(mixed(), 3)).toEqual({ slots: 23, magazine: 0, compact: true })
    expect([farSlot(mixed(), 1), farSlot(mixed(), 3)]).toEqual([6, 23])
  })
  it('die Farm-Schalter für Original-Regale bleiben erreichbar', () => {
    expect(farmOps(mixed()).map(o => o.op).slice(0, 3)).toEqual(['grab', 'grab_magazine', 'store'])
  })
})

describe('Kalibrierung: Sprung von einer roten Meldung', () => {
  // `target` wie von geometry_fix
  const target = (over) => ({ page: 'kalibrierung', stage: 'fine', row: 'rack', rack: 2, slot: 4, printer: null, ...over })

  it('setzt Stufe, Zeile, Regal und Fach', () => {
    expect(fixJump(data(), target())).toEqual({ page: 'kalibrierung', stage: 'fine', row: 'rack', open: '', rack: 2, slot: 4 })
  })
  it('Drucker-Punkt: Drucker und Zeile, die Regal-Auswahl bleibt', () => {
    expect(fixJump(data(), target({ row: 'load', rack: null, slot: null, printer: 'printer-1' })))
      .toEqual({ page: 'kalibrierung', stage: 'fine', row: 'load', open: '', printer: 'printer-1' })
  })
  it('Fachabstand neu messen: der Punkt der passenden Bauart ist offen', () => {
    const d = data({ mixed: true, racks: [{ nr: 1, compact: false, pitch: 50 }, { nr: 2, compact: true, pitch: 16 }] })
    expect(fixJump(d, target({ stage: 'racks', row: 'pitch', slot: null })).open).toBe('pitch:1')
  })
  it('eigener G-code und Greifer-Werte: Drucker-Tab mit Abschnitt', () => {
    expect(fixJump(data(), { page: 'drucker', section: 'printer-1' })).toEqual({ page: 'drucker', section: 'printer-1' })
    expect(fixJump(data(), { page: 'setup' })).toEqual({ page: 'setup', section: null })
  })
  it('ohne Ziel kein Sprung', () => { expect(fixJump(data(), null)).toBeNull() })
  it('das Ziel im Drucker-Tab wartet, bis die Seite es abholt, genau einmal', () => {
    askSection('common')
    expect(takeSection()).toBe('common')
    expect(takeSection()).toBeNull()
  })
})
