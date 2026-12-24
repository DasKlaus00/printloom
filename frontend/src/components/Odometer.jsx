/* Trefferzahl/Zähler (Design 06, M05): Nur geänderte Stellen rollen, die Endzahl gilt
   sofort. Nur für Mengen, die man vergleicht — nie für Uhrzeiten, IDs oder Fehlercodes. */
import React, { useEffect, useRef } from 'react'
import { digits } from '../services/odometer'

export default function Odometer({ value }) {
  const prev = useRef(value)
  const parts = digits(prev.current, value)
  useEffect(() => { prev.current = value }, [value])
  if (!Number.isFinite(value)) return <>{value}</>
  return (
    <span className="odo">
      <span className="sr-only">{value}</span>
      {parts.map(p => (
        <span key={p.place} aria-hidden="true">
          <span key={p.ch} className={p.roll ? `roll-${p.roll}` : ''}>{p.ch}</span>
        </span>
      ))}
    </span>
  )
}
