/* Einstellungen des Regals (Seite „Regal“): je nach Regal das Formular für Original-Regale, die
   Kompakt-Einrichtung oder „jedes Regal einzeln“ — dieselben Komponenten wie im Setup-Assistenten.
   Gezeigt wird erst nach dem Lesen: Sonst gingen Vorgaben eines Formulars über das echte Regal. */
import React, { useCallback, useEffect, useState } from 'react'
import { controlService, rackManagerService } from '../services/api'
import { apiError } from '../services/apiError'
import { parseRackForm, rackSaveError } from '../services/rackForm'
import { isCompact } from '../services/rackUtils'
import { pushToast } from '../services/toast'
import { useLanguage } from '../services/i18n'
import { CompactRackPlan } from './CompactRack'
import RackMix from './RackMix'
import RackPreview from './RackPreview'
import RackSizeFields from './RackSizeFields'
import BusyButton from './BusyButton'

function StandardForm({ data, onSaved }) {
  const { tr } = useLanguage()
  const [nr, setNr] = useState(data.num_racks ?? 3)
  const [spr, setSpr] = useState(data.slots_per_rack ?? 6)
  const [h, setH] = useState(data.slot_height_mm ?? 50)
  const [tol, setTol] = useState(data.slot_tolerance_mm ?? 20)
  const [margin, setMargin] = useState(data.height_margin_pct ?? 15)
  const [stackedPct, setStackedPct] = useState(data.slot_stacked_pct ?? 50)
  const [magSlot, setMagSlot] = useState(data.magazine_slot ?? 7)
  // Fest konfigurierte Sollzahl je Magazin (nicht der schwankende Live-Bestand).
  const [counts, setCounts] = useState(() => {
    const defs = data.magazine_defaults ?? data.magazine_counts ?? []
    return defs.length ? defs : Array(data.num_racks ?? 3).fill(4)
  })
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState('')

  const changeNr = (val) => {
    setNr(val)
    const n = Math.floor(+val)
    if (n >= 1 && n <= 10) setCounts(prev => (prev.length >= n ? prev.slice(0, n) : [...prev, ...Array(n - prev.length).fill(6)]))
  }
  // Eine Prüfung für alle Regal-Formulare (services/rackForm): Ein geleertes Feld ist keine 0.
  const form = parseRackForm({
    num_racks: nr, slots_per_rack: spr, slot_height_mm: h, slot_tolerance_mm: tol, height_margin_pct: margin,
    slot_stacked_pct: stackedPct, magazine_slot: magSlot, magazine_defaults: counts,
  }, data.limits || {})
  const errors = Object.entries(form.errors)

  const save = async () => {
    setSaving(true); setErr('')
    try {
      await rackManagerService.updateConfig(form.body)
      window.dispatchEvent(new CustomEvent('printloom:rackConfigSaved'))
      onSaved()
    } catch (e) { setErr(rackSaveError(e)) } finally { setSaving(false) }
  }

  const pct = (label, value, set, step, how) => (
    <label className="block space-y-1">
      <span className="block text-[11px] text-surface-500">{label}</span>
      <input type="number" min="0" max="100" step={step} className="!w-24 text-sm" value={value} onChange={e => set(e.target.value)} />
      <span className="block text-[11px] text-surface-600">{how}</span>
    </label>
  )
  return (
    <div className="space-y-3">
      <RackSizeFields nr={nr} spr={spr} h={h} magSlot={magSlot} limits={data.limits}
        onNr={changeNr} onSpr={setSpr} onH={setH} onMagSlot={setMagSlot} />
      {pct(tr('Fächer-Toleranz (mm)'), tol, setTol, 1,
        tr('Wie weit ein Objekt über sein oberstes Fach ragen darf, bevor ein weiteres reserviert wird. Höher = weniger Fächer, aber Kollisionsgefahr.'))}
      {pct(tr('Höhen-Toleranz (%)'), margin, setMargin, 1, tr('— Sicherheitspuffer'))}
      {/* Liegt oben schon eine Platte, braucht die einfahrende Platte mehr Luft,
          als das Objekt im Ruhezustand hoch ist (sie kommt erhöht herein). */}
      {pct(tr('Nutzhöhe unter belegtem Fach (%)'), stackedPct, setStackedPct, 5,
        tr('Die Platte fährt nicht waagerecht auf ihre Endhöhe ein, sondern kommt etwa 25 mm höher herein und wird abgesenkt — beim Holen wird sie genauso angehoben. Solange von unten nach oben gefüllt wird, ist das Fach darüber in dem Moment noch leer. Über dem Magazin (immer belegt) und unter einem schon belegten Fach fehlt diese Luft, deshalb zählt dort nur ein Teil der Fachhöhe.'))}
      <fieldset className="space-y-1">
        <legend className="text-[11px] text-surface-500">{tr('Platten pro Magazin')} {tr('— feste Sollzahl')}</legend>
        <div className="flex items-center gap-2 flex-wrap">
          {counts.map((cnt, ri) => (
            <label key={ri} className="flex items-center gap-1.5">
              <span className="text-[11px] text-surface-600 font-mono">R{ri + 1}</span>
              <input aria-label={tr('Magazin Regal {0}', ri + 1)} type="number" min="0" max="20" value={cnt}
                onChange={e => setCounts(prev => prev.map((c, i) => (i === ri ? e.target.value : c)))}
                className="!w-16 font-mono text-sm" />
            </label>
          ))}
          <span className="text-[11px] text-surface-600 font-mono">{tr('= {0} gesamt', counts.reduce((s, c) => s + (+c || 0), 0))}</span>
        </div>
      </fieldset>
      <RackPreview numRacks={nr} slotsPerRack={spr} slotHeightMm={h} limits={data.limits} />
      {errors.length > 0 && <p className="text-xs text-red-400">{errors.map(([k, v]) => `${k}: ${v}`).join(' · ')}</p>}
      {err && <p className="text-xs text-red-400" role="alert">{err}</p>}
      <BusyButton busy={saving} busyLabel={tr('Speichere…')} onClick={save} disabled={saving || errors.length > 0}
        className="btn btn-primary">{tr('Speichern')}</BusyButton>
    </div>
  )
}

export default function RackSettings({ setCurrentPage }) {
  const { tr } = useLanguage()
  const [data, setData] = useState(null)
  const [magnet, setMagnet] = useState(false)
  const [mix, setMix] = useState(false)
  const [round, setRound] = useState(0)       // nach jedem Speichern neu lesen und neu öffnen
  const [err, setErr] = useState('')

  const load = useCallback(async () => {
    setErr('')
    try {
      const r = await rackManagerService.getAll()
      setData(r.data); setRound(n => n + 1)
    } catch (e) { setData(null); setErr(apiError(e, tr('Regal nicht lesbar'))) }
  }, [tr])
  useEffect(() => { load() }, [load])
  useEffect(() => {
    controlService.getGeometry()
      .then(r => { const g = r?.data?.geometry; setMagnet(g?.gripper === 'magnet' || g?.gripper_motion === 'magnet') })
      .catch(e => console.warn('Geometrie nicht gelesen:', e?.message || e))
  }, [round])

  if (!data) return (
    <div className="card space-y-2">
      <p className="text-sm text-surface-400">{err || tr('Lade…')}</p>
      {err && <button type="button" className="btn btn-ghost btn-sm" onClick={load}>{tr('Aktualisieren')}</button>}
    </div>
  )
  const saved = () => { pushToast(tr('Gespeichert'), 'success'); load() }
  const compact = isCompact(data)
  return (
    <div className="card space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <p className="section-label flex-1">{tr('Regal-Konfiguration')}</p>
        {/* Bauart und Greifer hängen zusammen: Den Wechsel führt der Assistent. */}
        <button type="button" className="btn btn-ghost btn-sm min-h-[var(--hit)]" onClick={() => setCurrentPage?.('setup')}>{tr('Bauart ändern (Setup-Assistent)')}</button>
      </div>
      {!data.mixed && !mix && data.num_racks > 1 && magnet && (
        <div className="flex flex-wrap items-center gap-3 rounded border border-surface-700 px-3 py-2">
          <p className="flex-1 text-sm text-surface-300">{tr('Original- und Kompakt-Regale nebeneinander?')}</p>
          <button type="button" className="btn-secondary text-sm" onClick={() => setMix(true)}>{tr('Jedes Regal einzeln')}</button>
        </div>
      )}
      {data.mixed || mix
        ? <RackMix key={round} rackData={data} onSaved={() => { setMix(false); saved() }}
            onSame={() => { setMix(false); if (data.mixed) load() }} />
        : compact ? <CompactRackPlan key={round} onSaved={saved} />
          : <StandardForm key={round} data={data} onSaved={saved} />}
    </div>
  )
}
