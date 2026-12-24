import React, { useState, useEffect, useCallback } from 'react'
import { pushToast } from '../services/toast'
import { rackManagerService } from '../services/api'
import { apiError } from '../services/apiError'
import { parseNumber, parseRackForm, rackSaveError } from '../services/rackForm'
import { slotForRow, isCompact } from '../services/rackUtils'
import { useAutoRefresh } from '../services/useAutoRefresh'
import { useLanguage } from '../services/i18n'
import HoldButton from '../components/HoldButton'
import RackPreview from '../components/RackPreview'
import BusyButton from '../components/BusyButton'

const STATUS_META = {
  free:     { label: 'Leer',     dot: 'dot-gray',  bg: 'bg-surface-800',    border: 'border-surface-700' },
  ready:    { label: 'Bereit',   dot: 'dot-green', bg: 'bg-emerald-950/30', border: 'border-emerald-800/50' },
  printing: { label: 'Druckt',   dot: 'dot-blue',  bg: 'bg-blue-950/30',    border: 'border-blue-800/50' },
  done:     { label: 'Fertig',   dot: 'dot-amber', bg: 'bg-amber-950/20',   border: 'border-amber-800/40' },
  locked:   { label: 'Gesperrt', dot: 'dot-red',   bg: 'bg-red-950/20',     border: 'border-red-900/40' },
}

// Freies Fach, in dem Nachschub liegt (nur ohne Magazin).
const PLATE_META = { label: 'Leerplatte', dot: 'dot-green', bg: 'bg-emerald-950/30', border: 'border-emerald-800/50' }

function SlotCard({ id, slotLabel, slot, slotH, onReset, onLock, onPlate }) {
  const { tr } = useLanguage()
  const meta = slot.status === 'free' && slot.empty_plate ? PLATE_META : STATUS_META[slot.status] ?? STATUS_META.free
  const fits = slot.object_height_mm != null && slot.object_height_mm > 0
    ? slot.object_height_mm <= slotH
    : null

  return (
    <div className={`rounded-lg border p-2.5 flex flex-col gap-1.5 ${meta.bg} ${meta.border}`}>
      <div className="flex items-center justify-between">
        <span className="text-xs font-mono text-surface-500">{slotLabel ?? tr('Fach {0}', id)}</span>
        <div className="flex items-center gap-2">
          <span className={`dot ${meta.dot} ${slot.status === 'printing' ? 'animate-pulse' : ''}`} />
          <span className="text-[10px] text-surface-400">{tr(meta.label)}</span>
          {onPlate && slot.status === 'free' && (
            <button onClick={() => onPlate(id)} aria-pressed={!!slot.empty_plate} aria-label={`${tr('Leerplatte')} ${id}`}
              title={slot.empty_plate ? tr('Hier liegt KEINE leere Platte mehr')
                : tr('Hier liegt eine leere Platte — die Farm holt sie von hier und legt nichts darauf ab')}
              className={`hit text-xs leading-none ${slot.empty_plate ? 'text-emerald-500' : 'text-surface-500 hover:text-emerald-400'}`}>▭</button>
          )}
          {/* Gesperrt wird auch nach einem gescheiterten Einlagern: Da kann eine Platte
              liegen, deshalb Entsperren halten. Sperren schadet nie und bleibt ein Tipp. */}
          {slot.status === 'locked' ? (
            <HoldButton compact targetKey={id} onConfirm={() => onLock(id)} aria-label={`${tr('Entsperren')} ${id}`}
              hint={tr('Nur bestätigen, wenn die Platte wirklich heraus ist. Das Fach gilt danach als frei.')}
              className="hit text-xs leading-none text-red-400 hover:text-surface-400">⊘</HoldButton>
          ) : slot.status !== 'printing' && (
            <button onClick={() => onLock(id)} title={tr('Sperren')} aria-label={`${tr('Sperren')} ${id}`}
              className="hit text-xs leading-none transition-colors text-surface-700 hover:text-amber-400">⊙</button>
          )}
          {slot.status !== 'free' && slot.status !== 'locked' && (
            <HoldButton compact className="btn-icon" targetKey={id} onConfirm={() => onReset(id)}
              aria-label={`${tr('Auf Leer zurücksetzen')} ${id}`}
              hint={tr('Nur bestätigen, wenn die Platte wirklich heraus ist. Das Fach gilt danach als frei.')}>✕</HoldButton>
          )}
        </div>
      </div>

      {slot.file_name && (
        <p className="text-xs text-surface-300 truncate" title={slot.file_name}>{slot.file_name}</p>
      )}

      {slot.object_height_mm != null && slot.object_height_mm > 0 && (
        <div className="flex items-center gap-1.5">
          <div className="flex-1 bg-surface-700 rounded-full h-1 overflow-hidden">
            <div
              className={`h-1 rounded-full ${fits ? 'bg-emerald-500' : 'bg-red-500'}`}
              style={{ width: `${Math.min(100, (slot.object_height_mm / slotH) * 100)}%` }}
            />
          </div>
          <span className={`text-[10px] font-mono ${fits ? 'text-emerald-400' : 'text-red-400'}`}>
            {slot.object_height_mm}mm
          </span>
        </div>
      )}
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

  const handleResetSlot = async (slotId) => {
    try {
      await rackManagerService.updateSlot(slotId, { status: 'free', file_name: null })
      await load()
      showFeedback(tr('Fach {0} zurückgesetzt', slotId))
    } catch {
      showFeedback(tr('Zurücksetzen fehlgeschlagen'), false)
    }
  }

  const handleLockSlot = async (slotId) => {
    const slot = (data?.slots ?? {})[slotId]
    if (!slot) return
    try {
      const newStatus = slot.status === 'locked' ? 'free' : 'locked'
      await rackManagerService.updateSlot(slotId, {
        status: newStatus,
        file_name: newStatus === 'free' ? null : (slot.file_name ?? null),
      })
      await load()
      showFeedback(newStatus === 'locked' ? tr('Fach {0} gesperrt', slotId) : tr('Fach {0} entsperrt', slotId))
    } catch {
      showFeedback(tr('Aktion fehlgeschlagen'), false)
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
    } catch {
      showFeedback(tr('Zurücksetzen fehlgeschlagen'), false)
    }
  }

  // Bestand eines Magazins eintragen (Verlassen des Felds oder Enter).
  const saveMagazine = async (rack, el) => {
    const old = data?.magazine_counts?.[rack - 1] ?? 0
    const { value, error } = parseNumber(el.value, 'magazine_count', data?.limits || {})
    if (error) { el.value = old; showFeedback(tr('Magazin R{0}: {1}', rack, error), false); return }
    if (value === old) return
    try {
      await rackManagerService.setMagazine(rack, value)
      await refreshData()
      window.dispatchEvent(new CustomEvent('printloom:rackConfigSaved'))
      showFeedback(tr('Magazin R{0}: {1} Platten', rack, value))
    } catch (e) {
      el.value = old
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
  const doneIds = Object.keys(slots).filter(k => slots[k].status === 'done')
  const noMagazine = !!data && (data.magazine_slot ?? 7) <= 0
  const nr    = data?.num_racks      ?? 3
  const spr   = data?.slots_per_rack  ?? 6
  // Kompakt-Regal: Fachabstand und Armbewegung hängen zusammen (CompactRackPlan
  // speichert beides). Hier geändert, liefen sie auseinander — deshalb nur lesen.
  const compact = isCompact(data)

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

      {/* ── Config ───────────────────────────────────────── */}
      <div className="card">
        <p className="section-label">{tr('Regal-Konfiguration')}</p>
        {compact && (
          <p className="text-xs text-surface-500 mb-3">
            {tr('Kompakt-Regal: Regale, Fächer, Fachabstand und leere Platten änderst du im Setup-Assistenten (Schritt „Regal“) — dort werden Regal und Armbewegung zusammen gespeichert.')}
          </p>
        )}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-4">
          <div>
            <label className="text-xs text-surface-500 block mb-1">
              {tr('Anzahl Racks')}
              <span className="text-surface-700 ml-1">{tr('(nebeneinander)')}</span>
            </label>
            <input
              type="number" min="1" max={data?.limits?.num_racks?.[1]} value={numRacks} disabled={compact}
              onChange={e => setNumRacks(e.target.value)}
              className="font-mono w-full"
            />
          </div>
          <div>
            <label className="text-xs text-surface-500 block mb-1">
              {tr('Fächer pro Rack')}
              <span className="text-surface-700 ml-1">{tr('(übereinander)')}</span>
            </label>
            <input
              type="number" min="1" max={data?.limits?.slots_per_rack?.[1]} value={slotsPerRack} disabled={compact}
              onChange={e => setSlotsPerRack(e.target.value)}
              className="font-mono w-full"
            />
          </div>
          <div>
            <label className="text-xs text-surface-500 block mb-1">{tr('Fachhöhe (mm)')}</label>
            <input
              type="number" min="10" max="500" step="1" value={slotH} disabled={compact}
              onChange={e => setSlotH(e.target.value)}
              className="font-mono w-full"
            />
          </div>
          {!compact && <div>
            <label className="text-xs text-surface-500 block mb-1">
              {tr('Fächer-Toleranz (mm)')}
              <span className="text-surface-700 ml-1">{tr('(Überstand nach oben)')}</span>
            </label>
            <input
              type="number" min="0" max="100" step="1" value={slotTol}
              onChange={e => setSlotTol(e.target.value)}
              className="font-mono w-full"
            />
            <p className="text-[10px] text-surface-600 mt-1">
              {tr('Wie weit ein Objekt über sein oberstes Fach ragen darf, bevor ein weiteres reserviert wird. Höher = weniger Fächer, aber Kollisionsgefahr.')}
            </p>
          </div>}
        </div>

        {/* 2.4 — Live-Vorschau: aktualisiert sich beim Tippen */}
        <RackPreview numRacks={numRacks} slotsPerRack={slotsPerRack} slotHeightMm={slotH}
          topDown={compact} limits={data?.limits} />

        <div className="flex items-center gap-4">
          <BusyButton busy={saving} busyLabel={tr('Speichert...')} onClick={handleSave} disabled={saving || !hasChanges || compact} className="btn btn-primary">{tr('Speichern')}</BusyButton>
          {data && (
            <span className="text-xs text-surface-600 font-mono">
              {tr('Aktuell: {0} Racks × {1} Fächer = {2} gesamt · {3} mm', data.num_racks, data.slots_per_rack, data.num_racks * data.slots_per_rack, data.slot_height_mm)}
            </span>
          )}
        </div>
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

      {/* ── Rack Visual ──────────────────────────────────── */}
      <div className="card">
        <div className="flex items-center justify-between mb-4">
          <p className="section-label">{tr('Rack Übersicht')}</p>
          <div className="flex gap-2">
            {doneIds.length > 0 && (
              <HoldButton onConfirm={handleResetAll} targetKey={doneIds.join()}
                hint={tr('Fertige Platten entnehmen — Magazin füllt sich automatisch wieder auf')}>
                {tr('Alle entnehmen')}
              </HoldButton>
            )}
            <button onClick={load} className="btn btn-ghost btn-sm text-xs">{tr('Aktualisieren')}</button>
          </div>
        </div>

        <div
          className="grid gap-3"
          style={{ gridTemplateColumns: `repeat(${nr}, minmax(0, 1fr))` }}
        >
          {Array.from({length: nr}, (_, r) => (
            <div key={r+1}>
              <p className="text-xs font-semibold text-center text-surface-400 mb-2 font-mono tracking-wide">
                {tr('Rack {0}', r+1)}
              </p>
              {data && !noMagazine && (
                <label className="flex items-center justify-center gap-2 mb-2 text-xs text-surface-400">
                  {tr('Magazin')}
                  {/* key: ein neuer Bestand vom Server ersetzt den Feldinhalt */}
                  <input key={data.magazine_counts?.[r] ?? 0} type="number" min="0" defaultValue={data.magazine_counts?.[r] ?? 0}
                    onBlur={e => saveMagazine(r+1, e.target)} onKeyDown={e => { if (e.key === 'Enter') e.target.blur() }}
                    aria-label={tr('Magazin R{0} — Bestand nach dem Auffüllen hier setzen', r+1)}
                    className="w-16 text-sm font-mono text-center" />
                </label>
              )}
              <div className="space-y-2">
                {Array.from({length: spr}, (_, s) => {
                  const s2   = slotForRow(data, s, spr) - 1  // oben: höchstes Fach bzw. Kompakt Fach 1
                  const id   = `${r+1}-${s2+1}`
                  const slot = slots[id]
                  if (!slot) return null
                  return (
                    <SlotCard
                      key={id}
                      id={id}
                      slotLabel={tr('Fach {0}', s2+1)}
                      slot={slot}
                      slotH={data?.slot_height_mm ?? 50}
                      onReset={handleResetSlot}
                      onLock={handleLockSlot}
                      onPlate={noMagazine ? togglePlate : undefined}
                    />
                  )
                })}
              </div>
            </div>
          ))}
        </div>

        {/* Legend */}
        <div className="mt-4 pt-3 border-t border-surface-700 flex gap-5 flex-wrap">
          {Object.entries(STATUS_META).map(([key, meta]) => (
            <div key={key} className="flex items-center gap-1.5 text-xs text-surface-500">
              <span className={`dot ${meta.dot}`} />
              {tr(meta.label)}
            </div>
          ))}
          <span className="ml-auto text-xs text-surface-700">
            {tr('Status wird von Auto Farm verwaltet')}
          </span>
        </div>
      </div>

    </div>
  )
}

export default RackManager
