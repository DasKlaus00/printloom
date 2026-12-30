import { describe, it, expect, vi } from 'vitest'
import { crashState, enqueueOnce, farmState, plateCount, printable, recentPrints } from './quickPrint'

// Antworten in der Form der echten Endpunkte.
const job = (id, fileId, plate = null) => ({ id, fileId, plate, status: 'pending', fileName: 'teil.gcode.3mf' })
function server(jobs = []) {
  const api = {
    jobs: [...jobs], next: 10,
    getQueue: vi.fn(async () => ({ data: [...api.jobs] })),
    addJobs: vi.fn(async ({ fileId, plate }) => { api.jobs.push(job(api.next++, fileId, plate ?? null)); return { data: { ids: [api.next - 1] } } }),
  }
  return api
}
const rejected = { response: { status: 422, data: { detail: 'Anzahl 1 bis 50' } } }
const lost = Object.assign(new Error('timeout of 45000ms exceeded'), { code: 'ECONNABORTED' })

describe('enqueueOnce', () => {
  it('reiht einmal ein, ohne Platte alle Platten wie die Bibliothek', async () => {
    const api = server([job(1, 7)])
    expect(await enqueueOnce(api, { fileId: 7 })).toEqual({ state: 'added' })
    expect(api.addJobs).toHaveBeenCalledWith({ fileId: 7 })
  })
  it('meldet eine Ablehnung des Servers', async () => {
    const api = server()
    api.addJobs.mockRejectedValue(rejected)
    expect(await enqueueOnce(api, { fileId: 7 })).toMatchObject({ state: 'failed', error: rejected, before: [] })
  })
  it('keine Antwort, aber angekommen: gilt als eingereiht', async () => {
    const api = server()
    api.addJobs.mockImplementation(async () => { api.jobs.push(job(11, 7)); throw lost })
    expect(await enqueueOnce(api, { fileId: 7 })).toEqual({ state: 'added' })
  })
  it('ein neuer Versuch reiht nie doppelt ein', async () => {
    const api = server([job(1, 7)])
    api.getQueue.mockResolvedValueOnce({ data: [job(1, 7)] }).mockRejectedValueOnce(lost)
    api.addJobs.mockImplementationOnce(async () => { api.jobs.push(job(11, 7)); throw lost })
    const first = await enqueueOnce(api, { fileId: 7 })
    expect(first).toEqual({ state: 'unknown', before: [1] })
    expect(await enqueueOnce(api, { fileId: 7, before: first.before })).toEqual({ state: 'added' })
    expect(api.addJobs).toHaveBeenCalledTimes(1)
  })
  it('ohne lesbare Warteschlange wird nichts abgeschickt', async () => {
    const api = server()
    api.getQueue.mockRejectedValue(lost)
    expect((await enqueueOnce(api, { fileId: 7 })).state).toBe('failed')
    expect((await enqueueOnce(api, { fileId: 7, before: [] })).state).toBe('unknown')
    expect(api.addJobs).not.toHaveBeenCalled()
  })
})

describe('vor dem Einreihen', () => {
  it('nur eine sicher stehende Farm zählt als aus', async () => {
    const of = (data) => farmState({ getStatus: async () => ({ data }) })
    expect(await of({ running: false })).toBe('off')
    expect(await of({ running: true, paused: true })).toBe('running')
    expect(await of({})).toBe('running')
    expect(await farmState({ getStatus: async () => { throw lost } })).toBe('unknown')
  })
  it('nicht geprüft ist nie ok', async () => {
    const of = (data) => crashState({ crashCheck: async () => ({ data }) }, 1, null)
    expect(await of({ crash_risk: false, max_z_mm: 20 })).toBe('ok')
    expect(await of({ crash_risk: true })).toBe('risk')
    expect(await of({ crash_risk: false, unknown: true })).toBe('unknown')
    expect(await crashState({ crashCheck: async () => { throw lost } }, 1, null)).toBe('unknown')
  })
  it('nur druckbare Dateien', () => {
    expect(['a.gcode.3mf', 'b.GCODE', 'c.stl', 'd.txt'].map(printable)).toEqual([true, true, false, false])
  })
  it('zuletzt gedruckt: je Datei und Platte einmal, nur noch vorhandene', () => {
    const files = [{ id: 1, original_filename: 'a.3mf' }, { id: 2, original_filename: 'b.gcode' }]
    const history = [{ fileId: 1, plate: 2 }, { fileId: 1, plate: 2 }, { fileId: 9 }, { fileId: 2 }, { fileId: 1, plate: 1 }]
    expect(recentPrints(history, files).map(r => r.key)).toEqual(['1:2', '2:', '1:1'])
    expect(recentPrints(history, files, 1)).toHaveLength(1)
  })
})

describe('Serverfehler und Platten', () => {
  const crashed = { response: { status: 500, data: {} } }
  it('5xx: nachsehen statt „nicht in der Warteschlange“ behaupten', async () => {
    const api = server()
    api.addJobs.mockRejectedValueOnce(crashed)
    expect(await enqueueOnce(api, { fileId: 7 })).toEqual({ state: 'unknown', before: [] })
    api.addJobs.mockImplementationOnce(async () => { api.jobs.push(job(11, 7)); throw crashed })
    expect(await enqueueOnce(api, { fileId: 7 })).toEqual({ state: 'added' })
  })
  it('nennt die Zahl der Platten, unbekannt bleibt unbekannt', async () => {
    const of = (data) => ({ getQuickMeta: async () => ({ data }) })
    expect(await plateCount(of({ plate_count: 3 }), { fileId: 1, fileName: 'a.3mf', plate: null })).toBe(3)
    expect(await plateCount(of({ plate_count: 0 }), { fileId: 1, fileName: 'a.3mf', plate: null })).toBe(null)
    expect(await plateCount(of({}), { fileId: 1, fileName: 'a.gcode', plate: null })).toBe(1)
    expect(await plateCount(of({ plate_count: 3 }), { fileId: 1, fileName: 'a.3mf', plate: 2 })).toBe(1)
    expect(await plateCount({ getQuickMeta: async () => { throw lost } }, { fileId: 1, fileName: 'a.3mf', plate: null })).toBe(null)
  })
})
