# Printloom

https://printloom.alexsz.de/

**Disclaimer: The software was written almost entirely using Claude**

**This is still a work in Progress**

if you need help:
https://discord.gg/REfB9bXKdZ



**Self-hosted automation for continuous 3D print farms.** Printloom orchestrates a
Bambu Lab X1C and an OTTOeject auto-ejector into a true *lights-out* workflow:
queue jobs, print, eject the finished plate, store it in a rack, and start the next
one unattended, with live status, cameras and ETA in a clean web UI.

> Runs entirely on your LAN. No cloud account required for the core workflow.
<img width="3200" height="1750" alt="image" src="https://github.com/user-attachments/assets/2aaff6b7-44ae-41be-a96a-998cc376ecc9" />
<img width="3200" height="1750" alt="image" src="https://github.com/user-attachments/assets/f624d827-13db-453b-b8a9-50525e2ebb88" />
<img width="3200" height="1750" alt="image" src="https://github.com/user-attachments/assets/06ff074d-98bc-4993-bcca-471d0afddc4a" />
<img width="3200" height="1750" alt="image" src="https://github.com/user-attachments/assets/a8e1bd0c-b009-490b-878e-86e18c0082b1" />
<img width="3200" height="1750" alt="image" src="https://github.com/user-attachments/assets/8b0d572d-e08a-4837-83f1-76a1d07b2151" />
<img width="3200" height="1750" alt="image" src="https://github.com/user-attachments/assets/d6fb14c6-b43c-4f15-85c7-ecb14c3c1552" />

---

## Features

- **Auto Farm** — chain prints end-to-end: grab → load → print → eject → store, fully
  unattended, with a live ETA for the whole remaining queue.
- **Editable eject sequences** — visual sequence editor; every step (OTTOeject macros,
  Bambu moves, waits) is configurable.
- **Rack & magazine manager** — track plate slots, capacity and refill; live status.
  Everything about the rack is on the **Rack** page. Hold **Removed** on a finished print to free
  its slot (10 seconds to undo); without a magazine Printloom names the slot for the next empty
  plate. On racks without a magazine, **Test grab** tries the arm on a stored empty plate while the farm
  is stopped.
- **File library** — folders, per-file print time & filament estimate (parsed from the
  `.3mf`/`.gcode`), bulk queueing with a calculated total.
- **Cameras** — external webcam (WebRTC / HLS / MJPEG) and the printer's own camera:
  X1 series directly over RTSPS, P1/A1 over Bambu's port-6000 stream. One connection per
  printer, shared by all viewers. A Home Assistant proxy is optional.
- **Live status & control** — temperatures, progress, AMS, chamber light, manual moves.
- **Notifications** — Web Push to the browsers you subscribe (job done, errors, pauses).
- **In-app updates** — switch between **Latest** and **Beta** channels and update with
  one click from the System page (see [Updates](#updates)).
- **OrcaSlicer plugin** (OrcaSlicer 2.5+, download from the System page) — checks every
  print right after slicing against your farm (arm collision zone, rack height, spools),
  sends it to the queue with Orca's own *Send* button and shows farm and printer in a
  Printloom tab inside Orca.
- **AI access (MCP)** — connect Claude Code or another AI program: read status, queue, rack
  and camera, upload and queue prints, start and stop the farm. Off by default (see
  [AI access](#ai-access-mcp)).
- **Preview before the start** — which job goes into which slot, where its plate
  comes from, roughly when everything is done and where it gets stuck first. After the night, a
  report on the Auto Farm page lists what finished, where it is and what failed.
- **At a glance** — a **To do** list of everything waiting for you, **+ Print** to upload and
  queue from the Auto Farm page, the duration of each plate change step, and three views
  (Standard, iPad, your own).
- **Daily backup, morning report, maintenance counter** — one backup a day on the same
  machine (without credentials) that you can restore, an optional push message about the
  last 24 hours, and a reminder after as many plate moves or print hours as you choose.
- **Day and night plan** — suggests an order with long prints at night and short ones during
  the day; nothing is reordered until you accept it.
- **Resume after a restart** — take over a print that kept running while Printloom restarted
  (Bambu printers).
- **Photo of every fault** — taken with the printer camera when the farm stops.
- **Backup / restore** — credentials (access codes, tokens) only on request and
  optionally password-encrypted; multi-language UI, downloadable language packs.

## Hardware

- **Bambu Lab printer** — tested on the **X1 Carbon**. Also recognized: X1, X1E, P1S,
  P1P, A1, A1 mini and H2D (geometry templates for X1C, P1S, P1P and A1). Needs the LAN
  access code; for the camera, "LAN Mode Liveview" must be on.
- **Snapmaker U1** (over Moonraker on the LAN): connect, monitor the four toolheads,
  change settings (speed, flow, fans, temperatures, light, top cover), start prints and see
  the camera (since v1.1.83). Since v1.1.87 the farm runs it too: G-code sliced for the U1
  (or a .3mf with sliced G-code inside), filament checked per toolhead, homing and bed
  moves as G-code. The farm only starts once the U1's arm positions are measured in the
  Printer tab and confirmed. Not yet tested on real hardware.
- **OTTOeject** running Klipper/Moonraker (the auto-ejector). Racks: the original holders
  (55 mm per slot, magazine on top) or the **compact rack** (16 mm per slot, 23 slots,
  no magazine, magnet gripper — set up in the setup wizard).
  Both types can be mixed, chosen per rack; this needs the magnet gripper.
  Optional faster arm moves (on the Calibration page, magnet gripper only) and lowering the bed
  while the door opens (Configuration) are new and **off by default**:
  stand next to the machine for the first run.
- A host for Printloom: anything that runs Docker (a small x86/ARM box, NUC, Pi 4/5, a
  Proxmox LXC), a Windows PC (native app, see below) or a Linux box without Docker
  ([docs/INSTALL-NATIVE.md](docs/INSTALL-NATIVE.md)).

---

## Quick start (Docker)

Uses the prebuilt image from GitHub Container Registry. One-click updates from the
web UI — no local build, no `git pull`, no token and no extra config needed.

```bash
git clone https://github.com/DasKlaus00/printloom.git
cd printloom
docker compose up -d
```

Open **http://<host-ip>:8000** and follow the in-app setup.

> Setting up a **fresh Debian server** from scratch (Docker + all dependencies)?
> See **[docs/DEBIAN_SETUP.md](docs/DEBIAN_SETUP.md)**.

## Windows app

The [GitHub releases](https://github.com/DasKlaus00/printloom/releases) carry a
Windows installer (`Printloom-Setup-X.Y.Z.exe`, with a `.sha256` checksum next to it)
and a portable `.exe`. Printloom then runs as a tray app and opens in your browser at
**http://127.0.0.1:8756**. Its data (database, uploads, settings) lives in
`%APPDATA%\Printloom`. Updates come from the **System** page: the app downloads the
installer of the newest release, checks its checksum and only then starts it.

---

## Updates

Printloom has two release channels:

| Channel    | Image tag  | Who it's for              |
|------------|------------|---------------------------|
| **Latest** | `:latest`  | Stable releases (default) |
| **Beta**   | `:beta`    | active dev                |

Updates happen **only when you press the button** — there is **no automatic
background update**. In the **System** page you can:

- **Check** whether a newer build of the active channel is available, and
- **Update / switch channels with one click** — after a short *back-up-your-config*
  reminder, Printloom pulls the chosen image and recreates itself (this uses the
  mounted Docker socket; it also performs the channel switch).

To pick the beta channel from the CLI instead: `PRINTLOOM_CHANNEL=beta docker compose up -d`.

The switch in the web UI does not edit your compose file: a later `docker compose up -d`
uses `PRINTLOOM_CHANNEL` again (default `latest`) and would downgrade a beta without asking.
To stay on beta, replace `${PRINTLOOM_CHANNEL:-latest}` in the `image` line with `beta`.

If you prefer not to give the app Docker access, remove the `docker.sock` mount from
the `printloom` service — updating then needs a manual `docker compose pull && docker compose up -d`.

---

## Configuration

Everything operational is configured **in the web UI** (printer IP + access code,
OTTOeject, rack, cameras) and stored in the runtime `db/` volume — so
**no secrets ever enter the image or git**.

Optional deployment settings are plain environment variables (no `.env` required):
`PRINTLOOM_CHANNEL` (`latest`/`beta`) and `PORT` (default `8000`). The update channel
can also be switched live in the web UI.

### Security

Printloom has **no login of its own** — it is meant for your LAN. If you make it
reachable from outside, put it behind a reverse proxy with authentication (e.g.
authentik) and publish the port only locally (`"127.0.0.1:8000:8000"` in
`docker-compose.yml`), otherwise port 8000 bypasses the proxy.

Other websites open in your browser cannot change anything: write requests must come
from Printloom's own page (`Sec-Fetch-Site` over https, the `Origin` header over
http). Printloom only answers to addresses that belong to your network: IP addresses,
names without a dot, `.local`, `.lan`, `.home.arpa`, `.internal`, `fritz.box`. That
stops DNS rebinding (a foreign page pointing its own name at your farm). If you open
Printloom under another name over plain http, or call the API from scripts or Home
Assistant by such a name, list it in `PRINTLOOM_ALLOWED_HOSTS` (comma-separated,
`*.example.com` allowed), or let the script send the header `Sec-Printloom-Client: <name>`
(the OrcaSlicer plugin does). Over https behind a proxy browsers work without. A plain-http
reverse proxy must pass the browser's `Host` on, including the port (nginx:
`proxy_set_header Host $http_host;`, Apache: `ProxyPreserveHost On`). Printloom may
only be shown in an iframe on its own pages; for Home Assistant, set
`PRINTLOOM_FRAME_ANCESTORS` (e.g. `https://ha.example.com`).

The key for [AI access](#ai-access-mcp) only protects the AI endpoint `/api/mcp`. *Read only*
limits the tools offered there; it is not a login for Printloom. If your proxy asks for a
login, exempt only `/api/mcp` and `/api/mcp/upload` for the AI program (uploads use a random
one-time link); mode and key are managed elsewhere. An AI program that can run commands on a
computer in your LAN could call the rest of the API like any other device there.

### Securing the OTTOeject

Moonraker on the OTTOeject accepts commands without a login from every address listed
under `trusted_clients` — by default that is your whole private network
(`192.168.0.0/16`, `10.0.0.0/8`, …). Anything on your LAN can then move the arm, even
while a print is running. Narrow it down in `moonraker.conf` on the OTTOeject:

```ini
[authorization]
trusted_clients:
    192.168.1.20      # the Printloom host
    127.0.0.0/8
cors_domains:
    http://ottoeject.local   # only the UIs you actually use (Mainsail)
```

Do not forward Moonraker's port (7125) to the internet.

If two Printloom installations reach the same OTTOeject, only one can move the arm (noted in
Moonraker's database, together with the computer name so the other one can show who has it). The
other one can watch until you choose **Take over the arm here**; until then it does not start
prints or move the printer bed either.
Both need a version with this lock. Do not copy `db/instance_id.json` to another installation.

### Cameras

- **External webcam:** enter a stream URL (Configuration → Cameras). Port `:8889`/`/whep`
  → WebRTC (<1 s), `:8888`/`.m3u8` → HLS, otherwise MJPEG.
- **Printer camera:** Printloom reads it directly — X1 series over RTSPS (needs
  `ffmpeg`; the Docker image and the Windows app ship it), P1/A1 over port 6000. It
  keeps one connection per printer and shares it. If another client (Bambu Studio,
  Handy) holds the camera, use the **Home Assistant** proxy instead: HA URL, camera
  entity and a long-lived token (Configuration → Cameras; the token stays on the server).
- **Weak hosts** (Raspberry Pi Zero/3): converting the X1 stream takes a full CPU. Turn
  the camera off under Configuration → Cameras → "Kamera komplett deaktivieren".

### AI access (MCP)

1. **AI access** (own page in the sidebar): choose *Read only* or *Read and control*, then *Create key*.
   Below, a table sets for each area whether the AI does not see it, may read it or may also change it.
   *Print directly* (one file, without queue and automatic ejecting) and *AI may release the print bed* stay locked
   until you allow them there.
2. Claude Code: run the command shown there in a terminal, e.g.
   `claude mcp add --transport http --scope user printloom http://<host>:8000/api/mcp --header "Authorization: Bearer <KEY>"`.
   Other programs: Streamable HTTP with the same address and header (the JSON is shown too).
3. Ask, for example: *“What is the farm doing?”* or *“Upload bracket.gcode.3mf and queue it twice.”*
   or *“Create a folder ‘Brackets’ and move all bracket files into it.”*

**Print bed check** (Bambu Lab X1, X1C, X1E; locked by default): the AI can look at the bed through the
printer camera, compare it with your reference picture and confirm an empty plate, so that a direct print
can start. First set the check height and the reference picture on the same page, standing at the printer:
the bed moves up. Until then, and whenever the height of the last print is not certain, the bed stays
still, the AI only gets a photo and cannot confirm anything. Every confirmation is logged with its picture.
Printloom cannot verify that the AI judges the picture correctly.

The AI works through the same checks as the interface. It cannot release an emergency stop,
confirm that the gripper is empty, resume a pause set by a person, send G-code, move
the arm by hand, change settings or delete files. Uploading needs an AI program that can run
`curl` (Claude Code can). Everything the AI reads, including file names, log and camera image,
goes to the provider of your AI program. The table limits access with the key. An AI program that
can run commands on a computer in your network could also call the REST API directly, unless a
login (reverse proxy) sits in front of Printloom. If a proxy already uses the `Authorization` header,
send the key as `X-Printloom-Key`.

For your own scripts there is a REST API: `http://<host>:8000/openapi.json`, readable at
`http://<host>:8000/docs` (that page loads its viewer from the internet).

### OrcaSlicer plugin

1. **System → OrcaSlicer-Plugin → Download** (the plugin always matches your Printloom).
2. In OrcaSlicer 2.5+: *Plugins → Install local plugin* → the downloaded file.
3. In the new **Printloom** tab, enter the address of your Printloom page (behind
   authentik: user + app password).
4. For *Send*/*Print*: *Preferences → Developer → Experimental features → "Use printer
   agents instead of print hosts"*, then pick **Printloom** as printer agent in the
   printer profile (*Basic information → Advanced*).

---

## License

Printloom is licensed under the **GNU AGPL-3.0** — see [LICENSE](LICENSE).
Network use counts as distribution: if you run a modified version for others, you must
make your changes available under the same license.

Copyright (C) 2026 the Printloom authors.
