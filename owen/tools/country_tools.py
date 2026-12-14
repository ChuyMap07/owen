"""Cartografía oficial de otros países por hoja (Argentina, Brasil, Perú, Colombia): bajar los temas recortados al
área de la hoja a un GeoPackage (<descargas>/<IGN_Peru…>/<clave>/<clave>.gpkg) y cargarlos después, como las cartas
de INEGI. La red corre en otro hilo; QGIS sigue respondiendo y «Detener» cancela."""

import json
import os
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


def _write(gpkg, layer, collection, bbox):
    """Agrega las entidades a la capa `layer` del GeoPackage, recortadas al rectángulo de la hoja."""
    from osgeo import gdal
    gdal.UseExceptions()
    fd, tmp = tempfile.mkstemp(suffix=".geojson")
    os.close(fd)
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(collection, fh)
        exists = os.path.isfile(gpkg)
        opts = gdal.VectorTranslateOptions(
            format="GPKG", layerName=layer, accessMode="append" if exists else None,
            options=["-addfields", "-nlt", "PROMOTE_TO_MULTI", "-clipsrc"] + ["%.8f" % v for v in bbox] +
                    ["-a_srs", "EPSG:4326", "-skipfailures"])
        out = gdal.VectorTranslate(gpkg, tmp, options=opts)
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
    sheet = _in_thread(lambda: C.find_sheet(country, code, cancelled=cancelled))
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
        _drop_theme(gpkg, key)
        for suffix in ("l", "a", "p"):
            layers.pop("%s_%s" % (key, suffix), None)
        try:
            for src in c["themes"][key]:
                coll = _in_thread(lambda s=src: C.fetch_layer(s, sheet["bbox"], cancelled=cancelled, progress=prog,
                                                              budget=budget))
                for suffix, part in _split_by_geometry(coll).items():
                    name = "%s_%s" % (key, suffix)
                    _write(gpkg, name, part, sheet["bbox"])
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
              [Param("country", "string", "país: colombia, brasil, peru o argentina"),
               Param("codes", "array", "claves de las hojas"),
               Param("themes", "string", "temas a bajar (curvas, ríos, cuerpos de agua, vías, vías férreas, "
                                         "localidades, puntos acotados, vegetación, límites); por omisión todos",
                     required=False)],
              risk="read",
              aliases={"pais": "country", "claves": "codes", "hojas": "codes", "cartas": "codes", "folhas": "codes",
                       "planchas": "codes", "clave": "codes", "code": "codes", "temas": "themes", "what": "themes"})
    def download_country_sheets(country=None, codes=None, themes=None):
        from . import background
        key = _country(country, codes)
        wanted = _codes(key, codes)
        if not wanted:
            c = C.COUNTRIES[key]
            raise ToolError("Dime la clave de la %s de %s (p. ej. %s)." % (c["unit"], c["name"], c["example"]))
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
        lines = []
        for d in done:
            parts = ", ".join("%s %d" % (C.THEMES[k][0].lower(), n) for k, n in d["themes"].items() if n)
            lines.append("- **%s** (%s)%s: %s\n  - Carpeta: %s" % (
                d["title"] or d["code"], d.get("scale") or "", " — ya estaba" if d["already"] else "",
                parts or "sin entidades en el área", d["folder"]))
            if d.get("failed"):
                lines.append("  - No se pudo (el servidor no respondió a tiempo): %s. Pídemela otra vez y "
                             "bajo sólo eso." % ", ".join(C.THEMES[k][0].lower() for k, _e in d["failed"]))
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
                "errors": [{"code": k, "error": e} for k, e in errors]}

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
