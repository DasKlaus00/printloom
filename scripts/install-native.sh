#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# Printloom — native Installation OHNE Docker (systemd-Dienst).
#
# Für Geräte, auf denen Docker zu schwer ist (z. B. Raspberry Pi Zero 2 W mit
# 512 MB RAM) oder schlicht nicht gewünscht ist. Läuft auf jedem apt-basierten
# 64-bit-Linux mit systemd (Raspberry Pi OS, Debian, Ubuntu; arm64 & amd64).
#
# Aufruf (einzeiler):
#   curl -fsSL https://raw.githubusercontent.com/DasKlaus00/printloom/main/scripts/install-native.sh | bash
#
# Optionen über Umgebungsvariablen:
#   PRINTLOOM_CHANNEL=beta    Kanal (latest|beta), Standard: latest
#   PRINTLOOM_PORT=8000       HTTP-Port, Standard: 8000
#   PRINTLOOM_DIR=~/printloom Installationsverzeichnis
#   PRINTLOOM_FFMPEG=0|1      Kamera-Transcoder erzwingen/aus; Standard: auto
#                             (installiert ffmpeg nur bei >= 700 MB RAM)
#
# Update später:  bash ~/printloom/scripts/update-native.sh
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

DIR="${PRINTLOOM_DIR:-$HOME/printloom}"
# Erneuter Aufruf über eine vorhandene Installation: Ohne neue Angabe bleiben Kanal und
# Port, wie sie sind — sonst fiele eine Beta still auf Stabil zurück.
UNIT=/etc/systemd/system/printloom.service
CHANNEL="${PRINTLOOM_CHANNEL:-$(cat "$DIR/.printloom-channel" 2>/dev/null || echo latest)}"
BRANCH=$([ "$CHANNEL" = "beta" ] && echo beta || echo main)
PORT="${PRINTLOOM_PORT:-$(sed -n 's/^ExecStart=.*--port \([0-9]*\).*/\1/p' "$UNIT" 2>/dev/null || true)}"
PORT="${PORT:-8000}"
REPO="https://github.com/DasKlaus00/printloom.git"
DIST_URL="https://github.com/DasKlaus00/printloom/releases/download/native-$CHANNEL/printloom-frontend-dist.tar.gz"

echo "== Printloom native install ($CHANNEL) → $DIR =="

# Läuft schon ein Dienst, wird nur bei Stillstand etwas angefasst (wie update-native.sh).
assert_idle() {
  curl -fsS --max-time 10 "http://127.0.0.1:$PORT/api/autofarm/$1" 2>/dev/null \
    | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get("running") is False else 1)' 2>/dev/null
}
idle() { assert_idle "status?light=1" && assert_idle "stress-test/status"; }
WAR_AKTIV=0
if systemctl is-active --quiet printloom 2>/dev/null; then
  WAR_AKTIV=1
  if ! idle; then
    echo "ABBRUCH: Auto Farm oder Stresstest läuft (oder der Status ist nicht lesbar)." >&2
    echo "Erst in Printloom stoppen. Reagiert Printloom nicht: Stillstand prüfen, dann" >&2
    echo "sudo systemctl stop printloom und die Installation erneut starten." >&2
    exit 1
  fi
fi

# ── Grundpakete ──────────────────────────────────────────────────────────────
sudo apt-get update -y
sudo apt-get install -y git python3 python3-venv python3-pip curl

# Python-Version prüfen: Nur für 3.11/3.12 gibt es alle Abhängigkeiten als fertige
# Wheels. Mit einer anderen Version kompiliert pip (pydantic-core braucht Rust) —
# auf einem Pi Zero läuft das stundenlang und scheitert. Bis v1.1.76 nur eine Warnung.
PYV=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')
case "$PYV" in
  3.11|3.12) ;;
  *) echo "FEHLER: Python $PYV wird nicht unterstützt — nötig ist 3.11 oder 3.12 (Debian 12, Ubuntu 24.04, Raspberry Pi OS Bookworm)." >&2
     exit 1 ;;
esac

# ── Repo holen ───────────────────────────────────────────────────────────────
if [ ! -d "$DIR/.git" ]; then
  git clone -b "$BRANCH" "$REPO" "$DIR"
fi
cd "$DIR"

# ── Fertiges Frontend laden (Zero 2 W & Co. können Vite nicht selbst bauen) ──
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
echo "-- Frontend-Build laden ($DIST_URL) --"
fetch_dist
# Genau den Code holen, aus dem das Paket gebaut wurde (wie update-native.sh): Die
# Zweigspitze kann neuer sein als das Frontend, solange die CI läuft oder rot ist.
COMMIT=$(tar xzf /tmp/printloom-dist.tar.gz -O dist/build-commit.txt 2>/dev/null | tr -d '[:space:]' || true)
git fetch origin
if printf '%s' "$COMMIT" | grep -Eq '^[0-9a-f]{40}$'; then
  git checkout --detach "$COMMIT"
else
  # Älteres Paket ohne Commit-Angabe: wie bisher die Zweigspitze.
  git checkout "$BRANCH"
  git pull --ff-only
fi
echo "$CHANNEL" > .printloom-channel

# ── Python-Umgebung ──────────────────────────────────────────────────────────
python3 -m venv .venv
.venv/bin/pip install --upgrade pip wheel >/dev/null
.venv/bin/pip install -r backend/requirements.txt

rm -rf frontend/dist
mkdir -p frontend
tar xzf /tmp/printloom-dist.tar.gz -C frontend
rm -f /tmp/printloom-dist.tar.gz

# ── ffmpeg (Kamera) — nur wenn genug RAM oder erzwungen ─────────────────────
MEMKB=$(awk '/MemTotal/{print $2}' /proc/meminfo)
WANT_FFMPEG="${PRINTLOOM_FFMPEG:-auto}"
if [ "$WANT_FFMPEG" = "1" ] || { [ "$WANT_FFMPEG" = "auto" ] && [ "$MEMKB" -ge 700000 ]; }; then
  sudo apt-get install -y ffmpeg || echo "WARNUNG: ffmpeg-Installation fehlgeschlagen — Kamera bleibt aus."
else
  echo "ffmpeg übersprungen (wenig RAM oder PRINTLOOM_FFMPEG=0)."
  echo "→ In Printloom unter Konfiguration → Kameras den Energiesparmodus aktivieren."
fi

# ── systemd-Dienst ───────────────────────────────────────────────────────────
# Auf knappen Geräten (< 700 MB) Speichergrenzen setzen: notfalls stirbt und
# restartet Printloom — nie ein anderer Dienst (z. B. Klipper) auf dem Gerät.
LIMITS=""
if [ "$MEMKB" -lt 700000 ]; then
  LIMITS="MemoryHigh=280M
MemoryMax=380M"
  echo "Wenig RAM erkannt ($((MEMKB/1024)) MB) → Speichergrenzen für den Dienst gesetzt."
  echo "Tipp für 512-MB-Geräte: zram aktivieren (sudo apt install zram-tools)."
fi

sudo tee /etc/systemd/system/printloom.service >/dev/null <<EOF
[Unit]
Description=Printloom (native, ohne Docker)
After=network-online.target
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$DIR/backend
Environment=PRINTLOOM_RUNTIME=native-linux
Environment=PYTHONUNBUFFERED=1
Environment=MALLOC_ARENA_MAX=2
ExecStart=$DIR/.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT
Restart=on-failure
RestartSec=5
$LIMITS

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now printloom
# „enable --now" startet einen schon laufenden Dienst nicht neu. Neu starten nur, wenn
# weiterhin Stillstand ist: Während der Installation kann die Farm gestartet worden sein.
if [ "$WAR_AKTIV" = "1" ]; then
  if idle; then
    sudo systemctl restart printloom
  else
    echo "NICHT neu gestartet: Auto Farm oder Stresstest läuft (oder der Status ist nicht lesbar)." >&2
    echo "Nach dem Stoppen: sudo systemctl restart printloom" >&2
  fi
fi

# ── Fertig ───────────────────────────────────────────────────────────────────
IP=$(hostname -I 2>/dev/null | awk '{print $1}')
echo ""
echo "== Fertig! Printloom läuft: http://${IP:-<geräte-ip>}:$PORT =="
echo "   Status:  sudo systemctl status printloom"
echo "   Logs:    journalctl -u printloom -f"
echo "   Update:  bash $DIR/scripts/update-native.sh"
