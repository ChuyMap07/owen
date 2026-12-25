"""Ángulo principal de un polígono."""

import math

GEOGRAPHIC, ARITHMETIC, GRAPHIC = "geographic", "arithmetic", "graphic"
#: Segmentos que difieren menos que esto se consideran de la misma orientación.
SIMILAR = 5.0


def orientations(geometry):
    for part in geometry.asGeometryCollection():
        for ring in part.asPolygon():
            for start, end in zip(ring, ring[1:]):
                length = start.distance(end)
                if length > 0:
                    yield math.degrees(math.atan2(end.y() - start.y(), end.x() - start.x())) % 180.0, length


def main_direction(geometry):
    """Orientación (0 a 180, desde el este y contra el reloj) del mayor conjunto de segmentos parecidos."""
    segments = list(orientations(geometry))
    if not segments:
        return None
    # Se agrupan por décima de grado para no comparar todos contra todos.
    bins = {}
    for angle, length in segments:
        bins[round(angle * 10) % 1800] = bins.get(round(angle * 10) % 1800, 0.0) + length

    def difference(angle, reference):
        return (angle - reference + 90.0) % 180.0 - 90.0

    def total(reference):
        return sum(length for key, length in bins.items() if abs(difference(key / 10.0, reference)) <= SIMILAR)

    # En un empate (un cuadrado) gana la orientación mayor, como casi siempre en ArcGIS Pro.
    best = max(bins, key=lambda key: (round(total(key / 10.0), 6), round(bins[key], 6), key)) / 10.0
    near = [(difference(angle, best), length) for angle, length in segments
            if abs(difference(angle, best)) <= SIMILAR]
    return (best + sum(d * length for d, length in near) / sum(length for _d, length in near)) % 180.0


def main_angle(geometry, method=GRAPHIC):
    """Ángulo **perpendicular** a la orientación principal, con los intervalos de ArcGIS Pro.

    Aritmético: mayor que 0 y hasta 180. Gráfico: mayor que −90 y hasta 90. Geográfico: desde −90 y menor que 90.
    """
    direction = main_direction(geometry)
    if direction is None:
        return None
    arithmetic = round(180.0 - (90.0 - direction) % 180.0, 6) or 180.0
    return {ARITHMETIC: arithmetic, GRAPHIC: arithmetic - 90.0, GEOGRAPHIC: 90.0 - arithmetic}[method]
