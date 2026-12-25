"""Flechas de norte con declinación de ArcGIS Pro → símbolo de punto.

Un ``CIMTopoNorthArrow``, ``CIMTopoCompassRose`` o ``CIMAviationNorthArrow`` trae las piezas (líneas, puntas, estrella, letra) y ArcGIS
Pro las acomoda según el lugar del mapa. Aquí se hace lo mismo y sale un ``CIMPointSymbol`` común, que convierte :mod:`cim`.
Las medidas (puntos, desde donde se juntan las líneas) son de las 12 flechas dibujadas por ArcGIS Pro 3.4 en cinco lugares.

Los ángulos van en grados y crecen hacia el este desde el norte verdadero, tanto la declinación como la convergencia.
"""

import math
from datetime import date, datetime, timedelta, timezone

from . import magnetic
from ..i18n import tr

TYPES = ("CIMTopoNorthArrow", "CIMTopoCompassRose", "CIMAviationNorthArrow")
MONTHS = ("ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE")
_MM = 25.4 / 72  # ArcGIS dibuja las flechas TLM, ICM y la rosa con las piezas a esta escala
_LINE = 1.15  # interlineado


class Place:
    """Declinación y convergencia de un lugar en una fecha."""

    def __init__(self, declination, convergence=0.0, day=None, change=None, zone=None):
        self.declination, self.convergence, self.day, self.change, self.zone = declination, convergence, day or date.today(), change, zone

    @classmethod
    def at(cls, point, crs, transform_context=None, day=None):
        """Para un punto del mapa. Si el sistema no es proyectado, la cuadrícula es la de su zona UTM."""
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsPoint, QgsProject

        world = QgsCoordinateReferenceSystem("EPSG:4326")
        where = QgsCoordinateTransform(crs, world, transform_context or QgsProject.instance().transformContext()).transform(point)
        longitude, latitude = where.x(), where.y()
        if not (math.isfinite(longitude) and math.isfinite(latitude)):
            raise ValueError(tr("el centro del mapa no tiene coordenadas geográficas"))
        zone = int((longitude + 180) // 6) % 60 + 1
        code = crs.authid().rpartition(":")[2]
        if crs.authid().startswith("EPSG:") and len(code) == 5 and code[:3] in ("326", "327"):
            zone = int(code[3:])
        elif crs.isGeographic() or not crs.isValid():
            crs = QgsCoordinateReferenceSystem(f"EPSG:{(32600 if latitude >= 0 else 32700) + zone}")
        factors = crs.factors(QgsPoint(longitude, latitude))
        if not factors.isValid():
            raise ValueError(tr("no se pudo calcular la convergencia de {authid}").format(authid=crs.authid()))
        day = day or date.today()
        year = magnetic.decimal_year(day)
        return cls(magnetic.declination(longitude, latitude, year), factors.meridianConvergence(), day,
                   magnetic.annual_change(longitude, latitude, year), zone)

    def in_range(self):
        return magnetic.VALID[0] <= magnetic.decimal_year(self.day) <= magnetic.VALID[1]

    def text(self):
        """Los valores en español, para decir con qué se armó la flecha."""
        return (tr("declinación {declination} {declination2}, convergencia {convergence} {convergence2}, {day}/{month}/{year}").format(declination=_degrees(self.declination), declination2=_side(self.declination, 'E', 'O'), convergence=_degrees(self.convergence), convergence2=_side(self.convergence, 'E', 'O'), day=self.day.day, month=self.day.month, year=self.day.year))


def own_place(data):
    """El lugar que trae guardado la flecha del estilo (el que muestra ArcGIS Pro antes de ponerla en un mapa)."""
    def angle(value):
        value = value or {}
        size = float(value.get("degrees") or 0) + float(value.get("minutes") or 0) / 60 + float(value.get("seconds") or 0) / 3600
        return -size if value.get("direction") == "West" else size

    first, grid = angle(data.get("gMAngle") or data.get("GMAngle")), angle(data.get("gridConvergence"))
    if data.get("type") == "CIMTopoNorthArrow" and data.get("productSpecification") != "USTOPO":
        grid = -grid  # aquí ArcGIS dice hacia dónde queda el norte verdadero visto desde la cuadrícula
        first += grid  # y el ángulo G-M se mide desde la cuadrícula
    start = (data.get("date") or {}).get("start")
    day = (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=start)).date() if start else None
    return Place(first, grid, day)


def symbol(data, place=None):
    """``CIMPointSymbol`` de la flecha para ese lugar (o con los valores que trae guardados)."""
    place = place or own_place(data)
    drawing = _Drawing(data)
    if data["type"] == "CIMAviationNorthArrow":
        _aviation(drawing, data, place)
    elif data["type"] == "CIMTopoCompassRose":
        _rose(drawing, data, place)
    elif data.get("productSpecification") == "USTOPO":
        _us_topo(drawing, data, place)
    else:
        _military(drawing, data, place)
    return drawing.symbol()


# -- Textos -----------------------------------------------------------------------------------

def _side(angle, east="EAST", west="WEST"):
    return east if angle >= 0 else west


def _parts(angle):
    minutes = round(abs(angle) * 60)
    return minutes // 60, minutes % 60


def _degrees(angle):
    whole, minutes = _parts(angle)
    return f"{whole}°{minutes:02d}'"


def _halves(value):
    """``10 ½``: al medio más cercano."""
    twice = math.floor(abs(value) * 2 + 0.5)
    whole, half = divmod(twice, 2)
    return f"{whole} ½" if half and whole else "½" if half else str(whole)


def _mils(angle):
    return abs(angle) * 6400 / 360


# -- Dibujo -----------------------------------------------------------------------------------

def _along(angle, distance, right=0.0):
    """Punto a ``distance`` sobre la línea de ese rumbo y ``right`` a su derecha."""
    a = math.radians(angle)
    return distance * math.sin(a) + right * math.cos(a), distance * math.cos(a) - right * math.sin(a)


def _symbol_of(reference):
    return (reference or {}).get("symbol") or {}


class _Drawing:
    def __init__(self, data):
        self.data, self.graphics, self.points = data, [], []

    def symbol(self):
        if not self.points:
            raise ValueError(tr("la flecha de norte no trae símbolos que dibujar"))
        xs, ys = [p[0] for p in self.points], [p[1] for p in self.points]
        frame = {"xmin": min(xs), "ymin": min(ys), "xmax": max(xs), "ymax": max(ys)}
        return {"type": "CIMPointSymbol", "symbolLayers": [{
            "type": "CIMVectorMarker", "enable": True, "size": frame["ymax"] - frame["ymin"], "frame": frame,
            "markerGraphics": self.graphics, "scaleSymbolsProportionally": True}]}

    def _add(self, geometry, symbol, points):
        self.graphics.append({"type": "CIMMarkerGraphic", "geometry": geometry, "symbol": symbol})
        self.points += points

    def line(self, reference, *segments):
        """Tramos rectos con el trazo de ese símbolo."""
        symbol = _symbol_of(reference)
        layers = [dict(layer, effects=None) for layer in symbol.get("symbolLayers") or [] if layer.get("type") == "CIMSolidStroke"]
        self._add({"paths": [[list(p) for p in segment] for segment in segments]},
                  {"type": "CIMLineSymbol", "symbolLayers": layers}, [p for segment in segments for p in segment])

    def dashed(self, reference, start, end):
        """Guiones del símbolo ajustados al largo, con medio guion en cada punta."""
        symbol = _symbol_of(reference)
        effects = list(symbol.get("effects") or [])
        for layer in symbol.get("symbolLayers") or []:
            effects += layer.get("effects") or []
        template = next((e["dashTemplate"] for e in effects if e.get("dashTemplate")), None)
        length = math.dist(start, end)
        if not template or length < 1e-6:
            return self.line(reference, (start, end)) if length >= 1e-6 else None
        pattern = sum(template[:2])
        count = max(1, round(length / pattern))
        dash = length / count * template[0] / pattern
        marks = [length / count * i for i in range(count + 1)]
        spans = [(max(0.0, m - dash / 2), min(length, m + dash / 2)) for m in marks]
        at = lambda d: (start[0] + (end[0] - start[0]) * d / length, start[1] + (end[1] - start[1]) * d / length)  # noqa: E731
        return self.line(reference, *[(at(a), at(b)) for a, b in spans])

    def dots(self, reference, start, end, spacing=2.8):
        """Puntos repartidos entre dos líneas (USTOPO)."""
        marker = next((x for x in _symbol_of(reference).get("symbolLayers") or [] if x.get("type") == "CIMVectorMarker"), None)
        length = math.dist(start, end)
        if marker is None:
            return self.dashed(reference, start, end)
        count = max(1, round(length / spacing))
        for i in range(count):
            t = (i + 0.5) / count
            self.marker({"symbolLayers": [marker]}, (start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t), 0, 1)
        return None

    def marker(self, reference, at, bearing, scale, hold=(0, 0)):
        """Copia los gráficos de un marcador en ``at``, girados. ``hold``: qué parte del marco (de -0.5 a 0.5) cae ahí."""
        symbol = reference if "symbolLayers" in (reference or {}) else _symbol_of(reference)
        for layer in reversed(symbol.get("symbolLayers") or []):
            if layer.get("type") != "CIMVectorMarker" or not layer.get("enable", True):
                continue
            frame = layer["frame"]
            width, height = frame["xmax"] - frame["xmin"], frame["ymax"] - frame["ymin"]
            factor = float(layer.get("size") or 10) / height * scale
            held = ((frame["xmax"] + frame["xmin"]) / 2 + hold[0] * width, (frame["ymax"] + frame["ymin"]) / 2 + hold[1] * height)
            a = math.radians(bearing)

            def move(p):
                x, y = (p[0] - held[0]) * factor, (p[1] - held[1]) * factor
                return [at[0] + x * math.cos(a) + y * math.sin(a), at[1] - x * math.sin(a) + y * math.cos(a)]

            for graphic in layer.get("markerGraphics") or []:
                geometry, points = {}, []
                for key in ("rings", "paths", "curveRings", "curvePaths"):
                    if key not in (graphic.get("geometry") or {}):
                        continue
                    geometry[key] = [[_move_element(e, move, factor, points) for e in ring] for ring in graphic["geometry"][key]]
                if geometry:
                    self._add(geometry, graphic.get("symbol"), points)

    def text(self, reference, text, at, scale=1.0, bearing=0.0, align="Center"):
        """Texto con su línea base en ``at``; ``bearing``: rumbo hacia donde apunta la parte de arriba de las letras."""
        size = float(_symbol_of(reference).get("height") or 6) * scale
        symbol = dict(_symbol_of(reference), height=size, angle=-bearing, horizontalAlignment=align, verticalAlignment="Baseline")
        self.graphics.append({"type": "CIMMarkerGraphic", "geometry": {"x": at[0], "y": at[1]}, "symbol": symbol, "textString": text})
        width = self.width(reference, text, scale)
        left = {"Left": 0.0, "Right": -width}.get(align, -width / 2)
        for x in (left, left + width):
            for y in (0.0, size * 0.75):
                a = math.radians(bearing)
                self.points.append((at[0] + x * math.cos(a) + y * math.sin(a), at[1] - x * math.sin(a) + y * math.cos(a)))

    def width(self, reference, text, scale=1.0):
        from qgis.PyQt.QtGui import QFontMetricsF

        from .cim import _cim_font

        symbol = _symbol_of(reference)
        font = _cim_font(symbol.get("fontFamilyName") or "Arial", symbol.get("fontStyleName"))
        font.setPixelSize(200)
        return QFontMetricsF(font).horizontalAdvance(text) / 200 * float(symbol.get("height") or 6) * scale

    def block(self, reference, lines, center, top, scale, spacing=None):
        """Renglones centrados; ``top`` es la línea base del primero."""
        spacing = spacing or float(_symbol_of(reference).get("height") or 6) * scale * _LINE
        for i, line in enumerate(lines):
            self.text(reference, line, (center, top - i * spacing), scale)

    def fill(self, symbol, points):
        self._add({"rings": [[list(p) for p in points] + [list(points[0])]]}, symbol, list(points))


def _move_element(element, move, factor, points):
    """Un vértice o un tramo curvo de la geometría CIM, movido."""
    if isinstance(element, list):
        points.append(move(element))
        return points[-1]
    key, values = next(iter(element.items()))
    moved = [move(v) if isinstance(v, list) else v for v in values]
    if key == "a" and len(moved) > 5:
        moved[5] = moved[5] * factor
    points.append(moved[0])
    return {key: moved}


def _polygon(color):
    return {"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMSolidFill", "enable": True, "color": color}]}


def _magnetic_marker(data, angle):
    if abs(angle) < 1e-6:
        return data.get("magneticNorthZeroSymbol"), (0, 0.5)
    # La media punta se apoya con su lado recto sobre la línea.
    return (data.get("magneticNorthPositiveSymbol"), (-0.172, 0.49)) if angle > 0 else (data.get("magneticNorthNegativeSymbol"), (0.172, 0.49))


# -- Flechas topográficas militares (TLM e ICM) -----------------------------------------------------

def _military(draw, data, place):
    big = data.get("largeSize", True)
    grid, magnetic_angle = place.convergence, place.declination
    angle = magnetic_angle - grid
    side = 1 if angle >= 0 else -1  # los textos del ángulo G-M van del lado del norte magnético
    apart = abs(grid) > 1e-6 and (grid > 0) != (angle >= 0)  # el norte verdadero queda entre los otros dos
    text, line = data.get("textSymbol"), data.get("lineSymbol")
    size = (6 if big else 5) * _MM  # sin importar la altura que diga el símbolo de texto
    scale = size / float(_symbol_of(text).get("height") or 6)
    turned = abs(grid) > 1e-6
    lengths = (121.02, 95.02, 37.26) if big else (40.03, 40.02, 38.61)
    draw.line(line, ((0, 0), _along(grid, lengths[0])))
    if big:
        draw.line(line, (_along(grid, 124.27), _along(grid, 126.02)))
    draw.line(line, ((0, 0), _along(magnetic_angle, lengths[1])))
    star = 92.27 if big and apart else lengths[2]
    draw.line(line, ((0, star - lengths[2] if big else 0), (0, star)))
    radius = 47.51 if big else 32.77
    draw.dashed(data.get("declinationArcSymbol"), _along(grid, radius), _along(magnetic_angle, radius))
    if turned:
        radius_grid = (75.01 if apart else 20.0) if big else 20.0
        draw.dashed(data.get("declinationArcSymbol"), _along(grid, radius_grid), _along(0, radius_grid))
    pointer, hold = _magnetic_marker(data, angle)
    draw.marker(pointer, _along(magnetic_angle, lengths[1]), magnetic_angle, _MM, hold)
    draw.marker(data.get("trueNorthMarkerSymbol"), (0, star), 0, _MM)
    # GN sobre la línea, que se tapa con blanco.
    label = (98.2 if big else 43.0) - (2.0 if turned else 0)
    half, tall = draw.width(text, "GN", scale) / 2 + 0.05, (1.05 if big else 0.87)
    draw.fill(_polygon({"type": "CIMRGBColor", "values": [255, 255, 255, 100]}),
              [_along(grid, label + b, a) for a, b in ((-half, tall), (half, tall), (half, -tall), (-half, -tall))])
    draw.text(text, "GN", _along(grid, label - (0.73 if big else 0.62)), scale, grid)
    if not big:
        draw.text(text, f"ZONE {place.zone or ''}".strip(), (-0.55 if turned else 0, 44.9), scale)
    # Datos.
    row, center = size * _LINE, _along(magnetic_angle, radius)[0] + side * (14.8 if big else 12.6) - (1.2 if grid < 0 else 0)
    rounded = _halves(angle) + "°" if data.get("roundGMAngle", True) else _degrees(angle)
    mils = f"{round(_mils(angle) / 10) * 10}" if data.get("roundMils", True) else str(round(_mils(angle)))
    draw.block(text, [str(place.day.year), "G-M ANGLE", f"{rounded} ({mils} MILS)" + (f"  {_side(angle)}" if angle else "")],
               center, _along(magnetic_angle, radius)[1] + (1.7 if big else 1.42), scale)
    other = 76.7 if big and apart else 21.71 if big else 21.43
    beside = -side * (16.35 if big else 14.35)
    direction = f"  {_side(-grid)}" if _parts(grid) != (0, 0) else ""
    draw.block(text, ["GRID CONVERGENCE", f"{_degrees(grid)} ({_halves(_mils(grid))} MILS){direction}", "FOR CENTER OF SHEET"],
               beside + (_along(grid, 75)[0] if big and apart else 0), other, scale)
    if big:
        near = 71.5 if not apart else 93.5  # GRID NORTH: por fuera de su línea, con las letras hacia ella
        draw.text(text, "GRID NORTH", _along(grid, near, -side * 0.75), scale, grid - side * 90)
        draw.text(text, "MAGNETIC NORTH", _along(magnetic_angle, 71.6 if not apart else 93.6, side * 2.2), scale, magnetic_angle - side * 90)
        true_side = side if apart else -side
        draw.text(text, "TRUE NORTH", _along(0, 75.0 if apart else 19.8, true_side * 2.25), scale, -true_side * 90)
    if data.get("directionalNotes", True):
        verbs = ("ADD", "SUBTRACT") if side > 0 else ("SUBTRACT", "ADD")
        tops = (19.35, 7.55) if big else (16.57, 6.30)
        for top, lines, verb in zip(tops, (["TO CONVERT A", "MAGNETIC AZIMUTH", "TO A GRID AZIMUTH"], ["TO CONVERT A", "GRID AZIMUTH TO A", "MAGNETIC AZIMUTH"]), verbs):
            draw.block(text, lines + [f"{verb} G-M ANGLE"], center, top, scale)
            left, base = center - draw.width(text, f"{verb} G-M ANGLE", scale) / 2, top - 3 * row - 0.25
            right = left + draw.width(text, verb, scale)
            draw.fill(_symbol_of(text).get("symbol"), [(left, base), (right, base), (right, base - 0.15), (left, base - 0.15)])


# -- Topográfica de Estados Unidos (USTOPO) ---------------------------------------------------------

def _us_topo(draw, data, place):
    grid, angle = place.convergence, place.declination
    side = 1 if angle >= 0 else -1
    text, line = data.get("textSymbol"), data.get("lineSymbol")
    draw.line(line, ((0, 0), _along(grid, 45.37)))
    draw.line(line, ((0, 0), _along(angle, 63.36)))
    draw.line(line, ((0, 0), (0, 72)))
    arc = data.get("declinationArcSymbol")
    draw.dots(arc, (0, 63.36), _along(angle, 63.36))
    draw.dots(arc, (0, 45.37), _along(grid, 45.37))
    pointer, hold = _magnetic_marker(data, angle)
    draw.marker(pointer, _along(angle, 63.36), angle, 5 / 3, hold)
    draw.marker(data.get("trueNorthMarkerSymbol"), (0, 74.16), 0, 1)
    draw.text(text, "GN", _along(grid, 49.6), 1, grid)
    draw.text(text, "MN", _along(angle, 66.07), 1, angle)

    def leader(way, start, height, value):
        draw.line(line, ((start, height), (start + way * 36, height)))
        whole, minutes = _parts(value)
        draw.text(text, f"{whole}°{minutes}´", (start + way * 18, height + 1.44))
        draw.text(text, f"{round(_mils(value))} MILS", (start + way * 18, height - 5.43))

    leader(side, _along(angle, 43.2 / math.cos(math.radians(angle)))[0] + side * 4.5, 43.2, angle)
    if side < 0 < grid:
        leader(1, 5.4, 28.8, grid)
    else:  # del lado izquierdo, librando la línea que esté ahí
        leader(-1, min(0, _along(grid, 28.8)[0]) - 5.4 if side > 0 else _along(angle, 28.8)[0] - 4.6, 28.8, grid)
    draw.block(text, [f"UTM GRID AND {place.day.year} MAGNETIC NORTH", "DECLINATION AT CENTER OF SHEET"], 0, -5.83, 1, 6.9)


# -- Rosa de los vientos ----------------------------------------------------------------------------

def _rose(draw, data, place):
    """El norte magnético va hacia arriba; el cuadrante y la estrella giran lo que diga la declinación."""
    true = -place.declination
    text, line = data.get("textSymbol"), data.get("lineSymbol")
    draw.line(line, ((0, 0), (0, 36.1)))
    draw.line(line, ((0, 0), _along(true, 37.49)))
    draw.line(line, (_along(true + 180, 19.05), (0, 0)), (_along(true - 90, 19.05), _along(true + 90, 19.05)))
    division, half = int(data.get("divisions") or 10), int(data.get("subdivisions") or 5)
    for key, step, inner in (("divisionMarkSymbol", division, 29.75), ("subdivisionMarkSymbol", half, 30.75)):
        marks = [d for d in range(0, 360, max(1, step)) if step == division or d % division]
        if marks:
            draw.line(data.get(key) or line, *[(_along(true + d, inner), _along(true + d, 31.75)) for d in marks])
    size = float(_symbol_of(text).get("height") or 6) * _MM
    for degrees in range(0, 360, max(1, int(data.get("degreeLabelFrequency") or 30))):
        x, y = _along(true + degrees, 26.3)
        draw.text(text, str(degrees), (x, y - size * 0.36 + 0.9 * abs(math.sin(math.radians(true + degrees)))), _MM)
    pointer = data.get("magneticNorthPositiveSymbol")
    draw.marker(pointer, (0, 36.27), 0, _MM, (-0.172, 0.5))
    draw.marker(data.get("trueNorthMarkerSymbol"), _along(true, 37.49), true, _MM)
    bold = {"symbol": dict(_symbol_of(text), fontStyleName="Bold")}
    draw.text(bold, f"VAR {round(abs(place.declination))}° {_side(place.declination, 'E', 'W')}", (31.75, 32.34), _MM * 4 / 3)


# -- Aviación -----------------------------------------------------------------------------------

def _aviation(draw, data, place):
    """El norte de la cuadrícula es la vertical de la página, así que el verdadero se inclina lo que diga la convergencia."""
    true = -place.convergence
    magnetic_angle = true + place.declination
    grid_text = data.get("rateOfChangeTextSymbol")
    ends = [0.0]
    for key, angle, side in (("trueNorthArrow", true, 0), ("magneticNorthArrow", magnetic_angle, place.declination), ("gridNorthArrow", 0.0, place.convergence)):
        arrow = data.get(key) or {}
        if not arrow.get("enableArrow"):
            continue
        length = float(arrow.get("arrowLength") or 72)
        end = _along(angle, length)
        ends.append(end[0])
        draw.line(arrow.get("lineSymbol"), ((0, 0), end))
        pointer = arrow.get("positivePointSymbol" if side > 0 else "negativePointSymbol") if side else None
        if pointer:
            draw.marker(pointer, end, angle, 1, (-0.172 if side > 0 else 0.172, 0.49))
        else:
            draw.marker(arrow.get("defaultPointSymbol"), _along(angle, length + 0.9), angle, 1, (0, 0.5))
        if arrow.get("enableLineIndicator"):
            draw.text(arrow.get("lineIndicatorTextSymbol"), str(arrow.get("lineIndicatorText") or ""),
                      _along(angle, length + (2.75 if key == "trueNorthArrow" else 1.4)), 1, angle)
    variation = data.get("variation") or {}
    text = variation.get("variationTextSymbol") or grid_text
    shown = f"{variation.get('magneticVariationIdentifier') or 'MV'} {abs(place.declination):.2f}° {_side(place.declination, 'E', 'W')}"
    if variation.get("alignVariationToLine"):
        way = -1 if variation.get("variationTextOnLeft") else 1
        on_true = (place.declination >= 0) == (way < 0)  # se escribe junto a la línea que queda de ese lado
        draw.text(text, shown, _along(true if on_true else magnetic_angle, 35.5 if on_true else 31, way * 6.47), 1, (true if on_true else magnetic_angle) - way * 90)
    elif variation:
        way = -1 if variation.get("variationTextOnLeft") else 1
        edge = max(ends) if way > 0 else min(ends)
        draw.text(text, shown, (edge + way * 5, 33.3), 1, 0, "Left" if way > 0 else "Right")
    top, lines = -8.47 + 1.75 * place.convergence, []
    if data.get("displayVariationDate"):
        lines.append(f"{MONTHS[place.day.month - 1]} {place.day.year}")
    if data.get("displayRateOfChange"):
        lines += [part for part in str(data.get("rateOfChangeText") or "").replace("\\n", "\n").split("\n") if part]
        change = place.change or 0.0
        lines.append(f"{abs(change):.2f}° {_side(change, 'E', 'W')}")
    draw.block(grid_text, lines, 0, top, 1, 7.98)
