"""Dibuja un instante de la animación en una imagen, sin tocar el mapa ni el proyecto."""

import os

from qgis.PyQt.QtCore import QPointF, QRect, QRectF, QSize, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPolygonF
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsExpression,
    QgsExpressionContext,
    QgsExpressionContextScope,
    QgsExpressionContextUtils,
    QgsFeatureFilterProvider,
    QgsMapRendererCustomPainterJob,
    QgsMapSettings,
    QgsProject,
    QgsRectangle,
)

from .model import ARROW, ELLIPSE, RECTANGLE, AnimationError
from .sources import layer_states, time_range
from .i18n import tr

SECONDS_VARIABLE = "animacion_segundos"


class RangeFilter(QgsFeatureFilterProvider):
    """Deja solo las entidades de una capa cuyo valor está entre dos límites, incluidos. No cambia la capa."""

    def __init__(self, layer_id, field, low, high):
        super().__init__()
        self.arguments = (layer_id, field, low, high)

    def filterFeatures(self, layer, request):  # noqa: N802 - API de QGIS (4.0 pasa el id en vez de la capa)
        layer_id, field, low, high = self.arguments
        if (layer if isinstance(layer, str) else layer.id()) == layer_id:
            request.combineFilterExpression(f"({field}) >= {low!r} AND ({field}) <= {high!r}")

    def isFilterThreadSafe(self):  # noqa: N802 - API de QGIS
        return True

    def layerAttributes(self, layer, attributes):  # noqa: N802 - API de QGIS
        return attributes

    def clone(self):
        return RangeFilter(*self.arguments)


class FrameRenderer:
    """``base`` es la configuración del mapa en pantalla: de ahí salen las capas, el fondo y la resolución."""

    def __init__(self, animation, base, size, fps, project=None):
        self.animation, self.fps = animation, fps
        self.project = project or QgsProject.instance()
        self.base = QgsMapSettings(base)
        self.size = QSize(int(size[0]), int(size[1]))
        self.images = {}
        if self.size.width() < 16 or self.size.height() < 16:
            raise AnimationError(tr("El tamaño del video es demasiado pequeño."))
        for overlay in animation.overlays:
            if overlay.image and overlay.image not in self.images:
                picture = QImage(overlay.image)
                if picture.isNull():
                    raise AnimationError(tr("No se pudo abrir la imagen {basename}.").format(basename=os.path.basename(overlay.image)))
                self.images[overlay.image] = picture
        states = [k.layers for k in animation.keyframes]
        # Si las capas no cambian respecto al mapa se usan las suyas (incluye grupos dibujados como una sola capa)
        self.canvas_layers = all(state == layer_states(self.project) for state in states)

    def settings_at(self, time):
        view = self.animation.view_at(time)
        settings = QgsMapSettings(self.base)
        settings.setDestinationCrs(QgsCoordinateReferenceSystem(self.animation.crs))
        # Mismos milímetros por ancho de mapa que en pantalla: los símbolos y textos conservan su proporción
        settings.setOutputDpi(self.base.outputDpi() * self.size.width() / max(1, self.base.outputSize().width()))
        settings.setDevicePixelRatio(1)
        settings.setOutputSize(self.size)
        settings.setRotation(view.rotation)
        height = view.width * self.size.height() / self.size.width()
        settings.setExtent(QgsRectangle(view.x - view.width / 2, view.y - height / 2,
                                        view.x + view.width / 2, view.y + height / 2))
        if view.begin is not None and view.end is not None:
            settings.setIsTemporal(True)
            settings.setTemporalRange(time_range(view.begin, view.end))
        settings.setFrameRate(self.fps)
        settings.setCurrentFrame(int(round(time * self.fps)))
        context = QgsExpressionContext()
        context.appendScope(QgsExpressionContextUtils.globalScope())
        context.appendScope(QgsExpressionContextUtils.projectScope(self.project))
        context.appendScope(QgsExpressionContextUtils.mapSettingsScope(settings))
        scope = QgsExpressionContextScope(tr("Animación"))
        scope.setVariable(SECONDS_VARIABLE, float(time))
        if view.low is not None and view.high is not None:
            scope.setVariable("animacion_desde", view.low)
            scope.setVariable("animacion_hasta", view.high)
        scope.setVariable("frame_number", int(round(time * self.fps)))
        context.appendScope(scope)
        settings.setExpressionContext(context)
        return settings, view

    def _layers(self, view):
        if self.canvas_layers:
            return list(self.base.layers()), {}
        order = self.project.layerTreeRoot().layerOrder()
        current = layer_states(self.project)
        opacity = {layer.id(): view.layers.get(layer.id(), current.get(layer.id(), 0.0)) for layer in order}
        return [layer for layer in order if opacity[layer.id()] > 0.001], opacity

    def image_at(self, time):
        settings, view = self.settings_at(time)
        layers, opacity = self._layers(view)
        settings.setLayers(layers)
        image = QImage(self.size, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(settings.backgroundColor())
        image.setDotsPerMeterX(int(settings.outputDpi() / 0.0254))
        image.setDotsPerMeterY(int(settings.outputDpi() / 0.0254))
        previous = [(layer, layer.opacity(), layer.blockSignals(True)) for layer in layers if layer.id() in opacity]
        hidden = view.swipe / 100.0 if self.animation.swipe else 0.0
        swiped = self.animation.swipe.get("layer")
        painter = QPainter(image)
        try:
            for layer, _, _ in previous:
                layer.setOpacity(opacity[layer.id()])
            if hidden > 0 and any(layer.id() == swiped for layer in layers):
                # El mapa sin la capa, y encima el mapa completo en la parte que aún no se barre
                rest = QgsMapSettings(settings)
                rest.setLayers([layer for layer in layers if layer.id() != swiped])
                self._draw_map(rest, painter, view)
                if hidden < 1:
                    whole = image.copy()
                    whole.fill(settings.backgroundColor())
                    second = QPainter(whole)
                    try:
                        self._draw_map(settings, second, view)
                    finally:
                        second.end()
                    painter.resetTransform()
                    kept = self._kept(hidden)
                    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
                    painter.drawImage(kept, whole, kept)
            else:
                self._draw_map(settings, painter, view)
        finally:
            for layer, value, blocked in previous:
                layer.setOpacity(value)
                layer.blockSignals(blocked)
            painter.end()
        self._draw_overlays(image, time, settings)
        return image

    def _draw_map(self, settings, painter, view):
        job = QgsMapRendererCustomPainterJob(settings, painter)
        active = self.animation.range
        # El filtro debe seguir vivo hasta que termine el dibujo
        limits = None
        if active and view.low is not None and view.high is not None:
            limits = RangeFilter(active["layer"], active["field"], view.low, view.high)
            job.setFeatureFilterProvider(limits)
        job.renderSynchronously()

    def _kept(self, hidden):
        """Parte de la imagen donde la capa del barrido se sigue viendo."""
        width, height = self.size.width(), self.size.height()
        side = self.animation.swipe.get("side", "Left")
        if side in ("Left", "Right"):
            cut = int(round(width * hidden))
            return QRect(cut if side == "Left" else 0, 0, width - cut, height)
        cut = int(round(height * hidden))
        return QRect(0, cut if side == "Top" else 0, width, height - cut)

    def _draw_overlays(self, image, time, settings):
        visible = [(o, o.opacity(time, self.animation.duration)) for o in self.animation.overlays]
        visible = [(overlay, opacity) for overlay, opacity in visible if opacity > 0]
        if not visible:
            return
        # En píxeles reales: las medidas de los textos salen del alto del cuadro
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        try:
            for overlay, opacity in visible:
                painter.setOpacity(opacity)
                pixels = self.size.height() * overlay.size / 100.0
                if overlay.image:
                    self._draw_image(painter, overlay, pixels)
                if overlay.shape:
                    self._draw_shape(painter, overlay, pixels)
                if overlay.text:
                    text = QgsExpression.replaceExpressionText(overlay.text, settings.expressionContext())
                    self._draw_text(painter, overlay, text, pixels)
        finally:
            painter.end()

    def _corner(self, overlay, width, height):
        if overlay.x is not None and overlay.y is not None:
            return (self.size.width() * overlay.x / 100 - width / 2, self.size.height() * overlay.y / 100 - height / 2)
        anchor = overlay.anchor
        margin = self.size.height() * 0.03
        row, column = anchor
        x = (margin, (self.size.width() - width) / 2, self.size.width() - width - margin)[column]
        y = (margin, (self.size.height() - height) / 2, self.size.height() - height - margin)[row]
        return x, y

    def _draw_image(self, painter, overlay, pixels):
        picture = self.images[overlay.image]
        width = pixels * picture.width() / picture.height()
        x, y = self._corner(overlay, width, pixels)
        painter.drawImage(QRectF(x, y, width, pixels), picture)

    def _draw_shape(self, painter, overlay, pixels):
        """``size`` es el alto (en la flecha, el largo) y ``width`` el ancho, en % del alto del cuadro."""
        wide = self.size.height() * overlay.width / 100
        line = max(1.0, self.size.height() * overlay.line / 100)
        box = {ARROW: (pixels, pixels), ELLIPSE: (wide, pixels), RECTANGLE: (wide, pixels)}.get(
            overlay.shape, (pixels, pixels))
        x, y = self._corner(overlay, *box)
        path = QPainterPath()
        if overlay.shape == ARROW:
            # La punta en el origen: el punto elegido es lo que la flecha señala
            head = min(pixels * 0.5, line * 4)
            path.addPolygon(QPolygonF([
                QPointF(*point) for point in (
                    (0, 0), (-head, head * 0.6), (-head, line / 2), (-pixels, line / 2), (-pixels, -line / 2),
                    (-head, -line / 2), (-head, -head * 0.6), (0, 0))
            ]))
        elif overlay.shape == RECTANGLE:
            path.addRect(QRectF(-box[0] / 2, -box[1] / 2, *box))
        else:
            path.addEllipse(QRectF(-box[0] / 2, -box[1] / 2, *box))
        painter.save()
        painter.translate(x + box[0] / 2, y + box[1] / 2)
        if overlay.shape == ARROW and (overlay.x is None or overlay.y is None):
            painter.rotate(overlay.rotation)
            painter.translate(pixels / 2, 0)  # sin punto elegido se centra en su esquina
        else:
            painter.rotate(overlay.rotation)
        color = QColor(overlay.color)
        if overlay.shape in (ARROW, "point"):
            if overlay.halo:
                painter.strokePath(path, QPen(QColor(overlay.halo), line * 0.8))
            painter.fillPath(path, color)
        else:
            if overlay.fill:
                painter.fillPath(path, QColor(overlay.fill))
            pen = QPen(color, line)
            pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            painter.strokePath(path, pen)
        painter.restore()

    def _draw_text(self, painter, overlay, text, pixels):
        font = QFont()
        font.setPixelSize(max(4, int(round(pixels))))
        font.setBold(True)
        metrics = QFontMetricsF(font)
        lines = text.split("\n")
        widths = [metrics.horizontalAdvance(line) for line in lines]
        x, y = self._corner(overlay, max(widths), metrics.height() * len(lines))
        path = QPainterPath()
        for index, line in enumerate(lines):
            shift = (max(widths) - widths[index]) * overlay.anchor[1] / 2
            path.addText(QPointF(x + shift, y + metrics.ascent() + index * metrics.height()), font, line)
        if overlay.halo:
            pen = QPen(QColor(overlay.halo), pixels * 0.16)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.strokePath(path, pen)
        painter.fillPath(path, QColor(overlay.color))
