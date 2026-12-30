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

/* Dasselbe für die Seite „Regal“ (Reiter) und die Kalibrierung (Stufe, Regal, Fach). Eigene
   Fächer: Der Drucker-Tab hört auf die Abschnitte und nähme sie sonst weg. */
function channel(event) {
  let waiting = null
  return {
    event,
    ask(value) {
      waiting = value
      if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent(event))
    },
    take() {
      const value = waiting
      waiting = null
      return value
    },
  }
}
const rackTab = channel('printloom:showRackTab')
const calibration = channel('printloom:showCalibration')
export const RACK_TAB_EVENT = rackTab.event
export const askRackTab = rackTab.ask
export const takeRackTab = rackTab.take
export const CALIBRATION_EVENT = calibration.event
export const askCalibration = calibration.ask
export const takeCalibration = calibration.take
