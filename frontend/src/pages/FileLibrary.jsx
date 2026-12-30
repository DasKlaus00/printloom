import React, { useState, useEffect, useRef, useCallback, useMemo } from 'react'
import { fmtDur } from '../services/format'
import { pushToast } from '../services/toast'
import { copyText } from '../services/clipboard'
import ColorDot from '../components/ColorDot'
import PageHeader from '../components/PageHeader'
import { apiError } from '../services/apiError'
import { useServerField } from '../services/dirtyField'
import { fileService, folderService, printerService, filamentService, autofarmService } from '../services/api'
import { loadFarmPrinter } from '../services/farmPrinter'
import { useAutoRefresh, usePageActive } from '../services/useAutoRefresh'
import { useLanguage, locale } from '../services/i18n'
import HoldButton from '../components/HoldButton'
import Sheet from '../components/Sheet'
import Switch from '../components/Switch'
import { useMotionLock } from '../services/motionLock'
import { colorLabel } from '../services/colorNames'
import { amsAutoMap, materialBase } from '../services/amsUtils'
import { createRollbackSaver } from '../services/rollbackSaver'
import Icon from '../components/Icon'
import BusyButton from '../components/BusyButton'

/* Hochgeladen-am: Datum + Uhrzeit in der Zeitzone des Betrachters.
   Der Server schickt UTC mit Kennzeichnung (…Z) — new Date() rechnet damit
   selbst um; ohne die Kennzeichnung läse der Browser es als Ortszeit und läge
   um den UTC-Abstand daneben (siehe schemas._as_utc). */
function UploadedAt({ iso }) {
  const { tr } = useLanguage()
  if (!iso) return null
  const d = new Date(iso)
  if (isNaN(d)) return null
  const datum = d.toLocaleDateString(locale(), { day: '2-digit', month: '2-digit', year: 'numeric' })
  const zeit  = d.toLocaleTimeString(locale(), { hour: '2-digit', minute: '2-digit' })
  return (
    <span className="text-[11px] text-surface-600 font-mono whitespace-nowrap"
          title={tr('Hochgeladen am {0} um {1} Uhr', datum, zeit)}>
      <Icon name="clock" size={11} /> {datum} {zeit}
    </span>
  )
}



/* Presentational: zeigt Druckzeit · Gramm · Höhe. Die Daten kommen vom Eltern-Cache
   (metaById), damit man sie auch für Queue-Summen aufaddieren kann. */
function MetaChips({ meta }) {
  if (!meta) return null
  const time = meta.estimated_time || fmtDur(meta.time_seconds)
  if (!time && !meta.filament_g && !meta.max_z_mm) return null
  return (
    <span className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
      {time && (
        <span className="flex items-center gap-1 text-[11px] text-surface-400">
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
          {time}
        </span>
      )}
      {meta.filament_g && (
        <span className="flex items-center gap-1 text-[11px] text-surface-400">
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><circle cx="12" cy="12" r="9"/></svg>
          {meta.filament_g} g
        </span>
      )}
      {meta.max_z_mm && <span className="text-[11px] text-surface-500">↑ {meta.max_z_mm} mm</span>}
    </span>
  )
}

function ThumbnailPreview({ fileId }) {
  const { tr } = useLanguage()
  const [show, setShow] = useState(false)
  const [err, setErr] = useState(false)
  const url = fileService.thumbnailUrl(fileId)

  return (
    <div className="relative flex-shrink-0">
      <button
        onClick={() => setShow(v => !v)}
        className="w-12 h-12 rounded-lg overflow-hidden bg-surface-900 border border-surface-700 flex items-center justify-center hover:border-blue-500 transition-colors"
        title={tr('Vorschau anzeigen')}
      >
        {err ? (
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="text-surface-600">
            <rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>
          </svg>
        ) : (
          <img
            src={url}
            alt=""
            onError={() => setErr(true)}
            className="w-full h-full object-cover"
          />
        )}
      </button>
      {show && !err && (
        <div
          className="absolute left-0 top-14 z-menu bg-surface-800 border border-surface-600 rounded-xl shadow-2xl p-2"
          style={{ width: 200 }}
          onClick={() => setShow(false)}
        >
          <img src={url} alt={tr('Vorschau')} className="w-full rounded-lg" onError={() => { setErr(true); setShow(false) }} />
        </div>
      )}
    </div>
  )
}

function AmsInfoPanel({ fileId, fileType }) {
  const { tr } = useLanguage()
  const [info, setInfo]       = useState(null)
  const [loading, setLoading] = useState(false)
  const [open, setOpen]       = useState(false)

  const load = useCallback(async () => {
    if (info) { setOpen(o => !o); return }
    setOpen(true); setLoading(true)
    try {
      const r = await fileService.getAmsInfo(fileId)
      setInfo(r.data)
    } catch {
      setInfo({ error: tr('Analyse fehlgeschlagen') })
    } finally { setLoading(false) }
  }, [fileId, info])

  if (fileType !== '.3mf' && fileType !== '.gcode') return null

  return (
    <div className="mt-1.5">
      <button
        onClick={load}
        className="flex items-center gap-1.5 text-xs text-surface-500 hover:text-blue-400 transition-colors"
      >
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
          <circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>
        </svg>
        {tr('AMS-Analyse')}
        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"
          className={`transition-transform ${open ? 'rotate-180' : ''}`}>
          <polyline points="6 9 12 15 18 9"/>
        </svg>
      </button>

      {open && (
        <div className="mt-2 pl-2 border-l border-surface-700 space-y-1.5">
          {loading && <p className="text-[11px] text-surface-600 animate-pulse">{tr('Analysiere…')}</p>}
          {info?.error && <p className="text-[11px] text-red-400">{info.error}</p>}
          {info && !info.error && info.filament_count === 0 && (
            <p className="text-[11px] text-surface-600">{tr('Keine Filament-Info gefunden')}</p>
          )}
          {info && !info.error && info.filament_count > 0 && (
            <>
              {info.warning && (
                <div className="flex items-start gap-1.5 px-2 py-1.5 rounded bg-amber-950/40 border border-amber-800/60">
                  <span className="text-amber-400 text-[11px] mt-0.5">⚠</span>
                  <p className="text-[11px] text-amber-300">{info.warning}</p>
                </div>
              )}
              <div className="space-y-1">
                {info.filaments.map(f => (
                  <div key={f.index} className="flex items-center gap-2 text-[11px]">
                    <span className="text-surface-600 font-mono w-4 text-right">{f.index}</span>
                    <ColorDot hex={f.color} />
                    <span className="text-surface-400 w-14">{f.type || '—'}</span>
                    <span className="text-surface-600">→</span>
                    <span className="font-mono text-blue-300 px-1.5 py-0.5 rounded bg-blue-950/50 border border-blue-800/50">
                      {f.ams_label}
                    </span>
                  </div>
                ))}
              </div>
              <div className="flex items-center gap-2 pt-1 border-t border-surface-700">
                <span className="text-[11px] text-surface-600">ams_mapping:</span>
                <code className="text-[11px] text-emerald-400 font-mono">{info.ams_mapping_str}</code>
                <button
                  onClick={async () => {
                    if (await copyText(info.ams_mapping_str)) pushToast(tr('Kopiert'), 'success')
                    else pushToast(tr('Kopieren nicht möglich'), 'error')
                  }}
                  title={tr('Kopieren')}
                  className="text-xs text-surface-600 hover:text-surface-400"
                >⎘</button>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}


/* Zeigt die Filamente aus dem Druck (Material + Farbe) und lässt PRO DATEI manuell
   einen AKTIVEN AMS-Slot je Filament wählen. Gespeichert (pro Datei) und beim Druck
   verwendet. Wählt der Nutzer ein anderes MATERIAL, gibt es eine Warnung (PETG≠PLA),
   und der Druck pausiert beim Material-Mismatch (Sicherheitsnetz im Backend). */
function FileFilaments({ fileId, amsSlots }) {
  const { tr } = useLanguage()
  const [fils, setFils] = useState(null)
  const [map,  setMap]  = useState([])      // gids je Filament
  const [open, setOpen] = useState(false)
  const [manual, setManual] = useState(false)
  const [saveErr, setSaveErr] = useState('')
  const saver = useRef(null)
  if (!saver.current) saver.current = createRollbackSaver({
    send: (v) => autofarmService.setFileAms(fileId, v.value),
    show: (v) => { setMap(v.map); setManual(v.manual) },
    fail: (e) => setSaveErr(apiError(e)),
  })

  useEffect(() => {
    if (!open || fils !== null) return
    autofarmService.getFileFilaments(fileId).then(r => {
      const f = r.data.filaments ?? []
      setFils(f)
      const saved = String(r.data.ams_map || '').split(',').map(x => parseInt(x, 10)).filter(n => !isNaN(n))
      const own = saved.length === f.length && f.length > 0
      const shown = own ? saved : amsAutoMap(f, amsSlots).map(a => a.slot?.gid ?? amsSlots[0]?.gid ?? 0)
      setMap(shown); setManual(own)
      saver.current.load({ value: own ? saved.join(',') : '', map: shown, manual: own })
    }).catch(() => setFils([]))
  }, [open, fileId, fils, amsSlots])

  const save = (next) => {
    setSaveErr('')
    saver.current.save({ value: next.join(','), map: next, manual: true })
  }
  const resetAuto = () => {
    setSaveErr('')
    const auto = amsAutoMap(fils ?? [], amsSlots).map(a => a.slot?.gid ?? amsSlots[0]?.gid ?? 0)
    saver.current.save({ value: '', map: auto, manual: false })
  }

  return (
    <div className="mt-1.5">
      <button onClick={() => setOpen(o => !o)}
        className="hit gap-1.5 text-xs text-surface-500 hover:text-blue-400 transition-colors">
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><circle cx="12" cy="12" r="9"/></svg>
        {tr('Filamente & AMS-Zuordnung')}{manual ? ` · ${tr('manuell')}` : ''}
        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"
          className={`transition-transform ${open ? 'rotate-180' : ''}`}><polyline points="6 9 12 15 18 9"/></svg>
      </button>
      {open && (
        <div className="mt-2 pl-2 border-l border-surface-700 space-y-1.5">
          {fils === null && <p className="text-[11px] text-surface-600 animate-pulse">{tr('Lese…')}</p>}
          {fils && fils.length === 0 && <p className="text-[11px] text-surface-600">{tr('Keine Filament-Info in der Datei')}</p>}
          {fils && fils.length > 0 && amsSlots.length === 0 && (
            <p className="text-[11px] text-surface-600">{tr('Kein AMS erkannt — Drucker offline?')}</p>
          )}
          {(fils ?? []).map((f, i) => {
            const slot = amsSlots.find(s => s.gid === map[i])
            const mism = slot && materialBase(f.type) && materialBase(slot.type) && materialBase(f.type) !== materialBase(slot.type)
            return (
              <div key={i} className="flex items-center gap-1.5 text-[11px]">
                <ColorDot hex={f.color} size="w-3.5 h-3.5" />
                <span className="text-surface-300 w-14 truncate" title={f.color ? colorLabel(f.color) : ''}>{f.type || '?'}</span>
                <span className="text-surface-700">→</span>
                {amsSlots.length > 0 ? (
                  <select aria-label={tr('AMS-Fach für {0}', f.type || '?')} value={map[i] ?? ''} onChange={e => { const n = [...map]; n[i] = +e.target.value; save(n) }}
                    className={`flex-1 text-[11px] font-mono h-6 py-0 ${mism ? 'border-red-700 text-red-300' : ''}`}>
                    {amsSlots.map(s => (
                      <option key={s.gid} value={s.gid}>[{s.gid}] {s.type}{s.color ? ` · ${colorLabel(s.color)}` : ''}</option>
                    ))}
                  </select>
                ) : (
                  <span className="text-surface-500 font-mono">{f.color ? colorLabel(f.color) : ''}</span>
                )}
                {slot && <ColorDot hex={slot.color} size="w-3.5 h-3.5" />}
                {mism && <span className="text-red-400 text-[11px] shrink-0" title={tr('Anderes Material — Druck pausiert')}>⚠</span>}
              </div>
            )
          })}
          {saveErr && (
            <p className="text-[11px] text-red-400" role="alert">{tr('AMS-Zuordnung nicht gespeichert: {0}', saveErr)}</p>
          )}
          {fils && fils.length > 0 && amsSlots.length > 0 && (
            <div className="flex items-center gap-3 pt-0.5">
              <span className="text-[11px] text-surface-600">{manual ? tr('Manuell — wird beim Druck verwendet') : tr('Automatisch (Material + Farbe)')}</span>
              {manual && <button onClick={resetAuto} className="text-xs text-blue-400 hover:text-blue-300">{tr('↺ Automatisch')}</button>}
            </div>
          )}
        </div>
      )}
    </div>
  )
}


/* One file as a row with all part properties inline & editable (side by side).
   Text fields save on blur; color/folder on change — no full reload, just local update. */
/* Spalten-Kopf mit Dropdown: Sortieren + (optional) Werte-Filter — Excel-AutoFilter-Stil. */
function ColHeader({ label, width, sortable, sortActive, sortDir, onSort, values, activeValue, onPick, tr }) {
  const [open, setOpen] = useState(false)
  const ref = useRef()
  useEffect(() => {
    const h = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', h)
    return () => document.removeEventListener('mousedown', h)
  }, [])
  const filtered = values && activeValue && activeValue !== 'all'
  const item = "block w-full min-h-[var(--hit-sm)] text-left px-2 py-1 text-[11px] rounded hover:bg-surface-700/60 truncate"
  return (
    <div ref={ref} className="relative shrink-0" style={width ? { width } : undefined}>
      <button onClick={() => setOpen(o => !o)}
        className={`w-full min-h-[var(--hit-sm)] flex items-center gap-1 px-2 py-1.5 text-xs font-semibold rounded transition-colors ${
          filtered || sortActive ? 'text-blue-300 bg-blue-950/30' : 'text-surface-200 hover:bg-surface-700/50'}`}
        title={tr('Sortieren / filtern')}>
        <span className="truncate">{label}</span>
        {sortActive && <span className="text-[11px]">{sortDir === 'asc' ? '↑' : '↓'}</span>}
        {filtered && <span className="w-1.5 h-1.5 rounded-full bg-blue-400 shrink-0" />}
        <span className="ml-auto text-[11px]" aria-hidden="true">▼</span>
      </button>
      {open && (
        <div className="absolute left-0 top-full mt-1 z-menu min-w-[11rem] card p-1 shadow-xl border border-surface-700 max-h-72 overflow-y-auto">
          {sortable && (
            <>
              <button onClick={() => { onSort('asc'); setOpen(false) }} className={`${item} ${sortActive && sortDir === 'asc' ? 'text-blue-300' : 'text-surface-300'}`}>{tr('↑ Aufsteigend')}</button>
              <button onClick={() => { onSort('desc'); setOpen(false) }} className={`${item} ${sortActive && sortDir === 'desc' ? 'text-blue-300' : 'text-surface-300'}`}>{tr('↓ Absteigend')}</button>
              {values && <div className="border-t border-surface-700 my-1" />}
            </>
          )}
          {values && (
            <>
              <button onClick={() => { onPick('all'); setOpen(false) }} className={`${item} ${!filtered ? 'text-blue-300' : 'text-surface-300'}`}>{tr('Alle anzeigen')}</button>
              {values.length === 0 && <p className="px-2 py-1 text-[11px] text-surface-600">{tr('(keine Werte)')}</p>}
              {values.map(v => (
                <button key={v} onClick={() => { onPick(v); setOpen(false) }}
                  className={`${item} font-mono ${activeValue === v ? 'text-blue-300' : 'text-surface-300'}`}>{v}</button>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  )
}

// Aufklappbare Platten-Liste einer Multi-Plate-.3mf: Zeit/Höhe/Filament JE Platte
// (plattengenau vom Server gelesen) + Einzeldruck / einzeln in die Queue.
function PlateList({ file, onQueuePlate, onSendPlate, bambuId, enqueuing, sending, printLock }) {
  const { tr } = useLanguage()
  const [plates, setPlates] = useState(null)   // null = lädt
  useEffect(() => {
    let alive = true
    fileService.getPlatesMeta(file.id)
      .then(r => { if (alive) setPlates(r.data?.plates ?? []) })
      .catch(() => { if (alive) setPlates([]) })
    return () => { alive = false }
  }, [file.id])
  if (plates === null) return <p className="text-[11px] text-surface-600 mt-1.5">{tr('Lade Platten…')}</p>
  if (!plates.length)  return <p className="text-[11px] text-surface-600 mt-1.5">{tr('Keine Platten-Infos in der Datei gefunden')}</p>
  return (
    <div className="mt-1.5 space-y-1 border-t border-surface-700 pt-1.5">
      {plates.map(p => (
        <div key={p.plate} className="flex items-center gap-2 text-[11px]">
          {/* Slicer-Plattenname (plater_name) falls vergeben, sonst „Platte N" */}
          <span className="text-blue-300 w-36 shrink-0 truncate" title={tr('Platte {0}', p.plate) + (p.name ? ` — ${p.name}` : '')}>
            {p.name || tr('Platte {0}', p.plate)}
          </span>
          <span className="font-mono text-surface-400 w-16 shrink-0" title={tr('Druckzeit dieser Platte')}><Icon name="clock" size={11} /> {fmtDur(p.time_seconds) ?? '—'}</span>
          <span className="font-mono text-surface-400 w-20 shrink-0" title={tr('Objekthöhe dieser Platte')}>↕ {p.max_z_mm ? `${p.max_z_mm} mm` : '—'}</span>
          {p.filament_g != null && p.filament_g !== '' && (
            <span className="font-mono text-surface-600 w-16 shrink-0 hidden sm:inline">{p.filament_g} g</span>
          )}
          <span className="flex-1" />
          <button onClick={() => onQueuePlate(file, p.plate, plates.length, p.name || null)} disabled={enqueuing}
            className="btn btn-ghost btn-sm text-xs disabled:opacity-50"
            title={tr('Nur diese Platte in die Auto-Farm-Queue legen')}>{tr('+ Queue')}</button>
          <HoldButton onConfirm={() => onSendPlate(file, p.plate)} disabled={!bambuId || sending === file.id || !!printLock}
            targetKey={`${file.id}:${p.plate}`} className="btn btn-primary btn-sm"
            hint={tr('„{0}“ geht sofort an den Drucker, ohne Warteschlange. Das Druckbett muss leer sein.',
                     `${file.original_filename || ''} · ${tr('Platte {0}', p.plate)}`)}>{tr('▶ Drucken')}</HoldButton>
        </div>
      ))}
    </div>
  )
}

// Klickbares „!" wenn der G-code den OTTOeject-Arm rammen könnte: Objekt >30 mm hoch
// UND ragt in den seitlichen 10-mm-Randstreifen (auch Verfahrwege). Lazy geladen.
function CrashWarning({ fileId, plate = null }) {
  const { tr } = useLanguage()
  const [info, setInfo] = useState(null)   // null = lädt
  const [open, setOpen] = useState(false)
  useEffect(() => {
    let alive = true
    fileService.crashCheck(fileId, plate)
      .then(r => { if (alive) setInfo(r.data ?? {}) })
      // Nicht erreichbar heißt „nicht geprüft", nicht „ok".
      .catch(() => { if (alive) setInfo({ unknown: true }) })
    return () => { alive = false }
  }, [fileId, plate])
  if (info?.unknown && !info?.crash_risk) {
    return (
      <span className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-surface-700 text-surface-100 text-xs font-bold shrink-0"
        title={tr('Kollisions-Check nicht möglich (kein G-code in der Datei oder unlesbar) — vor dem Einreihen selbst prüfen')}>?</span>
    )
  }
  if (!info?.crash_risk) return null
  const xmax = info.x_max_mm ?? 256, margin = info.x_margin_mm ?? 10, zlim = info.z_limit_mm ?? 30
  return (
    <>
      <button onClick={() => setOpen(true)}
        className="hit group shrink-0" aria-label={tr('Mögliche Kollision mit dem OTTOeject-Arm — klicken für Details')}
        title={tr('Mögliche Kollision mit dem OTTOeject-Arm — klicken für Details')}>
        <span aria-hidden="true" className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-red-600 text-white text-xs font-bold group-hover:bg-red-500 animate-pulse">!</span>
      </button>
      {open && (
        <Sheet title={tr('Wahrscheinliche Kollision mit dem OTTOeject-Arm')} onClose={() => setOpen(false)}
          footer={<button onClick={() => setOpen(false)} className="btn btn-secondary btn-sm">{tr('Verstanden')}</button>}>
          <div className="space-y-3">
            <p className="text-xs text-surface-300 leading-relaxed">
              {tr('Oberhalb von {0} mm Höhe ragt der Druck bei Z={1} mm auf X={2} mm in die seitliche Randzone (0–{3} mm bzw. {4}–{5} mm). Dort fährt der OTTOeject-Arm beim Auswerfen und Einlagern entlang — beim Druck dieser Datei kommt es sehr wahrscheinlich zu einem Crash.',
                zlim, info.hit_z_mm, info.hit_x_mm, margin, Math.round(xmax - margin), Math.round(xmax))}
            </p>
            <p className="text-[11px] text-surface-500 leading-relaxed">
              {tr('Geprüft wird der gesamte G-code (inkl. Verfahrwege): oberhalb von {0} mm Höhe darf kein X-Wert unter {1} mm oder über {2} mm liegen. Verschiebe das Objekt zur Bettmitte oder halte in der Randzone unter {0} mm Höhe.',
                zlim, margin, Math.round(xmax - margin))}
            </p>
          </div>
        </Sheet>
      )}
    </>
  )
}

function FileRow({ file, meta, folderOptions, folderById, searching, selected, onToggleSelect,
                  onSaveField, onMoveFolder, onDelete, onQueue, onSend, bambuId, sending, enqueuing,
                  amsSlots, catalog, onQueuePlate, onSendPlate, printLock }) {
  const { tr } = useLanguage()
  const [showPlates, setShowPlates] = useState(false)
  // Jedes Feld folgt dem Serverwert, bis es bearbeitet wird (useServerField).
  const nameF     = useServerField(file.original_filename)
  const pnF       = useServerField(file.part_number)
  const materialF = useServerField(file.material)
  const colorF    = useServerField(file.color)
  const tagsF     = useServerField(file.tags)
  const color = colorF.value


  const isPrintable = file.file_type === '.3mf' || file.file_type === '.gcode'
  const colorVal = color ? (color.startsWith('#') ? color : `#${color}`) : '#888888'
  const extColor = { '.3mf': 'badge-blue', '.gcode': 'badge-green', '.stl': 'badge-amber' }
  // Nur speichern, was wirklich bearbeitet wurde — und nur, wenn es sich vom Server unterscheidet.
  const save = (f, field, orig) => { if (f.commit() && (f.value || '') !== (orig || '')) onSaveField(file.id, { [field]: f.value }) }
  const fld = "text-[11px] h-7 py-0 px-2"

  return (
    <div className={`px-3 py-2.5 rounded-xl border transition-colors group ${selected ? 'bg-blue-950/20 border-blue-800/50' : 'bg-surface-900 border-surface-700/60 hover:border-surface-600'}`}>
      <div className="flex flex-wrap sm:flex-nowrap items-start gap-2.5">
        {isPrintable && (
          <label className="hit -m-2 shrink-0 cursor-pointer" title={tr('Für Queue auswählen')}>
            <input type="checkbox" checked={selected} onChange={onToggleSelect} aria-label={tr('Für Queue auswählen')}
              className="w-4 h-4 p-0 cursor-pointer accent-blue-600" />
          </label>
        )}
        {file.file_type === '.3mf' && <ThumbnailPreview fileId={file.id} />}
        <span className={`badge ${extColor[file.file_type] ?? 'badge-gray'} flex-shrink-0 mt-1`}>{file.file_type}</span>

        <div className="min-w-0 flex-1 space-y-1.5">
          {/* Name */}
          <input aria-label={tr('Dateiname')} value={nameF.value} onChange={e => nameF.set(e.target.value)}
            onBlur={() => save(nameF, 'original_filename', file.original_filename)}
            className="text-sm font-medium h-7 py-0 px-2" />

          {/* Properties side by side */}
          <div className="flex flex-wrap items-center gap-1.5">
            <input value={pnF.value} onChange={e => pnF.set(e.target.value)} onBlur={() => save(pnF, 'part_number', file.part_number)}
              placeholder={tr('SKU / Teile-Nr.')} className={`${fld} font-mono w-32`} title={tr('Teilenummer / SKU')} />
            <input value={materialF.value} onChange={e => materialF.set(e.target.value)} onBlur={() => save(materialF, 'material', file.material)}
              placeholder={tr('Material')} className={`${fld} w-24`} title={tr('Material')} />
            <span className="flex items-center gap-1">
              <input type="color" value={colorVal}
                onChange={e => { colorF.set(e.target.value); colorF.commit(); onSaveField(file.id, { color: e.target.value }) }}
                className="w-11 h-[var(--hit-sm)] p-0.5 cursor-pointer shrink-0" title={tr('Farbe')} />
              <input aria-label={tr('#Farbe')} value={colorF.value} onChange={e => colorF.set(e.target.value)} onBlur={() => save(colorF, 'color', file.color)}
                placeholder={tr('#Farbe')} className={`${fld} font-mono w-20`} />
            </span>
            <input value={tagsF.value} onChange={e => tagsF.set(e.target.value)} onBlur={() => save(tagsF, 'tags', file.tags)}
              placeholder={tr('Tags (Komma)')} className={`${fld} flex-1 min-w-[8rem]`} title={tr('Tags')} />
            <select value={file.folder_id ?? ''} onChange={e => onMoveFolder(file.id, e.target.value === '' ? null : Number(e.target.value))}
              className={`${fld} w-36`} title={tr('Ordner')}>
              <option value="">{tr('Wurzel')}</option>
              {folderOptions.map(o => <option key={o.id} value={o.id}>{o.label}</option>)}
            </select>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-[11px] text-surface-600 font-mono">{(file.file_size / 1024).toFixed(1)} KB · ID {file.id}</span>
            <UploadedAt iso={file.uploaded_at} />
            {isPrintable && <MetaChips meta={meta} />}
            {isPrintable && <CrashWarning fileId={file.id} />}
            {/* Multi-Plate-Badge: aufklappen → Platten einzeln (Zeit/Höhe/Druck/Queue) */}
            {isPrintable && (meta?.plate_count ?? 0) > 1 && (
              <button onClick={() => setShowPlates(s => !s)}
                aria-expanded={showPlates}
                className={`hit gap-1 text-xs px-2 rounded border font-mono transition-colors ${
                  showPlates ? 'border-blue-600 bg-blue-950/50 text-blue-200'
                             : 'border-blue-800/50 bg-blue-950/30 text-blue-300 hover:border-blue-600'}`}
                title={tr('Diese Datei enthält {0} Platten — aufklappen für Einzeldruck', meta.plate_count)}>
                <Icon name="layers" size={12} /> {tr('{0} Platten', meta.plate_count)} {showPlates ? '▴' : '▾'}
              </button>
            )}
            {searching && file.folder_id != null && folderById[file.folder_id] && (
              <span className="text-[11px] text-surface-600"><Icon name="folder" size={11} /> {folderById[file.folder_id].name}</span>
            )}
          </div>
          {isPrintable && <FileFilaments fileId={file.id} amsSlots={amsSlots} />}
          {showPlates && (
            <PlateList file={file} onQueuePlate={onQueuePlate} onSendPlate={onSendPlate}
              bambuId={bambuId} enqueuing={enqueuing} sending={sending} printLock={printLock} />
          )}
        </div>

        <div className="flex items-center justify-end gap-2 flex-shrink-0 w-full sm:w-auto">
          {isPrintable && (
            <button onClick={() => onQueue([file], 1)} disabled={enqueuing}
              className="btn btn-primary btn-sm" title={tr('In die Auto-Farm-Queue legen')}>{tr('+ Queue')}</button>
          )}
          {isPrintable && (
            <HoldButton onConfirm={() => onSend(file)} disabled={sending === file.id || !bambuId || !!printLock}
              targetKey={`${file.id}:all`} className="btn btn-primary btn-sm"
              hint={tr('„{0}“ geht sofort an den Drucker, ohne Warteschlange. Das Druckbett muss leer sein.', file.original_filename || '')}>
              {sending === file.id ? tr('Sende…') : tr('Drucken')}
            </HoldButton>
          )}
          <HoldButton compact onConfirm={() => onDelete(file.id)} targetKey={file.id} aria-label={tr('Löschen')}
            hint={tr('„{0}“ wird gelöscht.', file.original_filename)}
            className="btn-icon opacity-0 group-hover:opacity-100 focus-visible:opacity-100 [@media(hover:none)]:opacity-100 transition-opacity">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>
              <path d="M10 11v6"/><path d="M14 11v6"/>
            </svg>
          </HoldButton>
        </div>
      </div>
    </div>
  )
}

function FileLibrary() {
  const { tr } = useLanguage()
  const [files, setFiles]       = useState([])
  const [folders, setFolders]   = useState([])
  const [foldersLoaded, setFoldersLoaded] = useState(false)   // leer heißt sonst auch „noch nicht geladen“
  // Q5: zuletzt geöffneten Ordner merken (über Reload/Seitenwechsel hinweg)
  const [currentFolder, setCurrentFolder] = useState(() => {
    const v = localStorage.getItem('printloom.fileLibrary.folder')
    return v != null && v !== '' ? Number(v) : null
  })
  const [bambuId, setBambuId]   = useState(null)
  const [loading, setLoading]   = useState(true)
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(null)
  const [sending, setSending]   = useState(null)
  // Bei laufender Farm kein Direktdruck (das Backend lehnt mit 409 ab).
  const { printer: printLock } = useMotionLock()
  const [search, setSearch]     = useState('')
  const [drag, setDrag]         = useState(false)
  const [useAms, setUseAms]     = useState(() => localStorage.getItem('ottomat3d_use_ams') !== 'false')
  const [amsSlots, setAmsSlots] = useState([])
  const [catalog,  setCatalog]  = useState([])
  const [newFolder, setNewFolder] = useState('')
  const [renamingId, setRenamingId] = useState(null)   // folder being renamed
  const [selected, setSelected]   = useState(() => new Set())  // file ids for bulk queue
  const [qty, setQty]             = useState(1)
  const [enqueuing, setEnqueuing] = useState(false)
  const [metaById, setMetaById]   = useState({})   // fileId → {time_seconds, filament_g, …}
  // Sort & filter (client-side over the current folder/search result)
  const [sortBy,     setSortBy]     = useState(() => localStorage.getItem('ottomat3d_lib_sort') || 'name')
  const [sortDir,    setSortDir]    = useState(() => localStorage.getItem('ottomat3d_lib_dir')  || 'asc')
  const [filters,    setFilters]    = useState({ type: 'all', material: 'all', tags: 'all' })
  const inputRef = useRef()
  const newFolderRef = useRef()

  const searching = search.trim().length > 0

  useEffect(() => { localStorage.setItem('ottomat3d_lib_sort', sortBy) }, [sortBy])
  useEffect(() => { localStorage.setItem('ottomat3d_lib_dir', sortDir) }, [sortDir])

  const fileTags = (f) => (f.tags || '').split(',').map(t => t.trim()).filter(Boolean)

  // Filtered + sorted view of the loaded files (folders stay above, unaffected).
  const visibleFiles = useMemo(() => {
    let out = files
    if (filters.type     !== 'all') out = out.filter(f => f.file_type === filters.type)
    if (filters.material !== 'all') out = out.filter(f => (f.material || '') === filters.material)
    if (filters.tags     !== 'all') out = out.filter(f => fileTags(f).includes(filters.tags))
    const dir = sortDir === 'asc' ? 1 : -1
    const val = (f) => {
      switch (sortBy) {
        case 'date':     return new Date(f.uploaded_at || 0).getTime()
        case 'size':     return f.file_size || 0
        case 'time':     return metaById[f.id]?.time_seconds || 0
        case 'type':     return f.file_type || ''
        case 'material': return (f.material || '').toLowerCase()
        default:         return (f.original_filename || '').toLowerCase()
      }
    }
    return [...out].sort((a, b) => {
      const va = val(a), vb = val(b)
      if (typeof va === 'string') return dir * va.localeCompare(vb)
      return dir * (va - vb)
    })
  }, [files, filters, sortBy, sortDir, metaById])

  // Distinct values actually present → fill the per-column filter dropdowns.
  const presentTypes     = useMemo(() => [...new Set(files.map(f => f.file_type))].filter(Boolean).sort(), [files])
  const presentMaterials = useMemo(() => [...new Set(files.map(f => f.material))].filter(Boolean).sort(), [files])
  const presentTags      = useMemo(() => {
    const s = new Set()
    files.forEach(f => fileTags(f).forEach(t => s.add(t)))
    return [...s].sort()
  }, [files])

  const sortByCol = (key) => (dir) => { setSortBy(key); setSortDir(dir) }
  const pickFilter = (col) => (v) => setFilters(f => ({ ...f, [col]: v }))

  // Meldungen laufen über den gemeinsamen Toaster (seit v1.1.71). Der eigene Kasten
  // unten rechts lag bis v1.1.70 unter jedem Dialog und blieb nach dem Verlassen der
  // Seite mit seinem Zeitgeber zurück.
  const showFeedback = (msg, ok = true) => pushToast(msg, ok ? 'success' : 'error')

  const loadFolders = useCallback(async () => {
    try { const r = await folderService.list(); setFolders(r.data); setFoldersLoaded(true) } catch {}
  }, [])

  const loadFiles = useCallback(async () => {
    try {
      const params = search.trim()
        ? { search: search.trim() }
        : (currentFolder != null ? { folder_id: currentFolder } : { root: true })
      const r = await fileService.queryFiles(params)
      setFiles(r.data.files)
    } catch { showFeedback(tr('Laden fehlgeschlagen'), false) }
    finally { setLoading(false) }
  }, [currentFolder, search])

  // Initial: device (Ordner lädt useAutoRefresh unten)
  useEffect(() => {
    // „Sofort drucken" geht an den Drucker der Farm — seit v1.1.89 auch an einen U1.
    loadFarmPrinter()
      .then(b => { if (b) setBambuId(b.id) })
      .catch(e => console.warn('Drucker nicht geladen:', e?.message || e))
  }, [])

  // Files: reload on folder/search change (search debounced)
  useEffect(() => {
    const t = setTimeout(loadFiles, search ? 250 : 0)
    return () => clearTimeout(t)
  }, [loadFiles, search])

  useEffect(() => {
    filamentService.list()
      .then(r => setCatalog([...r.data.builtin, ...r.data.custom]))
      .catch(() => {})
  }, [])

  // Versteckt gemountete Seite: AMS-Poll pausieren (Ref, damit der Effekt mit dem
  // 30-s-Intervall nicht bei jedem Seitenwechsel neu aufgebaut wird).
  const pageActive = usePageActive()
  const pageActiveRef = useRef(pageActive)
  useEffect(() => { pageActiveRef.current = pageActive }, [pageActive])

  useEffect(() => {
    if (!bambuId) return
    let cancelled = false
    const loadAms = () => {
      printerService.getStatus(bambuId)
        .then(r => {
          const raw   = r.data?.ams?.ams ?? []
          const slots = []
          for (const unit of raw) {
            const uid = +unit.id
            for (const tray of (unit.tray ?? [])) {
              // Loaded = has a material type; remain (-1 = unknown) does NOT mean empty.
              const type = tray.tray_type || tray.tray_sub_brands || ''
              if (!type) continue
              slots.push({
                gid:   uid * 4 + +tray.id,
                type,
                color: (tray.tray_color || '').replace('#', '').slice(0, 6),
              })
            }
          }
          // Leere Antwort (z. B. Drucker gerade nicht erreichbar) NICHT übernehmen,
          // sonst überschreibt ein Fehlschlag zuvor geladene Slots mit „kein AMS".
          if (!cancelled && slots.length) setAmsSlots(slots.filter(s => s.type))
        })
        .catch(() => {})
    }
    loadAms()
    // Periodisch auffrischen (erholt sich nach Offline) — aber nur solange die Seite
    // sichtbar ist; versteckt gemountete Seiten sollen nicht ewig weiterpollen.
    const t = setInterval(() => { if (pageActiveRef.current) loadAms() }, 30000)
    return () => { cancelled = true; clearInterval(t) }
  }, [bambuId])

  useAutoRefresh(loadFiles, 0)
  // Auch die Ordner: Legt ein KI-Programm oder ein zweites Gerät einen an und verschiebt
  // Dateien hinein, sähen sie hier sonst wie gelöscht aus.
  useAutoRefresh(loadFolders, 0)

  // Druckzeit/Gramm pro Datei einmalig laden (für Anzeige + Queue-Summe).
  useEffect(() => {
    const todo = files.filter(f => (f.file_type === '.3mf' || f.file_type === '.gcode') && metaById[f.id] === undefined)
    if (!todo.length) return
    let cancelled = false
    ;(async () => {
      for (const f of todo) {
        try {
          const r = await fileService.getQuickMeta(f.id)
          if (cancelled) return
          setMetaById(prev => ({ ...prev, [f.id]: r.data || null }))
        } catch {
          if (!cancelled) setMetaById(prev => ({ ...prev, [f.id]: null }))
        }
      }
    })()
    return () => { cancelled = true }
  }, [files])  // eslint-disable-line react-hooks/exhaustive-deps

  // Q5: gemerkten Ordner persistieren …
  useEffect(() => {
    if (currentFolder == null) localStorage.removeItem('printloom.fileLibrary.folder')
    else localStorage.setItem('printloom.fileLibrary.folder', String(currentFolder))
  }, [currentFolder])

  // … und auf Root zurückfallen, falls der gemerkte Ordner inzwischen weg ist.
  useEffect(() => {
    if (currentFolder != null && foldersLoaded && !folders.some(f => f.id === currentFolder)) {
      setCurrentFolder(null)
    }
  }, [folders, foldersLoaded, currentFolder])

  // ── Folder helpers ──────────────────────────────────────────
  const folderById = useMemo(() => Object.fromEntries(folders.map(f => [f.id, f])), [folders])

  const breadcrumb = useMemo(() => {
    const path = []
    let id = currentFolder
    while (id != null && folderById[id]) { path.unshift(folderById[id]); id = folderById[id].parent_id }
    return path
  }, [currentFolder, folderById])

  const subfolders = useMemo(
    () => folders.filter(f => (f.parent_id ?? null) === (currentFolder ?? null))
                 .sort((a, b) => a.name.localeCompare(b.name)),
    [folders, currentFolder]
  )

  // Flattened, indented folder list for the move-select
  const folderOptions = useMemo(() => {
    const byParent = {}
    folders.forEach(f => { const p = f.parent_id ?? 'root'; (byParent[p] ??= []).push(f) })
    const out = []
    const walk = (parent, depth) => {
      (byParent[parent] || []).sort((a, b) => a.name.localeCompare(b.name)).forEach(f => {
        out.push({ id: f.id, label: `${'   '.repeat(depth)}${f.name}` })
        walk(f.id, depth + 1)
      })
    }
    walk('root', 0)
    return out
  }, [folders])

  const createFolder = async () => {
    const name = newFolder.trim()
    if (!name) { newFolderRef.current?.focus(); return }   // guide the user to type a name
    try {
      await folderService.create({ name, parent_id: currentFolder })
      setNewFolder('')
      await loadFolders()
      showFeedback(tr('Ordner „{0}" erstellt', name))
    } catch { showFeedback(tr('Ordner konnte nicht erstellt werden'), false) }
  }

  const deleteFolder = async (folder) => {
    try {
      await folderService.remove(folder.id)
      await Promise.all([loadFolders(), loadFiles()])
      showFeedback(tr('Ordner „{0}" gelöscht', folder.name))
    } catch { showFeedback(tr('Ordner konnte nicht gelöscht werden'), false) }
  }

  const renameFolder = async (folder, name) => {
    const nm = name.trim()
    setRenamingId(null)
    if (!nm || nm === folder.name) return
    try { await folderService.update(folder.id, { name: nm }); await loadFolders() }
    catch { showFeedback(tr('Umbenennen fehlgeschlagen'), false) }
  }

  // Save a single metadata field — optimistic local update, no full reload (keeps focus/order).
  const saveField = async (fileId, patch) => {
    try {
      const r = await fileService.updateFile(fileId, patch)
      setFiles(prev => prev.map(f => f.id === fileId ? { ...f, ...r.data } : f))
    } catch { showFeedback(tr('Speichern fehlgeschlagen'), false) }
  }

  // Moving to another folder: optimistic — drop it from the current view (or just
  // re-tag it when searching), refresh folder counts quietly. No full reload, no jump.
  const moveFile = async (fileId, folderId) => {
    setFiles(prev => searching
      ? prev.map(f => f.id === fileId ? { ...f, folder_id: folderId } : f)
      : prev.filter(f => f.id !== fileId))
    try {
      await fileService.updateFile(fileId, { folder_id: folderId })
      loadFolders()
    } catch { showFeedback(tr('Verschieben fehlgeschlagen'), false); loadFiles() }
  }

  // ── Upload / files ──────────────────────────────────────────
  const doUploadOne = async (file) => {
    const fd = new FormData()
    fd.append('file', file)
    await fileService.uploadFile(fd, currentFolder)   // into current folder
  }

  const doUpload = async (fileList) => {
    if (!fileList || fileList.length === 0) return
    const arr = Array.from(fileList)
    setUploading(true)
    let ok = 0, fail = 0
    for (let i = 0; i < arr.length; i++) {
      setUploadProgress(`${i + 1} / ${arr.length}`)
      try { await doUploadOne(arr[i]); ok++ } catch { fail++ }
    }
    await Promise.all([loadFiles(), loadFolders()])
    setUploading(false)
    setUploadProgress(null)
    if (fail === 0) showFeedback(arr.length === 1 ? tr('{0} hochgeladen', arr[0].name) : tr('{0} Dateien hochgeladen', ok))
    else showFeedback(tr('{0} hochgeladen, {1} fehlgeschlagen', ok, fail), fail === arr.length ? false : true)
  }

  const handleInput  = (e) => doUpload(e.target.files)
  const handleDrop   = (e) => { e.preventDefault(); setDrag(false); doUpload(e.dataTransfer.files) }
  const loadDemo = async () => {
    try {
      const r = await fileService.createDemo()
      await Promise.all([loadFiles(), loadFolders()])
      showFeedback(r.data.created ? tr('Beispiel-Teil geladen') : tr('Beispiel-Teil ist bereits vorhanden'))
    } catch { showFeedback(tr('Beispiel-Teil konnte nicht geladen werden'), false) }
  }
  const handleDelete = async (id) => {
    setFiles(prev => prev.filter(f => f.id !== id))   // optimistic — no reload jump
    try { await fileService.deleteFile(id); loadFolders() }
    catch { showFeedback(tr('Löschen fehlgeschlagen'), false); loadFiles() }
  }

  // Mehrere markierte Dateien auf einmal löschen — ein Confirm, dann parallel.
  const handleBulkDelete = async () => {
    const ids = [...selected]
    if (!ids.length) return
    setFiles(prev => prev.filter(f => !selected.has(f.id)))   // optimistic — kein Reload-Sprung
    setSelected(new Set())
    const results = await Promise.allSettled(ids.map(id => fileService.deleteFile(id)))
    const failed = results.filter(r => r.status === 'rejected').length
    if (failed) { showFeedback(tr('{0} Datei(en) konnten nicht gelöscht werden', failed), false); loadFiles() }
    else showFeedback(tr('{0} Datei(en) gelöscht', ids.length))
    loadFolders()
  }

  const handleSend = async (file, plate = null) => {
    if (!bambuId) return showFeedback(tr('Kein Bambu Lab Gerät konfiguriert'), false)
    if (printLock) return showFeedback(printLock, false)
    // Direktdruck geht an der Warteschlange und am Farm-Check vorbei — darum hängt er
    // an einer Haltetaste, deren Hinweis das leere Druckbett nennt.
    setSending(file.id)
    try {
      const r = await printerService.sendFile(bambuId, file.id, useAms, null, plate)
      showFeedback(plate != null ? tr('Platte {0}: {1}', plate, r.data.message ?? '✓') : r.data.message)
    } catch (e) {
      showFeedback(apiError(e, tr('Senden fehlgeschlagen')), false)
    } finally { setSending(null) }
  }

  // Genau EINE Platte einer Multi-Plate-.3mf in die Queue (aus dem Platten-Dropdown).
  const enqueuePlate = async (file, plate, plateTotal, plateName = null) => {
    setEnqueuing(true)
    try {
      // Der Server vergibt ID, Name und Höhe (seit v1.1.58; bis dahin zählte jede
      // Seite selbst und schrieb die ganze Liste zurück).
      await autofarmService.addJobs({ fileId: file.id, plate })
      window.dispatchEvent(new CustomEvent('printloom:queueChanged'))
      showFeedback(tr('Platte {0} in die Queue gelegt', plateName || plate))
    } catch (e) {
      showFeedback(apiError(e, tr('In die Queue legen fehlgeschlagen')), false)
    } finally { setEnqueuing(false) }
  }

  const toggleAms = (v) => { setUseAms(v); localStorage.setItem('ottomat3d_use_ams', String(v)) }

  // ── Queue (Aufträge nur aus der Bibliothek) ─────────────────
  const toggleSelect = (id) => setSelected(prev => {
    const next = new Set(prev)
    next.has(id) ? next.delete(id) : next.add(id)
    return next
  })

  const enqueueFiles = async (fileList, count = 1) => {
    const printable = fileList.filter(f => f.file_type === '.3mf' || f.file_type === '.gcode')
    if (!printable.length) return showFeedback(tr('Nur .3mf / .gcode können in die Queue'), false)
    setEnqueuing(true)
    try {
      // Reihenfolge wie bisher: erst jede Datei einmal, dann die Wiederholungen. Die
      // Platten einer Datei legt der Server an (print_units).
      let added = 0
      for (let c = 0; c < count; c++) {
        for (const f of printable) {
          added += (await autofarmService.addJobs({ fileId: f.id })).data?.ids?.length ?? 0
        }
      }
      window.dispatchEvent(new CustomEvent('printloom:queueChanged'))
      setSelected(new Set())
      setQty(1)
      showFeedback(tr('{0} Job(s) in die Queue gelegt', added))
    } catch (e) {
      window.dispatchEvent(new CustomEvent('printloom:queueChanged'))   // Teil kann drin sein
      showFeedback(apiError(e, tr('In die Queue legen fehlgeschlagen')), false)
    } finally { setEnqueuing(false) }
  }

  const extColor = { '.3mf': 'badge-blue', '.gcode': 'badge-green', '.stl': 'badge-amber' }
  const selectedFiles = files.filter(f => selected.has(f.id))

  // Summe für die Auswahl (× Menge je Datei) — Druckzeit & Filament.
  const selTotals = useMemo(() => {
    let sec = 0, g = 0, known = 0
    for (const f of selectedFiles) {
      const m = metaById[f.id]
      if (m?.time_seconds) { sec += m.time_seconds; known++ }
      if (m?.filament_g)   g += parseFloat(m.filament_g) || 0
    }
    return { sec: sec * qty, g: g * qty, known, total: selectedFiles.length }
  }, [selectedFiles, metaById, qty])

  return (
    <div className="space-y-5">
      <PageHeader title={tr('Datei-Bibliothek')} subtitle={tr('Druckdateien ablegen, prüfen und in die Warteschlange legen.')} />

      {/* Upload */}
      <div className="card">
        <p className="section-label">
          {tr('Upload')}{breadcrumb.length > 0 && <span className="text-surface-600 normal-case font-normal"> → {breadcrumb.map(b => b.name).join(' / ')}</span>}
        </p>
        <div role="button" tabIndex={0} aria-label={tr('Dateien auswählen')}
          onClick={() => inputRef.current?.click()}
          onKeyDown={e => { if (e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); inputRef.current?.click() } }}
          onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
          onDragLeave={() => setDrag(false)}
          onDrop={handleDrop}
          className={`border-2 border-dashed rounded-xl p-10 text-center cursor-pointer transition-all ${
            drag
              ? 'border-blue-500 bg-blue-950/20 scale-[1.01]'
              : 'border-surface-700 hover:border-blue-600/50 hover:bg-surface-900/60 bg-surface-900/30'
          }`}
        >
          <input ref={inputRef} type="file" accept=".3mf,.stl,.gcode" multiple className="hidden" onChange={handleInput} />
          <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"
               className={`mx-auto mb-3 transition-colors ${drag ? 'text-blue-400' : 'text-surface-500'}`}>
            <polyline points="16 16 12 12 8 16"/><line x1="12" y1="12" x2="12" y2="21"/>
            <path d="M20.39 18.39A5 5 0 0 0 18 9h-1.26A8 8 0 1 0 3 16.3"/>
          </svg>
          {uploading ? (
            <div className="space-y-1">
              <p className="text-sm text-blue-400 animate-pulse">{tr('Wird hochgeladen…')}</p>
              {uploadProgress && <p className="text-xs text-surface-500 font-mono">{uploadProgress}</p>}
            </div>
          ) : (
            <>
              <p className="text-sm text-surface-300 font-medium">{tr('Dateien hier ablegen oder klicken')}</p>
              <p className="text-xs text-surface-600 mt-1">{tr('.3mf · .gcode · .stl · landet im aktuellen Ordner')}</p>
            </>
          )}
        </div>
        {/* 2.6 — Beispiel-Teil zum Ausprobieren (ohne echten Druck) */}
        <div className="mt-2 text-right">
          <button onClick={loadDemo} className="hit text-xs text-surface-500 hover:text-blue-400 transition-colors">
            {tr('+ Beispiel-Teil laden')}
          </button>
        </div>
      </div>

      {/* Library */}
      <div className="card">
        {/* Breadcrumb + search */}
        <div className="flex items-center justify-between mb-3 gap-3 flex-wrap">
          <div className="flex items-center gap-1 text-sm min-w-0 flex-wrap">
            <button onClick={() => { setCurrentFolder(null); setSearch('') }}
              className={`hit gap-1 px-1.5 rounded hover:bg-surface-700/50 transition-colors ${currentFolder == null && !searching ? 'text-surface-200 font-medium' : 'text-surface-500'}`}>
              <Icon name="folder" /> {tr('Alle')}
            </button>
            {breadcrumb.map(b => (
              <span key={b.id} className="flex items-center gap-1 min-w-0">
                <span className="text-surface-700">/</span>
                <button onClick={() => { setCurrentFolder(b.id); setSearch('') }}
                  className={`hit px-1.5 py-0.5 rounded hover:bg-surface-700/50 transition-colors truncate ${b.id === currentFolder ? 'text-surface-200 font-medium' : 'text-surface-500'}`}>
                  {b.name}
                </button>
              </span>
            ))}
            {searching && <span className="text-surface-500 ml-1">{tr('· Suche „{0}"', search)}</span>}
          </div>
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-2 min-h-[44px] cursor-pointer select-none">
              <span className="text-xs text-surface-400">AMS</span>
              <Switch on={useAms} onChange={toggleAms} label="AMS" />
            </label>
            <div className="w-52">
              <input aria-label={tr('Alle Ordner durchsuchen…')} type="text" placeholder={tr('Alle Ordner durchsuchen…')} value={search} onChange={e => setSearch(e.target.value)} />
            </div>
          </div>
        </div>

        {/* New folder */}
        {!searching && (
          <div className="flex items-center gap-2 mb-4">
            <input aria-label={tr('Neuer Ordner…')} ref={newFolderRef} type="text" placeholder={tr('Neuer Ordner…')} value={newFolder}
              onChange={e => setNewFolder(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && createFolder()}
              className="text-sm h-8 py-0 max-w-xs" />
            <button onClick={createFolder} className="btn btn-ghost btn-sm whitespace-nowrap">{tr('+ Ordner')}</button>
          </div>
        )}

        {/* Warum „Drucken“ gesperrt ist, steht sichtbar da — ein Hinweis beim Überfahren
            fehlt auf dem Tablet. */}
        {(printLock || !bambuId) && !loading && files.length > 0 && (
          <p className="text-[11px] text-amber-300 mb-3">{printLock || tr('Kein Drucker für die Farm konfiguriert')}</p>
        )}

        {/* Bulk queue bar */}
        {selectedFiles.length > 0 && (
          <div className="flex items-center gap-3 flex-wrap mb-4 px-3 py-2 rounded-xl bg-blue-950/30 border border-blue-800/50">
            <span className="text-sm text-blue-200 font-medium">{tr('{0} ausgewählt', selectedFiles.length)}</span>
            <div className="flex items-center gap-1">
              <span className="text-[11px] text-surface-400">{tr('Menge je Datei')}</span>
              <button aria-label={tr('Menge verringern')} onClick={() => setQty(c => Math.max(1, c - 1))}
                className="btn btn-ghost btn-sm !px-2">−</button>
              <span className="text-[11px] font-mono text-surface-200 w-5 text-center">{qty}</span>
              <button aria-label={tr('Menge erhöhen')} onClick={() => setQty(c => Math.min(50, c + 1))}
                className="btn btn-ghost btn-sm !px-2">+</button>
            </div>
            <BusyButton busy={enqueuing} busyLabel={tr('Füge hinzu…')} onClick={() => enqueueFiles(selectedFiles, qty)} disabled={enqueuing}
              className="btn btn-primary btn-sm">{tr('In Queue ({0})', selectedFiles.length * qty)}</BusyButton>
            <HoldButton onConfirm={handleBulkDelete} disabled={enqueuing} targetKey={[...selected].sort().join(',')}
              hint={tr('{0} ausgewählte Datei(en) werden gelöscht. Das kann nicht rückgängig gemacht werden.', selected.size)}>
              {tr('Löschen ({0})', selectedFiles.length)}
            </HoldButton>
            <button onClick={() => setSelected(new Set())} className="btn btn-ghost btn-sm">{tr('Auswahl aufheben')}</button>
            {/* Gesamtkalkulation der Auswahl */}
            <div className="flex items-center gap-3 ml-auto text-[12px]">
              {fmtDur(selTotals.sec) && (
                <span className="flex items-center gap-1 text-blue-200" title={tr('Geschätzte Gesamt-Druckzeit (reine Druckzeit, ohne Wechsel)')}>
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
                  ~{fmtDur(selTotals.sec)}
                </span>
              )}
              {selTotals.g > 0 && (
                <span className="text-blue-200" title={tr('Geschätztes Gesamt-Filament')}>≈ {Math.round(selTotals.g)} g</span>
              )}
              {selTotals.known < selTotals.total && (
                <span className="text-surface-500" title={tr('Für einige Dateien fehlt die Slicer-Zeitangabe')}>{tr('({0}/{1} mit Zeit)', selTotals.known, selTotals.total)}</span>
              )}
            </div>
          </div>
        )}

        {/* Spalten-Kopfzeile mit Filter/Sortier-Dropdowns (AutoFilter-Stil) */}
        {!loading && files.length > 0 && (
          <div className="flex items-center gap-1 flex-wrap mb-3 px-2 py-1 rounded-lg bg-surface-800/70 border border-surface-700">
            <ColHeader label={tr('Name')} width="14rem" sortable sortActive={sortBy === 'name'} sortDir={sortDir} onSort={sortByCol('name')} tr={tr} />
            <ColHeader label={tr('Typ')} width="7rem" sortable sortActive={sortBy === 'type'} sortDir={sortDir} onSort={sortByCol('type')}
              values={presentTypes} activeValue={filters.type} onPick={pickFilter('type')} tr={tr} />
            <ColHeader label={tr('Material')} width="8rem" sortable sortActive={sortBy === 'material'} sortDir={sortDir} onSort={sortByCol('material')}
              values={presentMaterials} activeValue={filters.material} onPick={pickFilter('material')} tr={tr} />
            <ColHeader label={tr('Tags')} width="8rem" values={presentTags} activeValue={filters.tags} onPick={pickFilter('tags')} tr={tr} />
            <ColHeader label={tr('Größe')} width="6rem" sortable sortActive={sortBy === 'size'} sortDir={sortDir} onSort={sortByCol('size')} tr={tr} />
            <ColHeader label={tr('Druckzeit')} width="7rem" sortable sortActive={sortBy === 'time'} sortDir={sortDir} onSort={sortByCol('time')} tr={tr} />
            <ColHeader label={tr('Datum')} width="7rem" sortable sortActive={sortBy === 'date'} sortDir={sortDir} onSort={sortByCol('date')} tr={tr} />
            <span className="ml-auto pr-1 text-[11px] text-surface-600 font-mono shrink-0">{tr('{0} Datei(en)', visibleFiles.length)}</span>
          </div>
        )}

        {loading ? (
          <div className="space-y-2" aria-busy="true">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="flex items-center gap-3 px-4 py-3 rounded-xl border border-surface-700/40 skeleton">
                <div className="w-5 h-5 rounded bg-surface-800 shrink-0" />
                <div className="flex-1 min-w-0 space-y-2">
                  <div className="h-3 rounded bg-surface-800" style={{ width: `${55 + (i * 11) % 35}%` }} />
                  <div className="h-2 rounded bg-surface-800/70 w-24" />
                </div>
                <div className="h-3 w-12 rounded bg-surface-800 shrink-0" />
              </div>
            ))}
          </div>
        ) : (
          <div className="space-y-2 handoff">

            {/* Folders */}
            {!searching && subfolders.map(folder => (
              <div key={`f${folder.id}`} className="flex items-center gap-3 px-4 py-3 rounded-xl bg-surface-900 border border-surface-700/60 hover:border-surface-600 transition-colors group"
                onClick={() => renamingId !== folder.id && setCurrentFolder(folder.id)}
                role="button">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" className="text-blue-400 shrink-0">
                  <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>
                </svg>
                <div className="min-w-0 flex-1">
                  {renamingId === folder.id ? (
                    <input aria-label={tr('Ordnername')} autoFocus defaultValue={folder.name}
                      onClick={e => e.stopPropagation()}
                      onKeyDown={e => { if (e.key === 'Enter') renameFolder(folder, e.target.value); if (e.key === 'Escape') setRenamingId(null) }}
                      onBlur={e => renameFolder(folder, e.target.value)}
                      className="text-sm h-7 py-0 px-2" />
                  ) : (
                    <p className="text-sm font-medium text-surface-200 truncate">{folder.name}</p>
                  )}
                  <p className="text-[11px] text-surface-500">
                    {tr('{0} Datei(en)', folder.file_count)}
                    {folder.subfolder_count > 0 && tr(', {0} Unterordner', folder.subfolder_count)}
                  </p>
                </div>
                <button onClick={(e) => { e.stopPropagation(); setRenamingId(folder.id) }}
                  className="btn-icon opacity-0 group-hover:opacity-100 focus-visible:opacity-100 [@media(hover:none)]:opacity-100 transition-opacity" title={tr('Ordner umbenennen')}>
                  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>
                  </svg>
                </button>
                <HoldButton compact onConfirm={() => deleteFolder(folder)} targetKey={folder.id} aria-label={tr('Ordner löschen')}
                  hint={tr('Der Ordner „{0}“ wird gelöscht. Der Inhalt wandert eine Ebene nach oben.', folder.name)}
                  className="btn-icon opacity-0 group-hover:opacity-100 focus-visible:opacity-100 [@media(hover:none)]:opacity-100 transition-opacity">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>
                  </svg>
                </HoldButton>
              </div>
            ))}

            {/* Files */}
            {visibleFiles.length === 0 && (searching || subfolders.length === 0) ? (
              <p className="text-sm text-surface-500 py-6 text-center">
                {files.length > 0 ? tr('Keine Datei passt zum Filter')
                  : searching ? tr('Keine Ergebnisse') : tr('Dieser Ordner ist leer')}
              </p>
            ) : visibleFiles.map(file => (
              <FileRow
                key={file.id}
                file={file}
                meta={metaById[file.id]}
                folderOptions={folderOptions}
                folderById={folderById}
                searching={searching}
                selected={selected.has(file.id)}
                onToggleSelect={() => toggleSelect(file.id)}
                onSaveField={saveField}
                onMoveFolder={moveFile}
                onDelete={handleDelete}
                onQueue={enqueueFiles}
                onSend={handleSend}
                onQueuePlate={enqueuePlate}
                onSendPlate={(file, plate) => handleSend(file, plate)}
                printLock={printLock}
                bambuId={bambuId}
                sending={sending}
                enqueuing={enqueuing}
                amsSlots={amsSlots}
                catalog={catalog}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

export default FileLibrary
