/* W30: Die zehn häufigsten Aufgaben brauchen höchstens drei Klicks.

   Gebaut wird die ECHTE App (Seiten, Panels, Tasten); ersetzt sind nur die Aufrufe an den Server.
   Jede Aufgabe klickt ihren Weg durch und muss danach beim Server angekommen sein. Wird eine
   Taste umbenannt oder entfernt, findet der Weg sie nicht mehr; kommt eine Rückfrage oder ein
   Zwischenschritt dazu, fehlt am Ende der Aufruf. Beides ist rot.

   Gezählt wird jede Betätigung; Halten zählt als eine, die Wahl im Datei-Fenster auch. Gilt für
   PC und Tablet (Leiste links sichtbar); am Handy kommt für einen Seitenwechsel „Menü“ dazu. */
import '../test/fakeDom'
import { describe, it, expect, vi, afterEach } from 'vitest'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'

const server = vi.hoisted(() => ({ calls: [], answers: {} }))

/* Die Namen kommen aus der echten api.js: Heißt ein Aufruf dort anders, ist er hier nicht da. */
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

/* ── Anlage: drei Kompakt-Regale, fünf fertige Drucke, zwei leere Platten, eine offen ── */
function rack() {
  const slots = {}
  for (const r of [1, 2, 3]) for (let n = 1; n <= 8; n++) slots[`${r}-${n}`] = { status: 'free' }
  for (const k of ['1-1', '1-2', '2-1', '2-2', '2-3']) slots[k] = { status: 'done', file_name: `Teil ${k}.3mf` }
  slots['3-1'].empty_plate = true
  slots['3-2'].empty_plate = true
  return {
    num_racks: 3, slots_per_rack: 8, slot_height_mm: 16, num_slots: 24, mixed: false, covered: {}, slots,
    magazine_slot: 0, magazine_count: 2, magazine_total: 3, plates_open: 1, plate_target: '3-3',
    racks: [1, 2, 3].map(nr => ({ nr, rack_type: 'compact', content: 'both', slots: 8, slot_height_mm: 16, magazine_slot: 0 })),
  }
}

const job = { id: 7, fileId: 3, fileName: 'Halter.3mf', status: 'pending', slot: '1-0', filaments: [], amsMap: '' }
const idle = { running: false, paused: false, idle: true, jobs: [], log: [], arm_moving: false,
  error: '', error_help: null, recovery: null, bed: 'empty' }

function scene(status = {}) {
  const farm = { ...idle, ...status }
  return {
    'device.listDevices': [{ id: 1, device_type: 'bambu_lab', name: 'Testdrucker' }],
    'autofarm.getFarmPrinter': { device_id: 1 },
    'autofarm.getStatus': farm,
    'autofarm.getQueue': [job],
    'autofarm.getSettings': { use_ams: false, poll_interval: 20, end_limit_mm: null },
    'autofarm.getCompleted': { items: [] },
    'autofarm.getHistory': [],
    'autofarm.nightPlan': { available: false },
    'autofarm.nightReport': {},
    'autofarm.farmPrinters': { printers: [] },
    'autofarm.forecast': { jobs: [], spools: {} },
    'autofarm.deleteJob': { jobs: [] },
    'autofarm.addJobs': { jobs: [job], ids: [8] },
    'rackManager.getAll': rack(),
    'rackManager.slotTaken': { undo: { token: 't', seconds: 10 } },
    'file.listFiles': { files: [] },
    'file.uploadFile': { id: 4 },
    'file.crashCheck': { crash_risk: false, unknown: false },
    'deviceSettings.getSettings': { camera_enabled: true },
    'printer.getStatus': { online: true, gcode_state: 'IDLE' },
    'control.getKlipperInfo': { ready: true },
    'control.rackTestState': { grab: '', held: false },
    'system.dataFiles': { files: [] },
    'system.getDashboardLayout': {},
    'system.getMaintenance': { items: [] },
  }
}

/* ── Bedienen ─────────────────────────────────────────────── */
let root = null
let container = null

const pause = (ms) => act(() => new Promise(resolve => setTimeout(resolve, ms)))
const reactProps = (el) => el[Object.keys(el).find(k => k.startsWith('__reactProps$'))] ?? {}
const spoken = (el) => (el.nodeType !== 1 ? el.textContent
  : el.getAttribute('aria-hidden') === 'true' ? '' : el.childNodes.map(spoken).join(''))
const nameOf = (el) => (el.getAttribute('aria-label') ?? spoken(el)).replace(/\s+/g, ' ').trim()

/* Nur was man sieht: versteckte Seiten, `hidden` und zugeklappte <details> zählen nicht. */
function visible(el, out = []) {
  if (el.hasAttribute('hidden') || el.classList.contains('hidden') && !/\b\w+:(inline|flex|block|grid)/.test(el.className)) return out
  out.push(el)
  const closed = el.tagName === 'DETAILS' && !el.hasAttribute('open') && !reactProps(el).open
  for (const child of el.children) if (!closed || child.tagName === 'SUMMARY') visible(child, out)
  return out
}

function locate({ name, within }) {
  let scope = document.body
  if (within) scope = visible(document.body).find(el => el.getAttribute('aria-label') === within)
  if (!scope) return null
  const fits = (el) => (typeof name === 'string' ? nameOf(el) === name : name.test(nameOf(el)))
  return visible(scope).find(el => el.tagName === 'BUTTON' && fits(el)) ?? null
}

async function waitFor(get, what) {
  for (let i = 0; i < 200; i++) {
    const hit = get()
    if (hit) return hit
    await pause(20)
  }
  const there = visible(document.body).filter(el => el.tagName === 'BUTTON').map(nameOf)
  throw new Error(`Nicht gefunden: ${what}. Sichtbare Tasten: ${there.join(' | ')}`)
}

async function usable(step) {
  const what = `„${step.name}“${step.within ? ` in „${step.within}“` : ''}`
  return waitFor(() => {
    const el = locate(step)
    return el && !el.hasAttribute('disabled') ? el : null
  }, what)
}

const event = (el, more) => ({ currentTarget: el, target: el, preventDefault() {}, stopPropagation() {}, ...more })

const click = (name, within) => ({ name, within, run: async (step) => {
  const el = await usable(step)
  expect(reactProps(el).onClick, `${step.name}: reagiert nicht auf Antippen`).toBeTypeOf('function')
  expect(reactProps(el).onPointerDown, `${step.name}: ist eine Halten-Taste`).toBeUndefined()
  await act(async () => reactProps(el).onClick(event(el, { detail: 1 })))
} })

/* Halten: drücken, die Zeit abwarten, an der Taste loslassen (services/hold.js). */
const hold = (name, within, ms = 1200) => ({ name, within, run: async (step) => {
  const el = await usable(step)
  expect(reactProps(el).onPointerDown, `${step.name}: ist keine Halten-Taste`).toBeTypeOf('function')
  const at = { button: 0, pointerId: 1, clientX: 10, clientY: 10 }
  await act(async () => reactProps(el).onPointerDown(event(el, at)))
  await pause(ms)
  await act(async () => reactProps(el).onPointerUp(event(el, at)))
} })
const holdShort = (name, within) => hold(name, within, 550)

/* Die Wahl im Datei-Fenster des Betriebssystems, das „+ Druck“ öffnet. */
const pickFile = (fileName) => ({ name: 'Datei wählen', run: async () => {
  const input = await waitFor(() => visibleInputs().find(el => el.getAttribute('type') === 'file' && el.opened), 'geöffnetes Datei-Fenster')
  await act(async () => reactProps(input).onChange({ target: { files: [new File(['x'], fileName)], value: '' } }))
} })
const visibleInputs = () => {
  const all = []
  const walk = (el) => { if (el.tagName === 'INPUT') all.push(el); el.children.forEach(walk) }
  walk(document.body)
  return all
}
/* „+ Druck“ ruft input.click() auf: merken, welches Datei-Fenster offen ist. */
const openFileDialog = (name) => {
  const step = click(name)
  return { ...step, run: async (s) => {
    await usable(s)
    visibleInputs().forEach(el => { el.click = () => { el.opened = true } })
    await step.run(s)
  } }
}

async function open(path, answers) {
  server.calls = []
  server.answers = answers
  window.location.pathname = path
  localStorage.clear()
  localStorage.setItem('printloom_setup_done', '1')
  vi.resetModules()
  const { default: App } = await import('../App')
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => root.render(createElement(App)))
  await pause(400)                     // Daten und „Zu tun“ (wartet 300 ms) sind da
}

afterEach(async () => {
  await act(async () => root?.unmount())
  container?.remove()
  root = container = null
})

const sent = (call) => server.calls.filter(c => c[0] === call).map(c => c.slice(1))

/* ── Die zehn Aufgaben ────────────────────────────────────── */
const paused = { running: true, paused: true, idle: false, error_help: {
  class: 'print_failed', title: 'Druck fehlgeschlagen', fix: 'Drucker ansehen.', actions: ['resume'] } }

const TASKS = [
  { task: 'Datei drucken (Farm läuft)', path: '/autofarm', scene: scene({ running: true, idle: true }),
    steps: [openFileDialog('+ Druck'), pickFile('Deckel.3mf'), hold('Einreihen')],
    done: () => expect(sent('autofarm.addJobs')).toEqual([[{ fileId: 4 }]]) },
  { task: 'Fertigen Druck entnehmen', path: '/dashboard', scene: scene(),
    steps: [click(/^Auto Farm/), holdShort('Fach 1-2: Druck entnommen', 'Zu tun')],
    done: () => expect(sent('rackManager.slotTaken')).toEqual([['1-2']]) },
  { task: 'Leere Platte nachlegen', path: '/autofarm', scene: scene(),
    steps: [holdShort('Liegt drin', 'Zu tun')],
    done: () => expect(sent('rackManager.platePlaced')).toEqual([['3-3']]) },
  { task: 'Farm starten', path: '/autofarm', scene: scene(),
    steps: [click(/^▶ Aktivieren/), click('▶ Farm starten')],
    done: () => expect(sent('autofarm.start')).toHaveLength(1) },
  { task: 'Farm pausieren', path: '/autofarm', scene: scene({ running: true, idle: false }),
    steps: [click('⏸ Pause')],
    done: () => expect(sent('autofarm.pause')).toEqual([[true]]) },
  { task: 'Nach einem Fehler fortsetzen', path: '/dashboard', scene: scene(paused),
    steps: [click('▶ Fortsetzen')],
    done: () => expect(sent('autofarm.recoveryAction')).toEqual([['resume', 'print_failed']]) },
  { task: 'Fach sperren', path: '/autofarm', scene: scene(),
    steps: [click('Regal 1, Fach 4: Leer'), click('Fach sperren')],
    done: () => expect(sent('rackManager.updateSlot')).toEqual([['1-4', { status: 'off' }]]) },
  { task: 'Greifen testen', path: '/autofarm', scene: scene(),
    steps: [click('Regal 3, Fach 1: Leerplatte'), holdShort('▶ Greifen testen')],
    done: () => expect(sent('control.rackTest')).toEqual([[{ op: 'grab', rack: 3, slot: 1 }]]) },
  { task: 'Job aus der Warteschlange nehmen', path: '/autofarm', scene: scene(),
    steps: [click('Halter.3mf aus der Warteschlange nehmen')],
    done: () => expect(sent('autofarm.deleteJob')).toEqual([[7]]) },
  { task: 'Kamera ansehen', path: '/dashboard', scene: scene(),
    steps: [click(/^Auto Farm/)],
    done: () => waitFor(() => visible(document.body).find(el => el.getAttribute('alt') === 'Drucker-Kamera Live'), 'Kamerabild') },
]

describe('Klickwege: die zehn häufigsten Aufgaben', () => {
  it('sind zehn und keine braucht mehr als drei Klicks', () => {
    expect(TASKS).toHaveLength(10)
    for (const t of TASKS) expect(t.steps.length, t.task).toBeLessThanOrEqual(3)
  })

  it.each(TASKS)('$task', async (t) => {
    await open(t.path, t.scene)
    for (const step of t.steps) await step.run(step)
    await pause(50)
    await t.done()
  }, 30000)
})
