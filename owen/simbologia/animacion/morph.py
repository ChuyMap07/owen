"""Transformar una geometría en otra (*morph*): una capa con los pasos intermedios, que se muestran de uno en uno.

Los pasos se eligen con una geometría calculada nativa: se ve en el mapa (en ciclo) y al exportar (una vez, desde el
segundo indicado), también sin el plugin.
"""

import numpy as np
from qgis.core import (
    QgsFeature,
    QgsFillSymbol,
    QgsGeometry,
    QgsGeometryGeneratorSymbolLayer,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsPointXY,
    QgsRenderContext,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
)

from .model import AnimationError
from .render import SECONDS_VARIABLE
from .symbols import EASINGS, FRAME_RATE, animate, kind_of, symbol_of, symbol_type
from .i18n import tr

SAMPLES = 400
MAX_STEPS = 600
TYPES = {"point": "Point", "line": "LineString", "polygon": "Polygon"}


def _outline(geometry, kind):
    """Vértices de la parte principal: el anillo exterior más grande o la línea más larga."""
    parts = geometry.asGeometryCollection() if geometry.isMultipart() else [geometry]
    if not parts or geometry.isEmpty():
        raise AnimationError(tr("Una de las entidades no tiene geometría."))
    if kind == "point":
        return np.array([[parts[0].asPoint().x(), parts[0].asPoint().y()]])
    main = max(parts, key=lambda part: part.area() if kind == "polygon" else part.length())
    points = main.asPolygon()[0] if kind == "polygon" else main.asPolyline()
    return np.array([[point.x(), point.y()] for point in points])


def _resample(points, count):
    """Puntos a la misma distancia a lo largo del trazo."""
    distance = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(points, axis=0).T))])
    if distance[-1] <= 0:
        raise AnimationError(tr("Una de las geometrías no tiene longitud."))
    target = np.linspace(0, distance[-1], count)
    return np.column_stack([np.interp(target, distance, points[:, axis]) for axis in (0, 1)])


def _signed_area(ring):
    x, y = ring[:, 0], ring[:, 1]
    return float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)) / 2


def align(before, after, kind):
    """Empareja los vértices de ``after`` con los de ``before`` para que la forma no gire ni se voltee."""
    if kind == "point":
        return after
    if kind == "line":
        flipped = after[::-1]
        return flipped if np.sum((flipped - before) ** 2) < np.sum((after - before) ** 2) else after
    if _signed_area(before) * _signed_area(after) < 0:
        after = after[::-1]
    a, b = before - before.mean(axis=0), after - after.mean(axis=0)
    shift = min(range(len(after)), key=lambda k: float(np.sum((np.roll(b, -k, axis=0) - a) ** 2)))
    return np.roll(after, -shift, axis=0)


def intermediate(geometries, kind, steps):
    """``steps + 1`` geometrías entre la primera y la última; las originales se conservan completas."""
    outlines = [_outline(geometry, kind) for geometry in geometries]
    if kind != "point":
        # El anillo cerrado repite el primer punto: se quita para poder girarlo
        outlines = [_resample(points, SAMPLES + 1)[: SAMPLES if kind == "polygon" else None] for points in outlines]
    for index in range(1, len(outlines)):
        outlines[index] = align(outlines[index - 1], outlines[index], kind)
    result = []
    for step in range(steps + 1):
        position = step * (len(geometries) - 1) / steps
        index = min(int(position), len(geometries) - 2)
        u = position - index
        if u < 1e-9 or u > 1 - 1e-9:
            result.append(QgsGeometry(geometries[index + (u > 0.5)]))
            continue
        points = [QgsPointXY(float(x), float(y)) for x, y in outlines[index] * (1 - u) + outlines[index + 1] * u]
        if kind == "point":
            result.append(QgsGeometry.fromPointXY(points[0]))
        elif kind == "line":
            result.append(QgsGeometry.fromPolylineXY(points))
        else:
            result.append(QgsGeometry.fromPolygonXY([points + points[:1]]))
    return result


def morph_layer(layer, features, start=0.0, duration=3.0, easing="EaseInOut", fps=FRAME_RATE, name=None):
    """Capa animada que pasa por las geometrías de ``features`` en ese orden, con el símbolo de la primera."""
    kind = kind_of(layer)
    if kind is None or len(features) < 2:
        raise AnimationError(tr("Selecciona al menos dos entidades de una capa vectorial."))
    if duration <= 0:
        raise AnimationError(tr("La duración debe ser mayor que cero."))
    pairs = len(features) - 1
    steps = max(pairs, min(MAX_STEPS, int(round(duration * 24))))
    steps = -(-steps // pairs) * pairs  # cada geometría original cae justo en un paso
    shapes = intermediate([feature.geometry() for feature in features], kind, steps)

    output = QgsVectorLayer(f"Multi{TYPES[kind]}?field=paso:integer", name or tr("{name} · transformación").format(name=layer.name()), "memory")
    output.setCrs(layer.crs())
    rows = []
    for step, shape in enumerate(shapes):
        shape.convertToMultiType()
        row = QgsFeature(output.fields())
        row.setAttributes([step])
        row.setGeometry(shape)
        rows.append(row)
    output.dataProvider().addFeatures(rows)
    output.updateExtents()

    context = QgsRenderContext()
    renderer = layer.renderer().clone()
    renderer.startRender(context, layer.fields())
    found = renderer.symbolForFeature(features[0], context)
    symbol = found.clone() if found is not None else None
    renderer.stopRender(context)
    if symbol is None:
        raise AnimationError(tr("La primera entidad no tiene símbolo en la simbología de la capa."))
    progress = (f"if(@{SECONDS_VARIABLE} IS NULL, (coalesce(@symbol_frame, 0) / {fps * duration:g}) % 1, "
                f"max(0, min(1, (@{SECONDS_VARIABLE} - {start:g}) / {duration:g})))")
    eased = EASINGS[easing][1].format("@p")
    generated = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": (
        f"with_variable('p', {progress}, if(\"paso\" = round({steps} * {eased}), $geometry, NULL))")})
    generated.setSymbolType(symbol_type({"point": "Marker", "line": "Line", "polygon": "Fill"}[kind]))
    generated.setSubSymbol(symbol)
    outer = symbol_of({"point": QgsMarkerSymbol, "line": QgsLineSymbol, "polygon": QgsFillSymbol}[kind], [generated])
    animate(outer, fps)
    output.setRenderer(QgsSingleSymbolRenderer(outer))
    return output
