/* Rechenteil der Gleit-Auswahl (GlideTabs.jsx, Design 06: M08 und M03). */

/** Weicher Anschlag: über den Rand hinaus höchstens `max` px nachgeben. */
export function rubber(x, min, max, give = 9) {
  const soft = (d) => give * (1 - 1 / (d / (give * 3) + 1))
  if (x < min) return min - soft(min - x)
  if (x > max) return max + soft(x - max)
  return x
}

/** Index des Segments, über dem die Mitte des Auswahlkörpers steht — nie ungültig. */
export function indexAt(center, segments) {
  if (!segments.length) return -1
  let best = 0
  segments.forEach((s, i) => {
    if (Math.abs(center - (s.left + s.width / 2)) < Math.abs(center - (segments[best].left + segments[best].width / 2))) best = i
  })
  return best
}

/** Pfeiltasten, Anfang, Ende → neuer Index oder null. */
export function keyIndex(key, i, n) {
  if (key === 'ArrowRight' || key === 'ArrowDown') return Math.min(n - 1, i + 1)
  if (key === 'ArrowLeft' || key === 'ArrowUp') return Math.max(0, i - 1)
  if (key === 'Home') return 0
  if (key === 'End') return n - 1
  return null
}
