// Printloom als App installieren (PWA).
//
// Chrome und Edge melden mit „beforeinstallprompt“, dass sie installieren können —
// früh und genau einmal. Darum wird schon beim Start zugehört (main.jsx) und das
// Angebot aufgehoben, bis jemand auf den Knopf tippt. Safari kennt das nicht: dort
// bleibt nur die Anleitung.

let offer = null
let installed = false
const listeners = new Set()
const changed = () => listeners.forEach(fn => fn())

export function initInstall(target = window) {
  target.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault()          // eigener Knopf statt Leiste des Browsers
    offer = e
    changed()
  })
  target.addEventListener('appinstalled', () => {
    offer = null
    installed = true
    changed()
  })
}

export function subscribeInstall(fn) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

export function isStandalone(win = window) {
  return ['standalone', 'fullscreen', 'minimal-ui', 'window-controls-overlay']
    .some(m => win.matchMedia?.(`(display-mode: ${m})`).matches)
    || win.navigator?.standalone === true
}

export function platformOf(nav = navigator) {
  const ua = nav.userAgent || ''
  // iPadOS gibt sich als Mac aus; nur der Touchscreen verrät es.
  if (/iPad|iPhone|iPod/.test(ua) || (nav.platform === 'MacIntel' && nav.maxTouchPoints > 1)) return 'ios'
  if (/Android/.test(ua)) return 'android'
  if (/Edg\/|Chrome\//.test(ua)) return 'chromium'
  if (/Safari\//.test(ua) && /Macintosh/.test(ua)) return 'safari'
  return 'other'
}

export function installState(win = window) {
  return {
    standalone: isStandalone(win),
    installed,
    canPrompt: !!offer,
    platform: platformOf(win.navigator),
    secure: win.isSecureContext !== false,
  }
}

/** Zeigt den Dialog des Browsers. Ein Angebot gilt nur einmal. */
export async function promptInstall() {
  const e = offer
  if (!e) return false
  offer = null
  try {
    await e.prompt()
    const choice = await e.userChoice
    return choice?.outcome === 'accepted'
  } finally { changed() }
}
