"""Fase 16: convertir etiquetas en anotación."""

import pytest

from conftest import HAS_QGIS

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")

SCALE = 10000
SIDE = 1000  # metros


def labelled(geometry, rows, setup=None):
    """Capa sin símbolos visibles, con su texto en ``t``."""
    from qgis.PyQt.QtGui import QColor, QFont
    from qgis.core import (
        QgsFeature, QgsGeometry, QgsNullSymbolRenderer, QgsPalLayerSettings, QgsTextFormat, QgsVectorLayer,
        QgsVectorLayerSimpleLabeling,
    )

    layer = QgsVectorLayer(f"{geometry}?crs=EPSG:6372&field=t:string&field=n:double", "lugares", "memory")
    features = []
    for text, number, wkt in rows:
        feature = QgsFeature(layer.fields())
        feature.setAttributes([text, number])
        feature.setGeometry(QgsGeometry.fromWkt(wkt))
        features.append(feature)
    layer.dataProvider().addFeatures(features)
    layer.updateExtents()
    layer.setRenderer(QgsNullSymbolRenderer())
    settings = QgsPalLayerSettings()
    settings.fieldName = "t"
    text_format = QgsTextFormat()
    text_format.setFont(QFont("DejaVu Sans"))
    text_format.setSize(20)
    text_format.setColor(QColor("black"))
    settings.setFormat(text_format)
    if setup is not None:
        setup(settings)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)
    return layer


def frame():
    from qgis.core import QgsRectangle

    return QgsRectangle(0, 0, SIDE, SIDE)


def ink(layers, scale=SCALE):
    """Píxeles oscuros del mapa dibujado, como conjunto de ``(x, y)``."""
    from qgis.PyQt.QtGui import QColor, QImage, QPainter
    from qgis.core import QgsMapRendererCustomPainterJob
    from owen.simbologia.carto.annotation import map_settings

    settings = map_settings(layers, frame(), layers[0].crs(), scale)
    image = QImage(settings.outputSize(), QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    QgsMapRendererCustomPainterJob(settings, painter).renderSynchronously()
    painter.end()
    return {(x, y) for x in range(image.width()) for y in range(image.height()) if image.pixelColor(x, y).red() < 128}


def box(pixels):
    xs, ys = [p[0] for p in pixels], [p[1] for p in pixels]
    return min(xs), min(ys), max(xs), max(ys)


def convert(layer, **options):
    from owen.simbologia.carto.annotation import convert_labels

    return convert_labels([layer], frame(), layer.crs(), SCALE, **options)


@pytest.mark.parametrize("text,angle", [("Hxg", 0), ("Hxg", 30), ("Hxg\nAbc", 0), ("Hxg\nAbc", 30)])
def test_annotation_lands_on_the_label(qgis_app, text, angle):
    from qgis.core import QgsPalLayerSettings

    def setup(settings):
        settings.placement = QgsPalLayerSettings.Placement.OverPoint
        settings.angleOffset = angle

    layer = labelled("Point", [(text, 1, "POINT(500 500)")], setup)
    (annotation,), notes = convert(layer)
    before, after = box(ink([layer])), box(ink([annotation]))
    assert max(abs(a - b) for a, b in zip(before, after)) <= 1.5
    assert not notes


def test_reference_scale_keeps_the_size_on_the_ground(qgis_app):
    layer = labelled("Point", [("Hxg", 1, "POINT(500 500)")])
    (annotation,), _ = convert(layer)
    near, far = box(ink([annotation], SCALE / 2)), box(ink([annotation]))
    assert (near[2] - near[0]) / (far[2] - far[0]) == pytest.approx(2, rel=0.05)


def test_size_and_color_from_the_feature(qgis_app):
    from qgis.core import QgsPalLayerSettings, QgsProperty

    def setup(settings):
        properties = settings.dataDefinedProperties()
        properties.setProperty(QgsPalLayerSettings.Property.Size, QgsProperty.fromExpression("n"))
        properties.setProperty(QgsPalLayerSettings.Property.Color, QgsProperty.fromValue("#ff0000"))
        settings.setDataDefinedProperties(properties)

    layer = labelled("Point", [("Uno", 12, "POINT(200 500)"), ("Dos", 24, "POINT(700 500)")], setup)
    (annotation,), notes = convert(layer)
    formats = {item.text(): item.format() for item in annotation.items().values()}
    assert {k: f.size() for k, f in formats.items()} == {"Uno": 12, "Dos": 24}
    assert formats["Uno"].color().name() == "#ff0000" and not notes


def test_curved_labels_follow_the_line(qgis_app):
    from owen.simbologia.carto import annotation as module
    if module.QgsAnnotationLineTextItem is None:
        pytest.skip("esta versión de QGIS no tiene texto curvo en anotaciones; se avisa")
    from qgis.core import QgsPalLayerSettings

    def setup(settings):
        settings.placement = QgsPalLayerSettings.Placement.Curved

    arc = "LINESTRING(50 300, 200 480, 400 580, 600 580, 800 480, 950 300)"
    layer = labelled("LineString", [("Río Lerma", 1, arc)], setup)
    (annotation,), _ = convert(layer)
    assert len(annotation.items()) == 1  # una anotación, no una por letra
    before, after = box(ink([layer])), box(ink([annotation]))
    assert max(abs(a - b) for a, b in zip(before, after)) <= 5


def test_unplaced_labels_go_apart(qgis_app):
    rows = [("Nombre largo", i, f"POINT({500 + i} 500)") for i in range(12)]
    layer = labelled("Point", rows)
    placed, _ = convert(layer)
    assert len(placed) == 1
    both, _ = convert(layer, unplaced=True)
    assert [a.name() for a in both] == ["lugares anotación", "lugares anotación (sin colocar)"]
    assert sum(len(a.items()) for a in both) == 12


def test_errors(qgis_app):
    from owen.simbologia.carto.annotation import AnnotationError

    layer = labelled("Point", [("x", 1, "POINT(500 500)")])
    layer.setLabelsEnabled(False)
    with pytest.raises(AnnotationError, match="etiquetas activas"):
        convert(layer)
