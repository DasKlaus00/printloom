/* Kalibrierung: Reihenfolge und Stand, ohne Oberfläche (seit v1.1.102).
   Gerechnet wird hier nichts, was der Arm fährt — das macht der Server
   (backend/app/services/calibration.py) und schickt das Ergebnis in `data` zurück. */

/* Die Schritte des Ablaufs am Kompakt-Regal. `key` = einstellbar und so einzumessen. */
export const FLOW = {
  grab: [
    { id: 'travel', title: 'Vor das Regal', text: 'Der leere Arm fährt seitlich vor das Regal.' },
    { id: 'height', title: 'Auf Höhe unter der Platte', text: 'Etwas tiefer als die Platte, damit nichts streift.' },
    { id: 'front', title: 'Bis kurz vor das Fach', text: 'Gerade vor, noch außerhalb.' },
    { id: 'in', key: 'grab_in', axes: ['z', 'y'], title: 'Unter die Platte hinein',
      text: 'Langsam ganz hinein, ohne die Platte zu berühren. Höhe und Tiefe nachstellen, bis es passt.' },
    { id: 'lift', key: 'grab_lift', axes: ['z'], title: 'Platte aufnehmen',
      text: 'Anheben, bis der Magnet die Platte trägt. Genau in dieser Höhe wird sie herausgezogen.' },
    { id: 'out', title: 'Gerade herausziehen', text: 'Der Arm kommt mit der Platte zurück.' },
  ],
  store: [
    { id: 'carry', title: 'Mit der Platte vor das Regal', text: 'Die Platte hängt am Greifer, der Arm steht zurückgezogen und etwas höher als das Fach.' },
    { id: 'entry', key: 'store_entry', axes: ['y', 'z'], title: 'Vor, bis die Platte vorne aufliegt',
      text: 'Die Platte biegt sich vorne durch, darum kommt sie höher an. So weit vor, bis ihre Vorderkante auf dem Fach liegt.' },
    { id: 'level', key: 'store_level', axes: ['z'], title: 'Auf Fachhöhe absenken',
      text: 'Von hier wird gerade hineingeschoben.' },
    { id: 'push', key: 'store_push', axes: ['y'], title: 'Gerade hineinschieben',
      text: 'Nur Y, bis die Platte ganz im Fach liegt.' },
    { id: 'release', key: 'store_release', axes: ['z'], title: 'Nach unten lösen',
      text: 'Der Arm geht nach unten, die Platte bleibt liegen und löst sich vom Magneten.' },
    { id: 'leave', title: 'Leer zurückziehen', text: 'Nur Y zurück, die Platte bleibt im Fach.' },
  ],
}

export const PRINTER_POINTS = [
  { key: 'eject', op: 'eject', title: 'Platte herausholen',
    text: 'Der Greifer steht ganz unter bzw. an der Platte im Drucker, genau dort, wo er sie greift.' },
  { key: 'load', op: 'place', title: 'Platte einlegen',
    text: 'Der Greifer steht dort, wo die Platte auf dem Druckbett liegt.' },
  { key: 'move', op: 'move_to_printer', title: 'Warteposition vor dem Drucker', optional: true,
    text: 'Hier wartet der Arm zurückgezogen. Ohne eigenen Wert gilt die Position zum Herausholen.' },
]
export const DOOR_POINTS = [
  { key: 'door_open', op: 'open_door', title: 'Tür öffnen: erster Punkt',
    text: 'Der Arm steht vor der geschlossenen Tür, unterhalb des Griffpunkts. Der Rest der Bewegung folgt daraus.' },
  { key: 'door_close', op: 'close_door', title: 'Tür schließen: erster Punkt',
    text: 'Der Arm steht zurückgezogen (Y 0) an der offenen Tür.' },
]

const printerOf = (data, id) => data?.printers?.find(p => p.id === id) || data?.printers?.[0]

/** Regale, die wirklich dastehen. `content` nennt das Backend nur bei verschieden gebauten. */
export const realRacks = (data) => (data?.racks ?? []).filter(r => r.content !== 'none')

/** Regale mit dem Kompakt-Ablauf. Sind alle gleich gebaut, sagt es das gemeinsame Feld. */
export const compactRacks = (data) => realRacks(data).filter(r => (data.mixed ? r.compact : data.compact))

/** Wo der Fachabstand gemessen wird: einmal je Bauart, an einem schon eingemessenen Regal.
 *  → [{racks: [Nummern], nr (null = erst ein Regal einmessen), pitch, done}] */
export function pitchGroups(data) {
  if (!data?.mixed) {
    return [{ racks: null, nr: data?.racks?.find(r => r.calibrated)?.nr ?? null,
              pitch: data?.pitch, done: !!data?.pitch_calibrated }]
  }
  const groups = new Map()
  for (const r of realRacks(data)) {
    const key = `${r.compact}:${r.pitch}`
    groups.set(key, [...(groups.get(key) ?? []), r])
  }
  return [...groups.values()].map(list => ({
    racks: list.map(r => r.nr), nr: list.find(r => r.calibrated)?.nr ?? null,
    pitch: list[0].pitch, done: list.some(r => !!r.pitch_calibrated) }))
}

/** Fächer eines Regals zum Anfahren, Magazin eingeschlossen. */
export function rackSlots(data, nr) {
  const own = (data?.mixed && data.racks.find(r => r.nr === nr)) || data
  return { slots: own.slots, magazine: own.magazine_slot || 0, compact: !!own.compact }
}

/** Die Stufen mit Fortschritt. Nur was zu dieser Anlage gehört. */
export function stagesOf(data, printerId) {
  if (!data) return []
  const path = data.path
  const pathDone = (op) => FLOW[op].filter(s => s.key).map(s => !!path?.calibrated?.[s.key])
  const p = printerOf(data, printerId)
  const pts = (list) => list.filter(x => !x.optional).map(x => !!p?.points?.[x.key]?.calibrated)
  const stage = (id, title, parts) => ({ id, title, done: parts.filter(Boolean).length, total: parts.length })
  return [
    stage('racks', 'Regale', [...realRacks(data).map(r => !!r.calibrated), ...pitchGroups(data).map(g => g.done)]),
    compactRacks(data).length > 0 && stage('grab', 'Nehmen', pathDone('grab')),
    compactRacks(data).length > 0 && stage('store', 'Ablegen', pathDone('store')),
    stage('printer', 'Drucker', pts(PRINTER_POINTS)),
    p?.enclosed && p?.door && stage('door', 'Tür', pts(DOOR_POINTS)),
    stage('test', 'Testen', []),
    stage('fine', 'Feinjustieren', []),
  ].filter(Boolean)
}

/** Fahrpunkt eines Schritts aus den gespeicherten Werten; null = noch keiner. */
export const stepPoint = (data, op, id) => data?.path?.steps?.[op]?.find(w => w.id === id) || null

/** Nächster Schritt nach `index`; am Ende bleibt es beim letzten. */
export const nextStep = (op, index) => Math.min(index + 1, FLOW[op].length - 1)

/** Das Fach, das am weitesten vom Messfach entfernt liegt — dort wird der Abstand am genauesten. */
export function farSlot(data, rack) {
  const ref = data?.racks?.find(r => r.nr === rack)?.slot || 1
  const { slots } = rackSlots(data, rack)
  return ref > slots / 2 ? 1 : slots
}

/** Halte des Schnelltests: vor dem ersten und letzten Fach jedes Regals, vor dem Magazin und
 *  auf Höhe des Druckers. Der Arm bleibt überall draußen. Ein Regal, dessen Höhe nur geschätzt
 *  ist, bleibt weg: Dort gibt es noch nichts zu prüfen. */
export function quickStops(data, printerId) {
  const out = []
  for (const r of realRacks(data)) {
    if (r.estimated) continue
    const { slots, magazine } = rackSlots(data, r.nr)
    for (const slot of new Set([1, slots, magazine].filter(s => s > 0))) out.push({ key: 'rack', rack: r.nr, slot })
  }
  const p = printerOf(data, printerId)
  if (p) out.push({ key: 'move', printer: p.id })
  return out
}

/** Wohin der Tipp auf eine rote Meldung führt (`target` vom Backend, `fix.target`).
 *  Auf dieser Seite: Stufe, Zeile, offener Punkt und die Auswahl; nur Genanntes wird gesetzt. */
export function fixJump(data, target) {
  if (!target) return null
  if (target.page !== 'kalibrierung') return { page: target.page, section: target.section || null }
  const out = { page: target.page, stage: target.stage, row: target.row || null, open: '' }
  for (const key of ['rack', 'slot', 'printer']) if (target[key]) out[key] = target[key]
  if (target.stage === 'racks') {
    const n = pitchGroups(data).findIndex(g => !g.racks || g.racks.includes(target.rack))
    out.open = `pitch:${Math.max(0, n)}`
  }
  return out
}

/** „+0,4“ — Zahl mit Vorzeichen für die Feinjustierung. */
export const signed = (v) => (v > 0 ? `+${v}` : `${v}`).replace('-', '−')

/** Zustand der Farm-Schalter: welche Operationen fahren schon mit den Werten von hier? */
export function farmOps(data, printerId) {
  const p = printerOf(data, printerId)
  const out = []
  const classic = data?.mixed ? realRacks(data).filter(r => !r.compact) : data?.compact ? [] : [data]
  if (classic.length) {
    out.push({ op: 'grab', on: !!data?.use?.grab, title: 'Platte aus dem Regal holen' })
    if (classic.some(r => r?.magazine_slot > 0)) out.push({ op: 'grab_magazine', on: !!data?.use?.grab_magazine, title: 'Platte aus dem Magazin holen' })
    out.push({ op: 'store', on: !!data?.use?.store, title: 'Platte ins Regal legen' })
  }
  const titles = { open_door: 'Tür öffnen', close_door: 'Tür schließen', move_to_printer: 'Vor Drucker fahren',
                   eject: 'Auswerfen', place: 'Einlegen' }
  for (const [op, title] of Object.entries(titles)) {
    if (op.endsWith('_door') && !(p?.enclosed && p?.door)) continue
    out.push({ op, on: !!p?.use?.[op], title, printer: p?.id })
  }
  return out
}
