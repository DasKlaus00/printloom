"""Attrappen für autofarm._measure_job (Höhe aus der Druckdatei)."""


def masse(height_fn):
    """Aus einer Attrappe, die (Höhe mit Zuschlag, Schichthöhe) liefert."""
    async def measure(job):
        h, lh = await height_fn(job)
        return {"object_height_mm": h, "layerHeightMm": lh, "print_height_mm": h, "height_exact": False} if h else {}
    return measure


async def nichts_messbar(job):
    """Datei nicht lesbar: Es bleibt bei der Höhe, die im Job steht."""
    return {}
