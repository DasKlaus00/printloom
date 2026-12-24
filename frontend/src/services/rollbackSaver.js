import { createSerialQueue } from './serialQueue'

/* Sofort anzeigen, aber bei abgelehntem Speichern auf den letzten GESPEICHERTEN Stand
   zurück (seit v1.1.94). Vorher blieb die Anzeige stehen, obwohl der Server noch die
   alte Zuordnung hatte. */
export function createRollbackSaver({ send, show, fail }) {
  const queue = createSerialQueue()
  let saved
  return {
    load(value) { saved = value },
    save(value) {
      show(value)
      return queue.run(async () => {
        try {
          await send(value)
          saved = value
        } catch (e) {
          queue.clear()
          show(saved)
          fail(e)
        }
      })
    },
  }
}
