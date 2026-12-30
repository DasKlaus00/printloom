/* „Zu tun“: alles, was auf einen Menschen wartet, als EINE Liste. Reine Funktion: Die Liste in
   Auto Farm und die Zahl im Menü kommen beide von hier. Sie liest nur vorhandene Daten (Farm-Status,
   Regal, Vorschau samt Spulen-Check, Wartung) und rechnet nichts nach, was das Backend entscheidet.

   Rang: 0 = die Farm steht deshalb JETZT, 1 = sie bleibt deshalb bald stehen, 2 = der Rest.
   Texte sind deutsche tr()-Schlüssel mit Werten; `farm` sind Server-Sätze (trFarmText). Unbekanntes
   steht in `unknown` und zählt nie als erledigt. */
import { recoveryHint } from './recovery'
import { replacesRecovery } from './faultHelp'
import { needsHand } from './queueModel'

export const GROUP_DONE_FROM = 4      // ab so vielen fertigen Drucken eine gemeinsame Zeile
const ACTIVE = ['running', 'printing', 'sending']

const say = (title, ...args) => ({ title, args })

const slotOrder = (a, b) => {
  const [ar, as] = a.split('-').map(Number), [br, bs] = b.split('-').map(Number)
  return ar - br || as - bs
}

function haltRows(status, emergency) {
  const out = []
  // Nach einer Übernahme fährt bis zur Bestätigung nichts: ganz oben. Bestätigt wird nur im
  // Hinweisbalken.
  if (status.arm_check) {
    out.push({ key: 'arm_check', rank: 0, kind: 'arm_check', head: say('Ein anderes Printloom hat den Arm bewegt'),
      lines: [say(status.running ? 'Greifer, Druckbett und Regal ansehen und oben bestätigen, dann fortsetzen.'
        : 'Arm übernommen. Greifer, Druckbett und Regal prüfen und oben bestätigen.')], jump: 'rack' })
  }
  if (emergency) {
    out.push({ key: 'estop', rank: 0, kind: 'estop', head: say('Notaus aktiv'),
      lines: [say('Alles ansehen, dann oben „Betrieb fortsetzen“.')] })
  }
  const help = status.error_help
  if (help && !(status.arm_check && help.class === 'arm_unchecked')) {
    out.push({ key: `halt:${help.class}`, rank: 0, kind: 'halt', head: say(help.title),
      lines: [say(help.fix)], jump: 'fault' })
  } else if (!help && status.running && status.paused) {
    out.push({ key: 'paused', rank: 0, kind: 'paused', head: say('Die Farm ist pausiert'),
      lines: status.error ? [{ farm: status.error }] : [], jump: 'controls' })
  }
  const rec = status.recovery
  if (rec && !replacesRecovery(help)) {
    const h = recoveryHint(rec)
    out.push({ key: 'recovery', rank: 0, kind: 'recovery',
      head: say(rec.running === false ? 'Laut letztem Stand liegt noch eine Platte im Greifer oder Drucker'
        : 'Der letzte Lauf wurde unterbrochen'),
      lines: [h.armFull && say(h.arm.key, ...h.arm.args), h.bedFull && say(h.bed.key, ...h.bed.args)].filter(Boolean),
      jump: 'recovery' })
  } else if (!rec && status.needs_home && !status.arm_check) {   // erst bestätigen, dann referenzieren
    out.push({ key: 'needs_home', rank: status.running ? 0 : 2, kind: 'needs_home',
      head: say('Position des OTTOeject unbekannt'),
      lines: [say('Nachsehen, ob der Arm frei steht. Vor der nächsten Bewegung wird referenziert.')] })
  }
  return out
}

function rackRows({ rack, forecast, status, pending, takenSlots }) {
  const out = []
  const help = status.error_help?.class
  const full = help === 'no_slot' ? status.full_help : forecast?.full_help
  const freeing = full?.take?.slot

  const done = Object.entries(rack.slots ?? {}).filter(([, s]) => s?.status === 'done').map(([k]) => k)
  // Gerade entnommen: Die Zeile bleibt mit „Rückgängig“ stehen, zählt aber nicht mehr.
  const slots = [...new Set([...done, ...takenSlots])].sort(slotOrder)
  const rows = slots.map(slot => ({
    slot, open: done.includes(slot), file: rack.slots?.[slot]?.file_name ?? null, frees: slot === freeing,
  }))
  const open = rows.filter(r => r.open)
  const rankOf = (r) => (r.frees ? (help === 'no_slot' ? 0 : 1) : 2)
  if (open.length >= GROUP_DONE_FROM) {
    out.push({ key: 'done-group', rank: Math.min(...open.map(rankOf)), kind: 'done-group',
      head: say('{0} fertige Drucke entnehmen', open.length), lines: [], count: open.length,
      items: [...rows].sort((a, b) => Number(b.frees) - Number(a.frees)) })
  } else {
    for (const r of rows) {
      out.push({ key: `done:${r.slot}`, rank: r.open ? rankOf(r) : 2, kind: 'done',
        head: say('Fertigen Druck entnehmen: Regal {0}, Fach {1}', ...r.slot.split('-')),
        lines: r.open && r.frees ? [say('Das schafft Platz für den nächsten Druck.')] : [],
        item: r, count: r.open ? 1 : 0 })
    }
  }

  // Regal voll: nur, wenn die Farm nicht schon deshalb steht (dann sagt es die Zeile oben).
  if (help !== 'no_slot' && forecast?.no_slot > 0) {
    out.push({ key: 'rack-full', rank: 1, kind: 'rack-full',
      head: say('Regal voll: für {0} wartende Drucke ist kein Fach frei', forecast.no_slot),
      lines: (forecast.full_help?.racks ?? []).map(r => say(r.template, ...r.params)), jump: 'rack' })
  }

  const missing = forecast?.missing_plates ?? 0
  if (rack.plates_open > 0) {
    out.push({ key: 'plate', rank: missing > 0 || rack.magazine_count === 0 ? 1 : 2, kind: 'plate',
      head: say('Leere Platte nachlegen'),
      lines: missing > 0 ? [say('{0} wartende Drucke haben keine leere Platte.', missing)] : [] })
  } else if (help !== 'magazine_empty' && (missing > 0 || (!forecast && pending > 0 && rack.magazine_count === 0))) {
    out.push({ key: 'no-plates', rank: 1, kind: 'no-plates', head: say('Leere Platten nachfüllen'),
      lines: [missing > 0 ? say('{0} wartende Drucke haben keine leere Platte.', missing)
        : say('Keine leeren Platten eingetragen.')], jump: 'rack' })
  }
  return out
}

function jobRows({ jobs, forecast, status, limit }) {
  const out = []
  const help = status.error_help?.class
  for (const job of jobs) {
    const name = job.fileName ?? ''
    if (job.status === 'error') {
      out.push({ key: `error:${job.id}`, rank: 2, kind: 'failed', head: say('Fehlgeschlagen: {0}', name),
        lines: job.reason ? [{ farm: job.reason }] : [], jump: 'queue' })
      continue
    }
    if (job.status !== 'pending' && !ACTIVE.includes(job.status)) continue
    if (ACTIVE.includes(job.status) && !['too_tall', 'too_tall_end', 'bed_lost'].includes(help)
      && needsHand(job, limit) === true) {
      out.push({ key: `hand:${job.id}`, rank: 1, kind: 'by-hand', head: say('Druck von Hand herausnehmen: {0}', name),
        lines: [say('Der Arm holt ihn nicht. Die Farm wartet nach dem Druck auf dich.')], jump: 'queue' })
    }

    const spool = forecast?.spools?.[job.id]
    const filament = job.deferred?.class === 'ams_unmatched' || job.needs_ams === true
    if (filament || spool?.state === 'no_material') {
      // Steht die Farm genau deshalb, nennt es die Zeile oben.
      if (!(help === 'ams_unmatched' && job.needs_ams === true)) {
        out.push({ key: `filament:${job.id}`, rank: 1, kind: 'filament', head: say('Filament fehlt oder passt nicht: {0}', name),
          lines: job.deferred?.reason ? [{ farm: job.deferred.reason }] : [], jump: 'queue' })
      }
    } else if (spool?.state === 'short') {
      out.push({ key: `short:${job.id}`, rank: 1, kind: 'filament', head: say('Filament reicht nicht: {0}', name),
        lines: spool.trays?.length ? [say('Spule tauschen: {0}', spool.trays.join(', '))] : [], jump: 'queue' })
    } else if (job.status === 'pending' && job.deferred) {
      out.push({ key: `deferred:${job.id}`, rank: 2, kind: 'deferred', head: say('Zurückgestellt: {0}', name),
        lines: job.deferred.reason ? [{ farm: job.deferred.reason }] : [], jump: 'queue' })
    }
  }
  return out
}

/* → { items (nach Rang), count, urgent: [keys], unknown: [say, …], loading }.
   status/rack = null heißt „nicht bekannt“, nicht „nichts da“. */
export function buildTodo({ status = null, rack = null, forecast = null, maintenance = null,
  limit = null, takenSlots = [], emergency = false } = {}) {
  const items = []
  const unknown = []
  if (!status) unknown.push(say('Farm-Status unbekannt.'))
  if (!rack) unknown.push(say('Regal-Stand unbekannt.'))
  if (!maintenance) unknown.push(say('Wartungsstand unbekannt.'))

  const jobs = status?.jobs ?? []
  const state = status ?? {}
  const pending = jobs.filter(j => j.status === 'pending').length
  if (status) items.push(...haltRows(status, emergency))
  if (rack) items.push(...rackRows({ rack, forecast, status: state, pending, takenSlots }))
  if (status) items.push(...jobRows({ jobs, forecast, status: state, limit }))
  for (const m of maintenance?.items ?? []) {
    if (!m.due) continue
    items.push({ key: `maintenance:${m.id}`, rank: 2, kind: 'maintenance',
      head: say('Wartung fällig: {0}', m.name), lines: [], jump: 'maintenance' })
  }
  // Ohne Vorschau sind Platten, Fächer und Filament nicht geprüft, ohne Höhengrenze nicht,
  // ob der laufende Druck von Hand heraus muss.
  if (!forecast) unknown.push(say('Vorschau unbekannt.'))
  if (limit == null && jobs.some(j => ACTIVE.includes(j.status) && !j.by_hand)) {
    unknown.push(say('Höhengrenze unbekannt: Ob der laufende Druck von Hand heraus muss, ist nicht geprüft.'))
  }
  if (forecast?.spools) {
    const n = Object.values(forecast.spools).filter(s => s.state === 'unknown').length
    if (n) unknown.push(say('Filament-Stand für {0} Drucke unbekannt, nicht geprüft.', n))
  }

  items.sort((a, b) => a.rank - b.rank)        // stabil: innerhalb eines Rangs die Reihenfolge oben
  return {
    items,
    count: items.reduce((n, i) => n + (i.count ?? 1), 0),
    urgent: items.filter(i => i.rank === 0).map(i => i.key),
    unknown,
    loading: !status && !rack,
  }
}

/* Wann die Daten neu geholt werden: nur wenn sich am Status etwas ändert, das die Liste
   betrifft. Fortschritt und Restzeit gehören nicht dazu (kein heimliches Polling). */
export function todoSignature(status) {
  if (!status) return ''
  return JSON.stringify([status.running, status.paused, status.error_class, status.bed, status.arm?.holding,
    !!status.recovery, !!status.needs_home, !!status.arm_check,
    status.current_job_id,
    (status.jobs ?? []).map(j => [j.id, j.status, j.slot, j.object_height_mm, j.deferred?.class, j.needs_ams])])
}
