"""Fuentes de datos: descargar información oficial a la computadora del usuario.

Primera fuente: INEGI (cartas topográficas 1:50 000 en SHP, la edición más reciente). La primera vez se le pregunta
al usuario dónde guardar (por omisión su carpeta Descargas); cada carta llega ya descomprimida en una carpeta con
su clave (p. ej. «Descargas/H13A11») y con un LEEME_Owen.txt con las ligas de INEGI.

La red y la descompresión corren en otro hilo; QGIS sigue respondiendo y «Detener» cancela.
"""

import os
import threading
import time

from .registry import Param, ToolError

RISK_READ = "read"


def ask_download_dir(parent=None, force=False):
    """Carpeta de descargas. La primera vez (o con `force`) le pregunta al usuario; None si cancela."""
    from ..core import settings
    from ..core.i18n import tr
    current = settings.download_dir()
    if current and not force:
        try:                     # la carpeta elegida se borró o es una memoria sin conectar: se vuelve a crear
            os.makedirs(current, exist_ok=True)
            return current
        except OSError:
            pass
    downloads = settings.system_downloads()
    try:
        from qgis.PyQt.QtWidgets import QFileDialog, QMessageBox
        from qgis.utils import iface
    except ImportError:
        return downloads
    parent = parent or (iface.mainWindow() if iface else None)
    box = QMessageBox(parent)
    box.setWindowTitle(tr("Owen · Descargas"))
    box.setIcon(QMessageBox.Icon.Question if hasattr(QMessageBox, "Icon") else QMessageBox.Question)
    box.setText(tr("¿Guardo lo que descargue de las fuentes de datos (INEGI…) en tu carpeta Descargas?"))
    box.setInformativeText(downloads + "\n\n" + tr("Cada carta llega ya descomprimida, en una carpeta con su clave. "
                                                  "Puedes cambiarlo después en Configuración → Fuentes de datos."))
    role = getattr(QMessageBox, "ButtonRole", QMessageBox)
    yes = box.addButton(tr("Sí, en Descargas"), role.AcceptRole)
    other = box.addButton(tr("Elegir otra carpeta…"), role.ActionRole)
    box.addButton(tr("Cancelar"), role.RejectRole)
    box.setDefaultButton(yes)
    (getattr(box, "exec", None) or box.exec_)()
    clicked = box.clickedButton()
    if clicked is yes:
        path = downloads
    elif clicked is other:
        path = QFileDialog.getExistingDirectory(parent, tr("Carpeta para las descargas"), current or downloads)
        if not path:
            return None
    else:
        return None
    path = os.path.normpath(path)
    settings.set_download_dir(path)
    INDEX_WATCH.rearm()
    refresh_index_style()
    return path


def _in_thread(func, tick=None):
    """Ejecuta `func()` en otro hilo sin congelar QGIS. Devuelve su resultado o vuelve a lanzar su error. ``tick()`` se
    llama mientras tanto en este hilo (para mostrar el avance)."""
    from .background import close_connections
    box = {}

    def work():
        try:
            box["value"] = func()
        except BaseException as exc:  # noqa: BLE001 - se vuelve a lanzar en el hilo principal
            box["error"] = exc
        finally:
            close_connections()

    t = threading.Thread(target=work, daemon=True)
    t.start()
    try:
        from qgis.PyQt.QtCore import QCoreApplication
        pump = QCoreApplication.processEvents if QCoreApplication.instance() else None
    except ImportError:
        pump = None
    while t.is_alive():
        if pump:
            pump()
        if tick:
            tick()
        t.join(0.05)
    if "error" in box:
        raise box["error"]
    return box.get("value")


def _codes_from_layer(qtools, layer, selected_only=True):
    lyr = qtools.resolve_layer(layer, vector=True)
    from ..core import inegi
    names = [f.name() for f in lyr.fields()]
    pref = [n for n in names if n.upper() in ("CLAVE", "CVE_CARTA", "CVE", "CLAVE_CART", "CARTA", "CODIGO")]
    feats = list(lyr.selectedFeatures()) if selected_only and lyr.selectedFeatureCount() else []
    if not feats:
        if lyr.featureCount() > inegi.MAX_CHARTS:
            raise ToolError("Selecciona en «%s» las cartas que quieres (tiene %d) y vuelve a pedirlo."
                            % (lyr.name(), lyr.featureCount()))
        feats = list(lyr.getFeatures())
    codes = []
    for f in feats:
        for n in pref + [n for n in names if n not in pref]:
            c = inegi.valid_code(f[n]) if isinstance(f[n], str) else None
            if c:
                if c not in codes:
                    codes.append(c)
                break
    if not codes:
        raise ToolError("La capa «%s» no tiene un campo con claves de carta (p. ej. CLAVE = H13A11)." % lyr.name())
    return codes


def download_charts(codes, root, qtools=None, notify=None, cancelled=None):
    """Baja varias cartas; devuelve el dict de resultado de la herramienta."""
    from ..core import inegi
    root = os.path.normpath(root)        # «D:/Descargas» → «D:\Descargas» (sin diagonales mezcladas)
    results, errors = [], []
    total = len(codes)
    for i, code in enumerate(codes):
        if cancelled and cancelled():
            break
        base = 100.0 * i / total

        def step(text, frac=0.0, _b=base):
            if notify:
                notify(_b + 100.0 * frac / total, text)

        from ..core.i18n import tr
        step(tr("INEGI: busco %s…") % code)
        try:
            info = _in_thread(lambda c=code: inegi.find_chart(c))
            step((tr("INEGI: bajo %s (%s MB)…") % (code, info["size_mb"])) if info.get("size_mb")
                 else tr("INEGI: bajo %s…") % code, 0.1)

            def prog(got, whole, c=code):
                frac = (got / whole) if whole else 0.5
                step(tr("INEGI: bajo %s… %.1f MB") % (c, got / 1048576.0), 0.1 + 0.8 * min(frac, 1.0))
            out = _in_thread(lambda inf=info: inegi.download_chart(inf, root, progress=prog, cancelled=cancelled))
            results.append(dict(info, **out))
        except inegi.Cancelled:
            break
        except inegi.InegiError as exc:
            errors.append((code, str(exc)))
        except Exception as exc:  # noqa: BLE001
            errors.append((code, "error inesperado: %s" % exc))
    message = inegi.summary(results, errors, root)
    if results:
        refresh_index_style()
    if cancelled and cancelled() and len(results) + len(errors) < total:
        message += "\nDetenido: faltaron %d carta(s)." % (total - len(results) - len(errors))
    if not results and errors and not (cancelled and cancelled()):
        raise ToolError(message)
    return {"message": message, "folder": root,
            "charts": [{"code": r["code"], "title": r["title"], "edition": r["edition"], "folder": r["folder"],
                        "page_url": r["page_url"], "download_url": r["download_url"],
                        "already_downloaded": r.get("already", False), "shapefiles": len(r["shapefiles"])}
                       for r in results],
            "errors": [{"code": c, "error": e} for c, e in errors]}


def load_layers(items, add_field=True):
    """Agrega al mapa las capas de las cartas, sueltas arriba de la lista (sin grupos), cada una con el nombre de su carta
    («Curvas de nivel H13A11») y un campo virtual «carta» para distinguirlas aunque después se unan."""
    from qgis.core import QgsField, QgsProject, QgsVectorLayer
    from ..core import inegi
    try:
        from qgis.PyQt.QtCore import QMetaType
        string_type = QMetaType.Type.QString
    except (ImportError, AttributeError):
        from qgis.PyQt.QtCore import QVariant
        string_type = QVariant.String
    proj = QgsProject.instance()
    root = proj.layerTreeRoot()
    loaded, bad = [], []
    pos = 0
    for it in items:
        name = inegi.layer_name(it, items)
        # directo en la lista de capas, sin grupos (pedido del usuario); arriba, en el orden pedido
        old = [l for l in root.findLayers() if l.name() == name and l.layer() is not None and
               os.path.normcase(l.layer().source().split("|")[0]) == os.path.normcase(it["shp"])]
        if old:                                   # ya estaba cargada: no se duplica
            loaded.append((old[0].layerId(), name, False))
            continue
        lyr = QgsVectorLayer(it["shp"], name, "ogr")
        if not lyr.isValid():
            bad.append(name)
            continue
        if add_field and lyr.fields().indexOf("carta") < 0:
            try:
                lyr.addExpressionField("'%s'" % it["code"], QgsField("carta", string_type))
            except Exception:  # noqa: BLE001 - el campo es una ayuda, no debe impedir cargar la capa
                pass
        proj.addMapLayer(lyr, False)
        root.insertLayer(pos, lyr)
        pos += 1
        loaded.append((lyr.id(), name, True))
    return loaded, bad


def index_copy():
    """Copia del índice en la carpeta de datos de Owen. Se abre desde ahí y no desde el complemento: en Windows un
    GeoPackage abierto queda bloqueado y entonces no se podría actualizar ni desinstalar Owen; además el proyecto
    guarda una ruta que no cambia con cada versión."""
    import shutil
    from ..core import inegi, settings
    folder = os.path.join(settings.data_dir(), "indices")
    dest = os.path.join(folder, os.path.basename(inegi.INDEX_PATH))
    try:
        if not os.path.isfile(dest) or os.path.getsize(dest) != os.path.getsize(inegi.INDEX_PATH):
            os.makedirs(folder, exist_ok=True)
            tmp = dest + ".tmp"
            shutil.copyfile(inegi.INDEX_PATH, tmp)
            os.replace(tmp, dest)
        return dest
    except OSError:          # la copia vieja está abierta en el mapa: se sigue usando
        return dest if os.path.isfile(dest) else inegi.INDEX_PATH


def index_layer():
    """El índice de cartas 1:50 000 (en ITRF, 2,367 cartas) que viene con Owen, sin agregarlo al proyecto."""
    from qgis.core import QgsVectorLayer
    from ..core import inegi
    lyr = QgsVectorLayer("%s|layername=%s" % (index_copy(), inegi.INDEX_LAYER), inegi.INDEX_NAME, "ogr")
    if not lyr.isValid():
        raise ToolError("No pude abrir el índice de cartas que viene con Owen (%s)." % inegi.INDEX_PATH)
    return lyr


def codes_in_area(area_layer, selected_only=True, index=None):
    """Claves de las cartas que tocan el área (polígonos, líneas o puntos): las entidades seleccionadas o, si no
    hay selección, todas. Para polígonos no cuenta la carta que sólo comparte el borde. Si el «área» es un índice
    de cartas, devuelve las claves de sus cartas seleccionadas."""
    from qgis.core import QgsCoordinateTransform, QgsFeatureRequest, QgsGeometry, QgsProject, QgsRectangle
    if area_layer.customProperty("owen/inegi_index") or (
            area_layer.fields().indexOf("CLAVE") >= 0 and area_layer.featureCount() > 1000):
        codes = selected_index_codes(area_layer)
        if not codes:
            raise ToolError("«%s» es el índice de cartas: selecciona en él las cartas que quieres, o dime la capa "
                            "de tu área (un polígono)." % area_layer.name())
        return sorted(codes)
    index = index or index_layer()
    feats = list(area_layer.selectedFeatures()) if selected_only and area_layer.selectedFeatureCount() else \
        list(area_layer.getFeatures())
    if not feats:
        raise ToolError("La capa «%s» no tiene entidades." % area_layer.name())
    xform = QgsCoordinateTransform(area_layer.crs(), index.crs(), QgsProject.instance())
    codes, used = set(), 0
    for f in feats:
        g = QgsGeometry(f.geometry())
        if g.isNull() or g.isEmpty():
            continue
        g.transform(xform)
        used += 1
        poly = g.type() == 2 if isinstance(g.type(), int) else "Polygon" in str(g.type())
        box = g.boundingBox()
        box.grow(1.0)
        engine = QgsGeometry.createGeometryEngine(g.constGet())
        engine.prepareGeometry()
        for cell in index.getFeatures(QgsFeatureRequest().setFilterRect(QgsRectangle(box))):
            cg = cell.geometry()
            if not engine.intersects(cg.constGet()):
                continue
            if poly and g.intersection(cg).area() < 1.0:      # sólo comparten el borde (menos de 1 m²)
                continue
            codes.add(str(cell["CLAVE"]))
    if not used:
        raise ToolError("Las entidades de «%s» no tienen geometría." % area_layer.name())
    return sorted(codes)


def style_index(lyr, downloaded_codes):
    """Contorno gris con la clave; las cartas ya descargadas, rellenas en verde azulado."""
    from qgis.core import (QgsFillSymbol, QgsPalLayerSettings, QgsRuleBasedRenderer, QgsTextFormat,
                           QgsVectorLayerSimpleLabeling)
    from qgis.PyQt.QtGui import QColor
    done = QgsFillSymbol.createSimple({"color": "13,148,136,90", "outline_color": "13,148,136,255",
                                       "outline_width": "0.5"})
    other = QgsFillSymbol.createSimple({"color": "0,0,0,0", "outline_color": "110,110,110,255",
                                        "outline_width": "0.2"})
    root = QgsRuleBasedRenderer.Rule(None)
    if downloaded_codes:
        quoted = ", ".join("'%s'" % c for c in downloaded_codes)
        r1 = QgsRuleBasedRenderer.Rule(done, 0, 0, '"CLAVE" IN (%s)' % quoted, "Descargadas")
        r2 = QgsRuleBasedRenderer.Rule(other, 0, 0, "ELSE", "Sin descargar")
        root.appendChild(r1)
        root.appendChild(r2)
    else:
        root.appendChild(QgsRuleBasedRenderer.Rule(other, 0, 0, "", "Cartas"))
    lyr.setRenderer(QgsRuleBasedRenderer(root))
    pal = QgsPalLayerSettings()
    pal.fieldName = "CLAVE"
    fmt = QgsTextFormat()
    fmt.setSize(8)
    fmt.setColor(QColor(60, 60, 60))
    pal.setFormat(fmt)
    pal.maximumScale = 0
    pal.minimumScale = 3000000          # las claves se ven al acercarse (a menos de 1:3 000 000)
    pal.scaleVisibility = True
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    lyr.setLabelsEnabled(True)
    lyr.triggerRepaint()


def refresh_index_style():
    """Si el índice (o la capa de estaciones del SMN) está en el mapa, vuelve a pintar lo descargado."""
    try:
        from .smn_tools import refresh_stations_style
        refresh_stations_style()
    except Exception:  # noqa: BLE001
        pass
    try:
        from ..core import inegi, settings
        lyr = find_index_in_project()
        if lyr is not None:
            style_index(lyr, [c["code"] for c in inegi.downloaded(settings.download_dir())])
    except Exception:  # noqa: BLE001
        pass


def show_index(zoom=False, qtools=None):
    """Agrega (o actualiza) el índice de cartas en el mapa; devuelve el dict de resultado de la herramienta."""
    from qgis.core import QgsCoordinateTransform, QgsProject
    from qgis.utils import iface
    from ..core import inegi, settings
    done = [c["code"] for c in inegi.downloaded(settings.download_dir())]
    lyr = find_index_in_project()
    fresh = lyr is None
    if fresh:
        lyr = index_layer()
        lyr.setCustomProperty("owen/inegi_index", True)
        proj = QgsProject.instance()
        proj.addMapLayer(lyr, False)
        proj.layerTreeRoot().insertLayer(0, lyr)
        if qtools is not None:
            lid = lyr.id()
            qtools._push_undo("índice de cartas", lambda: QgsProject.instance().removeMapLayer(lid))
    else:
        node = QgsProject.instance().layerTreeRoot().findLayer(lyr.id())
        if node is not None:
            node.setItemVisibilityChecked(True)
    style_index(lyr, done)
    canvas = qtools.active_canvas() if qtools is not None else iface.mapCanvas()
    if zoom or (fresh and len(QgsProject.instance().mapLayers()) == 1):
        from ..core.glide import gliding
        ext = QgsCoordinateTransform(lyr.crs(), canvas.mapSettings().destinationCrs(),
                                     QgsProject.instance()).transformBoundingBox(lyr.extent())
        with gliding(canvas):
            canvas.setExtent(ext)
            canvas.refresh()
    msg = ("Agregué «%s» al mapa (%d cartas)." % (inegi.INDEX_NAME, lyr.featureCount())) if fresh else \
        ("«%s» ya estaba en el mapa; lo actualicé." % inegi.INDEX_NAME)
    if done:
        msg += " Las %d descargadas se ven rellenas." % len(done)
    msg += " Selecciona cartas y pídeme «descarga las cartas seleccionadas»."
    return {"message": msg, "layers": [lyr.id()] if fresh else []}


def selected_index_codes(layer=None):
    """Claves de las cartas seleccionadas en el índice del mapa (o en la capa activa si es un índice)."""
    from qgis.utils import iface
    from ..core import inegi
    for lyr in ((layer,) if layer is not None else (find_index_in_project(), iface.activeLayer())):
        if lyr is None or not hasattr(lyr, "selectedFeatures") or not lyr.selectedFeatureCount():
            continue
        names = [f.name() for f in lyr.fields()]
        field = next((n for n in names if n.upper() in ("CLAVE", "CVE_CARTA", "CVE", "CLAVE_CART", "CARTA")), None)
        if field:
            codes = [inegi.valid_code(f[field]) for f in lyr.selectedFeatures()]
            return [c for c in dict.fromkeys(codes) if c]
    return []


class _IndexWatch:
    """Vigila la carpeta de descargas: si se borra, mueve, renombra o baja una carta, vuelve a pintar el índice
    del mapa (en menos de un segundo). También al abrir un proyecto que ya tenía el índice."""

    def __init__(self):
        self.watcher = None
        self.timer = None
        self.root = None

    def start(self):
        from qgis.core import QgsProject
        from qgis.PyQt.QtCore import QFileSystemWatcher, QTimer
        if self.watcher is None:
            self.watcher = QFileSystemWatcher()
            self.watcher.directoryChanged.connect(self._changed)
            self.timer = QTimer()
            self.timer.setSingleShot(True)
            self.timer.setInterval(800)          # varios cambios seguidos (mover una carpeta) = un repintado
            self.timer.timeout.connect(self._refresh)
            try:
                QgsProject.instance().readProject.connect(self._project_opened)
            except Exception:  # noqa: BLE001
                pass
        self.rearm()

    def rearm(self):
        """Vigila la carpeta de descargas y sus subcarpetas directas (ahí puede haber cartas movidas)."""
        from ..core import settings
        if self.watcher is None:
            return
        root = settings.download_dir()
        old = self.watcher.directories()
        if old:
            self.watcher.removePaths(old)
        self.root = root
        if not root or not os.path.isdir(root):
            return
        paths = [root]
        try:
            paths += sorted(e.path for e in os.scandir(root)
                            if e.is_dir(follow_symlinks=False) and not e.name.startswith((".", "$")))[:300]
        except OSError:
            pass
        self.watcher.addPaths(paths)

    def _changed(self, _path):
        self.timer.start()

    def _project_opened(self, *_a):
        self.timer.start()

    def _refresh(self):
        self.rearm()                 # carpetas nuevas o movidas: también se vigilan
        refresh_index_style()

    def stop(self):
        from qgis.core import QgsProject
        try:
            QgsProject.instance().readProject.disconnect(self._project_opened)
        except Exception:  # noqa: BLE001
            pass
        if self.timer is not None:
            self.timer.stop()
        if self.watcher is not None:
            try:
                self.watcher.removePaths(self.watcher.directories())
            except Exception:  # noqa: BLE001
                pass
        self.watcher = self.timer = None


INDEX_WATCH = _IndexWatch()


def start_index_watch():
    try:
        INDEX_WATCH.start()
    except Exception:  # noqa: BLE001 - vigilar es una ayuda; nunca debe impedir que cargue Owen
        pass


def stop_index_watch():
    try:
        INDEX_WATCH.stop()
    except Exception:  # noqa: BLE001
        pass


def find_index_in_project():
    from qgis.core import QgsProject
    for lyr in QgsProject.instance().mapLayers().values():
        if lyr.customProperty("owen/inegi_index"):
            return lyr
    return None


def register(qtools):
    reg = qtools.registry

    @reg.tool("download_inegi_charts",
              "Descarga de INEGI cartas topográficas 1:50 000 en SHP (la edición más reciente) a la computadora, ya "
              "descomprimidas, cada una en una carpeta con su clave (p. ej. H13A11) dentro de Descargas. Recibe las "
              "claves o una capa índice con sus cartas seleccionadas. Al final da un resumen con las ligas de INEGI. "
              "Necesita Internet.",
              [Param("codes", "array", "claves de las cartas, p. ej. [\"H13A11\", \"G14C15\"]", required=False),
               Param("layer", "string", "capa índice de cartas (usa sus entidades seleccionadas)", required=False),
               Param("area", "string", "capa de área (polígono, línea o puntos): baja las cartas que caen en ella "
                                      "(sus entidades seleccionadas o todas)", required=False)],
              risk=RISK_READ,
              aliases={"cartas": "codes", "claves": "codes", "carta": "codes", "clave": "codes", "code": "codes",
                       "charts": "codes", "sheets": "codes", "indice": "layer", "index_layer": "layer",
                       "poligono": "area", "polygon": "area", "zona": "area", "area_layer": "area",
                       "area_de_estudio": "area", "study_area": "area"})
    def download_inegi_charts(codes=None, layer=None, area=None):
        from ..core import inegi
        from . import background
        if isinstance(codes, str):
            codes = inegi.codes_in(codes) or [codes]
        wanted, bad = [], []
        for c in codes or []:
            v = inegi.valid_code(c)
            if v:
                if v not in wanted:
                    wanted.append(v)
            else:
                bad.append(str(c))
        from_area = None
        if area and not wanted:
            lyr = qtools.resolve_layer(area, vector=True)
            from_area = lyr.name()
            wanted = codes_in_area(lyr)
            if not wanted:
                raise ToolError("Ninguna carta 1:50 000 cae en «%s» (¿está en México y con el SRC correcto?)."
                                % lyr.name())
        if layer and not wanted:
            wanted = _codes_from_layer(qtools, layer)
        if bad and not wanted:
            raise ToolError("«%s» no parece clave de carta 1:50 000 de INEGI (son como H13A11: letra, dos "
                            "números, letra A-D y dos números)." % ", ".join(bad))
        if not wanted:
            raise ToolError("Dime las claves de las cartas (p. ej. H13A11), selecciónalas en el índice o dime una "
                            "capa de área para bajar las cartas que caen en ella.")
        if len(wanted) > inegi.MAX_CHARTS:
            raise ToolError("Son %d cartas; bájalas de %d en %d como máximo." % (len(wanted), inegi.MAX_CHARTS,
                                                                                inegi.MAX_CHARTS))
        root = ask_download_dir()
        if not root:
            raise ToolError("No descargué nada: falta elegir la carpeta de descargas.")
        t0 = time.time()
        out = download_charts(wanted, root, qtools=qtools, notify=background._notify,
                              cancelled=background.cancel_requested)
        if bad:
            out["message"] += "\nIgnoré %s: no tiene forma de clave." % ", ".join(bad)
        if from_area:
            out["message"] = ("En «%s» caen %d carta(s): %s." % (from_area, len(wanted), ", ".join(wanted))
                              + "\n\n" + out["message"])
        out["seconds"] = round(time.time() - t0, 1)
        return out

    def settings_downloads():
        from ..core import settings
        return settings.system_downloads()

    def _charts():
        from ..core import inegi, settings
        root = settings.download_dir()
        root = os.path.normpath(root) if root else root
        return root, inegi.downloaded(root)

    def _codes(codes):
        from ..core import inegi
        if isinstance(codes, str):
            codes = inegi.codes_in(codes) or [codes]
        return [inegi.valid_code(c) or str(c).upper() for c in codes or []]

    @reg.tool("list_inegi_downloads",
              "Cartas de INEGI ya descargadas en la computadora y las capas (temas) que trae cada una: curvas de "
              "nivel, corrientes de agua, caminos, localidades…",
              [Param("codes", "array", "sólo estas claves (si no, todas)", required=False)],
              risk=RISK_READ, aliases={"cartas": "codes", "claves": "codes", "carta": "codes", "code": "codes"})
    def list_inegi_downloads(codes=None):
        from ..core import inegi
        root, charts = _charts()
        want = _codes(codes)
        charts = [c for c in charts if not want or c["code"] in want]
        if not charts:
            raise ToolError("Todavía no hay cartas de INEGI descargadas en «%s». Primero pídeme «descarga las "
                            "cartas …»." % (root or settings_downloads()))
        rows, lines = [], []
        for c in charts:
            labels = []
            for shp in c["shapefiles"]:
                label = inegi.theme_of(inegi.layer_key(shp)[0])[1]
                if label not in labels:
                    labels.append(label)
            rows.append({"code": c["code"], "folder": c["folder"], "themes": labels})
            lines.append("- **%s**: %s" % (c["code"], ", ".join(labels)))
        return {"message": "Cartas de INEGI descargadas en «%s» (%d):\n\n%s" % (root, len(charts), "\n".join(lines)),
                "charts": rows}

    @reg.tool("load_inegi_layers",
              "Carga al mapa capas de las cartas de INEGI YA DESCARGADAS: un tema (curvas de nivel, corrientes de "
              "agua/ríos, caminos, vialidades, localidades, cuerpos de agua, escuelas…) de todas las cartas o de "
              "las claves indicadas. Cada capa lleva el nombre de su carta («Curvas de nivel H13A11»), un campo "
              "«carta» y va directo en la lista de capas, sin grupos. No descarga nada.",
              [Param("what", "string", "qué cargar: tema(s), p. ej. «curvas de nivel» o «ríos y caminos»; "
                                       "«todo» = todas las capas"),
               Param("codes", "array", "claves de las cartas (si no, todas las descargadas)", required=False)],
              risk="view",
              aliases={"tema": "what", "temas": "what", "theme": "what", "themes": "what", "capas": "what",
                       "layers": "what", "que": "what", "layer": "what", "cartas": "codes", "claves": "codes",
                       "carta": "codes", "code": "codes", "charts": "codes"})
    def load_inegi_layers(what, codes=None):
        from ..core import inegi
        root, charts = _charts()
        if not charts:
            raise ToolError("Todavía no hay cartas de INEGI descargadas en «%s». Primero pídeme «descarga las "
                            "cartas …»." % (root or settings_downloads()))
        want = _codes(codes)
        unknown = [c for c in want if c not in [x["code"] for x in charts]]
        if want and len(unknown) == len(want):
            raise ToolError("No tengo descargadas %s. Descargadas: %s. ¿Las descargo?" % (
                ", ".join(unknown), ", ".join(c["code"] for c in charts)))
        found, missing, wanted = inegi.layers_for(charts, what, want or None)
        if not found:
            raise ToolError("No encontré «%s» en las cartas descargadas (%s)." % (
                what, ", ".join(c["code"] for c in charts if not want or c["code"] in want)))
        loaded, bad = load_layers(found)
        new = [lid for lid, _n, fresh in loaded if fresh]
        if new:
            from qgis.core import QgsProject
            qtools._push_undo("capas de INEGI", lambda ids=list(new): QgsProject.instance().removeMapLayers(ids))
        labels = []
        for it in found:
            if it["label"] not in labels:
                labels.append(it["label"])
        names = [n for _lid, n, _f in loaded]
        msg = "Cargué %d capa(s) de INEGI: %s." % (len(names), ", ".join("«%s»" % n for n in names))
        if len(new) < len(loaded):
            msg += " %d ya estaban en el mapa." % (len(loaded) - len(new))
        if missing:
            msg += " Sin %s: %s." % (" ni ".join(l.lower() for l in labels), ", ".join(missing))
        if unknown:
            msg += " No están descargadas: %s." % ", ".join(unknown)
        if bad:
            msg += " QGIS no pudo abrir: %s." % ", ".join(bad)
        return {"message": msg, "layers": new, "loaded": names}

    @reg.tool("show_inegi_index",
              "Muestra en el mapa el índice de cartas topográficas 1:50 000 de INEGI (viene con Owen, en ITRF): "
              "contorno con la clave de cada carta y las ya descargadas en verde azulado. Sirve para ver qué "
              "cartas hay y seleccionar las que se quieren bajar.",
              [Param("zoom", "boolean", "acercar el mapa a todo el índice", required=False, default=False)],
              risk="view", aliases={"acercar": "zoom", "zoom_to": "zoom"})
    def show_inegi_index(zoom=False):
        return show_index(zoom, qtools)

    @reg.tool("inegi_charts_for_area",
              "Qué cartas 1:50 000 de INEGI caen en una capa de área (polígono, línea o puntos; usa sus entidades "
              "seleccionadas o todas). Sólo las lista, no descarga.",
              [Param("area", "string", "capa de área")],
              risk=RISK_READ, aliases={"layer": "area", "capa": "area", "poligono": "area", "polygon": "area"})
    def inegi_charts_for_area(area):
        from ..core import inegi
        lyr = qtools.resolve_layer(area, vector=True)
        codes = codes_in_area(lyr)
        if not codes:
            raise ToolError("Ninguna carta 1:50 000 cae en «%s» (¿está en México y con el SRC correcto?)."
                            % lyr.name())
        _root, charts = _charts()
        have = [c for c in codes if c in [x["code"] for x in charts]]
        msg = "En «%s» caen %d carta(s): %s." % (lyr.name(), len(codes), ", ".join(codes))
        if lyr.selectedFeatureCount():
            msg += " Usé sus %d entidades seleccionadas." % lyr.selectedFeatureCount()
        if have:
            msg += " Ya descargadas: %s." % ", ".join(have)
        if len(codes) > inegi.MAX_CHARTS:
            msg += " Son muchas para una sola descarga (máximo %d)." % inegi.MAX_CHARTS
        return {"message": msg, "codes": codes, "downloaded": have}

