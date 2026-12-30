/* Kalibrierung (seit v1.1.102): ein Ablauf für Setup-Assistent, eigene Seite und
   Drucker-Tab. Links was zu tun ist, rechts immer dieselbe Steuerung für den Arm.

   Die Seite rechnet keine Positionen. „Position übernehmen“ sagt dem Server nur, WELCHER
   Punkt gemeint ist; er liest die echte Armposition, speichert und schickt zurück, wohin
   der Arm ab jetzt fährt. Darum steht hier nach jedem Übernehmen der gespeicherte Wert
   und nicht das, was die Seite zu wissen glaubt.

   Reihenfolge und Fortschritt: services/calibrationFlow.js. Das frühere Einmessen liegt
   unverändert unter „Klassisch“ am Ende der Seite. */
import React, { useCallback, useEffect, useRef, useState } from 'react'
import { apiDetail, apiError } from '../services/apiError'
import { calibrationService, controlService } from '../services/api'
import { untilStill } from '../services/armStill'
import { compactRacks, DOOR_POINTS, FLOW, PRINTER_POINTS, farSlot, farmOps, fixJump, nextStep, pitchGroups, quickStops, rackSlots, realRacks,
         signed, stagesOf, stepPoint } from '../services/calibrationFlow'
import { MAX_DELTA, addTip, draftFor, draftState, loadDrafts, payload, preview, rebase, reconcile, shown,
         storeDrafts } from '../services/fineDraft'
import { useLanguage, trProblem } from '../services/i18n'
import { askSection, CALIBRATION_EVENT, takeCalibration } from '../services/pageTarget'
import { usePageActive } from '../services/useAutoRefresh'
import { CompactRackMeasure } from './CompactRack'
import FirstCalibration from './FirstCalibration'
import FixProblem from './FixProblem'
import GlideTabs from './GlideTabs'
import HoldButton from './HoldButton'
import Icon from './Icon'
import SequencePreview from './SequencePreview'
import SetupHealth from './SetupHealth'
import Switch from './Switch'
import { STEPS_MM } from './TeachIn'

const FINE_MM = [0.1, 0.5, 1, 5]
const LOOK_MS = 3000        // so lange steht der Arm beim Schnelltest an jedem Halt
const fmt = (p, axes = ['x', 'y', 'z']) =>
  axes.filter(a => p?.[a] != null).map(a => `${a.toUpperCase()} ${Math.round(p[a] * 100) / 100}`).join(' · ') || '—'

/* ── Armsteuerung ─────────────────────────────────────────────── */
function JogPanel({ pos, step, setStep, busy, onJog, onHome, onRetract, onRead, axes, tr }) {
  const homed = String(pos?.homed_axes ?? '').toLowerCase()
  const ready = ['x', 'y', 'z'].every(a => homed.includes(a))
  const Arrow = ({ axis, dir, label, className = '' }) => (
    <button type="button" onClick={() => onJog(axis, dir)} disabled={busy || !ready}
      aria-label={`${axis.toUpperCase()} ${dir > 0 ? '+' : '−'} ${step} mm: ${label}`}
      className={`btn btn-secondary flex-col !gap-0 min-h-[52px] disabled:opacity-40 ${axes.includes(axis) ? '' : 'opacity-60'} ${className}`}>
      <span className="font-mono text-sm">{axis.toUpperCase()} {dir > 0 ? '+' : '−'}</span>
      <span className="text-[11px] font-normal">{label}</span>
    </button>
  )
  return (
    <section className="card p-4 space-y-3" aria-label={tr('Arm bewegen')}>
      <div className="flex items-center justify-between gap-2">
        <p className="section-label">{tr('Arm bewegen')}</p>
        <button type="button" onClick={onRead} className="hit text-xs text-blue-400" aria-label={tr('Position neu lesen')} title={tr('Position neu lesen')}>↻</button>
      </div>
      <dl className="grid grid-cols-3 gap-2 text-center">
        {['x', 'y', 'z'].map(a => (
          <div key={a} className="rounded border border-surface-700 bg-surface-900 py-1.5">
            <dt className="text-[11px] text-surface-500">{a.toUpperCase()}</dt>
            <dd className="font-mono text-base text-surface-100">{pos?.[a] ?? '—'}</dd>
          </div>
        ))}
      </dl>
      {pos && !ready && (
        <p className="text-[12px] text-amber-300">{tr('Der Arm kennt seine Position noch nicht. Zuerst die Referenzfahrt.')}</p>
      )}
      <div>
        <p className="text-[11px] text-surface-500 mb-1">{tr('Schrittweite in mm')}</p>
        <div className="grid grid-cols-4 gap-1" role="radiogroup" aria-label={tr('Schrittweite in mm')}>
          {STEPS_MM.map(s => (
            <button key={s} type="button" role="radio" aria-checked={step === s} onClick={() => setStep(s)}
              className={`min-h-[44px] rounded border font-mono text-sm ${step === s ? 'bg-select text-ink border-edge font-semibold' : 'border-surface-700 text-surface-400'}`}>{s}</button>
          ))}
        </div>
      </div>
      <div className="grid grid-cols-3 gap-1.5">
        <Arrow axis="z" dir={1} label={tr('hoch')} />
        <Arrow axis="y" dir={1} label={tr('hinein')} />
        <Arrow axis="x" dir={1} label={tr('weg von Home')} />
        <Arrow axis="z" dir={-1} label={tr('runter')} />
        <Arrow axis="y" dir={-1} label={tr('zurück')} />
        <Arrow axis="x" dir={-1} label={tr('Richtung Home')} />
      </div>
      <HoldButton short onConfirm={onRetract} disabled={busy || !ready} className="btn btn-hold btn-sm w-full"
        hint={tr('Fährt gerade zurück. Liegt eine Platte auf dem Greifer, bleibt sie im Fach.')}>{tr('Arm zurückziehen')}</HoldButton>
      <HoldButton short onConfirm={onHome} disabled={busy} className="btn btn-hold btn-sm w-full"
        hint={tr('Der OTTOeject-Arm fährt sofort los. Arbeitsbereich vorher prüfen.')}>{tr('⌂ Referenzfahrt')}</HoldButton>
    </section>
  )
}

/* ── Ein Messpunkt: anfahren, nachstellen, übernehmen ─────────── */
function Point({ title, text, value, done, estimated, active, onOpen, children }) {
  const { tr } = useLanguage()
  return (
    <li className={`rounded border ${active ? 'border-edge bg-surface-900' : 'border-surface-700'} `}>
      <button type="button" onClick={onOpen} aria-expanded={active}
        className="w-full flex items-center gap-3 px-3 py-2 min-h-[52px] text-left">
        <span aria-hidden="true" className={`w-6 h-6 rounded-full border flex-none grid place-items-center text-xs ${done ? 'bg-emerald-600 border-emerald-600 text-white' : 'border-surface-600 text-surface-500'}`}>{done ? '✓' : ''}</span>
        <span className="flex-1 min-w-0">
          <span className="block text-sm text-surface-100">{title}</span>
          <span className="block text-[12px] font-mono text-surface-500">
            {estimated ? tr('noch nicht eingemessen, Höhe geschätzt') : `${value}${done ? '' : ` · ${tr('Vorgabe')}`}`}
          </span>
        </span>
        <Icon name={active ? 'arrowUp' : 'arrowDown'} size={14} />
      </button>
      {active && <div className="px-3 pb-3 space-y-3"><p className="text-[13px] text-surface-400">{text}</p>{children}</div>}
    </li>
  )
}

function SlotPicker({ data, rack, slot, onRack, onSlot, busy, tr, racks = realRacks(data) }) {
  const own = rackSlots(data, rack)
  const count = Math.max(own.slots, own.magazine)
  const pickRack = (nr) => {
    const next = rackSlots(data, nr)
    onSlot(Math.min(slot, Math.max(next.slots, next.magazine)))   // ein Original-Regal hat weniger Fächer
    onRack(nr)
  }
  return (
    <div className="flex flex-wrap items-end gap-3">
      {racks.length > 1 && (
        <GlideTabs label={tr('Regal')} value={rack} className={busy ? 'opacity-50 pointer-events-none' : ''}
          options={racks.map(r => ({ id: r.nr, label: tr('Regal {0}', r.nr) }))} onChange={pickRack} />
      )}
      <label className="block">
        <span className="block text-[11px] text-surface-500">{own.compact ? tr('Fach (1 ist oben)') : tr('Fach (1 ist unten)')}</span>
        <select value={slot} disabled={busy} onChange={e => onSlot(+e.target.value)} className="text-sm min-h-[44px]">
          {Array.from({ length: count }, (_, i) => i + 1).map(s => (
            <option key={s} value={s}>{s === own.magazine ? tr('{0} (Magazin)', s) : s}</option>
          ))}
        </select>
      </label>
    </div>
  )
}

/* ── Feinjustieren: gespeicherte Werte in kleinen Schritten ─────
   axes: [Achse, Name, Wert, flip, mitVorzeichen]. flip = die Zahl ist ein Abstand zum Fach und
   wird kleiner, wenn der Arm weiter vorfährt; „+“ soll trotzdem die Zahl erhöhen.
   `draft(achse)` = gesammelte, noch nicht gespeicherte Tipps. */
function FineRow({ id, marked, label, errorLabel = label, value, axes, onNudge, draft, busy, note }) {
  return (
    <div data-row={id} tabIndex={-1} aria-current={marked ? 'true' : undefined}
      className={`flex flex-wrap items-center gap-x-3 gap-y-1 py-2 border-b border-surface-700 last:border-0 ${marked ? 'bg-surface-900 outline outline-2 outline-edge px-2' : ''}`}>
      <div className="flex-1 min-w-[11rem]">
        <p className="text-sm text-surface-200">{label}</p>
        {note && <p className="text-[11px] text-surface-500">{note}</p>}
      </div>
      <div className="flex flex-wrap gap-3">
        {axes.map(([axis, name, val, flip, sign]) => {
          const { delta: d, conflict } = draft(axis)
          const v = shown(val, d, flip)
          const tip = (dir) => onNudge(axis, dir, `${errorLabel}, ${name}`)
          const locked = busy || value === null || val == null || conflict
          return (
            <div key={axis} className="flex items-center gap-1">
              <button type="button" disabled={locked} onClick={() => tip(flip ? 1 : -1)}
                aria-label={`${label}, ${name} −`} className="btn btn-secondary btn-sm w-11 min-h-[44px]">−</button>
              <span className={`font-mono text-sm text-center w-20 ${conflict ? 'text-red-300 font-semibold' : d ? 'text-amber-300 font-semibold' : 'text-surface-100'}`}>
                <span className="block text-[11px] font-normal text-surface-500">{name}</span>{v == null ? '—' : sign ? signed(v) : v}
              </span>
              <button type="button" disabled={locked} onClick={() => tip(flip ? -1 : 1)}
                aria-label={`${label}, ${name} +`} className="btn btn-secondary btn-sm w-11 min-h-[44px]">+</button>
            </div>
          )
        })}
      </div>
    </div>
  )
}

export default function CalibrationGuide({ setCurrentPage, showClassic = true }) {
  const { tr } = useLanguage()
  const active = usePageActive()
  const [data, setData] = useState(null)
  const [pos, setPos] = useState(null)
  const [stage, setStage] = useState('racks')
  const [open, setOpen] = useState('rack:1')
  const [rack, setRack] = useState(1)
  const [slot, setSlot] = useState(1)
  const [printer, setPrinter] = useState('')
  const [at, setAt] = useState({ grab: -1, store: -1 })     // zuletzt gefahrener Schritt
  const [step, setStep] = useState(1)
  const [fine, setFine] = useState(0.1)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)                      // { text, err }
  const [classic, setClassic] = useState(false)
  const [tour, setTour] = useState(null)                    // Schnelltest: { n, of, stop, moving, ended }
  const [wanted, setWanted] = useState(null)                // von der Seite „Regal“: { stage, rack, slot }
  const [drafts, setDrafts] = useState(loadDrafts)          // Feinjustierung, noch nicht gespeichert
  const [loading, setLoading] = useState(false)
  const [loadedAt, setLoadedAt] = useState(null)
  const [failed, setFailed] = useState(null)                // { n, text } nach einem Ladefehler
  const loadNr = useRef(0)                                  // überholte Antworten verwerfen
  const posNr = useRef(0)
  const [jumped, setJumped] = useState(null)                // { row } nach dem Sprung von einer Meldung
  const panel = useRef(null)
  const halt = useRef(false)
  const alive = useRef(true)
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])
  // Nach dem Sprung die gemeinte Zeile zeigen und den Fokus dorthin setzen (Tastatur).
  useEffect(() => {
    if (!jumped || !panel.current) return
    const el = (jumped.row && panel.current.querySelector(`[data-row="${jumped.row}"]`)) || panel.current
    el.focus({ preventScroll: true })
    el.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [jumped])
  // Besuchte Seiten bleiben eingehängt: Beim Wechsel (auch Handy gesperrt) hält der Schnelltest an.
  useEffect(() => { if (!active) halt.current = true }, [active])

  const say = (text, err = false) => alive.current && setMsg({ text, err })
  // `loud`: ausdrücklich verlangt. Sonst überschreibt ein Lesefehler keine Erfolgsmeldung.
  const readPos = useCallback(async (loud = false) => {
    const nr = ++posNr.current
    try {
      const r = await controlService.getKlipperPosition()
      if (alive.current && nr === posNr.current) setPos(r.data)
      return r.data
    } catch (e) {
      if (alive.current && nr === posNr.current) {
        setPos(null)
        const err = { text: apiError(e, tr('Position nicht lesbar')), err: true }
        setMsg(m => (!loud && m && !m.err ? m : err))
      }
      return null
    }
  }, [tr])
  const load = useCallback(async () => {
    const nr = ++loadNr.current
    setLoading(true)
    try {
      const r = await calibrationService.get({ rack, slot })
      if (!alive.current || nr !== loadNr.current) return
      setData(r.data); setLoadedAt(new Date()); setFailed(null)
    } catch (e) {
      if (alive.current && nr === loadNr.current) {
        setFailed(f => ({ n: (f?.n || 0) + 1, text: apiError(e, tr('Geometrie nicht lesbar')) }))
      }
    } finally { if (alive.current && nr === loadNr.current) setLoading(false) }
  }, [rack, slot, tr])
  // Für Rückmeldungen, die erst nach einer Fahrt kommen: Bis dahin kann ein anderes Fach gewählt sein.
  const loadRef = useRef(load)
  loadRef.current = load
  useEffect(() => { if (active) load() }, [active, load])
  useEffect(() => { if (active) readPos() }, [active, readPos])
  useEffect(() => {
    if (!active || !failed) return
    const t = setTimeout(load, 3000)
    return () => clearTimeout(t)
  }, [active, failed, load])
  // Drucker-Tab, Setup oder das klassische Einmessen haben gespeichert. Versteckt lädt die
  // Seite ohnehin beim nächsten Hinsehen.
  useEffect(() => {
    if (!active) return
    const on = (e) => { if (e.detail?.source !== 'kalibrierung') load() }
    window.addEventListener('printloom:geometrySaved', on)
    return () => window.removeEventListener('printloom:geometrySaved', on)
  }, [active, load])
  const dirty = drafts.length > 0
  useEffect(() => { storeDrafts(drafts) }, [drafts])
  // Nach jedem Laden und Verwerfen: Was schon so gespeichert ist, war kein Entwurf mehr.
  useEffect(() => {
    if (!data) return
    const res = reconcile(drafts, data)
    if (!res.done.length) return
    setDrafts(res.drafts)
    say(tr('War schon gespeichert, Entwurf entfernt: {0}', res.done.map(d => d.label).join(' · ')))
  }, [data, drafts])   // eslint-disable-line react-hooks/exhaustive-deps
  // Regal 1 kann „Kein Regal“ sein: dann das erste nehmen, das wirklich dasteht.
  useEffect(() => {
    const real = realRacks(data)
    if (real.length && !real.some(r => r.nr === rack)) setRack(real[0].nr)
  }, [data, rack])

  /* Alles, was den Arm bewegt oder speichert, läuft hier durch: eins nach dem anderen,
     erst fertig, wenn der Arm wirklich steht. */
  const act = async (fn, okText) => {
    if (busy) return false
    setBusy(true); setMsg(null)
    try {
      const r = await fn()
      if (r?.data?.running) {
        say(tr('Arm fährt noch …'))
        await untilStill(controlService.getKlipperPosition, () => alive.current)
      }
      if (!alive.current) return false
      say(typeof okText === 'function' ? okText(r?.data) : okText)
      readPos()                        // im Hintergrund: Die Tasten sollen nicht darauf warten
      return r?.data || true
    } catch (e) {
      const solved = apiDetail(e)?.problems?.filter(q => q.fix)
      if (solved?.length && alive.current) setMsg({ text: apiError(e), err: true, problems: solved })
      else say(apiError(e, tr('Bewegung abgelehnt')), true)
      return false
    } finally {
      // Auch nach einer Ablehnung: Jede Fahrt kann ändern, was am Greifer hängt (hand_plate).
      if (alive.current) { load(); setBusy(false) }
    }
  }
  const saved = (d) => {
    setData(d)
    load()      // die Antwort gilt für den gemessenen Punkt, die Anzeige für das gewählte Fach
    // Andere offene Seiten (Drucker-Tab) sollen den neuen Stand holen.
    window.dispatchEvent(new CustomEvent('printloom:geometrySaved', { detail: { revision: d.geometry_revision, source: 'kalibrierung' } }))
  }

  const jog = (axis, dir) => act(() => controlService.jog(axis, dir * step, undefined, stage === 'store' || (stage === 'grab' && at.grab >= 4)),
    d => tr('{0} steht jetzt auf {1} mm', axis.toUpperCase(), d.to))
  const home = () => act(async () => {
    const r = await controlService.executeMacro({ macro_name: 'OTTOEJECT_HOME' })
    if (r?.data?.success === false) throw new Error(r.data.message || tr('Referenzfahrt fehlgeschlagen'))
    return r
  }, tr('✓ Referenzfahrt fertig'))
  const retract = () => act(() => calibrationService.retract(), tr('✓ Arm ist zurückgezogen'))
  const goto = (body) => act(() => calibrationService.goto(body), tr('Angefahren. Jetzt mit den Pfeilen genau einstellen, dann übernehmen.'))
  const teach = async (body) => {
    const r = await act(async () => {
      // Direkt nach einer Fahrt meldet Klipper noch kurz Bewegung.
      const p = await readPos()
      if (p?.moving) await untilStill(controlService.getKlipperPosition, () => alive.current)
      return calibrationService.teach(body)
    }, d => tr('✓ Gespeichert: {0}. Dorthin fährt der Arm ab jetzt.', fmt(d.saved.pos)))
    if (r) saved(r)
    return r
  }
  const save = async () => {
    if (busy || !drafts.length) return
    setBusy(true); setMsg(null)
    try {
      const r = await calibrationService.nudgeAll({ revision: data.revision, changes: payload(drafts), rack, slot })
      if (!alive.current) return
      setDrafts([]); saved(r.data)
      say(tr('✓ Änderungen gespeichert.'))
    } catch (e) {
      // Ohne Antwort kann der Server trotzdem gespeichert haben: nachsehen statt raten.
      if (!e?.response || e.response.status >= 500) {
        say(tr('Unklar, ob gespeichert wurde. Die Werte werden neu geladen. {0}', apiError(e)), true)
        load()
        return
      }
      const at = drafts[apiDetail(e)?.index]
      say(at ? tr('Nichts gespeichert. {0}: {1}', at.label, apiError(e)) : apiError(e, tr('Speichern fehlgeschlagen')), true)
      if (e?.response?.status === 409) load()      // meist ein neuer Stand: zeigen, Entwürfe bleiben
    } finally { if (alive.current) setBusy(false) }
  }

  const reload = <button type="button" disabled={loading} className="btn btn-ghost btn-sm min-h-[44px] min-w-[7.5rem]" onClick={() => load()}>{loading ? tr('Lade…') : tr('Neu laden')}</button>
  const loadError = failed && <p className="text-red-300">{tr('Laden fehlgeschlagen, neuer Versuch folgt: {0}', failed.text)}</p>
  // Von der Seite „Regal“ gewählt: dorthin, sobald die Daten da sind und der Arm nicht fährt.
  useEffect(() => {
    const on = () => { const w = takeCalibration(); if (w) setWanted(w) }
    on()
    window.addEventListener(CALIBRATION_EVENT, on)
    return () => window.removeEventListener(CALIBRATION_EVENT, on)
  }, [])
  useEffect(() => {
    if (!wanted || !data || busy) return
    const { stage: to = 'racks', rack: r, slot: s } = wanted
    setStage(to); setMsg(null); setAt({ grab: -1, store: -1 })
    if (r) setRack(r)
    if (s) setSlot(s)
    setOpen(to === 'racks' && r ? `rack:${r}` : '')
    setJumped({ row: null })
    setWanted(null)
  }, [wanted, data, busy])

  if (!data) {
    return (
      <div role="status" className="space-y-2 text-sm text-surface-500">
        {loadError || <p>{tr('Lade…')}</p>}
        {reload}
      </div>
    )
  }

  const states = drafts.map(d => draftState(drafts, data, d))
  const conflicted = states.some(s => s.state !== 'ok')
  const pid = data.printers.find(p => p.id === printer)?.id || data.printers[0]?.id || ''
  const p = data.printers.find(x => x.id === pid)
  const stages = stagesOf(data, pid)
  const cur = stages.find(s => s.id === stage) || stages[0]
  const real = realRacks(data)
  const goStage = (id) => {
    setStage(id); setMsg(null); setJumped(null); setAt({ grab: -1, store: -1 })
    // Diese Stufen fahren den Ablauf am Kompakt-Regal; ein gewähltes Original-Regal passt nicht.
    const own = compactRacks(data)
    if (FLOW[id] && !own.some(r => r.nr === rack)) { setRack(own[0].nr); setSlot(1) }
    setOpen(id === 'racks' ? `rack:${real.find(r => !r.calibrated)?.nr ?? real[0]?.nr ?? 1}`
      : id === 'printer' ? 'eject' : id === 'door' ? 'door_open' : '')
  }
  /* Tipp auf eine rote Meldung. Die Meldung bleibt oben stehen, solange man dort nachstellt;
     gesammelte, noch nicht gespeicherte Änderungen bleiben liegen. */
  const jump = (problem) => {
    const to = fixJump(data, problem.fix.target)
    if (!to || busy) return
    if (to.page !== 'kalibrierung') {
      if (to.section) askSection(to.section)
      setCurrentPage?.(to.page)
      return
    }
    goStage(to.stage)
    if (to.rack) setRack(to.rack)
    if (to.slot) setSlot(to.slot)
    if (to.printer) setPrinter(to.printer)
    if (to.open) setOpen(to.open)
    else if (to.stage === 'printer' || to.stage === 'door') setOpen(to.row)
    setMsg({ text: trProblem(problem), err: true, problems: [problem] })
    setJumped({ row: to.row })
  }
  // Ohne Seitenwechsel (eingebettet) führt nur ein Ziel auf dieser Seite irgendwohin.
  const jumpFor = (q) => (q.fix?.target?.page === 'kalibrierung' || setCurrentPage ? jump : undefined)

  const after = stages[stages.indexOf(cur) + 1]
  const jogAxes = cur.id === 'grab' || cur.id === 'store'
    ? (FLOW[cur.id][Math.max(0, at[cur.id])]?.axes || ['x', 'y', 'z']) : ['x', 'y', 'z']

  const teachLocked = <p className="basis-full text-[12px] text-amber-300">{tr('Erst speichern oder verwerfen, dann übernehmen.')}</p>
  const pointButtons = (body, { inside = true, onDone } = {}) => (
    <div className="flex flex-wrap gap-2">
      <HoldButton short disabled={busy} targetKey={`goto:${JSON.stringify(body)}`} onConfirm={() => goto(body)}
        hint={tr('Der Arm fährt zurück, dann seitlich und in der Höhe, dann gerade vor. Er bleibt kurz davor stehen.')}>{tr('1. Davor fahren')}</HoldButton>
      {inside && (
        <HoldButton short disabled={busy} targetKey={`in:${JSON.stringify(body)}`} onConfirm={() => goto({ ...body, inside: true })}
          hint={tr('Fährt bis auf den gespeicherten Punkt. Nur, wenn er schon ungefähr stimmt.')}>{tr('Ganz hineinfahren')}</HoldButton>
      )}
      <button type="button" disabled={busy || !pos || dirty} className="btn btn-primary btn-sm min-h-[44px]"
        onClick={async () => { if (await teach(body)) onDone?.() }}>{tr('2. Position übernehmen')}</button>
      {dirty && teachLocked}
    </div>
  )

  const printerPicker = data.printers.length > 1 && (
    <GlideTabs label={tr('Drucker')} value={pid} options={data.printers.map(x => ({ id: x.id, label: x.name }))} onChange={setPrinter} />
  )
  const pointList = (list, before) => (
    <div className="space-y-3">
      {printerPicker}
      <p className="text-[13px] text-amber-300">{before}</p>
      <ol className="space-y-2">
        {list.map((pt, i) => {
          const v = p?.points?.[pt.key]
          return (
            <Point key={pt.key} title={tr(pt.title)} text={tr(pt.text)} value={fmt(v?.pos || p?.points?.eject?.pos)}
              done={!!v?.calibrated} active={open === pt.key} onOpen={() => setOpen(o => (o === pt.key ? '' : pt.key))}>
              {pointButtons({ key: pt.key, printer: pid }, {
                inside: pt.key === 'eject' || pt.key === 'load', onDone: () => setOpen(list[i + 1]?.key || ''),
              })}
            </Point>
          )
        })}
      </ol>
    </div>
  )

  const classicNotice = data.path && !data.path.on && (
    <div role="status" className="rounded border border-amber-700 bg-amber-950 px-3 py-2 flex flex-wrap items-center gap-3">
      <p className="flex-1 min-w-[14rem] text-[13px] text-amber-300">{tr('Die Farm fährt noch den klassischen Ablauf. Die Höhen von hier gelten erst nach dem Umschalten, Regaltiefe und Einlege-Punkt sofort.')}</p>
      <button type="button" className="btn btn-primary btn-sm min-h-[44px]" disabled={busy} onClick={() => switchPath(true)}>{tr('Neuen Ablauf verwenden')}</button>
    </div>
  )

  const flow = (op) => {
    const i = at[op]
    const run = async (index) => {
      const def = FLOW[op][index]
      // Der Einlege-Punkt ist beim ersten Mal unbekannt: dann fährt der Mensch hin.
      if (index > 0 && !stepPoint(data, op, def.id)) { setAt(a => ({ ...a, [op]: index })); setStep(10); return }
      const ok = await act(() => calibrationService.step({ op, index, rack, slot }), def.key
        ? tr('Steht. Passt es? Sonst mit den Pfeilen nachstellen und übernehmen.') : tr('✓ Schritt gefahren'))
      if (ok) { setAt(a => ({ ...a, [op]: index })); load() }
    }
    const def = FLOW[op][i]
    const pending = def && i > 0 && !stepPoint(data, op, def.id)
    const next = i < 0 ? 0 : nextStep(op, i)
    const last = i === FLOW[op].length - 1
    const mustTeach = pending
    return (
      <div className="space-y-3">
        {classicNotice}
        <p className="text-[13px] text-surface-400">
          {op === 'grab'
            ? tr('Lege eine leere Platte in das gewählte Fach. Dann Schritt für Schritt fahren; was du übernimmst, gilt für alle Kompakt-Regale und Fächer.')
            : tr('Am Greifer muss eine leere Platte hängen (am einfachsten direkt nach „Nehmen“), das gewählte Fach und das darunter sind leer. Was du übernimmst, gilt für alle Kompakt-Regale und Fächer.')}
        </p>
        <SlotPicker data={data} rack={rack} slot={slot} busy={busy} tr={tr} racks={compactRacks(data)}
          onRack={r => { setRack(r); setAt(a => ({ ...a, [op]: -1 })) }} onSlot={s => { setSlot(s); setAt(a => ({ ...a, [op]: -1 })) }} />
        <p className="text-[12px] font-mono text-surface-500">{tr('Platte liegt in diesem Fach auf {0}', fmt(data.path.rest, ['z', 'y']))}</p>
        <ol className="space-y-1">
          {FLOW[op].map((s, n) => {
            const w = stepPoint(data, op, s.id)
            const here = n === i
            return (
              <li key={s.id} aria-current={here ? 'step' : undefined}
                className={`flex items-start gap-3 rounded border px-3 py-2 ${here ? 'border-edge bg-surface-900' : 'border-transparent'}`}>
                <span aria-hidden="true" className={`mt-0.5 w-6 h-6 rounded-full border flex-none grid place-items-center text-xs font-mono ${n < i || (here && last) ? 'bg-emerald-600 border-emerald-600 text-white' : here ? 'bg-select text-ink border-edge' : 'border-surface-600 text-surface-500'}`}>{n + 1}</span>
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-surface-100">{tr(s.title)}
                    {s.key && data.path.calibrated[s.key] && <span className="ml-2 text-emerald-400" title={tr('eingemessen')}>✓</span>}</p>
                  {here && <p className="text-[13px] text-surface-400">{tr(s.text)}</p>}
                </div>
                <span className="font-mono text-[12px] text-surface-500 text-right shrink-0">{w ? fmt(w, s.axes || (n ? ['y', 'z'] : ['x'])) : tr('fehlt noch')}</span>
              </li>
            )
          })}
        </ol>
        <div className="flex flex-wrap gap-2">
          {!last && !mustTeach && (
            <HoldButton short disabled={busy} targetKey={`${op}:${next}:${rack}:${slot}`} onConfirm={() => run(next)} className="btn btn-primary min-h-[44px]"
              hint={tr(FLOW[op][next].text)}>{tr('Fahren: {0}', tr(FLOW[op][next].title))}</HoldButton>
          )}
          {def?.key && (
            <button type="button" disabled={busy || !pos || dirty} className={`btn min-h-[44px] ${mustTeach ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => teach({ key: def.key, rack, slot })}>{tr('Position übernehmen')}</button>
          )}
          {i > 0 && !mustTeach && (
            <HoldButton short disabled={busy} targetKey={`${op}:again:${i}`} onConfirm={() => run(i)}
              hint={tr('Fährt noch einmal auf den gespeicherten Punkt dieses Schritts.')}>{tr('Schritt wiederholen')}</HoldButton>
          )}
          {i >= 0 && <button type="button" disabled={busy} className="btn btn-ghost btn-sm min-h-[44px]" onClick={() => setAt(a => ({ ...a, [op]: -1 }))}>{tr('Von vorn')}</button>}
          {def?.key && dirty && teachLocked}
        </div>
      </div>
    )
  }

  const switchPath = async (on) => {
    const r = await act(() => calibrationService.path(on), on ? tr('✓ Die Farm fährt den eingelernten Ablauf') : tr('✓ Die Farm fährt den klassischen Ablauf'))
    if (r) { saved(r); load() }
  }
  const runOp = (op) => act(async () => {
    // Steckt der Arm vom Einmessen noch im Fach oder Drucker, zuerst gerade heraus.
    const p = await readPos()
    if (p?.y == null) throw new Error(tr('Position nicht lesbar'))
    if (p.y > 280) {
      const r = await calibrationService.retract()
      if (r?.data?.running) await untilStill(controlService.getKlipperPosition, () => alive.current)
    }
    return controlService.runOp({ op, rack, slot, printer: pid })
  }, tr('✓ Bewegung fertig')).then(r => { load(); return r })
  /* Schnelltest: Der leere Arm fährt alle Punkte ab und bleibt davor stehen. Jede Fahrt ist
     eine eigene Anfrage. Wird die Seite verlassen, fährt danach nichts mehr. `empty`: Der
     Server lehnt ab, wenn eine Platte am Greifer gebucht ist oder zuletzt von Hand gegriffen
     wurde. Eine mit den Tasten aufgenommene kennt er nicht. */
  const stopName = (s) => (s.key === 'move' ? tr('auf Höhe des Druckers')
    : s.slot === rackSlots(data, s.rack).magazine ? tr('Regal {0}, Magazin', s.rack) : tr('Regal {0}, Fach {1}', s.rack, s.slot))
  const quickTest = async () => {
    const stops = quickStops(data, pid)
    halt.current = false
    const done = await act(async () => {
      for (const [n, stop] of stops.entries()) {
        if (halt.current || !alive.current) break
        setTour({ n: n + 1, of: stops.length, stop, moving: true })
        const r = await calibrationService.goto({ ...stop, empty: true })
        if (r?.data?.running) await untilStill(controlService.getKlipperPosition, () => alive.current)
        if (!alive.current) return null
        setTour({ n: n + 1, of: stops.length, stop, moving: false })
        for (let t = 0; t < LOOK_MS && !halt.current && alive.current; t += 100) await new Promise(ok => setTimeout(ok, 100))
      }
      return null
    }, () => (halt.current ? tr('Schnelltest angehalten') : tr('✓ Schnelltest fertig. Stand der Greifer überall richtig davor, stimmen Regale und Höhen.')))
    if (alive.current) setTour(t => (halt.current || !done ? t && { ...t, moving: false, ended: true } : null))
  }

  const setUse = async (o, on) => {
    const r = await act(() => calibrationService.use({ ops: [o.op], on, printer: o.printer }), tr('✓ Gespeichert'))
    if (r) { saved(r); load() }
  }

  const goal = (compact) => (compact
    ? tr('Lege in jedes Regal eine leere Platte in Fach 1 (oben). Ziel: Der Greifer steckt ganz unter der Platte und berührt sie gerade eben von unten.')
    : tr('Ziel: Der Greifer steckt in Fach 1 (unten) so tief und so hoch, wie er die Platte greift.'))
  const body = {
    racks: () => (
      <div className="space-y-3">
        <p className="text-[13px] text-surface-400">
          {data.mixed
            ? tr('Die Regale sind verschieden gebaut. Bei jedem steht dabei, wie der Greifer stehen soll.')
            : goal(data.compact)}
        </p>
        <ol className="space-y-2">
          {real.map(r => (
            <Point key={r.nr} title={tr('Regal {0}, Fach {1}', r.nr, r.slot)} done={!!r.calibrated} estimated={r.estimated}
              value={fmt(r.pos)} active={open === `rack:${r.nr}`} onOpen={() => setOpen(o => (o === `rack:${r.nr}` ? '' : `rack:${r.nr}`))}
              text={`${data.mixed ? `${goal(r.compact)} ` : ''}${tr('Davor fahren, seitlich ausrichten, dann mit kleinen Schritten hinein und die Höhe einstellen.')}`}>
              {pointButtons({ key: 'rack', rack: r.nr, slot: r.slot }, {
                inside: !r.estimated,
                onDone: () => { const more = real.find(x => x.nr !== r.nr && !x.calibrated); setOpen(more ? `rack:${more.nr}` : 'pitch:0') },
              })}
            </Point>
          ))}
          {pitchGroups(data).map((g, n) => {
            const id = `pitch:${n}`, far = g.nr && farSlot(data, g.nr)
            return (
              <Point key={id} title={g.racks ? tr('Fachabstand Regal {0}', g.racks.join(', ')) : tr('Fachabstand')}
                value={tr('{0} mm von Fach zu Fach', g.pitch)} done={g.done} active={open === id}
                onOpen={() => setOpen(o => (o === id ? '' : id))}
                text={g.racks
                  ? tr('Dasselbe an einem weit entfernten Fach, nur die Höhe zählt. Gilt für Regal {0}.', g.racks.join(', '))
                  : tr('Dasselbe an einem weit entfernten Fach, nur die Höhe zählt. Daraus rechnet Printloom den genauen Abstand für alle Regale.')}>
                {!g.nr ? <p className="text-[13px] text-amber-300">{tr('Erst ein Regal einmessen.')}</p> : <>
                  <p className="text-sm text-surface-200">{tr('Regal {0}, Fach {1}', g.nr, far)}</p>
                  {pointButtons({ key: 'pitch', rack: g.nr, slot: far }, { onDone: () => setOpen('') })}
                </>}
              </Point>
            )
          })}
        </ol>
      </div>
    ),
    grab: () => flow('grab'),
    store: () => flow('store'),
    printer: () => pointList(PRINTER_POINTS, tr('Vorher: Drucker leer, Druckbett in der Wechselposition, Tür offen.')),
    door: () => pointList(DOOR_POINTS, tr('Vorher: Drucker im Leerlauf. Fürs Öffnen die Tür zu, fürs Schließen die Tür auf.')),
    test: () => (
      <div className="space-y-4">
        {data.check.errors.map((q, n) => <FixProblem key={`e${n}`} problem={q} onJump={jumpFor(q)} />)}
        {[...data.warnings, ...data.check.warnings].map((w, n) => (
          <p key={n} className="text-[13px] rounded border px-3 py-2 border-amber-700 bg-amber-950 text-amber-300">{trProblem(w)}</p>
        ))}
        <div className="space-y-2">
          <p className="section-label">{tr('Schnelltest ohne Greifen')}</p>
          <p className="text-[13px] text-surface-400">{tr('Der leere Arm fährt nacheinander vor das erste und letzte Fach jedes Regals und auf Höhe des Druckers. Er fährt nirgends hinein und greift nichts. Schau an jedem Halt, ob er richtig davor steht.')}</p>
          {tour && (
            <p className="text-base font-semibold text-surface-100" role="status">
              {tr('Halt {0} von {1}: {2}', tour.n, tour.of, stopName(tour.stop))}
              <span className="block text-[13px] font-normal text-surface-400">
                {tour.ended ? tr('Hier endete der Schnelltest.') : tour.moving ? tr('Der Arm fährt…') : tr('Steht er richtig davor?')}</span>
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            {busy && tour && !tour.ended ? (
              <button type="button" className="btn btn-danger min-h-[44px]" onClick={() => { halt.current = true }}>{tr('Nach dieser Fahrt anhalten')}</button>
            ) : (
              <HoldButton short disabled={busy} targetKey={`schnelltest:${pid}`} onConfirm={quickTest}
                hint={tr('Der Greifer muss leer sein. Der Arm fährt sofort los, Arbeitsbereich vorher prüfen.')}>{tr('▶ Schnelltest starten')}</HoldButton>
            )}
            {tour?.ended && tour.stop.rack && (
              <button type="button" className="btn btn-secondary min-h-[44px]" onClick={() => {
                setRack(tour.stop.rack); setSlot(tour.stop.slot); setTour(null); goStage('fine')
              }}>{tr('{0} nachstellen', stopName(tour.stop))}</button>
            )}
          </div>
        </div>
        <div className="space-y-2">
          <p className="section-label">{tr('Ganze Bewegung fahren')}</p>
          <p className="text-[13px] text-surface-400">{tr('Daneben stehen bleiben, der Notaus ist oben in der Kopfzeile. Die Farm-Buchhaltung ändert sich dabei nicht.')}</p>
          <SlotPicker data={data} rack={rack} slot={slot} onRack={setRack} onSlot={setSlot} busy={busy} tr={tr} />
          <div className="flex flex-wrap gap-2">
            {[['grab', tr('▶ Greifen testen')], ['store', tr('▶ Ablegen testen')]].map(([op, label]) => (
              <HoldButton key={op} short disabled={busy} targetKey={`${op}:${rack}:${slot}`} onConfirm={() => runOp(op)}
                hint={tr('Regal {0}, Fach {1}: Der Arm fährt die ganze Bewegung.', rack, slot)}>{label}</HoldButton>
            ))}
            {farmOps(data, pid).filter(o => o.printer).map(o => (
              <HoldButton key={o.op} short disabled={busy} targetKey={`${o.op}:${pid}`} onConfirm={() => runOp(o.op)}
                hint={tr('Der OTTOeject-Arm fährt sofort los. Arbeitsbereich vorher prüfen.')}>▶ {tr(o.title)}</HoldButton>
            ))}
          </div>
          {printerPicker}
        </div>
        <SequencePreview />
        <div>
          <p className="section-label">{tr('Was die Farm benutzt')}</p>
          <p className="text-[13px] text-surface-400 mb-1">{tr('Eingeschaltet fährt die Farm mit deinen eingemessenen Werten, ausgeschaltet mit den Makros auf der OTTOeject. Erst einschalten, wenn der Test sauber lief.')}</p>
          {compactRacks(data).length > 0 && <p className="text-[13px] text-surface-300 py-1">✓ {tr('Kompakt-Regal: Holen und Ablegen fährt immer mit den Werten von hier.')}</p>}
          {farmOps(data, pid).map(o => (
            <label key={o.op} className="flex items-center justify-between gap-3 min-h-[48px] border-b border-surface-700 last:border-0 cursor-pointer">
              <span className="text-sm text-surface-200">{tr(o.title)}</span>
              <Switch on={o.on} disabled={busy} label={tr(o.title)} onChange={v => setUse(o, v)} />
            </label>
          ))}
        </div>
        <div>
          <p className="section-label mb-2">{tr('Einrichtungs-Status')}</p>
          <SetupHealth />
        </div>
      </div>
    ),
    fine: () => {
      const r = data.racks.find(x => x.nr === rack) || data.racks[0]
      const trim = data.slot_trim[`${rack}-${slot}`] || { y: 0, z: 0 }
      const v = data.path?.values
      // Die Ablaufwerte gelten für alle Kompakt-Regale; geprüft werden sie an einem davon.
      const own = compactRacks(data)
      const pathRack = own.some(x => x.nr === rack) ? rack : own[0]?.nr ?? rack
      const at = (key, extra) => ({ key, rack, slot, printer: '', ...extra })
      const onPath = { rack: pathRack, slot: Math.min(slot, rackSlots(data, pathRack).slots) }
      const macros = farmOps(data, pid).filter(o => !o.on)
      const entry = (key, extra, axis) => {
        const d = draftFor(drafts, data, { ...at(key, extra), axis })
        return { delta: d?.delta ?? 0, conflict: !!d && states[drafts.indexOf(d)].state !== 'ok' }
      }
      const fineProps = (key, extra) => ({
        id: key, marked: jumped?.row === key,
        busy,
        draft: (axis) => {
          const own = entry(key, extra, axis)
          if (key !== 'rack' || axis === 'x') return own
          // Die Regalzeile zeigt das Messfach: Dessen eigene Abweichung gehört mit in die Vorschau.
          return { ...own, delta: own.delta + entry('slot', { slot: r.slot }, axis).delta }
        },
        onNudge: (axis, dir, label) => {
          const res = addTip(drafts, data, { ...at(key, extra), axis, delta: dir * fine, label })
          if (res.tooBig) { say(tr('Höchstens {0} mm je Wert auf einmal. Erst speichern.', MAX_DELTA), true); return }
          setDrafts(res.drafts); setMsg(null)
        },
      })
      return (
        <div className="space-y-4">
          <p className="text-[13px] text-surface-400">{tr('Tipps werden gesammelt und erst mit „Speichern“ übernommen, der Arm bewegt sich dabei nicht. Danach unter „Testen“ prüfen.')}</p>
          {classicNotice}
          {macros.length > 0 && (
            <p role="status" className="rounded border border-amber-700 bg-amber-950 px-3 py-2 text-[13px] text-amber-300">
              {tr('Hier fährt die Farm noch mit den Makros der OTTOeject: {0}. Die Werte von hier gelten dort erst nach dem Umschalten unter „Testen“.', macros.map(o => tr(o.title)).join(', '))}
            </p>
          )}
          <GlideTabs label={tr('Schrittweite in mm')} value={fine} onChange={setFine} options={FINE_MM.map(s => ({ id: s, label: `${s} mm` }))} />
          <SlotPicker data={data} rack={rack} slot={slot} onRack={setRack} onSlot={setSlot} busy={busy} tr={tr} />
          <div>
            <FineRow label={tr('Ganzes Regal {0}', rack)} {...fineProps('rack', { slot: 1 })}
              axes={[['x', 'X', r.pos.x], ['y', tr('Tiefe Y'), r.pos.y], ['z', tr('Höhe Z'), r.pos.z]]} />
            <FineRow label={tr('Nur Regal {0}, Fach {1}', rack, slot)} {...fineProps('slot')} note={tr('Abweichung nur für dieses eine Fach')}
              axes={[['y', tr('Tiefe Y'), trim.y, false, true], ['z', tr('Höhe Z'), trim.z, false, true]]} />
            <FineRow label={tr('Fachabstand')} {...fineProps('pitch', { slot: 1 })} note={data.pitch_mixed || data.mixed ? tr('gilt für Regal {0} und Regale mit demselben Abstand', rack) : tr('gilt für alle Regale')} axes={[['z', 'mm', r.pitch]]} />
          </div>
          {v && (
            <div>
              <p className="section-label">{tr('Ablauf, für alle Regale')}</p>
              <p className="text-[11px] text-surface-500">{tr('Höhen gerechnet von der aufliegenden Platte')}</p>
              <FineRow label={tr('Nehmen: darunter hinein')} {...fineProps('grab_in', onPath)} axes={[['z', 'Z', -v.grab_below, false, true]]} />
              <FineRow label={tr('Nehmen: herausziehen')} {...fineProps('grab_lift', onPath)} axes={[['z', 'Z', v.grab_out, false, true]]} />
              <FineRow label={tr('Ablegen: vorfahren, bis sie aufliegt')} value={data.path.entry === null ? null : undefined} {...fineProps('store_entry', onPath)}
                axes={[['y', tr('vor dem Fach'), data.path.entry, true], ['z', 'Z', v.store_high, false, true]]} />
              <FineRow label={tr('Ablegen: hineinschieben')} value={data.path.entry === null ? null : undefined} {...fineProps('store_level', onPath)} axes={[['z', 'Z', v.store_in, false, true]]} />
              <FineRow label={tr('Ablegen: wie weit hinein')} value={data.path.entry === null ? null : undefined} {...fineProps('store_push', onPath)} axes={[['y', tr('fehlt bis ganz drin'), v.store_back, true]]} />
              <FineRow label={tr('Ablegen: nach unten lösen')} value={data.path.entry === null ? null : undefined} {...fineProps('store_release', onPath)} axes={[['z', 'Z', -v.store_release, false, true]]} />
            </div>
          )}
          <div>
            <p className="section-label">{tr('Drucker')}</p>
            {printerPicker}
            {[...PRINTER_POINTS, ...(p?.enclosed && p?.door ? DOOR_POINTS : [])].map(pt => {
              const q = p?.points?.[pt.key]?.pos
              return q && <FineRow key={pt.key} label={tr(pt.title)} errorLabel={`${p.name}: ${tr(pt.title)}`} {...fineProps(pt.key, { printer: pid })}
                axes={['x', 'y', 'z'].map(a => [a, a.toUpperCase(), q[a]])} />
            })}
          </div>
        </div>
      )
    },
  }

  return (
    <div className="space-y-4">
      <nav aria-label={tr('Stufen der Kalibrierung')} className="flex flex-wrap gap-1.5">
        {stages.map((s, n) => (
          <button key={s.id} type="button" onClick={() => goStage(s.id)} disabled={busy} aria-current={s.id === cur.id ? 'step' : undefined}
            className={`min-h-[44px] px-3 rounded border text-sm flex items-center gap-2 ${s.id === cur.id ? 'bg-select text-ink border-edge font-semibold' : 'border-surface-700 text-surface-300'}`}>
            <span className="font-mono text-[12px] text-surface-500">{n + 1}</span>{tr(s.title)}
            {s.total > 0 && <span className={`font-mono text-[12px] ${s.done === s.total ? 'text-emerald-400' : 'text-surface-500'}`}>{s.done === s.total ? '✓' : `${s.done}/${s.total}`}</span>}
          </button>
        ))}
      </nav>

      <div className="sticky top-0 z-10 space-y-1">
        {msg?.problems ? (
          <div role="status" aria-live="polite" className="space-y-1 max-h-[45vh] overflow-y-auto">
            {msg.problems.map((q, n) => <FixProblem key={n} problem={q} onJump={jumpFor(q)} />)}
          </div>
        ) : (
        <div role="status" aria-live="polite" className={`rounded border px-3 py-2 text-[13px] min-h-[44px] flex items-center ${msg?.err ? 'border-red-700 bg-red-950 text-red-300' : msg ? 'border-emerald-700 bg-emerald-950 text-emerald-300' : 'border-surface-700 bg-surface-950 text-surface-500'}`}>
          {msg?.text || (busy ? tr('Arbeite …') : tr('Bereit. Beim Einmessen immer daneben stehen.'))}
        </div>
        )}
        <div className={`rounded border px-3 py-1 text-[13px] flex flex-wrap items-center gap-x-3 gap-y-1 ${dirty ? 'border-amber-700 bg-amber-950' : 'border-surface-700 bg-surface-950'}`}>
          <div role="status" className="flex-1 min-w-[12rem]">
            {dirty && (
              <p className="text-amber-300 font-semibold">{drafts.length === 1
                ? tr('1 Änderung nicht gespeichert – der Arm fährt noch die gespeicherten Werte')
                : tr('{0} Änderungen nicht gespeichert – der Arm fährt noch die gespeicherten Werte', drafts.length)}</p>
            )}
            {loadError}
            {/* 24-Stunden-Zeit, in jeder Sprache gleich lesbar */}
            {loadedAt && <p className="text-surface-500">{tr('Geladen {0}', loadedAt.toLocaleTimeString('de-DE'))}</p>}
          </div>
          {reload}
          {dirty && (
            <div className="flex flex-wrap gap-2">
              <HoldButton short disabled={busy || conflicted} targetKey="speichern" onConfirm={save} className="btn btn-primary btn-sm min-h-[44px]"
                hint={tr('Überschreibt die gespeicherten Werte. Der Arm bewegt sich dabei nicht.')}>{tr('Speichern')}</HoldButton>
              <HoldButton disabled={busy} targetKey="verwerfen" onConfirm={() => { setDrafts([]); setMsg(null) }}
                hint={tr('Die nicht gespeicherten Änderungen gehen verloren.')}>{tr('Verwerfen')}</HoldButton>
            </div>
          )}
          {dirty && (
            <ul className="basis-full max-h-32 overflow-y-auto divide-y divide-surface-700">
              {drafts.map((d, n) => {
                const { state } = states[n]
                const { was, now, next } = preview(drafts, data, d)
                return (
                  <li key={`${n}:${d.label}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-1">
                    <span className="flex-1 min-w-[10rem] text-surface-200">
                      {d.label}: <span className="font-mono">{now ?? '—'} → {next ?? '—'}</span>
                      {state === 'conflict' && <span className="block text-red-300">{tr('Inzwischen geändert: war {0}, jetzt {1}', was, now ?? '—')}</span>}
                      {state === 'dup' && <span className="block text-red-300">{tr('Zwei Änderungen meinen jetzt denselben Fachabstand. Eine verwerfen.')}</span>}
                    </span>
                    {state === 'conflict' && now != null && (
                      <button type="button" disabled={busy} className="btn btn-secondary btn-sm min-h-[44px]"
                        onClick={() => setDrafts(rebase(drafts, data, d))}>{tr('Behalten')}</button>
                    )}
                    {state !== 'ok' && (
                      <HoldButton disabled={busy} targetKey={`weg:${n}:${d.label}`} onConfirm={() => setDrafts(drafts.filter(o => o !== d))}
                        hint={tr('Die nicht gespeicherten Änderungen gehen verloren.')}>{tr('Verwerfen')}</HoldButton>
                    )}
                  </li>
                )
              })}
            </ul>
          )}
        </div>
      </div>

      {/* Über allen Stufen: Solange eine Platte am Greifer sein kann, lehnt der Server Fahrten überall ab. */}
      {(data.hand_plate || data.gripper_unclear) && !busy && (
        <div role="status" className="rounded border border-amber-700 bg-amber-950 px-3 py-2 flex flex-wrap items-center gap-3">
          <p className="flex-1 min-w-[14rem] text-[13px] text-amber-300">{tr('Am Greifer kann eine Platte hängen, dann sperrt Printloom Fahrten. Sieh nach: Ist er leer, hier bestätigen. Sonst erst ablegen oder abnehmen.')}</p>
          <HoldButton short className="btn btn-hold btn-sm min-h-[44px]" hint={tr('Nur bestätigen, wenn du nachgesehen hast: Im Greifer hängt nichts.')}
            onConfirm={() => act(() => calibrationService.gripperEmpty(), tr('✓ Gespeichert'))}>{tr('Greifer ist leer')}</HoldButton>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem] items-start">
        <section ref={panel} tabIndex={-1} className="card p-4 space-y-3 min-w-0" aria-label={tr(cur.title)}>
          <h2 className="font-display text-xl font-semibold text-ink">{tr(cur.title)}</h2>
          {body[cur.id]()}
          {after && (
            <div className="flex justify-end pt-2 border-t border-surface-700">
              <button type="button" disabled={busy} className="btn btn-secondary min-h-[44px]" onClick={() => goStage(after.id)}>{tr('Weiter: {0}', tr(after.title))}</button>
            </div>
          )}
        </section>
        <div className="lg:sticky lg:top-16">
          {cur.id !== 'fine' && (
            <JogPanel pos={pos} step={step} setStep={setStep} busy={busy} onJog={jog} onHome={home} onRetract={retract} onRead={() => readPos(true)} axes={jogAxes} tr={tr} />
          )}
        </div>
      </div>

      {showClassic && (
        <div className="card p-4 space-y-3">
          <button type="button" className="hit text-sm text-surface-400" aria-expanded={classic} onClick={() => setClassic(c => !c)}>
            {classic ? '▾' : '▸'} {tr('Klassisch: das frühere Einmessen')}
          </button>
          {classic && <>
            {data.path && (
              <div className="space-y-1">
                <GlideTabs label={tr('Ablauf am Kompakt-Regal')} value={data.path.on ? 'neu' : 'alt'} onChange={v => switchPath(v === 'neu')}
                  options={[{ id: 'neu', label: tr('Eingelernter Ablauf') }, { id: 'alt', label: tr('Klassischer Ablauf') }]} />
                <p className="text-[13px] text-surface-500">{tr('Beide bleiben gespeichert, du kannst jederzeit wechseln.')}</p>
              </div>
            )}
            {dirty && <p role="status" className="text-[13px] text-amber-300">{tr('Gesperrt, solange Änderungen aus „Feinjustieren“ nicht gespeichert sind.')}</p>}
            {/* sperrt alle Tasten darin, ohne angefangene Schritte zu verlieren */}
            <fieldset disabled={dirty} className={`space-y-3 min-w-0 ${dirty ? 'opacity-50' : ''}`}>
            {data.compact && !data.mixed && <CompactRackMeasure onMoved={() => loadRef.current()} />}
            {data.mixed && <p className="text-[13px] text-surface-400">{tr('Verschieden gebaute Regale misst du oben unter „Regale“ ein. Das frühere Einmessen kennt nur gleiche Regale.')}</p>}
            <FirstCalibration numRacks={data.racks.length} magazineSlot={data.magazine_slot} withRacks={!data.compact && !data.mixed} />
            </fieldset>
          </>}
          {setCurrentPage && (
            <button type="button" className="hit block text-sm text-blue-400" onClick={() => setCurrentPage('drucker')}>{tr('Alle Werte als Zahlen: Drucker & Regale →')}</button>
          )}
        </div>
      )}
    </div>
  )
}
