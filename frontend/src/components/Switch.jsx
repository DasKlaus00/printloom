/* Schalter mit genau zwei Zuständen (Design 06, M06). Bahn 52 × 30, Trefferfläche 44 px.
   `label` ist der stabile Name — er ändert sich nicht mit dem Zustand. */
import React, { useEffect, useRef, useState } from 'react'

export default function Switch({ on, onChange, disabled = false, label, ...rest }) {
  const [squash, setSquash] = useState('')
  const before = useRef(!!on)
  useEffect(() => {
    if (before.current !== !!on) { before.current = !!on; setSquash(on ? 'squash-on' : 'squash-off') }
  }, [on])
  return (
    <button type="button" role="switch" aria-checked={!!on} aria-label={label} disabled={disabled}
      className={`switch ${squash}`} onAnimationEnd={() => setSquash('')} onClick={() => onChange?.(!on)} {...rest}>
      <span />
    </button>
  )
}
