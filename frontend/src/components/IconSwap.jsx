/* Symbolwechsel (Design 06, M02): Altes und neues Symbol liegen deckungsgleich und
   überblenden in 160 ms. Ein schneller Wechsel ersetzt den laufenden, am Ende steht
   genau ein scharfes Symbol. `id` benennt das Symbol, children zeigt es. */
import React, { useEffect, useRef, useState } from 'react'

export default function IconSwap({ id, children }) {
  const last = useRef({ id, node: children })
  const [old, setOld] = useState(null)
  useEffect(() => {
    if (last.current.id !== id) setOld(last.current)
    last.current = { id, node: children }
  }, [id, children])
  useEffect(() => {
    if (!old) return undefined
    const t = setTimeout(() => setOld(null), 170)
    return () => clearTimeout(t)
  }, [old])
  return (
    <span className="icon-swap" aria-hidden="true">
      {old && <span key={`o-${old.id}`} className="out">{old.node}</span>}
      <span key={`n-${id}`} className={old ? 'in' : ''}>{children}</span>
    </span>
  )
}
