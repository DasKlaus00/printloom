/* Leiste schmal (Symbol über Text) oder breit (Symbol neben Text)?
   Unter 1280 px immer schmal, darüber breit, außer man wählt schmal. Kein Bereich
   verschwindet dabei: Symbol UND Text stehen in beiden Formen (Design 06). Gespeichert
   wird nur eine ausdrückliche Wahl. */
export const NAV_KEY = 'ottomat3d_nav_compact'
export const NAV_AUTO_MAX = 1279

export function navCompact(stored, width) {
  return width <= NAV_AUTO_MAX || stored === '1'
}
