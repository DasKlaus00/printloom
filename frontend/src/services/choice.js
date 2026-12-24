/* Echte Entscheidungen mit zwei ausgeschriebenen Ergebnissen (statt „Ja/Nein“).
     const id = await askChoice({ title, message, options: [{ id, label, note? }] })
   id = gewählte Möglichkeit, null = ohne Wahl geschlossen. null darf beim Aufrufer
   nie etwas überschreiben. Kritische Aktionen gehören nicht hierher, sondern auf
   einen HoldButton. */

let _handler = null

/** Vom ChoiceHost aufgerufen; die Rückgabe meldet ihn wieder ab. */
export function registerChoice(fn) {
  _handler = fn
  return () => { if (_handler === fn) _handler = null }
}

export function askChoice(opts) {
  if (!_handler) {
    console.warn('askChoice ohne ChoiceHost — es wurde nichts gewählt:', opts?.title)
    return Promise.resolve(null)
  }
  return _handler(opts)
}
