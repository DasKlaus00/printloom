/* „Über dem obersten Fach“: offen ohne Grenze · offen bis X mm · zu — vom gespeicherten Regal ins
   Formular und zurück an den Server. */
import { describe, it, expect } from 'vitest'
import { topLimitBody } from './rackForm'
import { compactPlanFrom, COMPACT_PLAN_DEFAULTS } from './rackUtils'
import { mixBody, mixRows, newRow, resizeRows, withKind } from './rackMix'

const LIMITS = { slots_per_rack: [1, 40], slot_height_mm: [1, 500], compact_clearance_mm: [0, 60],
  compact_top_limit_mm: [1, 1000] }
// Echte Form von GET /api/rack-manager/ (Auszug)
const saved = (o) => ({ rack_type: 'compact', num_racks: 1, slots_per_rack: 23, slot_height_mm: 16, magazine_slot: 0,
  compact_clearance_mm: 8, compact_configured: true, compact_top_known: true, empty_plates: [], limits: LIMITS, ...o })
const STATES = [
  ['offen ohne Grenze', { compact_top_open: true, compact_top_limit_mm: null }],
  ['offen bis 70 mm', { compact_top_open: true, compact_top_limit_mm: 70 }],
  ['zu', { compact_top_open: false, compact_top_limit_mm: null }],
]
// Verschieden gebaute Regale: jedes kompakte mit eigenem Zustand, dazu ein Original-Regal
const mixed = { ...saved({ num_racks: 4, compact_top_open: false, compact_top_limit_mm: 55 }), mixed: true, racks: [
  ...STATES.map(([, s], i) => ({ nr: i + 1, rack_type: 'compact', content: 'both', slots: 23, slot_height_mm: 16,
    magazine_slot: 0, compact_clearance_mm: 8, ...s })),
  { nr: 4, rack_type: 'standard', content: 'prints', slots: 6, slot_height_mm: 50, magazine_slot: 7 }] }

describe('Über dem obersten Fach: Hin- und Rückweg', () => {
  it.each(STATES)('gleiche Regale, %s', (_, state) => {
    const plan = compactPlanFrom(saved(state))
    expect(topLimitBody(plan, LIMITS)).toEqual({ body: state })
    expect(mixBody(mixRows(saved(state)), LIMITS).body.racks[1]).toMatchObject(state)
  })

  it('gemischte Regale: jedes behält seinen Zustand, nichts erbt vom gemeinsamen Wert', () => {
    const { body, errors } = mixBody(mixRows(mixed), LIMITS)
    expect(errors).toEqual({})
    STATES.forEach(([, state], i) => expect(body.racks[i + 1]).toMatchObject(state))
    expect(body.racks[4]).not.toHaveProperty('compact_top_limit_mm')
    expect(body.racks[4]).not.toHaveProperty('compact_top_open')
  })

  it('ältere Daten ohne die Grenze: offen bleibt ohne Grenze, zu bleibt zu', () => {
    for (const compact_top_open of [true, false]) {
      const state = { compact_top_open, compact_top_limit_mm: null }
      expect(topLimitBody(compactPlanFrom(saved({ compact_top_open })), LIMITS)).toEqual({ body: state })
      expect(mixBody(mixRows(saved({ compact_top_open })), LIMITS).body.racks[1]).toMatchObject(state)
    }
  })

  it('noch nicht eingerichtet oder neue Bauart: offen ohne Grenze', () => {
    expect([COMPACT_PLAN_DEFAULTS.topOpen, COMPACT_PLAN_DEFAULTS.topLimit]).toEqual([true, null])
    const row = withKind(newRow(1), 'compact')
    expect(mixBody([row], LIMITS).body.racks[1]).toMatchObject({ compact_top_open: true, compact_top_limit_mm: null })
  })

  it('weniger und wieder mehr Regale im Formular: die eigene Grenze kommt zurück', () => {
    const rows = resizeRows(resizeRows(mixRows(mixed), 1, mixed), 4, mixed)
    expect(rows).toEqual(mixRows(mixed))
    expect(mixBody(rows, LIMITS).body.racks[2]).toMatchObject(STATES[1][1])
  })

  it('andere Bauart und zurück: die Angabe bleibt, auch eine noch nicht gespeicherte', () => {
    const row = { ...newRow(1, 'compact'), topLimit: '72' }
    expect(withKind(withKind(row, 'standard'), 'compact')).toMatchObject({ topOpen: true, topLimit: '72' })
    expect(mixBody([withKind(row, 'standard')], LIMITS).body.racks[1]).not.toHaveProperty('compact_top_limit_mm')
  })

  it('vom Server gemerkte Angaben stehen wieder im Feld', () => {
    const data = saved({ compact_top_open: true, compact_tops_kept: { 2: { compact_top_limit_mm: 70 }, 3: { compact_top_open: false } } })
    const [, two, three] = resizeRows(mixRows(data), 3, data).map(r => withKind(r, 'compact', data))
    expect(two).toMatchObject({ topOpen: true, topLimit: 70 })
    expect(three).toMatchObject({ topOpen: false, topLimit: null })
  })

  it('gemeinsame Angabe: Original und nach neuem Öffnen wieder Kompakt bleibt streng', () => {
    const top = (o) => withKind(newRow(3), 'compact', saved({ compact_top_open: true, ...o }))
    expect(top({ compact_top_limit_mm: 70 })).toMatchObject({ topOpen: true, topLimit: 70 })
    expect(top({ compact_top_open: false })).toMatchObject({ topOpen: false })
    const kept = { 3: { compact_top_limit_mm: 70 } }
    expect(top({ compact_top_limit_mm: 40, compact_tops_kept: kept }).topLimit).toBe(40)
    expect(top({ compact_top_limit_mm: 90, compact_tops_kept: kept }).topLimit).toBe(70)
    // Gemeinsam Original, nie ein Kompakt-Regal eingerichtet: „zu“ ist dort nur ein Rückfall
    expect(withKind(newRow(3), 'compact', { compact_configured: false, compact_top_known: false, compact_top_open: false, compact_top_limit_mm: null }))
      .toMatchObject({ topOpen: true, topLimit: null })
    // Gemeinsam Original, „zu“ aber eingetragen (nach „Alle Regale gleich“)
    expect(withKind(newRow(3), 'compact', { compact_configured: false, compact_top_known: true, compact_top_open: false, compact_top_limit_mm: 70 }))
      .toMatchObject({ topOpen: false })
  })

  it('zu sendet null, auch wenn im Feld noch eine Zahl oder Unsinn steht', () => {
    for (const topLimit of ['70', '', 'x']) {
      expect(topLimitBody({ topOpen: false, topLimit }, LIMITS))
        .toEqual({ body: { compact_top_open: false, compact_top_limit_mm: null } })
    }
  })

  it('Komma geht', () => {
    expect(topLimitBody({ topOpen: true, topLimit: '70,5' }, LIMITS).body.compact_top_limit_mm).toBe(70.5)
  })

  it.each(['', '  ', 'x', '0', '-5', '1001'])('„bis X mm“ mit „%s“ sperrt und wird nie zu „ohne Grenze“', topLimit => {
    const top = topLimitBody({ topOpen: true, topLimit }, LIMITS)
    expect(top.error).toBeTruthy()
    expect(top.body).toBeUndefined()
    const { body, errors } = mixBody([{ ...newRow(1, 'compact'), topLimit }], LIMITS)
    expect(errors[1]).toContain('Höchster Druck im obersten Fach (mm)')
    expect(body.racks[1]).not.toHaveProperty('compact_top_limit_mm')
  })
})
