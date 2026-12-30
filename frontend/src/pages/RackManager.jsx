import React, { useState, useEffect, useCallback } from 'react'
import { pushToast } from '../services/toast'
import { autofarmService, rackManagerService } from '../services/api'
import { apiError } from '../services/apiError'
import { parseNumber, parseRackForm, rackSaveError } from '../services/rackForm'
import { isCompact } from '../services/rackUtils'
import { endSlots, slotChange } from '../services/rackBoard'
import { useAutoRefresh } from '../services/useAutoRefresh'
import { useLanguage } from '../services/i18n'
import HoldButton from '../components/HoldButton'
import PageHeader from '../components/PageHeader'
import RackBoard from '../components/RackBoard'
import { useRackChanged } from '../components/Taken'
import RackPreview from '../components/RackPreview'
import BusyButton from '../components/BusyButton'

/* Erstes und letztes Fach je Regal sperren. Kein eigener Speicher: Der Schalter zeigt und
   setzt den Fachstatus 'off', auch beim Kompakt-Regal. */
function EndSlots({ rackData, jobs, running, onStatus, tr }) {
  const racks = endSlots(rackData, { jobs, running })
  if (!racks.length) return null
  return (
    <div className="card">
      <p className="section-label">{tr('Erstes und letztes Fach')}</p>
      <p className="text-xs text-surface-400 mb-3">
        {tr('Ein gesperrtes Fach muss leer sein. Ein hoher Druck aus dem Nachbarfach darf hineinragen, und die Kalibrierung kann das Fach weiter anfahren.')}
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {racks.map(r => (
          <section key={r.nr} aria-label={tr('Regal {0}', r.nr)}>
            <h3 className="text-sm font-semibold text-surface-200">{tr('Regal {0}', r.nr)}</h3>
            {r.slots.map(s => (
              <div key={s.key} className="flex items-center gap-3 min-h-[var(--hit)] py-1">
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-surface-200">{tr('Fach {0}', s.n)}{s.on && ` · ${tr('Gesperrt')}`}</p>
                  {/* Beim Kompakt-Regal ist Fach 1 oben, beim Original unten. */}
                  <p className="text-[11px] text-surface-400">
                    {(s.n === 1) === r.compact ? tr('Oberstes Fach') : tr('Unterstes Fach')}
                    {s.blocked === 'plate' && ` · ${tr('Hier liegt eine leere Platte')}`}
                    {s.blocked === 'busy' && ` · ${tr('Belegt oder für einen Druck reserviert')}`}
                  </p>
                </div>
                {/* Freigeben halten wie in der Regal-Ansicht: Der Arm legt dort danach wieder ab. */}
                {s.on
                  ? <HoldButton targetKey={s.key} onConfirm={() => onStatus(s.key, 'free')}
                      aria-label={`${tr('Regal {0}, Fach {1}', r.nr, s.n)}: ${tr('Fach freigeben')}`}
                      hint={tr('Die Farm darf hier danach wieder ablegen.')}>{tr('Fach freigeben')}</HoldButton>
                  : <button type="button" className="btn btn-ghost btn-sm" disabled={!!s.blocked}
                      aria-label={`${tr('Regal {0}, Fach {1}', r.nr, s.n)}: ${tr('Fach sperren')}`}
                      onClick={() => onStatus(s.key, 'off')}>{tr('Fach sperren')}</button>}
              </div>
            ))}
          </section>
        ))}
      </div>
    </div>
  )
}

/* ── Main Component ───────────────────────────────────────────────── */
function RackManager() {
  const { tr } = useLanguage()
  const [data, setData]             = useState(null)
  const [numRacks,    setNumRacks]    = useState(3)
  const [slotsPerRack, setSlotsPerRack] = useState(6)
  const [slotH, setSlotH]           = useState(50)
  const [slotTol, setSlotTol]       = useState(20)   // Fächer-Toleranz (mm)
  const [saving, setSaving]         = useState(false)
  // Ohne Auskunft gilt die Farm als laufend: Ein Fach, in das gedruckt wird, bleibt gesperrt.
  const [farm, setFarm]             = useState({ running: true, jobs: [] })

  const showFeedback = (msg, ok = true) => pushToast(msg, ok ? 'success' : 'error')

  const load = useCallback(async () => {
    try {
      const r = await rackManagerService.getAll()
      setData(r.data)
      setNumRacks(r.data.num_racks      ?? 3)
      setSlotsPerRack(r.data.slots_per_rack ?? 6)
      setSlotH(r.data.slot_height_mm ?? 50)
      setSlotTol(r.data.slot_tolerance_mm ?? 20)
    } catch {
      showFeedback(tr('Laden fehlgeschlagen'), false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  /* Keep the rack visualization current without clobbering the config
     input fields (num racks / slots / height) that `load` also seeds.
     Refreshes on interval and when the tab/PWA regains focus. */
  const refreshData = useCallback(async () => {
    try {
      const r = await rackManagerService.getAll()
      setData(r.data)
    } catch {}
  }, [])
  useAutoRefresh(refreshData, 12000)
  useRackChanged(refreshData)
  const refreshFarm = useCallback(async () => {
    try {
      const { data: s } = await autofarmService.getStatus(true)
      setFarm({ running: !!s.running, jobs: s.jobs ?? [] })
    } catch (e) { console.warn('Farm-Status nicht geladen:', e?.message || e) }
  }, [])
  useAutoRefresh(refreshFarm, 12000)

  const handleResetSlot = async (slotId) => {
    try {
      await rackManagerService.updateSlot(slotId, { status: 'free', file_name: null })
      await load()
      showFeedback(tr('Fach {0} zurückgesetzt', slotId))
    } catch (e) {
      showFeedback(apiError(e, tr('Zurücksetzen fehlgeschlagen')), false)
    }
  }

  // 'off' = gesperrt (leer), 'locked' = belegt, 'free' = freigeben.
  const handleSlotStatus = async (slotId, status) => {
    const { body, done } = slotChange(status, slotId)
    try {
      await rackManagerService.updateSlot(slotId, body)
      await refreshData()             // nicht load(): getippte Konfiguration bleibt stehen
      showFeedback(done)
    } catch (e) {
      showFeedback(apiError(e, tr('Fach konnte nicht geändert werden')), false)
    }
  }

  const handleResetAll = async () => {
    try {
      // Nur, was beim Drücken als fertig zu sehen war UND es im Server noch ist.
      // Druckende und gesperrte Fächer räumt man einzeln.
      const res = await rackManagerService.clearSlots({ slot_ids: doneIds, only_status: 'done' })
      await load()
      const n = res.data?.cleared ?? doneIds.length
      showFeedback(tr('{0} Fach/Fächer zurückgesetzt', n))
    } catch (e) {
      showFeedback(apiError(e, tr('Zurücksetzen fehlgeschlagen')), false)
    }
  }

  // Bestand eines Magazins eintragen; `ri` zählt ab 0.
  const saveMagazine = async (ri, text) => {
    const { value, error } = parseNumber(text, 'magazine_count', data?.limits || {})
    if (error) return showFeedback(tr('Magazin R{0}: {1}', ri + 1, error), false)
    if (value === (data?.magazine_counts?.[ri] ?? 0)) return
    try {
      await rackManagerService.setMagazine(ri + 1, value)
      await refreshData()
      window.dispatchEvent(new CustomEvent('printloom:rackConfigSaved'))
      showFeedback(tr('Magazin R{0}: {1} Platten', ri + 1, value))
    } catch (e) {
      showFeedback(rackSaveError(e) || tr('Magazin-Zähler speichern fehlgeschlagen'), false)
    }
  }

  const togglePlate = async (id) => {
    const has = !!data?.slots?.[id]?.empty_plate
    try {
      await rackManagerService.updateSlot(id, { empty_plate: !has })
      await refreshData()
      window.dispatchEvent(new CustomEvent('printloom:rackConfigSaved'))
      showFeedback(has ? tr('Fach {0}: keine Leerplatte mehr', id) : tr('Fach {0}: Leerplatte liegt drin', id))
    } catch (e) {
      showFeedback(apiError(e, tr('Markierung konnte nicht geändert werden')), false)
    }
  }

  const handleSave = async () => {
    // Geprüft statt Number(): Ein geleertes Feld wurde bis v1.1.49 still 0.
    const { body, errors } = parseRackForm({
      num_racks: numRacks, slots_per_rack: slotsPerRack, slot_height_mm: slotH, slot_tolerance_mm: slotTol,
    }, data?.limits || {})
    const bad = Object.entries(errors)
    if (bad.length) return showFeedback(bad.map(([k, v]) => `${k}: ${v}`).join(' · '), false)
    setSaving(true)
    try {
      await rackManagerService.updateConfig(body)
      await load()
      showFeedback(tr('Gespeichert'))
    } catch (e) {
      showFeedback(rackSaveError(e), false)
    } finally {
      setSaving(false)
    }
  }

  const slots = data?.slots ?? {}
  // Ohne Magazin füllt sich nichts von selbst auf.
  const refills = !data?.mixed && (data?.magazine_slot ?? 0) > 0
  const doneIds = Object.keys(slots).filter(k => slots[k].status === 'done')
  // Kompakt-Regal: Fachabstand und Armbewegung hängen zusammen (CompactRackPlan
  // speichert beides). Hier geändert, liefen sie auseinander — deshalb nur lesen.
  const compact = isCompact(data)
  const locked = compact || !!data?.mixed       // verschieden gebaut: nur im Setup

  const counts = Object.values(slots).reduce((acc, s) => {
    acc[s.status] = (acc[s.status] ?? 0) + 1
    return acc
  }, {})

  const hasChanges = data
    && (Number(numRacks)     !== data.num_racks
      || Number(slotsPerRack) !== data.slots_per_rack
      || Number(slotH)        !== data.slot_height_mm
      || Number(slotTol)      !== data.slot_tolerance_mm)

  return (
    <div className="space-y-6">
      <PageHeader title={tr('Regal')} />

      {/* ── Config ───────────────────────────────────────── */}
      <div className="card">
        <p className="section-label">{tr('Regal-Konfiguration')}</p>
        {data?.mixed && (
          <p className="text-xs text-surface-500 mb-3">
            {tr('Die Regale sind verschieden gebaut. Bauart, Fächer und Inhalt änderst du im Setup-Assistenten, Schritt „Regal“.')}
          </p>
        )}
        {compact && !data?.mixed && (
          <p className="text-xs text-surface-500 mb-3">
            {tr('Kompakt-Regal: Regale, Fächer, Fachabstand und leere Platten änderst du im Setup-Assistenten (Schritt „Regal“) — dort werden Regal und Armbewegung zusammen gespeichert.')}
          </p>
        )}
        {!data?.mixed && <>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-4">
          <div>
            <label className="text-xs text-surface-500 block mb-1">
              {tr('Anzahl Racks')}
              <span className="text-surface-700 ml-1">{tr('(nebeneinander)')}</span>
            </label>
            <input aria-label={tr('Anzahl Racks')}
              type="number" min="1" max={data?.limits?.num_racks?.[1]} value={numRacks} disabled={locked}
              onChange={e => setNumRacks(e.target.value)}
              className="font-mono w-full"
            />
          </div>
          <div>
            <label className="text-xs text-surface-500 block mb-1">
              {tr('Fächer pro Rack')}
              <span className="text-surface-700 ml-1">{tr('(übereinander)')}</span>
            </label>
            <input aria-label={tr('Fächer pro Rack')}
              type="number" min="1" max={data?.limits?.slots_per_rack?.[1]} value={slotsPerRack} disabled={locked}
              onChange={e => setSlotsPerRack(e.target.value)}
              className="font-mono w-full"
            />
          </div>
          <div>
            <label className="text-xs text-surface-500 block mb-1">{tr('Fachhöhe (mm)')}</label>
            <input aria-label={tr('Fachhöhe (mm)')}
              type="number" min="10" max="500" step="1" value={slotH} disabled={locked}
              onChange={e => setSlotH(e.target.value)}
              className="font-mono w-full"
            />
          </div>
          {!compact && <div>
            <label className="text-xs text-surface-500 block mb-1">
              {tr('Fächer-Toleranz (mm)')}
              <span className="text-surface-700 ml-1">{tr('(Überstand nach oben)')}</span>
            </label>
            <input aria-label={tr('Fächer-Toleranz (mm)')}
              type="number" min="0" max="100" step="1" value={slotTol}
              onChange={e => setSlotTol(e.target.value)}
              className="font-mono w-full"
            />
            <p className="text-[11px] text-surface-600 mt-1">
              {tr('Wie weit ein Objekt über sein oberstes Fach ragen darf, bevor ein weiteres reserviert wird. Höher = weniger Fächer, aber Kollisionsgefahr.')}
            </p>
          </div>}
        </div>

        {/* 2.4 — Live-Vorschau: aktualisiert sich beim Tippen */}
        <RackPreview numRacks={numRacks} slotsPerRack={slotsPerRack} slotHeightMm={slotH}
          topDown={compact} limits={data?.limits} />

        <div className="flex items-center gap-4">
          <BusyButton busy={saving} busyLabel={tr('Speichert...')} onClick={handleSave} disabled={saving || !hasChanges || locked} className="btn btn-primary">{tr('Speichern')}</BusyButton>
          {data && (
            <span className="text-xs text-surface-600 font-mono">
              {tr('Aktuell: {0} Racks × {1} Fächer = {2} gesamt · {3} mm', data.num_racks, data.slots_per_rack, data.num_racks * data.slots_per_rack, data.slot_height_mm)}
            </span>
          )}
        </div>
        </>}
      </div>

      {/* ── Stats ────────────────────────────────────────── */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {[
          { key: 'free',     label: 'Leer',   dot: 'dot-gray'  },
          { key: 'ready',    label: 'Bereit', dot: 'dot-green' },
          { key: 'printing', label: 'Druckt', dot: 'dot-blue'  },
          { key: 'done',     label: 'Fertig', dot: 'dot-amber' },
        ].map(({ key, label, dot }) => (
          <div key={key} className="card text-center py-3">
            <span className={`dot ${dot} mx-auto block mb-1.5`} />
            <p className="text-2xl font-bold font-mono text-surface-200">{counts[key] ?? 0}</p>
            <p className="text-xs text-surface-500 mt-0.5">{tr(label)}</p>
          </div>
        ))}
      </div>

      <EndSlots rackData={data} jobs={farm.jobs} running={farm.running} onStatus={handleSlotStatus} tr={tr} />

      {/* ── Rack Visual ──────────────────────────────────── */}
      <div className="card">
        <div className="flex items-center justify-between mb-4">
          <p className="section-label">{tr('Rack Übersicht')}</p>
          <div className="flex gap-2">
            {doneIds.length > 0 && (
              <HoldButton onConfirm={handleResetAll} targetKey={doneIds.join()}
                hint={refills
                  ? tr('Fertige Platten entnehmen — Magazin füllt sich automatisch wieder auf')
                  : tr('Nur bestätigen, wenn die Platten wirklich heraus sind.')}>
                {tr('Alle entnehmen')}
              </HoldButton>
            )}
            <button onClick={load} className="btn btn-ghost btn-sm text-xs">{tr('Aktualisieren')}</button>
          </div>
        </div>

        <RackBoard rackData={data} jobs={farm.jobs} running={farm.running}
          onClear={handleResetSlot} onLock={handleSlotStatus} onPlate={togglePlate} onMagazine={saveMagazine} />
        <p className="mt-4 pt-3 border-t border-surface-700 text-xs text-surface-500">{tr('Status wird von Auto Farm verwaltet')}</p>
      </div>

    </div>
  )
}

export default RackManager
