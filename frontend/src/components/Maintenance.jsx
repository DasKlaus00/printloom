/* System → Wartung: Plattenfahrten und Druckstunden seit der letzten Wartung. Ab wann eine
   fällig ist, legt der Nutzer fest (backend/app/services/maintenance.py). */
import React, { useCallback, useEffect, useState } from 'react'
import HoldButton from './HoldButton'
import { systemService } from '../services/api'
import { apiError } from '../services/apiError'
import { locale, useLanguage } from '../services/i18n'
import { pushToast } from '../services/toast'

const num = (v) => v.toLocaleString(locale(), { maximumFractionDigits: 1 })

export default function Maintenance() {
  const { tr } = useLanguage()
  const [data, setData] = useState(null)
  const [draft, setDraft] = useState(null)         // Einträge beim Bearbeiten
  const [busy, setBusy] = useState(false)
  const load = useCallback(() => systemService.getMaintenance().then(r => setData(r.data))
    .catch(e => pushToast(apiError(e), 'error')), [])
  useEffect(() => { load() }, [load])
  if (!data) return null

  const amount = (v, unit) => (unit === 'hours' ? tr('{0} Druckstunden', num(v)) : tr('{0} Plattenfahrten', num(v)))
  const change = (i, patch) => setDraft(d => d.map((x, n) => (n === i ? { ...x, ...patch } : x)))
  const save = async () => {
    setBusy(true)
    try {
      const items = draft.map(({ id, name, unit, every }) => ({ id, name, unit, every: every === '' || every == null ? null : +every }))
      setData((await systemService.saveMaintenance(items)).data)
      window.dispatchEvent(new CustomEvent('printloom:maintenanceChanged'))
      setDraft(null)
    } catch (e) { pushToast(apiError(e), 'error') } finally { setBusy(false) }
  }

  return (
    <div className="card p-4 space-y-3">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-[15px] font-semibold text-surface-100">{tr('Wartung')}</h2>
        {!draft && <button type="button" className="btn btn-ghost btn-sm" onClick={() => setDraft(data.items.map(i => ({ ...i })))}>{tr('Bearbeiten')}</button>}
      </div>
      <p className="text-[13px] text-surface-400">{tr('Gezählt wird, was die Farm und der Stresstest fahren, und wie lange gedruckt wurde. Printloom kennt keine Vorgabe des Herstellers: Trag selbst ein, ab wann es dich erinnern soll.')}</p>
      {draft ? (
        <>
          <ul className="space-y-3">
            {draft.map((i, n) => (
              <li key={i.id ?? `neu-${n}`} className="flex flex-wrap items-end gap-2 border-b border-line pb-3">
                <label className="flex-1 min-w-[10rem] text-xs text-surface-400">{tr('Was')}
                  <input value={i.name} maxLength={60} onChange={e => change(n, { name: e.target.value })} /></label>
                <label className="text-xs text-surface-400">{tr('Erinnern alle')}
                  <input type="number" min="1" inputMode="numeric" value={i.every ?? ''} placeholder={tr('nie')} className="!w-24 block"
                    onChange={e => change(n, { every: e.target.value })} /></label>
                <label className="text-xs text-surface-400">{tr('Einheit')}
                  <select value={i.unit} className="!w-40 block" onChange={e => change(n, { unit: e.target.value })}>
                    <option value="moves">{tr('Plattenfahrten')}</option><option value="hours">{tr('Druckstunden')}</option>
                  </select></label>
                <button type="button" className="btn btn-ghost btn-sm" aria-label={tr('{0} entfernen', i.name)} onClick={() => setDraft(d => d.filter((_, k) => k !== n))}>{tr('Entfernen')}</button>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setDraft(d => [...d, { name: '', unit: 'moves', every: '' }])}>{tr('+ Eintrag')}</button>
            <span className="flex-1" />
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setDraft(null)}>{tr('Abbrechen')}</button>
            <button type="button" className="btn btn-primary btn-sm" disabled={busy || draft.some(i => !i.name.trim())} onClick={save}>{tr('Speichern')}</button>
          </div>
        </>
      ) : (
        <ul className="divide-y divide-line border-y border-line">
          {data.items.map(i => (
            <li key={i.id} className="flex flex-wrap items-center gap-3 py-2">
              <span className="flex-1 min-w-[10rem]">
                <span className="block text-sm text-surface-100">{tr(i.name)}</span>
                <span className={`block text-xs ${i.due ? 'text-amber-300' : 'text-surface-400'}`}>
                  {i.due && `⚠ ${tr('Wartung fällig')} · `}{amount(i.used, i.unit)}
                  {i.every ? ` · ${i.due ? tr('fällig nach {0}', num(i.every)) : tr('noch {0}', num(i.left))}` : ''}
                  {i.done_at && ` · ${tr('zuletzt am {0}', new Date(i.done_at).toLocaleDateString(locale()))}`}
                </span>
              </span>
              <HoldButton targetKey={`wartung:${i.id}`} hint={tr('Der Zähler dieses Eintrags beginnt wieder bei null.')}
                onConfirm={async () => setData((await systemService.maintenanceDone(i.id)).data)}>{tr('Gewartet')}</HoldButton>
            </li>
          ))}
          {!data.items.length && <li className="py-2 text-sm text-surface-400">{tr('Keine Einträge.')}</li>}
        </ul>
      )}
    </div>
  )
}
