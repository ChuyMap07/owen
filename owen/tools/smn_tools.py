"""Fuente de datos SMN-CONAGUA: estaciones climatológicas (catálogo semanal) y sus datos.

- download_smn_stations: baja (o actualiza) el catálogo KMZ y lo deja en SHP con su estilo en
  «<descargas>/SMN_Estaciones», con un LEEME_Owen.txt.
- show_smn_stations: pone las estaciones en el mapa (operando en verde azulado, suspendidas en rojo y las que ya
  tienen datos descargados resaltadas); se puede filtrar por situación o estado.
- download_smn_data: baja los datos (diarios, mensuales, extremos, normales) de estaciones por clave, de las
  seleccionadas en la capa de estaciones o de las que caen en un polígono; cada una en su carpeta
  «SMN_Estaciones/<clave>» y los diarios también en CSV.
- smn_stations_for_area / list_smn_downloads: sólo informan.
"""

import os
import time

from .registry import Param, ToolError

PROP = "owen/smn_stations"


# ------------------------------------------------------------------------------------- catálogo
def catalog_dir(root):
    from ..core import smn
    return os.path.join(root, smn.FOLDER)


def catalog_path(root):
    from ..core import smn
    return os.path.join(catalog_dir(root), smn.CATALOG_SHP)


def _readme_value(root, key):
    from ..core import smn
    try:
        with open(os.path.join(catalog_dir(root), smn.README), encoding="utf-8") as fh:
            for line in fh:
                if line.startswith(key + ":"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return ""


def write_catalog(rows, path):
    """Escribe el SHP de estaciones (puntos EPSG:4326, UTF-8)."""
    from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransformContext, QgsFeature, QgsField,
                           QgsFields, QgsGeometry, QgsPointXY, QgsVectorFileWriter, QgsWkbTypes)
    from ..core import smn
    try:
        from qgis.PyQt.QtCore import QMetaType
        types = {"str": QMetaType.Type.QString, "int": QMetaType.Type.Int, "float": QMetaType.Type.Double}
    except (ImportError, AttributeError):
        from qgis.PyQt.QtCore import QVariant
        types = {"str": QVariant.String, "int": QVariant.Int, "float": QVariant.Double}
    fields = QgsFields()
    for _src, name, kind, size in smn.FIELDS:
        f = QgsField(name, types[kind])
        if kind == "str":
            f.setLength(size)
        elif kind == "float":
            f.setLength(14)
            f.setPrecision(8)
        fields.append(f)
    opt = QgsVectorFileWriter.SaveVectorOptions()
    opt.driverName = "ESRI Shapefile"
    opt.fileEncoding = "UTF-8"
    try:
        point = QgsWkbTypes.Type.Point
    except AttributeError:
        point = QgsWkbTypes.Point
    w = QgsVectorFileWriter.create(path, fields, point, QgsCoordinateReferenceSystem("EPSG:4326"),
                                   QgsCoordinateTransformContext(), opt)
    if w.hasError():
        raise ToolError("No pude escribir %s: %s" % (path, w.errorMessage()))
    for r in rows:
        feat = QgsFeature(fields)
        feat.setAttributes([r.get(name) for _s, name, _k, _n in smn.FIELDS])
        feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(r["LONGITUD"], r["LATITUD"])))
        w.addFeature(feat)
    del w


def update_catalog(root, force=False, notify=None, cancelled=None):
    """Baja el catálogo si no está o si el SMN publicó otro. Devuelve dict: title, count, operating, updated,
    folder, last_modified."""
    import urllib.request
    from ..core import smn
    from .source_tools import _in_thread
    folder = catalog_dir(root)
    shp = catalog_path(root)
    have = os.path.isfile(shp)
    old_lm = _readme_value(root, "Publicado por el SMN")
    if notify:
        notify(5, "SMN: reviso el catálogo de estaciones…")

    def head():
        req = urllib.request.Request(smn.CATALOG_URL, method="HEAD", headers={"User-Agent": smn.UA})
        with urllib.request.urlopen(req, timeout=30) as resp:  # nosec B310 - sólo smn.conagua.gob.mx
            return resp.headers.get("Last-Modified") or ""
    try:
        lm = _in_thread(head)
    except Exception:  # noqa: BLE001 - sin HEAD se baja de todos modos
        lm = ""
    if have and not force and (not lm or lm == old_lm):
        return {"title": _readme_value(root, "Catálogo"), "updated": False, "folder": folder,
                "last_modified": old_lm, "count": None}

    def prog(got, total):
        if notify:
            notify(10 + 60 * (got / total if total else 0.5), "SMN: bajo el catálogo… %.1f MB" % (got / 1048576.0))
    data = _in_thread(lambda: smn.fetch(smn.CATALOG_URL, progress=prog, cancelled=cancelled))
    if notify:
        notify(75, "SMN: leo las estaciones…")
    title, rows = _in_thread(lambda: smn.parse_catalog(data))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, smn.CATALOG_KMZ), "wb") as fh:
        fh.write(data)
    if notify:
        notify(85, "SMN: escribo el SHP…")
    write_catalog(rows, shp)
    _save_style(shp, root)
    with open(os.path.join(folder, smn.README), "w", encoding="utf-8") as fh:
        fh.write(smn.catalog_readme(title, rows, folder, lm))
    ope = sum(1 for r in rows if r.get("SITUACION") == "OPERANDO")
    return {"title": title, "updated": True, "folder": folder, "last_modified": lm, "count": len(rows),
            "operating": ope}


def catalog_layer(root, name=None):
    from qgis.core import QgsVectorLayer
    from ..core import smn
    lyr = QgsVectorLayer(catalog_path(root), name or smn.LAYER_NAME, "ogr")
    if not lyr.isValid():
        raise ToolError("No pude abrir el catálogo de estaciones (%s)." % catalog_path(root))
    return lyr


def ensure_catalog(root, notify=None, cancelled=None):
    if not os.path.isfile(catalog_path(root)):
        update_catalog(root, force=True, notify=notify, cancelled=cancelled)
    return catalog_layer(root)


# ---------------------------------------------------------------------------------------- estilo
def style_stations(lyr, with_data):
    """Operando: verde azulado; suspendida: rojo; con datos descargados: más grande y con borde oscuro. Clave
    como etiqueta de cerca, «clave - nombre» al pasar el cursor y acciones para abrir los datos en el SMN."""
    from qgis.core import (QgsAction, QgsMarkerSymbol, QgsPalLayerSettings, QgsRuleBasedRenderer, QgsTextBufferSettings,
                           QgsTextFormat, QgsVectorLayerSimpleLabeling)
    from qgis.PyQt.QtGui import QColor

    def marker(color, size, outline="255,255,255,255", width="0.3"):
        return QgsMarkerSymbol.createSimple({"name": "circle", "color": color, "size": str(size),
                                             "outline_color": outline, "outline_width": width})
    root = QgsRuleBasedRenderer.Rule(None)
    if with_data:
        quoted = ", ".join("'%s'" % c for c in with_data)
        root.appendChild(QgsRuleBasedRenderer.Rule(marker("15,118,110,255", 4.2, "20,20,20,255", "0.6"), 0, 0,
                                                   '"CLAVE" IN (%s)' % quoted, "Con datos descargados"))
        base = 'NOT "CLAVE" IN (%s) AND ' % quoted
    else:
        base = ""
    root.appendChild(QgsRuleBasedRenderer.Rule(marker("15,118,110,255", 2.4), 0, 0, base + "\"SITUACION\" = 'OPERANDO'",
                                               "Operando"))
    root.appendChild(QgsRuleBasedRenderer.Rule(marker("198,40,40,255", 2.0), 0, 0,
                                               base + "\"SITUACION\" <> 'OPERANDO'", "Suspendida"))
    renderer = QgsRuleBasedRenderer(root)
    try:
        from qgis.core import QgsFeatureRequest
        renderer.setOrderBy(QgsFeatureRequest.OrderBy([QgsFeatureRequest.OrderByClause("ACTIVA", True)]))
        renderer.setOrderByEnabled(True)
    except Exception:  # noqa: BLE001
        pass
    lyr.setRenderer(renderer)
    pal = QgsPalLayerSettings()
    pal.fieldName = "CLAVE"
    fmt = QgsTextFormat()
    fmt.setSize(7.5)
    fmt.setColor(QColor(40, 40, 40))
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setColor(QColor(255, 255, 255))
    buf.setSize(0.8)
    fmt.setBuffer(buf)
    pal.setFormat(fmt)
    pal.scaleVisibility = True
    pal.minimumScale = 300000
    pal.maximumScale = 0
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    lyr.setLabelsEnabled(True)
    lyr.setDisplayExpression("\"CLAVE\" || ' - ' || \"NOMBRE\"")
    try:
        mgr = lyr.actions()
        if not mgr.actions():
            for title, field in (("Datos diarios (SMN)", "DIARIOS"), ("Estadística mensual (SMN)", "MENSUALES"),
                                 ("Medias y extremos (SMN)", "EXTREMOS"), ("Normales 1991-2020 (SMN)", "NOR_9120"),
                                 ("Normales 1981-2010 (SMN)", "NOR_8110")):
                act = QgsAction(QgsAction.ActionType.OpenUrl if hasattr(QgsAction, "ActionType") else QgsAction.OpenUrl,
                                title, "[%%\"%s\"%%]" % field)
                act.setActionScopes({"Feature", "Canvas"})
                mgr.addAction(act)
    except Exception:  # noqa: BLE001 - las acciones son una ayuda
        pass
    lyr.triggerRepaint()


def _save_style(shp, root):
    """Estilo predeterminado junto al SHP (se carga solo si lo abres a mano en QGIS)."""
    try:
        from ..core import smn
        lyr = catalog_layer(root)
        style_stations(lyr, smn.downloaded_stations(root))
        lyr.saveNamedStyle(os.path.splitext(shp)[0] + ".qml")
    except Exception:  # noqa: BLE001
        pass


def find_stations_layer():
    from qgis.core import QgsProject
    for lyr in QgsProject.instance().mapLayers().values():
        if lyr.customProperty(PROP):
            return lyr
    return None


def refresh_stations_style():
    try:
        from ..core import settings, smn
        lyr = find_stations_layer()
        if lyr is not None:
            style_stations(lyr, smn.downloaded_stations(settings.download_dir()))
    except Exception:  # noqa: BLE001
        pass


def _subset(situacion=None, estado=None):
    from ..core import smn
    parts = []
    sit = smn.plain(situacion or "")
    if sit.startswith(("oper", "activ", "active", "ativ", "en servicio")):
        parts.append("\"SITUACION\" = 'OPERANDO'")
    elif sit.startswith(("susp", "inact", "inativ")):
        parts.append("\"SITUACION\" <> 'OPERANDO'")
    st = smn.state_in(estado) if estado else None
    if estado and not st:
        raise ToolError("No reconozco el estado «%s»." % estado)
    if st:
        parts.append("\"ESTADO\" = '%s'" % st.replace("'", "''"))
    return " AND ".join(parts), st


def show_stations(qtools=None, situacion=None, estado=None, zoom=False):
    from qgis.core import QgsCoordinateTransform, QgsProject
    from qgis.utils import iface
    from ..core import settings, smn
    from . import background
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("Falta elegir la carpeta de descargas.")
    fresh_catalog = not os.path.isfile(catalog_path(root))
    ensure_catalog(root, notify=background._notify, cancelled=background.cancel_requested)
    subset, st = _subset(situacion, estado)
    lyr = find_stations_layer()
    fresh = lyr is None
    if fresh:
        lyr = catalog_layer(root)
        lyr.setCustomProperty(PROP, True)
        proj = QgsProject.instance()
        proj.addMapLayer(lyr, False)
        proj.layerTreeRoot().insertLayer(0, lyr)
        if qtools is not None:
            lid = lyr.id()
            qtools._push_undo("estaciones del SMN", lambda: QgsProject.instance().removeMapLayer(lid))
    else:
        node = QgsProject.instance().layerTreeRoot().findLayer(lyr.id())
        if node is not None:
            node.setItemVisibilityChecked(True)
    lyr.setSubsetString(subset)
    name = smn.LAYER_NAME + ((" — %s" % st.title()) if st else "") + (
        (" (%s)" % situacion.lower()) if subset and situacion else "")
    lyr.setName(name)
    style_stations(lyr, smn.downloaded_stations(settings.download_dir()))
    canvas = qtools.active_canvas() if qtools is not None else iface.mapCanvas()
    if zoom or st or (fresh and len(QgsProject.instance().mapLayers()) == 1):
        from ..core.glide import gliding
        lyr.updateExtents()
        ext = QgsCoordinateTransform(lyr.crs(), canvas.mapSettings().destinationCrs(),
                                     QgsProject.instance()).transformBoundingBox(lyr.extent())
        ext.scale(1.05)
        with gliding(canvas):
            canvas.setExtent(ext)
            canvas.refresh()
    n = lyr.featureCount()
    week = _readme_value(root, "Catálogo")
    msg = ("Agregué al mapa %d estaciones climatológicas del SMN" % n) if fresh else \
        ("Actualicé la capa de estaciones del SMN: %d estaciones" % n)
    msg += (" (%s)." % week) if week else "."
    if fresh_catalog:
        msg += " Bajé el catálogo a «%s»." % catalog_dir(root)
    msg += " Verde azulado: operando; rojo: suspendidas; grandes con borde: con datos descargados."
    return {"message": msg, "layers": [lyr.id()] if fresh else []}


# ---------------------------------------------------------------------------------------- estaciones
def _attrs(f):
    from ..core import smn
    d = {}
    for _s, name, _k, _n in smn.FIELDS:
        v = f[name]
        d[name] = None if v is None or str(v) == "NULL" else v
    return d


def _chart_area_layer(code, margin_km=0.0):
    """Capa en memoria (EPSG:6372) con el rectángulo de una carta 1:50 000 de INEGI, agrandado margin_km."""
    from qgis.core import QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsRectangle, QgsVectorLayer
    from ..core import cem
    box = cem.chart_bbox(code)
    if not box:
        raise ToolError("No encontré la carta %s en el índice 1:50 000 de INEGI." % code)
    m = margin_km * 1000.0
    lyr = QgsVectorLayer("Polygon?crs=EPSG:6372", "Carta %s" % code, "memory")
    lyr.setCrs(QgsCoordinateReferenceSystem("EPSG:6372"))
    f = QgsFeature()
    f.setGeometry(QgsGeometry.fromRect(QgsRectangle(box[0] - m, box[1] - m, box[2] + m, box[3] + m)))
    lyr.dataProvider().addFeatures([f])
    lyr.updateExtents()
    return lyr


def stations_in_area(area_layer, catalog, situacion=None):
    """Estaciones (dicts) dentro del área: sus polígonos seleccionados o todos. Si el «área» es la capa de
    estaciones, sus estaciones seleccionadas."""
    from qgis.core import QgsCoordinateTransform, QgsFeatureRequest, QgsGeometry, QgsProject, QgsRectangle
    if area_layer.customProperty(PROP) or (area_layer.fields().indexOf("CLAVE") >= 0 and
                                           area_layer.fields().indexOf("SITUACION") >= 0):
        feats = list(area_layer.selectedFeatures())
        if not feats:
            raise ToolError("«%s» son las estaciones: selecciona las que quieres o dime un polígono (tu área "
                            "de estudio, un municipio…)." % area_layer.name())
        out = [_attrs(f) for f in feats]
    else:
        feats = list(area_layer.selectedFeatures()) if area_layer.selectedFeatureCount() else \
            list(area_layer.getFeatures())
        if not feats:
            raise ToolError("La capa «%s» no tiene entidades." % area_layer.name())
        xform = QgsCoordinateTransform(area_layer.crs(), catalog.crs(), QgsProject.instance())
        seen, out = set(), []
        for f in feats:
            g = QgsGeometry(f.geometry())
            if g.isNull() or g.isEmpty():
                continue
            if "Polygon" not in str(g.type()) and g.type() != 2:
                raise ToolError("«%s» no es de polígonos. Usa un polígono (o hazle un buffer primero)."
                                % area_layer.name())
            g.transform(xform)
            engine = QgsGeometry.createGeometryEngine(g.constGet())
            engine.prepareGeometry()
            for st in catalog.getFeatures(QgsFeatureRequest().setFilterRect(QgsRectangle(g.boundingBox()))):
                c = str(st["CLAVE"])
                point = st.geometry()  # Conservar el propietario del puntero durante intersects.
                if c not in seen and not point.isNull() and engine.intersects(point.constGet()):
                    seen.add(c)
                    out.append(_attrs(st))
    sit = (situacion or "").lower()
    if sit.startswith(("oper", "activ")):
        out = [s for s in out if s.get("SITUACION") == "OPERANDO"]
    elif sit.startswith(("susp", "inact")):
        out = [s for s in out if s.get("SITUACION") != "OPERANDO"]
    return sorted(out, key=lambda s: int(s["CLAVE"]))


def _download_many(stations, root, kinds, notify=None, cancelled=None):
    from ..core import smn
    from .source_tools import _in_thread
    results, errors = [], []
    total = len(stations)
    for i, st in enumerate(stations):
        if cancelled and cancelled():
            break
        if notify:
            notify(100.0 * i / total, "SMN: estación %s (%d de %d)…" % (st["CLAVE"], i + 1, total))
        try:
            out = _in_thread(lambda s=st: smn.download_station(s, root, kinds, cancelled=cancelled))
            results.append(dict(out, station=st))
        except smn.Cancelled:
            break
        except smn.SmnError as exc:
            errors.append((st["CLAVE"], str(exc)))
        except Exception as exc:  # noqa: BLE001
            errors.append((st["CLAVE"], "error inesperado: %s" % exc))
    return results, errors


def register(qtools):
    reg = qtools.registry

    def _root():
        from .source_tools import ask_download_dir
        root = ask_download_dir()
        if not root:
            raise ToolError("No descargué nada: falta elegir la carpeta de descargas.")
        return os.path.normpath(root)

    def _kinds(kinds):
        from ..core import smn
        if not kinds:
            return list(smn.ALL_KINDS)
        if isinstance(kinds, str):
            kinds = [kinds]
        out = []
        for k in kinds:
            found = smn.kinds_in(str(k)) or ([str(k)] if str(k) in smn.ALL_KINDS else [])
            if str(k).lower() in ("todos", "todo", "all", "tudo", "tous"):
                return list(smn.ALL_KINDS)
            out += [x for x in found if x not in out]
        if not out:
            raise ToolError("No entiendo qué datos quieres (%s). Hay: diarios, mensuales, extremos y normales "
                            "(1961-1990, 1971-2000, 1981-2010, 1991-2020)." % ", ".join(map(str, kinds)))
        return out

    @reg.tool("download_smn_stations",
              "Baja (o actualiza) el catálogo semanal de estaciones climatológicas del SMN-CONAGUA (~5,500, con "
              "clave, nombre, estado, municipio, situación y ligas a sus datos) y lo deja en SHP con su estilo en "
              "la carpeta de descargas (SMN_Estaciones). Necesita Internet.",
              [Param("force", "boolean", "volver a bajarlo aunque ya esté al día", required=False, default=False)],
              risk="read", aliases={"forzar": "force", "update": "force", "actualizar": "force"})
    def download_smn_stations(force=False):
        from ..core import smn
        from . import background
        root = _root()
        out = update_catalog(root, force=force, notify=background._notify, cancelled=background.cancel_requested)
        refresh_stations_style()
        if out["updated"]:
            msg = ("Bajé el catálogo de estaciones del SMN (%s): %d estaciones, %d operando y %d suspendidas.\n\n"
                   "- Carpeta: %s\n- Página del SMN: %s\n- Liga del KMZ: %s\n\nEn la carpeta está %s con estos datos. "
                   "Pídeme «muestra las estaciones climatológicas» para verlas en el mapa." % (
                       out["title"], out["count"], out["operating"], out["count"] - out["operating"],
                       out["folder"], smn.PAGE_URL, smn.CATALOG_URL, smn.README))
        else:
            msg = ("El catálogo de estaciones del SMN ya está al día (%s), en «%s»." % (out["title"] or "—",
                                                                                     out["folder"]))
        return {"message": msg, "folder": out["folder"], "updated": out["updated"]}

    @reg.tool("show_smn_stations",
              "Muestra en el mapa las estaciones climatológicas del SMN (baja el catálogo si hace falta): operando "
              "en verde azulado, suspendidas en rojo y resaltadas las que ya tienen datos descargados. Se puede "
              "filtrar por situación (operando/suspendida) y por estado.",
              [Param("situacion", "string", "«operando» o «suspendida» (si no, todas)", required=False),
               Param("estado", "string", "estado de México, p. ej. «Tamaulipas»", required=False),
               Param("zoom", "boolean", "acercar el mapa a las estaciones", required=False, default=False)],
              risk="view", aliases={"situation": "situacion", "status": "situacion", "state": "estado",
                                    "entidad": "estado", "acercar": "zoom"})
    def show_smn_stations(situacion=None, estado=None, zoom=False):
        return show_stations(qtools, situacion, estado, zoom)

    @reg.tool("download_smn_data",
              "Baja de SMN-CONAGUA los datos de estaciones climatológicas: diarios (también en CSV), mensuales, "
              "medias y extremos y normales (1961-1990 a 1991-2020). Por clave, por las estaciones seleccionadas "
              "en la capa de estaciones o por las que caen en un polígono (área). Cada estación queda en "
              "«SMN_Estaciones/<clave>» con un LEEME_Owen.txt; al final da un resumen con las ligas.",
              [Param("stations", "array", "claves de estación, p. ej. [\"28001\", \"28165\"]", required=False),
               Param("area", "string", "capa de polígonos (sus entidades seleccionadas o todas) o la capa de "
                                      "estaciones con estaciones seleccionadas", required=False),
               Param("kinds", "array", "datos: diarios, mensuales, extremos, normales, normales 1991-2020… "
                                      "(si no, todos)", required=False),
               Param("situacion", "string", "sólo «operando» o «suspendida» (con área)", required=False)],
              risk="read",
              aliases={"estaciones": "stations", "estacion": "stations", "claves": "stations", "clave": "stations",
                       "codes": "stations", "station": "stations", "datos": "kinds", "tipos": "kinds",
                       "data": "kinds", "poligono": "area", "polygon": "area", "layer": "area",
                       "capa": "area", "status": "situacion"})
    def download_smn_data(stations=None, area=None, kinds=None, situacion=None):
        from ..core import smn
        from . import background
        root = _root()
        kinds = _kinds(kinds)
        catalog = ensure_catalog(root, notify=background._notify, cancelled=background.cancel_requested)
        by_code = {str(f["CLAVE"]): f for f in catalog.getFeatures()}
        if isinstance(stations, str):
            stations = smn.stations_in(stations) or [stations]
        picked, unknown, where = [], [], ""
        for c in stations or []:
            v = smn.valid_station(c)
            if v and v in by_code:
                if v not in [p["CLAVE"] for p in picked]:
                    picked.append(_attrs(by_code[v]))
            else:
                unknown.append(str(c))
        if area and not picked:
            lyr = qtools.resolve_layer(area, vector=True)
            picked = stations_in_area(lyr, catalog, situacion)
            where = lyr.name()
            if not picked:
                raise ToolError("Ninguna estación del SMN cae en «%s»%s." % (
                    lyr.name(), " con ese filtro" if situacion else ""))
        if not picked:
            if unknown:
                raise ToolError("No encontré en el catálogo del SMN las estaciones %s." % ", ".join(unknown))
            raise ToolError("Dime las claves de las estaciones (p. ej. 28001), selecciónalas en la capa de "
                            "estaciones o dime un polígono para bajar las que caen en él.")
        if len(picked) > smn.MAX_STATIONS:
            raise ToolError("Son %d estaciones; bájalas de %d en %d como máximo (selecciona menos o filtra "
                            "las que están operando)." % (len(picked), smn.MAX_STATIONS, smn.MAX_STATIONS))
        t0 = time.time()
        results, errors = _download_many(picked, root, kinds, notify=background._notify,
                                         cancelled=background.cancel_requested)
        refresh_stations_style()
        msg = smn.summary(results, errors, root)
        if where:
            msg = ("En «%s» caen %d estación(es) del SMN." % (where, len(picked))) + "\n\n" + msg
        if unknown:
            msg += "\nNo están en el catálogo: %s." % ", ".join(unknown)
        if background.cancel_requested() and len(results) + len(errors) < len(picked):
            msg += "\nDetenido: faltaron %d estación(es)." % (len(picked) - len(results) - len(errors))
        if not results and errors:
            raise ToolError(msg)
        return {"message": msg, "folder": os.path.join(root, smn.FOLDER), "seconds": round(time.time() - t0, 1),
                "stations": [r["station"]["CLAVE"] for r in results],
                "errors": [{"station": c, "error": e} for c, e in errors]}

    @reg.tool("smn_stations_for_area",
              "Qué estaciones climatológicas del SMN caen en un polígono (sus entidades seleccionadas o todas): "
              "cuántas operan y sus claves. Sólo informa, no descarga.",
              [Param("area", "string", "capa de polígonos o clave de una carta 1:50 000 de INEGI (F14B24)"),
               Param("situacion", "string", "sólo «operando» o «suspendida»", required=False),
               Param("margin_km", "number", "buscar también hasta esta distancia alrededor de la carta",
                     required=False, default=0)],
              risk="read", aliases={"layer": "area", "capa": "area", "poligono": "area", "polygon": "area",
                                    "status": "situacion", "carta": "area", "code": "area", "margen": "margin_km",
                                    "buffer": "margin_km"})
    def smn_stations_for_area(area, situacion=None, margin_km=0):
        from qgis.core import QgsProject
        from ..core import inegi, settings, smn
        from . import background
        root = _root()
        catalog = ensure_catalog(root, notify=background._notify, cancelled=background.cancel_requested)
        code = inegi.valid_code(str(area or "").strip())
        if code and not QgsProject.instance().mapLayersByName(str(area)):
            lyr = _chart_area_layer(code, float(margin_km or 0))
            label = "la carta %s" % code + (" y %g km alrededor" % float(margin_km) if margin_km else "")
        else:
            lyr = qtools.resolve_layer(area, vector=True)
            label = "«%s»" % lyr.name()
        sts = stations_in_area(lyr, catalog, situacion)
        if not sts and code and not margin_km:
            lyr = _chart_area_layer(code, 15.0)
            sts = stations_in_area(lyr, catalog, situacion)
            label = "la carta %s y 15 km alrededor (dentro de la carta no hay ninguna)" % code
        if not sts:
            raise ToolError("Ninguna estación del SMN cae en %s." % label)
        ope = [s["CLAVE"] for s in sts if s.get("SITUACION") == "OPERANDO"]
        have = set(smn.downloaded_stations(settings.download_dir()))
        codes = [s["CLAVE"] for s in sts]
        shown = ", ".join(codes[:40]) + (" …" if len(codes) > 40 else "")
        msg = "En %s caen %d estación(es) del SMN (%d operando): %s." % (label, len(sts), len(ope), shown)
        done = [c for c in codes if c in have]
        if done:
            msg += " Con datos descargados: %s." % ", ".join(done)
        msg += " Para bajar sus datos pídeme «descarga los datos de las estaciones de esa área»."
        return {"message": msg, "stations": codes, "operating": ope}

    @reg.tool("list_smn_downloads",
              "Estaciones del SMN con datos ya descargados en la computadora (y fecha del catálogo).", [],
              risk="read")
    def list_smn_downloads():
        from ..core import settings, smn
        root = settings.download_dir()
        root = os.path.normpath(root) if root else root
        codes = smn.downloaded_stations(root)
        week = _readme_value(root, "Catálogo") if root else ""
        if not codes and not week:
            raise ToolError("Todavía no hay nada del SMN descargado. Pídeme «descarga las estaciones "
                            "climatológicas» o «descarga los datos de la estación 28001».")
        msg = "Catálogo de estaciones del SMN: %s." % (week or "no descargado")
        msg += (" Estaciones con datos (%d): %s." % (len(codes), ", ".join(codes))) if codes else \
            " Todavía no hay datos de estaciones."
        return {"message": msg, "stations": codes, "catalog": week}
