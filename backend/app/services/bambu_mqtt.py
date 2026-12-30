import paho.mqtt.client as mqtt
import json
import logging
import threading
import time
from typing import Callable, Optional
from app.models.models import Device
from app.services import credentials, hms, support_log

logger = logging.getLogger(__name__)

# MQTT CONNACK-Codes (Paho, MQTT 3.1.1) — im Log als Klartext, damit ein falscher
# Access-Code (5) nicht wie ein Netzwerkfehler aussieht.
MQTT_CONNECT_RC = {1: "incorrect protocol version", 2: "invalid client id",
                   3: "server unavailable", 4: "bad user name or password",
                   5: "not authorised — wrong access code or LAN mode off?"}


# Stehen nur im Vollreport zusammen: was der Drucker zuletzt druckte und ob er referenziert ist.
FULL_REPORT_KEYS = ("gcode_state", "subtask_name", "home_flag")


def _deep_merge(a: dict, b: dict) -> dict:
    """Rekursives Merge: b überschreibt a, verschachtelte Dicts werden zusammengeführt.
    Bambu sendet nach 'pushall' einen Vollreport (inkl. 'ams'), danach nur Deltas, die
    'ams'/Temperaturen u. Ä. weglassen. Ohne Merge ginge das AMS verloren → 'No AMS
    detected'. Listen (z. B. ams.ams) werden ersetzt, wenn b sie sendet (Vollblock),
    sonst behalten."""
    out = dict(a)
    for k, v in b.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class BambuLabMQTT:
    def __init__(self, device: Device):
        self.device = device
        self.client = None
        self.connected = False
        self.callbacks = {}
        self.last_message = None
        # Wann kam das letzte Telegramm? Ein Cache-Zustand sagt sonst nicht, ob er
        # von eben ist oder von vor einer Stunde (printer_guard braucht frisch).
        self.last_message_ts = None
        # Kam auf DIESER Verbindung schon ein Vollreport? Sonst kann der Cache noch den Stand
        # von vor dem Abriss zeigen, auch wenn schon Teil-Telegramme eintrafen.
        self.synced = False
        self.connects = 0            # ein neu gestarteter Drucker heißt immer: neue Verbindung
        self.full_reports = 0        # gezählt statt gestoppt: Die Uhr von Windows ist zu grob
        self._connected_event = threading.Event()
        # Persistenter Modus (bambu_manager): einmal verbinden, danach hält paho die
        # Verbindung per Auto-Reconnect. `_started` verhindert, dass parallel ein
        # zweiter Client aufgebaut wird, während paho noch reconnectet.
        self._started = False
        self._connect_lock = threading.Lock()

    def set_callback(self, event: str, callback: Callable):
        self.callbacks[event] = callback

    def connect(self, wait_timeout: float = 5.0) -> bool:
        """Connect to Bambu Lab via MQTT. Blocks until connected or timeout."""
        try:
            self._connected_event.clear()
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
            self.client.on_connect = self._on_connect
            self.client.on_message = self._on_message
            self.client.on_disconnect = self._on_disconnect

            if self.device.use_tls:
                self.client.tls_set(
                    ca_certs=None, certfile=None, keyfile=None,
                    cert_reqs=mqtt.ssl.CERT_NONE,
                    tls_version=mqtt.ssl.PROTOCOL_TLSv1_2,
                    ciphers=None
                )
                self.client.tls_insecure_set(True)

            self.client.username_pw_set("bblp", self.device.access_code)
            # Auto-Reconnect: bricht die Verbindung ab (Firmware, Strom, WLAN), baut paho
            # sie im loop_start-Thread selbst wieder auf (1..30 s Backoff). So bleibt EINE
            # dauerhafte Verbindung bestehen, statt bei jedem Request neu zu verbinden.
            self.client.reconnect_delay_set(min_delay=1, max_delay=30)
            self.client.connect(self.device.ip_address, self.device.mqtt_port, keepalive=60)
            self.client.loop_start()
            self._started = True

            if not self._connected_event.wait(timeout=wait_timeout):
                logger.error(f"MQTT connection timeout to {credentials.mask_address(self.device.ip_address)}")
                # Socket wirklich schließen — loop_stop() allein lässt die offene
                # TCP/TLS-Verbindung liegen (File-Deskriptor-Leck: bei Drucker in
                # halbtotem Zustand ein fd pro Versuch, bis nichts mehr ging).
                try:
                    self.client.disconnect()
                except Exception:
                    pass
                self.client.loop_stop()
                self._started = False
                return False

            return self.connected

        except Exception as e:
            logger.error(f"Failed to connect to Bambu Lab: {e}")
            return False

    def disconnect(self):
        if self.client:
            self.client.loop_stop()
            self.client.disconnect()
            self.connected = False
            self._started = False

    def subscribe(self):
        topic = f"device/{self.device.serial_number}/report"
        self.client.subscribe(topic)
        logger.info(f"Subscribed to {topic}")

    def publish_command(self, command: dict) -> bool:
        try:
            topic = f"device/{self.device.serial_number}/request"
            result = self.client.publish(topic, json.dumps(command), qos=1)
            if result.rc != mqtt.MQTT_ERR_SUCCESS:
                logger.error(f"Command not sent ({topic}): rc={result.rc}")
                self._drop_unconfirmed(result.mid)
                return False
            result.wait_for_publish(timeout=5.0)
            # paho ≥ 2 kehrt nach dem Zeitlimit OHNE Fehler zurück. Bis v1.1.43 galt
            # ein Befehl darum auch dann als gesendet, wenn der Drucker ihn nie bekam.
            if not result.is_published():
                logger.error(f"Command not acknowledged by the printer after 5 s ({topic})")
                self._drop_unconfirmed(result.mid)
                return False
            logger.info(f"Published to {topic}: {command}")
            return True
        except Exception as e:
            logger.error(f"Failed to publish command: {e}")
            return False

    def _drop_unconfirmed(self, mid) -> None:
        """Einen nicht bestätigten Befehl aus pahos Warteschlange nehmen.

        paho behält QoS-1-Nachrichten (auch ohne Verbindung, rc=4) und sendet sie nach
        dem Reconnect erneut. Ein „Druck starten", das Printloom als gescheitert
        gemeldet hat, käme so Minuten später doch noch an, oder ein altes „pause"
        mitten in den nächsten Druck. Wer False meldet, muss den Befehl auch
        zurücknehmen. Nutzt pahos interne Ablage (paho 2.x: _out_messages).

        Wartete die Nachricht schon auf ihr PUBACK, belegt sie einen von pahos 20
        Sendeplätzen. Den gibt nur das PUBACK zurück, und das findet die Nachricht nach
        dem Herausnehmen nicht mehr: Nach 20 Fällen ging nichts mehr raus, auch keine
        Pause. Darum den Zähler hier selbst senken."""
        try:
            with self.client._out_message_mutex:
                msg = self.client._out_messages.pop(mid, None)
                if getattr(msg, "qos", 0) > 0 and msg.state in (
                        mqtt.mqtt_ms_wait_for_puback, mqtt.mqtt_ms_wait_for_pubrec):
                    self.client._inflight_messages -= 1
                    self.client._update_inflight()
        except AttributeError as e:
            logger.warning(f"Unacknowledged MQTT command not withdrawn (paho version?): {e}")

    def start_print(self, remote_filename: str, use_ams: bool = True, ams_mapping: list = None, plate_param: str = None) -> bool:
        """
        Send project_file MQTT command to start a print from /cache/.
        plate_param: path inside the 3mf to the gcode, e.g. 'Metadata/plate_2.gcode'.
                     Auto-detected by _get_plate_gcode_param(); defaults to plate_1.
        ams_mapping: list of AMS slot indices (0=A1, 1=A2, …) per filament in the file.
                     Must have one entry per filament. Never send empty list for AMS prints.
        """
        is_3mf = remote_filename.lower().endswith(".3mf")
        if plate_param:
            param = plate_param
        else:
            param = "Metadata/plate_1.gcode" if is_3mf else ""

        # Ensure non-empty mapping for AMS prints
        if use_ams:
            mapping = ams_mapping if ams_mapping else [0]
        else:
            mapping = ams_mapping or []

        command = {
            "print": {
                "sequence_id": str(int(time.time())),
                "command": "project_file",
                "param": param,
                "file": remote_filename,
                "url": f"ftp:///cache/{remote_filename}",
                "md5": "",
                "profile_id": "0",
                "project_id": "0",
                "subtask_id": "0",
                "task_id": "0",
                "subtask_name": remote_filename,
                "bed_type": "auto",
                "timelapse": False,
                "bed_leveling": True,
                "flow_cali": False,
                "vibration_cali": False,
                "layer_inspect": False,
                "use_ams": use_ams,
                "ams_mapping": mapping,
            }
        }
        logger.info(f"start_print: use_ams={use_ams} ams_mapping={mapping} file={remote_filename}")
        return self.publish_command(command)

    def set_chamber_light(self, on: bool) -> bool:
        """Turn the X1C chamber LED on/off. Without it the camera image is black,
        because the chamber is dark — Bambu Studio/Orca switch the light on when the
        live view opens. Uses the `system.ledctrl` command."""
        command = {
            "system": {
                "sequence_id": str(int(time.time())),
                "command": "ledctrl",
                "led_node": "chamber_light",
                "led_mode": "on" if on else "off",
                "led_on_time": 500,
                "led_off_time": 500,
                "loop_times": 0,
                "interval_time": 0,
            }
        }
        return self.publish_command(command)

    def send_gcode(self, gcode: str) -> bool:
        """Send raw gcode lines directly to the printer (no auth required)."""
        command = {
            "print": {
                "sequence_id": str(int(time.time())),
                "command": "gcode_line",
                "param": gcode,
                "user_id": "0"
            }
        }
        return self.publish_command(command)

    def run_gcode_file(self, file_path: str, chunk_lines: int = 80) -> bool:
        """Send a .gcode file via gcode_line commands (bypasses firmware v2 signing)."""
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                lines = [
                    l.strip() for l in f
                    if l.strip() and not l.strip().startswith(";")
                ]
            if not lines:
                logger.warning(f"run_gcode_file: no executable lines in {file_path}")
                return False

            for i in range(0, len(lines), chunk_lines):
                chunk = "\n".join(lines[i : i + chunk_lines])
                ok = self.send_gcode(chunk)
                if not ok:
                    logger.error(f"run_gcode_file: chunk {i} failed")
                    return False
                if i + chunk_lines < len(lines):
                    time.sleep(0.15)

            logger.info(f"run_gcode_file: sent {len(lines)} lines from {file_path}")
            return True
        except Exception as e:
            logger.error(f"run_gcode_file failed: {e}")
            return False

    def _print_cmd(self, cmd: str) -> bool:
        """Sende einen einfachen Druck-Steuerbefehl (pause/resume/stop)."""
        return self.publish_command({
            "print": {"sequence_id": str(int(time.time())), "command": cmd}
        })

    def pause(self) -> bool:
        """Laufenden Druck pausieren (X1C fährt in die Pause-Position)."""
        return self._print_cmd("pause")

    def resume(self) -> bool:
        """Pausierten Druck fortsetzen."""
        return self._print_cmd("resume")

    def stop(self) -> bool:
        """Laufenden Druck abbrechen."""
        return self._print_cmd("stop")

    def clear_error(self) -> bool:
        """Send stop command to reset FAILED state back to IDLE."""
        return self._print_cmd("stop")

    def request_status(self) -> bool:
        """Request a full status push from the printer."""
        command = {
            "pushing": {
                "sequence_id": "0",
                "command": "pushall"
            }
        }
        return self.publish_command(command)

    def _on_connect(self, client, userdata, flags, rc):
        self.synced = False
        if rc == 0:
            self.connected = True
            self.connects += 1
            logger.info(f"{getattr(self.device, 'name', '?')}: Bambu Lab MQTT connected to "
                        f"{credentials.mask_address(self.device.ip_address)}")
            self.subscribe()
            # Direkt nach (Re-)Connect einen Vollreport anfordern, damit Status/AMS
            # sofort frisch sind (fire-and-forget — kein wait_for_publish im Loop-Thread).
            try:
                topic = f"device/{self.device.serial_number}/request"
                client.publish(topic, json.dumps(
                    {"pushing": {"sequence_id": "0", "command": "pushall"}}), qos=0)
            except Exception as e:
                logger.debug(f"pushall on connect failed: {e}")
        else:
            self.connected = False
            logger.error(f"{getattr(self.device, 'name', '?')}: Bambu Lab MQTT connection failed, "
                         f"rc={rc} ({MQTT_CONNECT_RC.get(rc, 'unknown reason')})")
        self._connected_event.set()

    def _on_disconnect(self, client, userdata, rc):
        self.connected = False
        self.synced = False
        if rc != 0:
            logger.warning(f"{getattr(self.device, 'name', '?')}: unexpected MQTT disconnection: rc={rc}")

    def _log_state(self) -> None:
        """Zustandswechsel ins Support-Log — nur Wechsel, nicht jede Nachricht (der X1C
        schickt im Druck jede Sekunde eine). Fehlercodes hexadezimal wie in Bambus Wiki."""
        p = (self.last_message or {}).get("print") if isinstance(self.last_message, dict) else None
        if not isinstance(p, dict):
            return
        err = p.get("print_error")
        codes = sorted(hms.code_str(int(h.get("attr", 0)), int(h.get("code", 0)))
                       for h in (p.get("hms") or []) if isinstance(h, dict))
        support_log.state_change("printer.bambu", ("bambu", getattr(self.device, "id", None)),
                                 getattr(self.device, "name", "?"), {
            "gcode_state": p.get("gcode_state"),
            "stage": p.get("mc_print_stage"),
            "stg_cur": p.get("stg_cur"),
            "print_error": (f"0x{int(err):08X}" if isinstance(err, int) and err else
                            (0 if err == 0 else None)),
            "hms": codes or None,
            "file": p.get("subtask_name") or None,
        })

    def _on_message(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode())
            self.last_message_ts = time.monotonic()
            # Deltas in einen persistenten Vollzustand mergen (sonst geht z. B. 'ams'
            # verloren, wenn ein Folge-Delta es weglässt → "No AMS detected").
            if isinstance(self.last_message, dict) and isinstance(payload, dict):
                self.last_message = _deep_merge(self.last_message, payload)
            else:
                self.last_message = payload
            p = payload.get("print") if isinstance(payload, dict) else None
            if isinstance(p, dict) and all(k in p for k in FULL_REPORT_KEYS):
                self.full_reports += 1
                self.synced = True
            if "print_progress" in self.callbacks:
                self.callbacks["print_progress"](self.last_message)   # gemergter Vollzustand
            self._log_state()
            logger.debug(f"Received from Bambu Lab: {payload}")
        except Exception as e:
            logger.error(f"Error processing Bambu Lab message: {e}")

    def get_last_message(self) -> Optional[dict]:
        return self.last_message

    def is_printing(self) -> bool:
        if not self.last_message:
            return False
        state = self.last_message.get("print", {}).get("gcode_state", "")
        return state in ["RUNNING", "PAUSE"]

    def get_progress(self) -> dict:
        if not self.last_message:
            return {"progress": 0, "layer": 0, "total_layers": 0, "status": "unknown"}
        p = self.last_message.get("print", {})
        return {
            "progress": p.get("mc_percent", 0),
            "layer": p.get("layer_num", 0),
            "total_layers": p.get("total_layer_num", 0),
            "status": p.get("gcode_state", "unknown")
        }
