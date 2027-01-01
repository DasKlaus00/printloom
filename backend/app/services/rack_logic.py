"""Reine Fächer-/Höhen-Logik der Regal-Planung — bewusst OHNE FastAPI-Importe,
damit sie lokal (ohne volle Backend-Umgebung) getestet werden kann.

Zwei Höhen-Grenzen, und der Unterschied ist der ganze Punkt:

  FREIE DECKE (`tolerance_mm`)
    Über dem Objekt ist noch kein Fachboden belegt. Dann darf es um die Toleranz
    über die Oberkante seines obersten Fachs ragen, bevor ein weiteres Fach
    reserviert wird. Konfigurierbar über `slot_tolerance_mm`.

  PLATTE DARÜBER (`stacked_pct`, Standard 50 %)
    Im Fach darüber liegt bereits eine Platte — Magazin, markierte Leerplatte oder
    ein eingelagerter Druck. Dann gilt nur noch ein Bruchteil der Fachhöhe.
    Grund: Die Platte fährt NICHT waagerecht auf ihre Endhöhe ein, sondern kommt
    ~25 mm höher herein und wird abgesenkt (ottoeject_motion.store_to_rack). Beim
    Herausholen wird sie genauso angehoben. Ein Objekt braucht während der Fahrt
    also deutlich mehr Luft als im Ruhezustand. Solange von unten nach oben
    gefüllt wird, ist das Fach darüber in diesem Moment noch leer und der Hub hat
    Platz — deshalb fällt es dort nicht auf. Über dem Magazin (das nie leer ist)
    und unter einem schon belegten Fach fällt es sofort auf.

MUSS konzeptionell mit frontend/src/services/rackUtils.js übereinstimmen.
"""
import math

DEFAULT_SLOT_TOLERANCE_MM = 20.0
DEFAULT_STACKED_PCT = 50.0

# Fachstatus „Gesperrt": Das Fach ist leer und wird nur nicht benutzt. Nichts kommt hinein, aber
# ein Druck darf hineinragen, und die Fächer daneben laufen weiter. „locked" heißt dagegen
# „hier kann etwas liegen" (so sperrt auch die Farm) und gilt als belegt, ebenso jeder Status,
# den eine Stelle nicht kennt.
OFF = "off"


def is_off(slots: dict, rack: int, slot: int) -> bool:
    s = (slots or {}).get(f"{rack}-{slot}")
    return isinstance(s, dict) and s.get("status") == OFF


def off_slots(data: dict) -> list:
    return sorted(k for k, s in ((data or {}).get("slots") or {}).items()
                  if isinstance(s, dict) and s.get("status") == OFF)


# ── Verschieden gebaute Regale in einer Anlage ───────────────────────────────
# `rack_overrides` nennt je Regal nur, was von den Werten der Anlage abweicht:
#   {"2": {"content": "none"}, "3": {"rack_type": "compact", "slots_per_rack": 23, …}}
# Ohne diesen Schlüssel gilt überall dasselbe, und jede Funktion rechnet wie zuvor.
#
# Wer Bauart, Fachzahl, Fachhöhe oder Magazin EINES Regals braucht, nimmt die Sicht
# `rack_cfg(data, r)`. Mit den Daten der ganzen Anlage lehnen is_compact & Co. bei
# Abweichungen ab: Eine vergessene Stelle soll stehen bleiben, statt mit der Bauart des
# falschen Regals zu rechnen oder zu fahren.
CONTENT_BOTH, CONTENT_EMPTY, CONTENT_PRINTS, CONTENT_NONE = "both", "empty", "prints", "none"
CONTENTS = (CONTENT_BOTH, CONTENT_EMPTY, CONTENT_PRINTS, CONTENT_NONE)


def is_mixed(data) -> bool:
    """Weicht mindestens ein Regal von den Werten der Anlage ab?"""
    return bool((data or {}).get("rack_overrides"))


def rack_count(data) -> int:
    return int((data or {}).get("num_racks", 3) or 3)


def rack_numbers(data) -> range:
    return range(1, rack_count(data) + 1)


def rack_cfg(data: dict, rack: int) -> dict:
    """Die Regal-Daten, wie sie für EIN Regal gelten. Ohne Abweichungen die Daten selbst."""
    seen = (data or {}).get("_rack")
    if seen is not None:
        if seen != int(rack):
            raise ValueError(f"Sicht auf Regal {seen} nach Regal {rack} gefragt")
        return data
    if not is_mixed(data):
        return data
    own = data["rack_overrides"].get(str(int(rack))) or {}
    shared = {k: v for k, v in data.items() if k != "rack_overrides"}
    return {**shared, **own, "_rack": int(rack)}


def _one_kind(data) -> dict:
    if is_mixed(data):
        raise ValueError("Die Regale sind verschieden gebaut — hier fehlt, um welches Regal es geht")
    return data or {}


def content_of(data: dict, rack: int) -> str:
    """Was in dieses Regal kommt: Drucke und Leerplatten (Vorgabe), nur eins davon, oder
    „none": An dieser Stelle steht kein Regal."""
    v = (rack_cfg(data, rack) or {}).get("content")
    return v if v in CONTENTS else CONTENT_BOTH


def takes_prints(data: dict, rack: int) -> bool:
    return content_of(data, rack) in (CONTENT_BOTH, CONTENT_PRINTS)


def holds_empty_plates(data: dict, rack: int) -> bool:
    return content_of(data, rack) in (CONTENT_BOTH, CONTENT_EMPTY)


def slots_of(data: dict, rack: int) -> int:
    """Lagerfächer dieses Regals."""
    view = rack_cfg(data, rack)
    return int((view or {}).get("slots_per_rack") or (DEFAULT_COMPACT_SLOTS if is_compact(view) else 6))


def slot_height_of(data: dict, rack: int) -> float:
    return float((rack_cfg(data, rack) or {}).get("slot_height_mm") or 50)


def any_compact(data: dict) -> bool:
    """Steht irgendwo ein Kompakt-Regal?"""
    return any(is_compact(rack_cfg(data, r)) for r in rack_numbers(data)
               if content_of(data, r) != CONTENT_NONE)


def only_gcode(data: dict) -> bool:
    """Wie ottoeject_motion.only_gcode, aus den Regal-Daten."""
    return is_mixed(data) or any_compact(data)


def source_is_magazine(data: dict, rack: int, slot) -> bool:
    """Ist dieses Fach das Magazin DIESES Regals?"""
    mag = magazine_slot_of(rack_cfg(data, rack))
    return mag > 0 and int(slot) == mag


def tolerance_of(data: dict) -> float:
    """Konfigurierte Fächer-Toleranz (mm) aus der Regal-Config; Default 20."""
    try:
        return float((data or {}).get("slot_tolerance_mm", DEFAULT_SLOT_TOLERANCE_MM))
    except (TypeError, ValueError):
        return DEFAULT_SLOT_TOLERANCE_MM


def stacked_pct_of(data: dict) -> float:
    """Nutzbarer Anteil der Fachhöhe, wenn oben schon eine Platte liegt (%)."""
    try:
        v = float((data or {}).get("slot_stacked_pct", DEFAULT_STACKED_PCT))
    except (TypeError, ValueError):
        return DEFAULT_STACKED_PCT
    return max(0.0, min(100.0, v))


def stored_height(value) -> float | None:
    """Gespeicherte Objekthöhe in mm; 0.0 = keine eingetragen, None = unlesbar.
    Unlesbar heißt unbekannt, nicht flach."""
    if value is None or value == "":
        return 0.0
    if isinstance(value, bool):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return v if math.isfinite(v) and v >= 0 else None


def slots_needed(height_mm: float, slot_h: float,
                 tolerance_mm: float = DEFAULT_SLOT_TOLERANCE_MM) -> int:
    """Wie viele Regal-Fächer ein Objekt dieser Höhe belegt (inkl. Toleranz)."""
    if not height_mm or height_mm <= 0:
        return 1
    return max(1, math.ceil((height_mm - tolerance_mm) / (slot_h or 50)))


def height_limit(needed: int, slot_h: float, tolerance_mm: float = DEFAULT_SLOT_TOLERANCE_MM,
                 plate_above: bool = False,
                 stacked_pct: float = DEFAULT_STACKED_PCT) -> float:
    """Höchstes Objekt, das in `needed` Fächer passt — je nachdem, was oben liegt."""
    sh = float(slot_h or 50)
    if plate_above:
        return (needed - 1) * sh + sh * max(0.0, min(100.0, stacked_pct)) / 100.0
    return needed * sh + tolerance_mm


def slot_has_plate(rack: int, slot: int, slots: dict, magazine_slot: int = 0,
                   taken=None) -> bool:
    """Liegt in diesem Fach physisch eine Platte?

    Das Magazin zählt IMMER als belegt — auch wenn der Zähler gerade 0 ist. Es wird
    von Hand nachgefüllt, und zwar jederzeit; eine Höhe, die nur bei leerem Magazin
    passt, wäre beim nächsten Auffüllen falsch, ohne dass es jemand merkt.
    """
    if magazine_slot and int(slot) == int(magazine_slot):
        return True
    key = f"{rack}-{slot}"
    if taken and key in taken:
        return True              # ein anderer Job legt dort gleich ab
    s = (slots or {}).get(key)
    if not isinstance(s, dict):
        return False             # kein solches Fach → offene Luft über dem Regal
    if s.get("empty_plate"):
        return True              # markierte Leerplatte (Aufbau ohne Magazin)
    return s.get("status", "free") not in ("free", "ready", OFF)


def _usable_slots(data: dict) -> int:
    """So viele Fächer reichen im besten Regal vom tiefsten benutzbaren Fach bis nach oben.
    Gesperrte darüber zählen mit (dort ist Luft). Sind alle gesperrt,
    zählt das ganze Regal: Der Druck ist nicht zu hoch, es ist nur gerade kein Fach frei."""
    racks = [data["_rack"]] if "_rack" in (data or {}) else rack_numbers(data)
    slots, best = (data or {}).get("slots") or {}, 0
    for r in racks:
        n = slots_of(data, r)
        usable = [f for f in range(1, n + 1) if not is_off(slots, r, f)]
        if usable:
            best = max(best, max(usable) if is_compact(data) else n - min(usable) + 1)
    return best or max((slots_of(data, r) for r in racks), default=0)


def storable(height_mm: float, data: dict, real_mm=None) -> dict:
    """Passt ein Objekt dieser Höhe überhaupt in EIN Regal? → {ok, slots_needed,
    max_height_mm}.

    Was maximal geht: alle Fächer eines Regals voll ausgenutzt — über dem obersten
    liegt aber das Magazin (falls vorhanden), dort gilt nur der Stapel-Anteil. Die
    Farm pausiert bei einem höheren Objekt („im Drucker lassen"); das OrcaSlicer-
    Plugin warnt schon beim Slicen. Beide fragen hier, damit sie gleich urteilen."""
    if is_mixed(data):
        each = [storable(height_mm, rack_cfg(data, r), real_mm) for r in rack_numbers(data) if takes_prints(data, r)]
        if not each:
            return {"ok": False, "slots_needed": 1, "max_height_mm": 0.0}
        # Das erste Regal, in das er passt, sonst das mit dem meisten Platz.
        best = next((e for e in each if e["ok"]), None) or max(each, key=lambda e: e["max_height_mm"])
        tallest = None if any(e["max_height_mm"] is None for e in each) \
            else max(e["max_height_mm"] for e in each)
        return {**best, "max_height_mm": tallest}
    if is_compact(data):
        return compact_storable(height_mm, data, real_mm)
    slot_h = float((data or {}).get("slot_height_mm", 50) or 50)
    spr = _usable_slots(data)
    tol = tolerance_of(data)
    max_h = height_limit(spr, slot_h, tol,
                         plate_above=magazine_slot_of(data) > 0,
                         stacked_pct=stacked_pct_of(data)) if spr else 0.0
    needed = slots_needed(height_mm, slot_h, tol)
    return {"ok": needed <= spr and (height_mm or 0) <= max_h,
            "slots_needed": needed, "max_height_mm": round(max_h, 1)}


def fits_below(height_mm: float, needed: int, plate_above: bool, slot_h: float,
               tolerance_mm: float = DEFAULT_SLOT_TOLERANCE_MM,
               stacked_pct: float = DEFAULT_STACKED_PCT) -> bool:
    return (height_mm or 0) <= height_limit(needed, slot_h, tolerance_mm,
                                            plate_above, stacked_pct)


def is_blocked_from_below(rack: int, slot_num: int, slots: dict, slot_h: float,
                          tolerance_mm: float = DEFAULT_SLOT_TOLERANCE_MM,
                          stacked_pct: float = DEFAULT_STACKED_PCT) -> bool:
    """True, wenn ein eingelagertes Objekt aus einem tieferen Fach in dieses ragt.

    Zwei Fälle: es reicht direkt herein (mehr Fächer als Abstand) — oder es endet
    genau darunter und ist zu hoch dafür, dass hier noch eine Platte einfahren
    kann (siehe Modulkopf: die Platte kommt erhöht herein)."""
    for s in range(slot_num, 0, -1):
        obj_h = stored_height((slots.get(f"{rack}-{s}") or {}).get("object_height_mm"))
        if obj_h is None:       # wie weit es reicht, weiß niemand: blockiert alles darüber
            return True
        if s == slot_num or obj_h <= 0:
            continue
        gap = slot_num - s
        needed = slots_needed(obj_h, slot_h, tolerance_mm)
        if needed > gap:
            return True
        if needed == gap and not fits_below(obj_h, needed, True, slot_h,
                                            tolerance_mm, stacked_pct):
            return True
    return False


def _original_target(data: dict, rack: int, height_mm: float, taken: set) -> str | None:
    """Ablagefach in EINEM Original-Regal: das unterste passende. `data` ist die Sicht
    dieses Regals, `taken` enthält auch die Fächer mit leeren Platten."""
    slots, spr = data.get("slots", {}), slots_of(data, rack)
    slot_h, tol, pct = float(data.get("slot_height_mm", 50)), tolerance_of(data), stacked_pct_of(data)
    mag = magazine_slot_of(data)
    needed = slots_needed(height_mm, slot_h, tol)
    for s in range(1, spr - needed + 2):
        # Liegt über dem obersten belegten Fach schon eine Platte (Magazin, Leerplatte,
        # eingelagerter Druck), passt nur noch ein Bruchteil der Fachhöhe: die Platte
        # fährt erhöht ein und braucht die Luft.
        if not fits_below(height_mm, needed, slot_has_plate(rack, s + needed, slots, mag, taken),
                          slot_h, tol, pct):
            continue
        # Nie ins Magazin-Fach: Ältere Anlagen können es innerhalb der Fächer
        # gespeichert haben (seit v1.1.50 verbietet apply_config das).
        if mag and any(s + i == mag for i in range(needed)):
            continue
        # Hinein kommt der Druck nur in ein benutztes Fach, hineinragen darf er in ein gesperrtes.
        if all(slots.get(f"{rack}-{s+i}", {}).get("status", "free") in (("free", "ready", OFF) if i else ("free", "ready"))
               and f"{rack}-{s+i}" not in taken
               and not is_blocked_from_below(rack, s + i, slots, slot_h, tol, pct)
               for i in range(needed)) and not store_blocker(data, rack, s, height_mm, taken):
            return f"{rack}-{s}"
    return None


def _store_candidates(data: dict, height_mm: float, taken: set, real_mm=None):
    """Gültige Ablagefächer in der Reihenfolge, in der die Farm sie nimmt: unter den untersten
    Druck (alle Regale), dann freie Fächer dazwischen (nur Kompakt-Regal mit gemessenen Maßen),
    zuletzt unter leeren Platten."""
    # Ohne Magazin liegen in normalen Fächern noch LEERE Platten als Nachschub. Sie sind
    # physisch belegt, obwohl ihr Status „free" ist. Das Kompakt-Regal erkennt sie an der
    # Marke selbst: Dort zählen sie als leere Platten, sonst rückte der Abstand falsch.
    full = taken | reserved_source_slots(data)
    plates = _plate_keeper(data, real_mm)
    for phase in ("append", "gap", "under"):    # unter leere Platten erst, wenn sonst nirgends Platz ist
        for r in rack_numbers(data):
            if not takes_prints(data, r):
                continue
            view = rack_cfg(data, r)
            if not is_compact(view):
                hit = _original_target(view, r, height_mm, full) if phase == "append" else None
                if hit:
                    yield hit
            elif phase == "gap":
                for s in _gap_slots(data, r, height_mm, taken - {"1-0"}, plates):
                    yield f"{r}-{s}"
            else:
                s = _compact_target(view, r, height_mm, taken - {"1-0"}, phase == "under",
                                    plates(view, r, height_mm, taken - {"1-0"}))
                if s:
                    yield f"{r}-{s}"


# So viele andere Fächer probiert die gemeinsame Planung höchstens, und so viele Drucke denkt sie mit.
PLAN_CANDIDATES, PLAN_PRINTS = 60, 6
# Die Fachwahl läuft in der Ereignisschleife, Notaus-Anfragen warten so lange. Der Aufwand je
# probiertem Fach wächst mit dem Regal, darum werden in großen Anlagen weniger probiert.
PLAN_BUDGET = 2500          # Fächer der Anlage × probierte Fächer


def _fits_in_row(data: dict, first: str, height_mm, taken: set, upcoming: list) -> int:
    """Liegt der Druck in `first`: Wie viele der wartenden Drucke passen danach der Reihe nach?
    Jeder holt vorher seine leere Platte, das macht deren Fach frei."""
    slots = dict(data.get("slots") or {})
    sim = {**data, "slots": slots}

    def put(key, h):
        slots[key] = {**(slots.get(key) or {}), "status": "done", "object_height_mm": h, "empty_plate": False}

    put(first, height_mm)
    for n, h in enumerate(upcoming):
        source = compact_plate_source(sim) if any_compact(sim) else None
        if source:
            key = f"{source[0]}-{source[1]}"
            slots[key] = {**slots[key], "empty_plate": False}
        target = next(_store_candidates(sim, h, taken), None)
        if not target:
            return n
        put(target, h)
    return len(upcoming)


def store_slot(data: dict, height_mm: float, taken=None, upcoming=(), real_mm=None) -> str | None:
    """Ablagefach für einen fertigen Druck: Regal 1 zuerst, je Regal nach den Regeln seiner
    Bauart. `taken`: Fächer, die andere Jobs schon beanspruchen.

    `upcoming`: Höhen der wartenden Drucke in ihrer Reihenfolge. Mit den gemessenen Maßen
    (compact_gap_values) nimmt die Farm unter den gültigen Fächern das, bei dem danach die
    meisten von ihnen Platz haben; bei Gleichstand das erste.

    `real_mm`: Höhe ohne Zuschlag (real_height), für die Grenze über dem obersten Fach."""
    taken = set(taken or ())
    found = _store_candidates(data, height_mm, taken, real_mm)
    best = next(found, None)
    upcoming = [h for h in upcoming if h and h > 0][:PLAN_PRINTS]
    if not best or not upcoming or not any(compact_gap_values(rack_cfg(data, r)) for r in rack_numbers(data)):
        return best
    most = _fits_in_row(data, best, height_mm, taken, upcoming)
    candidates = min(PLAN_CANDIDATES, PLAN_BUDGET // max(1, sum(slots_of(data, r) for r in rack_numbers(data))))
    for tried, other in enumerate(found):
        if most == len(upcoming) or tried >= candidates:
            break
        n = _fits_in_row(data, other, height_mm, taken, upcoming)
        if n > most:
            best, most = other, n
    return best


# ── Woher kommt die nächste LEERE Platte? ────────────────────────────────────
# Zwei Aufbauten (Komponenten-Auswahl im Setup-Assistenten):
#
#   MIT MAGAZIN (magazine_slot z. B. 7)
#     Im obersten Fach liegt ein Stapel Leerplatten. Bestand je Regal = ein
#     ZÄHLER (`magazine_counts`) — einzelne Fächer spielen keine Rolle.
#
#   OHNE MAGAZIN (magazine_slot = 0, „alle Fächer = Lagerfächer")
#     Die leeren Platten liegen einzeln in normalen Fächern. Welches Fach eine
#     Platte hält, steht seit v1.0.163 am Fach selbst (`empty_plate: true`) —
#     der Nutzer markiert es in der Farm-Ansicht. Vorher wurde es aus dem
#     Zähler ERRATEN („Fächer 1..n sind belegt"), was nur stimmte, solange man
#     lückenlos von unten auffüllte. Der Zähler bleibt als Rückfall für
#     Bestände, die noch nicht migriert sind.
#
# Zwei Regeln, an denen die Mechanik hängt:
#   • Gegriffen wird von OBEN nach unten (höchstes markiertes Fach zuerst) —
#     sonst müsste der Arm über eine noch liegende Platte hinwegfahren.
#   • Ein markiertes Fach ist physisch BELEGT, obwohl sein Status „free" ist.
#     Es darf niemals Ablageziel werden, sonst landet ein fertiger Druck auf
#     einer liegenden Platte.

def magazine_slot_of(data: dict) -> int:
    """Konfiguriertes Magazin-Fach; 0 = KEIN Magazin."""
    data = _one_kind(data)
    try:
        return max(0, int(data.get("magazine_slot", 7)))
    except (TypeError, ValueError):
        return 7


def _counts(data: dict) -> list:
    out = []
    for c in (data or {}).get("magazine_counts") or []:
        try:
            out.append(max(0, int(c)))
        except (TypeError, ValueError):
            out.append(0)
    return out


def uses_marks(data: dict) -> bool:
    """Sind die Fach-Markierungen maßgeblich (statt des alten Zählers)?

    Ja, sobald die Migration gelaufen ist (`empty_plates_migrated`) oder mindestens
    ein Fach markiert ist. WICHTIG: Es darf NICHT allein an „ist etwas markiert?"
    hängen — sonst würde nach dem Griff der letzten Platte wieder der Zähler gelten
    und Platten melden, die längst weg sind (die Farm griffe ins Leere).
    """
    if (data or {}).get("empty_plates_migrated") or is_mixed(data):
        return True
    return bool(marked_empty_plates(data))


def marked_empty_plates(data: dict) -> list:
    """Fächer mit markierter Leerplatte als [(rack, slot), …] — Regal aufsteigend,
    Fach ABSTEIGEND (beim Original-Regal die Greif-Reihenfolge; Kompakt: compact_plate_source)."""
    out = []
    for key, slot in ((data or {}).get("slots") or {}).items():
        if not isinstance(slot, dict) or not slot.get("empty_plate"):
            continue
        try:
            r, s = str(key).split("-")
            out.append((int(r), int(s)))
        except (ValueError, TypeError):
            continue
    out.sort(key=lambda rs: (rs[0], -rs[1]))
    return out


def empty_plate_count(data: dict) -> int:
    """Wie viele leere Platten liegen bereit? Mit Magazin die Summe der Zähler,
    ohne Magazin die Zahl der markierten Fächer (Rückfall: Zähler)."""
    if is_mixed(data):
        return sum(_plates_in(data, r) for r in rack_numbers(data))
    if magazine_slot_of(data) > 0:
        return sum(_counts(data))
    if is_compact(data):
        return len(compact_pickable(data))
    if uses_marks(data):
        return len(marked_empty_plates(data))
    return sum(_counts(data))


def _plates_in(data: dict, rack: int) -> int:
    """Leere Platten, die der Arm aus diesem Regal einer gemischten Anlage holen darf."""
    if not holds_empty_plates(data, rack):
        return 0
    if magazine_slot_of(rack_cfg(data, rack)) > 0:
        counts = _counts(data)
        return counts[rack - 1] if rack <= len(counts) else 0
    marks = compact_pickable(data) if is_compact(rack_cfg(data, rack)) else marked_empty_plates(data)
    return sum(1 for r, _ in marks if r == rack)


def _mixed_source(data: dict) -> tuple:
    """Zuerst die Kompakt-Regale (dort liegt der Vorrat), dann die Magazine ab Regal 1,
    zuletzt markierte Fächer in Original-Regalen ohne Magazin."""
    src = compact_plate_source(data)
    if src:
        return src[0], src[1], False
    holding = [r for r in rack_numbers(data) if holds_empty_plates(data, r)]
    magazines = [r for r in holding if magazine_slot_of(rack_cfg(data, r)) > 0]
    for r in magazines:
        if _plates_in(data, r):
            return r, magazine_slot_of(rack_cfg(data, r)), True
    for r, s in marked_empty_plates(data):
        if r in holding and r not in magazines and not is_compact(rack_cfg(data, r)):
            return r, s, False
    # Alles leer: wie bei einer einzigen Bauart ein neutraler Platz, geprüft wird der Bestand.
    if magazines:
        return magazines[0], magazine_slot_of(rack_cfg(data, magazines[0])), True
    standing = [r for r in rack_numbers(data) if content_of(data, r) != CONTENT_NONE]
    return (holding or standing or [1])[0], 1, False


def plate_source(data: dict) -> tuple:
    """→ (rack, slot, from_magazine) für den nächsten Griff einer LEEREN Platte."""
    if is_mixed(data):
        return _mixed_source(data)
    if is_compact(data):
        src = compact_plate_source(data)
        return (src[0], src[1], False) if src else (1, 1, False)
    mag = magazine_slot_of(data)
    counts = _counts(data)
    if mag > 0:
        for i, c in enumerate(counts):
            if c > 0:
                return i + 1, mag, True
        return 1, mag, True          # alle leer → R1 als neutraler Fallback

    if uses_marks(data):
        marked = marked_empty_plates(data)
        if marked:
            return marked[0][0], marked[0][1], False
        return 1, 1, False           # nichts markiert → Fach 1, nie Fach 0
    # Rückfall auf den Zähler (Bestand vor v1.0.163): Fach = Bestand, von oben.
    for i, c in enumerate(counts):
        if c > 0:
            return i + 1, max(1, c), False
    return 1, 1, False


def reserved_source_slots(data: dict) -> set:
    """Fächer, in denen (ohne Magazin) noch eine LEERE Platte liegt — nie Ablageziel."""
    if is_mixed(data):
        return {f"{r}-{s}" for r, s in marked_empty_plates(data)}
    if magazine_slot_of(data) > 0:
        return set()                 # mit Magazin sind alle normalen Fächer vergebbar
    if uses_marks(data):
        return {f"{r}-{s}" for r, s in marked_empty_plates(data)}
    reserved = set()                 # Rückfall: Zähler → Fächer 1..n
    for i, c in enumerate(_counts(data)):
        for s in range(1, c + 1):
            reserved.add(f"{i + 1}-{s}")
    return reserved


def free_slots_for_empty_plate(data: dict) -> list:
    """Fächer, in die eine leere Platte zurückgelegt werden KANN: nichts drin, nicht
    gesperrt, noch nicht markiert. Regal aufsteigend, Fach aufsteigend (unterstes
    zuerst — dort stapelt es sich nicht über eine liegende Platte)."""
    marked = {f"{r}-{s}" for r, s in marked_empty_plates(data)}
    out = []
    for key, slot in ((data or {}).get("slots") or {}).items():
        if key in marked or not isinstance(slot, dict):
            continue
        if slot.get("status", "free") != "free":
            continue
        try:
            r, s = (int(x) for x in str(key).split("-"))
        except (ValueError, TypeError):
            continue
        # In einem gemischten Aufbau nur dort, wo leere Platten auch geholt werden: nicht in
        # einem Regal nur für Drucke und nicht unter einem Magazin (dort zählt der Stapel).
        if is_mixed(data) and (not holds_empty_plates(data, r) or magazine_slot_of(rack_cfg(data, r)) > 0):
            continue
        out.append((r, s))
    out.sort()
    return out


# ── Kompakt-Regal (seit v1.1.80) ─────────────────────────────────────────────
# Dichte Halterung (~16 mm von Fach zu Fach, 23 Fächer je Regal), KEIN Magazin.
# FACH 1 IST OBEN (seit v1.1.81), die Nummern zählen nach unten — anders als beim
# Original-Regal (Fach 1 unten, Magazin oben). Gerechnet wird intern mit der HÖHE
# (1 = unterstes Fach, _height/_fach), damit „darüber/darunter" eindeutig bleibt.
# Abläufe (18.11.2026):
#
#   LEERE PLATTEN liegen im LETZTEN Regal (bei drei Regalen Regal 3), von oben ab Fach 1
#     oder von unten ab dem letzten Fach (compact_plates_start); reicht es nicht, geht es
#     im Regal davor genauso weiter (compact_fill_order). Gegriffen wird immer die UNTERSTE leere
#     Platte des höchsten Regals (seit v1.1.104, vorher die oberste): Unter ihr ist frei,
#     dort fährt der Greifer hinein. Über ihr liegt noch eine, darum prüft der Start, dass
#     der Hub in den Fachabstand passt (start_checks.lift_problems).
#   FERTIGE DRUCKE füllen Regal 1 von OBEN nach unten, danach Regal 2, …
#     Abgelegt wird waagerecht (Vorderkante an den Regaleingang, auf Fachhöhe
#     hineinschieben). Ein Druck braucht deshalb nur seine Höhe plus eine kleine
#     Zugabe (compact_clearance_mm: Plattenstärke, Hub beim Tragen, Luft) — nicht
#     mehr den Einfahr-Hub des alten Ablaufs (siehe Modulkopf).
#   Es wird nur ANGEHÄNGT: Ein neuer Druck kommt direkt unter den untersten im Regal,
#     mit Platz für seine eigene Höhe darüber. Liegen oben nur leere Platten, kommt er unter
#     sie, mit einem freien Fach dazwischen (seit v1.1.104). Lücken werden nicht nachgefüllt: Beim
#     Ablegen senkt sich der Magnet unter die Fachhöhe, darunter muss frei sein.
#   Über dem obersten Fach ist es offen oder zu (compact_top_open). Offen: Der
#     erste Druck eines Regals darf beliebig hoch sein, mit compact_top_limit_mm nur bis zu
#     dieser Höhe (je Fach tiefer um den Fachabstand mehr). Zu: Er muss in die Fächer passen.
#
# Ein Druck mit der Höhe h reicht span(h) − 1 Fächer nach OBEN (zu kleineren
# Fachnummern), span = ceil((h + Zugabe) / Fachabstand).

COMPACT = "compact"
DEFAULT_COMPACT_PITCH_MM = 16.0
# 23 statt 24 (bis v1.1.93): Der OTTOeject fährt in Z 365 mm. 24 Fächer à 16 mm brauchen
# samt Hub und Absenken 378 mm, das unterste Fach wäre nie erreichbar. Nur die Vorgabe:
# Es gilt immer die gespeicherte Fachzahl (rack_store.load liefert sie immer mit); hier
# ist sie der Rückfall für Daten ohne Fachzahl. Gegenstück: hardware.js COMPACT_DEFAULT_SLOTS.
DEFAULT_COMPACT_SLOTS = 23
DEFAULT_COMPACT_CLEARANCE_MM = 8.0
PLATE_AND_AIR_MM = 4.0      # Plattenstärke samt Durchbiegung und Luft zur Platte darüber


def is_compact(data) -> bool:
    return str(_one_kind(data).get("rack_type") or "").strip().lower() == COMPACT


def compact_pitch(data) -> float:
    """Abstand von Fach zu Fach (mm). Beim Kompakt-Regal steht er in slot_height_mm —
    eine Zahl für Fachwahl und Anzeige; die Bewegung rechnet mit slot_gap + 30 in der
    Geometrie, beide schreibt die Einrichtung aus derselben Eingabe."""
    data = _one_kind(data)
    try:
        v = float((data or {}).get("slot_height_mm") or DEFAULT_COMPACT_PITCH_MM)
    except (TypeError, ValueError):
        return DEFAULT_COMPACT_PITCH_MM
    return v if v > 0 else DEFAULT_COMPACT_PITCH_MM


def compact_clearance(data) -> float:
    """Zugabe über dem Druck (mm): Plattenstärke + Hub beim Tragen + Luft."""
    data = _one_kind(data)
    try:
        v = float((data or {}).get("compact_clearance_mm", DEFAULT_COMPACT_CLEARANCE_MM))
    except (TypeError, ValueError):
        return DEFAULT_COMPACT_CLEARANCE_MM
    return max(0.0, v)


def compact_top_open(data) -> bool:
    """Ist über dem obersten Fach frei? Ohne Angabe: NEIN (unbekannt ist nicht offen)."""
    return bool(_one_kind(data).get("compact_top_open", False))


def compact_top_limit(data) -> float | None:
    """Höchster Druck im obersten Fach (mm), oder None: keine Grenze eingetragen, oder oben ist zu
    (dann gilt die strengere Regel der Fächer). Unlesbar ist nicht „ohne Grenze“, sondern 0."""
    return top_limit_value(data) if compact_top_open(data) else None


def top_limit_value(data) -> float | None:
    """Die eingetragene Höhengrenze, auch wenn oben gerade zu ist. None = keine, unlesbar = 0."""
    value = _one_kind(data).get("compact_top_limit_mm")
    return None if value in (None, "") else stored_height(value) or 0.0


def _top_reach(height_mm, data) -> float:
    """Wie weit ein liegender Druck gegen compact_top_limit zählt. EINZIGE Stelle für die Bedeutung
    der Grenze: Sie meint die Höhe des Drucks. Der Hub beim Einlegen kommt dazu und steht darum
    am Eingabefeld (compact_store_lift). Soll er in der Grenze stecken, ihn hier addieren und den
    Hinweis am Feld anpassen (TopSpace in CompactRack.jsx)."""
    return float(height_mm or 0)


def compact_top_space(data) -> float | None:
    """compact_top_limit als größte Druckhöhe in Fach 1, für Meldungen und Höchstwerte."""
    limit = compact_top_limit(data)
    return None if limit is None else limit - _top_reach(0, data)


def compact_store_lift(data) -> tuple:
    """(Hub des Arms beim Einlegen, Platz über der Druckhöhe samt Platte und Luft) in mm; (None,
    None) = unbekannt. Gemessen ab der Auflage, wie in compact_room_problem."""
    hub = ((data or {}).get("_room") or {}).get("hub")
    return (None, None) if hub is None else (hub, hub + PLATE_AND_AIR_MM)


def real_height(job, height_mm) -> float | None:
    """Höhe des Drucks für compact_top_limit: bewiesen ohne Zuschlag, sonst `height_mm`, die Höhe,
    mit der das Fach gewählt wird."""
    exact = stored_height((job or {}).get("print_height_mm")) if (job or {}).get("height_exact") else None
    return exact or height_mm


def _below_top(data: dict, rack: int, fach: int) -> float:
    """Wie weit liegt dieses Fach unter Fach 1 (mm)? Mit Feinkorrektur, wo die Bewegung bekannt ist."""
    z = _rest(data, rack)
    return z[1] - z[fach] if 1 in z and fach in z else (fach - 1) * compact_pitch(data)


def compact_top_problem(data: dict, rack: int, fach: int, height_mm) -> tuple | None:
    """Stieße der Druck in diesem Fach über dem obersten an? `data` ist die Sicht des Regals.
    → None, ("top_limit", Platz in mm als Text) oder ("top_limit_unknown", None)."""
    limit = compact_top_limit(data)
    if limit is None:
        return None
    if not stored_height(height_mm):
        return "top_limit_unknown", None
    space = limit + _below_top(data, rack, fach)
    if round(space - _top_reach(height_mm, data), 3) >= 0:
        return None
    # Abgerundet: 86,06 mm Platz dürfen nicht als 86,1 dastehen.
    return "top_limit", f"{math.floor(round((space - _top_reach(0, data)) * 10, 2)) / 10:.1f}".removesuffix(".0")


def _top_limit_max(data: dict) -> float | None:
    """Höchster Druck nach compact_top_limit, im tiefsten benutzbaren Fach; None = keine Grenze.
    Sind alle gesperrt, zählt das tiefste: Der Druck ist dann nicht zu hoch."""
    limit, measured = compact_top_space(data), compact_gap_values(data)
    if limit is None:
        return None
    slots, usable, every = data.get("slots") or {}, [], []
    for r in ([data["_rack"]] if "_rack" in data else rack_numbers(data)):
        z = _rest(data, r)
        for f in range(1, slots_of(data, r) + 1):
            if measured and f in z and round(z[f] - data["_room"]["release"], 3) < 0:
                continue                    # dort kann der Arm nicht lösen ("floor")
            space = limit + _below_top(data, r, f)
            every.append(space)
            if not is_off(slots, r, f):
                usable.append(space)
    return round(max(usable or every, default=0.0), 3)


def compact_new_clearance(data) -> float:
    """Zugabe für die Fachwahl eines NEUEN Drucks: die eingestellte, mindestens aber der Hub beim
    Einlegen samt Platte und Luft (`_room`, services/store_room.py). Ohne ihn (Geräte-Makro,
    eigener G-code) kennt ihn niemand, dann gilt die eingestellte.

    Was schon LIEGT, fährt nicht mehr: Dafür bleibt es bei compact_clearance. Sonst gälten
    vorhandene Leerplatten nach einem größeren Hub plötzlich als gesperrt."""
    set_mm = compact_clearance(data)
    hub = ((data or {}).get("_room") or {}).get("hub")
    return set_mm if hub is None else max(set_mm, hub + PLATE_AND_AIR_MM)


def compact_span(height_mm, data, new: bool = False) -> int:
    """Wie viele Fächer ein Druck nach oben belegt, sein eigenes mitgezählt. `new`: der Druck
    wird erst eingelegt (compact_new_clearance)."""
    try:
        h = float(height_mm or 0)
    except (TypeError, ValueError):
        h = 0.0
    if h <= 0:
        return 1
    # Runden vor dem Aufrunden: (24 + 8) / 16 darf nicht als 2,0000001 → 3 enden.
    clearance = compact_new_clearance(data) if new else compact_clearance(data)
    return max(1, math.ceil(round((h + clearance) / compact_pitch(data), 6)))


def compact_covered(data: dict, gap: int = 0) -> dict:
    """Fächer eines Kompakt-Regals, in die ein Druck von unten hineinragt: {Fach-ID: (Druck-Fach, Höhe)}.
    Dort liegt keine leere Platte, sonst griffe der Arm in den Druck. Höhe None =
    unbekannt: Wie weit der Druck reicht, weiß niemand, also gelten alle Fächer
    darüber als betroffen (unbekannt ist nicht flach). `gap`: so viele Fächer über dem Druck
    zählen mit. Unter der untersten leeren Platte fährt der Greifer hinein."""
    out = {}
    for key, s in ((data or {}).get("slots") or {}).items():
        if not isinstance(s, dict):
            continue
        height = stored_height(s.get("object_height_mm"))
        status = s.get("status", "free")
        # Mit den gemessenen Maßen zählt jeder belegte Status ohne Höhe, auch „locked“:
        # Unbekannt ist nach oben offen. Ohne sie wie bisher.
        unknown = status not in ("free", "ready", OFF) and data.get("compact_gripper_mm") \
            and data.get("compact_headroom_mm") is not None
        if height == 0 and status not in ("done", "printing", "occupied") and not unknown:
            continue
        try:
            r, fach = (int(x) for x in str(key).split("-"))
        except ValueError:
            continue
        if (data.get("_rack") or r) != r:       # Sicht auf ein Regal: die anderen gehen sie nichts an
            continue
        view = rack_cfg(data, r)
        if is_mixed(data) and not is_compact(view):
            continue
        top = max(1, fach - compact_span(height, view) + 1 - gap) if height else 1
        for above in range(top, fach):
            out.setdefault(f"{r}-{above}", (str(key), height or None))
    return out


def _compact_state(data: dict, rack: int, slot: int, taken) -> str:
    """'free' | 'empty' (leere Platte) | 'stored' (Druck, reserviert oder belegt) | 'off' (gesperrt, leer)."""
    key = f"{rack}-{slot}"
    if taken and key in taken:
        return "stored"
    s = ((data or {}).get("slots") or {}).get(key)
    if not isinstance(s, dict):
        return "free"
    if s.get("empty_plate"):
        return "empty"
    if s.get("status") == OFF:
        return "off"
    if s.get("status", "free") not in ("free", "ready"):
        return "stored"          # auch „Belegt": Höhe unbekannt, nie überbauen
    return "free"


def _height(fach: int, spr: int) -> int:
    """Fachnummer (1 = oben) → Höhe (1 = unten). Die Abbildung ist ihr eigenes Gegenstück."""
    return spr - int(fach) + 1


_fach = _height


# ── Höhen in Millimetern und freie Fächer zwischen Drucken ──────────────────
# `_room` (services/store_room.py) nennt, was die eingebaute Bewegung wirklich fährt:
# Hub beim Einlegen (hub), Hub beim Holen (grab), wie tief sie unter die Platte greift
# (grab_below), wie weit sie beim Lösen absenkt (release) und je Kompakt-Regal die Höhe jedes
# Fachs samt Feinkorrektur (rest). Ohne `_room` rechnet alles nur in Fächern.
#
# Freie Fächer oberhalb eines Drucks (W01) nutzt die Farm erst, wenn ZWEI gemessene Maße
# eingetragen sind: wie dick der Greifer unter der Magnetfläche ist und wie viel über Fach 1
# frei ist. Beide gelten für die ganze Anlage.
PLATE_MM = 1.0              # Platte unter dem Druck
GRIPPER_AIR_MM = 2.0        # Luft zwischen Greifer und dem, was darunter liegt


def compact_gap_values(data) -> tuple | None:
    """(Greiferdicke, freie Höhe über Fach 1) in mm, oder None: nicht beide eingetragen oder die
    Bewegung unbekannt. Dann bleibt es beim Anhängen."""
    if ((data or {}).get("_room") or {}).get("hub") is None:
        return None
    gripper, headroom = (stored_height(data.get(k)) for k in ("compact_gripper_mm", "compact_headroom_mm"))
    if not gripper or headroom is None or data.get("compact_headroom_mm") in (None, ""):
        return None
    return gripper, headroom


def _rest(data, rack: int) -> dict:
    return (((data or {}).get("_room") or {}).get("rest") or {}).get(int(rack)) or {}


def compact_room_problem(data: dict, rack: int, fach: int, height_mm, taken=None) -> tuple | None:
    """Reicht der Platz, um einen Druck dieser Höhe in dieses Fach zu legen? `data` ist die Sicht
    des Regals. → None oder (Grund, Fach-ID des Hindernisses):

    "above" / "above_unknown"  das Nächste darüber (Druck, Platte, belegt, reserviert) ist zu nah
    "top" / "top_unknown"      nichts darüber, aber die gemessene freie Höhe reicht nicht
    "floor"                    so tief kann der Arm beim Lösen nicht absenken
    "below" / "below_unknown"  etwas Tieferes reicht dorthin, wo der Greifer beim Lösen ist

    Die letzten vier nur mit beiden gemessenen Maßen (compact_gap_values). Eine unbekannte Höhe
    ist nie flach."""
    room, z = (data or {}).get("_room") or {}, _rest(data, rack)
    if room.get("hub") is None or fach not in z:
        return None
    h = stored_height(height_mm)
    values = compact_gap_values(data)
    above = [f for f in z if f < fach and _compact_state(data, rack, f, taken) in _TAKEN]
    if above:
        nearest = min(above, key=lambda f: (z[f], -f))
        if not h:
            return "above_unknown", f"{rack}-{nearest}"
        if round(z[nearest] - z[fach] - (h + room["hub"] + PLATE_AND_AIR_MM), 3) < 0:
            return "above", f"{rack}-{nearest}"
    elif values:
        if not h:
            return "top_unknown", None
        if round(z[1] + values[1] - z[fach] - (h + room["hub"] + PLATE_AND_AIR_MM), 3) < 0:
            return "top", None
    if not values:
        return None
    lowest = z[fach] - room["release"]
    if round(lowest, 3) < 0:
        return "floor", None
    slots = (data or {}).get("slots") or {}
    for f in sorted(z):
        if f <= fach:
            continue
        key = f"{rack}-{f}"
        state = _compact_state(data, rack, f, taken)
        other = stored_height((slots.get(key) or {}).get("object_height_mm"))
        if state not in _TAKEN and other == 0:
            continue
        if other is None or (state == "stored" and not other):
            return "below_unknown", key
        if round(z[f] + PLATE_MM + other - _gripper_floor(z[fach], room["release"], values[0]), 3) > 0:
            return "below", key
    return None


def store_blocker(data: dict, rack: int, fach: int, height_mm, taken=None, real_mm=None) -> tuple | None:
    """Darf der Arm einen Druck dieser Höhe in dieses Fach legen? EINE Prüfung für die Fachwahl
    und die Tore vor Auswerfen und Einlagern: Was die Wahl nimmt, lehnt kein Tor ab. `data` ist
    die Sicht des Regals. `real_mm`: die Höhe ohne Zuschlag (real_height), fehlt sie, gilt height_mm.
    → None, ("blocked", Fach-ID) oder ein Grund aus compact_room_problem / compact_top_problem."""
    if is_compact(data):
        blocked = compact_store_blocked(data, rack, fach, height_mm) if height_mm else None
        if blocked:
            return "blocked", blocked
        problem = compact_room_problem(data, rack, fach, height_mm, taken)
        if problem:
            return problem
        below = _reaches_into(data, rack, fach)
        return ("blocked", below) if below else compact_top_problem(data, rack, fach, real_mm or height_mm)
    if not height_mm:
        return None
    slots, slot_h = data.get("slots") or {}, float(data.get("slot_height_mm", 50))
    tol, mag = tolerance_of(data), magazine_slot_of(data)
    needed = slots_needed(height_mm, slot_h, tol)
    for f in range(fach + 1, fach + needed):
        if slot_has_plate(rack, f, slots, mag):
            return "blocked", f"{rack}-{f}"
    over = slot_has_plate(rack, fach + needed, slots, mag)
    if over and not fits_below(height_mm, needed, True, slot_h, tol, stacked_pct_of(data)):
        return "blocked", f"{rack}-{fach + needed}"
    return None


def _reaches_into(data: dict, rack: int, fach: int) -> str | None:
    """Ragt ein Druck von weiter unten in dieses Fach (unbekannte Höhe: ja), oder in den Weg, den
    der Magnet beim Lösen nach unten nimmt? → dessen Fach-ID oder None. compact_store_blocked sieht
    nur die direkten Nachbarn."""
    room, z = data.get("_room") or {}, _rest(data, rack)
    slots = data.get("slots") or {}
    for f in range(fach + 1, slots_of(data, rack) + 1):       # nur dieses Regal: läuft je Kandidat
        key = f"{rack}-{f}"
        entry = slots.get(key)
        if not isinstance(entry, dict):
            continue
        height = stored_height(entry.get("object_height_mm"))
        if not height:
            # Belegt ohne Höhe, auch „locked“: Wie weit es reicht, weiß niemand.
            if height is None or _compact_state(data, rack, f, None) == "stored":
                return key
        elif f - compact_span(height, data) < fach \
                or (fach in z and f in z and "release" in room
                    and round(z[f] + PLATE_MM + height - (z[fach] - room["release"]), 3) > 0):
            return key
    return None


def _plate_keeper(data: dict, real_mm=None):
    """Für die Wahl zusätzlich zum Tor: Die leeren Platten, an die der Arm jetzt kommt, müssen
    sich danach weiter holen lassen. Nur mit beiden gemessenen Maßen; das Tor fragt das nicht, sonst
    hielte die Farm mit dem Druck am Greifer an. → (Sicht, Regal, Höhe, belegt) → prüft(Fach)."""
    before = []

    def keeper(view: dict, rack: int, height_mm, taken):
        def fits(fach: int) -> bool:
            if store_blocker(view, rack, fach, height_mm, taken, real_mm):
                return False
            if not compact_gap_values(view):
                return True
            if not before:
                before.append(set(compact_pickable(data)))
            # Ein Druck stört nur Platten, die über ihm liegen.
            if not any(r == rack and s < fach for r, s in before[0]):
                return True
            key, slots = f"{rack}-{fach}", data.get("slots") or {}
            after = {**data, "slots": {**slots, key: {**(slots.get(key) or {}), "status": "done",
                                                      "object_height_mm": height_mm}}}
            return before[0] <= set(compact_pickable(after))
        return fits
    return keeper


def _gripper_floor(z_fach: float, travel: float, gripper: float) -> float:
    """Tiefster Punkt des Greifers, wenn die Magnetfläche `travel` mm unter Fachhöhe ist. Was
    darunter liegt, muss unter diesem Maß bleiben."""
    return z_fach - travel - gripper - GRIPPER_AIR_MM


def compact_grip_problem(data: dict, rack: int, fach: int, removable=None) -> str | None:
    """Passt der Greifer unter die leere Platte in diesem Fach? Millimeter mit den zwei gemessenen
    Maßen; ohne sie None (dann gilt nur die Regel „ein Fach frei“). `data` ist die Sicht des Regals.
    `removable`: leere Platten darunter, die vorher geholt werden; None = alle.
    → Fach-ID des Hindernisses, "top" (die angehobene Platte stieße oben an) oder None."""
    values, z = compact_gap_values(data), _rest(data, rack)
    if not values or fach not in z:
        return None
    if 1 in z and round(z[fach] + data["_room"]["grab"] + PLATE_MM - (z[1] + values[1]), 3) > 0:
        return "top"
    floor = _gripper_floor(z[fach], data["_room"]["grab_below"], values[0])
    slots = data.get("slots") or {}
    for f in range(fach + 1, max(z) + 1):
        if f not in z:
            continue
        key = f"{rack}-{f}"
        state = _compact_state(data, rack, f, None)
        if state == "empty":
            if removable is None or (rack, f) in removable:
                continue
            other = 0.0
        else:
            other = stored_height((slots.get(key) or {}).get("object_height_mm"))
            if state != "stored" and other == 0:
                continue
            if not other:           # unbekannt ist nicht flach
                return key
        if round(z[f] + PLATE_MM + other - floor, 3) > 0:
            return key
    return None


def _gap_slots(data: dict, rack: int, height_mm, taken, keeper=None, real_mm=None):
    """Fächer zwischen und über dem, was liegt, in die der Druck passt, von oben nach unten. Nur
    mit beiden Maßen und bekannter Höhe. Leere Platten müssen sich danach weiter holen lassen."""
    whole, data = data, rack_cfg(data, rack)
    values, z = compact_gap_values(data), _rest(data, rack)
    h = stored_height(height_mm)
    if not values or not h:
        return
    room = data["_room"]
    fits = (keeper or _plate_keeper(whole, real_mm))(data, rack, h, taken)
    plates = [f for f in z if _compact_state(data, rack, f, taken) == "empty"]
    for fach in sorted(z):
        if _compact_state(data, rack, fach, taken) != "free":
            continue
        if fach + 1 in z and _compact_state(data, rack, fach + 1, taken) in _TAKEN:
            continue
        # Platte darüber: Der Greifer fährt unter ihr hinein, dort darf der Druck nicht stehen.
        # Platte darunter: Sie wird beim Holen angehoben und muss unter dem Druck Platz haben.
        if any(z[fach] + PLATE_MM + h > _gripper_floor(z[p], room["grab_below"], values[0])
               if p < fach else z[fach] - z[p] < room["grab"] + PLATE_AND_AIR_MM for p in plates):
            continue
        if fits(fach):
            yield fach


def _compact_target(data: dict, rack: int, height_mm, taken, under: bool = False, fits=None, real_mm=None) -> int | None:
    """Ablagefach (Fachnummer, 1 = oben) in EINEM Regal oder None. Gerechnet wird
    mit der Höhe s (1 = unten), siehe Abschnittskopf. `under`: nur der Platz unter den leeren
    Platten; danach fragt der Aufrufer erst, wenn kein Regal sonst Platz hat."""
    span = compact_span(height_mm, data, new=True)
    spr = int((data or {}).get("slots_per_rack") or DEFAULT_COMPACT_SLOTS)
    states = {s: _compact_state(data, rack, _fach(s, spr), taken) for s in range(1, spr + 1)}

    def place(s: int) -> int | None:
        """Höhe s oder die nächste darunter, die auch das Tor annimmt → Fachnummer."""
        while True:
            s = _room_at(states, s, span, spr)
            if not s:
                return None
            if fits(_fach(s, spr)) if fits else not store_blocker(data, rack, _fach(s, spr), height_mm, taken, real_mm):
                return _fach(s, spr)
            s -= 1
    stored = [s for s, st in states.items() if st == "stored"]
    # Liegt der unterste Druck selbst schon unter leeren Platten, ist auch das Anhängen „darunter“.
    below_empty = bool(stored) and any(st == "empty" and s > min(stored) for s, st in states.items())
    if below_empty and not (under and stored_height(height_mm)):
        return None
    if below_empty:
        fach = place(min(stored) - span)
        if fach:
            return fach
    if under:
        # Mit einem freien Fach dazwischen: Gegriffen wird immer die unterste, und der Greifer
        # fährt darunter hinein. Nur mit bekannter Höhe.
        used = [t for t, st in states.items() if st in _TAKEN]
        if not stored_height(height_mm) or not used or states[min(used)] != "empty":
            return None
        return place(min(used) - 1 - span)
    if stored:
        s = min(stored) - span                # direkt unter den untersten Druck
    elif compact_top_open(data):
        s = spr                               # oben offen: oberstes Fach; über der Grenze geht place tiefer
    else:
        s = spr - span + 1                    # oben zu: muss in die Fächer passen
    return place(s)


_TAKEN = ("stored", "empty")        # hier liegt etwas; ein gesperrtes Fach ist leer


def _room_at(states: dict, s: int, span: int, spr: int) -> int | None:
    """Passt ein Druck auf die Höhe s? → s oder None. Ist das Fach gesperrt, gilt das nächste
    benutzte darunter: Der Druck braucht darüber dann nur mehr Luft als nötig."""
    while s >= 1 and states.get(s) == "off":
        s -= 1
    if s < 1:
        return None
    # Der eigene Druck braucht s … s+span−1 (soweit es diese Fächer gibt).
    if any(states[t] in _TAKEN for t in range(s, min(spr, s + span - 1) + 1)):
        return None
    # Darunter liegen höchstens noch leere Platten (Drucke liegen bei reinem Anhängen
    # alle darüber). Zwischen Druck und leerer Platte bleibt ein Fach frei: Der Magnet
    # senkt sich beim Ablegen unter die Fachhöhe, und die leere Platte muss sich
    # später noch zum Greifen anheben lassen.
    below = [t for t in range(1, s) if states[t] in _TAKEN]
    if below and s - max(below) < 2:
        return None
    return s


def compact_store_slot(data: dict, height_mm, taken=None, real_mm=None) -> str | None:
    """Ablagefach im Kompakt-Regal: Regal 1 zuerst, von oben nach unten."""
    for under in (False, True):
        for r in rack_numbers(data):
            view = rack_cfg(data, r)
            if is_mixed(data) and not (is_compact(view) and takes_prints(data, r)):
                continue
            s = _compact_target(view, r, height_mm, taken or set(), under, real_mm=real_mm)
            if s:
                return f"{r}-{s}"
    return None


def only_top_limit_blocks(data: dict, rack: int, height_mm, taken) -> bool:
    """Hätte der Druck in diesem Regal Platz, wenn über dem obersten Fach keine Grenze wäre? Nur
    für die Begründung bei „kein Fach frei“. `data` ist die Sicht des Regals."""
    if compact_top_limit(data) is None:
        return False
    free = {**data, "compact_top_limit_mm": None}
    return any(_compact_target(free, rack, height_mm, taken, under) for under in (False, True))


def compact_store_blocked(data: dict, rack: int, fach: int, height_mm) -> str | None:
    """Liegt inzwischen etwas, wo der Arm beim Einlagern Platz braucht? → Fach-ID oder None.
    Reserviert wird bei Druckbeginn. Über dem Druck zählt seine Höhe. Das freie Fach bis zur
    leeren Platte braucht erst deren Griff, und den lässt compact_pickable dann aus; hier hielte
    die Farm sonst mit dem Druck am Greifer an. Darunter: Der Magnet senkt sich beim Lösen."""
    slots = (data or {}).get("slots") or {}
    top = fach - compact_span(height_mm, data, new=True) + 1
    for f in range(fach - 1, max(0, top - 1), -1):
        if slot_has_plate(rack, f, slots):
            return f"{rack}-{f}"
    return f"{rack}-{fach + 1}" if slot_has_plate(rack, fach + 1, slots) else None


def compact_storable(height_mm, data: dict, real_mm=None) -> dict:
    """Passt ein Druck dieser Höhe in ein Kompakt-Regal? Oben offen ohne Grenze: immer (er liegt
    dann im obersten Fach eines leeren Regals) — max_height_mm ist dann None."""
    span = compact_span(height_mm, data, new=True)
    spr = _usable_slots(data)
    measured = _measured_max(data)
    limit = _top_limit_max(data)
    if limit is not None:
        # Zwei Grenzen, zwei Höhen: Die gemessene zählt samt Zuschlag, die eingestellte den Druck.
        ok = round(float(real_mm or height_mm or 0), 3) <= limit and (measured is None or float(height_mm or 0) <= measured)
        return {"ok": ok, "slots_needed": span,
                "max_height_mm": round(limit if measured is None else min(limit, measured), 1)}
    if compact_top_open(data) and measured is None:
        return {"ok": True, "slots_needed": span, "max_height_mm": None}
    max_h = spr * compact_pitch(data) - compact_new_clearance(data)
    if measured is not None:
        max_h = measured if compact_top_open(data) else min(max_h, measured)
    return {"ok": float(height_mm or 0) <= max_h, "slots_needed": span,
            "max_height_mm": round(max_h, 1)}


def _measured_max(data: dict) -> float | None:
    """Höchste Druckhöhe nach der gemessenen freien Höhe über Fach 1, oder None (nicht gemessen):
    der Druck liegt im tiefsten benutzbaren Fach eines sonst leeren Regals."""
    values = compact_gap_values(data)
    if not values:
        return None
    room, best = data["_room"], None
    for r in ([data["_rack"]] if "_rack" in data else rack_numbers(data)):
        z = _rest(data, r)
        usable = [v for f, v in z.items() if round(v - room["release"], 3) >= 0 and not is_off(data.get("slots"), r, f)]
        if 1 in z and usable:
            top = z[1] + values[1] - min(usable) - room["hub"] - PLATE_AND_AIR_MM
            best = top if best is None else max(best, top)
    return None if best is None else max(0.0, best)


def _compact_supply(data: dict, rack: int) -> bool:
    return is_compact(rack_cfg(data, rack)) and holds_empty_plates(data, rack)


def compact_below_taken(data: dict, rack: int, slot: int) -> bool:
    """Ist das Fach darunter belegt? Dann passt der Greifer nicht unter eine leere Platte in diesem
    Fach. Ohne Höhe fehlt ein von Hand belegtes in compact_covered. Ein gesperrtes ist leer."""
    return _compact_state(data, rack, slot + 1, None) == "stored"


def compact_pickable(data: dict) -> list:
    """Leere Platten im Kompakt-Regal, unter die der Arm fahren kann → [(Regal, Fach), …].

    Reicht ein Druck bis ins Fach darunter, geht es nicht: Der Greifer taucht samt seiner eigenen
    Dicke unter die Platte und träfe den Druck. Ist der heraus, zählt sie wieder mit. Auch ein
    von Hand belegtes Fach darunter zählt: Was dort liegt, weiß niemand. Mit den zwei gemessenen
    Maßen zusätzlich in Millimetern (compact_grip_problem), auch weiter unten. Kommt der Arm an die
    unterste eines Stapels nicht heran, bleiben auch die direkt darüber liegen: Gegriffen wird von
    unten, und zwischen zwei Platten führe er sonst dicht über die untere."""
    marks = marked_empty_plates(data)
    if is_mixed(data):
        marks = [m for m in marks if _compact_supply(data, m[0])]
    tight = compact_covered(data, gap=1)
    free = set()
    for r, s in sorted(marks, reverse=True):
        if f"{r}-{s}" in tight or compact_below_taken(data, r, s):
            continue
        if (r, s + 1) in marks and (r, s + 1) not in free:
            continue
        if compact_grip_problem(rack_cfg(data, r), r, s, free):
            continue
        free.add((r, s))
    return [m for m in marks if m in free]


def compact_tight(data: dict) -> list:
    """Leere Platten im Kompakt-Regal, an die der Arm gerade nicht kommt."""
    if not is_mixed(data) and not is_compact(data):
        return []
    free = compact_pickable(data)
    return [m for m in marked_empty_plates(data) if m not in free
            and (not is_mixed(data) or _compact_supply(data, m[0]))]


def compact_plate_source(data: dict) -> tuple | None:
    """Nächste LEERE Platte: unterste (größte Fachnummer) des höchsten Regals, das noch welche
    hat. Unter ihr ist frei, dort fährt der Greifer hinein."""
    return max(compact_pickable(data), default=None)


PLATES_TOP, PLATES_BOTTOM = "top", "bottom"


def compact_plates_start(data: dict) -> str:
    """Wo leere Platten eingelegt werden: von oben ab Fach 1 (Vorgabe) oder von unten ab dem
    letzten Fach. Gilt für alle Kompakt-Regale. Gegriffen wird in beiden Fällen von unten."""
    return PLATES_BOTTOM if (data or {}).get("compact_plates_start") == PLATES_BOTTOM else PLATES_TOP


def compact_fill_order(data: dict) -> list:
    """Wo leere Platten eingelegt werden, in dieser Reihenfolge: letztes Regal, dann das davor
    (bei 23 Fächern und 18 Platten: Regal 3, von oben Fächer 1–18, von unten Fächer 23–6)."""
    def faecher(n):
        return range(n, 0, -1) if compact_plates_start(data) == PLATES_BOTTOM else range(1, n + 1)
    if is_mixed(data):
        return [(r, s) for r in reversed(rack_numbers(data)) if _compact_supply(data, r)
                for s in faecher(slots_of(data, r))]
    spr = int((data or {}).get("slots_per_rack") or DEFAULT_COMPACT_SLOTS)
    return [(r, s) for r in reversed(rack_numbers(data)) for s in faecher(spr)]
