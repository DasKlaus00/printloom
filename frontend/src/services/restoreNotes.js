/* Was nach dem Einspielen einer Sicherung noch zu tun ist, als Text. Eine Stelle für das
   Backup aus einer Datei (System) und die tägliche Sicherung (Nightly). */
import { tr } from './i18n'

export function restoreNotes(data) {
  const unmapped = data?.unmapped_printers || []
  // Hinweise des Servers (z. B. „Regal neu angelegt", übersprungene Schritte).
  const notes = data?.notes || []
  // Zugangsdaten, deren Adresse die Sicherung geändert hat, ohne sie mitzubringen, verwirft
  // der Server (sonst gingen sie an den neuen Rechner).
  const dropped = Object.entries(data?.secrets_dropped || {}).map(([dev, keys]) => `${dev}: ${keys.join(', ')}`)
  return [
    unmapped.length && tr('Ohne passendes Gerät (Positionen im Drucker-Tab zuordnen): {0}.', unmapped.join(', ')),
    notes.length && `${notes.join(' · ')}.`,
    dropped.length && tr('Zugangsdaten verworfen, weil sich die Adresse geändert hat (neu eingeben): {0}.', dropped.join('; ')),
  ].filter(Boolean)
}

/* Versteckt geöffnete Seiten halten noch ihre alte Kopie und schrieben sie beim nächsten
   Speichern über die eingespielte. Darum neu laden, mit Zeit zum Lesen. */
export const reloadAfterRestore = (notes) => setTimeout(() => window.location.reload(), notes.length ? 9000 : 2500)
