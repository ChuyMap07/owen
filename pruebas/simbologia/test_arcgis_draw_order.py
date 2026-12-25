"""Orden de dibujo de valores únicos y modos de combinación, medidos en ArcGIS Pro 3.4 con arcpy (0.42.0)."""

import pytest
from qgis.core import (
    QgsCategorizedSymbolRenderer, QgsFeature, QgsFillSymbol, QgsGeometry, QgsMapRendererSequentialJob, QgsMapSettings, QgsRectangle,
    QgsRendererCategory, QgsVectorLayer,
)
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor

from owen.simbologia.core import arcgis_import, blend, drawing, lyrx_export

COLORS = {"c1": "#ff0000", "c2": "#0000ff", "c3": "#00ff00", "": "#090909"}


def overlapping(field="tipo"):
    """Tres cuadros encimados guardados en el orden c2, c1, c3 (el mismo dato que se dibujó en ArcGIS)."""
    layer = QgsVectorLayer(f"Polygon?crs=EPSG:32614&field={field}:string", "orden", "memory")
    for value, box in (("c2", (100, 100, 700, 700)), ("c1", (300, 300, 900, 900)), ("c3", (200, 400, 800, 600))):
        feature = QgsFeature(layer.fields())
        feature.setAttributes([value])
        feature.setGeometry(QgsGeometry.fromRect(QgsRectangle(*box)))
        layer.dataProvider().addFeature(feature)
    return layer


def categorized(values, field="tipo"):
    def fill(value):
        return QgsFillSymbol.createSimple({"color": COLORS[value], "outline_style": "no"})

    return QgsCategorizedSymbolRenderer(field, [QgsRendererCategory(value, fill(value), value) for value in values])


def pixels(layer, *points):
    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setExtent(QgsRectangle(0, 0, 1000, 1000))
    settings.setDestinationCrs(layer.crs())
    settings.setOutputSize(QSize(200, 200))
    settings.setBackgroundColor(QColor("white"))
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    image = job.renderedImage()
    return [image.pixelColor(x // 5, 199 - y // 5).name() for x, y in points]


# (500, 650): c1 y c2; (500, 500): los tres; (250, 450): c2 y c3. Colores leídos del dibujo de ArcGIS Pro.
@pytest.mark.parametrize("field", ["tipo", "tipo de uso"])
@pytest.mark.parametrize("values, expected", [
    (["c1", "c2", "c3"], ["#0000ff", "#00ff00", "#00ff00"]),
    (["c3", "c2", "c1"], ["#ff0000", "#ff0000", "#0000ff"]),
    (["c2", "c3", "c1"], ["#ff0000", "#ff0000", "#00ff00"]),
    (["c2", "c1", "c3"], ["#ff0000", "#00ff00", "#00ff00"]),
    (["c2", "c3", ""], ["#0000ff", "#00ff00", "#00ff00"]),
    (["c1", "c2", ""], ["#0000ff", "#0000ff", "#0000ff"]),
])
def test_unique_values_draw_in_class_order(qgis_app, values, expected, field):
    layer = overlapping(field)
    layer.setRenderer(drawing.apply_drawing(categorized(values, field), {}))
    assert pixels(layer, (500, 650), (500, 500), (250, 450)) == expected
    assert drawing.read_order(layer.renderer()) == []  # no se confunde con un orden elegido


def test_chosen_order_wins_over_classes(qgis_app):
    renderer = drawing.apply_drawing(categorized(["c1", "c2", "c3"]), {"order": [{"expression": '"tipo"', "ascending": False}]})
    layer = overlapping()
    layer.setRenderer(renderer)
    assert pixels(layer, (500, 650)) == ["#ff0000"]


def test_blend_modes_go_and_come_in_lyrx(qgis_app, tmp_path):
    layer = overlapping()
    layer.setRenderer(categorized(["c1", "c2", "c3"]))
    for name, label in blend.CIM_MODES.items():
        blend.apply_blend(layer, label, "Multiplicar")
        path = str(tmp_path / f"{name}.lyrx")
        assert not any("mezcla" in note for note in lyrx_export.export_lyrx(layer, path))
        definition = arcgis_import.read_lyrx(path)["layerDefinitions"][0]
        assert (definition["blendingMode"], definition["featureBlendingMode"]) == (name, "Multiply")
        other = overlapping()
        assert arcgis_import.blend_from_lyrx(path, other) == []
        assert blend.current_blend(other) == (label, "Multiplicar")


def test_blend_modes_qgis_lacks_are_told(qgis_app):
    layer = overlapping()
    for name in ("Color", "PinLight"):
        assert len(blend.apply_cim(layer, {"blendingMode": name})) == 1
        assert blend.current_blend(layer)[0] == "Normal"
    blend.apply_blend(layer, "Pantalla")
    assert blend.apply_cim(layer, {}) == [] and blend.current_blend(layer)[0] == "Pantalla"
