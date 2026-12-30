/* Regal, wie es dasteht: ein Block je Druck, gleiche Nachbarn als eine Gruppe. Beim
   Kompakt-Regal hat jedes Fach darin seine eigene Zeile, damit man es direkt antippt.
   Gestrichelt = kommt laut Vorhersage hierhin (Nummer aus der Warteschlange). Ein Tipp
   öffnet darunter, was man mit dem Fach tun kann. Ohne `onClear` (Dashboard) ist das
   Regal nur Anzeige. */
import React, { useEffect, useRef, useState } from 'react'
import HoldButton from './HoldButton'
import { TakenControl, TakenUndoList } from './Taken'
import PlateTarget from './PlateTarget'
import RackTest from './RackTest'
import Icon from './Icon'
import { useLanguage } from '../services/i18n'
import { rackBoard, slotRange, slotActions } from '../services/rackBoard'
import { whenFull } from '../services/startPreview'

const LOOK = {
  active: 'border-blue-700 bg-blue-950 text-blue-300',
  done:   'border-amber-800 bg-amber-950 text-amber-300',
  stuck:  'border-red-800 bg-red-950 text-red-300',
  locked: 'border-surface-600 bg-surface-800 text-surface-200',
  off:    'border-surface-700 bg-surface-900 text-surface-400',
  ghost:  'border-dashed border-edge bg-transparent text-surface-300',
  plate:  'border-emerald-800 bg-emerald-950 text-emerald-300',
  free:   'border-surface-700 bg-transparent text-surface-500',
}

function kindText(b, tr) {
  if (b.kind === 'active') return b.name || tr('Druckt')
  if (b.kind === 'done') return b.name || tr('Fertig')
  if (b.kind === 'stuck') return b.name || tr('belegt')
  if (b.kind === 'locked') return b.mm > 0 ? `${tr('Belegt')} · ${b.mm} mm` : tr('Belegt')
  if (b.kind === 'off') return tr('Gesperrt')
  if (b.kind === 'ghost') return b.no ? `#${b.no} ${b.name}` : b.name
  if (b.kind === 'plate') return b.slots.length > 1 ? tr('{0} leere Platten', b.slots.length) : tr('Leerplatte')
  return tr('Leer')
}

const STATE = { active: 'Druckt', done: 'Fertig', stuck: 'belegt', locked: 'Belegt',
                off: 'Gesperrt', ghost: 'Kommt voraussichtlich hierhin', plate: 'Leerplatte', free: 'Leer' }
const CONTENT = { empty: 'Leere Platten', prints: 'Drucke' }

const rangeText = (b) => { const [a, z] = slotRange(b); return a === z ? `${a}` : `${a}–${z}` }

const PLAIN = 'btn btn-secondary btn-sm min-h-[var(--hit)]'
const HOLD = 'btn btn-hold btn-sm min-h-[var(--hit)]'

function Magazine({ rack, onSave, tr }) {
  // key: ein neuer Bestand vom Server ersetzt den Feldinhalt, auch nach einer Ablehnung
  const [n, setN] = useState(0)
  if (!onSave) return (
    <p className={`flex items-center gap-2 rounded border px-2 min-h-[2rem] text-xs ${rack.magazine > 0
      ? 'border-emerald-800 bg-emerald-950 text-emerald-300' : 'border-red-800 bg-red-950 text-red-300'}`}>
      <Icon name="box" size={13} /><span className="flex-1 min-w-0 truncate">{tr('Magazin')}</span>
      <span className="font-mono">{rack.magazine}</span>
    </p>
  )
  return (
    <label className={`flex items-center gap-2 rounded border px-2 min-h-[var(--hit-sm)] text-xs ${
      rack.magazine > 0 ? 'border-emerald-800 bg-emerald-950 text-emerald-300' : 'border-red-800 bg-red-950 text-red-300'}`}
      title={tr('Magazin R{0} — Bestand nach dem Auffüllen hier setzen', rack.nr)}>
      <Icon name="box" size={13} />
      <span className="flex-1 min-w-0 truncate">{tr('Magazin')}</span>
      <input key={`${rack.magazine}-${n}`} type="number" min="0" inputMode="numeric" defaultValue={rack.magazine}
        aria-label={tr('Magazin R{0} — Bestand nach dem Auffüllen hier setzen', rack.nr)}
        onBlur={async e => { if (e.target.value !== String(rack.magazine)) { await onSave(rack.nr - 1, e.target.value); setN(x => x + 1) } }}
        onKeyDown={e => { if (e.key === 'Enter') e.target.blur() }}
        className="!w-14 h-8 text-sm font-mono text-center py-0 px-1" />
    </label>
  )
}

/* Ein Kompakt-Regal Fach für Fach. Der Rahmen umfasst die ganze Gruppe: Ein hoher Druck bleibt
   als ein Block erkennbar, sein Name steht in dem Fach, in dem die Platte liegt. */
function Rows({ block, rack, slots, sel, target, onPick, tr }) {
  return block.slots.map(k => {
    const nr = k.split('-')[1]
    const on = k === sel
    const off = block.kind === 'off' || block.offs.includes(k)
    const plate = block.plateSlots.includes(k) || (block.kind === 'ghost' && !!slots?.[k]?.empty_plate)
    const text = block.kind === 'plate' ? tr('Leerplatte')
      : block.kind === 'free' || (block.base && k !== block.base) ? '' : kindText(block, tr)
    const label = [`${tr('Regal {0}, Fach {1}', rack.nr, nr)}: ${tr(STATE[block.kind])}${block.name ? ` · ${block.name}` : ''}`,
      off && block.kind !== 'off' ? tr('Gesperrt') : null,
      plate ? tr('Leerplatte') : null,
      k === target ? tr('Leere Platte hier einlegen') : null].filter(Boolean).join(', ')
    return (
      <button key={k} type="button" aria-label={label} aria-pressed={on} title={text || undefined}
        onClick={() => onPick(on ? null : k)}
        className={`rack-row flex flex-1 items-center gap-2 px-2 text-left text-xs border-t border-surface-700/40 first:border-t-0 ${on ? 'ring-2 ring-inset ring-blue-500' : ''} ${k === target ? 'rack-target' : ''}`}>
        <span className="font-mono text-[11px] shrink-0 w-5">{nr}</span>
        <span className="flex-1 min-w-0 truncate">{text}</span>
        {block.kind === 'locked' && k === block.base && <Icon name="ban" size={12} />}
        {off && <Icon name="lock" size={12} />}
        {plate && <Icon name="box" size={12} />}
      </button>
    )
  })
}

/* Was man mit dem gewählten Fach tun kann. Gehört es zu einem Druck, gilt die Aktion dem Fach,
   in dem dessen Platte liegt. */
function Details({ block, rack, slots, picked, onClose, onClear, onLock, onPlate, onMeasure, tr }) {
  const key = block.base || picked
  const hasPlate = !!slots?.[key]?.empty_plate
  const can = slotActions(block.kind, rack, hasPlate)
  // Ein fertiger oder belegt geführter Druck wird „entnommen“; eine liegengebliebene
  // Reservierung nur geleert, in ihr lag nie eine Platte.
  const taken = block.kind === 'done' || slots?.[key]?.status === 'occupied'
  const [, nr] = key.split('-')
  // Das Feld steht unter dem Regal: ins Bild holen, sonst sieht man nach dem Antippen nichts.
  const box = useRef(null)
  useEffect(() => { box.current?.scrollIntoView?.({ block: 'nearest' }) }, [])
  const heraus = tr('Nur bestätigen, wenn die Platte wirklich heraus ist. Das Fach gilt danach als frei.')
  return (
    <div ref={box} className="mt-3 rounded border border-edge bg-surface-900 p-3 space-y-2" role="group"
      aria-label={tr('Regal {0}, Fach {1}', rack.nr, block.base ? rangeText(block) : nr)}>
      <div className="flex items-start gap-2">
        <div className="flex-1 min-w-0">
          <p className="text-sm font-semibold text-surface-100">{tr('Regal {0}, Fach {1}', rack.nr, block.base ? rangeText(block) : nr)}</p>
          <p className="text-xs text-surface-400 break-words">{tr(STATE[block.kind])}{block.name ? ` · ${block.no ? `#${block.no} ` : ''}${block.name}` : ''}{block.mm > 0 ? ` · ${block.mm} mm` : ''}</p>
        </div>
        <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>{tr('Schließen')}</button>
      </div>
        <div className="flex flex-wrap gap-2">
          {can.clear && (taken
            ? <TakenControl slot={key} className={HOLD} />
            : <HoldButton className={HOLD} targetKey={key} onConfirm={() => onClear(key)} hint={heraus}>{tr('Fach leeren')}</HoldButton>)}
          {can.unlock && (
            <HoldButton className={HOLD} targetKey={key} onConfirm={() => onLock(key, 'free')}
              hint={block.kind === 'off' ? tr('Die Farm darf hier danach wieder ablegen.') : heraus}>
              {block.kind === 'off' ? tr('Fach freigeben') : tr('Fach wieder freigeben')}
            </HoldButton>
          )}
          {can.plate && (
            <button type="button" className={PLAIN} onClick={() => onPlate(key)}
              title={block.kind === 'plate' ? undefined : tr('Hier liegt eine leere Platte — die Farm holt sie von hier und legt nichts darauf ab')}>
              {block.kind === 'plate' ? tr('Keine leere Platte mehr') : tr('Leere Platte liegt hier')}
            </button>
          )}
          {/* Von „Belegt" aus bestätigt der Mensch damit, dass das Fach leer ist: halten. */}
          {can.lock && (block.kind === 'locked'
            ? <HoldButton className={HOLD} targetKey={key} disabled={can.lockBlocked} onConfirm={() => onLock(key, 'off')}
                hint={tr('Nur bestätigen, wenn das Fach wirklich leer ist.')}>{tr('Nur sperren, Fach ist leer')}</HoldButton>
            : <button type="button" className={PLAIN} disabled={can.lockBlocked} onClick={() => onLock(key, 'off')}>{tr('Fach sperren')}</button>)}
          {can.occupy && (
            <button type="button" className={PLAIN} onClick={() => onLock(key, 'locked')}>{tr('Als belegt markieren')}</button>
          )}
          {block.offs.map(k => (
            <HoldButton key={k} className={HOLD} targetKey={k} onConfirm={() => onLock(k, 'free')}
              hint={tr('Die Farm darf hier danach wieder ablegen.')}>{tr('Fach {0} freigeben', k.split('-')[1])}</HoldButton>
          ))}
          {block.plateSlots.map(k => (
            <button key={k} type="button" className={PLAIN} onClick={() => onPlate(k)}>
              {tr('Fach {0}: Keine leere Platte mehr', k.split('-')[1])}
            </button>
          ))}
          {block.kind === 'active' && <p className="text-xs text-surface-400">{tr('Hierhin kommt der laufende Druck.')}</p>}
          {onMeasure && (
            <button type="button" className={PLAIN} onClick={() => onMeasure(rack.nr, +key.split('-')[1])}>{tr('Fach einmessen')}</button>
          )}
        </div>
      {/* Magazin-Regale tragen keine Leerplatten-Marken: Dort gäbe es nie etwas zu greifen. */}
      {rack.marks && <RackTest rack={rack.nr} slot={+key.split('-')[1]} />}
      {(can.lock || can.occupy) && (
        <div className="space-y-1 text-xs text-surface-400">
          {can.lock && (can.lockBlocked
            ? <p>{tr('Sperren geht erst, wenn die leere Platte herausgenommen ist.')}</p>
            : <p>{tr('Sperren: Das Fach muss leer sein, die anderen Fächer laufen weiter.')}</p>)}
          {can.occupy && <p>{tr('Als belegt markieren: Hier liegt etwas.')}</p>}
        </div>
      )}
    </div>
  )
}

export default function RackBoard({ rackData, jobs, forecast, running, numbers, onClear, onLock, onPlate, onMagazine, onMeasure }) {
  const { tr } = useLanguage()
  const [sel, setSel] = useState(null)          // Fach-ID, nicht der Block: Blöcke wechseln mit jedem Druck
  const racks = rackBoard(rackData, { jobs, forecast, running, numbers })
  const rack = racks.find(r => r.blocks.some(b => b.slots.includes(sel)))
  const block = rack?.blocks.find(b => b.slots.includes(sel))
  const readOnly = !onClear
  const target = rackData?.plates_open ? rackData.plate_target : null
  // Zeilen je Fach nur dort, wo man sie antippt; die Anzeige fasst zusammen.
  const perSlot = (r) => r.compact && !readOnly
  if (!racks.length) return <p className="text-xs text-surface-500 py-3 text-center">{tr('Kein Regal konfiguriert')}</p>

  return (
    <>
      <PlateTarget rackData={rackData} readOnly={readOnly} />
      {/* Schmal: Regale nebeneinander wischen statt Namen auf drei Zeichen kürzen */}
      <div className={`rack-box overflow-x-auto -mx-1 px-1 ${racks.some(perSlot) ? 'rack-scroll' : ''}`}>
        <div className="rack-grid grid gap-3 items-stretch" style={{ gridTemplateColumns: `repeat(${racks.length}, minmax(var(--rack-col, 7.5rem), 1fr))` }}>
          {racks.map(r => (
            <section key={r.nr} className="flex flex-col gap-1 min-w-0" aria-label={tr('Regal {0}', r.nr)}>
              <header className="min-h-[2.5rem] sticky top-0 z-10 bg-surface-800">
                <h3 className="text-sm font-semibold text-surface-200">{tr('Regal {0}', r.nr)}</h3>
                <p className="text-[11px] text-surface-400 truncate">
                  {[r.compact ? tr('Kompakt') : null, CONTENT[r.content] ? tr(CONTENT[r.content]) : null].filter(Boolean).join(' · ')}
                </p>
              </header>
              {r.magazine != null && <Magazine rack={r} onSave={onMagazine} tr={tr} />}
              {r.blocks.map(b => {
                const text = kindText(b, tr), on = b.slots.includes(sel)
                const Tag = readOnly ? 'div' : 'button'
                const label = `${tr('Regal {0}, Fach {1}', r.nr, rangeText(b))}: ${tr(STATE[b.kind])}${b.name ? ` · ${text}` : ''}`
                if (perSlot(r)) return (
                  <div key={b.id} role="group" aria-label={label} style={{ flexGrow: b.slots.length * r.slotMm }}
                    className={`flex flex-col rounded border ${LOOK[b.kind]}`}>
                    <Rows block={b} rack={r} slots={rackData.slots} sel={sel} target={target} onPick={setSel} tr={tr} />
                    {b.kind === 'done' && <div className="p-1"><TakenControl slot={b.base} /></div>}
                  </div>
                )
                const tile = (
                  <Tag key={b.id} title={text} aria-label={label} style={{ flexGrow: b.slots.length * r.slotMm }}
                    {...(readOnly ? { role: 'group' }
                      : { type: 'button', 'aria-pressed': on, onClick: () => setSel(on ? null : b.slots[0]) })}
                    className={`flex items-center gap-2 rounded border px-2 text-left text-xs ${readOnly ? 'min-h-[1.75rem]' : 'min-h-[var(--hit-sm)]'} ${LOOK[b.kind]} ${on ? 'ring-2 ring-blue-500' : ''} ${b.slots.includes(target) ? 'rack-target' : ''}`}>
                    <span className="font-mono text-[11px] shrink-0">{rangeText(b)}</span>
                    <span className="flex-1 min-w-0 truncate">{b.kind === 'free' ? '' : text}</span>
                    {b.kind === 'locked' && <Icon name="ban" size={12} />}
                    {(b.kind === 'off' || b.offs.length > 0) && <Icon name="lock" size={12} />}
                    {b.plateSlots.length > 0 && <Icon name="box" size={12} />}
                    {b.kind === 'ghost' && b.plate && <Icon name="box" size={12} />}
                  </Tag>
                )
                if (readOnly || b.kind !== 'done') return tile
                return (
                  <div key={b.id} className="flex flex-col gap-0.5" style={{ flexGrow: b.slots.length * r.slotMm }}>
                    {tile}
                    <TakenControl slot={b.base} />
                  </div>
                )
              })}
            </section>
          ))}
        </div>
      </div>
      {block && <Details key={sel} block={block} rack={rack} slots={rackData.slots} picked={sel} onClose={() => setSel(null)}
        onClear={onClear} onLock={onLock} onPlate={onPlate} onMeasure={onMeasure} tr={tr} />}
      {!readOnly && <TakenUndoList />}
      {forecast?.no_slot > 0 && (
        <p className="mt-2 px-2 py-1.5 rounded bg-amber-950 border border-amber-800 text-xs text-amber-300">
          {tr('Für {0} Aufträge ist noch kein Fach frei.', forecast.no_slot)} {tr(whenFull(forecast))}
        </p>
      )}
      {forecast?.missing_plates > 0 && (
        <p className="mt-2 px-2 py-1.5 rounded bg-amber-950 border border-amber-800 text-xs text-amber-300">
          {tr('Für die Warteschlange fehlen {0} leere Platten. Die Farm hält an, wenn keine mehr da ist.', forecast.missing_plates)}
        </p>
      )}
      {racks.some(r => r.blocks.some(b => b.kind === 'ghost')) && (
        <p className="mt-2 text-xs text-surface-400">{tr('Gestrichelt: Hierhin kommen die nächsten Drucke voraussichtlich.')}</p>
      )}
    </>
  )
}
