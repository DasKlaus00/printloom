import React, { useState, useEffect, useCallback } from 'react'
import { pushToast } from '../services/toast'
import { autofarmService, rackManagerService } from '../services/api'
import { apiError } from '../services/apiError'
import { parseNumber, rackSaveError } from '../services/rackForm'
import { racksOf } from '../services/rackUtils'
import { endSlots, slotChange } from '../services/rackBoard'
import { askCalibration, RACK_TAB_EVENT, takeRackTab } from '../services/pageTarget'
import { useAutoRefresh } from '../services/useAutoRefresh'
import { useLanguage } from '../services/i18n'
import HoldButton from '../components/HoldButton'
import PageHeader from '../components/PageHeader'
import RackBoard from '../components/RackBoard'
import { useRackChanged } from '../components/Taken'
import RackSettings from '../components/RackSettings'
import GlideTabs from '../components/GlideTabs'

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
const TABS = [['board', 'Belegung'], ['lock', 'Sperren'], ['measure', 'Einmessen'], ['test', 'Testen'], ['settings', 'Einstellungen']]

function RackManager({ setCurrentPage }) {
  const { tr } = useLanguage()
  const [data, setData]             = useState(null)
  const [tab, setTab]               = useState('board')
  // Ohne Auskunft gilt die Farm als laufend: Ein Fach, in das gedruckt wird, bleibt gesperrt.
  const [farm, setFarm]             = useState({ running: true, jobs: [] })

  const showFeedback = (msg, ok = true) => pushToast(msg, ok ? 'success' : 'error')

  const load = useCallback(async () => {
    try {
      const r = await rackManagerService.getAll()
      setData(r.data)
    } catch {
      showFeedback(tr('Laden fehlgeschlagen'), false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  // Ein anderer Verweis (Konfiguration) nennt den Reiter, den er meint.
  useEffect(() => {
    const on = () => { const t = takeRackTab(); if (t) setTab(t) }
    on()
    window.addEventListener(RACK_TAB_EVENT, on)
    return () => window.removeEventListener(RACK_TAB_EVENT, on)
  }, [])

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

  const measure = (rack, slot) => {
    askCalibration({ stage: 'racks', rack, slot })
    setCurrentPage?.('kalibrierung')
  }
  const goTest = () => {
    askCalibration({ stage: 'test' })
    setCurrentPage?.('kalibrierung')
  }

  const slots = data?.slots ?? {}
  // Ohne Magazin füllt sich nichts von selbst auf.
  const refills = !data?.mixed && (data?.magazine_slot ?? 0) > 0
  const doneIds = Object.keys(slots).filter(k => slots[k].status === 'done')
  const counts = Object.values(slots).reduce((acc, s) => {
    acc[s.status] = (acc[s.status] ?? 0) + 1
    return acc
  }, {})

  return (
    <div className="space-y-6">
      <PageHeader title={tr('Regal')} />
      <GlideTabs label={tr('Regal')} value={tab} onChange={setTab} className="roll"
        options={TABS.map(([id, label]) => ({ id, label: tr(label) }))} />

      {tab === 'settings' && <RackSettings setCurrentPage={setCurrentPage} />}

      {tab === 'board' && <>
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

      {/* ── Rack Visual ──────────────────────────────────── */}
      <div className="card">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <p className="section-label mb-0">{tr('Regal-Übersicht')}</p>
          <div className="flex flex-wrap gap-2">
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
          onClear={handleResetSlot} onLock={handleSlotStatus} onPlate={togglePlate} onMagazine={saveMagazine}
          onMeasure={measure} />
        <p className="mt-4 pt-3 border-t border-surface-700 text-xs text-surface-500">{tr('Status wird von Auto Farm verwaltet')}</p>
      </div>
      </>}

      {tab === 'lock' && <EndSlots rackData={data} jobs={farm.jobs} running={farm.running} onStatus={handleSlotStatus} tr={tr} />}
      {tab === 'lock' && (
        <p className="text-xs text-surface-400">{tr('Jedes andere Fach sperrst du unter „Belegung“: Fach antippen.')}</p>
      )}

      {tab === 'measure' && (
        <div className="card space-y-3">
          <p className="text-sm text-surface-400">{tr('Eingemessen wird in der Kalibrierung, mit dem gewählten Regal schon eingestellt. Für ein bestimmtes Fach: unter „Belegung“ das Fach antippen.')}</p>
          <div className="flex flex-wrap gap-2">
            {racksOf(data).filter(r => r.content !== 'none').map(r => (
              <button key={r.nr} type="button" className="btn btn-secondary btn-sm min-h-[var(--hit)]"
                onClick={() => measure(r.nr, 1)}>{tr('Regal {0} einmessen', r.nr)}</button>
            ))}
          </div>
          <button type="button" className="btn btn-ghost btn-sm min-h-[var(--hit)]" onClick={() => setCurrentPage?.('drucker')}>
            {tr('Alle Werte als Zahlen: Drucker & Regale →')}
          </button>
        </div>
      )}

      {tab === 'test' && (
        <div className="card space-y-3">
          <p className="text-sm text-surface-400">{tr('Greifen testen: unter „Belegung“ ein Fach mit leerer Platte antippen. Das geht nur bei stehender Farm.')}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-secondary btn-sm min-h-[var(--hit)]" onClick={() => setTab('board')}>{tr('Zur Belegung')}</button>
            <button type="button" className="btn btn-secondary btn-sm min-h-[var(--hit)]" onClick={goTest}>{tr('Alle Tests in der Kalibrierung')}</button>
          </div>
        </div>
      )}
    </div>
  )
}

export default RackManager
