import { describe, it, expect } from 'vitest'
import { clockText, hasNews, headline, loadSeen, saveSeen } from './nightPlan'

const tr = (de, ...a) => a.reduce((s, x, i) => s.replaceAll(`{${i}}`, String(x)), de)
const say = (plan) => headline({ stop: null, unsure: null, end: null, ...plan }, { tr, clock: () => '04:20 Uhr', name: (id) => `T${id}` })

describe('Satz der Vorschau', () => {
  it('sagt, bis wann und warum', () => {
    expect(say({ stop: { id: 2, kind: 'no_slot', at: 'x', continues: false, trays: [] } }))
      .toBe('Läuft bis 04:20 Uhr, danach fehlt ein Fach (bei „T2“).')
    expect(say({ stop: { id: 1, kind: 'no_plate', at: null, continues: false, trays: [] } }))
      .toBe('Schon beim ersten Druck fehlt eine leere Platte (für „T1“).')
    expect(say({ end: 'x' })).toBe('Läuft bis 04:20 Uhr durch.')
  })
  it('verschweigt nicht, dass es unsicher ist', () => {
    expect(say({ unsure: { id: 3, reason: 'duration' } })).toContain('unsicher')
    expect(say({ stop: { id: 4, kind: 'spool_short', at: null, continues: false, trays: ['A1'] }, unsure: { id: 3, reason: 'height' } }))
      .toMatch(/Zeitpunkt unbekannt: .*AMS-Fach A1.*„T3“.*Druckhöhe/)
  })
  it('zeigt einen anderen Tag mit Wochentag', () => {
    const now = new Date(2026, 0, 10, 20, 0)
    expect(clockText(new Date(2026, 0, 10, 23, 0).toISOString(), 'de', tr, now)).toBe('23:00 Uhr')
    expect(clockText(new Date(2026, 0, 11, 4, 20).toISOString(), 'de', tr, now)).toContain('So')
  })
})

describe('Bericht schließen', () => {
  const report = { now: '2026-01-10T06:00:00+00:00', done: [], failed: [], open: [{ id: 1, status: 'error' }], farm: { state: 'off', error: null } }
  const store = () => { const m = {}; return { getItem: (k) => m[k] ?? null, setItem: (k, v) => { m[k] = v } } }
  it('bleibt zu, bis sich etwas ändert', () => {
    const s = store()
    expect(hasNews(report, loadSeen(s))).toBe(true)
    saveSeen(report, s)
    expect(loadSeen(s).since).toBe(report.now)
    expect(hasNews(report, loadSeen(s))).toBe(false)
    expect(hasNews({ ...report, done: [{}] }, loadSeen(s))).toBe(true)
    expect(hasNews({ ...report, open: [...report.open, { id: 2, status: 'deferred' }] }, loadSeen(s))).toBe(true)
  })
  it('ohne Ereignisse keine Karte', () => {
    expect(hasNews({ ...report, open: [] }, {})).toBe(false)
  })
})
