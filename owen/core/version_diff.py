"""Diferencias por clave entre dos cortes completos de un inventario local."""
import math
from typing import NamedTuple

from ..tools.registry import ToolError

MAX_ROWS = 5000
MAX_BYTES = 16 * 1024 * 1024
LIMIT = "Acota cada versión a 5 000 filas y 16 MiB de valores y geometrías."
BAD_KEY = "Usa claves únicas de texto o enteras, sin nulos ni espacios en los extremos."
BAD_VALUE = "Elige un atributo de texto, fecha, número finito o valor lógico."


class Row(NamedTuple):
    value: object
    wkb: bytes


class Change(NamedTuple):
    key: object
    status: str
    old: object
    new: object
    wkb: bytes


def index(rows):
    items = {}
    size = 0
    for key, value, wkb in rows:
        if (type(key) not in (int, str) or not str(key).strip() or str(key) != str(key).strip()
                or key in items):
            raise ToolError(BAD_KEY)
        if value is not None and (type(value) not in (str, int, float, bool)
                                  or isinstance(value, float) and not math.isfinite(value)):
            raise ToolError(BAD_VALUE)
        size += len(str(key).encode("utf8")) + len(str(value).encode("utf8")) + len(wkb)
        if len(items) >= MAX_ROWS or size > MAX_BYTES:
            raise ToolError(LIMIT)
        items[key] = Row(value, wkb)
    return items


def compare(before, after):
    """Una fila por clave distinta. Las bajas conservan la geometría anterior."""
    changes = []
    for key in sorted(before.keys() | after.keys(), key=str):
        a, b = before.get(key), after.get(key)
        if a == b:
            continue
        if a is None:
            status = "alta"
        elif b is None:
            status = "baja"
        elif a.wkb == b.wkb:
            status = "atributo"
        elif a.value == b.value:
            status = "geometria"
        else:
            status = "ambos"
        changes.append(Change(key, status, a.value if a else None, b.value if b else None, (b or a).wkb))
    return changes


def summary(changes, total_before, spatial):
    """Sólo agregados para el chat. Las filas quedan en la vista local."""
    counts = {key: 0 for key in ("alta", "baja", "atributo", "geometria", "ambos")}
    for row in changes:
        counts[row.status] += 1
    counts["iguales"] = total_before - len(changes) + counts["alta"]
    text = ("Altas %d · Bajas %d · Sólo atributo %d · Sólo geometría %d · Ambos %d · Sin cambios %d"
            % tuple(counts.values()))
    text += "\n" + ("Se compararon el campo elegido y la geometría exacta." if spatial else
                    "Tablas sin geometría. Se comparó el campo elegido.")
    if spatial:
        missing = sum(not r.wkb for r in changes)
        if missing:
            text += "\nCambios sin geometría visible · %d" % missing
    return {"message": text, "counts": counts}
