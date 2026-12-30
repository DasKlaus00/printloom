import { describe, it, expect } from 'vitest'
import { addTip, draftDelta, payload, shown, MAX_DELTA } from './fineDraft'

const data = { compact: true, mixed: false, racks: [{ nr: 1, pitch: 16 }, { nr: 2, pitch: 16 }, { nr: 3, pitch: 16.4 }] }
const tip = (key, delta, over = {}) => ({ key, axis: 'z', delta, rack: 1, slot: 1, printer: '', ...over })
const add = (list, t, d = data) => addTip(list, d, t).drafts
const all = (...tips) => tips.reduce((list, t) => add(list, t), [])

describe('fineDraft', () => {
  it('sammelt Tipps desselben Werts ohne Rundungsreste', () => {
    const d = all(tip('rack', 0.1), tip('rack', 0.1), tip('rack', 0.1))
    expect(d).toHaveLength(1)
    expect(d[0].delta).toBe(0.3)
  })
  it('entfernt den Eintrag, wenn sich Tipps aufheben', () => {
    expect(all(tip('rack', 0.1), tip('rack', 0.1), tip('rack', -0.1), tip('rack', -0.1))).toEqual([])
  })
  it('trennt nach Regal, Fach, Achse und Drucker', () => {
    const d = all(tip('rack', 1), tip('rack', 1, { rack: 2 }), tip('rack', 1, { axis: 'y' }),
      tip('slot', 1), tip('slot', 1, { slot: 2 }),
      tip('eject', 1, { printer: 'a' }), tip('eject', 1, { printer: 'b' }))
    expect(d).toHaveLength(7)
  })
  it('Ablaufwerte gelten für alle Regale und Fächer', () => {
    const d = all(tip('grab_lift', 1), tip('grab_lift', 1, { rack: 2, slot: 9 }))
    expect(d).toEqual([tip('grab_lift', 2)])
  })
  it('Fachabstand: ein Eintrag je Bauart und Abstand', () => {
    const d = all(tip('pitch', 0.1), tip('pitch', 0.1, { rack: 2 }), tip('pitch', 0.1, { rack: 3 }))
    expect(d.map(x => x.delta)).toEqual([0.2, 0.1])
    const mixed = { mixed: true, racks: [{ nr: 1, pitch: 16, compact: true }, { nr: 2, pitch: 16, compact: false }] }
    expect(add(add([], tip('pitch', 0.1), mixed), tip('pitch', 0.1, { rack: 2 }), mixed)).toHaveLength(2)
  })
  it('lehnt mehr ab, als der Server je Änderung nimmt', () => {
    const d = all(tip('rack', MAX_DELTA))
    expect(addTip(d, data, tip('rack', 0.1))).toEqual({ drafts: d, tooBig: true })
  })
  it('liest die Summe und lässt die Beschriftung beim Senden weg', () => {
    const d = all(tip('slot', 0.5, { label: 'Fach' }))
    expect(draftDelta(d, data, tip('slot', 0))).toBe(0.5)
    expect(draftDelta(d, data, tip('slot', 0, { slot: 3 }))).toBe(0)
    expect(payload(d)).toEqual([tip('slot', 0.5)])
  })
  it('zeigt Abstände gegenläufig und erfindet keinen Wert', () => {
    expect(shown(190, 0.5, true)).toBe(189.5)
    expect(shown(16, 0.1)).toBe(16.1)
    expect(shown(null, 1)).toBe(null)
  })
})
