/* Geladene AMS-Fächer aus dem Druckerstatus (aus pages/AutoFarm.jsx verschoben). */
export function slotsFromStatus(status) {
  const slots = []
  for (const unit of (status?.ams?.ams ?? [])) {
    const uid = +unit.id
    for (const tray of (unit.tray ?? [])) {
      // Loaded = has a material type; remain (-1 = unknown) does NOT mean empty.
      const type = tray.tray_type || tray.tray_sub_brands || ''
      if (!type) continue
      slots.push({
        gid:   uid * 4 + +tray.id,
        type,
        color: (tray.tray_color || '').replace('#', '').slice(0, 6),
      })
    }
  }
  return slots
}
