/* Texte der Rechtetabelle (KI-Zugriff). Welche Bereiche und Stufen es gibt, sagt der
   Server (backend/app/services/mcp_access.py, AREAS); hier steht nur, wie sie heißen.
   Angezeigt über tr(). */
export const AREA_TEXT = {
  status:  { title: 'Farm-Status', desc: 'Läuft, pausiert oder gestört, Greifer und Druckbett' },
  halt:    { title: 'Farm anhalten', desc: 'Pausieren, stoppen und Notaus auslösen' },
  start:   { title: 'Farm starten und fortsetzen', desc: 'Drucker und Arm bewegen sich. Die Sperren der Farm gelten weiter.' },
  print:   { title: 'Direkt drucken', desc: 'Sendet eine Datei sofort an den Drucker, ohne Warteschlange und Auswerfen. Ab Werk gesperrt. Das Druckbett muss leer sein.' },
  bed:     { title: 'KI darf das Druckbett freigeben', desc: 'Ab Werk gesperrt. Die KI bewegt Bett und Druckkopf, sieht mit der Kamera nach und bestätigt eine leere Platte. Braucht auch „Kamerabild“.' },
  queue:   { title: 'Warteschlange', desc: 'Lesen: Jobs und laufender Druck. Ändern: einreihen (braucht auch „Dateien und Ordner“), umsortieren, wiederholen, entfernen.' },
  files:   { title: 'Dateien und Ordner', desc: 'Lesen: Dateinamen, Platten, Druckzeit, Filament. Ändern: Ordner anlegen und Dateien verschieben. Löschen geht nie.' },
  upload:  { title: 'Dateien hochladen', desc: 'Neue Druckdateien in die Bibliothek legen' },
  printer: { title: 'Drucker', desc: 'Name, Modell, Temperaturen, laufender Druck, geladenes Filament' },
  camera:  { title: 'Kamerabild', desc: 'Einzelne Bilder der Druckerkamera' },
  rack:    { title: 'Regal', desc: 'Fächer mit den Namen der Teile, leere Platten' },
  history: { title: 'Historie', desc: 'Fertige und fehlgeschlagene Drucke mit Dateinamen' },
  log:     { title: 'Farm-Log', desc: 'Letzte Meldungen der Farm, auch zu Dateien, Drucker und Regal' },
}

export const LEVELS = [
  { id: 'none',  label: 'Gesperrt' },
  { id: 'read',  label: 'Lesen' },
  { id: 'write', label: 'Ändern' },
]

/** Was gerade wirklich gilt: Die Betriebsart „Nur lesen“ begrenzt jedes „Ändern“. */
export function effective(right, mode) {
  if (mode === 'off') return 'none'
  if (mode === 'read' && right.level === 'write') return right.levels.includes('read') ? 'read' : 'none'
  return right.level
}
