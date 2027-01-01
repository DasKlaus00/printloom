/* Setup-Assistent auf einer eingerichteten Anlage: Ein zweiter Durchlauf darf gemessene
   Werte und den Plattenbestand nicht auf die Vorgabe setzen (bis v1.1.93 tat er das). */
import { describe, it, expect } from 'vitest'
import { derivedConfig, savedSlotGap, COMPACT_DEFAULT_SLOTS } from './hardware'
import { compactPlanFrom, compactNeedsRemark, plateChange, plateRanges, armPitchMatches, COMPACT_PLAN_DEFAULTS } from './rackUtils'

const compactSel = { holder: 'compact', topSlot: 'storage', gripper: 'magnet' }
const standardSel = { holder: 'standard', topSlot: 'magazine', gripper: 'standard' }
// Echte Form von GET /api/rack-manager/ (Auszug)
const compactRack = (o = {}) => ({ rack_type: 'compact', num_racks: 2, slots_per_rack: 24, slot_height_mm: 16.2,
  magazine_slot: 0, compact_clearance_mm: 9, compact_top_open: false, compact_configured: true, empty_plates: [], ...o })
const standardRack = (o = {}) => ({ rack_type: 'standard', num_racks: 2, slots_per_rack: 6, slot_height_mm: 50,
  magazine_slot: 7, ...o })
const geo = (holder, slot_gap) => ({ holder, storage: { slot_gap } })
const von6 = Array.from({ length: 13 }, (_, i) => `2-${i + 6}`)

describe('derivedConfig behält gemessene Werte derselben Bauart', () => {
  it('Kompakt: Fachzahl und Abstand bleiben', () => {
    const c = derivedConfig(compactSel, compactRack(), geo('compact', -13.8))
    expect(c).toMatchObject({ slots_per_rack: 24, slot_height_mm: 16.2, keep_gap: true })
    expect(c.pitch).toBeCloseTo(16.2)
  })
  it('Kompakt, Geometrie noch vom Standard-Regal: Abstand kommt aus dem Regal', () => {
    const c = derivedConfig(compactSel, compactRack(), geo('standard', 25))
    expect(c.keep_gap).toBe(false)
    expect(c.slot_gap).toBeCloseTo(-13.8)
  })
  it('Standard: Fachzahl, Höhe und Abstand bleiben', () => {
    expect(derivedConfig(standardSel, standardRack({ slots_per_rack: 5, magazine_slot: 6, slot_height_mm: 60 }), geo('standard', 35)))
      .toMatchObject({ slots_per_rack: 5, magazine_slot: 6, slot_height_mm: 60, pitch: 65, keep_gap: true })
  })
  it('Magazin-Fach und Sollzahlen bleiben, auch wenn das Fach höher liegt', () => {
    const c = derivedConfig(standardSel, standardRack({ slots_per_rack: 5, magazine_slot: 7, magazine_defaults: [8, 8] }), geo('standard', 25))
    expect(c).toMatchObject({ slots_per_rack: 5, magazine_slot: 7, keep_magazine: true, plates_per_rack: '8' })
    expect(derivedConfig(standardSel, standardRack({ slots_per_rack: 7, magazine_slot: 0 }), geo('standard', 25)))
      .toMatchObject({ slots_per_rack: 6, magazine_slot: 7, keep_magazine: false, plates_per_rack: 4 })
  })
  it('nur im Drucker-Tab geänderter Abstand zählt', () => {
    const g = { holder: 'standard', storage: { slot_gap: 25 }, rack_geo: { 1: { slot_gap: 25.6 } } }
    expect(savedSlotGap(g)).toBe(25.6)
    expect(derivedConfig(standardSel, standardRack(), g).pitch).toBeCloseTo(55.6)
    expect(savedSlotGap(geo('standard', 25))).toBe(25)
    expect(savedSlotGap(null)).toBeNull()
  })
  it('Magazin abgewählt: das Magazin-Fach wird Lagerfach', () => {
    expect(derivedConfig({ ...standardSel, topSlot: 'storage' }, standardRack(), geo('standard', 25)))
      .toMatchObject({ slots_per_rack: 7, magazine_slot: 0 })
  })
  it('Neuinstallation und Wechsel der Bauart: Vorgaben', () => {
    expect(derivedConfig(standardSel, standardRack(), geo('standard', 25)))
      .toMatchObject({ slots_per_rack: 6, magazine_slot: 7, slot_height_mm: 50, slot_gap: 25 })
    expect(derivedConfig(compactSel, standardRack(), geo('standard', 25)))
      .toMatchObject({ slots_per_rack: COMPACT_DEFAULT_SLOTS, slot_height_mm: 16, slot_gap: -14, keep_gap: false })
    expect(derivedConfig(standardSel, compactRack(), geo('compact', -14)))
      .toMatchObject({ slots_per_rack: 6, magazine_slot: 7, slot_height_mm: 50, slot_gap: 25, keep_gap: false })
  })
})

describe('Schritt „Regal" beim Kompakt-Regal', () => {
  it('erstes Einrichten: Vorgaben, auch wenn die Bauart schon gespeichert ist', () => {
    expect(compactPlanFrom(standardRack())).toEqual(COMPACT_PLAN_DEFAULTS)
    expect(compactPlanFrom(compactRack({ compact_configured: false, slots_per_rack: 23, slot_height_mm: 16, compact_clearance_mm: 8 })))
      .toEqual({ ...COMPACT_PLAN_DEFAULTS, nr: 2 })
  })
  it('eingerichtet: gespeicherte Werte, auch 0 Platten und „oben zu"', () => {
    expect(compactPlanFrom(compactRack())).toEqual({ nr: 2, spr: 24, pitch: 16.2, topOpen: false, topLimit: null, clearance: 9, plates: 0, start: 'top' })
    expect(compactPlanFrom(compactRack({ compact_plates_start: 'bottom' })).start).toBe('bottom')
  })
  it('von Hand markierte Platten gehen vor der Vorgabe', () => {
    expect(compactPlanFrom(compactRack({ compact_configured: false, empty_plates: von6 })).plates).toBe(13)
  })
  it('unverändert speichern markiert nichts neu, eine andere Zahl schon', () => {
    const r = compactRack({ empty_plates: von6 })
    expect(compactNeedsRemark(r, '2', '13')).toBe(false)
    expect(compactNeedsRemark(r, 2, 18)).toBe(true)
    expect(compactNeedsRemark(r, 3, 13)).toBe(true)
    expect(compactNeedsRemark(null, 2, 13)).toBe(true)
  })
  it('halb gespeichert: neue Regalzahl steht schon im Regal, markiert wird trotzdem', () => {
    const r = compactRack({ num_racks: 3, empty_plates: von6 })
    expect(compactNeedsRemark(r, 3, 13)).toBe(false)
    expect(compactNeedsRemark(r, 3, 13, 2)).toBe(true)
  })
  const f = (von, bis) => Array.from({ length: Math.abs(bis - von) + 1 }, (_, i) => `3-${von + (bis > von ? i : -i)}`)
  it('Platten nachlegen von oben: keine Rückfrage, solange kein eingetragenes Fach leer wird', () => {
    expect(plateChange({ old: f(1, 13), next: f(1, 18), counted: true })).toMatchObject({ ask: false, remark: true, blocked: false })
    expect(plateChange({ old: [], next: f(23, 6), counted: true })).toMatchObject({ ask: false, remark: true, blocked: false })
  })
  it('von unten teilweise nachgelegt: erst nach Bestätigung, 3-6 und 3-7 gelten sonst zu Unrecht als leer', () => {
    const next = f(23, 8)
    const offen = plateChange({ old: f(18, 6), next, counted: true })
    expect(offen).toMatchObject({ ask: true, remark: false, blocked: true })
    expect(offen.gone).toEqual(['3-7', '3-6'])
    expect(plateChange({ old: f(18, 6), next, counted: true, movedFor: next.join() })).toMatchObject({ moved: true, remark: true, blocked: false })
    // Bestätigt war eine andere Verteilung.
    expect(plateChange({ old: f(18, 6), next, counted: true, movedFor: f(23, 7).join() })).toMatchObject({ remark: false, blocked: true })
  })
  it('nur umgestellt: Speichern geht, Marken bleiben; umgelegt auch später und nach halbem Speichern', () => {
    const next = f(23, 19)
    expect(plateChange({ old: f(1, 5), next, counted: false })).toMatchObject({ ask: true, remark: false, blocked: false })
    expect(plateChange({ old: f(1, 5), next, counted: false, movedFor: next.join() })).toMatchObject({ remark: true, blocked: false })
    expect(plateChange({ old: f(19, 23), next, counted: false })).toMatchObject({ ask: false, remark: false, blocked: false })
  })
  it('Bestätigung passt nicht mehr: gesperrt, bis neu entschieden ist', () => {
    const war = f(23, 19).join()
    expect(plateChange({ old: f(1, 5), next: f(22, 18), counted: false, movedFor: war })).toMatchObject({ stale: true, moved: false, remark: false, blocked: true })
    expect(plateChange({ old: f(1, 5), next: f(22, 18), counted: false, movedFor: '' })).toMatchObject({ stale: false, blocked: false })
  })
  it('keine Platten mehr: 0 ist eindeutig', () => {
    expect(plateChange({ old: f(1, 5), next: [], counted: true })).toMatchObject({ ask: false, remark: true, blocked: false })
  })
  it('Abstand gilt nur als eingestellt, wenn der Arm in JEDEM Regal so fährt', () => {
    const g = { storage: { slot_gap: -14 }, rack_geo: { 1: { slot_gap: -13.6 } } }
    expect(armPitchMatches(g, 1, 16.4)).toBe(true)
    expect(armPitchMatches(g, 2, 16.4)).toBe(false)     // Regal 2 fährt noch 16
    expect(armPitchMatches({ storage: { slot_gap: -14 } }, 2, 16)).toBe(true)
    expect(armPitchMatches({}, 1, 16)).toBe(false)
  })
  it('zeigt Platten dort, wo sie liegen', () => {
    expect(plateRanges(von6)).toEqual([{ rack: 2, from: 6, to: 18 }])
    expect(plateRanges(['1-1', '2-9', '2-10', '2-4'])).toEqual([
      { rack: 2, from: 4, to: 4 }, { rack: 2, from: 9, to: 10 }, { rack: 1, from: 1, to: 1 }])
    // Von unten eingelegt: Reihenfolge des Backends, gezeigt als ein Bereich.
    expect(plateRanges(['3-22', '3-21', '3-20'])).toEqual([{ rack: 3, from: 20, to: 22 }])
  })
})
