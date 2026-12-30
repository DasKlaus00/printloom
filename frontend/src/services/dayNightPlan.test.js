import { describe, expect, it } from 'vitest'
import { better, isNight, needsPerson, rate, suggestOrder, validNight } from './dayNightPlan'

const H = 3600
const night = { start: '22:00', end: '07:00' }
const at = (h, m = 0, d = 5) => new Date(2027, 0, d, h, m).getTime()     // Di, 5.1.2027
const j = (id, h, hand = false) => ({ id, sec: h * H, hand })
const woche = (start, end) => ({ operating_hours_enabled: true, operating_schedule: Array(7).fill({ enabled: true, start, end }) })

describe('Tag- und Nachtplan', () => {
  it('kurze am Tag, die langen über Nacht', () => {
    // 16 Uhr: 1 h, 2 h und 2 h passen vor 22 Uhr, danach die 9 h.
    expect(suggestOrder([j(1, 9), j(2, 2), j(3, 1), j(4, 2)], { startAt: at(16), night })).toEqual([3, 2, 4, 1])
  })
  it('nachts zuerst der längste', () => {
    expect(suggestOrder([j(1, 1), j(2, 5), j(3, 3)], { startAt: at(23), night })).toEqual([2, 3, 1])
  })
  it('passt abends nichts Kurzes mehr, beginnt der längste schon vorher', () => {
    expect(suggestOrder([j(1, 3), j(2, 10), j(3, 4)], { startAt: at(21), night })[0]).toBe(2)
  })
  it('was einen Menschen braucht, kommt an den Tag', () => {
    expect(suggestOrder([j(1, 1), j(2, 3, true), j(3, 8)], { startAt: at(16), night })).toEqual([2, 1, 3])
    // Beginnt es nachts, wartet der Handgriff bis zum Morgen, auch wenn er der längste ist.
    expect(suggestOrder([j(1, 9, true), j(2, 8)], { startAt: at(23), night })).toEqual([2, 1])
  })
  it('vor dem Ende der Betriebszeit startet ein langer Druck, kein kurzer', () => {
    // Nach 20 Uhr startet nichts mehr. Der 1-h-Druck um 19:30 ließe die Nacht leer.
    const settings = woche('08:00', '20:00')
    expect(suggestOrder([j(1, 1), j(2, 9), j(3, 1)], { startAt: at(19, 27), night, settings })).toEqual([2, 1, 3])
  })
  it('ohne Druckzeit ans Ende, in der alten Reihenfolge; nichts geht verloren', () => {
    expect(suggestOrder([j(1, 0), j(2, 2), j(3, 0), j(4, 1)], { startAt: at(9), night })).toEqual([4, 2, 1, 3])
    expect(suggestOrder([], { startAt: at(9), night })).toEqual([])
  })
  it('gleich lange behalten ihre Reihenfolge', () => {
    expect(suggestOrder([j(3, 1), j(1, 1), j(2, 1)], { startAt: at(9), night })).toEqual([3, 1, 2])
  })
  it('Nacht über Mitternacht und unsinnige Zeiten', () => {
    expect([at(21, 59), at(22), at(3), at(6, 59), at(7)].map(t => isNight(t, night))).toEqual([false, true, true, true, false])
    expect([{ start: '22:00', end: '22:00' }, { start: '', end: '07:00' }, { start: '25:00', end: '07:00' }, null].some(validNight)).toBe(false)
  })
})

describe('Bewertung', () => {
  const f = (id, x = {}) => ({ id, plate: true, reason: null, ...x })
  it('wer braucht wann einen Menschen', () => {
    expect(needsPerson(f(1), { state: 'ok' })).toBe(null)
    expect(needsPerson(f(1), { state: 'unknown' })).toBe(null)
    expect(needsPerson(f(1), { state: 'short' })).toBe('during')
    expect(needsPerson(f(1), { state: 'no_material' })).toBe('before')
    expect(needsPerson(f(1, { plate: false }))).toBe('before')
    expect(needsPerson(f(1, { reason: 'by_hand' }))).toBe('after')
    expect(needsPerson(f(1, { reason: 'rack_full' }), null, 'pause')).toBe('after')
    expect(needsPerson(f(1, { reason: 'rack_full' }), null, 'skip')).toBe(null)
    expect(needsPerson(f(1, { reason: 'too_tall', plate: false }))).toBe(null)
  })
  it('zählt Wechsel und Halte in der Nacht', () => {
    const rows = [{ id: 1, startAt: at(21), endAt: at(23) }, { id: 2, startAt: at(23, 3), endAt: at(8, 0, 6) }]
    const r = rate(rows, { jobs: [f(1, { reason: 'by_hand' }), f(2)], full: 'pause' }, night)
    expect([r.swaps, r.stops, r.finishAt]).toEqual([1, 1, at(8, 0, 6)])
    expect(r.rows.map(x => [x.night, x.stop])).toEqual([[false, true], [true, false]])
  })
  it('reicht die Spule nicht, hält jeder Druck, der in die Nacht läuft', () => {
    const forecast = { jobs: [f(1), f(2)], spools: { 1: { state: 'short' }, 2: { state: 'short' } } }
    const r = rate([{ id: 1, startAt: at(9), endAt: at(19) }, { id: 2, startAt: at(20), endAt: at(6, 0, 6) }], forecast, night)
    expect(r.rows.map(x => x.stop)).toEqual([false, true])
  })
  it('unbekannte Zeiten zählen nicht als 0', () => {
    const r = rate([{ id: 1, startAt: at(23), endAt: at(23), unsure: true }, { id: 2, startAt: at(23, 3), endAt: at(23, 9), unsure: true }],
      { jobs: [f(1), f(2)] }, night)
    expect([r.swaps, r.stops, r.open, r.finishAt]).toEqual([0, 0, 2, null])
    expect(better({ stops: 0, swaps: 0, open: 1 }, { stops: 1, swaps: 1, open: 2 })).toBe(false)
  })
  it('besser heißt: weniger Halte, dann weniger Wechsel, dann deutlich früher fertig', () => {
    const v = (stops, swaps, finishAt = at(9)) => ({ stops, swaps, finishAt })
    expect(better(v(0, 5), v(1, 0))).toBe(true)
    expect(better(v(0, 1), v(0, 2))).toBe(true)
    expect(better(v(0, 1, at(8)), v(0, 1, at(9)))).toBe(true)
    expect(better(v(0, 1, at(8, 58)), v(0, 1, at(9)))).toBe(false)
    expect(better(v(0, 2, at(8)), v(0, 1))).toBe(false)
  })
})
