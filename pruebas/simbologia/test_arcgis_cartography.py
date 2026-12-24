"""Herramientas de cartografía contra lo que midió ArcGIS Pro 3.4 con las mismas entradas (0.38.0)."""

import math

import pytest


def off(point, line):
    """Distancia de ``point`` a ``line``."""
    from qgis.core import QgsGeometry, QgsPointXY

    return QgsGeometry.fromPolylineXY([QgsPointXY(*p) for p in line]).distance(QgsGeometry.fromPointXY(QgsPointXY(*point)))


@pytest.mark.parametrize("tolerance, expected", [
    (100, [(270.12, -0.12), (431.4, -1.4), (460.13, -0.13), (484.19, 5.81), (497.04, 22.96), (500.84, 49.16), (501.36, 88.64)]),
    (200, [(154.8, -1.2), (383.43, -3.43), (438.84, 1.16), (481.01, 18.99), (498.84, 61.16), (503.43, 116.57), (501.2, 345.2)]),
])
def test_paek_corner(qgis_app, tolerance, expected):
    from owen.simbologia.carto.generalize import paek

    smooth = paek([(0, 0), (500, 0), (500, 500)], False, tolerance)
    assert smooth[0] == (0, 0) and smooth[-1] == (500, 500)
    assert max(off(point, smooth) for point in expected) < 0.15


def test_paek_ring_and_line_ends(qgis_app):
    from owen.simbologia.carto.generalize import paek

    square = [(-150, -150), (-150, 150), (150, 150), (150, -150), (-150, -150)]
    assert max(off(point, paek(square, True, 100)) for point in [(-140, -140), (-100.77, -150.9), (91.14, -151.31), (134.17, -144.2), (150.17, -110.07), (151.56, 71.27), (147.06, 127.01)]) < 0.15
    wave = [(i * 3, 30 * math.sin(i / 8)) for i in range(150)]
    expected = [(0.18, 0.88), (6.56, 7.05), (17.64, 12.72), (32.43, 15.27), (46.51, 13.33), (63.12, 6.24)]
    assert max(off(point, paek(wave, False, 100)) for point in expected) < 0.15


def bump(base, height):
    return [(0, 0), (1000, 0), (1000 + base / 2, height), (1000 + base, 0), (2000 + base, 0)]


@pytest.mark.parametrize("base, height, removed", [
    (5, 30, True), (5, 45, False), (10, 20, True), (10, 30, False), (20, 12, True), (20, 16, False),
    (40, 2, True), (40, 4, False), (80, 1, False)])
def test_bend_simplify_limit(qgis_app, base, height, removed):
    from owen.simbologia.carto.generalize import bends

    # ArcGIS quita la punta y deja el principio y el final de la curva.
    assert len(bends(bump(base, height), False, 20)) == (4 if removed else 5)


@pytest.mark.parametrize("base, height, removed", [
    (20, 1, True), (40, 1, False), (40, 12, False), (40, 16, True), (40, 20, False), (20, 20, True),
    (20, 30, False), (5, 20, True), (5, 30, False)])
def test_weighted_area_limit(qgis_app, base, height, removed):
    from owen.simbologia.carto.generalize import weighted_area

    assert len(weighted_area(bump(base, height), False, 20)) == (2 if removed else 5)


@pytest.mark.parametrize("pattern, count, spacing, expected", [
    ("ring", 3, 2, [(4.77, 0), (-2.39, 4.13), (-2.39, -4.13)]),
    ("ring", 2, 2, [(4, 0), (-4, 0)]),
    ("rings", 9, 2, [(9.55, 0), (4.77, 8.27), (-4.77, 8.27), (-9.55, 0), (-4.77, -8.27), (4.77, -8.27),
                     (19.55, 0), (-9.77, 16.93), (-9.77, -16.93)]),
    ("square", 6, 2, [(10, -10), (10, 0), (10, 10), (0, 10), (-10, 10), (-10, -10)]),
    ("squares", 11, 2, [(10, -10), (10, 0), (10, 10), (0, 10), (-10, 10), (-10, 0), (-10, -10), (0, -10),
                        (20, -20), (20, 20), (-20, 20)]),
    ("cross", 3, 2, [(6.4, 0), (0, 6.4), (-6.4, 0)]),
    ("cross", 5, 2, [(7.2, 0), (0, 7.2), (-7.2, 0), (0, -7.2), (17.2, 0)]),
    ("x_cross", 5, 2, [(5.09, 5.09), (-5.09, 5.09), (-5.09, -5.09), (5.09, -5.09), (13.92, 13.92)]),
])
def test_disperse_places(qgis_app, pattern, count, spacing, expected):
    from owen.simbologia.carto.disperse import disperse

    places = disperse([(0, 0)] * count, [(8, 8)] * count, spacing, pattern)
    assert [c for place in places for c in place] == pytest.approx([c for place in expected for c in place], abs=0.02)


def square(x, y, width=12, height=8, turn=0):
    from qgis.core import QgsGeometry, QgsPointXY, QgsRectangle

    shape = QgsGeometry.fromRect(QgsRectangle(x - width / 2, y - height / 2, x + width / 2, y + height / 2))
    shape.rotate(-turn, QgsPointXY(x, y))
    return shape


@pytest.mark.parametrize("second, orthogonal, expected", [
    ((20, 5), False, [(-6, -4), (6, -4), (16.9, 1), (26, 1), (26, 9), (14, 9), (3.1, 4), (-6, 4)]),
    ((20, 5), True, [(-6, -4), (6, -4), (6, 1), (26, 1), (26, 9), (14, 9), (14, 4), (-6, 4)]),
    ((20, 8), False, [(-6, -4), (6, -4), (14.94, 4), (26, 4), (26, 12), (14, 12), (5.06, 4), (-6, 4)]),
])
def test_aggregate_bridge(qgis_app, second, orthogonal, expected):
    from qgis.core import QgsGeometry, QgsPointXY
    from owen.simbologia.carto.aggregate import aggregate_polygons

    (joined, sources), = aggregate_polygons([square(0, 0), square(*second)], 12, orthogonal)
    ring = [QgsPointXY(*p) for p in expected + expected[:1]]
    assert sources == [0, 1]
    assert joined.symDifference(QgsGeometry.fromPolygonXY([ring])).area() < 0.5


@pytest.mark.parametrize("turn, geographic, arithmetic, graphic", [
    (0, 0, 90, 0), (30, -30, 120, 30), (90, -90, 180, 90), (150, 30, 60, -30), (170, 10, 80, -10)])
def test_main_angle_ranges(qgis_app, turn, geographic, arithmetic, graphic):
    from owen.simbologia.carto.angle import main_angle

    shape = square(0, 0, 30, 12, turn)
    assert main_angle(shape, "geographic") == pytest.approx(geographic, abs=1e-3)
    assert main_angle(shape, "arithmetic") == pytest.approx(arithmetic, abs=1e-3)
    assert main_angle(shape, "graphic") == pytest.approx(graphic, abs=1e-3)


def test_only_points_use_simple_masks(qgis_app):
    from qgis.core import QgsVectorLayer
    from owen.simbologia.carto.masks import BOX, EXACT, usable_kind

    point, line, area = (QgsVectorLayer(kind, kind, "memory") for kind in ("Point", "LineString", "Polygon"))
    assert usable_kind(BOX, point) == BOX and usable_kind(BOX, line, point) == BOX
    assert usable_kind(BOX, line) == EXACT and usable_kind(BOX, area) == EXACT


def test_forks_stay_closed(qgis_app):
    """Dos caminos que salen del mismo nudo y se separan despacio no se mueven."""
    from qgis.core import QgsGeometry
    from owen.simbologia.carto.displacement import Road, resolve_roads

    lines = [QgsGeometry.fromWkt(w) for w in ("LINESTRING(0 0, 300 0)", "LINESTRING(0 0, 300 20)")]
    result = resolve_roads([Road(line, rank, 4.41) for rank, line in enumerate(lines, 1)], 5)
    assert result.lines == [None, None]
