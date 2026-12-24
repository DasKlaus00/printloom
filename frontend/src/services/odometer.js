/* Zähler, bei dem nur geänderte Stellen rollen (Odometer.jsx, Design 06: M05).
   Verglichen wird von rechts, damit 9 → 10 die Einer rollt und nicht verrutscht. */
export function digits(prev, next) {
  const a = String(prev), b = String(next)
  const dir = Number(next) >= Number(prev) ? 'up' : 'down'
  return [...b].map((ch, i) => {
    const place = b.length - 1 - i
    const old = a[a.length - 1 - place]
    return { ch, place, roll: old === ch ? null : dir }
  })
}
