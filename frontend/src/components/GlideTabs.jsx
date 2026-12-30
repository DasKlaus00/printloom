/* Einzelauswahl aus wenigen Möglichkeiten (Design 06, M08): Ein Auswahlkörper gleitet
   zwischen den Segmenten. Tippen, Ziehen und Pfeiltasten führen zum selben Wert; erst
   wenn das Ziel feststeht, kommt onChange — genau einmal. Senkrechtes Scrollen
   schaltet nie um. Rechenteil: services/glide.js.
   options: [{ id, label, title?, content? }] */
import React, { useCallback, useLayoutEffect, useRef, useState } from 'react'
import { rubber, indexAt, keyIndex } from '../services/glide'

export default function GlideTabs({ options, value, onChange, label, className = '' }) {
  const box = useRef(null)
  const drag = useRef(null)
  const [body, setBody] = useState(null)       // { left, width, stretch }
  const [dragging, setDragging] = useState(false)
  const index = options.findIndex(o => o.id === value)

  const segments = () => [...box.current.querySelectorAll(':scope > button')]
    .map(b => ({ left: b.offsetLeft, width: b.offsetWidth }))
  const settle = useCallback(() => {
    if (!box.current) return
    const s = segments()[index]
    setBody(s ? { ...s, stretch: 1 } : null)
    // Rollende Leiste: Der gewählte Reiter bleibt zu sehen (nur seitlich, die Seite steht still).
    const el = box.current
    if (s && el.scrollWidth > el.clientWidth) {
      el.scrollLeft = Math.max(s.left + s.width - el.clientWidth, Math.min(el.scrollLeft, s.left))
    }
  }, [index])
  useLayoutEffect(() => {
    settle()
    if (typeof ResizeObserver === 'undefined' || !box.current) return undefined
    const ro = new ResizeObserver(settle)
    ro.observe(box.current)
    return () => ro.disconnect()
  }, [settle, options.length])

  const choose = (i) => { const o = options[i]; if (o && o.id !== value) onChange?.(o.id) }

  const down = (e) => {
    if (e.button > 0 || index < 0) return
    drag.current = { id: e.pointerId, x: e.clientX, y: e.clientY, from: segments()[index], active: false }
  }
  const move = (e) => {
    const d = drag.current
    if (!d || d.id !== e.pointerId) return
    const dx = e.clientX - d.x
    if (!d.active) {
      if (Math.abs(e.clientY - d.y) > Math.abs(dx) + 4) { drag.current = null; return }   // senkrecht → Seite scrollt
      if (Math.abs(dx) < 6) return
      d.active = true; setDragging(true)
      try { box.current.setPointerCapture(e.pointerId) } catch { /* Zeiger schon weg */ }
    }
    const last = segments().at(-1)
    const left = rubber(d.from.left + dx, 0, last.left + last.width - d.from.width)
    const stretch = Math.min(1.21, 1 + Math.abs(e.movementX || 0) / 60)
    d.left = left
    setBody({ left, width: d.from.width, stretch })
  }
  const end = (ok) => () => {
    const d = drag.current
    drag.current = null
    if (!d?.active) return
    d.done = true
    setDragging(false)
    const i = ok ? indexAt(d.left + d.from.width / 2, segments()) : index
    if (i !== index) choose(i); else settle()
    swallow.current = true
    setTimeout(() => { swallow.current = false }, 0)
  }
  const swallow = useRef(false)     // Klick nach dem Ziehen zählt nicht zusätzlich

  return (
    <div ref={box} role="radiogroup" aria-label={label}
      className={`segmented glide ${dragging ? 'dragging' : ''} ${className}`}
      onPointerDown={down} onPointerMove={move} onPointerUp={end(true)} onPointerCancel={end(false)}
      onKeyDown={e => {
        const i = keyIndex(e.key, index, options.length)
        if (i == null) return
        e.preventDefault()
        choose(i)
        box.current.querySelectorAll(':scope > button')[i]?.focus()
      }}>
      {body && <span className="glide-body" aria-hidden="true"
        style={{ width: body.width, transform: `translateX(${body.left}px) scaleX(${body.stretch})` }} />}
      {options.map((o, i) => (
        <button key={o.id} type="button" role="radio" aria-checked={i === index} title={o.title}
          aria-label={o.content ? (o.title || o.label) : undefined}
          tabIndex={i === index || (index < 0 && i === 0) ? 0 : -1}
          className={i === index ? 'active' : ''}
          onClick={() => { if (!swallow.current) choose(i) }}>
          {o.content ?? o.label}
        </button>
      ))}
    </div>
  )
}
