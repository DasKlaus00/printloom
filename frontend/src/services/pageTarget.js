/* „Spring auf diese Seite und öffne dort jenen Abschnitt.“ Die Seiten werden erst beim ersten
   Besuch gebaut: Das Ziel wartet deshalb hier, bis die Seite es abholt. */
export const SECTION_EVENT = 'printloom:showSection'
let pending = null

export function askSection(section) {
  pending = section
  if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent(SECTION_EVENT))
}

export function takeSection() {
  const section = pending
  pending = null
  return section
}
