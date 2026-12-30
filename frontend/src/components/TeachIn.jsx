import React, { useState, useEffect, useCallback, useRef } from 'react'
import { apiError } from '../services/apiError'
import { controlService } from '../services/api'
import { useLanguage } from '../services/i18n'
import { runApply } from '../services/teachApply'
import { untilStill } from '../services/armStill'
import HoldButton from './HoldButton'
import Icon from './Icon'

/* Einmess-Assistent (Phase 2.1)
   ─────────────────────────────
   Bisher trug man Positionen als Zahlen ein und probierte im Wechsel „Test" →
   „Wert korrigieren" → „Test". Hier fährt der Arm hin, man justiert mit den
   Pfeilen nach, drückt „Hierher übernehmen" — und Printloom rechnet den Wert
   aus der ECHTEN Ist-Position.

   Sicherheit: Jeder Jog geht über /control/ottoeject/jog, das VORHER gegen die
   Achsgrenzen prüft (und gegen 0 = Endschalter). Ein Tippfehler beim Einmessen
   kann den Arm also nicht mehr in den Anschlag fahren.

   `onApply(pos)` bekommt {x, y, z} der Ist-Position. Was davon übernommen wird,
   entscheidet die aufrufende Stelle (z. B. nur X bei der Regal-Position). */

export const STEPS_MM = [0.1, 0.5, 1, 5, 10, 25, 50, 100]

export default function TeachIn({
  title,                 // z. B. „Fach 1 in Regal 1"
  hint,                  // was man anfahren soll
  axes = ['x', 'y', 'z'],
  onApply,               // (pos) => void | Promise; Fehler = nicht übernommen
  onApproach,            // optional: () => Promise — „Position anfahren"
  applyLabel,
  onClose,
}) {
  const { tr } = useLanguage()
  const [pos, setPos]     = useState(null)     // {x,y,z,homed_axes}
  const [step, setStep]   = useState(1)
  const [busy, setBusy]   = useState(false)
  const [msg, setMsg]     = useState('')
  const [err, setErr]     = useState(false)

  const alive = useRef(true)
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])

  const readPos = useCallback(async () => {
    try {
      const r = await controlService.getKlipperPosition()
      setPos(r.data)
      return r.data
    } catch (e) {
      setErr(true)
      setMsg(apiError(e, tr('Position nicht lesbar')))
      return null
    }
  }, [tr])

  useEffect(() => { readPos() }, [readPos])

  const jog = async (axis, dir) => {
    if (busy) return
    setBusy(true); setErr(false); setMsg('')
    try {
      // Hier hängt oft eine Platte am Greifer (Einlege-Punkt): immer die engere Grenze.
      const r = await controlService.jog(axis, dir * step, undefined, true)
      setMsg(tr('{0} {1} → {2} mm', axis.toUpperCase(), dir > 0 ? `+${step}` : `−${step}`, r.data.to))
      if (r.data.running) await untilStill(controlService.getKlipperPosition, () => alive.current)
      if (!alive.current) return
      // Kurz warten, bis die (kurze) Bewegung durch ist, dann Ist-Position holen.
      setTimeout(readPos, 350)
    } catch (e) {
      setErr(true)
      setMsg(apiError(e, tr('Bewegung abgelehnt')))
    } finally { setBusy(false) }
  }

  const approach = async () => {
    if (!onApproach || busy) return
    setBusy(true); setErr(false); setMsg(tr('Fahre an…'))
    try {
      const r = await onApproach()
      // Lange Fahrten laufen nach der Antwort weiter: Erst wenn Klipper steht, darf
      // justiert und übernommen werden — sonst würde eine Zwischenposition gespeichert.
      if (r?.data?.running) {
        setMsg(tr('Arm fährt noch …'))
        await untilStill(controlService.getKlipperPosition, () => alive.current)
      }
      if (!alive.current) return
      setMsg(tr('Angefahren — jetzt mit den Pfeilen genau justieren'))
      setTimeout(readPos, 800)
    } catch (e) {
      setErr(true)
      setMsg(apiError(e, tr('Anfahren fehlgeschlagen')))
    } finally { setBusy(false) }
  }

  const apply = async () => {
    if (busy) return
    const p = await readPos()
    if (!p) return
    // null = unbekannt, das ist nicht „steht“.
    if (p.moving !== false) { setErr(true); setMsg(tr(p.moving ? 'Arm fährt noch — warten, bis er steht' : 'Unklar, ob der Arm steht — nicht übernommen')); return }
    setBusy(true); setErr(false); setMsg('')
    const res = await runApply(onApply, { x: p.x, y: p.y, z: p.z })
    setBusy(false)
    if (!res.ok) {
      setErr(true)
      setMsg(tr('Nicht übernommen: {0}', apiError(res.error)))
      return
    }
    setMsg(tr('✓ Übernommen: X {0} · Y {1} · Z {2}', p.x, p.y, p.z))
  }

  const homed = String(pos?.homed_axes ?? '').toLowerCase()
  const notHomed = pos && axes.some(a => !homed.includes(a))

  return (
    <div className="rounded-xl border border-blue-800/50 bg-blue-950/10 p-3 space-y-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-sm font-medium text-blue-200"><Icon name="ruler" /> {tr('Einmessen')}{title ? ` — ${title}` : ''}</p>
          {hint && <p className="text-[11px] text-surface-500 mt-0.5">{hint}</p>}
        </div>
        {onClose && (
          <button onClick={onClose} aria-label={tr('Schließen')} className="hit text-surface-600 hover:text-surface-300 text-sm shrink-0">✕</button>
        )}
      </div>

      {notHomed && (
        <p className="text-[11px] text-amber-400">
          {tr('Nicht referenziert — erst „Referenzfahrt", sonst lehnt Klipper jede Bewegung ab.')}
        </p>
      )}

      {/* Ist-Position */}
      <div className="flex items-center gap-3 font-mono text-xs">
        {['x', 'y', 'z'].map(a => (
          <span key={a} className={axes.includes(a) ? 'text-surface-200' : 'text-surface-700'}>
            {a.toUpperCase()} {pos?.[a] ?? '—'}
          </span>
        ))}
        <button onClick={readPos} title={tr('Position neu lesen')}
          aria-label={tr('Position neu lesen')} className="hit ml-auto text-xs text-blue-400 hover:text-blue-300">↻</button>
      </div>

      {/* Schrittweite */}
      <div className="flex flex-wrap items-center gap-1">
        <span className="text-[11px] text-surface-500 mr-1">{tr('Schritt')}</span>
        {STEPS_MM.map(s => (
          <button key={s} onClick={() => setStep(s)}
            aria-pressed={step === s} className={`hit text-xs px-1.5 py-0.5 rounded border ${
              step === s ? 'border-blue-600 bg-blue-950/40 text-blue-300'
                         : 'border-surface-700 text-surface-500 hover:text-surface-300'}`}>
            {s}
          </button>
        ))}
        <span className="text-[11px] text-surface-600">mm</span>
      </div>

      {/* Jog je Achse */}
      <div className="space-y-1.5">
        {axes.map(a => (
          <div key={a} className="flex items-center gap-2">
            <span className="font-mono text-[11px] text-surface-400 w-3">{a.toUpperCase()}</span>
            <button aria-label={`${a.toUpperCase()} −`} onClick={() => jog(a, -1)} disabled={busy}
              className="btn btn-secondary btn-sm text-xs w-10 disabled:opacity-40">−</button>
            <button aria-label={`${a.toUpperCase()} +`} onClick={() => jog(a, +1)} disabled={busy}
              className="btn btn-secondary btn-sm text-xs w-10 disabled:opacity-40">+</button>
            <span className="text-[11px] text-surface-600">
              {a === 'x' ? tr('links / rechts') : a === 'y' ? tr('vor / zurück') : tr('runter / hoch')}
            </span>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-surface-700">
        {onApproach && (
          <HoldButton short onConfirm={approach} disabled={busy}
            hint={tr('Der OTTOeject-Arm fährt sofort los. Arbeitsbereich vorher prüfen.')}>{tr('→ Position anfahren')}</HoldButton>
        )}
        <button onClick={apply} disabled={busy || !pos}
          className="btn btn-primary btn-sm text-xs disabled:opacity-40">
          {applyLabel || tr('✓ Hierher übernehmen')}
        </button>
        {msg && <span className={`text-[11px] font-mono ${err ? 'text-red-400' : 'text-emerald-400'}`}>{msg}</span>}
      </div>
    </div>
  )
}
