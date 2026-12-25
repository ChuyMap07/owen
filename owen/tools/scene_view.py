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
MAX_BOOKMARKS = 40
WALL_POINTS = 1200                           # puntos por lado de las paredes
_EDGES = {}                                  # {(archivo, fecha): bordes y altitudes}
SAVED = ("id", "name", "dem", "rect", "epsg", "exaggeration", "side", "walls", "map", "open", "camera", "buildings", "expression", "source_layer", "native", "request",
         "bookmarks", "background")
BACKGROUNDS = {"claro": "#dfe7ec", "cielo": "#a9cbe6", "blanco": "#ffffff", "oscuro": "#1c2126"}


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


def tune_effects(settings, side):
    """Las sombras de QGIS sólo llegan a 1.5 km de la cámara y la profundidad mira 25 m alrededor: en una escena de kilómetros no se ven.
    Python no tiene esas clases, así que se cambian en el XML de la vista (las capas y el terreno se ponen después)."""
    from qgis.core import Qgis, QgsReadWriteContext
    from qgis.PyQt.QtXml import QDomDocument
    doc, context = QDomDocument("owen"), QgsReadWriteContext()
    xml = settings.writeXml(doc, context)
    sun = any(x.type() == Qgis.LightSourceType.Directional for x in settings.lightSources())
    if xml.isNull() or not sun:
        return
    for tag, values in (("shadow-rendering", {"max-shadow-rendering-distance": int(max(1500, 4 * side)), "shadow-map-resolution": 4096, "selected-directional-light": 0}),
                        ("screen-space-ambient-occlusion", {"radius": max(25.0, side / 30), "intensity": 3})):
        part = xml.firstChildElement(tag)
        if part.isNull():
            return
        for k, v in values.items():
            part.setAttribute(k, str(v))
    settings.readXml(xml, context)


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
        self.busy = self.tuned = False
        self.identify = False                # con «Identificar» encendido las paredes se quitan: QGIS las contesta a ellas


class Book:
    """Las escenas del proyecto abierto."""

    def __init__(self, iface):
        from qgis.core import QgsProject
        self.iface, self.scenes, self.ask = iface, {}, None
        self.run = None                      # ejecuta una herramienta de Owen: run(nombre, argumentos)
        self.target = None                   # la escena que espera el terreno que se está preparando
        self.loading = False
        self.grounded = {}                   # escena → el MDE que se eligió en Simbología avanzada
        project = QgsProject.instance()
        self._links = [(iface.projectRead, self.load), (iface.newProjectCreated, self.load), (project.writeProject, self._remember_cameras),
                       (iface.mapCanvas().layersChanged, self._map_changed),
                       (project.layersWillBeRemoved, self._let_go)]
        root = project.layerTreeRoot()
        self._links += [(getattr(root, name), self._tree_changed) for name in ("visibilityChanged", "addedChildren", "removedChildren", "nameChanged")]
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

    def _text(self):
        """Lo que se guarda: una escena que todavía no tiene terreno no pasa al proyecto."""
        return json.dumps([s.data for s in self.scenes.values() if s.data["dem"]], ensure_ascii=False)

    def _save(self):
        from qgis.core import QgsProject
        if not self.loading:
            QgsProject.instance().writeEntry(SCOPE, ENTRY, self._text())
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
        sid = self.target if self.target in self.scenes else next(
            (k for k, s in self.scenes.items() if s.data["dem"] == data["dem"] and s.data["rect"] == data["rect"]), None)
        fresh = sid is None or not self.scenes[sid].data["dem"]
        if sid is None:
            sid = uuid.uuid4().hex[:8]
            self.scenes[sid] = _Scene(dict.fromkeys(SAVED))
        scene = self.scenes[sid]
        name = scene.data["name"] or self._free_name(tr("Escena: %s") % data["name"])
        if scene.data["dem"] not in (None, "", data["dem"]) or scene.data["rect"] not in (None, data["rect"]):
            scene.data["bookmarks"] = None   # eran de otro lugar
            scene.old.append(scene.terrain)
            scene.terrain = None
        scene.data.update(data, id=sid, name=name, open=True, map=maps.active_id(), camera=None)
        scene.layers = list(layers)
        there = _alive(scene.canvas)
        self.show(sid)
        if there:                            # si se acaba de crear, ya quedó lista
            self._dress(scene)
            self.look(sid)
            page = self.page(sid)
            if page is not None:
                page.zone_done()
        self._state(sid)
        self._save()
        return sid, fresh

    # -------------------------------------------------------- escena nueva
    def manager(self):
        return maps.manager()

    def page(self, sid):
        m = maps.manager()
        return m.scene_pages.get(sid) if m is not None else None

    def open_from_panel(self, terrain, scale, outline):
        """«Abrir vista 3D» de Simbología avanzada: la escena que ya hay, o una nueva si se eligió otro terreno. Devuelve su id."""
        sid = self.current()
        if sid is None or terrain is not None and self.grounded.get(sid) != terrain.id():
            sid = self.create(terrain)
            if sid is None:
                return None
            if terrain is not None:
                self.grounded[sid] = terrain.id()
        else:
            self.show(sid)
        scene = self.scenes[sid]
        if scale != 1 and scene.data["dem"] and scale != scene.data["exaggeration"]:
            self.change(sid, exaggeration=scale)
        if _alive(scene.canvas):
            edges = self.action(sid, "m3DActionEnableEyeDome")
            if edges is not None and edges.isChecked() != outline:
                edges.trigger()
        return sid

    def create(self, terrain=None):
        """Una pestaña de escena vacía. Si el mapa ya enseña una zona, se arma con ella; si no, la pregunta ahí mismo."""
        used, k = {s.data["name"] for s in self.scenes.values()}, 1
        while tr("Escena %d") % k in used:
            k += 1
        sid = uuid.uuid4().hex[:8]
        self.scenes[sid] = _Scene(dict(dict.fromkeys(SAVED), id=sid, name=tr("Escena %d") % k, dem="", open=True, walls=True, map=maps.active_id()))
        if self._attach() is None:
            del self.scenes[sid]
            if callable(self.ask):
                self.ask(tr("muéstrame este mapa en 3D"))
            return None
        self.show(sid)
        if self._view_fits():
            self.make(sid, "", terrain.id() if terrain is not None else "")
        elif terrain is not None:
            self.make(sid, terrain.name(), terrain.id())
        return sid

    def _view_fits(self):
        """¿Lo que se ve en el mapa cabe en una escena?"""
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject
        canvas = self.iface.mapCanvas()
        crs = canvas.mapSettings().destinationCrs()
        if not canvas.layers() or not crs.isValid():
            return False
        try:
            box = QgsCoordinateTransform(crs, QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance()).transformBoundingBox(canvas.extent())
        except Exception:  # noqa: BLE001 - la vista se sale del mundo
            return False
        return box.isFinite() and 0 < box.width() < 5 and 0 < box.height() < 5

    def grounds(self):
        """Ráster del proyecto que pueden ser un modelo de elevación."""
        from .qgis_tools import own_layers
        return [x for x in own_layers() if hasattr(x, "bandCount") and x.providerType() == "gdal" and x.bandCount() == 1]

    def make(self, sid, area, dem=""):
        """Prepara el terreno y lo pone en esta escena. Los errores se dicen en su página."""
        from . import background
        page = self.page(sid)
        if self.scenes.get(sid) is None or page is None:
            return
        if page.setup is None:
            page.ask_zone(cancel=page.content is not None)
        setup = page.setup
        if self.target is not None or background._current is not None or not callable(self.run):
            setup.say(tr("Owen está ocupado con otra tarea. Espera a que termine y vuelve a intentarlo."))
            return
        def listen(percent, text=""):
            if page.setup is setup:
                setup.busy(True, percent, text)
        old, self.target = background._listener, sid
        background.set_progress_listener(listen)
        setup.busy(True, -1, tr("Preparo el terreno…"))
        problem = ""
        try:
            args = {"area": area or "vista del mapa"}
            if dem:
                args["dem"] = dem
            self.run("view_3d", args)
        except background.Cancelled:
            problem = tr("Lo detuviste.")
        except Exception as exc:  # noqa: BLE001 - el mensaje de la herramienta ya es claro
            problem = str(exc)
        finally:
            self.target = None
            background.set_progress_listener(old)
            background.reset_cancel()
        page = self.page(sid)
        if page is not None and page.setup is setup:
            setup.busy(False)
            if self.scenes[sid].data["dem"] and not problem:
                page.zone_done()
            else:
                setup.say(problem or tr("Esta versión de QGIS no puede mostrar la escena aquí. La abrí en tu navegador."))

    def halt(self):
        from . import background
        background.cancel_current()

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
        if page is not None and d["dem"]:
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
        if not scene.data["dem"]:            # todavía no se sabe de dónde es
            page = self.page(sid)
            if page is not None and page.setup is None:
                page.ask_zone()
            return
        self._note(sid)
        if not _alive(scene.widget):
            self._build(sid)
        elif _alive(scene.canvas):
            QTimer.singleShot(50, lambda: _repaint(scene))

    def close(self, sid):
        """Cierra la pestaña; la escena sigue en el Catálogo."""
        if sid in self.scenes and not self.scenes[sid].data["dem"]:
            if self.target == sid:           # se cierra a medio preparar
                self.halt()
            self.delete(sid)
        elif sid in self.scenes:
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
            before, docks = _widgets(), _docks(self.iface)
            # QGIS olvida una vista cerrada un momento después: repetir su nombre le quitaría la nueva
            scene.native = scene.data["native"] = "Owen 3D %s" % uuid.uuid4().hex[:8]
            with _framed(scene.data):
                scene.canvas = self.iface.createNewMapCanvas3D(scene.native)
            for dock in _docks(self.iface) - docks:      # su panel de identificar aparece vacío al crear la primera vista
                dock.hide()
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
        if not scene.tuned:
            scene.tuned = True
            tune_effects(settings, side)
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
            settings.setBackgroundColor(QColor(BACKGROUNDS.get(d["background"], BACKGROUNDS["claro"])))
        finally:
            scene.busy = False
        self._apply(scene)

    def _rescale(self, scene):
        """QGIS estira las altitudes pero no la extrusión: terrazas y curvas llevan la exageración en su altura."""
        for layer in self._map_layers(scene):
            config = symbol3d.saved(layer) if symbol3d.can_rise(layer) else None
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
        return ([scene.walls] if scene.walls is not None and not block and not scene.identify else []) + keep + [scene.terrain]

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

    def identifying(self, sid, on):
        """El rayo de «Identificar» atraviesa el terreno y siempre topa con las paredes o el piso: mientras se usa, no están."""
        scene = self.scenes.get(sid)
        if scene is not None and scene.identify != bool(on):
            scene.identify = bool(on)
            self._apply(scene)

    def _let_go(self, ids):
        """Se van a borrar capas del proyecto: antes salen de las vistas. QGIS las quita un momento después, con la capa ya borrada, y se cierra."""
        gone = set(ids)
        for scene in self.scenes.values():
            if _alive(scene.canvas):
                settings, was = scene.canvas.mapSettings(), scene.busy
                keep = [x for x in settings.layers() if x.id() not in gone]
                scene.busy = True
                try:
                    if len(keep) != len(settings.layers()):
                        settings.setLayers(keep)
                finally:
                    scene.busy = was

    def _map_changed(self, *_):
        from qgis.PyQt.QtCore import QTimer
        for scene in self.scenes.values():
            if scene.canvas is not None:
                QTimer.singleShot(0, lambda s=scene: self._apply(s))

    def _tree_changed(self, *_):
        m = maps.manager()
        for page in (m.scene_pages.values() if m is not None else ()):
            page.contents.later()

    # -------------------------------------------------------- cambios
    def change(self, sid, exaggeration=None, side=None, walls=None):
        """Lo que se mueve desde la barra de la escena."""
        scene = self.scenes.get(sid)
        if scene is None or not scene.data["dem"]:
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
        if not self.scenes[sid].data["dem"]:
            return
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

    # -------------------------------------------------------- lo que pide la cinta
    def action(self, sid, name):
        """Una acción de la vista 3D de QGIS por su nombre interno o, si no lo trae (QGIS 4.0), por su texto."""
        from qgis.PyQt.QtCore import QObject
        scene = self.scenes.get(sid)
        if scene is None or not _alive(scene.widget):
            return None
        return scene.widget.findChild(QObject, name) or _action_by_text(scene.widget, name)

    def state(self, sid):
        """Lo que enseña el Contenido: nombre, capas de su mapa de arriba a abajo con su casilla, terreno y paredes."""
        from qgis.core import QgsProject
        scene = self.scenes.get(sid)
        if scene is None:
            return None
        d = scene.data
        if d["map"] in (None, maps.active_id()):
            found = [(n.layer(), n.itemVisibilityChecked()) for n in QgsProject.instance().layerTreeRoot().findLayers()
                     if n.layer() is not None and not n.layer().customProperty("owen_ubicacion")]
        else:
            found = [(x, True) for x in scene.layers if _living(x)]
        return {"name": d["name"] or "", "layers": found, "walls": bool(d["walls"]), "dem": _ground_name(d) if d["dem"] else ""}

    def show_layer(self, sid, layer_id, on):
        from qgis.core import QgsProject
        node = QgsProject.instance().layerTreeRoot().findLayer(layer_id)
        if node is not None:
            node.setItemVisibilityCheckedParentRecursive(True) if on else node.setItemVisibilityChecked(False)

    def zoom_layer(self, sid, layer_id):
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject, QgsRectangle, QgsVector3D
        scene = self.scenes[sid]
        layer = next((x for x, _on in self.state(sid)["layers"] if x.id() == layer_id), None)
        now = self._camera(scene) if _alive(scene.canvas) else None
        if layer is None or now is None:
            return
        try:
            box = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:%d" % scene.data["epsg"]), QgsProject.instance()).transformBoundingBox(layer.extent())
        except Exception:  # noqa: BLE001 - la capa no se puede llevar al SRC de la escena
            return
        box = box.intersect(QgsRectangle(*scene.data["rect"]))
        if box.isEmpty() and box.width() <= 0 and box.height() <= 0:
            self.iface.messageBar().pushMessage(tr("Escena 3D"), tr("«%s» no está en la zona de esta escena.") % layer.name())
            return
        scene.canvas.cameraController().setLookingAtMapPoint(QgsVector3D(box.center().x(), box.center().y(), now[2]),
                                                             max(200.0, 1.4 * math.hypot(box.width(), box.height())), now[4], now[5])

    def _move(self, sid, **changes):
        from qgis.core import QgsVector3D
        scene = self.scenes.get(sid)
        now = self._camera(scene) if scene is not None and _alive(scene.canvas) else None
        if now is not None:
            distance, pitch, yaw = (changes.get(k, v) for k, v in (("distance", now[3]), ("pitch", now[4]), ("yaw", now[5])))
            scene.canvas.cameraController().setLookingAtMapPoint(QgsVector3D(*now[:3]), max(10.0, distance), min(89.0, max(0.0, pitch)), yaw % 360)

    def zoom(self, sid, factor=1.0, distance=None):
        now = self.camera(sid)
        if now is not None:
            self._move(sid, distance=distance or now[3] * factor)

    def turn(self, sid, degrees):
        """Gira la cámara; sin grados, pone el norte arriba."""
        now = self.camera(sid)
        if now is not None:
            self._move(sid, yaw=0.0 if degrees is None else now[5] + degrees)

    def tilt(self, sid, degrees):
        now = self.camera(sid)
        if now is not None:
            self._move(sid, pitch=now[4] - degrees)

    def camera(self, sid):
        scene = self.scenes.get(sid)
        return self._camera(scene) if scene is not None and _alive(scene.canvas) else None

    def under(self, sid, pos):
        """(longitud, latitud, altitud) de lo que hay bajo el ratón, o None."""
        scene, page = self.scenes.get(sid), self.page(sid)
        point = page.glass_point(pos) if page is not None else None
        if point is None or scene is None or not _alive(scene.canvas) or not hasattr(scene.canvas, "castRay"):
            return None
        from qgis._3d import QgsRayCastContext
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsPointXY, QgsProject
        hits = scene.canvas.castRay(point, QgsRayCastContext()).terrainHits()
        if not hits:
            return None
        p = min(hits, key=lambda h: h.distance()).mapCoordinates()
        try:
            geo = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:%d" % scene.data["epsg"]), QgsCoordinateReferenceSystem("EPSG:4326"),
                                         QgsProject.instance()).transform(QgsPointXY(p.x(), p.y()))
        except Exception:  # noqa: BLE001 - fuera del SRC
            return None
        return geo.x(), geo.y(), p.z() / scene.data["exaggeration"]

    def selected(self, sid):
        scene = self.scenes.get(sid)
        return sum(x.selectedFeatureCount() for x in self._map_layers(scene) if hasattr(x, "selectedFeatureCount")) if scene is not None else 0

    def background(self, sid, key):
        from qgis.PyQt.QtGui import QColor
        scene = self.scenes[sid]
        scene.data["background"] = key
        if _alive(scene.canvas):
            scene.canvas.mapSettings().setBackgroundColor(QColor(BACKGROUNDS[key]))
        self._save()

    def bookmarks(self, sid):
        return self.scenes[sid].data["bookmarks"] or [] if sid in self.scenes else []

    def add_bookmark(self, sid, name):
        now = self.camera(sid)
        if now is not None:
            self.scenes[sid].data["bookmarks"] = (self.bookmarks(sid) + [[name, now]])[-MAX_BOOKMARKS:]
            self._save()

    def go_bookmark(self, sid, i):
        self.scenes[sid].data["camera"] = list(self.bookmarks(sid)[i][1])
        self.look(sid)

    def drop_bookmark(self, sid, i):
        del self.scenes[sid].data["bookmarks"][i]
        self._save()

    BASEMAPS = (("esri satelite", "Imagen de satélite"), ("openstreetmap", "OpenStreetMap"))

    def basemap(self, key):
        """Pone un mapa base debajo de las capas; sin clave, los apaga todos."""
        from qgis.core import QgsProject
        found = [n for n in QgsProject.instance().layerTreeRoot().findLayers() if n.layer() is not None and "type=xyz" in n.layer().source()]
        for n in found:
            n.setItemVisibilityChecked(False)
        there = next((n for n in found if key and n.layer().customProperty("owen_mapa_base") == key), None)
        if there is not None:
            there.setItemVisibilityCheckedParentRecursive(True)
        elif key and callable(self.run):
            try:
                self.run("add_basemap", {"name": key})
                nodes = QgsProject.instance().layerTreeRoot().findLayers()
                if nodes and nodes[-1].layer() is not None:
                    nodes[-1].layer().setCustomProperty("owen_mapa_base", key)
            except Exception as exc:  # noqa: BLE001 - el mensaje de la herramienta ya es claro
                self.iface.messageBar().pushMessage(tr("Escena 3D"), str(exc))

    def to_map(self, sid):
        """Vuelve al mapa de la escena, para dibujar en él."""
        m = maps.manager()
        if m is not None:
            m.catalog_open("map:" + str(self.scenes[sid].data["map"] or maps.active_id()))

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
        done = [k for k, s in self.scenes.items() if s.data["dem"]]      # una escena sin terreno todavía no cuenta
        if key.startswith("scene:") and key[6:] in done:
            return key[6:]
        return next((k for k in reversed(done) if self.scenes[k].canvas is not None), done[-1] if done else None)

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
        if not self.scenes[sid].data["dem"]:
            return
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
            QgsProject.instance().writeEntry(SCOPE, ENTRY, self._text())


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
            and (d.get("background") is None or d["background"] in BACKGROUNDS)
            and (d.get("bookmarks") is None or isinstance(d["bookmarks"], list) and len(d["bookmarks"]) <= MAX_BOOKMARKS and all(
                isinstance(b, list) and len(b) == 2 and isinstance(b[0], str) and isinstance(b[1], list) and len(b[1]) == 6 and all(number(v) for v in b[1])
                for b in d["bookmarks"]))
            and all(d.get(k) is None or isinstance(d[k], str) for k in ("map", "buildings", "expression", "source_layer", "native")))


def _later(*layers):
    """Suelta capas propias un rato después: la vista 3D guarda sus direcciones y, si se borran antes de que las quite, QGIS se cierra."""
    from qgis.PyQt.QtCore import QTimer
    keep = [x for x in layers if x is not None]
    if keep:
        QTimer.singleShot(5000, keep.clear)


def _ground_name(d):
    """«Copernicus de 30 m» o el nombre del MDE con que se armó."""
    stem = os.path.splitext(os.path.basename(d["dem"]))[0].replace("_sin_huecos", "")
    return tr("Copernicus de 30 m") if stem == "terreno_copernicus" else stem[8:].replace("_", " ") if stem.startswith("terreno_") else stem


# El texto original en inglés de cada acción; QGIS lo traduce a su propio idioma.
ACTION_TEXT = {"m3DActionCameraControl": "Camera Control", "m3DActionIdentify": "Identify", "m3DActionMeasurementLine": "Measurement Line",
               "m3DActionToggleOnScreenNavigation": "Toggle On-Screen Navigation", "m3DActionAnimations": "Animations",
               "m3DActionSaveAsImage": "Save as Image…", "m3DActionEnableShadows": "Show Shadows",
               "m3DActionEnableAmbientOcclusion": "Show Ambient Occlusion", "m3DActionEnableEyeDome": "Show Eye Dome Lighting",
               "m3DActionSync2DNavTo3D": "2D Map View Follows 3D Camera", "m3DActionSync3DNavTo2D": "3D Camera Follows 2D Map View",
               "m3DActionShowFrustumPolygon": "Show Visible Camera Area in 2D Map View",
               "m3DActionSetClippingPlanes": "Cross Section Tool", "m3DActionDisableCrossSection": "Disable Cross Section"}


def _action_by_text(widget, name):
    from qgis.PyQt.QtCore import QCoreApplication
    try:
        from qgis.PyQt.QtGui import QAction
    except ImportError:                      # Qt 5
        from qgis.PyQt.QtWidgets import QAction
    source = ACTION_TEXT.get(name)
    if not source:
        return None
    plain = lambda text: text.replace("&", "").rstrip(".… ").casefold()
    wanted = {plain(source), plain(QCoreApplication.translate("Qgs3DMapCanvasWidget", source))}
    return next((a for a in widget.findChildren(QAction) if plain(a.text()) in wanted), None)


def _docks(iface):
    """Los paneles de QGIS que están a la vista."""
    from qgis.PyQt.QtWidgets import QDockWidget
    return {x for x in iface.mainWindow().findChildren(QDockWidget) if x.isVisible()}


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


def start(iface, ask=None, run=None):
    """Lo llama el complemento al cargar, después de encender las pestañas."""
    if _STATE["book"] is None and iface is not None and hasattr(iface, "createNewMapCanvas3D"):
        _STATE["book"] = Book(iface)
    if _STATE["book"] is not None:
        _STATE["book"].ask = ask or _STATE["book"].ask
        _STATE["book"].run = run or _STATE["book"].run
        _STATE["book"]._attach()
    return _STATE["book"]


def stop():
    item, _STATE["book"] = _STATE["book"], None
    if item is not None:
        item.stop()
