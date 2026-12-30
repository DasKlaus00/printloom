/* Einstellungen des Regals (Seite „Regal“): je nach Regal das Formular für Original-Regale, die
   Kompakt-Einrichtung oder „jedes Regal einzeln“ — dieselben Komponenten wie im Setup-Assistenten.
   Gezeigt wird erst nach dem Lesen: Sonst gingen Vorgaben eines Formulars über das echte Regal.
   Ändert sich das Regal anderswo, wird neu gelesen; Getipptes bleibt und es gibt einen Hinweis. */
import React, { useCallback, useEffect, useRef, useState } from 'react'
import { controlService, rackManagerService } from '../services/api'
import { apiDetail, apiError } from '../services/apiError'
import { changedRackFields, parseRackForm, rackKind, rackSaveError } from '../services/rackForm'
import { isCompact } from '../services/rackUtils'
import { pushToast } from '../services/toast'
import { useLanguage } from '../services/i18n'
import { useAutoRefresh, usePageActive } from '../services/useAutoRefresh'
import { CompactRackPlan } from './CompactRack'
import RackMix from './RackMix'
import RackPreview from './RackPreview'
import RackSizeFields from './RackSizeFields'
import BusyButton from './BusyButton'

/* Der Stand beim Öffnen, gelesen wie die Eingaben. */
const formFields = (data) => {
  const defs = data.magazine_defaults ?? data.magazine_counts ?? []
  return {
    num_racks: data.num_racks ?? 3, slots_per_rack: data.slots_per_rack ?? 6,
    slot_height_mm: data.slot_height_mm ?? 50, slot_tolerance_mm: data.slot_tolerance_mm ?? 20,
    height_margin_pct: data.height_margin_pct ?? 15, slot_stacked_pct: data.slot_stacked_pct ?? 50,
    magazine_slot: data.magazine_slot ?? 7,
    // Fest konfigurierte Sollzahl je Magazin (nicht der schwankende Live-Bestand).
    magazine_defaults: defs.length ? defs : Array(data.num_racks ?? 3).fill(4),
  }
}

function PctField({ label, value, set, step, how }) {
  return (
    <label className="block space-y-1">
      <span className="block text-[11px] text-surface-500">{label}</span>
      <input type="number" min="0" max="100" step={step} className="!w-24 text-sm" value={value} onChange={e => set(e.target.value)} />
      <span className="block text-[11px] text-surface-600">{how}</span>
    </label>
  )
}

/* Kompakt- und gemischte Regale: Ihre Formulare haben das Feld nicht, es wirkt aber auch dort. */
function MarginForm({ data, write }) {
  const { tr } = useLanguage()
  const [margin, setMargin] = useState(data.height_margin_pct ?? 15)
  const base = useRef({ height_margin_pct: data.height_margin_pct ?? 15 })
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState('')
  const form = parseRackForm({ height_margin_pct: margin }, data.limits || {})
  const problem = form.errors.height_margin_pct

  const save = async () => {
    setSaving(true); setErr('')
    try {
      if (!await write(latest => changedRackFields(form.body, base.current, latest))) return
      base.current = form.body
      pushToast(tr('Gespeichert'), 'success')
      window.dispatchEvent(new CustomEvent('printloom:rackConfigSaved'))
    } catch (e) { setErr(rackSaveError(e)) } finally { setSaving(false) }
  }
  return (
    <div className="space-y-2 border-t border-surface-700 pt-3">
      <PctField label={tr('Höhen-Toleranz (%)')} value={margin} set={setMargin} step={1} how={tr('— Sicherheitspuffer')} />
      {problem && <p className="text-xs text-red-400">{problem}</p>}
      {err && <p className="text-xs text-red-400" role="alert">{err}</p>}
      <BusyButton busy={saving} busyLabel={tr('Speichere…')} onClick={save} disabled={saving || !!problem}
        className="btn btn-secondary">{tr('Höhen-Toleranz speichern')}</BusyButton>
    </div>
  )
}

function StandardForm({ data, write, onSaved }) {
  const { tr } = useLanguage()
  const [initial] = useState(() => formFields(data))
  const [nr, setNr] = useState(initial.num_racks)
  const [spr, setSpr] = useState(initial.slots_per_rack)
  const [h, setH] = useState(initial.slot_height_mm)
  const [tol, setTol] = useState(initial.slot_tolerance_mm)
  const [margin, setMargin] = useState(initial.height_margin_pct)
  const [stackedPct, setStackedPct] = useState(initial.slot_stacked_pct)
  const [magSlot, setMagSlot] = useState(initial.magazine_slot)
  const [counts, setCounts] = useState(initial.magazine_defaults)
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
      const base = parseRackForm(initial, data.limits || {}).body
      if (!await write(latest => changedRackFields(form.body, base, latest))) return
      window.dispatchEvent(new CustomEvent('printloom:rackConfigSaved'))
      onSaved()
    } catch (e) { setErr(rackSaveError(e)) } finally { setSaving(false) }
  }

  return (
    <div className="space-y-3">
      <RackSizeFields nr={nr} spr={spr} h={h} magSlot={magSlot} limits={data.limits}
        onNr={changeNr} onSpr={setSpr} onH={setH} onMagSlot={setMagSlot} />
      <PctField label={tr('Fächer-Toleranz (mm)')} value={tol} set={setTol} step={1}
        how={tr('Wie weit ein Objekt über sein oberstes Fach ragen darf, bevor ein weiteres reserviert wird. Höher = weniger Fächer, aber Kollisionsgefahr.')} />
      <PctField label={tr('Höhen-Toleranz (%)')} value={margin} set={setMargin} step={1} how={tr('— Sicherheitspuffer')} />
      {/* Liegt oben schon eine Platte, braucht die einfahrende Platte mehr Luft,
          als das Objekt im Ruhezustand hoch ist (sie kommt erhöht herein). */}
      <PctField label={tr('Nutzhöhe unter belegtem Fach (%)')} value={stackedPct} set={setStackedPct} step={5}
        how={tr('Die Platte fährt nicht waagerecht auf ihre Endhöhe ein, sondern kommt etwa 25 mm höher herein und wird abgesenkt — beim Holen wird sie genauso angehoben. Solange von unten nach oben gefüllt wird, ist das Fach darüber in dem Moment noch leer. Über dem Magazin (immer belegt) und unter einem schon belegten Fach fehlt diese Luft, deshalb zählt dort nur ein Teil der Fachhöhe.')} />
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

  const [newer, setNewer] = useState(false)   // anderswo geändert, während hier getippt ist
  const shown = useRef(null)                   // Stand, mit dem die Formulare geöffnet wurden
  const known = useRef(null)                   // Revision, die der Nutzer kennt
  const dirty = useRef(false)
  const reads = useRef(0)                      // eine ältere Antwort gilt nicht mehr
  const active = usePageActive()

  const open = useCallback((fresh) => {
    reads.current += 1
    shown.current = fresh
    known.current = fresh.config_revision
    dirty.current = false
    setNewer(false)
    setData(fresh); setRound(n => n + 1)
  }, [])
  const load = useCallback(async () => {
    const mine = ++reads.current
    setErr('')
    try {
      const r = await rackManagerService.getAll()
      if (mine === reads.current) open(r.data)
    } catch (e) { shown.current = null; setData(null); setErr(apiError(e, tr('Regal nicht lesbar'))) }
  }, [tr, open])
  useEffect(() => { load() }, [load])

  const check = useCallback(async () => {
    if (!shown.current) return
    const mine = reads.current
    let latest
    try { latest = (await rackManagerService.getAll()).data }
    catch (e) { console.warn('Regal nicht erneut gelesen:', e?.message || e); return }
    if (mine !== reads.current || !shown.current) return
    if (rackKind(latest) !== rackKind(shown.current)) {
      pushToast(tr('Die Bauart des Regals wurde inzwischen geändert — neu geladen.'), 'info')
      open(latest)
    } else if (latest.config_revision !== known.current) {
      if (!dirty.current) open(latest)
      else { known.current = latest.config_revision; setNewer(true) }
    }
  }, [tr, open])
  useAutoRefresh(check, 0)
  useEffect(() => {
    if (!active) return undefined
    window.addEventListener('printloom:rackConfigSaved', check)
    return () => window.removeEventListener('printloom:rackConfigSaved', check)
  }, [active, check])

  /* Speichern nur auf den bekannten Stand. → null: nichts geschrieben (Hinweis oder neu geladen). */
  const write = async (changesFor) => {
    const latest = (await rackManagerService.getAll()).data
    if (rackKind(latest) !== rackKind(shown.current)) {
      pushToast(tr('Die Bauart des Regals wurde inzwischen geändert — nichts gespeichert, neu geladen.'), 'error')
      open(latest)
      return null
    }
    if (latest.config_revision !== known.current) {
      known.current = latest.config_revision
      setNewer(true)
      return null
    }
    const changes = changesFor(latest)
    if (!Object.keys(changes).length) return latest
    try {
      const r = await rackManagerService.updateConfig(changes, latest.config_revision)
      known.current = r.data?.config_revision
      return r.data
    } catch (e) {
      const d = apiDetail(e)
      if (d?.error !== 'REGAL_GEAENDERT') throw e
      known.current = d.revision
      setNewer(true)
      return null
    }
  }
  const touched = () => { dirty.current = true }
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
      {newer && (
        <div role="alert" className="rounded border border-amber-700 bg-amber-950 px-3 py-2 space-y-1.5">
          <p className="text-sm text-amber-200">{tr('Das Regal wurde inzwischen anderswo geändert. Deine Eingaben stehen noch da.')}</p>
          <p className="text-xs text-surface-300">{data.mixed || mix || compact
            ? tr('„Speichern“ kann die Änderung überschreiben: besser neu laden.')
            : tr('„Speichern“ schreibt jetzt nur die Felder, die du geändert hast.')}</p>
          <button type="button" className="btn btn-secondary btn-sm min-h-[var(--hit)]" onClick={load}>{tr('Neu laden')}</button>
        </div>
      )}
      <div className="space-y-4" onChangeCapture={touched} onClickCapture={touched}>
        {data.mixed || mix
          ? <RackMix key={round} rackData={data} onSaved={() => { setMix(false); saved() }}
              onSame={() => { setMix(false); if (data.mixed) load() }} />
          : compact ? <CompactRackPlan key={round} onSaved={saved} />
            : <StandardForm key={round} data={data} write={write} onSaved={saved} />}
        {(data.mixed || mix || compact) && <MarginForm key={`margin${round}`} data={data} write={write} />}
      </div>
    </div>
  )
}
