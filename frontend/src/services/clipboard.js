/* Text in die Zwischenablage. navigator.clipboard gibt es nur über https oder localhost;
   Printloom läuft im Heimnetz meist über http://<IP>. Dort hilft nur der alte Weg über
   ein markiertes Textfeld und execCommand('copy'). */
function copyViaField(text) {
  const before = document.activeElement
  const field = document.createElement('textarea')
  field.value = text
  field.readOnly = true // sonst öffnet das Handy die Tastatur
  // Im Bild und mit 16 px: sonst springt die Seite oder iOS zoomt hinein.
  field.style.cssText = 'position:fixed;top:0;left:0;opacity:0;font-size:16px'
  document.body.appendChild(field)
  try {
    field.focus({ preventScroll: true })
    field.select()
    field.setSelectionRange(0, text.length) // iOS markiert mit select() allein nichts
    return document.execCommand('copy')
  } catch {
    return false
  } finally {
    field.remove()
    before?.focus?.({ preventScroll: true })
  }
}

/** true, wenn der Text wirklich kopiert wurde. Direkt aus dem Klick heraus aufrufen. */
export async function copyText(text) {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch { /* vom Browser verweigert: unten der alte Weg */ }
  }
  return copyViaField(text)
}
