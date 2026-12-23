"""Las escenas 3D del proyecto: cada una vive en una pestaña junto a los mapas, como en ArcGIS Pro.

Owen usa la vista 3D de QGIS (dibuja por partes, según el acercamiento: por eso aguanta escenas de cientos de kilómetros) y le agrega
paredes macizas en los bordes. La vista sigue las capas encendidas de su mapa. La lista de escenas se guarda en el proyecto; la vista
3D se abre hasta que la persona entra a su pestaña, para que abrir un proyecto no cueste nada.
"""
import json
import math
import os
import uuid
from contextlib import contextmanager

from ..core import maps
from ..core import scene3d as S
from ..core import symbol3d
from ..core.i18n import tr

SCOPE, ENTRY = "owen", "escenas_3d"
WALL_POINTS = 1200                           # puntos por lado de las paredes
_EDGES = {}                                  # {(archivo, fecha): bordes y altitudes}
SAVED = ("id", "name", "dem", "rect", "epsg", "exaggeration", "side", "walls", "map", "open", "camera", "buildings", "expression", "source_layer", "native", "request")


class Unavailable(RuntimeError):
    """Esta versión de QGIS no deja preparar la vista 3D desde un complemento."""


def ready(iface):
    """La vista 3D se puede manejar por completo desde QGIS 3.42; en las anteriores Owen usa su página 3D."""
    try:
        from qgis._3d import QgsDemTerrainSettings  # noqa: F401
    except ImportError:
        return False
    return iface is not None and hasattr(iface, "createNewMapCanvas3D")


def _alive(thing):
    if thing is None:
        return False
    try:
        thing.objectName()
        return True
    except RuntimeError:
        return False


# ------------------------------------------------------------------ capas de la escena
def tint(layer, low, high):
    """Colores por altura: verde abajo, ocre en medio y claro arriba."""
    from qgis.core import QgsColorRampShader, QgsRasterShader, QgsSingleBandPseudoColorRenderer
    from qgis.PyQt.QtGui import QColor
    high = max(high, low + 1e-3)
    ramp = QgsColorRampShader(low, high)
    ramp.setColorRampType(getattr(QgsColorRampShader, "Type", QgsColorRampShader).Interpolated)
    stops = ((0, "#5f8f62"), (.25, "#a3b873"), (.5, "#dcc98a"), (.75, "#b58a5e"), (1, "#f1ece4"))
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(low + (high - low) * t, QColor(c), "%.0f m" % (low + (high - low) * t))
                               for t, c in stops])
    shader = QgsRasterShader(low, high)
    shader.setRasterShaderFunction(ramp)
    layer.setRenderer(QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, shader))


def _edges(path):
    """(z de los cuatro lados, mínimo, máximo) del terreno, sin cargar la imagen completa."""
    import numpy as np
    from osgeo import gdal
    key = (str(path), os.path.getmtime(path))
    if key in _EDGES:
        return _EDGES[key]
    ds = gdal.Open(str(path))
    cols, rows = ds.RasterXSize, ds.RasterYSize
    band = ds.GetRasterBand(1)
    lines = {"n": band.ReadAsArray(0, 0, cols, 1).ravel(), "s": band.ReadAsArray(0, rows - 1, cols, 1).ravel(),
             "o": band.ReadAsArray(0, 0, 1, rows).ravel(), "e": band.ReadAsArray(cols - 1, 0, 1, rows).ravel()}
    low, high = band.ComputeRasterMinMax(False)
    _EDGES[key] = {k: np.where(v < -9000, low, v).astype(float) for k, v in lines.items()}, float(low), float(high)
    return _EDGES[key]


def walls_layer(path, rect, epsg, exaggeration):
    """Las paredes y el piso del bloque. Sus alturas van SIN exagerar: QGIS multiplica por la escala del relieve todo lo que tiene Z."""
    import numpy as np
    from qgis._3d import QgsPhongMaterialSettings, QgsPolygon3DSymbol, QgsVectorLayer3DRenderer
    from qgis.core import QgsFeature, QgsGeometry, QgsLineString, QgsMultiPolygon, QgsPoint, QgsPolygon, QgsVectorLayer
    from qgis.PyQt.QtGui import QColor
    edges, low, _high = _edges(path)
    x0, y0, x1, y1 = rect
    floor = low - .05 * max(x1 - x0, y1 - y0) / exaggeration

    def side(values, a, b):
        n = min(WALL_POINTS, len(values))
        # el centro de la primera celda no es el borde: se estira media celda a cada lado
        where = (np.linspace(0, 1, n + 1) * len(values) - .5).clip(0, len(values) - 1)
        z = np.interp(where, np.arange(len(values)), values)
        pts = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, float(h)) for t, h in zip(np.linspace(0, 1, n + 1), z)]
        out = QgsMultiPolygon()
        for p, q in zip(pts, pts[1:]):
            out.addGeometry(QgsPolygon(QgsLineString([QgsPoint(p[0], p[1], floor), QgsPoint(q[0], q[1], floor), QgsPoint(*q), QgsPoint(*p),
                                                      QgsPoint(p[0], p[1], floor)])))
        return out
    base = QgsMultiPolygon()
    base.addGeometry(QgsPolygon(QgsLineString([QgsPoint(x, y, floor) for x, y in ((x0, y0), (x0, y1), (x1, y1), (x1, y0), (x0, y0))])))
    parts = [side(edges["s"], (x0, y0), (x1, y0)), side(edges["e"][::-1], (x1, y0), (x1, y1)),
             side(edges["n"][::-1], (x1, y1), (x0, y1)), side(edges["o"], (x0, y1), (x0, y0)), base]
    layer = QgsVectorLayer("MultiPolygonZ?crs=EPSG:%d" % epsg, tr("Paredes"), "memory")
    layer.setCustomProperty("owen_ubicacion", True)        # privada: no aparece en las listas de Owen
    features = []
    for part in parts:
        f = QgsFeature()
        f.setGeometry(QgsGeometry(part))
        features.append(f)
    layer.dataProvider().addFeatures(features)
    layer.updateExtents()
    symbol = QgsPolygon3DSymbol()
    try:
        from qgis.core import Qgis
        symbol.setAltitudeClamping(Qgis.AltitudeClamping.Absolute)
    except AttributeError:
        pass
    symbol.setCullingMode(_no_culling())
    paint = QgsPhongMaterialSettings()
    paint.setDiffuse(QColor("#a58d72"))
    paint.setAmbient(QColor("#6d5a47"))
    paint.setSpecular(QColor("#000000"))
    symbol.setMaterialSettings(paint)
    renderer = QgsVectorLayer3DRenderer(symbol)
    renderer.setLayer(layer)
    layer.setRenderer3D(renderer)
    return layer


def _no_culling():
    from qgis._3d import Qgs3DTypes
    return getattr(Qgs3DTypes, "CullingMode", Qgs3DTypes).NoCulling


def raise_buildings(layer, expression):
    """Levanta los polígonos de la capa: su base sigue el terreno."""
    symbol3d.apply(layer, {"elevation": "relativa", "extrusion": "plana", "height": expression, "colors": "uno"})


class _Scene:
    def __init__(self, data):
        self.data = data                     # lo que se guarda en el proyecto (SAVED)
        self.canvas = self.widget = None
        self.native = ""                     # nombre con que QGIS conoce la vista
        self.terrain = self.walls = None     # capas propias, fuera del proyecto
        self.layers = []                     # las últimas capas de su mapa
        self.old = []                        # paredes que ya se cambiaron y la vista todavía puede tener en uso
        self.busy = False


class Book:
    """Las escenas del proyecto abierto."""

    def __init__(self, iface):
        from qgis.core import QgsProject
        self.iface, self.scenes, self.ask = iface, {}, None
        self.loading = False
        project = QgsProject.instance()
        self._links = [(iface.projectRead, self.load), (iface.newProjectCreated, self.load), (project.writeProject, self._remember_cameras),
                       (iface.mapCanvas().layersChanged, self._map_changed)]
        if hasattr(project, "aboutToBeCleared"):
            self._links.append((project.aboutToBeCleared, self._forget))
        for signal, slot in self._links:
            signal.connect(slot)
        self._attach()
        self.load()

    # -------------------------------------------------------- lista y proyecto
    def _attach(self):
        m = maps.manager()
        if m is not None and m.scene_book is not self:
            m.scene_book = self
        return m

    def items(self):
        return [(k, s.data["name"]) for k, s in self.scenes.items()]

    def name(self, sid):
        return self.scenes[sid].data["name"] if sid in self.scenes else ""

    def rename(self, sid, name):
        self.scenes[sid].data["name"] = name
        self._save()

    def _save(self):
        from qgis.core import QgsProject
        if not self.loading:
            QgsProject.instance().writeEntry(SCOPE, ENTRY, json.dumps([s.data for s in self.scenes.values()], ensure_ascii=False))
            QgsProject.instance().setDirty(True)

    def load(self, *_):
        """Lee las escenas del proyecto que se acaba de abrir. Las pestañas aparecen; la vista 3D espera a que se entre."""
        from qgis.core import QgsProject
        self._forget()
        text, _ok = QgsProject.instance().readEntry(SCOPE, ENTRY, "")
        try:
            found = json.loads(text) if text else []
        except ValueError:
            found = []
        self.loading = True
        try:
            for data in found if isinstance(found, list) else []:
                if not isinstance(data, dict) or not _valid(data):
                    continue
                self.scenes[data["id"]] = _Scene({k: data.get(k) for k in SAVED})
            self._drop_native()
            m = self._attach()
            if m is not None:
                for sid, scene in self.scenes.items():
                    if scene.data["open"]:
                        self._page(m, sid)
                m._refresh_catalog()
        finally:
            self.loading = False

    def _drop_native(self):
        """QGIS vuelve a abrir por su cuenta las vistas 3D que estaban a la vista al guardar; las de Owen las abre su pestaña."""
        from qgis.core import QgsProject
        for sid in self.scenes:
            name = self.scenes[sid].data["native"] or ""
            for close in (self.iface.closeMapCanvas3D, getattr(QgsProject.instance().viewsManager(), "remove3DView", None)):
                try:
                    if close is not None:
                        close(name)
                except (RuntimeError, AttributeError):
                    pass

    def _forget(self, *_):
        """Se cierra el proyecto: las páginas se van con él y no se guarda nada."""
        was, self.loading = self.loading, True
        try:
            for sid in list(self.scenes):
                self._shut(sid)
            self.scenes = {}
            S.LAST.clear()
        finally:
            self.loading = was

    def shutdown(self):
        """Se apagan las pestañas (o Owen): se cierran las vistas; la lista sigue guardada en el proyecto."""
        self._remember_cameras()
        for sid in list(self.scenes):
            self._shut(sid)
        m = maps.manager()
        if m is not None and m.scene_book is self:
            m.scene_book = None

    def stop(self):
        self.shutdown()
        for signal, slot in self._links:
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        self._links = []

    # -------------------------------------------------------- abrir y cerrar
    def open(self, data, layers=()):
        """Crea o actualiza una escena y la muestra. La misma zona reutiliza su pestaña. Devuelve (id, ¿es nueva?)."""
        sid = next((k for k, s in self.scenes.items() if s.data["dem"] == data["dem"] and s.data["rect"] == data["rect"]), None)
        fresh = sid is None
        if fresh:
            sid = uuid.uuid4().hex[:8]
            self.scenes[sid] = _Scene(dict.fromkeys(SAVED))
        scene = self.scenes[sid]
        name = scene.data["name"] or self._free_name(data["name"])
        scene.data.update(data, id=sid, name=name, open=True, map=maps.active_id(), camera=None)
        scene.layers = list(layers)
        there = scene.canvas is not None
        self.show(sid)
        if there:                            # si se acaba de crear, ya quedó lista
            self._dress(scene)
            self.look(sid)
        self._state(sid)
        self._save()
        return sid, fresh

    def _free_name(self, name):
        used, k, out = {s.data["name"] for s in self.scenes.values()}, 2, name
        while out in used:
            out, k = "%s (%d)" % (name, k), k + 1
        return out

    def _page(self, m, sid):
        page = m.add_scene_page(sid)
        self._state(sid, page)
        return page

    def _state(self, sid, page=None):
        m, d = maps.manager(), self.scenes[sid].data
        page = page or (m.scene_pages.get(sid) if m is not None else None)
        if page is not None:
            x0, y0, x1, y1 = d["rect"]
            page.show_state(d["exaggeration"], bool(d["walls"]), "%.1f × %.1f km" % ((x1 - x0) / 1000, (y1 - y0) / 1000))

    def show(self, sid):
        """Lleva a la pestaña de la escena; si no hay pestañas, a la ventana 3D de QGIS."""
        scene = self.scenes.get(sid)
        if scene is None:
            return
        m = self._attach()
        scene.data["open"] = True
        if m is not None and m.view_stack is not None:
            self._page(m, sid)
            m.show_scene_tab(sid)            # termina en `shown`
        else:
            self._build(sid)
            if _alive(scene.widget):
                scene.widget.window().show()
                scene.widget.window().raise_()

    def shown(self, sid):
        """La página de la escena está a la vista: si aún no tiene su vista 3D, se prepara."""
        from qgis.PyQt.QtCore import QTimer
        scene = self.scenes.get(sid)
        if scene is None:
            return
        self._note(sid)
        if not _alive(scene.widget):
            self._build(sid)
        elif _alive(scene.canvas):
            QTimer.singleShot(50, lambda: _repaint(scene))

    def close(self, sid):
        """Cierra la pestaña; la escena sigue en el Catálogo."""
        if sid in self.scenes:
            self._remember_cameras()
            self._shut(sid)
            self.scenes[sid].data["open"] = False
            self._save()

    def delete(self, sid):
        if sid in self.scenes:
            self._shut(sid)
            del self.scenes[sid]
            if not self.scenes:
                S.LAST.clear()
            self._save()
            m = maps.manager()
            if m is not None:
                m._refresh_catalog()

    def _shut(self, sid):
        scene, m = self.scenes[sid], maps.manager()
        native, scene.native = scene.native, ""
        scene.canvas = scene.widget = None
        if native:
            try:
                self.iface.closeMapCanvas3D(native)
            except RuntimeError:
                pass
        if m is not None:
            m.remove_scene_page(sid)
        _later(scene.walls, scene.terrain, *scene.old)
        scene.walls, scene.terrain, scene.old = None, None, []

    def _build(self, sid):
        """Abre la vista 3D de QGIS y la mete en la página."""
        from qgis.PyQt.QtCore import QTimer
        scene, m = self.scenes[sid], maps.manager()
        page = m.scene_pages.get(sid) if m is not None else None
        problem = "" if os.path.exists(scene.data["dem"]) else tr("No encuentro el terreno de esta escena (%s). Pídemela otra vez.") % scene.data["dem"]
        if not problem and not ready(self.iface):
            problem = tr("Esta versión de QGIS no puede mostrar la escena aquí. Pídeme «guárdala como página web».")
        if not problem:
            before = _widgets()
            # QGIS olvida una vista cerrada un momento después: repetir su nombre le quitaría la nueva
            scene.native = scene.data["native"] = "Owen 3D %s" % uuid.uuid4().hex[:8]
            with _framed(scene.data):
                scene.canvas = self.iface.createNewMapCanvas3D(scene.native)
            scene.widget = next((w for w in _widgets() if not any(w is b for b in before)), None)
            if scene.canvas is None or scene.widget is None:
                scene.canvas, scene.native = None, ""
                problem = tr("QGIS no abrió la vista 3D. Revisa que tu tarjeta de video admita OpenGL.")
        if problem:
            if page is None:
                raise Unavailable(problem)
            page.lost(problem)
            return
        scene.widget.destroyed.connect(lambda *_: self._gone(sid, scene))
        if page is not None:
            frame = scene.widget.window()
            page.put(scene.widget)
            if frame is not None and frame is not self.iface.mainWindow():
                frame.hide()
        else:
            scene.widget.window().setWindowTitle(self.name(sid))
        scene.canvas.mapSettings().layersChanged.connect(lambda: QTimer.singleShot(0, lambda: self._apply(scene)))
        self._dress(scene)
        self.look(sid)
        QTimer.singleShot(700, lambda: self.look(sid) if self.scenes.get(sid) is scene else None)     # al abrir, QGIS pone su propia cámara

    def _gone(self, sid, scene):
        """QGIS borró la vista por su cuenta."""
        if scene.native and self.scenes.get(sid) is scene:
            scene.native, scene.canvas, scene.widget = "", None, None
            m = maps.manager()
            page = m.scene_pages.get(sid) if m is not None else None
            if page is not None:
                page.lost(tr("La vista 3D se cerró. Vuelve a entrar a esta pestaña para abrirla."))

    # -------------------------------------------------------- contenido
    def _dress(self, scene):
        """Terreno, paredes, luz y capas de la vista."""
        from qgis._3d import QgsDemTerrainSettings
        from qgis.core import QgsCoordinateReferenceSystem, QgsProject, QgsRasterLayer, QgsRectangle
        from qgis.PyQt.QtGui import QColor
        d, settings = scene.data, scene.canvas.mapSettings()
        crs = QgsCoordinateReferenceSystem("EPSG:%d" % d["epsg"])
        if scene.terrain is None:
            scene.terrain = QgsRasterLayer(d["dem"], tr("Relieve"))
            scene.terrain.setCustomProperty("owen_ubicacion", True)
            _z, low, high = _edges(d["dem"])
            tint(scene.terrain, low, high)
        if scene.walls is not None:
            scene.old.append(scene.walls)
        scene.walls = walls_layer(d["dem"], d["rect"], d["epsg"], d["exaggeration"]) if d["walls"] else None
        if d["buildings"]:
            layer = maps.any_layer(d["buildings"]) or QgsProject.instance().mapLayer(d["buildings"])
            if layer is not None and layer.renderer3D() is None:
                raise_buildings(layer, d["expression"])
        self._rescale(scene)
        side = max(d["rect"][2] - d["rect"][0], d["rect"][3] - d["rect"][1])
        terrain = QgsDemTerrainSettings.create() if hasattr(QgsDemTerrainSettings, "create") else QgsDemTerrainSettings()
        terrain.setLayer(scene.terrain)
        terrain.setVerticalScale(d["exaggeration"])
        terrain.setMapTileResolution(1024)
        terrain.setResolution(65)
        terrain.setMaximumScreenError(1.5)
        terrain.setMaximumGroundError(max(.5, side / 40000))
        terrain.setSkirtHeight(side / 3000)
        scene.busy = True
        try:
            settings.setCrs(crs)
            settings.setExtent(QgsRectangle(*d["rect"]))
            settings.setTerrainSettings(terrain)
            settings.setTerrainShadingEnabled(True)
            settings.setBackgroundColor(QColor("#dfe7ec"))
        finally:
            scene.busy = False
        self._apply(scene)

    def _rescale(self, scene):
        """QGIS estira las altitudes pero no la extrusión: terrazas y curvas llevan la exageración en su altura."""
        for layer in self._map_layers(scene):
            config = symbol3d.saved(layer) if hasattr(layer, "renderer3D") else None
            if config and config["scaled"] and config["enabled"] and layer.customProperty("owen_escala3d") != scene.data["exaggeration"]:
                symbol3d.apply(layer, config, scene.data["exaggeration"])
                layer.setCustomProperty("owen_escala3d", scene.data["exaggeration"])

    def _map_layers(self, scene):
        if scene.data["map"] in (None, maps.active_id()):
            scene.layers = [x for x in self.iface.mapCanvas().layers() if x.crs().isValid()]
        return [x for x in scene.layers if _living(x)]

    def _wanted(self, scene):
        """Las capas encendidas de su mapa, de arriba a abajo; debajo el relieve y, sueltas, las paredes."""
        keep = self._map_layers(scene)
        block = any(x.customProperty("owen_relieve3d") == "terrazas" for x in keep)      # las terrazas ya traen sus costados
        return ([scene.walls] if scene.walls is not None and not block else []) + keep + [scene.terrain]

    def _apply(self, scene):
        if scene.busy or not _alive(scene.canvas) or scene.terrain is None:
            return
        scene.busy = True
        try:
            wanted, settings = self._wanted(scene), scene.canvas.mapSettings()
            if [x.id() for x in settings.layers()] != [x.id() for x in wanted]:
                settings.setLayers(wanted)
                self._rescale(scene)
                self.panel_changed(scene.data["id"])
            _later(*scene.old)
            scene.old = []
        finally:
            scene.busy = False

    def _map_changed(self, *_):
        from qgis.PyQt.QtCore import QTimer
        for scene in self.scenes.values():
            if scene.canvas is not None:
                QTimer.singleShot(0, lambda s=scene: self._apply(s))

    # -------------------------------------------------------- cambios
    def change(self, sid, exaggeration=None, side=None, walls=None):
        """Lo que se mueve desde la barra de la escena."""
        scene = self.scenes.get(sid)
        if scene is None:
            return
        d = scene.data
        if exaggeration is not None:
            d["exaggeration"] = float(exaggeration)
        if walls is not None:
            d["walls"] = bool(walls)
        if side is not None:
            d["side"] = side
        if _alive(scene.canvas):
            if exaggeration is not None or walls is not None:
                kept = None if side is not None or exaggeration is not None else self._camera(scene)
                self._dress(scene)
                if kept:
                    d["camera"] = kept
            if side is not None or exaggeration is not None:
                d["camera"] = None
                self.look(sid)
        S.LAST.update({k: v for k, v in (("exaggeration", exaggeration), ("look_from", side), ("walls", walls)) if v is not None})
        self._state(sid)
        self._save()

    def export(self, sid, kind):
        """Los botones de guardar escriben la petición en el chat, para que se vea qué se hizo y dónde quedó."""
        d = self.scenes[sid].data
        self._note(sid)
        words = {"pagina": tr("guarda la escena 3D como página web"), "glb": tr("guarda la escena 3D para Blender"),
                 "stl": tr("guarda la escena 3D para impresora 3D")}
        if callable(self.ask):
            self.ask(words[kind])

    def _note(self, sid):
        """Lo que se pidió para esta escena, para «ahora desde el norte» o «guárdala para Blender»."""
        d = self.scenes[sid].data
        S.LAST.clear()
        S.LAST.update(d["request"] or {}, exaggeration=d["exaggeration"], look_from=d["side"])

    def layers(self, sid):
        """Capas de la escena que se pueden levantar."""
        return self._map_layers(self.scenes[sid]) if sid in self.scenes else []

    def panel_changed(self, sid):
        """El panel «Capas 3D» vuelve a leer las capas."""
        m = maps.manager()
        page = m.scene_pages.get(sid) if m is not None else None
        if page is not None:
            page.layers_changed()

    def scale(self, sid):
        return self.scenes[sid].data["exaggeration"] if sid in self.scenes else 1.0

    def current(self):
        """La escena a la vista; si no, la última que se abrió."""
        m = maps.manager()
        key = (m.active_view_key or "") if m is not None else ""
        if key[6:] in self.scenes and key.startswith("scene:"):
            return key[6:]
        return next((k for k in reversed(self.scenes) if self.scenes[k].canvas is not None), next(reversed(self.scenes), None))

    def relief(self, sid, kind, interval=None):
        """Agrega terrazas o curvas con volumen al mapa de la escena. → (capa, intervalo, escalones)"""
        from qgis.core import QgsProject
        from . import scene_relief
        scene = self.scenes[sid]
        if scene.data["map"]:
            maps.focus(scene.data["map"])
        for old in [x for x in self.iface.mapCanvas().layers() if x.customProperty("owen_relieve3d") and x.name().endswith("· " + scene.data["name"])]:
            node = QgsProject.instance().layerTreeRoot().findLayer(old.id())
            if node is not None:
                node.setItemVisibilityChecked(False)             # dos relieves en el mismo sitio se tapan
        layer, step, count = scene_relief.make(scene, kind, interval)
        QgsProject.instance().addMapLayer(layer, False)
        QgsProject.instance().layerTreeRoot().insertLayer(0, layer)
        return layer, step, count

    def ask_relief(self, sid, kind):
        """Desde el menú de la escena: pregunta el intervalo y lo pide en el chat."""
        from qgis.PyQt.QtWidgets import QInputDialog
        from . import scene_relief
        _e, low, high = _edges(self.scenes[sid].data["dem"])
        good = scene_relief.nice_interval(max(1.0, high - low))
        step, ok = QInputDialog.getDouble(self.iface.mainWindow(), tr("Relieve con volumen"), tr("Metros entre un escalón y otro:"), good, .1, 5000, 1)
        if ok and callable(self.ask):
            self.ask((tr("haz terrazas apiladas en la escena 3D cada %g m") if kind == "terrazas"
                      else tr("haz curvas de nivel con volumen en la escena 3D cada %g m")) % step)

    # -------------------------------------------------------- cámara
    def look(self, sid):
        """Pone la cámara: donde la dejó la persona o, si no, de frente a la escena completa."""
        from qgis.core import QgsVector3D
        scene = self.scenes[sid]
        if not _alive(scene.canvas):
            return
        d, controller = scene.data, scene.canvas.cameraController()
        if d["camera"]:
            x, y, z, distance, pitch, yaw = d["camera"]
        else:
            x0, y0, x1, y1 = d["rect"]
            x, y = (x0 + x1) / 2, (y0 + y1) / 2
            _e, low, high = _edges(d["dem"])
            z = (low + (high - low) * .3) * d["exaggeration"]
            above = d["side"] == "arriba"
            pitch, yaw = (0.0, 0.0) if above else (58.0, float(S.SIDES[d["side"]]))
            # el bloque completo cabe a lo ancho y a lo alto con el campo de visión de QGIS (45°)
            size = scene.canvas.size()
            shape = max(.4, size.width() / max(1, size.height()))
            distance = math.hypot(x1 - x0, y1 - y0) * (1.25 if above else 1.15 if yaw % 90 else 1.0) * max(1.0, 1.3 / shape)
        controller.setLookingAtMapPoint(QgsVector3D(x, y, z), distance, pitch, yaw)

    def _camera(self, scene):
        if not _alive(scene.canvas):
            return scene.data["camera"]
        c = scene.canvas.cameraController()
        p = c.lookingAtMapPoint()
        values = [p.x(), p.y(), p.z(), c.distance(), c.pitch(), c.yaw()]
        return values if all(math.isfinite(v) for v in values) and c.distance() > 0 else None

    def _remember_cameras(self, *_):
        for scene in self.scenes.values():
            scene.data["camera"] = self._camera(scene)
        if self.scenes and not self.loading:
            from qgis.core import QgsProject
            QgsProject.instance().writeEntry(SCOPE, ENTRY, json.dumps([s.data for s in self.scenes.values()], ensure_ascii=False))


@contextmanager
def _framed(d):
    """QGIS prepara su vista con la extensión del proyecto y, si no hay capas, se queda trabado: mientras la crea, la extensión es la escena."""
    from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject, QgsRectangle, QgsReferencedRectangle
    project = QgsProject.instance()
    view, crs, own = project.viewSettings(), project.crs(), QgsCoordinateReferenceSystem("EPSG:%d" % d["epsg"])
    before, dirty = view.presetFullExtent(), project.isDirty()
    view.setPresetFullExtent(QgsReferencedRectangle(
        QgsCoordinateTransform(own, crs, project).transformBoundingBox(QgsRectangle(*d["rect"])) if crs.isValid() else QgsRectangle(*d["rect"]), crs if crs.isValid() else own))
    try:
        yield
    finally:
        view.setPresetFullExtent(before)
        project.setDirty(dirty)


def _valid(d):
    """El proyecto puede venir de otra persona: sólo se acepta lo que tiene la forma esperada."""
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)  # noqa: E731
    camera = d.get("camera")
    return (isinstance(d.get("id"), str) and d["id"].isalnum() and isinstance(d.get("name"), str) and isinstance(d.get("dem"), str)
            and isinstance(d.get("rect"), list) and len(d["rect"]) == 4 and all(number(v) for v in d["rect"])
            and d["rect"][0] < d["rect"][2] and d["rect"][1] < d["rect"][3] and isinstance(d.get("epsg"), int)
            and number(d.get("exaggeration")) and 0 < d["exaggeration"] <= 50 and (d.get("side") in S.SIDES or d.get("side") == "arriba")
            and str(d.get("native") or "Owen 3D ").startswith("Owen 3D ")
            and (camera is None or isinstance(camera, list) and len(camera) == 6 and all(number(v) for v in camera))
            and (d.get("request") is None or isinstance(d["request"], dict) and all(
                k in ("area", "layer", "height", "dem", "buildings") and isinstance(v, (str, int, float)) for k, v in d["request"].items()))
            and all(d.get(k) is None or isinstance(d[k], str) for k in ("map", "buildings", "expression", "source_layer", "native")))


def _later(*layers):
    """Suelta capas propias un rato después: la vista 3D guarda sus direcciones y, si se borran antes de que las quite, QGIS se cierra."""
    from qgis.PyQt.QtCore import QTimer
    keep = [x for x in layers if x is not None]
    if keep:
        QTimer.singleShot(5000, keep.clear)


def _living(layer):
    try:
        return layer.isValid()
    except RuntimeError:
        return False


def _widgets():
    from qgis.PyQt.QtWidgets import QApplication
    return [w for w in QApplication.allWidgets() if w.metaObject().className() == "Qgs3DMapCanvasWidget"]


def _repaint(scene):
    """La vista 3D sólo se dibuja cuando algo cambia: al volver a la pestaña se mueve la cámara una nada, o se vería lo que había antes ahí."""
    from qgis.PyQt.QtCore import QTimer
    if not _alive(scene.canvas):
        return
    c = scene.canvas.cameraController()
    p, distance, pitch, yaw = c.lookingAtMapPoint(), c.distance(), c.pitch(), c.yaw()

    def back():
        if _alive(scene.canvas):
            c.setLookingAtMapPoint(p, distance, pitch, yaw)
    c.setLookingAtMapPoint(p, distance * 1.0005, pitch, yaw)
    QTimer.singleShot(120, back)


_STATE = {"book": None}


def book():
    return _STATE["book"]


def context_line():
    """«Escena 3D abierta: «Cerro» (relieve ×2, vista desde el sur, con paredes)» para el modelo."""
    b = book()
    sid = b.current() if b is not None else None
    if not sid or not b.scenes[sid].data["open"]:
        return ""
    d = b.scenes[sid].data
    return "Escena 3D abierta: «%s» (relieve ×%g, vista desde %s, %s paredes)" % (
        d["name"], d["exaggeration"], "arriba" if d["side"] == "arriba" else "el " + d["side"], "con" if d["walls"] else "sin")


def start(iface, ask=None):
    """Lo llama el complemento al cargar, después de encender las pestañas."""
    if _STATE["book"] is None and iface is not None and hasattr(iface, "createNewMapCanvas3D"):
        _STATE["book"] = Book(iface)
    if _STATE["book"] is not None:
        _STATE["book"].ask = ask or _STATE["book"].ask
        _STATE["book"]._attach()
    return _STATE["book"]


def stop():
    item, _STATE["book"] = _STATE["book"], None
    if item is not None:
        item.stop()
