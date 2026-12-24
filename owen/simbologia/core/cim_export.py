"""Símbolos de QGIS → símbolos CIM de ArcGIS Pro (JSON). Es el inverso de :mod:`cim`.

Los nombres de tipos y propiedades salen de la especificación pública del CIM (github.com/Esri/cim-spec, v3).

* Todas las medidas se pasan a puntos, que es la unidad de ArcGIS.
* Los marcadores (formas simples, SVG, elipses…) se dibujan como vectores y se guardan como ``CIMVectorMarker``;
  si llevan algo que no es vectorial, como imagen.
* Lo que no se puede exportar se anota en ``notes``: nunca se omite en silencio.
"""

import base64
import math
import os
import re
import xml.etree.ElementTree as ElementTree

from qgis.core import Qgis, QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol, QgsRenderContext, QgsUnitTypes
from qgis.PyQt.QtCore import QBuffer, QByteArray, QIODevice, QPointF, Qt
from qgis.PyQt.QtGui import QColor, QImage, QPainter

from . import halo, line_effects
from ..compat import symbol_of
from ..i18n import tr

PT_PER_PX = 72.0 / 96.0
PX_PER_MM = 96.0 / 25.4
HAIRLINE = 0.75  # QGIS dibuja el grosor 0 con un píxel
PLACEMENT = "CIMMarkerPlacement"


# -- unidades, colores e imágenes ----------------------------------------------------

def points(value, unit, notes):
    """Medida de QGIS en puntos."""
    owner = getattr(Qgis, "RenderUnit", None)  # QGIS 3.30+; antes estaban en QgsUnitTypes
    for name, factor in {"Millimeters": 72 / 25.4, "Points": 1.0, "Pixels": PT_PER_PX, "Inches": 72.0}.items():
        if unit == (getattr(owner, name) if owner is not None else getattr(QgsUnitTypes, "Render" + name)):
            return round(float(value) * factor, 6)
    if value:
        notes.append(tr("medidas en unidades del mapa: quedan con el mismo número, pero en puntos; ajústalas en ArcGIS Pro"))
    return float(value)


def color_to_cim(color, opacity=1.0):
    color = QColor(color)
    return {"type": "CIMRGBColor", "values": [color.red(), color.green(), color.blue(), round(color.alphaF() * opacity * 100, 2)]}


def ramp_to_cim(ramp):
    """Rampa de QGIS → rampa CIM; ``None`` si no es continua (p. ej. colores aleatorios)."""
    from .ramps import ramp_stops

    try:
        stops = ramp_stops(ramp)
    except ValueError:
        return None
    parts = [
        {"type": "CIMLinearContinuousColorRamp", "fromColor": color_to_cim(first), "toColor": color_to_cim(last)}
        for (_, first), (_, last) in zip(stops, stops[1:])
    ]
    if len(parts) == 1:
        return parts[0]
    weights = [round(end - start, 6) for (start, _), (end, _) in zip(stops, stops[1:])]
    return {"type": "CIMMultipartColorRamp", "colorRamps": parts, "weights": weights}


def _png(image):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise ValueError(tr("no se pudo guardar una imagen del símbolo"))
    buffer.close()
    return "data:image/png;base64," + base64.b64encode(bytes(data)).decode("ascii")


def _picture(path, opacity):
    """``(url incrustada, alto/ancho)`` de una imagen de QGIS, o ``None`` si no se puede leer."""
    from .cim import _load_image

    image = _load_image(path)
    if image.isNull():
        return None
    aspect = image.height() / image.width()
    if opacity < 1:
        faded = QImage(image.size(), QImage.Format.Format_ARGB32)
        faded.fill(Qt.GlobalColor.transparent)
        painter = QPainter(faded)
        painter.setOpacity(opacity)
        painter.drawImage(0, 0, image)
        painter.end()
        return _png(faded), aspect
    kind = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg"}.get(os.path.splitext(path)[1].lower())
    if kind and os.path.isfile(path):
        with open(path, "rb") as handle:
            return f"data:image/{kind};base64," + base64.b64encode(handle.read()).decode("ascii"), aspect
    return _png(image), aspect


# -- trazos y rellenos ---------------------------------------------------------------

_CAPS = {Qt.PenCapStyle.FlatCap: "Butt", Qt.PenCapStyle.RoundCap: "Round", Qt.PenCapStyle.SquareCap: "Square"}
_JOINS = {Qt.PenJoinStyle.BevelJoin: "Bevel", Qt.PenJoinStyle.RoundJoin: "Round", Qt.PenJoinStyle.MiterJoin: "Miter"}
#: Patrones de Qt, en múltiplos del grosor.
_PEN_DASHES = {
    Qt.PenStyle.DashLine: [4, 2], Qt.PenStyle.DotLine: [1, 2], Qt.PenStyle.DashDotLine: [4, 2, 1, 2],
    Qt.PenStyle.DashDotDotLine: [4, 2, 1, 2, 1, 2],
}


def _stroke(color, width, opacity, join=None, cap="Butt", dashes=None, offset=0.0, effects=()):
    result = {
        "type": "CIMSolidStroke", "enable": True, "capStyle": cap, "joinStyle": _JOINS.get(join, "Miter"),
        "miterLimit": 10, "width": width, "color": color_to_cim(color, opacity),
    }
    effects = list(effects)
    if dashes:
        effects.append({"type": "CIMGeometricEffectDashes", "dashTemplate": [round(d, 6) for d in dashes],
                        "lineDashEnding": "NoConstraint"})
    if offset:
        effects.append({"type": "CIMGeometricEffectOffset", "offset": -offset, "method": "Mitered", "option": "Fast"})
    if effects:
        result["effects"] = effects
    return result


def _width(value, unit, notes):
    return points(value, unit, notes) or HAIRLINE


def _simple_line(layer, ctx):
    if layer.penStyle() == Qt.PenStyle.NoPen:
        return []
    if ctx.effects and line_effects.makes_polygon(ctx.effects) and ctx.kind == "line":
        # El efecto convierte la línea en un polígono: en ArcGIS se pinta con un relleno.
        return [{"type": "CIMSolidFill", "enable": True, "color": color_to_cim(layer.color(), ctx.opacity), "effects": ctx.effects}]
    width = _width(layer.width(), layer.widthUnit(), ctx.notes)
    if layer.useCustomDashPattern():
        dashes = [points(v, layer.customDashPatternUnit(), ctx.notes) for v in layer.customDashVector()]
    else:
        dashes = [width * v for v in _PEN_DASHES.get(layer.penStyle(), [])]
    if getattr(layer, "trimDistanceStart", lambda: 0)() or getattr(layer, "trimDistanceEnd", lambda: 0)():
        ctx.notes.append(tr("recorte de los extremos de la línea omitido"))
    return [_stroke(layer.color(), width, ctx.opacity, layer.penJoinStyle(), _CAPS.get(layer.penCapStyle(), "Butt"), dashes,
                    points(layer.offset(), layer.offsetUnit(), ctx.notes), ctx.effects if ctx.kind == "line" else ())]


def _simple_fill(layer, ctx):
    result = []
    if layer.strokeStyle() != Qt.PenStyle.NoPen:
        width = _width(layer.strokeWidth(), layer.strokeWidthUnit(), ctx.notes)
        dashes = [width * v for v in _PEN_DASHES.get(layer.strokeStyle(), [])]
        result.append(_stroke(layer.strokeColor(), width, ctx.opacity, layer.penJoinStyle(), "Butt", dashes, effects=ctx.effects))
    style = layer.brushStyle()
    if style == Qt.BrushStyle.NoBrush:
        return result
    hatches = {
        Qt.BrushStyle.HorPattern: [0], Qt.BrushStyle.VerPattern: [90], Qt.BrushStyle.CrossPattern: [0, 90],
        Qt.BrushStyle.BDiagPattern: [45], Qt.BrushStyle.FDiagPattern: [135], Qt.BrushStyle.DiagCrossPattern: [45, 135],
    }
    if style in hatches:
        ctx.notes.append(tr("trama del relleno simple aproximada con líneas cada 6 pt"))
        line = {"type": "CIMLineSymbol", "symbolLayers": [_stroke(layer.fillColor(), HAIRLINE, ctx.opacity)]}
        return result + [ctx.with_effects({"type": "CIMHatchFill", "enable": True, "lineSymbol": line, "rotation": angle, "separation": 6})
                         for angle in hatches[style]]
    if style != Qt.BrushStyle.SolidPattern:
        ctx.notes.append(tr("trama de puntos del relleno simple exportada como relleno sólido"))
    if not layer.offset().isNull():
        ctx.notes.append(tr("desplazamiento del relleno omitido"))
    return result + [ctx.with_effects({"type": "CIMSolidFill", "enable": True, "color": color_to_cim(layer.fillColor(), ctx.opacity)})]


def _line_pattern(layer, ctx):
    from .cim import hatch_normal

    x, y = hatch_normal(layer.lineAngle())
    offset = points(layer.offset(), layer.offsetUnit(), ctx.notes)
    line = symbol_to_cim(layer.subSymbol(), ctx.notes, ctx.opacity)
    return [ctx.with_effects({
        "type": "CIMHatchFill", "enable": True, "lineSymbol": line, "rotation": layer.lineAngle(),
        "separation": points(layer.distance(), layer.distanceUnit(), ctx.notes),
        "offsetX": round(offset * x, 6), "offsetY": round(offset * y, 6),
    })]


def _full_ramp(layer, enum):
    """La rampa completa de un degradado, o la de sus dos colores."""
    from qgis.core import QgsGradientColorRamp

    if layer.gradientColorType() == getattr(enum, "ColorRamp") and layer.colorRamp() is not None:
        cim = ramp_to_cim(layer.colorRamp())
        if cim:
            return cim
    return ramp_to_cim(QgsGradientColorRamp(layer.color(), layer.color2()))


def _faded(ramp, opacity):
    if opacity < 1:
        for part in ramp.get("colorRamps") or [ramp]:
            for key in ("fromColor", "toColor"):
                part[key]["values"][3] = round(part[key]["values"][3] * opacity, 2)
    return ramp


def _gradient_fill(layer, ctx):
    from qgis.core import QgsGradientColorRamp

    name = str(getattr(layer.gradientType(), "name", "")) or {0: "Linear", 1: "Radial"}.get(int(layer.gradientType()), "Conical")
    if name not in ("Linear", "Radial"):
        ctx.notes.append(tr("degradado cónico aproximado a circular"))
    ramp = _full_ramp(layer, Qgis.GradientColorSource)
    if name != "Linear":  # ArcGIS va del borde al centro; QGIS, del centro al borde
        colors = QgsGradientColorRamp(layer.color(), layer.color2())
        if layer.gradientColorType() == Qgis.GradientColorSource.ColorRamp and layer.colorRamp() is not None:
            colors = layer.colorRamp().clone()
        colors.invert()
        ramp = ramp_to_cim(colors) or ramp
    return [ctx.with_effects({
        "type": "CIMGradientFill", "enable": True, "colorRamp": _faded(ramp, ctx.opacity),
        "gradientMethod": "Linear" if name == "Linear" else "Circular", "gradientType": "Continuous", "angle": (layer.angle() + 90) % 360,
        "gradientSize": 100, "gradientSizeUnits": "Relative",
    })]


def _raster_fill(layer, ctx):
    picture = _picture(layer.imageFilePath(), layer.opacity() * ctx.opacity)
    if picture is None:
        ctx.notes.append(tr("relleno de imagen omitido: no se pudo leer {imageFilePath}").format(imageFilePath=layer.imageFilePath()))
        return []
    url, aspect = picture
    width = points(layer.width(), layer.widthUnit(), ctx.notes)
    if not width:
        from .cim import _load_image

        width = _load_image(layer.imageFilePath()).width() * PT_PER_PX
    offset = layer.offset()
    return [ctx.with_effects({
        "type": "CIMPictureFill", "enable": True, "url": url, "height": round(width * aspect, 6), "scaleX": 1, "rotation": -layer.angle(),
        "offsetX": points(offset.x(), layer.offsetUnit(), ctx.notes), "offsetY": -points(offset.y(), layer.offsetUnit(), ctx.notes),
    })]


# -- marcadores ----------------------------------------------------------------------

_TOKEN = re.compile(r"[MLCZz]|-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")


class _NotVector(ValueError):
    """El dibujo del marcador lleva algo que no es un trazado con color liso."""


def _svg_rings(path, matrix):
    """Trazado de ``QSvgGenerator`` (solo M, L, C, Z) → ``([partes CIM], ¿hay curvas?)`` en puntos, con el eje Y hacia arriba."""
    a, b, c, d, e, f = matrix

    def place(x, y):
        return [round((a * x + c * y + e) * PT_PER_PX, 5), round(-(b * x + d * y + f) * PT_PER_PX, 5)]

    tokens, parts, curves, index, command = _TOKEN.findall(path), [], False, 0, None
    while index < len(tokens):
        if tokens[index].isalpha():
            command = tokens[index]
            index += 1
            if command in "Zz":
                if parts and parts[-1][-1] != parts[-1][0]:
                    parts[-1].append(parts[-1][0])
                continue
        count = 6 if command == "C" else 2
        numbers = [float(v) for v in tokens[index:index + count]]
        index += count
        if command == "M":
            parts.append([place(*numbers)])
        elif command == "L":
            parts[-1].append(place(*numbers))
        else:
            curves = True
            first, second, end = place(*numbers[:2]), place(*numbers[2:4]), place(*numbers[4:])
            parts[-1].append({"b": [end, first, second]})
    return parts, curves


def _end(element):
    return element["b"][0] if isinstance(element, dict) else element


def _svg_graphics(svg):
    """Trazados de un SVG de Qt → lista de ``CIMMarkerGraphic``. Lanza :class:`_NotVector` si hay algo más."""
    graphics = []

    def visit(node, style):
        tag = node.tag.rsplit("}", 1)[-1]
        style = {**style, **node.attrib}
        if tag in ("title", "desc", "defs"):
            if len(node):
                raise _NotVector(tr("degradado"))
            return
        if tag in ("svg", "g"):
            for child in node:
                visit(child, style)
            return
        if tag == "path":
            data = style.get("d", "")
        elif tag in ("polyline", "polygon"):          # desde Qt 6.11 las figuras cerradas llegan como «polygon»
            data = "M" + " L".join(style.get("points", "").split())
        elif tag == "polygon":  # Qt 6.11 ya no los escribe como trazado
            data = "M" + " L".join(style.get("points", "").split()) + " Z"
        else:
            raise _NotVector(tag)
        numbers = re.findall(r"-?[\d.]+(?:e[-+]?\d+)?", style.get("transform", ""))
        matrix = [float(v) for v in numbers] if len(numbers) == 6 else [1, 0, 0, 1, 0, 0]
        parts, curves = _svg_rings(data, matrix)
        parts = [part for part in parts if len(part) > 1]
        if not parts:
            return
        layers = []
        if style.get("stroke", "none") != "none":
            fixed = style.get("vector-effect") == "non-scaling-stroke"
            scale = 1.0 if fixed else math.sqrt(abs(matrix[0] * matrix[3] - matrix[1] * matrix[2]))
            color = _svg_color(style["stroke"], style.get("stroke-opacity", 1))
            layers.append(_stroke(color, round(float(style.get("stroke-width", 1)) * scale * PT_PER_PX, 5), 1.0,
                                  cap=style.get("stroke-linecap", "butt").capitalize()))
            layers[-1]["joinStyle"] = style.get("stroke-linejoin", "miter").capitalize()
        filled = style.get("fill", "none") != "none" and tag != "polyline"
        if filled:
            layers.append({"type": "CIMSolidFill", "enable": True, "color": color_to_cim(_svg_color(style["fill"], style.get("fill-opacity", 1)))})
        if not layers:
            return
        closed = filled or all(_end(part[-1]) == part[0] for part in parts)
        if closed:
            for part in parts:
                if _end(part[-1]) != part[0]:
                    part.append(part[0])
        key = ("curveRings" if curves else "rings") if closed else ("curvePaths" if curves else "paths")
        graphics.append({"type": "CIMMarkerGraphic", "geometry": {key: parts},
                         "symbol": {"type": "CIMPolygonSymbol" if closed else "CIMLineSymbol", "symbolLayers": layers}})

    visit(ElementTree.fromstring(svg), {})  # nosec B314
    return graphics


def _svg_color(name, opacity):
    if name.startswith("url"):
        raise _NotVector(tr("degradado"))
    color = QColor(name)
    color.setAlphaF(max(0.0, min(1.0, float(opacity))))
    return color


def _draw(layer, opacity, painter, scale=1.0):
    symbol = symbol_of(QgsMarkerSymbol, [layer.clone()])
    symbol.setOpacity(opacity)
    context = QgsRenderContext.fromQPainter(painter)
    context.setScaleFactor(PX_PER_MM * scale)
    context.setForceVectorOutput(scale == 1.0)
    symbol.startRender(context)
    symbol.renderPoint(QPointF(0, 0), None, context)
    symbol.stopRender(context)


def _marker_graphics(layer, opacity):
    from qgis.PyQt.QtSvg import QSvgGenerator

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    generator = QSvgGenerator()
    generator.setOutputDevice(buffer)
    painter = QPainter(generator)
    _draw(layer, opacity, painter)
    painter.end()
    buffer.close()
    return _svg_graphics(bytes(data))


def _marker_image(layer, opacity, width, height):
    """El marcador dibujado como imagen de 300 ppp o más, con el marco exacto de su tamaño."""
    scale = max(4.0, 128 * PT_PER_PX / max(width, height))
    image = QImage(max(1, round(width / PT_PER_PX * scale)), max(1, round(height / PT_PER_PX * scale)), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(image.width() / 2, image.height() / 2)
    _draw(layer, opacity, painter, scale)
    painter.end()
    return _png(image)


def _marker_box(layer, notes):
    """``(ancho, alto)`` del marcador en puntos."""
    if layer.layerType() == "EllipseMarker":
        return (points(layer.symbolWidth(), layer.symbolWidthUnit(), notes), points(layer.symbolHeight(), layer.symbolHeightUnit(), notes))
    width = points(layer.size(), layer.sizeUnit(), notes)
    aspect = 1.0
    if layer.layerType() in ("SvgMarker", "RasterMarker"):
        aspect = layer.fixedAspectRatio() or layer.defaultAspectRatio() or 1.0
    return width, round(width * aspect, 6)


def _base_marker(layer, ctx):
    notes = ctx.notes
    offset, angle = layer.offset(), layer.angle()
    base = {"enable": True, "anchorPointUnits": "Relative", "rotation": -angle if angle else 0,
            "offsetX": points(offset.x(), layer.offsetUnit(), notes), "offsetY": -points(offset.y(), layer.offsetUnit(), notes) or 0}
    kind = layer.layerType()
    if kind == "FontMarker" and len(layer.character()) == 1:
        inner = []
        if layer.strokeWidth() > 0:
            inner.append(_stroke(layer.strokeColor(), points(layer.strokeWidth(), layer.strokeWidthUnit(), notes), ctx.opacity))
        inner.append({"type": "CIMSolidFill", "enable": True, "color": color_to_cim(layer.color(), ctx.opacity)})
        return {"type": "CIMCharacterMarker", **base, "size": points(layer.size(), layer.sizeUnit(), notes), "characterIndex": ord(layer.character()),
                "fontFamilyName": layer.fontFamily(), "fontStyleName": layer.fontStyle() or "Regular", "scaleX": 1,
                "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": inner}}
    width, height = _marker_box(layer, notes)
    if width <= 0 or height <= 0:
        notes.append(tr("marcador de tamaño cero omitido"))
        return None
    if kind == "RasterMarker":
        picture = _picture(layer.path(), layer.opacity() * ctx.opacity)
        if picture is None:
            notes.append(tr("marcador de imagen omitido: no se pudo leer {path}").format(path=layer.path()))
            return None
        return {"type": "CIMPictureMarker", **base, "size": height, "scaleX": 1, "url": picture[0]}
    plain = layer.clone()
    plain.setOffset(QPointF(0, 0))
    plain.setAngle(0)
    try:
        graphics = _marker_graphics(plain, ctx.opacity)
    except _NotVector:
        notes.append(tr("marcador con degradados, imágenes o texto exportado como imagen"))
        return {"type": "CIMPictureMarker", **base, "size": height, "scaleX": 1, "url": _marker_image(plain, ctx.opacity, width, height)}
    if not graphics:
        notes.append(tr("marcador {kind} sin nada que dibujar: omitido").format(kind=kind))
        return None
    return {"type": "CIMVectorMarker", **base, "size": height, "respectFrame": True, "scaleSymbolsProportionally": False,
            "frame": {"xmin": -width / 2, "ymin": -height / 2, "xmax": width / 2, "ymax": height / 2}, "markerGraphics": graphics}


_MARKERS = {"SimpleMarker", "SvgMarker", "RasterMarker", "FontMarker", "EllipseMarker", "FilledMarker"}


def _placed(symbol, placement, ctx):
    """Las capas del símbolo de marcador, cada una con su colocación (de arriba hacia abajo)."""
    return [{**layer, "markerPlacement": placement} for layer in symbol_to_cim(symbol, ctx.notes, ctx.opacity)["symbolLayers"]
            if "Marker" in layer["type"]]


def _marker_line(layer, ctx):
    places, flags = Qgis.MarkerLinePlacement, layer.placements()
    common = {"angleToLine": layer.rotateSymbols(), "offset": -points(layer.offset(), layer.offsetUnit(), ctx.notes)}
    along = points(layer.offsetAlongLine(), layer.offsetAlongLineUnit(), ctx.notes)
    has = {name: bool(flags & getattr(places, name)) for name in
           ("Interval", "Vertex", "LastVertex", "FirstVertex", "CentralPoint", "CurvePoint", "SegmentCenter", "InnerVertices")}
    result = []
    if has["Interval"]:
        interval = points(layer.interval(), layer.intervalUnit(), ctx.notes)
        result.append({"type": PLACEMENT + "AlongLineSameSize", "placementTemplate": [interval], "endings": "NoConstraint", "offsetAlongLine": along})
    if has["Vertex"] or has["InnerVertices"]:
        ends = has["Vertex"] or (has["FirstVertex"] and has["LastVertex"])
        result.append({"type": PLACEMENT + "OnVertices", "placeOnRegularVertices": True, "placeOnEndPoints": ends, "placeOnControlPoints": False})
        if ends:
            has["FirstVertex"] = has["LastVertex"] = False
    if has["FirstVertex"] or has["LastVertex"]:
        where = "Both" if has["FirstVertex"] and has["LastVertex"] else "JustBegin" if has["FirstVertex"] else "JustEnd"
        result.append({"type": PLACEMENT + "AtExtremities", "extremityPlacement": where, "offsetAlongLine": along})
    for name, relative in (("CentralPoint", "LineMiddle"), ("SegmentCenter", "SegmentMidpoint")):
        if has[name]:
            result.append({"type": PLACEMENT + "OnLine", "relativeTo": relative, "startPointOffset": 0})
    if has["CurvePoint"]:
        ctx.notes.append(tr("marcadores en los puntos de curva omitidos"))
    return [item for placement in result for item in _placed(layer.subSymbol(), {**placement, **common}, ctx)]


def _point_pattern(layer, ctx):
    step_x = points(layer.distanceX(), layer.distanceXUnit(), ctx.notes)
    shift = points(layer.displacementX(), layer.displacementXUnit(), ctx.notes)
    if layer.displacementY() or (shift and abs(shift - step_x / 2) > 1e-3):
        ctx.notes.append(tr("desplazamiento entre filas de marcadores aproximado a medio paso"))
    modes = Qgis.MarkerClipMode
    clipping = {modes.CentroidWithin: "RemoveIfCenterOutsideBoundary", modes.CompletelyWithin: "DoNotTouchBoundary",
                modes.NoClipping: "DoNotClip"}.get(layer.clipMode(), "ClipAtBoundary")
    # Sin contar la desviación mínima que pone la importación para dibujar sin mosaico.
    spread = points(layer.maximumRandomDeviationX(), layer.randomDeviationXUnit(), ctx.notes) if hasattr(layer, "maximumRandomDeviationX") else 0
    grid = {"gridType": "Random", "seed": layer.seed() or 1, "randomness": min(100, round(200 * spread / step_x))} \
        if step_x and spread > 0.01 else {"gridType": "Fixed"}
    return _placed(layer.subSymbol(), {
        "type": PLACEMENT + "InsidePolygon", **grid, "stepX": step_x,
        "stepY": points(layer.distanceY(), layer.distanceYUnit(), ctx.notes), "shiftOddRows": bool(shift),
        "offsetX": points(layer.offsetX(), layer.offsetXUnit(), ctx.notes), "offsetY": -points(layer.offsetY(), layer.offsetYUnit(), ctx.notes) or 0,
        "gridAngle": -layer.angle() or 0, "clipping": clipping,
    }, ctx)


def _random_markers(layer, ctx):
    if layer.countMethod() != Qgis.PointCountMethod.DensityBased:
        ctx.notes.append(tr("cantidad fija de marcadores al azar omitida: ArcGIS los reparte por separación (10 pt)"))
        step = 10.0
    else:
        side = math.sqrt(layer.densityArea() / max(1, layer.pointCount()))
        step = points(side, layer.densityAreaUnit(), ctx.notes)
    return _placed(layer.subSymbol(), {
        "type": PLACEMENT + "InsidePolygon", "gridType": "Random", "randomness": 100, "stepX": step, "stepY": step, "seed": layer.seed() or 1,
        "clipping": "ClipAtBoundary" if layer.clipPoints() else "DoNotClip",
    }, ctx)


def _centroid(layer, ctx):
    return _placed(layer.subSymbol(), {
        "type": PLACEMENT + "PolygonCenter", "method": "OnPolygon" if layer.pointOnSurface() else "CenterOfMass", "clipAtBoundary": layer.clipPoints(),
    }, ctx)


# -- símbolo completo ----------------------------------------------------------------

_LAYERS = {
    "SimpleLine": _simple_line, "MarkerLine": _marker_line, "SimpleFill": _simple_fill, "LinePatternFill": _line_pattern,
    "GradientFill": _gradient_fill, "RasterFill": _raster_fill, "PointPatternFill": _point_pattern, "RandomMarkerFill": _random_markers,
    "CentroidFill": _centroid,
}
_NAMES = {
    "GeometryGenerator": tr("geometría por expresión"), "ArrowLine": tr("flecha"), "HashLine": tr("línea de guiones transversales"),
    "RasterLine": tr("línea de imagen"), "Lineburst": tr("línea con degradado"), "InterpolatedLine": tr("línea interpolada"),
    "SVGFill": tr("relleno SVG"), "ShapeburstFill": tr("degradado desde el borde"), "MaskMarker": tr("máscara"), "VectorField": tr("campo vectorial"),
    "AnimatedMarker": tr("marcador animado"),
}


class _Context:
    def __init__(self, notes, opacity, kind, effects):
        self.notes, self.opacity, self.kind, self.effects = notes, opacity, kind, list(effects)

    def with_effects(self, cim):
        """Agrega los efectos geométricos a una capa de relleno."""
        return {**cim, "effects": self.effects} if self.effects else cim


def _layer_to_cim(layer, ctx):
    from .layer_edit import unwrap

    if layer.layerType() == "GeometryGenerator":
        inner, own_effects = unwrap(layer)
        if own_effects:  # la capa de adentro, con sus efectos después de los nativos (desplazamiento, guiones)
            return [{**item, "effects": [*item.get("effects", []), *own_effects]} for item in _layer_to_cim(inner, ctx)]
    kind = layer.layerType()
    if layer.dataDefinedProperties().hasActiveProperties():
        ctx.notes.append(tr("propiedades definidas por datos de una capa del símbolo: se exporta el valor fijo"))
    if layer.paintEffect() is not None and layer.paintEffect().enabled() and layer.paintEffect().type() == "effectStack" \
            and any(effect.enabled() and effect.type() != "drawSource" for effect in layer.paintEffect().effectList()):
        ctx.notes.append(tr("efectos de dibujo de una capa del símbolo (sombra, resplandor…) omitidos"))
    if kind in _MARKERS:
        marker = _base_marker(layer, ctx)
        result = [marker] if marker else []
    elif kind in _LAYERS:
        result = _LAYERS[kind](layer, ctx)
    else:
        ctx.notes.append(tr("capa de símbolo «{get}» sin equivalente que se pueda exportar: omitida").format(get=_NAMES.get(kind, kind)))
        return []
    for item in result:
        item["enable"] = layer.enabled()
        if layer.isLocked():
            item["colorLocked"] = True
    return result


def symbol_to_cim(symbol, notes, opacity=1.0, effects=()):
    """``QgsSymbol`` → ``CIMPointSymbol``, ``CIMLineSymbol`` o ``CIMPolygonSymbol``.

    ``effects``: efectos geométricos (CIM) del panel. Con la clave ``symbolLayer``, solo para esa capa; sin ella, para
    todos los trazos (símbolos de línea) o rellenos (de polígono), como en :func:`cim.apply_line_effects`.
    Lanza ``ValueError`` si no queda ninguna capa que exportar.
    """
    for cls, kind, name in ((QgsMarkerSymbol, "point", "CIMPointSymbol"), (QgsLineSymbol, "line", "CIMLineSymbol"),
                            (QgsFillSymbol, "polygon", "CIMPolygonSymbol")):
        if isinstance(symbol, cls):
            break
    else:
        raise ValueError(tr("Hay una clase sin símbolo."))
    effects = [e for e in effects if e.get("type") not in line_effects.NATIVE]
    layers = []
    for index in reversed(range(symbol.symbolLayerCount())):  # ArcGIS lista las capas de arriba hacia abajo
        own = [{k: v for k, v in e.items() if k != "symbolLayer"} for e in effects if e.get("symbolLayer") in (None, index)]
        # Efectos puestos a esta capa en particular: van en lo que dibuje, sea del tipo que sea.
        single = any(e.get("symbolLayer") == index for e in effects)
        items = _layer_to_cim(symbol.symbolLayer(index), _Context(notes, opacity * symbol.opacity(), kind, () if single else own))
        if single:
            items = [{**item, "effects": own + item.get("effects", [])} for item in items]
        layers.extend(items)
    if not layers:
        raise ValueError(tr("Un símbolo no tiene ninguna capa que se pueda exportar: ") + ("; ".join(dict.fromkeys(notes)) or tr("está vacío")))
    result = {"type": name, "symbolLayers": layers}
    if kind == "point":
        result.update(haloSize=halo.DEFAULT_SIZE, scaleX=1, angleAlignment="Display")
        border = halo.read(symbol)
        if border is not None:
            fill, size, unit = border
            result.update(haloSize=points(size, unit, notes), haloSymbol=symbol_to_cim(fill, notes, opacity * symbol.opacity()))
    return result
