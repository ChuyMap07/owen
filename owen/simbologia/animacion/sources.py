"""Crear fotogramas clave desde la vista, los marcadores, una línea o el controlador temporal."""

import math

from qgis.PyQt.QtCore import QDateTime
from qgis.core import (
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsDateTimeRange,
    QgsExpression,
    QgsExpressionContext,
    QgsExpressionContextUtils,
    QgsGeometry,
    QgsPointXY,
    QgsProject,
    QgsRectangle,
)

from .model import APPEND_TIME, FIXED, HOP, LINEAR, STEPPED, AnimationError, Keyframe
from .i18n import tr

MAX_KEYFRAMES = 500


def to_seconds(moment):
    return moment.toMSecsSinceEpoch() / 1000.0 if moment is not None and moment.isValid() else None


def to_datetime(seconds):
    return QDateTime.fromMSecsSinceEpoch(int(round(seconds * 1000))).toUTC()


def time_range(begin, end):
    return QgsDateTimeRange(to_datetime(begin), to_datetime(end), True, begin == end)


def layer_opacity(layer):
    """Opacidad de una capa vectorial (``opacity``) o ráster (en su renderizador)."""
    return float(layer.opacity())


def layer_states(project=None):
    """``{id: opacidad}`` de todas las capas del proyecto; 0 si están apagadas."""
    root = (project or QgsProject.instance()).layerTreeRoot()
    return {
        node.layerId(): layer_opacity(node.layer()) if node.isVisible() else 0.0
        for node in root.findLayers()
        if node.layer() is not None
    }


def _reproject(x, y, width, source, target):
    """Centro y ancho de la vista en otro SRC."""
    if source == target or not source.isValid() or not target.isValid():
        return x, y, width
    transform = QgsCoordinateTransform(source, target, QgsProject.instance())
    center = transform.transform(QgsPointXY(x, y))
    left, right = (transform.transform(QgsPointXY(x + side * width / 200, y)) for side in (-1, 1))
    return center.x(), center.y(), 100 * math.hypot(right.x() - left.x(), right.y() - left.y())


def capture(canvas, crs=""):
    """La vista actual del mapa como fotograma, en el SRC de la animación."""
    settings = canvas.mapSettings()
    extent = settings.extent()
    if extent.isEmpty() or not extent.isFinite():
        raise AnimationError(tr("El mapa está vacío: agrega una capa y acércate a la zona de interés."))
    center = extent.center()
    x, y, width = center.x(), center.y(), extent.width()
    if crs:
        x, y, width = _reproject(x, y, width, settings.destinationCrs(), QgsCoordinateReferenceSystem(crs))
    keyframe = Keyframe(0.0, x, y, width, settings.rotation(), layers=layer_states())
    if settings.isTemporal():
        moment = settings.temporalRange()
        keyframe.begin, keyframe.end = to_seconds(moment.begin()), to_seconds(moment.end())
    return keyframe


def go_to(canvas, keyframe, crs):
    """Pone la cámara y el tiempo del fotograma en el mapa (no toca la visibilidad de las capas)."""
    settings = canvas.mapSettings()
    extent = settings.extent()
    x, y, width = _reproject(keyframe.x, keyframe.y, keyframe.width, QgsCoordinateReferenceSystem(crs),
                             settings.destinationCrs())
    height = width * extent.height() / extent.width() if extent.width() > 0 else width
    canvas.setRotation(keyframe.rotation)
    canvas.setExtent(QgsRectangle(x - width / 2, y - height / 2, x + width / 2, y + height / 2))
    if keyframe.begin is not None and keyframe.end is not None:
        canvas.setTemporalRange(time_range(keyframe.begin, keyframe.end))
    canvas.refresh()


def bookmarks(project=None):
    """Marcadores espaciales del proyecto y del usuario."""
    project = project or QgsProject.instance()
    return list(project.bookmarkManager().bookmarks()) + list(QgsApplication.bookmarkManager().bookmarks())


def from_bookmarks(animation, items, layers=None, tour=False, gap=APPEND_TIME):
    """Recorrido por marcadores. ``tour``: con salto y dos segundos de pausa en cada uno, como en ArcGIS Pro."""
    if not items:
        raise AnimationError(tr("No hay marcadores espaciales. Créalos en Ver → Nuevo marcador espacial."))
    target = QgsCoordinateReferenceSystem(animation.crs)
    for item in items:
        rectangle = item.extent()
        transform = QgsCoordinateTransform(rectangle.crs(), target, QgsProject.instance())
        extent = transform.transformBoundingBox(rectangle)
        if extent.width() <= 0:
            raise AnimationError(tr("El marcador «{name}» no tiene extensión.").format(name=item.name()))
        center = extent.center()
        rotation = float(item.rotation()) if hasattr(item, "rotation") else 0.0
        animation.append(
            Keyframe(0.0, center.x(), center.y(), extent.width(), rotation, layers=dict(layers or {}),
                     name=item.name(), camera=HOP if tour else FIXED),
            gap,
        )
        if tour:
            animation.append_hold()


def from_line(animation, geometry, crs, width, layers=None, duration=10.0, follow_heading=False):
    """Un fotograma por vértice, con transición lineal y velocidad constante."""
    line = QgsGeometry(geometry)
    if line.isMultipart():
        merged = line.mergeLines()
        parts = merged.asGeometryCollection() if merged.isMultipart() else [merged]
        line = max(parts, key=lambda part: part.length())
    target = QgsCoordinateReferenceSystem(animation.crs)
    line.transform(QgsCoordinateTransform(crs, target, QgsProject.instance()))
    points = []
    for point in line.vertices():
        if not points or (point.x(), point.y()) != points[-1]:
            points.append((point.x(), point.y()))
    if len(points) < 2:
        raise AnimationError(tr("La línea necesita al menos dos vértices distintos."))
    if len(points) > MAX_KEYFRAMES:
        raise AnimationError(tr("La línea tiene {points} vértices (máximo {MAX_KEYFRAMES}). Simplifícala antes.").format(points=len(points), MAX_KEYFRAMES=MAX_KEYFRAMES))
    lengths = [math.dist(a, b) for a, b in zip(points, points[1:])]
    total = sum(lengths)
    for index, (x, y) in enumerate(points):
        rotation = 0.0
        if follow_heading:
            (x0, y0), (x1, y1) = points[index : index + 2] if index < len(points) - 1 else points[-2:]
            rotation = -math.degrees(math.atan2(x1 - x0, y1 - y0)) % 360.0
        gap = duration * lengths[index - 1] / total if index else APPEND_TIME
        animation.append(
            Keyframe(0.0, x, y, width, rotation, layers=dict(layers or {}), name=tr("Vértice {v}").format(v=index + 1), camera=LINEAR),
            gap,
        )


def from_temporal_controller(animation, controller, base, step=0.5):
    """Un fotograma por paso del controlador temporal, con la vista de ``base`` y transición escalonada."""
    count = controller.totalFrameCount()
    extents = controller.temporalExtents()
    if count < 1 or not extents.begin().isValid():
        raise AnimationError(tr("Configura antes el rango y el paso en el panel Controlador temporal de QGIS."))
    if count > MAX_KEYFRAMES:
        raise AnimationError(tr("El controlador temporal tiene {count} pasos (máximo {MAX_KEYFRAMES}). Usa un paso mayor.").format(count=count, MAX_KEYFRAMES=MAX_KEYFRAMES))
    for index in range(count):
        moment = controller.dateTimeRangeForFrameNumber(index)
        animation.append(
            Keyframe(0.0, base.x, base.y, base.width, base.rotation, to_seconds(moment.begin()),
                     to_seconds(moment.end()), dict(base.layers), moment.begin().toString("yyyy-MM-dd hh:mm"),
                     camera=LINEAR, time_transition=STEPPED),
            step,
        )
    if count > 1:
        animation.append_hold(step)  # el último paso también se ve


def from_range(animation, layer, field, base, count=10, step=0.5, cumulative=False, smooth=False):
    """Intervalo que avanza por los valores de un campo, como los pasos del control deslizante de intervalo.

    Divide los valores en ``count`` tramos iguales. ``cumulative`` deja lo ya mostrado; ``smooth`` avanza sin saltos.
    """
    low, high = _limits(layer, field)
    if not 2 <= count <= MAX_KEYFRAMES:
        raise AnimationError(tr("Los pasos deben estar entre 2 y {MAX_KEYFRAMES}.").format(MAX_KEYFRAMES=MAX_KEYFRAMES))
    current = {"layer": layer.id(), "field": field}
    if animation.range and animation.range != current and any(k.low is not None for k in animation.keyframes):
        raise AnimationError(tr("La animación ya usa el intervalo de otro campo. Quítalo antes de crear uno nuevo."))
    animation.range = current
    for keyframe in animation.keyframes:  # las vistas anteriores muestran todo
        if keyframe.low is None:
            keyframe.low, keyframe.high = low, high
    size = (high - low) / count
    for index in range(count):
        start = low if cumulative else low + index * size
        stop = high if index == count - 1 else low + (index + 1) * size
        animation.append(
            Keyframe(0.0, base.x, base.y, base.width, base.rotation, base.begin, base.end, dict(base.layers),
                     f"{start:g} a {stop:g}", camera=LINEAR, low=start, high=stop,
                     range_transition=LINEAR if smooth else STEPPED),
            step,
        )
    animation.append_hold(step)


def _limits(layer, field):
    expression = QgsExpression(field)
    if expression.hasParserError():
        raise AnimationError(tr("La expresión no es válida: {parserErrorString}").format(parserErrorString=expression.parserErrorString()))
    context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    expression.prepare(context)
    values = []
    for feature in layer.getFeatures():
        context.setFeature(feature)
        value = expression.evaluate(context)
        try:
            values.append(float(value))
        except (TypeError, ValueError):  # nulos y textos no entran en el intervalo
            continue
    values = [value for value in values if math.isfinite(value)]
    if not values or min(values) == max(values):
        raise AnimationError(tr("El campo necesita al menos dos valores numéricos distintos."))
    return min(values), max(values)


def ordered(layer, expression=""):
    """Entidades seleccionadas, ordenadas por un campo o expresión (o por su identificador)."""
    features = sorted(layer.selectedFeatures(), key=lambda feature: feature.id())
    if not expression:
        return features
    parsed = QgsExpression(expression)
    if parsed.hasParserError():
        raise AnimationError(tr("La expresión no es válida: {parserErrorString}").format(parserErrorString=parsed.parserErrorString()))
    context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    keys = {}
    for feature in features:
        context.setFeature(feature)
        keys[feature.id()] = parsed.evaluate(context)
    try:
        return sorted(features, key=lambda feature: keys[feature.id()])
    except TypeError as error:
        raise AnimationError(tr("No se puede ordenar: el campo tiene valores vacíos o de distinto tipo.")) from error
