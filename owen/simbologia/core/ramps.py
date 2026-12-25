"""Rampas de color convertidas en expresiones de QGIS.

Por qué una expresión y no ``QgsColorRampTransformer``: con el transformador, la leyenda
(que se dibuja sin entidad) recibe el "color nulo" y todos los íconos salen grises. Con una
expresión que devuelve NULL cuando no hay valor, QGIS conserva el color fijo del símbolo,
así la leyenda muestra los colores correctos y el mapa se pinta con la rampa continua.
"""

from qgis.PyQt.QtGui import QColor

from .expressions import quote_string
from ..i18n import tr

SAMPLES = 10


def ramp_stops(ramp):
    """Paradas ``[(posición 0-1, QColor)]`` de una rampa de QGIS."""
    if ramp is None:
        raise ValueError(tr("Elige un esquema de color."))
    if ramp.type() in ("randomcolors", "random"):
        raise ValueError(tr("Elige una rampa continua: los colores aleatorios no sirven para una escala."))
    color1 = getattr(ramp, "color1", None)
    stops_method = getattr(ramp, "stops", None)
    if callable(color1) and callable(stops_method):
        stops = [(0.0, QColor(ramp.color1()))]
        stops += [(float(stop.offset), QColor(stop.color)) for stop in ramp.stops()]
        stops.append((1.0, QColor(ramp.color2())))
        if getattr(ramp, "isDiscrete", lambda: False)():
            return _discrete(stops)
        return _dedupe(stops)
    count = SAMPLES
    return [(i / count, QColor(ramp.color(i / count))) for i in range(count + 1)]


def _dedupe(stops):
    result = []
    for position, color in sorted(stops, key=lambda item: item[0]):
        if result and abs(result[-1][0] - position) < 1e-9:
            result[-1] = (position, color)
        else:
            result.append((position, color))
    return result


def _discrete(stops):
    # En una rampa discreta el color cambia de golpe: se simula con dos paradas casi juntas.
    result = []
    previous = None
    for position, color in sorted(stops, key=lambda item: item[0]):
        if previous is not None and position > 0:
            result.append((max(0.0, position - 1e-6), previous))
        result.append((position, color))
        previous = color
    return _dedupe(result)


def color_literal(color):
    color = QColor(color)
    return quote_string(f"{color.red()},{color.green()},{color.blue()},{color.alpha()}")


def ramp_expression(value_expression, minimum, maximum, ramp):
    """Expresión que devuelve el color de la rampa para ``value_expression``.

    Valores fuera de ``[minimum, maximum]`` toman el color del extremo; los nulos dan NULL.
    """
    stops = ramp_stops(ramp)
    span = float(maximum) - float(minimum)
    if span == 0:
        position = "0"
    else:
        position = f"clamp(0, (({value_expression}) - ({float(minimum)!r})) / ({span!r}), 1)"
    parts = ["CASE WHEN @t IS NULL THEN NULL"]
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        width = p1 - p0
        ratio = "0" if width <= 0 else f"(@t - {p0!r}) / {width!r}"
        parts.append(f"WHEN @t <= {p1!r} THEN color_mix_rgb({color_literal(c0)}, {color_literal(c1)}, {ratio})")
    parts.append(f"ELSE {color_literal(stops[-1][1])} END")
    return f"with_variable('t', {position}, " + " ".join(parts) + ")"


def ramp_color_at(ramp, ratio):
    """Color de la rampa en ``ratio`` (0-1), usando las mismas paradas que la expresión."""
    stops = ramp_stops(ramp)
    ratio = max(0.0, min(1.0, ratio))
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if ratio <= p1:
            t = 0.0 if p1 <= p0 else (ratio - p0) / (p1 - p0)
            return QColor(
                round(c0.red() + (c1.red() - c0.red()) * t),
                round(c0.green() + (c1.green() - c0.green()) * t),
                round(c0.blue() + (c1.blue() - c0.blue()) * t),
                round(c0.alpha() + (c1.alpha() - c0.alpha()) * t),
            )
    return QColor(stops[-1][1])


def ramp_to_config(ramp):
    """Serializa una rampa para guardarla en la configuración de la capa."""
    from qgis.core import QgsSymbolLayerUtils

    if ramp is None:
        return None
    return {"type": ramp.type(), "properties": dict(QgsSymbolLayerUtils.colorRampToVariant("", ramp) or {})}


def ramp_from_config(data):
    from qgis.core import QgsSymbolLayerUtils

    if not data:
        return None
    try:
        return QgsSymbolLayerUtils.loadColorRamp(data.get("properties"))
    except Exception:  # noqa: BLE001 - una rampa guardada dañada no debe impedir abrir el panel
        return None
