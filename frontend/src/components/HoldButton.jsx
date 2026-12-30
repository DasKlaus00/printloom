/* Taste für kritische Aktionen (Design 06, M07): 1,1 s halten, am Ziel loslassen.
   Kein „Wirklich löschen?“ danach. Logik und Grenzwerte: services/hold.js.

     <HoldButton onConfirm={() => del(id)} targetKey={id} hint={hinweis}>
       Löschen
     </HoldButton>

   hint      Folge der Aktion. Steht beim Überfahren, beim Fokus, beim Halten und nach
             einem zu kurzen Tipp an der Taste.
   targetKey stabile ID des Objekts; wechselt sie, bricht das Halten ab.
   short     kurzes Halten (0,45 s): zum Einmessen und Testen und für „Entnommen“, das sich
             zurücknehmen lässt. Nie zum Löschen oder Stoppen.
   compact   für reine Symbol-Tasten: der Zustand steht dann nur im Hinweis. */
import React, { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { createHold, getHoldMode, HOLD_MODE_EVENT, HOLD_MS, HOLD_SHORT_MS } from '../services/hold'
import { useLanguage } from '../services/i18n'
import { pushToast } from '../services/toast'
import { apiError } from '../services/apiError'

/* `disabled` allein genügt nicht: Ein gesperrtes <fieldset> sperrt die Taste, ohne dass sie
   es als Eigenschaft erfährt, und Zeiger-Ereignisse kommen dort trotzdem an. */
export const isLocked = (el) => !!el?.matches?.(':disabled')

const reducedMotion = () => !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

export function useHoldMode() {
  const [mode, setMode] = useState(getHoldMode)
  useEffect(() => {
    const sync = () => setMode(getHoldMode())
    window.addEventListener(HOLD_MODE_EVENT, sync)
    return () => window.removeEventListener(HOLD_MODE_EVENT, sync)
  }, [])
  return mode
}

/* Hinweis an der Taste, über allem und nie im Weg (nimmt keine Eingaben an). */
function Hint({ anchor, id, children }) {
  const ref = useRef(null)
  const [pos, setPos] = useState(null)
  useLayoutEffect(() => {
    const a = anchor.current?.getBoundingClientRect(), b = ref.current?.getBoundingClientRect()
    if (!a || !b) return
    const left = Math.max(8, Math.min(a.left + a.width / 2 - b.width / 2, window.innerWidth - b.width - 8))
    const above = a.top - b.height - 8
    setPos({ left, top: above >= 8 ? above : a.bottom + 8 })
  }, [anchor, children])
  return createPortal(
    <div ref={ref} id={id} role="status"
      className="fixed z-toast pointer-events-none max-w-[min(20rem,calc(100vw-16px))] rounded border border-edge bg-paper text-ink text-[13px] leading-snug px-3 py-2 shadow-lg whitespace-pre-line"
      style={pos || { left: 0, top: 0, visibility: 'hidden' }}>
      {children}
    </div>, document.body)
}

export default function HoldButton({
  onConfirm, targetKey, hint = '', disabled = false, compact = false, short = false,
  className = 'btn btn-hold btn-sm', children, title, 'aria-label': ariaLabel, ...rest
}) {
  const { tr } = useLanguage()
  const mode = useHoldMode()
  const ref = useRef(null)
  const hintId = useId()
  const [phase, setPhase] = useState('idle')
  const [over, setOver] = useState(false)       // überfahren oder Fokus per Tastatur
  const [missed, setMissed] = useState(false)   // gerade zu kurz getippt
  const latest = useRef(onConfirm)
  latest.current = onConfirm
  const action = useRef(null)                   // die Aktion, die beim Drücken galt
  const viaPointer = useRef(false)

  const machine = useRef(null)
  if (!machine.current) {
    machine.current = createHold({
      ms: short ? HOLD_SHORT_MS : HOLD_MS,
      onPhase: setPhase,
      onFire: async () => {
        try { await action.current?.() } catch (e) { pushToast(apiError(e, tr('Aktion fehlgeschlagen')), 'error') }
      },
    })
  }
  const hold = machine.current
  const cancel = () => hold.cancel()

  // Anderes Objekt, gesperrt, andere Bedienart oder Taste weg: Abbruch.
  useEffect(() => cancel, [targetKey, disabled, mode]) // eslint-disable-line react-hooks/exhaustive-deps

  // Fortschritt anzeigen und „bereit“ melden, solange gehalten wird.
  useEffect(() => {
    const el = ref.current
    if (phase !== 'holding') { el?.style.setProperty('--p', phase === 'ready' ? '1' : '0'); return undefined }
    const steps = reducedMotion()
    const t = setInterval(() => {
      hold.tick()
      const p = hold.progress()
      el?.style.setProperty('--p', String(steps ? Math.floor(p * 4) / 4 : p))
    }, 16)
    return () => clearInterval(t)
  }, [phase, hold])

  // Alles, was das Halten oder die Vormerkung beendet.
  useEffect(() => {
    if (!['holding', 'ready', 'armed'].includes(phase)) return undefined
    const onKey = (e) => { if (e.key === 'Escape') { e.stopPropagation(); cancel() } }
    const onDown = (e) => { if (e.isPrimary === false || !ref.current?.contains(e.target)) cancel() }
    const onHidden = () => { if (document.visibilityState === 'hidden') cancel() }
    window.addEventListener('keydown', onKey, true)
    window.addEventListener('pointerdown', onDown, true)
    window.addEventListener('blur', cancel)
    window.addEventListener('resize', cancel)
    window.addEventListener('popstate', cancel)
    document.addEventListener('visibilitychange', onHidden)
    return () => {
      window.removeEventListener('keydown', onKey, true)
      window.removeEventListener('pointerdown', onDown, true)
      window.removeEventListener('blur', cancel)
      window.removeEventListener('resize', cancel)
      window.removeEventListener('popstate', cancel)
      document.removeEventListener('visibilitychange', onHidden)
    }
  }, [phase]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!missed) return undefined
    const t = setTimeout(() => setMissed(false), 4000)
    return () => clearTimeout(t)
  }, [missed])

  const inside = (e) => {
    const r = ref.current.getBoundingClientRect()
    return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom
  }
  const press = (ch) => { action.current = latest.current; setMissed(false); hold.press(ch) }
  const release = (ch, ok = true) => {
    if (isLocked(ref.current)) { cancel(); return }
    const was = hold.phase
    if (!hold.release(ch, ok) && was === 'holding' && ok) setMissed(true)
  }
  const activate = () => {
    // Beim zweiten Mal gilt die Aktion, die beim ersten vorgemerkt wurde.
    if (isLocked(ref.current)) { cancel(); return }
    if (hold.phase !== 'armed') action.current = latest.current
    setMissed(false); hold.activate()
  }

  const twice = mode === 'twice'
  const pointer = twice ? {} : {
    onPointerDown: (e) => {
      if (e.button > 0 || disabled || isLocked(e.currentTarget)) return
      viaPointer.current = true
      try { e.currentTarget.setPointerCapture(e.pointerId) } catch { /* Zeiger schon weg */ }
      press(`pointer:${e.pointerId}`)
    },
    onPointerMove: (e) => { if (['holding', 'ready'].includes(hold.phase) && !inside(e)) cancel() },
    onPointerUp: (e) => release(`pointer:${e.pointerId}`, inside(e)),
    onPointerCancel: cancel,
    onLostPointerCapture: cancel,
    onContextMenu: (e) => { if (hold.phase !== 'idle') e.preventDefault() },
  }
  const isKey = (e) => e.key === 'Enter' || e.key === ' '
  const keys = twice ? {
    // Gehaltenes Enter wiederholt den Klick — das wäre schon die zweite Aktivierung.
    onKeyDown: (e) => { if (e.repeat && isKey(e)) e.preventDefault() },
  } : {
    onKeyDown: (e) => {
      if (!isKey(e) || disabled || isLocked(e.currentTarget)) return
      e.preventDefault()            // sonst löst Enter zusätzlich einen Klick aus
      e.stopPropagation()
      if (!e.repeat) press(`key:${e.key}`)
    },
    onKeyUp: (e) => { if (isKey(e)) { e.preventDefault(); release(`key:${e.key}`) } },
  }

  const busy = phase === 'running'
  const word = phase === 'holding' ? tr('Halten …')
    : phase === 'ready' ? tr('Loslassen')
      : phase === 'armed' ? tr('Nochmal = ausführen')
        : busy ? tr('Läuft …') : null
  const how = twice ? tr('Zweimal aktivieren.') : short ? tr('Kurz halten, dann loslassen.') : tr('1 Sekunde halten, dann loslassen.')
  const showHint = !busy && !disabled && (over || missed || phase !== 'idle')

  return (
    <>
      <button {...rest} ref={ref} type="button" disabled={disabled || busy} data-phase={phase}
        className={`hold ${className}`}
        aria-label={compact ? [ariaLabel || title, word].filter(Boolean).join(': ') : ariaLabel}
        aria-describedby={showHint ? hintId : undefined} aria-busy={busy || undefined}
        {...pointer} {...keys}
        onMouseEnter={() => setOver(true)} onMouseLeave={() => setOver(false)}
        onFocus={(e) => { if (e.currentTarget.matches(':focus-visible')) setOver(true) }}
        onBlur={() => { setOver(false); cancel() }}
        onClick={(e) => {
          e.stopPropagation()
          // Nach Finger/Maus kommt ein synthetischer Klick; der zählt nicht. Ein Klick
          // OHNE Zeiger stammt von Vorlese-, Sprach- oder Schalterbedienung.
          if (!twice && viaPointer.current) { viaPointer.current = false; return }
          if (twice && e.detail > 1) return   // Doppelklick zählt als EINE Aktivierung
          activate()
        }}>
        <span className="hold-fill" aria-hidden="true" />
        {compact ? <span className="hold-label">{children}</span> : (
          /* Beide Texte liegen übereinander: Die Taste behält ihre Größe. */
          <span className="relative inline-grid place-items-center">
            <span className={`hold-label [grid-area:1/1] ${word ? 'invisible' : ''}`}>{children}</span>
            <span className={`[grid-area:1/1] whitespace-nowrap ${word ? '' : 'invisible h-0 overflow-hidden'}`} aria-live="polite">{word}</span>
          </span>
        )}
      </button>
      {showHint && (
        <Hint anchor={ref} id={hintId}>
          {word && <strong className="block font-semibold">{word}</strong>}
          {[!word && compact && (title || ariaLabel), hint, !word && how].filter(Boolean).join('\n')}
        </Hint>
      )}
    </>
  )
}
