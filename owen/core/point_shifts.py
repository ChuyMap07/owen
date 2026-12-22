"""Medidas XY en coordenadas proyectadas en metros. Independiente de QGIS."""
import math
from typing import NamedTuple

LIMIT = 5000
BAD_KEY = "Usa claves únicas de texto o enteras, sin nulos ni espacios en los extremos."
BAD_XY = "Hay coordenadas no válidas. Comprueba los puntos de origen."
BAD_LIMIT = "El umbral debe ser un número finito de metros mayor o igual a cero."
TOO_MANY = "Usa como máximo 5 000 puntos por capa y claves de hasta 255 caracteres."


class Shift(NamedTuple):
    key: object
    start: tuple
    end: tuple
    distance: float
    east: float
    north: float
    azimuth: float


def positions(rows):
    data = {}
    for key, xy in rows:
        if len(data) >= LIMIT or len(str(key)) > 255:
            raise ValueError(TOO_MANY)
        if (type(key) not in (str, int) or not str(key).strip() or str(key).strip() != str(key)
                or key in data):
            raise ValueError(BAD_KEY)
        if xy is not None and (len(xy) != 2 or not all(math.isfinite(v) for v in xy)):
            raise ValueError(BAD_XY)
        data[key] = xy
    return data


def measure(before, after, threshold_m):
    """Sólo parejas con dos posiciones y distancia estrictamente mayor que el umbral."""
    if type(threshold_m) not in (int, float) or not math.isfinite(threshold_m) or threshold_m < 0:
        raise ValueError(BAD_LIMIT)
    old, new = positions(before), positions(after)
    shared = old.keys() & new.keys()
    missing = 0
    shifts = []
    for key in shared:
        start, end = old[key], new[key]
        if start is None or end is None:
            missing += 1
            continue
        dx, dy = end[0]-start[0], end[1]-start[1]
        distance = math.hypot(dx, dy)
        if not math.isfinite(distance):
            raise ValueError(BAD_XY)
        if distance > threshold_m:
            angle = math.degrees(math.atan2(dx, dy)) % 360
            shifts.append(Shift(key, start, end, distance, dx, dy, angle))
    shifts.sort(key=lambda row: (-row.distance, str(row.key)))
    stats = dict(measured=len(shared)-missing, moved=len(shifts), missing=missing,
                 added=len(new)-len(shared), removed=len(old)-len(shared))
    return stats, shifts
