import { useState, useEffect, useCallback } from 'react'
import { fmtDur } from './format'
import { autofarmService, fileService } from './api'
import { gateStart } from './operatingHours'

/* Gemeinsame ETA-Berechnung für Dashboard, AutoFarm & Planer.
   Pro Job zählt die beste verfügbare Druckzeit:
     1. Live-Restzeit des laufenden Jobs (mc_remaining_time, Minuten)
     2. echte Historie aus früheren Läufen (farm_history.json, Wanduhr-Schnitt)  ← B.2
     3. Slicer-Schätzung (quick-meta)
   Wartende Jobs bekommen zusätzlich einen Platten-Wechsel-Aufschlag. */

const _metaCache = {}            // fileId → meta | null  (modulweit, von allen Seiten geteilt)
export const CHANGEOVER_SEC = 180  // ~3 min Platten-Wechsel/Auswurf je wartendem Job
const PRINTING = new Set(['printing', 'running', 'sending'])

// Der Formatierer wohnt in services/format.js; hier nur weitergereicht, damit die
// bisherigen Importe (AutoFarm, Dashboard) gültig bleiben.
export { fmtDur }

/* Lädt die quick-meta einer Datei (gecacht) — vom Planer genutzt. */
export async function ensureMeta(fileId) {
  if (fileId == null) return null
  if (_metaCache[fileId] === undefined) {
    try { _metaCache[fileId] = (await fileService.getQuickMeta(fileId)).data || null }
    catch { _metaCache[fileId] = null }
  }
  return _metaCache[fileId]
}

export function getCachedMeta(fileId) {
  return _metaCache[fileId] ?? null
}

/* Beste reine Druckzeit (Sekunden) eines Jobs aus Live/Platten-Zeit/Historie/Slicer.
   `src` meldet zurück, woher der Wert stammt ('live'|'slicer'|'hist'|'none').
   Platten-Jobs: die Slicer-Zeit DER Platte (meta.plate_times) schlägt die Historie —
   die ist pro Datei gemittelt und damit bei unterschiedlich langen Platten falsch
   (vorher bekam jede Platte die Zeit der ersten → 16 × „3 h 20 min"). */
export function jobPrintSec(job, meta, hist) {
  if (PRINTING.has(job.status) && job.remaining > 0) return { sec: job.remaining * 60, src: 'live' }
  if (job.plate != null) {
    const p = meta?.plate_times?.[job.plate] ?? meta?.plate_times?.[String(job.plate)] ?? 0
    if (p > 0) return { sec: p, src: 'slicer' }
  }
  const h = hist?.[job.fileId] ?? hist?.[String(job.fileId)]
  if (h?.avg_min > 0) return { sec: Math.round(h.avg_min * 60), src: 'hist' }
  const est = meta?.time_seconds || 0
  return { sec: est, src: est > 0 ? 'slicer' : 'none' }
}

/* Die Warteschlange auf der Uhr: wann jeder Job beginnt und endet. Betriebszeiten: Ein
   wartender Job startet nur im Zeitfenster, die Uhrzeit verschiebt sich also um die Lücken
   (totalSec bleibt reine Arbeit). `unsure`: Ab hier fehlt eine Druckzeit. */
export function queueTimeline(jobs, metaOf, hist, settings, now) {
  let printSec = 0, overheadSec = 0, known = 0, histCount = 0, clock = now, unsure = false
  const rows = jobs.map(j => {
    const { sec, src } = jobPrintSec(j, metaOf(j.fileId), hist)
    if (!PRINTING.has(j.status)) {
      overheadSec += CHANGEOVER_SEC
      clock = gateStart(clock + CHANGEOVER_SEC * 1000, settings?.operating_schedule, !!settings?.operating_hours_enabled)
    }
    const startAt = clock
    printSec += sec
    clock += sec * 1000
    if (src === 'hist') histCount++
    if (sec > 0) known++
    else unsure = true
    return { id: j.id, sec, startAt, endAt: clock, unsure }
  })
  const totalSec = printSec + overheadSec
  return { rows, printSec, overheadSec, totalSec, known, histCount, finishAt: totalSec > 0 ? new Date(clock) : null }
}

export function useQueueEta(pollMs = 15000) {
  const [eta, setEta] = useState({
    ready: false, running: false, jobs: 0,
    printSec: 0, overheadSec: 0, totalSec: 0, known: 0, histCount: 0, finishAt: null,
  })

  const compute = useCallback(async () => {
    try {
      // Kein eigener /status-Poll mehr: `running` lässt sich aus der Queue ableiten
      // (ein druckender Job ⇒ Farm läuft). Spart auf Dashboard & AutoFarm je einen
      // doppelten Status-Request pro Intervall.
      const [q, hi, st] = await Promise.all([
        autofarmService.getQueue().catch(() => ({ data: [] })),
        autofarmService.getHistory().catch(() => ({ data: {} })),
        autofarmService.getSettings().catch(() => ({ data: {} })),
      ])
      const hist = hi.data || {}
      const raw = q.data
      const jobs = (Array.isArray(raw) ? raw : (raw?.jobs ?? [])).filter(j => j.status !== 'done')
      const running = jobs.some(j => PRINTING.has(j.status))

      // fehlende Slicer-Druckzeiten nachladen (einmalig je Datei)
      const need = [...new Set(jobs.map(j => j.fileId).filter(id => id != null && _metaCache[id] === undefined))]
      await Promise.all(need.map(id => ensureMeta(id)))

      const { rows: _rows, ...line } = queueTimeline(jobs, getCachedMeta, hist, st.data, Date.now())
      setEta({ ready: true, running, jobs: jobs.length, ...line })
    } catch {
      setEta(e => ({ ...e, ready: true }))
    }
  }, [])

  useEffect(() => {
    compute()
    const t = setInterval(compute, pollMs)
    const onChange = () => compute()
    window.addEventListener('printloom:queueChanged', onChange)
    return () => { clearInterval(t); window.removeEventListener('printloom:queueChanged', onChange) }
  }, [compute, pollMs])

  return eta
}
