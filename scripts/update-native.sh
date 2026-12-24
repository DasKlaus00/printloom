#!/usr/bin/env bash
# Printloom — Update der nativen (Docker-losen) Installation.
# Zieht den Kanal-Branch, aktualisiert die Python-Abhängigkeiten, lädt das
# fertige Frontend und startet den systemd-Dienst neu. Daten (backend/db,
# backend/uploads) bleiben unangetastet.
set -euo pipefail

DIR="${PRINTLOOM_DIR:-$HOME/printloom}"
cd "$DIR"

# Nie mitten in einen Lauf: Der Neustart bräche den Zyklus ab, eventuell mit dem Arm im
# Bauraum. Läuft der Dienst, muss er „nichts läuft" melden — unbekannt ist nicht „frei".
UNIT=/etc/systemd/system/printloom.service
PORT="${PRINTLOOM_PORT:-$(sed -n 's/^ExecStart=.*--port \([0-9]*\).*/\1/p' "$UNIT" 2>/dev/null || true)}"
PORT="${PORT:-8000}"
assert_idle() {
  curl -fsS --max-time 10 "http://127.0.0.1:$PORT/api/autofarm/$1" 2>/dev/null \
    | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get("running") is False else 1)' 2>/dev/null
}
if systemctl is-active --quiet printloom; then
  if ! assert_idle "status?light=1" || ! assert_idle "stress-test/status"; then
    echo "ABBRUCH: Auto Farm oder Stresstest läuft (oder der Status ist nicht lesbar)." >&2
    echo "Erst in Printloom stoppen. Reagiert Printloom nicht: Stillstand prüfen, dann" >&2
    echo "sudo systemctl stop printloom und das Update erneut starten." >&2
    exit 1
  fi
fi

# Optionales Argument = Kanalwechsel:  update-native.sh beta  |  update-native.sh latest
# Erst NACH der Stillstand-Prüfung: Ein abgebrochener Aufruf darf den Kanal nicht umstellen.
if [ "${1:-}" = "beta" ] || [ "${1:-}" = "latest" ]; then
  echo "$1" > .printloom-channel
fi

CHANNEL=$(cat .printloom-channel 2>/dev/null || echo latest)
BRANCH=$([ "$CHANNEL" = "beta" ] && echo beta || echo main)
DIST_URL="https://github.com/DasKlaus00/printloom/releases/download/native-$CHANNEL/printloom-frontend-dist.tar.gz"

echo "== Printloom native update ($CHANNEL) =="
# Nur entpacken, was zur Prüfsumme aus demselben Release passt (seit v1.1.75).
fetch_dist() {
  curl -fL "$DIST_URL" -o /tmp/printloom-dist.tar.gz
  WANT=$(curl -fsL "$DIST_URL.sha256" 2>/dev/null | cut -d' ' -f1 || true)
  HAVE=$(sha256sum /tmp/printloom-dist.tar.gz | cut -d' ' -f1)
  if [ -z "$WANT" ] || [ "$WANT" != "$HAVE" ]; then
    rm -f /tmp/printloom-dist.tar.gz
    echo "Prüfsumme fehlt oder falsch — läuft der Build noch? In ein paar Minuten erneut versuchen." >&2
    exit 1
  fi
}
# Erst das Paket, dann genau den Code, aus dem es gebaut wurde. Bis v1.1.93 zog das
# Skript die Zweigspitze: Solange die CI noch lief (oder rot war), landete neues Backend
# neben altem Frontend, und die App hielt sich für aktuell.
echo "-- Frontend-Build laden --"
fetch_dist
COMMIT=$(tar xzf /tmp/printloom-dist.tar.gz -O dist/build-commit.txt 2>/dev/null | tr -d '[:space:]' || true)
git fetch origin
if printf '%s' "$COMMIT" | grep -Eq '^[0-9a-f]{40}$'; then
  git checkout --detach "$COMMIT"
else
  # Älteres Paket ohne Commit-Angabe: wie bisher die Zweigspitze.
  git checkout "$BRANCH"
  git pull --ff-only
fi

.venv/bin/pip install -r backend/requirements.txt

rm -rf frontend/dist
tar xzf /tmp/printloom-dist.tar.gz -C frontend
rm -f /tmp/printloom-dist.tar.gz

sudo systemctl restart printloom
echo "== ✓ Printloom aktualisiert auf v$(cat backend/version.txt) =="
