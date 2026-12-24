"""Detalles de cada clase: rango de escala, descripción y forma del parche de leyenda.

Todo se guarda en lo nativo, para que el proyecto se vea igual sin el plugin:

* **Escala** (pestaña *Scales* de ArcGIS Pro): propiedad "capa activada" de las capas del símbolo.
  :mod:`drawing` la combina con los filtros de visualización, que usan la misma propiedad.
* **Descripción**: segunda línea de la etiqueta de la clase, que es como la escribe la leyenda.
* **Parche**: propiedad del nodo de leyenda en el árbol de capas; se ve en las leyendas de las
  composiciones de impresión. Las formas son propias, no las de Esri.
"""

import base64
import json
import math
import re
import struct

from qgis.core import QgsGeometry, QgsPointXY, QgsProperty
from qgis.PyQt.QtGui import QTransform

from ..compat import LINE, POLYGON, symbol_layer_property
from ..i18n import tr



def new_details():
    """Detalles de una clase nueva. ``alternates``: lista de ``{"symbol", "min_scale", "max_scale"}``."""
    return {"min_scale": 0.0, "max_scale": 0.0, "description": "", "patch": "", "alternates": []}


def copy_details(item):
    """Copia de una clase que no comparte los símbolos alternativos con la original."""
    return {**item, "alternates": [{**a, "symbol": a["symbol"].clone()} for a in item.get("alternates") or []]}


# -- escala y símbolos alternativos ------------------------------------------------
# La clase lleva un solo símbolo nativo: las capas de cada alternativo y, encima, las del principal,
# y cada capa se activa solo en su rango. El orden solo importa en los iconos: QGIS los dibuja sin
# mirar "capa activada", así que el principal va arriba. En las composiciones sí sale solo el
# principal (ver :func:`apply_legend`).
# "0 = n" es falso y a la vez dice a qué alternativo pertenece la capa (1, 2…).
_START = "CASE WHEN @feature IS NULL OR @map_scale IS NULL THEN "
_SCALE = re.compile(
    r"^\(?(?P<all>" + re.escape(_START) + r"(?:TRUE|0 = (?P<alternate>\d+)) ELSE (?:TRUE|"
    r"(?:@map_scale <= (?P<min>[\d.e+]+))?(?: AND )?(?:@map_scale >=? (?P<max>[\d.e+]+))?) END)"
)


def scale_expression(min_scale, max_scale, alternate=0):
    """``min_scale`` es la más alejada y ``max_scale`` la más cercana; 0 = sin límite.

    Como en un mapa nuevo de ArcGIS Pro, en la escala máxima exacta ya no se dibuja: así dos rangos
    seguidos nunca se dibujan a la vez.
    """
    parts = []
    if min_scale:
        parts.append(f"@map_scale <= {float(min_scale)!r}")
    if max_scale:
        parts.append(f"@map_scale > {float(max_scale)!r}")
    if not parts and not alternate:
        return ""
    return f"{_START}{f'0 = {alternate}' if alternate else 'TRUE'} ELSE {' AND '.join(parts) or 'TRUE'} END"


def validate(item):
    """Lanza ``ValueError`` si un rango está al revés o si dos símbolos de la clase se dibujarían juntos."""
    label = item.get("label", "")
    ranges = []
    for part in [item, *(item.get("alternates") or [])]:
        low, high = part["max_scale"], part["min_scale"] or math.inf
        if low >= high:
            raise ValueError(tr("Clase «{label}»: la escala máxima (más cercana) debe ser menor que la mínima.").format(label=label))
        ranges.append((low, high))
    ranges.sort()
    if any(following[0] < previous[1] for previous, following in zip(ranges, ranges[1:])):
        raise ValueError(tr("Clase «{label}»: los rangos de escala de sus símbolos se enciman.").format(label=label))


def _match(layer):
    prop = layer.dataDefinedProperties().property(symbol_layer_property("LayerEnabled"))
    return _SCALE.match(prop.expressionString())


def _alternate_of(layer):
    match = _match(layer)
    return int(match["alternate"] or 0) if match else 0


def _set_layer(layer, expression):
    prop = QgsProperty.fromExpression(expression) if expression else QgsProperty()
    layer.setDataDefinedProperty(symbol_layer_property("LayerEnabled"), prop)


def _layers(symbol):
    return [symbol.symbolLayer(index) for index in range(symbol.symbolLayerCount())]


def _range(layer):
    match = _match(layer)
    return (float(match["min"] or 0), float(match["max"] or 0)) if match else (0.0, 0.0)


def read_scales(symbol):
    """``(mínima, máxima)`` del símbolo principal; ``(0, 0)`` si no hay."""
    return next((_range(layer) for layer in _layers(symbol) if not _alternate_of(layer)), (0.0, 0.0))


def _keep(symbol, alternate):
    """Deja solo las capas del principal (0) o de un alternativo, sin su rango de escala."""
    for index in reversed(range(symbol.symbolLayerCount())):
        layer = symbol.symbolLayer(index)
        if _alternate_of(layer) != alternate:
            symbol.deleteSymbolLayer(index)
        elif _match(layer):
            _set_layer(layer, "")
    return symbol


def remove_alternates(symbol):
    """Quita en sitio los alternativos y el rango de escala que puso el plugin."""
    return _keep(symbol, 0)


def without_scales(symbol):
    """Copia del símbolo principal, sin rango de escala."""
    return remove_alternates(symbol.clone())


def _bake_opacity(symbol):
    """Pasa la opacidad del símbolo a los colores de sus capas (al juntarlos, solo cabe una por símbolo)."""
    opacity = symbol.opacity()
    if opacity >= 1:
        return symbol
    for layer in _layers(symbol):
        for read, write in ((layer.color, layer.setColor), (layer.strokeColor, layer.setStrokeColor)):
            color = read()
            if color.isValid():
                color.setAlphaF(color.alphaF() * opacity)
                write(color)
    symbol.setOpacity(1.0)
    return symbol


def set_scales(symbol, min_scale, max_scale, alternates=()):
    """Copia del símbolo limitada al rango de escala, con sus alternativos."""
    result = symbol.clone()
    expression = scale_expression(min_scale, max_scale)
    if expression:
        for layer in _layers(result):
            _set_layer(layer, expression)
    if alternates:
        _bake_opacity(result)
    position = 0
    for number, item in enumerate(alternates, 1):
        source = _bake_opacity(item["symbol"].clone())
        expression = scale_expression(item["min_scale"], item["max_scale"], number)
        for layer in _layers(source):
            copy = layer.clone()
            _set_layer(copy, expression)
            result.insertSymbolLayer(position, copy)
            position += 1
    return result


def layer_positions(symbol):
    """Posición de cada capa dentro de su símbolo (principal o alternativo)."""
    seen, result = {}, []
    for layer in _layers(symbol):
        number = _alternate_of(layer)
        result.append(seen.get(number, 0))
        seen[number] = result[-1] + 1
    return result


def read_alternates(symbol):
    numbers = sorted({_alternate_of(layer) for layer in _layers(symbol)} - {0})
    result = []
    for number in numbers:
        low, high = next(_range(layer) for layer in _layers(symbol) if _alternate_of(layer) == number)
        result.append({"symbol": _keep(symbol.clone(), number), "min_scale": low, "max_scale": high})
    return result


def with_filter(symbol, filter_expression):
    """Pone el filtro de visualización (o lo quita, con ``""``) sin perder los rangos de escala."""
    for layer in _layers(symbol):
        match = _match(layer)
        scale = match["all"] if match else ""
        both = f"({scale}) AND ({filter_expression})" if scale and filter_expression else scale or filter_expression
        _set_layer(layer, both)
    return symbol


# -- descripción -------------------------------------------------------------------

def join_label(label, description):
    return f"{label}\n{description}" if description else label


def split_label(text):
    label, _, description = text.partition("\n")
    return label, description


# -- parche de leyenda -------------------------------------------------------------
# Claves: enumeration PatchShape de la especificación del CIM (sin las 3D).
PATCHES = {
    "line": {
        "LineHorizontal": tr("Horizontal"),
        "LineZigZag": tr("Zigzag"),
        "LineAngles": tr("Ángulos"),
        "LineArc": tr("Arco"),
        "LineCurve": tr("Curva"),
        "LineTrail": tr("Sendero"),
        "LineHydro": tr("Río"),
    },
    "polygon": {
        "AreaRectangle": tr("Rectángulo"),
        "AreaRoundedRectangle": tr("Rectángulo redondeado"),
        "AreaSquare": tr("Cuadrado"),
        "AreaPolygon": tr("Polígono"),
        "AreaCircle": tr("Círculo"),
        "AreaEllipse": tr("Elipse"),
        "AreaTrapezium": tr("Trapecio"),
        "AreaHexagonFlat": tr("Hexágono plano"),
        "AreaHexagonPointy": tr("Hexágono en punta"),
        "AreaFootprint": tr("Huella de edificio"),
        "AreaBoundary": tr("Límite"),
        "AreaHydroPoly": tr("Cuerpo de agua"),
        "AreaNaturalPoly": tr("Área natural"),
    },
}
PROPORTIONAL = {"AreaSquare", "AreaCircle", "AreaHexagonFlat", "AreaHexagonPointy"}  # no se estiran
CUSTOM = "Custom:"  # forma personalizada: la clave lleva la geometría en WKT
MARKER = "simbologia_avanzada/legend"  # lo que puso el plugin: nunca se toca lo ajeno


def _ring(radius, count=48, start=0.0, rx=1.0, ry=1.0):
    steps = (start + 2 * math.pi * i / count for i in range(count))
    return [(5 + rx * radius(t) * math.cos(t), 5 + ry * radius(t) * math.sin(t)) for t in steps]


def _wave(function, count=40):
    return [(10 * i / count, function(i / count)) for i in range(count + 1)]


def _rounded(width, height, r):
    points = []
    for cx, cy, start in ((width - r, r, -90), (width - r, height - r, 0), (r, height - r, 90), (r, r, 180)):
        for step in range(7):
            angle = math.radians(start + 15 * step)
            points.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    return points


def _points(key):
    sin, pi = math.sin, math.pi
    shapes = {
        "LineHorizontal": lambda: [(0, 2.5), (10, 2.5)],
        "LineZigZag": lambda: [(0, 0), (2.5, 5), (5, 0), (7.5, 5), (10, 0)],
        "LineAngles": lambda: [(0, 0), (3, 4), (7, 4), (10, 1)],
        "LineArc": lambda: _wave(lambda t: 5 * sin(pi * t)),
        "LineCurve": lambda: _wave(lambda t: 2.5 + 2.5 * sin(2 * pi * t)),
        "LineTrail": lambda: _wave(lambda t: 2.5 + 1.6 * sin(2.6 * pi * t) + 0.8 * sin(7 * pi * t)),
        "LineHydro": lambda: _wave(lambda t: 5 * (1 - t) + 1.1 * sin(5 * pi * t)),
        "AreaRectangle": lambda: [(0, 0), (10, 0), (10, 5), (0, 5)],
        "AreaRoundedRectangle": lambda: _rounded(10, 5, 1.5),
        "AreaSquare": lambda: [(0, 0), (5, 0), (5, 5), (0, 5)],
        "AreaPolygon": lambda: [(0, 1), (4, 0), (10, 2), (8.5, 5), (2, 4.6)],
        "AreaCircle": lambda: _ring(lambda t: 2.5),
        "AreaEllipse": lambda: _ring(lambda t: 2.5, rx=2),
        "AreaTrapezium": lambda: [(0, 0), (10, 0), (7.5, 5), (2.5, 5)],
        "AreaHexagonFlat": lambda: _ring(lambda t: 2.5, 6),
        "AreaHexagonPointy": lambda: _ring(lambda t: 2.5, 6, pi / 2),
        "AreaFootprint": lambda: [(0, 0), (10, 0), (10, 5), (6.5, 5), (6.5, 3), (3.5, 3), (3.5, 5), (0, 5)],
        "AreaBoundary": lambda: [(0, 0.8), (3, 0), (5, 1), (10, 0.4), (9.2, 3), (10, 5), (5.5, 4.4), (1, 5), (1.4, 2.8)],
        "AreaHydroPoly": lambda: _ring(lambda t: 2.2 + 0.5 * sin(2 * t + 1) + 0.25 * sin(3 * t), rx=2),
        "AreaNaturalPoly": lambda: _ring(lambda t: 2.3 + 0.3 * sin(5 * t) + 0.2 * sin(9 * t + 1), rx=2),
    }
    return shapes[key]()


def patch_shape(key):
    """``QgsLegendPatchShape`` de una clave de :data:`PATCHES`."""
    from qgis.core import QgsFillSymbol, QgsLegendPatchShape, QgsLineSymbol

    if key.startswith(CUSTOM):
        geometry = QgsGeometry.fromWkt(key[len(CUSTOM):])
        return QgsLegendPatchShape((QgsLineSymbol() if geometry.type() == LINE else QgsFillSymbol()).type(), geometry, True)
    points = [QgsPointXY(x, y) for x, y in _points(key)]
    if key in PATCHES["line"]:
        return QgsLegendPatchShape(QgsLineSymbol().type(), QgsGeometry.fromPolylineXY(points), False)
    return QgsLegendPatchShape(QgsFillSymbol().type(), QgsGeometry.fromPolygonXY([points]), key in PROPORTIONAL)


def custom_patch(geometry, kind):
    """Clave de un parche con la forma de ``geometry`` (centrada en 0 y con lado mayor 100)."""
    if geometry.isEmpty() or geometry.type() != {"line": LINE, "polygon": POLYGON}.get(kind):
        raise ValueError(tr("La forma del parche debe ser una línea o un polígono, igual que la capa."))
    shape = QgsGeometry(geometry)
    box = shape.boundingBox()
    size = max(box.width(), box.height())
    if not size > 0:
        raise ValueError(tr("La forma del parche no tiene tamaño."))
    center = box.center()
    shape.translate(-center.x(), -center.y())
    # Una costa con miles de vértices no se distingue en un parche de milímetros.
    simple = shape.simplify(size / 200)
    shape = simple if not simple.isEmpty() else shape
    shape.transform(QTransform.fromScale(100 / size, 100 / size))
    return CUSTOM + shape.asWkt(2)


SINGLE_LABEL = "simbologia_avanzada/single_label"


def apply_single_label(layer, legend, project=None):
    """Etiqueta y descripción de *Símbolo único* en la leyenda. Sin textos, quita solo la que puso el complemento."""
    from qgis.core import QgsMapLayerLegendUtils, QgsProject

    node = (project or QgsProject.instance()).layerTreeRoot().findLayer(layer.id())
    if node is None:
        return False
    text = "\n".join(filter(None, (legend.get("label"), legend.get("description"))))
    before = node.customProperty(SINGLE_LABEL, "")
    if text == before:
        return True
    if text:
        QgsMapLayerLegendUtils.setLegendNodeUserLabel(node, 0, text)
        node.setCustomProperty(SINGLE_LABEL, text)
    else:
        node.removeCustomProperty("legend/label-0")
        node.removeCustomProperty(SINGLE_LABEL)
    return True


def apply_legend(layer, keys, project=None):
    """Pone en el árbol de capas los parches (``keys[i]`` es el del nodo ``i`` de la leyenda) y, en las
    clases con símbolos alternativos, el principal como único símbolo de la leyenda de composiciones.

    Devuelve ``False`` si la capa no está en el proyecto (no hay leyenda que cambiar).
    """
    from qgis.core import QgsMapLayerLegendUtils, QgsProject, QgsSymbolLayerUtils

    node = (project or QgsProject.instance()).layerTreeRoot().findLayer(layer.id())
    if node is None:
        return False
    patches = {str(i): key for i, key in enumerate(keys) if key}
    items = layer.renderer().legendSymbolItems()
    symbols = {
        str(i): without_scales(item.symbol())
        for i, item in enumerate(items)
        if item.symbol() is not None and any(_alternate_of(x) for x in _layers(item.symbol()))
    }
    before = json.loads(node.customProperty(MARKER, "") or "{}")
    old_patches, old_symbols = before.get("patches", {}), before.get("symbols", [])
    if patches != old_patches:
        for index in old_patches:
            node.removeCustomProperty(f"legend/patch-shape-{index}")
        for index, key in patches.items():
            QgsMapLayerLegendUtils.setLegendNodePatchShape(node, int(index), patch_shape(key))
    for index in set(old_symbols) - set(symbols):
        node.removeCustomProperty(f"legend/custom-symbol-{index}")
    for index, symbol in symbols.items():
        current = QgsMapLayerLegendUtils.legendNodeCustomSymbol(node, int(index))
        # Solo se escribe si cambió: escribir marca el proyecto como modificado.
        if current is None or QgsSymbolLayerUtils.symbolProperties(current) != QgsSymbolLayerUtils.symbolProperties(symbol):
            QgsMapLayerLegendUtils.setLegendNodeCustomSymbol(node, int(index), symbol)
    after = {key: value for key, value in (("patches", patches), ("symbols", sorted(symbols))) if value}
    if after != before:
        if after:
            node.setCustomProperty(MARKER, json.dumps(after))
        else:
            node.removeCustomProperty(MARKER)
    return True


# -- importar de ArcGIS --------------------------------------------------------------

def _shape_buffer(data):
    """Línea o polígono en el formato binario público de los shapefiles; ``None`` si no lo es exactamente."""
    if len(data) < 44:
        return None
    kind, *_, parts, points = struct.unpack_from("<i4d2i", data)
    if kind not in (3, 5) or parts < 1 or points < 2 or len(data) != 44 + 4 * parts + 16 * points:
        return None
    starts = [*struct.unpack_from(f"<{parts}i", data, 44), points]
    if starts[0] != 0 or any(b <= a for a, b in zip(starts, starts[1:])):
        return None
    values = struct.unpack_from(f"<{2 * points}d", data, 44 + 4 * parts)
    if not all(map(math.isfinite, values)):
        return None
    vertices = [QgsPointXY(x, y) for x, y in zip(values[::2], values[1::2])]
    rings = [vertices[a:b] for a, b in zip(starts, starts[1:])]
    return QgsGeometry.fromMultiPolylineXY(rings) if kind == 3 else QgsGeometry.fromPolygonXY(rings)


def _custom_from_cim(patch, binaries, kind):
    """``CIMLegendPatch.geometryURI`` → clave del parche, o ``""`` si no se puede leer.

    La especificación solo dice que ``CIMBinaryReference.data`` es base64: el formato de la geometría es
    una suposición, y si los bytes no cuadran exactamente no se usa.
    """
    data = next((b.get("data") for b in binaries or [] if b.get("URI") == patch.get("geometryURI")), None)
    try:
        geometry = _shape_buffer(base64.b64decode(data or "", validate=True))
        return custom_patch(geometry, kind) if geometry is not None else ""
    except ValueError:  # base64 dañado o de otro tipo de geometría; quien llama avisa
        return ""


def from_cim(item, kind, notes, convert, binaries=()):
    """Detalles de ``CIMUniqueValueClass`` o ``CIMClassBreak``; ``convert`` pasa un símbolo CIM a QGIS."""
    reference = item.get("symbol") or {}
    patch = item.get("patch") or ""
    if patch == "Custom" or item.get("customPatch"):
        patch = _custom_from_cim(item.get("customPatch") or {}, binaries, kind)
        if not patch:
            notes.append(tr("parche de leyenda personalizado: no se pudo leer; créalo desde una entidad seleccionada"))
    elif patch not in PATCHES.get(kind, {}):
        if patch and patch not in ("Default", "Point"):
            notes.append(tr("parche de leyenda {patch} sin equivalente").format(patch=patch))
        patch = ""
    return {
        "min_scale": float(reference.get("minScale") or 0),
        "max_scale": float(reference.get("maxScale") or 0),
        "description": (item.get("description") or "").strip(),
        "patch": patch,
        "alternates": [
            {
                "symbol": convert(alternate),
                "min_scale": float(alternate.get("minScale") or 0),
                "max_scale": float(alternate.get("maxScale") or 0),
            }
            for alternate in item.get("alternateSymbols") or []
        ],
    }


def native(item):
    """Clase con sus detalles → la misma clase con símbolo y etiqueta listos para el renderizador."""
    low, high = item.get("min_scale", 0), item.get("max_scale", 0)
    return {
        **item,
        "symbol": set_scales(item["symbol"], low, high, item.get("alternates") or ()),
        "label": join_label(item.get("label", ""), item.get("description", "")),
    }


def read(symbol, label, patch=""):
    """Inverso de :func:`native` → ``(símbolo limpio, etiqueta, detalles)``."""
    low, high = read_scales(symbol)
    text, description = split_label(label)
    details = {"min_scale": low, "max_scale": high, "description": description, "patch": patch}
    return without_scales(symbol), text, {**details, "alternates": read_alternates(symbol)}
