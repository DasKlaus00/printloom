import { systemService } from './api'
import { PACKS, SOURCE, FALLBACK, STANDARD, normalizeCode, packOf } from './lang/catalog'

/* ── Sprachen ─────────────────────────────────────────────────────────────
   Ausgeliefert (seit v1.1.91, services/lang/catalog.js): Deutsch (Quelltext), Englisch
   (EN_STRINGS unten, im Start-Bundle — es ist auch der Rückfall) und weitere Pakete
   als eigene Chunks (zh-cn.js). Dazu eigene Pakete (Datei-Import, Online-Bibliothek),
   im localStorage zwischengespeichert, damit tr() synchron bleibt.
   Die Wahl gilt für die ganze Installation (Server), localStorage ist nur der Cache
   für den synchronen Zugriff; initLanguage() gleicht beim Start ab. */
const PACKS_KEY  = 'ottomat3d_langpacks'
const LANG_KEY   = 'ottomat3d_lang'
const ACTIVE_KEY = 'printloom_lang_active'

const readStore = (key) => { try { return localStorage.getItem(key) } catch { return null } }
const writeStore = (key, value) => {
  try { localStorage.setItem(key, value) } catch (e) { console.warn('localStorage:', e?.message || e) }
}

let dynamicPacks = (() => {
  try { return JSON.parse(readStore(PACKS_KEY) || '{}') || {} } catch { return {} }
})()
let packDict = null            // Wörterbuch des ausgelieferten Pakets der aktuellen Sprache

// English overrides keyed by the exact German source string (see tr() below).
// Jeder tr()-Text braucht hier einen Eintrag (i18n.test.js); er ist zugleich der
// Rückfall für jedes andere Paket.
const EN_STRINGS = {
  "ARM NICHT ANGEHALTEN — Klipper hat den Notaus nicht bestätigt. Strom des OTTOeject trennen!": "ARM NOT STOPPED — Klipper did not confirm the emergency stop. Cut power to the OTTOeject!",
  "Notaus: Arm angehalten, Abläufe gestoppt, Drucker pausiert": "Emergency stop: arm halted, routines stopped, printers paused",
  "Notaus: kein OTTOeject eingerichtet — Abläufe gestoppt, Drucker pausiert": "Emergency stop: no OTTOeject configured — routines stopped, printers paused",
  "Notaus konnte nicht gesendet werden ({0}). Strom des OTTOeject trennen!": "Emergency stop could not be sent ({0}). Cut power to the OTTOeject!",
  "Freigeben": "Release",
  "Betrieb freigegeben": "Operation released",
  "Auf Abkühlung warten": "Wait for cool-down",
  "Wartet, bis die Druckplatte abgekühlt ist. Der Magnet-Greifer hält eine warme Platte nicht — der Arm führe los, die Platte bliebe im Drucker liegen und er käme leer zurück, ohne dass es auffällt. Gehört VOR den Auswurf.": "Waits until the build plate has cooled down. The magnet gripper does not hold a warm plate — the arm would set off, the plate would stay in the printer and it would come back empty without anyone noticing. Belongs BEFORE the ejection.",
  "Zieltemperatur (°C)": "Target temperature (°C)",
  "Zeitlimit (s)": "Time limit (s)",
  "Leer = Vorgabe (30 °C / 30 min). Läuft das Zeitlimit ab, geht es TROTZDEM weiter — ein Zyklus, der ewig steht, wäre schlimmer. Im Verlauf steht dann, mit welcher Temperatur.": "Empty = default (30 °C / 30 min). If the time limit runs out it continues ANYWAY — a cycle stuck forever would be worse. The log then says at what temperature.",
  "Magnet-Greifer verbaut, aber vor dem Auswerfen wird nicht abgekühlt. Die Magnete halten eine warme Druckplatte nicht — der Arm fährt los, die Platte bleibt im Drucker liegen und er kommt leer zurück, ohne dass es auffällt. Bitte „Auf Abkühlung warten\" vor den Auswurf setzen.": "Magnet gripper installed, but there is no cooling step before the ejection. The magnets do not hold a warm build plate — the arm sets off, the plate stays in the printer and it comes back empty without anyone noticing. Please put „Auf Abkühlung warten“ before the ejection.",
  "Vor dem Auswerfen abkühlen lassen": "Let it cool down before ejecting",
  "Zieltemperatur": "Target temperature",
  "°C": "°C",
  "Zeitlimit": "Time limit",
  "Anheben Magazin (mm)": "Lift at magazine (mm)",
  "kleiner — die Achse endet darüber": "smaller — the axis ends above it",
  "Y-Vorposition Magazin (mm)": "Y pre-position at magazine (mm)",
  "Abstand vor dem Magazin": "distance in front of the magazine",
  "Die Startwerte stammen aus Messungen: Lagerfach (Regal 3 Fach 1, Höhe 15 mm) Greifen Y280 → Z15 → Y300 → Y342 → Z30 → Y25, Ablegen X/Z zusammen → Y300 → Y340 → Z10 → Y300. Magazin (Höhe 345 mm) X/Y/Z in einem Zug → Y328 → Z350 → Y25 — dort wird nur wenig angehoben, weil die Achse dicht darüber endet, und die Höhe bleibt fest, egal wie voll das Magazin ist. Am Drucker fährt der Magnet eigene Wege — auch dort ohne Andruck. Weicht dein Aufbau ab, sind das die Stellschrauben.": "The starting values come from measurements: storage slot (rack 3 slot 1, height 15 mm) grab Y280 → Z15 → Y300 → Y342 → Z30 → Y25, store X/Z together → Y300 → Y340 → Z10 → Y300. Magazine (height 345 mm) X/Y/Z in one move → Y328 → Z350 → Y25 — only a small lift there, because the axis ends just above it, and the height stays fixed no matter how full the magazine is. At the printer the magnet takes its own paths — without clamping there too. If your setup differs, these are the adjustment screws.",
  "{0} Platte(n) werden aus den Magazinen geholt, jede einzeln auf den Drucker gelegt, wieder heruntergenommen und dann in ein freies Fach gelegt — geschätzt {1}. Das Bett fährt vorher auf Z200; im Drucker darf nichts liegen. Danach sind die Magazine LEER und die Platten liegen verstreut; zurückräumen ist Handarbeit. Der Arm fährt durchgehend: steht jemand in der Anlage oder liegt etwas im Weg, jetzt nicht starten.": "{0} plate(s) are taken from the magazines, each one placed on the printer, taken off again and then put into a free slot — estimated {1}. The bed moves to Z200 first; nothing may be left in the printer. Afterwards the magazines are EMPTY and the plates are scattered; putting them back is manual work. The arm keeps moving: if someone is inside the setup or something is in the way, do not start now.",
  "{0} Platte(n) über den Drucker verteilen · geschätzt {1}": "distribute {0} plate(s) via the printer · estimated {1}",
  "Drucker einbeziehen": "Include the printer",
  "Jede Platte macht unterwegs den Umweg über den Drucker: auflegen, wieder herunternehmen, dann erst ins Fach. Damit hängen auch Anfahrt, Bett-Höhe, Auswerfen und Einlegen mit im Dauerlauf — der reine Regal-Lauf lässt genau das aus.": "On the way, every plate takes the detour via the printer: put it on, take it off again, and only then into the slot. That puts the approach, bed height, ejecting and loading into the endurance run as well — the plain rack run leaves exactly that out.",
  "⚠ Das Bett fährt einmal zu Beginn auf Z200 und bleibt dort. Im Drucker darf nichts liegen, und er darf nicht drucken.": "⚠ The bed moves to Z200 once at the start and stays there. Nothing may be left in the printer, and it must not be printing.",
  "Die Tür geht einmal auf und am Ende wieder zu — nicht bei jeder Platte.": "The door opens once and closes again at the end — not for every plate.",
  // ── Bibliothek (eigener Tab) ──
  'Sprachpakete, Drucker-Profile und Sequenzen': 'Language packs, printer profiles and sequences',
  'Alle': 'All',
  'Profile': 'Profiles',
  'Sprachpaket': 'Language pack',
  'Profil': 'Profil',
  'Sequenz': 'Sequence',
  'Autor': 'Author',
  'Kennung': 'ID',
  'Quelle': 'Source',
  'unbekannt': 'unknown',
  'Keine Beschreibung': 'No description',
  'Ansehen & übernehmen': 'View & apply',
  'Suchen (Name, Autor, Beschreibung)…': 'Search (name, author, description)…',
  '⟳ Aktualisieren': '⟳ Refresh',
  'Kein Eintrag passt zum Filter.': 'No entry matches the filter.',
  'Der Katalog ist leer — auf dem Server sind noch keine Inhalte veröffentlicht.':
    'The catalogue is empty — no content has been published on the server yet.',
  'angezeigt wird der letzte gespeicherte Stand.': 'showing the last saved state.',
  'Die Bibliothek lädt Inhalte von einem Server außerhalb deines Netzwerks und ist deshalb standardmäßig aus.':
    'The library loads content from a server outside your network and is therefore off by default.',
  'Solange sie aus ist, wird hier NICHTS abgerufen. Du kannst sie unter „System → Online-Dienste" freischalten — dort steht auch genau, was dabei übertragen wird (und was nicht).':
    'While it is off, NOTHING is fetched here. You can enable it under "System → Online services" — that page also states exactly what is transferred (and what is not).',
  'Zu den Online-Diensten →': 'Go to online services →',
  'Bibliothek freigeschaltet — Einträge mit Autor, Version und Vorschau findest du im Tab „Bibliothek".':
    'Library enabled — entries with author, version and preview are in the "Library" tab.',
  'Bibliothek öffnen →': 'Open library →',
  'Version des Eintrags': 'Version of this entry',
  'Sprachcode „{0}" · {1} Übersetzungen': 'Language code "{0}" · {1} translations',
  '{0} Schritte': '{0} steps',
  'Geometrie': 'Geometry',
  'Regal-Konfiguration': 'Rack configuration',
  'Profil-Daten': 'Profile data',
  'Wird als Sprache „{0}" ({1}) installiert — unabhängig vom Katalog-Namen.':
    'Will be installed as language "{0}" ({1}) — regardless of the catalogue name.',
  'Inhalte kommen von {0} und werden vor der Anzeige geprüft. Übernommen wird nur, was du bestätigst.':
    'Content comes from {0} and is validated before display. Only what you confirm gets applied.',
  'Sprachpaket „{0}" installiert — Sprache in Konfiguration → Allgemein umstellen.':
    'Language pack "{0}" installed — switch the language under Configuration → General.',
  '({0} Einträge)': '({0} entries)',
  // ── Online-Dienste (Opt-in) ──
  'Online-Dienste': 'Online services',
  'komplett aus': 'fully off',
  'teilweise aktiv': 'partly active',
  'Update-Prüfung im Internet': 'Check for updates online',
  'Bekannte Probleme & Hinweise': 'Known issues & notices',
  'Sprachpakete & Bibliothek': 'Language packs & library',
  'Alles freiwillig. Ist hier nichts eingeschaltet, verbindet sich Printloom mit KEINEM Server außerhalb deines Netzwerks — die App funktioniert vollständig offline.':
    'All optional. With nothing enabled here, Printloom connects to NO server outside your network — the app works fully offline.',
  'Prüft bei GitHub, ob eine neuere Printloom-Version da ist. Aus = Printloom prüft nichts von allein; du kannst jederzeit von Hand prüfen.':
    'Checks GitHub for a newer Printloom version. Off = Printloom never checks on its own; you can always check manually.',
  'Lädt Warnungen zur laufenden Version (z. B. „Fehler in 1.0.158"), damit du von Fehlern erfährst, ohne auf ein Update zu warten.':
    'Loads warnings about your running version (e.g. "bug in 1.0.158") so you hear about problems without waiting for an update.',
  'Katalog mit Sprachpaketen, Drucker-Profilen und Sequenzen. Wird nur angezeigt — übernommen erst nach deiner Bestätigung.':
    'Catalogue of language packs, printer profiles and sequences. Only displayed — applied only after you confirm.',
  '⚠ Verbindung nach außen bestätigen': '⚠ Confirm connection to the outside',
  'Damit verbindet sich Printloom mit einem Server AUSSERHALB deines Netzwerks:':
    'This makes Printloom connect to a server OUTSIDE your network:',
  'Es werden nur Daten ABGERUFEN (lesende Anfragen).': 'Data is only RETRIEVED (read-only requests).',
  'Es werden KEINE Drucker-Daten, Dateinamen, Zugangsdaten oder Nutzungsstatistiken gesendet.':
    'NO printer data, file names, credentials or usage statistics are sent.',
  'Der Abruf läuft über den Printloom-Server, nicht über deinen Browser.':
    'The request is made by the Printloom server, not by your browser.',
  'Alles wird lokal zwischengespeichert und funktioniert danach auch offline.':
    'Everything is cached locally and works offline afterwards.',
  'Du kannst das jederzeit wieder abschalten und den Zwischenspeicher löschen.':
    'You can switch this off again at any time and clear the cache.',
  'Die Update-Prüfung geht zusätzlich an GitHub (github.com / ghcr.io), da dort die Versionen liegen.':
    'The update check additionally contacts GitHub (github.com / ghcr.io), where the versions are hosted.',
  'Verstanden — verbinden': 'Understood — connect',
  'Verbindung widerrufen & Zwischenspeicher löschen': 'Revoke connection & clear cache',
  'Verbindung abgelehnt — alle Online-Funktionen aus, Zwischenspeicher gelöscht.':
    'Connection declined — all online features off, cache cleared.',
  '✓ Keine bekannten Probleme für diese Version.': '✓ No known issues for this version.',
  'Mehr dazu': 'Learn more',
  'Abruf fehlgeschlagen': 'Fetch failed',
  'Bibliothek': 'Library',
  'Sprachen': 'Languages',
  'Sequenzen': 'Sequences',
  'Ansehen': 'View',
  'Vorschau': 'Preview',
  'Lade Inhalt …': 'Loading content …',
  'Übernehmen': 'Apply',
  'AMS-Zuordnung ändern': 'Change AMS assignment',
  'AMS-Zuordnung nicht gespeichert: {0}': 'AMS assignment not saved: {0}',
  'Gemessene Höhe ergibt keinen Fach-Abstand über 0 — Regal 1, Fach 1 und die Magazin-Position prüfen.': 'The measured height gives no slot spacing above 0 — check rack 1, slot 1 and the magazine position.',
  'Bereits aktuell — nichts zu installieren.': 'Already up to date — nothing to install.',
  'Nicht geladen: {0} — „Speichern“ bleibt gesperrt.': 'Not loaded: {0} — “Save” stays disabled.',
  'Kamera-Einstellungen nicht geladen — „Speichern“ bleibt gesperrt.': 'Camera settings not loaded — “Save” stays disabled.',
  'Regal-Aufbau nicht geladen — Fach-Makros gesperrt.': 'Rack layout not loaded — slot macros disabled.',
  'Kompakt-Regal: Die alten Fach-Makros passen nicht dazu. Regal-Bewegungen im Tab „Drucker & Regale“ testen.': 'Compact rack: the old slot macros do not fit it. Test rack moves in the “Printers & racks” tab.',
  'Übernehme…': 'Applying…',
  '⚠ Diese Sequenz steuert den OTTOeject. Nach dem Übernehmen im Sequenz-Editor prüfen und einmal ohne Platte testen — fremde Koordinaten können die Mechanik beschädigen.':
    '⚠ This sequence drives the OTTOeject. After applying, review it in the sequence editor and test once without a plate — foreign coordinates can damage the mechanics.',
  'Diagnose-Paket (Support)': 'Diagnostics package (support)',
  '⤓ Herunterladen': '⤓ Download',
  'ZIP mit Konfiguration, Geometrie, Sequenzen, Versions-Infos und den letzten Log-Zeilen — für die Fehlersuche zum Verschicken. Access-Codes, Tokens und Passwörter sind NICHT enthalten, Druckdateien und Kamerabilder auch nicht. Es wird nichts automatisch verschickt: die Datei landet nur in deinem Download-Ordner.':
    'ZIP with configuration, geometry, sequences, version info and the last log lines — to send for troubleshooting. Access codes, tokens and passwords are NOT included, nor are print files or camera images. Nothing is sent automatically: the file just lands in your downloads folder.',
  'Die automatische „Update-Prüfung im Internet" ist aus — Printloom fragt von allein NICHT bei GitHub nach. „Jetzt prüfen" macht eine einmalige Abfrage. Dauerhaft einschalten kannst du sie unter „Online-Dienste".':
    'The automatic "check for updates online" is off — Printloom does NOT contact GitHub on its own. "Check now" performs a one-off query. You can enable it permanently under "Online services".',
  'Jetzt prüfen (einmalig)': 'Check now (one-off)',
  'noch nie': 'never',
  'gerade eben': 'just now',
  'Server': 'Server',
  'Stand': 'Updated',
  // ── Setup: verbaute Komponenten ──
  'Komponenten': 'Components',
  'Regal-Halterung': 'Rack holder',
  'Welche Fachhalter sind verbaut?': 'Which slot holders are installed?',
  'Standard-Halterung': 'Standard holder',
  'Kompakt-Halterung': 'Compact holder',
  'Oberstes Fach': 'Top slot',
  'Wofür nutzt du die oberste Position?': 'What do you use the top position for?',
  'Oberstes Fach = Magazin': 'Top slot = magazine',
  'Alle Fächer = Lagerfächer': 'All slots = storage',
  // Die Beschreibungen der beiden Bauarten fehlten auf Englisch (standen deutsch
  // in der englischen UI) — nachgezogen mit der Markierung aus v1.0.163.
  'Das oberste Fach hält einen Stapel LEERER Druckplatten. Die Farm holt sich daraus selbst Nachschub — echter unbeaufsichtigter Dauerbetrieb. Die Fächer darunter lagern die fertigen Drucke.':
    'The top slot holds a stack of EMPTY build plates. The farm takes its own supply from there — real unattended operation. The slots below store the finished prints.',
  'Kein Magazin: die leeren Platten liegen BEREITS in den Fächern. In der Farm-Ansicht markierst du je Fach mit ▭, wo eine leere Platte liegt — die Farm greift von oben nach unten daraus und legt den fertigen Druck in ein Fach OHNE Platte. Ein Lagerfach mehr, aber Nachschub legst du selbst ein.':
    'No magazine: the empty plates ALREADY sit in the slots. In the farm view you mark with ▭ which slot holds an empty plate — the farm picks them top-down and stores the finished print in a slot WITHOUT a plate. One storage slot more, but you load the supply yourself.',
  'Anzahl Regale': 'Number of racks',
  'Wie viele Regal-Türme stehen neben dem Drucker? (Regal 1 = direkt am Drucker)':
    'How many rack towers stand next to the printer? (rack 1 = closest to the printer)',
  'Was hast du gebaut? Daraus setzt Printloom die Grundkonfiguration (Fächer je Regal, Magazin, Fach-Abstand). Alles bleibt danach änderbar.':
    'What did you build? Printloom derives the base configuration from this (slots per rack, magazine, slot spacing). Everything stays editable afterwards.',
  'Daraus folgt:': 'Resulting in:',
  'Verbaute Komponenten wählen (daraus kommt die Grundkonfiguration)':
    'Pick the installed components (the base configuration comes from this)',
  'Aus den Komponenten vorbelegt — hier fein justieren.': 'Pre-filled from your components — fine-tune here.',
  'Z-Schritt Fach→Fach (mm)': 'Z pitch slot→slot (mm)',
  'Magazin-Fach (0 = keins)': 'Magazine slot (0 = none)',
  'Fach mit dem Stapel leerer Platten': 'Slot holding the stack of empty plates',
  "Drucker einrichten →": 'Set up printer →',
  'Einrichtung': 'Setup',
  '🧭 Setup-Assistent öffnen': '🧭 Open setup wizard',
  'Verbaute Komponenten, Drucker, OTTOeject, Regal und Kalibrierung in einem Durchlauf — daraus entsteht die Grundkonfiguration.':
    'Installed components, printer, OTTOeject, rack and calibration in one pass — this creates the base configuration.',
  // ── Drucker-Einstellungen (Bambu) ──
  '⌂ Bett homen': '⌂ Home bed',
  'G28 an den Drucker — referenziert die Achsen neu': 'Sends G28 to the printer — re-references the axes',
  "Druckbett": 'Print bed',
  'Erkennung (Kamera / KI)': 'Detection (camera / AI)',
  'Erste Schicht prüfen': 'First layer inspection',
  'Spaghetti-Erkennung': 'Spaghetti detection',
  'Bauplatten-Erkennung': 'Build plate detection',
  'KI-Drucküberwachung': 'AI print monitoring',
  'Druckgeschwindigkeit': 'Print speed',
  'Leise': 'Silent',
  'Sport': 'Sport',
  'Auto-Recovery bei Schrittverlust': 'Auto-recovery on step loss',
  'Kammerlicht': 'Chamber light',
  'Kalibrierung (X1-Serie)': 'Calibration (X1 series)',
  'Bett-Nivellierung': 'Bed leveling',
  'Vibrations-Kompensation': 'Vibration compensation',
  'Motorgeräusch-Abgleich': 'Motor noise cancellation',
  '▶ Kalibrierung starten': '▶ Start calibration',
  '⟳ Zustand neu lesen': '⟳ Re-read state',
  'Alle drei zusammen dauern ~16 Minuten und blockieren den Drucker. Nur starten, wenn nichts läuft — die Farm sollte gestoppt sein.':
    'All three together take ~16 minutes and block the printer. Only start when nothing is running — the farm should be stopped.',
  '„—" = der Drucker hat den Wert noch nicht gemeldet. Nicht jedes Modell unterstützt jede Option.':
    '"—" = the printer has not reported this value yet. Not every model supports every option.',
  'KI-Erkennung, Geschwindigkeit, Auto-Recovery, Licht und Kalibrierung — direkt hier, ohne an den Drucker zu gehen.':
    'AI detection, speed, auto-recovery, light and calibration — right here, without walking to the printer.',
  // ── Kamera (Modell-Auswahl) ──
  'Eingebaute Kamera': 'Built-in camera',
  'Automatisch erkennen (empfohlen)': 'Auto-detect (recommended)',
  'X1 / X1C / X1E — RTSPS (flüssig)': 'X1 / X1C / X1E — RTSPS (smooth)',
  'P1P / P1S / A1 — Port 6000 (Standbilder, langsam)': 'P1P / P1S / A1 — Port 6000 (stills, slow)',
  'Aus (keine eingebaute Kamera)': 'Off (no built-in camera)',
  'Der P1S/A1 liefert nur ~1–wenige Bilder/s (Hardware-Limit), kein flüssiges Video. „Automatisch" prüft den Drucker selbst — nur ändern, wenn die Erkennung danebenliegt.':
    'The P1S/A1 only delivers ~1–a few frames/s (hardware limit), not smooth video. "Auto-detect" probes the printer itself — only change this if detection gets it wrong.',
  'Oben · Drucker-Kamera (direkt)': 'Top · printer camera (direct)',
  'Drucker-Kamera nicht erreichbar': 'Printer camera unreachable',
  // ── Shared / status ──
  'Leer': 'Empty',
  'Bereit': 'Ready',
  'Druckt': 'Printing',
  'Fertig': 'Done',
  'Gesperrt': 'Locked',
  'Pausiert': 'Paused',
  'Läuft': 'Running',
  'Gestoppt': 'Stopped',
  'Lade…': 'Loading…',
  'FEHLER': 'ERROR',
  'läuft…': 'running…',
  'Fach {0}': 'Slot {0}',
  'Konfigurator': 'Configurator',
  // ── Drucker-Tab ──
  'Drucker': 'Printer',
  'Farm nutzt aktuell die Geräte-Macros (keine App-Position aktiv).':
    'Farm currently uses the device macros (no app position active).',
  'Farm nutzt {0} App-Position(en). Rest über Geräte-Macros.':
    'Farm uses {0} app position(s). Rest via device macros.',
  '⌂ Referenzfahrt': '⌂ Home',
  'Referenzfahrt…': 'Homing…',
  '▾ Gesendeten G-code ausblenden': '▾ Hide sent G-code',
  '▸ Gesendeten G-code der letzten Aktion': '▸ Sent G-code of the last action',
  '▶ Test': '▶ Test',
  'Farm nutzt diese Position ✓': 'Farm uses this position ✓',
  'Farm nutzt diese Position (aus → Geräte-Macro)': 'Farm uses this position (off → device macro)',
  'Tür öffnen': 'Open door', 'Tür schließen': 'Close door',
  'Start-X': 'Start X', 'Pin-Abst.': 'Pin dist.', 'd_to_pin': 'd_to_pin',
  'Platte auswerfen': 'Eject plate', 'Platte einlegen': 'Load plate',
  'Platte einlegen (Place)': 'Place plate', 'Vor Drucker fahren': 'Move to printer',
  'Speed: global': 'Speed: global', 'Geschwindigkeit dieser Operation (M220)': 'Speed for this operation (M220)',
  'Geschwindigkeit (global)': 'Speed (global)',
  'G-code direkt an den OTTOeject — z. B. G1 X100 F6000': 'G-code straight to the OTTOeject — e.g. G1 X100 F6000',
  "Entladen": 'Unload',
  'Slicer-Prognose dieser Platte': 'Slicer prediction for this plate',
  'Magazin R{0}: {1} Platten': 'Magazine R{0}: {1} plates',
  'Magazin-Zähler speichern fehlgeschlagen': 'Saving magazine count failed',
  'Magazin R{0} — Bestand nach dem Auffüllen hier setzen': 'Magazine R{0} — set the stock here after refilling',
  // Leerplatten-Markierung im Aufbau ohne Magazin — seit v1.0.163
  "Leerplatte": 'Empty plate',
  'Leere Platten in R{0} — je Fach mit ▭ markieren': 'Empty plates in R{0} — mark each slot with ▭',
  'Leere Platte liegt hier — die Farm holt sich von hier Nachschub':
    'An empty plate is in this slot — the farm takes its supply from here',
  'Hier liegt eine leere Platte — die Farm holt sie von hier und legt nichts darauf ab':
    'An empty plate is in this slot — the farm picks it up from here and never places anything on it',
  'Hier liegt KEINE leere Platte mehr': 'There is NO empty plate in this slot any more',
  'Fach {0}: Leerplatte liegt drin': 'Slot {0}: empty plate is in it',
  'Fach {0}: keine Leerplatte mehr': 'Slot {0}: no empty plate any more',
  'Markierung konnte nicht geändert werden': 'Could not change the marker',
  'Leere Platten in den Fächern (mit ▭ markiert) — Nachschub der Farm':
    'Empty plates in the slots (marked with ▭) — the farm’s supply',
  'Platten im Magazin': 'Plates in the magazine',
  '⚠ In jedem freien Fach liegt eine leere Platte — es bleibt kein Fach für den fertigen Druck. Mindestens ein Fach freilassen (▭ abwählen).':
    '⚠ Every free slot holds an empty plate — no slot is left for the finished print. Keep at least one slot free (unmark ▭).',
  'Aktuelles Filament aus dem Extruder zurück ins AMS entladen': 'Unload the current filament from the extruder back into the AMS',
  'Filament S{0} laden…': 'Loading filament S{0}…',
  'Filament entladen…': 'Unloading filament…',
  'Slot S{0} neu einlesen…': 'Re-reading slot S{0}…',
  'Slot neu einlesen (RFID) — wenn die Spule nicht erkannt wurde': 'Re-read slot (RFID) — when the spool was not recognized',
  'Dieses Filament in den Extruder laden': 'Load this filament into the extruder',
  'Laden/Entladen heizt die Düse und dauert ~1 Minute — Fortschritt am Drucker. Während eines Drucks gesperrt (Pause ist ok).':
    'Loading/unloading heats the nozzle and takes ~1 minute — progress on the printer. Blocked while printing (pause is fine).',
  '▶ Senden': '▶ Send',
  'G-code senden…': 'Sending G-code…',
  '✓ Gesendet: {0}': '✓ Sent: {0}',
  'Wird 1:1 an Klipper geschickt. Vorher homen; RACK=-Nummern werden automatisch in die Geräte-Zählung übersetzt.':
    'Sent 1:1 to Klipper. Home first; RACK= numbers are translated to the device numbering automatically.',
  'Platte holen': 'Grab from rack', 'Platte ablegen': 'Store to rack',
  // Sequenz-Editor: Printloom-Op (app_op)
  'Printloom-Op': 'Printloom op', 'Printloom-Operation': 'Printloom operation',
  '· immer als Printloom-G-code (Drucker-Tab)': '· always Printloom G-code (Printer tab)',
  'Nutzt Position & Geschwindigkeit aus dem Drucker-Tab. Bei „Platte holen/ablegen" liefert die Farm Regal/Fach automatisch.':
    'Uses the position & speed from the Printer tab. For grab/store the farm supplies rack/slot automatically.',
  'Printloom-eigene Operation (Tür, Auswurf, Einlegen, Greifen …) aus dem Drucker-Tab — immer als App-G-code, Position & Geschwindigkeit dort einstellbar':
    'Printloom’s own operation (door, eject, place, grab …) from the Printer tab — always App G-code, position & speed set there',
  '{0} ist offen (ohne Tür) — Tür-Aktionen entfallen. In der Farm-Sequenz die Tür-Schritte weglassen (Sequenz-Editor).':
    '{0} is open (no door) — door actions omitted. Remove the door steps from the farm sequence (Sequence Editor).',
  '▾ ausblenden': '▾ hide', '▸ anzeigen': '▸ show',

  // ── Stresstest (Drucker-Tab) ──
  '{0} s': '{0} s',
  '{0} min {1} s': '{0} min {1} s',
  '{0} h {1} min': '{0} h {1} min',
  '{0} mm': '{0} mm',
  "Stresstest (Dauerlauf)": 'Stress test (endurance run)',
  'Magazine leerräumen und die Platten zufällig verteilen.':
    'Empty the magazines and scatter the plates at random.',
  '{0} Platte(n) aus den Magazinen verteilen · geschätzt {1}':
    'Distribute {0} plate(s) from the magazines · estimated {1}',
  'Kein freies Fach für die Platten — erst Fächer räumen.':
    'No free slot for the plates — clear some slots first.',
  'Die Magazine sind leer — nichts zu verteilen.': 'The magazines are empty — nothing to distribute.',
  'Holt eine leere Platte aus Magazin 1, legt sie in ein zufälliges freies Fach und wiederholt das, bis alle Magazine leer sind. Weil die Ziele gewürfelt werden, entstehen lauter unterschiedlich lange Wege quer über die Schiene statt derselben Strecke im Kreis — der Test für Riemen, Endschalter, Wiederholgenauigkeit und die eingemessene Geometrie, ganz ohne Druck.':
    'Takes an empty plate from magazine 1, puts it into a random free slot and repeats until every magazine is empty. Because the destinations are rolled at random, you get travels of many different lengths across the rail instead of the same loop over and over — the test for belts, endstops, repeatability and the geometry you measured in, without printing anything.',
  '⚠ Danach sind die Magazine LEER und die Platten liegen verteilt in den Fächern. Das ist das Ergebnis, kein Versehen — zurückräumen ist Handarbeit.':
    '⚠ Afterwards the magazines are EMPTY and the plates are spread across the slots. That is the result, not a mishap — putting them back is manual work.',
  'Nicht als Ziel vergeben werden: Magazin-Fächer (dort steht der Stapel), gesperrte Fächer, belegte Fächer und Fächer über einem hohen Druck — dort käme die Platte nicht herein.':
    'Never used as a destination: magazine slots (that is where the stack sits), locked slots, occupied slots, and slots above a tall print — a plate could not enter there.',
  '{0} Platte(n) werden aus den Magazinen geholt und über die freien Fächer verteilt — geschätzt {1}. Danach sind die Magazine LEER und die Platten liegen verstreut; zurückräumen ist Handarbeit. Der Arm fährt durchgehend: steht jemand in der Anlage oder liegt etwas im Weg, jetzt nicht starten.':
    '{0} plate(s) will be taken from the magazines and spread across the free slots — estimated {1}. Afterwards the magazines are EMPTY and the plates lie scattered; putting them back is manual work. The arm keeps moving throughout: if anyone is inside the machine or something is in the way, do not start now.',
  'Stoppt nach der laufenden Bewegung…': 'Stopping after the current movement…',
  'Magazin R{0}': 'Magazine R{0}',
  '{0} Platte(n) bleiben im Magazin liegen: {1}': '{0} plate(s) stay in the magazine: {1}',
  'Abgebrochen: {0}': 'Aborted: {0}',
  '■ Stoppen': '■ Stop',
  '▶ Stresstest starten': '▶ Start stress test',
  '↻ Neu würfeln': '↻ Roll again',
  '{0} freie Fächer · weiteste Wege bis Regal {1}':
    '{0} free slots · longest travels out to rack {1}',
  'Die Ziele werden beim Start ausgewürfelt — die Liste oben zeigt eine mögliche Verteilung; gefahren wird der Wurf vom Startzeitpunkt. Die Dauer ist hochgerechnet: Printloom erzeugt den G-code, den der Test wirklich fährt, und rechnet Strecke ÷ Vorschub plus Zuschlag fürs Beschleunigen. Die echte Zeit hängt an deiner Klipper-Beschleunigung und liegt eher darüber.':
    'Destinations are rolled when you start — the list above shows one possible spread; what runs is the roll made at start time. The duration is extrapolated: Printloom generates the G-code the test would actually drive and computes distance ÷ feedrate plus an allowance for acceleration. The real time depends on your Klipper acceleration and will tend to be longer.',
'x_unclamp': 'x_unclamp', 'first_z_flat': 'first_z_flat',
  'Z-Schritt = +30': 'Z step = +30', 'rack_x_gap': 'rack_x_gap',
  'Regale': 'Racks',   'Platte': 'Plate', 'Drucker hinter letztem Regal': 'Printer behind last rack',
  'Regal': 'Rack', 'Fach': 'Slot',
  '→ Anfahren': '→ Approach',   '▶ Greifen testen': '▶ Test grab', 'Greifen…': 'Grabbing…',
  '▶ Ablegen testen': '▶ Test store', 'Ablegen…': 'Storing…',
  'Greifen': 'Grab', 'Ablegen': 'Store',   'Printloom speichert diese Werte und sendet den G-code direkt (nur OTTOEJECT_HOME bleibt Geräte-Macro). Für die Auto-Farm wirken sie erst, wenn „Farm nutzt diese Position" für die jeweilige Operation aktiv ist — sonst fährt die Farm weiter die Geräte-Macros.':
    'Printloom stores these values and sends the G-code directly (only OTTOEJECT_HOME stays a device macro). For the auto farm they take effect once “Farm uses this position” is enabled for the operation — otherwise the farm keeps running the device macros.',
  '⚙ Eigener G-code — Werte werden ignoriert': '⚙ Custom G-code — values are ignored',
  '✕ zurück zu Werten': '✕ back to values',
  'Wird 1:1 an den OTTOeject gesendet. „Test" fährt genau diesen G-code.':
    'Sent verbatim to the OTTOeject. “Test” runs exactly this G-code.',
  'Platzhalter für Regale/Fächer:': 'Placeholders for racks/slots:',
  'Magazin:': 'Magazine:',
  'Magazin R{0} — Platte holen…': 'Magazine R{0} — grabbing plate…',
  'Platte aus Magazin R{0} holen (NOLIFT, Fach {1})': 'Grab a plate from magazine R{0} (NOLIFT, slot {1})',
  'EIN G-code fährt so jedes Regal (R1 am Drucker) und Fach korrekt an.':
    'One G-code then reaches every rack (R1 at the printer) and slot correctly.',
  '⚙ Eigenen G-code bearbeiten (Feinjustage)': '⚙ Edit custom G-code (fine-tune)',
  'OTTOeject-Geschwindigkeit': 'OTTOeject speed',
  'Geschwindigkeit {0}%': 'Speed {0}%',
  'Start-Y': 'Start Y',
  'Start-Z': 'Start Z',
  'Andruck-Weg (mm)': 'Push distance (mm)',
  // Farm-Layout: Module auf einer X-Schiene, mehrere Drucker — seit v1.1.3
  'Farm-Layout': 'Farm layout',
  'Entsperren': 'Unlock',
  'Sperren': 'Lock',
  'Schiene (X in mm) — 0 rechts': 'Rail (X in mm) — 0 on the right',
  'Achsgrenze X {0}': 'Axis limit X {0}',
  'Module': 'Modules',
  '+ Regal': '+ Rack',
  '+ Drucker': '+ Printer',
  'Fächer': 'Slots',
  'kein Gerät': 'no device',
  'entfernen': 'remove',
  'Verwerfen': 'Discard',
  '{0} freie Fächer': '{0} free slots',
  'Regal {0}': 'Rack {0}',
  'Drucker {0}': 'Printer {0}',
  "Arm: {0}": 'Arm: {0}',
  "Arm frei": 'Arm free',
  'Der OTTOeject kann immer nur an EINER Station sein': 'The OTTOeject can only be at ONE station at a time',
  '{0} wartet': '{0} waiting',
  'am Arm': 'at the arm',
  'wartet': 'waiting',
  '{0} frei': '{0} free',
  '{0} in Warteschlange': '{0} queued',
  'R{0}': 'R{0}',
  'Verteilung ansehen': 'Preview distribution',
  '⇉ Jetzt verteilen': '⇉ Distribute now',
  '✓ übernommen': '✓ applied',
  'zugewiesen': 'assigned',
  '{0} ohne Drucker': '{0} without a printer',
  // Dauerbetrieb: unterbrochener Lauf, Arm-Zustand, Fehler-Historie — seit v1.1.2
  'Der letzte Lauf wurde unterbrochen': 'The last run was interrupted',
  'Job „{0}" stand bei: {1}': 'Job "{0}" was at: {1}',
  'Ein Lauf war aktiv, als Printloom beendet wurde.': 'A run was active when Printloom shut down.',
  'Platte ist abgenommen — quittieren': 'Plate removed — acknowledge',
  'Nur quittieren (Platte hängt noch)': 'Just acknowledge (plate still attached)',
  'Drucker-Fehler (HMS)': 'Printer error (HMS)',
  'Bisher kein Drucker-Fehler aufgezeichnet.': 'No printer error recorded yet.',
  'Bewegung hängt': 'Move is stuck',
  'OTTOeject meldet die Bewegung nicht als beendet — Arm steht an unbekannter Stelle':
    'The OTTOeject does not report the move as finished — the arm is at an unknown position',
  'Zeitlimit je Bewegung (s):': 'Time limit per move (s):',
  'Ein Griff über mehrere Regale darf dauern — großzügig einstellen. Nach dem Zeitlimit gilt die Position des Arms als unbekannt: die nächste Bewegung referenziert automatisch zuerst.':
    'A grab across several racks may take a while — set this generously. After the limit the arm position counts as unknown: the next move homes first automatically.',
  // Einmess-Assistent + Setup-Ausbau — seit v1.1.1
  'Position einmessen': 'Teach in position',
  'Schritt': 'Step',
  'links / rechts': 'left / right',
  'vor / zurück': 'forward / back',
  'runter / hoch': 'down / up',
  '→ Position anfahren': '→ Move to position',
  '✓ Hierher übernehmen': '✓ Use this position',
  'Fahre an…': 'Moving…',
  'Angefahren — jetzt mit den Pfeilen genau justieren': 'In position — now fine-tune with the arrows',
  'Anfahren fehlgeschlagen': 'Moving failed',
  'Bewegung abgelehnt': 'Move rejected',
  'Position nicht lesbar': 'Position not readable',
  'Position neu lesen': 'Read position again',
  'Nicht referenziert — erst „Referenzfahrt", sonst lehnt Klipper jede Bewegung ab.':
    'Not homed — run "home" first, otherwise Klipper rejects every move.',
  '✓ Übernommen: X {0} · Y {1} · Z {2}': '✓ Applied: X {0} · Y {1} · Z {2}',
  "Regal einmessen": 'Teach in rack',
  '✕ Einmessen schließen': '✕ Close teach-in',
  'Regal 1, Fach 1': 'Rack 1, slot 1',
  'Anfahr-Position': 'Approach position',
  'Vor den Drucker fahren und so justieren, wie der Arm ansetzen soll.':
    'Move in front of the printer and adjust the way the arm should approach.',
  'Auswurf-Start': 'Eject start',
  'Der Greifer muss genau an der Platte im Drucker ansetzen. Erst anfahren, dann justieren.':
    'The gripper has to engage exactly at the plate in the printer. Approach first, then adjust.',
  'Einlege-Position': 'Place position',
  'Position, an der die Platte im Drucker abgesetzt wird.': 'Position where the plate is set down in the printer.',
  '{0} nimmt keine Kalibrierung über Printloom entgegen — die läuft am Drucker selbst.':
    '{0} does not accept calibration via Printloom — run it on the printer itself.',
  'Sprache': 'Language',
  'Gilt für die ganze Oberfläche. Später jederzeit unter „System" änderbar.':
    'Applies to the whole interface. Changeable at any time under "System".',
  'Achsgrenzen des OTTOeject': 'Axis limits of the OTTOeject',
  'Einmal vom Gerät holen: danach wird jede Bewegung vorher geprüft und eine, die aus der Achse fährt, gar nicht erst gesendet.':
    'Read them from the device once: after that every move is checked up front and one that leaves the axis is never sent.',
  'Trockenlauf': 'Dry run',
  'Spielt die Sequenz Schritt für Schritt durch, OHNE etwas an Drucker oder OTTOeject zu senden — zeigt, welches Fach getroffen würde und ob eine Bewegung aus der Achse fährt.':
    'Walks the sequence step by step WITHOUT sending anything to the printer or OTTOeject — showing which slot would be used and whether a move leaves the axis.',
  '▶ Trockenlauf starten': '▶ Start dry run',
  'Läuft…': 'Running…',
  'Ziel-Fach': 'Target slot',
  '{0} Platten bereit': '{0} plates ready',
  '✓ Kein Schritt würde aus der Achse fahren.': '✓ No step would leave the axis.',
  'Geometrie plausibel': 'Geometry plausible',
  'nicht prüfbar': 'cannot be checked',
  '{0} Bewegung(en) außerhalb der Achse': '{0} move(s) outside the axis',
  'alle Bewegungen innerhalb der Achsen': 'all moves inside the axes',
  'Achsgrenzen bekannt': 'Axis limits known',
  'nicht gesetzt — „vom Gerät holen", dann wird auch nach oben geprüft':
    'not set — "read from device", then the upper bound is checked too',
  'Sequenz vorhanden': 'Sequence present',
  '{0} Schritte im Zyklus': '{0} steps in the cycle',
  'leer — im Sequenz-Editor anlegen': 'empty — create it in the sequence editor',
  'Leere Platten bereit': 'Empty plates ready',
  '{0} Fächer als bestückt markiert': '{0} slots marked as loaded',
  '{0} Platten im Magazin': '{0} plates in the magazine',
  'keine markiert — in der Farm-Ansicht mit ▭ setzen': 'none marked — set them with ▭ in the farm view',
  'Magazin leer': 'Magazine empty',
  'Was ist neu': 'What’s new',
  'Aktualisiert auf Version {0}': 'Updated to version {0}',
  'Verstanden': 'Got it',
  // Plausibilitätsprüfung der Geometrie (Achsgrenzen) — seit v1.0.162
  "Plausibilität & Achsgrenzen": 'Plausibility & axis limits',
  '{0} Fehler': '{0} errors',
  '{0} Hinweise': '{0} notices',
  'geprüft': 'checked',
  'Achsgrenzen des OTTOeject (mm). Sind sie bekannt, prüft Printloom jede Bewegung VOR dem Senden und verweigert sie, wenn sie aus der Achse fährt. Leer = unbekannt → es wird nur geprüft, ob eine Bewegung unter 0 mm fährt.':
    'Axis limits of the OTTOeject (mm). Once known, Printloom checks every move BEFORE sending it and refuses moves that leave the axis. Empty = unknown → only moves below 0 mm are rejected.',
  'Lese…': 'Reading…',
  '⤓ Grenzen vom Gerät holen': '⤓ Read limits from device',
  'Leeren': 'Clear',
  '✓ Vom Gerät: X {0} · Y {1} · Z {2} mm': '✓ From device: X {0} · Y {1} · Z {2} mm',
  '✓ Alle Bewegungen liegen innerhalb der Achsen.': '✓ All moves stay inside the axes.',
  // Drucker-Modell am Gerät — seit v1.0.162
  'Modell': 'Model',
  'Nicht angegeben (automatisch erkennen)': 'Not specified (detect automatically)',
  'Modell wählen (optional — wird sonst erkannt)': 'Choose model (optional — detected otherwise)',
  'Kamera über RTSP (Port 322)': 'Camera via RTSP (port 322)',
  'Kamera über Bambu-Protokoll (Port 6000)': 'Camera via Bambu protocol (port 6000)',
  'Kamera wird automatisch erkannt': 'Camera is detected automatically',
  'geschlossen (Tür)': 'enclosed (door)',
  'offen (keine Tür)': 'open (no door)',
  '🖨 Druckerbett': '🖨 Print bed',
  '▶ Bett fahren': '▶ Move bed',
  '= Z200': '= Z200',
  'Auf Ladeposition Z200 setzen': 'Set to loading position Z200',
  '⤓ Vorlage laden': '⤓ Load template',
  'mit Tür-Macro': 'with door macro',
  'ohne Tür': 'no door',
  'Fach-Abstand (mm)': 'Slot spacing (mm)',
  'Plattengröße': 'Plate size',
'Y-Engage': 'Y engage',
  'Kopieren': 'Copy', '↓ Download': '↓ Download',
 'Regal-Versatz X': 'Rack offset X',
 'Y': 'Y', 'Z': 'Z',
  '✓ {0}': '✓ {0}',
  '{0} anfahren (Regal {1})': 'Approach {0} (rack {1})',
  'Gesamt: {0} Fächer · Fach anklicken zum Anfahren': 'Total: {0} slots · click a slot to approach',
  'Pausiert (Seite im Hintergrund)': 'Paused (page in background)',
  'Magazin (Fach {0})': 'Magazine (slot {0})',
  '+ Beispiel-Teil laden': '+ Load demo part',
  'Beispiel-Teil geladen': 'Demo part loaded',
  'Beispiel-Teil ist bereits vorhanden': 'Demo part already exists',
  'Beispiel-Teil konnte nicht geladen werden': 'Could not load demo part',
  'Klipper': 'Klipper',
  'Backend offline': 'Backend offline',

  // ── App shell / page titles ──
  'Datei-Bibliothek': 'File Library',
  'Datei-Analyse': 'File Analysis',
  'Steuerung': 'Control',
  'Projekt': 'Project',
  'Konfiguration': 'Configuration',
  'Sequenz-Editor': 'Sequence Editor',
  'Setup-Assistent': 'Setup Wizard',
  'Update läuft…': 'Update in progress…',
  'Container wird neugestartet — bitte warten': 'Container is restarting — please wait',
  'Keine Eingaben möglich während des Updates': 'No input possible during the update',
  'Die Seite lädt sich nach Fertigstellung automatisch neu': 'The page reloads automatically when finished',
  'Update abgeschlossen': 'Update complete',
  'Seite wird neu geladen…': 'Reloading page…',

  // ── Regal-Anzeigen ──
  '{0} mm Höhe': '{0} mm height',
  '{0} fertig': '{0} done',

  // ── AMS-Diagnose ──
  'Keine Schritte aufgezeichnet.': 'No steps recorded.',
  'AMS-Diagnose': 'AMS Diagnostics',
  'Zeigt für jeden Sende-Vorgang genau, woher das AMS-Mapping stammt und welcher Slot gewählt wurde. Seite aktualisiert sich alle 5 Sekunden automatisch.':
    'Shows for each send operation exactly where the AMS mapping came from and which slot was chosen. The page refreshes automatically every 5 seconds.',
  'Noch keine Sende-Vorgänge aufgezeichnet': 'No send operations recorded yet',
  'Sende eine Datei an den Drucker — der Vorgang wird hier vollständig protokolliert.':
    'Send a file to the printer — the operation will be logged here in full.',

  // ── Dashboard ──
  'Auslastung (24h)': 'Utilization (24h)',
  '{0}% aktiv': '{0}% active',
  'Fehler': 'Error',
  'jetzt': 'now',
  'aktiv': 'active',
  'idle': 'idle',
  'Farm läuft': 'Farm running',
  '~{0} verbleibend': '~{0} remaining',
  'Fast fertig…': 'Almost done…',
  '{0} wartend · ~{1} gesamt': '{0} waiting · ~{1} total',
  'Kein aktiver Druck': 'No active print',
  'Pause': 'Paused',
  'Nicht konfiguriert': 'Not configured',
  'Magazin': 'Magazine',
  'von {0} Platten': 'of {0} plates',
  'fertig / {0} Fächer': 'done / {0} slots',
  '{0} mm/Fach': '{0} mm/slot',
  'Warteschlange': 'Queue',
  'fertig ~{0} Uhr': 'done ~{0}',
  '{0}/{1} mit Zeit': '{0}/{1} with time',
  'Druckstatistiken': 'Print statistics',
  'seit {0}': 'since {0}',
  'Statistiken zurücksetzen': 'Reset statistics',
  'Jobs gesamt': 'Total jobs',
  'Erfolgsrate': 'Success rate',
  'Druckzeit gesamt': 'Total print time',
  'Fehlschläge': 'Failures',
  'Häufigste Fehler': 'Most frequent errors',
  'Aktualisiert {0} · alle 15s': 'Updated {0} · every 15s',

  // ── Datei-Analyse ──
  'Keine Datei gewählt': 'No file selected',
  'Übersicht': 'Overview',
  'Druckzeit': 'Print time',
  'Schichten': 'Layers',
  'Düse': 'Nozzle',
  'GCode eingebettet': 'G-code embedded',
  'Ja': 'Yes',
  'Nein': 'No',
  'Platte (Slicer)': 'Plate (slicer)',
  'Platte {0}': 'Plate {0}',
  'GCode-Pfad': 'G-code path',
  'Layer-Einstellungen': 'Layer settings',
  'Layer-Höhe': 'Layer height',
  'Erste Schicht': 'First layer',
  'Druckgeschw.': 'Print speed',
  'Filamente + AMS': 'Filaments + AMS',
  'nicht gedruckt': 'not printed',
  'Bett-Typ': 'Bed type',
  'ZIP-Inhalt': 'ZIP contents',
  'GCode-Header (roh)': 'G-code header (raw)',
  '(leer)': '(empty)',
  '— Datei wählen —': '— Select file —',
  'Analyse fehlgeschlagen': 'Analysis failed',
  'Slicing-Metadaten, Temperaturen, Filamente und AMS-Mapping aus .3mf / .gcode extrahieren. Zwei Dateien gleichzeitig wählen für Side-by-Side-Vergleich — Unterschiede werden orange hervorgehoben.':
    'Extract slicing metadata, temperatures, filaments and AMS mapping from .3mf / .gcode. Select two files at once for a side-by-side comparison — differences are highlighted in orange.',
  'Datei A': 'File A',
  'Datei B (Vergleich)': 'File B (compare)',
  'Analysiere…': 'Analyzing…',
  'Datei wählen um zu beginnen': 'Select a file to begin',
  'Zwei Dateien wählen für direkten Vergleich': 'Select two files for a direct comparison',

  // ── Shared form / actions ──
  'Speichern': 'Save',
  'Hinzufügen': 'Add',
  'Abbrechen': 'Cancel',
  'Farbe': 'Color',
  'Fehler beim Laden': 'Error loading',
  'Fehler beim Speichern': 'Error saving',
  'Fehler beim Löschen': 'Error deleting',
  'Gelöscht.': 'Deleted.',
  'Suchen…': 'Search…',

  // ── Filamente ──
  'Filament bearbeiten': 'Edit filament',
  'Neues Filament': 'New filament',
  'Marke*': 'Brand*',
  'Material*': 'Material*',
  'Name*': 'Name*',
  'Artikel-Nr.': 'Article no.',
  'z.B. Bambu Lab': 'e.g. Bambu Lab',
  'z.B. PLA Basic': 'e.g. PLA Basic',
  'z.B. Midnight Black': 'e.g. Midnight Black',
  'z.B. AC-P01A01': 'e.g. AC-P01A01',
  'Filament hinzugefügt.': 'Filament added.',
  'Filament aktualisiert.': 'Filament updated.',
  'Filamente': 'Filaments',
  '+ Hinzufügen': '+ Add',

  // ── Projekt ──
  '{0} hochgeladen': '{0} uploaded',
  '↑ Hochladen': '↑ Upload',
  'Keine Treffer': 'No matches',
  'Noch keine Dateien — erst hochladen': 'No files yet — upload first',
  'Projektname': 'Project name',
  'Druckliste': 'Print list',
  'Dateien aus der Bibliothek hinzufügen': 'Add files from the library',
  'Als Entwurf': 'Mark as draft',
  // ── Projekte (Neuaufbau) ──
  'Projekte': 'Projects',
  'Dateien mit Stückzahl sammeln, drucken lassen und fertige Objekte automatisch abhaken.':
    'Collect files with quantities, print them, and tick off finished objects automatically.',
  '— kein Projekt —': '— no project —',
  '+ Neues Projekt': '+ New project',
  'Neues Projekt': 'New project',
  'Noch kein Projekt — leg eines an.': 'No project yet — create one.',
  'Fortschritt zurückgesetzt': 'Progress reset',
  'gedruckt': 'printed',
  'läuft {0}': 'running {0}',
  'offen': 'open',
  '{0} gesamt · {1} fertig': '{0} total · {1} done',
  '▶ Drucken ({0} offen)': '▶ Print ({0} open)',
  '↺ Fortschritt zurücksetzen': '↺ Reset progress',
  'Startet die Farm automatisch bzw. reiht in die laufende ein. Fertige Objekte werden abgehakt.':
    'Starts the farm automatically or adds to the running one. Finished objects are ticked off.',
  '{0} Objekt(e) zur Warteschlange hinzugefügt': '{0} object(s) added to the queue',
  'Auto Farm gestartet — {0} Objekt(e) eingereiht': 'Auto Farm started — {0} object(s) queued',

  // ── Profile ──
  'Kalibrierung': 'Calibration',
  'Regal-Konfig': 'Rack config',
  'Einstellungen': 'Settings',
  'Anderer / generisch': 'Other / generic',
  'Neuer Druck': 'New print',
  'Nächster Druck': 'Next print',
  'Poll-Intervall (s)': 'Poll interval (s)',
  'Mindestdruckzeit (min)': 'Minimum print time (min)',
  'AMS verwenden': 'Use AMS',
  'Magazin-Fach': 'Magazine slot',
  'keine anwendbaren Daten': 'no applicable data',
  'Bauteile & Anleitungen': 'Parts & instructions',
  'Bauteil {0}': 'Part {0}',
  'Profil aus aktueller Konfiguration erzeugt.': 'Profile created from current configuration.',
  '„{0}" in der Bibliothek gespeichert.': '“{0}” saved to the library.',
  'Keine gültige Profildatei (schema fehlt)': 'Not a valid profile file (schema missing)',
  'Datei konnte nicht gelesen werden: {0}': 'Could not read file: {0}',
  '„{0}" angewendet: {1}. Sequenzen werden erst beim nächsten Auto-Farm-Start ausgeführt.':
    '“{0}” applied: {1}. Sequences only run on the next Auto Farm start.',
  'Bündele Kalibrierung, Sequenzen, Regal-Konfiguration, Einstellungen und Bauteil-Anleitungen zu einer Datei — exportieren, importieren oder lokal speichern. Das Importieren führt keinen G-Code aus; Sequenzen laufen erst beim nächsten Auto-Farm-Start.':
    'Bundle calibration, sequences, rack configuration, settings and part instructions into a single file — export, import or save locally. Importing does not run any G-code; sequences only run on the next Auto Farm start.',
  'Profil erstellen & exportieren': 'Create & export profile',
  'Name': 'Name',
  'Drucker-Modell': 'Printer model',
  'Beschreibung': 'Description',
  '+ Bauteil': '+ Part',
  'Name (z.B. Greifer v2)': 'Name (e.g. Gripper v2)',
  'Link (optional)': 'Link (optional)',
  'Anleitung / Hinweise…': 'Instructions / notes…',
  'Aus aktueller Konfig erzeugen': 'Create from current config',
  '↓ Download (.om4d.json)': '↓ Download (.om4d.json)',
  'In Bibliothek speichern': 'Save to library',
  'Enthält:': 'Contains:',
  'Profil importieren': 'Import profile',
  '↑ Datei wählen': '↑ Select file',
  'Profildatei (.om4d.json) wählen oder ein Profil aus der Bibliothek laden.':
    'Select a profile file (.om4d.json) or load a profile from the library.',
  'Anwenden': 'Apply',
  '⚠ Überschreibt die aktuelle Kalibrierung/Sequenzen/Regal-Konfig. Vorher ggf. eigenes Profil sichern.':
    '⚠ Overwrites the current calibration/sequences/rack config. Back up your own profile first if needed.',
  'Lokale Bibliothek': 'Local library',
  'Noch keine Profile gespeichert.': 'No profiles saved yet.',
  'Laden': 'Load',

  /* ── RackManager ── */
  'Auf Leer zurücksetzen': 'Reset to empty',
  'Reihen': 'Rows',
  'Spalten': 'Columns',
  'Höhe (mm)': 'Height (mm)',
  'Erstellen': 'Create',
  'Laden fehlgeschlagen': 'Loading failed',
  'Fach {0} zurückgesetzt': 'Slot {0} reset',
  'Zurücksetzen fehlgeschlagen': 'Reset failed',
  'Fach {0} gesperrt': 'Slot {0} locked',
  'Fach {0} entsperrt': 'Slot {0} unlocked',
  'Aktion fehlgeschlagen': 'Action failed',
  '{0} Fach/Fächer zurückgesetzt': '{0} slot(s) reset',
  'Magazin aufgefüllt ({0} Platten)': 'Magazine refilled ({0} plates)',
  'Gespeichert': 'Saved',
  'Speichern fehlgeschlagen': 'Save failed',
  'Löschen fehlgeschlagen': 'Delete failed',
  '+ Neues Rack': '+ New rack',
  '{0} Fächer': '{0} slots',
  '{0} Fach': '{0} slot',
  'Belegt durch „{0}" (ragt aus Fach {1})': 'Occupied by "{0}" (extends from slot {1})',
  'Anzahl Racks': 'Number of racks',
  '(nebeneinander)': '(side by side)',
  'Fächer pro Rack': 'Slots per rack',
  '(übereinander)': '(stacked)',
  'Fachhöhe (mm)': 'Slot height (mm)',
  'Speichert...': 'Saving...',
  'Aktuell: {0} Racks × {1} Fächer = {2} gesamt · {3} mm': 'Current: {0} racks × {1} slots = {2} total · {3} mm',
  'Rack Übersicht': 'Rack overview',
  'Alle entnehmen': 'Remove all',
  'Aktualisieren': 'Refresh',
  'Rack {0}': 'Rack {0}',
  'Status wird von Auto Farm verwaltet': 'Status is managed by Auto Farm',

  /* ── Setup wizard ── */
  'Willkommen': 'Welcome',
  'Überspringen →': 'Skip →',
  'Willkommen bei': 'Welcome to',
  'Bambu-Drucker verbinden (IP, Seriennummer, Access-Code)': 'Connect Bambu printer (IP, serial number, access code)',
  'OTTOeject/Klipper-Erreichbarkeit prüfen': 'Check OTTOeject/Klipper reachability',
  'Regal konfigurieren (Anzahl, Fächer, Fachhöhe)': 'Configure rack (count, slots, slot height)',
  'Homing-Datei für den Auswurf erstellen': 'Create homing file for ejection',
  "Los geht's →": "Let's go →",
  '✓ Drucker bereits konfiguriert:': '✓ Printer already configured:',
  'Bambu Lab Drucker verbinden. Access-Code & Seriennummer findest du am Druckerdisplay unter Einstellungen → WLAN.':
    "Connect a Bambu Lab printer. You'll find the access code & serial number on the printer display under Settings → WLAN.",
  'Name (z. B. Bambu X1C)': 'Name (e.g. Bambu X1C)',
  'IP-Adresse (192.168.1.100)': 'IP address (192.168.1.100)',
  'Seriennummer (z. B. 00M…)': 'Serial number (e.g. 00M…)',
  'Access-Code': 'Access code',
  'Teste…': 'Testing…',
  "Verbindung testen": 'Test connection',
  '✓ Verbindung erfolgreich': '✓ Connection successful',
  'Verbindung fehlgeschlagen': 'Connection failed',
  '← Zurück': '← Back',
  'Weiter →': 'Next →',
  'Speichere…': 'Saving…',
  'Drucker speichern →': 'Save printer →',
  '✓ OTTOeject konfiguriert:': '✓ OTTOeject configured:',
  'Das OTTOeject läuft über Klipper/Moonraker. Gib die Moonraker-Adresse an (Standard-Port 7125).':
    'The OTTOeject runs via Klipper/Moonraker. Enter the Moonraker address (default port 7125).',
  'Name (z. B. OTTOeject)': 'Name (e.g. OTTOeject)',
  'IP-Adresse (192.168.1.101)': 'IP address (192.168.1.101)',
  'Port (7125)': 'Port (7125)',
  '✓ OTTOeject erreichbar': '✓ OTTOeject reachable',
  'nicht erreichbar': 'not reachable',
  'OTTOeject speichern →': 'Save OTTOeject →',
  'Fächer/Regal': 'Slots/rack',
  'Gesamt: {0} Fächer · bis {1} mm Objekthöhe je Fach': 'Total: {0} slots · up to {1} mm object height per slot',
  'Regal speichern →': 'Save rack →',
  'Für den Auswurf braucht die Farm eine Homing-Datei (G28 + Z200), die vor dem Greifen an den Drucker gesendet wird.':
    'For ejection the farm needs a homing file (G28 + Z200) that is sent to the printer before gripping.',
  '✓ Homing-Datei vorhanden': '✓ Homing file present',
  'Erstelle…': 'Creating…',
  'Homing-Datei erstellen': 'Create homing file',
  'und im': 'and in the',

  /* ── System ── */
  'Darstellung': 'Appearance',
  'Farbschema der Oberfläche. Wird auf diesem Gerät gespeichert.': 'Interface color scheme. Saved on this device.',
  'Push aktiviert — du bekommst jetzt Benachrichtigungen': "Push enabled — you'll now receive notifications",
  'Aktivierung fehlgeschlagen': 'Activation failed',
  'Push deaktiviert': 'Push disabled',
  'Server-Push nicht verfügbar (Abhängigkeiten fehlen)': 'Server push not available (dependencies missing)',
  'Kein Gerät registriert — auf diesem Gerät „Push aktivieren" erneut antippen (über HTTPS).':
    'No device registered — tap "Enable push" again on this device (over HTTPS).',
  'Test gesendet ({0} Gerät(e))': 'Test sent ({0} device(s))',
  'unbekannter Fehler': 'unknown error',
  'Zustellung an {0} Gerät(e) fehlgeschlagen — {1}': 'Delivery to {0} device(s) failed — {1}',
  'Test fehlgeschlagen': 'Test failed',
  'Push-Benachrichtigungen': 'Push notifications',
  'Erhalte auf diesem Gerät Push-Meldungen bei „fertig / Fehler / Eingriff nötig" — auch als Home-Screen-App (iOS 16.4+).':
    'Receive push messages on this device for "done / error / intervention needed" — even as a home-screen app (iOS 16.4+).',
  'Dieser Browser/dieses Gerät unterstützt keine Web-Push-Benachrichtigungen.': 'This browser/device does not support web push notifications.',
  'Server-seitiger Push ist nicht verfügbar (Abhängigkeiten fehlen). Nach dem nächsten Image-Update aktiv.':
    'Server-side push is not available (dependencies missing). Active after the next image update.',
  'Aktiviere…': 'Enabling…',
  'Push aktivieren': 'Enable push',
  'Test senden': 'Send test',
  'Deaktivieren': 'Disable',
  'Versionscheck fehlgeschlagen — GitHub/Registry nicht erreichbar?': 'Version check failed — GitHub/registry unreachable?',
  'Fehler {0}': 'Error {0}',
  'Backup exportiert': 'Backup exported',
  'Export fehlgeschlagen: {0}': 'Export failed: {0}',
  'Backup wiederhergestellt (v{0}, exportiert: {1})': 'Backup restored (v{0}, exported: {1})',
  'Import fehlgeschlagen: {0}': 'Import failed: {0}',
  'Darstellung, Versionsverwaltung & Updates': 'Appearance, version management & updates',
  'Release-Kanal': 'Release channel',
  'Stabile Releases': 'Stable releases',
  'Installiert': 'Installed',
  'Neueste': 'Latest',
  'Kanal': 'Channel',
  'Beta-Update verfügbar': 'Beta update available',
  'Update verfügbar — v{0}': 'Update available — v{0}',
  'Beta ist aktuell': 'Beta is up to date',
  'v{0} wird gerade gebaut (dauert 3–8 Minuten) — danach erneut prüfen.':
    'v{0} is being built right now (takes 3–8 minutes) — check again afterwards.',
  'App ist aktuell (v{0})': 'App is up to date (v{0})',
  'Beta wird installiert/gewechselt': 'Installing/switching beta',
  'Update läuft': 'Update running',
  ' — App startet neu, bitte warten…': ' — app is restarting, please wait…',
  'Fertig — Seite wird neu geladen…': 'Done — reloading the page…',
  'Kein Docker-Socket — Update auf dem Server ausführen:': 'No Docker socket — run the update on the server:',
  'Schließen': 'Close',
  'Kein Docker-Socket erkannt — Ein-Klick-Update ist nicht möglich. In der Compose-Datei':
    'No Docker socket detected — one-click update is not possible. In the compose file',
  'in den App-Container mounten (siehe': 'mount it into the app container (see',
  'Prüfe…': 'Checking…',
  'Auf Updates prüfen': 'Check for updates',
  'Aktualisiert…': 'Updating…',
  'Beta installieren / wechseln': 'Install / switch beta',
  'Update installieren': 'Install update',
  'Neu installieren': 'Reinstall',
  'Trotzdem neu installieren / Kanal wechseln': 'Reinstall anyway / switch channel',
  '⚠ Vor dem Update ein Backup machen': '⚠ Make a backup before updating',
  'Ein Update kann Einstellungen verändern. Exportiere zur Sicherheit zuerst ein Backup deiner Konfiguration (Geräte, Rack, Sequenzen, Zeitpläne) — dann erst aktualisieren.':
    'An update can change settings. To be safe, first export a backup of your configuration (devices, rack, sequences, schedules) — only then update.',
  '↓ Backup exportieren': '↓ Export backup',
  'Verstanden — Beta installieren / wechseln': 'Understood — install / switch beta',
  'Verstanden — jetzt aktualisieren': 'Understood — update now',
  'Updates laufen': 'Updates run',
  'nur auf Knopfdruck': 'only at the push of a button',
  '— kein automatisches Update im Hintergrund. Ein Klick zieht das gewählte Kanal-Image (':
    '— no automatic background update. One click pulls the selected channel image (',
  ' bzw.': ' or',
  ') und startet die App neu (auch der Kanalwechsel). Voraussetzung: Docker-Socket gemountet (siehe Compose).':
    ') and restarts the app (including the channel switch). Requirement: Docker socket mounted (see compose).',
  'Sichert die': 'Backs up the',
  'komplette Konfiguration': 'complete configuration',
  'als JSON: Geräte, Drucker-/Kamera-/HA-Einstellungen, Drucker-Geometrie, Profile, Sequenzen, Farm-Einstellungen, Regal, Projekte, AMS-Zuordnungen, Filamente & Sprachpakete.':
    'as JSON: devices, printer/camera/HA settings, printer geometry, profiles, sequences, farm settings, rack, projects, AMS assignments, filaments & language packs.',
  'Zugangsdaten (Drucker-Access-Code, Home-Assistant-Token, Steckdosen-Passwort) sind standardmäßig NICHT enthalten. Beim Einspielen bleiben die vorhandenen erhalten.':
    'Credentials (printer access code, Home Assistant token, smart plug password) are NOT included by default. Restoring keeps the existing ones.',
  'Zugangsdaten mitsichern (für einen Umzug auf ein neues Gerät)': 'Include credentials (for moving to a new device)',
  'Passwort (mind. 8 Zeichen, empfohlen)': 'Password (min. 8 characters, recommended)',
  'Die Zugangsdaten werden mit diesem Passwort verschlüsselt. Ohne das Passwort lässt sich das Backup nur ohne Zugangsdaten einspielen.':
    'The credentials are encrypted with this password. Without the password the backup can only be restored without credentials.',
  '⚠ Ohne Passwort stehen die Zugangsdaten im Klartext in der Datei. Sicher aufbewahren und nicht teilen.':
    '⚠ Without a password the credentials are stored in plain text in the file. Keep it safe and do not share it.',
  'Die Zugangsdaten in diesem Backup sind verschlüsselt. Passwort eingeben — oder ohne Zugangsdaten einspielen.':
    'The credentials in this backup are encrypted. Enter the password — or restore without credentials.',
  'Backup-Passwort': 'Backup password',
  'OrcaSlicer-Plugin': 'OrcaSlicer plugin',
  'Prüft Drucke direkt nach dem Slicen gegen deine Farm (Arm-Kollision, Regalhöhe, Spulen), schickt sie mit „Senden“ in die Warteschlange und zeigt Farm und Drucker in einem eigenen Tab in OrcaSlicer (ab 2.5).':
    'Checks prints against your farm right after slicing (arm collision, rack height, spools), adds them to the queue with “Send” and shows farm and printer in a tab of its own in OrcaSlicer (2.5 or later).',
  '↓ Plugin herunterladen': '↓ Download plugin',
  'Was die KI abfragt (auch Dateinamen, Log und Kamerabild), geht an den Anbieter deines KI-Programms. Printloom selbst baut dafür keine Verbindung ins Internet auf.': 'Whatever the AI requests (including file names, log and camera image) goes to the provider of your AI program. Printloom itself does not open an internet connection for this.',
  'KI-Zugriff': 'AI access',
  'Claude Code und andere KI-Programme verbinden und festlegen, was sie dürfen.': 'Connect Claude Code and other AI programs and decide what they may do.',
  'Verbindung (MCP)': 'Connection (MCP)',
  'Rechte der KI': 'What the AI may do',
  'Gesperrt: Die KI sieht den Bereich nicht. Lesen: Sie darf nachsehen. Ändern: Sie darf auch eingreifen, das schließt Lesen ein. Änderungen gelten sofort.': 'Locked: the AI does not see the area. Read: it may look. Change: it may also act, which includes reading. Changes apply immediately.',
  'Oben ist „Nur lesen“ gewählt: „Ändern“ wirkt erst mit „Lesen und steuern“.': '“Read only” is selected above: “Change” only takes effect with “Read and control”.',
  'Bereich': 'Area',
  'Lesen': 'Read',
  'Ändern': 'Change',
  'Farm-Status': 'Farm status',
  'Läuft, pausiert oder gestört, Greifer und Druckbett': 'Running, paused or faulty, gripper and print bed',
  'Farm anhalten': 'Halt the farm',
  'Pausieren, stoppen und Notaus auslösen': 'Pause, stop and trigger the emergency stop',
  'Farm starten und fortsetzen': 'Start and resume the farm',
  'Drucker und Arm bewegen sich. Die Sperren der Farm gelten weiter.': 'Printer and arm move. The safety checks of the farm still apply.',
  'Lesen: Jobs und laufender Druck. Ändern: einreihen (braucht auch „Dateien und Ordner“), umsortieren, wiederholen, entfernen.': 'Read: jobs and the running print. Change: add (also needs “Files and folders”), reorder, retry, remove.',
  'Dateien und Ordner': 'Files and folders',
  'Lesen: Dateinamen, Platten, Druckzeit, Filament. Ändern: Ordner anlegen und Dateien verschieben. Löschen geht nie.': 'Read: file names, plates, print time, filament. Change: create folders and move files. Deleting is never possible.',
  'Dateien hochladen': 'Upload files',
  'Neue Druckdateien in die Bibliothek legen': 'Add new print files to the library',
  'Name, Modell, Temperaturen, laufender Druck, geladenes Filament': 'Name, model, temperatures, running print, loaded filament',
  'Einzelne Bilder der Druckerkamera': 'Single pictures from the printer camera',
  'Fächer mit den Namen der Teile, leere Platten': 'Slots with the names of the parts, empty plates',
  'Fertige und fehlgeschlagene Drucke mit Dateinamen': 'Finished and failed prints with file names',
  'Farm-Log': 'Farm log',
  "Direkt drucken": "Print directly",
  "Sendet eine Datei sofort an den Drucker, ohne Warteschlange und Auswerfen. Ab Werk gesperrt. Das Druckbett muss leer sein.": "Sends a file to the printer at once, without queue and ejecting. Locked by default. The print bed must be empty.",
  "An diesen Drucker wird gerade eine Datei gesendet — einen Moment warten": "A file is just being sent to this printer — wait a moment",
  'Letzte Meldungen der Farm, auch zu Dateien, Drucker und Regal': 'Latest messages of the farm, including files, printer and rack',
  'Die Rechte gelten für den Zugriff mit dem Schlüssel. Ein KI-Programm, das auf deinem Rechner selbst Befehle ausführt, könnte Printloom im Heimnetz auch ohne Schlüssel ansprechen, solange keine Anmeldung davor sitzt.': 'These rights apply to access with the key. An AI program that runs commands on your computer could also reach Printloom in your home network without the key, as long as there is no login in front of it.',
  'Zielordner nicht gefunden': 'Target folder not found',
  'Kopiert': 'Copied',
  'Kopieren nicht möglich — Text antippen und von Hand kopieren': 'Copying is not possible — tap the text and copy it by hand',
  'Verbindet Claude Code und andere KI-Programme mit Printloom: Status, Warteschlange, Regal und Kamera lesen, Druckdateien hochladen und einreihen, Ordner anlegen, Dateien verschieben, Farm starten und anhalten.': 'Connects Claude Code and other AI programs to Printloom: read status, queue, rack and camera, upload and queue print files, create folders, move files, start and stop the farm.',
  'Erneut versuchen': 'Try again',
  'Nur lesen': 'Read only',
  'Lesen und steuern': 'Read and control',
  "Die KI kann jetzt Drucke starten und die Farm fahren lassen. Es gelten dieselben Sperren wie in der Oberfläche. Einen Notaus lösen oder den Greifer als leer bestätigen kannst nur du. Das Druckbett darf sie nur freigeben, wenn du es unten erlaubst.": "The AI can now start prints and run the farm. The same safety locks apply as in the web interface. Only you can release an emergency stop or confirm that the gripper is empty. It may release the print bed only if you allow it below.",
  "KI darf das Druckbett freigeben": "AI may release the print bed",
  "Ab Werk gesperrt. Die KI bewegt Bett und Druckkopf, sieht mit der Kamera nach und bestätigt eine leere Platte. Braucht auch „Kamerabild“.": "Locked by default. The AI moves the bed and print head, looks through the camera and confirms an empty plate. Also needs “Camera image”.",
  "Druckbett-Prüfung": "Print bed check",
  "Die KI fährt das Bett auf die Prüfhöhe, vergleicht das Kamerabild mit dem Referenzbild und bestätigt nur eine sichtbar leere Platte. Nur für Bambu Lab X1, X1C und X1E.": "The AI moves the bed to the check height, compares the camera picture with the reference picture and confirms only a visibly empty plate. Only for Bambu Lab X1, X1C and X1E.",
  "Referenzbild, Prüfhöhe {0} mm": "Reference picture, check height {0} mm",
  "Noch keine Prüfhöhe festgelegt: Die KI bekommt nur ein Foto, das Bett bewegt sich nicht, und bestätigen kann sie nichts.": "No check height set yet: the AI only gets a photo, the bed does not move, and the AI cannot confirm anything.",
  "Prüfhöhe festlegen: Stell dich an den Drucker. Es liegt nur die leere Platte darin, und der Arm steht draußen. Wähle die Höhe, bei der die Kamera die ganze Platte zeigt. Kleinere Zahl = Bett weiter oben.": "Set the check height: stand next to the printer. Only the empty plate is in it, and the arm is outside. Choose the height at which the camera shows the whole plate. Smaller number = bed further up.",
  "Prüfhöhe in mm ({0} bis {1})": "Check height in mm ({0} to {1})",
  "Nur, wenn du vor dem Drucker stehst und nichts außer der leeren Platte darin ist: Das Bett fährt hoch. Etwa eine Minute lang die Hände aus dem Drucker halten.": "Only if you stand in front of the printer and nothing but the empty plate is in it: the bed moves up. Keep your hands out of the printer for about a minute.",
  "Fährt und fotografiert…": "Moving and taking a photo…",
  "Anfahren und fotografieren": "Move there and take a photo",
  "Neues Foto bei {0} mm": "New photo at {0} mm",
  "Als Referenzbild speichern": "Save as reference picture",
  "Referenzbild gespeichert": "Reference picture saved",
  "Protokoll der Bestätigungen": "Log of confirmations",
  "OTTOeject antwortet nicht — ob der Arm steht, ist unbekannt": "OTTOeject does not answer — it is unknown whether the arm is standing still",
  "Noch keine Bestätigung durch die KI.": "No confirmation by the AI yet.",
  "von KI bestätigt": "confirmed by AI",
  "Laut Printloom liegt noch ein Druck auf dem Bett — erst entnehmen und bestätigen": "According to Printloom a print is still on the bed — remove it and confirm first",
  "Der Drucker ist nicht referenziert — erst am Drucker referenzieren (Home)": "The printer is not homed — home it at the printer first",
  "Die Druckbett-Prüfung gibt es nur für Bambu Lab X1, X1C und X1E": "The print bed check is only available for Bambu Lab X1, X1C and X1E",
  'Schlüssel endet auf …{0}': 'Key ends in …{0}',
  'Der bisherige Schlüssel gilt danach nicht mehr. Verbundene Programme brauchen den neuen.': 'The current key stops working. Connected programs need the new one.',
  'Neuen Schlüssel erzeugen': 'Create new key',
  'Schlüssel erzeugen': 'Create key',
  'Der Schlüssel steht in den Texten unten und ist nur jetzt zu sehen. Wer ihn hat, kann Printloom über die KI bedienen.': 'The key is part of the texts below and is visible only now. Anyone who has it can operate Printloom through an AI.',
  'Claude Code: im Terminal ausführen': 'Claude Code: run in the terminal',
  'Andere KI-Programme (Streamable HTTP)': 'Other AI programs (Streamable HTTP)',
  '<KEY> durch deinen Schlüssel ersetzen.': 'Replace <KEY> with your key.',
  'Das KI-Programm muss Printloom unter dieser Adresse direkt erreichen. Hinter einer Anmeldung wie authentik die Adresse im Heimnetz nehmen.': 'The AI program must be able to reach Printloom directly at this address. Behind a login such as authentik, use the address on your home network.',
  'In OrcaSlicer: Plugins → „Lokales Plugin installieren“ → diese Datei.':
    'In OrcaSlicer: Plugins → “Install local plugin” → this file.',
  'Im neuen Tab „Printloom“ die Adresse dieser Seite eintragen (hinter authentik: Benutzer + App-Passwort).':
    'Enter the address of this page in the new “Printloom” tab (behind authentik: user + app password).',
  'Für „Senden“ und „Drucken“: Einstellungen → Entwickler → Experimentelle Funktionen → „Drucker-Agenten anstelle von Druck-Hosts verwenden“, dann im Drucker-Profil (Grundlegende Informationen → Erweiterte Einstellungen) als „Drucker-Agent“ „Printloom“ wählen.':
    'For “Send” and “Print”: Preferences → Developer → Experimental Features → “Use printer agents instead of print hosts”, then pick “Printloom” as “Printer Agent” in the printer profile (Basic information → Advanced).',
  'Einspielen': 'Restore',
  'Ohne Zugangsdaten einspielen': 'Restore without credentials',
  'Zugangsdaten eingespielt.': 'Credentials restored.',
  'Zugangsdaten NICHT eingespielt (kein Passwort) — die vorhandenen bleiben.':
    'Credentials NOT restored (no password) — the existing ones remain.',
  'Das Backup enthält keine Zugangsdaten — die vorhandenen bleiben.':
    'The backup contains no credentials — the existing ones remain.',
  'Passwort falsch — nichts eingespielt.': 'Wrong password — nothing was restored.',
  '↑ Backup importieren': '↑ Import backup',

  /* ── Datei-Browser: Multi-Plate-Dropdown ── */
  '{0} Platten': '{0} plates',
  'Diese Datei enthält {0} Platten — aufklappen für Einzeldruck': 'This file contains {0} plates — expand for per-plate printing',
  'Lade Platten…': 'Loading plates…',
  'Keine Platten-Infos in der Datei gefunden': 'No plate info found in the file',
  'Druckzeit dieser Platte': 'Print time of this plate',
  'Objekthöhe dieser Platte': 'Object height of this plate',
  'Nur diese Platte in die Auto-Farm-Queue legen': 'Add only this plate to the Auto Farm queue',
  '▶ Drucken': '▶ Print',
  'Platte {0}: {1}': 'Plate {0}: {1}',
  'Platte {0} in die Queue gelegt': 'Plate {0} added to the queue',

  /* ── System: native Linux-Installation ── */
  'Native Installation ohne Docker — Updates laufen per SSH-Befehl auf dem Gerät:':
    'Native installation without Docker — updates run via SSH command on the device:',

  /* ── System: Kamera-Energiesparmodus ── */
  'Kamera': 'Camera',
  'Kamera komplett deaktivieren (Energiesparmodus)': 'Disable camera completely (power-saving mode)',
  'Kamera ist komplett deaktiviert (Energiesparmodus)': 'Camera is completely disabled (power-saving mode)',
  'Schaltet den Kamera-Transcoder (ffmpeg) vollständig ab — Live-Bild und Drucker-Snapshots sind dann aus. Empfohlen für schwache Geräte wie Raspberry Pi: der Live-Stream kostet sonst mehrere CPU-Kerne. Externe Webcams (HTTP-URL) funktionieren weiter. Bei Neuinstallationen ist die Kamera standardmäßig deaktiviert.':
    'Completely turns off the camera transcoder (ffmpeg) — live view and printer snapshots are then off. Recommended for low-power devices like a Raspberry Pi: the live stream otherwise costs several CPU cores. External webcams (HTTP URL) keep working. On fresh installations the camera is disabled by default.',
  'Ein bereits laufender Kamera-Stream wird sofort beendet. Das Kamera-Panel im Auto-Farm-Dashboard zeigt einen Hinweis statt des Livebilds.':
    'An already running camera stream is stopped immediately. The camera panel on the Auto Farm dashboard shows a notice instead of the live view.',

  /* ── Netzwerk-Suche (Discovery) + Bauraumlüfter ── */
  "Netzwerk durchsuchen": 'Scan network',
  'Netzwerk nach Bambu-Druckern (SSDP) und Klipper/Moonraker durchsuchen': 'Scan the network for Bambu printers (SSDP) and Klipper/Moonraker',
  'Suche…': 'Scanning…',
  'Suche im Netzwerk…': 'Scanning network…',
  "Drucker im Netzwerk suchen": 'Find printer on the network',
  "OTTOeject im Netzwerk suchen": 'Find OTTOeject on the network',
  'Gefundene Geräte': 'Discovered devices',
  'ausblenden': 'hide',
  'Suche fehlgeschlagen': 'Scan failed',
  'Nichts gefunden. In Docker (Bridge-Netz) kommen SSDP-Broadcasts nicht am Container an — nutze „network_mode: host" oder trage den Drucker manuell ein.':
    'Nothing found. In Docker (bridge network) SSDP broadcasts do not reach the container — use "network_mode: host" or add the printer manually.',
  'Kein Bambu gefunden — bitte manuell eintragen. (In Docker-Bridge-Netzen kommt SSDP nicht an.)':
    'No Bambu found — please enter manually. (In Docker bridge networks SSDP does not arrive.)',
  'Kein Klipper/Moonraker gefunden — bitte manuell eintragen.': 'No Klipper/Moonraker found — please enter manually.',
  'Seriennummer nicht ermittelt (Port-Scan) — bitte manuell': 'Serial number not detected (port scan) — please enter manually',
  'Seriennummer manuell nötig': 'Serial number needed manually',
  'Access-Code wird nie mitgesendet — den trägst du selbst ein.': 'The access code is never broadcast — you enter it yourself.',
  'Printloom läuft in einem Docker-Bridge-Netz und sieht dein LAN nicht automatisch (die erkannte IP ist die Container-Adresse 172.x). Gib dein LAN-Subnetz ein und suche erneut — oder nutze „network_mode: host".':
    'Printloom is running in a Docker bridge network and cannot see your LAN automatically (the detected IP is the container address 172.x). Enter your LAN subnet and scan again — or use "network_mode: host".',
  'Printloom läuft in einem Docker-Bridge-Netz und sieht dein LAN nicht automatisch. Gib dein LAN-Subnetz ein und suche erneut — oder nutze „network_mode: host".':
    'Printloom is running in a Docker bridge network and cannot see your LAN automatically. Enter your LAN subnet and scan again — or use "network_mode: host".',
  '(erste drei Zahlen deiner LAN-IP)': '(first three numbers of your LAN IP)',
  'Erneut suchen': 'Scan again',

  /* ── Historie + Crash-Warnung + Queue ── */
  'Historie': 'History',
  'anzeigen': 'show',
  'Status': 'Status',
  'Start': 'Start',
  'Ende': 'End',
  'Dauer': 'Duration',
  'Geborgen': 'Recovered',
  'Alle abgeschlossenen Druck-Jobs mit Datum, Anfangs- und End-Uhrzeit.': 'All completed print jobs with date, start and end time.',
  'Noch keine abgeschlossenen Drucke.': 'No completed prints yet.',
  '{0} fertig — ausgeblendet': '{0} done — hidden',
  'Historie öffnen →': 'Open history →',
  'Mögliche Kollision mit dem OTTOeject-Arm — klicken für Details': 'Possible collision with the OTTOeject arm — click for details',
  'Kollisions-Check nicht möglich (kein G-code in der Datei oder unlesbar) — vor dem Einreihen selbst prüfen': 'Collision check not possible (no G-code in the file, or unreadable) — check it yourself before queueing',
  'Wahrscheinliche Kollision mit dem OTTOeject-Arm': 'Likely collision with the OTTOeject arm',
  'Oberhalb von {0} mm Höhe ragt der Druck bei Z={1} mm auf X={2} mm in die seitliche Randzone (0–{3} mm bzw. {4}–{5} mm). Dort fährt der OTTOeject-Arm beim Auswerfen und Einlagern entlang — beim Druck dieser Datei kommt es sehr wahrscheinlich zu einem Crash.':
    'Above {0} mm height the print reaches X={2} mm at Z={1} mm into the side margin (0–{3} mm or {4}–{5} mm). The OTTOeject arm travels there when ejecting and storing — printing this file will very likely cause a crash.',
  'Geprüft wird der gesamte G-code (inkl. Verfahrwege): oberhalb von {0} mm Höhe darf kein X-Wert unter {1} mm oder über {2} mm liegen. Verschiebe das Objekt zur Bettmitte oder halte in der Randzone unter {0} mm Höhe.':
    'The entire G-code is checked (incl. travel moves): above {0} mm height no X value may be below {1} mm or above {2} mm. Move the object toward the bed center or keep anything in the margin zone below {0} mm height.',

  /* ── Release-Kanal-Toggle + History-Requeue + Backup ── */
  'Beta ist NICHT stabil und kann Fehler enthalten — Nutzung auf eigene Gefahr. Vor dem Wechsel ein Backup exportieren.':
    'Beta is NOT stable and may contain bugs — use at your own risk. Export a backup before switching.',
  'Stabile Releases — empfohlen für den Produktivbetrieb.': 'Stable releases — recommended for production use.',
  'Stabil': 'Stable',
  'Entwicklung': 'Development',
  '„{0}" in die Warteschlange gelegt': '"{0}" added to the queue',
  'In die Warteschlange legen fehlgeschlagen': 'Adding to the queue failed',
  'Datei nicht mehr verfügbar': 'File no longer available',
  '+ Warteschlange': '+ Queue',
  'Dieses Modell erneut in die Warteschlange legen': 'Add this model to the queue again',
  "Bauraumlüftung dauerhaft aus": 'Keep chamber fan off',
  'Prüft laufend über die MQTT-Verbindung und schaltet den Bauraumlüfter (P3) aus, sobald er anläuft.':
    'Continuously checks via the MQTT connection and turns the chamber fan (P3) off whenever it starts.',

  /* ── Configuration ── */
  'Geräte': 'Devices',
  'Kameras': 'Cameras',
  'Allgemein': 'General',
  'Sprachpaket „{0}" importiert.': 'Language pack "{0}" imported.',
  'Pack importieren': 'Import pack',
  'Einstellungen gespeichert.': 'Settings saved.',
  'Homing-Datei erstellt.': 'Homing file created.',
  'Farm-Einstellungen': 'Farm settings',
  'Drucker-Poll, Mindestdruckzeit, AMS, Homing-Datei': 'Printer poll, minimum print time, AMS, homing file',
  'Drucker-Poll (Sekunden)': 'Printer poll (seconds)',
  'Mindestdruckzeit (Minuten)': 'Minimum print time (minutes)',
  '(deaktiviert)': '(disabled)',
  'min': 'min',
  'Homing-Datei (G28 + Z200)': 'Homing file (G28 + Z200)',
  '↺ Neu erstellen': '↺ Recreate',
  '+ Erstellen': '+ Create',
  'Generiert eine .3mf mit G28+Z200 — im Sequenzeditor als ⇫ Homing verwenden':
    'Generates a .3mf with G28+Z200 — use as ⇫ Homing in the sequence editor',
  'Regal gespeichert.': 'Rack saved.',
  'Größe, Fach-Höhen, Magazin-Fach und Platten-Anzahl pro Rack': 'Size, slot heights, magazine slot and plate count per rack',
  'Fächer/Rack': 'Slots/rack',
  'Fach-Höhe (mm)': 'Slot height (mm)',
  'Höhen-Toleranz (%)': 'Height tolerance (%)',
  '— Sicherheitspuffer': '— safety buffer',
  'z.B. 100 mm → {0} mm effektiv': 'e.g. 100 mm → {0} mm effective',
  'Fach in jedem Rack (Standard: 7)': 'Slot in each rack (default: 7)',
  'Platten pro Magazin': 'Plates per magazine',
  '— feste Sollzahl': '— fixed target count',
  'Fest je Magazin. „↺ Reset" (Regal-Ansicht) und Auffüllen stellen genau diese Zahl wieder her; sie bildet auch die Obergrenze im Magazin-Badge. Farm leert Rack 1 zuerst, dann 2, dann 3 usw.':
    'Fixed per magazine. "↺ Reset" (rack view) and refill restore exactly this number; it is also the upper limit in the magazine badge. Farm empties rack 1 first, then 2, then 3, etc.',
  'Farm leert Rack 1 zuerst, dann 2, dann 3 usw.': 'Farm empties rack 1 first, then 2, then 3, etc.',
  '= {0} gesamt': '= {0} total',
  'z. B. 00M…': 'e.g. 00M…',
  'Kameras (AutoFarm)': 'Cameras (AutoFarm)',
  'Erst unter „Geräte" einen Bambu-Drucker anlegen — dann hier die Kameras konfigurieren.':
    'First add a Bambu printer under "Devices" — then configure the cameras here.',
  'Oben (Bambu / quer)': 'Top (Bambu / landscape)',
  'Unten (hochkant)': 'Bottom (portrait)',
  "X1C-Kamera über Home Assistant": 'X1C camera via Home Assistant',
  ' — für die eingebaute Cam (oben). Wird in AutoFarm automatisch als „Oben"-Kamera genutzt.':
    ' — for the built-in cam (top). Used automatically as the "Top" camera in AutoFarm.',
  'HA-URL': 'HA URL',
  'Entity-ID': 'Entity ID',
  'Token': 'Token',
  '•••••• (gesetzt — leer lassen zum Behalten)': '•••••• (set — leave empty to keep)',
  'Long-Lived Access Token aus HA': 'Long-Lived Access Token from HA',
  'Testen': 'Test',
  'prüfe …': 'checking …',
  'erst speichern, dann testen': 'save first, then test',
  'HA-Kamera entfernen': 'Remove HA camera',
  'Typ wird automatisch erkannt — Port 8889 = WebRTC (<1 s), 8888/.m3u8 = HLS, sonst MJPEG.':
    'Type is auto-detected — port 8889 = WebRTC (<1 s), 8888/.m3u8 = HLS, otherwise MJPEG.',

  /* ── Navigation ── */
  'Nur .gcode / .3mf': 'Only .gcode / .3mf',
  'Upload fehlgeschlagen': 'Upload failed',
  'Hochladen…': 'Uploading…',
  'Hochgeladen': 'Uploaded',
  'Hier ablegen': 'Drop here',
  'Schnell-Upload': 'Quick upload',
  'Navigation': 'Navigation',
  'Update verfügbar': 'Update available',

  /* ── Steuerung (Control) ── */
  'Offline': 'Offline',
  'Klipper Konfiguration': 'Klipper configuration',
  'Nur lesend — Mainsail config/': 'Read-only — Mainsail config/',
  'Klicke „Laden" um die Konfigurationsdateien anzuzeigen.': 'Click "Load" to show the configuration files.',
  'Keine .cfg Dateien gefunden.': 'No .cfg files found.',
  'Kein Bambu Lab Gerät konfiguriert': 'No Bambu Lab device configured',
  '{0} — gesendet': '{0} — sent',
  '{0} — OK': '{0} — OK',
  'Ungültiger Z-Wert': 'Invalid Z value',
  'Notaus aktiviert': 'Emergency stop activated',
  'Düse: {0}°C (Ziel {1}°C)': 'Nozzle: {0}°C (target {1}°C)',
  'Bett: {0}°C (Ziel {1}°C)': 'Bed: {0}°C (target {1}°C)',
  'Notaus': 'Emergency stop',
  '▶ Betrieb fortsetzen': '▶ Resume operation',
  // Notaus-Baustein in der Kopfzeile (seit v1.1.43)
  'Fortsetzen': 'Resume',
  'Notaus: Arm sofort anhalten': 'Emergency stop: halt the arm immediately',
  // Regal-Formulare (seit v1.1.50)
  'Magazin R{0}: {1}': 'Magazine R{0}: {1}',
  'Nicht übernommen: {0}': 'Not applied: {0}',
  'leer': 'empty',
  'keine Zahl': 'not a number',
  'nur ganze Zahlen': 'whole numbers only',
  'mindestens {0}': 'at least {0}',
  'höchstens {0}': 'at most {0}',
  'Regal {0}: {1}': 'Rack {0}: {1}',
  'muss über den Fächern liegen (> {0}) oder 0 sein': 'must be above the slots (> {0}) or 0',
  // Verwaiste Drucker-Positionen (seit v1.1.54)
  'Positionen übernehmen?': 'Adopt positions?',
  // Positionsfelder nie 0 (seit v1.1.53)
  'Nicht gespeichert — Felder ohne Zahl: {0}': 'Not saved — fields without a number: {0}',
  // Geometrie mit Revision (seit v1.1.52)
  'Geometrie nicht gespeichert: {0}': 'Geometry not saved: {0}',
  'Die Geometrie wurde an anderer Stelle geändert. Diese Seite speichert nicht mehr, damit nichts überschrieben wird.': 'The geometry was changed elsewhere. This page no longer saves so that nothing gets overwritten.',
  // Backup und Geräte (seit v1.1.51)
  'Ohne passendes Gerät (Positionen im Drucker-Tab zuordnen): {0}.': 'Without a matching device (assign the positions in the Printer tab): {0}.',
  'Die Seite lädt gleich neu.': 'The page will reload shortly.',
  // Setup auf bestehender Anlage (seit v1.1.50)
  'Entfernen': 'Remove',
  'Nichts ändern — Regal und Geometrie bleiben, wie sie sind': 'Change nothing — rack and geometry stay as they are',
  'Überspringen': 'Skip',
  // Kaputte Dateien und Ladefehler (seit v1.1.48)
  'Datendatei unlesbar: {0}. Printloom hat nichts überschrieben und die Farm startet nicht, bis das geklärt ist.': 'Data file unreadable: {0}. Printloom has not overwritten anything, and the farm will not start until this is resolved.',
  'Zum Datenspeicher': 'Go to data storage',
  '„{0}“ wird durch die Vorgabe ersetzt. Die kaputte Fassung bleibt als Kopie liegen ({0}.broken-…). Was darin stand, ist danach in Printloom weg.': '“{0}” is replaced by the default. The broken version is kept as a copy ({0}.broken-…). Whatever it contained is gone from Printloom afterwards.',
  'Zurückgesetzt, Kopie: {0}': 'Reset, copy: {0}',
  'Datenspeicher': 'Data storage',
  'Alle Datendateien sind lesbar.': 'All data files are readable.',
  'unlesbar: {0}': 'unreadable: {0}',
  'Zurücksetzen (Kopie bleibt)': 'Reset (copy is kept)',
  'Aus einem Backup einspielen': 'Restore from a backup',
  'Warteschlange nicht geladen — erst neu laden': 'Queue not loaded — reload it first',
  'Warteschlange nicht geladen: {0}. Nichts wird gespeichert, bis sie geladen ist.': 'Queue not loaded: {0}. Nothing is saved until it has loaded.',
  'Erneut laden': 'Reload',
  'Nicht geladen: {0}. Änderungen hier werden nicht gespeichert — Seite neu laden.': 'Not loaded: {0}. Changes here are not saved — reload the page.',
  'Sequenzen nicht geladen: {0}. Nichts wird gespeichert, bis sie geladen sind.': 'Sequences not loaded: {0}. Nothing is saved until they have loaded.',
  'Datei {0} ist unlesbar — Printloom hat nichts überschrieben (System → Datenspeicher)': 'File {0} is unreadable — Printloom has not overwritten anything (System → Data storage)',
  // Platte nicht vergessen (seit v1.1.47)
  'Greifer-Inhalt unbekannt — bitte nachsehen': 'Gripper contents unknown — please check',
  'Druckbett leer': 'Build plate empty',
  'Auf dem Druckbett liegt laut Printloom eine leere Platte': 'According to Printloom there is an empty plate on the bed',
  'Auf dem Druckbett liegt laut Printloom ein fertiger Druck': 'According to Printloom there is a finished print on the bed',
  'Auf dem Druckbett liegt laut Printloom ein (laufender oder abgebrochener) Druck': 'According to Printloom there is a (running or cancelled) print on the bed',
  'Druckbett ist leer — bestätigen': 'Build plate is empty — confirm',
  'Laut letztem Stand liegt noch eine Platte im Greifer oder Drucker': 'According to the last state there is still a plate in the gripper or printer',
  // Startprüfung der Sequenz (seit v1.1.46)
  'Unbekannte Schritt-Art „{0}“ in „{1}“': 'Unknown step type “{0}” in “{1}”',
  'Schritt „{0}“: {1} ist keine Zahl ({2})': 'Step “{0}”: {1} is not a number ({2})',
  'Schritt „{0}“: unbekannte Printloom-Op „{1}“': 'Step “{0}”: unknown Printloom op “{1}”',
  'Der Zyklus braucht genau einen Schritt „Auf Druckende warten“ (gefunden: {0})': 'The cycle needs exactly one “Wait for print end” step (found: {0})',
  'Der Zyklus sendet keine Druckdatei (Schritt „Druckdatei senden“ fehlt)': 'The cycle sends no print file (the “Send print file” step is missing)',
  // Fehlerstrategie und Tore (seit v1.1.45)
  'Drucker nach mehreren Reconnects nicht erreichbar — der Druck läuft am Gerät weiter': 'Printer unreachable after several reconnects — the print keeps running on the printer',
  '„Platte auswerfen & weiter": Bett auf Z200, Tür öffnen, Platte auswerfen und ins Fach einlagern — dann startet der nächste Job automatisch. „Job überspringen" lässt die fehlgeschlagene Platte im Drucker; die Farm hält dann vor dem nächsten Einlegen an, bis du sie entnommen hast.': '“Eject plate & continue”: bed to Z200, open the door, eject the plate and store it in its slot — then the next job starts automatically. “Skip job” leaves the failed plate in the printer; the farm then stops before the next plate goes in, until you have removed it.',
  'Wiederholt wird nur, solange noch nichts gedruckt wurde (sonst druckt der zweite Versuch auf die Reste des ersten). Vorgabe: 0.': 'A retry only happens while nothing has been printed yet (otherwise the second attempt prints onto the remains of the first). Default: 0.',
  // Arm-Belegung und Direktdruck (seit v1.1.44)
  'Stresstest läuft — erst stoppen': 'Stress test running — stop it first',
  'Auto Farm läuft — erst pausieren oder stoppen': 'Auto Farm is running — pause or stop it first',
  'Auto Farm läuft — Drucker-Befehle erst nach dem Stopp': 'Auto Farm is running — printer commands only after stopping it',
  'Warnschwelle': 'Warning threshold',
  '⟳ Man.': '⟳ Man.',
  'Jetzt': 'Now',
  'Temperaturwarnung': 'Temperature warning',
  'Fortschritt': 'Progress',
  'Schicht {0} / {1}': 'Layer {0} / {1}',
  '{0} verbleibend': '{0} remaining',
  'Webcam': 'Webcam',
  'Eingebaute X1C-Kamera (LAN-Liveview muss am Drucker aktiv sein)': 'Built-in X1C camera (LAN live view must be enabled on the printer)',
  "Live stoppen": 'Stop live',
  "Live (X1C)": 'Live (X1C)',
  'URL ändern': 'Change URL',
  "Externe Kamera (MJPEG/HTTP). Für die eingebaute X1C-Kamera einfach „Live (X1C)“.":
    'External camera (MJPEG/HTTP). For the built-in X1C camera just use "Live (X1C)".',
  'X1C-Kamera nicht erreichbar': 'X1C camera not reachable',
  '„LAN-Modus Liveview" am Drucker aktivieren (Einstellungen → Allgemein), im selben Netz sein und sicherstellen, dass keine andere App (Bambu Studio / Handy-App) die Kamera belegt.':
    'Enable "LAN Mode Live View" on the printer (Settings → General), be on the same network and make sure no other app (Bambu Studio / phone app) is using the camera.',
  'Neu verbinden': 'Reconnect',
  'Stream-Verbindung abgebrochen': 'Stream connection dropped',
  'Verbinde mit Kamera …': 'Connecting to camera …',
  'Webcam nicht erreichbar': 'Webcam not reachable',
  'Keine Kamera aktiv': 'No camera active',
  "X1C Live starten": 'Start X1C live',
  'Externe URL': 'External URL',
  'Düsentemperatur': 'Nozzle temperature',
  'Betttemperatur': 'Bed temperature',
  'Auswerfen': 'Eject',
  'Einlegen': 'Load',
  'Einlagern in Fach': 'Store to slot',
  'Läuft:': 'Running:',
  'Z Kalibrierung': 'Z calibration',
  'Schrittweite (mm)': 'Step size (mm)',
  'Z Zielwert mm': 'Z target value mm',
  'Fahren': 'Move',
  'Einzel-Fach': 'Single slot',
  'Fach {0} einlagern': 'Store slot {0}',
  'Holen': 'Grab',
  'Einlagern': 'Store',
  'In Drucker': 'Into printer',
  'Aus Drucker': 'From printer',

  /* ── Sequence Editor ── */
  'OTTOeject Makro': 'OTTOeject macro',
  'OTTOeject GCode': 'OTTOeject GCode',
  'Bambu GCode': 'Bambu GCode',
  'Bambu Position Z': 'Bambu position Z',
  'Bambu Homing': 'Bambu homing',
  'Druckdatei senden': 'Send print file',
  'Auf Druckende warten': 'Wait for print end',
  'Bambu IDLE (alt)': 'Bambu IDLE (old)',
  'Feste Datei': 'Fixed file',
  'Warten (PAUSE)': 'Wait (PAUSE)',
  'Warten (FAILED)': 'Wait (FAILED)',
  'Fehler quit.': 'Clear error',
  'Wird ~1 Min vor Druckende vorgezogen': 'Brought forward ~1 min before print end',
  'Einzeln ausführen: {0}': 'Run individually: {0}',
  'Schritt aktivieren': 'Enable step',
  'Schritt deaktivieren': 'Disable step',
  'Parallel mit vorherigem Schritt ausführen': 'Run in parallel with previous step',
  'Bearbeiten': 'Edit',
  'Nach oben': 'Move up',
  'Nach unten': 'Move down',
  'Löschen': 'Delete',
  'Löschen ({0})': 'Delete ({0})',
  '{0} Datei(en) gelöscht': '{0} file(s) deleted',
  '{0} Datei(en) konnten nicht gelöscht werden': '{0} file(s) could not be deleted',
  'Schritt verschieben': 'Move step',
  'Bezeichnung': 'Label',
  'Datei-ID': 'File ID',
  '· Dateiliste → ID der hochgeladenen Homing-.3mf': '· File list → ID of the uploaded homing .3mf',
  'z.B. 3': 'e.g. 3',
  'Sendet diese Datei als echten Druckjob → Bambu meldet FINISH wenn fertig. Danach wait_print für zuverlässige Z200-Erkennung.':
    'Sends this file as a real print job → Bambu reports FINISH when done. Then wait_print for reliable Z200 detection.',
  'Makro-Name': 'Macro name',
  'GCode (an OTTOeject)': 'GCode (to OTTOeject)',
  'G-Code (an Bambu)': 'G-code (to Bambu)',
  'Ziel': 'Target',
  'Vorrat': 'Stock',
  '· blockiert bis Position erreicht — kein Delay nötig': '· blocks until position reached — no delay needed',
  'Wartezeit': 'Wait time',
  'Sekunden': 'Seconds',
  'Z-Höhe (mm)': 'Z height (mm)',
  'Feed (mm/min)': 'Feed (mm/min)',
  'Sendet G1 Z{0} F{1} + M400 als Mini-Druck und wartet, bis der Drucker FINISH meldet — also wirklich in Position ist (kein blinder Timer).':
    'Sends G1 Z{0} F{1} + M400 as a mini print and waits until the printer reports FINISH — i.e. is really in position (no blind timer).',
  'Mindestdauer G28+Z200': 'Minimum duration G28+Z200',
  'Wartet die verbleibende Zeit bis G28+Z200 fertig ist. Zeit der Zwischenschritte (Homen, Tür, Platte holen) wird automatisch abgezogen.':
    'Waits the remaining time until G28+Z200 is done. The time of the intermediate steps (homing, door, grab plate) is subtracted automatically.',
  'Timeout': 'Timeout',
  'Pollt MQTT bis gcode_state == PAUSE (= M400 U1 fertig, Drucker auf Z200 geparkt). Crash-Schutz: bei FAILED oder Timeout → Platte NICHT einlegen, Sequenz abgebrochen.':
    'Polls MQTT until gcode_state == PAUSE (= M400 U1 done, printer parked at Z200). Crash protection: on FAILED or timeout → do NOT load plate, sequence aborted.',
  "Vor Druckende vorziehen — startet ~1 Min vor Druckende (OTTOeject schon mal in Position)":
    'Bring forward before print end — starts ~1 min before print end (OTTOeject already in position)',
  'Bedingung': 'Condition',
  'Druckerstatus': 'Printer status',
  '↺ Standard': '↺ Default',
  'Keine Schritte — über + Hinzufügen ergänzen': 'No steps — add via + Add',
  '∥ gleichzeitig': '∥ simultaneously',
  '+ Hinzufügen:': '+ Add:',
  'Ziel-Fach des Jobs': "job's target slot",
  'Vorrat-Stapel (aus Regal-Einstellungen)': 'stock stack (from rack settings)',
  'R1 = Regal am Drucker — RACK=… wird beim Senden automatisch in die Geräte-Zählung übersetzt (Geräte-Macro zählt vom Homing-Punkt rechts)':
    'R1 = rack next to the printer — RACK=… is translated to the device numbering automatically on send (device macros count from the homing point on the right)',
  'Auf Z200 warten': 'Wait for Z200',
  'Sendet G28 + schnelles Z200 (F3000) als Mini-Druck — die Datei wird automatisch frisch erzeugt.':
    'Sends G28 + a fast Z200 (F3000) as a mini print — the file is regenerated automatically.',
  "Nicht warten — Drucker homet im Hintergrund, OTTOeject arbeitet parallel weiter (danach Schritt „Auf Z200 warten“ einplanen!)":
    'Don\'t wait — the printer homes in the background while the OTTOeject keeps working (add a "Wait for Z200" step afterwards!)',
  'Wartet, bis der im Hintergrund gestartete Homing-Druck fertig ist (Bett wirklich auf Z200) — gehört ans Ende des First Start, wenn beim Homing-Schritt „Nicht warten" aktiv ist.':
    'Waits until the homing print started in the background has finished (bed truly at Z200) — belongs at the end of First Start when the homing step has "Don\'t wait" enabled.',
  'Wartet nicht — Drucker homet im Hintergrund („Auf Z200 warten" holt das Ergebnis ab)':
    'Does not wait — the printer homes in the background ("Wait for Z200" picks up the result)',
  '▶ First Start — einmal beim Start-Knopf': '▶ First Start — once when you press Start',
  '↻ Zyklus — jeder Job': '↻ Cycle — every job',
  'Endet mit Platte im Greifer vor dem Drucker — Job 1 startet im Zyklus direkt HINTER dem Griff (alles davor entfällt).':
    'Ends with the plate in the gripper in front of the printer — job 1 starts in the cycle right AFTER the grab (everything before it is skipped).',
  'Job 1 überspringt alles bis inkl. diesem Griff (First Start übergibt) — ab Job 2 läuft der Zyklus komplett':
    'Job 1 skips everything up to and including this grab (First Start hands over) — from job 2 on the full cycle runs',
  'Kein aktiver Griff-Schritt im Zyklus — ab Job 2 wird KEINE neue Platte geholt! Der Zyklus-Griff ist keine Dopplung zum First Start: Job 1 überspringt ihn automatisch, ab Job 2 holt er die Platte. Bitte „Platte holen" wieder einfügen (Makro GRAB_FROM_RACK oder Printloom-Op „Aus Magazin holen").':
    'No active grab step in the cycle — from job 2 on, NO new plate will be fetched! The cycle grab is not a duplicate of First Start: job 1 skips it automatically, from job 2 on it fetches the plate. Please re-add "grab plate" (macro GRAB_FROM_RACK or Printloom op "Grab from magazine").',
  'First Start hat die Platte schon geholt und wartet vor dem Drucker (Tür offen). Beim 1. Job überspringt der Zyklus deshalb alles bis einschließlich diesem Griff und macht direkt danach weiter. Ab Job 2 läuft der Zyklus komplett — der Griff ist KEINE Dopplung.':
    'First Start already fetched the plate and waits in front of the printer (door open). On job 1 the cycle therefore skips everything up to and including this grab and continues right after it. From job 2 on the full cycle runs — the grab is NOT a duplicate.',
  "Sendet G28 + schnelles Z200 als Mini-Druck (Datei wird automatisch erzeugt) — mit „Nicht warten“ homet der Drucker im Hintergrund weiter":
    'Sends G28 + a fast Z200 as a mini print (file is generated automatically) — with “do not wait” the printer keeps homing in the background',
  'Holt das Ergebnis des im Hintergrund gestarteten Homings ab — Bett sicher auf Z200, dann geht es weiter':
    'Picks up the result of the background homing — bed safely at Z200, then the flow continues',
  'Bett per Roh-G-Code auf Z fahren (schnell, ohne Druck-Vorbereitung)':
    'Move the bed to Z via raw G-code (fast, no print preparation)',
  'Vorziehen': 'Run early',
  'Badge am Schritt: startet ~1 Min vor Druckende (nur im Zyklus wählbar) — z.B. Homen + vor Drucker fahren':
    'Badge on a step: starts ~1 min before the print ends (cycle only) — e.g. homing + moving to the printer',
  'Übergabe': 'Handover',
  'Grüne Marke im Zyklus: hier übergibt der First Start — der Griff des 1. Jobs wird übersprungen (Platte schon im Greifer)':
    'Green mark in the cycle: First Start hands over here — job 1 skips its grab (plate already in the gripper)',
  'Schritt gleichzeitig mit dem vorigen Schritt ausführen':
    'Run this step simultaneously with the previous one',
  'Ungültiges Format — seq_new / seq_next fehlen': 'Invalid format — seq_new / seq_next missing',
  'Ablauf des Auto Farms anpassen — Reihenfolge, Zeiten und Parallelausführung. Änderungen werden sofort gespeichert und beim nächsten Lauf verwendet.':
    'Customize the Auto Farm workflow — order, timings and parallel execution. Changes are saved immediately and used on the next run.',
  'Sequenzen aus JSON-Datei laden': 'Load sequences from JSON file',
  '↑ Import': '↑ Import',
  'Alle Sequenzen als JSON-Datei speichern': 'Save all sequences as a JSON file',
  '↓ Export': '↓ Export',
  'Läuft genau einmal beim Farm-Start. Standard: Drucker homet im Hintergrund auf Z200, währenddessen holt das OTTOeject schon die erste Platte und wartet vor dem Drucker — der Zyklus überspringt seinen Griff dann automatisch.':
    'Runs exactly once at farm start. Default: the printer homes to Z200 in the background while the OTTOeject already fetches the first plate and waits in front of the printer — the cycle then skips its own grab automatically.',
  "Wiederkehrender Ablauf für JEDEN Job. Mit der Uhr markierte Schritte starten ~1 Min vor Druckende.":
    'Recurring workflow for EVERY job. -marked steps start ~1 min before print end.',
  'Legende': 'Legend',
  'Klipper GCode': 'Klipper GCode',
  'Makro': 'Macro',
  'Warte Z200': 'Wait Z200',
  'Delay': 'Delay',
  'Homing': 'Homing',
  'Senden': 'Send',
  'Warten': 'Wait',
  'Optional': 'Optional',
  'Parallel': 'Parallel',
  'Aktiv/Inaktiv': 'Active/Inactive',
  'Drag-Handle': 'Drag handle',
  'G-Code an Bambu Lab via MQTT — fire-and-forget, kein Completion-Feedback':
    'G-code to Bambu Lab via MQTT — fire-and-forget, no completion feedback',
  'Raw GCode an OTTOeject (Klipper) — blockiert bis Position erreicht, kein Delay nötig':
    'Raw GCode to OTTOeject (Klipper) — blocks until position reached, no delay needed',
  'OTTOeject-Makro — {rack} = Rack-Nr, {slot} = Fach-Nr (z.B. GRAB_FROM_RACK RACK={rack} SLOT={slot})':
    'OTTOeject macro — {rack} = rack no., {slot} = slot no. (e.g. GRAB_FROM_RACK RACK={rack} SLOT={slot})',
  'Aktuelle Job-Druckdatei an den Bambu Lab senden': 'Send the current job print file to the Bambu Lab',
  'Per MQTT-Polling auf Druckende warten (FINISH) — hier läuft der 1-min Vorstart':
    'Wait for print end via MQTT polling (FINISH) — the 1-min pre-start runs here',
  'on = Schritt aktiv · off = deaktiviert (wird beim Ausführen übersprungen, bleibt in der Liste)':
    'on = step active · off = disabled (skipped during execution, stays in the list)',
  'Rechts am Schritt — Klicken und Ziehen zum freien Verschieben in der Liste':
    'On the right of the step — click and drag to move it freely in the list',

  /* ── File Library ── */
  'Vorschau anzeigen': 'Show preview',
  'Hochgeladen am {0} um {1} Uhr': 'Uploaded on {0} at {1}',
  'AMS-Analyse': 'AMS analysis',
  'Keine Filament-Info gefunden': 'No filament info found',
  'Filament fixieren': 'Pin filament',
  'Filamente & AMS-Zuordnung': 'Filaments & AMS mapping',
  'manuell': 'manual',
  'Manuell — wird beim Druck verwendet': 'Manual — used when printing',
  'Automatisch (Material + Farbe)': 'Automatic (material + color)',
  'Anderes Material — Druck pausiert': 'Different material — print pauses',
  '↺ Automatisch': '↺ Automatic',
  'Automatisch aus dem aktiven AMS gelernt + manuell · {0} Filament(e)':
    'Learned automatically from the active AMS + manual · {0} filament(s)',
  'Filamente (AMS + manuell)': 'Filaments (AMS + manual)',
  'Alle löschen': 'Clear all',
  '↻ Aus AMS aktualisieren': '↻ Refresh from AMS',
  'Lese AMS…': 'Reading AMS…',
  'Kein AMS erkannt — Drucker offline oder keine Spulen?': 'No AMS detected — printer offline or no spools?',
  '{0} aus dem AMS hinzugefügt': '{0} added from the AMS',
  'AMS bereits aktuell ({0} Spulen)': 'AMS already up to date ({0} spools)',
  'AMS konnte nicht gelesen werden': 'Could not read the AMS',
  '+ Manuell hinzufügen': '+ Add manually',
  'Neu geladene Spulen im AMS werden automatisch erkannt und hier ergänzt (mit Hinweis unten).':
    'Newly loaded AMS spools are detected automatically and added here (with a toast at the bottom).',
  'Alle Filamente löschen': 'Clear all filaments',
  'Bibliothek geleert.': 'Library cleared.',
  'Noch keine Filamente. Lade Spulen ins AMS (werden automatisch erkannt) oder füge manuell hinzu.':
    'No filaments yet. Load spools into the AMS (auto-detected) or add manually.',
  'Keine Filament-Info in der Datei': 'No filament info in the file',
  'Keine Ergebnisse': 'No results',
  'Für Queue auswählen': 'Select for queue',
  'SKU / Teile-Nr.': 'SKU / part no.',
  'Teilenummer / SKU': 'Part number / SKU',
  'Material': 'Material',
  '#Farbe': '#Color',
  'Tags (Komma)': 'Tags (comma)',
  'Tags': 'Tags',
  'Ordner': 'Folder',
  "Wurzel": 'Root',
  'In die Auto-Farm-Queue legen': 'Add to the Auto Farm queue',
  '+ Queue': '+ Queue',
  'Sende…': 'Sending…',
  'Drucken': 'Print',
  'Ordner „{0}" erstellt': 'Folder "{0}" created',
  'Ordner konnte nicht erstellt werden': 'Folder could not be created',
  'Ordner „{0}" gelöscht': 'Folder "{0}" deleted',
  'Ordner konnte nicht gelöscht werden': 'Folder could not be deleted',
  'Umbenennen fehlgeschlagen': 'Rename failed',
  'Verschieben fehlgeschlagen': 'Move failed',
  '{0} Dateien hochgeladen': '{0} files uploaded',
  '{0} hochgeladen, {1} fehlgeschlagen': '{0} uploaded, {1} failed',
  'Senden fehlgeschlagen': 'Send failed',
  'Nur .3mf / .gcode können in die Queue': 'Only .3mf / .gcode can be queued',
  '{0} Job(s) in die Queue gelegt': '{0} job(s) added to the queue',
  'In die Queue legen fehlgeschlagen': 'Adding to the queue failed',
  'Upload': 'Upload',
  'Wird hochgeladen…': 'Uploading…',
  'Dateien hier ablegen oder klicken': 'Drop files here or click',
  '.3mf · .gcode · .stl · landet im aktuellen Ordner': '.3mf · .gcode · .stl · lands in the current folder',
  '· Suche „{0}"': '· Search "{0}"',
  'Alle Ordner durchsuchen…': 'Search all folders…',
  'Neuer Ordner…': 'New folder…',
  '+ Ordner': '+ Folder',
  '{0} ausgewählt': '{0} selected',
  'Menge je Datei': 'Quantity per file',
  'Füge hinzu…': 'Adding…',
  'In Queue ({0})': 'To queue ({0})',
  'Auswahl aufheben': 'Clear selection',
  'Geschätzte Gesamt-Druckzeit (reine Druckzeit, ohne Wechsel)': 'Estimated total print time (pure print time, without swaps)',
  'Geschätztes Gesamt-Filament': 'Estimated total filament',
  'Für einige Dateien fehlt die Slicer-Zeitangabe': 'The slicer time is missing for some files',
  '({0}/{1} mit Zeit)': '({0}/{1} with time)',
  'Lädt…': 'Loading…',
  '{0} Datei(en)': '{0} file(s)',
  ', {0} Unterordner': ', {0} subfolders',
  'Ordner umbenennen': 'Rename folder',
  'Ordner löschen': 'Delete folder',
  'Dieser Ordner ist leer': 'This folder is empty',

  /* ── Auto Farm ── */
  'Keine Filament-Info in Datei (älteres Format)': 'No filament info in file (older format)',
  'Kein AMS erkannt — Drucker offline?': 'No AMS detected — printer offline?',
  'Nur exakte Farbe drucken': 'Print exact color only',
  'Keine ähnliche Ersatzfarbe — ohne exakten Treffer pausiert die Farm zur manuellen Zuordnung':
    'No similar substitute color — without an exact match the farm pauses for manual assignment',
  'keine exakte Farbe': 'no exact color',
  'AMS-Zuordnung (Vorschau)': 'AMS mapping (preview)',
  'Trefferqualität': 'Match quality',
  'exakt': 'exact',
  'ähnlich': 'similar',
  'Farbe weicht ab': 'color differs',
  'kein Material': 'no material',
  'AMS offline': 'AMS offline',
  'Map:': 'Map:',
  'Auto-Match': 'Auto-match',
  'Aktueller Schritt': 'Current step',
  'Kein aktiver Schritt': 'No active step',
  'Leere Platte holen': 'Grab empty plate',
  'Zum Drucker': 'To printer',
  'Druckt…': 'Printing…',
  'Zum Regal': 'To rack',
  'Zurück': 'Back',
  'Ablauf-Phasen': 'Workflow phases',
  'URL in Konfiguration → Kameras': 'URL in Configuration → Cameras',
  '{0} nicht erreichbar': '{0} not reachable',
  'LAN-Liveview muss am Drucker aktiv sein': 'LAN live view must be enabled on the printer',
  "Stopp": 'Stop',
  "Live": 'Live',
  'Verbinde …': 'Connecting …',
  'X1C bereit': 'X1C ready',
  'Kein Drucker': 'No printer',
  "„Live“ drücken": 'Press "Live"',
  'Verbinde mit Home Assistant …': 'Connecting to Home Assistant …',
  'Home Assistant / Token prüfen': 'Check Home Assistant / token',
  'Konfiguration → Kameras': 'Configuration → Cameras',
  'Kamera ausschalten (Anzeige + Snapshots)': 'Turn camera off (display + snapshots)',
  'Kamera einschalten': 'Turn camera on',
  'X1C (Home Assistant)': 'X1C (Home Assistant)',
  'Bambu (oben)': 'Bambu (top)',
  'Hochkant (unten)': 'Portrait (bottom)',
  'Kamera aus': 'Camera off',
  'Kein Livebild, keine automatischen Snapshots': 'No live image, no automatic snapshots',
  'Kamera-Status konnte nicht gespeichert werden': 'Camera status could not be saved',
  'Dashboard auf Standard zurückgesetzt': 'Dashboard reset to default',
  '✓ Alle Jobs abgearbeitet — Auto Farm beendet': '✓ All jobs processed — Auto Farm finished',
  'Einige Daten konnten nicht geladen werden': 'Some data could not be loaded',
  'Vorlage „{0}" gespeichert ({1} Jobs)': 'Template "{0}" saved ({1} jobs)',
  '{0} Jobs geladen — {1} Datei(en) nicht mehr vorhanden': '{0} jobs loaded — {1} file(s) no longer present',
  'Vorlage „{0}" geladen ({1} Jobs)': 'Template "{0}" loaded ({1} jobs)',
  'Fach konnte nicht geleert werden': 'Slot could not be emptied',
  'Fach {0} als belegt markiert': 'Slot {0} marked as occupied',
  'Fach {0} freigegeben': 'Slot {0} released',
  'Fach konnte nicht geändert werden': 'Slot could not be changed',
  'Belegt': 'Occupied',
  'Fach als belegt markieren — der Roboter legt hier nichts ab': 'Mark slot as occupied — the robot places nothing here',
  'Fach wieder freigeben': 'Release slot again',
  'Wiederholen': 'Retry',
  'Fehlgeschlagene Jobs wiederholen': 'Retry failed jobs',
  'Sequenz „{0}" heruntergeladen — im Sequenz-Editor mit „↑ Import" laden, prüfen und übernehmen.': 'Sequence “{0}” downloaded — load it in the sequence editor with “↑ Import”, check it and apply it.',
  'Die Schritte von „{0}“ werden durch den Standard ersetzt.': 'The steps of “{0}” will be replaced by the default.',
  'Sequenzen wurden inzwischen woanders geändert — neu geladen, deine letzte Änderung ist nicht gespeichert.': 'The sequences were changed elsewhere in the meantime — reloaded, your last change was not saved.',
  'Nicht gespeichert: {0}': 'Not saved: {0}',
  'Unbekannte Schritt-Art: {0}': 'Unknown step type: {0}',
  'Import geladen — prüfen, dann „Übernehmen“.': 'Import loaded — check it, then “Apply”.',
  'Diese Sequenzen stammen aus einer älteren Printloom-Version. Bitte prüfen und übernehmen — oder je Abschnitt „↺ Standard“ laden.': 'These sequences come from an older Printloom version. Please check and apply them — or load “↺ Default” per section.',
  'Die Farm läuft — Änderungen gelten erst nach „Übernehmen“, ab dem nächsten Job.': 'The farm is running — changes only take effect after “Apply”, from the next job on.',
  'Entwurf — noch nicht gespeichert.': 'Draft — not saved yet.',
  'Änderungen übernehmen': 'Apply changes',
  'Druckdateien ablegen, prüfen und in die Warteschlange legen.': 'Store print files, check them and put them in the queue.',
  'Farbe unbekannt': 'Color unknown',
  'Jetzt die echten Positionen: erst das Kompakt-Regal, dann der Drucker. Printloom fährt hin, du justierst nach.': 'Now the real positions: first the compact rack, then the printer. Printloom moves there, you fine-tune.',
  'Drucke ↓': 'Prints ↓',
  'Regal nicht lesbar': 'Rack not readable',
  'Regal {0}: Fach {1}': 'Rack {0}: slot {1}',
  'Regal {0}: Fächer {1}–{2}': 'Rack {0}: slots {1}–{2}',
  'Kompakt-Regal: Die leeren Platten liegen im letzten Regal, fertige Drucke füllen Regal 1 von oben nach unten. Jeder Druck bekommt genau so viel Platz, wie er hoch ist.': 'Compact rack: the empty plates sit in the last rack, finished prints fill rack 1 from the top down. Every print gets exactly as much room as it is tall.',
  'Fächer je Regal': 'Slots per rack',
  'Fachabstand (mm)': 'Slot pitch (mm)',
  'wird beim Einmessen nachgemessen': 'measured again during calibration',
  'Zugabe über dem Druck (mm)': 'Allowance above the print (mm)',
  'Plattenstärke + Hub beim Tragen + etwas Luft': 'plate thickness + lift while carrying + a little air',
  'Über dem obersten Fach ist es offen — ein Druck darf oben herausragen': 'Open above the top slot — a print may stick out at the top',
  'Wie viele leere Platten hast du eingelegt?': 'How many empty plates did you load?',
  'Mehr Platten als Fächer': 'More plates than slots',
  'keine': 'none',
  'Lege die leeren Platten ab Fach 1 (oben) in das letzte Regal, ohne Lücke. Die Farm holt immer die oberste. Zwischen einem fertigen Druck und einer leeren Platte lässt sie ein Fach frei.': 'Load the empty plates into the last rack starting at slot 1 (top), without gaps. The farm always takes the top one. Between a finished print and an empty plate it leaves one slot free.',
  '✓ Regal {0}, Fach 1: X {1} · Y {2} · Z {3}': '✓ Rack {0}, slot 1: X {1} · Y {2} · Z {3}',
  'Gemessener Fachabstand {0} mm ist unplausibel — erst Fach 1 (oben) einmessen.': 'Measured slot pitch {0} mm is implausible — calibrate slot 1 (top) first.',
  '✓ Fachabstand gemessen: {0} mm': '✓ Slot pitch measured: {0} mm',
  'Der Einlege-Punkt muss vor dem Greifpunkt liegen (kleinere Y) — erst Fach 1 (oben) einmessen.': 'The insert point must be in front of the grab point (smaller Y) — calibrate slot 1 (top) first.',
  '✓ Einlege-Weg {0} mm': '✓ Insert travel {0} mm',
  '✓ Regal {0}: X {1}': '✓ Rack {0}: X {1}',
  'Referenzfahrt fehlgeschlagen': 'Homing failed',
  '✓ Referenzfahrt fertig': '✓ Homing done',
  '✓ Platte aus Regal {0} Fach {1} geholt — sie hängt jetzt am Greifer.': '✓ Plate taken from rack {0} slot {1} — it is now on the gripper.',
  '✓ Platte in Regal {0} Fach {1} abgelegt. Lege sie nach dem Test von Hand zurück in ihr Fach.': '✓ Plate stored in rack {0} slot {1}. Put it back into its slot by hand after the test.',
  'Drei Handgriffe. Printloom fährt jeweils hin, du justierst mit den Pfeilen, „Übernehmen" speichert die echte Position.': 'Three steps. Printloom moves there each time, you adjust with the arrows, “Apply” saves the real position.',
  'Regal {0} · unterstes Fach': 'Rack {0} · bottom slot',
  'Greifer auf Fachhöhe ganz unter die Platte in Fach 1, dem obersten Fach, fahren — so tief, wie er beim Holen hineinfährt.': 'Move the gripper at slot height fully under the plate in slot 1, the top slot — as deep as it goes in when grabbing.',
  'Unter die Platte, ganz hinein.': 'Under the plate, all the way in.',
  'Regal {0} · Fach 1 (oben)': 'Rack {0} · slot 1 (top)',
  'Nur die Höhe: genauso unter das unterste Fach (Fach {0}). Daraus rechnet Printloom den echten Fachabstand.': 'Height only: the same way under the bottom slot (slot {0}). Printloom calculates the real slot pitch from it.',
  'Fachabstand {0} mm': 'Slot pitch {0} mm',
  'Auf die Höhe des untersten Fachs.': 'To the height of the bottom slot.',
  'Einlege-Punkt': 'Insert point',
  'Eine Platte mit dem Magnet-Greifer halten und vor Regal {0} so weit vorfahren, dass ihre Vorderkante etwa 1 cm auf dem Eingang des Fachs liegt. Von dort schiebt die Farm sie auf Fachhöhe hinein.': 'Hold a plate with the magnet gripper and move in front of rack {0} until its front edge rests about 1 cm on the slot entrance. From there the farm pushes it in at slot height.',
  'Einlege-Weg {0} mm': 'Insert travel {0} mm',
  'noch nicht eingemessen': 'not calibrated yet',
  'Vorderkante ~1 cm auf dem Regaleingang.': 'Front edge ~1 cm on the rack entrance.',
  'Regal {0} · Position': 'Rack {0} · position',
  'Nur X: vor Fach 1 (oben) von Regal {0}. Höhe und Tiefe sind wie bei Regal {1}.': 'X only: in front of slot 1 (top) of rack {0}. Height and depth are the same as rack {1}.',
  'Messen an': 'Measure at',
  'Alle Regale sind gleich gebaut: Höhe, Tiefe und Einlege-Punkt misst du an einem. Nimm das, an das du am besten herankommst.': 'All racks are built the same: you measure height, depth and insert point on one of them. Pick the one you can reach best.',
  'Diese Höhe passt nicht zu Fach 1 oben: Fach {0} läge bei Z {1} mm. Bitte Fach 1 (oben) neu einmessen.': 'This height does not fit slot 1 at the top: slot {0} would be at Z {1} mm. Please calibrate slot 1 (top) again.',
  'Erst Schritt 1: Fach 1 (oben) einmessen.': 'Step 1 first: calibrate slot 1 (top).',
  'Der Arm fährt in Z nur bis {0} mm. {1} Fächer à {2} mm brauchen samt Hub und Absenken {3} mm — erreichbar sind höchstens {4} Fächer je Regal. Tiefere Fächer kann die Farm nicht anfahren.': 'The arm only travels up to {0} mm in Z. {1} slots of {2} mm need {3} mm including lift and lowering — at most {4} slots per rack are reachable. The farm cannot reach lower slots.',
  'Auf {0} Fächer setzen': 'Set to {0} slots',
  'Fach 1 passt, aber Fach {0} läge bei Z {1} mm — der Arm erreicht nur {2} Fächer (siehe oben).': 'Slot 1 fits, but slot {0} would be at Z {1} mm — the arm only reaches {2} slots (see above).',
  'Erst die Fächer je Regal auf {0} setzen (Schritt „Regal“).': 'First set the slots per rack to {0} (“Rack” step).',
  'Vor Fach 1 (oben).': 'In front of slot 1 (top).',
  'Erst holen, dann ablegen. Die Farm-Buchhaltung ändert sich dabei nicht — lege die Platte danach von Hand zurück.': 'Grab first, then store. The farm\'s bookkeeping does not change — put the plate back by hand afterwards.',
  'Der Arm holt die oberste leere Platte aus Regal {0} Fach {1}.': 'The arm takes the top empty plate from rack {0} slot {1}.',
  'Leere Platte holen (Regal {0} · Fach {1})': 'Grab empty plate (rack {0} · slot {1})',
  'Keine leere Platte eingetragen': 'No empty plate entered',
  'Der Arm legt die Platte im Greifer in Regal 1 Fach {0} ab (Vorderkante an den Eingang, dann hineinschieben).': 'The arm stores the plate in the gripper in rack 1 slot {0} (front edge to the entrance, then push in).',
  'In Regal 1 oben ablegen': 'Store in rack 1 at the top',
  'Nicht mit dem Kompakt-Regal': 'Not with the compact rack',
  'Leere Platten im letzten Regal, fertige Drucke ab Regal 1 von oben. Wie viele Platten du eingelegt hast, fragt der Schritt „Regal".': 'Empty plates in the last rack, finished prints from rack 1 at the top. The “Rack” step asks how many plates you loaded.',
  'Gemessener Abstand von Fach zu Fach (Standard 55)': 'Measured distance from slot to slot (standard 55)',
  'Kompakt-Regal': 'Compact rack',
  'Setzen': 'Set',
  'Der laufende Druck auf {0} wird abgebrochen. Das lässt sich nicht fortsetzen.': 'The running print on {0} will be cancelled. It cannot be resumed.',
  '✓ Dateien geladen': '✓ Files loaded',
  '{0} startet „{1}“.': '{0} starts “{1}”.',
  '✓ Druck gestartet': '✓ Print started',
  '„{0}“ wird auf {1} geladen und sofort gedruckt.': '“{0}” is uploaded to {1} and printed right away.',
  'Senden & drucken': 'Send & print',
  'Drucker nicht erreichbar — IP und Port unter Konfiguration → Geräte prüfen.': 'Printer not reachable — check IP and port under Configuration → Devices.',
  'Klipper: {0}': 'Klipper: {0}',
  'noch ~{0} min': '~{0} min left',
  'Schicht {0}/{1}': 'Layer {0}/{1}',
  '⏸ Pausieren': '⏸ Pause',
  '■ Abbrechen': '■ Cancel',
  'Köpfe': 'Toolheads',
  'kein Filament': 'no filament',
  'Filament unbekannt': 'filament unknown',
  'Filament-Sensor aus': 'Filament sensor off',
  'Filament-Sensor: Filament da': 'Filament sensor: filament present',
  'Filament-Sensor: leer': 'Filament sensor: empty',
  'Heizen': 'Heat',
  'Bett {0} / {1} · Geschwindigkeit {2} · Fluss {3} · Bauteillüfter {4}': 'Bed {0} / {1} · speed {2} · flow {3} · part fan {4}',
  'Bett (°C)': 'Bed (°C)',
  'Geschwindigkeit': 'Speed',
  'Fluss': 'Flow',
  'Bauteillüfter': 'Part fan',
  'Licht im Bauraum': 'Chamber light',
  'an — ausschalten': 'on — switch off',
  'aus — einschalten': 'off — switch on',
  'Top-Cover': 'Top cover',
  'Abluft {0} · Umluft {1}': 'Exhaust {0} · circulation {1}',
  'Abluft-Lüfter': 'Exhaust fan',
  'Umluft-Lüfter': 'Circulation fan',
  '⟳ neu laden': '⟳ reload',
  'Dateien laden': 'Load files',
  'Aus der Bibliothek …': 'From the library …',
  'Keine Dateien auf dem Drucker.': 'No files on the printer.',
  'Nur .gcode — eine Bambu-.3mf passt nicht auf den U1.': 'Only .gcode — a Bambu .3mf does not fit the U1.',
  '▾ Kamera ausblenden': '▾ Hide camera',
  '▸ Kamera zeigen': '▸ Show camera',
  'Kamerabild': 'Camera image',
  'API-Schlüssel (optional)': 'API key (optional)',
  'Snapmaker U1 · Zustand und Einstellungen': 'Snapmaker U1 · status and settings',
  '✓ Positionen am Snapmaker U1 eingemessen und getestet — die Farm darf ihn fahren.': '✓ Positions on the Snapmaker U1 measured and tested — the farm may run it.',
  'Zurücknehmen': 'Withdraw',
  'Die Farm fährt den Snapmaker U1 erst, wenn hier alle Positionen am Gerät eingemessen und mit „Test“ angefahren sind. Werte anderer Drucker passen nicht. Jede spätere Änderung nimmt die Bestätigung zurück.': 'The farm only runs the Snapmaker U1 once all positions here have been measured on the machine and approached with “Test”. Values from other printers do not fit. Any later change withdraws the confirmation.',
  'Eingemessen und getestet': 'Measured and tested',
  'Kein Drucker für die Farm konfiguriert': 'No printer configured for the farm',
  // v1.1.89: Status-Pillen und Verbindungstest (Texte des Servers, über tr())
  'verbunden': 'connected',
  'nicht bereit': 'not ready',
  'nicht angemeldet': 'not signed in',
  'nicht eingerichtet': 'not set up',
  'Kein Drucker konfiguriert': 'No printer configured',
  'Kein OTTOeject konfiguriert': 'No OTTOeject configured',
  'Moonraker nicht erreichbar': 'Moonraker not reachable',
  'Keine MQTT-Verbindung': 'No MQTT connection',
  'Verbindungsfehler': 'Connection error',
  'Nicht erreichbar': 'Not reachable',
  'Moonraker erreichbar, Klipper bereit': 'Moonraker reachable, Klipper ready',
  'Moonraker erreichbar, Klipper nicht bereit': 'Moonraker reachable, Klipper not ready',
  'Verbindung erfolgreich': 'Connection successful',
  'Verbindung teilweise oder vollständig fehlgeschlagen': 'Connection partly or completely failed',
  'Klipper erreichbar': 'Klipper reachable',
  'Kein Test für diesen Gerätetyp verfügbar': 'No test available for this device type',
  'Kein Drucker für die Farm konfiguriert — bitte erst unter Konfiguration → Geräte einrichten': 'No printer configured for the farm — please set one up under Configuration → Devices first',
  'Drucker nicht erreichbar — Verbindung prüfen': 'Printer not reachable — check the connection',
  'Die Farm fährt den U1, sobald seine Positionen im Drucker-Tab eingemessen und bestätigt sind.': 'The farm runs the U1 as soon as its positions are measured and confirmed in the Printer tab.',
  'Verbindung über Moonraker im Heimnetz: Port 7125 (Standard) oder 80 (über die Weboberfläche des Druckers). Die Farm fährt den U1, sobald seine Positionen im Drucker-Tab eingemessen und bestätigt sind.': 'Connection via Moonraker on the home network: port 7125 (default) or 80 (via the printer\'s web interface). The farm runs the U1 as soon as its positions are measured and confirmed in the Printer tab.',
  'Die Farm fährt den Snapmaker U1 mit seinen eingemessenen Positionen (Abschnitt darüber). Werte, die der Drucker nicht meldet, stehen als „—“.': 'The farm runs the Snapmaker U1 with its measured positions (section above). Values the printer does not report show as “—”.',
  'nur nötig, wenn am Drucker eine Anmeldung eingerichtet ist': 'only needed if a login is set up on the printer',
  'Snapmaker U1 verbinden: Er braucht nur seine IP-Adresse. Seriennummer und Access-Code wie bei Bambu gibt es hier nicht.': 'Connect a Snapmaker U1: it only needs its IP address. There is no serial number or access code like on a Bambu.',
  'Der Snapmaker U1 spricht Moonraker, nicht Bambu-MQTT — Gerätetyp „Snapmaker U1“ wählen (nur IP-Adresse, ohne Seriennummer und Access-Code)': 'The Snapmaker U1 speaks Moonraker, not Bambu MQTT — choose the device type “Snapmaker U1” (IP address only, no serial number or access code)',
  'Moonraker · Drucker mit Extruder (z. B. Snapmaker U1) — nicht der Arm': 'Moonraker · printer with an extruder (e.g. Snapmaker U1) — not the arm',
  'Als Snapmaker U1 übernehmen': 'Add as Snapmaker U1',
  'Kühlen': 'Cooling',
  'Warmhalten': 'Keep warm',
  'Vorheizen': 'Preheat',
  'Abgebrochen': 'Cancelled',
  'Kompakt-Regal: Regale, Fächer, Fachabstand und leere Platten änderst du im Setup-Assistenten (Schritt „Regal“) — dort werden Regal und Armbewegung zusammen gespeichert.': 'Compact rack: change racks, slots, pitch and empty plates in the setup wizard (“Rack” step) — there the rack and the arm motion are saved together.',
  'Neu': 'New',
  'Alle 16 mm ein Fach, 23 Fächer je Regal, kein Magazin. Fach 1 ist oben. Die leeren Platten liegen im letzten Regal ab Fach 1, fertige Drucke füllen Regal 1 ab Fach 1 nach unten — jeder bekommt genau so viel Platz, wie er hoch ist. Abgelegt wird waagerecht: Platte an den Regaleingang, auf Fachhöhe hineinschieben. Nur mit dem Magnet-Greifer.': 'A slot every 16 mm, 23 slots per rack, no magazine. Slot 1 is at the top. The empty plates sit in the last rack starting at slot 1, finished prints fill rack 1 from slot 1 downwards — each gets exactly as much room as it is tall. Storing is horizontal: plate to the rack entrance, push in at slot height. Magnet gripper only.',
  'Das Kompakt-Regal ist für den Magnet-Greifer gebaut.': 'The compact rack is built for the magnet gripper.',
  'Das Kompakt-Regal hat kein Magazin.': 'The compact rack has no magazine.',
  'Das Kompakt-Regal ist für den Magnet-Greifer gebaut — im Setup-Assistenten unter Komponenten den Magnet-Greifer wählen.': 'The compact rack is built for the magnet gripper — choose the magnet gripper under Components in the setup wizard.',
  'Kompakt-Regal: Der Einlege-Punkt ist noch nicht eingemessen — ohne ihn kann die Farm keine Platte ablegen (Setup-Assistent → Einmessen).': 'Compact rack: the insert point is not calibrated yet — without it the farm cannot store a plate (setup wizard → Calibrate).',
  'Das Kompakt-Regal ist für den Magnet-Greifer gebaut — im Setup-Assistenten unter Komponenten den Magnet-Greifer wählen': 'The compact rack is built for the magnet gripper — choose the magnet gripper under Components in the setup wizard',
  'Kompakt-Regal: Der Einlege-Punkt ist noch nicht eingemessen (Setup-Assistent → Einmessen)': 'Compact rack: the insert point is not calibrated yet (setup wizard → Calibrate)',
  'Den Stresstest gibt es für das Kompakt-Regal nicht — er legt Platten in zufällige Fächer, und bei 16 mm Abstand träfe der Magnet beim Lösen die Platte darunter': 'There is no stress test for the compact rack — it puts plates into random slots, and with 16 mm spacing the magnet would hit the plate below when releasing',
  'Auto Farm oder Stresstest läuft — leere Platten erst nach dem Stopp eintragen': 'Auto Farm or stress test is running — enter empty plates after stopping',
  'Kamera in Printloom deaktiviert (Konfiguration → Kameras) — Energiesparmodus': 'Camera disabled in Printloom (Configuration → Cameras) — power-saving mode',
  'Diagnose': 'Diagnostics',
  // v1.1.93: Sprachwünsche
  'Printloom sendet an {0} nur den Sprachcode „{1}“ und die Printloom-Version — keine Geräte-, Datei- oder Nutzerdaten. Die Website sieht dabei die öffentliche IP-Adresse deines Anschlusses (nur zum Begrenzen der Anfragen, nicht gespeichert). Die Anfrage ist auf der Website nicht öffentlich sichtbar.': 'Printloom sends only the language code “{1}” and the Printloom version to {0} — no device, file or user data. The website sees the public IP address of your connection (only to limit requests, not stored). The request is not publicly visible on the website.',
  'Online-Einstellungen nicht lesbar — Anfrage nicht gesendet': 'Online settings not readable — request not sent',
  'Anfrage senden': 'Send request',
  'Diese Sprache wurde gerade schon angefragt — danke!': 'This language was just requested already — thank you!',
  'Anfrage gesendet — danke! Neue Sprachen kommen mit einem der nächsten Updates.': 'Request sent — thank you! New languages arrive with one of the next updates.',
  'Sprache anfragen': 'Request a language',
  '— Sprache wählen —': '— choose a language —',
  'angefragt': 'requested',
  'Fehlt deine Sprache? Wähle sie aus — Printloom schickt nach deiner Bestätigung nur den Sprachcode und die Version an den Printloom-Server. Vorhandene und ähnliche Sprachen (z. B. eine zweite Chinesisch-Variante) stehen nicht in der Liste: Für sie kommt kein eigenes Paket.': 'Your language is missing? Pick it — after you confirm, Printloom sends only the language code and the version to the Printloom server. Existing and similar languages (e.g. a second Chinese variant) are not in the list: they will not get a pack of their own.',
  'Server-Adresse ist nicht https — Anfrage nicht gesendet': 'Server address is not https — request not sent',
  'Zu viele Anfragen — bitte später erneut versuchen': 'Too many requests — please try again later',
  'Printloom-Server hat die Anfrage nicht angenommen': 'The Printloom server did not accept the request',
  'Printloom-Server nicht erreichbar — Anfrage nicht gesendet': 'Printloom server not reachable — request not sent',
  // v1.1.91: Sprachen-Store
  'Sprache aktiviert — sie steht jetzt in der Auswahl.': 'Language enabled — it is now in the selection.',
  'Sprache deaktiviert.': 'Language disabled.',
  'Eigene Korrekturen entfernt — es gilt das ausgelieferte Paket.': 'Own corrections removed — the shipped pack applies.',
  'Sprachpakete kommen mit jedem Update und sind immer vollständig. Aktivierte Sprachen stehen im Umschalter unten in der Seitenleiste und im Setup; die Wahl gilt für die ganze Installation.': 'Language packs come with every update and are always complete. Enabled languages appear in the switcher at the bottom of the sidebar and in the setup; the choice applies to the whole installation.',
  'In Verwendung': 'In use',
  'Aktiv': 'Active',
  'Standardsprache': 'Standard language',
  'Quelltext der Oberfläche — immer aktiv': 'Source language of the interface — always active',
  'Vollständig · wird mit jedem Update aktualisiert': 'Complete · updated with every release',
  '+ eigene Korrekturen: {0} Texte': '+ own corrections: {0} texts',
  'Die verwendete Sprache bleibt aktiv': 'The language in use stays active',
  'Aktivieren': 'Enable',
  'Verwenden': 'Use',
  'Eigene Sprachpakete': 'Own language packs',
  'Keine eigenen Pakete installiert.': 'No own packs installed.',
  '{0} von {1} Texten': '{0} of {1} texts',
  'Eigene Pakete ergänzen die ausgelieferten: Ein Paket mit demselben Code (z. B. zh-cn) gilt als Korrektur und geht vor. Was einem Paket fehlt, erscheint auf Englisch, nie auf Deutsch. Das Template enthält alle deutschen Texte mit englischer Vorlage.': 'Own packs add to the shipped ones: a pack with the same code (e.g. zh-cn) counts as a correction and takes precedence. Whatever a pack lacks appears in English, never in German. The template contains all German texts with the English reference.',
  'Ungültige Sprachkennung': 'Invalid language code',
  'Ungültige Liste aktiver Sprachen': 'Invalid list of enabled languages',
  // v1.1.90: Support-Bericht
  'Support-Bericht herunterladen (Englisch)': 'Download support report (English)',
  'Eine Textdatei mit automatischer Fehlerprüfung, Geräte-Steckbrief und dem Log (Zeitstempel mit Zeitzone). Ohne Zugangsdaten; IP-Adressen und Seriennummern gekürzt. Printloom verschickt nichts — die Datei kannst du bei Problemen oder für einen neuen Drucker weitergeben.': 'A text file with automatic checks, a profile of each device and the log (timestamps with time zone). No credentials; IP addresses and serial numbers shortened. Printloom sends nothing — you can pass the file on when something goes wrong or for a new printer.',
  'AMS-Diagnose: was beim Senden an den Drucker passiert ist. Datei-Analyse: Inhalt einer Druckdatei (Filamente, Platten, Zeiten).': 'AMS diagnostics: what happened when sending to the printer. File analysis: contents of a print file (filaments, plates, times).',
  'Auto Farm': 'Auto Farm',
  'Installiertes Image: {0}': 'Installed image: {0}',
  'Der Build für v{0} ist fehlgeschlagen — es gibt dafür kein Image. Die installierte Version läuft weiter.': 'The build for v{0} failed — there is no image for it. The installed version keeps running.',
  'Preise nicht geladen.': 'Prices not loaded.',
  'Maschine': 'Machine',
  '{0} Regale · {1} Fächer · Magazin-Fach {2} — Anzahl in Konfiguration → Allgemein → Regal-Konfiguration': '{0} racks · {1} slots · magazine slot {2} — count under Configuration → General → Rack configuration',
  'Fächer {0} sind belegt — erst unter Auto Farm → Regal leeren': 'Slots {0} are occupied — empty them under Auto Farm → Rack first',
  'Magazin leer — Bestand unter Auto Farm → Regal setzen': 'Magazine empty — set the stock under Auto Farm → Rack',
  'Noch kein Stromverbrauch erfasst — Smart-Steckdose unter Konfiguration → Allgemein → Energie & Kosten einrichten.': 'No power use recorded yet — set up a smart plug under Configuration → General → Energy & costs.',
  'Filamentpreis steht auf 0 — unter Konfiguration → Allgemein → Energie & Kosten eintragen.': 'Filament price is 0 — enter it under Configuration → General → Energy & costs.',
  'Wartet auf neue Jobs — Dateien in der Datei-Bibliothek einreihen': 'Waiting for new jobs — queue files in the file library',
  'Dateien in der Datei-Bibliothek einreihen, um zu beginnen': 'Queue files in the file library to begin',
  'Bereitet vor…': 'Preparing…',
  'Unbekannt ({0})': 'Unknown ({0})',
  '{0} % rF': '{0} % RH',
  'Feuchte-Stufe {0}/5': 'Humidity level {0}/5',
  'OTTOeject fährt gerade (Handfahrt) — warten, bis die Bewegung fertig ist': 'The OTTOeject is moving (manual move) — wait until the move has finished',
  'Auto Farm läuft bereits': 'Auto Farm is already running',
  'Regal nicht eingerichtet (Setup-Assistent)': 'Rack not set up (setup wizard)',
  'Job nicht in der Warteschlange': 'Job not in the queue',
  'Job nicht gefunden': 'Job not found',
  'Laufende Jobs können nicht entfernt werden': 'Running jobs cannot be removed',
  'Anzahl 1 bis 50': 'Count 1 to 50',
  'Datei nicht gefunden': 'File not found',
  'Nur fehlgeschlagene Jobs lassen sich wiederholen': 'Only failed jobs can be retried',
  'Auto Farm läuft nicht': 'Auto Farm is not running',
  'Auto Farm läuft — Stresstest nicht möglich': 'Auto Farm is running — stress test not possible',
  'Stresstest läuft bereits': 'Stress test is already running',
  'Kein Farm-Layout eingerichtet — es gibt nur einen Drucker': 'No farm layout set up — there is only one printer',
  'Revision fehlt (If-Match) — Seite neu laden': 'Revision missing (If-Match) — reload the page',
  'Farm läuft — die Warteschlange ändern nur noch einzelne Aktionen': 'Farm is running — the queue can only be changed by single actions',
  'Warteschlange inzwischen geändert — Seite neu laden': 'Queue changed in the meantime — reload the page',
  'Datei nicht auf Disk': 'File not on disk',
  'Subnetz bitte als drei Zahlen angeben, z. B. 192.168.1': 'Please enter the subnet as three numbers, e.g. 192.168.1',
  'Nur private Netze (z. B. 192.168.x, 10.x, 172.16–31.x)': 'Private networks only (e.g. 192.168.x, 10.x, 172.16–31.x)',
  'Gerät nicht gefunden': 'Device not found',
  'Ein Gerät mit diesem Namen gibt es schon': 'A device with this name already exists',
  'Keine Steckdose konfiguriert': 'No smart plug configured',
  'Nur .3mf Dateien haben Thumbnails': 'Only .3mf files have thumbnails',
  'Kein Thumbnail in dieser .3mf Datei': 'No thumbnail in this .3mf file',
  'Unbekannte Plattenbreite': 'Unknown plate width',
  'Nur .3mf und .gcode werden analysiert': 'Only .3mf and .gcode are analysed',
  'Filament nicht gefunden': 'Filament not found',
  'Klipper / OTTOeject nicht konfiguriert': 'Klipper / OTTOeject not configured',
  'Nicht gefunden': 'Not found',
  'Kein GCode angegeben': 'No G-code given',
  'Nur .cfg Dateien erlaubt': 'Only .cfg files allowed',
  'Revision fehlt (If-Match) — Geometrie erst laden': 'Revision missing (If-Match) — load the geometry first',
  'Achse muss x, y oder z sein': 'Axis must be x, y or z',
  'Kein gültiger Weg (delta)': 'No valid distance (delta)',
  'Weg ist 0': 'Distance is 0',
  'Einzelschritt beim Einmessen ist auf 100 mm begrenzt': 'A single step while teaching is limited to 100 mm',
  'Position nicht lesbar (unerwartete Antwort)': 'Position not readable (unexpected answer)',
  'Keine Operation angegeben': 'No operation given',
  'Gerät konnte nicht gespeichert werden': 'Device could not be saved',
  'Gerät konnte nicht angelegt werden': 'Device could not be added',
  'Unbekannter Fehler': 'Unknown error',
  'Zeitüberschreitung — der Server hat nicht rechtzeitig geantwortet': 'Timeout — the server did not answer in time',
  'Server nicht erreichbar': 'Server not reachable',
  'Anfrage abgelehnt: Sie kam nicht von der Printloom-Oberfläche': 'Request rejected: it did not come from the Printloom interface',
  'Eine Datendatei ist unlesbar — System → Datenspeicher': 'A data file is unreadable — System → Data storage',
  'Server antwortet nicht (HTTP {0})': 'Server not answering (HTTP {0})',
  'Zurückstufen von v{0} auf v{1} ({2}). Neuere Daten können dabei verloren gehen — vorher ein Backup ziehen.': 'Downgrade from v{0} to v{1} ({2}). Newer data may be lost — take a backup first.',
  'Zurückstufen': 'Downgrade',
  'Zugangsdaten verworfen, weil sich die Adresse geändert hat (neu eingeben): {0}.': 'Credentials discarded because the address changed (enter them again): {0}.',
  'Das ist kein Printloom-Backup — nichts eingespielt.': 'This is not a Printloom backup — nothing was restored.',
  'Neu gestartet, Version unverändert — Update fehlgeschlagen?': 'Restarted, version unchanged — did the update fail?',
  'Letztes Update fehlgeschlagen — es läuft weiter Version {0}': 'Last update failed — still running version {0}',
  '{0} Fach/Fächer geleert': '{0} slot(s) emptied',
  'Regal konnte nicht geleert werden': 'Rack could not be emptied',
  'Magazin konnte nicht aufgefüllt werden': 'Magazine could not be refilled',
  'OTTOeject nicht bereit ({0}{1}) — bitte Firmware neu starten': 'OTTOeject not ready ({0}{1}) — please restart the firmware',
  'OTTOeject nicht erreichbar — Verbindung prüfen': 'OTTOeject not reachable — check connection',
  'Keine Jobs in der Warteschlange': 'No jobs in the queue',
  'Manuelle AMS-Festlegung notwendig für {0} Job(s) — Filament zuweisen, dann starten':
    'Manual AMS assignment needed for {0} job(s) — assign filament, then start',
  'ℹ Regal evtl. zu klein für {0}/{1} Jobs — übrige warten dann im Drucker, bis Platz frei wird':
    'ℹ Rack may be too small for {0}/{1} jobs — the rest then wait in the printer until space frees up',
  'Start in {0}s': 'Starting in {0}s',
  'Nächster Job startet automatisch': 'Next job starts automatically',
  'Cam 2': 'Cam 2',
  'Cam 2 ⨯': 'Cam 2 ⨯',
  'Zweite Kamera (unten) ausblenden': 'Hide second camera (bottom)',
  'Zweite Kamera (unten) einblenden': 'Show second camera (bottom)',
  '● Live': '● Live',
  'Holen aus dem Magazin (Regal 1)': 'Grab from the magazine (rack 1)',
  'Aus Magazin holen': 'Grab from magazine',
  'Live über die Verbindung der laufenden Farm': 'Live via the running farm’s connection',
  'Auto-Aktualisierung alle 15 s': 'Auto-refresh every 15 s',
  'Auto Farm gestartet': 'Auto Farm started',
  'Farm-State zurückgesetzt': 'Farm state reset',
  'Auto Farm läuft im Server — Status wird live aktualisiert': 'Auto Farm is running on the server — status updates live',
  'Läuft · {0}': 'Running · {0}',
  '{0} Job(s) wartet': '{0} job(s) waiting',
  'Wartet auf Jobs…': 'Waiting for jobs…',
  'Dashboard anpassen: Panels verschieben, Größe ändern, ein-/ausblenden':
    'Customize dashboard: move panels, resize, show/hide',
  '✓ Fertig': '✓ Done',
  '✎ Layout': '✎ Layout',
  '↺ Reset': '↺ Reset',
  '▶ Aktivieren': '▶ Activate',
  '▶ Fortsetzen': '▶ Resume',
  '⏸ Pause': '⏸ Pause',
  '■ Stopp': '■ Stop',
  'Erzwingt das Zurücksetzen des Farm-States — benutze dies wenn Stopp nicht reagiert':
    'Forces a reset of the farm state — use this if Stop does not respond',
  'Pausiert — warte auf Fortsetzen…': 'Paused — waiting to resume…',
  'Panels': 'Panels',
  'Ausblenden': 'Hide',
  'Einblenden': 'Show',
  'Positionen, Größen und Sichtbarkeit auf Standard zurücksetzen': 'Reset positions, sizes and visibility to default',
  '~{0} gesamt': '~{0} total',
  ' · fertig ~{0} Uhr': ' · done ~{0}',
  'Gesamtzeit unbekannt': 'Total time unknown',
  'Warteschlangen-Vorlagen speichern/laden': 'Save/load queue templates',
  '☰ Vorlagen': '☰ Templates',
  'Name der aktuellen Queue…': 'Name of the current queue…',
  'Warteschlange ist leer': 'Queue is empty',
  'Aktuelle Warteschlange speichern': 'Save current queue',
  'Noch keine Vorlagen': 'No templates yet',
  '{0} Jobs laden': 'Load {0} jobs',
  '{0} Datei(en) · {1} Jobs': '{0} file(s) · {1} jobs',
  'Vorlage löschen': 'Delete template',
  'Jobs in der': 'Add jobs in the',
  'hinzufügen →': '→',
  'Platte {0}/{1}': 'Plate {0}/{1}',
  'Platte {0} von {1}': 'Plate {0} of {1}',
  'P{0}/{1}': 'P{0}/{1}',
  'P{0}': 'P{0}',
  'Keine Jobs': 'No jobs',
  'Regal-Fächer werden automatisch vergeben': 'Rack slots are assigned automatically',
  'Platte {0} aus Multi-Plate-.3mf': 'Plate {0} from multi-plate .3mf',
  'Höhe…': 'Height…',
  'Roh: {0} mm · {1} Schichten × {2} mm · +{3}% = {4} mm': 'Raw: {0} mm · {1} layers × {2} mm · +{3}% = {4} mm',
  'Höhe unbekannt': 'Height unknown',
  'Regal voll': 'Rack full',
  'Auto': 'Auto',
  '⚠ Manuelle AMS-Festlegung': '⚠ Manual AMS assignment',
  'Fehlgeschlagen': 'Failed',
  '↺ Wiederholen': '↺ Retry',
  'Fertige Platten entnehmen — Magazin füllt sich automatisch wieder auf':
    'Remove finished plates — magazine refills automatically',
  'Kein Regal konfiguriert': 'No rack configured',
  'Sperr': 'Lock',
  'Fach leeren': 'Empty slot',
  'Aktivität': 'Activity',
  'Persistentes Log-File herunterladen (alle Läufe)': 'Download persistent log file (all runs)',
  '↓ Log': '↓ Log',
  'Aktuellen Log als .txt': 'Current log as .txt',
  'Noch keine Aktivität': 'No activity yet',
  'Filter…': 'Filter…',
  'Filter löschen': 'Clear filter',
  'Sichtbare Zeilen kopieren': 'Copy visible lines',
  'Log kopiert ({0} Zeilen)': 'Log copied ({0} lines)',
  'Kopieren nicht möglich': 'Copy failed',
  'Kein Treffer für „{0}"': 'No match for “{0}”',
  '{0} von {1} Zeilen': '{0} of {1} lines',
  'Tastenkürzel: Leertaste': 'Shortcut: Spacebar',
  'Ziehen zum Umsortieren': 'Drag to reorder',
  'Bestätigen': 'Confirm',
  'Gerät löschen': 'Delete device',
  'Gerät bearbeiten': 'Edit device',
  'Neues Gerät': 'New device',
  'Änderungen speichern': 'Save changes',
  'leer lassen = unverändert': 'leave empty = unchanged',
  'nicht änderbar': 'cannot be changed',
  'Speichert…': 'Saving…',
  'Filament löschen': 'Delete filament',
  'Zurücksetzen': 'Reset',
  'NOTAUS': 'EMERGENCY STOP',
  'Hängendes Fach (Status: {0}) — ✓ zum Leeren': 'Stuck slot (status: {0}) — ✓ to clear',
  'belegt': 'occupied',
  'Uhrzeit': 'Time',
  'Zeitzone': 'Time zone',
  'Maßgeblich für Betriebszeiten & angezeigte Uhrzeiten. Der Server läuft sonst in UTC — die Farm würde zur falschen Uhrzeit starten.':
    'Determines operating hours & displayed times. Otherwise the server runs in UTC — the farm would start at the wrong time.',
  ' (erkannt)': ' (detected)',
  'Einrichtungs-Status': 'Setup status',
  'Zeitzone gesetzt': 'Time zone set',
  'nicht gesetzt — Betriebszeiten laufen sonst in UTC': 'not set — operating hours run in UTC otherwise',
  'Bambu-Drucker konfiguriert': 'Bambu printer configured',
  'kein Drucker angelegt': 'no printer added',
  'OTTOeject / Klipper konfiguriert': 'OTTOeject / Klipper configured',
  'kein OTTOeject angelegt': 'no OTTOeject added',
  'Regal konfiguriert': 'Rack configured',
  '{0} Regal(e) · {1} Fächer · {2} mm': '{0} rack(s) · {1} slots · {2} mm',
  'Homing-Datei erstellt': 'Homing file created',
  'nicht erstellt — für den Auswurf nötig': 'not created — required for ejecting',
  'Alles bereit ✓': 'All set ✓',
  'Es fehlt noch etwas': 'Something is still missing',
  'Fast fertig': 'Almost done',
  '↻ Neu prüfen': '↻ Re-check',
  'online': 'online',
  'offline': 'offline',
  'unconfigured': 'not configured',
  'stale': 'stale',
  'ready': 'ready',
  'Maßgeblich für Betriebszeiten & Uhrzeiten.': 'Determines operating hours & clock times.',
  'Betriebszeiten': 'Operating hours',
  'Neue Drucke nur im Zeitfenster starten (Ruhezeiten / Stromtarif). Laufende Drucke werden nicht unterbrochen.': 'Only start new prints within the time window (quiet hours / electricity tariff). Running prints are not interrupted.',
  'Von': 'From',
  'Bis': 'To',
  'über Nacht': 'overnight',
  'kein Druck an diesem Tag': 'no printing on this day',
  'Diese Zeiten auf alle Tage übernehmen': 'Apply these times to all days',
  'auf alle': 'to all',
  'Über-Nacht-Fenster (z. B. 22:00–06:00) erlaubt. Gilt nur für den Start neuer Drucke.':
    'Overnight windows (e.g. 22:00–06:00) are allowed. Applies only to starting new prints.',
  "inkl. Wartezeit bis zur nächsten Betriebszeit": 'incl. wait until the next operating window',
  'Mo': 'Mon', 'Di': 'Tue', 'Mi': 'Wed', 'Do': 'Thu', 'Fr': 'Fri', 'Sa': 'Sat', 'So': 'Sun',
  'Fächer-Toleranz (mm)': 'Slot tolerance (mm)',
  '(Überstand nach oben)': '(overshoot at top)',
  'Wie weit ein Objekt über sein oberstes Fach ragen darf, bevor ein weiteres reserviert wird. Höher = weniger Fächer, aber Kollisionsgefahr.': 'How far an object may extend above its top slot before another is reserved. Higher = fewer slots, but risk of collision.',

  // ── Language packs ──
  'Pack braucht code + strings': 'Pack needs code + strings',
  'Template exportieren': 'Export template',

  // ── Planer (B.3) ──
  "Planer": 'Planner',
  'Zeitplan der Warteschlange anzeigen (Was-wäre-wenn)': 'Show queue schedule (what-if)',
  "{0} aus Historie": '{0} from history',
  'Basierend auf echten früheren Druckzeiten': 'Based on real past print times',
  'Keine wartenden Jobs zum Planen': 'No waiting jobs to plan',
  'Live-Restzeit': 'Live remaining time',
  'aus echter Historie': 'from real history',
  'Slicer-Schätzung': 'Slicer estimate',
  'keine Zeitangabe': 'no time data',
  'voraussichtlich fertig': 'projected finish',
  '{0} Jobs': '{0} jobs',
  '~{0} · fertig {1} ~{2} Uhr': '~{0} · done {1} ~{2}',
  'heute': 'today',
  'morgen': 'tomorrow',
  '+{0} Tage': '+{0} days',

  // ── Datei-Bibliothek: Sortieren & Filtern ──
  'Keine Datei passt zum Filter': 'No file matches the filter',
  'Sortieren': 'Sort',
  'Datum': 'Date',
  'Größe': 'Size',
  'Typ': 'Type',
  'Aufsteigend': 'Ascending',
  'Absteigend': 'Descending',
  'Sortieren / filtern': 'Sort / filter',
  '↑ Aufsteigend': '↑ Ascending',
  '↓ Absteigend': '↓ Descending',
  'Alle anzeigen': 'Show all',
  '(keine Werte)': '(no values)',

  // ── Energie & Kosten / Smart-Plug (3.1/3.2/3.4) ──
  'Energie & Kosten': 'Energy & costs',
  // Steckdosen-Schalter in der Kopfleiste (components/PowerToggle.jsx)
  'Die Auto-Farm läuft gerade. „{0}" jetzt stromlos zu schalten bricht den laufenden Druck ab.':
    'The auto farm is running. Cutting power to "{0}" now will abort the print in progress.',
  '„{0}" wird stromlos. Ein laufender Druck bricht dabei ab.':
    '"{0}" will lose power. Any print in progress will be aborted.',
  'Steckdose nicht erreichbar': 'Plug not reachable',
  'Aus — klicken zum Einschalten': 'Off — click to switch on',
  'An': 'On',
  'Smart-Steckdose für Stromverbrauch, Auto-Abschaltung und Kostenrechnung':
    'Smart plug for power consumption, auto-shutdown and cost calculation',
  'Steckdosen-Typ': 'Plug type',
  'Keine': 'None',
  'Home Assistant': 'Home Assistant',
  'Home-Assistant-URL': 'Home Assistant URL',
  'Long-Lived-Token': 'Long-lived token',
  'Eigene Home-Assistant-URL + Long-Lived-Token eintragen. Leer lassen funktioniert nur, wenn HA bereits für die Kamera eingerichtet ist (dann werden dessen URL + Token genutzt).':
    'Enter your own Home Assistant URL + long-lived token. Leaving it empty only works if HA is already set up for the camera (its URL + token are then used).',
  'Token aus HA → Profil → Sicherheit': 'Token from HA → Profile → Security',
  '⚠ Kein Token vorhanden — bitte Long-Lived-Token eintragen (deine Kamera nutzt kein Home Assistant).':
    '⚠ No token available — please enter a long-lived token (your camera does not use Home Assistant).',
  'Schalter-Entität (switch.…)': 'Switch entity (switch.…)',
  'Leistungs-Sensor (W, sensor.…)': 'Power sensor (W, sensor.…)',
  'Energie-Zähler (kWh, sensor.…)': 'Energy counter (kWh, sensor.…)',
  'Geräte-URL': 'Device URL',
  'Passwort (optional)': 'Password (optional)',
  '(gesetzt)': '(set)',
  'Live prüfen': 'Check live',
  'AN': 'ON',
  'AUS': 'OFF',
  'Ein': 'On',
  'Aus': 'Off',
  'Auto-Abschaltung nach Leerlauf (min)': 'Auto-shutdown after idle (min)',
  '(aus)': '(off)',
  'Strompreis (€/kWh)': 'Power price (€/kWh)',
  'Maschinenstundensatz (€/h)': 'Machine rate (€/h)',
  'Filamentpreis (€/kg)': 'Filament price (€/kg)',
  'Gespeichert.': 'Saved.',
  'kWh gesamt': 'kWh total',
  'Stromkosten': 'Power cost',
  'Gesamtkosten': 'Total cost',

  // ── Fehlerstrategie (1.3) ──
  'Fehlerstrategie': 'Error strategy',
  'Festlegen, was die Farm bei jedem Fehlertyp automatisch tut': 'Define what the farm does automatically for each error type',
  'Schwere/fatale Druckermeldung (z. B. Hardwarefehler)': 'Severe/fatal printer message (e.g. hardware fault)',
  'Druck fehlgeschlagen': 'Print failed',
  'Drucker meldet FAILED nach den Wiederholungen': 'Printer reports FAILED after the retries',
  'Verbindung verloren': 'Connection lost',
  'Drucker nach mehreren Reconnects nicht erreichbar': 'Printer unreachable after several reconnects',
  'Stillstand / kein Fortschritt': 'Stall / no progress',
  'Watchdog: kein Druckfortschritt (mögliche Verstopfung)': 'Watchdog: no print progress (possible clog)',
  'Kein freies Regalfach': 'No free rack slot',
  'Regal voll — kein Platz für die fertige Platte': 'Rack full — no room for the finished plate',
  'AMS-Festlegung nötig': 'AMS assignment needed',
  'Kein passendes Filament im AMS gefunden': 'No matching filament found in the AMS',
  'Kollisionsgefahr für den Arm': 'Collision risk for the arm',
  'Datei ragt in die Bahn des OTTOeject oder lässt sich nicht prüfen — Vorgabe: nicht drucken': 'File reaches into the path of the OTTOeject or cannot be checked — default: do not print',
  '„{0}“ enthält relative Bewegungen (G91) oder setzt die Position neu (G92) — das Ziel lässt sich nicht prüfen. Bitte absolut (G90) schreiben.': '“{0}” contains relative moves (G91) or resets the position (G92) — the target cannot be checked. Please write it in absolute mode (G90).',
  'Pausieren': 'Pause',
  'Job überspringen': 'Skip job',
  'Farm stoppen': 'Stop farm',
  'Ignorieren': 'Ignore',
  'Platte auswerfen & weiter': 'Eject plate & continue',
  'Wiederholungen:': 'Retries:',

  // ── Watchdog (1.1 / 1.7) ──
  'Watchdog': 'Watchdog',
  'Alarm bei Verbindungsverlust': 'Alert on connection loss',
  'Push, wenn der Reconnect zum Drucker mehrfach scheitert': 'Push when reconnecting to the printer fails repeatedly',
  'Stillstand-Watchdog (Minuten ohne Fortschritt)': 'Stall watchdog (minutes without progress)',
  'min → pausiert bei möglicher Verstopfung': 'min → pauses on possible clog',

  // ── Nachgetragen 1.1.5: Texte, die bisher ohne Uebersetzung auf Deutsch
  // zurueckfielen, plus die Vorlagen der Backend-Meldungen (siehe trProblem). ──
  'Neue Version verfügbar': 'New version available',
  // Hinweis, wenn Neuladen die Versionen nicht zusammenbringt (App.jsx)
  'Der Server läuft auf v{0}, dieser Tab zeigt noch v{1}. Neu laden hat nicht geholfen — der Browser hält die alte Fassung fest.':
    'The server is running v{0} while this tab still shows v{1}. Reloading did not help — the browser is holding on to the old version.',
  'lädt unter Umgehung des Caches.': 'loads it bypassing the cache.',
  'Nochmal versuchen': 'Try again',
  'Fehler auf dieser Seite': 'Error on this page',
  'Die App wurde aktualisiert — bitte neu laden.':
    'The app has been updated — please reload.',
  'Neu laden': 'Reload',
  'Lade …': 'Loading …',
  'Hinweise zu Version {0}': 'Notices for version {0}',
  '⟳ prüfen': '⟳ check',
  'Im Greifer hängt eine LEERE Platte (aus Fach {0})':
    'The gripper is holding an EMPTY plate (from slot {0})',
  'Im Greifer hängt eine LEERE Platte': 'The gripper is holding an EMPTY plate',
  'Im Greifer hängt eine Platte mit einem FERTIGEN Druck':
    'The gripper is holding a plate with a FINISHED print',
  'Der Greifer war leer': 'The gripper was empty',
  'Erst nachsehen: Steht eine Platte im Greifer oder im Drucker? Danach hier bestätigen — die Farm referenziert vor der nächsten Bewegung selbst.':
    'Check first: is there a plate in the gripper or in the printer? Then confirm here — the farm re-references itself before the next move.',
  'Standard': 'Default',
  '{0} {1} → {2} mm': '{0} {1} → {2} mm',
  'Browser kann HLS nicht abspielen': 'This browser cannot play HLS',
  'HLS-Player konnte nicht geladen werden': 'The HLS player could not be loaded',
  'Regal gespeichert': 'Rack saved',
  'Wartet': 'Waiting',
  'Datei senden': 'Sending file',
  '+ Gerät hinzufügen': '+ Add device',
  'Gerätename': 'Device name',
  'z. B. Bambu Lab X1C': 'e.g. Bambu Lab X1C',
  'Gerätetyp': 'Device type',
  'IP-Adresse': 'IP address',
  'Seriennummer': 'Serial number',
  'Zugangscode': 'Access code',
  'TLS verwenden (empfohlen)': 'Use TLS (recommended)',
  'Gerät hinzufügen': 'Add device',
  'Noch kein Gerät angelegt': 'No device configured yet',
  'Language Name': 'Language name',
  '✓ Übernommen': '✓ Applied',
  'Kalibrierung gestartet': 'Calibration started',
  'Drucker hat diesen Wert noch nicht gemeldet':
    'The printer has not reported this value yet',
  '⚙ Drucker-Einstellungen ({0})': '⚙ Printer settings ({0})',
  'Drucker nicht erreichbar — Einstellungen können nicht gelesen werden. Setzen wird erst nach dem Verbinden wirksam.':
    'Printer not reachable — settings cannot be read. Setting them takes effect once connected.',
  '(aktuell unbekannt)': '(currently unknown)',
  'Druckt nach einem Schrittverlust weiter statt abzubrechen.':
    'Keeps printing after a lost step instead of aborting.',
  'Beleuchtung im Bauraum (wird für die Kamera automatisch eingeschaltet).':
    'Chamber lighting (switched on automatically for the camera).',
  'Starte…': 'Starting…',
  'Positionen': 'Positions',
  'Kamera prüft die erste Schicht und hält den Druck bei Fehlern an.':
    'The camera checks the first layer and stops the print on failure.',
  'Erkennt Fehldrucke („Spaghetti") und hält den Druck an.':
    'Detects failed prints (“spaghetti”) and stops the print.',
  'Prüft per Marker, ob die richtige Druckplatte eingelegt ist.':
    'Uses a marker to check that the correct build plate is inserted.',
  'Allgemeine KI-Überwachung des Drucks.': 'General AI monitoring of the print.',
  'Ludicrous': 'Ludicrous',
  'Filament': 'Filament',
  'Profil „{0}" importiert.': 'Profile “{0}” imported.',
  'Mein Profil': 'My profile',
  '▶ {0} — läuft…': '▶ {0} — running…',
  'Bambu G-Code': 'Bambu G-code',
  'Homing senden': 'Send homing',
  'Auf Z200 warten (Homing-Ende)': 'Wait for Z200 (end of homing)',
  'Feste Datei (ID)': 'Fixed file (ID)',
  'Warte auf PAUSE (Z200)': 'Wait for PAUSE (Z200)',
  'Auf Druckfehler warten': 'Wait for print failure',
  'Fehler quittieren': 'Acknowledge error',
  'R{0} Fach {1}': 'R{0} slot {1}',
  '✓ X {0} · Y {1} · Z {2} mm': '✓ X {0} · Y {1} · Z {2} mm',
  '{0} Regale × {1} Lagerfächer': '{0} racks × {1} storage slots',
  'Magazin = Fach {0}': 'Magazine = slot {0}',
  'kein Magazin': 'no magazine',
  'Z-Schritt {0} mm': 'Z step {0} mm',
  'Fachhöhe {0} mm': 'Slot height {0} mm',
  'Nachschub: {0} leere Platten je Magazin (später änderbar).':
    'Supply: {0} empty plates per magazine (changeable later).',
  'Start-Bestückung: {0} Fächer je Regal mit leerer Platte. Die Farm greift von OBEN nach unten und legt den fertigen Druck in dasselbe Fach zurück.':
    'Initial stock: {0} slots per rack with an empty plate. The farm grabs from the TOP downwards and puts the finished print back into the same slot.',
  '⚠ Der Z-Schritt (Fach zu Fach) bestimmt, wo der Arm zugreift. Miss ihn am eigenen Regal nach und korrigiere ihn im Schritt „Regal" — ein falscher Wert lässt den Arm ins Blech fahren.':
    '⚠ The Z step (slot to slot) determines where the arm reaches in. Measure it on your own rack and correct it in the “Rack” step — a wrong value drives the arm into the sheet metal.',
  'Übernehmen →': 'Apply →',
  'Bambu X1C': 'Bambu X1C',
  'OTTOeject': 'OTTOeject',
  'Bambu Lab X1C': 'Bambu Lab X1C',
  'Bambu Lab P1S': 'Bambu Lab P1S',
  'Bambu Lab P1P': 'Bambu Lab P1P',
  'Bambu Lab A1': 'Bambu Lab A1',
  'Elegoo Centauri Carbon': 'Elegoo Centauri Carbon',
  'Anycubic Kobra S1': 'Anycubic Kobra S1',
  'Creality K1C': 'Creality K1C',
  'Flashforge AD5X': 'Flashforge AD5X',
  'System': 'System',
  'Version': 'Version',
  'Installer wurde gestartet. Printloom wird geschlossen und aktualisiert — folge dem Installer und starte die App danach neu.':
    'The installer has been started. Printloom will close and update — follow the installer and restart the app afterwards.',
  '— kein automatisches Update im Hintergrund. Ein Klick lädt den passenden Installer vom GitHub-Release und startet ihn; die App wird geschlossen und aktualisiert.':
    '— no automatic background update. One click downloads the matching installer from the GitHub release and starts it; the app closes and updates.',
  'Backup & Restore': 'Backup & restore',
  '{0} hinzugefügt': '{0} added',
  'AMS nicht lesbar': 'AMS not readable',
  'kein passendes Material': 'no matching material',
  '25 mm Spalt zwischen den Haltern → 55 mm von Fach zu Fach. 7 Positionen je Regal. Passt zur Original-Kalibrierdatei des OTTOeject.':
    '25 mm gap between the holders → 55 mm from slot to slot. 7 positions per rack. Matches the original OTTOeject calibration file.',
  'Custom Printer': 'Custom printer',
  'Kein sicherer Kontext: Du öffnest die Farm über HTTP (lokale IP). iOS erlaubt Web-Push nur über HTTPS. Lösung: die Farm über HTTPS erreichbar machen (z. B. Reverse-Proxy mit Zertifikat) — danach zum Home-Bildschirm hinzufügen.':
    'No secure context: you are opening the farm over HTTP (local IP). iOS only allows web push over HTTPS. Fix: make the farm reachable over HTTPS (e.g. a reverse proxy with a certificate) — then add it to the home screen.',
  'Kein sicherer Kontext (HTTP). Web-Push braucht HTTPS — nur „localhost" ist ausgenommen.':
    'No secure context (HTTP). Web push needs HTTPS — only “localhost” is exempt.',
  'Auf iPhone/iPad: Seite über „Teilen → Zum Home-Bildschirm" installieren und die App vom Home-Screen-Icon aus öffnen (iOS 16.4+). Im normalen Safari-Tab gibt es kein Web-Push.':
    'On iPhone/iPad: install the page via “Share → Add to Home Screen” and open the app from the home-screen icon (iOS 16.4+). A normal Safari tab has no web push.',
  'Push wird von diesem Browser/Gerät nicht unterstützt':
    'Push is not supported by this browser/device',
  'Benachrichtigungen wurden nicht erlaubt': 'Notifications were not allowed',
  'Fach {0}-{1} (Objekt zu hoch)': 'Slot {0}-{1} (object too tall)',
  'Regal {0} hat nur {1} Fächer': 'Rack {0} only has {1} slots',
  'Bambu Homing (G28+Z200, im Hintergrund)': 'Bambu homing (G28+Z200, in the background)',
  'OTTOeject homen': 'Home OTTOeject',
  'Parken': 'Park',
  'Bambu Position Z200': 'Bambu position Z200',
  'Platte zurücklegen': 'Put plate back',
  'Dunkel': 'Dark',
  'Slate': 'Slate',
  'Mitternacht': 'Midnight',
  'Hell': 'Light',
  'Menü': 'Menu',
  'Dashboard': 'Dashboard',
  'Aufträge': 'Orders',
  'vor {0} Min.': '{0} min ago',
  'vor {0} Std.': '{0} h ago',
  'vor {0} Tagen': '{0} days ago',
  'Regalzahl ist kleiner als 1 — mindestens ein Regal wird gebraucht.':
    'The rack count is below 1 — at least one rack is needed.',
  'Fächer pro Regal ist kleiner als 1.': 'Slots per rack is below 1.',
  'Magazin-Fach {0} liegt über dem letzten Fach ({1} Lagerfächer + 1) — prüfe die Regal-Konfiguration.':
    'Magazine slot {0} sits above the last slot ({1} storage slots + 1) — check the rack configuration.',
  'Klemm-Andruck ist negativ — der Arm drückt dann in die falsche Richtung. 0 = ohne Andruck.':
    'The clamp push is negative — the arm would push in the wrong direction. 0 = no push.',
  'Achsgrenzen unbekannt ({0}) — es wird nur geprüft, ob eine Bewegung unter 0 mm fährt. Einmal „Grenzen vom Gerät holen“, dann warnt Printloom auch, wenn eine Position über die Achse hinausgeht.':
    'Axis limits unknown ({0}) — only moves below 0 mm are checked. Fetch the limits from the device once, then Printloom also warns when a position runs past the axis.',
  'Regal {0} Fach {1}: „{2}“ fährt auf {3} {4} mm — unter den Endschalter (0 mm). Klipper würde die Bewegung mitten im Ablauf abbrechen.':
    'Rack {0} slot {1}: “{2}” moves to {3} {4} mm — below the endstop (0 mm). Klipper would abort the move mid-sequence.',
  '„{0}“ fährt auf {1} {2} mm — unter den Endschalter (0 mm). Klipper würde die Bewegung mitten im Ablauf abbrechen.':
    '“{0}” moves to {1} {2} mm — below the endstop (0 mm). Klipper would abort the move mid-sequence.',
  'Regal {0} Fach {1}: „{2}“ fährt auf {3} {4} mm — über die Achsgrenze {5} {6} mm. Klipper würde die Bewegung abbrechen.':
    'Rack {0} slot {1}: “{2}” moves to {3} {4} mm — beyond the axis limit {5} {6} mm. Klipper would abort the move.',
  '„{0}“ fährt auf {1} {2} mm — über die Achsgrenze {3} {4} mm. Klipper würde die Bewegung abbrechen.':
    '“{0}” moves to {1} {2} mm — beyond the axis limit {3} {4} mm. Klipper would abort the move.',
  'Kein Drucker im Layout.': 'No printer in the layout.',
  'Kein Regal im Layout — die Farm hat keinen Ablageplatz.':
    'No rack in the layout — the farm has nowhere to store plates.',
  '„{0}“ steht bei X {1} mm — unter dem Endschalter (0 mm).':
    '“{0}” sits at X {1} mm — below the endstop (0 mm).',
  '„{0}“ steht bei X {1} mm — über der Achsgrenze X {2} mm.':
    '“{0}” sits at X {1} mm — beyond the axis limit X {2} mm.',
  '„{0}“ ist einem Drucker zugeordnet, den es nicht (mehr) gibt.':
    '“{0}” is assigned to a printer that no longer exists.',
  'Zwei Drucker-Module zeigen auf dasselbe Gerät.':
    'Two printer modules point at the same device.',
  'Kein freies Fach für ein {0} mm hohes Objekt — die Farm würde hier nach der eingestellten Fehlerstrategie reagieren.':
    'No free slot for a {0} mm tall object — the farm would react according to the configured error strategy.',
  'Keine leeren Platten gemeldet — der Griff würde ins Magazin-Gate laufen (parken + pausieren).':
    'No empty plates reported — the grab would run into the magazine gate (park + pause).',
  'Keine aktiven Schritte in der Sequenz.': 'No active steps in the sequence.',
  'kein Magazin — greift aus dem Lagerfach': 'no magazine — grabs from the storage slot',
  'läuft als Printloom-G-code (use_gcode)': 'runs as Printloom G-code (use_gcode)',
  'Geräte-Macro (Printloom-G-code nicht aktiviert)':
    'device macro (Printloom G-code not enabled)',

  // ── 1.1.6: Andruck-Weg 0 = kein Griff ──
  'Greifer-Andruck · 0 = kein Griff!': 'Gripper push · 0 = no grab!',
  'Andruck-Weg ist 0 — dann fährt der Arm beim Greifen und Ablegen nicht in die Halterung, der Greifer hakt nicht ein und die Platte bleibt liegen (der Arm kommt leer zurück). Original: 30 mm.':
    'Push distance is 0 — the arm then never moves into the bracket when grabbing or storing, the gripper does not engage and the plate stays where it is (the arm comes back empty). Original: 30 mm.',
  'Regal {0} steht bei X {1} mm — zu dicht am Endschalter. Beim Greifen und Ablegen fährt der Arm um den Andruck-Weg ({2} mm) weiter Richtung Null und käme auf X {3} mm. Das Regal braucht mindestens {2} mm Abstand zum Endschalter (X 0); „Anfahren“ geht trotzdem, weil es diese Bewegung nicht macht.':
    'Rack {0} sits at X {1} mm — too close to the endstop. When grabbing and storing, the arm moves the push distance ({2} mm) further towards zero and would end up at X {3} mm. This rack needs at least {2} mm of clearance from the endstop (X 0); "Approach" still works because it does not make that move.',

  // ── 1.1.8: Schiene im Drucker-Tab (früher eigener Tab „Farm-Layout") ──
  'Home': 'Home',
  '⚠ Rot markiert: weniger als der Andruck-Weg ({0} mm) vom Endschalter entfernt — Greifen und Ablegen sind dort nicht möglich.':
    '⚠ Marked red: less than the push distance ({0} mm) away from the endstop — grabbing and storing are impossible there.',

  // ── 1.1.9: mehrere Drucker, Abschnitt je Modul, Werte je Regal ──
  'Drucker & Regale': 'Printers & racks',
  'Der ganze Aufbau auf einer Seite: was steht wo auf der Schiene, und welche Position fährt der Arm dort an.':
    'The whole setup on one page: what sits where on the rail, and which position the arm drives to there.',
  'Der OTTOeject fährt auf EINER Schiene an allen Modulen entlang. Jedes Modul — jeder Drucker und jedes Regal — hat hier seinen eigenen Abschnitt mit seiner eigenen Position in mm. Was in einem Abschnitt steht, fährt der Arm genau so; es gibt keine zweite Stelle, an der dieselbe Zahl noch einmal steht.':
    'The OTTOeject travels along ONE rail past every module. Each module — every printer and every rack — has its own section here with its own position in mm. Whatever a section says is exactly what the arm drives; there is no second place holding the same number.',
  'Referenzfahrt — danach kennt der Arm seinen Nullpunkt (rechts).':
    'Home the arm — after that it knows its zero point (on the right).',
  "Abschnitt aufklappen, mit der Lineal-Taste einmessen oder Werte eintippen, mit „▶ Test“ prüfen.":
    'Open a section, teach the position with the ruler button or type the values, check it with "▶ Test".',
  'Erst wenn eine Bewegung sauber läuft: „Farm nutzt diese Position" einschalten.':
    'Only once a move runs cleanly: switch on "Farm uses this position".',
  '⚠ Falsche Werte können den Arm gegen den Drucker fahren. Jede Operation erst einzeln testen — Printloom prüft vorher nur, ob eine Bewegung die Achse verlässt, nicht ob sie mechanisch passt.':
    '⚠ Wrong values can drive the arm into the printer. Test every operation on its own first — Printloom only checks beforehand whether a move leaves the axis, not whether it fits mechanically.',
  'M220-Fallback · pro Operation eigene Geschwindigkeit einstellbar':
    'M220 fallback · each operation can have its own speed',
  '+ Drucker hinzufügen': '+ Add printer',
  'Geometrie wird geladen …': 'Loading geometry …',
  'Ohne Namen': 'Unnamed',
  '{0}× Farm': '{0}× farm',
  'Geräte-Macros': 'Device macros',
  'Tür, Anfahrt, Auswerfen und Einlegen für diesen Drucker.':
    'Door, approach, eject and place for this printer.',
  'Gerät': 'Device',
  '— unbekannt —': '— unknown —',
  'Geschlossen (mit Tür)': 'Enclosed (with door)',
  '+ Tür-Positionen anlegen': '+ Add door positions',
  'Tür-Positionen entfernen': 'Remove door positions',
  '⤓ Werte aus Modell-Vorlage': '⤓ Values from model template',
  "Für dieses Modell gibt es keine fertige Vorlage — die Positionen einmessen (Lineal-Taste an jeder Karte).":
    'There is no ready-made template for this model — teach the positions (ruler button on each card).',
  'Diesem Drucker ist kein Gerät zugeordnet — oben auswählen.':
    'No device is assigned to this printer — pick one above.',
  '{0} Drucker — Anzahl in Konfiguration → Geräte':
    '{0} printers — the count lives under Configuration → Devices',
  'Noch kein Drucker angelegt — Konfiguration → Geräte':
    'No printer created yet — Configuration → Devices',
  'Name und Modell werden unter Konfiguration → Geräte gepflegt.':
    'Name and model are maintained under Configuration → Devices.',
  'Noch kein Drucker unter Konfiguration → Geräte angelegt. Einmessen und Testen geht trotzdem; Druckstatus, Bett und Drucker-Einstellungen brauchen das Gerät. Sobald es angelegt ist, gehören diese Werte dazu.':
    'No printer has been created under Configuration → Devices yet. Teaching and testing still work; print status, bed and printer settings need the device. Once it exists, these values belong to it.',

  // ── 1.1.11: Platte darüber = weniger Nutzhöhe · Vorlage mit Platzhaltern ──
  'Nutzhöhe unter belegtem Fach (%)': 'Usable height below an occupied slot (%)',
  '— z. B. unter dem Magazin': '— e.g. below the magazine',
  '→ max. {0} mm unter einer Platte': '→ max. {0} mm below a plate',
  'Die Platte fährt nicht waagerecht auf ihre Endhöhe ein, sondern kommt etwa 25 mm höher herein und wird abgesenkt — beim Holen wird sie genauso angehoben. Solange von unten nach oben gefüllt wird, ist das Fach darüber in dem Moment noch leer. Über dem Magazin (immer belegt) und unter einem schon belegten Fach fehlt diese Luft, deshalb zählt dort nur ein Teil der Fachhöhe.':
    'The plate does not slide in level at its final height — it enters about 25 mm higher and is then lowered, and it is lifted the same way when fetched. As long as filling goes bottom-up, the slot above is still empty at that moment. Below the magazine (always occupied) and below an already occupied slot that clearance is missing, so only part of the slot height counts there.',
  'EIN G-code fährt so jedes Regal (R1 am Drucker) und Fach korrekt an. Versätze gehen mit: {slot_z+25} ist die Fachhöhe plus 25 mm.':
    'ONE G-code then drives every rack (R1 at the printer) and slot correctly. Offsets work too: {slot_z+25} is the slot height plus 25 mm.',
  'Lädt die eingebaute Bewegung als Vorlage — mit Platzhaltern, damit sie für jedes Regal und Fach gilt':
    'Loads the built-in movement as a template — with placeholders, so it applies to every rack and slot',
  'Magazin darüber — hier passen nur {0} mm': 'Magazine above — only {0} mm fit here',
  'Platte in Fach {0}-{1} darüber — hier passen nur {2} mm':
    'Plate in slot {0}-{1} above — only {2} mm fit here',
  'X': 'X',
  'X/Y/Z = ERSTER Fahrpunkt der Bewegung. Der Rest der Türbewegung folgt daraus (Pin = Bogenradius).':
    'X/Y/Z = FIRST travel point of the move. The rest of the door motion follows from it (pin = arc radius).',
  'X/Y/Z = ERSTER Fahrpunkt (dort greift der Arm die OFFENE Tür — Bogen-Seite). Die Schließform folgt automatisch (Pin = Bogenradius).':
    'X/Y/Z = FIRST travel point (where the arm grabs the OPEN door — arc side). The closing shape follows automatically (pin = arc radius).',
  'Sichere Anfahrt vor den Drucker — eigene Start-Position. Ohne eigene Werte gilt die Auswurf-Position.':
    'Safe approach in front of the printer — its own start position. Without own values the eject position applies.',
  'Drucker-Bett → Z{0}': 'Printer bed → Z{0}',
  'Drucker-Bett homen': 'Home printer bed',
  'Z200 = Ladeposition für den Platten-Wechsel. Drucker muss idle sein.':
    'Z200 = load position for the plate change. The printer must be idle.',

  // Regal-Abschnitt
  'am Drucker': 'at the printer',
  'zu dicht am Endschalter': 'too close to the endstop',
  '{0} Fächer · Höhe Fach 1 {1} mm · Abstand {2} mm':
    '{0} slots · height of slot 1 {1} mm · spacing {2} mm',
  'X-Position (mm)': 'X position (mm)',
  'absolut auf der Schiene': 'absolute on the rail',
  'Y-Engage (mm)': 'Y engage (mm)',
  'wie weit der Arm ins Fach fährt': 'how far the arm reaches into the slot',
  'Höhe Fachboden 1 (mm)': 'Height of shelf 1 (mm)',
  'Name (optional)': 'Name (optional)',
  'Gehört zu Drucker': 'Belongs to printer',
  '— alle Drucker —': '— all printers —',
  'Die Zuordnung entscheidet, wo die Farm die fertigen Platten dieses Druckers einlagert und woher sie leere holt. „Alle Drucker" = gemeinsamer Pool.':
    'The assignment decides where the farm stores this printer\'s finished plates and where it takes empty ones from. "All printers" = shared pool.',
  'X {0} mm liegt näher am Endschalter als der Andruck-Weg ({1} mm) — Greifen und Ablegen gehen hier nicht, nur Anfahren. Regal weiter weg stellen oder den Andruck-Weg verkleinern.':
    'X {0} mm is closer to the endstop than the push distance ({1} mm) — grabbing and storing are impossible here, only approaching. Move the rack further away or reduce the push distance.',
  'Einmessen & Test': 'Teach-in & test',
  'Regal {0}, Fach 1': 'Rack {0}, slot 1',
  'Der Greifer soll genau vor Fach 1 dieses Regals stehen. Daraus folgen X, Y-Engage und die Höhe von Fachboden 1; die übrigen Fächer rechnet Printloom aus dem Fach-Abstand.':
    'The gripper should sit exactly in front of slot 1 of this rack. X, Y engage and the height of shelf 1 follow from that; Printloom computes the other slots from the slot spacing.',
  'R{0} Fach {1} anfahren…': 'Approach R{0} slot {1}…',
  '▶ Magazin': '▶ Magazine',
  '„Anfahren" fährt nur vors Fach (greift nicht). Magazin = oberstes Fach ({0}) wird ohne Anheben gegriffen; die Entnahme zählt den Bestand runter.':
    '"Approach" only drives in front of the slot (no grab). Magazine = top slot ({0}) is grabbed without lifting; taking one counts the stock down.',
  'Zugeordnet: {0}.': 'Assigned to: {0}.',

  // Gemeinsame Werte + Prüfung
  "Greifer & Platte (für alle Module)": 'Gripper & plate (for all modules)',
  'Andruck-Weg {0} mm · Platte {1} mm': 'Push distance {0} mm · plate {1} mm',
  'bestimmt den Rückzugs-Y ({0} mm)': 'sets the pullback Y ({0} mm)',
  'Andruck-Weg: der Arm fährt beim Greifen/Ablegen um diesen Weg über die X hinaus, um den Greifer in die Halterung zu drücken (Auswerfen/Einlegen: +, Greifen/Ablegen: −). Original 30. ACHTUNG: Genau diese Bewegung IST der Griff — bei 0 hakt der Greifer nicht ein, der Arm fährt vor und kommt leer zurück.':
    'Push distance: on grab/store the arm moves this far beyond X to press the gripper into the bracket (eject/place: +, grab/store: −). Original 30. CAUTION: that move IS the grab — at 0 the gripper never engages, the arm moves in and comes back empty.',
  'Greifen & Ablegen (alle Regale)': 'Grab & store (all racks)',
  'Farm: Greifen als App-G-code': 'Farm: grab as app G-code',
  'Farm: Ablegen als App-G-code': 'Farm: store as app G-code',
  'Prüft jede Bewegung aller Drucker und Regale, bevor sie gesendet wird.':
    'Checks every move of every printer and rack before it is sent.',
  'Geprüft werden alle Operationen über alle Drucker, Regale und das erste/letzte Fach — dort liegen die Extremwerte. Ob eine Position mechanisch passt (z. B. genau vor dem Fach), kann nur das Einmessen zeigen.':
    'All operations are checked across every printer, every rack and the first/last slot — that is where the extremes are. Whether a position fits mechanically (e.g. exactly in front of the slot) can only be shown by teaching it in.',

  // Schiene
  'Home liegt bei X 0 (Endschalter, rechts am Gerät) — deshalb ist die Schiene von rechts nach links gezeichnet. Die Positionen kommen aus den Abschnitten unten; es gibt keine zweite Stelle, an der sie stehen. Ein Klick springt zum Abschnitt.':
    'Home sits at X 0 (endstop, right-hand side of the machine) — that is why the rail is drawn right to left. The positions come from the sections below; there is no second place where they live. A click jumps to the section.',
  '⚠ Zwei Module stehen an derselben X-Position — das kann nur eines von beiden sein.':
    '⚠ Two modules sit at the same X position — it can only be one of them.',

  // Backend-Vorlagen (siehe trProblem)
  'Regal {0} und Regal {1} stehen beide bei X {2} mm — zwei Regale können nicht an derselben Stelle stehen.':
    'Rack {0} and rack {1} both sit at X {2} mm — two racks cannot be in the same place.',
  '„{0}“ steht bei X {1} mm — beim Auswerfen und Einlegen fährt der Arm um den Andruck-Weg ({2} mm) weiter und käme auf X {3} mm, über die Achsgrenze X {4} mm.':
    '"{0}" sits at X {1} mm — when ejecting and placing, the arm moves the push distance ({2} mm) further and would end up at X {3} mm, beyond the axis limit X {4} mm.',
  '„{0}“ und „{1}“ stehen beide bei X {2} mm — zwei Drucker können nicht an derselben Stelle stehen.':
    '"{0}" and "{1}" both sit at X {2} mm — two printers cannot be in the same place.',
  '„{0}“ ({1}) fährt auf {2} {3} mm — unter den Endschalter (0 mm). Klipper würde die Bewegung mitten im Ablauf abbrechen.':
    '"{0}" ({1}) moves to {2} {3} mm — below the endstop (0 mm). Klipper would abort the move mid-sequence.',
  '„{0}“ ({1}) fährt auf {2} {3} mm — über die Achsgrenze {4} {5} mm. Klipper würde die Bewegung abbrechen.':
    '"{0}" ({1}) moves to {2} {3} mm — beyond the axis limit {4} {5} mm. Klipper would abort the move.',
  'In Arbeit': 'In progress',
  'Noch in Arbeit — diese Bauform lässt sich noch nicht auswählen.':
    'Still in progress — this variant cannot be selected yet.',
  'Aktueller Druck': 'Current print',
  'Kennzahlen': 'Key figures',
  '{0} Fach/Fächer druckt gerade': '{0} slot(s) currently printing',
  'Panel am Rahmen ziehen zum Verschieben, an der rechten unteren Ecke zum Größe-Ändern. Jede Bildschirmbreite hat ihre eigene Anordnung — am Handy liegt alles untereinander.':
    'Drag a panel by its frame to move it, by its bottom-right corner to resize it. Every screen width has its own arrangement — on a phone everything is stacked.',
  'Nichts in der Warteschlange.': 'Nothing in the queue.',
  'Kein Regal konfiguriert.': 'No rack configured.',
  'Noch keine abgeschlossenen Jobs.': 'No completed jobs yet.',
  'Noch keine Ereignisse in den letzten 24 Stunden.': 'No events in the last 24 hours.',
  'Greifer': 'Gripper',
  'Welcher Greifarm ist am OTTOeject?': 'Which gripper arm is fitted to the OTTOeject?',
  'Standard-Greifer': 'Standard gripper',
  'Der ausgelieferte Greifarm. Er fährt seitlich über den Greifpunkt hinaus und klemmt die Platte in ihrer Halterung fest bzw. schiebt sie beim Ablegen wieder heraus.':
    'The gripper arm as shipped. It moves sideways past the grip point and clamps the plate into its holder, or pushes it back out when storing.',
  'Magnet-Greifer': 'Magnetic gripper',
  'Material ({0} g)': 'Material ({0} g)',
  'Material aus {0} von {1} Drucken — die übrigen Dateien nennen keinen Verbrauch.':
    'Material from {0} of {1} prints — the remaining files do not state their usage.',
  'Einmessen': 'Measuring in',
  'Komponenten · Drucker · OTTOeject · Regal · Kalibrierung · Einmessen in einem Durchlauf.':
    'Components · printer · OTTOeject · rack · calibration · measuring in, in one pass.',
  '! Dieser Assistent richtet die Farm in einem Durchlauf ein. Du kannst jeden Schritt überspringen und später in der Konfiguration ändern.':
    '! This wizard sets the farm up in one pass. You can skip any step and change it later in the configuration.',
  'Positionen einmessen — geführt, Station für Station': 'Measure the positions in — guided, station by station',
  'Weiter zum Einmessen →': 'On to measuring in →',
  'Jetzt die echten Positionen: Regal 1 als Anker, dann Magazin, äußerstes Regal und Drucker. Printloom fährt hin, du justierst nach.':
    'Now the real positions: rack 1 as the anchor, then the magazine, the outermost rack and the printer. Printloom drives there, you adjust.',
  'Feinjustage, Tür und Greif-Test danach im Drucker-Tab — dorthin führt der Knopf unten. Sequenzen im':
    'Fine-tuning, door and grip test afterwards in the printer tab — the button below takes you there. Sequences in the',
  'Geometrie nicht lesbar': 'Geometry could not be read',
  'Anker': 'Anchor',
  'Fach-Abstand': 'Slot spacing',
  'Regal-Abstand': 'Rack spacing',
  'Der Greifer soll genau vor Fach 1 des Regals direkt am Drucker stehen. Daraus folgen X, Greif-Y und die Höhe von Fachboden 1.':
    'The gripper should sit exactly in front of slot 1 of the rack next to the printer. X, the engage Y and the height of shelf 1 follow from that.',
  'Magazin in Regal 1': 'Magazine in rack 1',
  'Printloom fährt die gerechnete Höhe des Magazins an. Steht der Greifer daneben, hier nachjustieren — aus den beiden gemessenen Höhen folgt der Fach-Abstand, ohne dass du ihn abmessen musst.':
    'Printloom drives to the calculated height of the magazine. If the gripper is off, adjust here — the slot spacing follows from the two measured heights, so you never have to measure it yourself.',
  'Das äußerste Regal. Daraus folgt der Abstand der Regale; die Regale dazwischen werden gleichmäßig verteilt und bleiben einzeln korrigierbar.':
    'The outermost rack. The rack spacing follows from it; the racks in between are spaced evenly and stay individually adjustable.',
  'Drucker: Auswurf': 'Printer: eject',
  'Drucker: Einlegen': 'Printer: place',
  'Der Greifer muss genau an der Platte im Drucker ansetzen.':
    'The gripper has to engage the plate in the printer exactly.',
  'Anfahren, mit den Pfeilen justieren, übernehmen — der Wert kommt aus der echten Ist-Position, nicht aus einem Eingabefeld.':
    'Drive there, adjust with the arrows, apply — the value comes from the real current position, not from an input field.',
  'Diese Station überspringen →': 'Skip this station →',
  "Übersprungene Stationen behalten die Werte der Drucker-Vorlage. Nachholen kannst du sie jederzeit im Drucker-Tab über .":
    'Skipped stations keep the values from the printer template. You can catch up any time in the printer tab via .',
  '✓ Einmessen abgeschlossen': '✓ Measuring in complete',
  'Einmessen später fortsetzen': 'Continue measuring in later',
  'Test': 'Testing',
  'Magnet · Anheben {0} mm · Ablegen +{1}/−{2} mm · Platte {3} mm':
    'Magnet · lift {0} mm · store +{1}/−{2} mm · plate {3} mm',
  'Anheben (mm)': 'Lift (mm)',
  'Greifen: über Fachhöhe': 'Grabbing: above slot height',
  'Einfahrhöhe (mm)': 'Entry height (mm)',
  'Ablegen: über Fachhöhe': 'Storing: above slot height',
  'Ablöse-Tiefe (mm)': 'Release depth (mm)',
  'Ablegen: UNTER Fachhöhe': 'Storing: BELOW slot height',
  'Y-Vorposition (mm)': 'Y approach (mm)',
  'Abstand vor dem Fach': 'distance in front of the slot',
  'X-Versatz Ablegen (mm)': 'X offset when storing (mm)',
  '0 = wie beim Greifen': '0 = same as when grabbing',
  'Magnet-Greifer: beim GREIFEN fährt der Arm auf Fachhöhe unter die Platte und hebt sie an. Beim ABLEGEN kommt er höher herein und senkt sich UNTER die Fachhöhe — dabei bleibt die Platte liegen und löst sich vom Magneten. Kein Weg nach links/rechts; der Andruck-Weg gilt nur noch für Auswurf und Einlegen am Drucker.':
    'Magnetic gripper: when GRABBING the arm moves in at slot height underneath the plate and lifts it. When STORING it enters higher and lowers BELOW the slot height — the plate stays behind and releases from the magnet. No left/right travel; the push distance now only applies to ejecting and placing at the printer.',
  'Umgebauter Greifarm mit magnetischem Greifmechanismus. Beim Greifen fährt der Arm auf Fachhöhe unter die Platte und hebt sie an; beim Ablegen kommt er höher herein und senkt sich unter die Fachhöhe, sodass die Platte liegen bleibt. Kein Weg mehr nach links/rechts, und Magazin und Lagerfach werden zur selben Bewegung. Die Z-Wege stellst du im Drucker-Tab ein.':
    'A converted gripper arm with a magnetic grip mechanism. When grabbing, the arm moves in at slot height underneath the plate and lifts it; when storing it enters higher and lowers below the slot height so the plate stays behind. No more left/right travel, and magazine and storage slot become the same motion. You set the Z travels in the printer tab.',
  'Fährt…': 'Moving…',
  '⌂ OTTOeject homen': '⌂ Home the OTTOeject',
  '✓ Referenzfahrt gemacht — jetzt kannst du anfahren und justieren.':
    '✓ Homed — you can now drive to a position and adjust it.',
  'Referenzfahrt fehlgeschlagen — ohne sie verweigert der OTTOeject jede Bewegung.':
    'Homing failed — without it the OTTOeject refuses every move.',
  'Zuerst einmal homen. Ohne Referenzfahrt lehnt der OTTOeject jede Bewegung ab, und die Meldung sagt nicht, dass sie fehlt.':
    'Home it once first. Without a homing run the OTTOeject rejects every move, and the message does not say that homing is what is missing.',
  'Reise-Y (mm)': 'Travel Y (mm)',
  'Greifen: hier wird X ausgerichtet': 'Grabbing: X is aligned here',
  'Y-Rückzug (mm)': 'Y retract (mm)',
  'Greifen: mit Platte heraus': 'Grabbing: out with the plate',
  'Y-Minimum mit Platte (mm)': 'Y minimum when loaded (mm)',
  'nie weiter zurück, wenn beladen': 'never further back while carrying a plate',
  'Ablege-Abstand (mm)': 'Store gap (mm)',
  'so weit vor dem Greif-Y absetzen': 'set down this far short of the engage Y',

  // ── Halten zum Ausführen & Entscheidungen ──
  'Latest': 'Latest',
  'Beta': 'Beta',
  'Halten …': 'Hold …',
  'Loslassen': 'Release',
  'Nochmal = ausführen': 'Again = run',
  'Läuft …': 'Running …',
  'Zweimal aktivieren.': 'Activate twice.',
  '1 Sekunde halten, dann loslassen.': 'Hold for 1 second, then release.',
  'Ablegen geht erst, wenn der Einlege-Punkt (Schritt 3) eingemessen ist.': 'Storing only works once the insertion point (step 3) has been measured.',
  'Starten geht gerade nicht — der Drucker ist nicht bereit.': 'Cannot start right now — the printer is not ready.',
  'Start gesperrt: Gerade läuft eine Bewegung.': 'Start locked: a movement is running.',
  'Positionen eines früheren Geräts': 'Positions of a former device',
  'Zu „{0}“ gibt es Positionen, deren Gerät es nicht mehr gibt. Sie können für „{1}“ weiterverwendet werden.': 'There are positions for “{0}” whose device no longer exists. They can be reused for “{1}”.',
  'Positionen von „{0}“ übernehmen': 'Take over the positions of “{0}”',
  'Neue Positionen anlegen': 'Create new positions',
  'Sie müssen danach eingemessen werden.': 'They have to be measured afterwards.',
  '„{0}“ wird aus der Geräteliste entfernt.': '“{0}” is removed from the device list.',
  '„{0}“ wird gelöscht.': '“{0}” is deleted.',
  'Die gesamte Filament-Bibliothek wird geleert. Danach wird sie wieder aus dem aktiven AMS gelernt.': 'The whole filament library is emptied. Afterwards it is learned again from the active AMS.',
  'Der Ordner „{0}“ wird gelöscht. Der Inhalt wandert eine Ebene nach oben.': 'The folder “{0}” is deleted. Its contents move up one level.',
  '{0} ausgewählte Datei(en) werden gelöscht. Das kann nicht rückgängig gemacht werden.': '{0} selected file(s) are deleted. This cannot be undone.',
  '„{0}“ geht sofort an den Drucker, ohne Warteschlange. Das Druckbett muss leer sein.': '“{0}” goes to the printer right away, without the queue. The print bed must be empty.',
  'Die gesamte Druck-Historie wird gelöscht. Das kann nicht rückgängig gemacht werden.': 'The entire print history is deleted. This cannot be undone.',
  'Alle aufgezeichneten Drucker-Fehler werden gelöscht.': 'All recorded printer errors are deleted.',
  'Das Projekt „{0}“ wird gelöscht.': 'The project “{0}” is deleted.',
  'Magazin-Bestand': 'Magazine stock',
  'Die Anlage ist schon eingerichtet. Was soll mit dem Bestand der Magazine geschehen?': 'The setup already exists. What should happen to the magazine stock?',
  'Bestand jedes Magazins auf {0} Platten setzen': 'Set the stock of every magazine to {0} plates',
  'Heutigen Bestand stehen lassen': 'Keep the current stock',
  'Fach-Abstand der Regale': 'Slot spacing of the racks',
  'Die Regale haben verschiedene Fach-Abstände (im Drucker-Tab eingestellt).': 'The racks have different slot spacings (set in the printer tab).',
  'Alle Regale auf denselben Abstand setzen': 'Set all racks to the same spacing',
  'Verschiedene Abstände behalten': 'Keep the different spacings',
  'Drucker-Positionen': 'Printer positions',
  '„{0}“ hat schon eingemessene Positionen.': '“{0}” already has measured positions.',
  'Durch die Vorlage ersetzen': 'Replace with the template',
  'Eingemessene Positionen behalten': 'Keep the measured positions',
  'Tür-Schritte in den Sequenzen': 'Door steps in the sequences',
  'Der Drucker hat keine Tür.': 'The printer has no door.',
  'Tür-Schritte aus den Sequenzen entfernen': 'Remove the door steps from the sequences',
  'Sequenzen unverändert lassen': 'Leave the sequences unchanged',
  'Die ältere Version wird installiert.': 'The older version is installed.',
  'Art des Eintrags': 'Type of entry',
  "Der OTTOeject-Arm fährt sofort los. Arbeitsbereich vorher prüfen.": "The OTTOeject arm starts moving immediately. Check the work area first.",
  "Klipper startet neu, die Geräte werden freigegeben. Die Farm startet nicht von selbst; die erste Bewegung fährt eine Referenzfahrt. Vorher prüfen: Arbeitsbereich frei?": "Klipper restarts and the devices are released. The farm does not start by itself; the first movement performs a homing run. Check first: is the work area clear?",
  "Die eigenen Korrekturen zu „{0}“ werden gelöscht.": "Your own corrections for “{0}” will be deleted.",
  "Das Sprachpaket „{0}“ wird gelöscht.": "The language pack “{0}” will be deleted.",
  "Hochladen": "Upload",
  "Update": "Update",
  "Breit": "Wide",
  "Schmale Leiste": "Narrow sidebar",
  "An — halten zum Ausschalten": "On — hold to switch off",
  "Alle aufgezeichneten Sende-Vorgänge werden gelöscht.": "All recorded send operations will be deleted.",
  "Die Farm stoppt. Ein laufender Druck wird abgebrochen.": "The farm stops. A running print is cancelled.",
  "Zwangs-Reset": "Force reset",
  "Restzeit unbekannt": "Remaining time unknown",
  "Der Drucker startet die Kalibrierung und bewegt sich.": "The printer starts calibrating and moves.",
  "Das Bett des Druckers fährt.": "The printer bed moves.",
  "{0} — fährt noch": "{0} — still moving",
  "Noch nicht entschieden, ob frühere Positionen übernommen werden. Änderungen auf dieser Seite werden bis dahin nicht gespeichert.": "Not yet decided whether to reuse earlier positions. Changes on this page are not saved until then.",
  "Auswahl öffnen": "Open selection",
  "Die Zeile geht direkt an den OTTOeject und wird sofort ausgeführt.": "The line goes straight to the OTTOeject and is executed immediately.",
  "Alle fertigen Teile dieses Projekts gelten wieder als offen.": "All finished parts of this project count as open again.",
  "Zweimal aktivieren statt halten": "Activate twice instead of holding",
  "Für Löschen, Stoppen und Fahrten. Wird auf diesem Gerät gespeichert.": "For deleting, stopping and movements. Stored on this device.",
  "Das Update wird installiert, die App startet neu.": "The update is installed and the app restarts.",
  "Version {0}, exportiert: {1}": "Version {0}, exported: {1}",
  "Enthält: {0}": "Contains: {0}",
  "Die aktuellen Einstellungen werden durch die aus dem Backup ersetzt.": "The current settings are replaced by those from the backup.",
  "Backup exportiert — ohne diese Abschnitte: {0}": "Backup exported — without these sections: {0}",
  "Überschreibt die aktuelle Kalibrierung, Sequenzen und Regal-Konfiguration.": "Overwrites the current calibration, sequences and rack configuration.",
  "Die Druckstatistiken werden gelöscht.": "The print statistics are deleted.",
  "Trockenlauf läuft — erst beenden": "Dry run is running — end it first",
  "Trockenlauf: Ablegen abgebrochen — Fach nachsehen": "Dry run: placing aborted — check the slot",
  "Platte wurde zurückgelegt — der Job beginnt neu": "Plate was put back — the job starts again",
  "Job übersprungen": "Job skipped",
  "Zurückgestellt": "Deferred",
  "Leere Platte holen, vor den Drucker fahren, ins Regal 1 legen — mit halbem Tempo. Jede Bewegung braucht eine eigene Freigabe; ohne Freigabe endet der Lauf nach einer Frist von selbst.": "Fetch an empty plate, drive in front of the printer, place it in rack 1 — at half speed. Every movement needs its own release; without a release the run ends by itself after a time limit.",
  "Schritt {0} von {1}": "Step {0} of {1}",
  "Der Arm fährt…": "The arm is moving…",
  "Beenden angefordert — nach dieser Bewegung fährt nichts mehr.": "End requested — nothing moves after this movement.",
  "Freigabe noch {0} min möglich": "Release possible for another {0} min",
  "✓ Trockenlauf abgeschlossen": "✓ Dry run completed",
  "Die leere Platte aus Regal {0} Fach {1} nehmen — sonst druckt die Farm nicht in dieses Regal": "Take the empty plate out of rack {0} slot {1} — otherwise the farm does not print into this rack",
  "Nur bestätigen, wenn die Platte wirklich heraus ist. Das Fach gilt danach als frei.": "Only confirm when the plate is really out. The slot counts as free afterwards.",
  "Platte entnommen": "Plate removed",
  "Schritt {0} fahren": "Run step {0}",
  "Beenden": "End",
  "Trockenlauf prüfen und starten": "Check and start dry run",
  "Anzeige neu geladen.": "View reloaded.",
  "„Job zurückstellen\": Der Job rückt ans Ende der Warteschlange und die Farm druckt den nächsten, der jetzt geht — entschieden wird, bevor sich etwas bewegt.": "“Defer job”: the job moves to the end of the queue and the farm prints the next one that can run now — decided before anything moves.",
  "{0} mm ist zu hoch für das Regal": "{0} mm is too tall for the rack",
  "kein freies Fach für {0} mm": "no free slot for {0} mm",
  "1 Job wartet: {0}": "1 job waiting: {0}",
  "{0} Jobs warten: {1}": "{0} jobs waiting: {1}",
  "Fach {0} ist gesperrt: Beim Neustart lief das Einlagern. Fach prüfen und im Regal freigeben.": "Slot {0} is locked: storing was running during the restart. Check the slot and release it in the rack.",
  "{0} — Fach {1} gesperrt, bitte prüfen": "{0} — slot {1} locked, please check",
  "Greifer ist leer": "Gripper is empty",
  "Nur bestätigen, wenn du nachgesehen hast: Im Greifer hängt nichts.": "Only confirm if you have looked: nothing is in the gripper.",
  "Druckbett ist leer": "Print bed is empty",
  "Nur bestätigen, wenn du nachgesehen hast: Auf dem Druckbett liegt nichts.": "Only confirm if you have looked: nothing is on the print bed.",
  "Greifer und Bett sind leer": "Gripper and bed are empty",
  "Nur bestätigen, wenn du nachgesehen hast: Greifer und Druckbett sind leer.": "Only confirm if you have looked: gripper and print bed are empty.",
  "Leere Platte zurücklegen": "Put empty plate back",
  "Magazin auffüllen": "Refill magazine",
  "Regal öffnen": "Open rack",
  "AMS öffnen": "Open AMS",
  "Datei-Bibliothek öffnen": "Open file library",
  "Drucker-Tab öffnen": "Open printer tab",
  "Der Job wird ausgelassen, die Farm macht mit dem nächsten weiter.": "The job is skipped and the farm continues with the next one.",
  "{0} Minuten ohne Freigabe — Trockenlauf beendet, der Arm fährt nicht weiter": "{0} minutes without a release — dry run ended, the arm does not move any further",
  "{0}: Trockenlauf abgebrochen": "{0}: dry run aborted",
  "Kein Trockenlauf aktiv": "No dry run active",
  "Dieser Schritt wird gerade ausgeführt": "This step is being executed",
  "Falscher Schritt — als Nächstes kommt Schritt {0}": "Wrong step — step {0} comes next",
  "Leere Platte aus Regal {0} Fach {1} holen": "Fetch empty plate from rack {0} slot {1}",
  "Mit der Platte vor den Drucker „{0}“ fahren": "Drive with the plate in front of printer “{0}”",
  "Leere Platte in Regal {0} Fach {1} ablegen": "Place empty plate in rack {0} slot {1}",
  "Für diesen Drucker sind im Drucker-Tab noch keine Positionen hinterlegt.": "No positions are stored for this printer in the printer tab yet.",
  "Den Trockenlauf gibt es nur für das Kompakt-Regal": "The dry run is only available for the compact rack",
  "{0} — bitte warten": "{0} — please wait",
  "Auto Farm läuft — erst stoppen": "Auto Farm is running — stop it first",
  "OTTOeject fährt gerade ({0})": "OTTOeject is moving ({0})",
  "OTTOeject nicht erreichbar": "OTTOeject not reachable",
  "Klipper am OTTOeject ist nicht bereit (Zustand: {0})": "Klipper on the OTTOeject is not ready (state: {0})",
  "Der Greifer ist nicht sicher leer — nachsehen und im Hinweis bestätigen": "The gripper is not known to be empty — look and confirm in the notice",
  "Laut Printloom hält der Greifer nicht mehr die leere Platte aus Fach {0} — Trockenlauf beenden und nachsehen": "According to Printloom the gripper no longer holds the empty plate from slot {0} — end the dry run and check",
  "Die Position des OTTOeject ist unbekannt, und mit Platte im Greifer wird nicht referenziert — Trockenlauf beenden und nachsehen": "The position of the OTTOeject is unknown, and it is not homed with a plate in the gripper — end the dry run and check",
  "Achsgrenzen unbekannt — im Setup-Assistenten „Grenzen vom Gerät holen“": "Axis limits unknown — use “Get limits from device” in the setup assistant",
  "Kein Drucker eingerichtet": "No printer set up",
  "Der Regal-Bestand oder die Positionen haben sich geändert — Trockenlauf beenden und neu starten": "The rack contents or the positions have changed — end the dry run and start again",
  "Keine leere Platte im Regal markiert": "No empty plate marked in the rack",
  "Kein freies Fach in Regal 1": "No free slot in rack 1",
  "Trockenlauf nicht möglich": "Dry run not possible",
  "Die Bewegung wurde abgebrochen — Greifer und Fächer nachsehen": "The movement was aborted — check gripper and slots",
  "Trockenlauf abgebrochen": "Dry run aborted",
  "Die Bewegung hängt (keine Rückmeldung) — OTTOeject, Greifer und Fächer nachsehen": "The movement is stuck (no response) — check OTTOeject, gripper and slots",
  "Bewegung fehlgeschlagen ({0}) — Greifer und Fächer nachsehen": "Movement failed ({0}) — check gripper and slots",
  "Bewegung fehlgeschlagen": "Movement failed",
  "Schritt nicht angenommen": "Step not accepted",
  "Trockenlauf beendet": "Dry run ended",
  "Schritt nicht möglich": "Step not possible",
  "Trockenlauf gestoppt": "Dry run stopped",
  "Mehrere Drucker eingerichtet, aber keinem Positionen zugeordnet — im Drucker-Tab beim Block den Drucker wählen.": "Several printers are set up but none has positions assigned — select the printer on the block in the Printer tab.",
  "Der OTTOeject war nicht referenziert — es hat sich nichts bewegt. Trockenlauf beendet, Greifer nachsehen": "The OTTOeject was not homed — nothing has moved. Dry run ended, check the gripper",
  "Drucker meldet einen Fehler": "Printer reports an error",
  "Die Meldung am Drucker beheben, dann fortsetzen.": "Resolve the message on the printer, then resume.",
  "Drucker und Platte prüfen. Fortsetzen sendet die Datei erneut.": "Check printer and plate. Resuming sends the file again.",
  "Auswurf misslungen": "Ejection failed",
  "Die Platte von Hand aus Drucker und Greifer nehmen, dann fortsetzen.": "Remove the plate from printer and gripper by hand, then resume.",
  "Verbindung zum Drucker verloren": "Connection to the printer lost",
  "Strom und Netzwerk des Druckers prüfen, dann fortsetzen.": "Check the printer’s power and network, then resume.",
  "Kein Druckfortschritt": "No print progress",
  "Düse und Filament prüfen, dann fortsetzen.": "Check nozzle and filament, then resume.",
  "Fertige Platten aus dem Regal nehmen. Die Farm macht dann von selbst weiter.": "Take finished plates out of the rack. The farm then continues by itself.",
  "Filament passt nicht zur Datei": "Filament does not match the file",
  "Passende Spule einlegen oder die Zuordnung ändern, dann fortsetzen.": "Load a matching spool or change the assignment, then resume.",
  "Bewegung des OTTOeject hängt": "OTTOeject movement is stuck",
  "OTTOeject prüfen und eine Platte von Hand abnehmen, dann fortsetzen.": "Check the OTTOeject and take off a plate by hand, then resume.",
  "Kollisionsgefahr durch die Druckdatei": "Collision risk caused by the print file",
  "Datei prüfen. Fortsetzen druckt sie trotzdem.": "Check the file. Resuming prints it anyway.",
  "Greifer-Inhalt unbekannt": "Gripper contents unknown",
  "Am Greifer nachsehen und eine Platte abnehmen, dann bestätigen und fortsetzen.": "Look at the gripper and remove any plate, then confirm and resume.",
  "Im Greifer hängt eine Platte": "A plate is in the gripper",
  "Die Platte zurücklegen lassen oder von Hand abnehmen und bestätigen.": "Have the plate put back, or remove it by hand and confirm.",
  "Bestätigt": "Confirmed",
  "Der Stand ist eingetragen. Jetzt fortsetzen.": "Recorded. You can resume now.",
  "Profil löschen": "Delete profile",
  "Aus dem Projekt entfernen": "Remove from project",
  "Die eingemessenen Tür-Positionen gehen verloren.": "The calibrated door positions will be lost.",
  "Der eigene G-code geht verloren.": "Your custom G-code will be lost.",
  "Adresse und Zugang der HA-Kamera werden gelöscht.": "The address and access token of the HA camera are deleted.",
  "Der Drucker fährt sofort los. Druckbett vorher prüfen.": "The printer starts moving immediately. Check the print bed first.",
  "Printloom-Server nicht erreichbar — Anzeigen können leer oder veraltet sein. Es wird laufend neu versucht.": "Printloom server not reachable — what you see may be empty or outdated. Retrying continuously.",
  "Verbindung zum Printloom-Server ist wieder da. Neu laden, damit alle Listen stimmen — nicht gespeicherte Eingaben vorher sichern.": "The connection to the Printloom server is back. Reload so that all lists are correct — save unsaved input first.",
  "Geräte nicht geladen: {0}": "Devices not loaded: {0}",
  "keins": "none",
  "Druckbett nicht als leer bekannt": "Print bed is not known to be empty",
  "Die Platte aus dem Drucker nehmen, dann bestätigen und fortsetzen.": "Remove the plate from the printer, then confirm and resume.",
  "Keine leeren Platten mehr": "No empty plates left",
  "Leere Platten einlegen und den Bestand im Regal eintragen, dann fortsetzen.": "Load empty plates and enter the stock in the rack, then resume.",
  "Druck ist zu hoch für das Regal": "Print is too tall for the rack",
  "Datendatei oder Regal-Daten unlesbar": "Data file or rack data unreadable",
  "Unter System → Datenspeicher und im Regal prüfen, dann fortsetzen.": "Check under System → Data storage and in the rack, then resume.",
  "Drucker ist nicht frei": "Printer is not free",
  "Am Drucker prüfen, ob noch ein Druck läuft oder ein Fehler ansteht, dann fortsetzen.": "Check on the printer whether a print is still running or an error is pending, then resume.",
  "Druck unterbrochen": "Print interrupted",
  "Am Drucker nachsehen: Läuft der Druck weiter oder ist er abgebrochen, fortsetzen. Nach einem Abbruch geht es weiter wie bei „Druck fehlgeschlagen“ eingestellt.": "Check at the printer: if the print is running again or was aborted, resume. After an abort it continues as set for “Print failed”.",
  "Kein Platz über dem Ablagefach": "No space above the storage slot",
  "Das genannte Fach räumen und im Regal auf leer stellen, dann fortsetzen.": "Clear the slot named here and set it to empty in the rack, then resume.",
  "Fach {0} ist belegt, der Druck für Fach {1} ragt dort hinein": "Slot {0} is occupied; the print for slot {1} reaches into it",
  "Der Drucker ist im Leerlauf, der Druck war erst bei {0} %": "The printer is idle, but the print was only at {0} %",
  "Druckstart nicht bestätigt": "Print start not confirmed",
  "Am Drucker nachsehen: Ist der Druck fertig oder gescheitert, fortsetzen. Wurde nicht gedruckt, die Farm stoppen.": "Check at the printer: if the print is finished or failed, resume. If nothing was printed, stop the farm.",
  "Alle Jobs warten": "All jobs are waiting",
  "Passende Spule einlegen oder Fächer räumen. Die Farm prüft alle 30 Sekunden neu.": "Load a matching spool or clear slots. The farm checks again every 30 seconds.",
  "Unerwarteter Fehler in der Farm": "Unexpected error in the farm",
  "Arm, Drucker und Regal prüfen, dann die Farm neu starten.": "Check arm, printer and rack, then restart the farm.",
  "Der Arm legt nicht auf den Magazin-Stapel zurück: Die leere Platte von Hand vom Greifer nehmen, auf den Stapel legen, den Bestand im Regal eintragen und bestätigen.": "The arm does not put plates back onto the magazine stack: take the empty plate off the gripper by hand, put it on the stack, enter the stock in the rack and confirm.",
  "Zurücklegen ist hier nicht möglich: Die leere Platte von Hand vom Greifer nehmen, ins Regal legen und dort als leere Platte markieren, dann bestätigen.": "Putting it back is not possible here: take the empty plate off the gripper by hand, put it into the rack, mark it there as an empty plate, then confirm.",
  "Noch keine Sequenz gespeichert — Setup-Assistent abschließen oder den Sequenz-Editor einmal öffnen und speichern": "No sequence saved yet — finish the setup assistant or open the sequence editor once and save",
  "Regal {0} Fach {1} nachsehen — das Greifen der leeren Platte ist gescheitert": "Check rack {0} slot {1} — grabbing the empty plate failed",
  "Keine Platte im Greifer": "No plate in the gripper",
  "Es wird nichts eingelegt. Greifer und Drucker prüfen, Platten abnehmen, dann fortsetzen: Der Job beginnt neu.": "Nothing is being loaded. Check gripper and printer, remove any plates, then resume: the job starts again.",
  "Ein Start wird gerade geprüft — einen Moment warten": "A start is being checked — wait a moment",
  "Notaus aktiv — es hat sich nichts bewegt": "Emergency stop active — nothing has moved",
  "Diese Aktion wird gerade nicht angeboten — Seite neu laden": "This action is not available right now — reload the page",
  "Eine Platte wird gerade zurückgelegt — bitte warten": "A plate is being put back — please wait",
  "Der OTTOeject fährt gerade — einen Moment warten": "The OTTOeject is moving — please wait a moment",
  "Schritt „{0}“ referenziert mit einer Platte am Greifer — vor das Greifen oder hinter das Ablegen setzen": "Step “{0}” homes with a plate in the gripper — move it before the grab or after the store/load step",
  "Schritt „{0}“ legt eine Platte ein, aber kein Schritt holt sie erkennbar — zum Greifen „Aus Magazin holen“ oder ein Macro GRAB_FROM_RACK oder GRAB_FROM_SLOT_… verwenden": "Step “{0}” loads a plate, but no step visibly picks one up — use “Grab from magazine” or a GRAB_FROM_RACK or GRAB_FROM_SLOT_… macro for grabbing",
  "Der Dateiname darf nicht leer sein": "The file name must not be empty",
  "Nur .gcode und .3mf-Dateien können analysiert werden": "Only .gcode and .3mf files can be analysed",
  "Datei nicht auf Disk gefunden": "File not found on disk",
  "Auto Farm oder Stresstest läuft — Regal-Aufbau erst nach dem Stopp ändern": "Auto Farm or stress test is running — change the rack setup only after stopping",
  "Auto Farm oder Stresstest läuft — erst stoppen": "Auto Farm or stress test is running — stop it first",
  "Für diese Datei gibt es kein Zurücksetzen": "This file cannot be reset",
  "Die Datei ist lesbar — kein Zurücksetzen nötig": "The file is readable — no reset needed",
  "Backup-Passwort zu kurz (mindestens 8 Zeichen)": "Backup password too short (at least 8 characters)",
  "Ungültiges Backup": "Invalid backup",
  "code und strings oder translations erforderlich": "code and strings or translations required",
  "Unbekannte Dashboard-Ansicht": "Unknown dashboard view",
  "Ungültiges Layout": "Invalid layout",
  "Kein Installer-Asset im Release gefunden": "No installer asset found in the release",
  "Notaus aktiv — erst „Betrieb fortsetzen“ (Steuerung), dann wieder bewegen.": "Emergency stop active — first “Resume operation” (Control), then move again.",
  "Positionsfelder ohne Zahl": "Position fields without a number",
  "{0} mm ist zu hoch für das Regal — nicht gedruckt": "{0} mm is too tall for the rack — not printed",
  "Den Druck von Hand aus dem Drucker nehmen, dann bestätigen und fortsetzen.": "Remove the print from the printer by hand, then confirm and resume.",
  "Druck von Hand entnommen — nicht eingelagert": "Print removed by hand — not stored",
  "Druck von Hand vom Greifer genommen — nicht eingelagert": "Print taken off the gripper by hand — not stored",
  "Nicht referenziert, und im Greifer hängt eine Platte — abnehmen, dann weiter": "Not homed, and a plate is in the gripper — remove it, then continue",
  "Unklar, ob der Arm steht — nicht übernommen": "Unclear whether the arm has stopped — not applied",
  'Log leeren': 'Clear log',
  'Leert die Anzeige. Das Log-File bleibt.': 'Clears the display. The log file stays.',
  'Arm fährt noch …': 'Arm is still moving …',
  'Arm fährt noch — warten, bis er steht': 'Arm is still moving — wait until it has stopped',
  'Arm steht nach 3 Minuten noch nicht — nachsehen': 'Arm still has not stopped after 3 minutes — please check',
  '{0} — fährt noch. Der Bestand ist schon um 1 gesenkt; bricht die Fahrt ab, bitte im Regal berichtigen.': '{0} — still moving. The stock is already reduced by 1; if the move aborts, please correct it in the rack.',
  'Magazin R{0}: Bestand nicht gebucht ({1}) — im Regal von Hand eintragen, sonst greift der Arm in falscher Höhe': 'Magazine R{0}: stock not updated ({1}) — enter it by hand in the rack, otherwise the arm grips at the wrong height',
  'Magazin leer — Bestand im Regal eintragen': 'Magazine empty — enter the stock in the rack',
  'Überschreibt die eingemessenen Y/Z- und Tür-Werte; die eingemessene X bleibt.': 'Overwrites the measured Y/Z and door values; the measured X stays.',
  'Ohne Achsgrenzen prüft Printloom Fahrten nicht mehr auf das obere Ende.': 'Without axis limits Printloom no longer checks moves against the upper end.',
}

/* ── Welche Sprachen gibt es, welche sind aktiv? ──────────────────────────── */
const isBuiltin = (code) => !!packOf(code)

/* Im Store aktivierte, ausgelieferte Pakete (Cache des Servers; ohne Wahl: Standard).
   Deutsch ist als Quelltext immer dabei. */
export function activePacks() {
  let list = null
  try { list = JSON.parse(readStore(ACTIVE_KEY) || 'null') } catch { list = null }
  const codes = Array.isArray(list) ? list.map(normalizeCode) : STANDARD
  return PACKS.filter(p => p.code === SOURCE || codes.includes(p.code)).map(p => p.code)
}

/* Eigene Pakete (Datei-Import, Online-Bibliothek), die kein ausgeliefertes ergänzen. */
export function customPacks() {
  return Object.entries(dynamicPacks)
    .filter(([code]) => !isBuiltin(code))
    .map(([code, p]) => ({ code, name: p?.name || code.toUpperCase(),
                           count: Object.keys(p?.strings || {}).length }))
}

/* Eigene Korrekturen zu einem ausgelieferten Paket (gleicher oder älterer Code). */
export function customOverridesFor(code) {
  const target = normalizeCode(code)
  return Object.entries(dynamicPacks)
    .filter(([c]) => normalizeCode(c) === target && isBuiltin(c))
    .map(([c, p]) => ({ code: c, name: p?.name || c, count: Object.keys(p?.strings || {}).length }))
}

/* Sprachen für Umschalter und Setup: aktive ausgelieferte, dann eigene. */
export function availableLanguages() {
  const out = activePacks().map(code => {
    const p = packOf(code)
    return { code: p.code, name: p.name, short: p.short, builtin: true }
  })
  for (const c of customPacks()) out.push({ code: c.code, name: c.name, short: c.code.toUpperCase(), builtin: false })
  return out
}

/* Eigene Texte für eine Sprache — alle eigenen Pakete mit diesem Code (auch ältere
   Schreibweisen) zusammen. Sie gehen dem ausgelieferten Paket vor: So bleiben
   Korrekturen eines Muttersprachlers erhalten, und was ihnen fehlt, kommt aus dem
   ausgelieferten Paket. */
let customCache = { lang: null, strings: null }
function customStrings(lang) {
  if (customCache.lang !== lang) {
    const merged = {}
    for (const [c, p] of Object.entries(dynamicPacks)) {
      if (normalizeCode(c) === normalizeCode(lang)) Object.assign(merged, p?.strings || {})
    }
    customCache = { lang, strings: Object.keys(merged).length ? merged : null }
  }
  return customCache.strings
}

/* Eigene Pakete vom Server holen (sonst bleibt der Cache). */
export async function loadLangPacks() {
  try {
    const r = await systemService.getLangInstalled()
    dynamicPacks = (r.data && typeof r.data === 'object') ? r.data : {}
    customCache = { lang: null, strings: null }
    writeStore(PACKS_KEY, JSON.stringify(dynamicPacks))
  } catch (e) { console.warn('Sprachpakete nicht geladen:', e?.message || e) }
}

/* localStorage gibt es nicht überall (Tests, Service-Worker, „Cookies blockiert").
   tr() wird inzwischen auch aus reinen Service-Modulen gerufen — eine Ausnahme
   hier würde dort echte Logik mitreißen, deshalb still auf Deutsch zurückfallen. */
export function currentLang() {
  return readStore(LANG_KEY) || SOURCE
}

/* Eine Übersetzung nachschlagen: eigenes Paket → ausgeliefertes Paket → Englisch →
   deutscher Quelltext. Englisch statt Deutsch als Rückfall (seit v1.1.91): Wer eine
   andere Sprache gewählt hat, liest eher Englisch — bis dahin erschien jeder Text,
   der einem Paket fehlte (nach jedem Update viele), plötzlich deutsch. */
export function lookup(de, lang, { custom = null, pack = null, en = EN_STRINGS } = {}) {
  if (lang === SOURCE) return de
  if (custom && custom[de] != null) return custom[de]
  if (pack && pack[de] != null) return pack[de]
  if (en && en[de] != null) return en[de]
  return de
}

/* tr(germanText, …args): the app is authored in German; pass the exact German
   source string and get the translation for the active language (Kette: lookup()).

   Diese Funktion steht bewusst AUSSERHALB von useLanguage(): Etliche Texte
   stehen in Modul-Konstanten (Status-Tabellen, Schritt-Namen, Fehlergründe) oder
   in reinen Service-Dateien ohne Komponente. Ohne freie Funktion blieben genau
   die hartkodiert. Der Sprachwechsel lädt die Seite neu (siehe setLanguage),
   deshalb ist ein Lesen zur Aufrufzeit immer aktuell. */
export function tr(de, ...args) {
  const lang = currentLang()
  let out = lookup(de, lang, { custom: customStrings(lang), pack: packDict })
  args.forEach((a, i) => { out = out.replaceAll(`{${i}}`, String(a)) })
  return out
}

/* Meldung aus dem Backend übersetzen.

   Das Backend kennt die eingestellte Sprache nicht — die steht im Browser. Es
   schickt deshalb zu Prüf-Meldungen (Geometrie, Layout) neben dem fertigen
   deutschen Satz auch die VORLAGE mit {0}-Platzhaltern und die Werte einzeln.
   Hier wird die Vorlage übersetzt und dann gefüllt. Werte, die selbst Text sind
   (z. B. „Auswerfen"), sind wieder Übersetzungs-Schlüssel und laufen erneut
   durch tr(); Zahlen bleiben, wie sie sind.
   Ohne Vorlage (älteres Backend) bleibt der mitgelieferte Satz stehen. */
export function trProblem(p) {
  if (!p) return ''
  if (typeof p === 'string') return tr(p)
  if (!p.template) return p.message || ''
  const args = (p.params || []).map(v => (typeof v === 'string' ? tr(v) : v))
  return tr(p.template, ...args)
}

/* BCP-47-Kennung für Datum/Uhrzeit/Zahlen. Ohne die stünde in der englischen
   Oberfläche weiter „24.07.2026" statt „07/24/2026". */
export function locale() {
  const lang = currentLang()
  return packOf(lang)?.locale || dynamicPacks[lang]?.locale || lang
}

// Bis v1.1.75 lieferte useLanguage zusätzlich t('nav.…') aus einem zweiten, alten
// Wörterbuch. Alles läuft jetzt über tr() mit dem deutschen Quelltext als Schlüssel;
// das Feld `translations` alter Sprachpakete wird angenommen, aber nicht mehr gelesen.
export function useLanguage() {
  return { lang: currentLang(), tr, locale: locale() }
}

/* Gibt es die Sprache (noch)? Sonst Englisch — ein gelöschtes eigenes Paket soll nicht
   auf Deutsch zurückwerfen, wer etwas anderes als Deutsch gewählt hatte. */
export function resolveLang(code) {
  const raw = String(code || '').trim()
  if (!raw) return SOURCE
  const p = packOf(raw)              // ausgeliefert (auch ältere Schreibweise wie „zh")
  if (p) return p.code
  if (dynamicPacks[raw]) return raw  // eigenes Paket
  return raw.toLowerCase() === SOURCE ? SOURCE : FALLBACK
}

const withTimeout = (promise, ms) => Promise.race([
  promise, new Promise((_, rej) => setTimeout(() => rej(new Error(`timeout ${ms} ms`)), ms))])

/* Beim Start, VOR dem ersten Bild (main.jsx): Wahl vom Server holen, eigene Pakete
   laden, das Wörterbuch der Sprache nachladen. Antwortet der Server nicht, gilt der
   Cache — die Oberfläche startet trotzdem. Hatte der Server noch keine Wahl (Update
   von ≤ v1.1.90), wird die des Browsers übernommen statt auf Deutsch zu fallen. */
export async function initLanguage({ timeoutMs = 2500 } = {}) {
  let server = null
  try { server = (await withTimeout(systemService.getUiLanguage(), timeoutMs)).data }
  catch (e) { console.warn('Sprache vom Server nicht gelesen — nehme den Browser-Stand:', e?.message || e) }
  await withTimeout(loadLangPacks(), timeoutMs).catch(e => console.warn('Sprachpakete:', e?.message || e))
  const browser = readStore(LANG_KEY)
  if (server && Array.isArray(server.active)) writeStore(ACTIVE_KEY, JSON.stringify(server.active))
  let lang = server?.language || browser || SOURCE
  if (server && !server.language && browser && browser !== SOURCE) {
    systemService.setUiLanguage({ language: normalizeCode(browser) })
      .catch(e => console.warn('Sprache nicht an den Server übertragen:', e?.message || e))
  }
  lang = resolveLang(lang)
  writeStore(LANG_KEY, lang)
  packDict = null
  const pack = packOf(lang)
  if (pack?.load) {
    try { packDict = (await pack.load()).default }
    catch (e) { console.warn(`Sprachpaket ${lang} nicht geladen — Englisch als Rückfall:`, e?.message || e) }
  }
  return lang
}

/* Sprache wählen: für die ganze Installation speichern, dann neu laden. */
export async function setLanguage(lang) {
  const code = resolveLang(lang)
  writeStore(LANG_KEY, code)
  try { await withTimeout(systemService.setUiLanguage({ language: code }), 4000) }
  catch (e) { console.warn('Sprache nur in diesem Browser gespeichert:', e?.message || e) }
  window.location.reload()
}

/* Paket im Store aktivieren/deaktivieren (Deutsch und die gewählte Sprache bleiben). */
export async function setPackActive(code, on) {
  const c = normalizeCode(code)
  const cur = activePacks()
  if (!on && (c === SOURCE || c === resolveLang(currentLang()))) return cur
  const next = on ? [...new Set([...cur, c])] : cur.filter(x => x !== c)
  const r = await systemService.setUiLanguage({ active: next })
  const saved = Array.isArray(r?.data?.active) ? r.data.active : next
  writeStore(ACTIVE_KEY, JSON.stringify(saved))
  return activePacks()
}

/* Returns all translateable German source strings with their English reference
   translations as values — ready to hand to an AI ("translate each value to XY"). */
export function getTranslationTemplate() {
  return { ...EN_STRINGS }
}
