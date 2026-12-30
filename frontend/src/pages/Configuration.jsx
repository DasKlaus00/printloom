import React, { useState, useEffect, useRef } from 'react'
import { TIMEZONES } from '../services/constants'
import PageHeader from '../components/PageHeader'
import { apiError } from '../services/apiError'
import { deviceService, deviceSettingsService, systemService, autofarmService, rackManagerService, printerService } from '../services/api'
import { useLanguage } from '../services/i18n'
import LanguageStore from '../components/LanguageStore'
import HoldButton from '../components/HoldButton'
import Switch from '../components/Switch'
import GlideTabs from '../components/GlideTabs'
import { parseRackForm, rackSaveError } from '../services/rackForm'
import { loadFarmPrinter } from '../services/farmPrinter'
import Icon from '../components/Icon'
import BusyButton from '../components/BusyButton'


/* ─── Farm-Einstellungen ─────────────────────────────────────────── */
function FarmSettings() {
  const { tr } = useLanguage()
  const [pollInterval,    setPollInterval]    = useState(20)
  const [minPrintMinutes, setMinPrintMinutes] = useState(0)
  const [useAms,          setUseAms]          = useState(true)
  const [exactColorOnly,  setExactColorOnly]  = useState(false)   // 1.4
  const [doorBed,         setDoorBed]         = useState(false)
  const [connAlarm,       setConnAlarm]       = useState(true)
  const [stallMin,        setStallMin]        = useState(0)
  const [ophEnabled,      setOphEnabled]      = useState(false)         // 2.5 Betriebszeiten
  const [tz,              setTz]              = useState('')             // Zeitzone (IANA)
  // Pro Wochentag (Index 0=Mo … 6=So) ein eigenes Fenster.
  const [ophSchedule,     setOphSchedule]     = useState(
    () => Array.from({ length: 7 }, () => ({ enabled: true, start: '22:00', end: '06:00' }))
  )
  const [homingFile,      setHomingFile]      = useState(null)
  const [homingBusy,      setHomingBusy]      = useState(false)
  const [loaded,          setLoaded]          = useState(false)
  const [saving,          setSaving]          = useState(false)
  const [status,          setStatus]          = useState(null)
  const saveRef = useRef(null)

  // Zeitzone des Browsers (IANA). Der Backend-Container läuft meist in UTC; ohne diese
  // Angabe würden die Betriebszeiten gegen UTC geprüft → Farm startet Stunden zu spät.
  const browserTz = Intl.DateTimeFormat().resolvedOptions().timeZone || ''

  useEffect(() => {
    autofarmService.getSettings()
      .then(r => {
        setPollInterval(r.data.poll_interval ?? 20)
        setMinPrintMinutes(r.data.min_print_minutes ?? 0)
        setUseAms(r.data.use_ams ?? true)
        setExactColorOnly(!!r.data.exact_color_only)
        setDoorBed(r.data.door_bed_parallel === true)
        setConnAlarm(r.data.conn_alarm ?? true)
        setStallMin(r.data.progress_stall_min ?? 0)
        setOphEnabled(r.data.operating_hours_enabled ?? false)
        if (Array.isArray(r.data.operating_schedule) && r.data.operating_schedule.length === 7) {
          setOphSchedule(r.data.operating_schedule.map(d => ({
            enabled: d?.enabled ?? true, start: d?.start ?? '22:00', end: d?.end ?? '06:00',
          })))
        }
        // Gespeicherte TZ übernehmen, sonst die Browser-Zone als Vorschlag.
        const storedTz = r.data.timezone || ''
        setTz(storedTz || browserTz)
        // Beim ersten Mal (noch keine TZ gespeichert) die Browser-Zone hinterlegen.
        if (browserTz && !storedTz) {
          autofarmService.saveSettings({ timezone: browserTz }).catch(() => {})
        }
        // Erst nach erfolgreichem Laden speichern dürfen (bis v1.1.47 auch nach einem
        // Ladefehler — dann gingen die Vorgaben über die echten Einstellungen).
        setLoaded(true)
      }).catch(e => setStatus({ ok: false, msg: tr('Nicht geladen: {0} — „Speichern“ bleibt gesperrt.', apiError(e)) }))
    autofarmService.getHomingFileInfo()
      .then(r => setHomingFile(r.data)).catch(() => {})
  }, [])

  const save = async () => {
    setSaving(true); setStatus(null)
    try {
      await autofarmService.saveSettings({
        poll_interval: pollInterval, min_print_minutes: minPrintMinutes, use_ams: useAms,
        exact_color_only: exactColorOnly, door_bed_parallel: doorBed,
        conn_alarm: connAlarm, progress_stall_min: Math.max(0, Math.round(Number(stallMin) || 0)),
        operating_hours_enabled: ophEnabled, operating_schedule: ophSchedule,
        timezone: tz || browserTz,
      })
      setStatus({ ok: true, msg: tr('Einstellungen gespeichert.') })
    } catch (e) {
      setStatus({ ok: false, msg: apiError(e) })
    } finally { setSaving(false) }
  }

  const setupHoming = async () => {
    setHomingBusy(true)
    try {
      const r = await autofarmService.setupHomingFile()
      setHomingFile({ configured: true, file_id: r.data.file_id, filename: r.data.filename })
      setStatus({ ok: true, msg: tr('Homing-Datei erstellt.') })
    } catch (e) {
      setStatus({ ok: false, msg: apiError(e) })
    } finally { setHomingBusy(false) }
  }

  return (
    <div className="card space-y-3">
      <div>
        <p className="section-label">{tr('Farm-Einstellungen')}</p>
        <p className="text-[11px] text-surface-600 mt-0.5">{tr('Drucker-Poll, Mindestdruckzeit, AMS, Homing-Datei')}</p>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="text-[11px] text-surface-500 block mb-1">{tr('Drucker-Poll (Sekunden)')}</label>
          <div className="flex items-center gap-2">
            <input aria-label={tr('Drucker-Poll (Sekunden)')} type="number" min="1" max="600" value={pollInterval}
              onChange={e => setPollInterval(Math.max(1, Number(e.target.value)))}
              className="w-20 font-mono text-xs" />
            <span className="text-[11px] text-surface-700">1–600 s</span>
          </div>
        </div>
        <div>
          <label className="text-[11px] text-surface-500 block mb-1">{tr('Mindestdruckzeit (Minuten)')}</label>
          <div className="flex items-center gap-2">
            <input aria-label={tr('Mindestdruckzeit (Minuten)')} type="number" min="0" max="999" value={minPrintMinutes}
              onChange={e => setMinPrintMinutes(Math.max(0, Number(e.target.value)))}
              className="w-20 font-mono text-xs" />
            <span className="text-[11px] text-surface-700">{minPrintMinutes === 0 ? tr('(deaktiviert)') : tr('min')}</span>
          </div>
        </div>
      </div>
      <label className="flex items-center gap-3 min-h-[44px] cursor-pointer">
        <span className="text-xs text-surface-400 select-none">{tr('AMS verwenden')}</span>
        <Switch on={useAms} onChange={setUseAms} label={tr('AMS verwenden')} />
      </label>
      {useAms && (
        <label className="flex items-center gap-3 cursor-pointer">
          <span className="text-xs text-surface-400 select-none flex-1">{tr('Nur exakte Farbe drucken')}
            <span className="block text-[11px] text-surface-700">{tr('Keine ähnliche Ersatzfarbe — ohne exakten Treffer pausiert die Farm zur manuellen Zuordnung')}</span></span>
          <Switch on={exactColorOnly} onChange={setExactColorOnly} label={tr('Nur exakte Farbe drucken')} />
        </label>
      )}

      <label className="flex items-center gap-3 min-h-[44px] cursor-pointer">
        <span className="text-xs text-surface-400 select-none flex-1">{tr('Bett senken, während die Tür aufgeht')}
          <span className="block text-[11px] text-surface-700">{tr('Nach dem Druckende laufen „Tür öffnen“ und der Schritt „Bambu Position Z“ auf mindestens Z200 gleichzeitig, wenn zwischen beiden kein Schritt mehr ansteht (mit ⏱ vorgezogene zählen nicht); im Standard-Zyklus liegen Abkühlen und Homen dazwischen. Eine Bettfahrt als G-code läuft weiter nacheinander. Noch nicht an deiner Anlage getestet.')}</span></span>
        <Switch on={doorBed} onChange={setDoorBed} label={tr('Bett senken, während die Tür aufgeht')} />
      </label>

      {/* Watchdog (Roadmap 1.1 / 1.7) */}
      <div className="border-t border-surface-700 pt-3 space-y-2.5">
        <p className="text-[11px] text-surface-400 font-medium">{tr('Watchdog')}</p>
        <label className="flex items-center gap-3 cursor-pointer">
          <span className="text-xs text-surface-400 select-none flex-1">{tr('Alarm bei Verbindungsverlust')}
            <span className="block text-[11px] text-surface-700">{tr('Push, wenn der Reconnect zum Drucker mehrfach scheitert')}</span></span>
          <Switch on={connAlarm} onChange={setConnAlarm} label={tr('Alarm bei Verbindungsverlust')} />
        </label>
        <div>
          <label className="text-[11px] text-surface-500 block mb-1">{tr('Stillstand-Watchdog (Minuten ohne Fortschritt)')}</label>
          <div className="flex items-center gap-2">
            <input aria-label={tr('Stillstand-Watchdog (Minuten ohne Fortschritt)')} type="number" min="0" max="999" value={stallMin}
              onChange={e => setStallMin(Math.max(0, Number(e.target.value)))}
              className="w-20 font-mono text-xs" />
            <span className="text-[11px] text-surface-700">{Number(stallMin) === 0 ? tr('(deaktiviert)') : tr('min → pausiert bei möglicher Verstopfung')}</span>
          </div>
        </div>
      </div>
      {/* Betriebszeiten (Roadmap 2.5) */}
      <div className="border-t border-surface-700 pt-3 space-y-2.5">
        {/* Zeitzone — Basis für die Betriebszeiten. Der Server-Container läuft in UTC;
            ohne korrekte Zone startet die Farm zur falschen Uhrzeit. */}
        <div className="flex items-center gap-2 flex-wrap">
          <label className="text-xs text-surface-400 flex-1 min-w-[140px]">{tr('Zeitzone')}
            <span className="block text-[11px] text-surface-700">{tr('Maßgeblich für Betriebszeiten & Uhrzeiten.')}</span></label>
          <select aria-label={tr('Zeitzone')} value={tz} onChange={e => setTz(e.target.value)} className="text-xs font-mono w-48">
            {(TIMEZONES.includes(tz) || !tz ? TIMEZONES : [tz, ...TIMEZONES]).map(z => (
              <option key={z} value={z}>{z}</option>
            ))}
          </select>
        </div>
        <label className="flex items-center gap-3 border-t border-surface-700 pt-2.5 cursor-pointer">
          <span className="text-xs text-surface-400 select-none flex-1">{tr('Betriebszeiten')}
            <span className="block text-[11px] text-surface-700">{tr('Neue Drucke nur im Zeitfenster starten (Ruhezeiten / Stromtarif). Laufende Drucke werden nicht unterbrochen.')}</span></span>
          <Switch on={ophEnabled} onChange={setOphEnabled} label={tr('Betriebszeiten')} />
        </label>
        {ophEnabled && (
          <div className="space-y-1">
            {[tr('Mo'), tr('Di'), tr('Mi'), tr('Do'), tr('Fr'), tr('Sa'), tr('So')].map((label, i) => {
              const day = ophSchedule[i] ?? { enabled: false, start: '22:00', end: '06:00' }
              const setDay = (patch) => setOphSchedule(s => s.map((d, j) => j === i ? { ...d, ...patch } : d))
              return (
                <div key={i} className="flex items-center gap-2">
                  <button onClick={() => setDay({ enabled: !day.enabled })} aria-pressed={day.enabled}
                    className={`btn btn-sm w-11 !px-0 shrink-0 ${day.enabled
                      ? 'bg-select text-ink border-edge'
                      : 'border-line text-sub'}`}>{label}</button>
                  {day.enabled ? (
                    <>
                      <input aria-label={`${label}, ${tr('von')}`} type="time" value={day.start} onChange={e => setDay({ start: e.target.value })}
                        className="font-mono text-xs h-7 py-0 px-1.5 w-[88px]" />
                      <span className="text-surface-600 text-xs">–</span>
                      <input aria-label={`${label}, ${tr('bis')}`} type="time" value={day.end} onChange={e => setDay({ end: e.target.value })}
                        className="font-mono text-xs h-7 py-0 px-1.5 w-[88px]" />
                      <span className="text-[11px] text-surface-700 w-14">{day.start > day.end ? tr('über Nacht') : ''}</span>
                      <button onClick={() => setOphSchedule(s => s.map(() => ({ ...day })))}
                        title={tr('Diese Zeiten auf alle Tage übernehmen')}
                        className="ml-auto text-xs text-surface-600 hover:text-surface-300 shrink-0">⎘ {tr('auf alle')}</button>
                    </>
                  ) : (
                    <span className="text-[11px] text-surface-600">{tr('kein Druck an diesem Tag')}</span>
                  )}
                </div>
              )
            })}
            <p className="text-[11px] text-surface-700 pt-0.5">{tr('Über-Nacht-Fenster (z. B. 22:00–06:00) erlaubt. Gilt nur für den Start neuer Drucke.')}</p>
          </div>
        )}
      </div>

      <div className="border-t border-surface-700 pt-3 space-y-2">
        <p className="text-[11px] text-surface-400 font-medium">{tr('Homing-Datei (G28 + Z200)')}</p>
        <div className="flex items-center gap-2">
          {homingFile?.configured
            ? <span className="flex-1 text-[11px] font-mono text-emerald-400 truncate">✓ {homingFile.filename}</span>
            : <span className="flex-1 text-[11px] font-mono text-surface-600">{tr('Nicht konfiguriert')}</span>}
          <button onClick={setupHoming} disabled={homingBusy} className="btn btn-ghost btn-sm text-xs">
            {homingBusy ? '…' : homingFile?.configured ? tr('↺ Neu erstellen') : tr('+ Erstellen')}
          </button>
        </div>
        <p className="text-[11px] text-surface-700 font-mono">{tr('Generiert eine .3mf mit G28+Z200 — im Sequenzeditor als ⇫ Homing verwenden')}</p>
      </div>
      <div className="flex items-center gap-2">
        <button onClick={save} disabled={saving || !loaded} className="btn btn-secondary btn-sm">{tr('Speichern')}</button>
        {status && (
          <span className={`text-[11px] font-mono ${status.ok ? 'text-emerald-400' : 'text-red-400'}`}>{status.msg}</span>
        )}
      </div>
    </div>
  )
}

/* ─── Regal-Konfiguration ────────────────────────────────────────── */
function RegalKonfiguration() {
  const { tr } = useLanguage()
  const [nr,             setNr]             = useState(3)
  const [spr,            setSpr]            = useState(6)
  const [h,              setH]              = useState(50)
  const [margin,         setMargin]         = useState(15)
  const [stackedPct,     setStackedPct]     = useState(50)
  const [magazineSlot,   setMagazineSlot]   = useState(7)
  const [magazineCounts, setMagazineCounts] = useState([6, 6, 6])
  const [saving,         setSaving]         = useState(false)
  const [rackLoaded,     setRackLoaded]     = useState(false)
  const [rackLimits,     setRackLimits]     = useState({})
  const [status,         setStatus]         = useState(null)
  const [mixed,          setMixed]          = useState(false)

  const load = async () => {
    try {
      const r = await rackManagerService.getAll()
      const d = r.data
      setMixed(!!d.mixed)
      setNr(d.num_racks ?? 3)
      setSpr(d.slots_per_rack ?? 6)
      setH(d.slot_height_mm ?? 50)
      setMargin(d.height_margin_pct ?? 15)
      setStackedPct(d.slot_stacked_pct ?? 50)
      setMagazineSlot(d.magazine_slot ?? 7)
      // Fest konfigurierte Sollzahl je Magazin (nicht der schwankende Live-Bestand).
      const defs = d.magazine_defaults ?? d.magazine_counts ?? []
      setMagazineCounts(defs.length ? defs : Array(d.num_racks ?? 3).fill(4))
      setRackLimits(d.limits || {})
      setRackLoaded(true)
    } catch (e) {
      // „Speichern" bleibt gesperrt: Es schriebe sonst die Vorgaben dieses Formulars
      // über das echte Regal (bis v1.1.47 möglich).
      setStatus({ ok: false, msg: apiError(e) })
    }
  }
  useEffect(() => { load() }, [])

  // When nr changes, resize magazine_counts to match
  const handleNrChange = (val) => {
    const n = Math.max(1, Math.min(10, +val || 1))
    setNr(n)
    setMagazineCounts(prev => {
      if (prev.length === n) return prev
      if (prev.length < n) return [...prev, ...Array(n - prev.length).fill(6)]
      return prev.slice(0, n)
    })
  }

  // Eine Prüfung für alle Regal-Formulare (services/rackForm). Bis v1.1.49 wurde aus
  // einem geleerten Feld still 0. Die Sollzahl setzt den Bestand nicht mehr zurück;
  // auffüllen geht über „Magazin auffüllen".
  const form = parseRackForm({
    num_racks: nr, slots_per_rack: spr, slot_height_mm: h, height_margin_pct: margin,
    slot_stacked_pct: stackedPct, magazine_slot: magazineSlot, magazine_defaults: magazineCounts,
  }, rackLimits)
  const formErrors = Object.entries(form.errors)
  const save = async () => {
    if (formErrors.length) return
    setSaving(true); setStatus(null)
    try {
      await rackManagerService.updateConfig(form.body)
      await load()
      setStatus({ ok: true, msg: tr('Regal gespeichert.') })
      window.dispatchEvent(new CustomEvent('printloom:rackConfigSaved'))
    } catch (e) {
      setStatus({ ok: false, msg: rackSaveError(e) })
    } finally { setSaving(false) }
  }

  // Ein Formular für alle Regale passt nicht mehr: Es schriebe die gemeinsamen Werte.
  if (mixed) return (
    <div className="card space-y-2">
      <p className="section-label">{tr('Regal-Konfiguration')}</p>
      <p className="text-sm text-surface-400">{tr('Die Regale sind verschieden gebaut. Bauart, Fächer und Inhalt änderst du im Setup-Assistenten, Schritt „Regal“.')}</p>
    </div>
  )
  return (
    <div className="card space-y-3">
      <div>
        <p className="section-label">{tr('Regal-Konfiguration')}</p>
        <p className="text-[11px] text-surface-600 mt-0.5">{tr('Größe, Fach-Höhen, Magazin-Fach und Platten-Anzahl pro Rack')}</p>
      </div>
      <div className="grid grid-cols-3 gap-3">
        <div>
          <label className="text-[11px] text-surface-500 block mb-1">{tr('Anzahl Racks')}</label>
          <input aria-label={tr('Anzahl Racks')} type="number" min="1" max="10" value={nr} onChange={e => handleNrChange(e.target.value)} className="w-full font-mono text-xs" />
        </div>
        <div>
          <label className="text-[11px] text-surface-500 block mb-1">{tr('Fächer/Rack')}</label>
          <input aria-label={tr('Fächer/Rack')} type="number" min="1" max="20" value={spr} onChange={e => setSpr(e.target.value)} className="w-full font-mono text-xs" />
        </div>
        <div>
          <label className="text-[11px] text-surface-500 block mb-1">{tr('Fach-Höhe (mm)')}</label>
          <input aria-label={tr('Fach-Höhe (mm)')} type="number" min="10" max="500" value={h} onChange={e => setH(e.target.value)} className="w-full font-mono text-xs" />
        </div>
      </div>
      <div>
        <label className="text-[11px] text-surface-500 block mb-1">
          {tr('Höhen-Toleranz (%)')} <span className="text-surface-700">{tr('— Sicherheitspuffer')}</span>
        </label>
        <div className="flex items-center gap-2">
          <input aria-label={tr('Höhen-Toleranz (%)')} type="number" min="0" max="100" step="1" value={margin} onChange={e => setMargin(e.target.value)} className="w-20 font-mono text-xs" />
          <span className="text-[11px] text-surface-500">%</span>
          {h > 0 && <span className="text-[11px] text-surface-700 font-mono">{tr('z.B. 100 mm → {0} mm effektiv', Math.round(100 * (1 + margin/100)))}</span>}
        </div>
      </div>
      {/* Liegt oben schon eine Platte, braucht die einfahrende Platte mehr Luft,
          als das Objekt im Ruhezustand hoch ist (sie kommt erhöht herein). */}
      <div>
        <label className="text-[11px] text-surface-500 block mb-1">
          {tr('Nutzhöhe unter belegtem Fach (%)')} <span className="text-surface-700">{tr('— z. B. unter dem Magazin')}</span>
        </label>
        <div className="flex items-center gap-2">
          <input aria-label={tr('Nutzhöhe unter belegtem Fach (%)')} type="number" min="0" max="100" step="5" value={stackedPct}
            onChange={e => setStackedPct(e.target.value)} className="w-20 font-mono text-xs" />
          <span className="text-[11px] text-surface-500">%</span>
          {h > 0 && <span className="text-[11px] text-surface-700 font-mono">
            {tr('→ max. {0} mm unter einer Platte', Math.round(h * stackedPct / 100))}
          </span>}
        </div>
        <p className="text-[11px] text-surface-600 mt-1">
          {tr('Die Platte fährt nicht waagerecht auf ihre Endhöhe ein, sondern kommt etwa 25 mm höher herein und wird abgesenkt — beim Holen wird sie genauso angehoben. Solange von unten nach oben gefüllt wird, ist das Fach darüber in dem Moment noch leer. Über dem Magazin (immer belegt) und unter einem schon belegten Fach fehlt diese Luft, deshalb zählt dort nur ein Teil der Fachhöhe.')}
        </p>
      </div>
      <div className="border-t border-surface-700 pt-2 space-y-2">
        <div className="flex items-center gap-2">
          <p className="text-[11px] text-surface-500 flex-1">{tr('Magazin-Fach')}</p>
          <span className="text-[11px] text-surface-700 font-mono">{'{stack_slot}'} = {magazineSlot}</span>
        </div>
        <div className="flex items-center gap-2">
          <input aria-label={tr('Magazin-Fach')} type="number" min="1" max="99" value={magazineSlot}
            onChange={e => setMagazineSlot(e.target.value)} className="w-20 font-mono text-xs" />
          <span className="text-[11px] text-surface-600">{tr('Fach in jedem Rack (Standard: 7)')}</span>
        </div>
      </div>
      <div className="border-t border-surface-700 pt-2 space-y-2">
        <p className="text-[11px] text-surface-500">{tr('Platten pro Magazin')} <span className="text-surface-700">{tr('— feste Sollzahl')}</span></p>
        <p className="text-[11px] text-surface-700">{tr('Fest je Magazin. „↺ Reset" (Regal-Ansicht) und Auffüllen stellen genau diese Zahl wieder her; sie bildet auch die Obergrenze im Magazin-Badge. Farm leert Rack 1 zuerst, dann 2, dann 3 usw.')}</p>
        <div className="flex items-center gap-2 flex-wrap">
          {magazineCounts.map((cnt, ri) => (
            <div key={ri} className="flex items-center gap-1.5">
              <span className="text-[11px] text-surface-600 font-mono">R{ri + 1}</span>
              <input aria-label={tr('Magazin Regal {0}', ri + 1)}
                type="number" min="0" max="20" value={cnt}
                onChange={e => setMagazineCounts(prev => prev.map((c, i) => i === ri ? +e.target.value : c))}
                className="w-14 font-mono text-xs"
              />
            </div>
          ))}
          <span className="text-[11px] text-surface-700 font-mono ml-1">
            {tr('= {0} gesamt', magazineCounts.reduce((s, c) => s + (+c || 0), 0))}
          </span>
        </div>
      </div>
      <div className="flex items-center gap-2">
        <button onClick={save} disabled={saving || !rackLoaded || formErrors.length > 0} className="btn btn-secondary btn-sm">{tr('Speichern')}</button>
         {formErrors.length > 0 && (
           <span className="text-[11px] text-red-400">{formErrors.map(([k, v]) => `${k}: ${v}`).join(' · ')}</span>
         )}
        {status && <span className={`text-[11px] font-mono ${status.ok ? 'text-emerald-400' : 'text-red-400'}`}>{status.msg}</span>}
      </div>
    </div>
  )
}

const INITIAL_FORM = {
  name: '', device_type: 'bambu_lab', model: '', ip_address: '',
  port: 8883, serial_number: '', access_code: '',
  mqtt_port: 8883, use_tls: true,
}

function TestResultBar({ result }) {
  const { tr } = useLanguage()
  if (!result) return null
  // Feste Meldungen des Servers laufen durch tr() (Englisch, Sprachpakete); Zustand
  // und Fehlerart stehen getrennt daneben und bleiben, wie sie sind.
  const extra = [result.klippy_state && result.klippy_state !== 'ready' ? `Klipper: ${result.klippy_state}` : '',
                 result.error || ''].filter(Boolean).join(' · ')
  return (
    <div className={`mt-3 px-4 py-3 rounded-lg border text-sm space-y-1 ${
      result.success
        ? 'bg-emerald-950/40 border-emerald-800 text-emerald-300'
        : 'bg-red-950/40    border-red-800    text-red-300'
    }`}>
      <div className="flex items-center gap-2 font-medium">
        <span className={`dot ${result.success ? 'dot-green' : 'dot-red'}`} />
        {tr(result.message)}
        {extra && <span className="font-mono text-xs opacity-80">({extra})</span>}
      </div>
      {result.mqtt && (
        <div className="flex gap-4 text-xs font-mono mt-1 pl-4">
          <span>MQTT: {result.mqtt.connected ? '✓ connected' : '✗ failed'}</span>
          {result.ftp && <span>FTP: {result.ftp.connected ? '✓ connected' : `✗ ${result.ftp.message}`}</span>}
        </div>
      )}
    </div>
  )
}

/* ─── Energie & Kosten: Smart-Plug + Stromtarif (Roadmap 3.1/3.2/3.4) ──── */
function PowerSettings() {
  const { tr } = useLanguage()
  const [bambuId, setBambuId] = useState(null)
  const [cfg, setCfg] = useState({
    plug_type: 'none', plug_url: '', plug_password: '', plug_password_set: false,
    plug_token: '', plug_token_set: false, cam_ha_token_set: false,
    plug_switch_entity: '', plug_power_entity: '', plug_energy_entity: '',
  })
  const [cost, setCost] = useState({ power_price_eur_kwh: 0.30, machine_rate_eur_h: 0, filament_price_eur_kg: 20, idle_off_min: 0 })
  const [live, setLive] = useState(null)   // { watts, on, energy_kwh } | 'loading'
  const [status, setStatus] = useState(null)
  // „Speichern“ schreibt Steckdose UND Kosten: beides muss gelesen sein, sonst gingen
  // die Vorgaben dieses Formulars über die echten Werte.
  const [plugLoaded, setPlugLoaded] = useState(false)
  const [costLoaded, setCostLoaded] = useState(false)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    const failed = (e) => setStatus({ ok: false, msg: tr('Nicht geladen: {0} — „Speichern“ bleibt gesperrt.', apiError(e)) })
    // Steckdose gehört zum Drucker der Farm — die Farm liest sie dort (auch beim U1).
    loadFarmPrinter().then(async b => {
      if (!b) { setStatus({ ok: false, msg: tr('Kein Drucker für die Farm konfiguriert') }); return }
      setBambuId(b.id)
      try {
        const s = await deviceSettingsService.getSettings(b.id)
        setCfg(c => ({
          ...c,
          plug_type: s.data.plug_type ?? 'none',
          plug_url: s.data.plug_url ?? '',
          plug_password: '', plug_password_set: !!s.data.plug_password_set,
          plug_token: '', plug_token_set: !!s.data.plug_token_set,
          cam_ha_token_set: !!s.data.ha_token_set,
          plug_switch_entity: s.data.plug_switch_entity ?? '',
          plug_power_entity:  s.data.plug_power_entity ?? '',
          plug_energy_entity: s.data.plug_energy_entity ?? '',
        }))
        setPlugLoaded(true)
      } catch (e) { failed(e) }
    }).catch(failed)
    autofarmService.getSettings().then(r => {
      setCost({
        power_price_eur_kwh:   r.data.power_price_eur_kwh ?? 0.30,
        machine_rate_eur_h:    r.data.machine_rate_eur_h ?? 0,
        filament_price_eur_kg: r.data.filament_price_eur_kg ?? 20,
        idle_off_min:          r.data.idle_off_min ?? 0,
      })
      setCostLoaded(true)
    }).catch(failed)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps -- einmal laden

  const isHa = cfg.plug_type === 'ha'
  const isHttp = cfg.plug_type === 'tasmota' || cfg.plug_type === 'shelly'

  const save = async () => {
    if (!bambuId) { setStatus({ ok: false, msg: tr('Kein Drucker für die Farm konfiguriert') }); return }
    setSaving(true); setStatus(null)
    try {
      const payload = {
        plug_type: cfg.plug_type, plug_url: cfg.plug_url.trim(),
        plug_switch_entity: cfg.plug_switch_entity.trim(),
        plug_power_entity:  cfg.plug_power_entity.trim(),
        plug_energy_entity: cfg.plug_energy_entity.trim(),
      }
      if (cfg.plug_password.trim()) payload.plug_password = cfg.plug_password.trim()
      if (cfg.plug_token.trim()) payload.plug_token = cfg.plug_token.trim()
      await deviceSettingsService.updateSettings(bambuId, payload)
      await autofarmService.saveSettings({
        power_price_eur_kwh:   Number(cost.power_price_eur_kwh) || 0,
        machine_rate_eur_h:    Number(cost.machine_rate_eur_h) || 0,
        filament_price_eur_kg: Number(cost.filament_price_eur_kg) || 0,
        idle_off_min:          Math.max(0, Math.round(Number(cost.idle_off_min) || 0)),
      })
      setStatus({ ok: true, msg: tr('Gespeichert.') })
      // Der Schalter in der Kopfleiste holt daraufhin sofort seinen Zustand —
      // sonst erschiene eine frisch eingerichtete Steckdose erst Minuten später.
      window.dispatchEvent(new CustomEvent('printloom:powerChanged'))
    } catch (e) {
      setStatus({ ok: false, msg: apiError(e) })
    } finally { setSaving(false) }
  }

  const test = async () => {
    if (!bambuId) return
    setLive('loading')
    try {
      const r = await deviceSettingsService.getPower(bambuId)
      setLive(r.data?.configured ? r.data : { error: tr('Nicht konfiguriert') })
    } catch (e) { setLive({ error: apiError(e) }) }
  }

  const switchPlug = async (on) => {
    if (!bambuId) return
    try { await deviceSettingsService.switchPower(bambuId, on); setTimeout(test, 800) }
    catch (e) { setStatus({ ok: false, msg: apiError(e) }) }
  }

  const num = (key, label, step = '0.01') => (
    <input aria-label={label} type="number" step={step} min="0" value={cost[key]}
      onChange={e => setCost(c => ({ ...c, [key]: e.target.value }))}
      className="w-24 font-mono text-xs" />
  )

  return (
    <div className="card space-y-3">
      <div>
        <p className="section-label">{tr('Energie & Kosten')}</p>
        <p className="text-[11px] text-surface-600 mt-0.5">{tr('Smart-Steckdose für Stromverbrauch, Auto-Abschaltung und Kostenrechnung')}</p>
      </div>

      {/* Steckdosen-Typ */}
      <div>
        <label className="text-[11px] text-surface-500 block mb-1">{tr('Steckdosen-Typ')}</label>
        <select aria-label={tr('Steckdosen-Typ')} value={cfg.plug_type} onChange={e => setCfg(c => ({ ...c, plug_type: e.target.value }))}
          className="text-xs h-8 py-0 px-2 bg-surface-900 border border-surface-700 rounded">
          <option value="none">{tr('Keine')}</option>
          <option value="ha">{tr('Home Assistant')}</option>
          <option value="tasmota">Tasmota</option>
          <option value="shelly">Shelly (Gen2)</option>
        </select>
      </div>

      {isHa && (() => {
        const tokenAvailable = !!cfg.plug_token.trim() || cfg.plug_token_set || cfg.cam_ha_token_set
        return (
        <div className="space-y-2">
          <p className="text-[11px] text-surface-600">{tr('Eigene Home-Assistant-URL + Long-Lived-Token eintragen. Leer lassen funktioniert nur, wenn HA bereits für die Kamera eingerichtet ist (dann werden dessen URL + Token genutzt).')}</p>
          <label className="text-[11px] text-surface-500 block">{tr('Home-Assistant-URL')}
            <input value={cfg.plug_url} onChange={e => setCfg(c => ({ ...c, plug_url: e.target.value }))}
              placeholder="http://192.168.1.60:8123" className="text-xs h-8 py-0 px-2 mt-0.5 font-mono w-full" /></label>
          <label className="text-[11px] text-surface-500 block">{tr('Long-Lived-Token')}
            <input type="password" value={cfg.plug_token} onChange={e => setCfg(c => ({ ...c, plug_token: e.target.value }))}
              placeholder={cfg.plug_token_set || cfg.cam_ha_token_set ? '•••••• ' + tr('(gesetzt)') : tr('Token aus HA → Profil → Sicherheit')}
              className="text-xs h-8 py-0 px-2 mt-0.5 font-mono w-full" /></label>
          {!tokenAvailable && (
            <p className="text-[11px] text-amber-400">{tr('⚠ Kein Token vorhanden — bitte Long-Lived-Token eintragen (deine Kamera nutzt kein Home Assistant).')}</p>
          )}
          <div className="grid grid-cols-1 gap-2">
            <label className="text-[11px] text-surface-500">{tr('Schalter-Entität (switch.…)')}
              <input value={cfg.plug_switch_entity} onChange={e => setCfg(c => ({ ...c, plug_switch_entity: e.target.value }))}
                placeholder="switch.drucker_steckdose" className="text-xs h-8 py-0 px-2 mt-0.5 font-mono w-full" /></label>
            <label className="text-[11px] text-surface-500">{tr('Leistungs-Sensor (W, sensor.…)')}
              <input value={cfg.plug_power_entity} onChange={e => setCfg(c => ({ ...c, plug_power_entity: e.target.value }))}
                placeholder="sensor.drucker_power" className="text-xs h-8 py-0 px-2 mt-0.5 font-mono w-full" /></label>
            <label className="text-[11px] text-surface-500">{tr('Energie-Zähler (kWh, sensor.…)')}
              <input value={cfg.plug_energy_entity} onChange={e => setCfg(c => ({ ...c, plug_energy_entity: e.target.value }))}
                placeholder="sensor.drucker_energy" className="text-xs h-8 py-0 px-2 mt-0.5 font-mono w-full" /></label>
          </div>
        </div>
      )})()}

      {isHttp && (
        <div className="space-y-2">
          <label className="text-[11px] text-surface-500 block">{tr('Geräte-URL')}
            <input value={cfg.plug_url} onChange={e => setCfg(c => ({ ...c, plug_url: e.target.value }))}
              placeholder="http://192.168.1.61" className="text-xs h-8 py-0 px-2 mt-0.5 font-mono w-full" /></label>
          {cfg.plug_type === 'tasmota' && (
            <label className="text-[11px] text-surface-500 block">{tr('Passwort (optional)')}
              <input type="password" value={cfg.plug_password} onChange={e => setCfg(c => ({ ...c, plug_password: e.target.value }))}
                placeholder={cfg.plug_password_set ? '•••••• ' + tr('(gesetzt)') : ''} className="text-xs h-8 py-0 px-2 mt-0.5 font-mono w-full" /></label>
          )}
        </div>
      )}

      {/* Test + Live + Schalten */}
      {cfg.plug_type !== 'none' && (
        <div className="flex items-center gap-2 flex-wrap border-t border-surface-700 pt-3">
          <button onClick={test} className="btn btn-ghost btn-sm">{tr('Live prüfen')}</button>
          {live === 'loading' && <span className="text-[11px] text-surface-500">{tr('Lädt…')}</span>}
          {live && live !== 'loading' && !live.error && (
            <>
              <span className="text-[11px] font-mono text-surface-300">{live.watts != null ? `${Math.round(live.watts)} W` : '— W'}</span>
              {live.energy_kwh != null && <span className="text-[11px] font-mono text-surface-500">{live.energy_kwh} kWh</span>}
              {live.on != null && <span className={`text-[11px] font-mono ${live.on ? 'text-emerald-400' : 'text-surface-600'}`}>{live.on ? tr('AN') : tr('AUS')}</span>}
              <button onClick={() => switchPlug(true)} className="btn btn-ghost btn-sm text-xs">{tr('Ein')}</button>
              <button onClick={() => switchPlug(false)} className="btn btn-ghost btn-sm text-xs">{tr('Aus')}</button>
            </>
          )}
          {live?.error && <span className="text-[11px] font-mono text-red-400">{live.error}</span>}
        </div>
      )}

      {/* Auto-Abschaltung + Kosten */}
      <div className="border-t border-surface-700 pt-3 grid grid-cols-2 gap-3">
        <label className="text-[11px] text-surface-500">{tr('Auto-Abschaltung nach Leerlauf (min)')}
          <div className="flex items-center gap-2 mt-0.5">
            <input type="number" min="0" step="1" value={cost.idle_off_min}
              onChange={e => setCost(c => ({ ...c, idle_off_min: e.target.value }))} className="w-20 font-mono text-xs" />
            <span className="text-[11px] text-surface-700">{Number(cost.idle_off_min) > 0 ? tr('min') : tr('(aus)')}</span>
          </div></label>
        <label className="text-[11px] text-surface-500">{tr('Strompreis (€/kWh)')}<div className="mt-0.5">{num('power_price_eur_kwh', tr('Strompreis (€/kWh)'))}</div></label>
        <label className="text-[11px] text-surface-500">{tr('Maschinenstundensatz (€/h)')}<div className="mt-0.5">{num('machine_rate_eur_h', tr('Maschinenstundensatz (€/h)'))}</div></label>
        <label className="text-[11px] text-surface-500">{tr('Filamentpreis (€/kg)')}<div className="mt-0.5">{num('filament_price_eur_kg', tr('Filamentpreis (€/kg)'), '0.5')}</div></label>
      </div>

      <div className="flex items-center gap-2">
        <button onClick={save} disabled={saving || !plugLoaded || !costLoaded} className="btn btn-secondary btn-sm">{tr('Speichern')}</button>
        {status && <span className={`text-[11px] font-mono ${status.ok ? 'text-emerald-400' : 'text-red-400'}`}>{status.msg}</span>}
      </div>
    </div>
  )
}

/* ─── Fehlerstrategie (Roadmap 1.3) ──────────────────────────────── */
const ERROR_CATALOG = [
  { key: 'hms',             label: 'Drucker-Fehler (HMS)',        desc: 'Schwere/fatale Druckermeldung (z. B. Hardwarefehler)',        actions: ['pause', 'skip', 'stop', 'ignore'] },
  { key: 'print_failed',    label: 'Druck fehlgeschlagen',         desc: 'Drucker meldet FAILED nach den Wiederholungen',               actions: ['eject', 'skip', 'pause', 'stop'] },
  // Kein „überspringen": Der Druck läuft am Gerät weiter, nur die Verbindung fehlt.
  // Der nächste Job würde in den laufenden Druck fahren (bis v1.1.44 die Vorgabe).
  { key: 'connection_lost', label: 'Verbindung verloren',          desc: 'Drucker nach mehreren Reconnects nicht erreichbar — der Druck läuft am Gerät weiter', actions: ['pause', 'stop'] },
  { key: 'progress_stall',  label: 'Stillstand / kein Fortschritt', desc: 'Watchdog: kein Druckfortschritt (mögliche Verstopfung)',      actions: ['pause', 'skip', 'stop'] },
  { key: 'no_slot',         label: 'Kein freies Regalfach',        desc: 'Regal voll — kein Platz für die fertige Platte',              actions: ['pause', 'defer', 'stop'] },
  { key: 'ams_unmatched',   label: 'AMS-Festlegung nötig',         desc: 'Kein passendes Filament im AMS gefunden',                     actions: ['pause', 'defer', 'skip'] },
  // Seit v1.1.60: Die Farm druckt eine Datei mit Crash-Risiko nicht mehr unbeaufsichtigt.
  { key: 'crash_risk',      label: 'Kollisionsgefahr für den Arm',  desc: 'Datei ragt in die Bahn des OTTOeject oder lässt sich nicht prüfen — Vorgabe: nicht drucken', actions: ['skip', 'pause', 'stop', 'ignore'] },
  { key: 'move_timeout',    label: 'Bewegung hängt',               desc: 'OTTOeject meldet die Bewegung nicht als beendet — Arm steht an unbekannter Stelle', actions: ['pause', 'skip', 'stop'] },
  { key: 'camera_warning',  label: 'Möglicher Fehldruck (Versuch)', desc: 'Die Kamera des Druckers vermutet Spaghetti oder eine schlechte erste Schicht', actions: ['ignore', 'warn', 'pause'] },
]
// Die Vorgaben kommen vom Backend (farm_settings.ERROR_DEFAULTS, eine Quelle). Bis
// v1.1.44 stand hier eine eigene Kopie, die mit der Zeit auseinanderlief.
const ACTION_LABEL = { pause: 'Pausieren', skip: 'Job überspringen', stop: 'Farm stoppen', ignore: 'Ignorieren', eject: 'Platte auswerfen & weiter', defer: 'Job zurückstellen', warn: 'Nur warnen' }

function ErrorStrategy() {
  const { tr } = useLanguage()
  const [strategy, setStrategy] = useState({})
  const [defaults, setDefaults] = useState({})
  const [retries, setRetries]   = useState(0)
  // Zeitlimit EINER OTTOeject-Bewegung — danach gilt sie als hängend (Phase 3.3).
  const [moveTimeout, setMoveTimeout] = useState(180)
  // Höchster Druck, den der Arm holt; `endLimit` = was mit der Auswurf-Sequenz wirklich gilt.
  const [endZ, setEndZ]         = useState(200)
  const [endLimit, setEndLimit] = useState(null)
  const [saving, setSaving]     = useState(false)
  const [status, setStatus]     = useState(null)
  const [loaded, setLoaded]     = useState(false)

  useEffect(() => {
    autofarmService.getSettings().then(r => {
      const d = r.data.error_strategy_defaults || {}
      const saved = { ...(r.data.error_strategy || {}) }
      // Ein früher gespeichertes „überspringen" wirkt im Backend als „pausieren".
      if (saved.connection_lost === 'skip') saved.connection_lost = 'pause'
      setDefaults(d)
      setStrategy({ ...d, ...saved })
      setRetries(r.data.failed_retries ?? 0)
      setMoveTimeout(r.data.move_timeout_s ?? 180)
      setEndZ(r.data.end_z_mm ?? 200)
      setEndLimit(r.data.end_limit_mm ?? null)
      setLoaded(true)
    }).catch(e => setStatus({ ok: false, msg: tr('Nicht geladen: {0} — „Speichern“ bleibt gesperrt.', apiError(e)) }))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps -- einmal laden

  const endZmm = Math.max(50, Math.min(350, Math.round(Number(endZ) || 200)))
  const save = async () => {
    setSaving(true); setStatus(null)
    try {
      await autofarmService.saveSettings({
        error_strategy: strategy,
        failed_retries: Math.max(0, Math.round(Number(retries) || 0)),
        move_timeout_s: Math.max(30, Math.min(900, Math.round(Number(moveTimeout) || 180))),
        end_z_mm: endZmm,
      })
      setEndZ(endZmm)
      autofarmService.getSettings().then(r => setEndLimit(r.data.end_limit_mm ?? null))
        .catch(e => console.warn('Wirksame Höhengrenze nicht geladen:', e?.message || e))
      setStatus({ ok: true, msg: tr('Gespeichert.') })
    } catch (e) {
      setStatus({ ok: false, msg: apiError(e) })
    } finally { setSaving(false) }
  }

  return (
    <div className="card space-y-3">
      <div>
        <p className="section-label">{tr('Fehlerstrategie')}</p>
        <p className="text-[11px] text-surface-600 mt-0.5">{tr('Festlegen, was die Farm bei jedem Fehlertyp automatisch tut')}</p>
      </div>
      <div className="space-y-2">
        {ERROR_CATALOG.map(err => (
          <div key={err.key} className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3 py-2 border-b border-surface-700 last:border-0">
            <div className="min-w-0 sm:flex-1">
              <p className="text-xs text-surface-200">{tr(err.label)}</p>
              <p className="text-[11px] text-surface-600">{tr(err.desc)}</p>
              {err.key === 'print_failed' && (
                <>
                  <div className="flex items-center gap-1.5 mt-1">
                    <span className="text-[11px] text-surface-500">{tr('Wiederholungen:')}</span>
                    <input aria-label={tr('Wiederholungen:')} type="number" min="0" max="9" value={retries}
                      onChange={e => setRetries(Math.max(0, Number(e.target.value)))}
                      className="!w-20 font-mono text-xs h-6 py-0" />
                  </div>
                  <p className="text-[11px] text-surface-400 mt-1 leading-snug">
                    {tr('„Platte auswerfen & weiter": Bett auf Z200, Tür öffnen, Platte auswerfen und ins Fach einlagern — dann startet der nächste Job automatisch. „Job überspringen" lässt die fehlgeschlagene Platte im Drucker; die Farm hält dann vor dem nächsten Einlegen an, bis du sie entnommen hast.')}
                  </p>
                  <p className="text-[11px] text-surface-600 mt-1 leading-snug">
                    {tr('Wiederholt wird nur, solange noch nichts gedruckt wurde (sonst druckt der zweite Versuch auf die Reste des ersten). Vorgabe: 0.')}
                  </p>
                </>
              )}
              {err.actions.includes('defer') && (
                <p className="text-[11px] text-surface-400 mt-1 leading-snug">
                  {tr('„Job zurückstellen": Der Job rückt ans Ende der Warteschlange und die Farm druckt den nächsten, der jetzt geht — entschieden wird, bevor sich etwas bewegt.')}
                </p>
              )}
              {err.key === 'camera_warning' && (
                <p className="text-[11px] text-surface-400 mt-1 leading-snug">
                  {tr('Das Bild wertet der Drucker selbst aus, nicht Printloom. Nur für Bambu-Drucker, die das melden; am Drucker muss die Spaghetti-Erkennung an sein (Seite Drucker). Fehlalarme sind möglich, vor allem bei lockerem Infill.')}
                </p>
              )}
              {err.key === 'move_timeout' && (
                <>
                  <div className="flex items-center gap-1.5 mt-1">
                    <span className="text-[11px] text-surface-500">{tr('Zeitlimit je Bewegung (s):')}</span>
                    <input aria-label={tr('Zeitlimit je Bewegung (s):')} type="number" min="30" max="900" step="10" value={moveTimeout}
                      onChange={e => setMoveTimeout(Number(e.target.value))}
                      className="!w-24 font-mono text-xs h-6 py-0" />
                  </div>
                  <p className="text-[11px] text-surface-600 mt-1 leading-snug">
                    {tr('Ein Griff über mehrere Regale darf dauern — großzügig einstellen. Nach dem Zeitlimit gilt die Position des Arms als unbekannt: die nächste Bewegung referenziert automatisch zuerst.')}
                  </p>
                </>
              )}
            </div>
            <select aria-label={tr(err.label)} value={strategy[err.key] ?? defaults[err.key] ?? err.actions[0]}
              onChange={e => setStrategy(s => ({ ...s, [err.key]: e.target.value }))}
              className="w-44 text-xs h-8 py-0 px-2 bg-surface-900 border border-surface-700 rounded shrink-0">
              {err.actions.map(a => <option key={a} value={a}>{tr(ACTION_LABEL[a])}</option>)}
            </select>
          </div>
        ))}
        <div className="flex items-center gap-3 py-1.5">
          <div className="min-w-0 flex-1">
            <p className="text-xs text-surface-200">{tr('Höchster Druck, den der Arm holt')}</p>
            <p className="text-[11px] text-surface-400 leading-snug">
              {tr('Höhere Drucke werden gedruckt, aber nicht ausgeworfen: Nichts fährt, die Farm wartet und meldet sich, bis du den Druck herausgenommen hast. Erst nach eigenen Testdrucken höher stellen.')}
            </p>
            <p className="text-[11px] text-surface-400 leading-snug">
              {tr('Ab etwa 140 mm kann ein Druck oben im Drucker anstoßen, wenn der Arm die Platte anhebt. Der Wert ist für den X1C berechnet, nicht gemessen. Miss vorher den freien Platz: leere Platte vom Arm anheben lassen, an der höchsten Stelle von der Platte bis zum tiefsten Teil darüber messen, 10 mm abziehen und hier eintragen. Bleib beim ersten hohen Druck daneben.')}
            </p>
            {endLimit != null && endLimit < endZmm && (
              <p className="text-[11px] text-amber-300 leading-snug">
                {tr('Es gelten {0} mm: Tiefer fährt das Bett in deiner Auswurf-Sequenz nicht.', Math.round(endLimit))}
              </p>
            )}
          </div>
          <label className="flex items-center gap-1.5 shrink-0 text-[11px] text-surface-400">
            <input type="number" min="50" max="350" step="5" value={endZ} disabled={!loaded}
              aria-label={tr('Höchster Druck, den der Arm holt')}
              onChange={e => setEndZ(e.target.value)} className="w-20 font-mono text-xs" /> mm
          </label>
        </div>
      </div>
      <div className="flex items-center gap-2">
        <button onClick={save} disabled={saving || !loaded} className="btn btn-secondary btn-sm">{tr('Speichern')}</button>
        {status && <span className={`text-[11px] font-mono ${status.ok ? 'text-emerald-400' : 'text-red-400'}`}>{status.msg}</span>}
      </div>
    </div>
  )
}

function Configuration() {
  const { tr } = useLanguage()
  const [devices, setDevices]     = useState([])
  const [showForm, setShowForm]   = useState(false)
  const [editId, setEditId]       = useState(null)   // null = neues Gerät; sonst Gerät bearbeiten
  const [form, setForm]           = useState(INITIAL_FORM)
  const [testing, setTesting]       = useState(null)
  const [testResults, setTestResults] = useState({})
  const [webcamUrls, setWebcamUrls]   = useState({})       // untere (hochkant) Kamera
  const [webcamTopUrls, setWebcamTopUrls] = useState({})   // obere (Bambu / quer) Kamera
  const [camTypes, setCamTypes]       = useState({})       // { [id]: 'auto'|'rtsp'|'bambu'|'none' } eingebaute Kamera

  // Kamera global aus (Energiesparmodus, z. B. Raspberry Pi) — null = lädt noch.
  // Bei Neuinstallationen ist die Kamera standardmäßig deaktiviert (seit v1.0.150).
  const [camDisabled, setCamDisabled] = useState(null)
  useEffect(() => {
    systemService.getCameraSettings()
      .then(r => setCamDisabled(!!r.data?.disabled))
      .catch(() => setCamDisabled(false))
  }, [])
  const toggleCamera = async () => {
    const next = !camDisabled
    setCamDisabled(next)
    try {
      await systemService.saveCameraSettings({ disabled: next })
    } catch {
      setCamDisabled(!next)   // Speichern fehlgeschlagen → zurückrollen
    }
  }
  const [haCams, setHaCams]           = useState({})       // { [id]: { url, token, entity, tokenSet } }
  const [haTest, setHaTest]           = useState({})       // { [id]: { ok, detail } | 'loading' }
  const [savingWebcam, setSavingWebcam] = useState(null)
  const [camLoaded, setCamLoaded]     = useState({})       // { [id]: true } nur nach Erfolg
  const [saving, setSaving]       = useState(false)
  const [error, setError]         = useState(null)
  const [tab, setTab]             = useState('devices')

  // Netzwerk-Suche + Bauraumlüfter-Option je Bambu-Gerät.
  const [discovering, setDiscovering] = useState(false)
  const [discovered, setDiscovered]   = useState(null)   // { bambu:[], klipper:[], docker_bridge } | null
  const [scanSubnet, setScanSubnet]   = useState('')     // optionales /24 für Docker-Bridge
  const [fanOff, setFanOff]           = useState({})     // { [deviceId]: bool }

  const bambu = devices.find(d => d.device_type === 'bambu_lab')

  // Bekannte Drucker-Modelle aus dem Backend (printer_models) — davon hängen
  // Kamera-Protokoll und Fähigkeiten ab, deshalb keine zweite Liste im Frontend.
  const [models, setModels] = useState([])
  useEffect(() => {
    deviceService.listModels().then(r => setModels(r.data?.models || [])).catch(() => setModels([]))
  }, [])
  const modelLabel = (id) => models.find(m => m.id === id)?.label || id

  const [loadErr, setLoadErr] = useState('')   // sonst läse sich ein Ausfall wie „kein Gerät"
  const load = async () => {
    let d
    try { d = await deviceService.listDevices() } catch (e) { setLoadErr(apiError(e)); return }
    setLoadErr('')
    setDevices(d.data)
    // load webcam urls for each device (untere + obere Kamera + Home-Assistant-Kamera)
    const urls = {}, tops = {}, ha = {}, fans = {}, cams = {}, read = {}
    for (const dev of d.data) {
      try {
        const s = await deviceSettingsService.getSettings(dev.id)
        urls[dev.id] = s.data.webcam_url ?? ''
        tops[dev.id] = s.data.webcam_url_top ?? ''
        ha[dev.id]   = { url: s.data.ha_url ?? '', token: '', entity: s.data.ha_camera ?? '', tokenSet: !!s.data.ha_token_set }
        fans[dev.id] = !!s.data.chamber_fan_off
        cams[dev.id] = s.data.camera_type || 'auto'
        read[dev.id] = true
      } catch { urls[dev.id] = ''; tops[dev.id] = ''; ha[dev.id] = { url: '', token: '', entity: '', tokenSet: false }; fans[dev.id] = false; cams[dev.id] = 'auto' }
    }
    setWebcamUrls(urls)
    setWebcamTopUrls(tops)
    setHaCams(ha)
    setFanOff(fans)
    setCamTypes(cams)
    setCamLoaded(read)
  }

  // Bauraumlüftung dauerhaft aus (pro Bambu-Gerät). Optimistisch, bei Fehler zurück.
  const toggleFanOff = async (deviceId) => {
    const next = !fanOff[deviceId]
    setFanOff(p => ({ ...p, [deviceId]: next }))
    try {
      await deviceSettingsService.updateSettings(deviceId, { chamber_fan_off: next })
    } catch {
      setFanOff(p => ({ ...p, [deviceId]: !next }))
    }
  }

  // Kamera-Typ der eingebauten Kamera (pro Bambu). Optimistisch, bei Fehler zurück.
  const setCamType = async (deviceId, value) => {
    const prev = camTypes[deviceId] ?? 'auto'
    setCamTypes(p => ({ ...p, [deviceId]: value }))
    try {
      await deviceSettingsService.updateSettings(deviceId, { camera_type: value })
      window.dispatchEvent(new CustomEvent('printloom:cameraSettingsSaved', { detail: { source: 'configuration' } }))
    } catch {
      setCamTypes(p => ({ ...p, [deviceId]: prev }))
    }
  }

  // Netzwerk nach Druckern durchsuchen (SSDP-Bambu + Moonraker-Scan).
  // subnet kann ein String ODER (bei onClick) ein Event sein → robust normalisieren.
  const runDiscover = async (subnet) => {
    const s = (typeof subnet === 'string' ? subnet : '').trim()
    setDiscovering(true); setDiscovered(null)
    try {
      const r = await deviceService.discover(s || undefined)
      setDiscovered(r.data ?? { bambu: [], klipper: [] })
    } catch (e) {
      setDiscovered({ bambu: [], klipper: [], error: apiError(e) })
    } finally { setDiscovering(false) }
  }

  // Einen Fund ins Formular übernehmen (Access-Code trägt der Nutzer selbst nach).
  const applyDiscovered = (item, type) => {
    setEditId(null)
    if (type === 'bambu_lab') {
      setForm({
        ...INITIAL_FORM, device_type: 'bambu_lab',
        name: item.name || 'Bambu Lab X1C', ip_address: item.ip || '',
        // Modell aus der Netzwerk-Suche vorbelegen (Modellcode/Seriennummer) —
        // der Nutzer kann es im Formular korrigieren.
        model: item.model_id || '',
        serial_number: item.serial || '', port: 8883, mqtt_port: 8883, use_tls: true,
      })
    } else if (type === 'moonraker') {
      setForm({
        ...INITIAL_FORM, device_type: 'moonraker', model: 'u1',
        name: item.hostname || 'Snapmaker U1', ip_address: item.ip || '',
        port: item.port || 7125,
      })
    } else {
      setForm({
        ...INITIAL_FORM, device_type: 'klipper',
        name: item.hostname || 'OTTOeject', ip_address: item.ip || '',
        port: item.port || 7125,
      })
    }
    setShowForm(true)
    setError(null)
  }

  useEffect(() => { load() }, [])

  // Setup-Assistent (oder andere Stellen) ändern Geräte/Einstellungen → ohne F5 neu laden.
  useEffect(() => {
    const reload = () => load()
    // Eigene Kamera-Speicherungen nicht als Anlass zum Neuladen nehmen: Bis v1.1.63
    // lud die Seite sich dabei selbst neu und verwarf, was in anderen Feldern stand.
    const reloadCam = (e) => { if (e?.detail?.source !== 'configuration') load() }
    window.addEventListener('printloom:devicesChanged', reload)
    window.addEventListener('printloom:cameraSettingsSaved', reloadCam)
    return () => {
      window.removeEventListener('printloom:devicesChanged', reload)
      window.removeEventListener('printloom:cameraSettingsSaved', reloadCam)
    }
  }, [])

  const handleChange = (e) => {
    const { name, value, type, checked } = e.target
    setForm(prev => {
      const updated = { ...prev, [name]: type === 'checkbox' ? checked : value }
      // Auto-set sensible default port when device type changes
      if (name === 'device_type') {
        // Moonraker (OTTOeject und Snapmaker U1) hört auf 7125, Bambu auf 8883.
        updated.port = value === 'klipper' || value === 'moonraker' ? 7125 : 8883
        updated.model = value === 'moonraker' ? 'u1' : ''
      }
      return updated
    })
  }

  // Gerät zum Bearbeiten in das Formular laden. Access-Code wird NICHT vorbefüllt
  // (Geheimnis) — leer lassen heißt „unverändert".
  const startEdit = (device) => {
    setEditId(device.id)
    setForm({
      name: device.name ?? '', device_type: device.device_type ?? 'bambu_lab',
      model: device.model ?? '',
      ip_address: device.ip_address ?? '', port: device.port ?? 8883,
      serial_number: device.serial_number ?? '', access_code: '',
      mqtt_port: device.mqtt_port ?? 8883, use_tls: device.use_tls ?? true,
    })
    setShowForm(true)
    setError(null)
  }

  const closeForm = () => { setShowForm(false); setEditId(null); setForm(INITIAL_FORM); setError(null) }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      if (editId != null) {
        // Partielles Update: leeren Access-Code weglassen, damit er erhalten bleibt.
        const payload = {
          name: form.name, device_type: form.device_type, ip_address: form.ip_address,
          port: +form.port, mqtt_port: +form.mqtt_port, use_tls: form.use_tls,
          serial_number: form.serial_number,
          model: form.device_type === 'bambu_lab' ? (form.model || '')
            : form.device_type === 'moonraker' ? (form.model || 'u1') : '',
        }
        if (form.access_code) payload.access_code = form.access_code
        await deviceService.updateDevice(editId, payload)
      } else {
        await deviceService.createDevice({ ...form, port: +form.port, mqtt_port: +form.mqtt_port })
      }
      closeForm()
      await load()
      // Andere Seiten hängen an der Geräteliste — der Drucker-Tab zeigt einen
      // Abschnitt JE angelegtem Drucker und muss das sofort mitbekommen.
      window.dispatchEvent(new CustomEvent('printloom:devicesChanged'))
    } catch (e) {
      setError(apiError(e, editId != null ? tr('Gerät konnte nicht gespeichert werden') : tr('Gerät konnte nicht angelegt werden')))
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async (id) => {
    await deviceService.deleteDevice(id)
    await load()
    window.dispatchEvent(new CustomEvent('printloom:devicesChanged'))
  }

  const handleTest = async (id) => {
    setTesting(id)
    try {
      const r = await deviceService.testDevice(id)
      setTestResults(prev => ({ ...prev, [id]: r.data }))
    } catch (e) {
      setTestResults(prev => ({ ...prev, [id]: { success: false, message: apiError(e) } }))
    } finally {
      setTesting(null)
    }
  }

  const typeLabel = { bambu_lab: 'Bambu Lab X1C', klipper: 'Klipper / OTTOeject', otto: 'OTTOeject',
                      moonraker: 'Snapmaker U1' }

  return (
    <div className="space-y-6">
      <PageHeader title={tr('Konfiguration')} />

      {/* ── Tabs ─────────────────────────────────────────────────── */}
      <GlideTabs label={tr('Konfiguration')} value={tab} onChange={setTab}
        options={[{ id: 'devices', label: tr('Geräte') }, { id: 'cameras', label: tr('Kameras') }, { id: 'general', label: tr('Allgemein') }]} />

      {/* ── Allgemein: Farm + Regal ──────────────────────────────── */}
      {tab === 'general' && <FarmSettings />}
      {tab === 'general' && <ErrorStrategy />}
      {tab === 'general' && <PowerSettings />}
      {tab === 'general' && <RegalKonfiguration />}

      {/* ── Devices ──────────────────────────────────────────────── */}
      {tab === 'devices' && (
      <div className="card">
        <div className="flex items-center justify-between mb-4">
          <p className="section-label mb-0">{tr('Geräte')}</p>
          <div className="flex items-center gap-2">
            <BusyButton busy={discovering} busyLabel={tr('Suche…')} onClick={() => runDiscover()} disabled={discovering} className="btn btn-ghost btn-sm disabled:opacity-50"
              title={tr('Netzwerk nach Bambu-Druckern (SSDP) und Klipper/Moonraker durchsuchen')}>{<><Icon name="search" /> {tr('Netzwerk durchsuchen')}</>}</BusyButton>
            <button onClick={() => (showForm ? closeForm() : setShowForm(true))} className="btn btn-primary btn-sm">
              {showForm ? tr('Abbrechen') : tr('+ Gerät hinzufügen')}
            </button>
          </div>
        </div>

        {/* Netzwerk-Suche: Ergebnisse ─────────────────────────────── */}
        {discovered && (
          <div className="bg-surface-900 rounded-xl border border-surface-700 p-4 mb-4 space-y-3">
            <div className="flex items-center justify-between">
              <p className="text-sm font-medium text-surface-200">{tr('Gefundene Geräte')}</p>
              <button onClick={() => setDiscovered(null)} className="text-xs text-surface-500 hover:text-surface-300">{tr('ausblenden')}</button>
            </div>
            {discovered.error && <p className="text-xs text-amber-400">{tr('Suche fehlgeschlagen')}: {discovered.error}</p>}
            {/* Docker-Bridge erkannt: eigenes Subnetz angeben, Container sieht das LAN sonst nicht */}
            {discovered.docker_bridge && (
              <div className="rounded-lg border border-amber-800/60 bg-amber-950/20 px-3 py-2 space-y-2">
                <p className="text-[11px] text-amber-300">
                  {tr('Printloom läuft in einem Docker-Bridge-Netz und sieht dein LAN nicht automatisch (die erkannte IP ist die Container-Adresse 172.x). Gib dein LAN-Subnetz ein und suche erneut — oder nutze „network_mode: host".')}
                </p>
                <div className="flex items-center gap-2">
                  <input aria-label={tr('LAN-Subnetz')} type="text" value={scanSubnet} onChange={e => setScanSubnet(e.target.value)}
                    placeholder="192.168.1" className="text-xs font-mono py-1 w-32" />
                  <span className="text-[11px] text-surface-600">{tr('(erste drei Zahlen deiner LAN-IP)')}</span>
                  <button onClick={() => runDiscover(scanSubnet)} disabled={discovering || !scanSubnet.trim()}
                    className="btn btn-secondary btn-sm disabled:opacity-50">{tr('Erneut suchen')}</button>
                </div>
              </div>
            )}
            {!discovered.error && !discovered.docker_bridge && !discovered.bambu?.length && !discovered.klipper?.length && (
              <p className="text-xs text-surface-500">
                {tr('Nichts gefunden. In Docker (Bridge-Netz) kommen SSDP-Broadcasts nicht am Container an — nutze „network_mode: host" oder trage den Drucker manuell ein.')}
              </p>
            )}
            {discovered.bambu?.map((b, i) => (
              <div key={`b${i}`} className="flex items-center justify-between gap-3 px-3 py-2 rounded-lg bg-surface-950 border border-surface-700">
                <div className="min-w-0">
                  <p className="text-sm text-surface-200 truncate"><Icon name="printer" /> {b.name || 'Bambu Lab'} <span className="text-surface-500 font-mono text-xs">· {b.ip}</span></p>
                  <p className="text-[11px] text-surface-600 font-mono">
                    {b.serial ? `S/N: ${b.serial}` : tr('Seriennummer nicht ermittelt (Port-Scan) — bitte manuell')}
                    {b.model ? ` · ${b.model}` : ''}
                  </p>
                </div>
                <button onClick={() => applyDiscovered(b, 'bambu_lab')} className="btn btn-secondary btn-sm shrink-0">{tr('Übernehmen')}</button>
              </div>
            ))}
            {discovered.klipper?.map((k, i) => (
              <div key={`k${i}`} className="flex items-center justify-between gap-3 px-3 py-2 rounded-lg bg-surface-950 border border-surface-700">
                <div className="min-w-0">
                  <p className="text-sm text-surface-200 truncate"><Icon name={k.kind === 'printer' ? 'printer' : 'arm'} /> {k.hostname || (k.kind === 'printer' ? 'Snapmaker U1' : 'Klipper / OTTOeject')} <span className="text-surface-500 font-mono text-xs">· {k.ip}:{k.port}</span></p>
                  <p className="text-[11px] text-surface-600 font-mono">
                    {k.kind === 'printer' ? tr('Moonraker · Drucker mit Extruder (z. B. Snapmaker U1) — nicht der Arm') : 'Moonraker'}
                  </p>
                </div>
                {/* Ein Drucker darf nie als OTTOeject übernommen werden: Printloom nimmt
                    das erste Klipper-Gerät als Arm. */}
                <button onClick={() => applyDiscovered(k, k.kind === 'printer' ? 'moonraker' : 'klipper')}
                  className="btn btn-secondary btn-sm shrink-0">
                  {k.kind === 'printer' ? tr('Als Snapmaker U1 übernehmen') : tr('Übernehmen')}
                </button>
              </div>
            ))}
          </div>
        )}

        {/* Add form */}
        {showForm && (
          <form onSubmit={handleSubmit} className="bg-surface-900 rounded-xl border border-surface-700 p-5 mb-4 space-y-4">
            <p className="text-sm font-medium text-surface-200">{editId != null ? tr('Gerät bearbeiten') : tr('Neues Gerät')}</p>
            {error && (
              <div className="px-3 py-2 rounded-lg bg-red-950/40 border border-red-800 text-red-300 text-sm">{error}</div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs text-surface-500 block mb-1">{tr('Gerätename')}</label>
                <input aria-label={tr('Gerätename')} name="name" value={form.name} onChange={handleChange} placeholder={tr('z. B. Bambu Lab X1C')} required />
              </div>
              <div>
                <label className="text-xs text-surface-500 block mb-1">{tr('Gerätetyp')}{editId != null ? ` (${tr('nicht änderbar')})` : ''}</label>
                <select aria-label={tr('Gerätetyp')} name="device_type" value={form.device_type} onChange={handleChange} disabled={editId != null}
                  className={editId != null ? 'opacity-60 cursor-not-allowed' : ''}>
                  <option value="bambu_lab">Bambu Lab X1C</option>
                  <option value="moonraker">Snapmaker U1</option>
                  <option value="klipper">Klipper / OTTOeject</option>
                </select>
              </div>
              <div>
                <label className="text-xs text-surface-500 block mb-1">{tr('IP-Adresse')}</label>
                <input aria-label={tr('IP-Adresse')} name="ip_address" value={form.ip_address} onChange={handleChange} placeholder="192.168.1.100" required />
              </div>
              <div>
                <label className="text-xs text-surface-500 block mb-1">Port</label>
                <input aria-label="Port" name="port" type="number" value={form.port} onChange={handleChange} required />
              </div>
            </div>

            {form.device_type === 'bambu_lab' && (
              <div className="grid grid-cols-2 gap-3">
                {/* Modell bestimmt das Kamera-Protokoll (X1-Serie: RTSP, P1/A1: Port 6000)
                    und die Fähigkeiten. Ohne Angabe erkennt Printloom die Kamera wie
                    bisher selbst — mit Angabe ohne Umweg und ohne Netz-Probe. */}
                <div className="col-span-2">
                  <label className="text-xs text-surface-500 block mb-1">{tr('Modell')}</label>
                  <select aria-label={tr('Modell')} name="model" value={form.model} onChange={handleChange}>
                    <option value="">{tr('Nicht angegeben (automatisch erkennen)')}</option>
                    {models.filter(m => (m.driver || 'bambu') === 'bambu').map(m => <option key={m.id} value={m.id}>{m.label}</option>)}
                  </select>
                  {form.model && (
                    <p className="text-[11px] text-surface-600 mt-1">
                      {(() => {
                        const m = models.find(x => x.id === form.model)
                        if (!m) return null
                        const cam = m.camera === 'rtsp' ? tr('Kamera über RTSP (Port 322)')
                          : m.camera === 'bambu' ? tr('Kamera über Bambu-Protokoll (Port 6000)')
                          : tr('Kamera wird automatisch erkannt')
                        return `${cam} · ${m.enclosed ? tr('geschlossen (Tür)') : tr('offen (keine Tür)')}`
                      })()}
                    </p>
                  )}
                </div>
                <div>
                  <label className="text-xs text-surface-500 block mb-1">{tr('Seriennummer')}</label>
                  <input aria-label={tr('Seriennummer')} name="serial_number" value={form.serial_number} onChange={handleChange} placeholder={tr('z. B. 00M…')} required />
                </div>
                <div>
                  <label className="text-xs text-surface-500 block mb-1">{tr('Zugangscode')}</label>
                  <input aria-label={tr('Zugangscode')} name="access_code" type="password" value={form.access_code} onChange={handleChange}
                    required={editId == null}
                    placeholder={editId != null ? tr('leer lassen = unverändert') : ''} />
                </div>
                <div className="col-span-2 flex items-center gap-2">
                  <input type="checkbox" name="use_tls" id="use_tls" checked={form.use_tls} onChange={handleChange} />
                  <label htmlFor="use_tls" className="text-sm text-surface-400 cursor-pointer">{tr('TLS verwenden (empfohlen)')}</label>
                </div>
              </div>
            )}

            {form.device_type === 'moonraker' && (
              <div className="grid grid-cols-2 gap-3">
                <div className="col-span-2">
                  <label className="text-xs text-surface-500 block mb-1">{tr('Modell')}</label>
                  <select aria-label={tr('Modell')} name="model" value={form.model || 'u1'} onChange={handleChange}>
                    {models.filter(m => m.driver === 'moonraker').map(m => <option key={m.id} value={m.id}>{m.label}</option>)}
                  </select>
                  <p className="text-[11px] text-surface-600 mt-1">
                    {tr('Verbindung über Moonraker im Heimnetz: Port 7125 (Standard) oder 80 (über die Weboberfläche des Druckers). Die Farm fährt den U1, sobald seine Positionen im Drucker-Tab eingemessen und bestätigt sind.')}
                  </p>
                </div>
                <div className="col-span-2">
                  <label className="text-xs text-surface-500 block mb-1">{tr('API-Schlüssel (optional)')}</label>
                  <input aria-label={tr('API-Schlüssel (optional)')} name="access_code" type="password" value={form.access_code} onChange={handleChange}
                    placeholder={editId != null ? tr('leer lassen = unverändert') : tr('nur nötig, wenn am Drucker eine Anmeldung eingerichtet ist')} />
                </div>
              </div>
            )}

            <div className="flex justify-end">
              <BusyButton busy={saving} busyLabel={tr('Speichert…')} type="submit" disabled={saving} className="btn btn-primary">{(editId != null ? tr('Änderungen speichern') : tr('Gerät hinzufügen'))}</BusyButton>
            </div>
          </form>
        )}

        {/* Device list */}
        {loadErr ? (
          <p role="alert" className="text-sm text-red-400 py-6 text-center">{tr('Geräte nicht geladen: {0}', loadErr)}</p>
        ) : devices.length === 0 ? (
          <p className="text-sm text-surface-500 py-6 text-center">{tr('Noch kein Gerät angelegt')}</p>
        ) : (
          <div className="space-y-3">
            {devices.map(device => (
              <div key={device.id}>
                <div className="flex items-center justify-between px-4 py-3 rounded-lg bg-surface-900 border border-surface-700">
                  <div className="flex items-center gap-4">
                    <div>
                      <p className="text-sm font-medium text-surface-200">{device.name}</p>
                      <p className="text-xs text-surface-500 font-mono mt-0.5">
                        {device.model ? modelLabel(device.model) : (typeLabel[device.device_type] ?? device.device_type)}
                        {' · '}{device.ip_address}:{device.port}
                      </p>
                      {device.serial_number && (
                        <p className="text-xs text-surface-600 font-mono">S/N: {device.serial_number}</p>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className={`badge ${device.is_active ? 'badge-green' : 'badge-red'}`}>
                      {device.is_active ? 'Active' : 'Inactive'}
                    </span>
                    <button
                      onClick={() => handleTest(device.id)}
                      disabled={testing === device.id}
                      className="btn btn-ghost btn-sm"
                    >
                      {testing === device.id ? 'Testing...' : 'Test'}
                    </button>
                    <button onClick={() => startEdit(device)} className={`btn-icon ${editId === device.id ? 'text-blue-400' : ''}`} title={tr('Gerät bearbeiten')}>
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                        <path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>
                      </svg>
                    </button>
                    <HoldButton compact className="btn-icon" targetKey={device.id} onConfirm={() => handleDelete(device.id)}
                      aria-label={tr('Gerät löschen')} hint={tr('„{0}“ wird aus der Geräteliste entfernt.', device.name)}>
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                        <polyline points="3 6 5 6 21 6"/>
                        <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>
                      </svg>
                    </HoldButton>
                  </div>
                </div>
                {/* Bauraumlüfter dauerhaft aus — nur für Bambu-Drucker (X1C mit Bauraumlüftung).
                    Prüft im 5-s-Takt über die MQTT-Verbindung, ob der Lüfter läuft, und schaltet ihn aus. */}
                {device.device_type === 'bambu_lab' && (
                  <label className="flex items-center gap-3 px-4 py-2.5 mt-1 rounded-lg bg-surface-900/60 border border-surface-700 cursor-pointer">
                    <Switch on={!!fanOff[device.id]} onChange={() => toggleFanOff(device.id)}
                      label={tr('Bauraumlüftung dauerhaft aus')} />
                    <span className="min-w-0">
                      <span className={`block text-sm ${fanOff[device.id] ? 'text-blue-300' : 'text-surface-300'}`}>{tr('Bauraumlüftung dauerhaft aus')}</span>
                      <span className="block text-[11px] text-surface-600">{tr('Prüft laufend über die MQTT-Verbindung und schaltet den Bauraumlüfter (P3) aus, sobald er anläuft.')}</span>
                    </span>
                  </label>
                )}
                {testResults[device.id] && <TestResultBar result={testResults[device.id]} />}
              </div>
            ))}
          </div>
        )}
      </div>
      )}

      {/* ── Kamera global aus (Energiesparmodus) — gilt für ALLE Drucker-Kameras ── */}
      {tab === 'cameras' && (
        <div className="card space-y-3">
          <p className="section-label">{tr('Kamera')}</p>
          <label className="flex items-center gap-3 min-h-[44px] cursor-pointer">
            <Switch on={!!camDisabled} onChange={toggleCamera} disabled={camDisabled === null}
              label={tr('Kamera komplett deaktivieren (Energiesparmodus)')} />
            <span className={`text-sm ${camDisabled ? 'text-red-300' : 'text-surface-300'}`}>
              {camDisabled ? tr('Kamera ist komplett deaktiviert (Energiesparmodus)') : tr('Kamera komplett deaktivieren (Energiesparmodus)')}
            </span>
          </label>
          <p className="text-xs text-surface-500">
            {tr('Schaltet den Kamera-Transcoder (ffmpeg) vollständig ab — Live-Bild und Drucker-Snapshots sind dann aus. Empfohlen für schwache Geräte wie Raspberry Pi: der Live-Stream kostet sonst mehrere CPU-Kerne. Externe Webcams (HTTP-URL) funktionieren weiter. Bei Neuinstallationen ist die Kamera standardmäßig deaktiviert.')}
          </p>
          {camDisabled && (
            <p className="text-[11px] text-amber-500/90">
              {tr('Ein bereits laufender Kamera-Stream wird sofort beendet. Das Kamera-Panel im Auto-Farm-Dashboard zeigt einen Hinweis statt des Livebilds.')}
            </p>
          )}
        </div>
      )}

      {/* ── Kameras (eigener Tab; gilt für den Bambu-Drucker) ─────── */}
      {tab === 'cameras' && (
        <div className="card space-y-3">
          <p className="section-label">{tr('Kameras (AutoFarm)')}</p>
          {!bambu ? (
            <p className="text-sm text-surface-500">{tr('Erst unter „Geräte" einen Bambu-Drucker anlegen — dann hier die Kameras konfigurieren.')}</p>
          ) : (
            <>
              {/* Eingebaute Drucker-Kamera: Protokoll je Modell.
                  X1-Serie = RTSPS (flüssig), P1S/A1 = Port-6000-JPEG (langsame Standbilder). */}
              <div className="mb-1 pb-2 border-b border-surface-700 space-y-1.5">
                <div className="flex items-center gap-2">
                  <span className="text-xs text-surface-600 w-32 shrink-0">{tr('Eingebaute Kamera')}</span>
                  <select aria-label={tr('Eingebaute Kamera')}
                    value={camTypes[bambu.id] ?? 'auto'}
                    onChange={e => setCamType(bambu.id, e.target.value)}
                    className="flex-1 text-xs py-1">
                    <option value="auto">{tr('Automatisch erkennen (empfohlen)')}</option>
                    <option value="rtsp">{tr('X1 / X1C / X1E — RTSPS (flüssig)')}</option>
                    <option value="bambu">{tr('P1P / P1S / A1 — Port 6000 (Standbilder, langsam)')}</option>
                    <option value="none">{tr('Aus (keine eingebaute Kamera)')}</option>
                  </select>
                </div>
                <p className="text-[11px] text-surface-600">
                  {tr('Der P1S/A1 liefert nur ~1–wenige Bilder/s (Hardware-Limit), kein flüssiges Video. „Automatisch" prüft den Drucker selbst — nur ändern, wenn die Erkennung danebenliegt.')}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs text-surface-600 w-32 shrink-0">{tr('Oben (Bambu / quer)')}</span>
                <input aria-label={tr('Oben (Bambu / quer)')} type="text" placeholder="http://192.168.1.50:8889/bambu  (WebRTC/HLS/MJPEG)"
                  value={webcamTopUrls[bambu.id] ?? ''}
                  onChange={e => setWebcamTopUrls(prev => ({ ...prev, [bambu.id]: e.target.value }))}
                  className="flex-1 text-xs font-mono py-1" />
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs text-surface-600 w-32 shrink-0">{tr('Unten (hochkant)')}</span>
                <input aria-label={tr('Unten (hochkant)')} type="text" placeholder="http://192.168.1.50:8889/stream  (WebRTC/HLS/MJPEG)"
                  value={webcamUrls[bambu.id] ?? ''}
                  onChange={e => setWebcamUrls(prev => ({ ...prev, [bambu.id]: e.target.value }))}
                  className="flex-1 text-xs font-mono py-1" />
              </div>

              {/* Home-Assistant-Kamera (eingebaute X1C-Cam, Firmware ≥01.11). */}
              <div className="mt-1 pt-2 border-t border-surface-700 space-y-2">
                <p className="text-[11px] text-surface-500 font-medium">
                  <Icon name="home" /> {tr('X1C-Kamera über Home Assistant')}
                  <span className="text-surface-600 font-normal">{tr(' — für die eingebaute Cam (oben). Wird in AutoFarm automatisch als „Oben"-Kamera genutzt.')}</span>
                </p>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-surface-600 w-32 shrink-0">{tr('HA-URL')}</span>
                  <input aria-label={tr('HA-URL')} type="text" placeholder="http://192.168.1.60:8123"
                    value={haCams[bambu.id]?.url ?? ''}
                    onChange={e => setHaCams(prev => ({ ...prev, [bambu.id]: { ...prev[bambu.id], url: e.target.value } }))}
                    className="flex-1 text-xs font-mono py-1" />
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-surface-600 w-32 shrink-0">{tr('Entity-ID')}</span>
                  <input aria-label={tr('Entity-ID')} type="text" placeholder="camera.x1c_..._kamera"
                    value={haCams[bambu.id]?.entity ?? ''}
                    onChange={e => setHaCams(prev => ({ ...prev, [bambu.id]: { ...prev[bambu.id], entity: e.target.value } }))}
                    className="flex-1 text-xs font-mono py-1" />
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-surface-600 w-32 shrink-0">{tr('Token')}</span>
                  <input aria-label={tr('Token')} type="password" autoComplete="off"
                    placeholder={haCams[bambu.id]?.tokenSet ? tr('•••••• (gesetzt — leer lassen zum Behalten)') : tr('Long-Lived Access Token aus HA')}
                    value={haCams[bambu.id]?.token ?? ''}
                    onChange={e => setHaCams(prev => ({ ...prev, [bambu.id]: { ...prev[bambu.id], token: e.target.value } }))}
                    className="flex-1 text-xs font-mono py-1" />
                </div>
                <div className="flex items-center gap-2">
                  <button onClick={async () => {
                    setHaTest(prev => ({ ...prev, [bambu.id]: 'loading' }))
                    try { const r = await printerService.haCameraTest(bambu.id); setHaTest(prev => ({ ...prev, [bambu.id]: r.data })) }
                    catch (e) { setHaTest(prev => ({ ...prev, [bambu.id]: { ok: false, detail: apiError(e) } })) }
                  }} className="btn btn-ghost btn-sm text-xs">{tr('Testen')}</button>
                  {haTest[bambu.id] === 'loading'
                    ? <span className="text-[11px] text-surface-500">{tr('prüfe …')}</span>
                    : haTest[bambu.id]
                      ? <span className={`text-[11px] ${haTest[bambu.id].ok ? 'text-green-400' : 'text-red-400'}`}>{haTest[bambu.id].detail}</span>
                      : <span className="text-[11px] text-surface-600">{tr('erst speichern, dann testen')}</span>}
                  <HoldButton onConfirm={async () => {
                    // HA komplett entfernen (inkl. gespeichertem Token → ha_token: null löscht serverseitig).
                    try {
                      await deviceSettingsService.updateSettings(bambu.id, { ha_url: '', ha_camera: '', ha_token: null })
                      setHaCams(prev => ({ ...prev, [bambu.id]: { url: '', entity: '', token: '', tokenSet: false } }))
                      setHaTest(prev => ({ ...prev, [bambu.id]: null }))
                      window.dispatchEvent(new CustomEvent('printloom:cameraSettingsSaved', { detail: { source: 'configuration' } }))
                    } catch (e) { console.error(e); throw e }   // HoldButton zeigt die Meldung
                  }} className="btn btn-hold btn-sm ml-auto" targetKey={bambu.id}
                    hint={tr('Adresse und Zugang der HA-Kamera werden gelöscht.')}>
                    {tr('HA-Kamera entfernen')}
                  </HoldButton>
                </div>
              </div>

              <div className="flex items-center justify-between gap-2">
                <p className="text-[11px] text-surface-600">{tr('Typ wird automatisch erkannt — Port 8889 = WebRTC (<1 s), 8888/.m3u8 = HLS, sonst MJPEG.')}</p>
                <button onClick={async () => {
                  setSavingWebcam(bambu.id)
                  try {
                    const ha = haCams[bambu.id] || {}
                    const payload = {
                      webcam_url:     webcamUrls[bambu.id] ?? '',
                      webcam_url_top: webcamTopUrls[bambu.id] ?? '',
                      ha_url:    (ha.url || '').trim(),
                      ha_camera: (ha.entity || '').trim(),
                    }
                    if ((ha.token || '').trim()) payload.ha_token = ha.token.trim()
                    await deviceSettingsService.updateSettings(bambu.id, payload)
                    if ((ha.token || '').trim())
                      setHaCams(prev => ({ ...prev, [bambu.id]: { ...prev[bambu.id], token: '', tokenSet: true } }))
                    window.dispatchEvent(new CustomEvent('printloom:cameraSettingsSaved', { detail: { source: 'configuration' } }))
                  } catch(e) { console.error(e) }
                  finally { setSavingWebcam(null) }
                }} disabled={savingWebcam === bambu.id || !camLoaded[bambu.id]} className="btn btn-ghost btn-sm flex-shrink-0 text-xs">
                  {savingWebcam === bambu.id ? '...' : tr('Speichern')}
                </button>
              </div>
              {!camLoaded[bambu.id] && (
                <p className="text-[11px] text-red-400">{tr('Kamera-Einstellungen nicht geladen — „Speichern“ bleibt gesperrt.')}</p>
              )}
            </>
          )}
        </div>
      )}

      {tab === 'general' && <LanguageStore />}
    </div>
  )
}

export default Configuration
