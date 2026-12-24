import React, { useCallback, useEffect, useRef, useState } from 'react'
import { registerChoice } from '../services/choice'
import Sheet from './Sheet'

/* Einmal in App gemountet. Zeigt die Entscheidungen von askChoice(): jede Möglichkeit
   als eigene Taste mit ausgeschriebenem Ergebnis. Schließen (×, Escape, daneben
   tippen) antwortet null. */
export default function ChoiceHost() {
  const [ask, setAsk] = useState(null)   // { opts, resolve, key } | null
  const open = useRef(null)
  const count = useRef(0)

  const answer = useCallback((id) => {
    const cur = open.current
    open.current = null
    setAsk(null)
    cur?.resolve(id)
  }, [])

  useEffect(() => registerChoice((opts) => new Promise(resolve => {
    open.current?.resolve(null)   // eine neue Frage schließt die alte ohne Wahl
    open.current = { opts, resolve, key: ++count.current }
    setAsk(open.current)
  })), [])

  if (!ask) return null
  const { title, message, options = [] } = ask.opts
  return (
    <Sheet key={ask.key} title={title} onClose={() => answer(null)}>
      {message && <p className="text-sm text-ink whitespace-pre-line mb-4">{message}</p>}
      <div className="flex flex-col gap-2">
        {options.map(o => (
          <button key={o.id} type="button" onClick={() => answer(o.id)}
            className="btn btn-ghost w-full flex-col !items-start !gap-0.5 py-2 text-left">
            <span className="font-semibold">{o.label}</span>
            {o.note && <span className="text-[13px] font-normal text-sub">{o.note}</span>}
          </button>
        ))}
      </div>
    </Sheet>
  )
}
