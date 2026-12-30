import { describe, it, expect } from 'vitest'
import { addTip, draftDelta, draftState, loadDrafts, payload, rebase, reconcile, shown, storeDrafts,
         storedValue, MAX_DELTA } from './fineDraft'

const rack = (nr, pitch = 16, z = 362) => ({ nr, pitch, slot: 1, pos: { x: 50, y: 340, z } })
const data = {
  compact: true, mixed: false, racks: [rack(1), rack(2), rack(3, 16.4)], slot_trim: {},
  path: { entry: 190, values: { grab_below: 5, grab_out: 0, store_high: 5, store_in: 0, store_back: 2, store_release: 8 } },
  printers: ['a', 'b'].map(id => ({ id, points: { eject: { pos: { x: 900, y: 340, z: 20 } } } })),
}
const tip = (key, delta, over = {}) => ({ key, axis: 'z', delta, rack: 1, slot: 1, printer: 'a', ...over })
const add = (list, t, d = data) => addTip(list, d, t).drafts
const all = (...tips) => tips.reduce((list, t) => add(list, t), [])
const states = (list, d) => list.map(x => draftState(list, d, x).state)
const withRack = (z, extra = {}) => ({ ...data, ...extra, racks: [rack(1, 16, z), rack(2), rack(3, 16.4)] })

describe('fineDraft', () => {
  it('sammelt Tipps desselben Werts ohne Rundungsreste und merkt den Ausgangswert', () => {
    const d = all(tip('rack', 0.1), tip('rack', 0.1), tip('rack', 0.1))
    expect(d).toEqual([{ ...tip('rack', 0.3), base: 362 }])
  })
  it('entfernt den Eintrag, wenn sich Tipps aufheben', () => {
    expect(all(tip('rack', 0.1), tip('rack', 0.1), tip('rack', -0.1), tip('rack', -0.1))).toEqual([])
  })
  it('trennt nach Regal, Fach, Achse und Drucker', () => {
    const d = all(tip('rack', 1), tip('rack', 1, { rack: 2 }), tip('rack', 1, { axis: 'y' }),
      tip('slot', 1), tip('slot', 1, { slot: 2 }), tip('eject', 1), tip('eject', 1, { printer: 'b' }))
    expect(d).toHaveLength(7)
  })
  it('Ablaufwerte gelten für alle Regale und Fächer', () => {
    const d = all(tip('grab_lift', 1), tip('grab_lift', 1, { rack: 2, slot: 9 }))
    expect(d).toEqual([{ ...tip('grab_lift', 2), base: 0 }])
  })
  it('Fachabstand: ein Eintrag je Bauart und Abstand', () => {
    const d = all(tip('pitch', 0.1), tip('pitch', 0.1, { rack: 2 }), tip('pitch', 0.1, { rack: 3 }))
    expect(d.map(x => x.delta)).toEqual([0.2, 0.1])
  })
  it('lehnt mehr ab, als der Server je Änderung nimmt', () => {
    const d = all(tip('rack', MAX_DELTA))
    expect(addTip(d, data, tip('rack', 0.1))).toEqual({ drafts: d, tooBig: true })
  })
  it('liest die Summe und sendet ohne Beschriftung und Ausgangswert', () => {
    const d = all(tip('slot', 0.5, { label: 'Fach' }))
    expect(draftDelta(d, data, tip('slot', 0))).toBe(0.5)
    expect(payload(d)).toEqual([tip('slot', 0.5)])
  })
  it('zeigt Abstände gegenläufig und erfindet keinen Wert', () => {
    expect(shown(190, 0.5, true)).toBe(189.5)
    expect(shown(null, 1)).toBe(null)
    expect(storedValue({ ...data, path: undefined }, tip('grab_in', 0))).toBe(null)
  })

  it('Antwort verloren, Stand enthält die Änderung schon', () => {
    const d = all(tip('rack', 2), tip('store_push', 0.5, { axis: 'y' }))
    const after = withRack(364, { path: { ...data.path, values: { ...data.path.values, store_back: 1.5 } } })
    expect(reconcile(d, after)).toEqual({ drafts: [], done: d })
  })
  it('Regal und Messfach zusammen gespeichert gelten beide als gespeichert', () => {
    const d = all(tip('rack', 1), tip('slot', 0.5))
    const after = withRack(363.5, { slot_trim: { '1-1': { y: 0, z: 0.5 } } })
    expect(reconcile(d, after).drafts).toEqual([])
  })
  it('unveränderter Wert: Entwurf bleibt; anderer Wert: Konflikt, bis er behalten wird', () => {
    const d = all(tip('rack', 1))
    expect(states(d, data)).toEqual(['ok'])
    const other = withRack(364)
    expect(draftState(d, other, d[0])).toEqual({ state: 'conflict', now: 364 })
    expect(reconcile(d, other).drafts).toBe(d)
    expect(states(rebase(d, other, d[0]), other)).toEqual(['ok'])
  })
  it('zwei Fachabstände, die inzwischen dieselben Regale meinen, sind ein Konflikt', () => {
    const d = all(tip('pitch', 0.1), tip('pitch', 0.1, { rack: 3 }))
    const equal = { ...data, racks: [rack(1), rack(2), rack(3, 16)] }
    expect(states(d, equal)).toEqual(['dup', 'dup'])
  })
  it('übersteht ein Neuladen und wirft Unbrauchbares weg', () => {
    const map = new Map()
    const storage = { getItem: k => map.get(k) ?? null, setItem: (k, v) => map.set(k, v), removeItem: k => map.delete(k) }
    const d = all(tip('rack', 1))
    storeDrafts(d, storage)
    expect(loadDrafts(storage)).toEqual(d)
    storeDrafts([], storage)
    expect(map.size).toBe(0)
    storeDrafts([{ key: 'rack', delta: 1 }], storage)
    expect(loadDrafts(storage)).toEqual([])
  })
})
