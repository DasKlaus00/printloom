/* Alte Stände, Aussetzer und doppelte Abfragen: die echten Bauteile, nur der Server ist ersetzt. */
import '../test/fakeDom'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { changedRackFields, rackKind } from './rackForm'
import { watchArm } from '../components/PlateTarget'
import { useFarmPrinters, PRINTER_FAILURES } from '../components/PrinterOverview'
import RackSettings from '../components/RackSettings'
import QuickPrint from '../components/farm/QuickPrint'
import { useTodo } from './useTodo'

const server = vi.hoisted(() => ({ calls: [], answers: {} }))

vi.mock('./api', async (importOriginal) => {
  const real = await importOriginal()
  const fake = (name, methods) => Object.fromEntries(Object.entries(methods).map(([method, fn]) => [method,
    /Url$/.test(method) ? () => '/test' : async (...args) => {
      const call = `${name}.${method}`
      server.calls.push([call, ...args])
      const answer = server.answers[call]
      return { data: typeof answer === 'function' ? answer(...args) : answer ?? {} }
    }]))
  return Object.fromEntries(Object.entries(real).map(([key, value]) => [key,
    key.endsWith('Service') ? fake(key.replace(/Service$/, ''), value) : value]))
})

const called = (name) => server.calls.filter(c => c[0] === name)
const fails = () => { throw Object.assign(new Error('Network Error'), { code: 'ERR_NETWORK' }) }
const tick = (ms = 0) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })

let root = null
let container = null
async function mount(element) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => root.render(element))
  await tick(10)
}

const props = (el) => el[Object.keys(el).find(k => k.startsWith('__reactProps$'))] ?? {}
const all = (el = document.body, out = []) => { out.push(el); el.children.forEach(c => all(c, out)); return out }
const button = (text) => all().find(el => el.tagName === 'BUTTON' && el.textContent.includes(text))
const click = async (text) => { await act(async () => { await props(button(text)).onClick({}) }); await tick(10) }

beforeEach(() => { vi.useFakeTimers(); server.calls.length = 0; server.answers = {} })
afterEach(async () => {
  if (root) await act(async () => root.unmount())
  root = null
  container?.remove()
  vi.useRealTimers()
})

describe('Arm-Abfrage für „Liegt drin“', () => {
  it('zwei Anzeigen, eine Abfrage; nach dem Schließen keine', async () => {
    server.answers['autofarm.getStatus'] = { arm_moving: false }
    const seen = [[], []]
    const stops = seen.map(list => watchArm(v => list.push(v)))
    await tick(4000)
    expect(called('autofarm.getStatus')).toHaveLength(3)
    expect(seen.map(l => l.at(-1))).toEqual([false, false])
    stops.forEach(stop => stop())
    await tick(10000)
    expect(called('autofarm.getStatus')).toHaveLength(3)
  })
})

describe('Drucker-Panel', () => {
  it('ein Aussetzer lässt den letzten Stand stehen, mehrere nicht', async () => {
    server.answers['autofarm.farmPrinters'] = { printers: [{ id: 1 }] }
    let data
    const Probe = () => { data = useFarmPrinters().data; return null }
    await mount(createElement(Probe))
    server.answers['autofarm.farmPrinters'] = fails
    await tick(5000)
    expect(data?.printers).toHaveLength(1)
    await tick(5000 * (PRINTER_FAILURES - 1))
    expect(data).toBe(null)
  })
})

describe('Zu tun: nach einem Fehler', () => {
  it('versucht es verzögert noch einmal', async () => {
    server.answers['autofarm.forecast'] = fails
    server.answers['rackManager.getAll'] = { slots: {} }
    let todo
    const Probe = () => { todo = useTodo(null).todo; return null }
    await mount(createElement(Probe))
    await tick(1000)
    expect(todo.unknown.map(u => u.title)).toContain('Vorschau unbekannt.')
    server.answers['autofarm.forecast'] = { jobs: [], spools: {} }
    await tick(15000)
    await tick(1000)
    expect(todo.unknown.map(u => u.title)).not.toContain('Vorschau unbekannt.')
  })
})

describe('Schnell-Druck: Erneut versuchen', () => {
  it('fragt die Farm neu und startet bei laufender Farm nichts ohne Halten', async () => {
    let running = false
    server.answers = {
      'autofarm.getCompleted': { items: [{ fileId: 3, plate: 1 }] },
      'file.listFiles': { files: [{ id: 3, original_filename: 'halter.3mf' }] },
      'file.crashCheck': { crash_risk: false },
      'autofarm.getStatus': () => ({ running }),
      'autofarm.getQueue': [],
      'autofarm.addJobs': () => { throw Object.assign(new Error('422'), { response: { status: 422, data: {} } }) },
    }
    await mount(createElement(QuickPrint, { running: false }))
    await click('+ halter')
    expect(called('autofarm.addJobs')).toHaveLength(1)
    running = true
    await click('Erneut versuchen')
    expect(called('autofarm.addJobs')).toHaveLength(1)
    expect(button('Einreihen')).toBeTruthy()
  })
})

const rackData = (over = {}) => ({
  num_racks: 2, slots_per_rack: 6, slot_height_mm: 50, slot_tolerance_mm: 20, height_margin_pct: 15,
  slot_stacked_pct: 50, magazine_slot: 7, magazine_defaults: [4, 4], rack_type: 'standard', mixed: false,
  racks: [{ rack_type: 'standard' }, { rack_type: 'standard' }], slots: {}, limits: {}, config_revision: 'a', ...over,
})
const field = (value) => all().find(el => el.tagName === 'INPUT' && String(props(el).value) === value)
const type = async (from, to) => {
  const wrapper = all().find(el => props(el).onChangeCapture)
  await act(async () => { props(wrapper).onChangeCapture({}); props(field(from)).onChange({ target: { value: to } }) })
}
const saved = async () => { await act(async () => { window.dispatchEvent(new CustomEvent('printloom:rackConfigSaved')) }); await tick(10) }

describe('Regal-Einstellungen', () => {
  let stand
  beforeEach(() => {
    stand = rackData()
    server.answers = {
      'rackManager.getAll': () => stand,
      'control.getGeometry': { geometry: {} },
      'rackManager.updateConfig': { config_revision: 'z' },
    }
  })

  it('nur geänderte Felder, je Magazin auf den Stand von jetzt', () => {
    const base = { a: 1, b: 2, magazine_defaults: [4, 4] }
    expect(changedRackFields({ a: 1, b: 3, magazine_defaults: [4, 4] }, base, {})).toEqual({ b: 3 })
    expect(changedRackFields({ ...base, magazine_defaults: [4, 5] }, base, { magazine_defaults: [2, 4] }))
      .toEqual({ magazine_defaults: [2, 5] })
    expect(rackKind(rackData())).toBe(rackKind(rackData({ num_racks: 3, slot_height_mm: 16 })))
    expect(rackKind(rackData())).not.toBe(rackKind(rackData({ rack_type: 'compact' })))
  })

  it('ohne Getipptes wird eine Änderung von anderswo neu geladen', async () => {
    await mount(createElement(RackSettings, {}))
    stand = rackData({ slot_height_mm: 60, config_revision: 'b' })
    await saved()
    expect(field('60')).toBeTruthy()
  })

  it('Getipptes bleibt, mit Hinweis; gespeichert wird nur das Geänderte', async () => {
    await mount(createElement(RackSettings, {}))
    await type('20', '25')
    stand = rackData({ slot_height_mm: 60, config_revision: 'b' })
    await saved()
    expect(field('25')).toBeTruthy()
    expect(document.body.textContent).toContain('anderswo geändert')
    await click('Speichern')
    expect(called('rackManager.updateConfig')[0].slice(1)).toEqual([{ slot_tolerance_mm: 25 }, 'b'])
  })

  it('unbemerkt geändert: erst Hinweis, nichts geschrieben', async () => {
    await mount(createElement(RackSettings, {}))
    await type('20', '25')
    stand = rackData({ config_revision: 'b' })
    await click('Speichern')
    expect(called('rackManager.updateConfig')).toHaveLength(0)
  })

  it('Bauart geändert: Speichern wird abgelehnt und neu geladen', async () => {
    await mount(createElement(RackSettings, {}))
    await type('20', '25')
    stand = rackData({ rack_type: 'compact', racks: [{ rack_type: 'compact' }], config_revision: 'b' })
    await click('Speichern')
    expect(called('rackManager.updateConfig')).toHaveLength(0)
    expect(field('25')).toBeFalsy()
  })

  it('Höhen-Toleranz gibt es auch beim Kompakt-Regal', async () => {
    stand = rackData({ rack_type: 'compact', racks: [{ rack_type: 'compact' }], magazine_slot: 0 })
    await mount(createElement(RackSettings, {}))
    await click('Höhen-Toleranz speichern')
    expect(called('rackManager.updateConfig')).toHaveLength(0)        // unverändert: nichts schreiben
    expect(field('15')).toBeTruthy()
  })
})
