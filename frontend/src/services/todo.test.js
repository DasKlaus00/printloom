import { describe, it, expect } from 'vitest'
import { buildTodo, todoSignature, GROUP_DONE_FROM } from './todo'

/* Formen wie vom Backend: GET /autofarm/status, /rack-manager/, /autofarm/forecast?spools=true,
   /system/maintenance. */
const job = (over = {}) => ({ id: 1, fileId: 7, fileName: 'teil.3mf', plate: null, slot: '1-0', status: 'pending',
  object_height_mm: 40, ...over })
const status = (over = {}) => ({ running: false, paused: false, error: null, error_class: null, error_help: null,
  full_help: null, recovery: null, bed: 'empty', arm: { holding: 'none', from: '' }, current_job_id: null, jobs: [], ...over })
const rack = (done = [], over = {}) => ({
  plates_open: 0, plate_target: null, magazine_count: 4, magazine_total: 4,
  slots: Object.fromEntries(['1-1', '1-2', '1-3', '1-4', '1-5', '1-6'].map(k => [k, done.includes(k)
    ? { status: 'done', file_name: `${k}.3mf`, object_height_mm: 30 } : { status: 'free', file_name: null }])),
  ...over,
})
const forecast = (over = {}) => ({ jobs: [], missing_plates: 0, no_slot: 0, full: 'pause', full_help: null, spools: {}, ...over })
const maintenance = (due = false) => ({ moves: 10, hours: 2, due: due ? 1 : 0,
  items: [{ id: 1, name: 'OTTOeject', unit: 'moves', every: 5, used: 10, left: -5, due, done_at: null }] })
const calm = () => ({ status: status(), rack: rack(), forecast: forecast(), maintenance: maintenance() })
const keys = (t) => t.items.map(i => i.key)
const help = (cls, title = 'Titel', fix = 'Handgriff') => ({ class: cls, title, fix, actions: ['resume', 'stop'], note: null })

describe('Zu tun', () => {
  it('nichts wartet: leer, Zahl 0, nichts unbekannt', () => {
    const t = buildTodo(calm())
    expect(t).toMatchObject({ count: 0, items: [], unknown: [], loading: false })
  })

  it('unbekannt ist nicht „nichts zu tun“', () => {
    const t = buildTodo()
    expect(t.loading).toBe(true)
    expect(t.unknown.map(u => u.title)).toContain('Regal-Stand unbekannt.')
    expect(buildTodo({ ...calm(), rack: null }).unknown).toHaveLength(1)
  })

  it('Reihenfolge: hält jetzt, hält bald, Rest', () => {
    const t = buildTodo({
      ...calm(),
      status: status({ running: true, paused: true, error_help: help('magazine_empty'),
        jobs: [job({ id: 1, status: 'error' }), job({ id: 2, deferred: { class: 'ams_unmatched', reason: 'kein passendes Material' } })] }),
      rack: rack(['1-2']), maintenance: maintenance(true), forecast: forecast({ missing_plates: 1 }),
    })
    expect(t.items.map(i => i.rank)).toEqual([...t.items.map(i => i.rank)].sort())
    expect(keys(t)[0]).toBe('halt:magazine_empty')
    expect(keys(t)).toContain('filament:2')
    expect(keys(t)).toEqual(expect.arrayContaining(['done:1-2', 'error:1', 'maintenance:1']))
    expect(keys(t)).not.toContain('no-plates')           // steht schon als Halt oben
    expect(t.urgent).toEqual(['halt:magazine_empty'])
    expect(t.count).toBe(t.items.length)
  })

  it('Pause ohne Fehlerkarte ist eine eigene Zeile, mit Fehlerkarte nicht', () => {
    expect(keys(buildTodo({ ...calm(), status: status({ running: true, paused: true }) }))).toEqual(['paused'])
    const t = buildTodo({ ...calm(), status: status({ running: true, paused: true, error_help: help('hms') }) })
    expect(keys(t)).toEqual(['halt:hms'])
  })

  it('Wiederherstellung nach Neustart, außer die Fehlerkarte klärt sie selbst', () => {
    const recovery = { running: true, arm: { holding: 'printed', from: '' }, bed: 'empty' }
    const t = buildTodo({ ...calm(), status: status({ recovery }) })
    expect(t.items[0]).toMatchObject({ key: 'recovery', rank: 0, jump: 'recovery' })
    expect(t.items[0].lines.map(l => l.title)).toEqual(['Im Greifer hängt eine Platte mit einem FERTIGEN Druck'])
    const card = { ...help('gripper_full'), actions: ['return_plate', 'resume'] }
    expect(keys(buildTodo({ ...calm(), status: status({ recovery, error_help: card }) }))).toEqual(['halt:gripper_full'])
  })

  it('fertige Drucke je Fach, ab vier gemeinsam, jedes Fach bleibt einzeln', () => {
    const three = buildTodo({ ...calm(), rack: rack(['1-1', '1-2', '1-3']) })
    expect(keys(three)).toEqual(['done:1-1', 'done:1-2', 'done:1-3'])
    const many = ['1-1', '1-2', '1-3', '1-4', '1-5'].slice(0, GROUP_DONE_FROM + 1)
    const t = buildTodo({ ...calm(), rack: rack(many) })
    expect(keys(t)).toEqual(['done-group'])
    expect(t.items[0].items.map(r => r.slot)).toEqual(many)
    expect(t.count).toBe(many.length)
  })

  it('gerade entnommen: Zeile bleibt für „Rückgängig“, zählt aber nicht', () => {
    const t = buildTodo({ ...calm(), takenSlots: ['1-2'] })
    expect(t.items[0]).toMatchObject({ key: 'done:1-2', count: 0, item: { open: false } })
    expect(t.count).toBe(0)
  })

  it('Regal voll: das Fach, das Platz schafft, rückt nach vorn', () => {
    const full_help = { racks: [{ code: 'full', template: 'Regal {0} ist voll.', params: [1] }], take: { slot: '1-3', file_name: '1-3.3mf' }, swap: null, job: 1 }
    const t = buildTodo({ ...calm(), rack: rack(['1-1', '1-3']), forecast: forecast({ no_slot: 2, full_help }),
      status: status({ jobs: [job()] }) })
    expect(keys(t)).toEqual(['done:1-3', 'rack-full', 'done:1-1'])
    expect(t.items[1].lines[0]).toEqual({ title: 'Regal {0} ist voll.', args: [1] })
    const halted = buildTodo({ ...calm(), rack: rack(['1-3']), forecast: forecast({ no_slot: 2 }),
      status: status({ running: true, error_help: help('no_slot'), full_help }) })
    expect(halted.items.map(i => [i.key, i.rank])).toEqual([['halt:no_slot', 0], ['done:1-3', 0]])
  })

  it('leere Platte nachlegen und keine Platten mehr', () => {
    const open = buildTodo({ ...calm(), rack: rack([], { plates_open: 2, plate_target: '3-1' }) })
    expect(open.items[0]).toMatchObject({ key: 'plate', rank: 2 })
    const none = buildTodo({ ...calm(), forecast: forecast({ missing_plates: 3 }) })
    expect(none.items[0]).toMatchObject({ key: 'no-plates', rank: 1, jump: 'rack' })
    // Magazin leer, aber kein Druck wartet: niemand wird gebraucht
    expect(buildTodo({ ...calm(), rack: rack([], { magazine_count: 0 }) }).items).toEqual([])
    const blind = buildTodo({ ...calm(), forecast: null, rack: rack([], { magazine_count: 0 }), status: status({ jobs: [job()] }) })
    expect(keys(blind)).toEqual(['no-plates'])
  })

  it('Spulen: fehlt, reicht nicht, unbekannt wird genannt und nicht gezählt', () => {
    const t = buildTodo({ ...calm(), status: status({ jobs: [job({ id: 1 }), job({ id: 2 }), job({ id: 3 })] }),
      forecast: forecast({ spools: { 1: { state: 'short', trays: ['A2'] }, 2: { state: 'no_material', trays: [] }, 3: { state: 'unknown', trays: [] } } }) })
    expect(keys(t)).toEqual(['short:1', 'filament:2'])
    expect(t.items[0].lines[0].args).toEqual(['A2'])
    expect(t.unknown).toEqual([{ title: 'Filament-Stand für {0} Drucke unbekannt, nicht geprüft.', args: [1] }])
  })

  it('zurückgestellt und von Hand zu entnehmen', () => {
    const jobs = [job({ id: 1, status: 'printing', print_height_mm: 300 }),
      job({ id: 2, deferred: { class: 'no_slot', reason: 'kein freies Fach für 40 mm' } })]
    const t = buildTodo({ ...calm(), status: status({ running: true, jobs }), limit: 250 })
    expect(keys(t)).toEqual(['hand:1', 'deferred:2'])
    // Grenze unbekannt: keine Behauptung
    expect(keys(buildTodo({ ...calm(), status: status({ running: true, jobs }) }))).toEqual(['deferred:2'])
  })

  it('Fortschritt ändert die Kennung nicht (kein Nachladen), ein Statuswechsel schon', () => {
    const a = status({ running: true, jobs: [job({ status: 'printing', progress: 10 })] })
    const b = status({ running: true, jobs: [job({ status: 'printing', progress: 60 })] })
    expect(todoSignature(a)).toBe(todoSignature(b))
    expect(todoSignature(status({ running: true, jobs: [job({ status: 'done' })] }))).not.toBe(todoSignature(a))
  })
})

describe('Zu tun: nie „Nichts zu tun“, wenn etwas offen oder unbekannt ist', () => {
  const titles = (t) => t.unknown.map(u => u.title)

  it('ohne Vorschau ist nichts bekannt erledigt, bei laufendem Druck auch die Höhengrenze', () => {
    expect(titles(buildTodo({ ...calm(), forecast: null }))).toEqual(['Vorschau unbekannt.'])
    const printing = status({ running: true, jobs: [job({ status: 'printing', slot: '1-1', print_height_mm: 40 })] })
    expect(titles(buildTodo({ ...calm(), status: printing, forecast: null })))
      .toContain('Höhengrenze unbekannt: Ob der laufende Druck von Hand heraus muss, ist nicht geprüft.')
    expect(titles(buildTodo({ ...calm(), status: printing, limit: 200 }))).toEqual([])
  })

  it('Notaus hat eine Zeile', () => {
    const t = buildTodo({ ...calm(), emergency: true })
    expect(t.items[0]).toMatchObject({ key: 'estop', rank: 0 })
  })

  it('nötige Referenzfahrt hat eine Zeile', () => {
    expect(keys(buildTodo({ ...calm(), status: status({ needs_home: true }) }))).toEqual(['needs_home'])
    expect(todoSignature(status({ needs_home: true }))).not.toBe(todoSignature(status()))
  })
})

describe('Zu tun: Bestätigung nach Übernahme des Arms', () => {
  const stand = (over = {}) => ({ ...calm(), status: status({ arm_check: true, needs_home: true, ...over }) })

  it('steht ganz oben mit Weg zum Regal, ohne „wird referenziert“ daneben', () => {
    const t = buildTodo({ ...stand(), emergency: true })
    expect(t.items[0]).toMatchObject({ key: 'arm_check', rank: 0, jump: 'rack',
      head: { title: 'Ein anderes Printloom hat den Arm bewegt' } })
    expect(keys(t)).not.toContain('needs_home')
  })

  it('ersetzt den Halt desselben Grundes, andere Gründe bleiben', () => {
    const halt = (cls) => keys(buildTodo(stand({ running: true, paused: true, error_help: help(cls) })))
    expect(halt('arm_unchecked')).toEqual(['arm_check'])
    expect(halt('magazine_empty')).toEqual(['arm_check', 'halt:magazine_empty'])
  })

  it('löst ein neues Laden aus', () => {
    expect(todoSignature(status({ arm_check: true }))).not.toBe(todoSignature(status()))
  })
})
