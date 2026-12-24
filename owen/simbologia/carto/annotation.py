"""Convertir etiquetas en anotación: textos sueltos que se mueven y editan uno por uno.

Se etiqueta el mapa a una escala («Convert Labels To Annotation» de ArcGIS Pro) y cada etiqueta colocada pasa a una
capa de anotación nativa de QGIS, con esa escala como referencia: el texto crece y se encoge con el mapa.
"""

import math

from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtGui import QImage, QPainter
from qgis.core import (
    QgsAnnotationLayer, QgsAnnotationPointTextItem, QgsLabelingEngineSettings, QgsLineString,
    QgsMapRendererCustomPainterJob, QgsMapSettings, QgsPalLayerSettings, QgsPoint, QgsPointXY, QgsProject,
    QgsRenderContext, QgsTextRenderer,
)
from ..i18n import tr

try:
    from qgis.core import QgsAnnotationLineTextItem
except ImportError:  # versiones de QGIS sin texto sobre línea
    QgsAnnotationLineTextItem = None

DPI = 96.0
MAX_PIXELS = 20000  # lado máximo del mapa que se etiqueta de una vez


class AnnotationError(ValueError):
    pass


def map_settings(layers, extent, crs, scale):
    """Mapa con ``extent`` a la escala pedida."""
    if scale <= 0:
        raise AnnotationError(tr("La escala de conversión debe ser mayor que cero."))
    settings = QgsMapSettings()
    settings.setDestinationCrs(crs)
    settings.setTransformContext(QgsProject.instance().transformContext())
    settings.setOutputDpi(DPI)
    settings.setLayers(layers)
    settings.setExtent(extent)
    settings.setOutputSize(QSize(1000, max(1, round(1000 * extent.height() / extent.width()))))
    factor = settings.scale() / scale
    width, height = extent.width(), extent.height()
    size = QSize(max(1, math.ceil(1000 * factor)), max(1, math.ceil(1000 * factor * height / width)))
    if max(size.width(), size.height()) > MAX_PIXELS:
        raise AnnotationError(tr("La extensión es demasiado grande para esa escala: acerca el mapa o usa una escala menor."))
    settings.setOutputSize(size)
    settings.setExtent(extent)
    return settings


def place_labels(settings, unplaced=False):
    """Etiqueta el mapa y devuelve sus posiciones (``QgsLabelPosition``), sin los diagramas."""
    engine = QgsLabelingEngineSettings(settings.labelingEngineSettings())
    flag = getattr(QgsLabelingEngineSettings, "CollectUnplacedLabels", None)
    if flag is None:
        from qgis.core import Qgis

        flag = Qgis.LabelingFlag.CollectUnplacedLabels
    engine.setFlag(flag, unplaced)
    settings.setLabelingEngineSettings(engine)
    # El etiquetado sale de un dibujo; la imagen no se usa, así que basta un píxel.
    image = QImage(1, 1, QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    try:
        job = QgsMapRendererCustomPainterJob(settings, painter)
        job.renderSynchronously()
        results = job.takeLabelingResults()
    finally:
        painter.end()
    return [label for label in results.allLabels() if not label.isDiagram] if results is not None else []


def _property(name):
    return getattr(getattr(QgsPalLayerSettings, "Property", QgsPalLayerSettings), name)


class _Formats:
    """Formato de texto de cada etiqueta, con el tamaño y el color que dependan de la entidad."""

    def __init__(self, layer, settings, notes):
        self.layer, self.notes = layer, notes
        self.context = QgsRenderContext.fromMapSettings(settings)
        self.context.expressionContext().appendScopes([layer.createExpressionContextScope()])

    def get(self, label):
        rules = self.layer.labeling().settings(label.providerID)
        text_format = rules.format()
        properties = rules.dataDefinedProperties()
        followed = {_property("Size"), _property("Color")}
        active = [key for key in properties.propertyKeys() if properties.isActive(key)]
        inner = text_format.dataDefinedProperties()
        if any(key in followed for key in active) or inner.hasActiveProperties():
            feature = self.layer.getFeature(label.featureId)
            self.context.expressionContext().setFeature(feature)
            text_format.updateDataDefinedProperties(self.context)
            expression = self.context.expressionContext()
            size, valid = properties.valueAsDouble(_property("Size"), expression, text_format.size())
            if valid:
                text_format.setSize(size)
            color, valid = properties.valueAsColor(_property("Color"), expression, text_format.color())
            if valid:
                text_format.setColor(color)
        if any(key not in followed and not _is_placement(key) for key in active):
            self.notes.add(tr("«{name}»: solo se conservan el tamaño y el color que dependen de un campo").format(name=self.layer.name()))
        if rules.callout() is not None and rules.callout().enabled():
            self.notes.add(tr("«{name}»: las líneas guía no se convierten").format(name=self.layer.name()))
        return text_format, rules


_PLACEMENT = ("PositionX", "PositionY", "LabelRotation", "Hali", "Vali", "LabelDistance", "OffsetXY", "OffsetQuad",
              "PositionPoint", "Priority", "ZIndex", "Show", "AlwaysShow", "MinimumScale", "MaximumScale", "RepeatDistance",
              "MultiLineWrapChar", "AutoWrapLength")


def _is_placement(key):
    """Propiedades que ya actuaron al colocar la etiqueta: no hay nada que perder."""
    return any(hasattr(QgsPalLayerSettings, n) and _property(n) == key for n in _PLACEMENT)


def _alignment(rules):
    name = str(getattr(rules.multilineAlign, "name", rules.multilineAlign))
    if name.endswith("Center") or name == "1":
        return Qt.AlignmentFlag.AlignHCenter, 0.5
    if name.endswith("Right") or name == "2":
        return Qt.AlignmentFlag.AlignRight, 1.0
    return Qt.AlignmentFlag.AlignLeft, 0.0


def _along(start, end, part):
    return QgsPointXY(start.x() + (end.x() - start.x()) * part, start.y() + (end.y() - start.y()) * part)


def _turn():
    """1, o −1 donde las anotaciones giran al revés que las etiquetas (QGIS 3.28). Se averigua dibujando un texto inclinado."""
    if _TURN:
        return _TURN[0]
    from qgis.core import QgsCoordinateReferenceSystem, QgsRectangle
    layer = QgsAnnotationLayer("giro", QgsAnnotationLayer.LayerOptions(QgsProject.instance().transformContext()))
    layer.setCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
    item = QgsAnnotationPointTextItem("HHHHHH", QgsPointXY(50, 50))
    item.setAngle(45)
    layer.addItem(item)
    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setDestinationCrs(layer.crs())
    settings.setExtent(QgsRectangle(0, 0, 100, 100))
    settings.setOutputSize(QSize(200, 200))
    image = QImage(200, 200, QImage.Format.Format_ARGB32)
    image.fill(0)                       # negro transparente; el mapa pinta el fondo blanco
    painter = QPainter(image)
    QgsMapRendererCustomPainterJob(settings, painter).renderSynchronously()
    painter.end()
    up = sum(255 - image.pixelColor(x, y).red() for x in range(105, 200, 2) for y in range(0, 90, 2))
    down = sum(255 - image.pixelColor(x, y).red() for x in range(105, 200, 2) for y in range(110, 200, 2))
    if up == down:                      # no se dibujó nada: lo normal, y se vuelve a probar la próxima vez
        return 1
    _TURN.append(1 if down > up else -1)
    return _TURN[0]


_TURN = []


def _straight_item(label, text_format, rules, context):
    corners = label.cornerPoints  # abajo izq., abajo der., arriba der., arriba izq.
    alignment, part = _alignment(rules)
    # QGIS ancla el texto en su línea base y la etiqueta en el borde inferior de su caja.
    height = corners[0].distance(corners[3])
    descent = QgsTextRenderer.fontMetrics(context, text_format).descent() * context.mapToPixel().mapUnitsPerPixel()
    lift = descent / height if height else 0
    base = _along(_along(corners[0], corners[3], lift), _along(corners[1], corners[2], lift), part)
    item = QgsAnnotationPointTextItem(label.labelText, base)
    item.setAlignment(alignment)
    item.setAngle(label.rotation * _turn())
    return item


def _curved_item(labels, text_format, context):
    """Texto sobre la línea que siguen las letras de una etiqueta curva."""
    descent = QgsTextRenderer.fontMetrics(context, text_format).descent() * context.mapToPixel().mapUnitsPerPixel()
    points = []
    for label in labels:
        corners = label.cornerPoints
        height = corners[0].distance(corners[3])
        lift = descent / height if height else 0
        points.append(_along(corners[0], corners[3], lift))
    points.append(_along(corners[1], corners[2], lift))
    # Un poco más larga: si el texto no cabe por un redondeo, QGIS no lo dibuja.
    last, before = points[-1], points[-2]
    points.append(_along(before, last, 1.5))
    return QgsAnnotationLineTextItem(labels[0].labelText, QgsLineString([QgsPoint(p) for p in points]))


def convert_labels(layers, extent, crs, scale, convert=None, unplaced=False):
    """Capas de anotación con las etiquetas de ``convert`` (o de todas las ``layers``) a la escala ``scale``.

    ``layers`` son las del mapa, de arriba hacia abajo: todas participan al colocar. Devuelve ``(capas, avisos)``; con
    ``unplaced`` las etiquetas que no cupieron van en capas aparte, «… (sin colocar)».
    """
    wanted = [layer for layer in (convert or layers) if getattr(layer, "labelsEnabled", None) and layer.labelsEnabled()
              and layer.labeling() is not None]
    if not wanted:
        raise AnnotationError(tr("Ninguna de las capas elegidas tiene etiquetas activas."))
    settings = map_settings(list(layers), extent, crs, scale)
    context = QgsRenderContext.fromMapSettings(settings)
    labels = {}
    for label in place_labels(settings, unplaced):
        labels.setdefault((label.layerID, label.isUnplaced), []).append(label)
    result, notes = [], set()
    for layer in wanted:
        formats = _Formats(layer, settings, notes)
        for missing in (False, True):
            group = labels.get((layer.id(), missing), [])
            if not group:
                continue
            title = tr("{name} anotación").format(name=layer.name()) + (tr(" (sin colocar)") if missing else "")
            target = QgsAnnotationLayer(title, QgsAnnotationLayer.LayerOptions(settings.transformContext()))
            target.setCrs(crs)
            for pieces in _grouped(group):
                text_format, rules = formats.get(pieces[0])
                if len(pieces) > 1 and QgsAnnotationLineTextItem is not None:
                    item = _curved_item(pieces, text_format, context)
                else:
                    if len(pieces) > 1:
                        notes.add(tr("«{name}»: las etiquetas curvas quedaron rectas (tu QGIS no admite texto curvo en anotaciones)").format(name=layer.name()))
                    item = _straight_item(pieces[len(pieces) // 2], text_format, rules, context)
                item.setFormat(text_format)
                item.setUseSymbologyReferenceScale(True)
                item.setSymbologyReferenceScale(scale)
                target.addItem(item)
            result.append(target)
    if not result:
        raise AnnotationError(tr("A la escala 1:{scale:g} no se colocó ninguna etiqueta en esa extensión.").format(scale=scale))
    return result, sorted(notes)


def _grouped(labels):
    """Junta las letras de cada etiqueta curva; las demás van solas."""
    groups = {}
    for position, label in enumerate(labels):
        key = ("curva", label.groupedLabelId) if label.groupedLabelId else ("sola", position)
        groups.setdefault(key, []).append(label)
    return list(groups.values())
