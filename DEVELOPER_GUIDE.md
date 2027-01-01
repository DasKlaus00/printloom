# Printloom — Entwickler-Leitfaden

Für alle, die am Code mitarbeiten. Nutzer-Doku steht in der [README](README.md),
Einrichtung eines Servers in [docs/DEBIAN_SETUP.md](docs/DEBIAN_SETUP.md), die
Installation ohne Docker in [docs/INSTALL-NATIVE.md](docs/INSTALL-NATIVE.md).

Sprache im Projekt ist **Deutsch**: Kommentare, Commits, Oberfläche (Englisch über
`tr()`). Changelog zweisprachig.

## Inhalt

1. [Aufbau](#aufbau)
2. [Lokal entwickeln](#lokal-entwickeln)
3. [Arbeitsweise und Releases](#arbeitsweise-und-releases)
4. [Farm: Störungen, Neustart, Handgriffe](#farm-störungen-neustart-handgriffe)
5. [Regeln im Code](#regeln-im-code)
6. [Testing](#testing)
7. [Sprachen (i18n)](#sprachen-i18n)
8. [Design](#design)

---

## Aufbau

```
backend/                 FastAPI (Python 3.11), SQLite + JSON-Dateien unter db/
  app/main.py            App, Router, Herkunfts-Sperre, Auslieferung des Frontends
  app/paths.py           Datenordner je Laufzeit (Docker /app, nativ, Dev backend/)
  app/routers/           HTTP-Endpunkte
    autofarm.py          Farm-Zyklus (globaler _farm), Warteschlange, Sequenzen
    printer.py           Bambu-Drucker: Status, Kamera, Einstellungen
    control.py           OTTOeject: Bewegung, Geometrie, Notaus-Sperre
    system.py            Version, Update, Backup, Diagnose
    mcp.py               KI-Zugriff: MCP-Protokoll, Schlüssel, Hochlade-Links
    bed_check.py         Druckbett-Prüfung: Sperren, Fahrt, Bild, Bestätigung
    night.py             Vorschau vor der Nacht, Bericht am Morgen (nur GET)
    rack_manager.py …    Regal, Dateien, Projekte, Profile, Filamente, Push
  app/services/          Logik ohne HTTP — hier gehört Neues hin
    bambu_manager.py     EINE persistente MQTT-Verbindung je Drucker
    ottoeject_motion.py  G-code-Erzeugung, Geometrie
    arm_owner.py         nur EIN Printloom steuert den Arm
    arm_accel.py         erhöhte Beschleunigung merken und zurücksetzen
    step_times.py        Dauer je Schritt eines Plattenwechsels (nur Anzeige)
    calibration.py       Einmessen: Armposition → Geometrie, Anfahren, Einzelschritte (ohne Netz)
    geometry_fix.py      zu einer roten Geometrie-Meldung: welcher Wert, um wie viel
    start_checks.py      was die Farm fahren würde, geprüft vor dem Start
    print_file.py        .3mf/.gcode lesen (Platten, Höhe, Filament, AMS-Zuordnung)
    ams_match.py         AMS-Abgleich (Material + Farbe)
    rack_store.py        Regal-Datei mit Sperre
    rack_logic.py        Belegung, Plattenquelle, Ablagefach; Bauart und Inhalt je Regal
    store_room.py        Kompakt-Regal: Fachwahl in Millimetern, warum kein Fach frei ist
    plate_target.py      wohin nach einer Entnahme die leere Platte gehört
    rack_setup.py        Umbau: Regale je Bauart neu berechnen (auch gemischt)
    forecast.py          Vorhersage: welcher Auftrag kommt in welches Fach (nur lesen)
    night_plan.py        Uhrzeiten zur Vorhersage, Bericht (reine Funktionen)
    nightly.py           Tägliche Sicherung auf diesem Rechner, Morgenbericht
    maintenance.py       Wartungszähler: Plattenfahrten und Druckstunden
    end_height.py        Höchster Druck, den der Arm holt; Bettfahrt nach dem Druck
    farm_help.py         Störungen: Titel, was zu tun ist, erlaubte Knöpfe
    hms.py               Meldungen des Bambu-Druckers, auch die seiner Kamera
    mcp_tools.py         Werkzeuge für KI-Programme (rufen die eigenen Endpunkte auf)
    mcp_access.py        Betriebsart und Schlüssel (nur als Hash gespeichert)
    bed_check.py         Druckbett-Prüfung: Fahrt berechnen, Druckhöhe, Referenzbild, Protokoll
    credentials.py       Was ist ein Geheimnis, Backup-Verschlüsselung
    updater.py           Update über den Docker-Socket (Helfer-Container)
  tests/                 pytest
frontend/                React 18 + Vite + Tailwind
  src/pages/             Seiten
  src/components/        Navigation, Layout-Bausteine
  src/services/          api.js, i18n.js, theme.js, Rechenlogik
orca-plugin/             OrcaSlicer-Plugin (eine Datei, läuft in Orcas Python 3.12)
  printloom_orca.py      Farm-Check, Drucker-Agent „Printloom“, Tab — urteilt nicht selbst,
                         sondern fragt /api/slicer/… (backend/app/routers/slicer.py)
  tests/                 mit Ersatz für Orcas `orca`-Modul und lokalem HTTP-Server
desktop/                 Windows-Paket (PyInstaller + Inno Setup)
scripts/                 Native Linux-Installation (install-/update-native.sh)
```

Datenordner: `PRINTLOOM_DATA_DIR`, sonst `/app` (Docker) bzw. `backend/` (Dev).
Die Tests setzen ihn in `backend/tests/conftest.py` auf einen Temp-Ordner.

## Lokal entwickeln

```bash
# Backend auf :8000
cd backend
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
python -m uvicorn app.main:app --port 8000

# Frontend auf :3000 (Vite leitet /api an :8000 weiter)
cd frontend
npm install
npx vite --port 3000
```

Python 3.11 oder 3.12 nehmen — mit neueren Versionen gibt es für einige Pakete
(pydantic-core) noch keine fertigen Wheels.

Image selbst bauen: `docker build -t printloom:dev .`, dann in `docker-compose.yml`
`image: printloom:dev` eintragen.

## Arbeitsweise und Releases

**Kanäle.** `beta` → Image `:beta`, `main` + Tags `vX.Y.Z` → `:latest`. Jeder Push
auf `beta` startet `.github/workflows/docker-publish.yml`: erst die Tests
(`tests.yml`), dann der Multi-Arch-Build (amd64 + arm64), 3–8 Minuten.

**Änderungen** gehen, wenn alle Prüfungen grün sind, direkt auf `beta` — so arbeitet
das Projekt. Beiträge von außen kommen über einen Zweig und einen Pull Request nach
`beta` (`tests.yml` läuft am PR):

```bash
git switch -c <name>/<thema> beta
# … Änderungen, Tests …
git push -u origin <name>/<thema>
# Pull Request nach beta öffnen
```

**Jedes Release:**

1. Version in `backend/version.txt` (ohne Zeilenumbruch am Ende) und
   `frontend/src/version.js`.
2. Eintrag oben in `frontend/src/changelog.js`, `de` und `en`, für Nutzer geschrieben.
3. Englische Fassung jedes neuen `tr('…')`-Textes in `frontend/src/services/i18n.js`
   und eine Übersetzung in jedem ausgelieferten Sprachpaket (`frontend/src/services/lang/`).
4. Commit `vX.Y.Z — <Kurzbeschreibung>`, Stichpunkte darunter.
5. Backend-Tests, Plugin-Tests (`python -m pytest -q orca-plugin/tests`),
   Frontend-Tests, `npm run lint:ci`, `npm run build` — alles grün.

**Stabil machen** — erst nach einem Test auf der echten Farm: GitHub → Actions →
**„Promote (Beta → Stabil)"** → Version und Digest eingeben. Den Digest zeigt die
System-Seite der getesteten Farm („Installiertes Image: sha256:…"). Der Workflow
prüft, dass das Image zum beta-Commit genau dieses ist, taggt es als `:latest`,
`:main`, `:X.Y.Z` und `:X.Y` um (kein Neubau) und setzt erst danach Tag und `main`.

Ein Push auf `main` baut kein `:latest` mehr. Solange `promote.yml` noch nicht auf
`main` liegt, gibt es nur den Hand-Rückfall
(`git tag -a vX.Y.Z && git push origin vX.Y.Z`, `git push origin beta:main`). Dabei baut
der Tag-Push `:latest`, `:X.Y.Z` und `:X.Y` neu (metadata-action, `latest=auto` bei
`type=semver`) — ein Neubau aus dem Tag, nicht das getestete Beta-Image. Nur Promote
taggt genau das getestete Image um.

**Prüfsummen.** Das Native-Paket (`native-latest`/`native-beta`) liegt mit
`.sha256` im Release; `install-native.sh` und `update-native.sh` entpacken nur bei
passender Summe. Der Windows-Build schreibt `Printloom-Setup-X.Y.Z.exe.sha256`
daneben; die App prüft den Download gegen den `digest`, den GitHub für jedes
Release-Asset meldet, sonst gegen diese Datei. Fremde Actions sind auf Commit-SHAs
festgelegt (Tag als Kommentar).

**Versionsanzeige.** Die Version steht als Label `org.opencontainers.image.version`
im Image. Die App liest es für „v1.1.x verfügbar" und meldet „wird gebaut", solange
`version.txt` im Branch neuer ist als das Image.

## Windows-Paket bauen

Die native Windows-App (Tray + Browser) entsteht aus demselben Code:

```powershell
powershell -File desktop\build_windows.ps1
```

Voraussetzungen und Ablauf stehen oben im Skript: `.venv-build` (Python 3.12 mit
`backend/requirements.txt`, PyInstaller, pystray, pillow), Node/npm und Inno Setup 6.
Das Skript holt ein festes, per SHA-256 geprüftes `ffmpeg` (`desktop/fetch_ffmpeg.py`),
baut das Frontend neu, packt alles mit PyInstaller (`desktop/printloom.spec`) und baut
den Installer (`desktop/installer.iss`). Jeder Schritt bricht bei einem Fehler ab.
Ergebnis: `desktop/Output/Printloom-Setup-X.Y.Z.exe` und daneben `.sha256` — beide
gehören ins GitHub-Release. Die App startet auf `127.0.0.1:8756`, Daten in
`%APPDATA%\Printloom` (`backend/app/paths.py`).

## OrcaSlicer-Plugin entwickeln

`orca-plugin/printloom_orca.py` ist eine einzelne Datei für Orca ab 2.5. Es urteilt
nicht selbst, sondern fragt Printloom (`/api/slicer/…`, `backend/app/routers/slicer.py`);
Printloom liefert es unter `/api/slicer/plugin` aus, damit Plugin und Server
zusammenpassen. Was Orcas Agent- und Geräte-Schnittstelle erwartet, steht in Orcas
`MoonrakerPrinterAgent.cpp`, nicht in der Doku. Fehler im Plugin landen in Orcas
`log\python_*.log` (Windows: `%APPDATA%\OrcaSlicer`). Tests:
`python -m pytest -q orca-plugin/tests`. Bei Änderungen die Plugin-Version in der
Datei hochzählen — Nutzer müssen es in Orca neu installieren.

## KI-Zugriff (MCP)

`POST /api/mcp` spricht Streamable HTTP, von Hand und ohne weitere Abhängigkeit, zustandslos und
nur mit JSON: den Standard 2026-07-28 und die älteren mit `initialize`. Ein neues Werkzeug kommt
in `TOOLS` (`services/mcp_tools.py`):

- Es ruft über `Api` einen vorhandenen Endpunkt auf, nie eine Farm-Funktion direkt. So gelten
  alle Sperren der Oberfläche.
- Was etwas ändert, bekommt `control=True`.
- `needs` nennt Bereich und Stufe aus `mcp_access.AREAS` (Rechtetabelle auf der Seite KI-Zugriff).
  Streift ein Werkzeug einen zweiten Bereich, lässt es dessen Angaben weg, wenn er gesperrt ist
  (`_status`). Ein neuer Bereich ist gesperrt, sobald jemand Rechte eingestellt hat; Bereiche in
  `mcp_access.OPT_IN` sind es immer, bis sie jemand freigibt.
- Was nur ein Mensch vor der Anlage wissen kann (Greifer leer, Notaus lösen), wird kein Werkzeug.
  Einzige Ausnahme ist das Druckbett, wenn der Nutzer es freigibt (siehe unten). `print_now` lässt sich das leere Bett vom Nutzer sagen und lehnt trotzdem ab,
  solange Printloom selbst einen Druck darauf gebucht hat. Wann eine KI starten und fortsetzen darf, entscheidet `autofarm._refuse_ai`;
  Fehlerklassen gelten als gesperrt, solange sie nicht in `farm_help.NO_LOOK` stehen.
- Betriebsart und Schlüssel verwaltet `/api/system/ai-access`, nie ein Pfad unter `/api/mcp`:
  Der darf am Proxy von der Anmeldung ausgenommen sein.
- Ausgaben laufen durch `support_log.clean`: Sie gehen an den Anbieter der KI.

### Druckbett-Prüfung

`check_bed` fährt das Bett auf die Prüfhöhe und liefert Kamerabild, Referenzbild und eine Prüf-ID;
`confirm_bed_empty` löst sie ein (2 Minuten, einmal). Recht „bed“, ab Werk gesperrt. Nur X1, X1C, X1E.

- Reihenfolge der Fahrt: Bett ganz nach unten, Kopf nach hinten, Bett in Etappen hoch. Nie `G28`.
- Das Bett fährt nur, wenn die Höhe des letzten Drucks bekannt ist und 20 mm Abstand bleiben. Bekannt
  heißt: Name und Startzeit gehören zu dem Druck, den Printloom gesendet hat (`is_our_run`), und die
  Höhe steht im Kopf des Slicers und passt zu den Bahnen (`print_file.slicer_height`). Sonst nur ein Foto.
- Der Drucker-Cache gilt erst nach einem Vollreport auf der laufenden Verbindung
  (`bambu_manager.steady`, `fresh_report`). Ein Teil-Telegramm nach einem Abriss genügt nicht: Dann
  steht dort noch der Druck von davor. Ändert sich während der Prüfung irgendetwas, hält das Bett an.
- `clean` in `bed_print` sagt, ob das Bett vor dem Druck nachweislich frei war. „empty“ oder „plate“
  allein beweist das nicht, denn einen Druck vom Display bucht Printloom nie. `plate_after` merkt sich
  deshalb, welcher Druck der letzte war, bevor die Platte hineinkam.
- Die laufende Farm merkt sich den letzten Druck, den der Drucker nannte (`_known_run`). Meldet er vor
  dem Homing, Einlegen oder Senden einen fremden, gilt das Bett als belegt (`_foreign_print`, geprüft in
  `_printer_gate`). Lag schon eine Platte darin, beginnt der Job neu. Ohne vollständigen Bericht hält die
  Farm an. Bei gestoppter Farm und bei Druckern, die keine `gcode_start_time` melden, greift das nicht.
- `bed` gehört zu EINEM Drucker. Ein Direktdruck auf einem anderen steht in `_other_beds` (überlebt den
  Neustart): Ein Farmstart auf diesem Drucker fragt erst nach dem Bett, die Übernahme eines Laufs auf
  dem ersten bleibt möglich.
- Prüfhöhe und Referenzbild legt ein Mensch auf der Seite KI-Zugriff fest. Bis dahin wird die Fahrt nur
  berechnet und ins Log geschrieben.
- Bestätigt wird „plate“ (leere Platte liegt), nie „empty“: Sonst legte der Arm eine zweite darauf.
  Frei ist nur der Direktdruck, 10 Minuten lang und nur, solange sich nichts ändert.
- Printloom kann nicht prüfen, ob die KI das Bild richtig beurteilt.

Tests: `backend/tests/test_mcp.py`, `backend/tests/test_bed_check.py`, `frontend/src/services/mcpSetup.test.js`.

## Farm: Störungen, Neustart, Handgriffe

- Eine Störungsklasse braucht einen Eintrag in `farm_help` und, wenn die Reaktion wählbar ist, in
  `farm_settings` und im `ERROR_CATALOG` der Konfiguration.
- `camera_warning` (ab Werk aus) wertet kein Bild aus. Printloom liest nur die Meldung des Druckers
  und darf warnen oder anhalten, nie etwas starten oder bewegen.
- Nach einem Neustart fährt nichts von allein weiter. Übernehmen lässt sich ein Druck nur, wenn der
  Drucker nachweislich noch genau diesen Druck meldet (`_adoptable`). Der Snapmaker U1 meldet keine
  Startzeit; dort geht das nie.
- Reservierte Fächer („printing“) werden erst frei, wenn Greifer und Drucker als leer bestätigt sind
  (`_end_recovery`). Lief beim Neustart das Einlagern, ist das Fach belegt („locked“). „off“ heißt dagegen: leer und von Hand gesperrt, nur dieses Fach fällt aus.
- Greift jemand von Hand, merkt sich `set_hand_plate` die Platte am Greifer. Der Schnelltest der
  Kalibrierung fährt dann nicht. „Auswerfen“ von Hand bucht den Greifer als „unknown“.
- „Ablegen“ von Hand sperrt das Zielfach (`hand_store`), wenn ein Druck am Greifer hängen kann oder
  einer im Drucker liegt, der kein gebuchter Direktdruck ist (`bed_print.direct`). Nennt der Befehl
  dann kein Fach, fährt der Arm nicht. `bed_job_id` im Zustand sagt auch nach einem Neustart, wessen
  Druck im Drucker liegt. Buchungen am Bett nimmt nur `restore_bed` zurück.
- Der Tag- und Nachtplan (`dayNightPlan.js`, `dayNightCompute.js`) ist nur ein Vorschlag. Er rechnet
  mit der Vorhersage des Servers (`forecast.py`); sortiert wird erst auf Knopfdruck.
- `rack_overrides` in der Regal-Datei (Bauart und Inhalt je Regal) kennen Versionen bis 1.1.102 nicht:
  Wer eine gemischte Anlage zurückstuft, muss vorher auf eine Bauart umstellen.

### Nur ein Printloom am Arm

`services/arm_owner.py`. Wer steuert, steht in der Moonraker-Datenbank des OTTOeject (Namensraum
`printloom`), dort sehen es beide Installationen. Vor jeder Bewegung wird frisch gelesen.

- Ein fremder oder unlesbarer Eintrag und eine nicht antwortende Datenbank sperren die Fahrt. Der
  Eintrag verfällt nie. Der Notaus geht trotzdem.
- Hat Moonraker keine Datenbank, gibt es keine Sperre (nur eine Log-Zeile).
- Gewechselt wird nur bewusst: `POST /api/control/arm-owner/take-over`. Ist zuletzt der andere
  gefahren, fährt nichts, bis ein Mensch Greifer, Bett und Regal bestätigt
  (`POST /api/control/arm-owner/check`). `GET /api/control/arm-owner` liest nur.
- Die Kennung der Installation steht in `db/instance_id.json`. Sie ist nicht im Backup und darf beim
  Kopieren einer Installation nicht mit: Sonst halten sich beide für den Besitzer.
- Eine Version ohne diese Sperre beachtet sie nicht.

### Kompakt-Regal: Fachwahl und Entnehmen

- Fachwahl und die Prüfungen vor Auswerfen und Einlagern fragen dieselbe Funktion
  (`rack_logic.store_blocker`): Was die Wahl nimmt, lehnt kein Tor ab. Die Millimeter hängt
  `store_room.planning` als `_room` an eine Kopie der Regal-Daten; die wird nie gespeichert.
- Ein neuer Druck braucht als Zugabe die eingestellte, mindestens aber Hub + 4 mm. Liegendes rechnet
  mit der eingestellten. Bei eigenem G-code fürs Einlegen ist der Hub unbekannt.
- Greiferdicke und freie Höhe über Fach 1 (beide gemessen) erlauben es, Lücken zu nutzen; der Griff
  wird dann in Millimetern geprüft (`compact_grip_problem`, Störung `grip_blocked`).
- `POST /api/rack-manager/slots/{id}/taken` merkt die Entnahme nur vor (`rack_store.TAKEN`): Bis zum
  Ende der Frist (10 s + 3 s) bleibt das Fach für jede Fahrt belegt, `…/taken/undo` entfernt die
  Marke. `release_expired` entscheidet als einzige Stelle über den Ablauf. Nach einem Neustart gilt
  die Entnahme.
- Ohne Magazin wird dabei keine Leerplatte eingetragen, sondern `plates_open` hochgezählt. Erst
  `POST …/plates/placed` trägt sie ins Zielfach ein, `…/plates/skip` verwirft die offenen.
- „Kein Fach frei“ liefert `full_help`: je Regal den Grund, dazu eine Entnahme oder einen Tausch der
  Reihenfolge, die helfen.

### Schnellere Fahrten

Alle ab Werk aus: `geometry.fast` (`fetch`, `accel` mit `accel_value`, `door`; Seite Kalibrierung,
nur Magnet-Greifer) und die Einstellung `door_bed_parallel` (Konfiguration: Bett senkt, während die
Tür aufgeht, nur nach dem Druck). Backup und Profil schalten `door_bed_parallel` nie ein, ein Backup
auch `fast` nicht.

Eine erhöhte Beschleunigung steht vor dem Senden in `db/ottoeject_accel.json` (`arm_accel.py`). Solange
der Merker liegt, wird vor der nächsten Fahrt zurückgesetzt; gelingt das nicht, fährt nichts.
Reihenfolge in `autofarm._do_macro` und `control._fire_moonraker_script`: Arm-Besitz, zurücksetzen,
nach dem Warten neu prüfen, dann Notaus und Senden ohne Wartestelle dazwischen. Die Prüfungen nicht
hinter ein `await` verschieben.

### Bedienung

- Ansichten der Auto Farm (`services/dashboardLayout.js`): „Standard“ ist fest und wird nie
  gespeichert, „iPad“ liegt in `views.ipad`, „Eigene“ in den bisherigen Feldern. Die Wahl merkt sich
  jedes Gerät. Ein neues Panel: Anleitung im Kopf der Datei.
- „Zu tun“ (`services/todo.js`) leitet die Liste aus vorhandenen Daten ab und entscheidet nichts, was
  das Backend entscheidet.
- Vorschau und Morgenbericht: `GET /api/autofarm/night-plan` und `…/night-report`. Fachwahl und
  Spulenlage kommen aus der Vorhersage, nichts davon wird nachgebaut.
- Schrittdauer: `GET /api/autofarm/step-times`, Schnitt der letzten zehn abgeschlossenen Wechsel ohne
  Wartezeit. Ein Fehler dort hält die Farm nie auf.
- „Greifen testen“ am Fach (`/api/control/ottoeject/rack-test`): nur bei stehender Farm. Eine Fahrt,
  die länger dauert als die Antwort, zählt erst nach `op: confirm` mit belegtem Ende.

## Regeln im Code

- Jedes Feature bringt Tests mit. Tests nutzen die **echte Datenform** — ein
  Platzhalter mit falscher Form hat in v1.1.37 einen HTTP-500 verdeckt.
- Keine neuen stillen `except Exception: pass` — behandeln oder loggen.
- Kommentare erklären das WARUM.
- Eine Quelle je Zahl: kein zweiter Ort für denselben Wert.
- Die Bewegung bemessen, nicht den Ruhezustand. Unbekannt ist nicht Null.
- Alles, was ins Internet geht, ist Opt-in mit Hinweis (`services/online.py`).
  Keine Telemetrie.
- Heruntergeladene Sequenzen und Profile nie automatisch anwenden — sie bewegen
  Hardware.
- Keine Geheimnisse in Logs, Diagnose-Paket oder Backup ohne ausdrücklichen
  Wunsch. Was ein Geheimnis ist, entscheidet `services/credentials.py`.
- Log-Texte sind englisch (seit v1.1.90): Alles landet im Support-Log
  `<Datenordner>/logs/printloom.log`, unter Docker `db/logs/` im Volume
  (`services/support_log.py`), das Nutzer als
  Support-Bericht (System → Diagnose, `services/support_report.py`) verschicken.
  Farm-Meldungen schreiben beide Sprachen: `_log("deutsch", en="English")`.
  Zustände von Geräten nur als Wechsel loggen (`support_log.state_change`), nie
  bei jeder Abfrage. `test_support_log.py` verbietet deutsche Log-Texte.
- Printloom hat keine eigene Anmeldung (Reverse-Proxy mit Anmeldung davor, z. B.
  authentik). Deshalb: kein CORS, Oberfläche und API vom selben Server. Der Wächter
  in `main.py` (Regeln in `services/request_guard.py`) lässt nur Heimnetz-Adressen
  und `PRINTLOOM_ALLOWED_HOSTS` zu (gegen DNS-Rebinding) und sperrt schreibende
  Anfragen und WebSockets fremder Seiten: über https per `Sec-Fetch-Site`, über
  http per `Origin`. Ein GET darf nichts ändern und nicht ins Internet gehen —
  alles mit Nebenwirkung ist POST.
- Datendateien, die Hardware oder Nutzerarbeit betreffen (Regal, Warteschlange,
  Sequenzen, Geometrie, Einstellungen, Filamente), streng lesen:
  `storage.read_json_checked` → bei kaputter Datei `BrokenFile` (503 `DATEI_UNLESBAR`,
  System → Datenspeicher), nie still die Vorgabe. `read_json` mit Vorgabe nur für
  Unkritisches (Statistik, Log). Seiten speichern erst nach erfolgreichem Laden
  (Wächter `loadGuard.test.js`).
- Regal-Einstellungen mit `config_revision` als `If-Match` speichern (`PUT /api/rack-manager/config`,
  409 `REGAL_GEAENDERT`). Ohne den Kopf wird für ältere Seiten ungeprüft gespeichert.
- Windows-Checkout: Dateien mit CRLF (autocrlf), `.sh` immer LF (`.gitattributes`).

---

## Testing

Beide Suiten laufen bei jedem Pull Request (`tests.yml`) und vor jedem Image-Build
(`docker-publish.yml` ruft `tests.yml` auf). Lokal:

```bash
# Backend (pytest)
cd backend
python -m pytest -q
python -m pyflakes app | grep "undefined name"      # der CI-Wächter

# OrcaSlicer-Plugin (aus dem Repo-Wurzelverzeichnis)
python -m pytest -q orca-plugin/tests

# Nur eine Datei / ein Test
python -m pytest tests/test_geometry_check.py -q
python -m pytest -k "magazin" -q

# Frontend
cd frontend
npm test              # vitest
npm run lint:ci       # nur Absturz-Regeln
npm run test:ui       # baut, öffnet jede Seite in Handy-, iPad- und 21:9-Breite (ca. 8 Min.)
npm run build
```

`test:ui` (Playwright, `frontend/e2e/`) startet zwei eigene Server mit Temp-Datenordner, einen leeren
und einen mit erfundenen, nicht erreichbaren Geräten; beide dürfen nur 127.* ansprechen. Rot wird er bei
Absturz, JS-Fehler, abgelehnter Anfrage (außer 502/503: Gerät nicht erreichbar), Aufruf nach außen und
seitlichem Überlauf; was eine Karte mit `overflow-hidden` abschneidet, sieht er nicht. Er nutzt das
installierte Edge (`PRINTLOOM_UI_BROWSER=chrome` für Chrome) und `PRINTLOOM_UI_PYTHON`, sonst das Python
aus `.venv-build`. `PRINTLOOM_UI_SHOTS=<Ordner>` legt Bilder ab. Läuft nur lokal, nicht in der CI.

### Was getestet wird — und was nicht

Die Suite deckt bewusst die Stellen ab, an denen ein Fehler **Hardware bewegt
oder Zusagen bricht**, nicht die Menge an Code:

| Datei | Warum sie existiert |
|---|---|
| `test_geometry_check.py` | Bewegung außerhalb der Achse wird nicht gesendet; ohne bekannte Achsgrenzen wird nichts nach oben blockiert |
| `test_calibration.py` | Übernehmen, Anfahren und Nachstellen fahren genau das Gespeicherte; Einzelschritte nie schräg; Platte bleibt beim Zurückziehen im Fach |
| `test_start_geometrie.py` / `test_eingaben_pruefung.py` | kein Farmstart mit unerreichbaren Fächern oder geschlossener Tür; ungültige Eingaben |
| `test_plate_source.py`   | Griff-Reihenfolge mit/ohne Magazin + reservierte Quell-Fächer (Kollisionsschutz) |
| `test_rack_logic.py` / `test_slotlogic.py` | Fach-Belegung nach Objekthöhe, Betriebszeiten, Start-Countdown |
| `test_notaus_sperre.py` / `test_emergency_stop.py` | Nach dem Notaus bewegt sich nichts (auch kein Parken), bis der Klipper-Neustart geklappt hat |
| `test_arm_belegung.py`   | Farm, Stresstest und Handfahrten bewegen den Arm nie gleichzeitig |
| `test_drucker_tore.py`   | Vor Einlegen, Auswerfen, Greifen und Senden: Drucker frei, Bett leer, Greifer leer — sonst Pause; Buchung über Macro und Op |
| `test_druckfehler_ablauf.py` | FAILED nur ohne Druck wiederholen, übersprungene Drucke werden gestoppt, Hänger beenden den Job sauber |
| `test_geometry_revision.py` | Geometrie nur auf den gelesenen Stand speichern (If-Match, 409/428), Positionsfeld ohne Zahl 422 |
| `test_device_ids.py`     | Gelöschtes Gerät hinterlässt nichts, IDs werden nie wiederverwendet, Backup ordnet Drucker-Positionen neu zu |
| `test_rack_config_guard.py` | Regal-Eingaben löschen keine belegten Fächer, kein Magazin-Fach als Ablage, Sollzahl setzt den Bestand nicht zurück |
| `test_regal_golden.py` / `test_regal_gemischt.py` | Einheitliche Anlagen rechnen genau wie vor der Mischung; gemischt gelten Bauart, Abstand und Inhalt je Regal |
| `test_farm_gemischt.py`  | Ganzer Farm-Zyklus mit Original- und Kompakt-Regal, Umbau nur bei ruhender Farm |
| `test_farm_kompakt.py` | Kompakt-Regal in der ganzen Farm: leere Platten von unten holen, Drucke ab Regal 1 von oben, notfalls unter die leeren Platten |
| `test_platten_von_unten.py` | Kompakt-Regal mit Platten ab dem letzten Fach: Reihenfolge, gesperrte Fächer, Umstellen lässt Marken stehen, Vorschau speichert nichts |
| `test_kompakt_hoehe.py` / `_luecken.py` / `_planung.py` / `_grund.py` / `_wahl_tor.py` | Kompakt-Regal: Platz in Millimetern, Lücken, gemeinsame Planung, Grund bei vollem Regal; Wahl und Tore sind sich einig |
| `test_entnommen.py` / `test_entnommen_frist.py` / `test_leerplatte_nachlegen.py` | keine erfundene Leerplatte; während der Frist bleibt das Fach für jede Fahrt belegt |
| `test_arm_owner.py`      | zwei Printloom bewegen nie denselben Arm |
| `test_arm_fast.py`       | ausgeschaltet ist der G-code der alte (`fixtures/arm_fast_golden.json`); Beschleunigung wird zurückgesetzt |
| `test_tuer_bett.py` / `test_tuer_bett_farm.py` | Tür und Bett gleichzeitig nur im erlaubten Fall; begonnene Arm-Fahrt wird abgewartet |
| `test_rack_test.py`      | „Greifen testen“ nur bei stehender Farm, leerem Greifer und zurück ins selbe Fach |
| `test_geometry_fix.py`   | der vorgeschlagene Wert beseitigt die Meldung wirklich |
| `test_night_plan.py` / `test_step_times.py` | Uhrzeiten samt Zeitumstellung und Bericht; Wartezeit zählt nicht in den Schnitt |
| `test_freie_fahrt.py` | Leerer Arm fährt ohne ganzes Zurückziehen; mit Platte oder unbekanntem Greifer nach vorn nur am Ziel, auf jedem Weg der Handbedienung |
| `test_calibration_nudge_all.py` (und `fineDraft.test.js`) | Feinjustierung gesammelt speichern: alles oder nichts, nie doppelt nach verlorener Antwort |
| `test_abnahme_gemischt.py` | Unabhängige Abnahme: Vorhersage gegen zufällige Anlagen und die echte Farm, Umbau, Unsinn als Eingabe |
| `test_nightly.py` / `test_maintenance.py` | Sicherung einmal am Tag, Zurückholen, Bericht; Zähler überstehen Neustart und Backup |
| `test_farm_foto_wartung.py` | Foto bei jedem Fehler, Wartungszähler zählt nur echte Fahrten |
| `test_forecast.py`       | Vorhersage nennt dasselbe Fach und dieselbe Plattenquelle, die die Farm danach wählt |
| `test_echtes_fach.py`    | Höhe nie geraten, nur echte Fächer (nie „1-0“, nie Magazin), keine geratene Plattenquelle, eindeutige Job-IDs |
| `test_broken_files.py`   | Kaputte Datendatei: nichts wird überschrieben, Start verweigert, Meldung und bewusstes Zurücksetzen |
| `test_parallel_gruppe.py` | ∥-Gruppen in Reihenfolge mit Abbruch, Hänger nie optional, ⏱ nur für Ungefährliches (gleiche Regel wie der Editor), Startprüfung der Sequenz |
| `test_farm_stoerungen.py` (mit `farm_simulator.py`) | Ganzer Farm-Zyklus gegen simulierte Anlage: voller Datenträger, Drucker-Neustart, Regal von Hand geändert, kaputter Laufzustand |
| `test_drucker_sperren.py` / `test_printer_guard.py` | Bett, Kalibrierung, AMS, Direktdruck nur ohne Notaus/Farm und bei frischem, freiem Druckerstatus |
| `test_online.py`         | OHNE Zustimmung + Schalter geht KEIN Request nach außen |
| `test_backup.py`         | Backup vollständig; Zugangsdaten nur auf Wunsch, verschlüsselt; Einspielen löscht keine |
| `test_diagnostics.py`    | keine Geheimnisse im Diagnose-ZIP |
| `test_support_log.py`    | Log-Texte englisch, jede Farm-Meldung mit `en=`; Zeitstempel mit Zeitzone und Laufzeit; keine Geheimnisse/Adressen/Seriennummern; nur Zustandswechsel; Bericht mit Befunden und Geräte-Steckbrief |
| `test_http_safety.py` / `test_request_guard.py` | keine CORS-Freigabe, fremde Seiten dürfen nicht schreiben, fremde Adressen (DNS-Rebinding) gesperrt, kein Einbetten |
| `test_get_ohne_nebenwirkung.py` | GETs ändern nichts: kein Internet ohne Freigabe, kein Netzscan, kein Kammerlicht |
| `test_native_update.py`  | Windows-Update lädt nur den Installer aus dem eigenen Release, ohne Token |
| `test_no_silent_except.py` / `silentCatch.test.js` | keine neuen stillen `except: pass` / leeren `catch {}` (Zahl darf nur sinken) |
| `test_update_check.py`   | Version aus dem Image-Label, „wird gebaut", Update ohne Docker-Socket |
| `test_slicer_api.py`     | Plugin-Schnittstelle urteilt wie Farm und Bibliothek; Geräte-Bericht ohne „fun"/„ipcam" |
| `test_filament_usage_spool.py` | Verbrauch je Filament aus echten Orca-Formaten; Spulen-Check: unbekannt ≠ reicht |
| `orca-plugin/tests/`     | Bericht und Antworten, die Orcas Druckdialog verlangt; Hardware-Befehle „nicht unterstützt" |
| `test_camera.py` / `test_camera_hub.py` | richtiges Kamera-Protokoll je Modell; ein Producer je Drucker |
| `test_printer_models.py` | Modell-Erkennung: lieber „unbekannt" als falsch |
| `test_bambu_settings.py` | Report lesen (unbekannt ≠ aus) + MQTT-Befehle |
| `test_migration.py`      | neue Spalten in bestehender DB (sonst „no such column" beim Nutzer) |

### Konventionen

- **Reine Logik zuerst.** Was ohne FastAPI/MQTT läuft, gehört in einen Service
  (`app/services/…`) und wird direkt getestet.
- **Fehlende Abhängigkeiten überspringen, nicht crashen:** Tests, die FastAPI
  brauchen, beginnen mit `pytest.importorskip("fastapi")`.
- **Kein Netz, keine echten Pfade.** Externe Aufrufe werden per `monkeypatch`
  ersetzt (siehe `FakeHttpx` in `test_online.py`), Dateien liegen in `tmp_path`.
- **Der Docstring sagt, WARUM der Test da ist** — idealerweise der konkrete
  Fehlerfall, den er verhindert. Ein Test ohne Schadensbild ist meist überflüssig.

### Frontend

`a11yNames.test.js` verlangt für jedes Feld und jede Taste einen Namen (Text, `<label>` oder
`aria-label`). Trefferflächen kommen aus `.hit` und `.btn-icon`, Schrift ist mindestens 11 px groß.

Vitest liegt in `frontend/` (`npm test` = `vitest run`, `npm run test:watch`).
Getestet werden vor allem die Rechenteile (`src/services/…`), nicht das Markup. Ausnahme:
`klickwege.test.js` baut die ganze App (Ersatz-DOM `src/test/fakeDom.js`, nur die Server-Aufrufe
ersetzt) und verlangt, dass die zehn häufigsten Aufgaben höchstens drei Klicks brauchen.

`src/services/i18n.test.js` ist ein Wächter, kein Logik-Test: er liest die
Quelldateien und schlägt fehl, sobald ein übersetzbarer Text ohne englische
Fassung dazukommt.

---

## Sprachen (i18n)

Die App ist auf **Deutsch geschrieben**; der deutsche Quelltext IST der
Übersetzungs-Schlüssel. `tr('Fach {0}', n)` gibt in einer anderen Sprache die
hinterlegte Fassung zurück und sonst den deutschen Text — ein vergessener
Eintrag macht also nichts kaputt, er bleibt nur deutsch. Genau das macht ihn
unsichtbar, deshalb der Test.

**Regeln**

- Jeder sichtbare Text läuft durch `tr(…)`. Auch `title=`, `placeholder=`,
  `alert`/Toast und Fehlermeldungen.
- `tr` gibt es zweimal: als Rückgabe von `useLanguage()` (in Komponenten) und
  als freie Funktion `import { tr } from './services/i18n'` — für Modul-Konstanten,
  Service-Dateien und Klassen-Komponenten. Beide sind dasselbe.
- **Gespeicherte Daten werden nicht übersetzt.** Sequenz-Bezeichnungen liegen
  deutsch in `sequences.json`; übersetzt wird nur die ANZEIGE (`tr(step.label)`),
  das Eingabefeld zeigt weiter den echten Wert.
- Datum/Uhrzeit über `locale()` formatieren, nie mit festem `'de-DE'`.
- Neue englische Einträge kommen in `EN_STRINGS` in
  `frontend/src/services/i18n.js`. **Keine doppelten Schlüssel** — bei einem
  Duplikat gewinnt still der letzte.

**Sprachpakete (seit v1.1.91)**

- Ausgeliefert werden Deutsch (Quelltext), Englisch (`EN_STRINGS`), Chinesisch und
  Niederländisch (`services/lang/zh-cn.js` und `nl.js`, je ein eigener Chunk). Liste, Namen und Locale stehen EINMAL in
  `services/lang/catalog.js`; Store (`components/LanguageStore.jsx`), Umschalter und
  Setup lesen von dort.
- `i18n.test.js` verlangt für jedes Paket mit `load()`: jeden englischen Schlüssel,
  keine Waisen, dieselben Platzhalter (`{0}`, `{rack}` …). Ein Release mit Lücke ist rot.
- Rückfall in `tr()`: eigenes Paket (Korrektur) → ausgeliefertes Paket → Englisch →
  Deutsch. Fehlt einem Paket etwas, erscheint es nie deutsch.
- Die gewählte Sprache und die im Store aktivierten Pakete speichert der Server
  (`GET/PUT /api/system/ui-language`, `db/ui_language.json`, im Backup). Der
  localStorage ist nur der Cache; `initLanguage()` gleicht in `main.jsx` vor dem ersten
  Bild ab und lädt das Wörterbuch.
- Neues Paket: `services/lang/<code>.js` mit `export default { '<deutsch>': '…' }` für
  jeden Schlüssel aus `EN_STRINGS`, Eintrag in `catalog.js` (`load: () => import(…)`),
  Changelog. Geplante Sprachen: ROADMAP.md, Teil 9.
- **Sprachwünsche (seit v1.1.93):** Im Store wählt ein Nutzer eine fehlende Sprache
  (`services/lang/requestable.js`: ISO 639-1 ohne vorhandene und ähnliche, d. h. gleiche
  Grundsprache). `POST /api/online/language-request` schickt nach Bestätigung genau
  `{code, version}` an `<server_url>/api/v1/language-requests` (`online.send_language_request`:
  nur https, keine Weiterleitung, Antwort ungelesen, 5/h, gleiche Sprache 1/h). Die einzige
  Stelle, an der Printloom etwas nach draußen SCHICKT — `test_language_request.py` hält sie
  so eng. Die Website speichert nicht öffentlich; neue Wünsche prüft der Release-Ablauf.

**Backend-Meldungen**

Das Backend kennt die eingestellte Sprache nicht (die steht im Browser). Texte,
die in der Oberfläche landen, gehen deshalb als **Vorlage + Werte** raus:

```python
from app.services.geometry_check import problem
problem("too_close", "warning",
        "„{0}“ und „{1}“ stehen {2} mm auseinander", [a, b, d])
```

`message` bleibt der fertige deutsche Satz (Logs, ältere Clients), `template`
und `params` sind das Übersetzbare. Die Oberfläche rendert das mit
`trProblem(p)`; Werte, die selbst Text sind, laufen dabei nochmal durch `tr()`.

Fehler, auf die die Oberfläche reagieren muss, kommen als fester Code im
`detail` (`FREMDE_HERKUNFT`, `BACKUP_PASSWORT_FALSCH`) statt als Satz, den
das Frontend per Muster erkennen müsste.

Nicht übersetzt ist bewusst das **Farm-Log** (`farm_status.log`): technische
Ablaufprotokolle mit hunderten Zeilen, die beim Suchen nach Fehlern helfen —
dafür wäre eine Vorlage je Zeile mehr Last als Nutzen.

---

## Design

Seit v1.1.36 im Stil der „Prüfplanung". Farben kommen aus CSS-Variablen:
`tailwind.config.js` lenkt `surface`, `blue` (Akzent Marineblau), `red`, `emerald`,
`amber`, `violet` auf Skalen um. Werte nicht in `index.css` von Hand ändern, sondern
in `frontend/scripts/theme_vars.py`, dann `python scripts/theme_vars.py`.

- surface: 950 Seite · 900 Mulde · 800 Block · 700 Linie · 500/400 gedämpfte Schrift · 100 Text
- Klassen: `card`, `section-label`, `btn btn-primary|btn-ghost|btn-secondary|btn-danger|btn-success`,
  `badge-*`, `pill`, `segmented`, `rack-slot-*`
- Eigene Farben (`services/customTheme.js`) überschreiben nur die Farb-Variablen und liegen im
  Browser. „OG Printloom“ ist die Vorgabe aus `index.css`.
- Darstellung Hell / Dunkel / System (`services/theme.js`), Standard System. Gespeichert
  wird nur eine ausdrückliche Wahl; das Vorab-Skript in `index.html` hat dieselbe Logik.
