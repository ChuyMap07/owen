"""Cartografía oficial de otros países por hoja (Argentina, Brasil, Perú, Colombia): bajar los temas recortados al
área de la hoja a un GeoPackage (<descargas>/<IGN_Peru…>/<clave>/<clave>.gpkg) y cargarlos después, como las cartas
de INEGI. La red corre en otro hilo; QGIS sigue respondiendo y «Detener» cancela."""

import json
import os
import re
import tempfile
import time

from ..core import countries as C
from .registry import Param, ToolError
from .source_tools import _in_thread, ask_download_dir

THEME_BUDGET = 180              # segundos por tema y hoja
THEME_BUDGET_AFTER_FAIL = 60   # después de que un tema falló por tiempo

_GEOM = {"Point": "p", "MultiPoint": "p", "LineString": "l", "MultiLineString": "l", "Polygon": "a",
         "MultiPolygon": "a"}


def _split_by_geometry(collection):
    """{sufijo: FeatureCollection}: puntos (p), líneas (l) y áreas (a) van en capas distintas del GeoPackage."""
    out = {}
    for f in collection.get("features") or []:
        g = f.get("geometry") or {}
        suffix = _GEOM.get(g.get("type"))
        if suffix:
            out.setdefault(suffix, {"type": "FeatureCollection", "features": []})["features"].append(f)
    return out


def _write(gpkg, layer, collection, bbox, polygon=None):
    """Agrega las entidades a la capa `layer` del GeoPackage, recortadas al rectángulo de la hoja."""
    from osgeo import gdal
    gdal.UseExceptions()
    fd, tmp = tempfile.mkstemp(suffix=".geojson")
    os.close(fd)
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(collection, fh)
        exists = os.path.isfile(gpkg)
        clip = ["%.8f" % v for v in bbox]
        if polygon:
            from osgeo import ogr
            clip = [ogr.CreateGeometryFromJson(json.dumps(polygon)).ExportToWkt()]
        base = ["-addfields", "-nlt", "PROMOTE_TO_MULTI", "-clipsrc"] + clip + ["-a_srs", "EPSG:4326"]
        # todo en una sola transacción (rápido); «-skipfailures» hace una por entidad (100 veces más lento), así
        # que sólo se usa si algo no entra (la transacción fallida no deja nada escrito)
        try:
            out = gdal.VectorTranslate(gpkg, tmp, options=gdal.VectorTranslateOptions(
                format="GPKG", layerName=layer, accessMode="append" if exists else None,
                options=base + ["-gt", "65536"]))
        except RuntimeError:
            out = None
        if out is None:
            exists = os.path.isfile(gpkg)
            out = gdal.VectorTranslate(gpkg, tmp, options=gdal.VectorTranslateOptions(
                format="GPKG", layerName=layer, accessMode="append" if exists else None,
                options=base + ["-skipfailures"]))
        if out is None:
            raise ToolError("No pude escribir la capa «%s» en el GeoPackage." % layer)
        out.FlushCache()
        del out                    # cierra el archivo
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _drop_theme(gpkg, key):
    """Borra del GeoPackage las capas de un tema (p. ej. «rios_l», «rios_a») antes de volver a escribirlas: un intento
    anterior cancelado pudo dejarlas a medias y se duplicarían las entidades."""
    if not os.path.isfile(gpkg):
        return
    from osgeo import ogr
    ds = ogr.Open(gpkg, 1)
    if ds is None:
        return
    try:
        for i in reversed(range(ds.GetLayerCount())):
            name = ds.GetLayerByIndex(i).GetName()
            if name in ("%s_l" % key, "%s_a" % key, "%s_p" % key):
                ds.DeleteLayer(i)
    finally:
        ds = None  # noqa: F841


def _layer_count(gpkg, layer):
    from osgeo import ogr
    ds = ogr.Open(gpkg)
    try:
        lyr = ds.GetLayerByName(layer) if ds else None
        return lyr.GetFeatureCount() if lyr else 0
    finally:
        ds = None  # noqa: F841


def _save_meta(path, country, sheet, gpkg, layers, counts, c):
    info = {"country": country, "code": sheet["code"], "title": sheet.get("title", ""), "scale": sheet.get("scale"),
            "bbox": sheet["bbox"], "gpkg": os.path.basename(gpkg), "layers": layers, "themes": counts,
            "source": c["server"]}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=1)


def download_sheet(country, code, root, themes=None, notify=None, cancelled=None, base=0.0, span=100.0):
    """Baja una hoja; devuelve {"code", "title", "folder", "gpkg", "themes": {tema: n}, "already": bool}."""
    c = C.COUNTRIES[country]
    sheet = _in_thread(lambda: C.find_sheet(country, code, cancelled=cancelled, root=root))
    folder = C.sheet_folder(root, country, sheet["code"])
    os.makedirs(folder, exist_ok=True)
    gpkg = os.path.join(folder, "%s.gpkg" % os.path.basename(folder))
    meta_path = os.path.join(folder, "owen_hoja.json")
    wanted = [t for t in (themes or list(c["themes"])) if t in c["themes"]]
    old = {}
    if os.path.isfile(meta_path):
        try:
            with open(meta_path, encoding="utf-8") as fh:
                old = json.load(fh)
        except (OSError, ValueError):
            old = {}
    have = set((old.get("themes") or {}).keys())
    # temas pedidos por nombre se vuelven a bajar aunque ya estén (así se repara una hoja); sin temas, sólo lo que falta
    todo = list(wanted) if themes else [t for t in wanted if t not in have]
    layers = dict(old.get("layers") or {})
    counts = dict(old.get("themes") or {})
    failed = []
    from ..core.i18n import tr
    for i, key in enumerate(todo):
        if cancelled and cancelled():
            raise C.Cancelled()
        if notify:
            notify(base + span * i / max(len(todo), 1), tr("%s: bajo %s de %s…") % (c["acronym"], C.THEMES[key][0].lower(),
                                                                                  sheet["code"]))
        total = 0
        label = C.THEMES[key][0].lower()
        pct = base + span * i / max(len(todo), 1)

        def prog(n, _l=label, _p=pct):          # dentro de un tema: cuántas entidades van (las curvas tardan)
            if notify:
                notify(_p, tr("%s: bajo %s de %s… %d") % (c["acronym"], _l, sheet["code"], n))
        # un tema que el servidor no da no detiene la hoja entera; si ya falló uno por tiempo, el servidor anda mal y
        # los siguientes esperan menos
        budget = time.time() + (THEME_BUDGET_AFTER_FAIL if failed else THEME_BUDGET)
        try:
            collections = []
            for src in c["themes"][key]:
                coll = _in_thread(lambda s=src: C.fetch_layer(s, sheet["bbox"], cancelled=cancelled, progress=prog,
                                                              budget=budget))
                collections.append(coll)
            # Conservar la copia anterior si la red falla o el usuario cancela durante una consulta.
            if cancelled and cancelled():
                raise C.Cancelled()
            _drop_theme(gpkg, key)
            for suffix in ("l", "a", "p"):
                layers.pop("%s_%s" % (key, suffix), None)
            for coll in collections:
                for suffix, part in _split_by_geometry(coll).items():
                    name = "%s_%s" % (key, suffix)
                    _write(gpkg, name, part, sheet["bbox"], sheet["geometry"] if country in C.REGIONAL else None)
                    layers[name] = key
        except C.Cancelled:
            raise
        except (C.CountryError, OSError) as exc:     # un tema que falla no tumba la hoja: se avisa y se sigue
            failed.append((key, str(exc)))
            continue
        for name, k in layers.items():
            if k == key:
                total += _layer_count(gpkg, name)
        counts[key] = total
        _save_meta(meta_path, country, sheet, gpkg, layers, counts, c)   # si algo falla después, se retoma aquí
    _save_meta(meta_path, country, sheet, gpkg, layers, counts, c)
    C.write_readme(folder, country, sheet, counts)
    if not os.path.isfile(gpkg):
        raise C.CountryError("No bajó ningún tema: %s" % "; ".join("%s: %s" % (C.THEMES[k][0], e) for k, e in failed))
    return {"code": sheet["code"], "title": sheet.get("title", ""), "folder": folder, "gpkg": gpkg, "themes": counts,
            "already": not todo, "scale": sheet.get("scale"), "failed": failed}


# ------------------------------------------------------------------------------------------ índice de hojas
INDEX_PROP = "owen_country_index"      # «pe|1:100 000» en las capas de índice que pone Owen
INDEX_COLOR = "31,78,121"


def index_title(country, scale):
    return "Índice de %s — %s %s" % (C.units(country), C.COUNTRIES[country]["name"], scale)


def _is_done(code, done):
    """¿Hay algo descargado de esa hoja? Cuenta también las hojas más pequeñas dentro de ella (SF-23-Y-C-IV está
    dentro de SF-23-Y-C; 3560-34-3 dentro de 3560-34)."""
    c = str(code).lower()
    return any(d == c or d.startswith(c + "-") for d in done)


def find_index_layers(country=None):
    from qgis.core import QgsProject
    out = []
    for lyr in QgsProject.instance().mapLayers().values():
        tag = lyr.customProperty(INDEX_PROP)
        if tag and (country is None or str(tag).split("|")[0] == country):
            out.append(lyr)
    return out


def write_index(root, country, scale, items):
    """GPKG del índice (EPSG:4326) en «Indices_paises»: una capa por escala con clave, nombre, escala y descargada."""
    from osgeo import gdal
    gdal.UseExceptions()
    folder = os.path.join(root, C.INDEX_FOLDER)
    os.makedirs(folder, exist_ok=True)
    gpkg = os.path.join(folder, "indice_%s.gpkg" % C.COUNTRIES[country]["folder"])
    layer = "hojas_%s" % re.sub(r"\D", "", scale.split(":")[1])
    done = {i["code"].lower() for i in C.downloaded(root, country)}
    coll = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": i["geometry"],
         "properties": {"clave": i["code"], "nombre": i.get("name") or "", "escala": scale,
                        "descargada": 1 if _is_done(i["code"], done) else 0}} for i in items]}
    fd, tmp = tempfile.mkstemp(suffix=".geojson")
    os.close(fd)
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(coll, fh)
        opts = gdal.VectorTranslateOptions(
            format="GPKG", layerName=layer, accessMode="overwrite" if os.path.isfile(gpkg) else None,
            options=["-nlt", "PROMOTE_TO_MULTI", "-a_srs", "EPSG:4326", "-gt", "65536"])
        out = gdal.VectorTranslate(gpkg, tmp, options=opts)
        if out is None:
            raise ToolError("No pude escribir el índice en «%s»." % gpkg)
        del out
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return gpkg, layer


def style_index(lyr):
    from qgis.core import (QgsFillSymbol, QgsPalLayerSettings, QgsRuleBasedRenderer, QgsTextBufferSettings,
                           QgsTextFormat, QgsVectorLayerSimpleLabeling)
    from qgis.PyQt.QtGui import QColor
    root = QgsRuleBasedRenderer.Rule(None)
    for label, expr, props in (
            ("Descargada", "\"descargada\" = 1", {"color": INDEX_COLOR + ",90", "outline_color": INDEX_COLOR + ",255",
                                                   "outline_width": "0.5"}),
            ("Disponible", "\"descargada\" = 0", {"color": "0,0,0,0", "outline_color": INDEX_COLOR + ",200",
                                                  "outline_width": "0.2"})):
        root.appendChild(QgsRuleBasedRenderer.Rule(QgsFillSymbol.createSimple(props), 0, 0, expr, label))
    lyr.setRenderer(QgsRuleBasedRenderer(root))
    pal = QgsPalLayerSettings()
    pal.fieldName = "clave"
    fmt = QgsTextFormat()
    fmt.setSize(7)
    fmt.setColor(QColor("#1f4e79"))
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(0.7)
    buf.setColor(QColor("white"))
    fmt.setBuffer(buf)
    pal.setFormat(fmt)
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    lyr.setLabelsEnabled(True)


def refresh_index(root, country=None):
    """Repinta los índices del mapa (las hojas descargadas rellenas) cambiando el atributo en la capa abierta (en
    Windows un GPKG abierto no se puede reescribir)."""
    for lyr in find_index_layers(country):
        key = str(lyr.customProperty(INDEX_PROP)).split("|")[0]
        done = {i["code"].lower() for i in C.downloaded(root, key)}
        idx = lyr.fields().indexOf("descargada")
        if idx < 0:
            continue
        changes = {f.id(): {idx: 1 if _is_done(f["clave"], done) else 0} for f in lyr.getFeatures()
                   if int(f["descargada"] or 0) != (1 if _is_done(f["clave"], done) else 0)}
        if changes:
            lyr.dataProvider().changeAttributeValues(changes)
            lyr.triggerRepaint()


def show_index(root, country, scale=None, zoom=True, refresh=False, notify=None, cancelled=None):
    from qgis.core import QgsCoordinateTransform, QgsProject, QgsVectorLayer
    scale = scale or C.index_scales(country)[0]
    tag = "%s|%s" % (country, scale)

    def prog(n):
        if notify:
            notify(50, "Bajo el índice de %s… %d" % (C.COUNTRIES[country]["name"], n))
    partial = None
    try:
        items = _in_thread(lambda: C.load_index(root, country, scale, refresh=refresh, cancelled=cancelled,
                                                progress=prog))
    except C.PartialIndex as exc:        # se muestra lo que llegó; la próxima vez se vuelve a pedir completo
        items, partial = exc.items, exc
    proj = QgsProject.instance()
    for lyr in find_index_layers(country):
        if lyr.customProperty(INDEX_PROP) == tag:
            proj.removeMapLayer(lyr.id())            # libera el GPKG antes de reescribirlo
    gpkg, layer = write_index(root, country, scale, items)
    lyr = QgsVectorLayer("%s|layername=%s" % (gpkg, layer), index_title(country, scale), "ogr")
    if not lyr.isValid():
        raise ToolError("No pude abrir el índice (%s)." % gpkg)
    style_index(lyr)
    lyr.setCustomProperty(INDEX_PROP, tag)
    proj.addMapLayer(lyr, False)
    proj.layerTreeRoot().insertLayer(0, lyr)
    if zoom:
        from qgis.utils import iface
        if iface is not None:
            canvas = iface.mapCanvas()
            ext = QgsCoordinateTransform(lyr.crs(), canvas.mapSettings().destinationCrs(), proj
                                         ).transformBoundingBox(lyr.extent())
            canvas.setExtent(ext)
            canvas.refresh()
    done = sum(1 for f in lyr.getFeatures() if f["descargada"])
    return lyr, done, partial


def selected_codes(lyr):
    """(país, [claves]) de las hojas seleccionadas en un índice de Owen, o None si la capa no es un índice."""
    tag = lyr.customProperty(INDEX_PROP) if lyr is not None else None
    if not tag:
        return None
    return str(tag).split("|")[0], sorted({str(f["clave"]) for f in lyr.selectedFeatures()})


def register(qtools):
    reg = qtools.registry

    def _country(country, codes=None):
        key = C.country_in(country or "") or (str(country).lower() if str(country).lower() in C.COUNTRIES else None)
        if not key and codes:
            text = " ".join(codes) if isinstance(codes, (list, tuple)) else str(codes)
            if C.codes_in("br", text):
                key = "br"
        if not key:
            raise ToolError("¿De qué país? Tengo %s." % ", ".join(
                "%s (%s)" % (C.COUNTRIES[k]["name"], C.COUNTRIES[k]["acronym"]) for k in C.ORDER_COUNTRIES))
        return key

    def _codes(key, codes):
        if isinstance(codes, str):
            found = C.codes_in(key, codes if key != "co" else "plancha " + codes)
            codes = found or [s.strip() for s in codes.split(",") if s.strip()]
        out = []
        for code in codes or []:
            code = str(code).strip()
            if key in C.REGIONAL:
                keys = C.codes_in(key, code)
                if len(keys) != 1:
                    raise ToolError("Comprueba la clave de hoja en el índice.")
                code = keys[0]
            if key == "br":
                code = code.upper().replace(" ", "-")
            elif key == "pe":
                found = C.codes_in("pe", code)
                code = found[0] if found else code.lower()
            if code and code not in out:
                out.append(code)
        return out

    @reg.tool("download_country_sheets",
              "Descarga cartografía oficial de otros países por hoja, recortada al área de la hoja, en un GeoPackage: "
              "Colombia (IGAC, planchas como 245), Brasil (IBGE, folhas como SF-23-Y-C-IV, base 1:250 000), Perú "
              "(IGN, hojas de la carta nacional 1:100 000 como 24-k) y Argentina (IGN, cartas como 3560-34-3). Para "
              "cargar las capas después usa load_country_layers.",
              [Param("country", "string", "país: colombia, brasil, peru, argentina, costa rica o guatemala"),
               Param("codes", "array", "claves de las hojas; sin claves, las seleccionadas en el índice del mapa", required=False),
               Param("themes", "string", "temas a bajar (curvas, ríos, cuerpos de agua, vías, vías férreas, "
                                         "localidades, puntos acotados, vegetación, límites); por omisión todos",
                     required=False)],
              risk="read",
              aliases={"pais": "country", "claves": "codes", "hojas": "codes", "cartas": "codes", "folhas": "codes",
                       "planchas": "codes", "clave": "codes", "code": "codes", "temas": "themes", "what": "themes"})
    def download_country_sheets(country=None, codes=None, themes=None):
        from . import background
        sel = None
        if not codes:                     # sin claves: las hojas seleccionadas en el índice del mapa
            act = qtools.iface.activeLayer() if qtools.iface is not None else None
            sel = selected_codes(act)
            if sel is None:
                for lyr in find_index_layers(C.country_in(country or "") if country else None):
                    if lyr.selectedFeatureCount():
                        sel = selected_codes(lyr)
                        break
        if sel is not None:
            if not sel[1]:
                raise ToolError("Selecciona en el índice las hojas que quieres (o dime sus claves).")
            key, codes = sel[0], sel[1]
        else:
            key = _country(country, codes)
        wanted = _codes(key, codes)
        if not wanted:
            c = C.COUNTRIES[key]
            raise ToolError("Dime la clave de la %s de %s (p. ej. %s) o selecciónala en su índice (pídeme «muestra "
                            "el índice de %s de %s»)." % (c["unit"], c["name"], c["example"], C.units(key), c["name"]))
        if len(wanted) > C.MAX_SHEETS:
            raise ToolError("Son %d hojas; bájalas de %d en %d como máximo." % (len(wanted), C.MAX_SHEETS,
                                                                               C.MAX_SHEETS))
        th = C.themes_in(themes) if themes else None
        root = ask_download_dir()
        if not root:
            raise ToolError("No descargué nada: falta elegir la carpeta de descargas.")
        root = os.path.normpath(root)
        t0 = time.time()
        done, errors = [], []
        for i, code in enumerate(wanted):
            if background.cancel_requested():
                break
            try:
                done.append(download_sheet(key, code, root, th, notify=background._notify,
                                           cancelled=background.cancel_requested,
                                           base=100.0 * i / len(wanted), span=100.0 / len(wanted)))
            except C.Cancelled:
                break
            except (C.CountryError, ToolError) as exc:
                errors.append((code, str(exc)))
            except Exception as exc:  # noqa: BLE001
                errors.append((code, "error inesperado: %s" % exc))
        c = C.COUNTRIES[key]
        if done:
            try:
                refresh_index(root, key)
            except Exception:  # noqa: BLE001 - repintar el índice nunca tumba la descarga
                pass
        lines = []
        for d in done:
            parts = ", ".join("%s %d" % (C.THEMES[k][0].lower(), n) for k, n in d["themes"].items() if n)
            lines.append("- **%s** (%s)%s: %s\n  - Carpeta: %s" % (
                d["title"] or d["code"], d.get("scale") or "", " — ya estaba" if d["already"] else "",
                parts or "sin entidades en el área", d["folder"]))
            if d.get("failed"):
                for k, reason in d["failed"]:
                    lines.append("  - %s sin actualizar. %s" % (C.THEMES[k][0], reason))
        for code, err in errors:
            lines.append("- ✗ **%s**: %s" % (code, err))
        if not done:
            raise ToolError("No pude bajar nada de %s (%s):\n%s" % (c["name"], c["acronym"], "\n".join(lines)))
        msg = "Descargué %d %s(s) de %s (%s) en «%s»:\n\n%s\n\nPídeme «carga los ríos de la última» para verlas." % (
            len(done), c["unit"], c["name"], c["acronym"], root, "\n".join(lines))
        if c.get("slow") and errors:
            msg += "\n\nEl servidor del %s a veces es muy lento: si falló, reintenta más tarde." % c["acronym"]
        return {"message": msg, "folder": root, "seconds": round(time.time() - t0, 1),
                "sheets": [{"code": d["code"], "folder": d["folder"], "themes": d["themes"]} for d in done],
                "errors": [{"code": k, "error": e} for k, e in errors] +
                          [{"code": d["code"], "theme": k, "error": e}
                           for d in done for k, e in d["failed"]]}

    @reg.tool("load_country_layers",
              "Carga al mapa capas de hojas de otros países YA descargadas con download_country_sheets (curvas, ríos, "
              "cuerpos de agua, vías, vías férreas, localidades, puntos acotados, vegetación, límites). Entran "
              "sueltas arriba de la lista. Sin claves: la hoja más reciente.",
              [Param("what", "string", "qué temas, p. ej. «ríos, curvas de nivel» o «todo»"),
               Param("codes", "array", "claves de las hojas; por omisión la más reciente", required=False),
               Param("country", "string", "país, si hay hojas de varios", required=False),
               Param("all", "boolean", "de todas las hojas descargadas de ese país", required=False, default=False)],
              risk="edit",
              aliases={"temas": "what", "capas": "what", "themes": "what", "claves": "codes", "hojas": "codes",
                       "clave": "codes", "pais": "country", "todas": "all"})
    def load_country_layers(what="todo", codes=None, country=None, all=False):
        from qgis.core import QgsProject, QgsVectorLayer
        from ..core import settings
        root = settings.download_dir()
        items = C.downloaded(root)
        if not items:
            raise ToolError("No hay hojas de otros países descargadas. Pídeme, p. ej., «descarga la hoja 24-k de "
                            "Perú».")
        key = C.country_in(country or "") if country else None
        if key:
            items = [i for i in items if i["country"] == key]
        themes = C.themes_in(what or "") or list(C.THEMES)
        if isinstance(codes, str):
            codes = [s.strip() for s in codes.replace(";", ",").split(",") if s.strip()]
        codes = [str(c).strip() for c in (codes or [])]
        if str(all).lower() in ("true", "1", "si", "sí", "yes"):
            chosen = items
        elif codes:
            norm = {c.lower().replace(" ", "-") for c in codes}
            chosen = [i for i in items if i["code"].lower() in norm]
            if not chosen:
                raise ToolError("No tengo descargada%s %s. Descargadas: %s." % (
                    "s" if len(codes) > 1 else "", ", ".join(codes),
                    ", ".join("%s %s" % (C.COUNTRIES[i["country"]]["name"], i["code"]) for i in items)))
        else:
            chosen = [max(items, key=lambda i: i.get("time") or 0)]
        proj = QgsProject.instance()
        tree = proj.layerTreeRoot()
        loaded, notes, pos = [], [], 0
        for item in chosen:
            cname = C.COUNTRIES[item["country"]]["name"]
            for key_t in sorted(themes, key=lambda k: C.ORDER.index(k) if k in C.ORDER else 99, reverse=True):
                names = [n for n, k in item["layers"].items() if k == key_t]
                if not names and len(themes) <= 3:
                    notes.append("%s %s no tiene %s." % (cname, item["code"], C.THEMES[key_t][0].lower()))
                for lname in sorted(names):
                    kind = {"l": "líneas", "a": "áreas", "p": "puntos"}.get(lname[-1], "")
                    title = "%s %s (%s)" % (C.THEMES[key_t][0], item["code"], cname)
                    if len(names) > 1:
                        title = "%s (%s) %s (%s)" % (C.THEMES[key_t][0], kind, item["code"], cname)
                    src = "%s|layername=%s" % (item["gpkg"], lname)
                    if any(n.layer() is not None and n.layer().source() == src for n in tree.findLayers()):
                        notes.append("«%s» ya estaba en el mapa." % title)
                        continue
                    lyr = QgsVectorLayer(src, title, "ogr")
                    if not lyr.isValid():
                        notes.append("No pude abrir «%s»." % title)
                        continue
                    proj.addMapLayer(lyr, False)
                    tree.insertLayer(pos, lyr)
                    pos += 1
                    lid = lyr.id()
                    qtools._push_undo("capa '%s'" % title, lambda lid=lid: QgsProject.instance().removeMapLayer(lid))
                    loaded.append((lid, title))
        if not loaded:
            raise ToolError(" ".join(notes) or "No cargué ninguna capa.")
        msg = "Cargué %d capa(s): %s." % (len(loaded), ", ".join("«%s»" % t for _i, t in loaded))
        if notes:
            msg += " " + " ".join(notes)
        return {"message": msg, "layers": [i for i, _t in loaded]}

    @reg.tool("show_country_index",
              "Pone en el mapa el índice de hojas de un país (Colombia, Brasil, Perú o Argentina) con su clave; las "
              "descargadas van rellenas. Se baja una sola vez y queda en la carpeta de descargas. Para bajar hojas, "
              "selecciónalas en el índice y usa download_country_sheets sin claves.",
              [Param("country", "string", "país: colombia, brasil, peru, argentina, costa rica o guatemala"),
               Param("scale", "string", "escala (Argentina: 1:100 000 por omisión, 1:50 000 o 1:500 000)",
                     required=False),
               Param("zoom", "boolean", "acercar el mapa al índice", required=False, default=True),
               Param("refresh", "boolean", "volver a pedir el índice al servidor", required=False, default=False)],
              risk="view", aliases={"pais": "country", "escala": "scale", "acercar": "zoom", "actualizar": "refresh"})
    def show_country_index(country=None, scale=None, zoom=True, refresh=False):
        from . import background
        key = _country(country)
        if scale:
            scale = C.scale_in(key, scale) or (scale if scale in C.index_scales(key) else None)
            if not scale:
                raise ToolError("El índice de %s está en %s." % (C.COUNTRIES[key]["name"],
                                                                 ", ".join(C.index_scales(key))))
        root = ask_download_dir()
        if not root:
            raise ToolError("Falta elegir la carpeta de descargas (ahí se guarda el índice).")
        on = lambda v: str(v).lower() in ("true", "1", "si", "sí", "yes")  # noqa: E731
        try:
            lyr, done, partial = show_index(os.path.normpath(root), key, scale, zoom=on(zoom), refresh=on(refresh),
                                   notify=background._notify, cancelled=background.cancel_requested)
        except C.CountryError as exc:
            raise ToolError("No pude bajar el índice: %s" % exc)
        msg = "Puse en el mapa «%s» (%d %s)." % (lyr.name(), lyr.featureCount(), C.units(key))
        if done == 1:
            msg += " " + "La que ya tienes descargada va rellena."
        elif done:
            msg += " " + "Las %d ya descargadas van rellenas." % done
        if partial:
            msg += " " + "El servidor no entregó %d de %d partes del índice; pídemelo otra vez más tarde para " \
                         "completarlo." % (partial.missing, partial.total)
        msg += "\n\n" + "Selecciona en el mapa las que quieras y pídeme «descarga las %s seleccionadas», o dime su " \
                          "clave." % C.units(key)
        return {"message": msg,
                "layers": [lyr.id()], "count": lyr.featureCount()}

    @reg.tool("list_country_downloads",
              "Lista las hojas de otros países (Colombia, Brasil, Perú, Argentina) ya descargadas y sus temas.",
              [Param("country", "string", "país (opcional)", required=False)], risk="read",
              aliases={"pais": "country"})
    def list_country_downloads(country=None):
        from ..core import settings
        key = C.country_in(country or "") if country else None
        items = C.downloaded(settings.download_dir(), key)
        if not items:
            return {"message": "No hay hojas de otros países descargadas todavía.", "sheets": []}
        lines = []
        for i in items:
            ths = sorted({k for k in i["layers"].values()}, key=lambda k: C.ORDER.index(k) if k in C.ORDER else 99)
            lines.append("- **%s %s** — %s\n  - %s" % (C.COUNTRIES[i["country"]]["name"], i["code"],
                                                      ", ".join(C.THEMES[k][0].lower() for k in ths) or "sin capas",
                                                      i["folder"]))
        return {"message": "Hojas descargadas de otros países:\n\n" + "\n".join(lines),
                "sheets": [{"country": i["country"], "code": i["code"], "folder": i["folder"]} for i in items]}
