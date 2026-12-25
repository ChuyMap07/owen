"""Forma que ocupa en el mapa una entidad ya simbolizada, a la escala de referencia.

* **Puntos:** el símbolo se dibuja a 300 ppp y su silueta se convierte en polígono, así sirve para
  cualquier tipo de marcador (SVG, fuente, imagen).
* **Líneas y polígonos:** se calcula con el ancho, el desplazamiento y los remates de cada capa de símbolo.
  Los guiones se toman como línea continua. En capas de línea que no son un trazo simple (marcadores,
  achurado) se usa el alcance máximo que declara QGIS.
"""

import hashlib

import numpy as np
from qgis.core import (
    QgsCoordinateTransform,
    QgsExpression,
    QgsExpressionContextUtils,
    QgsFeature,
    QgsFillSymbol,
    QgsGeometry,
    QgsGeometryGeneratorSymbolLayer,
    QgsLineSymbol,
    QgsLineSymbolLayer,
    QgsMapToPixel,
    QgsMarkerSymbol,
    QgsRectangle,
    QgsRenderContext,
    QgsSimpleFillSymbolLayer,
    QgsSimpleLineSymbolLayer,
    QgsUnitTypes,
)
from qgis.PyQt.QtCore import QPointF, Qt
from qgis.PyQt.QtGui import QImage, QPainter

from ..compat import POINT, POLYGON, symbol_layer_property
from .geometry import boundary
from ..i18n import tr

DPI = 300.0
SEGMENTS = 8
#: Un símbolo de más de 6000 px (medio metro a 300 ppp) seguramente está en unidades de mapa mal elegidas.
MAX_PIXELS = 6000

_METERS = QgsUnitTypes.DistanceUnit.DistanceMeters if hasattr(QgsUnitTypes, "DistanceUnit") else QgsUnitTypes.DistanceMeters
_CAPS = {
    Qt.PenCapStyle.FlatCap: QgsGeometry.CapFlat,
    Qt.PenCapStyle.SquareCap: QgsGeometry.CapSquare,
    Qt.PenCapStyle.RoundCap: QgsGeometry.CapRound,
}
_JOINS = {
    Qt.PenJoinStyle.MiterJoin: QgsGeometry.JoinStyleMiter,
    Qt.PenJoinStyle.BevelJoin: QgsGeometry.JoinStyleBevel,
    Qt.PenJoinStyle.RoundJoin: QgsGeometry.JoinStyleRound,
}

POINTS, MILLIMETERS, MAP_UNITS = "pt", "mm", "map"
_MM = {POINTS: 25.4 / 72.0, MILLIMETERS: 1.0}


def map_units_per_mm(scale, crs):
    """Cuántas unidades de mapa mide un milímetro de papel a la escala ``1:scale``."""
    if scale <= 0:
        raise ValueError(tr("La escala de referencia debe ser mayor que cero."))
    meters = QgsUnitTypes.fromUnitToUnitFactor(crs.mapUnits(), _METERS)
    return scale / 1000.0 / meters


def to_map_units(value, unit, scale, crs):
    """Convierte una medida de página (puntos o milímetros) a unidades de mapa."""
    if unit == MAP_UNITS:
        return value
    return value * _MM[unit] * map_units_per_mm(scale, crs)


class Footprints:
    """Se usa con ``with``: prepara el renderizador de la capa y lo cierra al terminar.

    ``crs`` es el sistema en que se calcula (normalmente el del mapa); las formas salen en ese sistema.
    """

    def __init__(self, layer, scale, crs, project):
        if layer.renderer() is None:
            raise ValueError(tr("La capa «{name}» no tiene simbología.").format(name=layer.name()))
        self.scale = scale
        self.crs = crs
        self.pixel = map_units_per_mm(scale, crs) * 25.4 / DPI
        self._fields = layer.fields()
        self._renderer = layer.renderer().clone()
        self._transform = QgsCoordinateTransform(layer.crs(), crs, project)
        self._context = QgsRenderContext()
        self._context.setScaleFactor(DPI / 25.4)
        self._context.setRendererScale(scale)
        self._context.setMapToPixel(QgsMapToPixel(self.pixel))
        expressions = self._context.expressionContext()
        expressions.appendScopes(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
        self._context.setExpressionContext(expressions)
        self._silhouettes = {}

    def __enter__(self):
        self._canvas = QImage(1, 1, QImage.Format.Format_ARGB32_Premultiplied)
        self._painter = QPainter(self._canvas)
        self._context.setPainter(self._painter)
        self._renderer.startRender(self._context, self._fields)
        return self

    def __exit__(self, *_error):
        self._renderer.stopRender(self._context)
        self._context.setPainter(None)
        self._painter.end()
        return False

    # -- entidad ---------------------------------------------------------------------
    def project(self, feature):
        """Copia de la entidad con la geometría en el sistema de cálculo; ``None`` si no tiene."""
        if not feature.hasGeometry() or feature.geometry().isEmpty():
            return None
        geometry = QgsGeometry(feature.geometry())
        geometry.transform(self._transform)
        copy = QgsFeature(feature)
        copy.setGeometry(geometry)
        return copy

    def _symbols(self, feature):
        self._context.expressionContext().setFeature(feature)
        return self._renderer.symbolsForFeature(feature, self._context) or []

    def shape(self, feature):
        """Polígono que cubre el símbolo de una entidad ya pasada por ``project``; ``None`` si no se dibuja."""
        shapes = [self._symbol_shape(symbol, feature.geometry(), feature) for symbol in self._symbols(feature)]
        return _union(shapes)

    def half_width(self, feature):
        """Mitad del ancho de una línea dibujada, en unidades de mapa; ``None`` si no se dibuja."""
        widths = [self._half_width(symbol, feature) for symbol in self._symbols(feature)]
        widths = [width for width in widths if width is not None]
        return max(widths) if widths else None

    def envelope(self, feature):
        """Rectángulo ``(ancho, alto, dx, dy)`` del marcador; dx y dy van del punto al centro del rectángulo."""
        shape = self.shape(feature)
        if shape is None:
            return None
        box, point = shape.boundingBox(), feature.geometry().asPoint()
        return box.width(), box.height(), box.center().x() - point.x(), box.center().y() - point.y()

    # -- símbolos --------------------------------------------------------------------
    def _symbol_shape(self, symbol, geometry, feature):
        if isinstance(symbol, QgsMarkerSymbol):
            return self._marker_shape(symbol, geometry, feature)
        shapes = []
        for layer in self._enabled_layers(symbol):
            if isinstance(layer, QgsGeometryGeneratorSymbolLayer):
                shapes.append(self._generated_shape(layer, feature))
            elif isinstance(symbol, QgsLineSymbol):
                shapes.append(self._stroke(layer, geometry))
            elif isinstance(symbol, QgsFillSymbol):
                shapes.append(self._fill(layer, geometry))
        return _union(shapes)

    def _enabled_layers(self, symbol):
        for layer in symbol.symbolLayers():
            visible, _ok = layer.dataDefinedProperties().valueAsBool(
                symbol_layer_property("LayerEnabled"), self._context.expressionContext(), True)
            if layer.enabled() and visible:
                yield layer

    def _generated_shape(self, layer, feature):
        expression = QgsExpression(layer.geometryExpression())
        geometry = expression.evaluate(self._context.expressionContext())
        if expression.hasEvalError():
            raise ValueError(tr("Generador de geometría del símbolo: {evalErrorString}").format(evalErrorString=expression.evalErrorString()))
        sub = layer.subSymbol()
        if not isinstance(geometry, QgsGeometry) or geometry.isEmpty() or sub is None:
            return None
        return self._symbol_shape(sub, geometry, feature)

    def _length(self, layer, name, value, unit, unit_scale):
        value, _ok = layer.dataDefinedProperties().valueAsDouble(
            symbol_layer_property(name), self._context.expressionContext(), value)
        return self._context.convertToPainterUnits(value, unit, unit_scale) * self.pixel

    def _stroke_size(self, layer):
        """``(ancho, desplazamiento)`` en unidades de mapa de un trazo simple."""
        width = self._length(layer, "StrokeWidth", layer.width(), layer.widthUnit(), layer.widthMapUnitScale())
        offset = self._length(layer, "Offset", layer.offset(), layer.offsetUnit(), layer.offsetMapUnitScale())
        return max(width, self.pixel), offset

    def _reach(self, layer):
        return max(layer.estimateMaxBleed(self._context) * self.pixel, self.pixel)

    def _stroke(self, layer, geometry):
        if geometry.type() == POINT:
            return None
        lines = boundary(geometry) if geometry.type() == POLYGON else geometry
        if not isinstance(layer, QgsSimpleLineSymbolLayer):
            return lines.buffer(self._reach(layer), SEGMENTS)
        if layer.penStyle() == Qt.PenStyle.NoPen:
            return None
        width, offset = self._stroke_size(layer)
        join = _JOINS.get(layer.penJoinStyle(), QgsGeometry.JoinStyleRound)
        if offset:
            # En el símbolo, positivo es a la derecha; en offsetCurve, a la izquierda. Al desplazar, QGIS
            # siempre une en inglete, sea cual sea la unión del trazo.
            lines = lines.offsetCurve(-offset, SEGMENTS, QgsGeometry.JoinStyleMiter, 2.0)
        cap = _CAPS.get(layer.penCapStyle(), QgsGeometry.CapRound)
        return lines.buffer(width / 2.0, SEGMENTS, cap, join, 5.0)

    def _fill(self, layer, geometry):
        if geometry.type() != POLYGON:
            return None
        if isinstance(layer, QgsLineSymbolLayer):
            return self._stroke(layer, geometry)
        if not isinstance(layer, QgsSimpleFillSymbolLayer):
            return QgsGeometry(geometry)
        shapes = []
        if layer.brushStyle() != Qt.BrushStyle.NoBrush:
            shapes.append(QgsGeometry(geometry))
        if layer.strokeStyle() != Qt.PenStyle.NoPen:
            width = self._length(layer, "StrokeWidth", layer.strokeWidth(), layer.strokeWidthUnit(),
                                 layer.strokeWidthMapUnitScale())
            shapes.append(boundary(geometry).buffer(max(width, self.pixel) / 2.0, SEGMENTS))
        return _union(shapes)

    def _half_width(self, symbol, feature):
        reach = None
        for layer in self._enabled_layers(symbol):
            if isinstance(layer, QgsGeometryGeneratorSymbolLayer):
                shape = self._generated_shape(layer, feature)
                value = _reach_from(feature.geometry(), shape)
            elif isinstance(layer, QgsSimpleLineSymbolLayer):
                if layer.penStyle() == Qt.PenStyle.NoPen:
                    continue
                width, offset = self._stroke_size(layer)
                value = abs(offset) + width / 2.0
            else:
                value = self._reach(layer)
            if value is not None:
                reach = max(reach or 0.0, value)
        return reach

    # -- marcadores -------------------------------------------------------------------
    def _marker_shape(self, symbol, geometry, feature):
        outline = self._silhouette(symbol, feature)
        if outline is None:
            return None
        shapes = []
        points = geometry if geometry.type() == POINT else geometry.centroid()
        for vertex in points.vertices():
            shape = QgsGeometry(outline)
            shape.translate(vertex.x(), vertex.y())
            shapes.append(shape)
        return _union(shapes)

    def _silhouette(self, symbol, feature):
        """Silueta del marcador en unidades de mapa, con el punto en (0, 0)."""
        box = symbol.bounds(QPointF(0, 0), self._context, feature)
        # Los efectos de dibujo (sombra, resplandor) se salen del rectángulo que declara el símbolo.
        pad = 3 + int(0.25 * max(box.width(), box.height()))
        columns, rows = int(box.width()) + 2 * pad + 1, int(box.height()) + 2 * pad + 1
        if max(columns, rows) > MAX_PIXELS:
            raise ValueError(tr("Un símbolo mide más de medio metro a la escala de referencia: revisa la escala "
                             "o las unidades del tamaño."))
        origin = QPointF(pad - box.left(), pad - box.top())
        image = QImage(columns, rows, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._context.setPainter(painter)
        try:
            symbol.renderPoint(origin, feature, self._context)
        finally:
            painter.end()
            self._context.setPainter(self._painter)
        bits = image.constBits()
        bits.setsize(image.bytesPerLine() * rows)
        alpha = np.frombuffer(bits, dtype=np.uint32).reshape(rows, image.bytesPerLine() // 4) >> 24
        key = hashlib.sha1(alpha.tobytes() + repr((columns, origin.x(), origin.y())).encode()).hexdigest()  # nosec B324
        if key not in self._silhouettes:
            self._silhouettes[key] = _trace(alpha, origin, self.pixel)
        return self._silhouettes[key]


def _trace(alpha, origin, pixel):
    """Polígono de los píxeles pintados. El umbral es relativo: un símbolo transparente también cuenta."""
    peak = int(alpha.max())
    if peak == 0:
        return None
    painted = alpha * 2 >= peak
    runs = []
    for row in range(painted.shape[0]):
        edges = np.flatnonzero(np.diff(np.concatenate(([0], painted[row].astype(np.int8), [0]))))
        top, bottom = (origin.y() - row) * pixel, (origin.y() - row - 1) * pixel
        for start, end in zip(edges[::2], edges[1::2]):
            runs.append(QgsGeometry.fromRect(QgsRectangle(
                (float(start) - origin.x()) * pixel, bottom, (float(end) - origin.x()) * pixel, top)))
    outline = QgsGeometry.unaryUnion(runs)
    smooth = outline.simplify(0.75 * pixel)  # quita los escalones de los píxeles
    return outline if smooth.isEmpty() else smooth


def _reach_from(line, shape):
    if shape is None:
        return None
    return max((line.distance(QgsGeometry(vertex.clone())) for vertex in shape.vertices()), default=None)


def _union(shapes):
    shapes = [shape for shape in shapes if shape is not None and not shape.isEmpty()]
    if not shapes:
        return None
    return shapes[0] if len(shapes) == 1 else QgsGeometry.unaryUnion(shapes)
