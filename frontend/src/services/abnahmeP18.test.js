// Unabhängige Abnahme von aae47e8 (Tag- und Nachtplan). Rot heißt: Befund.
import { describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ sec: {} }))
vi.mock('./api', () => ({
  autofarmService: {
    getHistory: async () => ({ data: {} }), getSettings: async () => ({ data: {} }),
    forecast: async (ids) => ({ data: { full: 'pause', spools: {}, jobs: ids.map(id => ({ id, plate: true, reason: null })) } }),
  },
  fileService: { getQuickMeta: async (id) => ({ data: { time_seconds: api.sec[id] ?? 0 } }) },
}))
import { computePlan } from './dayNightCompute'
import { rate } from './dayNightPlan'

const night = { start: '22:00', end: '07:00' }
const at = (h, d = 5) => new Date(2027, 0, d, h).getTime()
let nr = 0
const job = (id, h, x = {}) => { const fileId = 5000 + nr++; api.sec[fileId] = h * 3600; return { id, fileId, fileName: `${id}.3mf`, status: 'pending', ...x } }
const f = (id, x = {}) => ({ id, plate: true, reason: null, ...x })

describe('unbekannte Druckzeit', () => {
  it('am Ende der Reihe: kein Ende, Werte sind Mindestwerte', async () => {
    const r = await computePlan([job(1, 9), job(2, 1), job(3, 0)], night, at(16))
    expect([r.current.finishAt, r.plan.finishAt, r.unknown]).toEqual([null, null, 1])
    expect(r.current.open).toBeGreaterThan(0)
  })
  it('alle unbekannt: nichts gezählt, kein Vorschlag', async () => {
    const r = await computePlan([job(1, 0), job(2, 0)], night, at(23))
    expect([r.helps, r.current.swaps, r.current.stops, r.current.open, r.current.finishAt]).toEqual([false, 0, 0, 2, null])
  })
  it('laufender Druck mit Restzeit ist bekannt', async () => {
    const r = await computePlan([job(9, 0, { status: 'printing', remaining: 60 }), job(1, 9), job(2, 1)], night, at(16))
    expect(r.runningUnknown).toBe(false)
  })
})

describe('knappe Spule', () => {
  const zeile = (von, bis) => [{ id: 1, startAt: von, endAt: bis }]
  const short = { 1: { state: 'short' } }
  it('hält im Druck, der in die Nacht läuft', () => {
    expect(rate(zeile(at(15), at(23)), { jobs: [f(1)], spools: short }, night).stops).toBe(1)
  })
  it('nur am Tag: kein Halt in der Nacht', () => {
    expect(rate(zeile(at(9), at(15)), { jobs: [f(1)], spools: short }, night).stops).toBe(0)
  })
  it('auch wenn zugleich die leere Platte fehlt', () => {
    expect(rate(zeile(at(15), at(23)), { jobs: [f(1, { plate: false })], spools: short }, night).stops).toBe(1)
  })
})
