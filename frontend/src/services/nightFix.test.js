import { describe, it, expect } from 'vitest'
import { hasNews, headline, loadSeen, previewLine, saveSeen } from './nightPlan'

const tr = (de, ...a) => a.reduce((s, x, i) => s.replaceAll(`{${i}}`, String(x)), de)
const ctx = { tr, trFarm: (t) => t, clock: () => '04:20 Uhr', name: (id) => `T${id}` }
/* Form wie GET /autofarm/night-plan. */
const plan = (over = {}) => ({ rows: [], stop: null, halt: null, unsure: null, spool_unknown: null, end: 'x', waits: false,
  farm: { state: 'running', title: null, error: null }, ...over })

describe('Vorschau und Zustand der Farm', () => {
  it('grün nur, wenn die Farm läuft und alles bekannt ist', () => {
    expect(previewLine(plan(), ctx)).toMatchObject({ tone: 'good', text: 'Läuft bis 04:20 Uhr durch.' })
    expect(previewLine(plan({ spool_unknown: 2 }), ctx).tone).toBe('warn')
    expect(previewLine(plan({ farm: undefined }), ctx).tone).toBe('plain')
  })
  it('Farm aus: „Wenn du jetzt startest“, nicht grün', () => {
    expect(previewLine(plan({ farm: { state: 'off', title: null, error: null } }), ctx))
      .toEqual({ tone: 'plain', text: 'Wenn du jetzt startest: Läuft bis 04:20 Uhr durch.', detail: '' })
  })
  it('Pause, Halt und Notaus: „Die Farm steht“ mit Grund', () => {
    for (const [state, extra, reason] of [
      ['paused', {}, 'Pausiert.'], ['halted', { title: 'Magazin leer' }, 'Magazin leer'],
      ['waiting', { error: 'Regal voll' }, 'Regal voll'], ['estop', {}, 'Notaus ausgelöst.']]) {
      const line = previewLine(plan({ farm: { state, title: null, error: null, ...extra } }), ctx)
      expect(line).toMatchObject({ tone: 'warn', text: `Die Farm steht: ${reason}` })
      expect(line.detail).toBe('Wenn sie weiterläuft: Läuft bis 04:20 Uhr durch.')
    }
  })
  it('der echte Stillstand steht vor dem harmlosen Halt', () => {
    const stop = { id: 1, kind: 'too_tall', at: null, continues: true, trays: [] }
    const halt = { id: 3, kind: 'no_plate', at: 'x', continues: false, trays: [] }
    const text = headline(plan({ stop, halt }), ctx)
    expect(text).toBe('Läuft bis 04:20 Uhr, danach fehlt eine leere Platte (für „T3“). Gleich zu Beginn: „T1“ passt in kein Regal und wird ausgelassen.')
    expect(headline(plan({ stop: halt, halt }), ctx)).toBe('Läuft bis 04:20 Uhr, danach fehlt eine leere Platte (für „T3“).')
  })
})

describe('Bericht', () => {
  const report = (farm) => ({ now: '2026-01-10T06:00:00+00:00', done: [], failed: [], open: [], farm })
  const store = (value) => { const m = { 'printloom.nightReport': value }; return { getItem: (k) => m[k] ?? null, setItem: (k, v) => { m[k] = v } } }
  it('Farm aus nach Notaus oder Fehler ist eine Neuigkeit, von Hand gestoppt nicht', () => {
    expect(hasNews(report({ state: 'off', stop_reason: 'Notaus', error: null }), {})).toBe(true)
    expect(hasNews(report({ state: 'off', stop_reason: null, error: 'Druck fehlgeschlagen' }), {})).toBe(true)
    expect(hasNews(report({ state: 'off', stop_reason: 'manual', error: null }), {})).toBe(false)
  })
  it('ein Notaus nach einem Stopp von Hand gilt nicht als schon gesehen', () => {
    const s = store(null)
    saveSeen(report({ state: 'off', stop_reason: 'manual', error: null }), s)
    expect(hasNews(report({ state: 'off', stop_reason: 'Notaus', error: null }), loadSeen(s))).toBe(true)
  })
  it('ein kaputter Zeitpunkt wird verworfen (der Server lehnt ihn ab)', () => {
    for (const bad of ['{"since":"gestern"}', '{"since":5}', '{"since":{}}', '{"since":"2026"}', '5', 'null', '{kaputt']) {
      expect(loadSeen(store(bad)).since, bad).toBeUndefined()
    }
    expect(loadSeen(store('{"since":"2026-01-10T06:00:00+00:00"}')).since).toBe('2026-01-10T06:00:00+00:00')
  })
})
