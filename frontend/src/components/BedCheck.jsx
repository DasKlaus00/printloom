/* Druckbett-Prüfung durch die KI (Seite KI-Zugriff): Prüfhöhe und Referenzbild festlegen und
   das Protokoll ansehen. Ob die KI das Bett freigeben darf, steht in der Rechtetabelle.
   Server: backend/app/routers/bed_check.py. */
import React, { useCallback, useState } from 'react'
import { apiError } from '../services/apiError'
import { bedCheckService } from '../services/api'
import { locale, useLanguage } from '../services/i18n'
import { useAutoRefresh } from '../services/useAutoRefresh'
import { pushToast } from '../services/toast'
import HoldButton from './HoldButton'

function Picture({ name, label }) {
  return (
    <figure className="space-y-1 min-w-0">
      <a href={bedCheckService.imageUrl(name)} target="_blank" rel="noreferrer">
        <img src={bedCheckService.imageUrl(name)} alt={label} className="w-full rounded border border-surface-700 bg-surface-900" />
      </a>
      <figcaption className="text-[12px] text-surface-400">{label}</figcaption>
    </figure>
  )
}

export default function BedCheck() {
  const { tr } = useLanguage()
  const [cfg, setCfg] = useState(null)
  const [error, setError] = useState('')
  const [height, setHeight] = useState('')
  const [photo, setPhoto] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try { setCfg((await bedCheckService.get()).data); setError('') } catch (e) { setError(apiError(e)) }
  }, [])
  useAutoRefresh(load, 0)

  const min = cfg?.min_height_mm ?? 0, max = cfg?.max_height_mm ?? 0
  const mm = /^\d+$/.test(height.trim()) ? Number(height) : NaN
  const valid = mm >= min && mm <= max

  const take = async () => {
    setBusy(true); setPhoto(null)
    try { setPhoto((await bedCheckService.photo(mm)).data) } catch (e) { pushToast(apiError(e), 'error') } finally { setBusy(false) }
  }
  const save = async () => {
    try {
      setCfg((await bedCheckService.saveReference(photo.image)).data)
      setPhoto(null); pushToast(tr('Referenzbild gespeichert'), 'success')
    } catch (e) { pushToast(apiError(e), 'error') }
  }

  return (
    <div className="card p-4 space-y-3">
      <h2 className="text-[15px] font-semibold text-surface-100">{tr('Druckbett-Prüfung')}</h2>
      <p className="text-[12px] text-surface-400">
        {tr('Die KI fährt das Bett auf die Prüfhöhe, vergleicht das Kamerabild mit dem Referenzbild und bestätigt nur eine sichtbar leere Platte. Nur für Bambu Lab X1, X1C und X1E.')}
      </p>
      {error && <p className="text-[12px] text-red-400">{error}</p>}
      {cfg && (
        <>
          {cfg.reference ? (
            <div className="max-w-sm">
              <Picture name={cfg.reference.image} label={tr('Referenzbild, Prüfhöhe {0} mm', cfg.reference.height_mm)} />
            </div>
          ) : (
            <p className="text-[12px] text-amber-300">
              {tr('Noch keine Prüfhöhe festgelegt: Die KI bekommt nur ein Foto, das Bett bewegt sich nicht, und bestätigen kann sie nichts.')}
            </p>
          )}
          <div className="pt-3 border-t border-surface-700 space-y-3">
            <p className="text-[12px] text-surface-300">
              {tr('Prüfhöhe festlegen: Stell dich an den Drucker. Es liegt nur die leere Platte darin, und der Arm steht draußen. Wähle die Höhe, bei der die Kamera die ganze Platte zeigt. Kleinere Zahl = Bett weiter oben.')}
            </p>
            <div className="flex items-end gap-3 flex-wrap">
              <label className="space-y-1">
                <span className="block text-[12px] text-surface-400">{tr('Prüfhöhe in mm ({0} bis {1})', min, max)}</span>
                <input type="text" inputMode="numeric" value={height} onChange={e => setHeight(e.target.value)} className="input w-32" />
              </label>
              <HoldButton onConfirm={take} targetKey={height} disabled={!valid || busy}
                hint={tr('Nur, wenn du vor dem Drucker stehst und nichts außer der leeren Platte darin ist: Das Bett fährt hoch. Etwa eine Minute lang die Hände aus dem Drucker halten.')}>
                {busy ? tr('Fährt und fotografiert…') : tr('Anfahren und fotografieren')}
              </HoldButton>
            </div>
            {photo && (
              <div className="max-w-sm space-y-2">
                <Picture name={photo.image} label={tr('Neues Foto bei {0} mm', photo.height_mm)} />
                <button type="button" onClick={save} className="btn btn-primary btn-sm">{tr('Als Referenzbild speichern')}</button>
              </div>
            )}
          </div>
          <div className="pt-3 border-t border-surface-700 space-y-2">
            <h3 className="text-[13px] font-semibold text-surface-100">{tr('Protokoll der Bestätigungen')}</h3>
            {cfg.log.length === 0 && <p className="text-[12px] text-surface-400">{tr('Noch keine Bestätigung durch die KI.')}</p>}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {cfg.log.map(e => (
                <Picture key={e.image} name={e.image} label={`${tr('von KI bestätigt')} · ${new Date(e.at).toLocaleString(locale())}`} />
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  )
}
