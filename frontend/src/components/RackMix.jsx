/* Setup-Schritt „Regal“ für verschieden gebaute Regale: je Regal Bauart und Inhalt, die Maße
   eingeklappt. Gespeichert wird alles auf einmal; die Armbewegung zieht das Backend mit. */
import React, { useEffect, useState } from 'react'
import { controlService, rackManagerService } from '../services/api'
import { apiError } from '../services/apiError'
import { rackSaveError } from '../services/rackForm'
import { compactReach } from '../services/rackUtils'
import { mixBody, mixProblems, mixRows, platePlan, resizeRows, withKind } from '../services/rackMix'
import { useLanguage } from '../services/i18n'
import { ReachText, TopSpace, GapMeasures, measuresFrom, measuresBody } from './CompactRack'
import PlateStart, { PlateWhere, usePlatePlan } from './PlateStart'
import BusyButton from './BusyButton'
import GlideTabs from './GlideTabs'
import HoldButton from './HoldButton'

const KINDS = [{ id: 'standard', label: 'Original' }, { id: 'compact', label: 'Kompakt' }]
const CONTENTS = [
  { id: 'prints', label: 'Drucke' }, { id: 'empty', label: 'Leere Platten' },
  { id: 'both', label: 'Beides' }, { id: 'none', label: 'Kein Regal' },
]

function Row({ row, onChange, error, geo, rackData, tr }) {
  const set = (key) => (e) => onChange({ ...row, [key]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const compact = row.kind === 'compact'
  const reach = compact ? compactReach(geo, row.height, row.slots) : null
  const num = (key, label, props) => (
    <label className="space-y-1">
      <span className="block text-xs text-surface-400">{label}</span>
      <input type="number" inputMode="decimal" className="w-full text-sm" value={row[key]} onChange={set(key)} {...props} />
    </label>
  )
  return (
    <section className="rounded border border-surface-700 p-3 space-y-3" aria-label={tr('Regal {0}', row.nr)}>
      <h3 className="text-sm font-semibold text-surface-200">{tr('Regal {0}', row.nr)}</h3>
      <div className="flex flex-wrap gap-3">
      <GlideTabs label={tr('Was liegt in Regal {0}?', row.nr)} value={row.content}
        options={CONTENTS.map(c => ({ id: c.id, label: tr(c.label) }))} onChange={content => onChange({ ...row, content })} />
      {row.content !== 'none' && (
        <GlideTabs label={tr('Bauart von Regal {0}', row.nr)} value={row.kind}
          options={KINDS.map(k => ({ id: k.id, label: tr(k.label) }))} onChange={kind => onChange(withKind(row, kind, rackData))} />
      )}
      </div>
      {row.content !== 'none' && <>
        {!compact && (
          <label className="flex items-center gap-2 min-h-[44px]">
            <input type="checkbox" checked={!!row.magazine} onChange={set('magazine')} />
            <span className="text-sm text-surface-300">{tr('Oben ist ein Magazin mit einem Stapel leerer Platten')}</span>
          </label>
        )}
        {compact && (
          <TopSpace topOpen={row.topOpen} topLimit={row.topLimit} lift={rackData.compact_store_lift_mm ?? null} space={rackData.compact_store_space_mm} onChange={top => onChange({ ...row, ...top })} />
        )}
        <details className="group">
          <summary className="flex items-center gap-2 min-h-[44px] text-sm text-surface-400 cursor-pointer">
            <span aria-hidden="true" className="transition-transform group-open:rotate-90">▸</span>{tr('Maße: {0} Fächer, {1} mm', row.slots, row.height)}
          </summary>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-2">
            {num('slots', tr('Fächer'), { min: 1, max: 40 })}
            {num('height', compact ? tr('Fachabstand (mm)') : tr('Fachhöhe (mm)'), { min: 1, step: 0.1 })}
            {compact && num('clearance', tr('Zugabe über dem Druck (mm)'), { min: 0, max: 60, step: 0.5 })}
          </div>
        </details>
        {reach && !reach.ok && (
          <p className="text-xs text-amber-300 rounded border border-amber-800 bg-amber-950 px-3 py-2">
            <ReachText reach={reach} spr={row.slots} pitch={row.height} tr={tr} />
          </p>
        )}
      </>}
      {error && <p className="text-xs text-red-400" role="alert">{error}</p>}
    </section>
  )
}

/** `onSame` = zurück zu lauter gleichen Regalen. */
export default function RackMix({ rackData, onSaved, onBack, onSame }) {
  const { tr } = useLanguage()
  // Alle je gezeigten Zeilen: Wer „10“ tippt, kommt über „1“ und verlöre sonst die Eingaben darunter.
  const [all, setAll] = useState(() => mixRows(rackData))
  const [count, setCount] = useState(all.length)
  const rows = all.slice(0, count)
  const setNumber = (n) => {
    const next = Math.max(1, Math.min(10, Math.floor(n)))
    setAll(list => (list.length >= next ? list : resizeRows(list, next, rackData)))
    setCount(next)
  }
  const [typed, setTyped] = useState(null)      // null = noch nichts eingegeben
  const [geo, setGeo] = useState(null)
  const [err, setErr] = useState('')
  const [saving, setSaving] = useState(false)
  useEffect(() => {
    controlService.getGeometry().then(r => setGeo(r?.data?.geometry || null))
      .catch(e => setErr(apiError(e, tr('Geometrie nicht lesbar'))))
  }, [tr])
  const { body, errors } = mixBody(rows, rackData.limits)
  const problems = mixProblems(rows)
  const magnet = geo && (geo.gripper === 'magnet' || geo.gripper_motion === 'magnet')
  const { ask: needsPlates, known, fresh, marks } = platePlan(rows, rackData)
  const plates = typed ?? (fresh ? '' : known)
  const badPlates = needsPlates && !/^\d+$/.test(String(plates).trim())
  const saved = rackData.compact_plates_start ?? 'top'
  const [start, setStart] = useState(saved)
  const [measures, setMeasures] = useState(() => measuresFrom(rackData))
  const compact = rows.some(r => r.kind === 'compact')
  const counted = needsPlates && !badPlates && (fresh || +plates !== known)
  const plan = usePlatePlan({
    old: marks, counted, turned: start !== saved,
    body: needsPlates && !badPlates && !Object.keys(errors).length
      ? { ...body, count: +plates, compact_plates_start: start } : null,
  })
  const blocked = plan.blocked || !magnet || badPlates || problems.length > 0 || Object.keys(errors).length > 0

  const send = async (fn, done) => {
    setErr(''); setSaving(true)
    try {
      await fn()
      window.dispatchEvent(new CustomEvent('printloom:rackConfigSaved'))
      done?.()
    } catch (e) { setErr(rackSaveError(e)) } finally { setSaving(false) }
  }
  const save = () => send(async () => {
    await rackManagerService.updateRacks(body)
    // Danach: Scheitert der Umbau, bleiben die Marken, wo die Platten liegen.
    if (needsPlates && start !== saved) await rackManagerService.updateConfig({ compact_plates_start: start })
    if (compact && JSON.stringify(measures) !== JSON.stringify(measuresFrom(rackData))) {
      await rackManagerService.updateConfig(measuresBody(measures))
    }
    if (plan.remark) await rackManagerService.compactEmptyPlates(+plates)
  }, onSaved)

  return (
    <div className="space-y-4">
      <p className="text-sm text-surface-400">
        {tr('Stell für jedes Regal ein, wie es gebaut ist und was darin liegt. Die Farm holt leere Platten zuerst aus dem Kompakt-Regal, dann aus dem Magazin.')}
      </p>
      <label className="block">
        <span className="block text-xs text-surface-400 mb-1">{tr('Anzahl Regale')}</span>
        <input type="number" min="1" max="10" value={rows.length} className="!w-24 text-sm"
          onChange={e => { if (+e.target.value >= 1) setNumber(+e.target.value) }} />
      </label>
      {rows.map((row, i) => (
        <Row key={row.nr} row={row} geo={geo} rackData={rackData} tr={tr} error={errors[row.nr]}
          onChange={next => setAll(list => list.map((x, n) => (n === i ? next : x)))} />
      ))}
      {compact && <GapMeasures value={measures} onChange={setMeasures} />}
      {needsPlates && <>
        <PlateStart value={start} onChange={setStart} hint={plan.hint} />
        <label className="block space-y-1">
          <span className="block text-sm text-surface-300">{tr('Wie viele leere Platten hast du ins Kompakt-Regal gelegt?')}</span>
          <input type="number" min="0" inputMode="numeric" className="!w-24 text-sm" value={plates} onChange={e => setTyped(e.target.value)}
            aria-invalid={badPlates} />
          {!badPlates && <PlateWhere plan={plan} />}
          {badPlates && <span className="block text-xs text-amber-300">{tr('Bitte die Zahl eintragen, auch wenn es 0 ist.')}</span>}
        </label>
      </>}
      <p className="text-xs text-surface-400">{tr('Ein umgebautes Regal muss leer sein und wird danach neu eingemessen. Die übrigen behalten ihre Werte. Bevor die Farm startet, muss jedes Regal einmal in der Kalibrierung bestätigt sein.')}</p>
      {geo && !magnet && (
        <p className="text-sm text-amber-300 rounded border border-amber-800 bg-amber-950 px-3 py-2">
          {tr('Verschieden gebaute Regale gehen nur mit dem Magnet-Greifer. Wähle ihn im Schritt „Komponenten“ und übernimm ihn dort.')}
        </p>
      )}
      {problems.map(p => <p key={p} className="text-sm text-amber-300">{tr(p)}</p>)}
      {err && <p className="text-sm text-red-400" role="alert">{err}</p>}
      <div className="flex flex-wrap justify-between gap-2 pt-2">
        {onBack && <button type="button" onClick={onBack} className="btn-secondary text-sm">{tr('← Zurück')}</button>}
        {rackData.mixed
          ? <HoldButton disabled={saving} targetKey="gleich" onConfirm={() => send(() => rackManagerService.updateRacks({ racks: {} }), onSame)}
              hint={tr('Alle Regale bekommen wieder dieselbe Bauart. Umgebaute Regale müssen leer sein.')}>{tr('Alle Regale gleich')}</HoldButton>
          : <button type="button" onClick={onSame} className="btn-ghost text-sm">{tr('Alle Regale gleich')}</button>}
        <BusyButton busy={saving} busyLabel={tr('Speichere…')} onClick={save} disabled={saving || blocked}
          className="btn-primary text-sm disabled:opacity-50">{tr('Regal speichern →')}</BusyButton>
      </div>
    </div>
  )
}
