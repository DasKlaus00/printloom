import asyncio
import ipaddress
import logging
import re
from typing import List

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.models import Device, PrinterType
from app.schemas.schemas import DeviceCreate, DeviceUpdate, DeviceResponse
from app.services import bambu_manager, credentials, device_settings, support_log
from app.services.bambu_ftp import BambuFTP

router = APIRouter()
logger = logging.getLogger(__name__)


def _check_subnet(subnet: str | None) -> str | None:
    """Nur ein privates /24 wie „192.168.1" (oder nichts = automatisch).

    Ohne die Prüfung ließ sich die Farm als Portscanner für beliebige Netze
    benutzen, auch für Adressen im Internet."""
    s = (subnet or "").strip().rstrip(".")
    if not s:
        return None
    if not re.fullmatch(r"\d{1,3}\.\d{1,3}\.\d{1,3}", s):
        raise HTTPException(400, "Subnetz bitte als drei Zahlen angeben, z. B. 192.168.1")
    try:
        private = ipaddress.ip_network(f"{s}.0/24").is_private
    except ValueError:
        private = False
    if not private:
        raise HTTPException(400, "Nur private Netze (z. B. 192.168.x, 10.x, 172.16–31.x)")
    return s


# POST statt GET: Ein Scan sendet Pakete ins Netz. Als GET hätte ihn jede fremde
# Seite mit einem <img> auslösen können, an der Sperre für fremde Seiten vorbei.
@router.post("/discover")
async def discover_devices(subnet: str = None, db: Session = Depends(get_db)):
    """Netzwerk nach Druckern durchsuchen: Bambu (SSDP, inkl. Seriennummer) +
    Klipper/Moonraker (Subnetz-Scan). Bereits angelegte Geräte werden markiert
    (`configured`), damit die UI keine Dubletten anbietet.

    `subnet`: optionales /24 (z. B. „192.168.1"). In Docker-Bridge-Netzen ist die
    automatisch erkannte IP die Container-IP (172.x) — dann wird NICHT gescannt
    (`docker_bridge=True`), und der Nutzer kann sein echtes LAN-Subnetz angeben,
    das per Docker-Routing erreichbar ist. Nativ / `network_mode: host` erkennt alles
    automatisch (SSDP inkl. Seriennummer)."""
    from app.services import discovery
    result = await discovery.discover(subnet=_check_subnet(subnet))
    # Bereits angelegte Geräte werden gar nicht erst als Fund angeboten (per IP ODER
    # Seriennummer — so taucht ein umgezogener Drucker mit neuer IP nicht doppelt auf).
    devices = db.query(Device).all()
    known_ips     = {d.ip_address for d in devices if d.ip_address}
    known_serials = {d.serial_number for d in devices if d.serial_number}
    result["bambu"] = [
        b for b in result.get("bambu", [])
        if b.get("ip") not in known_ips and (not b.get("serial") or b["serial"] not in known_serials)
    ]
    result["klipper"] = [
        k for k in result.get("klipper", [])
        if k.get("ip") not in known_ips
    ]
    return result


@router.get("/models")
async def list_printer_models():
    """Bekannte Drucker-Modelle für die Auswahl im Geräte-Formular. EINE Liste im
    Backend (printer_models) — Kamera-Protokoll und Fähigkeiten hängen daran."""
    from app.services import printer_models
    return {"models": printer_models.public_list()}


# WICHTIG: vor „/{device_id}" stehen, sonst versucht FastAPI „power" als ID zu lesen.
@router.get("/power")
async def list_power(db: Session = Depends(get_db)):
    """Alle Geräte mit eingerichteter Steckdose — Zustand, Leistung, Zähler.

    Warum gesammelt statt je Gerät: Die Kopfleiste zeigt den Schalter dauerhaft an
    und fragt ihn regelmäßig ab. Ein Aufruf je Gerät wären N Requests im Takt; so
    ist es einer, und die Steckdosen werden nebenläufig gelesen."""
    from app.services import power
    geraete = db.query(Device).filter(Device.device_type == PrinterType.BAMBU_LAB).all()
    mit_dose = [(d, device_settings.get(db, d.id)) for d in geraete]
    mit_dose = [(d, s) for d, s in mit_dose if power.plug_configured(s)]
    if not mit_dose:
        return {"plugs": []}

    werte = await asyncio.gather(*(power.read_power(s) for _, s in mit_dose),
                                 return_exceptions=True)
    plugs = []
    for (d, _), w in zip(mit_dose, werte):
        # Steckdose nicht erreichbar → `on: null`. Die UI zeigt dann „?" statt zu
        # behaupten, sie sei aus — sonst schaltet jemand blind auf gut Glück.
        w = w if isinstance(w, dict) else {"watts": None, "energy_kwh": None, "on": None}
        plugs.append({"device_id": d.id, "name": d.name, **w})
    return {"plugs": plugs}


@router.get("/", response_model=List[DeviceResponse])
async def list_devices(db: Session = Depends(get_db)):
    return db.query(Device).all()


@router.get("/{device_id}", response_model=DeviceResponse)
async def get_device(device_id: int, db: Session = Depends(get_db)):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Gerät nicht gefunden")
    return device


def _clean_model(raw, serial=None) -> str:
    """Modell-Angabe auf eine bekannte ID bringen. Nicht erkannt → aus der
    Seriennummer erraten → sonst leer (dann probt die Kamera wie bisher)."""
    from app.services import printer_models
    return printer_models.normalize(raw) or printer_models.from_serial(serial)


def _reject_moonraker_model_as_other_type(device_type, model) -> None:
    """Ein Moonraker-Modell (Snapmaker U1) unter einem anderen Gerätetyp ablehnen.

    Als Bambu angelegt, liefe der U1 über MQTT mit Seriennummer und Access-Code ins
    Leere — die Startkonfiguration hat das bis v1.1.85 so gespeichert. Ein totes Gerät
    mit Grund abzulehnen ist besser, als es still zu speichern."""
    from app.services import printer_models
    if model and printer_models.driver(model) == "moonraker" and device_type != PrinterType.MOONRAKER:
        # Fester Text, damit die Oberfläche ihn übersetzt (apiError → tr()). Bisher gibt
        # es genau ein Moonraker-Modell: den U1.
        raise HTTPException(status_code=400, detail="Der Snapmaker U1 spricht Moonraker, nicht Bambu-MQTT — Gerätetyp „Snapmaker U1“ wählen (nur IP-Adresse, ohne Seriennummer und Access-Code)")


@router.post("/", response_model=DeviceResponse)
async def create_device(device: DeviceCreate, db: Session = Depends(get_db)):
    existing = db.query(Device).filter(Device.name == device.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Ein Gerät mit diesem Namen gibt es schon")
    data = device.model_dump()
    data["model"] = _clean_model(data.get("model"), data.get("serial_number")) or None
    _reject_moonraker_model_as_other_type(data.get("device_type"), data["model"])
    if data.get("device_type") == PrinterType.MOONRAKER:
        # Ein Moonraker-Drucker braucht ein Moonraker-Modell — sonst liefen Kamera und
        # Fähigkeiten über die Bambu-Annahmen. Bisher gibt es genau eins: den U1.
        from app.services import printer_models
        if printer_models.driver(data["model"]) != "moonraker":
            data["model"] = "u1"
    db_device = Device(id=device_settings.next_device_id(db), **data)
    db.add(db_device)
    db.commit()
    db.refresh(db_device)
    # Support-Log: Seriennummer/Code ab sofort verbergen, Gerät mit Typ und Modell nennen.
    support_log.hide_device(db_device)
    logger.info(f"Device added: id={db_device.id} name={db_device.name!r} "
                f"type={getattr(db_device.device_type, 'value', db_device.device_type)} "
                f"model={db_device.model} address={credentials.mask_address(db_device.ip_address)}:{db_device.port}")
    return db_device


@router.put("/{device_id}", response_model=DeviceResponse)
async def update_device(device_id: int, device: DeviceUpdate, db: Session = Depends(get_db)):
    db_device = db.query(Device).filter(Device.id == device_id).first()
    if not db_device:
        raise HTTPException(status_code=404, detail="Gerät nicht gefunden")
    fields = device.model_dump(exclude_unset=True)
    # Pflichtfelder vor dem Speichern prüfen: Ein NULL ließ sich speichern, danach
    # scheiterte die ganze Geräteliste an der Antwortprüfung.
    empty = [f for f in ("name", "ip_address", "port", "mqtt_port", "use_tls", "is_active")
             if f in fields and (fields[f] is None
                                 or (isinstance(fields[f], str) and not fields[f].strip()))]
    if empty:
        raise HTTPException(status_code=400, detail=f"Pflichtfeld leer: {', '.join(empty)}")
    if "model" in fields:
        # Beim Ändern zählt die AUSDRÜCKLICHE Wahl: hat der Nutzer „nicht angegeben"
        # gewählt, wird das Modell geleert (dann probt die Kamera wieder) und NICHT
        # aus der Seriennummer wieder aufgefüllt — sonst käme der eben gelöschte Wert
        # sofort zurück. Vorbelegen aus der Seriennummer passiert nur beim Anlegen.
        from app.services import printer_models
        fields["model"] = printer_models.normalize(fields["model"]) or None
    # Der Gerätetyp ist nach dem Anlegen fest (DeviceUpdate kennt ihn nicht) — also nur
    # prüfen, ob das neue Modell zum bestehenden Typ passt.
    _reject_moonraker_model_as_other_type(db_device.device_type, fields.get("model"))
    for field, value in fields.items():
        setattr(db_device, field, value)
    db.add(db_device)
    db.commit()
    db.refresh(db_device)
    support_log.hide_device(db_device)
    # Nur die Namen geänderter Felder — Werte wie der Access-Code gehören nicht ins Log.
    logger.info(f"Device {device_id} ({db_device.name!r}) changed: {', '.join(sorted(fields)) or 'nothing'}")
    return db_device


@router.delete("/{device_id}")
async def delete_device(device_id: int, db: Session = Depends(get_db)):
    db_device = db.query(Device).filter(Device.id == device_id).first()
    if not db_device:
        raise HTTPException(status_code=404, detail="Gerät nicht gefunden")
    # Was am Gerät hängt, mit abräumen: Einstellungen (sonst erbt sie ein neues Gerät),
    # die MQTT-Verbindung und laufende Kamera-Streams.
    ip, code = db_device.ip_address, db_device.access_code
    try:
        bambu_manager.drop(db_device)
    except Exception as e:
        logger.warning(f"MQTT connection of device {device_id} not closed: {e}")
    try:
        from app.services import camera_hub
        camera_hub.drop_for_device(ip, code)
    except Exception as e:
        logger.warning(f"Camera hub of device {device_id} not stopped: {e}")
    device_settings.delete(db, device_id)
    db.delete(db_device)
    db.commit()
    logger.info(f"Device {device_id} deleted")
    return {"message": "Device deleted successfully"}


# Felder, die als Geheimnis behandelt werden: nie an den Browser, beim Speichern
# bedeutet "" → behalten, null → löschen, "wert" → setzen. Statt des Werts geht
# nur ein <feld>_set Flag raus.
_SECRET_FIELDS = ("ha_token", "plug_password", "plug_token")


def _mask_secrets(settings: dict) -> dict:
    out = dict(settings)
    for f in _SECRET_FIELDS:
        if out.get(f):
            out[f] = ""
            out[f"{f}_set"] = True
    return out


@router.get("/{device_id}/settings")
async def get_device_settings(device_id: int, db: Session = Depends(get_db)):
    if not db.query(Device).filter(Device.id == device_id).first():
        raise HTTPException(404, "Gerät nicht gefunden")
    return _mask_secrets(device_settings.get(db, device_id))

@router.put("/{device_id}/settings")
async def update_device_settings(device_id: int, body: dict, db: Session = Depends(get_db)):
    if not db.query(Device).filter(Device.id == device_id).first():
        raise HTTPException(404, "Gerät nicht gefunden")
    settings = device_settings.get(db, device_id)
    body = dict(body)
    for f in _SECRET_FIELDS:
        body.pop(f"{f}_set", None)  # rein informativ, nie speichern
        # Geheimnis-Sonderfälle (Frontend bekommt den Wert nie zu sehen):
        #   null  → explizit LÖSCHEN · ""  → BEHALTEN · "wert" → setzen
        if f in body:
            if body[f] is None:
                settings.pop(f, None)
                body.pop(f)
            elif not body[f] and settings.get(f):
                body.pop(f)
    settings.update(body)
    device_settings.put(db, device_id, settings)
    return _mask_secrets(settings)


# ── Smart-Plug: Live-Leistung lesen & schalten (Roadmap 3.1/3.2) ─────────────
@router.get("/{device_id}/power")
async def device_power(device_id: int, db: Session = Depends(get_db)):
    """Momentanleistung (W), Energiezähler (kWh) und Ein/Aus-Status der Steckdose."""
    if not db.query(Device).filter(Device.id == device_id).first():
        raise HTTPException(404, "Gerät nicht gefunden")
    from app.services import power
    settings = device_settings.get(db, device_id)
    if not power.plug_configured(settings):
        return {"configured": False, "watts": None, "energy_kwh": None, "on": None}
    data = await power.read_power(settings)
    return {"configured": True, **data}


@router.post("/{device_id}/power/switch")
async def device_power_switch(device_id: int, body: dict, db: Session = Depends(get_db)):
    if not db.query(Device).filter(Device.id == device_id).first():
        raise HTTPException(404, "Gerät nicht gefunden")
    from app.services import power
    settings = device_settings.get(db, device_id)
    if not power.plug_configured(settings):
        raise HTTPException(400, "Keine Steckdose konfiguriert")
    ok = await power.set_plug(settings, bool(body.get("on")))
    if not ok:
        raise HTTPException(502, "Steckdose nicht erreichbar")
    return {"success": True, "on": bool(body.get("on"))}

@router.post("/{device_id}/test")
async def test_device(device_id: int, db: Session = Depends(get_db)):
    """Echte Verbindung zum Gerät testen."""
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Gerät nicht gefunden")

    loop = asyncio.get_running_loop()

    if device.device_type == PrinterType.BAMBU_LAB:
        # MQTT-Test über die persistente Verbindung (bambu_manager) — kein konkurrierender
        # Extra-Connect, der die dauerhafte Verbindung rauswerfen könnte.
        mqtt_ok = await loop.run_in_executor(bambu_manager.executor, bambu_manager.ensure, device)

        # FTP-Test
        ftp = BambuFTP(device.ip_address, device.access_code)
        ftp_ok, ftp_msg = await loop.run_in_executor(bambu_manager.executor, ftp.test_connection)

        success = mqtt_ok and ftp_ok
        return {
            "device_id": device_id,
            "success": success,
            "mqtt": {"connected": mqtt_ok},
            "ftp": {"connected": ftp_ok, "message": ftp_msg},
            "message": "Verbindung erfolgreich" if success else "Verbindung teilweise oder vollständig fehlgeschlagen"
        }

    elif device.device_type == PrinterType.MOONRAKER:
        from app.services import moonraker_printer
        res = await moonraker_printer.test(device)
        return {"device_id": device_id, **res}

    elif device.device_type == PrinterType.KLIPPER:
        try:
            url = f"http://{device.ip_address}:{device.port}/printer/info"
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(url)
            ok = resp.status_code == 200
            return {
                "device_id": device_id,
                "success": ok,
                "message": "Klipper erreichbar" if ok else f"Klipper antwortet mit Status {resp.status_code}"
            }
        except Exception as e:
            return {
                "device_id": device_id,
                "success": False,
                "message": f"Klipper nicht erreichbar: {e}"
            }

    return {
        "device_id": device_id,
        "success": False,
        "message": "Kein Test für diesen Gerätetyp verfügbar"
    }
