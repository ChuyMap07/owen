"""Fase 16: detectar conflictos gráficos."""

import math

import pytest

from conftest import HAS_QGIS

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")

SCALE = 10000  # 1 mm = 10 m


def layer_of(geometry, wkts, symbol, name="capa"):
    from qgis.core import QgsFeature, QgsGeometry, QgsSingleSymbolRenderer, QgsVectorLayer

    layer = QgsVectorLayer(f"{geometry}?crs=EPSG:6372&field=n:integer", name, "memory")
    features = []
    for number, wkt in enumerate(wkts):
        feature = QgsFeature(layer.fields())
        feature.setAttributes([number])
        feature.setGeometry(QgsGeometry.fromWkt(wkt))
        features.append(feature)
    layer.dataProvider().addFeatures(features)
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    return layer


def circle(size):
    from qgis.core import QgsMarkerSymbol

    return QgsMarkerSymbol.createSimple({"name": "circle", "size": str(size), "outline_style": "no"})


def line(width):
    from qgis.core import QgsLineSymbol

    return QgsLineSymbol.createSimple({"width": str(width), "capstyle": "flat"})


def find(first, second=None, **options):
    from owen.simbologia.carto.graphic_conflicts import detect

    return detect(first, second or first, first.crs(), options.pop("scale", SCALE), **options)


def test_overlap_depends_on_the_symbol_and_the_scale(qgis_app):
    points = layer_of("Point", ["POINT(0 0)", "POINT(30 0)", "POINT(500 0)"], circle(4))  # radio de 20 m
    conflicts = find(points)
    assert len(conflicts) == 1 and {conflicts[0][0], conflicts[0][1]} == {1, 2}
    r, d = 20, 30  # área común de dos círculos
    lens = 2 * r * r * math.acos(d / 2 / r) - d / 2 * math.sqrt(4 * r * r - d * d)
    assert conflicts[0][2].area() == pytest.approx(lens, rel=0.05)
    assert find(points, scale=5000) == []  # el símbolo ocupa la mitad del terreno


def test_minimum_distance(qgis_app):
    points = layer_of("Point", ["POINT(0 0)", "POINT(60 0)"], circle(4))  # 20 m = 2 mm entre los bordes
    assert find(points) == []
    assert find(points, distance=18) == []
    assert len(find(points, distance=22)) == 1


def test_line_joints_are_not_conflicts(qgis_app):
    crossing = ["LINESTRING(0 0, 100 0)", "LINESTRING(100 0, 200 40)"]
    lines = layer_of("LineString", crossing, line(1))
    assert len(find(lines, allowance=0)) == 1
    assert find(lines, allowance=12) == []
    cross = layer_of("LineString", ["LINESTRING(0 0, 100 0)", "LINESTRING(50 -50, 50 50)"], line(1))
    assert len(find(cross, allowance=12)) == 1  # se cruzan sin unirse


def test_layers_that_cannot_be_evaluated(qgis_app):
    from qgis.core import QgsHeatmapRenderer

    points = layer_of("Point", ["POINT(0 0)"], circle(2))
    points.setRenderer(QgsHeatmapRenderer())
    with pytest.raises(ValueError, match="mapa de calor"):
        find(points)
