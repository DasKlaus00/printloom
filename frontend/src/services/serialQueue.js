/* Speichern nacheinander (seit v1.1.94).
   Zwei gleichzeitige PUT tragen dieselbe Revision; der zweite bekam 409 gegen die
   EIGENE Änderung, und die Seite verwarf sie als „woanders geändert“. Hier startet
   eine Aufgabe erst, wenn die vorige fertig ist, und liest dann die neue Revision.
   `clear()` verwirft Wartende: Nach einem fremden Stand darf keine alte Kopie mit
   frischer Revision hinterhergeschrieben werden. */
export function createSerialQueue() {
  let tail = Promise.resolve()
  let epoch = 0
  const noop = () => {}
  return {
    run(task) {
      const mine = epoch
      const result = tail.then(() => (mine === epoch ? task() : undefined))
      tail = result.then(noop, noop)   // Fehler behandelt der Aufrufer über `result`
      return result
    },
    clear() { epoch += 1 },
  }
}
