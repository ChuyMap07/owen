"""Fase 16: cartograma contiguo."""

import numpy as np
import pytest

from conftest import HAS_QGIS

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def squares(values, side=1000):
    """Cuadrícula de cuadrados vecinos; ``values`` es una matriz (fila 0 abajo)."""
    from qgis.core import QgsFeature, QgsGeometry, QgsRectangle, QgsVectorLayer

    layer = QgsVectorLayer("Polygon?crs=EPSG:6372&field=nombre:string&field=pob:double", "municipios", "memory")
    features = []
    for row, line in enumerate(values):
        for column, value in enumerate(line):
            feature = QgsFeature(layer.fields())
            feature.setAttributes([f"{row}-{column}", value])
            feature.setGeometry(QgsGeometry.fromRect(QgsRectangle(column * side, row * side, (column + 1) * side, (row + 1) * side)))
            features.append(feature)
    layer.dataProvider().addFeatures(features)
    return layer


def test_flux_divergence_is_the_excess_of_density(qgis_app):
    from owen.simbologia.carto.cartogram import flux

    y, x = np.mgrid[0:64, 0:64] + 0.5
    density = 1 + 0.5 * np.cos(np.pi * x / 64) * np.cos(2 * np.pi * y / 64)
    fx, fy = flux(density)
    divergence = np.gradient(fx, axis=1) + np.gradient(fy, axis=0)
    inner = (slice(4, -4), slice(4, -4))
    assert np.abs(divergence - (density - density.mean()))[inner].max() < 0.01


def test_areas_follow_the_field_and_stay_together(qgis_app):
    from qgis.core import QgsGeometry
    from owen.simbologia.carto.cartogram import cartogram_features

    layer = squares([[1, 4, 1], [2, 8, 2], [1, 1, 3]])
    rows, omitted = cartogram_features(layer, "pob")
    assert omitted == 0 and max(abs(error) for _, _, error in rows) <= 1.0
    shapes = [shape for _, shape, _ in rows]
    areas = {f["nombre"]: shape.area() for f, shape, _ in rows}
    assert areas["1-1"] / areas["0-0"] == pytest.approx(8, rel=0.03)
    assert areas["1-1"] / areas["0-1"] == pytest.approx(2, rel=0.03)
    assert sum(areas.values()) == pytest.approx(9e6, rel=0.05)
    assert all(shape.isGeosValid() for shape in shapes)
    # Sin huecos ni encimes: la suma de áreas es el área de la unión.
    union = QgsGeometry.unaryUnion(shapes)
    assert union.area() == pytest.approx(sum(areas.values()), rel=1e-4)


def test_zero_and_null_are_left_out(qgis_app):
    from owen.simbologia.carto.cartogram import cartogram_features

    rows, omitted = cartogram_features(squares([[5, 0, None], [3, -1, 4]]), "pob")
    assert omitted == 3 and len(rows) == 3


def test_equal_density_does_not_move(qgis_app):
    from owen.simbologia.carto.cartogram import cartogram_features

    layer = squares([[2, 2], [2, 2]])
    for before, after, error in cartogram_features(layer, "pob")[0]:
        assert abs(error) < 1e-6 and before.geometry().hausdorffDistance(after) < 1e-6


def test_clear_errors(qgis_app):
    from qgis.core import QgsVectorLayer
    from owen.simbologia.carto.cartogram import CartogramError, cartogram_features

    degrees = QgsVectorLayer("Polygon?crs=EPSG:4326&field=pob:double", "g", "memory")
    with pytest.raises(CartogramError, match="áreas iguales"):
        cartogram_features(degrees, "pob")
    with pytest.raises(CartogramError, match="numérico"):
        cartogram_features(squares([[1, 2]]), "nombre")
