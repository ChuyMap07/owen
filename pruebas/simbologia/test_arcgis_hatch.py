"""Achurado desplazado: como en ArcGIS Pro 3.4, el patrón entero se mueve (offsetX, offsetY) puntos."""

import pytest

SEPARATION = 20


def first_dark(rotation, dx, dy, along_x):
    """Posición (en puntos, módulo la separación aparente) de una línea sobre la fila o la columna central."""
    from qgis.core import (QgsFeature, QgsGeometry, QgsMapRendererSequentialJob, QgsMapSettings, QgsRectangle,
                           QgsSingleSymbolRenderer, QgsVectorLayer)
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core.cim import convert_symbol

    black = {"type": "CIMRGBColor", "values": [0, 0, 0, 100]}
    line = {"type": "CIMLineSymbol", "symbolLayers": [{"type": "CIMSolidStroke", "enable": True, "width": 2, "color": black}]}
    symbol = convert_symbol({"type": "CIMPolygonSymbol", "symbolLayers": [{
        "type": "CIMHatchFill", "enable": True, "separation": SEPARATION, "rotation": rotation, "offsetX": dx, "offsetY": dy,
        "lineSymbol": line}]}, [])
    layer = QgsVectorLayer("Polygon?crs=EPSG:32614", "a", "memory")
    feature = QgsFeature()
    feature.setGeometry(QgsGeometry.fromRect(QgsRectangle(0, 0, 100, 100)))
    layer.dataProvider().addFeature(feature)
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setExtent(QgsRectangle(0, 0, 100, 100))
    settings.setDestinationCrs(layer.crs())
    settings.setOutputSize(QSize(800, 800))
    settings.setOutputDpi(288)  # 4 píxeles por punto
    settings.setBackgroundColor(QColor("white"))
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    image = job.renderedImage()
    dark = [image.pixelColor(i, 400).red() < 128 if along_x else image.pixelColor(400, i).red() < 128 for i in range(800)]
    starts = [i / 4 for i in range(1, 800) if dark[i] and not dark[i - 1]]
    return starts[2], starts[3] - starts[2]


@pytest.mark.parametrize("rotation", [0, 30, 45, 120, 135, 180])
def test_offset_y_moves_hatch_up(qgis_app, rotation):
    start, period = first_dark(rotation, 0, 0, False)
    moved, _ = first_dark(rotation, 0, 3, False)
    assert (start - moved) % period == pytest.approx(3, abs=0.6)


@pytest.mark.parametrize("rotation", [30, 45, 90, 120, 135, 270])
def test_offset_x_moves_hatch_right(qgis_app, rotation):
    start, period = first_dark(rotation, 0, 0, True)
    moved, _ = first_dark(rotation, 3, 0, True)
    assert (moved - start) % period == pytest.approx(3, abs=0.6)
