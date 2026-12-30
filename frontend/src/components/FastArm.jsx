/* Schnellere Armfahrten (Seite Kalibrierung). Drei Schalter, ab Werk aus, in der
   Geometrie gespeichert. Die Seite ändert nur diese vier Werte am frisch gelesenen
   Stand (patchGeometry), nie eine alte Kopie. */
import React, { useCallback, useEffect, useState } from 'react'
import { apiError } from '../services/apiError'
import { loadGeometry, patchGeometry } from '../services/geometryClient'
import { useLanguage } from '../services/i18n'
import { usePageActive } from '../services/useAutoRefresh'
import Switch from './Switch'

export const ACCEL_MIN = 50
export const ACCEL_MAX = 1000

/* Leer = kein Wert (aus). null bei Unbrauchbarem: nie auf die Grenze ziehen. */
export function parseAccel(text) {
  const t = String(text ?? '').trim().replace(',', '.')
  if (!t) return { value: null }
  const v = Number(t)
  return Number.isFinite(v) && v >= ACCEL_MIN && v <= ACCEL_MAX ? { value: v } : null
}

/* Wie ottoeject_motion.gripper_motion: nur mit dem Magnet-Greifer wirken die Schalter. */
const isMagnet = (g) => String(g?.gripper_motion || g?.gripper || '').trim().toLowerCase() === 'magnet'

const SWITCHES = [
  { key: 'fetch', title: 'Leere Platte in einem Zug holen',
    text: 'Der leere Arm fährt X, Y und Z gemeinsam vor das Fach statt nacheinander; neben einer Druckertür zieht er sich erst von ihr weg. Nicht bei Druckern ohne Gehäuse.' },
  { key: 'accel', title: 'Leeren Arm stärker beschleunigen',
    text: 'Nur auf der Fahrt vor das Fach und nur mit sicher leerem Greifer; danach gilt wieder der Wert vom Gerät. Wirkt praktisch nur zusammen mit „Leere Platte in einem Zug holen“ und nur mit einem Wert über der Beschleunigung, die am Gerät eingestellt ist.' },
  { key: 'door', title: 'Tür schneller anfahren',
    text: 'Schneller sind nur die Fahrt zur Tür beim Öffnen und Schließen und das Wegfahren nach dem Schließen. Die Fahrt auf Türhöhe und alles an der eingehakten Tür bleiben unverändert.' },
]

export default function FastArm() {
  const { tr } = useLanguage()
  const active = usePageActive()
  const [geom, setGeom] = useState(null)
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const show = useCallback((g) => {
    setGeom(g)
    setValue(g?.fast?.accel_value == null ? '' : String(g.fast.accel_value))
  }, [])
  const load = useCallback(async () => {
    try {
      show((await loadGeometry()).geometry)
      setError('')
    } catch (e) { setError(apiError(e, tr('Geometrie nicht lesbar'))) }
  }, [show, tr])
  useEffect(() => { if (active) load() }, [active, load])
  useEffect(() => {
    if (!active) return
    const on = (e) => { if (e.detail?.source !== 'armfahrten') load() }
    window.addEventListener('printloom:geometrySaved', on)
    return () => window.removeEventListener('printloom:geometrySaved', on)
  }, [active, load])

  const save = async (change) => {
    setBusy(true)
    try {
      const r = await patchGeometry(g => ({ ...g, fast: { ...g.fast, ...change } }), 'armfahrten')
      if (r?.data?.geometry) show({ ...geom, fast: r.data.geometry.fast })
      setError('')
    } catch (e) {
      setError(apiError(e, tr('Speichern fehlgeschlagen')))
    } finally { setBusy(false) }
  }

  const saveValue = () => {
    const parsed = parseAccel(value)
    if (!parsed) return setError(tr('Beschleunigung: nur Werte von 50 bis 1000 mm/s²'))
    if (parsed.value !== (geom?.fast?.accel_value ?? null)) save({ accel_value: parsed.value })
    else setError('')
  }

  const magnet = isMagnet(geom)
  return (
    <section className="card p-4 space-y-2" aria-label={tr('Schnellere Armfahrten')}>
      <p className="section-label">{tr('Schnellere Armfahrten')}</p>
      <p className="text-[13px] text-surface-400">{tr('Jede ist einzeln schaltbar und ab Werk aus. Änderungen gelten ab der nächsten Fahrt. Eigener G-code, Geräte-Makros und gespeicherte Sequenzen bleiben, wie sie sind.')}</p>
      <p className="text-[13px] text-amber-300">{tr('Noch nicht an deiner Anlage getestet: Beim ersten Lauf daneben stehen.')}</p>
      {geom && !magnet && <p className="text-[13px] text-surface-300">{tr('Nur mit dem Magnet-Greifer.')}</p>}
      {error && <p className="text-[13px] text-red-400" role="alert">{error}</p>}
      {geom && SWITCHES.map(s => {
        const on = geom.fast?.[s.key] === true
        // Ausschalten geht immer.
        const blocked = !on && (!magnet || (s.key === 'accel' && geom.fast?.accel_value == null))
        return (
          <div key={s.key} className="border-b border-surface-700 last:border-0 py-2">
            <div className="flex items-center justify-between gap-3 min-h-[44px]">
              <span className="text-sm text-surface-200">{tr(s.title)}</span>
              <Switch on={on} disabled={busy || blocked} label={tr(s.title)} onChange={v => save({ [s.key]: v })} />
            </div>
            <p className="text-[13px] text-surface-400">{tr(s.text)}</p>
            {s.key === 'accel' && (
              <label className="flex flex-wrap items-center gap-2 mt-2 text-[13px] text-surface-300">
                {tr('Beschleunigung in mm/s² (50 bis 1000, Vorschlag 400)')}
                <input type="text" inputMode="decimal" className="w-28 min-h-[44px] font-mono text-sm" value={value}
                  disabled={busy} onChange={e => setValue(e.target.value)} onBlur={saveValue}
                  onKeyDown={e => { if (e.key === 'Enter') e.currentTarget.blur() }} />
              </label>
            )}
            {s.key === 'accel' && on && geom.fast?.accel_value == null && (
              <p className="text-[13px] text-amber-300" role="status">{tr('Ohne Wert bleibt der Schalter wirkungslos.')}</p>
            )}
          </div>
        )
      })}
    </section>
  )
}
