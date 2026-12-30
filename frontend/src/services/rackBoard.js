/* Regal-Ansicht: aus Regal-Daten, laufenden Jobs und Vorhersage werden Blöcke, wie das Regal
   dasteht. Gerechnet wird nichts nach: Wohin ein Druck kommt und in welche Fächer er ragt,
   sagt das Backend (`covered` in /rack-manager/, /autofarm/forecast). */
import { racksOf, slotForRow } from './rackUtils'

const ACTIVE = ['running', 'printing', 'sending']
const MERGED = new Set(['free', 'plate'])          // gleiche Nachbarn werden ein Block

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
  if (slot.status === 'locked') return { kind: 'locked', base: key, name: '' }
  if (slot.status !== 'free' && slot.status !== 'ready') return { kind: 'stuck', base: key, name: bare(slot.file_name), mm }
  if (base) return { ...stateOf(base, { ...ctx, covered: {} }), base }
  const next = ctx.ghosts[key]
  if (next) return { kind: 'ghost', ...next, plate: !!slot.empty_plate }
  return { kind: slot.empty_plate ? 'plate' : 'free', base: null, name: '' }
}

/** → [{nr, compact, content, magazine, magazineSlot, plates, slotMm, blocks}], Blöcke von oben nach unten:
 *  {id, kind, slots, base, name, no, plate}. `numbers`: Job-ID → Nummer in der Warteschlange. */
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
    return { ...r, blocks, plates: Object.entries(ctx.slots).filter(([k, s]) => s.empty_plate && k.startsWith(`${r.nr}-`)).length }
  })
}

/** Fachnummern eines Blocks als Bereich, kleinste zuerst: [von, bis]. */
export function slotRange(block) {
  const n = block.slots.map(k => +k.split('-')[1])
  return [Math.min(...n), Math.max(...n)]
}

/** Was darf man mit diesem Fach tun? Dieselben Grenzen wie bisher: Ein Fach, in das gerade
 *  gedruckt wird, fasst niemand an; leere Platten nur, wo der Arm welche holt. */
export function slotActions(kind, rack) {
  return {
    clear: kind === 'done' || kind === 'stuck',
    unlock: kind === 'locked',
    lock: kind === 'free' || kind === 'ghost',
    plate: rack.marks && (kind === 'free' || kind === 'plate' || kind === 'ghost'),
  }
}
