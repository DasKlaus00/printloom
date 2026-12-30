import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ forecast: vi.fn(), sec: {} }))
vi.mock('./api', () => ({
  autofarmService: {
    getHistory: async () => ({ data: {} }), getSettings: async () => ({ data: {} }), forecast: api.forecast },
  fileService: { getQuickMeta: async (id) => ({ data: { time_seconds: api.sec[id] ?? 0 } }) },
}))
import { computePlan } from './dayNightCompute'

const night = { start: '22:00', end: '07:00' }
const now = new Date(2027, 0, 5, 16).getTime()
let nr = 0
/* Eigene Datei-Nummern je Test: Die Druckzeiten werden modulweit gemerkt. */
const job = (id, h, x = {}) => { const fileId = 1000 + nr++; api.sec[fileId] = h * 3600; return { id, fileId, fileName: `${id}.3mf`, status: 'pending', ...x } }
const answer = (reasons = {}, spools = () => ({})) => async (ids) => ({ data: {
  full: 'pause', jobs: ids.map(id => ({ id, plate: true, slot: '1-1', reason: reasons[id] ?? null })), spools: spools(ids) } })

describe('Tag- und Nachtplan ausrechnen', () => {
  beforeEach(() => { api.forecast.mockReset(); api.forecast.mockImplementation(answer()) })

  it('schlägt die langen für die Nacht vor', async () => {
    const r = await computePlan([job(1, 9), job(2, 2), job(3, 1)], night, now)
    expect([r.plan.ids, r.unknown, r.runningUnknown]).toEqual([[3, 2, 1], 0, false])
  })
  it('laufender Druck ohne Zeit: kein Vorschlag und keine erfundenen Zahlen', async () => {
    const r = await computePlan([job(9, 0, { status: 'printing' }), job(1, 9), job(2, 1)], night, now)
    expect([r.helps, r.runningUnknown, r.current.finishAt]).toEqual([false, true, null])
  })
  it('ein wartender ohne Zeit: nicht vergleichbar, wenn er weiter vorn stand', async () => {
    const r = await computePlan([job(1, 0), job(2, 9), job(3, 1)], night, now)
    expect([r.plan.ids, r.helps, r.unknown]).toEqual([[3, 2, 1], false, 1])
  })
  it('ausgelassene Dateien kosten keine Zeit', async () => {
    api.forecast.mockImplementation(answer({ 1: 'too_tall' }))
    const r = await computePlan([job(1, 9), job(2, 1), job(3, 1)], night, now)
    expect(r.current.rows[0].skipped).toBe(true)
    expect(r.current.finishAt).toBeLessThan(now + 3 * 3600e3)
  })
  it('wird die Spule erst in der neuen Reihenfolge knapp, rechnet er nach', async () => {
    // Die Spule reicht für den letzten von beiden nicht: erst 1, umsortiert 2.
    api.forecast.mockImplementation(answer({}, ids => ({ [ids[ids.length - 1]]: { state: 'short', trays: [1] } })))
    await computePlan([job(1, 1), job(2, 9), job(3, 2)], night, now)
    expect(api.forecast.mock.calls.length).toBeGreaterThan(2)
    expect(api.forecast.mock.calls.length).toBeLessThanOrEqual(4)
    for (const [ids] of api.forecast.mock.calls) expect([...ids].sort()).toEqual([1, 2, 3])
  })
})
