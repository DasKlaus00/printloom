/* Panel „Zu tun“: alles, was auf einen Menschen wartet (services/todo.js), je Zeile mit dem
   passenden Knopf. Knöpfe, die es schon gibt (Entnommen, Liegt drin), sind dieselben
   Komponenten; alles andere springt zur Stelle, an der es beantwortet wird. */
import React, { useEffect, useRef, useState } from 'react'
import { useLanguage } from '../../services/i18n'
import { trFarmText } from '../../services/faultHelp'
import { TakenControl } from '../Taken'
import PlateTarget from '../PlateTarget'
import Icon from '../Icon'

const BUTTON = 'btn btn-secondary btn-sm min-h-[44px] w-full'
export const JUMP_LABELS = {
  fault: 'Zur Meldung', recovery: 'Zum Hinweis', controls: 'Zur Steuerung',
  queue: 'Zur Warteschlange', rack: 'Zum Regal', maintenance: 'Zur Wartung',
}
const RANKS = ['Die Farm wartet', 'Bald', 'Sonst noch']

/* Sagt nur an, was neu dringend ist — nicht beim ersten Stand und nicht bei jedem Aktualisieren. */
function useAnnounce(todo, tr) {
  const known = useRef(null)
  const [text, setText] = useState('')
  const keys = todo.urgent.join('|')
  useEffect(() => {
    if (todo.loading) return
    const fresh = known.current && todo.items.filter(i => i.rank === 0 && !known.current.has(i.key))
    known.current = new Set(todo.urgent)
    if (fresh?.length) setText(tr('Neu zu tun: {0}', fresh.map(i => tr(i.head.title, ...i.head.args)).join(', ')))
    else if (!todo.urgent.length) setText('')
  }, [keys, todo.loading]) // eslint-disable-line react-hooks/exhaustive-deps
  return text
}

const TAKE = 'btn btn-hold btn-sm min-h-[44px] w-full'

function DoneItem({ row }) {
  return (
    <div className="space-y-1">
      {row.file && <p className="text-xs text-surface-400 break-words">{row.file}</p>}
      <TakenControl slot={row.slot} className={TAKE} />
    </div>
  )
}

/* Eine Zeile je Fach in der gesammelten Liste: Fach und Datei links, die Taste daneben. */
function GroupRow({ row, tr }) {
  return (
    <li className="flex items-center gap-2">
      <div className="flex-1 min-w-0">
        <p className="text-xs text-surface-200">{tr('Regal {0}, Fach {1}', ...row.slot.split('-'))}</p>
        {row.file && <p className="text-xs text-surface-400 break-words">{row.file}</p>}
      </div>
      <div className="w-32 shrink-0"><TakenControl slot={row.slot} className={TAKE} /></div>
    </li>
  )
}

function Row({ item, rack, tr, onJump }) {
  const say = (line) => (line.farm != null ? trFarmText(line.farm) : tr(line.title, ...line.args))
  return (
    <li className={`rounded border p-2 space-y-1.5 ${item.rank === 0 ? 'border-amber-700 bg-amber-950'
      : 'border-surface-700 bg-surface-900'}`}>
      <p className={`text-[13px] font-semibold break-words ${item.rank === 0 ? 'text-amber-200' : 'text-surface-100'}`}>
        {item.rank === 0 && <><Icon name="hand" />{' '}</>}{say(item.head)}
      </p>
      {item.lines.map((line, i) => <p key={i} className="text-xs text-surface-400 break-words">{say(line)}</p>)}
      {item.kind === 'done' && <DoneItem row={item.item} />}
      {/* Ab mehreren Drucken gesammelt, aber nie zugeklappt: Die Taste liegt offen da. */}
      {item.kind === 'done-group' && (
        <ul className="space-y-1.5">{item.items.map(row => <GroupRow key={row.slot} row={row} tr={tr} />)}</ul>
      )}
      {item.kind === 'plate' && <PlateTarget rackData={rack} />}
      {item.jump && (
        <button type="button" className={BUTTON} onClick={() => onJump(item.jump)}
          aria-label={`${tr(JUMP_LABELS[item.jump])}: ${say(item.head)}`}>
          {tr(JUMP_LABELS[item.jump])}
        </button>
      )}
    </li>
  )
}

export default function TodoList({ todo, onJump }) {
  const { tr } = useLanguage()
  const announce = useAnnounce(todo, tr)
  return (
    <section className="card p-2.5 panel-natural" aria-label={tr('Zu tun')}>
      <div className="flex items-center gap-2 mb-2">
        <h2 className="section-label mb-0">{tr('Zu tun')}</h2>
        {todo.count > 0 && <span className="badge badge-amber">{todo.count}</span>}
      </div>
      <p className="sr-only" role="status">{announce}</p>
      {todo.loading ? <p className="text-xs text-surface-400">{tr('Stand wird geladen …')}</p> : (
        <>
          {RANKS.map((title, rank) => {
            const items = todo.items.filter(i => i.rank === rank)
            return items.length > 0 && (
              <div key={title} className="mb-2">
                <p className="text-[11px] text-surface-400 mb-1">{tr(title)}</p>
                <ul className="space-y-1.5">
                  {items.map(item => <Row key={item.key} item={item} rack={todo.rack} tr={tr} onJump={onJump} />)}
                </ul>
              </div>
            )
          })}
          {/* „Nichts zu tun“ nur, wenn alles bekannt ist: Unbekannt ist nicht erledigt. */}
          {!todo.items.length && !todo.unknown.length && <p className="text-[13px] text-surface-400">{tr('Nichts zu tun')}</p>}
          {todo.unknown.map(u => <p key={u.title} className="text-xs text-amber-300">{tr(u.title, ...u.args)}</p>)}
        </>
      )}
    </section>
  )
}
