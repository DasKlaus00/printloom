/* „+ Druck“ in Auto Farm: hochladen (in die Bibliothek) und einreihen, ohne doppelt einzureihen.
   Upload, Prüfungen und Einreihen sind dieselben Endpunkte wie in der Datei-Bibliothek. */

export const printable = (name) => /\.(3mf|gcode)$/i.test(String(name ?? ''))

/** Zuletzt Gedrucktes aus der Historie, das noch in der Bibliothek liegt (je Datei und Platte einmal). */
export function recentPrints(history, files, limit = 5) {
  const byId = new Map(files.map(f => [f.id, f]))
  const seen = new Set()
  const out = []
  for (const h of history ?? []) {
    const file = byId.get(h.fileId)
    const key = `${h.fileId}:${h.plate ?? ''}`
    if (!file || !printable(file.original_filename) || seen.has(key)) continue
    seen.add(key)
    out.push({ key, fileId: h.fileId, fileName: file.original_filename, plate: h.plate ?? null, plateTotal: h.plateTotal ?? null })
    if (out.length >= limit) break
  }
  return out
}

/** 'risk' | 'unknown' | 'ok' — wie „!“ und „?“ in der Bibliothek; nicht geprüft ist nie ok. */
export async function crashState(api, fileId, plate) {
  try {
    const { data } = await api.crashCheck(fileId, plate)
    if (data?.crash_risk) return 'risk'
    return data?.unknown ? 'unknown' : 'ok'
  } catch { return 'unknown' }
}

/** Läuft die Farm, druckt sie Eingereihtes ohne weiteren Klick. Unbekannt zählt wie „läuft“. */
export async function farmState(api) {
  try {
    const { data } = await api.getStatus(true)
    return data?.running === false ? 'off' : 'running'
  } catch { return 'unknown' }
}

/** Wie viele Platten das Einreihen in die Warteschlange stellt; null = unbekannt. */
export async function plateCount(api, { fileId, fileName, plate = null }) {
  if (plate != null || !/\.3mf$/i.test(String(fileName ?? ''))) return 1
  try {
    const { data } = await api.getQuickMeta(fileId)
    return data?.plate_count > 0 ? data.plate_count : null
  } catch { return null }
}

const jobsOf = (r) => (Array.isArray(r?.data) ? r.data : r?.data?.jobs ?? [])

/** Reiht ein und meldet ehrlich, was daraus wurde:
    { state: 'added' }                    steht in der Warteschlange
    { state: 'failed', error, before }    sicher nicht drin
    { state: 'unknown', before }          keine Antwort oder Serverfehler, nicht in der Warteschlange gefunden
    `before`: Job-Nummern dieser Datei vor dem ersten Versuch. Ein neuer Versuch schaut damit
    zuerst nach, ob der alte doch angekommen ist, und schickt dann nichts mehr. */
export async function enqueueOnce(api, { fileId, plate = null, before = null }) {
  const ids = async () => jobsOf(await api.getQueue())
    .filter(j => j.fileId === fileId && (plate == null || j.plate === plate)).map(j => j.id)
  const arrived = async (old) => (await ids()).some(id => !old.includes(id))
  let old = before
  try {
    if (old) {
      if (await arrived(old)) return { state: 'added' }
    } else old = await ids()
  } catch (error) {
    // Nichts abgeschickt: Ohne Warteschlange ließe sich ein Fehler nicht aufklären.
    return before ? { state: 'unknown', before } : { state: 'failed', error, before: null }
  }
  try {
    await api.addJobs({ fileId, ...(plate != null ? { plate } : {}) })
    return { state: 'added' }
  } catch (error) {
    // Nur eine Ablehnung (4xx) ist sicher. Bei 5xx kann schon eingereiht sein.
    if (error?.response && !(error.response.status >= 500)) return { state: 'failed', error, before: old }
    try {
      return await arrived(old) ? { state: 'added' } : { state: 'unknown', before: old }
    } catch { return { state: 'unknown', before: old } }
  }
}
