/* Regal-Ansicht: aus Regal-Daten, laufenden Jobs und Vorhersage werden Blöcke, wie das Regal
   dasteht. Gerechnet wird nichts nach: Wohin ein Druck kommt und in welche Fächer er ragt,
   sagt das Backend (`covered` in /rack-manager/, /autofarm/forecast). */
import { tr } from './i18n'
import { racksOf, slotForRow } from './rackUtils'

const ACTIVE = ['running', 'printing', 'sending']
const MERGED = new Set(['free', 'plate', 'off'])   // gleiche Nachbarn werden ein Block

const bare = (name) => String(name ?? '').replace(/(\.gcode)?\.[^.]+$/i, '')

/** Was liegt in diesem Fach? → {kind, base, name, no}. `base` = Fach, in dem die Platte liegt. */
function stateOf(key, ctx) {
  const slot = ctx.slots[key] ?? { status: 'free' }
  const mm = Math.round(slot.object_height_mm || 0)
  const base = ctx.covered[key]
  const job = ctx.active[key]
  if (job) return { kind: 'active', base: key, name: bare(job.fileName), mm }
  if (slot.status === 'printing') return { kind: ctx.running ? 'active' : 'stuck', base: key, name: bare(slot.file_name), mm }
  if (slot.status === 'done') return { kind: 'done', base: key, name: bare(slot.file_name), mm }
  if (slot.status === 'locked') return { kind: 'locked', base: key, name: '', mm }
  // „off" ist leer und nur ausgenommen: Ragt etwas hinein, muss der Verursacher sichtbar bleiben.
  if (!['free', 'ready', 'off'].includes(slot.status)) return { kind: 'stuck', base: key, name: bare(slot.file_name), mm }
  if (base) return { ...stateOf(base, { ...ctx, covered: {} }), base }
  const next = ctx.ghosts[key]
  if (next) return { kind: 'ghost', ...next, plate: !!slot.empty_plate }
  if (slot.status === 'off') return { kind: 'off', base: null, name: '' }
  return { kind: slot.empty_plate ? 'plate' : 'free', base: null, name: '' }
}

/** → [{nr, compact, content, magazine, magazineSlot, plates, slotMm, blocks}], Blöcke von oben nach unten:
 *  {id, kind, slots, base, name, no, plate, offs, plateSlots}. `numbers`: Job-ID → Nummer in der
 *  Warteschlange. offs/plateSlots: gesperrte bzw. mit Leerplatte markierte Fächer, die unter dem
 *  Block eines anderen Fachs liegen — sonst käme man an sie nicht mehr heran. */
export function rackBoard(rackData, { jobs = [], forecast = null, running = false, numbers = {} } = {}) {
  if (!rackData) return []
  const active = {}
  for (const j of jobs) if (ACTIVE.includes(j.status) && j.slot && j.slot !== '1-0') active[j.slot] ??= j
  const ghosts = {}
  for (const f of forecast?.jobs ?? []) {
    const job = jobs.find(j => j.id === f.id)
    if (!f.slot || !job || active[f.slot]) continue
    for (const k of [f.slot, ...f.covers]) ghosts[k] ??= { base: f.slot, name: bare(job.fileName), no: numbers[f.id] ?? null }
  }
  const ctx = { slots: rackData.slots ?? {}, covered: rackData.covered ?? {}, active, ghosts, running }
  return racksOf(rackData).map(r => {
    const blocks = []
    for (let row = 0; row < r.slots; row++) {
      const key = `${r.nr}-${slotForRow(r, row, r.slots)}`
      const s = stateOf(key, ctx)
      const last = blocks.at(-1)
      // Ein Druck ist EIN Block über alle Fächer, die er braucht; freie Fächer eines
      // Original-Regals bleiben einzeln, damit man sie direkt antippt.
      const same = last && last.kind === s.kind && last.base === s.base && !!last.plate === !!s.plate
        && (s.base ? true : MERGED.has(s.kind) && r.compact)
      if (same) last.slots.push(key)
      else blocks.push({ id: key, ...s, slots: [key] })
    }
    for (const b of blocks) {
      const inside = b.base ? b.slots.filter(k => k !== b.base) : []
      b.offs = inside.filter(k => ctx.slots[k]?.status === 'off')
      b.plateSlots = inside.filter(k => ctx.slots[k]?.empty_plate)
    }
    return { ...r, blocks, plates: Object.entries(ctx.slots).filter(([k, s]) => s.empty_plate && k.startsWith(`${r.nr}-`)).length }
  })
}

/** Fachnummern eines Blocks als Bereich, kleinste zuerst: [von, bis]. */
export function slotRange(block) {
  const n = block.slots.map(k => +k.split('-')[1])
  return [Math.min(...n), Math.max(...n)]
}

/** Was darf man mit diesem Fach tun? Ein Fach, in das gerade gedruckt wird, fasst niemand an;
 *  leere Platten nur, wo der Arm welche holt. lock = sperren (Fach ist leer), occupy = als belegt
 *  markieren (hier liegt etwas). `hasPlate`: Mit leerer Platte lehnt das Backend das Sperren ab. */
export function slotActions(kind, rack, hasPlate = false) {
  const lock = kind === 'free' || kind === 'ghost' || kind === 'plate' || kind === 'locked'
  return {
    clear: kind === 'done' || kind === 'stuck',
    unlock: kind === 'locked' || kind === 'off',
    lock,
    lockBlocked: lock && (hasPlate || kind === 'plate'),
    occupy: kind === 'free' || kind === 'ghost' || kind === 'off',
    plate: rack.marks && (kind === 'free' || kind === 'plate' || kind === 'ghost'),
  }
}

/** Neuer Fachstatus → Anfrage und Erfolgsmeldung. Höhe und Name räumt das Backend selbst. */
export function slotChange(status, id) {
  const done = status === 'off' ? tr('Fach {0} gesperrt', id)
    : status === 'locked' ? tr('Fach {0} als belegt markiert', id)
      : tr('Fach {0} freigegeben', id)
  return { body: { status }, done }
}

/** Erstes und letztes Fach jedes Regals, für die Schalter auf der Regal-Seite. Gelesen wird
 *  derselbe Fachstatus wie in der Regal-Ansicht. blocked: '' | 'plate' | 'busy'. */
export function endSlots(rackData, { jobs = [], running = false } = {}) {
  return rackBoard(rackData, { jobs, running }).map(r => ({
    nr: r.nr,
    compact: r.compact,
    slots: [...new Set([1, r.slots])].filter(n => n > 0).map(n => {
      const key = `${r.nr}-${n}`
      const slot = rackData.slots?.[key] ?? {}
      const on = slot.status === 'off'
      const kind = r.blocks.find(b => b.slots.includes(key))?.kind
      // Entsperren geht immer; sperren nur, was auch in der Ansicht leer ist.
      const blocked = on ? '' : slot.empty_plate ? 'plate' : kind !== 'free' ? 'busy' : ''
      return { key, n, on, blocked }
    }),
  }))
}
