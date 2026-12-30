/* Regalzahl, Fächer, Fachhöhe und Magazin-Fach: dieselben Felder auf der Seite „Regal“ und im
   Setup-Assistenten. Speichern ist Sache der Umgebung. */
import React from 'react'
import { useLanguage } from '../services/i18n'

export default function RackSizeFields({ nr, spr, h, magSlot, limits, onNr, onSpr, onH, onMagSlot, children }) {
  const { tr } = useLanguage()
  const field = (label, value, onChange, min, max, how) => (
    <label className="space-y-1">
      <span className="text-[11px] text-surface-500">{label}</span>
      <input type="number" min={min} max={max} className="w-full text-sm" value={value} onChange={e => onChange(e.target.value)} />
      {how && <span className="block text-[11px] text-surface-600">{how}</span>}
    </label>
  )
  return (
    <>
      <div className="grid grid-cols-3 gap-3">
        {field(tr('Regale'), nr, onNr, 1, limits?.num_racks?.[1] ?? 10)}
        {field(tr('Fächer/Regal'), spr, onSpr, 1, limits?.slots_per_rack?.[1] ?? 20)}
        {field(tr('Fachhöhe (mm)'), h, onH, 10, limits?.slot_height_mm?.[1] ?? 500)}
      </div>
      <div className="grid grid-cols-2 gap-3">
        {children}
        {field(tr('Magazin-Fach (0 = keins)'), magSlot, onMagSlot, 0, 99, tr('Fach mit dem Stapel leerer Platten'))}
      </div>
    </>
  )
}
