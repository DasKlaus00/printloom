/* Fach-Abstand aus zwei gemessenen Höhen (Einmessen, Station „Magazin“).
   z(mag) = firstZ + (mag−1)·(slot_gap + extra). Ergibt sich nichts Positives, ist die
   Messung unbrauchbar → null. Bis v1.1.93 blieb dann der alte Wert stehen, und die
   Station galt trotzdem als erledigt. */
export function magazineGap(z, firstZ, mag, extra) {
  const gap = Math.round(((Number(z) - Number(firstZ)) / Math.max(1, mag - 1) - extra) * 100) / 100
  return gap > 0 ? gap : null
}

/* „Übernommen“ erst, wenn das Übernehmen wirklich durch ist (auch ein Speichern). */
export async function runApply(onApply, pos) {
  try {
    await onApply?.(pos)
    return { ok: true }
  } catch (error) {
    return { ok: false, error }
  }
}
