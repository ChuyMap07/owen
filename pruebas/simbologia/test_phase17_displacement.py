"""Fase 17: caminos, propagación, edificios y cartograma por difusión."""

import math

import pytest

from conftest import HAS_QGIS

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")

MM = 10.0  # 1:10 000


def geometry(wkt):
    from qgis.core import QgsGeometry

    return QgsGeometry.fromWkt(wkt)


def solve(*roads):
    """Caminos ``(wkt, jerarquía, ancho en mm)``."""
    from owen.simbologia.carto.displacement import Road, resolve_roads

    items = [Road(geometry(wkt), rank, width * MM / 2) for wkt, rank, width in roads]
    result = resolve_roads(items, MM)
    return [new or item.line for new, item in zip(result.lines, items)], result


def middle_gap(first, second):
    """Distancia entre dos líneas en la parte central (x entre 300 y 700)."""
    window = geometry("POLYGON((300 -500, 700 -500, 700 500, 300 500, 300 -500))")
    return first.intersection(window).distance(second.intersection(window))


def test_less_important_road_moves_away(qgis_app):
    lines, result = solve(("LINESTRING(0 0, 1000 0)", 1, 1), ("LINESTRING(0 6, 1000 6)", 3, 1))
    assert result.lines[0] is None and result.remaining == []
    assert middle_gap(*lines) == pytest.approx(13, abs=0.3)  # 5 + 5 + 0.3 mm
    assert lines[1].boundingBox().yMinimum() > 0  # del mismo lado
    assert all(dy > 0 for _n, _s, _dx, dy in result.moves)


def test_equal_roads_share_the_shift_without_a_gap(qgis_app):
    lines, _ = solve(("LINESTRING(0 0, 1000 0)", 2, 1), ("LINESTRING(0 6, 1000 6)", 2, 1))
    assert middle_gap(*lines) == pytest.approx(10, abs=0.3)
    assert lines[0].boundingBox().yMinimum() == pytest.approx(-2, abs=0.3)


def test_locked_and_distant_roads_do_not_change(qgis_app):
    _, result = solve(("LINESTRING(0 0, 1000 0)", 0, 1), ("LINESTRING(0 6, 1000 6)", 0, 1))
    assert result.lines == [None, None] and result.moves == []
    _, result = solve(("LINESTRING(0 0, 1000 0)", 1, 1), ("LINESTRING(0 14, 1000 14)", 2, 1))
    assert result.lines == [None, None]
    _, result = solve(("LINESTRING(0 0, 1000 0)", 1, 1), ("LINESTRING(500 -300, 500 300)", 2, 1))
    assert result.lines == [None, None]  # un cruce no es un conflicto


def test_network_stays_connected_and_fades(qgis_app):
    main = ("LINESTRING(0 0, 1000 0)", 1, 1)
    side = ("LINESTRING(0 300, 300 6, 700 6, 1000 300)", 2, 1)  # se acerca y se aleja
    branch = ("LINESTRING(500 6, 500 400)", 3, 0.5)              # sale de en medio del segundo
    lines, _ = solve(main, side, branch)
    assert middle_gap(lines[0], lines[1]) == pytest.approx(13, abs=0.4)
    assert lines[1].distance(geometry("POINT(0 300)")) < 0.5 and lines[1].distance(geometry("POINT(1000 300)")) < 0.5
    assert lines[2].distance(lines[1]) < 0.2  # sigue unido
    assert lines[2].distance(geometry("POINT(500 400)")) < 0.5


def test_dead_end_is_shortened(qgis_app):
    lines, _ = solve(("LINESTRING(0 0, 1000 0)", 1, 1), ("LINESTRING(500 11, 500 300)", 2, 1))
    assert lines[1].distance(lines[0]) == pytest.approx(15, abs=0.1)  # 5 + 5 + 0.5 mm


def test_zero_width_is_an_error(qgis_app):
    with pytest.raises(ValueError, match="ancho cero"):
        solve(("LINESTRING(0 0, 10 0)", 1, 0))


# -- propagar ------------------------------------------------------------------------------------

def field():
    from owen.simbologia.carto.displacement import Field

    return Field([(geometry(f"POLYGON(({x} 0, {x + 10} 0, {x + 10} 5, {x} 5, {x} 0))"), 0, 5) for x in range(0, 200, 10)])


def test_displacement_fades_with_distance(qgis_app):
    from owen.simbologia.carto.displacement import propagate

    near = propagate(geometry("POINT(100 4)"), "point", field()).asPoint()
    middle = propagate(geometry("POINT(100 27)"), "point", field()).asPoint()
    far = propagate(geometry("POINT(100 80)"), "point", field()).asPoint()
    assert near.y() - 4 == pytest.approx(0.85 * 5, abs=0.2)  # como ArcGIS Pro: ni junto al camino se mueve todo
    assert 1 < middle.y() - 27 < 4 and far.y() == 80


def test_buildings_stay_rigid_and_organic_shapes_bend(qgis_app):
    from owen.simbologia.carto.displacement import AUTO, propagate

    house = geometry("POLYGON((90 8, 110 8, 110 30, 90 30, 90 8))")
    moved = propagate(house, "polygon", field(), AUTO)
    a, b = house.boundingBox(), moved.boundingBox()
    assert b.height() == pytest.approx(a.height()) and b.yMinimum() > a.yMinimum()
    lake = geometry("POINT(100 25)").buffer(18, 12)
    bent = propagate(lake, "polygon", field(), AUTO)
    assert bent.boundingBox().height() < lake.boundingBox().height() - 0.5  # lo cercano se movió más


# -- edificios -------------------------------------------------------------------------------------

def house(x, y, w=20, h=10, **more):
    from owen.simbologia.carto.buildings import Building

    shape = geometry(f"POLYGON(({x} {y}, {x + w} {y}, {x + w} {y + h}, {x} {y + h}, {x} {y}))")
    return Building(shape, shape, **more)


def road(**options):
    from owen.simbologia.carto.buildings import Barrier

    return Barrier(geometry(options.pop("wkt", "LINESTRING(-500 0, 500 0)")), 5, **options)


def visible(buildings):
    return [b for b in buildings if not b.hidden]


def spaced(buildings, gap):
    shown = visible(buildings)
    return all(a.shape.distance(b.shape) >= gap * 0.97 for i, a in enumerate(shown) for b in shown[:i])


def test_overlapping_buildings_are_separated(qgis_app):
    from owen.simbologia.carto.buildings import resolve_buildings

    houses = [house(0, 20), house(15, 20), house(100, 20)]
    assert resolve_buildings(houses, [road()], 4, 0) == 0
    assert len(visible(houses)) == 3 and spaced(houses, 4)
    assert houses[2].center == house(100, 20).center  # el que no estorba no se mueve


def test_barrier_pushes_and_snaps(qgis_app):
    from owen.simbologia.carto.buildings import resolve_buildings

    close = house(0, 2)
    resolve_buildings([close], [road()], 0, 0)
    assert close.shape.boundingBox().yMinimum() == pytest.approx(5, abs=0.05)
    away = house(0, 7)
    resolve_buildings([away], [road(gap=4)], 0, 0)
    assert away.shape.boundingBox().yMinimum() == pytest.approx(9, abs=0.05)
    snapped = house(0, 20)
    resolve_buildings([snapped], [road(gap=0)], 0, 0)
    assert snapped.shape.boundingBox().yMinimum() == pytest.approx(5, abs=0.05)


def test_small_buildings_grow_and_turn(qgis_app):
    from owen.simbologia.carto.buildings import resolve_buildings

    tiny = house(0, 30, 6, 4)
    resolve_buildings([tiny], [road(wkt="LINESTRING(-500 -500, 500 500)", orient=True)], 0, 15)
    short, long, _angle = tiny.sides()
    assert short == pytest.approx(15, rel=0.01) and long == pytest.approx(15, rel=0.01)
    assert abs(tiny.angle) == pytest.approx(45, abs=0.5)
    thin = house(200, 30, 40, 4)
    resolve_buildings([thin], [], 0, 15)
    assert thin.sides()[:2] == pytest.approx((15, 40), rel=0.01)  # solo crece el lado corto


def test_the_least_important_is_hidden(qgis_app):
    from owen.simbologia.carto.buildings import resolve_buildings

    # Seis edificios encimados entre dos caminos: no caben todos.
    walls = [road(), road(wkt="LINESTRING(-500 40, 500 40)")]
    houses = [house(i * 3, 12, 20, 16, hierarchy=1 if i == 0 else 3) for i in range(6)]
    assert resolve_buildings(houses, walls, 3, 0) == 0
    assert not houses[0].hidden and 0 < len(visible(houses)) < 6
    assert spaced(houses, 3)
    assert all(b.shape.boundingBox().yMinimum() > 4.8 and b.shape.boundingBox().yMaximum() < 35.2
               for b in visible(houses))


def test_buildings_that_must_stay_are_reported(qgis_app):
    from owen.simbologia.carto.buildings import resolve_buildings

    houses = [house(0, 12, 200, 16, hierarchy=0), house(2, 12, 200, 16, hierarchy=0)]
    walls = [road(), road(wkt="LINESTRING(-500 40, 500 40)")]
    assert resolve_buildings(houses, walls, 60, 0) == 2
    assert len(visible(houses)) == 2


# -- cartograma por difusión -------------------------------------------------------------------------

def test_diffusion_reaches_the_same_areas(qgis_app):
    from owen.simbologia.carto.cartogram import cartogram_features, diffuse_points
    from test_phase16_cartogram import squares

    rows, _ = cartogram_features(squares([[1, 4, 1], [2, 8, 2], [1, 1, 3]]), "pob", 128, move=diffuse_points)
    assert max(abs(error) for _f, _g, error in rows) <= 1
    assert all(shape.isGeosValid() for _f, shape, _e in rows)
