"""Rampas de color del CIM (``CIMColorRamp``) → rampas de QGIS, con todas sus partes.

Nombres de tipos y propiedades según la especificación pública del CIM (github.com/Esri/cim-spec, v3).
"""

from qgis.PyQt.QtGui import QColor
from qgis.core import QgsGradientColorRamp, QgsGradientStop, QgsLimitedRandomColorRamp
from ..i18n import tr

POLAR_STEPS = 8
# Separación entre dos colores que cambian de golpe (partes de una rampa que no empalman).
JUMP = 1e-4
# QGIS reparte las clases entre los colores que tiene la rampa: con pocos, se repetirían.
RANDOM_COLORS = 100


def color_stops(ramp, notes):
    """``[(posición 0-1, QColor)]`` de una rampa CIM, o ``None`` si el tipo no define colores fijos."""
    from .cim import cim_color

    if not ramp:
        return None
    kind = ramp.get("type")
    lab = "LAB" in (str((ramp.get("colorSpace") or {}).get("url")).upper().replace("CIELAB", "LAB"), ramp.get("interpolationSpace"))
    if lab and kind in ("CIMLinearContinuousColorRamp", "CIMPolarContinuousColorRamp"):
        from .color_schemes import _lab_stops

        ends = _ends(ramp, notes, cim_color)
        return _lab_stops(ends[0][1], ends[1][1]) if ends else None
    if kind == "CIMLinearContinuousColorRamp":
        return _ends(ramp, notes, cim_color)
    if kind == "CIMPolarContinuousColorRamp":
        ends = _ends(ramp, notes, cim_color)
        return polar_stops(ends[0][1], ends[1][1], ramp.get("polarDirection")) if ends else None
    if kind == "CIMFixedColorRamp":
        colors = [cim_color(c, notes) for c in ramp.get("colors") or []]
        colors = [c for c in colors if c is not None]
        if not colors:
            return None
        if len(colors) == 1:
            colors = colors * 2
        return [(i / (len(colors) - 1), c) for i, c in enumerate(colors)]
    if kind == "CIMMultipartColorRamp":
        return _multipart(ramp, notes)
    notes.append(tr("rampa {kind} aproximada").format(kind=kind))
    return None


def _ends(ramp, notes, cim_color):
    start, end = cim_color(ramp.get("fromColor"), notes), cim_color(ramp.get("toColor"), notes)
    if start is None or end is None:
        return None
    return [(0.0, start), (1.0, end)]


def polar_stops(start, end, direction):
    """Interpolación por tono (HSV): se muestrea, porque QGIS 3.28 solo interpola en RGB."""
    h1, h2 = start.hsvHueF(), end.hsvHueF()
    h1, h2 = (h2 if h1 < 0 else h1), (h1 if h2 < 0 else h2)  # un gris toma el tono del otro extremo
    if h1 < 0:
        return [(0.0, start), (1.0, end)]
    span = h2 - h1
    if direction == "Counterclockwise":
        span = span % 1.0
    elif direction == "Clockwise":
        span = -((-span) % 1.0)
    elif abs(span) > 0.5:
        span -= 1.0 if span > 0 else -1.0
    stops = []
    for step in range(POLAR_STEPS + 1):
        t = step / POLAR_STEPS
        color = QColor.fromHsvF(
            (h1 + span * t) % 1.0,
            min(1.0, max(0.0, start.hsvSaturationF() + (end.hsvSaturationF() - start.hsvSaturationF()) * t)),
            min(1.0, max(0.0, start.valueF() + (end.valueF() - start.valueF()) * t)),
            min(1.0, max(0.0, start.alphaF() + (end.alphaF() - start.alphaF()) * t)),
        )
        stops.append((t, color))
    return stops


def _multipart(ramp, notes):
    parts = [part for part in (color_stops(p, notes) for p in ramp.get("colorRamps") or []) if part]
    if not parts:
        return None
    weights = [float(w) for w in ramp.get("weights") or []]
    if len(weights) != len(parts) or sum(weights) <= 0:
        weights = [1.0] * len(parts)
    return join_parts(parts, weights)


def join_parts(parts, weights):
    """Une listas de paradas (cada una de 0 a 1) según su peso; donde no empalman, el color cambia de golpe."""
    total, position, stops = sum(weights), 0.0, []
    for part, weight in zip(parts, weights):
        for offset, color in part:
            at = position + offset * weight / total
            if stops and at <= stops[-1][0] + 1e-9:
                if color == stops[-1][1]:
                    continue
                at = stops[-1][0] + JUMP
            stops.append((at, color))
        position += weight / total
    last = stops[-1][0]
    return [(at / last if last else 0.0, color) for at, color in stops]


def gradient_from_stops(stops):
    inner = [QgsGradientStop(at, QColor(color)) for at, color in stops[1:-1]]
    return QgsGradientColorRamp(QColor(stops[0][1]), QColor(stops[-1][1]), False, inner)


def ramp_from_cim(ramp, notes):
    """``QgsGradientColorRamp`` con todas las partes de la rampa CIM, o ``None`` si no define colores."""
    stops = color_stops(ramp, notes)
    return gradient_from_stops(stops) if stops and len(stops) > 1 else None


def random_ramp_from_cim(ramp, notes):
    """``CIMRandomHSVColorRamp`` → rampa aleatoria de QGIS con los mismos límites de tono, saturación y valor."""
    low_h, high_h = float(ramp.get("minH", 0)), float(ramp.get("maxH", 360))
    if low_h > high_h:
        notes.append(tr("rampa aleatoria: el rango de tonos que pasa por el rojo se tomó completo"))
        low_h, high_h = 0.0, 360.0
    if min(float(ramp.get("minAlpha", 100)), float(ramp.get("maxAlpha", 100))) < 100:
        notes.append(tr("rampa aleatoria: sin transparencia"))

    def scaled(key, default):
        return round(float(ramp.get(key, default)) * 255 / 100)

    return QgsLimitedRandomColorRamp(
        RANDOM_COLORS, min(359, round(high_h)), min(359, round(low_h)),
        scaled("maxS", 100), scaled("minS", 0), scaled("maxV", 100), scaled("minV", 0),
    )


def style_ramp(ramp, notes):
    """Rampa de QGIS para un esquema de color guardado en un estilo, o ``None``."""
    if ramp.get("type") == "CIMRandomHSVColorRamp":
        return random_ramp_from_cim(ramp, notes)
    if ramp.get("arrangement") in ("Bivariate", 2):
        notes.append(tr("esquema bivariado: quedó como una rampa con sus colores en fila"))
    return ramp_from_cim(ramp, notes)


def ramp_from_colors(colors):
    """Rampa que pasa exactamente por ``colors`` a intervalos iguales (los colores de clase de ArcGIS)."""
    colors = [QColor(c) for c in colors]
    if len(colors) == 1:
        colors = colors * 2
    return gradient_from_stops([(i / (len(colors) - 1), c) for i, c in enumerate(colors)])
