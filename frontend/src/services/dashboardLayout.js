/* Raster der Auto Farm und der Startseite: Maße, Standards und reine Funktionen
   (seit v1.1.67 ohne React und CSS, damit vitest sie direkt testet).
   components/DashboardGrid.jsx exportiert alles weiter.

   Warum die Funktionen: Bis v1.1.66 maß das Raster auf der versteckten Seite die
   Breite 0 und meldete daraufhin ein zusammengeschobenes Layout. Die Seite speicherte
   es ungefragt, auch über die Anordnung, die ein anderes Gerät gerade gespeichert
   hatte. Und ein kaputter gespeicherter Wert (w: null, h: 'abc') kam ungeprüft an.

   NEUES PANEL in der Auto Farm (z. B. „Schrittdauer“):
     1. ein Eintrag in PANELS (id, label, minW, minH),
     2. je eine Zeile [x, y, w, h] in STANDARD und IPAD für uw/xl, lg, md, xs,
     3. in AutoFarm.jsx das Element mit key = id ins Raster.
   Wer schon eine eigene Anordnung gespeichert hat, bekommt das neue Panel ganz unten
   dazu; seine Anordnung bleibt stehen. Mehr ist nirgends nachzutragen (FARM_LAYOUTS
   ist der eingefrorene Altstand und wird NICHT ergänzt). dashboardLayout.test.js prüft,
   dass sich in keiner fertigen Anordnung zwei Panels überdecken.
   „Zu tun“ steht überall direkt unter „step“, die Warteschlange darunter. */

// Feineres Raster (doppelte Auflösung) → kleinere, aber rastende Schritte. Layouts
// der Version 1 (12 Spalten / 30 px) werden einmal ×2 skaliert (migrateLayout).
export const COLS = 24
export const ROW_HEIGHT = 15
export const GRID_VERSION = 2

/* Alle Panels der Auto Farm in Standard-Reihenfolge (für die Bearbeiten-Leiste).
   minW/minH verhindern, dass ein Panel unbrauchbar klein gezogen wird. `atTop`: Fehlt das
   Panel in einem gespeicherten Stand, kommt es mit dieser Höhe über die ganze Breite nach
   oben statt nach unten (der Drucker-Balken stand bis v1.1.106 fest über dem Raster). */
export const PANELS = [
  { id: 'printers', label: 'Drucker',           minW: 4, minH: 3, atTop: 5 },
  { id: 'camera',   label: 'Kameras',           minW: 4, minH: 12 },
  { id: 'phases',   label: 'Ablauf-Phasen',     minW: 4, minH: 8 },
  { id: 'queue',    label: 'Warteschlange',     minW: 6, minH: 12 },
  { id: 'step',     label: 'Aktueller Schritt', minW: 4, minH: 4 },
  { id: 'todo',     label: 'Zu tun',            minW: 4, minH: 6 },
  { id: 'rack',     label: 'Regal',             minW: 4, minH: 10 },
  { id: 'activity', label: 'Aktivität',         minW: 4, minH: 8 },
  { id: 'times',    label: 'Schrittdauer',      minW: 6, minH: 10 },
]

/* Standard-Layout bis v1.1.106 (24 Spalten) — die frühere 3-Spalten-Ansicht. Eingefroren:
   Damit werden alte gespeicherte Stände gelesen. Die fertigen Anordnungen stehen unten. */
export const DEFAULT_LAYOUT = [
  { i: 'camera',   x: 0,  y: 0,  w: 6,  h: 30, minW: 4, minH: 12 },
  { i: 'phases',   x: 0,  y: 30, w: 6,  h: 16, minW: 4, minH: 8  },
  { i: 'queue',    x: 6,  y: 0,  w: 12, h: 46, minW: 6, minH: 12 },
  { i: 'step',     x: 18, y: 0,  w: 6,  h: 6,  minW: 4, minH: 4  },
  { i: 'rack',     x: 18, y: 6,  w: 6,  h: 24, minW: 4, minH: 10 },
  { i: 'activity', x: 18, y: 30, w: 6,  h: 16, minW: 4, minH: 8  },
]

/* ── Startseite: Fassung je Bildschirmbreite ────────────────────────────────── */
export const HOME_BREAKPOINTS = { lg: 1100, md: 700, xs: 0 }
export const HOME_COLS = { lg: 24, md: 12, xs: 1 }
export const HOME_ROW_HEIGHT = 15

export const HOME_PANELS = [
  { id: 'status',   label: 'Aktueller Druck' },
  { id: 'stats',    label: 'Kennzahlen' },
  { id: 'queue',    label: 'Warteschlange' },
  { id: 'rack',     label: 'Regal' },
  { id: 'figures',  label: 'Druckstatistiken' },
  { id: 'costs',    label: 'Energie & Kosten' },
  { id: 'timeline', label: 'Auslastung (24h)' },
]

const HOME_MIN_H = { status: 7, stats: 6, queue: 8, rack: 10, figures: 10, costs: 7, timeline: 8 }
const lay = (arr, minW) => arr.map(l => ({ ...l, minW, minH: HOME_MIN_H[l.i] }))

/* Für jede Breite ausgeschrieben, statt aus einer Fassung herunterrechnen zu lassen:
   die Umrechnung staucht nur die Spalten und ergibt am Handy übereinanderliegende Fetzen. */
export const HOME_LAYOUTS = {
  lg: lay([
    { i: 'status',   x: 0,  y: 0,  w: 9,  h: 10 },
    { i: 'stats',    x: 9,  y: 0,  w: 9,  h: 10 },
    { i: 'queue',    x: 18, y: 0,  w: 6,  h: 22 },
    { i: 'rack',     x: 0,  y: 10, w: 9,  h: 16 },
    { i: 'figures',  x: 9,  y: 10, w: 9,  h: 16 },
    { i: 'costs',    x: 0,  y: 26, w: 9,  h: 9  },
    { i: 'timeline', x: 9,  y: 26, w: 15, h: 10 },
  ], 4),
  md: lay([
    { i: 'status',   x: 0, y: 0,  w: 12, h: 10 },
    { i: 'stats',    x: 0, y: 10, w: 12, h: 8  },
    { i: 'queue',    x: 0, y: 18, w: 6,  h: 14 },
    { i: 'rack',     x: 6, y: 18, w: 6,  h: 14 },
    { i: 'figures',  x: 0, y: 32, w: 6,  h: 16 },
    { i: 'costs',    x: 6, y: 32, w: 6,  h: 12 },
    { i: 'timeline', x: 0, y: 48, w: 12, h: 10 },
  ], 3),
  // Handy: eine Spalte. Breite ist nicht verschiebbar, nur Reihenfolge und Höhe.
  xs: lay([
    { i: 'status',   x: 0, y: 0,  w: 1, h: 11 },
    { i: 'stats',    x: 0, y: 11, w: 1, h: 8  },
    { i: 'queue',    x: 0, y: 19, w: 1, h: 12 },
    { i: 'rack',     x: 0, y: 31, w: 1, h: 16 },
    { i: 'figures',  x: 0, y: 47, w: 1, h: 16 },
    { i: 'costs',    x: 0, y: 63, w: 1, h: 13 },
    { i: 'timeline', x: 0, y: 76, w: 1, h: 10 },
  ], 1),
}

const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : Number.NaN)

/* Gespeichertes Layout bereinigen: bekannte Panels übernehmen (kaputte Werte → Standard),
   fehlende aus dem Standard ergänzen, unbekannte weglassen; Breite in [minW, cols],
   Höhe ≥ minH, nicht über den rechten Rand. Kleinstmaße kommen immer aus dem Standard. */
export function sanitizeLayout(items, defaults, cols) {
  const byId = new Map((Array.isArray(items) ? items : [])
    .filter(l => l && typeof l === 'object' && typeof l.i === 'string').map(l => [l.i, l]))
  return defaults.map(def => {
    const s = byId.get(def.i)
    if (!s) return def
    const pick = (k) => (Number.isFinite(num(s[k])) ? Math.round(num(s[k])) : def[k])
    const w = Math.min(Math.max(pick('w'), def.minW ?? 1), cols)
    const h = Math.max(pick('h'), def.minH ?? 1)
    const x = Math.min(Math.max(pick('x'), 0), Math.max(0, cols - w))
    const y = Math.max(pick('y'), 0)
    return { ...def, x, y, w, h }
  })
}

export function mergeLayout(saved) {
  return sanitizeLayout(saved, DEFAULT_LAYOUT, COLS)
}

export function mergeHomeLayouts(saved) {
  const out = {}
  for (const bp of Object.keys(HOME_LAYOUTS)) {
    out[bp] = sanitizeLayout(saved?.[bp], HOME_LAYOUTS[bp], HOME_COLS[bp])
  }
  return out
}

/* Layout der Raster-Version 1 (12 Spalten / 30 px) auf Version 2 heben. */
export function migrateLayout(layout, gridV) {
  if (!Array.isArray(layout) || (gridV ?? 1) >= GRID_VERSION) return layout
  return layout.map(l => ({ ...l, x: num(l.x) * 2, y: num(l.y) * 2, w: num(l.w) * 2, h: num(l.h) * 2 }))
}

/* Gemessene Breite nur übernehmen, wenn sie echt ist: Eine versteckte Seite misst 0. */
export function acceptWidth(prev, measured) {
  return Number.isFinite(measured) && measured > 0 ? measured : prev
}

/* Dem Raster nur die Panels nennen, die es auch zeichnet. react-grid-layout behält intern nur
   Einträge zu vorhandenen Panels: Kam eines später dazu (Drucker, sobald er geladen ist), bekam
   es trotz bekannter Anordnung die Größe 1×1, als winziger Kasten mit Rollbalken. Ändert sich
   die Liste, liest das Raster die Anordnung neu. Der Gesamtstand bleibt unberührt. */
export function onlyShown(layouts, ids) {
  const shown = new Set(ids)
  return Object.fromEntries(Object.entries(layouts || {})
    .map(([bp, list]) => [bp, (list || []).filter(l => shown.has(l.i))]))
}

/* Die gemeldeten (nur SICHTBAREN) Panels in den Gesamtstand mischen: Ein ausgeblendetes
   Panel behält so seine Position. Flach (Auto Farm) … */
export function mergeVisible(prev, visible) {
  const map = new Map((prev || []).map(l => [l.i, l]))
  for (const l of visible || []) map.set(l.i, { ...map.get(l.i), ...l })
  return Array.from(map.values())
}

/* … und je Bildschirmbreite (Startseite). */
export function mergeChange(prevByBp, allByBp) {
  const next = {}
  for (const bp of Object.keys(prevByBp || {})) next[bp] = mergeVisible(prevByBp[bp], allByBp?.[bp])
  return next
}

/* Gespeichert wird nur, was jemand im Bearbeiten-Modus selbst geändert hat. */
export function shouldPersist({ editing, loaded }) {
  return !!editing && !!loaded
}


/* ── Auto Farm je Rasterbreite (seit v1.1.68) ───────────────────────────────────
   Gemessen an der Breite des Rasters (nicht am Fenster): Bei offener Seitenleiste
   ist das Raster eines Laptops (1366 px) rund 1100 px breit. Bis v1.1.67 hatte die
   Auto Farm EINE Anordnung für 24 Spalten; auf dem Laptop drängten sich die Panels,
   am Handy waren sie unbenutzbar. */
// uw = 21:9 (vierte Spalte). Die iPad-Ansicht schaltet früher auf zwei Spalten.
export const FARM_BREAKPOINTS = { uw: 2200, xl: 1500, lg: 1100, md: 700, xs: 0 }
export const IPAD_BREAKPOINTS = { uw: 2200, xl: 1500, lg: 1000, md: 520, xs: 0 }
export const FARM_COLS = { uw: 24, xl: 24, lg: 24, md: 12, xs: 1 }
export const FARM_GRID_VERSION = 3

const fm = (arr) => arr.map(l => {
  const d = DEFAULT_LAYOUT.find(x => x.i === l.i)
  return { ...l, minW: Math.min(d.minW, l.w), minH: d.minH }
})

export const FARM_LAYOUTS = {
  xl: DEFAULT_LAYOUT,
  lg: fm([
    { i: 'camera',   x: 0,  y: 0,  w: 6,  h: 30 },
    { i: 'phases',   x: 0,  y: 30, w: 6,  h: 16 },
    { i: 'queue',    x: 6,  y: 0,  w: 10, h: 46 },
    { i: 'step',     x: 16, y: 0,  w: 8,  h: 6  },
    { i: 'rack',     x: 16, y: 6,  w: 8,  h: 24 },
    { i: 'activity', x: 16, y: 30, w: 8,  h: 16 },
  ]),
  md: fm([
    { i: 'step',     x: 0, y: 0,  w: 12, h: 6  },
    { i: 'camera',   x: 0, y: 6,  w: 6,  h: 30 },
    { i: 'rack',     x: 6, y: 6,  w: 6,  h: 30 },
    { i: 'queue',    x: 0, y: 36, w: 12, h: 40 },
    { i: 'phases',   x: 0, y: 76, w: 6,  h: 16 },
    { i: 'activity', x: 6, y: 76, w: 6,  h: 16 },
  ]),
  // Handy: eine Spalte in der Reihenfolge, die man unterwegs braucht.
  xs: fm([
    { i: 'step',     x: 0, y: 0,   w: 1, h: 6  },
    { i: 'camera',   x: 0, y: 6,   w: 1, h: 24 },
    { i: 'queue',    x: 0, y: 30,  w: 1, h: 40 },
    { i: 'rack',     x: 0, y: 70,  w: 1, h: 26 },
    { i: 'activity', x: 0, y: 96,  w: 1, h: 16 },
    { i: 'phases',   x: 0, y: 112, w: 1, h: 16 },
  ]),
}

export function mergeFarmLayouts(saved) {
  const out = {}
  for (const bp of Object.keys(FARM_LAYOUTS)) {
    out[bp] = sanitizeLayout(saved?.[bp], FARM_LAYOUTS[bp], FARM_COLS[bp])
  }
  return out
}

/* Gespeichertes Farm-Layout → Fassungen je Breite. Bis Raster-Version 2 gab es nur
   EIN Layout (24 Spalten): Es gilt dann für xl und lg weiter; md und xs kommen aus
   dem Standard. Version 1 (12 Spalten) wird vorher ×2 gehoben. */
export function migrateFarmLayout(saved) {
  const d = saved || {}
  if ((d.grid_v ?? 1) >= FARM_GRID_VERSION && d.layouts && Object.keys(d.layouts).length) {
    return mergeFarmLayouts(d.layouts)
  }
  const one = migrateLayout(d.layout, d.grid_v)
  if (Array.isArray(one) && one.length) {
    const flat = sanitizeLayout(one, DEFAULT_LAYOUT, COLS)
    return mergeFarmLayouts({ xl: flat, lg: flat })
  }
  return mergeFarmLayouts({})
}

/* ── Ansichten: Standard, iPad, Eigene ──────────────────────────────────────────
   Jedes Gerät merkt sich seine Ansicht (localStorage). Gespeichert wird je Ansicht:
     Eigene → layouts/layout/hidden/grid_v (dieselben Felder wie bisher, auch eine
              ältere Oberfläche liest sie),
     iPad   → views.ipad (zusätzlich; der Server lässt den Rest dabei stehen),
     Standard ist fest und wird nie gespeichert. */
export const VIEW_IDS = ['standard', 'ipad', 'custom']
export const VIEW_KEY = 'printloom_autofarm_view'

// spec: { panel-id: [x, y, w, h] }
const arrange = (spec) => PANELS.map(p => {
  const [x, y, w, h] = spec[p.id]
  return { i: p.id, x, y, w, h, minW: Math.min(p.minW, w), minH: p.minH }
})

/* Zeilenhöhe im Raster: 29 px. Bei 1080 px Fensterhöhe sind rund 28 Zeilen sichtbar. */
const STANDARD_XL = arrange({       // 16:9 — Kamera, Regal, Warteschlange nebeneinander
  camera:   [0,  0,  7, 27],
  rack:     [7,  0,  8, 27],
  step:     [15, 0,  9, 4],
  todo:     [15, 4,  9, 9],
  queue:    [15, 13, 9, 23],
  phases:   [0,  27, 7, 10],
  printers: [7,  27, 8, 6],
  activity: [15, 36, 9, 14],
  times:    [0, 50, 24, 20],
})

export const STANDARD_LAYOUTS = {
  uw: arrange({                     // 21:9 — vier Spalten
    camera:   [0,  0,  6, 28],
    rack:     [6,  0,  6, 28],
    step:     [12, 0,  6, 4],
    todo:     [12, 4,  6, 9],
    queue:    [12, 13, 6, 24],
    printers: [18, 0,  6, 6],
    activity: [18, 6,  6, 13],
    phases:   [18, 19, 6, 9],
    times:    [0, 37, 24, 20],
  }),
  xl: STANDARD_XL,
  lg: arrange({
    camera:   [0,  0,  7, 22],
    rack:     [7,  0,  8, 22],
    step:     [15, 0,  9, 4],
    todo:     [15, 4,  9, 9],
    queue:    [15, 13, 9, 18],
    phases:   [0,  22, 7, 10],
    printers: [7,  22, 8, 6],
    activity: [15, 31, 9, 14],
    times:    [0, 45, 24, 20],
  }),
  md: arrange({
    step:     [0, 0,  12, 4],
    todo:     [0, 4,  12, 8],
    camera:   [0, 12, 6, 24],
    rack:     [6, 12, 6, 24],
    queue:    [0, 36, 12, 32],
    printers: [0, 68, 12, 5],
    phases:   [0, 73, 6, 11],
    activity: [6, 73, 6, 11],
    times:    [0, 84, 12, 24],
  }),
  xs: arrange({
    step:     [0, 0,   1, 4],
    todo:     [0, 4,   1, 10],
    camera:   [0, 14,  1, 24],
    queue:    [0, 38,  1, 40],
    rack:     [0, 78,  1, 26],
    printers: [0, 104, 1, 8],
    activity: [0, 112, 1, 16],
    phases:   [0, 128, 1, 11],
    times:    [0, 139, 1, 30],
  }),
}

/* iPad: links das Regal groß, rechts der laufende Druck und was zu tun ist. */
const IPAD_QUER = arrange({
  rack:     [0,  0,  14, 26],
  step:     [14, 0,  10, 4],
  todo:     [14, 4,  10, 10],
  queue:    [14, 14, 10, 22],
  camera:   [0,  26, 14, 20],
  printers: [14, 36, 10, 6],
  activity: [14, 42, 10, 12],
  phases:   [14, 54, 10, 10],
  times:    [0, 64, 24, 20],
})

export const IPAD_LAYOUTS = {
  uw: IPAD_QUER,
  xl: IPAD_QUER,
  lg: IPAD_QUER,
  md: arrange({                     // hochkant und kleine iPads quer
    rack:     [0, 0,  6, 30],
    step:     [6, 0,  6, 4],
    todo:     [6, 4,  6, 10],
    queue:    [6, 14, 6, 26],
    camera:   [0, 30, 6, 20],
    printers: [6, 40, 6, 8],
    activity: [6, 48, 6, 12],
    phases:   [6, 60, 6, 10],
    times:    [0, 70, 12, 24],
  }),
  xs: arrange({
    step:     [0, 0,   1, 4],
    todo:     [0, 4,   1, 10],
    rack:     [0, 14,  1, 28],
    queue:    [0, 42,  1, 36],
    camera:   [0, 78,  1, 20],
    printers: [0, 98,  1, 8],
    activity: [0, 106, 1, 16],
    phases:   [0, 122, 1, 11],
    times:    [0, 133, 1, 30],
  }),
}
export const IPAD_HIDDEN = ['phases', 'activity', 'times']

/* Gleiche Positionen und Größen? (Reihenfolge und Zusatzfelder egal) */
export function samePlaces(a, b) {
  const key = (list) => (list || []).map(l => `${l.i}:${l.x},${l.y},${l.w},${l.h}`).sort().join(';')
  return key(a) === key(b)
}

/* Hat jemand schon selbst angeordnet? Bis v1.1.106 speicherte auch „↺ Standard“ eine
   Anordnung (den Standard); die zählt nicht als eigene. */
export function hasOwnLayout(data) {
  if (!data) return false
  if (Array.isArray(data.hidden) && data.hidden.length) return true
  const items = [...Object.values(data.layouts || {}).flat(), ...(data.layout || [])]
  if (!items.length) return false
  if (data.layouts?.uw?.length || items.some(l => l?.i === 'printers')) return true
  const mine = migrateFarmLayout(data)
  return Object.keys(FARM_LAYOUTS).some(bp => !samePlaces(mine[bp], FARM_LAYOUTS[bp]))
}

/* Gespeicherte Einträge prüfen und fehlende Panels dazustellen, ohne die gespeicherte
   Anordnung umzuwerfen. */
function complete(items, defaults, cols) {
  const have = new Set((Array.isArray(items) ? items : []).map(l => l?.i))
  if (!defaults.some(d => have.has(d.i))) return defaults
  const all = sanitizeLayout(items, defaults, cols)
  const saved = all.filter(l => have.has(l.i))
  const missing = all.filter(l => !have.has(l.i))
  const topOf = (l) => PANELS.find(p => p.id === l.i)?.atTop
  let top = 0
  const above = missing.filter(topOf).map(l => {
    const item = { ...l, x: 0, y: top, w: cols, h: topOf(l) }
    top += item.h
    return item
  })
  const moved = saved.map(l => ({ ...l, y: l.y + top }))
  let bottom = Math.max(top, ...moved.map(l => l.y + l.h))
  const below = missing.filter(l => !topOf(l)).map(l => {
    const item = { ...l, y: bottom }
    bottom += item.h
    return item
  })
  // In der Reihenfolge der Panels: Nach dem Speichern liest sich derselbe Stand wieder genauso.
  const byId = new Map([...above, ...moved, ...below].map(l => [l.i, l]))
  return defaults.map(d => byId.get(d.i))
}

const completeAll = (saved, defaults) => Object.fromEntries(
  Object.keys(defaults).map(bp => [bp, complete(saved?.[bp], defaults[bp], FARM_COLS[bp])]))

/* Die eigene Anordnung aus allen bisherigen Formen (Raster-Version 1, 2 und 3). */
function ownLayouts(data) {
  const old = migrateFarmLayout(data)
  const v3 = (data.grid_v ?? 1) >= FARM_GRID_VERSION ? data.layouts : null
  const raw = {}
  for (const bp of Object.keys(old)) raw[bp] = v3?.[bp]?.length ? v3[bp] : old[bp]
  raw.uw = v3?.uw?.length ? v3.uw : raw.xl
  const out = completeAll(raw, STANDARD_LAYOUTS)
  // Bis v1.1.106 galt xl auch auf breiten Schirmen: dann auch ein neues Panel an derselben Stelle.
  return v3?.uw?.length ? out : { ...out, uw: out.xl }
}

/* Was die gewählte Ansicht zeigt: { layouts, hidden, breakpoints }. */
export function viewState(data, view) {
  if (view === 'ipad') {
    const saved = data?.views?.ipad
    return {
      layouts: completeAll(saved?.layouts, IPAD_LAYOUTS),
      hidden: Array.isArray(saved?.hidden) ? saved.hidden : IPAD_HIDDEN,
      breakpoints: IPAD_BREAKPOINTS,
    }
  }
  const own = view === 'custom' && hasOwnLayout(data)
  return {
    layouts: own ? ownLayouts(data) : STANDARD_LAYOUTS,
    hidden: own && Array.isArray(data.hidden) ? data.hidden : [],
    breakpoints: FARM_BREAKPOINTS,
  }
}

/* Gemerkte Wahl dieses Geräts; ohne Wahl „Eigene“, wenn es eine eigene Anordnung gibt. */
export function pickView(stored, data) {
  if (VIEW_IDS.includes(stored)) return stored
  return hasOwnLayout(data) ? 'custom' : 'standard'
}

/* Was gespeichert wird: nur der eigene Teil der Ansicht. „Standard“ speichert nichts. */
export function savePayload(view, layouts, hidden) {
  if (view === 'ipad') return { views: { ipad: { layouts, hidden, grid_v: FARM_GRID_VERSION } } }
  // `layout` (= lg) bleibt mit dabei: Eine Version bis v1.1.67 liest nur das.
  if (view === 'custom') return { layouts, layout: layouts.lg, hidden, grid_v: FARM_GRID_VERSION }
  return null
}

export function resetPayload(view) {
  if (view === 'ipad') return { views: { ipad: null } }
  if (view === 'custom') return { layouts: {}, layout: [], hidden: [], grid_v: FARM_GRID_VERSION }
  return null
}

/* Den gemerkten Serverstand so fortschreiben, wie der Server es tut. */
export function applyPayload(data, payload) {
  if (!payload.views) return { ...payload, ...(data?.views ? { views: data.views } : {}) }
  const views = { ...data?.views }
  for (const [name, part] of Object.entries(payload.views)) {
    if (part) views[name] = part
    else delete views[name]
  }
  return { ...data, views }
}

/* Welche Fassung gilt bei dieser Rasterbreite? */
export function breakpointFor(width, bps) {
  const sorted = Object.entries(bps).sort((a, b) => b[1] - a[1])
  return (sorted.find(([, min]) => width >= min) || sorted[sorted.length - 1])[0]
}
