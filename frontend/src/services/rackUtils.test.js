import { describe, it, expect } from 'vitest'
import { parseSlotKey, rackOf, racksOf } from './rackUtils'

describe('parseSlotKey', () => {
  it('parses rack-slot', () => expect(parseSlotKey('2-3')).toEqual([2, 3]))
  it('treats single number as rack 1', () => expect(parseSlotKey('5')).toEqual([1, 5]))
})

describe('racksOf', () => {
  const gleich = { num_racks: 2, slots_per_rack: 6, slot_height_mm: 50, magazine_slot: 7, magazine_counts: [4, 0], slots: {} }
  it('lauter gleiche Regale: die gemeinsamen Werte', () => {
    expect(rackOf(gleich, 2)).toBe(gleich)
    expect(racksOf(gleich).map(r => [r.nr, r.slots, r.magazine, r.marks, r.compact])).toEqual([
      [1, 6, 4, false, false], [2, 6, 0, false, false]])
    expect(racksOf({ ...gleich, magazine_slot: 0 }).map(r => [r.magazine, r.marks])).toEqual([[null, true], [null, true]])
  })
  it('ohne Daten kein Regal', () => expect(racksOf(null)).toEqual([]))
})
