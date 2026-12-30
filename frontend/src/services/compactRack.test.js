/* Kompakt-Regal im Frontend (seit v1.1.80). Die Fachwahl rechnet nur das Backend
   (test_compact_rack.py, test_forecast.py). */
import { measuresFrom, measuresBody } from '../components/CompactRack'
import { describe, it, expect } from 'vitest'
import { compactPlateSource, isCompact, slotForRow, compactBottomZ, compactReach, compactLowestZ,
         compactPlatesOutOfReach } from './rackUtils'
import { COMPACT_DEFAULT_SLOTS, HOLDERS, derivedConfig, lockedBy, selectComponent, isCompactSelection } from './hardware'
import { lookup } from './i18n'
import zhCn from './lang/zh-cn'

// Echte Form von GET /api/rack-manager/ (Auszug)
function kompakt({ nr = 3, spr = 24, topOpen = true, platten = 0 } = {}) {
  const slots = {}
  for (let r = 1; r <= nr; r++) for (let s = 1; s <= spr; s++) {
    slots[`${r}-${s}`] = { status: 'free', file_id: null, file_name: null, object_height_mm: null, note: '', empty_plate: false }
  }
  const empty_plates = []
  let left = platten
  for (let r = nr; r >= 1 && left > 0; r--) for (let s = 1; s <= spr && left > 0; s++, left--) {
    slots[`${r}-${s}`].empty_plate = true
    empty_plates.push(`${r}-${s}`)
  }
  return { rack_type: 'compact', num_racks: nr, slots_per_rack: spr, slot_height_mm: 16,
           compact_clearance_mm: 8, compact_top_open: topOpen, magazine_slot: 0, slots, empty_plates }
}

describe('Kompakt-Regal: Anzeige (Fach 1 = oben)', () => {
  it('wird an der Bauart erkannt', () => {
    expect([isCompact(kompakt()), isCompact({ rack_type: 'standard' }), isCompact(null)]).toEqual([true, false, false])
  })
  it('gegriffen wird, was das Backend als nächste Platte nennt', () => {
    expect(compactPlateSource({ ...kompakt({ platten: 12 }), next_plate: [3, 12] })).toEqual([3, 12])
    expect(compactPlateSource({ ...kompakt(), next_plate: null })).toBeNull()
    expect(compactPlateSource(null)).toBeNull()
  })
  it('Regal-Ansicht: Kompakt Fach 1 oben, Original das höchste Fach oben', () => {
    expect([0, 1, 23].map(row => slotForRow(kompakt(), row, 24))).toEqual([1, 2, 24])
    expect([0, 1, 6].map(row => slotForRow({ rack_type: 'standard' }, row, 7))).toEqual([7, 6, 1])
    expect(slotForRow(null, 0, 7)).toBe(7)
  })
})

describe('Kompakt-Regal in der Komponenten-Auswahl', () => {
  it('bringt „kein Magazin" und den Magnet-Greifer mit', () => {
    const sel = selectComponent({ holder: 'standard', topSlot: 'magazine', gripper: 'standard' }, 'holder', 'compact')
    expect(sel).toEqual({ holder: 'compact', topSlot: 'storage', gripper: 'magnet' })
    expect(isCompactSelection(sel)).toBe(true)
    expect(lockedBy('gripper', 'standard', sel)).toMatch(/Magnet-Greifer/)
    expect(lockedBy('topSlot', 'magazine', sel)).toMatch(/kein Magazin/)
    expect(lockedBy('gripper', 'magnet', sel)).toBeNull()
  })
  it('leitet 23 Fächer, 16 mm und kein Magazin ab', () => {
    const cfg = derivedConfig({ holder: 'compact', gripper: 'standard', topSlot: 'magazine' })
    expect(cfg).toMatchObject({ rack_type: 'compact', slots_per_rack: 23, magazine_slot: 0,
                                pitch: 16, slot_height_mm: 16, gripper_id: 'magnet', with_magazine: false })
  })
  it('ein eingerichtetes Kompakt-Regal behält seine Fachzahl', () => {
    const sel = { holder: 'compact' }
    expect(derivedConfig(sel, kompakt({ spr: 24 })).slots_per_rack).toBe(24)
    expect(derivedConfig(sel, kompakt({ spr: 20 })).slots_per_rack).toBe(20)
    expect(derivedConfig(sel, kompakt({ spr: 40 })).slots_per_rack).toBe(40)
    // Wechsel der Bauart: Die Fachzahl des alten Regals gilt nicht.
    expect(derivedConfig(sel, { rack_type: 'standard', slots_per_rack: 6 }).slots_per_rack).toBe(23)
    expect(derivedConfig({ holder: 'standard' }, kompakt({ spr: 24 })).slots_per_rack).toBe(6)
    expect(derivedConfig(sel, null).slots_per_rack).toBe(23)
  })
  it('der Text nennt dieselbe Fachzahl wie die Vorgabe', () => {
    expect(HOLDERS.find(h => h.id === 'compact').desc).toContain(`${COMPACT_DEFAULT_SLOTS} Fächer je Regal`)
  })
  it('Standard bleibt Standard', () => {
    const cfg = derivedConfig({ holder: 'standard', gripper: 'standard', topSlot: 'magazine' })
    expect(cfg).toMatchObject({ rack_type: 'standard', slots_per_rack: 6, magazine_slot: 7, gripper_id: 'standard' })
    expect(lockedBy('gripper', 'standard', { holder: 'standard' })).toBeNull()
  })
})

describe('Kompakt-Regal: Höhen beim Einmessen', () => {
  // Echte Form von GET /control/ottoeject/geometry (Auszug, mit Vorgaben aufgefüllt)
  const geo = (z) => ({ machine_limits: z ? { x: 700, y: 400, z } : {}, compact_lift_mm: 5, magnet_release_mm: 5 })

  it('alte Höhe aus v1.1.80 (unterstes Fach) fällt auf: Fach 24 läge unter Z 0', () => {
    expect(compactBottomZ(14, 24, 16)).toBe(-354)
    expect(compactBottomZ(380, 24, 16)).toBe(12)
  })
  it('Z-Weg 365 mm reicht bei 16 mm nur für 23 Fächer', () => {
    const r = compactReach(geo(365), 16, 24)
    expect(r).toMatchObject({ zmax: 365, maxSlots: 23, ok: false, need: 378 })
    expect(compactReach(geo(365), 16, COMPACT_DEFAULT_SLOTS).ok).toBe(true)
  })
  it('ohne bekannte Z-Grenze wird nichts behauptet', () => {
    expect(compactReach(geo(null), 16, 24)).toBeNull()
    expect(compactReach(geo(365), 0, 24)).toBeNull()
  })
})

describe('Kompakt-Regal: Vorgabe 23', () => {
  it('die Halterung belegt 23 Positionen vor', () => {
    expect(COMPACT_DEFAULT_SLOTS).toBe(23)
    expect(HOLDERS.find(h => h.id === 'compact').positions).toBe(23)
  })
  it('die Beschreibung nennt 23 auch auf Englisch und Chinesisch', () => {
    const { desc } = HOLDERS.find(h => h.id === 'compact')
    expect(lookup(desc, 'en')).toContain('23 slots per rack')
    expect(lookup(desc, 'zh-cn', { pack: zhCn })).toContain('每个货架 23 个格位')
  })
  it('Fach 23 liegt 22 Abstände unter Fach 1', () => {
    expect(compactBottomZ(380, COMPACT_DEFAULT_SLOTS, 16)).toBe(380 - 22 * 16)
  })
})

describe('Kompakt-Regal: nicht erreichbar und Absenkweg', () => {
  it('nennt eingetragene Platten ohne nächste Platte „nicht erreichbar“', () => {
    expect(compactPlatesOutOfReach({ next_plate: null, empty_plates: ['3-4'] })).toBe(true)
    expect(compactPlatesOutOfReach({ next_plate: [3, 4], empty_plates: ['3-4'] })).toBe(false)
    expect(compactPlatesOutOfReach({ next_plate: null, empty_plates: [] })).toBe(false)
    expect(compactPlatesOutOfReach(null)).toBe(false)
  })
  it('rechnet das Absenken unter dem untersten Fach mit', () => {
    const g = { machine_limits: { z: 400 }, compact_lift_mm: 5, magnet_release_mm: 3 }
    expect(compactLowestZ(g, 353, 23, 16)).toBe(-2)          // Fach 23 auf Z 1, Lösen 3 mm tiefer
    expect(compactLowestZ(g, 356, 23, 16)).toBe(1)
    expect(compactLowestZ({}, 353, 23, 16)).toBe(1)          // Z-Grenze unbekannt: nur die Fachhöhe
  })
})

describe('gemessene Maße für freie Fächer', () => {
  it('bleiben leer, solange nichts eingetragen ist, und werden nie 0', () => {
    expect(measuresFrom({})).toEqual({ gripper: '', headroom: '' })
    expect(measuresBody(measuresFrom({}))).toEqual({ compact_gripper_mm: null, compact_headroom_mm: null })
    expect(measuresBody(measuresFrom({ compact_gripper_mm: 12.5, compact_headroom_mm: 0 })))
      .toEqual({ compact_gripper_mm: 12.5, compact_headroom_mm: 0 })
  })
})
