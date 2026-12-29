// Eigene Farben neben „OG Printloom“.
//
// Der Rechenweg ist eine Portierung von scripts/theme_vars.py. „OG Printloom“ kommt
// weiter aus index.css und wird hier nie überschrieben; customTheme.test.js beweist,
// dass dieselben Grundwerte hier Zeile für Zeile denselben Block ergeben — sonst
// sähe eine Kopie von OG anders aus als OG.
//
// Gespeichert wird je Gerät (localStorage). Zusätzlich liegen die ausgerechneten
// Variablen des gewählten Themes bereit, damit das Vorab-Skript in index.html sie
// ohne Rechenweg vor dem ersten Bild setzen kann.

export const SCHEMA = 1
export const OG_ID = 'og'
export const OG_NAME = 'OG Printloom'
export const NAME_MAX = 40
export const FILE_MAX = 20000
export const THEMES_MAX = 30
export const MODES = ['light', 'dark']

const THEMES_KEY = 'printloom_custom_themes'
const BROKEN_KEY = 'printloom_custom_themes_broken'
const PALETTE_KEY = 'printloom_palette'
export const CACHE_KEY = 'printloom_palette_vars'

// Reihenfolge wie LIGHT/DARK in theme_vars.py — sie bestimmt die Reihenfolge im Block.
export const OG = {
  light: {
    frame: '#dfdfd8', tab: '#cdcec6', paper: '#fcfcf7', ink: '#232922', sub: '#556057',
    line: '#d5d7cd', rule: '#bfc4b8', cta: '#303e34', on: '#ffffff', green: '#236149',
    pale: '#eef0e9', select: '#dfeae2', draw: '#e4eae4', blue: '#2b587d', steel: '#536257',
    gold: '#855716', orange: '#914220', red: '#973528',
  },
  dark: {
    frame: '#191e1a', tab: '#2c332e', paper: '#222922', ink: '#edf1e9', sub: '#bcc6bd',
    line: '#404940', rule: '#59655b', cta: '#cde2d2', on: '#17271c', green: '#88d7ad',
    pale: '#2f3932', select: '#304c3d', draw: '#b7c8bd', blue: '#9ccfff', steel: '#c3d3c8',
    gold: '#f2c887', orange: '#ffae83', red: '#ff998d',
  },
}
const SCRIM = '#191e1a'

/* Was man gestalten darf, nach Zweck gruppiert. „red“ fehlt mit Absicht: Daraus
   entstehen Notaus und Fehlerfarbe, und die müssen an jeder Anlage gleich aussehen. */
export const ROLE_GROUPS = [
  { id: 'surface', label: 'Flächen', roles: [
    { id: 'frame', label: 'Rahmen (Kopfzeile und Leiste)' },
    { id: 'paper', label: 'Seite und Karten' },
    { id: 'pale', label: 'Abgesetzte Felder' },
    { id: 'tab', label: 'Reiter' },
    { id: 'select', label: 'Ausgewählter Eintrag' },
    { id: 'draw', label: 'Zeichnungsfläche' },
  ] },
  { id: 'text', label: 'Schrift', roles: [
    { id: 'ink', label: 'Haupttext' },
    { id: 'sub', label: 'Zusatztext' },
  ] },
  { id: 'lines', label: 'Linien', roles: [
    { id: 'line', label: 'Feine Trennlinie' },
    { id: 'rule', label: 'Kräftige Linie' },
  ] },
  { id: 'buttons', label: 'Tasten', roles: [
    { id: 'cta', label: 'Haupttaste' },
    { id: 'on', label: 'Schrift auf der Haupttaste' },
  ] },
  { id: 'status', label: 'Status', roles: [
    { id: 'green', label: 'Gut und fertig' },
    { id: 'blue', label: 'Auskunft und „im Druck“' },
    { id: 'gold', label: 'Achtung' },
    { id: 'orange', label: 'Material fehlt' },
    { id: 'steel', label: 'Nachrangig und gesehen' },
  ] },
]
export const ROLES = ROLE_GROUPS.flatMap(g => g.roles.map(r => r.id))

/* ── Rechenweg (Portierung von theme_vars.py) ────────────────────────────── */

const STEPS = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950]
const RAMPS = { akzent: 'blue', rot: 'red', gruen: 'green', gelb: 'gold', rost: 'orange', lila: 'steel' }
const BLACK = '#000000'
const WHITE = '#ffffff'

const channels = (h) => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16))

// Python rundet halbe Werte zur geraden Zahl, Math.round nach oben.
function pyRound(x) {
  const low = Math.floor(x)
  const rest = x - low
  if (rest === 0.5) return low % 2 === 0 ? low : low + 1
  return rest > 0.5 ? low + 1 : low
}

/** a zum Anteil t, Rest b. */
export function mix(a, b, t) {
  const other = channels(b)
  return '#' + channels(a)
    .map((x, i) => pyRound(x * t + other[i] * (1 - t)).toString(16).padStart(2, '0')).join('')
}

function luminance(h) {
  const [r, g, b] = channels(h).map(v => {
    const s = v / 255
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

export function contrast(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

const solids = new Map()      // dieselben sechs Grundfarben kommen beim Suchen immer wieder
function solid(c, ratio) {
  const key = c + ratio
  if (!solids.has(key)) {
    let t = 1.0
    while (contrast(WHITE, mix(c, BLACK, t)) < ratio) t -= 0.01
    if (solids.size > 500) solids.clear()
    solids.set(key, mix(c, BLACK, t))
  }
  return solids.get(key)
}

const lightRamp = (c, p) => [
  mix(c, BLACK, .45), mix(c, BLACK, .6), mix(c, BLACK, .75), mix(c, BLACK, .9), c,
  mix(c, BLACK, .8), c, mix(c, p, .42), mix(c, p, .24), mix(c, p, .12), mix(c, p, .06)]

const darkRamp = (c, p) => [
  mix(c, WHITE, .2), mix(c, WHITE, .4), mix(c, WHITE, .6), mix(c, WHITE, .85), c,
  mix(c, p, .72), solid(c, 5.0), solid(c, 6.6), mix(c, p, .3), mix(c, p, .17), mix(c, p, .09)]

function palettes(v, mode) {
  const dark = mode === 'dark'
  const s = [mix(v.ink, dark ? WHITE : BLACK, .7), v.ink, mix(v.ink, v.sub, .75),
    mix(v.ink, v.sub, .45), v.sub, mix(v.sub, v.paper, .85),
    v.rule, v.line, v.paper, v.pale, v.paper]
  const out = { s }
  for (const [name, role] of Object.entries(RAMPS)) out[name] = (dark ? darkRamp : lightRamp)(v[role], v.paper)
  out.t = [...s.slice(0, 5), mix(v.sub, v.paper, .96), mix(v.sub, v.paper, .93),
    mix(v.sub, v.paper, .915), ...s.slice(8)]
  return out
}

function edge(v, ratio = 3.1) {
  const worst = (c) => Math.min(contrast(c, v.paper), contrast(c, v.pale))
  for (let t = 0.0; t <= 1; t += 0.01) {
    const c = mix(v.sub, v.paper, t)
    if (worst(c) >= ratio) return c
  }
  // Nur bei eigenen Farben: Zusatztext und Fläche liegen zu dicht beieinander.
  return worst(BLACK) >= worst(WHITE) ? BLACK : WHITE
}

function baseColors(colors, mode) {
  const v = { ...OG[mode] }
  for (const role of ROLES) if (colors?.[role]) v[role] = colors[role].toLowerCase()
  return v
}

const steps = (v, mode) => Object.entries(palettes(v, mode))
  .flatMap(([name, values]) => STEPS.map((step, i) => [`${name}-${step}`, values[i]]))

/** Alle Variablen eines Modus als [Name, #rrggbb], in der Reihenfolge von index.css. */
export function buildVars(colors, mode) {
  const v = baseColors(colors, mode)
  return [...Object.entries(v), ['edge', edge(v)], ['scrim', SCRIM], ...steps(v, mode)]
}

export const channelText = (hex) => channels(hex).join(' ')

const VAR_NAMES = buildVars(OG.light, 'light').map(([n]) => `--${n}`)

/** Setzt die Variablen am <html>; ohne Farben gilt wieder OG aus index.css. */
export function applyVars(root, colors, mode) {
  if (!root?.style) return
  if (!colors) { VAR_NAMES.forEach(n => root.style.removeProperty(n)); return }
  for (const [name, hex] of buildVars(colors, mode)) root.style.setProperty(`--${name}`, channelText(hex))
}

/* ── Lesbarkeit ──────────────────────────────────────────────────────────── */

// fg/bg: Variablennamen (oder eine feste Farbe). fix: Rollen, die „Lesbar machen“
// ändern darf, die erste zuerst.
export const CHECKS = [
  { label: 'Haupttext auf der Seite', fg: 'ink', bg: 'paper', min: 4.5, fix: ['ink', 'paper'] },
  { label: 'Haupttext auf dem Rahmen', fg: 'ink', bg: 'frame', min: 4.5, fix: ['ink', 'frame'] },
  { label: 'Haupttext auf dem Reiter', fg: 'ink', bg: 'tab', min: 4.5, fix: ['ink', 'tab'] },
  { label: 'Haupttext auf der Auswahl', fg: 'ink', bg: 'select', min: 4.5, fix: ['select', 'ink'] },
  { label: 'Zusatztext auf der Seite', fg: 'sub', bg: 'paper', min: 4.5, fix: ['sub', 'paper'] },
  { label: 'Zusatztext auf dem Rahmen', fg: 'sub', bg: 'frame', min: 4.5, fix: ['sub', 'frame'] },
  { label: 'Zusatztext auf abgesetzten Feldern', fg: 't-700', bg: 'pale', min: 4.5, fix: ['sub', 'pale'] },
  { label: 'Schrift auf der Haupttaste', fg: 'on', bg: 'cta', min: 4.5, fix: ['on', 'cta'] },
  { label: 'Gut und fertig auf der Seite', fg: 'green', bg: 'paper', min: 4.5, fix: ['green', 'paper'] },
  { label: 'Auskunft auf der Seite', fg: 'blue', bg: 'paper', min: 4.5, fix: ['blue', 'paper'] },
  { label: 'Achtung auf der Seite', fg: 'gold', bg: 'paper', min: 4.5, fix: ['gold', 'paper'] },
  { label: 'Material fehlt auf der Seite', fg: 'orange', bg: 'paper', min: 4.5, fix: ['orange', 'paper'] },
  { label: 'Nachrangiges auf der Seite', fg: 'steel', bg: 'paper', min: 4.5, fix: ['steel', 'paper'] },
  { label: 'Auswahlrahmen auf dem Rahmen', fg: 'green', bg: 'frame', min: 3, fix: ['green', 'frame'] },
  { label: 'Fehlerfarbe auf der Seite', fg: 'rot-400', bg: 'paper', min: 4.5, fix: ['paper'] },
  { label: 'Notaus auf dem Rahmen', fg: 'rot-600', bg: 'frame', min: 3, fix: ['frame'] },
  // Im Hellen tragen die Status-Tasten weiße Schrift auf der Grundfarbe; im Dunkeln
  // dunkelt der Rechenweg sie selbst ab.
  ...['green', 'blue', 'gold', 'orange', 'steel'].map(role => ({
    label: 'Weiße Schrift auf Status-Tasten', fg: WHITE, bg: `${Object.keys(RAMPS).find(n => RAMPS[n] === role)}-600`,
    min: 4.5, fix: [role], only: 'light',
  })),
]

/** Die Paare, die zu wenig Kontrast haben: [{ label, ratio, min, fix }]. */
export function contrastProblems(colors, mode) {
  // Ohne „edge“: Die sucht bis zu 100 Stufen ab, und „Lesbar machen“ fragt hier hundertfach.
  const base = baseColors(colors, mode)
  const v = { ...base, ...Object.fromEntries(steps(base, mode)) }
  return CHECKS.filter(c => !c.only || c.only === mode)
    .map(c => ({ ...c, ratio: contrast(v[c.fg] ?? c.fg, v[c.bg]) }))
    .filter(c => c.ratio < c.min)
}

/* Die kleinste Mischung Richtung Schwarz oder Weiß, nach der das Paar passt. */
function nudge(colors, mode, role, check) {
  for (let t = 0.02; t <= 1.0001; t += 0.02) {
    for (const target of [BLACK, WHITE]) {
      const next = { ...colors, [role]: mix(target, colors[role], Math.min(t, 1)) }
      if (!contrastProblems(next, mode).some(p => p.label === check.label && p.bg === check.bg)) return next
    }
  }
  return null
}

/** Ändert so wenig wie möglich, bis keine Warnung mehr bleibt. */
export function makeReadable(colors, mode) {
  let out = Object.fromEntries(ROLES.map(r => [r, colors[r]]))
  for (let round = 0; round < 6; round++) {
    const open = contrastProblems(out, mode)
    if (!open.length) return out
    for (const check of open) {
      if (!contrastProblems(out, mode).some(p => p.label === check.label && p.bg === check.bg)) continue
      for (const role of check.fix) {
        const next = nudge(out, mode, role, check)
        if (next) { out = next; break }
      }
    }
  }
  // Widersprechen sich die Farben (z. B. schwarzer Rahmen, weiße Seite), gelten für
  // die beteiligten Rollen wieder die OG-Werte. Spätestens ganz OG besteht.
  for (let open = contrastProblems(out, mode); open.length; open = contrastProblems(out, mode)) {
    const roles = open.flatMap(c => [c.fg, c.bg, ...c.fix].map(n => n.replace(/-\d+$/, '')))
      .filter(r => ROLES.includes(r) && out[r] !== OG[mode][r])
    if (!roles.length) return Object.fromEntries(ROLES.map(r => [r, OG[mode][r]]))
    for (const r of roles) out = { ...out, [r]: OG[mode][r] }
  }
  return out
}

/* ── Daten prüfen ────────────────────────────────────────────────────────── */

const HEX = /^#[0-9a-f]{6}$/i
const isObject = (x) => !!x && typeof x === 'object' && !Array.isArray(x)
const onlyKeys = (x, keys) => Object.keys(x).every(k => keys.includes(k))

export const isHex = (x) => typeof x === 'string' && HEX.test(x)

export function cleanName(name) {
  if (typeof name !== 'string') return ''
  // Steuer- und Richtungszeichen raus, sie könnten die Anzeige verdrehen.
  return name.replace(/[\p{Cc}\p{Cf}]/gu, '').trim().slice(0, NAME_MAX)
}

function cleanColors(x) {
  if (!isObject(x) || !onlyKeys(x, ROLES)) return null
  if (!ROLES.every(r => Object.hasOwn(x, r) && isHex(x[r]))) return null
  return Object.fromEntries(ROLES.map(r => [r, x[r].toLowerCase()]))
}

function cleanTheme(x) {
  if (!isObject(x) || typeof x.id !== 'string' || !/^t[a-z0-9]{1,24}$/.test(x.id)) return null
  const name = cleanName(x.name)
  const light = cleanColors(x.light)
  const dark = cleanColors(x.dark)
  return name && light && dark ? { id: x.id, name, light, dark } : null
}

/** Theme-Datei lesen. Fehler als { error: <Schlüssel> }, nie ein halbes Theme. */
export function parseThemeFile(text) {
  if (typeof text !== 'string' || text.length > FILE_MAX) return { error: 'size' }
  let x
  try { x = JSON.parse(text) } catch { return { error: 'json' } }
  if (!isObject(x) || x.app !== 'printloom' || x.type !== 'theme') return { error: 'type' }
  if (x.schema !== SCHEMA) return { error: 'schema' }
  if (!onlyKeys(x, ['app', 'type', 'schema', 'name', 'light', 'dark'])) return { error: 'fields' }
  const name = cleanName(x.name)
  if (!name || x.name.length > NAME_MAX) return { error: 'name' }
  const light = cleanColors(x.light)
  const dark = cleanColors(x.dark)
  if (!light || !dark) return { error: 'colors' }
  return { theme: { name, light, dark } }
}

export function themeFile(theme) {
  return JSON.stringify({
    app: 'printloom', type: 'theme', schema: SCHEMA, name: theme.name, light: theme.light, dark: theme.dark,
  }, null, 2)
}

export function copyOf(theme, name) {
  const from = theme ?? OG
  const pick = (mode) => Object.fromEntries(ROLES.map(r => [r, from[mode][r]]))
  return {
    id: 't' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
    name: cleanName(name), light: pick('light'), dark: pick('dark'),
  }
}

/* ── Speicher ────────────────────────────────────────────────────────────── */

const read = (k) => { try { return localStorage.getItem(k) } catch { return null } }
const write = (k, v) => {
  try { localStorage.setItem(k, v); return true } catch (e) { console.warn('Farben nicht gespeichert:', e?.message || e); return false }
}

function readStore() {
  const raw = read(THEMES_KEY)
  if (raw == null) return { themes: [], broken: null }
  try {
    const x = JSON.parse(raw)
    if (x?.schema !== SCHEMA || !Array.isArray(x.themes)) return { themes: [], broken: raw }
    const themes = x.themes.map(cleanTheme).filter(Boolean)
    return { themes, broken: themes.length === x.themes.length ? null : raw }
  } catch { return { themes: [], broken: raw } }
}

export const loadThemes = () => readStore().themes
export const storeIsDamaged = () => readStore().broken != null

function writeThemes(change) {
  const { themes, broken } = readStore()
  // Unlesbares nicht einfach überschreiben: erst eine Kopie beiseitelegen.
  if (broken != null && !write(BROKEN_KEY, broken)) return false
  return write(THEMES_KEY, JSON.stringify({ schema: SCHEMA, themes: change(themes) }))
}

export function saveTheme(theme) {
  const clean = cleanTheme(theme)
  if (!clean) return false
  const themes = loadThemes()
  const known = themes.some(t => t.id === clean.id)
  if (!known && themes.length >= THEMES_MAX) return false
  return writeThemes(all => known ? all.map(t => (t.id === clean.id ? clean : t)) : [...all, clean])
}

export function deleteTheme(id) {
  if (!writeThemes(all => all.filter(t => t.id !== id))) return false
  if (read(PALETTE_KEY) === id) selectPalette(OG_ID)
  return true
}

/** Das gewählte eigene Theme; null = OG (auch, wenn die Daten dazu kaputt sind). */
export function activeTheme() {
  const id = read(PALETTE_KEY)
  return id && id !== OG_ID ? loadThemes().find(t => t.id === id) ?? null : null
}

export const activeId = () => activeTheme()?.id ?? OG_ID

/** Ausgerechnete Variablen für das Vorab-Skript in index.html. */
export function writeCache() {
  const theme = activeTheme()
  if (!theme) return
  const vars = (mode) => Object.fromEntries(buildVars(theme[mode], mode).map(([n, h]) => [`--${n}`, channelText(h)]))
  write(CACHE_KEY, JSON.stringify({ id: theme.id, light: vars('light'), dark: vars('dark') }))
}

export function selectPalette(id) {
  const ok = write(PALETTE_KEY, id)
  writeCache()
  return ok
}
