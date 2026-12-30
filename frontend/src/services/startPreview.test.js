import { describe, expect, it } from 'vitest'
import { jobTitle, previewRows } from './startPreview'
import { CHANGEOVER_SEC, queueTimeline } from './useQueueEta'

const NOW = new Date(2026, 11, 30, 10, 0).getTime()
const job = (id, more = {}) => ({ id, fileId: id, fileName: `teil${id}.gcode.3mf`, status: 'pending', ...more })
const f = (id, more = {}) => ({ id, slot: `1-${id}`, covers: [], plate: true, source: '3-1', magazine: false, reason: null, ...more })
const meta = (id) => (id === 9 ? null : { time_seconds: 3600 })

describe('queueTimeline', () => {
  it('reiht die Drucke hintereinander, mit Plattenwechsel', () => {
    const t = queueTimeline([job(1), job(2)], meta, {}, {}, NOW)
    expect(t.rows[1].endAt - NOW).toBe(2 * (3600 + CHANGEOVER_SEC) * 1000)
    expect(t.totalSec).toBe(2 * (3600 + CHANGEOVER_SEC))
  })
  it('nach einem Druck ohne bekannte Zeit ist jede Uhrzeit unsicher', () => {
    const t = queueTimeline([job(1), job(9), job(2)], meta, {}, {}, NOW)
    expect(t.rows.map(r => r.unsure)).toEqual([false, true, true])
  })
  it('wartet auf die Betriebszeit', () => {
    const tag = { enabled: true, start: '12:00', end: '18:00' }
    const t = queueTimeline([job(1)], meta, {}, { operating_hours_enabled: true, operating_schedule: Array(7).fill(tag) }, NOW)
    expect(new Date(t.rows[0].startAt).getHours()).toBe(12)
  })
})

describe('previewRows', () => {
  const rows = (jobs, plan) => previewRows(jobs, { jobs: plan }, queueTimeline(jobs, meta, {}, {}, NOW), { 1: 1, 2: 2, 3: 3 })
  it('nennt Fach, Quelle und Ende', () => {
    const [r] = rows([job(1)], [f(1)])
    expect(r).toMatchObject({ no: 1, name: 'teil1', slot: '1-1', source: '3-1', issues: [] })
    expect(r.endAt).toBeGreaterThan(NOW)
  })
  it('nennt keine Uhrzeit, sobald ein Mensch eingreifen muss', () => {
    const r = rows([job(1), job(2), job(3)], [f(1), f(2, { slot: null, reason: 'rack_full' }), f(3, { slot: null, reason: 'after_full' })])
    expect(r.map(x => !!x.endAt)).toEqual([true, true, false])
    expect(r[2].issues).toHaveLength(1)
  })
  it('sagt, wenn die Platte fehlt', () => {
    const [r] = rows([job(1)], [f(1, { plate: false, source: null })])
    expect(r.issues[0]).toContain('leere Platte')
    expect(r.endAt).toBeNull()
  })
  it('sagt bei vollem Regal, was eingestellt ist', () => {
    const full = f(1, { slot: null, reason: 'rack_full' })
    const text = (mode) => previewRows([job(1)], { jobs: [full], full: mode }, null)[0].issues[1]
    expect(text('stop')).toContain('stoppt')
    expect(text('defer')).toContain('startet der Druck nicht')
    expect(text(undefined)).toContain('wartet im Drucker')
  })
  it('zeigt nur, was die Vorhersage kennt', () => expect(rows([job(1), job(2, { status: 'error' })], [f(1)])).toHaveLength(1))
})

describe('Titel eines Auftrags', () => {
  it('ohne Endung, bei mehreren Platten mit der Platte', () => {
    expect(jobTitle({ fileName: 'Dose.gcode.3mf', plate: 1, plateTotal: 1 })).toBe('Dose')
    expect(jobTitle({ fileName: 'Teil.v2.gcode', plate: 2, plateTotal: 3 })).toBe('Teil.v2 (P2/3)')
    expect(jobTitle({})).toBe('')
  })
})
