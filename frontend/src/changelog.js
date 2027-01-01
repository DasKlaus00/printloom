/* Patchnotes der letzten Updates — zweisprachig (de/en), neueste zuerst.
   Wird auf der System-Seite unter „Version" angezeigt. Bei jedem Release oben
   einen Eintrag ergänzen (die Anzeige zeigt die neuesten fünf). */

export const CHANGELOG = [
  {
    version: '1.1.108',
    de: [
      'Kompakt-Regal: Für das oberste Fach kannst du jetzt eine größte Druckhöhe eintragen, zum Beispiel wenn darüber Stützen oder Halter sitzen. Du findest sie unter Regal → Einstellungen und im Setup-Assistenten: „Offen ohne Grenze“, „Offen bis … mm“ oder „Zu“, auf Wunsch je Regal. Höhere Drucke legt Printloom von selbst in ein tieferes Fach.',
      'Gemeint ist die Höhe des Drucks. Der Arm hebt ihn beim Einlegen an, darum muss über ihm noch Platz bis zum Hindernis sein. Wie viel, steht direkt beim Feld, sobald Printloom weiß, wie weit der Arm anhebt.',
      'Die Grenze und die Angabe „Zu“ bleiben erhalten, wenn du die Regalzahl oder Bauart änderst und wieder zurückstellst, alle Regale angleichst oder ein älteres Backup einspielst. Im Zweifel gilt der strengere Wert.',
      'Alles ist in der Simulation geprüft, noch nicht an einer echten Anlage. Bleib daneben, wenn der Arm zum ersten Mal einen hohen Druck ins oberste Fach legt.',
    ],
    en: [
      'Compact rack: you can now enter a maximum print height for the top slot, for example if there are supports or holders above it. You find it under Rack → Settings and in the setup assistant: “Open, no limit”, “Open up to … mm” or “Closed”, per rack if you like. Printloom puts taller prints into a lower slot by itself.',
      'This means the height of the print. The arm lifts it while storing, so there has to be some space left between the print and the obstacle. How much is shown right at the field as soon as Printloom knows how far the arm lifts.',
      'The limit and the setting “Closed” are kept when you change the number or type of racks and change it back, make all racks the same or restore an older backup. If in doubt, the stricter value applies.',
      'Everything was checked in a simulation, not yet on a real machine. Stay next to it the first time the arm puts a tall print into the top slot.',
    ],
  },
  {
    version: '1.1.107',
    de: [
      'Zwei Printloom an einem Arm: Nur eines darf fahren. Das andere zeigt, wer den Arm hat, und du kannst ihn bewusst übernehmen. Danach musst du Greifer, Druckbett und Regal ansehen und bestätigen; bis dahin sind auch Handfahrten, Direktdruck und Bettfahrten gesperrt. Das wirkt erst, wenn beide Printloom diese Version haben.',
      'Kompakt-Regal: Beim Einlagern rechnet Printloom in Millimetern und berücksichtigt, wie hoch der Arm die Platte anhebt. Manche Drucke brauchen dadurch ein Fach mehr. Auch von Hand legt der Arm nicht mehr direkt über etwas ab, das im Fach darunter liegt.',
      'Kompakt-Regal, freiwillig: Trag unter Regal → Einstellungen die Dicke des Greifers und die freie Höhe über Fach 1 ein. Dann legt die Farm Drucke auch zwischen und über vorhandene. Ohne die Maße bleibt diese Funktion aus. Ist kein Fach frei, nennt Printloom je Regal den Grund.',
      '„Entnommen“: Halte die Taste am Fach kurz gedrückt, wenn du einen Druck herausnimmst. Zehn Sekunden lang kannst du das rückgängig machen. Danach zeigt Printloom, in welches Fach die nächste leere Platte gehört; eingetragen wird sie erst mit „Liegt drin“.',
      'Auto Farm: „iPad“ als eigene Ansicht. „Zu tun“ sammelt, was gerade jemand erledigen muss. Eine Vorschau zeigt, bis wann die Farm läuft und was dann fehlt, und der Morgenbericht, was über Nacht gedruckt wurde und wo es liegt. Ist das Regal voll, schlägt Printloom vor, was du entnehmen oder vorziehen kannst.',
      '„Greifen testen“ direkt am Fach, mit Zurücklegen. Rote Meldungen in der Kalibrierung nennen den falschen Wert und springen zur Stelle.',
      'Schnellere Armfahrten (Kalibrierung, ganz unten) und Bett senken, während die Tür aufgeht (Konfiguration → Allgemein): einzeln schaltbar, ab Werk aus. Auto Farm zeigt, wie lange die Schritte eines Plattenwechsels dauern.',
      'Fehler behoben: Nimmst du in der Pause den fertigen Druck vom Greifer und bestätigst das, fährt der Arm nicht mehr leer ins Regal. „Fach anfahren“ rechnete bei gemischten Regalen mit der falschen Bauart. Auf lange Bettfahrten wartete Printloom höchstens 30 Sekunden.',
      'Alles ist in der Simulation geprüft, noch nicht an einer echten Anlage. Bleib beim ersten Lauf daneben, auch wenn du einen der neuen Schalter einschaltest.',
    ],
    en: [
      'Two Printlooms on one arm: only one of them may move it. The other shows who has the arm, and you can deliberately take it over. After that you have to look at the gripper, print bed and rack and confirm; until then manual moves, direct prints and bed moves are locked too. This only works once both Printlooms run this version.',
      'Compact rack: when storing a print, Printloom calculates in millimetres and takes into account how far the arm lifts the plate. Some prints therefore need one more slot. Manual moves no longer put a plate directly above something lying in the slot below either.',
      'Compact rack, optional: under Rack → Settings, enter the thickness of the gripper and the free height above slot 1. The farm then also stores prints between and above existing ones. Without these measurements this feature stays off. If no slot is free, Printloom gives the reason for each rack.',
      '“Removed”: briefly hold the button on the slot when you take out a print. You can undo it for ten seconds. Printloom then shows which slot the next empty plate belongs in; it is only entered once you confirm “It is in”.',
      'Auto Farm: “iPad” as its own view. “To do” collects what somebody has to take care of right now. A preview shows how long the farm will run and what will be missing then, and the morning report shows what was printed overnight and where it is. If the rack is full, Printloom suggests what to take out or which job to move forward.',
      'Test gripping directly on the slot, including putting the plate back. Red messages in the calibration name the wrong value and jump to it.',
      'Faster arm moves (Calibration, at the very bottom) and lowering the bed while the door opens (Configuration → General): each can be switched separately and is off by default. Auto Farm shows how long the steps of a plate change take.',
      'Fixed: if you take the finished print off the gripper during a pause and confirm it, the arm no longer drives to the rack empty. “Move to slot” used the wrong rack type with mixed racks. Printloom waited no more than 30 seconds for long bed moves.',
      'Everything was checked in a simulation, not yet on a real machine. Stay next to it for the first run, and also when you turn on one of the new switches.',
    ],
  },
  {
    version: '1.1.106',
    de: [
      'Kompakt-Regal: Im Setup-Assistenten wählst du beim Schritt „Regal“, wo du mit den leeren Platten beginnst: „Oben, ab Fach 1“ (wie bisher) oder „Unten, ab dem letzten Fach“. Bei „Unten“ trägt Printloom sie im letzten Regal von unten nach oben ein, bei 22 Fächern also 22, 21, 20 und so weiter. Geholt wird weiter immer die unterste.',
      'Gesperrte und belegte Fächer lässt Printloom dabei aus. Passen die Platten nicht alle ins letzte Regal, geht es im Regal davor weiter. Der Assistent zeigt dir vor dem Speichern, in welche Fächer die Platten gehören.',
      'Stellst du die Reihenfolge später um, bleiben die eingetragenen Platten stehen. Erst mit „Ich habe die Platten umgelegt, neu eintragen“ ändert Printloom sie. Dasselbe gilt, wenn du nur die Anzahl änderst und dadurch ein eingetragenes Fach als leer gelten würde.',
      'Selbst getippter G-code: Printloom schickt jetzt genau die Zeilen an den Arm, die es vorher geprüft hat. Ungewöhnliche Zeilenumbrüche können die Sperre nicht mehr umgehen.',
      'Alles ist in der Simulation geprüft, noch nicht an einer echten Anlage. Miss das unterste Fach ein und bleib beim ersten Lauf daneben.',
    ],
    en: [
      'Compact rack: in the setup assistant, step “Rack”, you choose where you start with the empty plates: “Top, from slot 1” (as before) or “Bottom, from the last slot”. With “Bottom” Printloom enters them in the last rack from bottom to top, so with 22 slots 22, 21, 20 and so on. The arm still always takes the lowest one.',
      'Printloom skips locked and occupied slots. If the plates do not all fit in the last rack, it continues in the rack before it. Before you save, the assistant shows which slots the plates belong in.',
      'If you change the order later, the plates already entered stay where they are. Printloom only changes them when you tick “I have moved the plates, enter them again”. The same applies if you only change the number and a slot with a plate would then count as empty.',
      'G-code you type yourself: Printloom now sends the arm exactly the lines it checked before. Unusual line breaks can no longer get around the lock.',
      'Everything was checked in a simulation, not yet on a real machine. Calibrate the lowest slot and stay next to it for the first run.',
    ],
  },
  {
    version: '1.1.105',
    de: [
      'Einzelne Fächer sperren: „Fach sperren“ nimmt jetzt nur dieses eine Fach aus, in Auto Farm und auf der Regal-Seite. Bisher blieb beim Kompakt-Regal oft das ganze Regal zu. Das Fach muss leer sein, alle anderen laufen weiter.',
      'Regal-Seite: Neuer Block „Erstes und letztes Fach“. Damit sperrst du je Regal das oberste oder unterste Fach dauerhaft, zum Beispiel weil der Arm dort nicht gut hinkommt. Ab Werk ist nichts gesperrt.',
      'Liegt in einem Fach etwas, nimm „Als belegt markieren“. Der Arm hält dann Abstand. Fächer, die du oder die Farm bisher gesperrt haben, gelten weiter als belegt. Ist so ein Fach leer, gib es frei oder sperre es neu.',
      'Fehler behoben: Nach dem Entsperren blieb die alte Druckhöhe im Fach stehen, und die Farm hielt leere Platten darüber für blockiert. Reste in freien Fächern entfernt Printloom nach dem Update selbst und nennt die Fächer im Farm-Log. Sieh dort nach, ob sie wirklich leer sind.',
      'Gibst du ein gesperrtes Fach frei, während die Farm läuft, prüft Printloom vorher, ob der Arm dort hinkommt.',
      'Selbst getippter G-code: Hängt eine Platte am Magnet-Greifer, erkennt die Sperre jetzt auch Bögen, Zeilennummern und einen verschobenen Nullpunkt.',
      'Alles ist in der Simulation geprüft, noch nicht an einer echten Anlage. Bleib beim ersten Lauf daneben.',
    ],
    en: [
      'Lock single slots: “Lock slot” now takes out only that one slot, in Auto Farm and on the rack page. Before, a compact rack often stayed closed as a whole. The slot must be empty, all others keep working.',
      'Rack page: new block “First and last slot”. Use it to lock the top or bottom slot of a rack permanently, for example because the arm does not reach it well. Nothing is locked by default.',
      'If something is in a slot, use “Mark as occupied”. The arm then keeps its distance. Slots that you or the farm locked before still count as occupied. If such a slot is empty, release it or lock it again.',
      'Bug fixed: after unlocking, the old print height stayed in the slot, and the farm treated empty plates above it as blocked. After the update Printloom removes leftovers in free slots itself and names the slots in the farm log. Please check that they are really empty.',
      'If you release a locked slot while the farm is running, Printloom first checks that the arm can reach it.',
      'G-code you type yourself: with a plate on the magnetic gripper, the lock now also recognizes arcs, line numbers and a shifted zero point.',
      'Everything was checked in a simulation, not yet on a real machine. Stay next to it for the first run.',
    ],
  },
  {
    version: '1.1.104',
    de: [
      'Kompakt-Regal: Leere Platten holt der Arm jetzt immer von unten, also zuerst die mit der höchsten Fachnummer. Drucke kommen weiter von oben, ab Regal 1, Fach 1.',
      'Kompakt-Regal: Ist sonst kein Platz mehr, legt die Farm Drucke unter die leeren Platten. Ein Fach bleibt dazwischen frei, und die Höhe des Drucks muss bekannt sein.',
      'Kompakt-Regal: Reicht der Weg nach unten in einem Fach nicht, lehnt Printloom die Fahrt vorher ab. Bisher senkte der Arm nur bis Z 0 ab, und die Platte löste sich nicht sauber. Startet die Farm nach dem Update deshalb nicht, nennt die Meldung das Fach: Regal höher setzen und neu einmessen.',
      'Magnet-Greifer: Der leere Arm fährt von Fach zu Fach, ohne sich jedes Mal ganz zurückzuziehen. Von Hand am Drucker mit Tür zieht er sich weiter ganz zurück, denn sie kann halb offen stehen.',
      'Neue Sperre: Hängt eine Platte am Magnet-Greifer oder ist das unklar, fährt der Arm von Hand nur zum Ablegen, zum Einlegen oder zurück. Ist er leer, bestätigst du das in der Kalibrierung mit „Greifer ist leer“. Auch die Farm fragt nach einer von Hand geholten Platte.',
      'Kalibrierung: Feinjustierungen werden gesammelt und erst mit „Speichern“ übernommen, dazu „Verwerfen“ und „Neu laden“. Oben steht, was noch nicht gespeichert ist und wann die Werte geladen wurden. Hat sich ein Wert inzwischen an anderer Stelle geändert, zeigt Printloom beide.',
      'Alles ist in der Simulation geprüft, noch nicht an einer echten Anlage. Miss nach einem Umbau jedes Regal in einem Fach neu ein und bleib beim ersten Lauf daneben.',
    ],
    en: [
      'Compact rack: the arm now always takes empty plates from the bottom, so the highest slot number first. Prints still go in from the top, starting with rack 1, slot 1.',
      'Compact rack: if there is no other space left, the farm stores prints below the empty plates. One slot stays free in between, and the height of the print must be known.',
      'Compact rack: if a slot is too low for the full movement, Printloom refuses before moving. Before, the arm only went down to Z 0 and the plate did not release properly. If the farm does not start after the update for this reason, the message names the slot: raise the rack and calibrate it again.',
      'Magnetic gripper: the empty arm moves from slot to slot without pulling back all the way each time. When you move it by hand at a printer with a door, it still pulls back fully, because the door may be half open.',
      'New lock: if a plate is on the magnetic gripper, or this is unclear, moving by hand only works for storing, loading or going back. If the gripper is empty, confirm it on the calibration page with “Gripper is empty”. The farm also asks about a plate you picked up by hand.',
      'Calibration: fine adjustments are collected and only applied with “Save”, with “Discard” and “Reload” next to it. At the top you see what is not saved yet and when the values were loaded. If a value was changed elsewhere in the meantime, Printloom shows both.',
      'Everything was checked in a simulation, not yet on a real machine. After changing the setup, calibrate one slot of every rack again and stay next to it for the first run.',
    ],
  },
  {
    version: '1.1.103',
    de: [
      'Farm läuft weiter: Ein Netzfehler beim Senden kostet keinen Job mehr, die Datei wird wiederholt und die Platte weiterbenutzt. Fehlt das Filament oder ist das Magazin leer, wird ein passender anderer Job vorgezogen oder die Farm wartet und sagt, was zu tun ist.',
      'Neustart von Printloom während eines Drucks: Der laufende Druck lässt sich auf Knopfdruck übernehmen, danach geht es mit Auswerfen und der Warteschlange weiter.',
      'Fehldruck: Hält die Farm an, wählst du auf der Karte „Platte ist sauber“ oder „Platte tauschen“. „Fortsetzen“ druckt nicht mehr ungefragt auf die Reste.',
      'Hohe Drucke: Ist ein Druck höher, als der Arm beim Auswerfen holen kann, fährt nichts. Die Farm wartet, bis du ihn herausnimmst. Die Grenze steht ab Werk auf 200 mm und lässt sich einstellen; ab etwa 140 mm weist Printloom darauf hin, sie erst zu messen.',
      'Original- und Kompakt-Regale lassen sich mischen (nur mit Magnet-Greifer): Bauart, Fächer und Abstand je Regal im Setup. Ältere Versionen kennen das nicht: Mische erst, wenn du nicht mehr zurückwechseln willst.',
      'Neue Regalansicht auf Auto-Farm, Dashboard und Regal: Gestrichelte Platten zeigen, wohin die nächsten Drucke kommen. Vor dem Start siehst du eine Vorschau. Der Tag- und Nachtplan schlägt eine Reihenfolge vor, geändert wird nur auf Knopfdruck.',
      'Tägliche Sicherung auf diesem Rechner, ohne Zugangsdaten, mit Zurückholen unter System. Dazu Wartungszähler, Fotos zu Fehlern und auf Wunsch ein Morgenbericht als Mitteilung.',
      'Versuch, ab Werk aus: Meldet die Kamera des Druckers Spaghetti oder eine schlechte erste Schicht, warnt Printloom oder hält Farm und Drucker an.',
      'Der Start ist jetzt gesperrt, wenn der Zyklus das Bett mit G28 referenziert, solange der fertige Druck darauf steht, oder wenn der eingetragene Platz je Fach nicht zum gefahrenen Abstand passt. Die Meldung nennt den Schritt oder das Regal. Trage bei einem neuen Magazin den Bestand ein, es zählt jetzt ab 0.',
      'Sicherer: Die Farm hält an, wenn der Drucker zwischendurch aus war und die Lage seines Betts nicht mehr kennt, oder wenn während einer Wartezeit jemand am Drucker selbst gedruckt hat. Bei vollem Regal wird der laufende Druck weiter überwacht.',
      'Behoben: Ein nach einem Neustart übernommener Druck wird nicht mehr wegen der Mindestdruckzeit abgebrochen. Geänderte Betriebszeiten wirken auch, während die Farm darauf wartet. Die KI hebt keine Pause auf, die schon am Drucker selbst bestand.',
      'Bedienung: Jedes Feld und jede Taste hat einen Namen für Vorleseprogramme, dazu größere Tasten und besserer Kontrast.',
      'Alles ist in der Simulation geprüft, noch nicht an einer echten Anlage. Bleib beim ersten Lauf daneben.',
    ],
    en: [
      'The farm keeps going: a network error while sending no longer costs a job, the file is sent again and the plate is reused. If filament is missing or the magazine is empty, a suitable other job goes first or the farm waits and says what to do.',
      'Restarting Printloom during a print: you can take over the running print with one button, then ejecting and the queue continue.',
      'Failed print: when the farm stops, you choose “Plate is clean” or “Swap plate” on the card. “Resume” no longer prints onto the remains without asking.',
      'Tall prints: if a print is taller than the arm can take when ejecting, nothing moves. The farm waits until you remove it. The limit is 200 mm by default and can be changed; from about 140 mm Printloom reminds you to measure it first.',
      'Original and compact racks can be mixed (magnetic gripper only): type, slots and spacing per rack in the setup. Older versions do not know this: only mix them once you no longer want to go back.',
      'New rack view on Auto Farm, dashboard and rack: dashed plates show where the next prints will go. Before starting you see a preview. The day and night plan suggests an order, nothing changes until you press the button.',
      'Daily backup on this computer, without credentials, with restore under System. Also maintenance counters, photos of errors and, if you want, a morning report as a notification.',
      'Experimental, off by default: if the printer’s camera reports spaghetti or a bad first layer, Printloom warns or pauses the farm and the printer.',
      'The farm no longer starts if the cycle homes the bed with G28 while the finished print is still on it, or if the entered space per slot does not match the spacing the arm moves. The message names the step or the rack. Enter the stock of a new magazine, it now counts from 0.',
      'Safer: the farm stops if the printer was off in between and no longer knows where its bed is, or if someone printed at the printer itself while the farm was waiting. With a full rack the running print is still monitored.',
      'Fixed: a print taken over after a restart is no longer cancelled because of the minimum print time. Changed operating hours also apply while the farm is waiting for them. The AI does not lift a pause that already existed at the printer itself.',
      'Usability: every field and button has a name for screen readers, plus larger buttons and better contrast.',
      'Everything was checked in a simulation, not yet on a real machine. Stay next to it for the first run.',
    ],
  },
  {
    version: '1.1.102',
    de: [
      'Neue Seite „Kalibrierung“: Einmessen geht jetzt an einer Stelle und der Reihe nach, mit Fortschritt je Stufe (Regale, Nehmen, Ablegen, Drucker, Tür, Testen, Feinjustieren). Nach „Position übernehmen“ steht dort der gespeicherte Wert, und genau dorthin fährt der Arm ab jetzt. Der Setup-Assistent führt nach dem letzten Schritt direkt auf diese Seite.',
      'Kompakt-Regal: Du lernst den Ablauf Schritt für Schritt ein, für alle Regale auf einmal. Nehmen: unter die Platte hinein, anheben, herausziehen. Ablegen: etwas höher vorfahren, bis die Platte vorne aufliegt, absenken, gerade hineinschieben, nach unten lösen, zurück. Der bisherige Ablauf bleibt unter „Klassisch“ erhalten. Bestehende Anlagen fahren ihn weiter, bis du auf „Neuen Ablauf verwenden“ drückst.',
      'Feinjustieren ohne Armfahrt: ganzes Regal, Fachabstand, einzelnes Fach, Ablauf und Druckerpunkte in kleinen Schritten verschieben. Zum Bewegen des Arms gibt es jetzt auch 25, 50 und 100 mm; große Schritte sind gesperrt, sobald der Arm im Regal oder Drucker steckt.',
      'Anfahren fährt jetzt immer erst zurück, dann seitlich und in der Höhe, dann gerade vor. Bisher ging es schräg, auch wenn der Arm noch im Fach steckte.',
      'Der Drucker-Tab holt Werte, die an anderer Stelle gespeichert wurden, selbst nach.',
      'Knöpfe zum Anfahren, Einmessen, Greifen testen und Ablegen testen reagieren schon nach knapp einer halben Sekunde Halten.',
      'Wichtig bei Druckern mit Tür: Fährt die Farm eine Sequenz, in der vor „Auswerfen“ der Schritt „Tür öffnen“ fehlt, startet sie nicht mehr, denn der Arm führe gegen die Tür. Ergänze den Schritt im Sequenz-Editor, er weist dich darauf hin. Die Standard-Sequenz enthält ihn jetzt.',
      'Türvorlagen: Die Startwerte zum Öffnen und Schließen der Tür waren falsch berechnet und sind korrigiert. Gespeicherte Werte ändern sich nicht. Hast du sie aus einer Vorlage übernommen, miss die Tür neu ein.',
      'Die Farm und der Stresstest starten nicht mehr, wenn eine Bewegung, die sie fahren würden, außerhalb der Achsen liegt, auch bei nur einem Fach. Ungültige Eingaben bei Fächern, Farm-Einstellungen und Plattennummern werden mit Erklärung abgelehnt.',
      'Eigene Farben: Unter System → Darstellung kannst du die heutigen Farben („OG Printloom“) kopieren und für Hell und Dunkel anpassen, dazu als Datei sichern oder weitergeben. Printloom warnt bei schlecht lesbaren Kombinationen. Die Farben bleiben auf deinem Gerät.',
      'Als App installieren: Die Anleitung für iPad, iPhone, Android und Windows-Taskleiste steht unter System. Je nach Browser geht das nur über HTTPS.',
      'Behoben: Push-Mitteilungen funktionieren auch, wenn Printloom unter einem Unterpfad läuft.',
      'Die neuen Abläufe sind in der Simulation geprüft, noch nicht an einer echten Anlage. Bleib beim ersten Einmessen und beim ersten Lauf daneben.',
    ],
    en: [
      'New “Calibration” page: calibrating now happens in one place and in order, with progress per stage (racks, pick up, store, printer, door, test, fine-tune). After “Save position” you see the saved value, and that is exactly where the arm goes from now on. The setup assistant leads straight to this page after its last step.',
      'Compact rack: you teach the sequence step by step, once for all racks. Pick up: go in under the plate, lift, pull out. Store: move forward slightly higher until the front of the plate rests, lower, push straight in, release downwards, move back. The previous sequence is still available under “Classic”. Existing setups keep using it until you press “Use the new sequence”.',
      'Fine-tune without moving the arm: shift the whole rack, slot spacing, a single slot, the sequence and the printer points in small steps. For moving the arm there are now 25, 50 and 100 mm steps as well; large steps are locked while the arm is inside the rack or printer.',
      'Moving to a point now always goes back first, then sideways and in height, then straight forward. Before, it moved diagonally, even if the arm was still inside a slot.',
      'The Printer tab now picks up values saved elsewhere by itself.',
      'Buttons for moving to a point, calibrating, testing pick-up and testing storing now react after just under half a second of holding.',
      'Important for printers with a door: if the farm runs a sequence that lacks the step “Open door” before “Eject”, it no longer starts, because the arm would hit the door. Add the step in the sequence editor, which points it out. The default sequence now includes it.',
      'Door presets: the starting values for opening and closing the door were calculated wrongly and have been corrected. Saved values do not change. If you took them from a preset, calibrate the door again.',
      'The farm and the stress test no longer start if a movement they would run is outside the axis limits, even for a single slot. Invalid slot values, farm settings and plate numbers are rejected with an explanation.',
      'Your own colours: under System → Appearance you can copy today’s colours (“OG Printloom”), adjust them for light and dark, and save or share them as a file. Printloom warns about combinations that are hard to read. The colours stay on your device.',
      'Install as an app: instructions for iPad, iPhone, Android and the Windows taskbar are under System. Depending on the browser this only works over HTTPS.',
      'Fixed: push notifications also work when Printloom runs under a sub-path.',
      'The new sequences were checked in a simulation, not yet on a real machine. Stay next to it for the first calibration and the first run.',
    ],
  },
  {
    version: '1.1.101',
    de: [
      'KI-Zugriff: Die KI kann auf Wunsch nachsehen, ob das Druckbett leer ist, und es für einen Direktdruck freigeben (Bambu Lab X1, X1C und X1E). Der Schalter „KI darf das Druckbett freigeben“ ist ab Werk aus. Bestätigt wird nur eine sichtbar leere Platte, jede Bestätigung steht mit Bild und Uhrzeit im Protokoll. Vor dem Start der Farm nimmst du die Platte weiterhin selbst heraus.',
      'Vorher legst du auf der Seite „KI-Zugriff“ die Prüfhöhe und ein Referenzbild fest. Stell dich dafür an den Drucker, das Bett fährt hoch. Ohne diese Angaben, nach einem Druck vom Display oder aus dem Slicer und bei zu hohen Drucken bleibt das Bett stehen: Dann bekommt die KI nur ein Foto und kann nichts bestätigen.',
      'Noch nicht an einem echten Drucker erprobt: Bleib bei den ersten Prüfungen daneben. Printloom kann nicht erkennen, ob die KI das Bild richtig beurteilt.',
      'KI-Zugriff: Hast du den Arm von Hand gefahren, hebt nur noch ein reines „Home“ die Sperre für den Direktdruck auf. Eine eigene Home-Sequenz, die danach weiterfährt, zählt nicht mehr.',
    ],
    en: [
      'AI access: on request the AI can check whether the print bed is empty and release it for a direct print (Bambu Lab X1, X1C and X1E). The switch “AI may release the print bed” is off by default. Only a visibly empty plate is confirmed, and every confirmation is logged with picture and time. Before starting the farm you still take the plate out yourself.',
      'First set the check height and a reference picture on the “AI access” page. Stand at the printer for this, the bed moves up. Without them, after a print from the display or the slicer, and with prints that are too tall, the bed stays still: the AI then only gets a photo and cannot confirm anything.',
      'Not yet tried on a real printer: stay next to it for the first checks. Printloom cannot tell whether the AI judges the picture correctly.',
      'AI access: if you moved the arm by hand, only a plain “Home” lifts the lock for direct printing. A custom home sequence that keeps moving afterwards no longer counts.',
    ],
  },
  {
    version: '1.1.100',
    de: [
      'Sicherheit: Die Server-Bausteine (FastAPI, Starlette, Pydantic, python-multipart) sind auf dem aktuellen Stand. Damit entfallen 33 bekannte Sicherheitsmeldungen zu den alten Versionen. An der Bedienung ändert sich nichts.',
      'KI-Zugriff: Hast du den Arm von Hand gefahren, druckt die KI erst wieder direkt, wenn danach „Home“ gelaufen ist. Bisher konnte sie drucken, während der Arm noch im Drucker stand. Für dich und die Farm ändert sich nichts.',
      'Zugangsdaten: Kamera-Adressen mit „@“ im Benutzernamen oder Leerzeichen im Passwort werden jetzt auch als geheim erkannt, im Backup und im Diagnose-Paket.',
    ],
    en: [
      'Security: the server components (FastAPI, Starlette, Pydantic, python-multipart) are up to date. This removes 33 known security advisories for the old versions. Nothing changes in how you use Printloom.',
      'AI access: if you moved the arm by hand, the AI only prints directly again after “Home” has run. Before, it could print while the arm was still inside the printer. Nothing changes for you or the farm.',
      'Credentials: camera addresses with “@” in the user name or a space in the password are now recognized as secret too, in the backup and in the diagnostics package.',
    ],
  },
  {
    version: '1.1.99',
    de: [
      'KI-Zugriff: „Direkt drucken“ hält sich jetzt an dieselben Sperren wie der Start der Farm. Hast du die Farm pausiert, wartet ein Fehler auf dich oder ist nach einem Notaus nicht klar, wo der Arm steht, lehnt Printloom ab. Das gilt auch, wenn es erst während des Sendens passiert. Nach einem Notaus genügt: nachsehen, dann in der Steuerung „Home“. Der Knopf „Drucken“ für dich bleibt unverändert.',
      'Zugangsdaten: Kamera-Passwörter mit Sonderzeichen in der Adresse werden in Logs, Fehlermeldungen, Support-Bericht und Diagnose-Paket jetzt vollständig unkenntlich gemacht und fehlen im normalen Backup.',
      'Support-Log: Eine fremde Anfrage kann keine Wörter in anderen Zeilen mehr schwärzen. Der Rechnername der eigenen Installation ist auch in älteren Logzeilen unkenntlich.',
    ],
    en: [
      'AI access: “Print directly” now follows the same locks as starting the farm. If you paused the farm, an error is waiting for you, or the arm position is unclear after an emergency stop, Printloom refuses. This also applies if it happens while the file is being sent. After an emergency stop it is enough to check the machine and press “Home” in Control. The “Print” button for you is unchanged.',
      'Credentials: camera passwords with special characters in the address are now masked completely in logs, error messages, support report and diagnostics package, and are left out of the normal backup.',
      'Support log: a foreign request can no longer mask words in other lines. The host name of your own installation is also masked in older log lines.',
    ],
  },
  {
    version: '1.1.98',
    de: [
      'KI-Zugriff: Die KI kann jetzt auf Wunsch eine Datei direkt drucken, wie der Knopf „Drucken“ in der Bibliothek, ohne Warteschlange und ohne automatisches Auswerfen. Das Recht „Direkt drucken“ ist ab Werk gesperrt und wird unter „KI-Zugriff“ freigegeben. Die KI fragt dich vorher, ob das Druckbett leer ist. Liegt laut Printloom noch ein Druck darauf, geht es erst weiter, wenn du ihn in Printloom als entnommen bestätigst.',
      'Sicherer Druckstart: Meldet der Drucker noch den Fehler von davor, gilt er nicht mehr als Fehler des neuen Drucks. Bisher konnte der Arm dann eine leere Platte auswerfen, während der Druck gerade anlief. Die Farm wartet jetzt eine Minute und hält im Zweifel an, bis du nachgesehen hast.',
      'Farm-Zustand nicht lesbar oder nicht speicherbar (z. B. Datenträger voll): Greifer und Druckbett gelten nicht mehr still als leer. Die Farm startet und fährt erst weiter, wenn gespeichert werden kann und du nachgesehen hast. Bisher konnte der Arm eine neue Platte auf einen fertigen Druck legen.',
      'Drucker mitten im Druck neu gestartet (Stromausfall): Die Farm hält an und fragt nach. Bisher wartete sie ohne Meldung oder warf ab 90 % den unfertigen Druck aus.',
      'Regal: Wird während des Drucks ein Fach über dem reservierten belegt, hält die Farm vor dem Einlagern an. Ein Fach „Druckt“ zu leeren erfindet keine leere Platte mehr.',
      'Notaus kurz nach „Fortsetzen“: Der Drucker wird wieder angehalten, auch wenn der Befehl noch unterwegs war.',
      'Ein Direktdruck startet nicht mehr doppelt, wenn er zweimal kurz hintereinander ausgelöst wird.',
      'Eigene Sequenzen: Legt ein Schritt eine Platte ein, die kein erkennbarer Schritt geholt hat, sagt Printloom das jetzt vor dem Start. Bisher hielt die Farm bei jedem Job ohne klare Ursache an.',
      'Support-Bericht, Diagnose-Paket und Backup: Rechnernamen, IPv6-Adressen und die Adresse eines Bambu-Druckers sind im Bericht und im Diagnose-Paket jetzt immer unkenntlich. Kamera-Passwörter, die als Parameter in der Adresse stehen, gelten als Zugangsdaten und fehlen dort und im normalen Backup.',
      'Wichtig beim Wechsel von 1.1.84: Das Tempo des Arms kommt nur noch aus dem Drucker-Tab. Wer ihn bisher in Mainsail oder mit einem eigenen M220-Schritt gebremst hat, stellt das Tempo vor dem ersten Lauf dort ein. Eigene Sequenzen, die den Arm mit einer Platte am Greifer referenzieren, starten nicht mehr.',
    ],
    en: [
      'AI access: on request the AI can now print a file directly, like the “Print” button in the library, without queue and without automatic ejecting. The right “Print directly” is locked by default and is allowed under “AI access”. The AI asks you first whether the print bed is empty. If Printloom knows of a print on the bed, it only continues once you confirm in Printloom that it was removed.',
      'Safer print start: if the printer still reports the previous error, it no longer counts as an error of the new print. Before, the arm could eject an empty plate while the print was just starting. The farm now waits one minute and, if in doubt, pauses until you have checked.',
      'Farm state unreadable or cannot be saved (e.g. disk full): gripper and print bed no longer silently count as empty. The farm only starts and moves on once saving works and you have checked. Before, the arm could put a new plate on top of a finished print.',
      'Printer restarted in the middle of a print (power cut): the farm pauses and asks. Before, it waited without a message, or from 90 % on ejected the unfinished print.',
      'Rack: if a slot above the reserved one gets occupied during the print, the farm pauses before storing. Clearing a slot that is “printing” no longer invents an empty plate.',
      'Emergency stop right after “Resume”: the printer is paused again, even if the command was still on its way.',
      'A direct print no longer starts twice when it is triggered twice in quick succession.',
      'Custom sequences: if a step loads a plate that no recognizable step has picked up, Printloom now says so before the start. Before, the farm paused at every job without a clear cause.',
      'Support report, diagnostics package and backup: host names, IPv6 addresses and the address of a Bambu printer are now always masked in the report and in the diagnostics package. Camera passwords given as a parameter in the address count as credentials and are left out there and in the normal backup.',
      'Important when coming from 1.1.84: the speed of the arm now only comes from the Printer tab. If you slowed it down in Mainsail or with your own M220 step, set the speed there before the first run. Custom sequences that home the arm with a plate in the gripper no longer start.',
    ],
  },
  {
    version: '1.1.97',
    de: [
      'KI-Zugriff: Ist „Drucker“ gesperrt, nennen auch die Fehlergründe in Warteschlange und Historie der KI kein geladenes Filament mehr.',
      'KI-Zugriff: Ein entzogenes Recht wirkt jetzt auch dann, wenn die KI im selben Moment einen Druck einreiht oder die Farm startet. Vorher kam beides in diesem kurzen Moment noch durch.',
    ],
    en: [
      'AI access: if “Printer” is locked, the error reasons in queue and history no longer tell the AI which filament is loaded.',
      'AI access: a right you take away now also takes effect while the AI is adding a print or starting the farm at that very moment. Before, both could still go through in that short moment.',
    ],
  },
  {
    version: '1.1.96',
    de: [
      'Neue Sprache: Niederländisch. Unter System → Sprache auswählen. Die Erstübersetzung stammt von Claude, Korrekturen von Muttersprachlern sind willkommen.',
      'KI-Zugriff (MCP): Claude Code und andere KI-Programme können jetzt Ordner in der Bibliothek anlegen und Dateien dorthin verschieben. Dafür muss „Lesen und steuern“ eingestellt sein. Löschen kann die KI weiterhin nichts.',
      'KI-Zugriff hat jetzt eine eigene Seite in der Seitenleiste (vorher unter System). Eine Tabelle legt je Bereich fest, was die KI nicht sieht, was sie lesen und was sie ändern darf: Farm, Warteschlange, Dateien, Hochladen, Drucker, Kamera, Regal, Historie und Log. Ohne eigene Einstellung bleibt alles wie bisher. Ältere Versionen kennen die Tabelle nicht: Wer zurückgeht, schaltet den KI-Zugriff vorher besser aus.',
      'Behoben: Über die Schnittstelle ließ sich eine Datei in einen nicht vorhandenen Ordner legen. Sie war danach nur noch über die Suche zu finden. Und eine offene Bibliothek zeigt jetzt auch Ordner, die eine KI oder ein anderes Gerät angelegt hat.',
    ],
    en: [
      'New language: Dutch. Choose it under System → Language. The initial translation was made by Claude; corrections from native speakers are welcome.',
      'AI access (MCP): Claude Code and other AI programs can now create folders in the library and move files into them. This needs “Read and control”. The AI still cannot delete anything.',
      'AI access now has its own page in the sidebar (previously under System). A table sets for each area what the AI does not see, may read and may change: farm, queue, files, uploads, printer, camera, rack, history and log. Without your own settings everything stays as before. Older versions do not know the table: if you go back, better switch AI access off first.',
      'Fixed: Via the API a file could be put into a folder that does not exist. Afterwards it could only be found with the search. An open library now also shows folders created by an AI or on another device.',
    ],
  },
  {
    version: '1.1.95',
    de: [
      'Kopieren geht jetzt auch, wenn du Printloom über http und die IP-Adresse öffnest. Bisher meldeten die Kopieren-Knöpfe beim KI-Zugriff und im Farm-Log dort „Kopieren nicht möglich“, weil Browser die Zwischenablage nur über https freigeben.',
    ],
    en: [
      'Copying now also works when you open Printloom via http and the IP address. Until now the copy buttons in AI access and in the farm log reported that copying was not possible there, because browsers only allow clipboard access over https.',
    ],
  },
  {
    version: '1.1.94',
    de: [
      'KI-Zugriff (MCP): Claude Code und andere KI-Programme können sich jetzt mit Printloom verbinden. Unter System → KI-Zugriff die Betriebsart wählen, einen Schlüssel erzeugen und den fertigen Befehl kopieren. Die KI kann Status, Warteschlange, Regal, Historie und Kamerabild lesen, auf Wunsch auch Druckdateien hochladen, einreihen und die Farm starten, pausieren, fortsetzen und stoppen.',
      'Sicher gebaut: Der KI-Zugriff ist ab Werk aus. „Nur lesen“ und „Lesen und steuern“ sind getrennt, und es gelten dieselben Sperren wie in der Oberfläche. Eine KI kann keinen Notaus lösen, nicht bestätigen, dass Greifer oder Druckbett leer sind, und die Pause eines Menschen nicht aufheben. Adressen und Zugangsdaten werden aus den Antworten entfernt. Was die KI abfragt, geht an ihren Anbieter.',
      'Neues Aussehen „Anlagenpass“: größere Knöpfe, Hauptbereiche links, für Tablet und Handy gemacht, hell und dunkel. Was löscht, stoppt oder den Arm fahren lässt, hältst du jetzt gut eine Sekunde gedrückt und lässt los, statt ein Fenster zu bestätigen. Notaus und Pause wirken weiter sofort.',
      'Fehlerkarte: Hält die Farm an, steht dort, was los ist, welcher Handgriff nötig ist und welche Knöpfe passen. Eine leere Platte legt der Arm auf Wunsch in ihr Fach zurück.',
      'Weiterdrucken statt anhalten (einschaltbar): Passt das Filament nicht oder ist das Regal voll, wird der Job zurückgestellt und der nächste passende gedruckt.',
      'Kompakt-Regal: Trockenlauf mit halbem Tempo, Schritt für Schritt, zum Prüfen der Positionen. Neue Kompakt-Regale starten mit 23 Fächern, gespeicherte Regale behalten ihre Zahl.',
      'Vorsichtiger: Mit einer Platte am Arm gibt es keine Referenzfahrt mehr, die Farm hält an und bittet um Hilfe. Drucke, die für das Regal zu hoch sind, werden vor dem Druck abgelehnt. Dateien ohne lesbaren G-code gelten als „nicht geprüft“ statt als sicher. Beschädigte Dateien bleiben nicht mehr in der Bibliothek liegen. Nach einem Fehler im Stresstest bleibt die Druckertür offen.',
      '„Alle entnehmen“ räumt nur noch fertige Fächer. „Quittieren“ geht bei laufender Farm erst nach dem Pausieren. Dazu viele kleinere Korrekturen in Farm, Regal, Backup, Setup und OrcaSlicer-Plugin.',
      'Noch nicht an echter Hardware getestet: Trockenlauf, Zurücklegen einer Platte und die neuen Sperren. Beim ersten Lauf bitte dabeibleiben.',
    ],
    en: [
      'AI access (MCP): Claude Code and other AI programs can now connect to Printloom. Under System → AI access, choose the mode, create a key and copy the ready-made command. The AI can read status, queue, rack, history and the camera image and, if you allow it, upload print files, queue them and start, pause, resume and stop the farm.',
      'Built to be safe: AI access is off by default. “Read only” and “Read and control” are separate, and the same locks apply as in the interface. An AI cannot release an emergency stop, cannot confirm that the gripper or print bed is empty, and cannot lift a pause set by a person. Addresses and credentials are removed from the answers. Whatever the AI reads goes to its provider.',
      'New look “Anlagenpass”: larger buttons, main areas on the left, made for tablet and phone, light and dark. Anything that deletes, stops or moves the arm is now held for about a second and released instead of confirming a dialog. Emergency stop and pause still act at once.',
      'Error card: when the farm stops, it shows what happened, what you need to do and the matching buttons. On request the arm puts an empty plate back into its slot.',
      'Keep printing instead of stopping (optional): if the filament does not match or the rack is full, the job is deferred and the next suitable one is printed.',
      'Compact rack: a dry run at half speed, step by step, to check the positions. New compact racks start with 23 slots; saved racks keep their number.',
      'More careful: the arm no longer homes while holding a plate; the farm stops and asks for help. Prints too tall for the rack are refused before printing. Files without readable G-code count as “not checked” instead of safe. Damaged files no longer stay in the library. After an error in the stress test the printer door stays open.',
      '“Remove all” now clears finished slots only. While the farm is running, “Acknowledge” requires pausing first. Plus many smaller fixes in farm, rack, backup, setup and the OrcaSlicer plugin.',
      'Not yet tested on real hardware: the dry run, putting a plate back and the new locks. Please stay with the machine for the first run.',
    ],
  },
  {
    version: '1.1.93',
    de: [
      'Sprache anfragen: Fehlt deine Sprache, wählst du sie im Sprachen-Store (Konfiguration → Allgemein oder Bibliothek) aus und schickst eine Anfrage. Vorher zeigt Printloom genau, was gesendet wird: nur der Sprachcode und die Printloom-Version, an den Printloom-Server — keine Geräte-, Datei- oder Nutzerdaten. Die Anfrage ist auf der Website nicht öffentlich sichtbar.',
      'Vorhandene und ähnliche Sprachen (z. B. eine zweite Chinesisch-Variante) stehen nicht in der Auswahl — für sie kommt kein eigenes Paket. Neue Sprachen kommen mit einem der nächsten Updates.',
      'Sicher gebaut: gesendet wird nur auf deinen Klick und nach Bestätigung, nur über https, ohne Weiterleitung, höchstens fünf Anfragen pro Stunde. Die Antwort des Servers wird nicht angezeigt, es erscheinen nur feste Meldungen.',
    ],
    en: [
      'Request a language: if yours is missing, pick it in the language store (Configuration → General or Library) and send a request. Printloom first shows exactly what is sent: only the language code and the Printloom version, to the Printloom server — no device, file or user data. The request is not publicly visible on the website.',
      'Existing and similar languages (e.g. a second Chinese variant) are not in the list — they will not get a pack of their own. New languages arrive with one of the next updates.',
      'Built to be safe: sent only on your click and after confirmation, only over https, without redirects, at most five requests per hour. The server’s answer is never shown; only fixed messages appear.',
    ],
  },
  {
    version: '1.1.92',
    de: [
      'Docker: Das Support-Log liegt jetzt im Daten-Volume (db/logs/printloom.log) und übersteht damit Updates. Bisher lag es im Container selbst und war nach jedem Update weg — gerade dann, wenn ein Update der Fehler war. Windows und Linux ohne Docker: unverändert im Datenordner (logs/printloom.log).',
    ],
    en: [
      'Docker: the support log now lives in the data volume (db/logs/printloom.log) and therefore survives updates. Until now it was inside the container and gone after every update — exactly when an update was the problem. Windows and Linux without Docker: unchanged in the data folder (logs/printloom.log).',
    ],
  },
  {
    version: '1.1.91',
    de: [
      'Sprachpakete: Deutsch, Englisch und Chinesisch (vereinfacht, 简体中文) kommen jetzt mit Printloom und sind von Anfang an aktiv. Unter Konfiguration → Allgemein und in der Bibliothek gibt es einen Sprachen-Store: Paket aktivieren oder deaktivieren, mit „Verwenden“ umstellen. Aktive Sprachen stehen im Umschalter unten in der Seitenleiste und im Setup.',
      'Immer aktuell: Die Pakete kommen mit jedem Update und sind vollständig — ein Release mit einem unübersetzten Text kommt gar nicht erst heraus. Fehlt einem eigenen Paket etwas, erscheint es auf Englisch, nie mehr plötzlich auf Deutsch.',
      'Die Sprache gilt jetzt für die ganze Installation und bleibt über Updates, neue Adressen (z. B. Windows-App auf anderem Port), andere Browser und Handys erhalten. Sie ist Teil des Backups. Wer bisher im Browser eine Sprache gewählt hatte, behält sie.',
      'Eigene Sprachpakete gehen weiter (Datei-Import, Online-Bibliothek). Ein Paket mit demselben Code wie ein ausgeliefertes (z. B. zh-cn) gilt als Korrektur und hat Vorrang; was ihm fehlt, kommt aus dem ausgelieferten Paket.',
      'Changelog und Operationsnamen im Sequenz-Editor erscheinen in jeder Sprache außer Deutsch auf Englisch (bisher bei Sprachpaketen deutsch).',
      'Die chinesische Erstübersetzung stammt von Claude. Korrekturen von Muttersprachlern sind willkommen — als eigenes Paket mit dem Code zh-cn, das Template gibt es im Sprachen-Store.',
    ],
    en: [
      'Language packs: German, English and Chinese (Simplified, 简体中文) now ship with Printloom and are active from the start. Configuration → General and the Library have a language store: enable or disable a pack, switch with “Use”. Active languages appear in the switcher at the bottom of the sidebar and in the setup.',
      'Always up to date: the packs come with every update and are complete — a release with an untranslated text is never published. Whatever a custom pack lacks appears in English, never suddenly in German again.',
      'The language now applies to the whole installation and survives updates, new addresses (e.g. the Windows app on another port), other browsers and phones. It is part of the backup. Anyone who picked a language in the browser keeps it.',
      'Custom language packs still work (file import, online library). A pack with the same code as a shipped one (e.g. zh-cn) counts as a correction and takes precedence; whatever it lacks comes from the shipped pack.',
      'The changelog and operation names in the sequence editor now appear in English in every language except German (with language packs they used to be German).',
      'The initial Chinese translation was made by Claude. Corrections from native speakers are welcome — as a custom pack with the code zh-cn; the template is in the language store.',
    ],
  },
  {
    version: '1.1.90',
    de: [
      'Support-Bericht: Unter System → Diagnose gibt es jetzt „Support-Bericht herunterladen (Englisch)“ — eine Textdatei zum Weitergeben bei Problemen oder wenn ein neuer Drucker eingebaut werden soll. Oben steht eine automatische Prüfung (Drucker erreichbar? Klipper bereit? OTTOeject eingerichtet? Notaus? Positionen bestätigt? Speicherplatz? Absturzschleifen?), dann Fehler und Warnungen gruppiert mit erstem und letztem Auftreten, Umgebung, ein Steckbrief je Gerät (beim Snapmaker/Klipper Versionen, Objekte und Kameras, beim Bambu die Felder des Status), der Farm-Zustand und das Log.',
      'Neues Logfile <Datenordner>/logs/printloom.log, englisch, rotierend (höchstens etwa 25 MB). Jede Zeile mit Datum, Uhrzeit auf die Millisekunde samt Zeitzone und der Zeit seit dem Start; Fehler mit vollständigem Traceback. Es steht drin, was die Farm tut, jeder Zustandswechsel der Drucker (verbunden/getrennt, IDLE → RUNNING, Fehlercodes und HMS), jede Bedienung mit Antwort und Dauer, Notaus und unerwartete Abstürze.',
      'Ohne Geheimnisse: keine Access-Codes, Passwörter oder Tokens; IP-Adressen enden auf .x, Seriennummern sind gekürzt, der Benutzerordner heißt „~“. Printloom verschickt nichts — du entscheidest, wem du die Datei gibst. Das Diagnose-Paket enthält das Logfile ebenfalls.',
      'Das Farm-Log erscheint in jeder Sprache außer Deutsch jetzt auf Englisch (bisher immer deutsch).',
    ],
    en: [
      'Support report: System → Diagnostics now has “Download support report (English)” — a text file to pass on when something goes wrong or when a new printer should be added. It starts with automatic checks (printer reachable? Klipper ready? OTTOeject set up? emergency stop? positions confirmed? disk space? crash loops?), then errors and warnings grouped with first and last occurrence, the environment, a profile of each device (versions, objects and cameras for Snapmaker/Klipper, the status fields for Bambu), the farm state and the log.',
      'New log file <data folder>/logs/printloom.log, in English, rotating (about 25 MB at most). Every line has the date, the time to the millisecond with time zone and the time since start; errors come with the full traceback. It records what the farm does, every printer state change (connected/disconnected, IDLE → RUNNING, error codes and HMS), every action with response and duration, emergency stops and unexpected crashes.',
      'No secrets: no access codes, passwords or tokens; IP addresses end in .x, serial numbers are shortened, the user folder is “~”. Printloom sends nothing — you decide who gets the file. The diagnostics package includes the log file too.',
      'The farm log now appears in English in every language except German (until now always German).',
    ],
  },
  {
    version: '1.1.89',
    de: [
      'Snapmaker U1 als einziger Drucker: Die Kopfzeile zeigt ihn jetzt als verbunden. Bisher fragte die Pille „Drucker“ nur Bambu-Drucker ab und stand beim U1 grau, obwohl der Verbindungstest grün war.',
      'Die Pille rechts daneben heißt jetzt „OTTOeject“ statt „Klipper“. Sie zeigt den Arm, nicht den Klipper im U1 — grau heißt: kein OTTOeject eingerichtet.',
      'Steuerung: Mit dem U1 als Drucker der Farm zeigt die Seite sein Panel (Zustand, Einstellungen, Druck, Kamera) statt „Bambu Lab · offline“. Die Tasten „Auswerfen“, „Einlegen“, „Tür“ und „→ Dr./← Dr.“ sind beim U1 weg: Sie fahren Bambu-Positionen. Der Server lehnt diese Macros ab, solange kein Bambu-Drucker eingerichtet ist.',
      'Farm-Kamera: Der U1 liefert jetzt ein Live-Bild aus seinem Kamerastrom (sonst ein Standbild je Sekunde). Bisher lehnte der Server den Live-Stream ab, das Bild blieb schwarz. Das Kammerlicht schaltet Printloom nur noch beim Bambu — beim U1 versuchte die Kamera eine Bambu-Verbindung.',
      'Dashboard, Bibliothek („Sofort drucken“) und die Steckdose unter Konfiguration nehmen jetzt den Drucker der Farm statt den ersten Bambu.',
      'Verbindungstest und Statusmeldungen erscheinen in der gewählten Sprache (bisher deutsch, auch in Sprachpaketen).',
    ],
    en: [
      'Snapmaker U1 as the only printer: the header now shows it as connected. Until now the “Printer” pill only checked Bambu printers and stayed grey for a U1 even though the connection test was green.',
      'The pill next to it is now called “OTTOeject” instead of “Klipper”. It shows the arm, not the Klipper inside the U1 — grey means: no OTTOeject set up.',
      'Control: with the U1 as the farm printer the page shows its panel (state, settings, print, camera) instead of “Bambu Lab · offline”. The “Eject”, “Load”, “Door” and “→ Pr./← Pr.” buttons are gone for the U1: they drive Bambu positions. The server rejects these macros while no Bambu printer is set up.',
      'Farm camera: the U1 now delivers a live image from its camera stream (otherwise one still per second). Until now the server rejected the live stream and the image stayed black. Printloom only switches the chamber light on Bambu printers — for the U1 the camera tried a Bambu connection.',
      'Dashboard, library (“Print now”) and the smart plug under Configuration now use the farm printer instead of the first Bambu.',
      'Connection test and status messages appear in the chosen language (until now German, also with language packs).',
    ],
  },
  {
    version: '1.1.88',
    de: [
      'Sicherheit: Die Home-Assistant-Kamera reicht nur noch Kamerabilder (JPEG/MJPEG) durch. Bisher ging jede Antwort der eingetragenen Adresse mit ihrem Inhaltstyp an den Browser — eine Adresse, die HTML lieferte, lief damit als Seite auf Printloom selbst, mit Skript im Namen des Nutzers. Zusätzlich läuft die Antwort in einer Sandbox.',
      'Jede Antwort von Printloom trägt jetzt „nosniff“: Der Browser deutet nichts mehr in einen anderen Typ um.',
    ],
    en: [
      'Security: the Home Assistant camera now only passes camera images (JPEG/MJPEG) through. Until now any response from the configured address reached the browser with its own content type — an address that returned HTML ran as a page on Printloom itself, with script acting as the user. The response is also sandboxed now.',
      'Every Printloom response now carries “nosniff”: the browser no longer reinterprets content as another type.',
    ],
  },
  {
    version: '1.1.87',
    de: [
      'Die Farm fährt jetzt auch den Snapmaker U1: Warteschlange drucken, auswerfen, einlagern, nachlegen — wie beim Bambu. Gedruckt wird G-code, der für den U1 gesliced ist, oder eine .3mf mit geslicetem G-code darin. Eine Datei für einen anderen Drucker druckt Printloom auf dem U1 nicht und lehnt sie schon beim Einreihen ab.',
      'Filament je Kopf: Die Farm prüft vor dem Druck, ob in T0–T3 das Material steckt, das die Datei braucht (Strategie wie beim AMS). Meldet ein Kopf kein Filament, gibt es einen Hinweis statt einer Sperre.',
      'Homing und Bett-Fahrt gehen am U1 direkt als G-code; die Farm wartet auf die Rückmeldung von Klipper. Arbeitet der U1 gerade G-code ab oder ist Klipper nicht bereit, fährt der Arm nicht hinein.',
      'Sicherheit: Die Farm startet mit dem U1 nur, wenn seine Positionen im Drucker-Tab eingemessen und mit „Eingemessen und getestet“ bestätigt sind. Jede spätere Änderung nimmt die Bestätigung zurück. Geräte-Macros des OTTOeject (Bambu-Positionen) sind am U1 gesperrt.',
      'Der Drucker-Tab zeigt den U1 jetzt mit eigenen Positionen und Bett-Steuerung; die Farm-Seite fragt den Server, welcher Drucker die Farm fährt, statt den ersten Bambu zu nehmen.',
      'Noch nicht an einem echten U1 getestet — bitte zuerst mit einem einzelnen Job und daneben stehen.',
    ],
    en: [
      'The farm now also runs the Snapmaker U1: print the queue, eject, store, reload — like with the Bambu. It prints G-code sliced for the U1, or a .3mf with sliced G-code inside. Printloom does not print a file sliced for another printer on the U1 and already rejects it when it is queued.',
      'Filament per toolhead: before printing, the farm checks that T0–T3 hold the material the file needs (same strategy as for the AMS). If a toolhead reports no filament, you get a note instead of a block.',
      'Homing and bed moves go to the U1 directly as G-code; the farm waits for Klipper to confirm. While the U1 is executing G-code or Klipper is not ready, the arm does not move in.',
      'Safety: the farm only starts with the U1 once its positions are measured in the Printer tab and confirmed with “Measured and tested”. Any later change withdraws the confirmation. OTTOeject device macros (Bambu positions) are blocked on the U1.',
      'The Printer tab now shows the U1 with its own positions and bed controls; the farm page asks the server which printer runs the farm instead of taking the first Bambu.',
      'Not yet tested on a real U1 — please start with a single job and stay next to it.',
    ],
  },
  {
    version: '1.1.86',
    de: [
      'Startkonfiguration: Wer beim Drucker „Snapmaker U1“ wählt, gibt nur noch die IP-Adresse ein (Port und API-Schlüssel optional). Bisher verlangte der Schritt Seriennummer und Access-Code wie bei Bambu und legte den U1 als Bambu-Drucker an — so konnte er sich nie verbinden.',
      'Die Netzwerk-Suche im Assistenten bietet einen gefundenen U1 beim Drucker an und nicht mehr beim OTTOeject.',
      'Der Server lehnt einen U1 ab, der als Bambu-Drucker oder Arm angelegt werden soll, und sagt, welcher Gerätetyp richtig ist.',
    ],
    en: [
      'Setup: if you choose “Snapmaker U1” as the printer, you now enter only its IP address (port and API key optional). Until now the step asked for a serial number and access code like on a Bambu and saved the U1 as a Bambu printer — so it could never connect.',
      'The network search in the setup offers a found U1 as the printer, no longer as the OTTOeject.',
      'The server rejects a U1 that is to be saved as a Bambu printer or as the arm, and says which device type is right.',
    ],
  },
  {
    version: '1.1.85',
    de: [
      'Printloom lässt sich unter einem Unterpfad betreiben, zum Beispiel hinter einem Proxy unter „/live/“: beim Bauen PRINTLOOM_BASE_PATH=/live/ setzen. Alle Adressen im Browser — Schnittstelle, Live-Kanal, Seiten-Adressen, Kamerabilder, Service Worker — laufen dafür über eine Stelle. Normale Installationen ändern sich nicht. Die Live-Demo auf der Website nutzt das.',
      'Manifest und Benachrichtigungen verweisen relativ auf ihre Symbole, damit sie auch unter einem Unterpfad stimmen.',
    ],
    en: [
      'Printloom can run under a sub-path, for example behind a proxy at “/live/”: set PRINTLOOM_BASE_PATH=/live/ when building. All addresses in the browser — API, live channel, page addresses, camera images, service worker — go through one place for this. Normal installations do not change. The live demo on the website uses it.',
      'The manifest and notifications refer to their icons relatively, so they also work under a sub-path.',
    ],
  },
  {
    version: '1.1.84',
    de: [
      'Native Installation (Linux ohne Docker): Das Update-Paket wird jetzt zuverlässig veröffentlicht — erst das Paket, dann seine Prüfsumme, jeweils mit Wiederholung. Bei v1.1.83 war das Hochladen des Pakets abgebrochen; das Update-Skript hat das unpassende Paar zu Recht abgelehnt.',
      'Geprüft: Ein Update vom stabilen Kanal (v1.1.41) übernimmt Warteschlange, Regal, Farm-Einstellungen und Geometrie unverändert. Der Test nutzt Dateien, die ein echtes v1.1.41 geschrieben hat.',
    ],
    en: [
      'Native installation (Linux without Docker): the update package is now published reliably — first the package, then its checksum, each with retries. With v1.1.83 the package upload had been cut off; the update script rightly refused the mismatched pair.',
      'Checked: an update from the stable channel (v1.1.41) keeps the queue, rack, farm settings and geometry unchanged. The test uses files written by a real v1.1.41.',
    ],
  },
  {
    version: '1.1.83',
    de: [
      'NEU: SNAPMAKER U1. Unter Konfiguration → Geräte als „Snapmaker U1“ anlegen (IP, Port 7125; ein API-Schlüssel nur, wenn am Drucker eine Anmeldung eingerichtet ist). „Test“ prüft die Verbindung zu Moonraker und Klipper.',
      'Im Drucker-Tab bekommt der U1 eigene Einstellungen statt der Bambu-Einstellungen: Zustand mit Fortschritt, Restzeit und Schicht; die vier Köpfe mit Temperatur, Filament (Hersteller, Sorte, Farbe) und Filament-Sensor; Düse je Kopf und Bett heizen; Geschwindigkeit, Fluss, Bauteillüfter; Licht im Bauraum; Top-Cover (Aus, Kühlen, Warmhalten, Vorheizen, Abluft und Umluft); pausieren, fortsetzen, abbrechen; Dateien auf dem Drucker oder .gcode aus der Bibliothek drucken; Kamerabild.',
      'Sicher: Eine Düsentemperatur wechselt nie den Kopf (beim U1 wäre „T1“ eine echte Bewegung). Gedruckt wird nur bei freiem Drucker. Der Notaus pausiert auch einen druckenden U1 und sperrt Heizen und Fortsetzen bis „Betrieb fortsetzen“. Werte, die der Drucker nicht meldet, stehen als „—“. Die Netzwerk-Suche erkennt einen Moonraker-Drucker mit Extruder als Drucker und schlägt ihn nie als OTTOeject vor (Printloom nimmt das erste Klipper-Gerät als Arm).',
      'Noch nicht: Die Farm fährt den U1 nicht, sie steuert weiter nur Bambu-Drucker. Dafür fehlen die Arm-Positionen am U1 und der Treiber in der Farm (Roadmap Teil 4).',
    ],
    en: [
      'NEW: SNAPMAKER U1. Add it under Configuration → Devices as “Snapmaker U1” (IP, port 7125; an API key only if a login is set up on the printer). “Test” checks the connection to Moonraker and Klipper.',
      'In the Printer tab the U1 gets its own settings instead of the Bambu ones: state with progress, time left and layer; the four toolheads with temperature, filament (vendor, type, colour) and filament sensor; heat each nozzle and the bed; speed, flow, part fan; chamber light; top cover (off, cooling, keep warm, preheat, exhaust and circulation fan); pause, resume, cancel; print files on the printer or .gcode from the library; camera image.',
      'Safe: a nozzle temperature never changes the toolhead (on the U1 “T1” would be a real move). Prints only start on an idle printer. The emergency stop also pauses a printing U1 and blocks heating and resuming until “Resume operation”. Values the printer does not report show as “—”. The network search recognises a Moonraker printer with an extruder as a printer and never offers it as the OTTOeject (Printloom takes the first Klipper device as the arm).',
      'Not yet: the farm does not run the U1; it still drives Bambu printers only. That needs the arm positions at the U1 and the driver in the farm (roadmap part 4).',
    ],
  },
  {
    version: '1.1.82',
    de: [
      'KOMPAKT-REGAL: EINMESSEN AN EINEM REGAL DEINER WAHL. Oben im Schritt „Einmessen“ wählst du, an welchem Regal du Höhe, Tiefe und Einlege-Punkt misst — zum Beispiel an Regal 2 oder 3, wenn du dort besser herankommst. Alle Regale sind gleich gebaut; für die anderen misst du nur noch X.',
      'Behoben: Schritt 2 („unterstes Fach“) rechnete mit der alten Höhe aus v1.1.80 und wollte auf Z −354 mm fahren; die Prüfung hat das abgelehnt. Jetzt merkt Schritt 1, wenn die gespeicherte Höhe nicht zu Fach 1 oben passt, und Schritt 2 bleibt gesperrt, bis Fach 1 eingemessen ist.',
      'NEU: Reichweite in Z. Kennt Printloom die Z-Grenze des Arms (Schritt „OTTOeject“ liest sie aus Klipper), rechnet es vor, wie viele Fächer der Arm samt Anheben und Absenken erreicht. Bei 365 mm und 16 mm Abstand sind das 23, nicht 24. Der Schritt „Regal“ warnt dann und bietet „Auf 23 Fächer setzen“ an.',
    ],
    en: [
      'COMPACT RACK: CALIBRATE AT A RACK OF YOUR CHOICE. At the top of the “Calibrate” step you choose the rack where you measure height, depth and insert point — for example rack 2 or 3 if you can reach it better. All racks are built the same; for the others you only measure X.',
      'Fixed: step 2 (“bottom slot”) used the old height from v1.1.80 and tried to move to Z −354 mm; the check refused it. Now step 1 notices when the stored height does not fit slot 1 at the top, and step 2 stays locked until slot 1 is calibrated.',
      'NEW: reach in Z. When Printloom knows the arm’s Z limit (the “OTTOeject” step reads it from Klipper), it works out how many slots the arm reaches including lifting and lowering. With 365 mm and a 16 mm pitch that is 23, not 24. The “Rack” step then warns and offers “Set to 23 slots”.',
    ],
  },
  {
    version: '1.1.81',
    de: [
      'KOMPAKT-REGAL: FACH 1 IST OBEN. Die Fächer zählen jetzt von oben nach unten, so wie man vor dem Regal steht. Die leeren Platten liegen ab Fach 1 im letzten Regal (bei 18 Platten in den Fächern 1–18), fertige Drucke kommen ab Regal 1, Fach 1. Regal-Seite, Auto-Farm, Dashboard und das Bild im Setup-Assistenten zeigen Fach 1 oben.',
      'EINMESSEN ANGEPASST: Schritt 1 ist jetzt Fach 1 (oben), Schritt 2 das unterste Fach. Wer das Kompakt-Regal mit v1.1.80 schon eingemessen hat, misst diese beiden Schritte bitte neu ein: Die gespeicherte Höhe gehörte bisher zum untersten Fach.',
      'Regal-Seite: Beim Kompakt-Regal lässt sich das Formular nur lesen. Regale, Fächer und Abstand ändert der Setup-Assistent, damit Regal und Armbewegung zusammen gespeichert werden. Die Vorschau zeigt jetzt alle Fächer (bis 40), nicht nur 20.',
      'Ablauf-Anzeige der Farm: „Leere Platte holen“ statt „Holen aus Magazin“. Das stimmt jetzt auch ohne Magazin.',
      'NEUE ROADMAP, ganz neu aus dem heutigen Stand der Software: erst an der echten Farm beweisen, dann nachts weiterdrucken statt anhalten, mehrere Drucker an einem Arm, weitere Druckermarken, Aufträge statt Dateien, Material, Sensoren und Kamera als zweite Prüfung.',
    ],
    en: [
      'COMPACT RACK: SLOT 1 IS AT THE TOP. Slots now count from the top down, the way you stand in front of the rack. The empty plates sit in the last rack starting at slot 1 (with 18 plates in slots 1–18); finished prints go to rack 1 starting at slot 1. The rack page, Auto Farm, the dashboard and the picture in the setup wizard show slot 1 at the top.',
      'CALIBRATION ADJUSTED: step 1 is now slot 1 (top), step 2 the bottom slot. If you already calibrated the compact rack with v1.1.80, please redo these two steps: the stored height used to belong to the bottom slot.',
      'Rack page: with the compact rack the form is read-only. Racks, slots and pitch are changed in the setup wizard, so the rack and the arm motion are saved together. The preview now shows all slots (up to 40), not just 20.',
      'Farm progress: “Grab empty plate” instead of “Grab from magazine”. This is now also correct without a magazine.',
      'NEW ROADMAP, written from scratch from the current state of the software: prove it on the real farm first, then keep printing at night instead of stopping, several printers on one arm, more printer brands, orders instead of files, material, and sensors and the camera as a second check.',
    ],
  },
  {
    version: '1.1.80',
    de: [
      'NEU: KOMPAKT-REGAL. Alle 16 mm ein Fach, 24 Fächer je Regal, kein Magazin. Die leeren Platten liegen im letzten Regal (von unten eingelegt, bei mehr Platten auch im Regal davor); die Farm holt immer die oberste. Fertige Drucke füllen Regal 1 von oben nach unten, danach Regal 2 — jeder Druck bekommt genau so viel Platz, wie er hoch ist (plus einer kleinen Zugabe). Über dem obersten Fach darf ein Druck herausragen, wenn es dort offen ist.',
      'NEUE BEWEGUNG FÜRS KOMPAKT-REGAL (Magnet-Greifer): Ablegen waagerecht — Vorderkante der Platte an den Regaleingang, auf Fachhöhe ganz hineinschieben, zum Lösen kurz absenken. Holen auf Fachhöhe unter die Platte, nur wenige Millimeter anheben, herausziehen. Die Farm fährt dabei immer Printlooms eigene Bewegung, nie die alten Geräte-Makros.',
      'NEUES EINRICHTEN: Im Setup-Assistenten „Kompakt-Regal“ wählen (setzt Magnet-Greifer und „kein Magazin“). Im Schritt „Regal“ nur Regale, Fächer, Abstand, „oben offen“ und die Zahl der leeren Platten — das Bild zeigt sofort, wo sie liegen. Im Schritt „Einmessen“ drei Handgriffe: unterstes und oberstes Fach von Regal 1 (daraus der echte Fachabstand), Einlege-Punkt; für jedes weitere Regal nur noch X. Dazu je ein Test-Knopf zum Holen und Ablegen.',
      'Sicher: Zwischen einem fertigen Druck und einer leeren Platte bleibt immer ein Fach frei; Lücken werden nicht nachgefüllt. Ohne eingemessenen Einlege-Punkt startet keine Ablage, und die Prüfung meldet es. Den Stresstest gibt es fürs Kompakt-Regal nicht (er legt Platten in zufällige Fächer).',
    ],
    en: [
      'NEW: COMPACT RACK. A slot every 16 mm, 24 slots per rack, no magazine. The empty plates sit in the last rack (loaded from the bottom, with more plates also in the rack before it); the farm always takes the top one. Finished prints fill rack 1 from the top down, then rack 2 — every print gets exactly as much room as it is tall (plus a small allowance). If it is open above the top slot, a print may stick out there.',
      'NEW MOTION FOR THE COMPACT RACK (magnet gripper): storing is horizontal — front edge of the plate to the rack entrance, push all the way in at slot height, lower briefly to release. Grabbing goes under the plate at slot height, lifts only a few millimetres and pulls out. The farm always runs Printloom’s own motion for this, never the old device macros.',
      'NEW SETUP: choose “Compact rack” in the setup wizard (sets the magnet gripper and “no magazine”). The “Rack” step only asks for racks, slots, pitch, “open at the top” and the number of empty plates — the picture shows right away where they are. The “Calibrate” step takes three steps: bottom and top slot of rack 1 (giving the real pitch) and the insert point; every further rack only needs X. Plus a test button each for grabbing and storing.',
      'Safe: one slot always stays free between a finished print and an empty plate; gaps are not refilled. Without a calibrated insert point no store starts, and the check reports it. There is no stress test for the compact rack (it puts plates into random slots).',
    ],
  },
  {
    version: '1.1.79',
    de: [
      'Intern umgebaut, keine sichtbare Änderung: Teile der Auto-Farm-Seite (AMS-Zuordnung, Kameras, Zeitplaner) und des Farm-Servers (Homing-Datei, Laufzeit-Historie) liegen jetzt in eigenen Dateien. Das macht spätere Änderungen sicherer.',
    ],
    en: [
      'Internal restructuring, nothing visible changes: parts of the Auto Farm page (AMS mapping, cameras, planner) and of the farm server (homing file, runtime history) now live in their own files. That makes later changes safer.',
    ],
  },
  {
    version: '1.1.78',
    de: [
      'DOKU PASST ZUR SOFTWARE: README und Anleitungen nennen die richtigen Menüs (Konfiguration → Geräte / Kameras / Allgemein, Setup-Assistent), die erkannten Drucker-Modelle, die Windows-App (Installer, Adresse, Datenordner, Update) und die Einrichtung des OrcaSlicer-Plugins. Die Kamera wird beschrieben, wie sie heute läuft (direkt am Drucker, Home Assistant optional).',
      'NEU: „OTTOeject absichern“ — Moonraker lässt ab Werk jedes Gerät im Heimnetz den Arm bewegen. README und die mitgelieferte moonraker.conf erklären, wie man das auf den Printloom-Rechner beschränkt.',
      'Debian-Anleitung: Hinweis, dass Docker an ufw vorbeigeht, und dass eine Dateikopie der Daten Zugangsdaten im Klartext enthält (Backup über System ist die sichere Wahl).',
    ],
    en: [
      'DOCS MATCH THE SOFTWARE: README and guides name the right menus (Configuration → Devices / Cameras / General, setup wizard), the recognized printer models, the Windows app (installer, address, data folder, updates) and how to set up the OrcaSlicer plugin. The camera is described as it works today (directly at the printer, Home Assistant optional).',
      'NEW: “Securing the OTTOeject” — out of the box, Moonraker lets every device on your home network move the arm. README and the bundled moonraker.conf explain how to limit that to the Printloom host.',
      'Debian guide: note that Docker bypasses ufw, and that a file copy of the data contains credentials in plain text (the backup in System is the safe choice).',
    ],
  },
  {
    version: '1.1.77',
    de: [
      'SCHNELLERER START: Das Start-Paket der Oberfläche ist etwa halb so groß (911 → 505 kB). „Was ist neu“, der Setup-Assistent und die Konfiguration laden erst, wenn man sie öffnet.',
      'DIAGNOSE AUF DER SYSTEM-SEITE: AMS-Diagnose und Datei-Analyse sind jetzt über System → Diagnose erreichbar; vorher ging das nur über die Adresse.',
      'Die alte Handy-Ansicht (/mobile) ist entfernt — die Startseite ist fürs Handy ausgelegt, alte Lesezeichen landen dort. Der Browser-Tab zeigt jetzt auch auf der Filament-Seite ihren Namen.',
      'Kamera aus: Die Meldung nennt den richtigen Ort (Konfiguration → Kameras statt System → Kamera).',
      'Native Linux-Installation bricht bei einer Python-Version ohne fertige Pakete (nicht 3.11/3.12) sofort mit klarer Meldung ab, statt stundenlang zu kompilieren. .env.example enthält nur noch Einträge, die tatsächlich wirken.',
      'Geräte-Abfrage wiederholt nur noch bei Netz- oder Serverfehlern, nicht bei einer echten Ablehnung.',
    ],
    en: [
      'FASTER START: the start bundle of the interface is about half the size (911 → 505 kB). “What’s new”, the setup wizard and the configuration only load when you open them.',
      'DIAGNOSTICS ON THE SYSTEM PAGE: AMS diagnostics and file analysis are now reachable via System → Diagnostics; before, only by typing the address.',
      'The old phone view (/mobile) is removed — the home page is designed for phones, old bookmarks land there. The browser tab now also shows the name of the filament page.',
      'Camera off: the message names the right place (Configuration → Cameras instead of System → Camera).',
      'Native Linux install stops right away with a clear message on a Python version without prebuilt packages (not 3.11/3.12) instead of compiling for hours. .env.example only lists entries that actually take effect.',
      'The device query only retries on network or server errors, not on a real refusal.',
    ],
  },
  {
    version: '1.1.76',
    de: [
      'AUFGERÄUMT: Vier Python-Pakete, die nirgends benutzt wurden, sind raus (kleineres Image und Windows-Paket). Ein Test meldet künftig jedes Paket, das niemand importiert.',
      'Rund 270 englische Übersetzungen von längst entfernten Seiten sind gelöscht, ebenso das alte zweite Wörterbuch der Seitenleiste — die App lädt dadurch etwas schneller. Ein Test meldet künftig verwaiste Übersetzungen.',
      'Unbenutzter Code (eine alte Regal-Ansicht und zwei Hilfsfunktionen) ist entfernt.',
    ],
    en: [
      'CLEANED UP: four Python packages that were never used are gone (smaller image and Windows package). A test now reports any package nobody imports.',
      'About 270 English translations of long-removed pages are deleted, as is the old second dictionary of the sidebar — the app loads a little faster. A test now reports orphaned translations.',
      'Unused code (an old rack view and two helper functions) is removed.',
    ],
  },
  {
    version: '1.1.75',
    de: [
      'WINDOWS-UPDATE PRÜFT DEN DOWNLOAD: Die Windows-App startet einen heruntergeladenen Installer nur, wenn seine Prüfsumme zu der passt, die GitHub für das Release meldet. Ein abgebrochener oder veränderter Download bleibt liegen, statt zu laufen.',
      'NATIVE LINUX-INSTALLATION: install-native.sh und update-native.sh entpacken das Frontend nur noch mit passender Prüfsumme. Meldung bei Abweichung: „Prüfsumme fehlt oder falsch — läuft der Build noch?“',
      'Die Windows-App bringt ein festes, geprüftes ffmpeg (9.0.2) für die Drucker-Kamera mit statt des jeweils neuesten ungeprüften.',
      'System-Seite (Beta im Docker): zeigt den Digest des installierten Images — den braucht der Schritt „Beta → Stabil“, damit genau das getestete Image stabil wird.',
    ],
    en: [
      'WINDOWS UPDATE CHECKS THE DOWNLOAD: the Windows app only starts a downloaded installer if its checksum matches the one GitHub reports for the release. An interrupted or altered download stays where it is instead of running.',
      'NATIVE LINUX INSTALL: install-native.sh and update-native.sh only unpack the frontend with a matching checksum. On mismatch: “checksum missing or wrong — is the build still running?”',
      'The Windows app ships a fixed, verified ffmpeg (9.0.2) for the printer camera instead of whatever was newest and unverified.',
      'System page (beta in Docker): shows the digest of the installed image — the “beta → stable” step needs it so exactly the tested image becomes stable.',
    ],
  },
  {
    version: '1.1.74',
    de: [
      'UPDATE IM DOCKER BEHÄLT, WAS DU EINGESTELLT HAST: Der Update-Helfer übernimmt nur noch die eigenen Einstellungen des Containers (Umgebung, Labels, Befehl) statt alles vom alten Image. Bisher konnte der neue Container das alte Versions-Label tragen und so die alte Version anzeigen. Benannte Volumes (Docker Compose v2), zusätzliche Hosts, Log-Einstellungen, Geräte, Rechte und Speichergrenzen werden jetzt mitgenommen.',
      'GESCHEITERTER BUILD WIRD ERKANNT: Bei eingeschalteter Update-Prüfung heißt ein fehlgeschlagener Build nicht mehr endlos „wird gebaut“, sondern „Build fehlgeschlagen — die installierte Version läuft weiter“.',
      'Richtige Hinweise bei fehlendem Zugriff auf das Image: „Package öffentlich? Bei privatem Fork auf dem Host docker login ghcr.io“ statt eines GITHUB_TOKEN, der den Container gar nicht erreicht.',
    ],
    en: [
      'DOCKER UPDATE KEEPS WHAT YOU SET: the update helper now only carries over the container’s own settings (environment, labels, command) instead of everything from the old image. Until now the new container could carry the old version label and show the old version. Named volumes (Docker Compose v2), extra hosts, log settings, devices, capabilities and memory limits are now carried over.',
      'FAILED BUILD IS DETECTED: with the update check enabled, a failed build no longer shows “being built” forever but “build failed — the installed version keeps running”.',
      'Correct hints when the image cannot be pulled: “Is the package public? For a private fork run docker login ghcr.io on the host” instead of a GITHUB_TOKEN that never reaches the container.',
    ],
  },
  {
    version: '1.1.73',
    de: [
      'KEINE ZUGANGSDATEN IM LOG: Das Passwort einer Tasmota-Steckdose und der Access-Code des Druckers konnten in Fehlermeldungen und im Log stehen (die Steckdose meldete ihre ganze Adresse samt Passwort, ffmpeg die Kamera-Adresse samt Access-Code). Jetzt werden Passwörter, Tokens und Zugangsdaten in Adressen vor dem Schreiben durch *** ersetzt — auch in Meldungen fremder Bibliotheken und in Fehlerberichten.',
      'Kamera: ffmpeg-Meldungen werden laufend gelesen; ein voller Meldungspuffer konnte den Stream bisher anhalten. Beendete ffmpeg-Prozesse werden sauber abgeräumt.',
      'Steckdose: Ein nicht lesbarer Messwert wird protokolliert statt still verschluckt und bleibt „unbekannt“.',
    ],
    en: [
      'NO CREDENTIALS IN THE LOG: the password of a Tasmota plug and the printer access code could appear in error messages and the log (the plug reported its full address including the password, ffmpeg the camera address including the access code). Passwords, tokens and credentials in addresses are now replaced with *** before anything is written — including messages from third-party libraries and error tracebacks.',
      'Camera: ffmpeg messages are read continuously; a full message buffer could stall the stream before. Finished ffmpeg processes are cleaned up properly.',
      'Plug: a reading that cannot be read is logged instead of silently swallowed and stays “unknown”.',
    ],
  },
  {
    version: '1.1.72',
    de: [
      'UHRZEITEN STIMMEN IM DOCKER: Historie, Fehlerliste, Auslastung, Statistik („seit …“) und Sende-Diagnose speichern ihre Zeit jetzt mit Zeitzone. Im Docker-Betrieb (Server in UTC) lagen sie bisher im Sommer zwei Stunden daneben. Bestehende Einträge werden beim Anzeigen richtig eingeordnet.',
      'FARM-LOG IN DEINER ZEITZONE: Das Aktivitäts-Log nutzt die Zeitzone aus den Einstellungen (Setup bzw. Konfiguration), auch wenn die Farm gerade nicht läuft.',
      'DAUERN EINHEITLICH: Überall „2 h 5 min“ bzw. „12 min“. Bisher konnte eine knappe Stunde als „60 min“ erscheinen, und jede Seite schrieb Dauern anders.',
      'KOSTEN ERGEBEN DIE SUMME: Ist ein Maschinen-Stundensatz eingestellt, hat er jetzt eine eigene Kachel; bisher steckte er nur in der Gesamtsumme. Beträge im Format der Sprache (12,34 € bzw. €12.34). Ohne geladene Preise rechnet die Kachel nicht mit einem geratenen Strompreis.',
    ],
    en: [
      'TIMES ARE RIGHT IN DOCKER: history, error list, utilization, statistics (“since …”) and send diagnostics now store their time with a time zone. In Docker (server in UTC) they used to be two hours off in summer. Existing entries are placed correctly when shown.',
      'FARM LOG IN YOUR TIME ZONE: the activity log uses the time zone from the settings (setup or configuration), even while the farm is not running.',
      'CONSISTENT DURATIONS: “2 h 5 min” or “12 min” everywhere. Until now almost an hour could show as “60 min”, and every page wrote durations differently.',
      'COSTS ADD UP: if a machine hourly rate is set, it now has its own tile; until now it was only part of the total. Amounts in the format of the language (12,34 € or €12.34). Without loaded prices the tile no longer calculates with a guessed power price.',
    ],
  },
  {
    version: '1.1.71',
    de: [
      'FARBPUNKTE ÜBERALL GLEICH: Filament- und AMS-Farben haben einen sichtbaren Rand, damit ein weißes Filament im hellen und ein schwarzes im dunklen Thema nicht verschwinden. Eine unbekannte Farbe ist ein gestrichelter leerer Kreis statt eines erfundenen Grautons.',
      'MELDUNGEN ÜBER DIALOGEN: Hinweise unten rechts bleiben sichtbar, auch wenn ein Dialog offen ist. Fehler bleiben 12 Sekunden stehen (sonst 5), lange Texte brechen um, auf dem Handy nutzen sie die ganze Breite. Das Faden-Symbol erscheint nur noch bei neu gelernten Filamenten.',
      'Die Datei-Bibliothek meldet über dieselben Hinweise wie der Rest der App; ihr eigener Kasten lag unter Dialogen.',
      'Feste Ebenen für Kopfzeile, Leiste, Menüs, Dialoge und Hinweise: nichts überdeckt mehr zufällig etwas anderes, das Update-Fenster liegt über allem.',
      'Screenreader sagen Meldungen an, Fehler sofort.',
    ],
    en: [
      'COLOR DOTS LOOK THE SAME EVERYWHERE: filament and AMS colors have a visible border, so a white filament in the light theme and a black one in the dark theme no longer disappear. An unknown color is a dashed empty circle instead of a made-up grey.',
      'MESSAGES ABOVE DIALOGS: notices at the bottom right stay visible while a dialog is open. Errors stay for 12 seconds (others 5), long texts wrap, and on a phone they use the full width. The thread icon only appears for newly learned filaments.',
      'The file library reports through the same notices as the rest of the app; its own box sat underneath dialogs.',
      'Fixed layers for header, sidebar, menus, dialogs and notices: nothing covers something else by accident any more, and the update screen is on top of everything.',
      'Screen readers announce messages, errors immediately.',
    ],
  },
  {
    version: '1.1.70',
    de: [
      'BESSER LESBAR IN HELL UND DUNKEL: Gedämpfte Texte (Hinweise, Beschriftungen, Einheiten) sind im hellen Thema deutlich dunkler, im dunklen etwas heller. Weiße Schrift auf grünen und gelben Knöpfen ist im Dunkeln wieder gut lesbar, und beim Überfahren werden die Knöpfe dort dunkler statt heller.',
      'SICHTBARE LINIEN, KEINE MINI-SCHRIFT: Rahmen, die bisher in der Farbe ihrer Fläche verschwanden, sind sichtbar. Nichts ist mehr kleiner als 10 px, Knöpfe haben mindestens 12 px. Erklärtexte im Sequenz-Editor und in der Konfiguration stehen nicht mehr in blassen Tönungsfarben.',
      'KAMERA-BILD IM HELLEN THEMA: Beschriftungen und Fehlermeldungen auf der schwarzen Kamerafläche sind in beiden Themen hell und lesbar.',
      'APP-NAME: Als App installiert heißt Printloom jetzt auch „Printloom“ (bisher „Ottomat4d“) und startet mit hellem statt schwarzem Hintergrund. Dafür die App einmal neu installieren.',
      'Ein Test hält den Mindestkontrast (4,5:1) und die Mindestschriftgröße fest, damit es so bleibt.',
    ],
    en: [
      'EASIER TO READ IN LIGHT AND DARK: muted text (hints, labels, units) is clearly darker in the light theme and slightly lighter in the dark one. White text on green and yellow buttons is readable again in the dark theme, and there buttons get darker on hover instead of lighter.',
      'VISIBLE LINES, NO TINY TEXT: borders that used to vanish into their own background are visible. Nothing is smaller than 10 px, buttons are at least 12 px. Explanations in the sequence editor and the configuration no longer use pale tint colors.',
      'CAMERA IMAGE IN THE LIGHT THEME: labels and error messages on the black camera area are light and readable in both themes.',
      'APP NAME: installed as an app, Printloom is now called “Printloom” (was “Ottomat4d”) and starts with a light instead of a black background. Reinstall the app once for this.',
      'A test keeps the minimum contrast (4.5:1) and the minimum font size in place.',
    ],
  },
  {
    version: '1.1.69',
    de: [
      'SEITENLEISTE KLAPPT SELBST EIN: Unter 1280 px Breite (Laptop, Tablet quer) zeigt die Leiste nur noch Symbole, die Seite bekommt den Platz. Wer die Leiste mit dem Knopf oben links auf- oder zuklappt, behält diese Wahl.',
      'HANDY UND TABLET: Projekt, Steuerung, Datei-Analyse und Regal-Verwaltung stapeln ihre Spalten auf schmalen Bildschirmen, statt seitlich überzulaufen. Auf der Steuerung stehen die Arm-Knöpfe auf dem Handy oben. Weniger Rand um die Seite auf dem Handy.',
      'JEDE SEITE HAT EINE ÜBERSCHRIFT: Datei-Bibliothek, Steuerung und Konfiguration hatten keine. Alle Überschriften kommen jetzt aus einer Stelle und sehen gleich aus. Drucker und Bibliothek nutzen die volle Breite wie die anderen Seiten.',
      'Geschlossen ist die Handy-Leiste nicht mehr per Tab erreichbar; geöffnet springt der Fokus auf den ersten Eintrag, Escape schließt sie.',
    ],
    en: [
      'SIDEBAR COLLAPSES BY ITSELF: below 1280 px width (laptop, tablet in landscape) the sidebar shows icons only and the page gets the room. If you open or close it with the button at the top left, that choice is kept.',
      'PHONE AND TABLET: Project, Control, File analysis and Rack manager stack their columns on narrow screens instead of overflowing sideways. On Control the arm buttons come first on a phone. Less margin around the page on a phone.',
      'EVERY PAGE HAS A HEADING: File library, Control and Configuration had none. All headings now come from one place and look the same. Printer and Library use the full width like the other pages.',
      'When closed, the phone sidebar can no longer be reached with Tab; when opened, focus moves to the first entry and Escape closes it.',
    ],
  },
  {
    version: '1.1.68',
    de: [
      'AUTO FARM JE BILDSCHIRMBREITE: Wie die Startseite hat die Auto Farm jetzt eine eigene Anordnung für großen Monitor, Laptop, Tablet und Handy (dort eine Spalte). Eine bisher gespeicherte Anordnung gilt weiter für große Bildschirme und Laptops.',
      'PANELS FÜLLEN IHRE ZELLE: Warteschlange, Regal, Schritt und Aktivität schließen bündig mit ihrer Zelle ab, das Log wächst mit der Zelle, und die Kamera passt sich ein, statt über das Panel darunter zu ragen. Bei zwei Kameras teilen sie sich die Höhe.',
      'HINWEISE UNTER DER KOPFZEILE: Schwebende Hinweise (etwa „Kein Bambu Lab Gerät konfiguriert“) verdecken Logo, Statusanzeigen und Theme-Schalter nicht mehr und werden auf dem Handy gekürzt. Das Vorlagen-Menü der Warteschlange wird nicht mehr vom Panel abgeschnitten.',
      'TAB-TITEL: Der Browser-Tab zeigt die geöffnete Seite und, während gedruckt wird, Fortschritt und Datei. Bisher überschrieb die versteckte Auto-Farm-Seite den Titel jeder anderen Seite.',
      'Kamerabilder (MJPEG, Home Assistant) laden nur noch, wenn die Auto Farm sichtbar ist.',
    ],
    en: [
      'AUTO FARM PER SCREEN WIDTH: like the home page, Auto Farm now has its own arrangement for a large monitor, laptop, tablet and phone (one column there). A previously saved arrangement keeps applying to large screens and laptops.',
      'PANELS FILL THEIR CELL: queue, rack, step and activity end flush with their cell, the log grows with the cell, and the camera fits in instead of reaching over the panel below. With two cameras they share the height.',
      'HINTS BELOW THE HEADER: floating hints (such as “No Bambu Lab device configured”) no longer cover the logo, status indicators and theme switch, and are shortened on a phone. The queue templates menu is no longer cut off by its panel.',
      'TAB TITLE: the browser tab shows the open page and, while printing, progress and file. Until now the hidden Auto Farm page overwrote the title of every other page.',
      'Camera images (MJPEG, Home Assistant) only load while Auto Farm is visible.',
    ],
  },
  {
    version: '1.1.67',
    de: [
      'RASTER SPRINGEN NICHT MEHR: Startseite und Auto Farm messen ihre Breite selbst und zeichnen erst mit der echten Breite. Bisher lagen die Panels nach einem Seitenwechsel kurz links übereinander und glitten zurück.',
      'ANORDNUNG NUR BEIM BEARBEITEN GESPEICHERT: Das Layout wird nur noch gespeichert, wenn man es unter „✎ Layout“ selbst verschiebt. Bisher speicherte jeder Seitenwechsel, und ein Gerät überschrieb, was ein anderes gerade angeordnet hatte.',
      'Kaputte oder alte gespeicherte Layouts werden beim Laden bereinigt (Größen geklemmt, fehlende Panels ergänzt), und der Server nimmt nur noch gültige Layout-Formen an.',
    ],
    en: [
      'GRIDS NO LONGER JUMP: the home page and Auto Farm measure their width themselves and only draw with the real width. Until now the panels briefly stacked on the left after switching pages and slid back.',
      'LAYOUT ONLY SAVED WHILE EDITING: the layout is only saved when you move it yourself under “✎ Layout”. Until now every page switch saved it, and one device overwrote what another had just arranged.',
      'Broken or old saved layouts are cleaned up when loading (sizes clamped, missing panels added), and the server only accepts valid layout shapes.',
    ],
  },
  {
    version: '1.1.66',
    de: [
      'STEUERUNG: Während der Drucker eine Datei vorbereitet, steht dort „Bereitet vor…“ statt „Offline“. Ein unbekannter Zustand wird genannt, „Offline“ heißt nur noch: keine Verbindung.',
      'AMS: Feuchte und Temperatur stimmen. Der Drucker meldet die Feuchte als Stufe (1–5); bisher stand sie als „4% rH“ da. Meldet die Firmware die echte Luftfeuchte, erscheint sie in % rF. Fehlende Werte zeigen „—“ statt 0.',
      'ARM-KNÖPFE: Lehnt der OTTOeject einen Befehl ab, steht der Grund als ein Satz da statt der ganzen Antwort; ein nicht freigegebenes Makro bekommt keine lange englische Liste mehr. Meldungen wie „Gerät nicht gefunden“ sind jetzt deutsch (und in der englischen Oberfläche englisch).',
      'WEGWEISER: Hinweise zeigen auf Stellen, die es gibt (etwa „Konfiguration → Allgemein → Regal-Konfiguration“ oder „Auto Farm → Regal“), statt auf den alten „Rack Manager“ oder einen Knopf „+ Datei“, den es nicht mehr gibt.',
    ],
    en: [
      'CONTROLS: while the printer prepares a file, it now says “Preparing…” instead of “Offline”. An unknown state is named; “Offline” only means: no connection.',
      'AMS: humidity and temperature are right. The printer reports humidity as a level (1–5); until now it showed as “4% rH”. If the firmware reports the real humidity, it appears in % RH. Missing values show “—” instead of 0.',
      'ARM BUTTONS: if the OTTOeject rejects a command, the reason appears as one sentence instead of the whole response; a macro that is not allowed no longer gets a long English list. Messages like “device not found” now follow the interface language.',
      'SIGNPOSTS: hints point to places that exist (such as “Configuration → General → Rack configuration” or “Auto Farm → Rack”) instead of the old “Rack Manager” or a “+ File” button that no longer exists.',
    ],
  },
  {
    version: '1.1.65',
    de: [
      'NIE IN EIN BELEGTES FACH: Ein Job beginnt immer ohne Fach, die Farm wählt es live während des Drucks, und eingelagert wird nur in ein Fach, das für genau diesen Druck reserviert ist. Bisher konnte ein Job nach „↺ Reset“ sein altes Fach behalten, in dem inzwischen eine andere Platte lag. Bei einem Job-Fehler gibt die Farm nur noch das reservierte Fach frei, nie eines mit Platte.',
      'DRUCKER-TAB, ZWEI DRUCKER: „Positionen übernehmen“ übernimmt jetzt sicher die Positionen des gelöschten Geräts. Bisher konnten es die des anderen Druckers sein.',
      'EIGENER G-CODE WIRD VOR DEM START GEPRÜFT: Ein Schritt „OTTOeject GCode“ oder eigener G-code im Drucker-Tab mit relativen Bewegungen (G91) verhindert den Start bzw. das Speichern der Sequenz. Bisher fiel er erst mitten im Zyklus auf, nach dem Einlagern.',
      'START OHNE DRUCKERMODELL: Ist das Modell unbekannt (keine Bettbreite für die Kollisionsprüfung), startet die Farm nicht und sagt, wo man es einträgt. Bisher wurde jeder Job sofort als „nicht gedruckt“ verworfen.',
      'UPDATE UND BACKUP: Während ein Update geladen oder ein Backup eingespielt wird, lassen sich Farm, Stresstest und Handfahrten nicht starten. Ein Backup, dessen Regal belegte Fächer streichen würde, wird abgelehnt, bevor irgendetwas eingespielt ist. „Letztes Update fehlgeschlagen“ verschwindet nach einem Tag.',
      'PROJEKTE: Mehr als 50 offene Stück werden in Häppchen eingereiht. Bei Dateien mit mehreren Platten zählt ein Stück erst mit seiner letzten Platte als fertig.',
      'VERSTÄNDLICHE FEHLERMELDUNGEN: Fehler erscheinen überall als Satz, statt als rohes JSON oder „Network Error“, etwa „Server nicht erreichbar“ oder „Zeitüberschreitung“. Ein Prüfungsfehler mit mehreren Feldern stürzt die Seite nicht mehr ab.',
    ],
    en: [
      'NEVER INTO AN OCCUPIED SLOT: a job always starts without a slot, the farm picks it live during the print, and storing only goes into a slot reserved for exactly this print. Until now a job could keep its old slot after “↺ Reset”, where another plate was lying in the meantime. After a job error the farm only frees the reserved slot, never one with a plate.',
      'PRINTER TAB, TWO PRINTERS: “Adopt positions” now reliably adopts the positions of the deleted device. Until now they could be those of the other printer.',
      'YOUR OWN G-CODE IS CHECKED BEFORE THE START: an “OTTOeject GCode” step or your own G-code in the printer tab with relative moves (G91) prevents the start or saving the sequence. Until now it only showed up in the middle of a cycle, after storing.',
      'START WITHOUT A PRINTER MODEL: if the model is unknown (no bed width for the collision check), the farm does not start and says where to enter it. Until now every job was discarded at once as “not printed”.',
      'UPDATE AND BACKUP: while an update is downloading or a backup is being restored, the farm, the stress test and manual moves cannot be started. A backup whose rack would remove occupied slots is rejected before anything is restored. “Last update failed” disappears after a day.',
      'PROJECTS: more than 50 open pieces are queued in batches. For files with several plates, a piece only counts as finished with its last plate.',
      'UNDERSTANDABLE ERROR MESSAGES: errors appear everywhere as a sentence instead of raw JSON or “Network Error”, for example “Server not reachable” or “Timeout”. A validation error with several fields no longer crashes the page.',
    ],
  },
  {
    version: '1.1.64',
    de: [
      'FILAMENTE: Bearbeiten und Löschen treffen immer das angeklickte Filament. Bisher traf „×“ bei gesetztem Filter womöglich ein anderes, und beim Bearbeiten ging die Herkunft (aus dem AMS gelernt) verloren. Die Rückfrage nennt jetzt Marke, Material und Farbe.',
      'UPDATE-KANAL: Ob Beta oder stabil, entscheidet die Installation, nicht der Browser. Bisher merkte sich jeder Browser den Kanal selbst; ein anderer Browser hätte eine Beta-Installation beim nächsten Update zurückgestuft. Ein Wechsel auf eine ältere Version heißt jetzt „Zurückstufen von v… auf v…“ und fragt eigens nach.',
      'EINGABEFELDER: Teilenummer, Material, Farbe, Name und Tags in der Bibliothek übernehmen Änderungen aus einem anderen Tab, solange man nicht selbst tippt. Bisher schrieb schon das Hinein- und Herausklicken den alten Wert zurück. In der Konfiguration verwirft das Speichern der Kamera-Einstellungen keine anderen Eingaben mehr.',
    ],
    en: [
      'FILAMENTS: editing and deleting always hit the filament you clicked. Until now “×” could hit a different one while a filter was set, and editing lost the origin (learned from the AMS). The confirmation now names brand, material and colour.',
      'UPDATE CHANNEL: whether beta or stable is decided by the installation, not the browser. Until now every browser remembered the channel itself; a different browser would have downgraded a beta installation on the next update. Switching to an older version is now called “Downgrade from v… to v…” and asks separately.',
      'INPUT FIELDS: part number, material, colour, name and tags in the library take over changes from another tab as long as you are not typing yourself. Until now merely clicking in and out wrote the old value back. In the configuration, saving the camera settings no longer discards other inputs.',
    ],
  },
  {
    version: '1.1.63',
    de: [
      'MANIPULIERTE DATEIEN RICHTEN NICHTS AN: Eine .3mf, die sich beim Entpacken auf ein Vielfaches aufbläht (Zip-Bombe), oder eine Datei über 1 GB wird beim Hochladen abgelehnt und gelöscht. Einträge in einer .3mf werden nur bis zu einer Grenze gelesen; bisher konnte eine präparierte Datei den Speicher füllen.',
      'DATEINAME AUF DEM DRUCKER: Die Endung kommt jetzt aus dem geprüften Dateityp. Bisher ging eine Datei namens „x.exe“ mit genau diesem Namen auf die SD-Karte.',
      'ONLINE-DIENSTE: Antworten werden schon beim Empfang auf 2 MB begrenzt, und eine Weiterleitung auf einen fremden Server wird nicht verfolgt.',
      'PROFILE: Links aus importierten Profilen gelten nur mit http(s). Ein „javascript:“-Link wurde bisher beim Klick als Code ausgeführt.',
      'OrcaSlicer-Plugin 1.0.5: Leitet Printloom (bzw. der Proxy davor) auf einen anderen Rechner weiter, geht die Anmeldung nicht mit. Plugin unter System → OrcaSlicer neu herunterladen.',
    ],
    en: [
      'CRAFTED FILES CAN DO NO HARM: a .3mf that inflates many times over when unpacked (zip bomb), or a file over 1 GB, is rejected on upload and deleted. Entries inside a .3mf are only read up to a limit; until now a crafted file could fill the memory.',
      'FILE NAME ON THE PRINTER: the extension now comes from the checked file type. Until now a file called “x.exe” went onto the SD card under exactly that name.',
      'ONLINE SERVICES: responses are limited to 2 MB while they arrive, and a redirect to a foreign server is not followed.',
      'PROFILES: links from imported profiles only count with http(s). A “javascript:” link used to run as code when clicked.',
      'OrcaSlicer plugin 1.0.5: if Printloom (or the proxy in front of it) redirects to another computer, the login does not go along. Download the plugin again under System → OrcaSlicer.',
    ],
  },
  {
    version: '1.1.62',
    de: [
      'ZUGANGSDATEN BLEIBEN AN IHRER ADRESSE: Ändert ein Backup die Adresse eines Druckers, von Home Assistant oder einer Steckdose, bringt aber die Zugangsdaten dazu nicht mit, verwirft Printloom die vorhandenen und sagt es. Bisher blieben sie stehen, und ein präpariertes Backup hätte den Access-Code oder Token an einen fremden Rechner schicken lassen. Gleiche Adresse: Die Zugangsdaten bleiben wie bisher.',
      'NUR PRINTLOOM-BACKUPS: Eine Datei ohne Printloom-Kennung wird nicht eingespielt. Ein verschlüsseltes Backup mit ungewöhnlich teuren Schlüssel-Parametern wird abgelehnt, statt den Rechner minutenlang zu beschäftigen.',
      'SEQUENZEN AUS EINEM ALTEN BACKUP: Sie behalten ihre Versions-Kennung. Der Sequenz-Editor zeigt sie dann mit „aus einer älteren Version — prüfen und übernehmen“, statt sie ungeprüft als aktuell zu führen.',
    ],
    en: [
      'CREDENTIALS STAY WITH THEIR ADDRESS: if a backup changes the address of a printer, Home Assistant or a smart plug but does not bring the matching credentials, Printloom discards the existing ones and says so. Until now they stayed, and a crafted backup could have had the access code or token sent to a foreign computer. Same address: the credentials stay as before.',
      'PRINTLOOM BACKUPS ONLY: a file without the Printloom marker is not restored. An encrypted backup with unusually expensive key parameters is rejected instead of keeping the computer busy for minutes.',
      'SEQUENCES FROM AN OLD BACKUP keep their version marker. The sequence editor then shows them with “from an older version — check and apply” instead of treating them as current without a check.',
    ],
  },
  {
    version: '1.1.61',
    de: [
      'BACKUP NUR BEI STILLSTAND: Ein Backup lässt sich nur einspielen, wenn Farm und Stresstest stehen (auch nicht pausiert). Bisher änderte es mitten im Lauf Sequenzen, Regal und Geometrie.',
      'DIE FACH-BELEGUNG BLEIBT: Vom Regal übernimmt ein Backup nur die Einstellungen (Fächer, Höhen, Magazin-Soll). Welche Fächer belegt sind und wie viele Platten im Magazin liegen, bleibt, wie es ist. Bisher ersetzte das Backup die echte Belegung, und die Farm konnte eine Platte auf ein belegtes Fach legen.',
      'BACKUPS WERDEN VOR DEM SCHREIBEN GEPRÜFT: Hat ein Abschnitt die falsche Form oder stammt die Datei nicht von Printloom, wird nichts eingespielt. Sequenzen werden bereinigt und bekommen das aktuelle Format, die Geometrie muss in allen Positionsfeldern eine Zahl haben. Hinweise (etwa übersprungene Schritte) stehen in der Meldung.',
      'UPDATE NUR BEI STILLSTAND, ERGEBNIS EHRLICH: Ein Update startet nicht, solange die Farm oder der Stresstest läuft. Nach dem Neustart prüft die Seite, ob die Version wirklich gewechselt hat, und meldet sonst „Update fehlgeschlagen?“. Bisher hieß es immer „Fertig“. Scheitert der neue Container, kommt jetzt sicher das alte Image zurück.',
    ],
    en: [
      'BACKUP ONLY AT STANDSTILL: a backup can only be restored while the farm and the stress test are stopped (not paused either). Until now it changed sequences, rack and geometry in the middle of a run.',
      'SLOT OCCUPANCY STAYS: from the rack, a backup only restores the settings (slots, heights, magazine target). Which slots are occupied and how many plates are in the magazine stays as it is. Until now the backup replaced the real occupancy, and the farm could put a plate onto an occupied slot.',
      'BACKUPS ARE CHECKED BEFORE WRITING: if a section has the wrong shape or the file is not from Printloom, nothing is restored. Sequences are cleaned up and get the current format; the geometry must have a number in every position field. Notes (such as skipped steps) are shown in the message.',
      'UPDATE ONLY AT STANDSTILL, HONEST RESULT: an update does not start while the farm or the stress test is running. After the restart the page checks whether the version really changed and otherwise reports “update failed?”. Until now it always said “Done”. If the new container fails, the old image now reliably comes back.',
    ],
  },
  {
    version: '1.1.60',
    de: [
      'KEIN UNBEAUFSICHTIGTER DRUCK MIT KOLLISIONSGEFAHR: Ragt eine Datei in die Bahn des OTTOeject (oder lässt sie sich nicht prüfen), druckt die Farm sie nicht, meldet es und nimmt den nächsten Job. Einstellbar unter Konfiguration → Fehlerstrategie („Kollisionsgefahr für den Arm“: nicht drucken, pausieren, stoppen oder ignorieren). Bisher stand die Warnung nur als „!“ in der Bibliothek.',
      'CRASH-CHECK MIT DER ECHTEN BETTBREITE: Die Randzone wird mit der Plattenbreite des Farm-Druckers geprüft (A1 mini 180 mm, H2D 350 mm …). Bisher galt für jeden Drucker 256 mm. Bei unbekanntem Modell heißt es „nicht geprüft“, nie „ok“.',
      'EIGENER G-CODE WIRD GEPRÜFT: Schritte „OTTOeject GCode“ laufen vor dem Senden durch dieselbe Achsprüfung wie die Printloom-Bewegungen, auch im Trockenlauf. Relative Bewegungen (G91) und das Neusetzen der Position (G92) werden abgelehnt, weil sich ihr Ziel nicht prüfen lässt — bitte absolut (G90) schreiben.',
      'OrcaSlicer-Plugin 1.0.4: Ist die Höhe oder die Arm-Zone nicht prüfbar, heißt das Fazit „unvollständig“ statt „Farm-Check ok“. Plugin unter System → OrcaSlicer neu herunterladen.',
    ],
    en: [
      'NO UNATTENDED PRINT WITH A COLLISION RISK: if a file reaches into the path of the OTTOeject (or cannot be checked), the farm does not print it, reports it and takes the next job. Configurable under Configuration → Error strategy (“Collision risk for the arm”: do not print, pause, stop or ignore). Until now the warning was only a “!” in the library.',
      'CRASH CHECK WITH THE REAL BED WIDTH: the edge zone is checked with the plate width of the farm printer (A1 mini 180 mm, H2D 350 mm …). Until now every printer counted as 256 mm. With an unknown model it says “not checked”, never “ok”.',
      'YOUR OWN G-CODE IS CHECKED: “OTTOeject GCode” steps go through the same axis check as Printloom’s moves before they are sent, also in the dry run. Relative moves (G91) and resetting the position (G92) are rejected because their target cannot be checked — please write them in absolute mode (G90).',
      'OrcaSlicer plugin 1.0.4: if the height or the arm zone cannot be checked, the summary says “incomplete” instead of “farm check ok”. Download the plugin again under System → OrcaSlicer.',
    ],
  },
  {
    version: '1.1.59',
    de: [
      'EIGENE SEQUENZEN WERDEN NICHT MEHR STILL ERSETZT: Nach einem Update mit neuem Sequenz-Format zeigt der Sequenz-Editor deine Schritte mit dem Hinweis „aus einer älteren Version — prüfen und übernehmen“. Bisher ersetzte er sie beim Öffnen durch den Standard und speicherte. Ein bewusst leerer First Start bleibt leer, und „↺ Standard“ fragt jetzt nach.',
      'BEI LAUFENDER FARM ERST NACH „ÜBERNEHMEN“: Änderungen im Sequenz-Editor werden während eines Laufs nicht mehr sofort zur Bewegungsfolge, sondern gelten nach „Änderungen übernehmen“ ab dem nächsten Job. Ein Import ist zuerst ein Entwurf.',
      'NICHTS FAHRBARES GEHT VERLOREN: Ein Zyklus ohne „Druckdatei senden“ oder ohne genau ein „Auf Druckende warten“ und unbekannte Schritt-Arten werden nicht gespeichert; der Editor sagt, warum. Hat ein zweiter Tab inzwischen gespeichert, überschreibt der erste ihn nicht mehr, sondern lädt neu.',
      'BIBLIOTHEK: Eine heruntergeladene Sequenz wird als Datei gespeichert und im Sequenz-Editor über „↑ Import“ geprüft und übernommen. Bisher hieß es „übernommen“, gespeichert wurde aber nichts.',
    ],
    en: [
      'YOUR OWN SEQUENCES ARE NO LONGER REPLACED SILENTLY: after an update with a new sequence format, the sequence editor shows your steps with the note “from an older version — check and apply”. Until now it replaced them with the default when opened and saved. A deliberately empty First Start stays empty, and “↺ Default” now asks first.',
      'WITH A RUNNING FARM ONLY AFTER “APPLY”: changes in the sequence editor no longer become the motion sequence immediately during a run; they take effect after “Apply changes”, from the next job on. An import is a draft first.',
      'NOTHING RUNNABLE IS LOST: a cycle without “Send print file” or without exactly one “Wait for print end”, and unknown step types, are not saved; the editor says why. If a second tab has saved in the meantime, the first one no longer overwrites it but reloads.',
      'LIBRARY: a downloaded sequence is saved as a file and checked and applied in the sequence editor via “↑ Import”. Until now it said “applied”, but nothing was saved.',
    ],
  },
  {
    version: '1.1.58',
    de: [
      'DIE WARTESCHLANGE ÜBERSTEHT NEUSTART UND UPDATE: Printloom führt sie jetzt selbst und speichert jede Änderung sofort. Bisher speicherte die Auto-Farm-Seite ihre eigene Kopie vor dem Start. Nach einem Neustart oder Update mitten im Druck stand der gedruckte Job wieder auf „wartet“, und die Farm hätte ihn noch einmal gedruckt. Jetzt steht ein unterbrochener Job als Fehler mit Grund da („Unterbrochen — Platte prüfen“).',
      'NICHTS VERSCHWINDET MEHR AUS DER LISTE: Bibliothek, Historie, Projekte, das OrcaSlicer-Plugin und mehrere offene Seiten reihen nur noch einzeln ein. Bisher schrieb die Auto-Farm-Seite ihre ganze Liste zurück und löschte, was inzwischen anderswo eingereiht war. Die Job-Nummern vergibt nur noch Printloom.',
      'STOPP: Ein Job, der beim Stopp lief, bleibt als Fehler „Abgebrochen“ in der Liste. Bisher fiel er ganz heraus.',
      '„RESET“ WIEDERHOLT NUR FEHLGESCHLAGENE: Der Knopf fragt nach und lässt fertige Jobs fertig. Bisher setzte er alle auf „wartet“, auch gedruckte.',
      'PROJEKTE: „Drucken“ reiht die offenen Stücke zur vorhandenen Warteschlange dazu, statt sie zu ersetzen, und ein Doppelklick reiht nicht doppelt ein.',
      'Umsortieren, Entfernen und die AMS-Zuordnung wirken jetzt auch ohne laufende Farm sofort im Server. Vorlagen merken sich die Platte.',
    ],
    en: [
      'THE QUEUE SURVIVES RESTARTS AND UPDATES: Printloom now keeps it itself and saves every change at once. Until now the Auto Farm page saved its own copy before the start. After a restart or update in the middle of a print, the printed job was back on “waiting”, and the farm would have printed it again. Now an interrupted job shows up as an error with a reason (“Interrupted — check plate”).',
      'NOTHING DISAPPEARS FROM THE LIST ANY MORE: the library, history, projects, the OrcaSlicer plugin and several open pages now only add jobs one by one. Until now the Auto Farm page wrote its whole list back and deleted whatever had been queued elsewhere in the meantime. Only Printloom hands out job numbers now.',
      'STOP: a job that was running when you stopped stays in the list as the error “Aborted”. Until now it dropped out completely.',
      '“RESET” ONLY RETRIES FAILED JOBS: the button asks first and leaves finished jobs finished. Until now it set all of them back to “waiting”, printed ones included.',
      'PROJECTS: “Print” adds the open pieces to the existing queue instead of replacing it, and a double click does not queue twice.',
      'Reordering, removing and the AMS assignment now take effect on the server right away, with or without a running farm. Templates remember the plate.',
    ],
  },
  {
    version: '1.1.57',
    de: [
      'UMSORTIEREN VERLIERT KEINEN JOB: Kam ein Job (etwa aus dem OrcaSlicer) dazu, nachdem die Auto-Farm-Seite geladen war, und sortierte man dann die laufende Warteschlange um, fiel er still heraus. Jetzt bleibt er hinten stehen.',
      'Fehlermeldungen wie „Job nicht gefunden“ kommen wieder bei der Oberfläche und beim OrcaSlicer-Plugin an; bisher stand dort immer nur „Not Found“.',
      'Unter der Haube: Die Regeln der Warteschlange (Umsortieren, Entfernen, Zurücksetzen, nach Stopp oder Neustart) stehen jetzt an einer Stelle. Das ist der erste Teil davon, dass die Warteschlange Neustart und Update übersteht.',
    ],
    en: [
      'REORDERING LOSES NO JOB: if a job (for example from OrcaSlicer) arrived after the Auto Farm page had loaded and you then reordered the running queue, it silently dropped out. Now it stays at the end.',
      'Error messages such as “job not found” reach the interface and the OrcaSlicer plugin again; until now they always just said “Not Found”.',
      'Under the hood: the queue rules (reorder, remove, reset, after a stop or restart) now live in one place. This is the first part of making the queue survive restarts and updates.',
    ],
  },
  {
    version: '1.1.56',
    de: [
      'ORCASLICER-PLUGIN: ERST PRÜFEN, DANN EINREIHEN. Hat eine gesendete Datei Kollisionsgefahr für den OTTOeject oder lässt sie sich nicht prüfen (kein G-code), landet sie nur in der Bibliothek und nicht in der Warteschlange. Das Plugin sagt dann, warum. Bisher ging sie trotz Warnung direkt in die Farm.',
      'KEIN DOPPELTER JOB NACH VERBINDUNGSABBRUCH: Reißt die Verbindung beim Senden ab, fragt das Plugin bei Printloom nach, ob die Datei angekommen ist, statt sie ein zweites Mal einzureihen. Dafür das Plugin neu herunterladen (Version 1.0.3, System → OrcaSlicer).',
      '„NICHT GEPRÜFT“ IST NICHT „OK“: Kann der Kollisions-Check eine Datei nicht lesen, zeigt die Bibliothek ein graues „?“ und das Plugin eine Warnung. Bisher hieß das „keine Kollisionsgefahr“.',
      'Spulen-Check, Geräte-Tab und Übersicht im Plugin zeigen den Drucker der Farm, nicht einfach den ersten Bambu in der Geräteliste.',
    ],
    en: [
      'ORCASLICER PLUGIN: CHECK FIRST, THEN QUEUE. If a sent file risks a collision with the OTTOeject or cannot be checked (no G-code), it only goes into the library, not into the queue, and the plugin says why. Until now it went straight into the farm despite the warning.',
      'NO DUPLICATE JOB AFTER A DROPPED CONNECTION: if the connection drops while sending, the plugin asks Printloom whether the file arrived instead of queueing it a second time. Download the plugin again for this (version 1.0.3, System → OrcaSlicer).',
      '“NOT CHECKED” IS NOT “OK”: if the collision check cannot read a file, the library shows a grey “?” and the plugin a warning. Until now this meant “no collision risk”.',
      'The spool check, device tab and overview in the plugin show the farm’s printer, not simply the first Bambu in the device list.',
    ],
  },
  {
    version: '1.1.55',
    de: [
      'KEIN DRUCKSTART NACH STOPP ODER NOTAUS: Kam Stopp oder Notaus, während eine Druckdatei noch hochgeladen wurde, startete der Drucker sie bisher trotzdem. Jetzt geht danach kein Startbefehl mehr raus, auch keine Bett-Fahrt.',
      'PRINTLOOM WEISS, WAS AUF DEM BETT LIEGT: Nach dem Druckstart steht das Druckbett auf „Druck“. Bricht eine Fahrt mit Platte ab (Arm hängt, Klipper-Fehler, Notaus), gilt der Greifer als „unbekannt“ statt beim alten Stand zu bleiben, und vor dem Auswerfen muss der Greifer leer sein. Der nächste Start fragt dann nach, statt blind zuzugreifen.',
      'STRESSTEST: Mit Drucker-Umweg wird das Druckbett mitgebucht. Der Start wird abgelehnt, solange laut letztem Stand noch eine Platte im Greifer oder Drucker liegt oder der Drucker druckt. Ein Halt unterwegs beendet den Test mit Meldung; bisher wartete er endlos auf ein „Fortsetzen“, das es dort nicht gibt.',
      'NACH EINEM DRUCKFEHLER: Die Bergung sucht erst ein freies Fach, falls noch keins zugewiesen war. Ein Stopp oder ein hängender Arm während der Bergung wird nicht mehr als „Auswurf misslungen“ verbucht, und nach „Platte von Hand entnommen, fortsetzen“ gelten Greifer und Bett als leer.',
      'KAPUTTE DATEI MITTEN IM LAUF: Ist eine Datendatei vor einem Schritt unlesbar, hält die Farm an und macht nach dem Fortsetzen genau dort weiter. Bisher begann sie den ganzen Job neu oder verwarf ihn nach dem Druckstart mit der falschen Meldung „Bewegung hing“.',
      'EINREIHEN GANZ ODER GAR NICHT: Wird die Farm gestoppt, während ein neuer Job noch geprüft wird, landet er in der gespeicherten Warteschlange statt zu verschwinden. Bei Dateien mit mehreren Platten (OrcaSlicer-Plugin) wird keine eingereiht, wenn eine scheitert; bisher lag die erste schon in der Farm, und erneutes Senden druckte sie doppelt.',
    ],
    en: [
      'NO PRINT START AFTER STOP OR EMERGENCY STOP: if stop or the emergency stop came while a print file was still uploading, the printer used to start it anyway. Now no start command goes out after that, and no bed move either.',
      'PRINTLOOM KNOWS WHAT IS ON THE BED: after the print starts, the bed is booked as “print”. If a move with a plate is cut off (arm stuck, Klipper error, emergency stop), the gripper counts as “unknown” instead of keeping its old state, and the gripper must be empty before ejecting. The next start then asks instead of grabbing blindly.',
      'STRESS TEST: with the printer detour, the bed is booked too. The start is refused while the last known state still has a plate in the gripper or printer, or while the printer is printing. A hold along the way ends the test with a message; until now it waited forever for a “resume” that does not exist there.',
      'AFTER A PRINT FAILURE: the recovery first finds a free slot if none was assigned yet. A stop or a stuck arm during recovery is no longer booked as “eject failed”, and after “plate removed by hand, resume” the gripper and bed count as empty.',
      'BROKEN FILE MID-RUN: if a data file is unreadable before a step, the farm pauses and continues exactly there after resuming. Until now it restarted the whole job, or after the print start discarded it with the wrong message “move got stuck”.',
      'ENQUEUE ALL OR NOTHING: if the farm is stopped while a new job is still being checked, it goes into the saved queue instead of vanishing. For files with several plates (OrcaSlicer plugin), none is queued if one fails; until now the first was already in the farm, and sending again printed it twice.',
    ],
  },
  {
    version: '1.1.54',
    de: [
      'EINGEMESSENE POSITIONEN GEHEN NICHT VERLOREN: Legt man ein Gerät neu an, nachdem das alte gelöscht wurde (oder nach einem Backup auf einem neuen Rechner), fragt der Drucker-Tab, ob die Positionen des alten übernommen werden sollen. Bisher bekam das neue Gerät erfundene Positionen (400 mm daneben), und das nächste Speichern löschte die eingemessenen.',
    ],
    en: [
      'CALIBRATED POSITIONS ARE NOT LOST: if you add a device after deleting the old one (or after restoring a backup on a new computer), the Printer tab asks whether to adopt the old positions. Until now the new device got made-up positions (400 mm off), and the next save deleted the calibrated ones.',
    ],
  },
  {
    version: '1.1.53',
    de: [
      'DRUCKER-TAB: EIN LEERES FELD IST NIE 0. Wer ein Positionsfeld (Auswerfen, Einlegen, Tür, Regal-X, erste Fach-Höhe, Fach-Abstand) leert oder Unsinn eintippt, bekommt einen Hinweis mit den Feldern, und gespeichert wird erst, wenn alle eine Zahl haben. Bisher machte der Tab daraus die Koordinate 0 und speicherte sie, und die nächste Fahrt ging dorthin.',
    ],
    en: [
      'PRINTER TAB: AN EMPTY FIELD IS NEVER 0. If you clear a position field (eject, place, door, rack X, first slot height, slot spacing) or type nonsense, a notice lists the fields, and nothing is saved until all of them hold a number. Until now the tab turned it into coordinate 0 and saved it, and the next move went there.',
    ],
  },
  {
    version: '1.1.52',
    de: [
      'KEINE ALTE KOPIE ÜBERSCHREIBT DIE GEOMETRIE: Drucker-Tab, Setup-Assistent und Erstkalibrierung speichern die Positionen nur noch auf den Stand, den sie gelesen haben. Hat sich die Geometrie inzwischen woanders geändert, zeigt der Drucker-Tab einen Hinweis „neu laden“ und speichert nicht mehr. Bisher schrieb ein länger offener Drucker-Tab still seine alte Kopie zurück, etwa über den eben im Setup geänderten Fach-Abstand.',
      'Setup und Erstkalibrierung wenden ihre Änderung bei so einem Konflikt auf den neuen Stand an, statt die alte Kopie zu schreiben.',
      'Ein Speicherfehler im Drucker-Tab wird jetzt angezeigt (bisher still verschluckt), und ein Positionsfeld ohne Zahl lehnt der Server ab, statt eine Koordinate daraus zu machen.',
    ],
    en: [
      'NO OLD COPY OVERWRITES THE GEOMETRY: the Printer tab, the setup wizard and the first calibration now only save positions onto the state they read. If the geometry has changed elsewhere in the meantime, the Printer tab shows a “reload” notice and stops saving. Until now a Printer tab left open quietly wrote its old copy back, for example over a slot spacing just changed in the setup.',
      'In such a conflict, setup and first calibration apply their change to the new state instead of writing the old copy.',
      'A save error in the Printer tab is now shown (it used to be swallowed), and the server rejects a position field without a number instead of turning it into a coordinate.',
    ],
  },
  {
    version: '1.1.51',
    de: [
      'GERÄTE LÖSCHEN RÄUMT AUF: Mit dem Gerät verschwinden jetzt auch seine Einstellungen (Kamera-Adresse, Steckdose, Home-Assistant), die Verbindung zum Drucker und laufende Kamera-Streams. Bisher blieben sie stehen.',
      'Gerätenummern werden nie wiederverwendet. Bisher bekam ein neues Gerät die Nummer des zuletzt gelöschten — und erbte dessen Einstellungen und die Drucker-Positionen im Drucker-Tab.',
      'BACKUP AUF EINEM NEUEN RECHNER: Die Drucker-Positionen werden beim Einspielen den Geräten über ihren Namen zugeordnet. Bisher konnten sie auf einer frischen Installation auf ein falsches Gerät zeigen. Was sich nicht zuordnen lässt, nennt die Meldung.',
      'Nach dem Einspielen eines Backups lädt die Seite neu. Bisher konnte eine im Hintergrund offene Seite (etwa der Drucker-Tab) beim nächsten Speichern ihre alte Kopie über das eingespielte Backup schreiben.',
    ],
    en: [
      'DELETING A DEVICE CLEANS UP: its settings (camera address, smart plug, Home Assistant), the connection to the printer and running camera streams now go with it. Until now they stayed behind.',
      'Device numbers are never reused. Until now a new device got the number of the last deleted one — and inherited its settings and the printer positions in the Printer tab.',
      'BACKUP ON A NEW COMPUTER: printer positions are matched to the devices by name when restoring. Until now they could point to the wrong device on a fresh installation. Anything that cannot be matched is named in the message.',
      'After restoring a backup the page reloads. Until now a page left open in the background (such as the Printer tab) could write its old copy over the restored backup on its next save.',
    ],
  },
  {
    version: '1.1.50',
    de: [
      'REGAL-EINGABEN LÖSCHEN NICHTS MEHR: Wer die Zahl der Regale oder Fächer verkleinert, über Fächer, in denen etwas liegt, bekommt eine Meldung mit den Fächern („erst im Rack Manager leeren“). Bisher wurden sie still gelöscht; die Platte lag weiter im Regal, und Printloom legte später darauf ab.',
      'EINE NEUE SOLLZAHL SETZT DEN MAGAZIN-BESTAND NICHT MEHR ZURÜCK. Bisher hieß jede geänderte Platten-Zahl „Magazin frisch bestückt“, und der Arm konnte ins leere Magazin greifen. Auffüllen geht über „Magazin auffüllen“; sinkt die Sollzahl unter den Bestand, wird der Bestand gekappt.',
      'Leere oder ungültige Felder in den Regal-Formularen (Konfiguration, Rack Manager, Setup, Magazin-Zähler in der Auto Farm) werden gemeldet und nicht gespeichert. Bisher wurde aus einem geleerten Feld still 0. Komma-Dezimal (52,5) wird verstanden.',
      'Das Magazin-Fach muss über den Lagerfächern liegen und ist nie Ablageziel, auch bei älteren Anlagen, die es anders gespeichert haben.',
      'Den Regal-Aufbau (Regale, Fächer, Höhe, Magazin-Fach) kann man während Farm oder Stresstest nicht ändern; Zuschlag und Toleranz schon.',
      'SETUP-ASSISTENT AUF EINER BESTEHENDEN ANLAGE: Er fragt jetzt, bevor er den Magazin-Bestand setzt, alle Regale auf denselben Fach-Abstand stellt, eingemessene Drucker-Positionen durch die Vorlage ersetzt oder Tür-Schritte entfernt. Der Schritt „Komponenten“ lässt sich überspringen, und ein Fehler beim Speichern des Regals wird gezeigt statt übergangen.',
      'Beim Einspielen eines Profils steht, welcher Teil warum nicht übernommen wurde.',
    ],
    en: [
      'RACK INPUTS NO LONGER DELETE ANYTHING: reducing the number of racks or slots over slots that hold something now shows a message naming them (“empty them in the Rack Manager first”). Until now they were deleted silently; the plate stayed in the rack and Printloom later stored onto it.',
      'A NEW TARGET COUNT NO LONGER RESETS THE MAGAZINE STOCK. Until now every changed plate count meant “magazine freshly loaded”, and the arm could reach into an empty magazine. Refill via “Refill magazine”; if the target drops below the stock, the stock is capped.',
      'Empty or invalid fields in the rack forms (configuration, Rack Manager, setup, magazine counter in Auto Farm) are reported and not saved. Until now an emptied field quietly became 0. Decimal commas (52,5) are understood.',
      'The magazine slot must lie above the storage slots and is never a storage target, also on older installations that saved it differently.',
      'The rack layout (racks, slots, height, magazine slot) cannot be changed while the farm or the stress test runs; margin and tolerance can.',
      'SETUP WIZARD ON AN EXISTING INSTALLATION: it now asks before setting the magazine stock, setting all racks to the same slot spacing, replacing calibrated printer positions with the template or removing door steps. The “Components” step can be skipped, and an error saving the rack is shown instead of skipped over.',
      'When applying a profile, you now see which part was not applied and why.',
    ],
  },
  {
    version: '1.1.49',
    de: [
      'JEDE PLATTE BEKOMMT EIN ECHTES FACH: Die Höhe eines Drucks kommt aus der Datei, plattengenau, und zwar bevor sich etwas bewegt. Ist sie nicht ermittelbar, wird der Job nicht gedruckt (Meldung, nächster Job). Bisher galt dann 1 mm, und ein hohes Teil landete in einem zu niedrigen Fach.',
      'Der Sicherheitszuschlag auf die Höhe gilt jetzt auch für die Höhe, die der Drucker beim Start meldet. Bisher fehlte er dort, und das Fach konnte zu knapp sein.',
      'Spätestens beim Druckende hat jede Platte ein Fach; gibt es keins, wartet sie im Drucker. Bisher konnte ein kurzer Druck ohne Restzeit-Meldung ohne Fach enden, und der Arm legte in „Fach 0“ ab.',
      'Abgelegt wird nur in Fächer, die es gibt: nie ins Magazin, nie in ein Regal, das nicht eingerichtet ist. Sonst bleibt die Platte im Greifer, und der Job endet mit Fehler.',
      'Keine geratenen Werte mehr: Ohne Regal-Daten greift die Farm nicht „aus Regal 1, Fach 7“, und lässt sich die eingemessene Bewegung nicht erzeugen, fährt sie nicht still das Geräte-Makro. Kaputte Fachdaten heißen nicht mehr „Regal voll“, sondern nennen den Fehler.',
      'Werden zwei Drucke gleichzeitig eingereiht (Bibliothek und OrcaSlicer), bekommen sie verschiedene Nummern. Bisher konnten zwei Jobs dieselbe Nummer haben.',
    ],
    en: [
      'EVERY PLATE GETS A REAL SLOT: a print’s height comes from the file, per plate, before anything moves. If it cannot be determined, the job is not printed (message, next job). Until now it counted as 1 mm, and a tall part ended up in a slot that was too low.',
      'The safety margin on the height now also applies to the height the printer reports at the start. It was missing there, and the slot could be too tight.',
      'By the end of the print at the latest every plate has a slot; if there is none, it waits in the printer. Until now a short print without a remaining-time report could end without a slot, and the arm stored it in “slot 0”.',
      'Plates are only stored in slots that exist: never in the magazine, never in a rack that is not set up. Otherwise the plate stays in the gripper and the job ends with an error.',
      'No more guessed values: without rack data the farm does not pick “from rack 1, slot 7”, and if the calibrated move cannot be generated it does not silently run the device macro instead. Broken slot data no longer reads “rack full” but names the error.',
      'If two prints are queued at the same moment (library and OrcaSlicer), they get different numbers. Until now two jobs could share a number.',
    ],
  },
  {
    version: '1.1.48',
    de: [
      'KAPUTTE DATEIEN ÜBERSCHREIBEN NICHTS MEHR: Ist eine Datendatei unlesbar (Regal-Belegung, Warteschlange, Sequenzen, Geometrie, Einstellungen, eigene Filamente), meldet Printloom das jetzt in der Kopfzeile, statt still die Vorgaben zu nehmen. Bisher schrieb das nächste Speichern die Vorgaben über die echten Daten; beim Regal hieß das: Platten liegen im Regal, Printloom hält es für leer.',
      'Unter System → Datenspeicher steht, welche Datei es betrifft. „Zurücksetzen“ ersetzt sie durch die Vorgabe und legt die kaputte Fassung als Kopie daneben (…broken-Datum). Das geht nur bei kaputten Dateien und nur, wenn die Farm steht.',
      'Läuft die Farm und eine Datei wird unlesbar, pausiert sie mit Meldung und macht nach dem Fortsetzen mit demselben Job weiter. Die Farm startet nicht, solange eine Datei unlesbar ist.',
      'SPEICHERN ERST NACH ERFOLGREICHEM LADEN: Auto Farm (Warteschlange), Sequenz-Editor, Drucker-Tab, Regal-Konfiguration und Projekte speichern nur noch, wenn ihre Daten wirklich geladen sind. War das Backend beim Öffnen kurz weg, schrieben sie bisher die leere Liste oder die Vorgaben zurück. Jetzt steht ein Hinweis mit „Erneut laden“ da.',
      'Die Auto-Farm-Seite schreibt die Farm-Einstellungen nicht mehr zurück (sie hat dafür keine Eingabe) und liest sie vor dem Start frisch.',
      'Ein ungültiger Platten-Bestand im Magazin (etwa leer gelassen) zählt als 0 statt die ganze Regal-Datei unlesbar zu machen.',
    ],
    en: [
      'BROKEN FILES NO LONGER OVERWRITE ANYTHING: if a data file is unreadable (rack occupancy, queue, sequences, geometry, settings, custom filaments), Printloom now reports it in the header instead of quietly using the defaults. Until now the next save wrote the defaults over the real data; for the rack that meant plates in the rack while Printloom thought it was empty.',
      'System → Data storage shows which file is affected. “Reset” replaces it with the default and keeps the broken version as a copy next to it (…broken-date). This only works for broken files and only while the farm is stopped.',
      'If a file becomes unreadable while the farm runs, the farm pauses with a message and continues with the same job after you resume. The farm does not start while a file is unreadable.',
      'SAVING ONLY AFTER SUCCESSFUL LOADING: Auto Farm (queue), sequence editor, Printer tab, rack configuration and projects only save once their data has really loaded. If the backend was briefly away when opening them, they used to write back the empty list or the defaults. Now a notice with “Reload” appears.',
      'The Auto Farm page no longer writes the farm settings back (it has no input for them) and reads them afresh before starting.',
      'An invalid plate count in a magazine (for example left empty) counts as 0 instead of making the whole rack file unreadable.',
    ],
  },
  {
    version: '1.1.47',
    de: [
      'PRINTLOOM VERGISST KEINE PLATTE MEHR: Was im Greifer und auf dem Druckbett liegt, bleibt nach einem Stopp, nach „Zurücksetzen“ und nach einem Neustart gespeichert. Bisher setzte jedes Ende des Laufs den Greifer auf „leer“, und der nächste Start griff mit voller Hand.',
      'Die Farm startet erst, wenn bestätigt ist, dass Greifer und Druckbett leer sind. Liegt laut letztem Stand noch etwas darin, erscheint auf der Auto-Farm-Seite sofort der Hinweis (nicht erst nach einem Neustart): nachsehen, dann „Platte ist abgenommen“ bzw. „Druckbett ist leer“ bestätigen. „Nur quittieren“ lässt den Hinweis in Kurzform stehen.',
      'Auch ein Direktdruck aus der Bibliothek zählt: Danach gilt das Druckbett als belegt, bis du die Platte abgenommen und bestätigt hast. Bisher hätte die Farm die nächste Platte auf den fertigen Druck gelegt.',
      'Fährst du den Arm in einer Farm-Pause von Hand, gilt der Greifer-Inhalt als unbekannt: Vor dem nächsten Griff fragt die Farm nach.',
      'Der Hinweis nach einem Abbruch nennt jetzt Job und Fach, auch das Druckbett, und sagt bei unbekanntem Greifer-Inhalt „nachsehen“ statt „leer“. Der Stresstest meldet eine Platte im Greifer richtig.',
    ],
    en: [
      'PRINTLOOM NO LONGER FORGETS A PLATE: what is in the gripper and on the build plate stays saved after a stop, after “Reset” and after a restart. Until now every end of a run set the gripper to “empty”, and the next start reached out with a full hand.',
      'The farm only starts once it is confirmed that gripper and build plate are empty. If, according to the last state, something is still there, the Auto Farm page shows the notice right away (not only after a restart): check, then confirm “Plate removed” or “Build plate is empty”. “Only dismiss” keeps a short version of the notice.',
      'A direct print from the library counts too: afterwards the build plate counts as occupied until you have removed the plate and confirmed. Until now the farm would have put the next plate onto the finished print.',
      'If you move the arm by hand while the farm is paused, the gripper contents count as unknown: the farm asks before the next pick-up.',
      'The notice after an interruption now names the job and slot, shows the build plate too, and says “check” instead of “empty” when the gripper contents are unknown. The stress test reports a plate in the gripper correctly.',
    ],
  },
  {
    version: '1.1.46',
    de: [
      'VORZIEHEN (⏱) NUR NOCH FÜR UNGEFÄHRLICHE SCHRITTE: warten, OTTOeject homen oder parken, vor den Drucker fahren. Bisher ließ sich fast jeder Schritt vorziehen; ein ⏱ an „Auswerfen“ fuhr ~1 Minute vor Druckende in den laufenden Druck. Hattest du ⏱ an einem anderen Schritt, läuft er jetzt an seiner Stelle nach dem Druckende (das Log sagt es einmal), und der Editor bietet den Haken dort nicht mehr an.',
      'PARALLELE SCHRITTE (∥) IN REIHENFOLGE: Schritte, die den Arm bewegen, laufen in einer Gruppe nacheinander, so wie sie in der Liste stehen; nur Drucker-Schritte (etwa „Datei senden“) laufen daneben. Scheitert ein Schritt, bricht die Gruppe ab. Bisher konnte „Tür schließen“ vor „Platte einlegen“ kommen und auch nach einem gescheiterten Einlegen.',
      'Eine hängende Bewegung gilt nie als „optional“: Die Farm reagiert dann immer nach der Strategie „Bewegung hängt“. Bisher wurde ein Hänger in „Tür öffnen“ als erledigt gewertet, und der Arm fuhr von der unbekannten Stelle weiter.',
      'Hängt eine Bewegung im Vorstart, kommen keine weiteren Vorstart-Fahrten, und am Druckende greift die Strategie. Stoppst du die Farm während des Drucks, endet auch der Vorstart.',
      'Ein ungültiger Wert (etwa Buchstaben statt Sekunden) oder ein unbekannter Schritt beendet den Job mit Fehler, nicht die ganze Farm. Bisher wurde ein unbekannter Schritt still übersprungen.',
      'DER START PRÜFT DIE SEQUENZ: unbekannte Schritte, Zahlen, Printloom-Ops, genau ein „Auf Druckende warten“ und ein „Druckdatei senden“ im Zyklus. Was fehlt, steht in der Meldung und im Trockenlauf.',
    ],
    en: [
      'PULLING AHEAD (⏱) ONLY FOR HARMLESS STEPS: waiting, homing or parking the OTTOeject, moving in front of the printer. Until now almost any step could be pulled ahead; a ⏱ on “Eject” moved into the running print about a minute before it ended. If you had ⏱ on another step, it now runs in its place after the print (the log says so once), and the editor no longer offers the checkbox there.',
      'PARALLEL STEPS (∥) IN ORDER: steps that move the arm run one after another within a group, as listed; only printer steps (such as “Send file”) run alongside. If a step fails, the group stops. Until now “Close door” could come before “Place plate”, and even after placing had failed.',
      'A hanging move is never “optional”: the farm always reacts with the “Move hangs” strategy. Until now a hang in “Open door” counted as done, and the arm carried on from an unknown position.',
      'If a move hangs during pre-positioning, no further pre-positioning moves are sent and the strategy applies at the end of the print. If you stop the farm during a print, pre-positioning stops too.',
      'An invalid value (letters instead of seconds, for example) or an unknown step ends the job with an error, not the whole farm. Until now an unknown step was skipped silently.',
      'THE START CHECKS THE SEQUENCE: unknown steps, numbers, Printloom ops, exactly one “Wait for print end” and one “Send print file” in the cycle. Whatever is missing is shown in the message and in the dry run.',
    ],
  },
  {
    version: '1.1.45',
    de: [
      'PRÜFUNG VOR JEDER FAHRT IN DEN DRUCKER: Bevor der Arm eine Platte einlegt, auswirft oder eine Datei startet, fragt Printloom den Drucker frisch. Druckt er noch, oder ist sein Zustand unbekannt, wartet die Farm kurz und pausiert dann mit dem Grund. Bisher fuhr sie blind, auch in einen laufenden Druck.',
      'Printloom merkt sich jetzt, was auf dem Druckbett liegt. Liegt laut Printloom noch eine Platte darauf (etwa nach einem übersprungenen oder fehlgeschlagenen Job), legt die Farm keine zweite darauf, sondern pausiert: Platte entnehmen, dann fortsetzen. Ebenso, wenn der Greifer vor dem Holen noch eine Platte hält.',
      'Die Farm startet nicht mehr, solange der Drucker druckt.',
      '„VERBINDUNG VERLOREN“ PAUSIERT JETZT. Das galt bisher als „Job überspringen“: Dann fuhr der nächste Job in den Druck, der am Gerät einfach weiterlief. Das gilt auch, wenn du früher „überspringen“ gespeichert hattest; die Auswahl gibt es nicht mehr.',
      'Ein fehlgeschlagener Druck wird nur noch wiederholt, solange noch nichts gedruckt wurde, und die Vorgabe für Wiederholungen ist jetzt 0. Bisher druckte der zweite Versuch auf die Reste des ersten.',
      'Überspringt die Farm einen Druck (Mindestdruckzeit, Stillstand), bricht sie ihn am Drucker auch ab. Bisher druckte er weiter.',
      'Hängt eine Bewegung und du setzt nach der Pause fort, beginnt der Job neu (vor dem Druckstart) oder endet als Fehler (danach). Bisher blieb er für immer „läuft“.',
      'Der Schnappschuss am Druckende hat ein festes Zeitlimit und nimmt nur ein Bild. Eine Kamera, die einen Dauer-Stream liefert oder nicht antwortet, hielt bisher die Farm an.',
      'BEHOBEN (aus v1.1.44): Drucker-Tab und Bibliothek fragten ununterbrochen den Stresstest-Status ab, solange sie offen waren.',
      'Kommt der Notaus, während eine Druckdatei hochlädt, startet der Druck danach nicht mehr. Befehle an den Drucker, die er nicht bestätigt, nimmt Printloom zurück; bisher kamen sie nach dem Wiederverbinden doch noch an (etwa ein „Druck starten“, das schon als gescheitert galt).',
      'Farm und Stresstest starten nicht, solange der Arm noch eine Handfahrt ausführt. Der Notaus sperrt die Geräte jetzt sofort, auch wenn Klipper nicht antwortet.',
      'Filament laden/entladen geht in der Farm-Pause wieder, und ein zweiter Drucker, den die Farm nicht bedient, bleibt während der Farm bedienbar.',
    ],
    en: [
      'CHECK BEFORE EVERY MOVE INTO THE PRINTER: before the arm places or ejects a plate or a file starts, Printloom asks the printer afresh. If it is still printing or its state is unknown, the farm waits briefly and then pauses with the reason. Until now it moved blindly, even into a running print.',
      'Printloom now remembers what is on the build plate. If, according to Printloom, a plate is still there (for example after a skipped or failed job), the farm does not put a second one on top but pauses: remove the plate, then resume. Likewise if the gripper still holds a plate before picking one up.',
      'The farm no longer starts while the printer is printing.',
      '“CONNECTION LOST” NOW PAUSES. It used to mean “skip job”: the next job then moved into the print that simply kept running on the printer. This also applies if you saved “skip” earlier; the option is gone.',
      'A failed print is only retried while nothing has been printed yet, and the default number of retries is now 0. Until now the second attempt printed onto the remains of the first.',
      'When the farm skips a print (minimum print time, stall), it now also cancels it on the printer. Until now it kept printing.',
      'If a move hangs and you resume after the pause, the job starts over (before the print started) or ends as an error (after). Until now it stayed “running” forever.',
      'The snapshot at the end of a print has a fixed time limit and takes a single image. A camera that delivers an endless stream or does not answer used to stop the farm.',
      'FIXED (from v1.1.44): the Printer tab and the library kept polling the stress test status for as long as they were open.',
      'If the emergency stop comes while a print file is uploading, the print no longer starts afterwards. Commands the printer does not confirm are withdrawn; until now they still arrived after reconnecting (for example a “start print” already reported as failed).',
      'Farm and stress test do not start while the arm is still doing a manual move. The emergency stop now locks the devices immediately, even if Klipper does not answer.',
      'Loading/unloading filament works again while the farm is paused, and a second printer that the farm does not use stays usable while the farm runs.',
    ],
  },
  {
    version: '1.1.44',
    de: [
      'NUR EINER BEWEGT DEN ARM: Solange die Auto Farm oder der Stresstest läuft, sind Joggen, G-code, Referenzfahrt und die Testfahrten im Drucker-Tab gesperrt; oben steht, warum. Bisher konnte ein Klick im Drucker-Tab den Arm mitten in eine Bewegung der Farm schicken. Pausierst du die Farm, darfst du den Arm von Hand fahren; die Farm fährt danach zuerst eine Referenzfahrt.',
      'DRUCKER-BEFEHLE NUR BEI FREIEM DRUCKER: Bett fahren, Kalibrierung, Filament laden/entladen und Direktdruck gehen nur ohne Notaus, ohne laufende Farm (auch keine pausierte, da kann der Arm noch im Bauraum stehen) und wenn der Drucker gerade frisch „frei“ gemeldet hat. Bisher reichte ein alter oder leerer Zwischenstand, und eine Kalibrierung ließ sich auch ohne Verbindung zum Drucker auslösen. Filament wechseln in der Druckpause geht weiter.',
      'DIREKTDRUCK MIT RÜCKFRAGE: „Drucken“ in der Bibliothek fragt jetzt, ob das Druckbett leer ist, und ist bei laufender Farm gesperrt.',
      'Ein Befehl an den Drucker gilt erst als gesendet, wenn die Verbindung ihn bestätigt. Bisher meldete Printloom „gesendet“, auch wenn der Drucker nach 5 Sekunden nichts bekommen hatte.',
    ],
    en: [
      'ONLY ONE THING MOVES THE ARM: while the Auto Farm or the stress test is running, jogging, G-code, homing and the test moves in the Printer tab are locked, with the reason shown at the top. Until now a click in the Printer tab could send the arm into the middle of a farm move. If you pause the farm you may move the arm by hand; the farm then homes first.',
      'PRINTER COMMANDS ONLY WHEN THE PRINTER IS FREE: moving the bed, calibration, loading/unloading filament and direct printing only work without an emergency stop, without a running farm (not even a paused one, the arm may still be inside) and when the printer has just reported “free”. Until now an old or empty cached state was enough, and a calibration could be started without a connection to the printer. Changing filament during a print pause still works.',
      'DIRECT PRINT ASKS FIRST: “Print” in the library now asks whether the build plate is empty, and is locked while the farm is running.',
      'A command to the printer only counts as sent once the connection confirms it. Until now Printloom said “sent” even if the printer had received nothing after 5 seconds.',
    ],
  },
  {
    version: '1.1.43',
    de: [
      'NOTAUS AUF JEDER SEITE: Der rote Notaus-Knopf steht jetzt oben in der Kopfzeile, auch auf dem Handy und in der mobilen Rack-Ansicht. Bisher gab es ihn nur in der Steuerung. Solange ein Notaus aktiv ist, steht daneben „Fortsetzen“.',
      'NACH DEM NOTAUS FÄHRT NICHTS MEHR, auch kein Aufräumen. Bisher parkte die Farm nach einem Notaus noch den Arm, und der Stresstest schloss die Tür. Jetzt sperrt Printloom die Geräte, bevor irgendein Ablauf aufräumen kann, und jede Bewegung prüft die Sperre. Eine offene Tür bleibt offen; das steht im Log.',
      '„Betrieb fortsetzen“ gibt nur frei, wenn Klipper wirklich neu gestartet ist. Scheitert der Neustart, bleibt alles gesperrt, und Printloom sagt, dass du es noch einmal versuchen sollst. Bisher zeigte die Oberfläche „frei“, während der Arm noch im Notaus-Zustand stand.',
      'Ein Backup einzuspielen hebt einen aktiven Notaus nicht mehr auf.',
      'BESTÄTIGEN PER TASTATUR: Ein gehaltenes Enter bestätigt keine Rückfrage mehr, und in Rückfragen zu gefährlichen Aktionen (Löschen, Fortsetzen nach dem Notaus, Steckdose ausschalten) steht der Fokus auf „Abbrechen“. Enter bestätigt nur noch, wenn der Fokus auf „Bestätigen“ liegt (Tab, dann Enter, oder klicken).',
    ],
    en: [
      'EMERGENCY STOP ON EVERY PAGE: the red emergency stop button now sits in the header, also on phones and in the mobile rack view. Until now it was only on the Control page. While an emergency stop is active, “Resume” appears next to it.',
      'AFTER AN EMERGENCY STOP NOTHING MOVES, not even clean-up. Until now the farm still parked the arm after an emergency stop, and the stress test closed the door. Printloom now locks the devices before any process can clean up, and every move checks the lock. An open door stays open; the log says so.',
      '“Resume operation” only releases once Klipper has really restarted. If the restart fails, everything stays locked and Printloom asks you to try again. Until now the UI showed “released” while the arm was still in Klipper’s emergency state.',
      'Restoring a backup no longer lifts an active emergency stop.',
      'CONFIRMING WITH THE KEYBOARD: a held Enter no longer confirms a dialog, and in dialogs for dangerous actions (delete, resume after an emergency stop, switching the smart plug off) the focus starts on “Cancel”. Enter only confirms when the focus is on “Confirm” (Tab, then Enter, or click).',
    ],
  },
  {
    version: '1.1.42',
    de: [
      'WICHTIG, VOR DEM UPDATE: Wer Printloom über einen Namen mit Punkt per http öffnet (z. B. http://farm.example.de, ohne https), oder Home Assistant und Skripte so auf Printloom zeigen lässt, trägt diesen Namen vorher in PRINTLOOM_ALLOWED_HOSTS ein (docker-compose.yml, unter environment). Sonst zeigt Printloom nur eine Seite „Adresse nicht freigegeben“. Über die IP-Adresse, über Heimnetz-Namen (.local, .lan, fritz.box, Name ohne Punkt) und über https hinter authentik geht alles wie bisher.',
      'SICHERHEIT: Fremde Webseiten können Printloom jetzt auch über http nicht mehr steuern. v1.1.39 sperrte sie nur über https, denn über http://<IP> schickt der Browser den Kopf nicht, an dem Printloom sie erkannte. Jetzt prüft Printloom zusätzlich, woher eine Anfrage kommt und unter welcher Adresse sie ankommt. Damit ist auch DNS-Rebinding gesperrt: Dabei leitet eine fremde Seite ihren eigenen Namen auf die Farm um und darf dann im Browser alles lesen und schreiben.',
      'SICHERHEIT: Das Update der Windows-App lädt nur noch den Installer aus dem Printloom-Release auf GitHub. Bisher ließ sich die Download-Adresse von außen vorgeben, und Printloom hätte jede Datei gestartet.',
      'Printloom lässt sich nicht mehr unsichtbar in fremde Seiten einbetten. Wer Printloom in Home Assistant als iframe zeigt, trägt dessen Adresse in PRINTLOOM_FRAME_ANCESTORS ein.',
      'Das Kammerlicht schaltet jetzt die Live-Ansicht ein, wenn du sie öffnest (Auto Farm, Steuerung). Bisher tat das jedes Kamerabild nebenbei. Die Farm-Schnappschüsse schalten es weiter selbst. Ist die Kamera für einen Drucker ausgeschaltet, liefert Printloom auch kein Live-Bild mehr.',
      'Update-Prüfung auf Knopfdruck, Neuladen der Online-Hinweise und Netzwerksuche lassen sich nicht mehr von fremden Seiten auslösen, und die Netzwerksuche sucht nur noch in privaten Netzen.',
      'OrcaSlicer-Plugin 1.0.2: weist sich bei Printloom als Programm aus und funktioniert so auch hinter authentik mit Domain-Namen. Bitte unter System → OrcaSlicer-Plugin neu herunterladen und in Orca darüber installieren.',
      'Windows-App: Gab es auf dem PC zufällig einen Ordner C:\\app, hielt sich die App für Docker (Daten am falschen Ort, falscher Update-Weg). Behoben.',
    ],
    en: [
      'IMPORTANT, BEFORE UPDATING: if you open Printloom by a name with a dot over plain http (e.g. http://farm.example.com, no https), or point Home Assistant and scripts at it that way, add that name to PRINTLOOM_ALLOWED_HOSTS first (docker-compose.yml, under environment). Otherwise Printloom only shows an “Address not allowed” page. By IP address, by home-network names (.local, .lan, fritz.box, names without a dot) and over https behind authentik everything works as before.',
      'SECURITY: other websites can no longer control Printloom over http either. v1.1.39 only blocked them over https, because over http://<IP> the browser does not send the header Printloom used to recognise them. Printloom now also checks where a request comes from and which address it was sent to. This also blocks DNS rebinding, where a foreign page points its own name at your farm and may then read and write everything in the browser.',
      'SECURITY: updating the Windows app only downloads the installer from Printloom’s GitHub release. Until now the download address could be set from outside, and Printloom would have started any file.',
      'Printloom can no longer be embedded invisibly in other websites. If you show Printloom in Home Assistant as an iframe, add its address to PRINTLOOM_FRAME_ANCESTORS.',
      'The chamber light is now switched on by the live view when you open it (Auto Farm, Control). Until now every camera frame did it on the side. Farm snapshots still switch it on themselves. If the camera is turned off for a printer, Printloom no longer serves a live image either.',
      'The on-demand update check, reloading online notices and the network search can no longer be triggered by other websites, and the network search only scans private networks.',
      'OrcaSlicer plugin 1.0.2: identifies itself to Printloom as a program, so it also works behind authentik with a domain name. Please download it again under System → OrcaSlicer plugin and install it over the old one in Orca.',
      'Windows app: if the PC happened to have a folder C:\\app, the app thought it was running in Docker (data in the wrong place, wrong update path). Fixed.',
    ],
  },
  {
    version: '1.1.41',
    de: [
      'BEHOBEN: Im OrcaSlicer-Plugin scheiterten Farm-Check und Senden mit „audit permission required“. OrcaSlicer 2.5 prüft auch die Hintergrund-Abläufe eines Plugins und lehnt dort einen Zugriff ab, statt zu fragen. Das Plugin (jetzt 1.0.1) bittet deshalb beim Laden in EINER Frage um alles, was es braucht: eigene Abläufe, Lesen in Orcas Arbeitsordner (dort liegt der geslicte G-code) und Zugriff auf deinen Printloom — nur auf diesen Host.',
      'Wer eine neue Printloom-Adresse im Tab „Printloom“ speichert, bekommt Orcas Frage nach dem Netzwerkzugriff jetzt sofort.',
      'So aktualisierst du: unter System → OrcaSlicer-Plugin neu herunterladen, in Orca über „Lokales Plugin installieren“ darüber installieren und die Frage beim Laden mit Ja beantworten.',
    ],
    en: [
      'FIXED: in the OrcaSlicer plugin, farm check and sending failed with “audit permission required”. OrcaSlicer 2.5 also checks a plugin’s background work and refuses access there instead of asking. The plugin (now 1.0.1) therefore asks for everything it needs in ONE question when it loads: its own background work, reading Orca’s working folder (where the sliced G-code is) and access to your Printloom — to that host only.',
      'Saving a new Printloom address in the “Printloom” tab now brings up Orca’s network question right away.',
      'To update: download the plugin again under System → OrcaSlicer plugin, install it over the old one in Orca via “Install local plugin” and answer the question with Yes when it loads.',
    ],
  },
  {
    version: '1.1.40',
    de: [
      'NEU: OrcaSlicer-Plugin (für OrcaSlicer ab 2.5). Herunterladen unter System → OrcaSlicer-Plugin, in Orca über Plugins → „Lokales Plugin installieren“. Im neuen Tab „Printloom“ trägst du einmal die Adresse von Printloom ein (hinter authentik mit Benutzer und App-Passwort).',
      'FARM-CHECK NACH DEM SLICEN: Direkt nach jedem Slicen sagt Orca im 3D-Bild, ob der Arm am Bett anstößt (über 30 mm im 10-mm-Randstreifen), ob das Teil ins Regal passt und wie viele Fächer es belegt, und ob die Spule im AMS reicht — gerechnet von Printloom mit denselben Regeln wie die Farm. Bisher sah man die Kollision erst am „!“ in der Bibliothek.',
      'SENDEN AUS ORCA: Mit dem Drucker-Agenten „Printloom“ landet ein Druck mit Orcas eigenem „Senden“ oder „Drucken“ in Bibliothek und Warteschlange — ohne Export und Hochladen im Browser. Solange der Drucker druckt, sperrt Orca „Drucken“; „Senden“ geht immer. Welches AMS-Fach gedruckt wird, entscheidet die Farm wie bisher erst beim Druckstart. Dafür in Orca „Drucker-Agenten anstelle von Druck-Hosts verwenden“ einschalten (Einstellungen → Entwickler → Experimentelle Funktionen) und im Drucker-Profil „Printloom“ als Drucker-Agent wählen.',
      'Orcas Geräte-Tab zeigt Druckerzustand und AMS-Belegung über Printloom — ohne zweite Verbindung zum Drucker. Befehle, die Hardware bewegen, gehen aus Orca bewusst nicht; dafür bleibt Printloom.',
      'Der Tab „Printloom“ in Orca zeigt Farm, Warteschlange, Regal, Drucker und AMS auf einen Blick, dazu den letzten Farm-Check.',
      'Hinweis: Orcas Plugin-Schnittstelle ist neu und der Drucker-Agent dort noch als experimentell markiert. Wenn etwas hakt, steht die Ursache in Orcas Python-Log (im Orca-Datenordner unter log/python_….log).',
    ],
    en: [
      'NEW: OrcaSlicer plugin (for OrcaSlicer 2.5 and later). Download it under System → OrcaSlicer plugin and install it in Orca via Plugins → “Install local plugin”. Enter Printloom’s address once in the new “Printloom” tab (behind authentik with user and app password).',
      'FARM CHECK AFTER SLICING: right after every slice Orca shows in the 3D view whether the arm would hit the print (above 30 mm in the 10 mm edge strip), whether the part fits the rack and how many slots it takes, and whether the AMS spool suffices — computed by Printloom with the same rules as the farm. Until now the collision only showed up as the “!” in the library.',
      'SEND FROM ORCA: with the “Printloom” printer agent, Orca’s own “Send” or “Print” puts a print into the library and the queue — no export and browser upload. While the printer is printing, Orca blocks “Print”; “Send” always works. Which AMS slot is used is still decided by the farm when the print starts. Turn on “Use printer agents instead of print hosts” in Orca (Preferences → Developer → Experimental Features) and pick “Printloom” as printer agent in the printer profile.',
      'Orca’s Device tab shows printer state and AMS through Printloom — without a second connection to the printer. Commands that move hardware deliberately do not work from Orca; Printloom stays in charge of that.',
      'The “Printloom” tab in Orca shows farm, queue, rack, printer and AMS at a glance, plus the last farm check.',
      'Note: Orca’s plugin interface is new and its printer agent is still marked experimental. If something goes wrong, the cause is in Orca’s Python log (Orca data folder, log/python_….log).',
    ],
  },
  {
    version: '1.1.39',
    de: [
      'BACKUP OHNE ZUGANGSDATEN. Ein Backup enthält jetzt standardmäßig weder den Drucker-Access-Code noch Home-Assistant-Token, Steckdosen-Passwort oder Kamera-Adressen mit Passwort. Bisher stand das alles im Klartext in jeder Backup-Datei — auch in der, die man vor einem Update „nur zur Sicherheit" zieht. Beim Einspielen bleiben die vorhandenen Zugangsdaten erhalten.',
      'Für einen Umzug auf ein neues Gerät gibt es unter System → Backup den Haken „Zugangsdaten mitsichern". Mit einem Passwort (mind. 8 Zeichen) werden sie verschlüsselt; beim Einspielen fragt Printloom danach. Ohne Passwort lässt sich so ein Backup trotzdem einspielen, nur ohne Zugangsdaten. Alte Backups funktionieren weiter.',
      'Fremde Webseiten können in Printloom nichts mehr auslösen. Bisher hätte eine Seite, die man im selben Browser öffnet, unbemerkt ein Update samt Neustart starten, ein Backup einspielen oder den Arm bewegen können. Home Assistant, Skripte und curl sind davon nicht betroffen.',
      'UPDATE-ANZEIGE: Auch im Beta-Kanal steht jetzt „v1.1.x verfügbar" statt einer langen Prüfsumme. Ist auf GitHub schon eine neuere Version da, das Image aber noch im Bau, sagt Printloom „wird gerade gebaut" statt „aktuell". Das gilt ab dem nächsten Image; ältere Images zeigen weiter die Prüfsumme.',
      'Watchtower wird nicht mehr unterstützt. Das Update aus der Oberfläche läuft über den Docker-Socket. Ohne Socket nennt Printloom den Befehl für die Kommandozeile. Wer noch die alte docker-compose.prod.yml mit Watchtower nutzt: auf die neue docker-compose.yml wechseln (Daten-Ordner bleiben gleich).',
      'Aufgeräumt: veraltete Anleitungen und Skripte aus der Anfangszeit sind raus, docker-compose.yml ist jetzt die einfache Variante mit fertigem Image, README, Entwickler-Leitfaden und Roadmap sind auf dem Stand.',
    ],
    en: [
      'BACKUP WITHOUT CREDENTIALS. A backup now leaves out the printer access code, Home Assistant token, smart plug password and camera addresses with a password by default. Until now all of this was in plain text in every backup file — including the one you take "just to be safe" before an update. Restoring keeps the existing credentials.',
      'For moving to a new device, System → Backup has a new "Include credentials" checkbox. With a password (at least 8 characters) they are encrypted, and Printloom asks for it when restoring. Such a backup can still be restored without the password, just without the credentials. Old backups keep working.',
      'Other websites can no longer trigger anything in Printloom. Until now a page opened in the same browser could silently start an update with restart, restore a backup or move the arm. Home Assistant, scripts and curl are not affected.',
      'UPDATE DISPLAY: the beta channel now also shows "v1.1.x available" instead of a long checksum. If GitHub already has a newer version while the image is still building, Printloom says "being built" instead of "up to date". This applies from the next image on; older images still show the checksum.',
      'Watchtower is no longer supported. Updating from the UI uses the Docker socket. Without the socket Printloom shows the command line to run. If you still use the old docker-compose.prod.yml with Watchtower: switch to the new docker-compose.yml (data folders stay the same).',
      'Cleaned up: outdated guides and scripts from the early days are gone, docker-compose.yml is now the simple variant with the prebuilt image, and the README, developer guide and roadmap are up to date.',
    ],
  },
  {
    version: '1.1.38',
    de: [
      'DARSTELLUNG FOLGT JETZT DEM SYSTEM. Wer nie selbst Hell oder Dunkel gewählt hat, bekommt das Farbschema des Betriebssystems — auch, wenn es abends umschaltet. Eine Wahl oben rechts oder unter System → Darstellung gilt weiter und wird gemerkt. Wer bis v1.1.35 ein dunkles Thema hatte, bleibt dunkel.',
      'BEHOBEN: v1.1.36 hat beim ersten Laden „Hell" fest gespeichert, auch ohne dass jemand etwas gewählt hatte. Dadurch wäre der neue Standard bei niemandem angekommen. Gespeichert wird jetzt nur noch eine ausdrückliche Wahl. Wer in v1.1.36 bewusst „Hell" eingestellt hatte, muss das einmal neu wählen.',
      'Die Tests schreiben nicht mehr in den echten Datenordner. Bisher legten sie beim Testlauf im Entwicklungs-Checkout printloom.db und farm_log.txt an, und im Farm-Log standen danach erfundene Notaus- und Stresstest-Zeilen. Ein eigener Test hält fest, dass das so bleibt.',
      'Der Hinweis beim Backup nennt jetzt, was wirklich drinsteht: Drucker-Access-Code, Home-Assistant-Token und Zugang zur Smart-Steckdose. Telegram gibt es seit v1.1.35 nicht mehr.',
    ],
    en: [
      'APPEARANCE NOW FOLLOWS THE SYSTEM. Anyone who never picked Light or Dark gets the operating system\'s colour scheme — even when it switches in the evening. A choice at the top right or under System → Appearance still applies and is remembered. Anyone who had a dark theme up to v1.1.35 stays dark.',
      'FIXED: v1.1.36 stored "Light" on the first load even when nobody had chosen anything, so the new default would never have reached anyone. Only an explicit choice is stored now. If you deliberately set "Light" in v1.1.36, pick it once more.',
      'The tests no longer write into the real data folder. Until now a test run in the development checkout created printloom.db and farm_log.txt there, and the farm log then contained made-up emergency-stop and stress-test lines. A dedicated test keeps it that way.',
      'The backup notice now names what is actually inside: printer access code, Home Assistant token and smart plug login. Telegram has been gone since v1.1.35.',
    ],
  },
  {
    version: '1.1.37',
    de: [
      'BEHOBEN: Der Stresstest mit „Drucker einbeziehen" brach beim Start mit „Request failed with status code 500" ab — sobald die Auto-Farm seit dem Start des Servers einmal gelaufen war. Printloom suchte das Gerät zum Drucker-Block an der falschen Stelle (es bekam nur die Kennung des Blocks, nicht den Block). Jetzt wird das Gerät aus genau dem Block genommen, dessen Positionen der Test fährt. Zwei neue Tests prüfen das mit der echten Form der Daten — der alte Test hatte sie nachgestellt und den Fehler deshalb nicht gesehen.',
    ],
    en: [
      'FIXED: the stress test with "Include printer" failed on start with "Request failed with status code 500" — as soon as the auto farm had run once since the server started. Printloom looked up the printer block\'s device in the wrong place (it only received the block\'s id, not the block). The device now comes from exactly the block whose positions the test drives. Two new tests check this with the real data shape — the old test had faked it and therefore missed the bug.',
    ],
  },
  {
    version: '1.1.36',
    de: [
      'NEUES AUSSEHEN, gestaltet wie die Prüfplanung: ruhige graue Seite, weiße Blöcke mit feiner Linie, EIN Akzent in Marineblau und gedeckte Statusfarben (Rot, Gelb, Grün). Kleine Radien, kaum Schatten, Segoe UI — weniger Effekt, mehr Lesbarkeit. Die Funktionen sind unverändert.',
      'HELL ist jetzt Standard. Dazu Dunkel (ebenfalls im Stil der Prüfplanung) und „System", das dem Betriebssystem folgt — auch, wenn es abends umschaltet. Umschalten oben rechts (Sonne · Mond · halber Kreis) oder unter System → Darstellung. Wer bisher Dunkel, Slate oder Mitternacht gewählt hatte, bleibt im Dunkeln.',
      'NAVIGATION NEU: feste Leiste links mit Gruppen — Alltag oben (Dashboard, Auto Farm, Steuerung, Historie), darunter „Aufträge" und „Einrichtung". Die aktive Seite trägt einen Akzentstrich. Der Knopf oben links klappt die Leiste auf reine Symbole ein; auf dem Handy schiebt sie sich über den Inhalt und schließt nach der Auswahl.',
      'Kopfzeile aufgeräumt: Name und Version links, rechts Steckdose, Drucker- und Klipper-Zustand als ruhige Pillen (farbig nur bei einem Problem), Uhrzeit und der Hell/Dunkel-Umschalter. Jede Seite hat ihre Überschrift jetzt im Inhalt; der Browser-Tab nennt die Seite.',
      'Inhalt nutzt die volle Breite. Knöpfe, die nur als „btn-primary"/„btn-secondary" ohne Grundform geschrieben waren, haben jetzt überall dieselbe Polsterung.',
    ],
    en: [
      'NEW LOOK, styled after the inspection planner: calm grey page, white blocks with a thin line, ONE navy accent and muted status colours (red, yellow, green). Small radii, hardly any shadows, Segoe UI — less effect, more legibility. Functionality is unchanged.',
      'LIGHT is now the default. There is also Dark (in the same style) and "System", which follows the operating system — even when it switches in the evening. Switch at the top right (sun · moon · half circle) or under System → Appearance. Anyone who had chosen Dark, Slate or Midnight stays dark.',
      'NEW NAVIGATION: a fixed sidebar with groups — everyday pages at the top (Dashboard, Auto Farm, Controls, History), below them "Orders" and "Setup". The active page carries an accent bar. The button at the top left collapses the sidebar to icons; on a phone it slides over the content and closes after a choice.',
      'Cleaner header: name and version on the left; on the right the smart plug, printer and Klipper status as quiet pills (coloured only when something is wrong), the clock and the light/dark switch. Every page now has its heading in the content; the browser tab names the page.',
      'Content uses the full width. Buttons written only as "btn-primary"/"btn-secondary" without the base class now get the same padding everywhere.',
    ],
  },
  {
    version: '1.1.35',
    de: [
      'NOTAUS SPERRT JETZT ALLES. Seit 1.1.34 hält der Notaus den Arm wirklich an — danach ließ sich aber noch alles neu starten: Joggen, G-code, Bewegungen aus dem Drucker-Tab, die Farm, der Stresstest, der Direktdruck. Nach M112 scheiterte das zwar an Klipper, aber mit dessen Fehlermeldung; und hatte Klipper den Notaus gar nicht bestätigt (nicht erreichbar), wäre die Bewegung durchgegangen. Jetzt lehnt Printloom selbst ab, bis „Betrieb fortsetzen" gedrückt wurde. Ansehen (Position, Geometrie prüfen) geht weiter.',
      'BEHOBEN: Ein Profil verlor beim Einspielen fast den ganzen Zyklus. Die Liste der erlaubten Schritte war beim Dazukommen von „Printloom-Op", „Auf Z200 warten" und „Auf Abkühlung warten" nicht mitgewachsen — genau diese Schritte fielen ohne Meldung weg, ebenso „im Hintergrund homen". Ablauf, Editor und Profil nutzen jetzt EINE Liste, ein Test hält sie deckungsgleich.',
      'Profile sagen jetzt, ob es ein Magazin gibt (und Fach-Toleranz, Stapel-Anteil, Sollzahl je Magazin). Eingespielt wird mit derselben Logik wie in der Regalverwaltung. Einstellungen aus einem Profil werden zusammengeführt statt alles andere auf die Vorgabe zurückzusetzen. Die „Kalibrierung" in älteren Profilen (Werte alter Geräte-Makros) bewirkte seit dem Drucker-Tab nichts mehr und wird übergangen. Positionen gehören bewusst nicht ins Profil — fremde Werte würden den Arm an die falsche Stelle fahren; sie stehen im Backup.',
      'BACKUP VOLLSTÄNDIG: Projekte, die von Hand festgelegten AMS-Fächer je Datei und das Drucker-Modell der Geräte fehlten bisher — nach einer Wiederherstellung war diese Arbeit weg. Ein Backup aus einem Notaus-Zustand spielt die Geräte außerdem nicht mehr gesperrt ein.',
      'BENACHRICHTIGUNGEN NUR NOCH PER WEB-PUSH. Printloom schickte Meldungen zusätzlich an Telegram, falls dort irgendwann ein Bot eingerichtet worden war — die Einstellung dafür war aber seit langem aus der Oberfläche verschwunden. Gesendet wurde also unsichtbar und ohne Möglichkeit, es abzuschalten. Das widersprach der Regel, dass Printloom nichts ungefragt nach außen schickt.',
      'Sicherheit hinter einer Anmeldung (z. B. authentik): Die Schnittstelle erlaubte Anfragen von JEDER fremden Webseite samt Anmelde-Cookie — eine Seite im selben Browser hätte so das Backup mit allen Zugangsdaten lesen können. Die Freigabe ist weg; die Oberfläche kommt ohnehin vom selben Server. Schnappschüsse werden nur noch unter Namen ausgeliefert, die Printloom selbst vergibt.',
      'Diagnose-Paket: IP-Adressen nur noch bis zum Netz (192.168.1.x), Rechnernamen und Zugangsdaten in URLs fallen weg — auch im Farm-Log. Bisher standen die Adressen vollständig drin.',
      'BEHOBEN: Änderungen am Regal konnten verloren gehen. Regalverwaltung und Farm lasen und schrieben den Regal-Zustand unabhängig voneinander; räumte man ein Fach, während die Farm ein anderes reservierte, überschrieb die zweite Änderung die erste. Jetzt geht beides durch eine gemeinsame Stelle mit Sperre.',
      'Direktdruck und Farm treffen jetzt garantiert dieselben Entscheidungen: Platten-Auswahl, Umpacken von Multi-Plate-Dateien und AMS-Abgleich stehen an EINER Stelle statt zweimal. Das AMS wird nur noch so lange abgefragt wie nötig (vorher fest 3 bis 6 Sekunden).',
      'Aufgeräumt: Die Regal-Auswahl „+ Neues Rack" in der Regalverwaltung ist weg — dort angelegte Regale wirkten nirgends. Entfernt wurden außerdem Schnittstellen ohne Oberfläche (alte Makro-Kalibrierung, Farm-Layout-Bearbeitung, Test-Phase, Makro-Variablen, Telegram); unterm Strich ist der Server gut 1 000 Zeilen kürzer.',
    ],
    en: [
      'EMERGENCY STOP NOW LOCKS EVERYTHING. Since 1.1.34 the emergency stop really halts the arm — but afterwards everything could still be started again: jogging, G-code, printer-tab moves, the farm, the stress test, direct printing. After M112 that failed at Klipper, but with Klipper\'s error; and had Klipper not confirmed the stop at all (unreachable), the move would have gone through. Printloom now refuses on its own until "Resume operation" is pressed. Viewing (position, geometry check) still works.',
      'FIXED: importing a profile lost almost the whole cycle. The list of allowed steps had not grown with "Printloom op", "Wait for Z200" and "Wait for cool-down" — exactly these steps were dropped without notice, as was "home in the background". Executor, editor and profiles now share ONE list, kept in sync by a test.',
      'Profiles now say whether there is a magazine (plus slot tolerance, stacking share, target count per magazine) and are applied with the same logic as the rack manager. Settings from a profile are merged instead of resetting everything else to defaults. The "calibration" in older profiles (old device-macro values) had no effect since the printer tab and is skipped. Positions are deliberately not part of a profile — foreign values would drive the arm to the wrong place; they are in the backup.',
      'COMPLETE BACKUP: projects, the manually assigned AMS slots per file and the printer model of each device were missing — after a restore that work was gone. A backup taken during an emergency stop no longer restores the devices locked.',
      'NOTIFICATIONS VIA WEB PUSH ONLY. Printloom also sent messages to Telegram if a bot had ever been set up there — but the setting had long disappeared from the interface. So messages went out invisibly and could not be switched off. That contradicted the rule that Printloom never sends anything outside without being asked.',
      'Security behind a login (e.g. authentik): the API allowed requests from ANY foreign website including the login cookie — a page in the same browser could have read the backup with all credentials. That permission is gone; the interface is served by the same server anyway. Snapshots are only served under names Printloom assigns itself.',
      'Diagnostics package: IP addresses only down to the network (192.168.1.x); host names and credentials in URLs are removed — in the farm log too. Previously the full addresses were included.',
      'FIXED: rack changes could get lost. The rack manager and the farm read and wrote the rack state independently; clearing a slot while the farm reserved another one let the second change overwrite the first. Both now go through one shared place with a lock.',
      'Direct printing and the farm are now guaranteed to decide the same way: plate selection, repacking of multi-plate files and AMS matching live in ONE place instead of two. The AMS is only polled as long as needed (previously a fixed 3 to 6 seconds).',
      'Cleaned up: the "+ New rack" selector in the rack manager is gone — racks created there had no effect anywhere. Also removed: interfaces without a UI (old macro calibration, farm-layout editing, test phase, macro variables, Telegram); all in all the server is just over 1,000 lines shorter.',
    ],
  },
  {
    version: '1.1.34',
    de: [
      'NOTAUS HÄLT JETZT WIRKLICH AN. Bisher setzte der Knopf nur ein Flag in der Datenbank, das ausschließlich der manuelle Makro-Knopf beachtete: Farm, Stresstest, Joggen und Einlernen fuhren weiter — und die nächste Farm-Bewegung fuhr sogar erst eine Referenzfahrt und machte dann weiter. Jetzt: zuerst Klipper-Notaus (M112, Motoren sofort aus), dann werden alle Abläufe in Printloom angehalten und die Drucker PAUSIERT (nicht abgebrochen — eine Pause lässt sich fortsetzen). Der Notaus fragt nicht mehr „Sind Sie sicher?" — die Sekunde ist genau die, um die es geht.',
      'Konnte der Arm nicht angehalten werden (Klipper antwortet nicht), steht das jetzt groß und bleibend auf der Seite, mit der Aufforderung, den Strom zu trennen. Vorher hieß es in jedem Fall „Notaus aktiviert". „Betrieb fortsetzen" startet Klipper neu (nach M112 nötig), fragt nach, ob der Arbeitsbereich frei ist, und startet die Farm NICHT von selbst. Der Notaus-Zustand übersteht das Neuladen der Seite.',
      'EINSTELLUNGEN WIRKEN WÄHREND DES DRUCKS. Vorher war fast alles eingefroren: Sequenzen für den GANZEN Lauf (erst nach Stopp und Neustart der Farm), Positionen aus dem Drucker-Tab für den ganzen Job, Fehlerstrategie und Watchdog bis zum nächsten Job, „AMS verwenden", Abfragetakt und Mindestdruckzeit bis zum Neustart.',
      'Jetzt: Einstellungen und Positionen werden vor JEDEM Schritt frisch gelesen, die Druck-Warteschleife zieht Takt, Mindestdruckzeit und beide Watchdog-Werte in jedem Abfragezyklus nach. Eine während des Drucks geänderte Zyklus-Sequenz gilt ab dem Druckende DIESES Jobs — wer also „Auf Abkühlung warten" vor das Auswerfen setzt, während gedruckt wird, bekommt es schon für diesen Druck. Ersetzt wird dabei nur, was hinter „Auf Druckende warten" steht; was schon gelaufen ist, wird nie nachträglich ausgetauscht.',
      'BEHOBEN: Nach einem fehlgeschlagenen Druck lief der neue Versuch immer MIT AMS — auch wenn „AMS verwenden" aus war. Und die Bergung einer fehlgeschlagenen Platte nutzt jetzt ebenfalls die aktuell gespeicherte Sequenz.',
      'BEHOBEN: Zwei Stellen, die erst beim Ausführen abgestürzt wären — in der Fehlerbehandlung des Notaus fehlte der Logger (statt einer Warnung kam ein Absturz mit Fehler 500), und die Regal-Liste einer Neuinstallation griff auf zwei Werte zu, die es nicht mehr gab („Regal anlegen" scheiterte dadurch immer). Beide hätte eine Prüfung auf undefinierte Namen gefunden; die läuft jetzt in jedem Testlauf mit.',
      'Ein Docker-Image wird nur noch gebaut, wenn die Tests grün sind. Bei 1.1.26 war das nicht so: Tests rot, Image trotzdem gebaut und zum Update angeboten.',
    ],
    en: [
      'EMERGENCY STOP NOW ACTUALLY STOPS. Until now the button only set a flag in the database that only the manual macro button respected: the farm, stress test, jogging and teach-in kept moving — and the next farm move even ran a homing pass first and then carried on. Now: Klipper emergency stop first (M112, motors off immediately), then every Printloom routine is halted and the printers are PAUSED (not cancelled — a pause can be resumed). The emergency stop no longer asks "Are you sure?" — that second is exactly the one that matters.',
      'If the arm could not be stopped (Klipper not responding), that now stays on the page in large print, telling you to cut power. Previously it said "emergency stop activated" in every case. "Resume operation" restarts Klipper (required after M112), asks whether the work area is clear, and does NOT start the farm by itself. The emergency-stop state survives a page reload.',
      'SETTINGS TAKE EFFECT DURING A PRINT. Previously almost everything was frozen: sequences for the WHOLE run (only after stopping and restarting the farm), printer-tab positions for the whole job, error strategy and watchdog until the next job, "use AMS", poll interval and minimum print time until a restart.',
      'Now settings and positions are re-read before EVERY step, and the print wait loop picks up poll interval, minimum print time and both watchdog values on every poll. A cycle sequence changed during a print applies from the end of THIS print — so adding "Wait for cool-down" before the ejection while printing already applies to this print. Only what comes after "Wait for print end" is replaced; anything that already ran is never swapped retroactively.',
      'FIXED: after a failed print, the retry always ran WITH the AMS — even with "use AMS" switched off. Recovering a failed plate now also uses the currently saved sequence.',
      'FIXED: two spots that would only have crashed when executed — the emergency stop error handling was missing its logger (a crash with error 500 instead of a warning), and the rack list of a fresh install referenced two values that no longer existed ("create rack" therefore always failed). A check for undefined names would have caught both; it now runs in every test run.',
      'A Docker image is only built when the tests are green. In 1.1.26 that was not the case: tests red, image built anyway and offered as an update.',
    ],
  },
  {
    version: '1.1.33',
    de: [
      'UMGEZOGEN: Das Abkühlen vor dem Auswerfen ist jetzt ein Schritt im Sequenz-Editor („❄ Auf Abkühlung warten") statt einer Einstellung auf einer anderen Seite. Damit steht es dort, wo der Ablauf ohnehin gebaut wird — sichtbar, verschiebbar und abschaltbar wie jeder andere Schritt. Zieltemperatur und Zeitlimit stehen am Schritt selbst.',
      'Als unsichtbare Automatik hätte niemand verstanden, warum die Farm nach dem Druck erst einmal nichts tut. Im Verlauf und im Fortschritt steht jetzt „Abkühlen — Bett 47 °C / Ziel 30 °C".',
      'Der Schritt ist Teil der Standard-Zyklus-Sequenz (vor dem Auswerfen). Bestehende Sequenzen bleiben unangetastet — ein neuer Standard-Schritt erreicht sie nicht von allein. Deshalb weist der Editor darauf hin, wenn der Magnet-Greifer verbaut ist und vor dem Auswerfen nicht abgekühlt wird.',
      'Beim Klemm-Greifer ist der Schritt überflüssig (er hält die Platte mechanisch) — dort einfach deaktivieren oder löschen. Der Hinweis erscheint nur mit dem Magnet-Greifer.',
      'Als Vorpositionierung (⏱) ist der Schritt gesperrt: eine Minute vor Druckende ist das Bett heiß, er würde die ganze Vorbereitung blockieren. Ein leeres Feld gilt als Vorgabe (30 °C / 30 min), nicht als 0 — 0 °C wäre ein Ziel, das nie kommt.',
    ],
    en: [
      'MOVED: cooling down before ejection is now a step in the sequence editor ("❄ Wait for cool-down") instead of a setting on another page. It now sits where the sequence is built anyway — visible, movable and switchable like any other step. Target temperature and time limit live on the step itself.',
      'As invisible automation nobody would have understood why the farm does nothing after a print finishes. The log and the progress line now show "cooling — bed 47 °C / target 30 °C".',
      'The step is part of the default cycle sequence (before the ejection). Existing sequences are left untouched — a new default step does not reach them on its own. That is why the editor points it out when the magnet gripper is installed and there is no cooling before the ejection.',
      'For the clamp gripper the step is unnecessary (it holds the plate mechanically) — just disable or delete it there. The hint only appears with the magnet gripper.',
      'The step cannot be used as a pre-positioning step (⏱): one minute before the print ends the bed is hot, and it would block the whole preparation. An empty field counts as the default (30 °C / 30 min), not as 0 — 0 °C would be a target that never arrives.',
    ],
  },
  {
    version: '1.1.32',
    de: [
      'NEU: „Vor dem Auswerfen abkühlen lassen" (Einstellungen → Magnet-Greifer). Die Farm wartet mit dem Griff, bis die Druckplatte unter einer Zieltemperatur liegt — Standard 30 °C. Die Magnete halten eine warme Platte nicht: der Arm führe los, die Platte bliebe im Drucker liegen, und er käme leer zurück, ohne dass es auffällt — er kann nicht fühlen, ob etwas am Greifer hängt.',
      'Standardmäßig AN, aber nur beim Magnet-Greifer. Der Klemm-Greifer hält die Platte mechanisch; ihn warten zu lassen wäre bei jedem Zyklus verschenkte Zeit. Der Schalter ist deshalb auch nur sichtbar, wenn der Magnet verbaut ist.',
      'Zieltemperatur und Zeitlimit sind einstellbar (Standard 30 °C / 30 min). Läuft das Zeitlimit ab, wird TROTZDEM ausgeworfen und im Verlauf steht, mit welcher Temperatur — ein Zyklus, der ewig steht, wäre schlimmer. Lässt sich die Temperatur gar nicht lesen, wird ohne Warten ausgeworfen, statt den Lauf an einem Lesefehler anzuhalten. „Stopp" bricht das Warten sofort ab.',
      'Der Halt sitzt an beiden Auswurf-Wegen — ob die Sequenz ein Geräte-Macro oder Printloom-G-code fährt, ändert nichts daran, dass der Magnet eine warme Platte nicht hält.',
    ],
    en: [
      'NEW: "Let it cool down before ejecting" (settings → magnet gripper). The farm holds off the grab until the build plate is below a target temperature — 30 °C by default. The magnets do not hold a warm plate: the arm would set off, the plate would stay in the printer, and it would come back empty without anyone noticing — it cannot feel whether something is on the gripper.',
      'On by default, but only for the magnet gripper. The clamp gripper holds the plate mechanically; making it wait would waste time on every cycle. The switch is therefore only visible when the magnet is installed.',
      'Target temperature and time limit are adjustable (30 °C / 30 min by default). If the time limit runs out it ejects ANYWAY and the log says at what temperature — a cycle stuck forever would be worse. If the temperature cannot be read at all, it ejects without waiting rather than halting the run on a read error. "Stop" aborts the wait immediately.',
      'The hold sits on both ejection paths — whether the sequence runs a device macro or Printloom G-code makes no difference to the magnet not holding a warm plate.',
    ],
  },
  {
    version: '1.1.31',
    de: [
      'BEHOBEN: „Aus Magazin holen" fuhr mit dem Magnet-Greifer über die Z-Achsgrenze (365 statt höchstens 364 mm) — Klipper hätte die Bewegung mitten im Ablauf abgebrochen. Der Magnet holte die Platte aus dem Magazin mit derselben Bewegung wie aus einem Lagerfach, samt vollem Hub von 15 mm. Über dem obersten Fach ist dafür kein Platz.',
      'Der Magazin-Griff ist jetzt eine eigene, gemessene Bewegung: X, Y und Z fahren in EINEM Zug (oben ist nichts zu umfahren), und angehoben wird nur um 5 mm. Beide Werte stehen im Drucker-Tab und lassen sich nachjustieren.',
      'MAGAZIN-HÖHE IST JETZT FEST: Beim Magnet-Greifer wird die Greif-Höhe nicht mehr pro Platte im Stapel abgesenkt. Der Magnet schiebt sich unter die Platte und zieht sie beim Anheben an sich — wie tief der Stapel durchhängt, ändert daran nichts. Vorher wanderte die Höhe mit jeder entnommenen Platte, und die eingemessene Höhe stimmte nur bei genau einem Füllstand. Beim Original-Greifer bleibt die Absenkung: dort hängt der Stapel wirklich durch.',
      'EINLAGERN SCHNELLER: Beim Magnet-Greifer fahren X und Z jetzt gleichzeitig statt nacheinander. Der Arm stellt sich schon während der Fahrt quer durch die Anlage auf Fachhöhe; vorher stand er erst am Ziel und hob dann an. Das Original machte das ohnehin schon so — der Magnet war der Ausreißer.',
    ],
    en: [
      'FIXED: "take from magazine" drove past the Z axis limit with the magnet gripper (365 instead of at most 364 mm) — Klipper would have aborted the motion mid-sequence. The magnet took the plate out of the magazine with the same motion as out of a storage slot, full 15 mm lift included. There is no room for that above the topmost slot.',
      'The magazine grab is now its own measured motion: X, Y and Z move in ONE go (there is nothing to work around up there), and the lift is only 5 mm. Both values live in the printer tab and can be adjusted.',
      'MAGAZINE HEIGHT IS NOW FIXED: with the magnet gripper the grab height is no longer lowered per plate in the stack. The magnet slides under the plate and pulls it up against itself — how far the stack sags makes no difference. Previously the height moved with every plate taken out, and the measured height was only correct at exactly one fill level. For the original gripper the lowering stays: there the stack really does sag.',
      'STORING IS FASTER: with the magnet gripper X and Z now move at the same time instead of one after the other. The arm reaches slot height while still travelling across the setup; previously it arrived first and lifted afterwards. The original gripper always did it this way — the magnet was the odd one out.',
    ],
  },
  {
    version: '1.1.30',
    de: [
      'BEHOBEN: Haken (Kontrollkästchen) sahen aus wie bildschirmbreite Eingabefelder und quetschten den Text daneben zu einer Spalte aus Einzelwörtern — am deutlichsten beim neuen „Drucker einbeziehen" im Stresstest. Ursache war eine globale Regel, die JEDES <input> wie ein Textfeld behandelte, also auch Haken.',
      'Behoben an der Quelle statt an der einen Stelle: Haken und Radioknöpfe sind jetzt von der Textfeld-Regel ausgenommen und haben eine eigene, kleine Größe. Das betraf vier weitere Haken in der App (Sequenz-Editor, Drucker-Kalibrierung, Verbindungs-Einstellungen), die genauso falsch aussahen; zwei Stellen hatten sich das früher einzeln zurechtgebogen — dieser Notbehelf ist jetzt überflüssig.',
      'Ein Test hält die Ausnahme fest. Er wurde gegengeprüft: mit der alten Regel schlägt er fehl.',
    ],
    en: [
      'FIXED: checkboxes looked like full-width text fields and squeezed the text beside them into a column of single words — most visibly on the new "Include the printer" option in the stress test. The cause was a global rule that treated EVERY <input> as a text field, checkboxes included.',
      'Fixed at the source rather than at the one spot: checkboxes and radio buttons are now excluded from the text-field rule and have their own small size. This affected four more checkboxes in the app (sequence editor, printer calibration, connection settings) that looked equally wrong; two places had patched around it individually — that workaround is now obsolete.',
      'A test pins the exception down. It was counter-checked: with the old rule it fails.',
    ],
  },
  {
    version: '1.1.29',
    de: [
      'STRESSTEST MIT DRUCKER (Option): Ein Haken im Stresstest schickt jede Platte unterwegs über den Drucker — auflegen, wieder herunternehmen, dann erst ins Fach. Damit hängen Anfahrt, Bett-Höhe, Auswerfen und Einlegen mit im Dauerlauf; der reine Regal-Lauf lässt genau das aus.',
      'Der Haken ist bewusst AUS als Vorgabe: der Umweg fährt das Bett auf Z200 und öffnet die Tür — nichts davon soll passieren, weil jemand nur den Regal-Lauf starten wollte. Die Zeitschätzung rechnet den Umweg mit, sobald der Haken sitzt.',
      'Reihenfolge im Lauf: erst das Bett auf Z200 (Homing-Datei), dann die Tür, dann erst der Arm ins Gehäuse. Homing und Tür laufen genau EINMAL, nicht pro Platte — auf und zu bei jeder Platte wäre nur Verschleiß. Die Tür geht am Ende wieder zu, auch nach einem Abbruch; eine nie geöffnete Tür wird nicht zugefahren.',
      'MAGNET-GREIFER: Nach dem Einlegen zieht der Arm jetzt aus dem Drucker heraus (Y343 → Y300) statt über dem Bett stehen zu bleiben. So kann der Drucker anfahren, und die nächste Bewegung startet nicht aus dem Gehäuse. Die Vorschübe für Einfahren und Absetzen entsprechen jetzt der Messung.',
      'Der Drucker für den Umweg kommt aus demselben Geometrie-Block, dessen Koordinaten gefahren werden. Ein zweiter Weg („das erste Gerät in der Liste") könnte auf eine andere Maschine zeigen als die Positionen — das wäre ein Crash, kein Schönheitsfehler.',
    ],
    en: [
      'STRESS TEST WITH PRINTER (option): a checkbox in the stress test sends every plate via the printer on its way — put it on, take it off again, and only then into the slot. That puts the approach, bed height, ejecting and loading into the endurance run; the plain rack run leaves exactly that out.',
      'The checkbox is deliberately OFF by default: the detour moves the bed to Z200 and opens the door — none of that should happen because someone only wanted the rack run. The time estimate includes the detour as soon as the box is ticked.',
      'Order during the run: first the bed to Z200 (homing file), then the door, and only then the arm into the enclosure. Homing and door happen exactly ONCE, not per plate — opening and closing for every plate would be pure wear. The door closes again at the end, even after an abort; a door that was never opened is not driven shut.',
      'MAGNET GRIPPER: after loading, the arm now pulls out of the printer (Y343 → Y300) instead of staying above the bed. That lets the printer move, and the next motion does not start from inside the enclosure. The feed rates for entering and setting down now match the measurement.',
      'The printer for the detour comes from the same geometry block whose coordinates are driven. A second path ("the first device in the list") could point at a different machine than the positions — that would be a crash, not a cosmetic issue.',
    ],
  },
  {
    version: '1.1.28',
    de: [
      'BEHOBEN: Die geführte Erstkalibrierung stürzte beim Öffnen ab („homing is not defined"). Der Home-Knopf, den ich in 1.1.21 eingebaut habe, benutzte einen Zustand, den ich nie angelegt hatte — die ganze Seite blieb dadurch weiß.',
      'BEHOBEN: Der Test-Knopf für Push-Benachrichtigungen meldete immer „Test fehlgeschlagen". Der eigentliche Aufruf an den Server fehlte in der Funktion; der Fehler fiel in einen leeren Auffang-Block und war deshalb nicht zu sehen.',
      'NEU IM WÄCHTER: Die Testläufe prüfen jetzt zusätzlich auf vergessene Variablen. Genau diese beiden Fehler hätte kein Test gefunden — sie brechen erst beim Anzeigen, und die Prüfung lief bisher nirgends. Bewusst nur die Absturz-Regeln, damit der Wächter nicht im Stil-Meckern untergeht.',
    ],
    en: [
      'FIXED: the guided first calibration crashed on open ("homing is not defined"). The home button I added in 1.1.21 used a state value I never created — the whole page stayed blank.',
      'FIXED: the test button for push notifications always reported "test failed". The actual call to the server was missing from the function; the error fell into an empty catch block and was therefore invisible.',
      'NEW GUARD: the test runs now also check for forgotten variables. Neither of these two bugs would have been caught by a test — they only break at render time, and the check was not running anywhere. Deliberately limited to the crash rules so the guard is not drowned out by style complaints.',
    ],
  },
  {
    version: '1.1.27',
    de: [
      'BEHOBEN: In 1.1.26 fehlte die englische Fassung eines Hinweistextes im Drucker-Tab — die englische Oberfläche zeigte dort Deutsch. Der Übersetzungs-Wächter hatte es gemeldet, ich hatte seine Ausgabe abgeschnitten und den Fehlschlag übersehen.',
    ],
    en: [
      'FIXED: version 1.1.26 was missing the English text for one hint in the printer tab — the English interface showed German there. The translation guard had reported it; I had truncated its output and missed the failure.',
    ],
  },
  {
    version: '1.1.26',
    de: [
      'MAGNET-GREIFER AM DRUCKER: eigene Bewegung statt der Klemm-Wege. Bisher nutzte der Magnet beim Auswerfen und Einlegen die Bewegung des Klemm-Greifers samt X-Andruck — das war der letzte Ort, an dem er noch seitlich gefahren wäre. Jetzt richtet er die X genau einmal aus und lässt sie stehen.',
      'Auswerfen (gemessen): Y250 → Y343 → Z76 → Y300/Z73 → Y250/Z70 → Y225/Z60 → Y25/Z40. Der Arm fährt auf Bett-Höhe unter die Platte, hebt sie an und zieht auf einer Rampe heraus, die gleichzeitig hochgeht — der Greifer muss über die Druckerkante. Die Rampe läuft bewusst ohne Zwischenhalt durch, sonst ruckelt der Arm mit der Platte über die Kante.',
      'Einlegen (gemessen): Y25/Z73 → Y220 → Z75 → Y343 → Z20. Der Arm kommt hoch herein, fährt über das Bett und senkt die Platte darauf ab — dieselbe Mechanik wie beim Ablegen ins Regal, nur ohne das Untertauchen, weil das Bett der Anschlag ist.',
      'Alle Zahlen sind Versätze zur eingetragenen Drucker-Position: steht der Drucker woanders, wandert die ganze Bewegung mit. Die Regel „mit Platte nie unter Y25" gilt auch hier.',
      'ABLEGEN INS REGAL: Abstand zum Greif-Y von 1 auf 2 mm. Ablegen fährt damit Y25 → Z50 → Y300 → Y340 → Z10 → Y300.',
      'Der Klemm-Greifer bleibt am Drucker unverändert — abgesichert durch eine Gegenprobe, die seine erzeugte Bewegung mit der von vorher vergleicht.',
    ],
    en: [
      'MAGNETIC GRIPPER AT THE PRINTER: its own motion instead of the clamping paths. Until now the magnet used the clamping gripper motion including the X push when ejecting and placing — the last place where it would still have travelled sideways. It now aligns X exactly once and leaves it there.',
      'Ejecting (measured): Y250 → Y343 → Z76 → Y300/Z73 → Y250/Z70 → Y225/Z60 → Y25/Z40. The arm moves in at bed height underneath the plate, lifts it and pulls out along a ramp that rises at the same time — the gripper has to clear the printer edge. The ramp deliberately runs through without intermediate stops, otherwise the arm judders over the edge with the plate.',
      'Placing (measured): Y25/Z73 → Y220 → Z75 → Y343 → Z20. The arm enters high, travels over the bed and lowers the plate onto it — the same mechanism as storing into a rack, only without dipping below, because the bed is the stop.',
      'All numbers are offsets from the printer position you entered: if the printer sits elsewhere, the whole motion moves with it. The rule "never below Y25 while carrying a plate" applies here too.',
      'STORING INTO A RACK: the gap to the engage Y goes from 1 to 2 mm. Storing therefore runs Y25 → Z50 → Y300 → Y340 → Z10 → Y300.',
      'The clamping gripper is unchanged at the printer — covered by a counter-check that compares its generated motion against the previous one.',
    ],
  },
  {
    version: '1.1.25',
    de: [
      'MAGNET-GREIFER: MIT PLATTE NIE UNTER Y25. Der Rückzugsanschlag ist auf den LEEREN Greifer bemessen — mit Platte steht der Arm weiter vorn im Raum, und wie weit er zurück darf, ist eine andere Zahl. Sie gilt jetzt als Regel an jeder Stelle, an der der Arm etwas trägt: Ablegen, Vor-Drucker-Fahren, Auswerfen und Einlegen.',
      'Die Regel greift auch dort, wo sie vorher nur zufällig gehalten hätte: die Y-Rampe nach dem Auswerfen tauchte bei einem engen Greif-Y unter die Schranke, und im Einlegen stand ein fest eingetragenes Y50. Beides läuft jetzt durch dieselbe Prüfung. Die Schranke hebt nur an und senkt nie — ein bereits höherer Wert bleibt stehen.',
      'ABLEGEN: Der Arm bleibt auf Y25 und setzt einen Millimeter vor dem Greif-Y ab (Y341 statt Y342). Beides ist einstellbar — „Y-Minimum mit Platte" und „Ablege-Abstand" im Drucker-Tab.',
      'Ablegen fährt damit: Y25 → Z50 → Y300 → Y341 → Z10 → Y300.',
      'Der Klemm-Greifer bleibt unberührt. Er hält die Platte anders und fährt seine gemessenen Wege seit jeher ohne diese Schranke — sie gilt ausschließlich für den Magneten.',
    ],
    en: [
      'MAGNETIC GRIPPER: NEVER BELOW Y25 WHILE CARRYING A PLATE. The retract stop is dimensioned for an EMPTY gripper — with a plate the arm sits further forward, and how far back it may go is a different number. It now applies as a rule everywhere the arm carries something: storing, moving to the printer, ejecting and placing.',
      'The rule also covers places where it would previously have held only by coincidence: the Y ramp after ejecting dipped below the limit at a tight engage Y, and placing contained a hard-coded Y50. Both now go through the same check. The limit only raises and never lowers — a value that is already higher stays as it is.',
      'STORING: the arm stays at Y25 and sets the plate down one millimetre short of the engage Y (Y341 instead of Y342). Both are adjustable — "Y minimum when loaded" and "Store gap" in the printer tab.',
      'Storing therefore runs: Y25 → Z50 → Y300 → Y341 → Z10 → Y300.',
      'The clamping gripper is untouched. It holds the plate differently and has always driven its measured paths without this limit — it applies to the magnet only.',
    ],
  },
  {
    version: '1.1.24',
    de: [
      'MAGNET-GREIFER: Beim Greifen richtet der Arm die X jetzt auf einer REISE-Y aus (280) statt am Rückzugsanschlag (5). Von ganz hinten auf Fachhöhe zu fahren war nur verschenkter Weg; 280 ist dieselbe Reise-Y, die auch der Original-Greifer benutzt.',
      'Der Rückzug nach dem Anheben geht auf Y25 statt bis an den Anschlag. Der Arm trägt an dieser Stelle eine Platte und muss nur weit genug heraus, um frei zu sein. Beide Werte sind im Drucker-Tab einstellbar („Reise-Y" und „Y-Rückzug").',
      'Greifen fährt damit: Y280 → Z15 → Y300 → Y342 → Z30 → Y25.',
      'Das ABLEGEN richtet die X bewusst weiterhin am Rückzugsanschlag aus. Dort trägt der Arm einen fertigen Druck — ihn 275 mm weiter vorn quer durch die Anlage zu fahren ist eine andere Zusage als mit leerem Greifer, und die gehört gemessen statt abgeleitet.',
    ],
    en: [
      'MAGNETIC GRIPPER: when grabbing, the arm now aligns X at a TRAVEL Y (280) instead of at the retract stop (5). Moving from the far back onto slot height was wasted travel; 280 is the same travel Y the original gripper uses.',
      'The retract after lifting goes to Y25 rather than all the way to the stop. The arm is carrying a plate at that point and only needs to come out far enough to be clear. Both values are adjustable in the printer tab ("Travel Y" and "Y retract").',
      'Grabbing therefore runs: Y280 → Z15 → Y300 → Y342 → Z30 → Y25.',
      'STORING deliberately still aligns X at the retract stop. There the arm carries a finished print — moving it 275 mm further forward across the machine is a different promise than doing so with an empty gripper, and that belongs measured rather than inferred.',
    ],
  },
  {
    version: '1.1.23',
    de: [
      'BEHOBEN: „Zu dicht am Endschalter" kam beim Magnet-Greifer weiterhin. Die Prüfung lag an ZWEI Stellen — im Backend (v1.1.22 korrigiert) und noch einmal im Drucker-Tab, wo Regal-Karte und Schienen-Übersicht sie selbst rechnen. Diese zweite Stelle kannte den Greifer nicht. Beide fragen jetzt denselben Wert ab: an den Regalen ist der Andruck-Weg beim Magnet 0, am Drucker gelten die 30 mm weiter.',
      'Abgesichert ist nicht nur das Verschwinden der Meldung, sondern auch die Gegenprobe: die erzeugte Magnet-Bewegung ist an genau diesem Regal tatsächlich fahrbar. Sonst wäre nur eine Warnung stumm geschaltet worden, während der Arm weiter unter Null fährt.',
      'EINMESSEN: Referenzfahrt-Knopf ganz oben im Schritt „Einmessen". Ohne Homing lehnt Klipper jede Bewegung ab — Anfahren und Justieren scheiterten also beide, und die Meldung sagte nicht, dass die Referenzfahrt fehlt. Der Knopf zeigt an, ob sie gelaufen ist.',
    ],
    en: [
      'FIXED: "too close to the endstop" still appeared for the magnetic gripper. The check lived in TWO places — in the backend (corrected in v1.1.22) and again in the printer tab, where the rack card and the rail overview compute it themselves. That second place did not know about the gripper. Both now read the same value: at the racks the push distance is 0 for the magnet, at the printer the 30 mm still apply.',
      'What is covered by tests is not only that the message disappears but also the counter-check: the generated magnetic motion really is drivable at that very rack. Otherwise a warning would merely have been silenced while the arm still travelled below zero.',
      'MEASURING IN: a homing button at the top of the "measuring in" step. Without homing, Klipper rejects every move — so driving to a position and adjusting it both failed, and the message did not say that homing was what was missing. The button shows whether it has run.',
    ],
  },
  {
    version: '1.1.22',
    de: [
      'MAGNET-GREIFER AUF DIE GEMESSENE BEWEGUNG UMGEBAUT. Meine erste Fassung fuhr über der Platte ein und senkte sich auf sie ab — das war falsch herum. Der Magnet nimmt die Platte von UNTEN auf: der Arm fährt auf Fachhöhe unter sie und hebt sie an. Gemessen an Regal 3 Fach 1: Greifen Z15 → Y300 → Y342 → Z30 → Y20.',
      'Damit ist auch das Ablösen geklärt, das bisher der offene Punkt war. Beim Ablegen kommt der Arm HÖHER herein als die Fachhöhe und senkt sich DARUNTER: die Platte setzt auf, der Arm fährt unter ihr weg, der Magnet lässt los. Es braucht keinen Abstreifer. Gemessen: Ablegen Z50 → Y342 → Z10 → Y300.',
      'Fünf einstellbare Werte statt zwei (Drucker-Tab → „Greifer & Platte"): Anheben, Einfahrhöhe, Ablöse-Tiefe, Y-Vorposition und ein X-Versatz fürs Ablegen. Unsinnige Eingaben werden abgefangen — eine Einfahrhöhe unter dem Anhebeweg ließe die getragene Platte am Fach darüber streifen, eine negative Ablöse-Tiefe würde beim Ablegen anheben statt absetzen.',
      'BEHOBEN: „Regal steht zu dicht am Endschalter" erschien auch beim Magnet-Greifer. Die Meldung gehört zum Andruck-Weg des Klemm-Greifers — der Magnet fährt beim Greifen und Ablegen gar nicht mehr in X. Am Drucker (Auswurf, Einlegen) gilt der Andruck-Weg weiterhin, dort wird auch weiter geprüft.',
      'TÜRBEWEGUNG auf die gemessene Form umgestellt. Die eingegebenen X/Y/Z bleiben der erste Fahrpunkt, alle Zwischenpunkte sind jetzt Versätze davon — die ganze Schwenkform wandert mit, wenn der Drucker woanders steht. Der Öffnungsbogen schwingt bis Y0, der Schließbogen wird geometrisch aus Radius und Sehne bestimmt; beide behalten dabei einen gültigen Radius, was Klipper sonst mitten in der Bewegung abbrechen lässt.',
      'Die Zu-Position des Schließens kommt jetzt aus dem Öffnen-Punkt statt aus einer zweiten, getrennt gepflegten Zahl für dieselbe Stelle. Ein zu kleiner Bogenradius (Zahlendreher) erzeugt keinen ungültigen G-code mehr, sondern fällt auf einen fahrbaren Bogen zurück.',
    ],
    en: [
      'MAGNETIC GRIPPER REBUILT AROUND THE MEASURED MOTION. My first version entered above the plate and lowered onto it — that was the wrong way round. The magnet picks the plate up from BELOW: the arm moves in at slot height underneath it and lifts. Measured on rack 3 slot 1: grabbing Z15 → Y300 → Y342 → Z30 → Y20.',
      'That also settles the release, which had been the open question. When storing, the arm enters HIGHER than the slot and lowers BELOW it: the plate sets down, the arm moves away underneath it, the magnet lets go. No stripper needed. Measured: storing Z50 → Y342 → Z10 → Y300.',
      'Five adjustable values instead of two (printer tab → "Gripper & plate"): lift, entry height, release depth, Y approach and an X offset for storing. Nonsensical entries are caught — an entry height below the lift would drag the carried plate along the slot above, and a negative release depth would lift when storing instead of setting down.',
      'FIXED: "rack is too close to the endstop" also appeared for the magnetic gripper. That message belongs to the push distance of the clamping gripper — the magnet no longer moves in X when grabbing or storing at all. At the printer (eject, place) the push distance still applies and is still checked.',
      'DOOR MOTION switched to the measured shape. The X/Y/Z you enter remain the first travel point, and every intermediate point is now an offset from it — the whole swing shape moves along when the printer sits elsewhere. The opening arc swings out to Y0, the closing arc is derived geometrically from radius and chord; both keep a valid radius, which Klipper would otherwise abort on mid-motion.',
      'The closed position for closing now comes from the opening point instead of a second, separately maintained number for the same spot. A radius that is too small (a typo) no longer produces invalid G-code but falls back to an arc that can actually be driven.',
    ],
  },
  {
    version: '1.1.21',
    de: [
      'MAGNET-GREIFER ZUM AUSTESTEN FREIGEGEBEN. Er lässt sich jetzt im Setup-Assistenten auswählen und trägt dort das Kennzeichen „Test". Greifen und Ablegen fahren damit nur noch in Z: der Arm fährt über der Platte ins Fach, senkt sich auf sie ab, hebt sie an und zieht heraus — kein Weg mehr nach links/rechts. Magazin und Lagerfach werden dadurch zur selben Bewegung.',
      'Schwebe-Höhe und Anhebeweg sind einstellbar (Drucker-Tab → „Greifer & Platte"), weil sie am realen Aufbau noch nicht vermessen sind. Fest eingebaut hätte jeder danebenliegende Testlauf eine neue Programmversion gebraucht. Beim Magnet-Greifer erscheinen dort diese beiden Felder ANSTELLE des Andruck-Wegs — eine Anlage hat immer nur einen Greifarm, beide Sätze gleichzeitig wären zur Hälfte Lärm.',
      'Unsinnige Werte werden abgefangen, nicht übernommen: eine Schwebe-Höhe von 0 oder darunter würde den Arm auf Plattenhöhe einfahren lassen, wo er die Platte vor sich her schöbe; ein Anhebeweg unterhalb der Schwebe-Höhe würde die Platte gar nicht erst aus dem Fach ziehen. Beides wird auf einen sicheren Wert angehoben.',
      'Das Ablösen beim Ablegen bleibt der offene Punkt: der Arm hebt nach dem Absetzen einfach ab. Ob die Fachhalterung die Platte dabei hält oder es einen Abstreifer braucht, zeigt erst der Testlauf — deshalb steht im Drucker-Tab der Hinweis, Greifen und Ablegen zuerst einzeln über die Test-Knöpfe zu fahren statt gleich mit einer Farm-Sequenz.',
      'Der Klemm-Greifer bleibt unangetastet: die neuen Werte wirken ausschließlich auf die Magnet-Bewegung, und ohne Angabe fährt jede Bestandsanlage weiter wie bisher.',
    ],
    en: [
      'MAGNETIC GRIPPER RELEASED FOR TESTING. It can now be selected in the setup wizard, where it is marked "Testing". Grabbing and storing move in Z only: the arm enters the slot above the plate, lowers onto it, lifts it and pulls out — no more left/right travel. Magazine and storage slot become the same motion as a result.',
      'Hover height and lift travel are adjustable (printer tab → "Gripper & plate"), because they have not been measured on the real build yet. Hard-coded, every test run that came out wrong would have needed a new program version. For the magnetic gripper these two fields appear INSTEAD of the push distance — a machine only ever has one gripper arm, so showing both sets would be half noise.',
      'Nonsensical values are caught rather than applied: a hover height of 0 or below would send the arm in at plate height, where it would shove the plate ahead of it; a lift travel below the hover height would never pull the plate out of the slot. Both are raised to a safe value.',
      'The release when storing remains the open question: the arm simply lifts off after setting the plate down. Whether the slot holder keeps the plate there or a stripper is needed can only be shown by a test run — which is why the printer tab advises running grabbing and storing individually via the test buttons first, rather than straight away with a farm sequence.',
      'The clamping gripper is untouched: the new values affect the magnetic motion only, and without any setting every existing machine keeps moving exactly as before.',
    ],
  },
  {
    version: '1.1.20',
    de: [
      'Setup-Assistent: Beim obersten Fach war die Herkunft vertauscht. „Alle Fächer = Lagerfächer" ist der Original-Aufbau und steht jetzt links mit dem Tag „OTTOmat3D"; das Magazin ist die Printloom-Erweiterung und steht rechts mit „Printloom". Vorausgewählt bleibt bewusst das Magazin — nur damit holt sich die Farm selbst Nachschub.',
    ],
    en: [
      'Setup wizard: the origin of the top-slot options was swapped. "All slots = storage" is the original build and now sits on the left tagged "OTTOmat3D"; the magazine is the Printloom extension and sits on the right tagged "Printloom". The magazine stays preselected on purpose — it is the only option where the farm fetches its own supply.',
    ],
  },
  {
    version: '1.1.19',
    de: [
      'GEFÜHRTE ERSTKALIBRIERUNG als letzter Schritt des Setup-Assistenten. Printloom fährt jede Position selbst an, du justierst mit den Pfeilen nach und übernimmst — der Wert kommt aus der echten Ist-Position, nicht aus einem Eingabefeld. Die Reihenfolge folgt der Abhängigkeit: Regal 1 (Anker) → Magazin → äußerstes Regal → Drucker. Jede Station ist einzeln überspringbar, der ganze Schritt auch.',
      'Zwei Werte muss dabei niemand mehr abmessen: Aus der Höhe von Fach 1 und der Höhe des Magazins rechnet Printloom den FACH-ABSTAND aus — der Wert, bei dem ein Tippfehler den Arm ins Blech fährt. Aus Regal 1 und dem äußersten Regal folgt der REGAL-ABSTAND; die Regale dazwischen werden verteilt und bleiben einzeln korrigierbar.',
      'Der Einmess-Schritt ist bewusst vom Kalibrierungs-Schritt getrennt: Homing-Datei und Achsgrenzen sind die Voraussetzung (ohne sie kein geprüftes Verfahren), das Einmessen die Arbeit danach. In einem Schritt wäre es eine lange Wand.',
      'DASHBOARD FREI KONFIGURIERBAR. Die Startseite ist jetzt ein Raster: jedes Panel lässt sich verschieben, in der Größe ändern und ausblenden — über „✎ Layout" oben rechts. Bisher stand die Startseite in einer festen Reihenfolge in einer schmalen Spalte, egal wie breit der Bildschirm war.',
      'Für jede Bildschirmbreite eine eigene Anordnung: breit (ab 1100 px), mittel (ab 700 px) und Handy (eine Spalte). Die drei Anordnungen sind ausgeschrieben und nicht aus einer heruntergerechnet — ein Desktop-Raster auf 360 px zusammengestaucht ergibt übereinanderliegende Fetzen. Verschieben am Handy ändert also die Reihenfolge, nicht die Position, und die Desktop-Anordnung bleibt unberührt. Das Layout liegt auf dem Server, gilt auf allen Geräten und steckt im Backup.',
      'SETUP-ASSISTENT: GREIFER als eigene Komponente. Neben Regal-Halterung und oberstem Fach fragt der Assistent jetzt den Greifarm ab — er ist unabhängig vom Regal, und nur er entscheidet, WIE eine Platte aufgenommen wird.',
      'NEU: MAGNET-GREIFER (in Arbeit). Umgebauter Greifarm mit magnetischem Greifmechanismus. Er zieht beim Greifen und Ablegen NICHT mehr nach links oder rechts, sondern senkt sich nur ab, nimmt die Platte auf und hebt wieder. Dadurch werden Magazin und Lagerfach zur selben Bewegung — der NOLIFT-Sonderweg des Original-Greifers entfällt.',
      'Magnet-Greifer und Kompakt-Halterung sind SICHTBAR, aber ausgegraut und mit „In Arbeit" gekennzeichnet: die Bauformen existieren, ihre Maße sind am realen Aufbau aber noch nicht nachgemessen. Sichtbar statt versteckt, damit erkennbar ist, was kommt. Wer die Kompakt-Halterung schon ausgewählt hatte, behält sie.',
      'Jede Option trägt jetzt ihre Herkunft: „OTTOmat3D" für den Original-Aufbau, „Printloom" für eine ergänzte Bauform. Vorher war nicht erkennbar, was Originalteil ist und was eine Erweiterung.',
      'BEHOBEN: Die Magazin-Anzeige auf der Startseite rechnete gegen den falschen Nenner. Sie verglich die Platten in den Magazinen mit der Zahl der LAGERFÄCHER — bei 3 Regalen mit je 4 Platten und 6 Lagerfächern stand dort „12 von 18", obwohl 12 die volle Bestückung ist. Jetzt gilt die konfigurierte Soll-Zahl.',
      'BEHOBEN: Einstellungen wirken bei laufender Farm. Fehlerstrategie, Betriebszeiten, HMS-Liste, Wiederholversuche, Bewegungs-Timeout und „nur exakte Farbe" waren beim Start eingefroren — die Oberfläche sagte „Gespeichert.", wirksam wurde es aber erst beim nächsten Start, und das stand nirgends. Sie werden jetzt im laufenden Betrieb nachgezogen. Laufzeit-Zustand (Jobs, Greifer, Fach-Belegung) bleibt unberührt: den mitten im Druck zu ersetzen wäre kein Nachziehen, sondern ein Neustart.',
      'BEHOBEN: Der Filamentpreis war eine tote Einstellung — gespeichert, angezeigt, nirgends verrechnet. Die Materialkosten stehen jetzt neben Strom- und Maschinenkosten in den Gesamtkosten. Der Verbrauch kommt plattengenau aus dem G-code-Header der gedruckten Datei. Dateien ohne Angabe (Fremdformate, alte Slicer) werden NICHT als 0 g verbucht, sondern benannt — eine unvollständige Rechnung soll nicht vollständig aussehen.',
      'BEHOBEN: Zeitstempel der Druck-Historie lagen zwei Stunden in der Vergangenheit. Sie wurden als UTC ohne Zeitzonen-Angabe geschrieben, was der Browser als lokale Zeit liest. Alles andere in Printloom schreibt lokale Zeit — es lagen also zwei Konventionen in einer App. Neue Stempel tragen einen Marker, Bestandseinträge bekommen ihn beim Lesen nachgetragen. Auch Schnappschuss-Dateinamen tragen jetzt die eigene Uhrzeit.',
      'BEHOBEN: Die verbauten Komponenten lagen nur im Browser. Ein zweites Gerät zeigte im Assistenten „Standard-Halterung", obwohl die Anlage anders gebaut ist — und hätte beim Übernehmen die echte Auswahl überschrieben. Sie kommen jetzt vom Server.',
      'Kleinigkeiten: In der Startseite steckte eine tote Zeitberechnung, die nichts anzeigte; die Anzahl gerade druckender Fächer wurde berechnet, aber nirgends gezeigt — sie steht jetzt bei den Kennzahlen. Panels ohne Daten verschwinden nicht mehr, sondern sagen, dass noch nichts da ist (ein verschwindendes Panel hätte im Raster ein Loch hinterlassen).',
    ],
    en: [
      'GUIDED FIRST CALIBRATION as the final step of the setup wizard. Printloom drives to each position itself, you adjust with the arrow keys and apply — the value comes from the real current position, not from an input field. The order follows the dependency: rack 1 (the anchor) → magazine → outermost rack → printer. Every station can be skipped individually, and so can the whole step.',
      'Two values nobody has to measure any more: from the height of slot 1 and the height of the magazine, Printloom computes the SLOT SPACING — the value where a typo drives the arm into sheet metal. From rack 1 and the outermost rack follows the RACK SPACING; the racks in between are spaced out and stay individually adjustable.',
      'The measuring step is deliberately separate from the calibration step: the homing file and the axis limits are the prerequisite (without them there is no checked movement), measuring in is the work that follows. In one step it would be a long wall of text.',
      'DASHBOARD IS NOW FREELY CONFIGURABLE. The home page is a grid: every panel can be moved, resized and hidden — via "✎ Layout" at the top right. Until now the home page was a fixed sequence in one narrow column, no matter how wide the screen was.',
      'A separate arrangement for each screen width: wide (from 1100 px), medium (from 700 px) and phone (single column). The three arrangements are written out rather than derived from one another — a desktop grid squeezed into 360 px produces overlapping scraps. So dragging on a phone changes the order, not the position, and the desktop arrangement is left untouched. The layout is stored on the server, applies on every device and is part of the backup.',
      'SETUP WIZARD: THE GRIPPER IS NOW ITS OWN COMPONENT. Alongside the rack holder and the top slot, the wizard now asks about the gripper arm — it is independent of the rack, and it alone decides HOW a plate is picked up.',
      'NEW: MAGNETIC GRIPPER (in progress). A converted gripper arm with a magnetic grip mechanism. When grabbing and storing it no longer pulls left or right; it only lowers, picks the plate up and lifts again. As a result magazine and storage slot become the same motion — the original gripper\'s NOLIFT special case falls away.',
      'The magnetic gripper and the compact holder are VISIBLE but greyed out and marked "In progress": the variants exist, but their dimensions have not been measured on the real build yet. Visible rather than hidden, so you can see what is coming. Anyone who had already selected the compact holder keeps it.',
      'Every option now carries its origin: "OTTOmat3D" for the original build, "Printloom" for an added variant. Previously there was no way to tell an original part from an extension.',
      'FIXED: the magazine display on the home page used the wrong denominator. It compared the plates in the magazines against the number of STORAGE SLOTS — with 3 racks holding 4 plates each and 6 storage slots it read "12 of 18", although 12 is a full load. It now uses the configured target count.',
      'FIXED: settings take effect while the farm is running. Error strategy, operating hours, HMS list, retries, move timeout and "exact colour only" were frozen at start — the interface said "Saved.", but it only took effect on the next start, and that was stated nowhere. They are now picked up during operation. Runtime state (jobs, gripper, slot occupancy) is left untouched: replacing that mid-print would not be an update but a restart.',
      'FIXED: the filament price was a dead setting — stored, displayed, never used in any calculation. Material costs now sit alongside power and machine costs in the total. Usage is read per plate from the G-code header of the printed file. Files without a figure (foreign formats, old slicers) are NOT booked as 0 g but named — an incomplete calculation should not look complete.',
      'FIXED: timestamps in the print history were two hours in the past. They were written as UTC without a timezone marker, which the browser reads as local time. Everything else in Printloom writes local time — so two conventions were living in one app. New timestamps carry a marker, and existing entries have one added when read. Snapshot filenames now carry your own local time too.',
      'FIXED: the components you built were stored only in the browser. A second device showed "Standard holder" in the wizard although the machine is built differently — and would have overwritten the real selection on apply. They now come from the server.',
      'Small things: the home page contained a dead time calculation that displayed nothing; the number of slots currently printing was computed but never shown — it now appears under the key figures. Panels without data no longer disappear but say that there is nothing yet (a vanishing panel would have left a hole in the grid).',
    ],
  },
  {
    version: '1.1.18',
    de: [
      'NEU: STRESSTEST im Drucker-Tab. Er holt eine leere Platte aus Magazin 1, legt sie in ein zufälliges freies Fach und wiederholt das, bis alle Magazine leer sind. Weil die Ziele gewürfelt werden, entstehen lauter unterschiedlich lange Wege quer über die Schiene statt derselben Strecke im Kreis — der Dauerlauf für Riemen, Endschalter, Wiederholgenauigkeit und die eingemessene Geometrie, ganz ohne einen einzigen Druck.',
      'Vor dem Start steht da, was passieren wird: wie viele Platten, wohin sie gehen und wie lange es ungefähr dauert. Die Zeit ist nicht geraten — Printloom erzeugt den G-code, den der Test wirklich fahren würde, und rechnet Strecke ÷ Vorschub, plus einen Zuschlag fürs Beschleunigen und Bremsen. Die echte Zeit hängt an deiner Klipper-Beschleunigung und liegt eher etwas darüber.',
      'Danach sind die Magazine LEER und die Platten liegen verteilt in den Fächern. Das ist das Ergebnis, kein Versehen — zurückräumen ist Handarbeit. Die Rückfrage vor dem Start sagt das ausdrücklich.',
      'Der Plan hält sich an dieselben Kollisionsregeln wie die Farm und prüft sich dabei gegen sich selbst: eine Platte, die der Test gerade abgelegt hat, zählt für die nächste Entscheidung schon als liegend. Magazin-Fächer, gesperrte und belegte Fächer sowie Fächer unter einem hohen Druck kommen nie als Ziel infrage — dort käme die Platte nicht herein.',
      'Nach JEDER Platte werden Magazin-Bestand und Fach-Belegung nachgezogen, nicht erst am Ende. Bricht der Test ab — Stopp, Fehler, Stromausfall — stimmt die Anzeige trotzdem mit der Wirklichkeit überein. Passen nicht alle Platten in die freien Fächer, bleibt der Rest im Magazin und wird benannt, statt still zu verschwinden.',
    ],
    en: [
      'NEW: STRESS TEST in the printer tab. It takes an empty plate from magazine 1, puts it into a random free slot and repeats until every magazine is empty. Because the destinations are rolled at random, you get travels of many different lengths across the rail instead of the same loop over and over — an endurance run for belts, endstops, repeatability and the geometry you measured in, without printing anything at all.',
      'Before you start, it shows what will happen: how many plates, where they go and roughly how long it takes. The time is not guessed — Printloom generates the G-code the test would actually drive and computes distance ÷ feedrate, plus an allowance for accelerating and braking. The real time depends on your Klipper acceleration and will tend to be a little longer.',
      'Afterwards the magazines are EMPTY and the plates are spread across the slots. That is the result, not a mishap — putting them back is manual work. The confirmation before starting says so explicitly.',
      'The plan follows the same collision rules as the farm and checks itself against itself: a plate the test has only just put down already counts as lying there for the next decision. Magazine slots, locked and occupied slots, and slots above a tall print are never used as destinations — a plate could not enter there.',
      'Magazine counts and slot occupancy are updated after EVERY plate, not at the end. If the test stops — button, error, power cut — the display still matches reality. If not every plate fits into the free slots, the rest stays in the magazine and is named, instead of quietly disappearing.',
    ],
  },
  {
    version: '1.1.16',
    de: [
      'UPDATE-SCHLEIFE BEHOBEN. Nach einem Update konnte sich die App in einer Endlosschleife aus Neuladen festfahren und war nicht mehr bedienbar.',
      'Die Ursache: Die index.html — die Datei, in der die Namen aller anderen Dateien stehen — durfte vom Browser zwischengespeichert werden. Nach einem Update holte der Browser sie aus seinem Cache und lud damit weiter das ALTE Frontend, während der Server längst die neue Version meldete. Die App bemerkte den Unterschied, lud neu, bekam wieder dieselbe alte Datei aus dem Cache — und wieder von vorn. Die index.html wird jetzt nie mehr zwischengespeichert.',
      'Zusätzlich eine Bremse: Hat Neuladen nach zwei Versuchen nichts geändert, lädt die App nicht mehr weiter, sondern sagt oben, was los ist — inklusive dem Tastenkürzel, das den Cache umgeht (Strg+Umschalt+R). Vorher gab es gegen die Schleife überhaupt keine Sicherung: der Merker dagegen lag im Speicher der Seite, und den löscht das Neuladen ja gerade.',
      'Als Nebeneffekt lädt die Seite schneller: Die JS- und CSS-Dateien tragen einen Namen, der sich bei jeder Änderung mitändert. Sie dürfen deshalb jetzt dauerhaft im Browser liegen bleiben, statt bei jedem Aufruf neu geholt zu werden.',
    ],
    en: [
      'UPDATE LOOP FIXED. After an update the app could get stuck in an endless reload loop and became unusable.',
      'The cause: index.html — the file that holds the names of all the other files — was allowed to be cached by the browser. After an update the browser took it from its cache and kept loading the OLD frontend, while the server had long since been reporting the new version. The app noticed the difference, reloaded, got the same cached file again — and round it went. index.html is now never cached.',
      'Plus a brake: if reloading has not changed anything after two attempts, the app stops reloading and says what is going on at the top of the page — including the shortcut that bypasses the cache (Ctrl+Shift+R). Previously there was no safeguard at all: the flag meant to prevent it lived in the page\'s memory, and reloading is precisely what wipes that.',
      'A welcome side effect: the page loads faster. The JS and CSS files carry a name that changes whenever their content changes, so they may now stay in the browser permanently instead of being fetched on every visit.',
    ],
  },
  {
    version: '1.1.15',
    de: [
      'Der blaue „Update installieren"-Knopf unter System erscheint jetzt nur noch, wenn es wirklich ein Update gibt. Vorher stand er dauerhaft da und bot „Neu installieren" an — das sah aus wie eine offene Aufgabe, war aber keine.',
      'Ist alles aktuell, steht an der Stelle nur noch ein unauffälliger Link „Trotzdem neu installieren / Kanal wechseln". Der wird gebraucht: Der Weg von Beta zurück auf Stabil meldet nie ein „Update" (die stabile Version ist ja älter) — ohne diesen Link käme man aus dem Beta-Kanal nicht mehr heraus. Auch wenn die Prüfung selbst scheitert, weil GitHub nicht erreichbar ist, bleibt man damit handlungsfähig.',
    ],
    en: [
      'The blue "Install update" button under System now only appears when there actually is an update. Before it sat there permanently offering "Reinstall" — which looked like an open task but was not one.',
      'When everything is current, all that remains in its place is a quiet "Reinstall anyway / switch channel" link. It is needed: going from beta back to stable never reports an "update" (the stable version is older, after all) — without that link there would be no way out of the beta channel. It also keeps you able to act when the check itself fails because GitHub is unreachable.',
    ],
  },
  {
    version: '1.1.14',
    de: [
      'Die Smart-Steckdose lässt sich jetzt direkt oben in der Kopfleiste schalten — neben den Status-Anzeigen für Drucker und Klipper. Kein Umweg mehr über Konfiguration → Geräte.',
      'Der Knopf zeigt gleich mit, was gerade fließt: bei eingeschalteter Dose die aktuelle Leistung in Watt, sonst „Aus". Ist die Steckdose selbst nicht erreichbar, steht dort „?" — und ausdrücklich NICHT „Aus", denn niemand weiß dann, wie sie wirklich steht.',
      'Ausschalten fragt vorher nach. Der Knopf sitzt dauerhaft oben rechts, und ein Fehlklick kappt dem Drucker mitten im Druck den Strom. Läuft die Auto-Farm, sagt die Rückfrage das ausdrücklich. Einschalten geht ohne Nachfrage.',
      'Der Knopf erscheint nur, wenn unter Konfiguration → Geräte → „Energie & Kosten" wirklich eine Steckdose eingerichtet ist (Home Assistant, Tasmota oder Shelly). Bei mehreren Druckern bekommt jeder mit eigener Dose seinen eigenen Knopf.',
      'Abgefragt wird gesammelt über einen einzigen Aufruf statt einen je Drucker, und nur solange der Tab sichtbar ist — im Hintergrund geht keine einzige Anfrage an Home Assistant.',
    ],
    en: [
      'The smart plug can now be switched straight from the top bar — next to the printer and Klipper status pills. No more detour via Configuration → Devices.',
      'The button also shows what is flowing: current draw in watts while the plug is on, otherwise "Off". If the plug itself cannot be reached it shows "?" — deliberately NOT "Off", because at that point nobody knows how it actually stands.',
      'Switching off asks first. The button sits permanently in the top right, and a misclick cuts power to the printer mid-print. If the auto farm is running, the prompt says so explicitly. Switching on needs no confirmation.',
      'The button only appears if a plug is actually set up under Configuration → Devices → "Energy & costs" (Home Assistant, Tasmota or Shelly). With several printers, each one with its own plug gets its own button.',
      'State is fetched in one combined call instead of one per printer, and only while the tab is visible — in the background not a single request goes to Home Assistant.',
    ],
  },
  {
    version: '1.1.13',
    de: [
      'Der Datei-Browser zeigt jetzt bei jeder Datei, wann sie hochgeladen wurde — Datum und Uhrzeit. Die Liste war schon immer nach Upload-Zeit sortiert (neueste oben); jetzt sieht man auch, warum sie so sortiert ist.',
      'Dabei ist ein Fehler aufgefallen und mit behoben: Der Server schickte den Zeitpunkt ohne Zeitzone, obwohl es UTC war. Der Browser hätte ihn als Ortszeit gelesen und die Uhrzeit im Sommer um zwei Stunden zu früh angezeigt. Der Zeitpunkt trägt seine Zeitzone jetzt mit — das gilt rückwirkend auch für alle bereits hochgeladenen Dateien.',
    ],
    en: [
      'The file browser now shows when each file was uploaded — date and time. The list has always been sorted by upload time (newest first); now you can see why it is in that order.',
      'A bug turned up while doing this and was fixed along the way: the server sent the timestamp without a timezone even though it was UTC. The browser would have read it as local time and shown the clock two hours early in summer. The timestamp now carries its timezone — retroactively, for every file already uploaded.',
    ],
  },
  {
    version: '1.1.12',
    de: [
      'DIE SEITE LÄDT WIEDER SOFORT. Wer die Datei-Bibliothek öffnete, brachte damit die ganze App ins Stocken: Printloom startete pro Datei gleichzeitig Vorschaubild, Zeitangabe UND den vollständigen Crash-Check — und der liest bei einer 40-MB-Datei den kompletten G-code. Diese Arbeit lief direkt im Herzstück des Servers, das nebenbei auch die Seite selbst ausliefert. Solange sie lief, kam nichts anderes durch: weiße Seite, Warten, Neuladen.',
      'Jetzt läuft alles Datei-lastige nebenher statt mittendrin, und höchstens zwei Vollscans gleichzeitig. Die Bibliothek bleibt dadurch genauso schnell, aber der Rest der App bleibt bedienbar, während sie lädt.',
      'Der Crash-Check merkt sich sein Ergebnis jetzt dauerhaft. Vorher war es nach jedem Neustart und nach jedem Update weg, und beim ersten Öffnen der Bibliothek wurde jede Datei wieder komplett durchgelesen — genau der Moment, in dem es am meisten störte.',
      'Vorschaubilder werden zwischengespeichert und dürfen vom Browser behalten werden. Bisher wurde für JEDES Bild bei JEDEM Öffnen das Archiv neu geöffnet.',
      'Die Datenbank arbeitet jetzt im WAL-Modus mit mehr gleichzeitigen Verbindungen. Vorher blockierte ein Schreibvorgang sämtliche Lesevorgänge, und ab 15 gleichzeitigen Zugriffen stand jeder weitere Aufruf bis zu 30 Sekunden still — auch der, der die Seite lädt.',
      'Ein offener Kamera-Stream belegte eine Datenbank-Verbindung, solange er lief (also stundenlang). Zwei Tabs mit Kamera reichten, um den Rest auszubremsen. Der Stream gibt sie jetzt sofort wieder frei.',
      'Große Dateien werden beim Hochladen stückweise auf die Platte geschrieben statt zuerst komplett in den Arbeitsspeicher. Der Upload blockiert damit nichts mehr.',
      'Die Oberfläche hängt nicht mehr für immer, wenn eine Anfrage unbeantwortet bleibt (Backend startet neu, Netz weg): nach 45 Sekunden gilt sie als gescheitert und die Anzeige erholt sich. Upload, Update und Druck-Übertragung sind bewusst ausgenommen — die dürfen dauern.',
      'Farm-Ansicht: Verband sich ein Browser in genau dem Moment neu, in dem der letzte andere ging, blieb sie eingefroren stehen, bis man neu lud.',
      'Crash-Warnung bei Multi-Plate-Dateien: Es wurde die Höhe der Fundplatte gemeldet statt der höchsten Platte der Datei.',
    ],
    en: [
      'THE PAGE LOADS INSTANTLY AGAIN. Opening the file library used to bring the whole app to a crawl: Printloom kicked off the preview image, the time estimate AND the full crash check for every file at once — and on a 40 MB file that reads the entire G-code. All of it ran right inside the core of the server, which also serves the page itself. While it ran, nothing else got through: blank page, waiting, reloading.',
      'File-heavy work now runs alongside instead of inside that core, and at most two full scans at a time. The library stays just as quick, but the rest of the app stays usable while it loads.',
      'The crash check now remembers its result permanently. Previously it was lost on every restart and every update, so the first time you opened the library every file was read through again — exactly when it hurt most.',
      'Preview images are cached and the browser is allowed to keep them. Until now every image reopened the archive on every visit.',
      'The database now runs in WAL mode with more concurrent connections. Before, a single write blocked all reads, and beyond 15 concurrent accesses every further call stalled for up to 30 seconds — including the one loading the page.',
      'An open camera stream held a database connection for as long as it ran (i.e. hours). Two tabs with a camera were enough to slow everything else down. The stream now releases it immediately.',
      'Large uploads are written to disk in chunks instead of being read into memory in full first. Uploading no longer blocks anything.',
      'The interface no longer hangs forever when a request goes unanswered (backend restarting, network gone): after 45 seconds it counts as failed and the display recovers. Upload, update and sending a print are deliberately exempt — those are allowed to take their time.',
      'Farm view: if a browser reconnected at exactly the moment the last other one left, it stayed frozen until you reloaded.',
      'Crash warning on multi-plate files: it reported the height of the plate where the hit was found instead of the tallest plate in the file.',
    ],
  },
  {
    version: '1.1.11',
    de: [
      'KEIN OBJEKT MEHR GEGEN DIE PLATTE DARÜBER. Liegt im Fach über dem Ziel schon eine Platte — Magazin, markierte Leerplatte oder ein eingelagerter Druck — darf das Objekt nur noch die halbe Fachhöhe hoch sein. Neuer Wert unter Konfiguration → Regal: „Nutzhöhe unter belegtem Fach (%)", Standard 50.',
      'Grund: Die Platte fährt nicht waagerecht auf ihre Endhöhe ins Fach, sondern kommt etwa 25 mm höher herein und wird abgesenkt — beim Holen wird sie genauso angehoben. Während der Fahrt braucht ein Objekt also deutlich mehr Luft als danach. Beim Füllen von unten nach oben fällt das nicht auf, weil das Fach darüber in dem Moment noch leer ist. Über dem Magazin, das nie leer ist, fällt es sofort auf.',
      'Das Magazin gilt dabei IMMER als belegt, auch bei Zähler 0 — es wird von Hand nachgefüllt, jederzeit. Eine Höhe, die nur bei leerem Magazin passt, wäre nach dem nächsten Auffüllen falsch, ohne dass es jemand merkt.',
      'Das kostet Platz: ein 60-mm-Objekt braucht jetzt ein freies Fach über sich, statt sich mit der nächsten Platte zu drängen. Wessen Mechanik mehr hergibt, stellt den Prozentsatz höher — 100 % heißt volle Fachhöhe (aber ohne die Höhen-Toleranz, die genau den Platz beschreibt, den es unter einer Platte nicht gibt).',
      'Der G-code fürs ABLEGEN und GREIFEN lässt sich jetzt sinnvoll bearbeiten: „⚙ Eigenen G-code bearbeiten" lädt die eingebaute Bewegung als Vorlage mit PLATZHALTERN statt fertiger Koordinaten. Die Zuordnung „Regal 1 Fach 3" bleibt damit Sache von Printloom — nur die Bewegung danach gehört dir.',
      'Platzhalter können jetzt rechnen: {slot_z+25} ist die Fachhöhe plus 25 mm, {y_engage-35} entsprechend. Ohne das ließe sich die eingebaute Bewegung gar nicht als bearbeitbare Vorlage ausdrücken — sie fährt genau solche Versätze.',
      'Ein Test hält fest, dass die unveränderte Vorlage Zeichen für Zeichen dieselbe Bewegung erzeugt wie die eingebaute — über alle Regale und Fächer, auch bei unterschiedlich gebauten Regalen.',
    ],
    en: [
      'NO MORE OBJECTS PUSHED INTO THE PLATE ABOVE. If the slot above the target already holds a plate — magazine, marked empty plate or a stored print — the object may only be half the slot height. New value under Configuration → Rack: "Usable height below an occupied slot (%)", default 50.',
      'Reason: the plate does not slide in level at its final height — it enters about 25 mm higher and is then lowered, and it is lifted the same way when fetched. During that movement an object needs considerably more clearance than afterwards. Filling bottom-up hides this, because the slot above is still empty at that moment. Below the magazine, which is never empty, it shows immediately.',
      'The magazine always counts as occupied, even at a count of 0 — it is refilled by hand, at any time. A height that only fits an empty magazine would be wrong after the next top-up, with nobody noticing.',
      'This costs space: a 60 mm object now needs a free slot above it instead of squeezing under the next plate. If your mechanics allow more, raise the percentage — 100 % means the full slot height (but without the height tolerance, which describes exactly the room that is not there below a plate).',
      'The G-code for STORING and GRABBING can now be edited usefully: "⚙ Edit custom G-code" loads the built-in movement as a template with PLACEHOLDERS instead of fixed coordinates. Which rack and which slot stays Printloom\'s job — only the movement after that is yours.',
      'Placeholders can do arithmetic now: {slot_z+25} is the slot height plus 25 mm, {y_engage-35} likewise. Without that the built-in movement could not be expressed as an editable template at all — it drives exactly those offsets.',
      'A test pins down that the unmodified template produces character-for-character the same movement as the built-in one — across every rack and slot, including differently built racks.',
    ],
  },
  {
    version: '1.1.10',
    de: [
      'DIE ABSCHNITTE FOLGEN JETZT DER KONFIGURATION. Wie viele Drucker es gibt, steht in der Geräteliste (Konfiguration → Geräte) — genau wie die Regalzahl in der Rack-Konfiguration steht. Der Drucker-Tab zeigt einen Abschnitt je angelegtem Gerät und je Regal.',
      'Der Knopf „+ Drucker hinzufügen" ist deshalb weg: er wäre eine zweite Stelle gewesen, an der dieselbe Angabe steht. Wer einen zweiten Drucker anlegt, sieht ihn hier sofort — ohne Neuladen.',
      'Name und Modell eines Druckers kommen jetzt vom Gerät und werden hier nur angezeigt. Ohne angelegtes Gerät bleiben beide Felder änderbar, damit sich die Anlage auch vorher einmessen lässt.',
      'Wird ein Gerät gelöscht, verschwindet sein Abschnitt — und Regale, die ihm zugeordnet waren, werden wieder frei statt auf einen Drucker zu zeigen, den es nicht mehr gibt.',
      'Die Farm startet nicht mehr, wenn für den gewählten Drucker noch keine Positionen eingemessen sind und sie App-G-code fahren soll — vorher hätte sie die Koordinaten des ersten Druckers benutzt, also gegen die falsche Maschine gegriffen.',
    ],
    en: [
      'THE SECTIONS NOW FOLLOW THE CONFIGURATION. How many printers there are lives in the device list (Configuration → Devices) — just as the rack count lives in the rack configuration. The printer tab shows one section per configured device and per rack.',
      'The "+ Add printer" button is therefore gone: it would have been a second place holding the same fact. Create a second printer and it shows up here immediately — no reload.',
      'A printer\'s name and model now come from the device and are only displayed here. Without a device both fields stay editable, so the setup can be taught in beforehand.',
      'Deleting a device removes its section — and racks that were assigned to it are freed instead of pointing at a printer that no longer exists.',
      'The farm refuses to start when the selected printer has no taught positions yet and app G-code is enabled — previously it would have used the first printer\'s coordinates, i.e. reached for the wrong machine.',
    ],
  },
  {
    version: '1.1.9',
    de: [
      'ZWEITER DRUCKER MÖGLICH — und der Drucker-Tab ist komplett neu aufgebaut. Er heißt jetzt „Drucker & Regale", ist einspaltig, und ganz oben steht die Schiene mit dem ganzen Aufbau. Ein Klick auf ein Modul springt zu seinem Abschnitt.',
      'Jeder Drucker hat einen eigenen ausklappbaren Abschnitt mit den fünf Positionen (Tür auf, Tür zu, Vor Drucker fahren, Auswerfen, Einlegen) — je Operation mit eigener Geschwindigkeit, eigenem G-code und eigener Farm-Freigabe.',
      'Jedes Regal hat ebenfalls einen eigenen Abschnitt: X-Position, Y-Engage, Höhe von Fachboden 1, Fach-Abstand — und zu welchem Drucker es gehört. Regale dürfen also unterschiedlich gebaut sein.',
      'Alle Positionen sind jetzt ABSOLUT (die Zahl, die der Arm anfährt). Vorher war die Drucker-X eine Basis, zu der beim Fahren ein Regal-Versatz addiert wurde — ein zusätzliches Regal verschob damit still den Drucker. Das passiert nicht mehr.',
      'Deine eingemessenen Werte bleiben auf den Millimeter gleich: Beim ersten Öffnen wird die alte Form einmalig in die neue umgerechnet. Ein Test vergleicht den G-code aller Operationen über alle Regale und Fächer vorher/nachher.',
      'Die Auswahlliste „Drucker-Modell" links ist weg. Das Modell steht jetzt am Drucker selbst; „⤓ Werte aus Modell-Vorlage" übernimmt Y/Z und die Tür-Form der Vorlage und lässt die eingemessene X in Ruhe.',
      'Die Prüfung schaut jetzt jeden Drucker einzeln an (vorher nur den ersten) und meldet zwei Module an derselben Stelle. Bei mehreren Druckern steht in der Meldung, welcher gemeint ist.',
      'Der Farm-Zyklus fährt die Positionen des Druckers, mit dem er gestartet wurde. Gleichzeitig laufen weiterhin nicht zwei Drucker — das ist der nächste Schritt.',
    ],
    en: [
      'A SECOND PRINTER IS NOW POSSIBLE — and the printer tab has been rebuilt from scratch. It is called "Printers & racks", uses a single column, and the rail showing the whole setup sits right at the top. Clicking a module jumps to its section.',
      'Every printer gets its own collapsible section with the five positions (open door, close door, move to printer, eject, place) — each with its own speed, its own G-code and its own farm release.',
      'Every rack gets its own section too: X position, Y engage, height of shelf 1, slot spacing — and which printer it belongs to. Racks may therefore be built differently.',
      'All positions are now ABSOLUTE (the number the arm drives to). Before, the printer X was a base value with a rack offset added while driving — so adding a rack silently moved the printer. That no longer happens.',
      'Your taught values stay identical to the millimetre: on first open the old form is converted once. A test compares the G-code of every operation across every rack and slot, before and after.',
      'The "printer model" list on the left is gone. The model now lives on the printer itself; "⤓ Values from model template" takes Y/Z and the door shape from the template and leaves the measured X alone.',
      'The check now inspects every printer individually (previously only the first) and reports two modules in the same place. With several printers the message says which one it means.',
      'The farm cycle drives the positions of the printer it was started with. Two printers still do not run at the same time — that is the next step.',
    ],
  },
  {
    version: '1.1.8',
    de: [
      'FARM-LAYOUT UND DRUCKER SIND JETZT EINS. Der eigene Tab „Farm-Layout" ist weg — die Schienen-Ansicht sitzt direkt im Drucker-Tab unter den X-Feldern, aus denen sie entsteht.',
      'Grund: Jede X-Position stand zweimal in der App — im Drucker-Tab (Start-X + Versatz + Δ je Regal) und noch einmal als eigene X-Referenz je Modul im Farm-Layout. Beide wurden getrennt gepflegt und liefen auseinander. Schlimmer: der Test-Knopf im Drucker-Tab fuhr nach der einen Quelle, die Farm nach der anderen — derselbe Knopf konnte also unterschiedliche Positionen anfahren, ohne dass man sah, welcher Wert gilt.',
      'Jetzt gibt es genau EINE Quelle: die Drucker-Geometrie. Das Layout (Übersicht, Job-Verteilung, Regal → Drucker) wird daraus abgeleitet und kann gar nicht mehr abweichen.',
      'Die Schiene zeichnet direkt die Werte aus den Feldern daneben — schon beim Tippen, ohne Speichern. Regale, die näher am Endschalter stehen als der Andruck-Weg, werden rot markiert: dort ist Greifen und Ablegen unmöglich.',
      'Deine eingemessenen Positionen bleiben unverändert: Es gelten die Werte aus dem Drucker-Tab, mit denen du auch bisher getestet hast. Ein evtl. abweichender Wert aus der alten Layout-Seite wird verworfen. Namen und die Zuordnung Regal → Drucker bleiben erhalten.',
      'Alte Lesezeichen auf „/layout" landen automatisch im Drucker-Tab.',
    ],
    en: [
      'FARM LAYOUT AND PRINTER ARE NOW ONE. The separate "Farm layout" tab is gone — the rail view sits in the printer tab, right below the X fields it is built from.',
      'Reason: every X position existed twice in the app — in the printer tab (start X + offset + Δ per rack) and again as its own per-module X reference in the farm layout. Both were maintained separately and drifted apart. Worse: the test button in the printer tab used one source while the farm used the other — the same button could drive to different positions, with no way to see which value applied.',
      'There is now exactly ONE source: the printer geometry. The layout (overview, job distribution, rack → printer) is derived from it and can no longer disagree.',
      'The rail draws the values from the fields next to it — live while typing, no save needed. Racks closer to the endstop than the push distance are marked red: grabbing and storing are impossible there.',
      'Your taught positions stay unchanged: the values from the printer tab apply — the same ones you have been testing with. A diverging value from the old layout page is discarded. Names and the rack → printer assignment are kept.',
      'Old bookmarks to "/layout" now land in the printer tab.',
    ],
  },
  {
    version: '1.1.7',
    de: [
      'Die Geometrie-Prüfung sagt jetzt, WARUM ein Regal nicht gegriffen werden kann: Steht ein Regal näher am Endschalter als der Andruck-Weg, ist der Griff unmöglich — der Arm müsste hinter X 0 fahren. Bisher stand da nur „fährt auf X −25 mm"; jetzt steht der Grund und der nötige Mindestabstand dabei.',
      'Das erklärt auch den verwirrenden Unterschied: „Anfahren" funktioniert bei so einem Regal, „Greifen"/„Ablegen"/„Aus Magazin holen" nicht — Anfahren macht die Andruck-Bewegung gar nicht.',
      'Dasselbe für die andere Seite: Steht der Drucker zu nah an der oberen Achsgrenze, wird das jetzt vor dem Auswerfen/Einlegen gemeldet statt erst beim Abbruch.',
    ],
    en: [
      'The geometry check now says WHY a rack cannot be grabbed: if a rack sits closer to the endstop than the push distance, the grab is impossible — the arm would have to travel past X 0. It used to say only "moves to X −25 mm"; now it gives the reason and the required clearance.',
      'That also explains the confusing difference: "Approach" works for such a rack while "Grab"/"Store"/"Grab from magazine" do not — approach never makes the push move.',
      'Same for the other end: if the printer sits too close to the upper axis limit, that is now reported before ejecting/placing instead of only on abort.',
    ],
  },
  {
    version: '1.1.6',
    de: [
      'Andruck-Weg 0 fällt nicht mehr still durch: Steht „Andruck-Weg (mm)" im Drucker-Tab auf 0, greift der Arm NICHT — er fährt vor das Fach, hebt an und kommt leer zurück, ohne Fehlermeldung. Grund: genau diese X-Bewegung ist der Griff; bei 0 zielt sie auf die Stelle, an der der Arm schon steht.',
      'Die Geometrie-Prüfung meldet das jetzt als Hinweis — und zwar nur dann, wenn die gebaute Bewegung überhaupt benutzt wird (mit eigenem G-code für Greifen/Ablegen/Auswerfen/Einlegen ist der Wert bedeutungslos).',
      'Der Hilfetext am Feld war irreführend („0 = Greifpunkt = Start-X" klang nach einer normalen Einstellung) und sagt jetzt klar, was 0 bedeutet.',
    ],
    en: [
      'A push distance of 0 no longer slips through silently: with "Push distance (mm)" set to 0 in the printer tab the arm does NOT grab — it moves in front of the slot, lifts and comes back empty, without any error. Reason: that very X move IS the grab; at 0 it targets the spot the arm is already at.',
      'The geometry check now reports this as a notice — and only when the built-in move is actually used (with your own G-code for grab/store/eject/place the value is irrelevant).',
      'The field\'s help text was misleading ("0 = grab point = start X" read like a normal option) and now says plainly what 0 means.',
    ],
  },
  {
    version: '1.1.5',
    de: [
      'SPRACHE: Die Oberfläche folgt jetzt durchgängig der eingestellten Sprache. Vorher blieben etliche Stellen fest deutsch (oder fest englisch), egal was eingestellt war — 144 Texte fehlten schlicht in der Übersetzungstabelle und fielen still auf Deutsch zurück.',
      'Behoben: Das Geräte-Formular unter „Konfiguration → Geräte" stand als einzige Stelle fest auf ENGLISCH („Device Name", „IP Address", „Access Code", „Use TLS", „No devices configured") — auch in der deutschen Oberfläche.',
      'Übersetzt sind jetzt auch: Sequenz-Schritte, Trockenlauf, Fehlerstrategie, Drucker-Einstellungen, Wiederherstellungs-Hinweis nach Neustart, Push-Fehlermeldungen, Farbschema-Namen, AMS-Trefferqualität, Web-Push-Hinweise für iOS und die Fehlerseite der App.',
      'Der Sequenz-Editor nutzt endlich die englischen Bezeichnungen, die das Backend zu jeder Operation schon immer mitgeliefert hat („Grab from magazine" statt „Aus Magazin holen").',
      'Prüf-Meldungen aus dem Backend (Geometrie, Farm-Layout, Trockenlauf) sind übersetzbar geworden: Der Server kennt die eingestellte Sprache nicht — die steht im Browser — und schickt deshalb jetzt die Textvorlage samt Werten mit, statt einen fertigen deutschen Satz.',
      'Datum und Uhrzeit folgen der Sprache (englisch = 07/24/2026), vorher stand an mehreren Stellen fest „de-DE".',
      'Aufgeräumt: 71 doppelte Einträge in der Übersetzungstabelle entfernt — bei doppeltem Schlüssel gewann still der letzte. Ein Fall war widersprüchlich: „Übernehmen" heißt in der englischen Oberfläche jetzt überall „Apply" (vorher beim Geräte-Fund „Use").',
      'Neuer Test wacht darüber: Er sammelt alle übersetzbaren Texte aus Frontend UND Backend und schlägt fehl, sobald einer ohne englische Fassung dazukommt.',
    ],
    en: [
      'LANGUAGE: the interface now follows the selected language throughout. Before, plenty of places stayed German (or stayed English) no matter what was set — 144 strings were simply missing from the translation table and silently fell back to German.',
      'Fixed: the device form under "Configuration → Devices" was the one place hard-wired to ENGLISH ("Device Name", "IP Address", "Access Code", "Use TLS", "No devices configured") — even in the German interface.',
      'Now translated as well: sequence steps, dry run, error strategy, printer settings, the recovery notice after a restart, push error messages, colour-scheme names, AMS match quality, the iOS web-push hints and the app\'s error page.',
      'The sequence editor finally uses the English labels the backend has always shipped for every operation ("Grab from magazine" instead of "Aus Magazin holen").',
      'Check messages from the backend (geometry, farm layout, dry run) became translatable: the server does not know the selected language — that lives in the browser — so it now sends the text template plus its values instead of a finished German sentence.',
      'Date and time follow the language (English = 07/24/2026); several places were hard-wired to "de-DE".',
      'Cleanup: removed 71 duplicate entries from the translation table — with a duplicate key the last one silently won. One was contradictory: "Übernehmen" is now "Apply" everywhere in the English interface (it was "Use" on the device-discovery button).',
      'A new test guards this: it collects every translatable string from the frontend AND the backend and fails as soon as one arrives without an English version.',
    ],
  },
  {
    version: '1.1.4',
    de: [
      'Farm-Layout: Die Schiene wird jetzt so gezeichnet, wie das Gerät steht — X 0 (Home/Endschalter) RECHTS, wachsende X-Werte nach links. Vorher lief die Darstellung andersherum als die Maschine, man musste beim Einmessen im Kopf spiegeln.',
      'Die Modul-Liste steht in derselben Reihenfolge wie die Schiene (links = größtes X = Drucker, rechts = Home). Neu angelegte Module rutschen sofort an ihre Stelle, statt erst nach dem Speichern.',
    ],
    en: [
      'Farm layout: the rail is now drawn the way the machine actually stands — X 0 (home/endstop) on the RIGHT, growing X values towards the left. Before, the drawing ran opposite to the machine, so you had to mirror it in your head while teaching positions.',
      'The module list is in the same order as the rail (left = largest X = printer, right = home). Newly added modules jump to their place immediately instead of only after saving.',
    ],
  },
  {
    version: '1.1.3',
    de: [
      'ROADMAP-PHASE 4 „Mehrere Drucker & unterschiedliche Regale" — Printloom ist nicht mehr auf einen Drucker und gleichmäßige Regal-Abstände festgelegt.',
      'NEU Farm-Layout (eigener Tab): Drucker, Regale und der Home-Anker stehen als Module auf der X-Schiene, jedes mit seiner EIGENEN absoluten X-Position in mm. Bisher kam die Regal-Position aus einer Formel (gleicher Abstand für alle Regale) — damit war weder ein zweiter Drucker noch ein anders gebautes Regal möglich.',
      'Migration ohne Positionsänderung: Ein Klick erzeugt das Layout aus der bisherigen Konfiguration und übernimmt EXAKT die Werte, die die Formel liefert — inklusive der Δ-Korrekturen je Regal. Es verschiebt sich keine einzige Position, niemand muss neu einmessen. Wer nichts umstellt, für den bleibt alles wie es war.',
      'NEU Sperre: Das Layout ist standardmäßig gesperrt und lässt sich bei laufender Farm gar nicht erst entsperren — falsche X-Werte fahren den Arm gegen die Mechanik. Entsperren ist eine bewusste Handlung mit Rückfrage.',
      'Das Layout wird wie die Geometrie geprüft: Position unter 0 mm, über der Achsgrenze, zwei Module zu dicht beieinander, Regal ohne Drucker, zwei Module auf demselben Gerät.',
      'NEU Der OTTOeject ist als geteilte Ressource abgesichert: Jede Bewegung läuft durch eine Sperre, sodass zwei Drucker den Arm nicht gleichzeitig losschicken können. Wer wartet, steht in der Übersicht. Bei einem Drucker ändert sich dadurch nichts.',
      'NEU Job-Verteilung: Die Warteschlange lässt sich auf die Drucker verteilen — erst als Vorschau, dann übernehmen. Eine feste Zuweisung wird nie stillschweigend umgangen: passt der zugewiesene Drucker gerade nicht, wartet der Job, statt woanders zu landen. Verteilt wird nach frei/beschäftigt und Länge der Warteschlange, mit Begründung je Drucker.',
      'NEU Drucker-Übersicht in der Farm-Ansicht: Status je Drucker nebeneinander, freie Fächer, Warteschlange und wer gerade den Arm hat. Erscheint nur mit eingerichtetem Layout.',
    ],
    en: [
      'ROADMAP PHASE 4 "Multiple printers & different racks" — Printloom is no longer tied to one printer and evenly spaced racks.',
      'NEW Farm layout (own tab): printers, racks and the home anchor are modules on the X rail, each with its OWN absolute X position in mm. Rack positions used to come from a formula (same spacing for every rack), which allowed neither a second printer nor a differently built rack.',
      'Migration without moving anything: one click creates the layout from the existing configuration and adopts EXACTLY the values the formula produces — including the per-rack Δ corrections. Not a single position shifts, nobody has to re-teach. If you change nothing, everything stays as it was.',
      'NEW Lock: the layout is locked by default and cannot even be unlocked while the farm is running — wrong X values drive the arm into the mechanics. Unlocking is a deliberate action with a confirmation.',
      'The layout is checked like the geometry: position below 0 mm, above the axis limit, two modules too close together, a rack without a printer, two modules on the same device.',
      'NEW The OTTOeject is protected as a shared resource: every move goes through a lock, so two printers cannot send the arm off at the same time. Whoever is waiting is shown in the overview. With a single printer nothing changes.',
      'NEW Job distribution: the queue can be spread across the printers — preview first, then apply. A fixed assignment is never silently bypassed: if the assigned printer does not fit right now, the job waits instead of landing elsewhere. Distribution goes by free/busy and queue length, with a reason per printer.',
      'NEW Printer overview in the farm view: status per printer side by side, free slots, queue and who currently has the arm. Only appears once a layout is set up.',
    ],
  },
  {
    version: '1.1.2',
    de: [
      'ROADMAP-PHASE 3 „Dauerbetrieb, dem man wegläuft" — die Farm übersteht jetzt, was in echt passiert: Neustart, Update, Notaus, hängende Bewegung.',
      'WICHTIG Der Farm-Zustand überlebt einen Neustart. Bisher lag er nur im Speicher: Nach einem Container-Neustart — auch dem durch das EIGENE In-App-Update — druckte der Drucker weiter, während die Farm einfach weg war. Niemand wusste, ob eine Platte im Greifer hängt. Jetzt wird bei jedem Schritt mitgeschrieben, und beim nächsten Start meldet Printloom, welcher Job bei welchem Schritt unterbrochen wurde.',
      'Fortgesetzt wird bewusst NICHTS von allein: der Arm steht an unbekannter Stelle. Es kommt eine Meldung mit „was ist zu tun", die man quittiert — danach referenziert die nächste Bewegung automatisch zuerst.',
      'NEU Der Greifer-Zustand wird mitgeführt: leer / leere Platte / fertiger Druck, samt Herkunftsfach. Nach einem Abbruch ist das die einzige Information darüber, ob noch etwas am Arm hängt — sie steht jetzt in der Meldung.',
      'NEU Hängende Bewegungen werden erkannt: Meldet der OTTOeject eine Bewegung nicht innerhalb des Zeitlimits als beendet (einstellbar, Standard 180 s), gilt sie als hängend. Vorher lief das in einen nackten „Network Error", ohne dass jemand merkte, dass der Arm steht. Neue Fehlerstrategie „Bewegung hängt" (Standard: pausieren, danach denselben Job erneut versuchen).',
      'NEU Nach Notaus, Force-Reset oder hängender Bewegung gilt die Position des Arms als unbekannt — die nächste Bewegung fährt automatisch erst eine Referenzfahrt, statt von einer falschen Annahme loszufahren.',
      'NEU Drucker-Fehler-Historie (Historie-Tab): jeder HMS-Code mit Zeitstempel, Schweregrad, Klartext, ausgeführter Strategie und betroffenem Job — auch die ignorierten. Bisher standen sie nur im Live-Log und waren nach einem Neustart weg, also genau dann, wenn man nachschlagen will, ob ein Fehler schon einmal auftrat.',
    ],
    en: [
      'ROADMAP PHASE 3 "Unattended operation you can walk away from" — the farm now survives what actually happens: restart, update, emergency stop, stuck move.',
      'IMPORTANT The farm state survives a restart. It used to live only in memory: after a container restart — including the one triggered by Printloom’s OWN in-app update — the printer kept printing while the farm was simply gone. Nobody knew whether a plate was still in the gripper. Now the state is written on every step, and on the next start Printloom reports which job was interrupted at which step.',
      'Nothing resumes on its own, deliberately: the arm is at an unknown position. You get a message with what to check, acknowledge it — and the next move homes first automatically.',
      'NEW The gripper state is tracked: empty / empty plate / finished print, including the source slot. After an abort that is the only information about whether something is still attached to the arm — and it is now in the message.',
      'NEW Stuck moves are detected: if the OTTOeject does not report a move as finished within the time limit (configurable, default 180 s), it counts as stuck. Previously this ran into a bare "network error" without anyone noticing that the arm had stopped. New error strategy "move is stuck" (default: pause, then retry the same job).',
      'NEW After an emergency stop, force reset or stuck move the arm position counts as unknown — the next move homes first instead of starting from a wrong assumption.',
      'NEW Printer error history (History tab): every HMS code with timestamp, severity, plain text, the strategy applied and the affected job — including the ignored ones. Previously they only appeared in the live log and were gone after a restart, exactly when you want to look up whether an error occurred before.',
    ],
  },
  {
    version: '1.1.1',
    de: [
      'ROADMAP-PHASE 2 „Einrichten ohne Rätselraten" — die Erstinbetriebnahme kommt jetzt ohne Zahlenraten aus.',
      'NEU Einmess-Assistent (📐 an jeder Positions-Karte im Drucker-Tab): Position anfahren, mit Pfeilen in 0,1–10-mm-Schritten justieren, „Hierher übernehmen" — Printloom rechnet den Wert aus der echten Ist-Position. Jeder Schritt wird vorher gegen die Achsgrenzen geprüft und gar nicht erst gesendet, wenn er aus der Achse führt.',
      'Beim Regal misst man nur Fach 1 in Regal 1 ein — Start-X, Y-Engage und Fachhöhe folgen daraus, die übrigen Fächer und Regale rechnet Printloom.',
      'NEU Trockenlauf (Setup-Assistent, letzter Schritt): spielt die ganze Sequenz durch, OHNE etwas an Drucker oder OTTOeject zu senden. Zeigt je Schritt das Ziel-Fach, woher die leere Platte käme und ob eine Bewegung aus der Achse fahren würde.',
      'Das Drucker-Modell wird jetzt wirklich genutzt: passt die gewählte Geometrie-Vorlage nicht zum angelegten Drucker, kommt eine Warnung mit Ein-Klick-Korrektur. Die Kalibrierung wird nur noch bei Modellen angeboten, die sie annehmen (X1-Serie) — beim P1S/A1 stand der Knopf da und tat nichts. Für Modelle ohne Vorlage (A1 mini, H2D) steht dort der Hinweis, die Positionen einzumessen, statt geratener Werte.',
      'NEU Bauart-Paket: Wer im Setup sein Modell wählt, bekommt die passende Geometrie-Vorlage automatisch — und bei einem offenen Drucker (P1P/A1) fallen die Tür-Schritte aus der Sequenz, statt ins Leere zu laufen.',
      'Achsgrenzen lassen sich jetzt direkt im Setup-Assistenten vom Gerät holen (bisher nur im Drucker-Tab).',
      'Der Einrichtungs-Status prüft vier Punkte mehr: Geometrie plausibel, Achsgrenzen bekannt, Sequenz vorhanden, leere Platten bereit.',
      'Sprachwahl ist der erste Schritt im Assistenten — alles Weitere steht dann schon in der eigenen Sprache.',
      'NEU „Was ist neu": nach einem Update kommt die Änderungsliste einmal von selbst. Bei einer Neuinstallation bewusst nicht.',
      'FEHLER BEHOBEN: Der letzte Schritt des Setup-Assistenten war leer — Homing, Status und Abschluss hingen fälschlich am Regal-Schritt (seit dem Komponenten-Schritt in v1.0.158).',
    ],
    en: [
      'ROADMAP PHASE 2 "Setup without guesswork" — first-time setup no longer requires guessing numbers.',
      'NEW teach-in assistant (📐 on every position card in the Printer tab): move to the position, adjust with arrows in 0.1–10 mm steps, "use this position" — Printloom derives the value from the real current position. Every step is checked against the axis limits up front and is not sent at all if it would leave the axis.',
      'For the rack you only teach in slot 1 of rack 1 — start X, Y engage and slot height follow from it, Printloom computes the other slots and racks.',
      'NEW dry run (setup wizard, last step): walks the whole sequence WITHOUT sending anything to the printer or OTTOeject. Shows the target slot per step, where the empty plate would come from and whether a move would leave the axis.',
      'The printer model is now actually used: if the selected geometry template does not match the configured printer, you get a warning with a one-click fix. Calibration is only offered for models that accept it (X1 series) — on the P1S/A1 the button was there and did nothing. Models without a template (A1 mini, H2D) now say "teach in the positions" instead of showing guessed values.',
      'NEW build package: choosing your model in the setup wizard applies the matching geometry template automatically — and on an open printer (P1P/A1) the door steps drop out of the sequence instead of running into nothing.',
      'Axis limits can now be read from the device right in the setup wizard (previously only in the Printer tab).',
      'The setup status checks four more points: geometry plausible, axis limits known, sequence present, empty plates ready.',
      'Language is the first step in the wizard — everything after it is already in your language.',
      'NEW "What’s new": after an update the change list appears once by itself. Deliberately not on a fresh install.',
      'BUG FIX: the last step of the setup wizard was empty — homing, status and finish were wrongly attached to the rack step (since the components step in v1.0.158).',
    ],
  },
  {
    version: '1.0.163',
    de: [
      'NEU im Aufbau OHNE Magazin („alle Fächer = Lagerfächer"): In der Farm-Ansicht markierst du jetzt je Fach mit ▭, ob dort eine leere Platte liegt. Der Knopf erscheint NUR in dieser Bauart — mit Magazin bleibt es beim Magazin-Zähler.',
      '„Platte holen" nimmt die Platte aus einem markierten Fach, immer das oberste zuerst — so muss der Arm nie über eine noch liegende Platte hinweg. Nach dem Griff verschwindet die Markierung automatisch.',
      'Der fertige Druck wird immer in ein Fach OHNE Platte gelegt. Markierte Fächer sind als Ablageziel gesperrt, sonst käme der Druck auf eine liegende Platte.',
      'Nimmst du einen fertigen Druck aus dem Regal, gilt das Fach wieder als „Leerplatte liegt drin" — du legst die abgeräumte Platte ja zurück. Nimmst du sie mit, klickst du die Markierung weg.',
      'Vorher war nur eine ANZAHL je Regal bekannt und Printloom nahm an, die Platten lägen lückenlos in den untersten Fächern. Lücken oder ein Nachlegen in der Mitte führten dadurch zum Griff ins falsche Fach. Bestehende Aufbauten übernehmen die alte Annahme einmalig, danach zählt deine Markierung.',
      'Warnung, wenn in jedem freien Fach eine leere Platte liegt — dann bleibt kein Ziel für den fertigen Druck übrig.',
      'Die Beschreibungen der beiden Bauarten im Setup-Assistenten gab es nur auf Deutsch; sie sind jetzt auch auf Englisch da.',
    ],
    en: [
      'NEW for the setup WITHOUT a magazine ("all slots = storage"): in the farm view you now mark per slot with ▭ whether an empty plate is in it. The button appears ONLY in this build — with a magazine the magazine counter stays.',
      '"Grab plate" takes the plate from a marked slot, always the topmost one first — so the arm never has to travel over a plate that is still lying there. After the grab the marker clears itself.',
      'The finished print always goes into a slot WITHOUT a plate. Marked slots are blocked as a target, otherwise the print would land on a lying plate.',
      'Taking a finished print out of the rack marks that slot as holding an empty plate again — you do put the cleared plate back. If you take it with you, just unmark it.',
      'Previously only a COUNT per rack was known and Printloom assumed the plates sat gap-free in the lowest slots. Gaps, or refilling in the middle, made it grab the wrong slot. Existing setups adopt the old assumption once; after that your marking counts.',
      'Warning when every free slot holds an empty plate — no target would be left for the finished print.',
      'The descriptions of the two builds in the setup wizard existed only in German; they are now available in English too.',
    ],
  },
  {
    version: '1.0.162',
    de: [
      'NEU Plausibilitätsprüfung der Geometrie (Drucker-Tab → „🛡 Plausibilität & Achsgrenzen"): Printloom rechnet jede Bewegung vorab durch und meldet, wenn eine Position aus der Achse fährt — mit Achse, Wert und Grenze. Vorher nahm die Geometrie jede Zahl an, und ein Tippfehler (X 4250 statt 425) fiel erst auf, wenn der Arm schon fuhr.',
      'Neu „⤓ Grenzen vom Gerät holen": liest die echten Achsgrenzen aus Klipper. Sind sie bekannt, wird eine Bewegung außerhalb der Achse GAR NICHT gesendet — vorher brach Klipper sie mitten im Ablauf ab, womöglich mit Platte im Greifer. Solange die Grenzen fehlen, wird nur „unter 0 mm" geprüft (Endschalter) — wer seine X-Schiene verlängert hat, wird also nicht ausgebremst.',
      'Geprüft werden außerdem unmögliche Werte: kein Höhenschritt zwischen den Fächern, mehrere Regale ohne Abstand, Greif-Y hinter der Rückzugsposition.',
      'NEU Drucker-Modell am Gerät (Konfiguration → Geräte und im Setup-Assistenten): X1/X1C/X1E, P1P/P1S, A1/A1 mini, H2D. Damit ist das Kamera-Protokoll eindeutig, statt es über einen Netzwerk-Test zu erraten. Bestehende Geräte werden beim Update automatisch aus der Seriennummer vorbelegt; ohne Angabe erkennt Printloom die Kamera weiter selbst.',
      'Die Netzwerk-Suche schlägt das Modell jetzt gleich mit vor.',
      'Für Entwickler: die automatischen Tests im Repo sind von 46 auf 174 gewachsen (Achsprüfung, Platten-Quelle mit/ohne Magazin, Kamera-Protokolle, Kamera-Hub, Online-Opt-in, Diagnose-Redaction, Modell-Erkennung, DB-Migration). Sie laufen bei jedem Push — vorher war ein Teil davon nur einmalig von Hand geprüft.',
    ],
    en: [
      'NEW geometry plausibility check (Printer tab → "🛡 Plausibility & axis limits"): Printloom now computes every move up front and reports positions that leave the axis — naming axis, value and limit. Previously the geometry accepted any number, and a typo (X 4250 instead of 425) only surfaced once the arm was already moving.',
      'New "⤓ Read limits from device": fetches the real axis limits from Klipper. Once known, a move outside the axis is NOT sent at all — previously Klipper aborted it mid-sequence, possibly with a plate in the gripper. While the limits are unknown, only "below 0 mm" is rejected (endstop), so anyone who extended their X rail is not held back.',
      'Impossible values are flagged too: no height step between slots, several racks without spacing, grab Y behind the retract position.',
      'NEW printer model on the device (Configuration → Devices and in the setup wizard): X1/X1C/X1E, P1P/P1S, A1/A1 mini, H2D. This makes the camera protocol unambiguous instead of guessing it via a network probe. Existing devices are pre-filled from their serial number on update; without a model, Printloom keeps detecting the camera itself.',
      'Network discovery now suggests the model as well.',
      'For developers: the automated tests in the repo grew from 46 to 174 (axis check, plate source with/without magazine, camera protocols, camera hub, online opt-in, diagnostics redaction, model detection, DB migration). They run on every push — before, part of this was only verified once by hand.',
    ],
  },
  {
    version: '1.0.161',
    de: [
      'Entfernt: Die Einstellung „Abgelöste Teile überspringen" ist wieder raus. Das Feld steckt zwar im Datenstrom des Druckers, ist aber KEINE Einstellung, die man am Bambu-Display umschaltet — die Beschreibung in Printloom war irreführend.',
      'Aufgeräumt: die relative Zeitangabe („vor 5 Min.") lag doppelt im Code und sitzt jetzt an einer Stelle.',
    ],
    en: [
      'Removed: the "skip detached objects" setting is gone again. The field does appear in the printer’s data stream, but it is NOT a setting you toggle on the Bambu display — the description in Printloom was misleading.',
      'Cleanup: the relative time label ("5 min ago") existed twice in the code and now lives in one place.',
    ],
  },
  {
    version: '1.0.160',
    de: [
      'Die Bibliothek ist jetzt ein eigener Tab in der Seitenleiste (statt eines kleinen Blocks in System) und zeigt zu jedem Eintrag alle Daten: Autor, Version, Beschreibung, Art (Sprachpaket/Profil/Sequenz), Kennung und Quelle.',
      'Filter je Art mit Anzahl (Alle / Sprachen / Profile / Sequenzen) und Suche über Name, Autor und Beschreibung.',
      'Vorschau zeigt vorab eine Kurz-Statistik des Inhalts — z. B. „Sprachcode fr · 42 Übersetzungen" oder „7 Schritte" — und bei Sprachpaketen, unter welchem Sprachcode wirklich installiert wird (der kann vom Katalog-Namen abweichen). Übernommen wird weiterhin nur nach Bestätigung; Sequenzen behalten ihren Warnhinweis.',
      'Ist die Bibliothek nicht freigeschaltet, zeigt der Tab nur einen Hinweis und ruft NICHTS ab — mit direktem Weg zu den Online-Diensten.',
      'Aufgeräumt: In System steht jetzt nur noch der Verweis auf den Tab, damit es nicht zwei Ansichten für dasselbe gibt.',
    ],
    en: [
      'The library is now its own tab in the sidebar (instead of a small block in System) and shows all data per entry: author, version, description, kind (language pack/profile/sequence), ID and source.',
      'Per-kind filter with counts (All / Languages / Profiles / Sequences) plus search across name, author and description.',
      'The preview now shows a short content summary up front — e.g. "language code fr · 42 translations" or "7 steps" — and for language packs which language code will actually be installed (it can differ from the catalogue name). Applying still requires confirmation; sequences keep their warning.',
      'If the library is not enabled, the tab only shows a notice and fetches NOTHING — with a direct link to the online services.',
      'Cleanup: System now only links to the tab, so there are no longer two views for the same thing.',
    ],
  },
  {
    version: '1.0.159',
    de: [
      'NEU „Online-Dienste" (System): Printloom verbindet sich jetzt NUR noch nach ausdrücklicher Freigabe nach außen. Standardmäßig ist alles AUS — dann geht kein einziger Request an einen Server außerhalb deines Netzwerks, und die App funktioniert vollständig offline.',
      'WICHTIG: Die Update-Prüfung lief bisher ungefragt automatisch (beim Start und alle 10 Minuten an GitHub/ghcr). Sie heißt jetzt „Update-Prüfung im Internet", ist standardmäßig AUS und läuft nur, wenn du sie einschaltest. Von Hand prüfen kannst du jederzeit mit „Jetzt prüfen (einmalig)".',
      'Vor der ersten Aktivierung kommt ein Hinweis, der genau benennt, mit welchem Server verbunden wird, dass nur gelesen wird und dass keine Drucker-Daten, Dateinamen, Zugangsdaten oder Nutzungsstatistiken gesendet werden. Widerrufen (inkl. Löschen des Zwischenspeichers) geht jederzeit mit einem Klick.',
      'NEU „Bekannte Probleme & Hinweise": zeigt Warnungen zur laufenden Version — so erfährst du von einem Fehler, ohne auf ein Update zu warten. Wird lokal zwischengespeichert (6 h) und ist ohne Netz nie eine Fehlerwand.',
      'NEU „Sprachpakete & Bibliothek": Katalog mit Sprachpaketen, Drucker-Profilen und Sequenzen. Inhalte werden IMMER erst als Vorschau gezeigt und nur nach deiner Bestätigung übernommen — bei Sequenzen zusätzlich mit Warnhinweis, weil sie echte Mechanik bewegen.',
      'NEU „Diagnose-Paket" (System): erzeugt eine ZIP mit Konfiguration, Geometrie, Sequenzen, Versions-Infos und den letzten Log-Zeilen zum Verschicken an den Support. Access-Codes, Tokens und Passwörter werden dabei automatisch entfernt (rekursiv anhand der Feldnamen) — Druckdateien und Kamerabilder sind nicht enthalten. Es wird nichts automatisch hochgeladen.',
    ],
    en: [
      'NEW "Online services" (System): Printloom now only connects to the outside after explicit consent. Everything is OFF by default — then not a single request goes to any server outside your network, and the app works fully offline.',
      'IMPORTANT: the update check previously ran automatically without asking (at startup and every 10 minutes, to GitHub/ghcr). It is now called "Check for updates online", is OFF by default and only runs if you enable it. You can always check manually via "Check now (one-off)".',
      'Before the first activation a notice states exactly which server is contacted, that data is only read, and that no printer data, file names, credentials or usage statistics are sent. Revoking (including clearing the cache) is one click away at any time.',
      'NEW "Known issues & notices": shows warnings about your running version — so you hear about a bug without waiting for an update. Cached locally (6 h) and never an error wall when offline.',
      'NEW "Language packs & library": a catalogue of language packs, printer profiles and sequences. Content is ALWAYS shown as a preview first and only applied after you confirm — sequences additionally carry a warning, because they drive real mechanics.',
      'NEW "Diagnostics package" (System): creates a ZIP with configuration, geometry, sequences, version info and the last log lines to send to support. Access codes, tokens and passwords are stripped automatically (recursively, by field name) — print files and camera images are not included. Nothing is uploaded automatically.',
    ],
  },
  {
    version: '1.0.158',
    de: [
      'Setup-Assistent: neuer erster Schritt „Komponenten" — du wählst mit Beschreibung aus, WAS du gebaut hast (Regal-Halterung Standard/Kompakt, oberstes Fach als Magazin oder Lagerfach). Daraus setzt Printloom die Grundkonfiguration: Fächer je Regal, Magazin-Fach, Z-Schritt und Fachhöhe. Standard-Halterung = 7 Positionen mit 55 mm Abstand, Kompakt = 10 Positionen mit 25 mm.',
      'Ablauf passt sich dem Aufbau an: MIT Magazin holt die Farm den Nachschub wie bisher aus dem Magazin-Fach. OHNE Magazin (alle Fächer = Lagerfächer) liegen die leeren Platten schon in den Fächern — die Farm greift sich eine von OBEN nach unten heraus (normaler Fach-Griff statt Magazin-Griff) und legt den fertigen Druck dort wieder ab. Fächer, in denen noch eine leere Platte liegt, werden nie als Ablageziel vergeben (Kollisionsschutz).',
      'Der Z-Schritt wird jetzt als gemessener Abstand von Fach zu Fach eingegeben (Standard 55 mm, Kompakt 25 mm) statt als interner slot_gap — die Umrechnung macht Printloom.',
      'Setup-Assistent ist aus der Seitenleiste in „System → Einrichtung" gewandert (einmalige Einrichtung, kein Alltags-Tab). Am Ende führt er direkt auf die Drucker-Seite („Drucker einrichten") statt nur „Fertig" zu sagen.',
      'Drucker-Seite: neuer Knopf „⌂ Bett homen" neben dem Bett-Z-Feld (G28) — referenziert die Achsen neu, wenn die Z-Höhe nicht mehr stimmt.',
      'Drucker-Steuerung richtet sich nach dem gewählten Modell: Bett-Fahrt/Homing und Einstellungen erscheinen nur bei Bambu-Lab-Modellen (nur die kann Printloom per MQTT erreichen); bei Fremdmodellen steht dort ein klarer Hinweis statt toter Knöpfe.',
      'NEU für Bambu Lab: Panel „Drucker-Einstellungen" direkt unter den Controls — Erste-Schicht-Prüfung, Spaghetti-Erkennung, Bauplatten-Erkennung, KI-Überwachung, abgelöste Teile überspringen, Druckgeschwindigkeit (Leise/Standard/Sport/Ludicrous), Auto-Recovery, Kammerlicht und die große Kalibrierung (~16 Min, einzeln wählbar). Damit muss man für diese Einstellungen nicht mehr an den Drucker.',
    ],
    en: [
      'Setup wizard: new first step "Components" — you pick, with descriptions, WHAT you built (rack holder standard/compact, top slot as magazine or storage). Printloom derives the base configuration from it: slots per rack, magazine slot, Z pitch and slot height. Standard holder = 7 positions at 55 mm spacing, compact = 10 positions at 25 mm.',
      'The workflow adapts to your build: WITH a magazine the farm takes fresh plates from the magazine slot as before. WITHOUT a magazine (all slots = storage) the empty plates already sit in the slots — the farm grabs one from the TOP downwards (normal slot grab instead of magazine grab) and puts the finished print back there. Slots that still hold an empty plate are never assigned as a drop target (collision safety).',
      'The Z pitch is now entered as the measured slot-to-slot distance (standard 55 mm, compact 25 mm) instead of the internal slot_gap — Printloom does the conversion.',
      'The setup wizard moved from the sidebar into "System → Setup" (one-time setup, not an everyday tab). At the end it now leads straight to the printer page ("Set up printer") instead of just saying "Done".',
      'Printer page: new "⌂ Home bed" button next to the bed-Z field (G28) — re-references the axes when the Z height is off.',
      'Printer controls now follow the selected model: bed move/homing and settings only appear for Bambu Lab models (the only ones Printloom can reach via MQTT); other models show a clear note instead of dead buttons.',
      'NEW for Bambu Lab: a "Printer settings" panel right below the controls — first-layer inspection, spaghetti detection, build plate detection, AI monitoring, skip detached objects, print speed (silent/standard/sport/ludicrous), auto-recovery, chamber light and the full calibration (~16 min, individually selectable). No more walking to the printer for these.',
    ],
  },
  {
    version: '1.0.157',
    de: [
      'Drucker-Kamera funktioniert jetzt auch für P1P/P1S und A1/A1 mini. Diese Modelle haben (anders als der X1C) keinen RTSP-Stream — Printloom spricht jetzt ihr Port-6000-Kameraprotokoll. Hinweis: Der P1S/A1 liefert nur langsame Standbilder (~1–wenige Bilder/s, Hardware-Limit), kein flüssiges Video wie beim X1C.',
      'Das Kamera-Backend wird pro Drucker automatisch erkannt (X1-Serie → RTSPS, P1/A1 → Port 6000). In „Konfiguration & Kameras" lässt sich der Kamera-Typ pro Drucker auch manuell festlegen (Automatisch / X1 / P1·A1 / Aus), falls die Erkennung mal danebenliegt.',
      'Aufräumen unter der Haube: Die geteilte Kamera-Hub-Logik (ein Stream pro Drucker, Verteilung an alle Zuschauer, Leerlauf-Stopp) ist jetzt protokoll-unabhängig und wird von beiden Kamera-Wegen genutzt.',
    ],
    en: [
      'The printer camera now works for P1P/P1S and A1/A1 mini too. Unlike the X1C these models have no RTSP stream — Printloom now speaks their port-6000 camera protocol. Note: the P1S/A1 only delivers slow stills (~1–a few frames/s, a hardware limit), not smooth video like the X1C.',
      'The camera backend is auto-detected per printer (X1 series → RTSPS, P1/A1 → port 6000). In "Configuration & cameras" you can also set the camera type per printer manually (Auto / X1 / P1·A1 / Off) in case detection gets it wrong.',
      'Under-the-hood cleanup: the shared camera-hub logic (one stream per printer, fanned out to all viewers, idle stop) is now protocol-agnostic and used by both camera paths.',
    ],
  },
  {
    version: '1.0.156',
    de: [
      'Release-Kanal ist jetzt ein kompakter Umschalter (Latest ↔ Beta). Auf Beta erscheint eine deutliche Warnung: Beta ist NICHT stabil, Nutzung auf eigene Gefahr, vorher Backup machen.',
      'Backup & Restore sichert jetzt WIRKLICH alles — zusätzlich: Drucker-Geometrie (X-Positionen je Regal/Drucker & G-code-Overrides), Profile und den globalen Kamera-Schalter. Bestehende Sicherungen bleiben kompatibel.',
      'Auto Farm: Ist die letzte Platte gedruckt und die Warteschlange leer, PARKT der OTTOeject jetzt (statt vor dem Regal stehen zu bleiben). Kommt später ein neuer Job dazu, wird zuerst neu gehomt (Klipper kann in der Wartezeit die Motoren abschalten) und dann weitergemacht.',
      'Historie: Neuer Knopf „+ Warteschlange" — legt das gedruckte Modell direkt wieder in die Auto-Farm-Queue.',
      'Behoben: Nach einem Seitenwechsel/Tab-Wechsel wurde der Drucker-Status im Header manchmal nicht angezeigt (bis zum Reload) — er wird jetzt bei Navigation und beim Zurückkehren zum Tab sofort aufgefrischt.',
      'Dashboard-Layout: Panels füllen ihre Rasterzelle jetzt vollständig aus — nebeneinander liegende Panels sind dadurch gleich hoch.',
    ],
    en: [
      'The release channel is now a compact toggle (Latest ↔ Beta). On Beta a clear warning appears: Beta is NOT stable, use at your own risk, back up first.',
      'Backup & Restore now really saves everything — additionally: printer geometry (per-rack/printer X positions & G-code overrides), profiles and the global camera switch. Existing backups stay compatible.',
      'Auto Farm: once the last plate is printed and the queue is empty, the OTTOeject now PARKS (instead of staying in front of the rack). When a new job is added later, it re-homes first (Klipper may power the motors down while idle) and then continues.',
      'History: new "+ Queue" button — puts the printed model straight back into the Auto Farm queue.',
      'Fixed: after switching page/tab the printer status in the header sometimes did not show (until reload) — it now refreshes immediately on navigation and when returning to the tab.',
      'Dashboard layout: panels now fill their grid cell completely — side-by-side panels are therefore equal height.',
    ],
  },
  {
    version: '1.0.155',
    de: [
      'Crash-Warnung in der Datei-Bibliothek: Ein rotes „!" erscheint an Modellen, deren G-code den OTTOeject-Arm rammen würde — geprüft wird der GESAMTE G-code (inkl. Verfahrwege): ragt oberhalb von 30 mm Höhe ein X-Wert in den seitlichen 10-mm-Randstreifen (links 0–10 mm oder rechts X_max−10 mm), gilt der Druck als riskant. Klick auf das „!" zeigt den konkreten Trefferpunkt (Z/X) und was zu tun ist. Bei Multi-Plate-Dateien werden alle Platten geprüft.',
      'Warteschlange: Fertige Jobs werden jetzt wirklich ausgeblendet (mit Zähler „N fertig — ausgeblendet" und Umschalter zum Einblenden).',
      'Neuer Tab „Historie": alle abgeschlossenen Druck-Jobs mit Datum, Anfangs- und End-Uhrzeit, Dauer, Modell (inkl. Platte), Fach und Status (Fertig/Fehler/Geborgen).',
    ],
    en: [
      'Crash warning in the file library: a red "!" appears on models whose G-code would hit the OTTOeject arm — the ENTIRE G-code is checked (incl. travel moves): if above 30 mm height any X value reaches into the 10 mm side margin (left 0–10 mm or right X_max−10 mm), the print is flagged risky. Clicking the "!" shows the exact hit point (Z/X) and what to do. Multi-plate files check every plate.',
      'Queue: finished jobs are now actually hidden (with a "N done — hidden" counter and a toggle to show them).',
      'New "History" tab: all completed print jobs with date, start and end time, duration, model (incl. plate), slot and status (Done/Error/Recovered).',
    ],
  },
  {
    version: '1.0.154',
    de: [
      'Netzwerk-Suche: Fehler „_.trim is not a function" beim Start der Suche behoben (der Klick übergab versehentlich das Event statt des Subnetzes).',
      'Netzwerk-Suche: Bereits angelegte Geräte werden nicht mehr als Fund angeboten — abgeglichen per IP UND Seriennummer (ein umgezogener Drucker mit neuer IP taucht so nicht doppelt auf).',
    ],
    en: [
      'Network discovery: fixed the "_.trim is not a function" error when starting a scan (the click accidentally passed the event instead of the subnet).',
      'Network discovery: already-added devices are no longer offered as a result — matched by IP AND serial number (a printer that moved to a new IP no longer shows up twice).',
    ],
  },
  {
    version: '1.0.153',
    de: [
      'Netzwerk-Suche in Docker korrigiert: Bisher meldete die Suche im Docker-Bridge-Netz fälschlich eine Docker-interne Adresse (z. B. 172.18.0.2) als Drucker. Jetzt erkennt Printloom die Bridge, scannt das nutzlose Docker-Netz nicht mehr und blendet die eigene Container-Adresse aus. Stattdessen erscheint ein Feld, in dem du dein echtes LAN-Subnetz (z. B. 192.168.1) eingibst — damit wird das richtige Netz gescannt (per Docker-Routing erreichbar), auch ohne „network_mode: host".',
    ],
    en: [
      'Fixed network discovery in Docker: previously the scan in a Docker bridge network wrongly reported a Docker-internal address (e.g. 172.18.0.2) as a printer. Printloom now detects the bridge, no longer scans the useless Docker network and hides its own container address. Instead a field appears where you enter your real LAN subnet (e.g. 192.168.1) — that scans the correct network (reachable via Docker routing), even without "network_mode: host".',
    ],
  },
  {
    version: '1.0.152',
    de: [
      'Magazin-Sollzahl fest je Rack: In Konfiguration → Regal legst du „Platten pro Magazin" jetzt als FESTE Sollzahl fest (z. B. 4+4+4). Beim Entnehmen aller Platten und beim Reset/Auffüllen stellt sich das Magazin wieder exakt auf diese Ursprungszahl — vorher konnte es je nach Verlauf schief stehen (z. B. 3/6/3) und bis zur Fachzahl (6) hochlaufen.',
      'Magazin-Badge im Regal (oben links) zeigt jetzt die konfigurierte Maximalzahl (z. B. 11/12) statt der theoretischen Fach-Kapazität (11/18).',
    ],
    en: [
      'Fixed magazine target per rack: in Configuration → Rack you now set "Plates per magazine" as a FIXED target (e.g. 4+4+4). When you remove all plates and on reset/refill the magazine returns to exactly this original number — previously it could end up uneven (e.g. 3/6/3) and climb up to the slot count (6).',
      'The rack magazine badge (top left) now shows the configured maximum (e.g. 11/12) instead of the theoretical slot capacity (11/18).',
    ],
  },
  {
    version: '1.0.151',
    de: [
      'Netzwerk-Suche für Drucker: Im Setup-Assistenten (Schritt Drucker & OTTOeject) und in Konfiguration → Geräte gibt es jetzt „🔍 Netzwerk durchsuchen". Bambu-Drucker werden per SSDP gefunden (IP, Name UND Seriennummer werden direkt übernommen — wie in OrcaSlicer); Klipper/OTTOeject per Moonraker-Scan inkl. Hostname. Ein Klick füllt das Formular vor, nur der Access-Code wird noch selbst eingetragen (der wird aus Sicherheitsgründen nie mitgesendet). Hinweis: In Docker-Bridge-Netzen erreichen SSDP-Broadcasts den Container nicht — dort greift ein Port-Scan-Fallback (Drucker mit IP, Seriennummer dann manuell) oder man nutzt „network_mode: host".',
      'Neue Geräte-Option „🌀 Bauraumlüftung dauerhaft aus" (bei Bambu-Druckern, Konfiguration → Geräte): Ist sie aktiv, prüft Printloom im 5-Sekunden-Takt über die bestehende MQTT-Verbindung, ob der Bauraumlüfter (P3) läuft, und schaltet ihn aus, sobald er anläuft. Standardmäßig aus — nichts ändert sich ohne dein Zutun.',
    ],
    en: [
      'Network discovery for printers: the setup wizard (printer & OTTOeject steps) and Configuration → Devices now have "🔍 Scan network". Bambu printers are found via SSDP (IP, name AND serial number are filled in directly — like OrcaSlicer); Klipper/OTTOeject via a Moonraker scan including hostname. One click pre-fills the form; you only add the access code yourself (it is never broadcast for security). Note: in Docker bridge networks SSDP broadcasts do not reach the container — there a port-scan fallback applies (printer with IP, serial then manual) or use "network_mode: host".',
      'New device option "🌀 Keep chamber fan off" (for Bambu printers, Configuration → Devices): when enabled, Printloom checks every 5 seconds over the existing MQTT connection whether the chamber fan (P3) is running and turns it off as soon as it starts. Off by default — nothing changes unless you enable it.',
    ],
  },
  {
    version: '1.0.150',
    de: [
      'Auto-Farm-Warteschlange: Bei benannten Platten zeigt das Badge jetzt Name UND Plattenzahl („Name · 1/12") statt nur des Namens.',
      'Der Schalter „Kamera komplett deaktivieren" (Energiesparmodus) ist von System zu Konfiguration & Kameras (Tab „Kameras") umgezogen. NEU: Bei Neuinstallationen ist die Kamera jetzt standardmäßig komplett deaktiviert (kein ffmpeg) — wer das Live-Bild will, schaltet sie dort einmalig ein. Bestehende Installationen behalten beim Update ihren bisherigen Stand (Kamera bleibt an).',
    ],
    en: [
      'Auto Farm queue: for named plates the badge now shows name AND plate count (“name · 1/12”) instead of the name alone.',
      'The “disable camera completely” switch (power-saving mode) moved from System to Configuration & Cameras (“Cameras” tab). NEW: on fresh installations the camera is now completely disabled by default (no ffmpeg) — enable it there once if you want the live view. Existing installations keep their current state on update (camera stays on).',
    ],
  },
  {
    version: '1.0.149',
    de: [
      'Multi-Plate-.3mf: Die im Slicer vergebenen PLATTEN-NAMEN (Orca/Bambu „Platte benennen") werden jetzt überall angezeigt statt nur „Platte 1/2": in der Platten-Liste des Datei-Browsers und auf den Karten der Auto-Farm-Warteschlange (Plattennummer weiterhin im Tooltip). Neue Jobs übernehmen den Namen automatisch — sowohl beim Einreihen einzelner Platten als auch beim Expandieren einer Mehr-Platten-Datei.',
    ],
    en: [
      'Multi-plate .3mf: the PLATE NAMES assigned in the slicer (Orca/Bambu “rename plate”) are now shown everywhere instead of just “Plate 1/2”: in the file browser’s plate list and on Auto Farm queue cards (plate number stays in the tooltip). New jobs pick up the name automatically — both when queueing single plates and when expanding a multi-plate file.',
    ],
  },
  {
    version: '1.0.148',
    de: [
      'Multi-Plate-.3mf (Orca/Bambu) jetzt PLATTENGENAU: Höhe und Druckzeit werden pro Platte aus deren eigenem G-code gelesen — bisher bekam jede Platte fälschlich die Werte der ersten (falsche Fach-Reservierung und Zeitplanung). Gilt für Queue-Jobs, laufende Farm (enqueue) und die Höhen-Analyse.',
      'Datei-Browser: Multi-Plate-Dateien zeigen ein Badge „🗂 N Platten". Aufklappen listet jede Platte mit ihrer Zeit, Höhe und Filamentmenge — und jede Platte lässt sich einzeln SOFORT drucken oder einzeln in die Auto-Farm-Queue legen. Der Direkt-Druck sendet dabei nur die gewählte Platte (umgepackt als Einzel-Platten-.3mf, plattengenaue AMS-Zuordnung).',
    ],
    en: [
      'Multi-plate .3mf (Orca/Bambu) is now PLATE-ACCURATE: height and print time are read per plate from its own G-code — previously every plate wrongly got the first plate’s values (wrong slot reservation and scheduling). Applies to queue jobs, the running farm (enqueue) and the height analysis.',
      'File browser: multi-plate files show a “🗂 N plates” badge. Expanding lists each plate with its time, height and filament — and each plate can be printed immediately on its own or added individually to the Auto Farm queue. Direct print sends only the selected plate (repacked as a single-plate .3mf, plate-accurate AMS mapping).',
    ],
  },
  {
    version: '1.0.147',
    de: [
      'Neue native Installation OHNE Docker (systemd-Dienst) — für schwache Geräte wie den Raspberry Pi Zero 2 W (512 MB), auf denen Docker zu viel RAM kostet, und generell für alle, die ohne Docker arbeiten wollen (arm64 & amd64, Debian/Ubuntu/Raspberry Pi OS). Ein Befehl installiert alles: curl -fsSL https://raw.githubusercontent.com/DasKlaus00/printloom/main/scripts/install-native.sh | bash — inkl. fertigem Frontend (Vite-Build kommt als Release-Artefakt, schwache Geräte müssen nichts bauen), automatischen Speichergrenzen auf 512-MB-Geräten (schützt z. B. Klipper auf demselben Gerät) und ffmpeg nur bei genug RAM. Updates: bash ~/printloom/scripts/update-native.sh (auch für den Kanalwechsel). Die System-Seite erkennt den nativen Betrieb und zeigt den passenden Update-Weg. Doku: docs/INSTALL-NATIVE.md.',
    ],
    en: [
      'New native installation WITHOUT Docker (systemd service) — for low-power devices like the Raspberry Pi Zero 2 W (512 MB) where Docker costs too much RAM, and generally for anyone who prefers no Docker (arm64 & amd64, Debian/Ubuntu/Raspberry Pi OS). One command installs everything: curl -fsSL https://raw.githubusercontent.com/DasKlaus00/printloom/main/scripts/install-native.sh | bash — including a prebuilt frontend (the Vite build ships as a release artifact, weak devices build nothing), automatic memory limits on 512 MB devices (protects e.g. Klipper on the same machine) and ffmpeg only with enough RAM. Updates: bash ~/printloom/scripts/update-native.sh (also switches channels). The System page detects native mode and shows the matching update path. Docs: docs/INSTALL-NATIVE.md.',
    ],
  },
  {
    version: '1.0.146',
    de: [
      'Neuer Energiesparmodus für schwache Geräte (z. B. Raspberry Pi): Unter System → „Kamera" lässt sich die Kamera komplett deaktivieren. Dann startet nie ein ffmpeg-Transcoder (Live-Stream UND Drucker-Snapshots aus) — das spart mehrere CPU-Kerne und ~150 MB RAM. Ein gerade laufender Stream wird beim Umschalten sofort beendet. Externe Webcams (HTTP-URL) funktionieren weiter. Standard: Kamera an (nichts ändert sich ohne Zutun).',
    ],
    en: [
      'New power-saving mode for low-power devices (e.g. Raspberry Pi): under System → “Camera” the camera can be disabled completely. No ffmpeg transcoder is ever started then (live stream AND printer snapshots off) — saving several CPU cores and ~150 MB RAM. A currently running stream is stopped immediately when toggled. External webcams (HTTP URL) keep working. Default: camera on (nothing changes unless you flip it).',
    ],
  },
  {
    version: '1.0.145',
    de: [
      'Docker-Image jetzt auch für Raspberry Pi: Das Image wird als Multi-Arch gebaut (amd64 + arm64) — dasselbe :latest/:beta-Tag läuft damit unverändert auf PC/Proxmox UND auf einem Raspberry Pi 3/4/5 mit 64-bit Raspberry Pi OS. Jeder Host zieht automatisch die passende Architektur; an bestehenden Installationen ändert sich nichts. Hinweis: 32-bit-Systeme werden nicht unterstützt; für den Kamera-Stream empfiehlt sich ein Pi 4 oder 5.',
    ],
    en: [
      'Docker image now also for Raspberry Pi: the image is built multi-arch (amd64 + arm64) — the same :latest/:beta tag runs unchanged on PC/Proxmox AND on a Raspberry Pi 3/4/5 with 64-bit Raspberry Pi OS. Each host automatically pulls its architecture; existing installations are unaffected. Note: 32-bit systems are not supported; a Pi 4 or 5 is recommended for the camera stream.',
    ],
  },
  {
    version: '1.0.144',
    de: [
      'Auto Farm — Regal: Alle Fächer haben jetzt eine FESTE Zeilenhöhe. Leere, belegte, fertige und reservierte Fächer (↑ hineinragende Teile) sind exakt gleich groß — die Regale R1/R2/R3 bleiben immer auf gleicher Höhe ausgerichtet und nichts verrutscht mehr.',
      'Auto Farm — Hinweise verschieben nichts mehr: Meldungen wie „Pausiert", „Wartet auf neue Jobs", Erfolg/Fehler-Feedback oder „Kein Gerät konfiguriert" erscheinen jetzt als schwebende Pille ganz oben mittig über dem Header (Overlay) statt im Seiteninhalt. Das Dashboard springt dadurch nicht mehr nach unten.',
    ],
    en: [
      'Auto Farm — rack: all slots now have a FIXED row height. Empty, occupied, done and reserved slots (↑ overhanging parts) are exactly the same size — racks R1/R2/R3 always stay vertically aligned, nothing shifts anymore.',
      'Auto Farm — notices no longer push content: messages like “Paused”, “Waiting for jobs”, success/error feedback or “No device configured” now appear as a floating pill at the top center over the header (overlay) instead of inside the page. The dashboard no longer jumps down.',
    ],
  },
  {
    version: '1.0.143',
    de: [
      'Drucker-Tab (Regal & Greifen): In der Reihe „X-Position je Regal" gibt es jetzt ganz links ein Feld „🖨 Drucker". Damit setzt du die Start-X von „Vor Drucker fahren", „Platte auswerfen" und „Platte einlegen" gemeinsam an einer Stelle (absoluter Maschinen-X, inkl. Regal-Versatz). Der „→"-Knopf daneben fährt zum Testen vor den Drucker. (Die Reihe erscheint ab 2 Regalen.)',
    ],
    en: [
      'Printer tab (Rack & grab): the “X per rack” row now has a “🖨 Printer” field on the far left. It sets the start X of “Move to printer”, “Eject plate” and “Place plate” together in one place (absolute machine X, incl. rack offset). The “→” button next to it drives in front of the printer to test. (The row shows with 2+ racks.)',
    ],
  },
  {
    version: '1.0.142',
    de: [
      'Drucker-Tab: Bei JEDEM benannten Drucker (nicht nur „Custom Printer") lässt sich für die fünf Wechsel-Operationen — Tür öffnen, Tür schließen, Vor Drucker fahren, Platte auswerfen, Platte einlegen — wieder ein eigener G-code hinterlegen. Unter den Positions-Feldern gibt es den Knopf „⚙ Eigenen G-code bearbeiten (Feinjustage)": er lädt den aus deinen Werten berechneten G-code als Vorlage in ein Editorfeld, das du frei anpassen kannst. „Test" fährt exakt diesen G-code, die Farm nutzt ihn bei aktivem Op-Schalter. „✕ zurück zu Werten" entfernt den Override wieder. Ohne Override bleibt alles positionsbasiert (unverändert).',
    ],
    en: [
      'Printer tab: every named printer (not only “Custom Printer”) can again have its own G-code for the five swap operations — open door, close door, move to printer, eject plate, place plate. Below the position fields there is an “⚙ Edit custom G-code (fine-tuning)” button: it loads the G-code computed from your values as a template into an editor you can freely adjust. “Test” runs exactly that G-code, and the farm uses it when the op’s toggle is on. “✕ back to values” removes the override. Without an override everything stays position-based (unchanged).',
    ],
  },
  {
    version: '1.0.141',
    de: [
      'Tür (öffnen & schließen): Start-X/Y/Z sind jetzt der ERSTE Fahrpunkt der Bewegung — der Punkt, den der Arm zuerst anfährt. Die restliche Türbewegung (Bogen, Andrücken) folgt automatisch daraus, der Pin-Abstand ist der Bogenradius. Die Bewegung selbst bleibt dieselbe Form. ACHTUNG — Werte neu setzen: Da sich die Bedeutung der Felder geändert hat, trag den gewünschten ersten Fahrpunkt neu ein (aus dem „gesendeten G-code" ablesbar). Bei „Tür schließen" liegt der erste Punkt auf der Bogen-Seite (z. B. X~1036 / Y~18), nicht bei der geschlossenen Position. Immer zuerst mit „Test" prüfen.',
      'Aufgeräumt: G90 (absolute Positionierung) steht jetzt EINMAL ganz vorne im G-code (vorher kosmetisch doppelt). G90 ist korrekt und muss bleiben — es erzwingt absolute Koordinaten; das relative G91 ist das, was Probleme macht.',
    ],
    en: [
      'Door (open & close): start X/Y/Z are now the FIRST travel point of the motion — the point the arm moves to first. The rest of the door motion (arc, pressing) follows automatically, the pin distance is the arc radius. The motion shape stays the same. NOTE — re-enter values: since the meaning of the fields changed, enter your desired first travel point anew (readable from the “sent G-code”). For “close door” the first point is on the arc side (e.g. X~1036 / Y~18), not at the closed position. Always check with “Test” first.',
      'Cleanup: G90 (absolute positioning) now appears ONCE at the very front of the G-code (previously cosmetically doubled). G90 is correct and must stay — it forces absolute coordinates; the relative G91 is what causes problems.',
    ],
  },
  {
    version: '1.0.140',
    de: [
      'Kleinigkeit: Das Y-Feld heißt jetzt „Start-Y" (statt nur „Y") — konsistent zu Start-X und Start-Z. Es ist der Y-Wert des Greif-/Startpunkts, den du direkt bestimmst.',
    ],
    en: [
      'Small fix: the Y field is now labeled “Start-Y” (instead of just “Y”) — consistent with Start-X and Start-Z. It’s the Y of the grab/start point that you set directly.',
    ],
  },
  {
    version: '1.0.139',
    de: [
      'Neuer „Andruck-Weg (mm)" im Drucker-Tab (Regal & Greifen): der bisher fest verdrahtete ±30-mm-Klemm-Andruck ist jetzt einstellbar. Der Arm fährt beim Greifen/Ablegen um diesen Weg über die X hinaus, um den Greifer in die Platten-Halterung zu drücken (Auswerfen/Einlegen: +, Greifen/Ablegen: −). Original bleibt 30. Auf 0 stellen, wenn der Greifer genau bei deinem Start-X fassen soll — behebt den ~30er-Versatz (1065 statt 1035).',
    ],
    en: [
      'New “Push distance (mm)” in the printer tab (rack & grabbing): the previously hard-wired ±30 mm clamp push is now adjustable. On grab/place the arm moves this far beyond X to press the gripper into the plate bracket (eject/place: +, grab/store: −). Default stays 30. Set to 0 for the gripper to engage exactly at your start X — fixes the ~30 offset (1065 instead of 1035).',
    ],
  },
  {
    version: '1.0.138',
    de: [
      'Wichtiger Fix (absolute Bewegungen, überarbeitet): G90 wird jetzt zentral vor JEDEM G-code erzwungen, der an den OTTOeject/Klipper geht — nicht nur bei den App-Ops, sondern auch bei den Geräte-Macros (EJECT_FROM…/GRAB_FROM_RACK…), der direkten G-code-Zeile und allen Farm-Schritten. Ursache des „fährt raus, obwohl alles stimmt": Die Geräte-Macros setzen selbst kein G90 — stand der OTTOeject nach Homing/Jog relativ, liefen ihre Bewegungen als Versatz ab der Ist-Position (z. B. falsche Z-Höhe beim zweiten Tür-Schieben, Move out of range). Jetzt sind ALLE Bewegungen verlässlich absolute Maschinen-Koordinaten.',
    ],
    en: [
      'Important fix (absolute moves, reworked): G90 is now enforced centrally before EVERY G-code sent to the OTTOeject/Klipper — not just app ops, but also the device macros (EJECT_FROM…/GRAB_FROM_RACK…), the direct G-code line and all farm steps. Root cause of “drives out of range although everything is correct”: the device macros set no G90 themselves — if the OTTOeject was left relative after homing/jog, their moves ran as offsets from the current position (e.g. wrong Z on the second door push, move out of range). Now ALL moves are reliably absolute machine coordinates.',
    ],
  },
  {
    version: '1.0.137',
    de: [
      '„Vor Drucker fahren" endet jetzt zurückgezogen bei Y = Pullback (5) statt vorne an der Druckerfront: sichere Höhe → auf y=5 zurückziehen → auf Drucker-X ausrichten (Y bleibt 5). Auswerfen/Einlegen fahren selbst aus dieser Position an die Front.',
    ],
    en: [
      '“Move to printer” now ends retracted at Y = pullback (5) instead of at the printer front: safe height → retract to y=5 → align to printer X (Y stays 5). Eject/place move to the front themselves from there.',
    ],
  },
  {
    version: '1.0.136',
    de: [
      'Tür-Bewegung exakt nach dem Original-OTTOeject-Macro nachgebaut (Öffnen & Schließen). Die eingebaute Version war früher handjustiert und wich vom Original ab (Tür schloss/öffnete nicht sauber). Jetzt gibst du nur den Startpunkt an (Start-X/Y/Z + Pin-Abstand) und der komplette Ablauf — Bogen und Andrücken — wird 1:1 wie im Original daraus berechnet. Nichts mehr an einzelnen Werten nachbessern.',
    ],
    en: [
      'Door motion rebuilt to exactly match the original OTTOeject macro (open & close). The built-in version had drifted from the original due to hand-tuning (door didn’t open/close cleanly). Now you only set the start point (start X/Y/Z + pin distance) and the whole sequence — arc and pressing — is computed from it 1:1 like the original. No more tweaking individual values.',
    ],
  },
  {
    version: '1.0.135',
    de: [
      'Drucker-Tab: Neuer Knopf „🖨 Druckerbett → Z" — fährt das Bett des verbundenen Bambu-Druckers (X1C) absolut auf die Ziel-Z. Standard Z200 (Ladeposition für den Platten-Wechsel), Z frei einstellbar. Praktisch beim Kalibrieren: erst Bett auf Z200, dann OTTOeject-Operationen testen. Drucker muss idle sein.',
    ],
    en: [
      'Printer tab: new button “🖨 Print bed → Z” — moves the connected Bambu printer’s bed (X1C) to the target Z in absolute terms. Default Z200 (loading position for the plate swap), Z freely adjustable. Handy for calibration: bed to Z200 first, then test OTTOeject operations. Printer must be idle.',
    ],
  },
  {
    version: '1.0.134',
    de: [
      '„Tür schließen" hat wieder eigene, einstellbare Start-Koordinaten (Start-X absolut, Y, Start-Z, Pin-Abstand) — unabhängig von „Tür öffnen". Standard/Fallback bleibt die Öffnen-Position, wenn keine eigenen Werte gesetzt sind. Der Hinweis „übernimmt Position von Tür öffnen" entfällt.',
    ],
    en: [
      '“Close door” has its own adjustable start coordinates again (absolute start X, Y, start Z, pin distance) — independent of “Open door”. Default/fallback stays the open position when no own values are set. The “taken from Open door” note is gone.',
    ],
  },
  {
    version: '1.0.133',
    de: [
      'Wichtiger Fix: Alle OTTOeject-Operationen erzwingen jetzt absolute Positionierung (G90). Stand der OTTOeject durch manuelles Jog in Mainsail im relativen Modus, wurde z. B. „G1 X1020" als +1020 ab Ist-Position gefahren → „Move out of range" (obwohl die Koordinaten korrekt waren). Jetzt sind alle Op-Koordinaten verlässlich absolute Maschinen-Koordinaten — betrifft Vor Drucker fahren, Auswerfen, Einlegen, Tür, Greifen/Ablegen und eigenen G-code gleichermaßen.',
    ],
    en: [
      'Important fix: all OTTOeject operations now force absolute positioning (G90). If the OTTOeject was left in relative mode by a manual Mainsail jog, e.g. “G1 X1020” ran as +1020 from the current position → “Move out of range” (even though the coordinates were correct). Now every op coordinate is reliably an absolute machine coordinate — applies to move to printer, eject, place, door, grab/store and custom G-code alike.',
    ],
  },
  {
    version: '1.0.132',
    de: [
      'Drucker-Tab → „Vor Drucker fahren" hat jetzt eine eigene, einstellbare Start-Position (absolutes X wie bei den anderen Ops, plus Y/Start-Z) statt fest die Auswurf-Position zu übernehmen. Standard bleibt die Auswurf-Position; wer die Anfahrt separat feinjustieren will, kann es hier. Bestehende Setups ohne eigenen Wert fahren unverändert wie die Auswurf-Position.',
    ],
    en: [
      'Printer tab → “Move to printer” now has its own adjustable start position (absolute X like the other ops, plus Y/start Z) instead of always borrowing the eject position. Default stays the eject position; tune the approach separately here if you want. Existing setups without a value keep moving exactly like the eject position.',
    ],
  },
  {
    version: '1.0.131',
    de: [
      'Auto Farm: Einzelne Regal-Fächer lassen sich jetzt direkt im Regal als „belegt" markieren (🔒) — sie werden ausgegraut und der Roboter legt dort nichts ab (die Platzsuche überspringt sie). Mit 🔓 gibst du sie wieder frei. Praktisch für Fächer, in denen schon etwas von Hand steht. Zählt nicht als Platte (kein Einfluss aufs Magazin).',
    ],
    en: [
      'Auto Farm: individual rack slots can now be marked “occupied” right in the rack (🔒) — they grey out and the robot places nothing there (slot search skips them). Release again with 🔓. Handy for slots you’ve filled by hand. Does not count as a plate (no effect on the magazine).',
    ],
  },
  {
    version: '1.0.130',
    de: [
      'Tür: Du stellst nur noch EINE Türposition ein — bei „Tür öffnen". „Tür schließen" übernimmt Start-X/Y/Z und Pin-Abstand jetzt automatisch daraus; die Eingabefelder dort sind weg (nur noch Test & eigene Geschwindigkeit). Weniger doppelte Kalibrierung, keine auseinanderlaufenden Auf/Zu-Werte mehr.',
    ],
    en: [
      'Door: you now set only ONE door position — at “Open door”. “Close door” takes start X/Y/Z and pin distance from it automatically; its input fields are gone (only Test & own speed remain). Less double calibration, no more drifting open/close values.',
    ],
  },
  {
    version: '1.0.129',
    de: [
      'Klare Trennung im Drucker-Tab: Bei den Modell-Druckern (X1C, P1S, …) stellst du nur noch die Start-Positionen je Operation ein und justierst sie — der G-code-Editor („Eigenen G-code bearbeiten") ist dort entfernt. Für vollständig eigene Abläufe gibt es den neuen „Custom Printer": jede Operation (Tür auf/zu, vor Drucker, auswerfen, einlegen) wird ausschließlich über deinen eigenen G-code gefahren, ganz ohne Start-Positionen. „⤓ Vorlage laden" füllt einen Startpunkt zum Bearbeiten; Platzhalter wie {rack_x}/{slot_z} skalieren weiter über Regale/Fächer.',
    ],
    en: [
      'Clear split in the printer tab: for the model printers (X1C, P1S, …) you now only set and adjust the start positions per operation — the G-code editor (“Edit custom G-code”) is removed there. For fully custom motion there’s the new “Custom Printer”: every operation (door open/close, move to printer, eject, place) runs exclusively from your own G-code, with no start positions at all. “⤓ Load template” fills a starting point to edit; placeholders like {rack_x}/{slot_z} still scale across racks/slots.',
    ],
  },
  {
    version: '1.0.128',
    de: [
      'Drucker-Tab: Auch „Vor Drucker fahren", „Platte auswerfen" und „Platte einlegen" nehmen den Start-X jetzt als absoluten Maschinenwert (wie zuvor die Tür) — du tippst genau die Position ein, die die OTTOeject anfährt; der Regal-Versatz wird intern verrechnet, ein Hinweis zeigt Basis + Versatz. Y und Start-Z waren schon immer absolut. „Vor Drucker fahren" nutzt weiterhin die Auswurf-Position als Bezug.',
    ],
    en: [
      'Printer tab: “Move to printer”, “Eject plate” and “Place plate” now also take start X as an absolute machine value (like the door) — you type exactly the position the OTTOeject moves to; the rack offset is handled internally, a hint shows base + offset. Y and start Z were always absolute. “Move to printer” still uses the eject position as its reference.',
    ],
  },
  {
    version: '1.0.127',
    de: [
      'Drucker-Tab → Tür öffnen/schließen: Start-X und Start-Z werden jetzt als absolute Maschinenwerte eingegeben — du tippst genau die Position ein, die die OTTOeject anfährt. Kein verwirrender „effektiv X…"-Unterschied mehr: der Regal-Versatz wird intern verrechnet (ein kleiner Hinweis zeigt Basis + Versatz), sodass die Türbewegung auch bei anderer Regalzahl stimmt.',
    ],
    en: [
      'Printer tab → open/close door: start X and start Z are now entered as absolute machine values — you type exactly the position the OTTOeject moves to. No more confusing “effective X…” gap: the rack offset is handled internally (a small hint shows base + offset), so the door motion stays correct even with a different rack count.',
    ],
  },
  {
    version: '1.0.126',
    de: [
      'Drucker-Tab → Regal & Greifen: Die X-Position jedes Regals lässt sich jetzt einzeln setzen. Standard bleibt Start-X + Regal-Versatz; ein geänderter Wert wird als Δ-Korrektur pro Regal gespeichert (✕ = zurück auf Standard) und gilt für alle Fächer, das Magazin und den eigenen G-code des Regals. Pro Regal gibt es einen „→"-Test (Fach 1 anfahren, ohne zu greifen) — praktisch, wenn die Regale nicht exakt im gleichmäßigen Raster stehen.',
    ],
    en: [
      'Printer tab → rack & grabbing: each rack’s X position can now be set individually. Default remains start X + rack offset; a changed value is stored as a Δ correction per rack (✕ = back to default) and applies to all slots, the magazine and the rack’s custom G-code. Each rack has a “→” test (approach slot 1 without grabbing) — handy when the racks don’t sit on a perfectly even grid.',
    ],
  },
  {
    version: '1.0.125',
    de: [
      'Kein F5 mehr nötig: Alle Seiten frischen ihre Daten jetzt automatisch auf, sobald sie wieder in den Vordergrund kommen (Seitenwechsel, Tab-Fokus, PWA wieder geöffnet) — Auto-Farm-Regal & Dateiliste, Filament-Bibliothek, Profile, Projekte und die OTTOeject-Position in der Steuerung. Formulareingaben werden dabei nicht überschrieben (ausstehende Speicherungen haben Vorrang).',
      'Aufgeräumt: alter, ungenutzter Code entfernt (Alt-Queue-Router samt UI-Panel, verwaister MQTT-Queue-Manager, Legacy-Port-6000-Kamera) — keine Funktionsänderung, weniger Ballast.',
    ],
    en: [
      'No more F5: all pages now refresh their data automatically when they come back to the foreground (page switch, tab focus, PWA reopen) — Auto Farm rack & file list, filament library, profiles, projects and the OTTOeject position in Control. Form input is never clobbered (pending saves take precedence).',
      'Cleanup: removed old unused code (legacy queue router incl. UI panel, orphaned MQTT queue manager, legacy port-6000 camera) — no functional change, less ballast.',
    ],
  },
  {
    version: '1.0.124',
    de: [
      'Warteschlange räumt sich mit dem Regal auf: Fertige Jobs bleiben sichtbar, solange ihre Platte im Regal liegt — wird das Fach geleert (✓, ↻ oder „Alle entnehmen"), verschwindet der zugehörige fertige Job auch aus der Warteschlange. Unten stehen damit nur noch aktive/wartende Jobs und die fertigen, deren Platte noch im Regal ist.',
    ],
    en: [
      'Queue cleans up with the rack: finished jobs stay visible while their plate sits in the rack — once the slot is cleared (✓, ↻ or “Remove all”), the corresponding finished job disappears from the queue as well. What remains below are only active/waiting jobs and the finished ones whose plate is still in the rack.',
    ],
  },
  {
    version: '1.0.123',
    de: [
      'Magazin leer: Der OTTOeject PARKT jetzt (statt vor dem Regal stehen zu bleiben), die Farm pausiert; nach dem Auffüllen + Fortsetzen homt er neu und holt die Platte aus dem JETZT aktiven Magazin. Behebt auch den Fehler, dass er nach dem Auffüllen zum falschen Regal fuhr (z. B. R3 statt R1): das Magazin-Regal wurde vor der Leer-Pause festgelegt und bei „alle leer" auf das letzte Regal gesetzt — jetzt wird es nach dem Auffüllen frisch bestimmt.',
      'Regal-Ansicht: Jedes Regal zeigt jetzt sein Magazin (📦 mit Bestand) — die Zahl lässt sich direkt dort setzen (Enter/Klick daneben), z. B. nach dem Auffüllen eines einzelnen Magazins.',
      'Umsortieren bei laufender Farm zuverlässig: Die neue Reihenfolge wird jetzt IMMER an die laufende Farm gemeldet (vorher konnte sie bei kurz veraltetem Verbindungsstatus nur in der gespeicherten Datei landen — die UI zeigte die neue Reihenfolge, gedruckt wurde die alte). Das Farm-Log bestätigt jede Umsortierung mit einer „↕"-Zeile.',
    ],
    en: [
      'Empty magazine: the OTTOeject now PARKS (instead of idling in front of the rack) and the farm pauses; after refilling + resume it re-homes and grabs from the magazine that is active NOW. Also fixes it driving to the wrong rack after refilling (e.g. R3 instead of R1): the magazine rack was resolved before the empty-pause and defaulted to the last rack when all were empty — it is now re-resolved after refilling.',
      'Rack view: each rack now shows its magazine (📦 with stock) — the number can be set right there (Enter/click away), e.g. after refilling a single magazine.',
      'Reordering while the farm runs is reliable now: the new order is ALWAYS reported to the running farm (previously, with a briefly stale connection status, it could end up only in the saved file — the UI showed the new order, but the old one was printed). The farm log confirms every reorder with a “↕” line.',
    ],
  },
  {
    version: '1.0.122',
    de: [
      'Warteschlangen-Karten zeigen jetzt bei jedem wartenden Job die Slicer-Prognose seiner Platte (z. B. „~1 h 22 min" bei kurzen, „~4 h 32 min" bei langen Platten) — vorher stand dort bei wartenden Jobs gar keine Zeit. Ergänzt die Planer-/ETA-Korrektur aus v1.0.121: die Zeit pro Platte steht damit überall einzeln.',
    ],
    en: [
      'Queue cards now show the slicer prediction of each waiting job’s plate (e.g. “~1 h 22 min” for short, “~4 h 32 min” for long plates) — previously waiting jobs showed no time at all. Complements the planner/ETA fix from v1.0.121: the per-plate time now appears individually everywhere.',
    ],
  },
  {
    version: '1.0.121',
    de: [
      'Planer/ETA: Multi-Plate-Jobs rechnen jetzt mit der Slicer-Zeit IHRER Platte statt pauschal mit der Zeit der ersten Platte (vorher: 16 × „3 h 20 min", obwohl die Platten 1,3–4,5 h brauchen). Die Zeiten pro Platte kommen aus der Datei (slice_info „prediction"); der laufende Job nutzt weiter die Live-Restzeit. Gesamtzeit und Fertig-Uhrzeit der Warteschlange stimmen damit deutlich genauer.',
    ],
    en: [
      'Planner/ETA: multi-plate jobs now use the slicer time of THEIR plate instead of blanket-using the first plate’s time (before: 16 × “3 h 20 min” although the plates take 1.3–4.5 h). Per-plate times come from the file (slice_info “prediction”); the running job keeps using the live remaining time. Queue total and finish time are much more accurate now.',
    ],
  },
  {
    version: '1.0.120',
    de: [
      'Warteschlange: „neue Jobs erscheinen erst nach F5" behoben. Ursache war ein Wettlauf zwischen dem Hinzufügen aus der Datei-Bibliothek und dem automatischen Speichern der Auto-Farm-Seite: deren verzögerter Speichervorgang konnte die frisch geschriebene Server-Queue mit dem alten Stand überschreiben. Beim Queue-Änderungs-Signal wird der anstehende Auto-Save jetzt verworfen; zusätzlich lädt die Auto-Farm-Seite die Queue neu, sobald der Tab wieder in den Vordergrund kommt (F5 nicht mehr nötig).',
    ],
    en: [
      'Queue: fixed “new jobs only appear after F5”. Cause was a race between adding from the file library and the Auto Farm page’s debounced auto-save: the delayed save could overwrite the freshly written server queue with the old state. The pending auto-save is now discarded on the queue-change signal; additionally the Auto Farm page reloads the queue whenever the tab regains focus (no more F5 needed).',
    ],
  },
  {
    version: '1.0.119',
    de: [
      'Multi-Plate-Dateien: minutenlange „Vorbereitung 100 %" am Drucker behoben. Printloom schickte bisher das komplette Projekt (z. B. 16 Platten ≈ 38 MB) — der X1C musste alles auspacken und parsen. Jetzt wird beim Senden nur die gewählte Platte in eine kleine Einzel-Platten-.3mf umgepackt (wie Bambu Studio es macht): G-code unverändert, Filament-/AMS-Infos der Platte bleiben erhalten, Upload-Größe typisch ~3 MB statt 38 MB. Gilt für Farm-Jobs (je Platte) und Direktsenden.',
    ],
    en: [
      'Multi-plate files: fixed the minutes-long “preparing 100%” on the printer. Printloom used to send the whole project (e.g. 16 plates ≈ 38 MB) — the X1C had to unpack and parse all of it. Now only the selected plate is repacked into a small single-plate .3mf when sending (like Bambu Studio does): G-code unchanged, the plate’s filament/AMS info is preserved, upload size typically ~3 MB instead of 38 MB. Applies to farm jobs (per plate) and direct send.',
    ],
  },
  {
    version: '1.0.118',
    de: [
      'Steuerung: AMS-Aktionen direkt im Panel — je Slot „⟳" (Slot neu einlesen, wenn die Spule nicht erkannt wurde) und „⬆" (dieses Filament in den Extruder laden), oben „⬇ Entladen" (aktuelles Filament zurück ins AMS). Laden nutzt automatisch die Düsentemperatur der Spule; während eines laufenden Drucks sind Laden/Entladen gesperrt (Pause ist ok).',
    ],
    en: [
      'Control: AMS actions directly in the panel — per slot “⟳” (re-read the slot when the spool was not recognized) and “⬆” (load this filament into the extruder), plus “⬇ Unload” at the top (current filament back into the AMS). Loading automatically uses the spool’s nozzle temperature; loading/unloading is blocked while a print is running (pause is fine).',
    ],
  },
  {
    version: '1.0.117',
    de: [
      'Drucker-Tab: neue Zeile zum direkten Senden von G-code an den OTTOeject (für die Kalibrierung) — Befehl eintippen, Enter oder „▶ Senden", Ergebnis erscheint in der Statuszeile und unter „Gesendeter G-code". RACK=-Nummern werden dabei automatisch in die Geräte-Zählung übersetzt.',
    ],
    en: [
      'Printer tab: new line to send G-code directly to the OTTOeject (for calibration) — type a command, press Enter or “▶ Send”, the result shows in the status line and under “Sent G-code”. RACK= numbers are translated to the device numbering automatically.',
    ],
  },
  {
    version: '1.0.116',
    de: [
      'Kompletter Stabilitäts-Scan nach den gemeldeten Hängern — drei Ursachen gefunden und behoben: 1) Der Live-Kanal (WebSocket) konnte an EINEM halbtoten Client (eingeschlafenes Handy/Tab) hängenbleiben — alle anderen Ansichten bekamen dann keine Updates mehr und die App wirkte eingefroren; Sendevorgänge haben jetzt ein Timeout und tote Clients fliegen raus. 2) Die Farm-Warteschleifen forderten über Stunden alle ~2 s einen Vollreport vom Drucker an — unnötige Dauerlast auf der MQTT-Verbindung (der X1C meldet Änderungen von selbst); jetzt höchstens alle 5 s. 3) Push-Benachrichtigungen ohne Timeout konnten die Farm im Moment einer Meldung unbegrenzt anhalten — jetzt max. 10 s.',
    ],
    en: [
      'Full stability scan after the reported freezes — found and fixed three causes: 1) The live channel (WebSocket) could stall on ONE half-dead client (sleeping phone/tab) — all other views then stopped receiving updates and the app appeared frozen; sends now have a timeout and dead clients are dropped. 2) The farm wait loops requested a full report from the printer every ~2 s for hours — needless constant load on the MQTT connection (the X1C reports changes on its own); now at most every 5 s. 3) Push notifications without a timeout could halt the farm indefinitely at the moment of a message — now max. 10 s.',
    ],
  },
  {
    version: '1.0.115',
    de: [
      'AMS-Fehler am Drucker behoben, wenn eine Datei nicht mit Filament 1 gesliced wurde: Der X1C erwartet die AMS-Zuordnung pro Slicer-Filament-Nummer — druckt eine Datei z. B. nur mit Filament 3, hieß das gesendete Mapping bisher trotzdem „[Spule]" (= Zuordnung für Filament 1, Filament 3 blieb leer) → der Drucker meldete eine unpassende AMS-Zuordnung und blieb beim Aufheizen stehen. Jetzt wird das Mapping auf die richtigen Slot-Positionen gehoben (unbenutzte Filamente = -1, wie Bambu Studio). Gilt für Farm, Direktsenden und manuelle Zuordnungen.',
    ],
    en: [
      'Fixed the AMS error on the printer when a file was not sliced with filament 1: the X1C expects the AMS mapping indexed by slicer filament number — if a file prints only with filament 3, the sent mapping was still “[tray]” (= assignment for filament 1, filament 3 left unmapped) → the printer reported a mismatched AMS mapping and stalled while heating. The mapping is now lifted to the correct slot positions (unused filaments = -1, like Bambu Studio). Applies to farm, direct send and manual assignments.',
    ],
  },
  {
    version: '1.0.114',
    de: [
      'Warteschlange aufgeräumt: Jobs zeigen jetzt fest ihr Produkt (kein Datei-Dropdown mehr am Job — die Datei eines Jobs ändert man nicht, man legt Jobs in der Datei-Bibliothek an; dort geht dasselbe Produkt beliebig oft in die Queue: mehrfach „+ Queue" klicken oder über die Auswahl-Leiste mit Menge). Der ⚡-Smart-Sortier-Knopf wurde entfernt.',
    ],
    en: [
      'Queue cleaned up: jobs now show their product as fixed text (no more file dropdown on the job — you don’t change a job’s file, you create jobs in the file library; there the same product can be queued any number of times: click “+ Queue” repeatedly or use the selection bar with quantity). The ⚡ smart-sort button was removed.',
    ],
  },
  {
    version: '1.0.113',
    de: [
      'App-Hänger behoben („Seite lädt ewig, nur Neustart hilft"): War der Drucker aus oder unerreichbar, versuchte jede Status-Abfrage einen kompletten MQTT-Neuverbindungsaufbau (~6 s) — die Anfragen stauten sich schneller auf, als sie scheitern konnten, blockierten dabei Datenbank-Verbindungen und legten so nach und nach die ganze App lahm. Jetzt: Nach einem fehlgeschlagenen Verbindungsversuch antwortet der Status 20 s lang sofort aus dem Cache (offline), statt erneut zu verbinden; die Status-Anfrage hat zusätzlich eine 10-s-Notbremse. Außerdem gestopft: Ein Verbindungs-Timeout ließ die offene Verbindung liegen (Datei-Handle-Leck — nach Stunden ging gar nichts mehr, bis zum Neustart).',
    ],
    en: [
      'Fixed app freezes (“page loads forever, only a restart helps”): with the printer off or unreachable, every status poll attempted a full MQTT reconnect (~6 s) — requests piled up faster than they could fail, held database connections and gradually froze the whole app. Now: after a failed connection attempt, status responds instantly from cache (offline) for 20 s instead of reconnecting; the status request also has a 10 s emergency timeout. Also plugged: a connection timeout left the open connection behind (file-handle leak — after hours nothing worked until a restart).',
    ],
  },
  {
    version: '1.0.112',
    de: [
      'Standard-Sequenzen nutzen jetzt Printloom-Ops statt Geräte-Macros: Tür öffnen/schließen, Aus Magazin holen, Platte einlegen, Vor Drucker fahren, Auswerfen und Zurücklegen laufen als App-Bausteine über die Drucker-Tab-Geometrie bzw. deinen eigenen G-code mit Platzhaltern — nur so skalieren die Bewegungen korrekt über mehrere Regale (inkl. Magazin-Durchbiegung und Geschwindigkeit pro Operation). Nur OTTOeject homen/Parken bleiben Geräte-Macros (Endstops). Der ⏱-Vorstart unterstützt Printloom-Ops jetzt ebenfalls. Zum Übernehmen: im Sequenz-Editor je Karte „↺ Standard".',
    ],
    en: [
      'Default sequences now use Printloom ops instead of device macros: open/close door, grab from magazine, place plate, move to printer, eject and store run as app blocks through the printer-tab geometry or your custom G-code with placeholders — only then do the motions scale correctly across multiple racks (incl. magazine sag and per-operation speed). Only OTTOeject home/park remain device macros (endstops). The ⏱ pre-start now supports Printloom ops as well. To adopt: press “↺ Default” per card in the sequence editor.',
    ],
  },
  {
    version: '1.0.111',
    de: [
      'Übergabe First Start → Zyklus vervollständigt: Beim 1. Job überspringt der Zyklus jetzt ALLES bis einschließlich seines Griff-Schritts — nicht nur den Griff. Vorher wäre z. B. „Tür öffnen" vor dem Griff nochmal gelaufen, mit der Platte im Greifer (Tür war schon offen — unnötige Fahrt, Kollisionsrisiko). Der grüne Marker im Editor sagt es jetzt genau so; das Farm-Log listet die übersprungenen Schritte auf. Sicherheits-Fallback: steckt der Griff in einer ∥-Gruppe oder liegt ein Datei-/Warteschritt davor, wird wie bisher nur der Griff selbst übersprungen.',
    ],
    en: [
      'First Start → cycle handover completed: on job 1 the cycle now skips EVERYTHING up to and including its grab step — not just the grab. Previously e.g. “open door” before the grab would have run again, with the plate in the gripper (door already open — pointless move, collision risk). The green marker in the editor now says exactly that; the farm log lists the skipped steps. Safety fallback: if the grab sits in a ∥ group or a file/wait step precedes it, only the grab itself is skipped as before.',
    ],
  },
  {
    version: '1.0.110',
    de: [
      'Sequenz-Editor: deutliche Warnung, wenn der Zyklus keinen Griff-Schritt mehr hat (z. B. als vermeintliche „Dopplung" zum First Start gelöscht) — ab Job 2 würde sonst keine neue Platte geholt. Der Übergabe-Marker erklärt jetzt explizit: Job 1 überspringt den Zyklus-Griff automatisch, ab Job 2 greift er normal — er ist KEINE Dopplung.',
    ],
    en: [
      'Sequence editor: clear warning when the cycle has no grab step left (e.g. deleted as a supposed “duplicate” of First Start) — from job 2 on, no new plate would be fetched. The handover marker now states explicitly: job 1 skips the cycle grab automatically, from job 2 on it grabs normally — it is NOT a duplicate.',
    ],
  },
  {
    version: '1.0.109',
    de: [
      'Schnellerer Start: Beim Start-Knopf holt das OTTOeject die erste Platte jetzt, WÄHREND der Drucker noch homet — Standard-First-Start: Homing im Hintergrund starten (⏩) → OTTOeject homen → Tür öffnen → Platte holen → vor dem Drucker warten → „Auf Z200 warten". Die Homing-Datei fährt das Bett jetzt schnell auf Z200 (F3000 statt F600) und wird bei jedem Senden automatisch frisch erzeugt (kein „Erstellen" mehr nötig). Der Zyklus erkennt die schon gegriffene Platte und überspringt seinen Griff beim 1. Job automatisch.',
      'Sequenz-Editor aufgeräumt: klare Karten „First Start — einmal beim Start-Knopf" und „Zyklus — jeder Job", grüner Übergabe-Marker zeigt, wo der First Start in den Zyklus übergibt. ⏱ „Vor Druckende vorziehen" ist nur noch im Zyklus wählbar (dort gehört es hin). Bedingungen an einzelnen Schritten und „Optional/Fehler ignorieren" wurden entfernt — weniger versteckte Logik, vorhersehbarer Ablauf. Passende Schritt-Menüs pro Karte und eine kompakte, aktuelle Legende.',
    ],
    en: [
      'Faster start: when you press Start, the OTTOeject now fetches the first plate WHILE the printer is still homing — default First Start: start homing in the background (⏩) → home OTTOeject → open door → grab plate → wait in front of the printer → “Wait for Z200”. The homing file now moves the bed to Z200 fast (F3000 instead of F600) and is regenerated automatically on every send (no more “Create” needed). The cycle detects the already-grabbed plate and skips its own grab on job 1 automatically.',
      'Sequence editor cleaned up: clear “First Start — once when you press Start” and “Cycle — every job” cards, a green handover marker shows where First Start hands over into the cycle. ⏱ “run early before print end” is now only offered in the cycle (where it belongs). Per-step conditions and “optional/ignore errors” were removed — less hidden logic, more predictable runs. Matching add menus per card and a compact, up-to-date legend.',
    ],
  },
  {
    version: '1.0.108',
    de: [
      'Regal-Nummerierung jetzt ÜBERALL einheitlich: R1 = Regal direkt am Drucker. Die Klipper-Macros auf dem OTTOeject (GRAB_FROM_RACK/STORE_TO_RACK) zählen intern vom Homing-Punkt rechts — genau andersherum. Printloom übersetzt die RACK=-Nummer jetzt automatisch beim Senden (bei 3 Regalen: R1→3, R2→2, R3→1). Behebt: Anzeige sagte „R1 Fach 1", die Platte landete aber im Regal ganz rechts. Gilt für die Farm, den Sequenz-Test, die Konsole und eigene G-code-Overrides; die Übersetzung steht sichtbar im Farm-Log.',
    ],
    en: [
      'Rack numbering is now consistent EVERYWHERE: R1 = the rack right next to the printer. The Klipper macros on the OTTOeject (GRAB_FROM_RACK/STORE_TO_RACK) internally count from the homing point on the right — exactly the other way round. Printloom now translates the RACK= number automatically on send (with 3 racks: R1→3, R2→2, R3→1). Fixes: the display said “R1 slot 1” but the plate ended up in the rightmost rack. Applies to the farm, sequence tests, the console and custom G-code overrides; the translation is shown in the farm log.',
    ],
  },
  {
    version: '1.0.107',
    de: [
      'Magazin-Durchbiegung kompensiert: Die flach gestapelten Platten hängen durch — der Stapel liegt pro Platte ~1 mm tiefer. „Aus Magazin holen" senkt die Greif-Z jetzt automatisch um 1 mm je Platte im Magazin (6 Platten → Z−6, 4 → Z−4), pro Regal anhand des Magazin-Zählers. Gilt für die berechnete Bewegung UND den {mag_z}-Platzhalter im eigenen G-code. Ohne Zähler bleibt alles wie bisher.',
      'Drucker-Tab: Neue Magazin-Knöpfe je Regal (skaliert mit der Regalzahl) — ein Klick holt eine Platte aus dem jeweiligen Magazin (NOLIFT), daneben steht live, wie viele Platten noch drin sind. Die Entnahme zählt den Bestand automatisch runter, damit auch die Z-Absenkung der nächsten Entnahme stimmt. Auffüllen wie gehabt im Rack Manager.',
    ],
    en: [
      'Magazine sag compensated: the flat-stacked plates bend — the stack sits ~1 mm lower per plate. “Grab from magazine” now automatically lowers the grab Z by 1 mm per plate in the magazine (6 plates → Z−6, 4 → Z−4), per rack based on the magazine counter. Applies to the computed motion AND the {mag_z} placeholder in custom G-code. Without a counter nothing changes.',
      'Printer tab: new per-rack magazine buttons (scales with the number of racks) — one click grabs a plate from that rack’s magazine (NOLIFT), with a live count of the plates remaining next to it. Grabbing decrements the counter automatically so the next grab’s Z compensation stays correct. Refill as usual in the Rack Manager.',
    ],
  },
  {
    version: '1.0.106',
    de: [
      'Deutlich weniger CPU-Last: Die X1C-Kamera läuft jetzt über EINEN geteilten Video-Prozess pro Drucker — egal wie viele Ansichten/Geräte zuschauen (vorher: ein eigener ffmpeg PRO Zuschauer, je ~1 CPU-Kern, und da der Drucker nur EINEN Kamera-Zugriff erlaubt, warfen sich mehrere gegenseitig raus → Dauer-Reconnects, hohe Grundlast). Der Prozess stoppt ~5 s nachdem der letzte Zuschauer weg ist. Snapshots bedienen sich am laufenden Stream, statt ihn zu unterbrechen.',
      'Die Kamera in der Steuerung pausiert jetzt, wenn die Seite im Hintergrund ist (wie in Auto Farm) — vorher lief der Server-Transcode ewig weiter, sobald man die Steuerung einmal besucht hatte.',
      'Versteckte Seiten fragen nicht mehr dauerhaft Daten ab: Einmal besuchte Seiten bleiben zwar im Speicher (schneller Wechsel), aber ihr Auto-Refresh pausiert jetzt im Hintergrund und frischt beim Zurückwechseln sofort auf. Spart dauerhaft ~1–2 Anfragen pro Sekunde.',
      'Kleinere Einsparungen: Kammerlicht wird höchstens einmal pro Minute geschaltet (statt bei jedem Kamerabild), Kamera-Snapshots blockieren keine anderen Anfragen mehr, und der Live-Status (WebSocket + /status) überträgt die interne Drucker-Geometrie nicht mehr mit.',
    ],
    en: [
      'Much lower CPU load: the X1C camera now runs through ONE shared video process per printer — no matter how many views/devices watch (before: a separate ffmpeg PER viewer at ~1 CPU core each, and since the printer allows only ONE camera client they kept evicting each other → constant reconnects, high base load). The process stops ~5 s after the last viewer leaves. Snapshots reuse the running stream instead of interrupting it.',
      'The camera on the Control page now pauses when the page is in the background (like Auto Farm) — previously the server-side transcode ran forever once you had visited the page.',
      'Hidden pages no longer poll continuously: visited pages stay mounted (fast switching), but their auto-refresh now pauses in the background and refreshes immediately when you switch back. Saves a constant ~1–2 requests per second.',
      'Smaller savings: the chamber light is toggled at most once per minute (instead of on every camera frame), camera snapshots no longer block other requests, and the live status (WebSocket + /status) no longer transmits the internal printer geometry.',
    ],
  },
  {
    version: '1.0.105',
    de: [
      'Eigener G-code skaliert jetzt über mehrere Regale/Fächer. In den G-code-Feldern (Drucker-Tab) kannst du Platzhalter verwenden, die Printloom pro Regal/Fach einsetzt: {rack_x} = X-Position des Regals, {slot_z} = Z-Höhe des Fachs, {mag_z} = Z des Magazinfachs, {y_engage}/{y_pullback} = Y-Werte, {rack}/{slot} = Nummern. So schreibst du die Bewegung EINMAL und sie fährt jedes Regal (R1 am Drucker … Rn am Home-Ende) und jedes Fach korrekt an. Behebt: fixer G-code ohne Platzhalter schickte JEDES Regal an denselben Punkt (die fertige Platte landete immer im selben Fach).',
    ],
    en: [
      'Custom G-code now scales across racks/slots. In the G-code fields (Printer tab) you can use placeholders that Printloom fills in per rack/slot: {rack_x} = the rack’s X position, {slot_z} = the slot’s Z height, {mag_z} = magazine-slot Z, {y_engage}/{y_pullback} = Y values, {rack}/{slot} = numbers. Write the motion ONCE and it reaches every rack (R1 at the printer … Rn at the home end) and every slot correctly. Fixes: fixed G-code without placeholders sent EVERY rack to the same point (finished plates always landed in the same slot).',
    ],
  },
  {
    version: '1.0.104',
    de: [
      'Robuster nach einem Update: Ein Tab, der noch die alte Version geladen hatte, zeigte beim Seitenwechsel manchmal „Fehler auf dieser Seite — Unable to preload CSS …" (die neuen Build-Dateien haben neue Namen, die alten sind weg). Die App lädt jetzt in dem Fall automatisch EINMAL neu und holt die frische Version (mit Schutz gegen Endlos-Neuladen). Der „Neu laden"-Knopf lädt die Seite jetzt wirklich neu statt nur neu zu rendern.',
      'Die Status-Anzeigen „Drucker/Klipper" oben flackern beim Update nicht mehr sofort rot, wenn das Backend kurz neu startet — erst nach 2 Fehlversuchen, und die Anzeige erholt sich in Sekunden (schnelleres Nachfassen) statt erst beim nächsten 30-Sekunden-Poll. Behebt die „mal Network Error / alles rot"-Aussetzer nach einem Update.',
    ],
    en: [
      'More robust after an update: a tab still running the old version sometimes showed “Error on this page — Unable to preload CSS …” when navigating (the new build’s files have new hashed names, the old ones are gone). The app now automatically reloads ONCE in that case to fetch the fresh version (with a guard against reload loops). The “Reload” button now truly reloads the page instead of only re-rendering.',
      'The “Printer/Klipper” status pills at the top no longer flash red the instant the backend briefly restarts during an update — only after 2 failed checks, and they recover within seconds (faster re-poll) instead of waiting for the next 30-second poll. Fixes the occasional “Network Error / everything red” blips after an update.',
    ],
  },
  {
    version: '1.0.103',
    de: [
      'Regal-Nummerierung korrigiert: R1 ist jetzt das Regal DIREKT am Drucker, R2/R3/… gehen nach rechts davon weg (Richtung Home-Anker). Eingelagert wird von R1‑1 bis R1‑6, dann R2‑1…, IMMER von links (Drucker) nach rechts. Vorher war R1 das vom Drucker am weitesten entfernte Regal — die Sortierung lief verkehrt herum. Der Drucker wandert wie gehabt mit der Regalzahl mit (Home rechts = fester Anker), skalierbar 1–99 Regale. Bei nur 1 Regal ändert sich nichts.',
    ],
    en: [
      'Rack numbering fixed: R1 is now the rack DIRECTLY at the printer, R2/R3/… extend to the right away from it (toward the home anchor). Storing goes R1‑1…R1‑6, then R2‑1…, ALWAYS left (printer) to right. Previously R1 was the rack farthest from the printer, so sorting ran backwards. The printer still shifts with the rack count (home anchor on the right is fixed), scalable 1–99 racks. With a single rack nothing changes.',
    ],
  },
  {
    version: '1.0.102',
    de: [
      'Neue Fehlerstrategie „Platte auswerfen & weiter" für „Druck fehlgeschlagen": Bei FAILED fährt das Bett auf Z200, die Tür wird geöffnet, die fehlgeschlagene Platte ausgeworfen und ins vorgesehene Fach eingelagert — danach startet automatisch der nächste Job (der eine frische Platte holt). Behebt den gemeldeten Fehler, dass nach einem Fehldruck sofort eine neue Platte geholt wurde, obwohl die alte noch im Drucker lag (Tür zu, Bett nicht auf Z200) — Kollisionsgefahr.',
      '„Platte auswerfen & weiter" ist jetzt der Standard für Druckfehler (die bisherige „Job überspringen"-Voreinstellung ließ die kaputte Platte im Drucker). „Job überspringen" bleibt wählbar — nur nutzen, wenn du die Platte selbst entnimmst. In Configuration → Fehlerstrategie einstellbar.',
    ],
    en: [
      'New error strategy “Eject plate & continue” for “Print failed”: on FAILED the bed moves to Z200, the door opens, the failed plate is ejected and stored in its rack slot — then the next job starts automatically (grabbing a fresh plate). Fixes the reported bug where, after a failed print, a new plate was grabbed immediately even though the old one was still in the printer (door closed, bed not at Z200) — a collision risk.',
      '“Eject plate & continue” is now the default for print failures (the previous “Skip job” default left the failed plate in the printer). “Skip job” stays available — only use it if you remove the plate yourself. Configurable under Configuration → Error strategy.',
    ],
  },
  {
    version: '1.0.101',
    de: [
      'Fehler behoben: Beim Auslösen eines Schritts im Sequenz-Editor (▶) kam „Network Error", obwohl der OTTOeject verbunden war. Ursache: die Bewegung wurde synchron abgewartet — bei einem echten Greifen/Auswerfen (20–60 s) brach die Verbindung vorher ab (zu kurzer Timeout bzw. Proxy). Der ▶-Test kehrt jetzt zurück, sobald die Bewegung GESTARTET ist, und zeigt „läuft…" statt abzubrechen. Betrifft Makro-, Klipper-GCode- und Printloom-Op-Schritte sowie die Live-Tests im Drucker-Tab und in der Steuerung.',
    ],
    en: [
      'Bug fix: triggering a step in the Sequence editor (▶) returned “Network Error” even though the OTTOeject was connected. Cause: the move was awaited synchronously — a real grab/eject (20–60 s) outlasted the timeout (or a proxy) and the connection dropped first. The ▶ test now returns as soon as the move has STARTED and shows “running…” instead of failing. Affects macro, Klipper-GCode and Printloom-op steps as well as the live tests in the Printer and Control tabs.',
    ],
  },
  {
    version: '1.0.100',
    de: [
      'Fehler behoben: Im Sequenz-Editor stürzte die Seite ab („Fehler auf dieser Seite"), sobald man einen Schritt per ▶ auslösen wollte. Ursache war eine Server-Fehlermeldung, die als Objekt statt als Text angezeigt wurde. Zusätzlich funktioniert der Einzel-Test jetzt für ALLE Makros (auch GRAB_FROM_RACK, MOVE_TO_PRINTER … mit Platzhaltern), nicht nur für die feste Liste — und Fehler erscheinen jetzt als lesbarer Text.',
      'Fehler behoben: Direkt nach einem Update war die Geräteliste manchmal leer (erst ein F5 brachte die Geräte zurück). Die App fragt jetzt kurz nach, wenn das gerade neu gestartete Backend noch nicht bereit war.',
    ],
    en: [
      'Bug fix: the Sequence editor crashed (“Error on this page”) as soon as you triggered a step with ▶. The cause was a server error being rendered as an object instead of text. Single-step test now also works for ALL macros (including GRAB_FROM_RACK, MOVE_TO_PRINTER … with placeholders), not just the fixed list — and errors now show as readable text.',
      'Bug fix: right after an update the device list was sometimes empty (only an F5 brought the devices back). The app now retries briefly when the just-restarted backend was not ready yet.',
    ],
  },
  {
    version: '1.0.99',
    de: [
      'Sequenz-Editor: neue Printloom-Op „Aus Magazin holen" — greift die frische Platte immer aus dem Magazin-Fach des Regals (global gesetztes Fach, z. B. 7) und zwar mit NOLIFT (die Platten liegen flach gestapelt). Ergänzt „Platte holen" (aus einem normalen Fach, mit Anheben).',
    ],
    en: [
      'Sequence editor: new Printloom op “Grab from magazine” — always grabs the fresh plate from the rack’s magazine slot (the globally set slot, e.g. 7) with NOLIFT (plates are stacked flat). Complements “Grab from rack” (from a normal slot, with lift).',
    ],
  },
  {
    version: '1.0.98',
    de: [
      'Stabilität: Printloom hält jetzt EINE dauerhafte Verbindung pro Drucker, statt bei fast jeder Aktion (Status-Abfrage, Kamera-Licht, Farm-Schritt) eine neue aufzubauen. Der X1C erlaubt nur wenige Verbindungen — das ständige Neu-Verbinden hat sie sich gegenseitig rauswerfen lassen (dauernder Verbindungsabbruch) und die App zum Hängen gebracht. Behoben: eine geteilte Verbindung mit Auto-Reconnect + gemeinsamer Status-Cache; alle Seiten teilen sich denselben Status.',
      'Drucker-Tab: der Wechsel lässt sich jetzt feiner steuern — neue Operation „Vor Drucker fahren", plus „Auswerfen" und „Einlegen (Place)" als getrennte Schritte. Jede Operation hat eine EIGENE Geschwindigkeit (M220), damit der Plattenwechsel so schnell und effizient wie möglich wird. Die globale Geschwindigkeit bleibt als Fallback.',
      'Sequenz-Editor: die Printloom-eigenen Operationen (Tür, Auswurf, Einlegen, Greifen …) lassen sich jetzt als Schritt „Printloom-Op" frei in Sequenzen einsetzen — wie die Geräte-Makros, aber immer mit der im Drucker-Tab eingestellten Position & Geschwindigkeit.',
    ],
    en: [
      'Stability: Printloom now keeps ONE persistent connection per printer instead of opening a new one for almost every action (status poll, camera light, farm step). The X1C only allows a few connections — the constant reconnecting made them evict each other (repeated connection drops) and froze the app. Fixed with a shared connection (auto-reconnect) + a common status cache that all pages share.',
      'Printer tab: the swap can be tuned more finely now — a new “Move to printer” operation, plus “Eject” and “Place” as separate steps. Each operation has its OWN speed (M220) to make the plate swap as fast and efficient as possible. The global speed remains as a fallback.',
      'Sequence editor: Printloom’s own operations (door, eject, place, grab …) can now be used freely as a “Printloom op” step — like the device macros, but always with the position & speed set in the Printer tab.',
    ],
  },
  {
    version: '1.0.97',
    de: [
      'Fehler behoben: Beim Feinjustieren im Drucker-Tab konnte ein leeres oder mit Komma eingegebenes Zahlenfeld (z. B. „17,5") den Test und die G-code-Anzeige lahmlegen (Server-Fehler → kein Klartext-G-code mehr, Werte schienen nicht zu greifen). Die Zahlenfelder akzeptieren jetzt Komma UND Punkt, und der Server ist robust gegen leere/ungültige Werte (nimmt dann den Standard).',
    ],
    en: [
      'Bug fix: while fine-tuning in the Printer tab, an empty field or a comma decimal (e.g. “17,5”) could break the test and the G-code display (server error → no more plaintext G-code, values seemed not to apply). Number fields now accept both comma and period, and the server is robust against empty/invalid values (falls back to the default).',
    ],
  },
  {
    version: '1.0.96',
    de: [
      'Drucker hinter dem letzten Regal: Auswurf, Einlegen und Tür wandern jetzt wieder korrekt mit der Regalzahl mit — X = eingegeben + (Regale−1)·Regal-Versatz, mit der GLOBALEN Regalzahl aus der Konfiguration. Bei 3 Regalen öffnet die Tür also weiter außen (hinter Regal 3), bei 1 Regal ohne Versatz. Jede Karte zeigt das effektive X an. (Wer den Drucker fix stehen hat: eigenen G-code nutzen — der wird absolut gesendet.)',
      'Geschwindigkeit: zusätzlich 25 % und 50 % für langsame, vorsichtige Fahrten.',
    ],
    en: [
      'Printer behind the last rack: eject, load and door again move correctly with the rack count — X = entered + (racks−1)·rack offset, using the GLOBAL rack count from Configuration. With 3 racks the door opens further out (behind rack 3), with 1 rack no offset. Each card shows the effective X. (Fixed printer position: use custom G-code — it is sent absolutely.)',
      'Speed: added 25 % and 50 % for slow, careful moves.',
    ],
  },
  {
    version: '1.0.95',
    de: [
      'Regalzahl, Fächer/Regal und Magazin-Fach gibt es jetzt nur noch an EINER Stelle: Konfiguration → Rack Configuration. Der Drucker-Tab (und der erzeugte G-code) lesen sie global von dort — die doppelten Felder im Drucker-Tab sind weg. Im Drucker-Tab bleiben nur die physischen mm-Werte (Start-X, Regal-Versatz X, Höhe Fach 1, Fach-Abstand). Behebt u. a. eine mögliche Magazin-Fach-Abweichung (falsche NOLIFT-Erkennung).',
      'Geschwindigkeit: Klick auf 100–500 % schickt jetzt sofort „M220 S…" an den OTTOeject (und gilt weiter für alle Test-/Farm-Bewegungen).',
    ],
    en: [
      'Rack count, slots/rack and magazine slot now live in ONE place only: Configuration → Rack Configuration. The Printer tab (and the generated G-code) read them globally from there — the duplicate fields in the Printer tab are gone. The Printer tab keeps only the physical mm values (start X, rack offset X, slot 1 height, slot spacing). Fixes a possible magazine-slot mismatch (wrong NOLIFT detection).',
      'Speed: clicking 100–500 % now immediately sends “M220 S…” to the OTTOeject (and still applies to all test/farm moves).',
    ],
  },
  {
    version: '1.0.94',
    de: [
      'Drucker-Tab: die eingegebene Position wird jetzt 1:1 gesendet — der automatische Rack-Versatz für Auswurf/Einlegen/Tür ist raus (er hatte X um (Regale−1)·Regal-Versatz verschoben, dadurch wirkte alles wie „3 Regale", auch nach Umstellen auf 1). Die Regal-Zahl beeinflusst nur noch Greifen/Ablegen.',
      'Neu: eigener, editierbarer G-code je Operation (Tür auf/zu, Auswurf, Einlegen) für die Feinjustage. „⚙ Eigenen G-code bearbeiten" lädt den berechneten G-code als Startpunkt; „Test" fährt genau diesen Text; „✕ zurück zu Werten" führt wieder zur X/Y/Z-Eingabe. Die Farm nutzt den eigenen G-code ebenfalls (wenn die Operation aktiviert ist).',
      'Neu: OTTOeject-Geschwindigkeit 100–500 % (M220) im Drucker-Tab — gilt für Live-Test und aktivierte Farm-Operationen.',
    ],
    en: [
      'Printer tab: the entered position is now sent 1:1 — the automatic rack offset for eject/load/door is gone (it shifted X by (racks−1)·rack offset, so everything behaved like “3 racks” even after switching to 1). Rack count now only affects grab/store.',
      'New: custom, editable G-code per operation (open/close door, eject, load) for fine-tuning. “⚙ Edit custom G-code” loads the computed G-code as a starting point; “Test” runs exactly that text; “✕ back to values” returns to X/Y/Z entry. The farm uses the custom G-code too (when the operation is enabled).',
      'New: OTTOeject speed 100–500 % (M220) in the printer tab — applies to live test and enabled farm operations.',
    ],
  },
  {
    version: '1.0.93',
    de: [
      'Neuer Tab „Drucker" ersetzt den Konfigurator: Modell wählen (X1C, P1S, P1P, A1, K1C, Elegoo CC, Anycubic Kobra S1, Flashforge AD5X oder „Anderer") und die Position jeder Aufgabe direkt einstellen — Tür öffnen/schließen, Platte auswerfen/einlegen, Greifen/Ablegen. Jede Operation hat einen Live-Test-Knopf (Printloom sendet den G-code direkt aus den Werten; nur OTTOEJECT_HOME bleibt Geräte-Macro). Kein Bearbeiten der Klipper-Config mehr nötig.',
      'Farm-Nutzung ist opt-in: je Operation ein Schalter „Farm nutzt diese Position". Standard AUS — die Auto-Farm fährt weiter die bewährten Geräte-Macros, bis du eine Operation nach dem Live-Test freischaltest. So wird nichts ungewollt umgestellt.',
      'Der alte Konfigurator (inkl. Config-Export slots.cfg/printer_calibration_variables.cfg und Regal-Schema) ist entfernt — die Positionen leben jetzt in Printloom und werden gespeichert.',
    ],
    en: [
      'New “Printer” tab replaces the configurator: pick a model (X1C, P1S, P1P, A1, K1C, Elegoo CC, Anycubic Kobra S1, Flashforge AD5X or “other”) and set the position of every task directly — open/close door, eject/load plate, grab/store. Each operation has a live test button (Printloom sends the G-code straight from the values; only OTTOEJECT_HOME stays a device macro). No more editing the Klipper config.',
      'Farm use is opt-in: a “Farm uses this position” switch per operation. Default OFF — the auto farm keeps running the proven device macros until you enable an operation after the live test. Nothing gets switched over unintentionally.',
      'The old configurator (incl. config export slots.cfg/printer_calibration_variables.cfg and rack schematic) is removed — the positions now live in Printloom and are saved.',
    ],
  },
  {
    version: '1.0.92',
    de: [
      'Mehrere Regale korrekt: Auswurf, Einlegen und Tür öffnen/schließen wandern jetzt automatisch mit der Regalzahl mit (X + (Regale−1)·Regal-Versatz), damit der Drucker immer HINTER dem letzten Regal (ganz links) angefahren wird — vorher landete die Tür bei 3 Regalen mitten im Regal. Standard ist AN; ein Hinweis zeigt den Versatz, ausschaltbar unter „Koordinaten je Operation".',
      'Auswurf-Startwerte an die OTTOmat3D-Referenz (mk01) angeglichen: X1C 425/340/17.5, P1S 421/334/15 (Auswurf = Einlegen).',
    ],
    en: [
      'Multiple racks fixed: eject, load and open/close door now shift automatically with the rack count (X + (racks−1)·rack offset), so the printer is always approached BEHIND the last rack (far left) — previously the door ended up in the middle of the racks with 3 racks. Default is ON; a hint shows the offset, can be turned off under “coordinates per operation”.',
      'Eject start values aligned with the OTTOmat3D reference (mk01): X1C 425/340/17.5, P1S 421/334/15 (eject = load).',
    ],
  },
  {
    version: '1.0.91',
    de: [
      'Neuer Weg: Printloom kennt jetzt ALLE Koordinaten und kann die Bewegungen direkt als G-code senden (Greifen, Ablegen, Auswurf, Einlegen, Tür auf/zu, Fach anfahren) — kein Config-Flashen, sofort wirksam. Nur OTTOEJECT_HOME bleibt Geräte-Macro. Der klassische Config-Export bleibt zusätzlich erhalten (beide Wege möglich).',
      'Im Konfigurator lassen sich die Start-Koordinaten je Operation eingeben (Start-X für Regal, Auswurf, Einlegen, Türen inkl. Pin-Abstand). Die Werte speichert Printloom und nutzt sie sowohl für den Config-Export als auch für den Live-G-code. Neue Live-Buttons: Magazin greifen / in R1/F1 ablegen zum Testen.',
      'Skalierung von rechts korrigiert: Regal 1 sitzt rechts (x_unclamp), jedes weitere Regal nach links Richtung Drucker; optional „Drucker hinter letztem Regal" (X = Start + (Regale−1)·Regal-Versatz). Das Schema ist entsprechend gespiegelt (Drucker links, Regal 1 rechts).',
    ],
    en: [
      'New path: Printloom now knows ALL coordinates and can send the motions directly as G-code (grab, store, eject, load, open/close door, approach slot) — no config flashing, instantly effective. Only OTTOEJECT_HOME stays a device macro. The classic config export remains available too (both ways possible).',
      'In the configurator you can enter the start coordinates per operation (start X for rack, eject, load, doors incl. pin distance). Printloom stores the values and uses them for both the config export and the live G-code. New live buttons: grab magazine / store to R1/S1 for testing.',
      'Fixed the build-from-the-right scaling: rack 1 sits on the right (x_unclamp), each further rack extends left toward the printer; optional “printer behind last rack” (X = start + (racks−1)·rack offset). The schematic is mirrored accordingly (printer left, rack 1 right).',
    ],
  },
  {
    version: '1.0.90',
    de: [
      'Live-Aktionen im Konfigurator erweitert: neben „Fach anfahren" gibt es jetzt Tür öffnen, Tür schließen, Platte einlegen und Platte aus dem Drucker holen — mit dem passenden Piktogramm des gewählten Druckers. (Braucht die aufgespielte printer_calibration_variables.cfg + Referenzfahrt; Tür-Aktionen nur bei Druckern mit Tür-Macro.)',
      'Das Bau-Schema zeigt jetzt die 2020-Alu-Profile zwischen den Regalen und bemaßt oben alle Abstände: Drucker ↔ Regal 1, Regal-Raster (Anfang 1 → Anfang 2 = Regal-Versatz X), Regalbreite und die lichte Weite zwischen zwei 2020-Trägern. Neues Feld „Regalbreite" (nur fürs Schema; geht nicht in die Klipper-Config ein).',
    ],
    en: [
      'Live actions in the configurator extended: besides “approach slot” there are now open door, close door, load plate and eject plate from the printer — with the matching pictogram of the selected printer. (Needs the flashed printer_calibration_variables.cfg + homing; door actions only for printers with a door macro.)',
      'The build schematic now shows the 2020 aluminium profiles between the racks and dimensions all distances at the top: printer ↔ rack 1, rack pitch (start 1 → start 2 = rack offset X), rack width and the clear width between two 2020 profiles. New field “Rack width” (schematic only; not part of the Klipper config).',
    ],
  },
  {
    version: '1.0.89',
    de: [
      'Konfigurator-Vorschau ist jetzt ein technisches Schema: links das Piktogramm des gewählten Druckers (geschlossen mit Tür bzw. offener Rahmen), rechts daneben die Regale — die nach rechts wachsen. Eingezeichnet sind die einzuhaltenden Abstände: Drucker ↔ Regal 1, Regal-Raster (Mitte–Mitte = Regal-Versatz X) und das Fach-Raster (Z-Schritt). Fächer bleiben anklickbar zum Anfahren.',
      'Hinweis für den Aufbau mit 2020-Alu-Profil (20 mm): das Regal-Raster muss mindestens Regalbreite + Profil + etwas Luft betragen. Maße sind schematisch (OTTOeject-X/Z in mm).',
    ],
    en: [
      'The configurator preview is now a technical schematic: the pictogram of the selected printer on the left (enclosed with door or open frame), the racks to its right — growing to the right. The required distances are drawn in: printer ↔ rack 1, rack pitch (centre-to-centre = rack offset X) and the slot pitch (Z step). Slots stay clickable to approach them.',
      'Note for building with 2020 aluminium extrusion (20 mm): the rack pitch must be at least rack width + profile + some clearance. Dimensions are schematic (OTTOeject X/Z in mm).',
    ],
  },
  {
    version: '1.0.88',
    de: [
      'Konfigurator erzeugt die Regal-Config jetzt skalierbar (slots.cfg): keine einzelnen Pro-Fach-Macros mehr, sondern eine Formel. Aufruf wie in der Farm — GRAB_FROM_RACK RACK=2 SLOT=5 / STORE_TO_RACK RACK=3 SLOT=1. Neuer Wert „Regal-Versatz X" (global_rack_x_gap): ein zusätzliches Regal verschiebt automatisch alles um eine Regalbreite. Pro-Regal-Feinkorrektur (rack_x_trim/rack_z_trim) ist vorbereitet. Das Magazin (oberste Etage) wird automatisch ohne Anheben gegriffen (NOLIFT).',
      'Die Drucker-Config nutzt jetzt die festen Macro-Namen, die die Farm-Sequenz tatsächlich aufruft (EJECT_FROM_BAMBULAB_X_ONE_C, LOAD_ONTO_BAMBULAB_X_ONE_C, OPEN/CLOSE_DOOR_BAMBU_X_ONE_C) — unabhängig vom gewählten Modell.',
      'Im Konfigurator lassen sich die Fächer in der Vorschau anklicken: nach einer Referenzfahrt fährt der OTTOeject das gewählte Fach mit den aktuellen Werten an (zum Kalibrieren, greift nicht).',
    ],
    en: [
      'The configurator now generates the rack config in a scalable way (slots.cfg): no more per-slot macros, just a formula. Called like the farm does — GRAB_FROM_RACK RACK=2 SLOT=5 / STORE_TO_RACK RACK=3 SLOT=1. New value “Rack offset X” (global_rack_x_gap): adding a rack automatically shifts everything by one rack width. Per-rack fine-tuning (rack_x_trim/rack_z_trim) is prepared. The magazine (top slot) is grabbed without lifting automatically (NOLIFT).',
      'The printer config now uses the fixed macro names the farm sequence actually calls (EJECT_FROM_BAMBULAB_X_ONE_C, LOAD_ONTO_BAMBULAB_X_ONE_C, OPEN/CLOSE_DOOR_BAMBU_X_ONE_C) — regardless of the chosen model.',
      'Slots in the configurator preview are now clickable: after homing, the OTTOeject approaches the chosen slot with the current values (for calibration, does not grab).',
    ],
  },
  {
    version: '1.0.87',
    de: [
      'CPU-Fix: Die Kamera-Streams (X1C-MJPEG, HLS, WebRTC) liefen weiter, auch wenn man längst auf einer anderen Seite war — Seiten bleiben für schnellen Wechsel im Hintergrund geladen, und die Videos dekodierten/transcodierten unsichtbar weiter (deutliche CPU-Last). Jetzt pausieren die Streams automatisch, sobald ihre Kachel nicht sichtbar ist, und laufen beim Zurückwechseln wieder an.',
      'Die X1C-Kamera wird zudem sparsamer transcodiert (6 statt 10 fps, max. 1280 px Breite) → weniger CPU im laufenden Betrieb.',
    ],
    en: [
      'CPU fix: camera streams (X1C MJPEG, HLS, WebRTC) kept running even after you’d navigated to another page — pages stay mounted in the background for fast switching, and the videos kept decoding/transcoding invisibly (noticeable CPU load). Streams now pause automatically when their tile isn’t visible and resume on return.',
      'The X1C camera is also transcoded more efficiently (6 instead of 10 fps, max 1280 px wide) → less CPU during operation.',
    ],
  },
  {
    version: '1.0.86',
    de: [
      'Konfigurator-Layout: Drucker- und Regal-Auswahl liegen jetzt oben nebeneinander, die generierte Klipper-Config steht in voller Breite darunter (beide Dateien nebeneinander) — übersichtlicher.',
    ],
    en: [
      'Configurator layout: printer and rack selection now sit side by side at the top, with the generated Klipper config full width below (both files side by side) — clearer.',
    ],
  },
  {
    version: '1.0.85',
    de: [
      'Neuer Tab „Konfigurator": Drucker wählen (X1C, P1S, P1P, A1, K1C, Elegoo CC, Anycubic Kobra S1, Flashforge AD5X), Regale/Fächer/Magazin und Maße einstellen — mit Live-Vorschau. Erzeugt fertige Klipper-Configs (storage_calibration_variables.cfg + printer_calibration_variables.cfg inkl. Tür-Macros) zum Kopieren/Download. Magazin-Option dabei.',
    ],
    en: [
      'New “Configurator” tab: pick the printer (X1C, P1S, P1P, A1, K1C, Elegoo CC, Anycubic Kobra S1, Flashforge AD5X), set racks/slots/magazine and dimensions — with live preview. Generates ready-made Klipper configs (storage_calibration_variables.cfg + printer_calibration_variables.cfg incl. door macros) to copy/download. Magazine option included.',
    ],
  },
  {
    version: '1.0.84',
    de: [
      'WICHTIG: Der „Drucken"-Knopf im Datei-Browser (Direktdruck) nutzt jetzt dieselbe sichere AMS-Logik wie die Auto-Farm — echtes Material + Farbe der Datei, Live-AMS-Abgleich (NIE materialübergreifend) und deine pro-Datei-Zuordnung. Fehlt das passende Filament im AMS (z. B. PETG nicht geladen), wird der Druck ABGEBROCHEN mit klarer Meldung, statt alles mit dem geladenen Filament (z. B. PLA „Latte Brown") zu drucken. Das war der letzte ungeschützte Pfad.',
    ],
    en: [
      'IMPORTANT: the “Print” button in the file browser (direct print) now uses the same safe AMS logic as Auto Farm — the file’s real material + color, live AMS matching (NEVER across materials) and your per-file mapping. If the matching filament isn’t loaded (e.g. PETG missing), the print is ABORTED with a clear message instead of printing everything with the loaded filament (e.g. PLA “Latte Brown”). This was the last unguarded path.',
    ],
  },
  {
    version: '1.0.83',
    de: [
      'Fix: AMS-Spulen wurden nicht erkannt/gelernt (0 Filamente), obwohl geladen — die Status-Antwort lieferte das AMS unter einem anderen Feld als das Frontend gelesen hat. Jetzt sehen Datei-Browser, Auto-Farm und das Filament-Lernen die AMS-Slots wieder.',
      'Filamente-Seite: Knopf „↻ Aus AMS aktualisieren" — liest die aktiven Spulen sofort ein und ergänzt neue (mit Rückmeldung, falls kein AMS erkannt wird).',
    ],
    en: [
      'Fix: AMS spools were not detected/learned (0 filaments) despite being loaded — the status response exposed the AMS under a different field than the frontend read. File browser, Auto Farm and filament learning see the AMS slots again.',
      'Filaments page: “↻ Refresh from AMS” button — reads the active spools immediately and adds new ones (with feedback if no AMS is detected).',
    ],
  },
  {
    version: '1.0.82',
    de: [
      'Fix „No AMS detected" trotz Online-Drucker: Bambu schickt das AMS nur im ersten Vollreport, danach nur Teil-Updates — die haben den Zustand bisher überschrieben, so ging das AMS verloren. Jetzt werden die Updates zusammengeführt (AMS bleibt erhalten), die Status-Abfrage wartet aktiv auf den Vollreport, und der Datei-Browser frischt die AMS-Slots alle 30 s auf.',
    ],
    en: [
      'Fix “No AMS detected” with an online printer: Bambu only sends the AMS in the first full report, then partial updates — these overwrote the state, losing the AMS. Updates are now merged (AMS is kept), the status query actively waits for the full report, and the file browser refreshes the AMS slots every 30 s.',
    ],
  },
  {
    version: '1.0.81',
    de: [
      'Manuelle AMS-Zuordnung pro Datei (Datei-Browser → „Filamente & AMS-Zuordnung"): je Filament der Datei einen AKTIVEN AMS-Slot wählen; wird pro Datei gespeichert und beim Druck verwendet. „↺ Automatisch" stellt die automatische Zuordnung (Material + Farbe) wieder her.',
      'Sicherheitsnetz: Auch eine manuelle Zuordnung darf das Material nicht kreuzen — wählst du z. B. für PETG einen PLA-Slot, gibt es eine Warnung und der Druck pausiert, statt falsch zu drucken.',
    ],
    en: [
      'Manual AMS mapping per file (File Library → “Filaments & AMS mapping”): pick an ACTIVE AMS slot for each filament of the file; saved per file and used when printing. “↺ Automatic” restores automatic mapping (material + color).',
      'Safety net: even a manual mapping may not cross materials — e.g. choosing a PLA slot for PETG warns and pauses the print instead of printing wrong.',
    ],
  },
  {
    version: '1.0.80',
    de: [
      'Filament-Bibliothek lernt aus dem AMS: kein fester Bambu-Katalog mehr — die Liste füllt sich automatisch aus den aktiven AMS-Spulen. Jede neu erkannte Material+Farbe-Kombination wird ergänzt und unten als „Material · Farbe hinzugefügt" gemeldet.',
      '„Alle löschen" leert die Bibliothek (wird danach neu aus dem AMS gelernt); manuelles Hinzufügen/Bearbeiten bleibt erhalten.',
    ],
    en: [
      'Filament library learns from the AMS: no fixed Bambu catalog anymore — the list fills automatically from the active AMS spools. Each newly detected material+color combination is added and announced at the bottom as “material · color added”.',
      '“Clear all” empties the library (then re-learns from the AMS); manual add/edit stays.',
    ],
  },
  {
    version: '1.0.79',
    de: [
      'WICHTIGER Sicherheits-Fix: Es wird NIE mehr materialübergreifend zugeordnet. Bisher konnte die Farm ohne passendes Material auf ein falsches ausweichen (z. B. PETG-Druck mit PLA). Jetzt nur exakt gleiches Material — fehlt es, pausiert die Farm zur manuellen Zuordnung, statt falsch zu drucken.',
      '„Pin filament" entfernt: Dateien werden nicht mehr auf ein Material/Farbe festgenagelt (das war die Ursache für den falschen Druck). Der Datei-Browser zeigt stattdessen die echten Filamente aus dem Druck (Material + Farbe); die AMS-Zuordnung erfolgt material- UND farbgenau automatisch oder manuell in der Queue.',
    ],
    en: [
      'IMPORTANT safety fix: never map across materials anymore. Before, with no matching material the farm could fall back to a wrong one (e.g. printing PETG with PLA). Now only the exact same material — if missing, the farm pauses for manual assignment instead of printing wrong.',
      'Removed “Pin filament”: files are no longer pinned to a material/color (that caused the wrong print). The file browser now shows the real filaments from the print (material + color); AMS mapping happens by exact material AND color, automatically or manually in the queue.',
    ],
  },
  {
    version: '1.0.78',
    de: [
      'Geräte bearbeiten: in Configuration → Geräte gibt es jetzt einen Stift-Knopf je Gerät — Name, IP, Port, Seriennummer & Access-Code ändern, ohne löschen & neu anlegen. Access-Code leer lassen = bleibt unverändert; der Gerätetyp bleibt fest.',
    ],
    en: [
      'Edit devices: Configuration → Devices now has a pencil button per device — change name, IP, port, serial & access code without deleting and re-adding. Leave the access code empty to keep it; the device type stays fixed.',
    ],
  },
  {
    version: '1.0.77',
    de: [
      'Einrichtungs-Status (Health-Check): Checkliste in System und am Ende des Setup-Wizards — Zeitzone, Drucker, OTTOeject, Regal, Homing-Datei: was bereit ist (✓), was offline ist (!) und was fehlt (✗).',
      'Regal-Live-Vorschau: im Setup-Wizard und im Rack Manager wird das Regal als Raster gezeigt und aktualisiert sich sofort beim Ändern von Regalen/Fächern/Fachhöhe.',
      '„+ Beispiel-Teil laden" in der Datei-Bibliothek: legt einen Demo-Druck an, um Bibliothek/Queue/Vorschau ohne echten Druck auszuprobieren.',
    ],
    en: [
      'Setup status (health check): a checklist in System and at the end of the setup wizard — time zone, printer, OTTOeject, rack, homing file: what is ready (✓), offline (!) or missing (✗).',
      'Live rack preview: the setup wizard and Rack Manager show the rack as a grid that updates instantly as you change racks/slots/slot height.',
      '“+ Load demo part” in the File Library: creates a demo print to try out library/queue/preview without a real print.',
    ],
  },
  {
    version: '1.0.76',
    de: [
      'Setup-Wizard: Zeitzone gleich im ersten Schritt (Willkommen) einstellbar — vorbelegt aus dem Browser, sofort gespeichert. Basis für Betriebszeiten & Uhrzeiten, damit die Farm nicht in UTC zur falschen Zeit startet.',
    ],
    en: [
      'Setup wizard: time zone right in the first step (Welcome) — prefilled from the browser, saved immediately. Basis for operating hours & times so the farm doesn’t start at the wrong time in UTC.',
    ],
  },
  {
    version: '1.0.75',
    de: [
      'Filament pro Datei fixieren (Datei-Bibliothek → „Filament fixieren"): das festgelegte Material/Farbe wird beim Drucken IMMER verwendet — kein Auto-Raten aus den Slicer-Metadaten mehr. Jetzt server-seitig dauerhaft gespeichert (übersteht Neuladen/Gerätewechsel) und treibt AMS-Matching + Vorschau (exakte Farbe).',
    ],
    en: [
      'Pin filament per file (File Library → “Pin filament”): the chosen material/color is ALWAYS used when printing — no more auto-guessing from slicer metadata. Now stored server-side permanently (survives reload/device change) and drives AMS matching + preview (exact color).',
    ],
  },
  {
    version: '1.0.74',
    de: [
      '„Nur exakte Farbe drucken" (Configuration → Auto Farm): wenn aktiv, weicht die Farm nicht mehr auf eine nur ähnliche Ersatzfarbe aus — ohne exakten Treffer pausiert sie und verlangt die manuelle AMS-Zuordnung, statt im falschen Farbton zu drucken.',
    ],
    en: [
      '“Print exact color only” (Configuration → Auto Farm): when on, the farm no longer substitutes a merely similar color — without an exact match it pauses and asks for manual AMS assignment instead of printing the wrong shade.',
    ],
  },
  {
    version: '1.0.73',
    de: [
      'AMS-Mapping-Vorschau pro Job: zeigt vor dem Druck je Filament den voraussichtlichen AMS-Slot mit Ampel — grün „exakt", gelb „ähnlich" (Ersatzfarbe), rot „kein Material".',
      'Farben im Klartext: AMS- und Datei-Farben werden nach Möglichkeit mit Bambu-Namen angezeigt (z. B. „Charcoal", „Terracotta") statt nur Hex.',
    ],
    en: [
      'Per-job AMS mapping preview: before printing, each filament shows the likely AMS slot with a traffic light — green “exact”, amber “similar” (substitute color), red “no material”.',
      'Plain-text colors: AMS and file colors now show Bambu names where possible (e.g. “Charcoal”, “Terracotta”) instead of just hex.',
    ],
  },
  {
    version: '1.0.72',
    de: [
      'Wichtiger Fix AMS-Farbwahl: Eine EXAKT passende Farbe wird jetzt immer bevorzugt. Vorher konnte eine nur farbähnliche, leerere Spule eine exakt passende verdrängen (z. B. „Latte Brown" statt des geladenen „Dark Red") — der Druck lief im falschen Filament. Drei Stufen: exakt → ähnlich (Ersatz) → weit weg; exakt schlägt immer ähnlich.',
    ],
    en: [
      'Important AMS color fix: an EXACT color match is now always preferred. Before, a merely similar but emptier spool could beat an exact match (e.g. “Latte Brown” instead of the loaded “Dark Red”) — printing in the wrong filament. Three tiers: exact → similar (substitute) → far; exact always beats similar.',
    ],
  },
  {
    version: '1.0.71',
    de: [
      'Behoben: Bei Multi-Material-Projektdateien (mehrere Filamente angelegt, eine Platte druckt aber nur eines) wurde fälschlich „Manuelle AMS-Zuordnung / keine Filament-Info" gemeldet. Es werden jetzt pro Platte nur die TATSÄCHLICH benutzten Filamente (Typ + Farbe) aus slice_info.config gelesen — die echte Farbe wird erkannt und das AMS-Matching verlangt keine ungenutzten Filamente mehr.',
    ],
    en: [
      'Fixed: multi-material project files (several filaments defined, but a plate prints only one) wrongly showed “Manual AMS assignment / no filament info”. Per plate, only the filaments actually USED (type + color) are now read from slice_info.config — the real color is detected and AMS matching no longer demands unused filaments.',
    ],
  },
  {
    version: '1.0.70',
    de: [
      'Behoben: Umsortieren WÄHREND des Start-Countdowns wirkt jetzt — der oberste wartende Job wird erst nach Ablauf des Countdowns bestimmt. Vorher startete trotz Tausch der zuvor oberste Job (z. B. Platte 1 statt der nach vorn gezogenen Platte 2).',
      'Auto-Start-Schalter wieder entfernt — die Farm läuft dauerhaft automatisch (kein „Jetzt starten" nötig).',
      'Planer zeigt jetzt auch die Platte je Job an (z. B. „P2/4").',
    ],
    en: [
      'Fixed: reordering DURING the start countdown now takes effect — the top waiting job is picked only after the countdown ends. Before, the previously-top job started despite the swap (e.g. plate 1 instead of the plate 2 you moved up).',
      'Removed the auto-start toggle again — the farm runs continuously and automatically (no “Start now” needed).',
      'Planner now also shows the plate per job (e.g. “P2/4”).',
    ],
  },
  {
    version: '1.0.69',
    de: [
      'Neuer „Auto-Start"-Schalter in der Warteschlange: standardmäßig EIN (voll automatisch wie bisher). Schaltest du ihn AUS, starten neu in den Leerlauf gekommene Jobs nicht von selbst — du legst die Reihenfolge in Ruhe fest und drückst dann „▶ Jetzt starten". Praktisch z. B. wenn du bei einer Mehr-Platten-Datei erst eine bestimmte Platte drucken willst.',
    ],
    en: [
      'New “Auto-start” toggle in the queue: on by default (fully automatic as before). Turn it off and newly idle jobs no longer start on their own — set the order calmly, then press “▶ Start now”. Handy e.g. when you want a specific plate of a multi-plate file to print first.',
    ],
  },
  {
    version: '1.0.68',
    de: [
      'Behoben: Eine Mehr-Platten-.3mf aus der Datei-Bibliothek („+ Queue") landete nur als EIN Job (Platte 1). Jetzt wird je Platte ein eigener Job angelegt (z. B. 13 Platten → 13 Jobs), jeweils mit Badge „Platte 3/13". (Der Auto-Farm-Picker war v1.0.67 der falsche Weg — Jobs kommen aus der Bibliothek.)',
    ],
    en: [
      'Fixed: a multi-plate .3mf added from the File Library (“+ Queue”) only became ONE job (plate 1). Now each plate gets its own job (e.g. 13 plates → 13 jobs), each with a “Plate 3/13” badge. (v1.0.67 fixed the wrong path — jobs are added from the library.)',
    ],
  },
  {
    version: '1.0.67',
    de: [
      'Mehr-Platten-.3mf: beim Hinzufügen werden jetzt automatisch ALLE Platten als eigene Jobs angelegt — kein Platten-Auswahlbalken mehr. Jeder Job zeigt „Platte 3/13".',
      'Behoben: der Platten-Auswahlbalken blieb oben hängen, obwohl die Jobs längst aus der Warteschlange entfernt waren.',
    ],
    en: [
      'Multi-plate .3mf: adding now creates a job for EVERY plate automatically — no more plate selection bar. Each job shows “Plate 3/13”.',
      'Fixed: the plate selection bar stayed at the top even after the jobs had been removed from the queue.',
    ],
  },
  {
    version: '1.0.66',
    de: [
      'Datei-Browser: mehrere markierte Dateien lassen sich jetzt auf einmal löschen (Knopf „Löschen (N)" in der Auswahl-Leiste, eine Sicherheitsabfrage).',
    ],
    en: [
      'File browser: multiple selected files can now be deleted at once (“Delete (N)” button in the selection bar, single confirmation).',
    ],
  },
  {
    version: '1.0.65',
    de: [
      'Fix: Nach längerer Wartezeit (leere Warteschlange, Magazin auffüllen, Regal voll) schalteten die OTTOeject-Motoren ab und verloren das Homing — der nächste Job scheiterte mit „Must home axis first" und der Arm holte keine Platte. Die Farm homed jetzt in dem Fall automatisch und wiederholt den Schritt.',
    ],
    en: [
      'Fix: after a longer wait (empty queue, refilling the magazine, rack full) the OTTOeject motors switched off and lost their homing — the next job failed with “Must home axis first” and the arm grabbed no plate. The farm now re-homes automatically in that case and retries the step.',
    ],
  },
  {
    version: '1.0.64',
    de: [
      'Uhrzeit (lokale Zeit) oben rechts in der Kopfleiste neben den Status-Anzeigen.',
    ],
    en: [
      'Local time shown at the top right of the header bar next to the status pills.',
    ],
  },
  {
    version: '1.0.63',
    de: [
      'Drucker-Fehler (HMS) verständlicher: Meldung zeigt Schweregrad + Kurzbeschreibung, und der Fehlercode ist ein Direktlink auf die Bambu-Wiki-Seite mit der genauen Erklärung.',
      'Pause / Fortsetzen / Stop im Auto Farm steuern jetzt auch den X1C direkt — der Drucker pausiert, setzt fort bzw. bricht den Druck mit ab.',
      'Zeitzone in der Konfiguration auswählbar (Basis für die Betriebszeiten) und speicherbar.',
    ],
    en: [
      'Clearer printer errors (HMS): the message shows severity + a short description, and the error code is a direct link to the Bambu wiki page with the exact explanation.',
      'Pause / Resume / Stop in Auto Farm now also drive the X1C directly — the printer pauses, resumes or cancels the print accordingly.',
      'Time zone is now selectable in Configuration (basis for operating hours) and saved.',
    ],
  },
  {
    version: '1.0.62',
    de: [
      'Bugfix Betriebszeiten: Zeiten werden jetzt in deiner lokalen Zeitzone geprüft. Der Container lief in UTC, dadurch startete die Farm Stunden zu spät (z. B. „Start ab 05:00" erst um 07:00).',
      'Projekte-Tab komplett neu: mehrere benannte Projekte, Dateien mit Stückzahl sammeln, „Drucken" startet bzw. füllt die Auto Farm automatisch, fertige Objekte werden pro Stück abgehakt (2/3 …).',
      'Planer: Preis-/€-Spalte entfernt.',
      'System: Backup-Warnung sitzt wieder direkt am „Update installieren"-Knopf (Patchnotes ans Ende der Karte verschoben).',
    ],
    en: [
      'Fix operating hours: times are now evaluated in your local timezone. The container ran in UTC, so the farm started hours late (e.g. “start at 05:00” only fired at 07:00).',
      'Projects tab rebuilt: multiple named projects, collect files with quantities, “Print” auto-starts or fills Auto Farm, finished objects are ticked off per piece (2/3 …).',
      'Planner: removed the price/€ column.',
      'System: the backup warning is back right next to the “Install update” button (patch notes moved to the end of the card).',
    ],
  },
  {
    version: '1.0.61',
    de: [
      'Job-Karten in der Warteschlange kompakter: Höhe + Fächer-Bedarf steht oben rechts; Fach-Anzeige, Filament-Punkte und das AMS-Dropdown entfallen. Die manuelle AMS-Festlegung erscheint nur noch, wenn die Farm wirklich darauf wartet.',
    ],
    en: [
      'More compact queue job cards: height + slot demand now top-right; the slot label, filament dots and AMS dropdown are gone. The manual AMS picker only appears when the farm is actually waiting for it.',
    ],
  },
  {
    version: '1.0.60',
    de: [
      'Auto-Farm-Planer zeigt jetzt zusätzlich den Tag an (heute / morgen / +N Tage), da ein Job durch Betriebszeiten erst an einem späteren Tag fertig werden kann.',
    ],
    en: [
      'Auto Farm planner now also shows the day (today / tomorrow / +N days), since operating hours can push a job’s finish to a later day.',
    ],
  },
  {
    version: '1.0.59',
    de: [
      'Betriebszeiten jetzt pro Wochentag einzeln einstellbar (eigenes Von–Bis je Tag, Tag ganz abschaltbar, „auf alle Tage übernehmen").',
      'Auto-Farm-Planer berücksichtigt die Betriebszeiten: die Fertig-Uhrzeit enthält jetzt die Wartezeit bis zum nächsten Zeitfenster.',
    ],
    en: [
      'Operating hours can now be set per weekday (own from–to per day, a day can be turned off entirely, “apply to all days”).',
      'Auto Farm planner now accounts for operating hours: the finish time includes the wait until the next window.',
    ],
  },
  {
    version: '1.0.58',
    de: [
      'Steuerung: Holen nur noch aus dem Magazin (Fach 7), Einlagern nur in die Lager-Fächer (1–6). Aus den Lager-Fächern wird nicht mehr geholt.',
    ],
    en: [
      'Control page: grab only from the magazine (slot 7), store only into the storage slots (1–6). Storage slots are no longer grabbed from.',
    ],
  },
  {
    version: '1.0.57',
    de: [
      'Auto-Farm-Layout: feineres, weiterhin einrastendes Raster zum Anordnen der Kacheln.',
      'Auto Farm: zweite Kamera (unten) lässt sich ausblenden.',
      'Steuerung nutzt während eines Farm-Laufs die Live-Verbindung der Farm, statt alle 15 s neu zu verbinden.',
      'System: Patchnotes der letzten Updates hier unter „Version" (Sprache folgt der Auswahl unten links).',
    ],
    en: [
      'Auto Farm layout: finer, still-snapping grid for arranging the panels.',
      'Auto Farm: the second (bottom) camera can be hidden.',
      'Control page uses the farm’s live connection during a run instead of reconnecting every 15 s.',
      'System: patch notes for recent updates shown here under “Version” (follows the language selected at bottom left).',
    ],
  },
  {
    version: '1.0.56',
    de: [
      'Auto Farm läuft jetzt im Dauerbetrieb: Start läuft bis zum manuellen Stopp oder Update — kein Auto-Stopp bei leerer Warteschlange.',
      'Neuer Job aus dem Leerlauf startet nach einem 15-Sekunden-Countdown (oben im Header sichtbar).',
      'Fächer werden live beim Druckstart berechnet und nicht mehr vorab angezeigt — nur der startende Job erscheint im Regal.',
      'Regal voll: die fertige Platte wartet im Drucker, bis genug Fächer übereinander frei sind, dann geht es automatisch weiter.',
      'Geringerer Speicherverbrauch (Logging und malloc-Tuning).',
    ],
    en: [
      'Auto Farm now runs continuously: Start runs until you stop it or an update arrives — no auto-stop on an empty queue.',
      'A new job out of idle starts after a 15-second countdown (shown in the header).',
      'Slots are computed live at print start and no longer shown in advance — only the starting job appears in the rack.',
      'Rack full: the finished plate waits in the printer until enough stacked slots are free, then continues automatically.',
      'Lower memory usage (logging and malloc tuning).',
    ],
  },
  {
    version: '1.0.55',
    de: [
      'Betriebszeiten/Zeitfenster: neue Drucke nur innerhalb eines gewählten Fensters starten (über Nacht möglich); laufende Drucke werden nie unterbrochen.',
      'Fix: Teil-Einstellungen (Farm/Strom/Fehlerstrategie) überschrieben sich gegenseitig nicht mehr — es wird jetzt zusammengeführt.',
    ],
    en: [
      'Operating hours/time windows: start new prints only within a chosen window (overnight supported); running prints are never interrupted.',
      'Fix: partial settings (farm/power/error-strategy) no longer overwrite each other — they are merged now.',
    ],
  },
  {
    version: '1.0.54',
    de: [
      'Fix: Fehler-Banner blieb nach „Fortsetzen" hängen — wird beim Fortsetzen jetzt gelöscht.',
      'Druck lässt sich direkt vom Dashboard aus fortsetzen.',
    ],
    en: [
      'Fix: the error banner stayed after “Resume” — it is now cleared on resume.',
      'A print can be resumed directly from the dashboard.',
    ],
  },
  {
    version: '1.0.53',
    de: [
      'Fächer-Toleranz konfigurierbar (Rack Manager).',
      'Geteilter WebSocket-Live-Kanal für Status; leichteres Aktivitäts-Log; sauberere Logik.',
    ],
    en: [
      'Configurable slot tolerance (Rack Manager).',
      'Shared WebSocket live channel for status; lighter activity log; cleaner logic.',
    ],
  },
  {
    version: '1.0.52',
    de: [
      'Fix: doppelte MQTT-Verbindung beim erneuten Senden einer Datei.',
      'Private IP-Adressen aus dem Projekt entfernt.',
    ],
    en: [
      'Fix: duplicate MQTT connection when re-sending a file.',
      'Removed private IP addresses from the project.',
    ],
  },
]
