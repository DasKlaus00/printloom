import { tr } from './i18n'
// AMS matching helpers — mirror of backend printer._ams_match_confident so the
// UI can flag "manuelle AMS-Festlegung notwendig" and block the start before the
// farm even runs. Keep the logic in sync with backend/app/routers/printer.py.

export const AMS_COLOR_THRESHOLD   = 80   // „noch akzeptabel" — sync mit backend printer.py
export const EXACT_COLOR_THRESHOLD = 40   // „exakt dieselbe Farbe" — sync mit backend printer.py

export function colorDist(hex1, hex2) {
  const p = h => {
    const s = (h || '000000').replace('#', '').padEnd(6, '0')
    return [parseInt(s.slice(0, 2), 16) || 0, parseInt(s.slice(2, 4), 16) || 0, parseInt(s.slice(4, 6), 16) || 0]
  }
  const [r1, g1, b1] = p(hex1)
  const [r2, g2, b2] = p(hex2)
  return Math.sqrt((r1 - r2) ** 2 + (g1 - g2) ** 2 + (b1 - b2) ** 2)
}

const norm = c => (c || '').replace('#', '').toUpperCase().slice(0, 6)

// Herstellerwörter vor dem Material („Generic PLA", „Bambu PLA Basic").
const VENDOR_WORDS = ['GENERIC', 'BAMBU', 'LAB']

/** Grundmaterial eines Typnamens, wie material_base in backend/app/services/ams_match.py:
    „PLA Matte" → PLA; PLA-CF, PLA-S und PA-CF sind eigene Materialien. */
export function materialBase(t) {
  const words = (t || '').toUpperCase().split(/\s+/).filter(Boolean)
  while (words.length > 1 && VENDOR_WORDS.includes(words[0])) words.shift()
  return (words[0] || '').replace(/\++$/, '')
}

/**
 * Return the filaments that have NO confident AMS match (right material AND
 * close colour). Empty array → safe to print automatically.
 * filaments: [{type, color}], amsSlots: [{gid, type, color}]
 */
export function amsMissing(filaments, amsSlots, exactOnly = false) {
  const slots = (amsSlots || []).map(s => {
    const type = (s.type || '').toUpperCase().trim()
    return { gid: s.gid, type, base: materialBase(type), color: norm(s.color) }
  })
  const missing = []
  ;(filaments || []).forEach((f, i) => {
    const fbase = materialBase(f.type)
    const fcolor = norm(f.color)

    if (!slots.length) {
      missing.push({ index: i, type: f.type, color: f.color, reason: 'AMS nicht lesbar' })
      return
    }
    const cands = slots.filter(s => fbase && fbase === s.base)
    if (!cands.length) {
      missing.push({ index: i, type: f.type, color: f.color, reason: 'kein passendes Material' })
      return
    }
    if (fcolor && cands.some(s => s.color)) {
      const best = cands.reduce((a, b) => (colorDist(fcolor, a.color) <= colorDist(fcolor, b.color) ? a : b))
      const d = colorDist(fcolor, best.color)
      if (d > AMS_COLOR_THRESHOLD) {
        missing.push({ index: i, type: f.type, color: f.color, reason: 'Farbe weicht ab' })
      } else if (exactOnly && d > EXACT_COLOR_THRESHOLD) {
        missing.push({ index: i, type: f.type, color: f.color, reason: 'keine exakte Farbe' })
      }
    }
  })
  return missing
}

/**
 * Read-only AMS-Mapping-Vorschau (1.3): zeigt je Datei-Filament den voraussichtlich
 * gewählten AMS-Slot und die Trefferqualität. Spiegelt die 3-Stufen-Logik des
 * Backends (_pick_slot): exact ≤ EXACT, similar ≤ AMS_COLOR_THRESHOLD, sonst far.
 * Rückgabe je Filament: {index, type, color, slot|null, quality}.
 * quality ∈ 'exact' | 'similar' | 'far' | 'missing' | 'unreadable'.
 */
export function amsAutoMap(filaments, amsSlots) {
  const slots = (amsSlots || []).map(s => {
    const type = (s.type || '').toUpperCase().trim()
    return { gid: s.gid, type, base: materialBase(type), color: norm(s.color) }
  })
  return (filaments || []).map((f, i) => {
    const fbase = materialBase(f.type)
    const fcolor = norm(f.color)
    if (!slots.length) return { index: i, type: f.type, color: f.color, slot: null, quality: 'unreadable' }
    const cands = slots.filter(s => fbase && fbase === s.base)
    if (!cands.length) return { index: i, type: f.type, color: f.color, slot: null, quality: 'missing' }
    const best = cands.reduce((a, b) => (colorDist(fcolor, a.color) <= colorDist(fcolor, b.color) ? a : b))
    const d = (fcolor && best.color) ? colorDist(fcolor, best.color) : 0
    const quality = d <= EXACT_COLOR_THRESHOLD ? 'exact' : (d <= AMS_COLOR_THRESHOLD ? 'similar' : 'far')
    return { index: i, type: f.type, color: f.color, slot: best, quality }
  })
}


/* „Auto-Match“ im Formular: nur Fächer mit passendem Material. Gibt es keines,
   bleibt die bisherige Wahl — nie ein Rückfall auf fremdes Material. */
export function autoMatchMapping(filaments, amsSlots, current) {
  return amsAutoMap(filaments, amsSlots).map((r, i) => r.slot?.gid ?? current?.[i])
}

/* Temperatur und Feuchte einer AMS-Einheit (seit v1.1.66). Bambu meldet „humidity"
   als Stufe (1–5) und — je nach Firmware — „humidity_raw" in % rF. Bis v1.1.65 stand
   die Stufe als „4% rH" da, und ein fehlender Wert als 0. */
export function amsClimate(unit) {
  const t = Number.parseFloat(unit?.temp)
  const temp = Number.isFinite(t) ? `${Math.round(t * 10) / 10} °C` : '—'
  const raw = Number.parseFloat(unit?.humidity_raw)
  const lvl = Number.parseInt(unit?.humidity, 10)
  const hum = Number.isFinite(raw) ? tr('{0} % rF', Math.round(raw))
    : Number.isFinite(lvl) ? tr('Feuchte-Stufe {0}/5', lvl) : '—'
  return `${temp} · ${hum}`
}
