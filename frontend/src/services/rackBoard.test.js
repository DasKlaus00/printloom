/* Regal-Ansicht. Die gemischte Anlage ist dieselbe Datei, die das Backend prüft
   (backend/tests/test_regal_gemischt.py). */
import { describe, it, expect } from 'vitest'
import { rackBoard, slotRange, slotActions, slotChange, endSlots } from './rackBoard'
import fixture from '../../../backend/tests/fixtures/regal_gemischt.json'

const klon = (x) => JSON.parse(JSON.stringify(x))

// Wie GET /api/rack-manager/ (Auszug)
function gemischt() {
  const d = klon(fixture.regal)
  return { ...d, mixed: true, covered: {}, racks: [
    { nr: 1, rack_type: 'standard', content: 'both', slots: 6, slot_height_mm: 50, magazine_slot: 7 },
    { nr: 2, rack_type: 'standard', content: 'none', slots: 6, slot_height_mm: 50, magazine_slot: 7 },
    { nr: 3, rack_type: 'compact', content: 'empty', slots: 23, slot_height_mm: 16, magazine_slot: 0 }] }
}
const kurz = (r) => r.blocks.map(b => [b.kind, ...slotRange(b)])

describe('rackBoard', () => {
  it('zeigt jedes Regal in seiner Bauart, „Kein Regal“ fehlt', () => {
    const [r1, r3] = rackBoard(gemischt())
    expect([r1.nr, r1.compact, r1.magazine, r1.marks, r1.blocks.length]).toEqual([1, false, 4, false, 6])
    expect(r1.blocks[0].slots).toEqual(['1-6'])                    // oben das höchste Fach
    expect([r3.nr, r3.compact, r3.magazine, r3.marks, r3.plates]).toEqual([3, true, null, true, 18])
    expect(kurz(r3)).toEqual([['plate', 1, 18], ['free', 19, 23]])  // Fach 1 oben
  })

  it('ein hoher Druck ist ein Block über alle seine Fächer', () => {
    const d = gemischt()
    Object.assign(d.slots['1-1'], { status: 'done', file_name: 'Vase.3mf', object_height_mm: 150 })
    d.covered = { '1-2': '1-1', '1-3': '1-1' }
    const block = rackBoard(d)[0].blocks.at(-1)
    expect([block.kind, block.base, block.name, slotRange(block)]).toEqual(['done', '1-1', 'Vase', [1, 3]])
  })

  it('kommende Drucke stehen mit Nummer im vorhergesagten Fach', () => {
    const jobs = [{ id: 7, status: 'printing', slot: '1-1', fileName: 'a.3mf' }, { id: 9, status: 'pending', slot: '1-0', fileName: 'b.3mf' }]
    const forecast = { jobs: [{ id: 7, slot: '1-1', covers: [] }, { id: 9, slot: '1-2', covers: ['1-3'] }, { id: 11, slot: null, covers: [] }] }
    const d = gemischt()
    d.slots['1-1'].status = 'printing'
    const [r1] = rackBoard(d, { jobs, forecast, running: true, numbers: { 7: 1, 9: 2 } })
    expect(kurz(r1)).toEqual([['free', 6, 6], ['free', 5, 5], ['free', 4, 4], ['ghost', 2, 3], ['active', 1, 1]])
    expect([r1.blocks[3].name, r1.blocks[3].no, r1.blocks[3].base]).toEqual(['b', 2, '1-2'])
  })

  it('was im Fach liegt, geht vor der Vorhersage', () => {
    const d = gemischt()
    d.slots['1-1'].status = 'locked'
    const forecast = { jobs: [{ id: 1, slot: '1-1', covers: [] }] }
    expect(rackBoard(d, { jobs: [{ id: 1, status: 'pending', fileName: 'x' }], forecast })[0].blocks.at(-1).kind).toBe('locked')
  })

  it('steht die Farm, ist ein „druckt“-Fach hängengeblieben und lässt sich leeren', () => {
    const d = gemischt()
    d.slots['1-1'].status = 'printing'
    expect(rackBoard(d, { running: true })[0].blocks.at(-1).kind).toBe('active')
    const b = rackBoard(d)[0].blocks.at(-1)
    expect([b.kind, slotActions(b.kind, { marks: false }).clear]).toEqual(['stuck', true])
  })

  it('zwei Drucke übereinander bleiben zwei Blöcke', () => {
    const d = gemischt()
    for (const k of ['1-1', '1-2']) Object.assign(d.slots[k], { status: 'done', file_name: 'x' })
    expect(kurz(rackBoard(d)[0]).slice(-2)).toEqual([['done', 2, 2], ['done', 1, 1]])
  })

  it('ohne Daten nichts', () => expect(rackBoard(null)).toEqual([]))
})

describe('slotActions', () => {
  it('im laufenden Druck geht nichts', () => {
    expect(Object.values(slotActions('active', { marks: true })).some(Boolean)).toBe(false)
  })
  it('leere Platten nur, wo der Arm welche holt', () => {
    expect([slotActions('free', { marks: true }).plate, slotActions('free', { marks: false }).plate]).toEqual([true, false])
  })
})

describe('gesperrt und belegt', () => {
  const r1 = (d, o) => rackBoard(d, o)[0]

  it('ein gesperrtes Fach ist „off“, ein belegtes „locked“ mit Höhe', () => {
    const d = gemischt()
    d.slots['1-6'].status = 'off'
    Object.assign(d.slots['1-1'], { status: 'locked', object_height_mm: 120 })
    d.covered = { '1-2': '1-1', '1-3': '1-1' }
    const { blocks } = r1(d)
    expect([blocks[0].kind, blocks[0].base]).toEqual(['off', null])
    const unten = blocks.at(-1)
    expect([unten.kind, unten.base, unten.mm, slotRange(unten)]).toEqual(['locked', '1-1', 120, [1, 3]])
  })

  it('ragt etwas in ein gesperrtes Fach, steht der Verursacher da und das Fach bleibt freizugeben', () => {
    const d = gemischt()
    Object.assign(d.slots['1-1'], { status: 'done', file_name: 'Vase.3mf' })
    d.slots['1-2'].status = 'off'
    d.covered = { '1-2': '1-1' }
    const block = r1(d).blocks.at(-1)
    expect([block.kind, block.name, block.offs]).toEqual(['done', 'Vase', ['1-2']])
  })

  it('auch über die Vorhersage hinweg', () => {
    const d = gemischt()
    d.slots['1-2'].status = 'off'
    const forecast = { jobs: [{ id: 1, slot: '1-1', covers: ['1-2'] }] }
    const block = r1(d, { jobs: [{ id: 1, status: 'pending', fileName: 'x' }], forecast }).blocks.at(-1)
    expect([block.kind, block.offs]).toEqual(['ghost', ['1-2']])
  })

  it('eine leere Platte unter einem belegten Block bleibt erreichbar', () => {
    const d = gemischt()
    Object.assign(d.slots['3-2'], { status: 'locked', object_height_mm: 30 })
    d.covered = { '3-1': '3-2' }
    const block = rackBoard(d)[1].blocks[0]
    expect([block.kind, block.base, block.plateSlots]).toEqual(['locked', '3-2', ['3-1']])
  })

  it('sperren nur ohne leere Platte, freigeben bei „off“ und „locked“', () => {
    const m = { marks: true }
    expect(slotActions('plate', m).lockBlocked).toBe(true)
    expect(slotActions('ghost', m, true).lockBlocked).toBe(true)
    expect([slotActions('free', m).lock, slotActions('free', m).lockBlocked]).toEqual([true, false])
    expect([slotActions('locked', m).unlock, slotActions('locked', m).lock]).toEqual([true, true])
    expect(slotActions('off', m)).toMatchObject({ unlock: true, lock: false, occupy: true, plate: false })
  })

  it('schickt nur den Status', () => {
    for (const s of ['off', 'locked', 'free']) expect(slotChange(s, '1-1').body).toEqual({ status: s })
  })
})

describe('endSlots', () => {
  it('erstes und letztes Fach je Regal, „Kein Regal“ fehlt', () => {
    expect(endSlots(gemischt()).map(r => [r.nr, r.compact, r.slots.map(s => s.n)]))
      .toEqual([[1, false, [1, 6]], [3, true, [1, 23]]])
  })

  it('liest den Fachstatus und sperrt den Schalter bei Platte und Belegung', () => {
    const d = gemischt()
    d.slots['1-6'].status = 'off'
    Object.assign(d.slots['1-1'], { status: 'done' })
    const [a, b] = endSlots(d)
    expect(a.slots.map(s => [s.on, s.blocked])).toEqual([[false, 'busy'], [true, '']])
    expect(b.slots.map(s => [s.on, s.blocked])).toEqual([[false, 'plate'], [false, '']])
  })

  it('ein hineinragender Druck sperrt den Schalter, Entsperren geht trotzdem', () => {
    const d = gemischt()
    Object.assign(d.slots['1-1'], { status: 'done' })
    d.covered = { '1-6': '1-1' }
    expect(endSlots(d)[0].slots[1].blocked).toBe('busy')
    d.slots['1-6'].status = 'off'
    expect(endSlots(d)[0].slots[1]).toMatchObject({ on: true, blocked: '' })
  })
})
