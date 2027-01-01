import { describe, it, expect } from 'vitest'
import { mixBody, mixProblems, mixRows, newRow, platePlan, resizeRows, withKind } from './rackMix'

const LIMITS = { slots_per_rack: [1, 40], slot_height_mm: [1, 500], compact_clearance_mm: [0, 60],
  compact_top_limit_mm: [1, 1000] }
const SAME = { num_racks: 3, slots_per_rack: 6, slot_height_mm: 50, magazine_slot: 7, rack_type: 'standard', slots: {} }

describe('rackMix', () => {
  it('fängt bei gleichen Regalen mit deren Werten an', () => {
    const rows = mixRows(SAME)
    expect(rows.map(r => [r.nr, r.kind, r.content, r.slots, r.magazine])).toEqual([1, 2, 3].map(n => [n, 'standard', 'both', 6, true]))
  })

  it('macht aus der Mischanlage genau den Stand, der gespeichert ist', () => {
    const mixed = { ...SAME, mixed: true, racks: [
      { nr: 1, rack_type: 'standard', content: 'both', slots: 6, slot_height_mm: 50, magazine_slot: 7 },
      { nr: 2, rack_type: 'standard', content: 'none', slots: 6, slot_height_mm: 50, magazine_slot: 7 },
      { nr: 3, rack_type: 'compact', content: 'empty', slots: 23, slot_height_mm: 16, magazine_slot: 0,
        compact_clearance_mm: 6, compact_top_open: false }] }
    const { body, errors } = mixBody(mixRows(mixed), LIMITS)
    expect(errors).toEqual({})
    expect(body).toEqual({ num_racks: 3, racks: {
      1: { rack_type: 'standard', content: 'both', slots_per_rack: 6, slot_height_mm: 50, magazine_slot: 7 },
      2: { rack_type: 'standard', content: 'none', slots_per_rack: 6, slot_height_mm: 50, magazine_slot: 7 },
      3: { rack_type: 'compact', content: 'empty', slots_per_rack: 23, slot_height_mm: 16,
           compact_clearance_mm: 6, compact_top_open: false, compact_top_limit_mm: null } } })
  })

  it('setzt bei neuer Bauart deren Maße und lässt den Inhalt', () => {
    const row = withKind({ ...newRow(3), content: 'empty', slots: 5 }, 'compact')
    expect(row).toMatchObject({ nr: 3, kind: 'compact', content: 'empty', slots: 23, height: 16, magazine: false })
    expect(withKind(row, 'compact')).toBe(row)
  })

  it('ein höher liegendes Magazin behält seine Nummer, mehr Fächer schieben es nach oben', () => {
    const [row] = mixRows({ ...SAME, num_racks: 1, magazine_slot: 9 })
    expect(mixBody([row], LIMITS).body.racks[1].magazine_slot).toBe(9)
    expect(mixBody([{ ...row, slots: 12 }], LIMITS).body.racks[1].magazine_slot).toBe(13)
    expect(mixBody([{ ...row, magazine: false }], LIMITS).body.racks[1].magazine_slot).toBe(0)
  })

  it('ein leeres oder unmögliches Feld ist ein Fehler, keine Null', () => {
    const rows = [newRow(1), { ...newRow(2), slots: '' }, { ...newRow(3), height: 900 }]
    expect(Object.keys(mixBody(rows, LIMITS).errors)).toEqual(['2', '3'])
  })

  it('meldet einen Aufbau ohne Ablage oder ohne leere Platten', () => {
    expect(mixProblems([{ ...newRow(1), content: 'prints' }, { ...newRow(2), content: 'empty' }])).toEqual([])
    expect(mixProblems([{ ...newRow(1), content: 'empty' }])).toHaveLength(1)
    expect(mixProblems([{ ...newRow(1), content: 'none' }])).toHaveLength(2)
  })

  it('fragt nur nach Platten, wenn sie einzeln im Kompakt-Regal liegen', () => {
    const ask = (...rows) => platePlan(rows, SAME).ask
    expect(ask(newRow(1))).toBe(false)
    expect(ask(newRow(1), { ...newRow(2, 'compact'), content: 'prints' })).toBe(false)
    expect(ask(newRow(1), newRow(2, 'compact'))).toBe(true)
  })

  it('zählt keine Platten aus Original-Regalen mit und verlangt für ein neues Kompakt-Regal die Zahl', () => {
    const data = { ...SAME, magazine_slot: 0, empty_plates: ['1-1', '1-2', '1-3'] }
    const rows = mixRows(data).map(r => (r.nr === 3 ? withKind(r, 'compact') : r))
    expect(platePlan(rows, data)).toEqual({ ask: true, known: 0, fresh: true, marks: [] })
  })

  it('ein bestehendes Kompakt-Regal behält seine eingetragene Zahl', () => {
    const data = { ...SAME, mixed: true, empty_plates: ['1-2', '3-4', '3-5'], racks: [
      { nr: 1, rack_type: 'standard', content: 'both', slots: 6, slot_height_mm: 50, magazine_slot: 0 },
      { nr: 2, rack_type: 'compact', content: 'prints', slots: 23, slot_height_mm: 16, magazine_slot: 0 },
      { nr: 3, rack_type: 'compact', content: 'empty', slots: 23, slot_height_mm: 16, magazine_slot: 0 }] }
    const rows = mixRows(data)
    expect(platePlan(rows, data)).toEqual({ ask: true, known: 2, fresh: false, marks: ['3-4', '3-5'] })
    expect(platePlan(rows.map(r => (r.nr === 2 ? { ...r, content: 'both' } : r)), data)).toEqual({ ask: true, known: 2, fresh: true, marks: ['3-4', '3-5'] })
  })

  it('mehr und weniger Regale lassen die vorhandenen stehen', () => {
    const rows = mixRows(SAME)
    expect(resizeRows(rows, 4).slice(0, 3)).toEqual(rows)
    expect(resizeRows(rows, 4)[3].nr).toBe(4)
    expect(resizeRows(rows, 2)).toEqual(rows.slice(0, 2))
  })
})
