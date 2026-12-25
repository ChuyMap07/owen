"""Animación: fotogramas clave, dibujo, exportación, símbolos animados y viento."""

import math
import os
import shutil
import struct

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


@pytest.fixture
def project(qgis_app):
    from qgis.core import QgsProject

    project = QgsProject.instance()
    project.clear()
    yield project
    project.clear()


def _key(x=0.0, y=0.0, width=100.0, **options):
    from owen.simbologia.animacion.model import Keyframe

    return Keyframe(0.0, x, y, width, **options)


def _animation(*keys, gap=2.0):
    from owen.simbologia.animacion.model import Animation

    animation = Animation("EPSG:3857")
    for key in keys:
        animation.append(key, gap)
    return animation


def _settings(layers, extent, size=(200, 100), crs="EPSG:3857"):
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsCoordinateReferenceSystem, QgsMapSettings, QgsRectangle

    settings = QgsMapSettings()
    settings.setLayers(layers)
    settings.setDestinationCrs(QgsCoordinateReferenceSystem(crs))
    settings.setOutputSize(QSize(*size))
    settings.setOutputDpi(96)
    settings.setBackgroundColor(QColor("black"))
    settings.setExtent(QgsRectangle(*extent))
    return settings


def _pixels(image):
    """Imagen como matriz (alto, ancho, 3)."""
    import numpy as np
    from qgis.PyQt.QtGui import QImage

    image = image.convertToFormat(QImage.Format.Format_RGB32)
    bits = image.constBits()
    bits.setsize(image.sizeInBytes())
    return np.frombuffer(bytes(bits), np.uint8).reshape(image.height(), image.width(), 4)[..., :3].copy()


# -- modelo ------------------------------------------------------------------------------
def test_transitions_linear_stepped_hold_and_hop():
    animation = _animation(_key(0, width=100), _key(100, width=100, camera="Linear"))
    assert animation.view_at(1).x == pytest.approx(50)
    last = animation.keyframes[1]
    last.camera = "Stepped"
    assert (animation.view_at(1.99).x, animation.view_at(2).x) == (0, 100)
    last.camera = "Hold"
    assert animation.view_at(1.9).x == 0
    last.camera, last.hop = "Hop", 1.0
    assert animation.view_at(1).width == pytest.approx(200)  # a medio camino, el doble de ancho
    assert animation.view_at(2).width == pytest.approx(100)


def test_zoom_is_uniform_and_rotation_takes_the_short_way():
    animation = _animation(_key(width=100, rotation=350), _key(width=10000, rotation=10, camera="Linear"))
    view = animation.view_at(1)
    assert view.width == pytest.approx(1000)
    assert view.rotation == pytest.approx(0, abs=1e-6) or view.rotation == pytest.approx(360)


def test_fixed_curve_passes_through_keyframes_without_overshoot():
    animation = _animation(_key(0), _key(10), _key(11), _key(100))
    for key in animation.keyframes:
        assert animation.view_at(key.time).x == pytest.approx(key.x)
    xs = [animation.view_at(i * 0.05).x for i in range(121)]
    assert all(b >= a - 1e-9 for a, b in zip(xs, xs[1:]))
    # Más curva en Ajustable = se aparta más de la recta
    def spread(curve):
        wide = _animation(_key(0, 0), _key(50, 100, camera="AdjustableArc", curve=curve),
                          _key(100, 0, camera="AdjustableArc", curve=curve))
        return wide.view_at(1).x
    assert spread(1.0) != pytest.approx(spread(0.0))


def test_layers_fade_and_time_interpolates():
    animation = _animation(
        _key(layers={"a": 1.0, "b": 0.0}, begin=0.0, end=10.0),
        _key(layers={"a": 0.0, "b": 0.5}, begin=100.0, end=110.0),
    )
    view = animation.view_at(1)
    assert view.layers == pytest.approx({"a": 0.5, "b": 0.25})
    assert (view.begin, view.end) == (50, 60)
    animation.keyframes[1].time_transition = "Stepped"
    assert animation.view_at(1.5).begin == 0 and animation.view_at(2).begin == 100


def test_editing_keeps_times_consistent():
    animation = _animation(_key(0), _key(1), _key(2), _key(3))
    animation.set_gap(1, 5)
    assert [k.time for k in animation.keyframes] == [0, 5, 7, 9]
    animation.remove(1)
    assert [k.time for k in animation.keyframes] == [0, 2, 4]
    assert animation.move(0, 1) == 1
    assert [(k.x, k.time) for k in animation.keyframes] == [(2, 0), (0, 2), (3, 4)]
    animation.remove(0)
    assert [k.time for k in animation.keyframes] == [0, 2]
    animation.append_hold(1.5)
    assert animation.duration == 3.5 and animation.view_at(3).x == 3
    animation.scale_to(7)
    assert animation.duration == 7


def test_json_round_trip_and_bad_data():
    from owen.simbologia.animacion.model import Animation, AnimationError, Overlay

    animation = _animation(_key(0, name="Año", layers={"a": 0.5}), _key(5))
    animation.overlays.append(Overlay("Título", start=1, end=2))
    copy = Animation.from_json(animation.to_json())
    assert copy.to_json() == animation.to_json()
    for text in ("", "{}", '{"keyframes": [{"time": 0}]}', '{"keyframes": [{"time":0,"x":0,"y":0,"width":0}]}'):
        with pytest.raises(AnimationError):
            Animation.from_json(text)


def test_overlay_fades_only_inside_the_animation():
    from owen.simbologia.animacion.model import Overlay

    overlay = Overlay("x", start=2, end=6, fade=1)
    assert [overlay.opacity(t, 10) for t in (1, 2, 2.5, 4, 5.5, 7)] == pytest.approx([0, 0, 0.5, 1, 0.5, 0])
    assert Overlay("x").opacity(0, 10) == Overlay("x").opacity(10, 10) == 1


# -- fuentes -----------------------------------------------------------------------------
def test_line_gives_one_keyframe_per_vertex_at_constant_speed(project):
    from qgis.core import QgsCoordinateReferenceSystem, QgsGeometry

    from owen.simbologia.animacion import sources

    animation = _animation()
    crs = QgsCoordinateReferenceSystem("EPSG:3857")
    sources.from_line(animation, QgsGeometry.fromWkt("LINESTRING(0 0, 0 30, 10 30)"), crs, 50, duration=8,
                      follow_heading=True)
    assert [k.time for k in animation.keyframes] == pytest.approx([0, 6, 8])
    assert [k.rotation for k in animation.keyframes] == pytest.approx([0, 270, 270])


def test_bookmarks_fly_and_tour(project):
    from qgis.core import QgsBookmark, QgsCoordinateReferenceSystem, QgsRectangle, QgsReferencedRectangle

    from owen.simbologia.animacion import sources

    items = []
    for index in range(2):
        item = QgsBookmark()
        item.setName(f"M{index}")
        item.setExtent(QgsReferencedRectangle(QgsRectangle(index, 0, index + 1, 1),
                                              QgsCoordinateReferenceSystem("EPSG:4326")))
        items.append(item)
    fly, tour = _animation(), _animation()
    sources.from_bookmarks(fly, items)
    sources.from_bookmarks(tour, items, tour=True)
    assert [k.camera for k in fly.keyframes] == ["FixedArc", "FixedArc"]
    assert fly.keyframes[0].width == pytest.approx(111319.49, abs=0.1)
    assert [k.camera for k in tour.keyframes] == ["Hop", "Hold", "Hop", "Hold"]
    assert tour.duration == 7  # 2 de pausa + 3 de salto + 2 de pausa


def test_temporal_controller_steps(project):
    from qgis.PyQt.QtCore import QDateTime
    from qgis.core import QgsDateTimeRange, QgsInterval, QgsTemporalNavigationObject

    from owen.simbologia.animacion import sources

    controller = QgsTemporalNavigationObject()
    controller.setTemporalExtents(QgsDateTimeRange(QDateTime.fromString("2020-01-01T00:00:00Z", _iso()),
                                                   QDateTime.fromString("2020-01-04T00:00:00Z", _iso()), True, False))
    controller.setFrameDuration(QgsInterval(86400))
    animation = _animation()
    sources.from_temporal_controller(animation, controller, _key(), step=1)
    steps = [k for k in animation.keyframes if k.camera != "Hold"]
    assert len(steps) == controller.totalFrameCount()
    assert steps[1].begin - steps[0].begin == 86400
    assert animation.view_at(0.9).begin == steps[0].begin and animation.view_at(1).begin == steps[1].begin


def _iso():
    from qgis.PyQt.QtCore import Qt

    return Qt.DateFormat.ISODate


# -- dibujo y exportación ----------------------------------------------------------------
def _square(project, color, name):
    from qgis.core import QgsFeature, QgsFillSymbol, QgsGeometry, QgsSingleSymbolRenderer, QgsVectorLayer

    layer = QgsVectorLayer("Polygon?crs=EPSG:3857", name, "memory")
    feature = QgsFeature()
    feature.setGeometry(QgsGeometry.fromWkt("POLYGON((0 0, 10 0, 10 10, 0 10, 0 0))"))
    layer.dataProvider().addFeatures([feature])
    layer.updateExtents()
    layer.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": color, "outline_style": "no"})))
    project.addMapLayer(layer)
    return layer


def test_frames_follow_camera_and_layer_fade_without_touching_the_project(project):
    from owen.simbologia.animacion.render import FrameRenderer

    layer = _square(project, "255,0,0,255", "rojo")
    animation = _animation(
        _key(5, 5, 20, layers={layer.id(): 1.0}),
        _key(105, 5, 20, layers={layer.id(): 0.0}, camera="Hold"),
    )
    project.setDirty(False)
    renderer = FrameRenderer(animation, _settings([layer], (0, 0, 20, 10)), (200, 100), 10)
    full, half, gone = (_pixels(renderer.image_at(t))[50, 100, 2] for t in (0, 1, 1.999))
    assert full == 255 and half == pytest.approx(128, abs=2) and gone <= 1
    animation.keyframes[1].camera = "Linear"
    animation.keyframes[1].layers = {layer.id(): 1.0}
    renderer = FrameRenderer(animation, _settings([layer], (0, 0, 20, 10)), (200, 100), 10)
    assert _pixels(renderer.image_at(2)).max() == 0
    assert layer.opacity() == 1 and not project.isDirty()


def test_text_overlay_uses_expressions(project):
    from owen.simbologia.animacion.model import Overlay
    from owen.simbologia.animacion.render import FrameRenderer

    animation = _animation(_key(), _key())
    animation.overlays.append(Overlay("[% round(@animacion_segundos) %]", size=30))
    renderer = FrameRenderer(animation, _settings([], (0, 0, 20, 10)), (200, 100), 10)
    first, last = _pixels(renderer.image_at(0)), _pixels(renderer.image_at(2))
    assert first[:50].max() == 255 and first[60:].max() == 0
    assert (first != last).any()


def _renderer(project, seconds=0.4, size=(64, 48)):
    from owen.simbologia.animacion.render import FrameRenderer

    layer = _square(project, "0,200,0,255", "verde")
    states = {layer.id(): 1.0}
    animation = _animation(_key(5, 5, 20, layers=states), _key(5, 5, 40, layers=states), gap=seconds)
    return FrameRenderer(animation, _settings([layer], (0, 0, 20, 10)), size, 10)


def test_avi_is_a_valid_motion_jpeg(project, tmp_path):
    from owen.simbologia.animacion import export

    path = str(tmp_path / "video.avi")
    calls = []
    assert export.export(_renderer(project), path, export.AVI, progress=lambda i, n: calls.append((i, n))) == path
    data = open(path, "rb").read()
    assert data[:4] == b"RIFF" and data[8:12] == b"AVI "
    assert struct.unpack("<I", data[4:8])[0] == len(data) - 8
    movie, index = data.index(b"movi"), data.index(b"idx1")
    count = struct.unpack("<I", data[index + 4 : index + 8])[0] // 16
    assert count == 5 and calls[-1] == (4, 5)
    for position in range(count):
        name, _, offset, size = struct.unpack("<4sIII", data[index + 8 + position * 16 : index + 24 + position * 16])
        start = movie + offset
        assert name == data[start : start + 4] == b"00dc"
        assert data[start + 8 : start + 10] == b"\xff\xd8" and struct.unpack("<I", data[start + 4 : start + 8])[0] == size
    assert os.listdir(tmp_path) == ["video.avi"]


def test_image_sequence_and_cancel(project, tmp_path):
    from owen.simbologia.animacion import export

    first = export.export(_renderer(project), str(tmp_path / "mapa.png"), export.PNG)
    assert first.endswith("mapa_00001.png") and len(os.listdir(tmp_path)) == 5
    folder = tmp_path / "otro"
    folder.mkdir()
    assert export.export(_renderer(project), str(folder / "v.avi"), export.AVI, progress=lambda i, n: i < 2) is None
    assert os.listdir(folder) == []


def test_missing_ffmpeg_is_explained(project, tmp_path, monkeypatch):
    from owen.simbologia.animacion import export
    from owen.simbologia.animacion.model import AnimationError

    monkeypatch.setattr(export, "find_ffmpeg", lambda: None)
    with pytest.raises(AnimationError, match="ffmpeg"):
        export.export(_renderer(project), str(tmp_path / "v.mp4"), export.MP4)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg no está instalado")
@pytest.mark.parametrize("kind", ["mp4", "gif"])
def test_ffmpeg_formats(project, tmp_path, kind):
    from owen.simbologia.animacion import export

    path = str(tmp_path / f"v.{kind}")
    assert export.export(_renderer(project, size=(65, 49)), path, kind) == path
    assert os.path.getsize(path) > 100 and os.listdir(tmp_path) == [f"v.{kind}"]


# -- símbolos animados -------------------------------------------------------------------
def _frame(layer, frame, extent, fps=15, size=(200, 100), seconds=None):
    from qgis.PyQt.QtGui import QColor, QImage, QPainter
    from qgis.core import QgsExpressionContext, QgsExpressionContextScope, QgsMapRendererCustomPainterJob

    settings = _settings([layer], extent, size, layer.crs().authid())
    settings.setFrameRate(fps)
    settings.setCurrentFrame(frame)
    if seconds is not None:
        scope = QgsExpressionContextScope()
        scope.setVariable("animacion_segundos", seconds)
        context = QgsExpressionContext()
        context.appendScope(scope)
        settings.setExpressionContext(context)
    image = QImage(settings.outputSize(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("black"))
    painter = QPainter(image)
    QgsMapRendererCustomPainterJob(settings, painter).renderSynchronously()
    painter.end()
    return _pixels(image)


@pytest.mark.parametrize("geometry, effect", [
    ("Point", "pulso"), ("Point", "giro"), ("Point", "onda"), ("Point", "parpadeo"),
    ("LineString", "flujo"), ("LineString", "parpadeo"), ("Polygon", "parpadeo"),
])
def test_effects_move_loop_and_can_be_removed(project, geometry, effect):
    from owen.simbologia.animacion import symbols

    layer = make_layer(geometry)
    if effect == "giro":
        from qgis.core import QgsMarkerSymbol, QgsSingleSymbolRenderer

        layer.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({"name": "triangle", "size": "8"})))
    extent = (-1, -1, 5, 2)
    still = _frame(layer, 0, extent)
    symbols.apply(layer, effect, duration=2.0)
    assert symbols.is_animated(layer)
    start, later, cycle = (_frame(layer, f, extent) for f in (0, 10, 30))
    assert (start != later).any() and (start == cycle).all()
    symbols.apply(layer, effect, duration=2.0)  # repetir no acumula
    # La opacidad se guarda con redondeo: puede cambiar un nivel de 255
    assert abs(_frame(layer, 10, extent).astype(int) - later).max() <= 1
    assert symbols.remove(layer) and not symbols.is_animated(layer)
    assert (_frame(layer, 10, extent) == still).all()


def test_effect_keeps_classes_and_rejects_other_geometry(project):
    from qgis.core import QgsCategorizedSymbolRenderer, QgsMarkerSymbol, QgsRendererCategory

    from owen.simbologia.animacion import symbols
    from owen.simbologia.animacion.model import AnimationError

    layer = make_layer("Point")
    layer.setRenderer(QgsCategorizedSymbolRenderer("tipo", [
        QgsRendererCategory(v, QgsMarkerSymbol.createSimple({"size": s}), v) for v, s in (("A", "2"), ("B", "5"))]))
    symbols.apply(layer, "pulso", random_start=True, repeat="Oscillate", easing="EaseInOut", reverse=True)
    renderer = layer.renderer()
    assert [c.value() for c in renderer.categories()] == ["A", "B"]
    assert all(c.symbol().animationSettings().isAnimated() for c in renderer.categories())
    with pytest.raises(AnimationError):
        symbols.apply(layer, "flujo")
    assert symbols.is_animated(layer)  # el error no quita lo que había


def test_phase_values(qgis_app):
    from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextScope

    from owen.simbologia.animacion.symbols import phase

    def value(frame, **options):
        scope = QgsExpressionContextScope()
        scope.setVariable("symbol_frame", frame)
        context = QgsExpressionContext()
        context.appendScope(scope)
        return QgsExpression(phase(duration=2, fps=15, **options)).evaluate(context)

    assert [value(f) for f in (0, 15, 30)] == pytest.approx([0, 0.5, 0])
    assert [value(f, repeat="Oscillate") for f in (0, 15, 30, 45, 60)] == pytest.approx([0, 0.5, 1, 0.5, 0])
    assert value(15, easing="EaseIn") == pytest.approx(0.25) and value(15, easing="EaseOut") == pytest.approx(0.75)
    assert value(3, reverse=True) == pytest.approx(0.9)


def test_line_growth_only_while_exporting(project):
    from owen.simbologia.animacion import symbols

    layer = make_layer("LineString", [(1, "A", "x", 1, 1)])
    symbols.apply(layer, "crecer", duration=2.0)
    lit = [(_frame(layer, 0, (0, 0, 1, 0.5), seconds=s) > 0).any(axis=2).sum() for s in (0, 1, 2, None)]
    assert lit[0] == 0 and lit[1] == pytest.approx(lit[2] / 2, rel=0.15) and lit[2] == lit[3]


# -- viento ------------------------------------------------------------------------------
def test_wind_components():
    import numpy as np

    from owen.simbologia.animacion import wind

    speed, direction = np.array([2.0]), np.array([90.0])
    u, v = wind.components(speed, direction, wind.SPEED_DIRECTION)
    assert (u[0], v[0]) == pytest.approx((2, 0))
    u, v = wind.components(speed, np.array([0.0]), wind.SPEED_DIRECTION, comes_from=True)
    assert (u[0], v[0]) == pytest.approx((0, -2))  # viento del norte: va al sur


def test_traces_follow_the_field_and_stop_at_gaps():
    import numpy as np

    from owen.simbologia.animacion import wind
    from owen.simbologia.animacion.model import AnimationError

    rows, columns = np.mgrid[0:101, 0:101].astype(float)
    # Remolino alrededor del centro: el radio se conserva
    u, v = (rows - 50) / 50, (columns - 50) / 50
    for xs, ys, _ in wind.trace(u, v, 60, reach=0.5):
        radius = np.hypot(xs - 50, ys - 50)
        assert np.ptp(radius) < 0.1
    # Hacia el norte la fila disminuye
    for xs, ys, _ in wind.trace(np.zeros((50, 50)), np.ones((50, 50)), 20):
        assert ys[-1] < ys[0] and np.allclose(xs, xs[0])
    u = np.ones((50, 50))
    u[:, 25:] = np.nan
    assert all(xs.max() <= 26 for xs, _, _ in wind.trace(u, np.zeros((50, 50)), 200, reach=0.5))
    with pytest.raises(AnimationError):
        wind.trace(np.zeros((5, 5)), np.zeros((5, 5)), 5)


def _wind_raster(path):
    import numpy as np
    from osgeo import gdal, osr

    rows, columns = np.mgrid[0:90, 0:180].astype("float32")
    dataset = gdal.GetDriverByName("GTiff").Create(str(path), 180, 90, 2, gdal.GDT_Float32)
    dataset.SetGeoTransform((-180, 2, 0, 90, 0, -2))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    dataset.SetProjection(srs.ExportToWkt())
    dataset.GetRasterBand(1).WriteArray(8 * np.cos(np.radians(rows * 6)) + 2)
    dataset.GetRasterBand(2).WriteArray(4 * np.sin(np.radians(columns * 6)))
    dataset = None
    from qgis.core import QgsRasterLayer

    return QgsRasterLayer(str(path), "viento")


def test_wind_layer_animates_in_a_seamless_loop(project, tmp_path):
    from qgis.core import QgsRectangle

    from owen.simbologia.animacion import wind

    raster = _wind_raster(tmp_path / "viento.tif")
    layer = wind.streamlines(raster, 1, 2, count=200, duration=2.0)
    assert layer.featureCount() > 150 and layer.renderer().type() == "graduatedSymbol"
    extent = (-180, -90, 180, 90)
    first, later, loop = (_frame(layer, f, extent) for f in (0, 7, 30))
    assert first.any() and (first != later).any() and (first == loop).all()
    small = wind.streamlines(raster, 1, 2, count=50, extent=QgsRectangle(0, 0, 40, 40), extent_crs=raster.crs())
    box = small.extent()
    assert box.xMinimum() >= 0 and box.xMaximum() <= 40 and not math.isnan(box.width())


# -- panel -------------------------------------------------------------------------------
@pytest.fixture
def dock(project):
    from qgis.PyQt.QtCore import QSize
    from qgis.core import QgsCoordinateReferenceSystem, QgsRectangle
    from qgis.gui import QgsMapCanvas

    from owen.simbologia.animacion.dock import AnimationDock

    canvas = QgsMapCanvas()
    canvas.resize(QSize(400, 200))
    canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
    canvas.setExtent(QgsRectangle(0, 0, 20, 10))

    class Iface:
        active = None

        def mapCanvas(self):  # noqa: N802
            return canvas

        def activeLayer(self):  # noqa: N802
            return self.active

    dock = AnimationDock(Iface())
    yield dock
    dock.close_down()


def test_dock_fits_and_edits_views(dock, project):
    from qgis.core import QgsRectangle

    _square(project, "255,0,0,255", "rojo")
    assert dock.widget().minimumSizeHint().width() <= 380
    for index in range(dock.tabs.count()):
        assert dock.tabs.widget(index).widget().minimumSizeHint().width() <= 345, dock.tabs.tabText(index)
    dock.add_view()
    dock.canvas.setExtent(QgsRectangle(100, 0, 140, 20))
    dock.add_view()
    dock.add_hold()
    assert [k.time for k in dock.animation.keyframes] == [0, 3, 5]
    dock.list.setCurrentRow(1)
    dock.gap.setValue(4)
    dock.camera.setCurrentIndex(dock.camera.findData("Hop"))
    assert dock.animation.keyframes[1].camera == "Hop" and dock.animation.duration == 6
    assert dock.hop.isEnabled() and not dock.curve.isEnabled()
    dock.list.setCurrentRow(0)
    dock.go_to_view()
    assert dock.canvas.extent().center().x() == pytest.approx(10)
    dock.add_text()
    dock.text.setPlainText("Hola")
    assert dock.animation.overlays[0].text == "Hola"
    saved = dock.animation.to_json()
    dock._load()  # como al abrir el proyecto
    assert dock.animation.to_json() == saved
    pixmap = dock.preview.pixmap()
    assert pixmap is not None and not pixmap.isNull()


def test_dock_failed_source_leaves_the_animation_alone(dock):
    dock.add_view()
    before = dock.animation.to_json()
    dock.create_from_line(False)
    dock.create_from_bookmarks(True)
    assert dock.animation.to_json() == before


def test_dock_capture_in_another_crs(dock):
    from qgis.core import QgsCoordinateReferenceSystem, QgsRectangle

    dock.add_view()
    dock.canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
    dock.canvas.setExtent(QgsRectangle(0, -1, 4, 1))
    dock.add_view()
    key = dock.animation.keyframes[1]
    assert (key.x, key.width) == pytest.approx((2 * 111319.49, 4 * 111319.49), rel=1e-3)


def test_dock_symbols_wind_and_export(dock, project, tmp_path):
    from owen.simbologia.animacion import symbols

    layer = make_layer("Point")
    raster = _wind_raster(tmp_path / "viento.tif")
    project.addMapLayers([layer, raster])
    dock.symbol_layer.setLayer(layer)
    dock.tabs.setCurrentIndex(2)
    assert dock.symbol_layer.currentLayer() is not None and symbols.kind_of(layer) == "point"
    assert dock.effect.count() == 4, [dock.effect.itemData(i) for i in range(dock.effect.count())]
    assert dock.effect.findData("pulso") >= 0 and dock.effect.findData("flujo") < 0
    dock.animate_layer()
    assert symbols.is_animated(layer)
    dock.stop_layer()
    assert not symbols.is_animated(layer)
    dock.wind_layer.setLayer(raster)
    dock.tabs.setCurrentIndex(3)
    dock.wind_count.setValue(50)
    dock.create_wind()
    assert len(project.mapLayers()) == 3
    dock.add_view()
    dock.add_hold()
    dock.size.setCurrentIndex(0)
    dock.fps.setValue(2)
    path = tmp_path / "v.avi"
    dock.run_export(str(path), "avi")
    assert path.stat().st_size > 1000


def test_package_does_not_depend_on_the_rest_of_the_plugin():
    import re

    import owen.simbologia.animacion as package

    folder = os.path.dirname(package.__file__)
    for name in os.listdir(folder):
        if name.endswith(".py"):
            text = open(os.path.join(folder, name), encoding="utf-8").read()
            assert not re.search(r"^\s*(from \.\.|from simbologia|import simbologia)", text, re.M), name


# -- segunda parte: formas, intervalo, barrido y transformación --------------------------
def test_shapes_are_placed_by_percent(project):
    from owen.simbologia.animacion.model import Overlay
    from owen.simbologia.animacion.render import FrameRenderer

    def lit(**options):
        animation = _animation(_key(), _key())
        animation.overlays.append(Overlay(color="#ff0000", halo="", **options))
        image = _pixels(FrameRenderer(animation, _settings([], (0, 0, 20, 10)), (200, 100), 10).image_at(0))
        rows, columns = (image[..., 2] > 128).nonzero()
        return image, (columns.min(), columns.max(), rows.min(), rows.max())

    image, box = lit(shape="rectangle", x=50, y=50, size=40, width=60, line=2)
    assert box == pytest.approx((69, 130, 29, 70), abs=1.5) and image[50, 100].max() == 0
    image, _ = lit(shape="rectangle", x=50, y=50, size=40, width=60, fill="#0000ff")
    assert image[50, 100, 0] == 255
    _, box = lit(shape="arrow", x=50, y=50, size=30, line=2)  # la punta queda en el punto elegido
    assert box[1] == pytest.approx(100, abs=2) and box[0] == pytest.approx(70, abs=2)
    _, box = lit(shape="arrow", x=50, y=50, size=30, line=2, rotation=90)
    assert box[3] == pytest.approx(50, abs=2) and box[2] == pytest.approx(20, abs=2)
    _, box = lit(shape="ellipse", x=25, y=50, size=20, width=40)
    assert (box[0] + box[1]) / 2 == pytest.approx(50, abs=1)
    for shape in ("arrow", "ellipse", "rectangle", "point"):  # en una esquina caben completas
        _, box = lit(shape=shape, anchor=(2, 2), size=20)
        assert box[0] > 100 and box[1] < 199 and box[2] > 50 and box[3] < 99, shape


def test_range_filters_features_without_changing_the_layer(project):
    from owen.simbologia.animacion import sources
    from owen.simbologia.animacion.render import FrameRenderer

    layer = make_layer("Polygon")
    project.addMapLayer(layer)
    states = sources.layer_states(project)

    def drawn(cumulative, smooth=False):
        animation = _animation()
        animation.crs = "EPSG:4326"
        sources.from_range(animation, layer, '"pob"', _key(2, 1, 5, layers=states), 2, 1.0, cumulative, smooth)
        renderer = FrameRenderer(animation, _settings([layer], (-1, -1, 5, 2), crs="EPSG:4326"), (200, 100), 10)
        return animation, [(_pixels(renderer.image_at(t)) > 0).any(axis=2).sum() for t in (0, 1)]

    # 10 a 400 en dos tramos: 7 entidades hasta 205 y 1 después
    animation, (first, second) = drawn(False)
    assert first == pytest.approx(second * 7, rel=0.1)
    assert [(k.low, k.high) for k in animation.keyframes] == [(10, 205), (205, 400), (205, 400)]
    assert animation.view_at(0.9).high == 205
    animation, (first, everything) = drawn(True)
    assert everything == pytest.approx(second * 8, rel=0.1)
    animation, _ = drawn(True, smooth=True)
    assert animation.view_at(0.5).high == pytest.approx(302.5)
    assert layer.subsetString() == ""
    from owen.simbologia.animacion.model import AnimationError

    with pytest.raises(AnimationError):
        sources.from_range(animation, layer, '"tipo"', _key())
    with pytest.raises(AnimationError):
        sources.from_range(animation, layer, '"area"', _key(), 2)


@pytest.mark.parametrize("side, red, green", [
    ("Left", (50, 150), (50, 50)), ("Right", (50, 50), (50, 150)), ("Top", (75, 100), (25, 100)),
    ("Bottom", (25, 100), (75, 100))])
def test_swipe_reveals_what_is_below(project, side, red, green):
    from owen.simbologia.animacion.model import Animation
    from owen.simbologia.animacion.render import FrameRenderer

    top = _square(project, "255,0,0,255", "arriba")
    below = _square(project, "0,255,0,255", "abajo")
    states = {top.id(): 1.0, below.id(): 1.0}
    animation = _animation(_key(5, 5, 10, layers=states), _key(5, 5, 10, layers=states, swipe=100))
    animation.swipe = {"layer": top.id(), "side": side}
    animation = Animation.from_json(animation.to_json())
    renderer = FrameRenderer(animation, _settings([top, below], (0, 0, 10, 10)), (200, 100), 10)
    half = _pixels(renderer.image_at(1))
    assert tuple(half[red]) == (0, 0, 255) and tuple(half[green]) == (0, 255, 0)
    assert tuple(_pixels(renderer.image_at(0))[green]) == (0, 0, 255)
    assert tuple(_pixels(renderer.image_at(2))[red]) == (0, 255, 0)


def _shapes_layer(geometry, *wkt):
    from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer

    layer = QgsVectorLayer(f"{geometry}?crs=EPSG:3857", "formas", "memory")
    for text in wkt:
        feature = QgsFeature()
        feature.setGeometry(QgsGeometry.fromWkt(text))
        layer.dataProvider().addFeatures([feature])
    return layer


def test_morph_keeps_originals_and_does_not_twist(project):
    from qgis.core import QgsGeometry

    from owen.simbologia.animacion import morph
    from owen.simbologia.animacion.model import AnimationError

    square = "POLYGON((0 0, 10 0, 10 10, 0 10, 0 0))"
    moved = "POLYGON((30 10, 20 10, 20 0, 30 0, 30 10))"  # otro inicio
    reverse = "POLYGON((20 0, 20 10, 30 10, 30 0, 20 0))"  # otro sentido
    for other in (moved, reverse):
        half = morph.intermediate([QgsGeometry.fromWkt(square), QgsGeometry.fromWkt(other)], "polygon", 2)
        assert half[0].asWkt() == QgsGeometry.fromWkt(square).asWkt() and half[2].area() == 100
        assert half[1].area() == pytest.approx(100, rel=0.01)
        assert half[1].boundingBox().center().x() == pytest.approx(15, abs=0.1)
    layer = _shapes_layer("Polygon", square, moved, "POLYGON((0 20, 10 20, 5 30, 0 20))")
    features = list(layer.getFeatures())
    result = morph.morph_layer(layer, features, start=1.0, duration=2.0)
    extent = (0, 0, 40, 20)
    box = lambda s: (_frame(result, 0, extent, seconds=s) > 0).any(axis=2)  # noqa: E731
    assert box(0)[:, :60].sum() == pytest.approx(box(1).sum()) and box(0)[75, 25] and not box(0)[75, 125]
    assert box(2)[75, 125] and not box(2)[75, 25]
    assert (_frame(result, 0, extent) != _frame(result, 7, extent)).any()  # en el mapa va en ciclo
    with pytest.raises(AnimationError):
        morph.morph_layer(layer, features[:1])


@pytest.mark.parametrize("geometry, a, b", [
    ("Point", "POINT(0 0)", "POINT(10 0)"), ("LineString", "LINESTRING(0 0, 0 10)", "LINESTRING(10 10, 10 0)")])
def test_morph_points_and_lines(project, geometry, a, b):
    from owen.simbologia.animacion import morph

    layer = _shapes_layer(geometry, a, b)
    shapes = morph.intermediate([f.geometry() for f in layer.getFeatures()], geometry[:4].lower().replace("poin", "point"), 2)
    box = shapes[1].boundingBox()
    assert (box.xMinimum(), box.xMaximum()) == pytest.approx((5, 5))
    result = morph.morph_layer(layer, list(layer.getFeatures()), duration=1.0)
    assert _frame(result, 0, (-5, -5, 15, 15), seconds=0.5).any()


def test_dock_shapes_range_swipe_and_morph(dock, project):
    layer = make_layer("Polygon")
    project.addMapLayer(layer)
    dock.canvas.setLayers([layer])
    dock.iface.active = layer
    dock.add_view()
    dock.tabs.setCurrentIndex(1)
    dock.add_shape("arrow")
    assert not dock.shape_line.isHidden() and dock.text.isHidden() and dock.shape_fill.isHidden()
    dock.preview.clicked.emit(20.0, 80.0)
    arrow = dock.animation.overlays[0]
    assert (arrow.x, arrow.y) == (20, 80)
    dock.shape_rotation.setValue(45)
    assert (arrow.x, arrow.rotation) == (20, 45)
    dock.anchor.setCurrentIndex(0)
    assert arrow.x is None
    dock.add_shape("rectangle")
    assert not dock.shape_fill.isHidden() and dock.animation.overlays[1].fill == ""

    assert dock.low.isHidden() and dock.swipe.isHidden()
    dock.create_from_range(layer, '"pob"', 4, 0.5, True, False)
    assert len(dock.animation.keyframes) == 6 and not dock.low.isHidden()
    dock.list.setCurrentRow(2)
    exact = dock.animation.keyframes[2].high
    dock.high.setValue(300)
    assert dock.animation.keyframes[2].high == 300 and exact == pytest.approx(205)
    dock.remove_range()
    assert dock.low.isHidden() and dock.animation.keyframes[2].low is None
    dock.create_swipe(layer, "Top")
    assert [k.swipe for k in dock.animation.keyframes] == [0, 0, 100, 100, 100, 100]
    dock.remove_swipe()
    assert dock.swipe.isHidden()

    layer.selectByIds([f.id() for f in layer.getFeatures()][:3])
    before = len(project.mapLayers())
    dock.create_morph(layer, '-"pob"', 0, 1)
    assert len(project.mapLayers()) == before + 1
    dock.create_morph(layer, '"tipo" ||', 0, 1)  # expresión no válida: solo avisa
    assert len(project.mapLayers()) == before + 1
    for index in range(dock.tabs.count()):
        assert dock.tabs.widget(index).widget().minimumSizeHint().width() <= 345, dock.tabs.tabText(index)
