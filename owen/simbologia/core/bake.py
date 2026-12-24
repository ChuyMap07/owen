"""Mezclas que QGIS no puede dibujar en vivo (Luminosidad, Color, Tono, Saturación y recorte) y viñeta.

Qt no tiene esos modos, así que se dibujan las dos capas por separado, se mezclan píxel a píxel con las fórmulas del
W3C (Compositing and Blending) y el resultado se guarda en un GeoTIFF. Es una foto: no cambia si cambian las capas.
"""

import numpy as np
from qgis.PyQt.QtCore import QPointF, QSize, Qt
from qgis.PyQt.QtGui import QColor, QImage
from qgis.core import (
    Qgis,
    QgsFillSymbol,
    QgsGradientColorRamp,
    QgsGradientFillSymbolLayer,
    QgsGradientStop,
    QgsInvertedPolygonRenderer,
    QgsMapRendererSequentialJob,
    QgsMapSettings,
    QgsRasterLayer,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
)
from ..compat import symbol_of
from ..i18n import tr

LUMINOSITY, COLOR, HUE, SATURATION, CUT = "luminosidad", "color", "tono", "saturacion", "recorte"
MODES = {
    LUMINOSITY: (tr("Luminosidad"), tr("Luz de la capa activa con los colores de la de abajo.")),
    COLOR: (tr("Color"), tr("Colores de la capa activa con la luz de la de abajo.")),
    HUE: (tr("Tono"), tr("Solo el tono de la capa activa.")),
    SATURATION: (tr("Saturación"), tr("Solo la saturación de la capa activa.")),
    CUT: (tr("Recortar (Destination Out)"), tr("La capa activa borra a la de abajo.")),
}
MAX_PIXELS = 6000


class BakeError(Exception):
    """Error de datos del usuario (se muestra tal cual)."""


def _lum(rgb):
    return rgb @ np.array([0.3, 0.59, 0.11])


def _set_lum(rgb, target):
    """Desplaza la luminosidad y recorta hacia el gris sin cambiar el tono."""
    rgb = rgb + (target - _lum(rgb))[..., None]
    light = _lum(rgb)[..., None]
    low, high = rgb.min(axis=-1, keepdims=True), rgb.max(axis=-1, keepdims=True)
    with np.errstate(divide="ignore", invalid="ignore"):
        rgb = np.where(low < 0, light + (rgb - light) * light / (light - low), rgb)
        rgb = np.where(high > 1, light + (rgb - light) * (1 - light) / (high - light), rgb)
    return np.clip(rgb, 0, 1)


def _sat(rgb):
    return rgb.max(axis=-1) - rgb.min(axis=-1)


def _set_sat(rgb, target):
    low, span = rgb.min(axis=-1, keepdims=True), _sat(rgb)[..., None]
    return np.where(span > 0, (rgb - low) / np.where(span > 0, span, 1), 0) * target[..., None]


def mix(bottom, top, mode):
    """Mezcla dos matrices RGBA (0-1, sin premultiplicar) y devuelve otra."""
    back, front = bottom[..., :3], top[..., :3]
    alpha_back, alpha_front = bottom[..., 3:], top[..., 3:]
    if mode == CUT:
        return np.concatenate([back, alpha_back * (1 - alpha_front)], axis=-1)
    if mode == LUMINOSITY:
        blended = _set_lum(back, _lum(front))
    elif mode == COLOR:
        blended = _set_lum(front, _lum(back))
    elif mode == HUE:
        blended = _set_lum(_set_sat(front, _sat(back)), _lum(back))
    elif mode == SATURATION:
        blended = _set_lum(_set_sat(back, _sat(front)), _lum(back))
    else:
        raise BakeError(tr("Modo de mezcla desconocido: %s") % mode)
    alpha = alpha_front + alpha_back * (1 - alpha_front)
    color = (alpha_front * (1 - alpha_back) * front + alpha_front * alpha_back * blended
             + (1 - alpha_front) * alpha_back * back)
    return np.concatenate([color / np.where(alpha > 0, alpha, 1), alpha], axis=-1)


def render_layer(layer, extent, crs, width, height):
    """Dibujo de una capa sola, sin fondo, como matriz RGBA 0-1."""
    clone = layer.clone()  # la mezcla propia de la capa no debe contar dos veces
    clone.setBlendMode(type(layer.blendMode())(0))
    settings = QgsMapSettings()
    settings.setLayers([clone])
    settings.setDestinationCrs(crs)
    settings.setExtent(extent)
    settings.setOutputSize(QSize(width, height))
    settings.setBackgroundColor(QColor(0, 0, 0, 0))
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    if job.errors():
        raise BakeError(tr("No se pudo dibujar «%s»: %s") % (layer.name(), job.errors()[0].message))
    image = job.renderedImage().convertToFormat(QImage.Format.Format_RGBA8888)
    bits = image.constBits()
    bits.setsize(image.bytesPerLine() * image.height())
    pixels = np.frombuffer(bytes(bits), dtype=np.uint8).reshape(image.height(), -1)[:, :image.width() * 4]
    return pixels.reshape(image.height(), image.width(), 4).astype("float32") / 255.0


def bake(top, bottom, mode, extent, crs, width, height, path):
    """Mezcla ``top`` sobre ``bottom`` en ``extent`` y guarda un GeoTIFF RGBA. Devuelve la capa."""
    from osgeo import gdal

    if mode not in MODES:
        raise BakeError(tr("Modo de mezcla desconocido: %s") % mode)
    if top is None or bottom is None or top.id() == bottom.id():
        raise BakeError(tr("Elige como fondo una capa distinta de la activa."))
    if extent.isEmpty() or width < 1 or height < 1:
        raise BakeError(tr("La extensión del mapa está vacía."))
    if not str(path).lower().endswith((".tif", ".tiff")):
        path = str(path) + ".tif"
    scale = min(1.0, MAX_PIXELS / max(width, height))
    width, height = max(1, int(width * scale)), max(1, int(height * scale))
    result = mix(render_layer(bottom, extent, crs, width, height), render_layer(top, extent, crs, width, height), mode)
    pixels = np.round(result * 255).astype(np.uint8)
    dataset = gdal.GetDriverByName("GTiff").Create(str(path), width, height, 4, gdal.GDT_Byte,
                                                   ["COMPRESS=DEFLATE", "TILED=YES", "PHOTOMETRIC=RGB", "ALPHA=YES"])
    if dataset is None:
        raise BakeError(tr("No se pudo escribir %s.") % path)
    dataset.SetGeoTransform((extent.xMinimum(), extent.width() / width, 0, extent.yMaximum(), 0, -extent.height() / height))
    dataset.SetProjection(crs.toWkt())
    for index in range(4):
        dataset.GetRasterBand(index + 1).WriteArray(pixels[..., index])
    dataset.FlushCache()
    dataset = None
    layer = QgsRasterLayer(str(path), tr("%s: %s sobre %s") % (MODES[mode][0], top.name(), bottom.name()))
    if not layer.isValid():
        raise BakeError(tr("No se pudo abrir el resultado: %s") % path)
    return layer


def vignette_layer(crs, color="#000000", strength=0.6):
    """Capa que oscurece (o aclara) las orillas de la vista, en el mapa y en la composición.

    Es una capa vacía de polígonos con el renderizador invertido: siempre cubre la extensión visible.
    """
    layer = QgsVectorLayer("Polygon?crs=%s" % crs.authid() if crs.authid() else "Polygon", tr("Viñeta"), "memory")
    if not crs.authid():
        layer.setCrs(crs)
    clear, edge = QColor(color), QColor(color)
    clear.setAlphaF(0.0)
    edge.setAlphaF(max(0.0, min(1.0, strength)))
    middle = QColor(color)
    middle.setAlphaF(edge.alphaF() * 0.35)
    fill = QgsGradientFillSymbolLayer()
    fill.setGradientColorType(Qgis.GradientColorSource.ColorRamp)
    fill.setColorRamp(QgsGradientColorRamp(clear, edge, False, [QgsGradientStop(0.5, clear), QgsGradientStop(0.78, middle)]))
    fill.setGradientType(Qgis.GradientType.Radial)
    fill.setCoordinateMode(Qgis.SymbolCoordinateReference.Feature)
    fill.setReferencePoint1(QPointF(0.5, 0.5))
    fill.setReferencePoint2(QPointF(1.0, 1.0))
    layer.setRenderer(QgsInvertedPolygonRenderer(QgsSingleSymbolRenderer(symbol_of(QgsFillSymbol, [fill]))))
    return layer
