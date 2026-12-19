"""Fuente de datos: capas de biodiversidad de CONABIO (geoportal WFS) por carta, estado, área o todo el país.

- download_conabio(themes, codes, state, area, load): áreas naturales protegidas federales (la versión más nueva de la
  CONANP) y estatales, regiones terrestres, hidrológicas y marinas prioritarias, ecorregiones terrestres, AICAS y
  sitios Ramsar. Pide al servidor sólo lo que cae en la zona; con estado o área se quedan las entidades que la tocan
  (enteras: una ANP no se corta). GPKG en EPSG:6372 en `CONABIO/<tema>/<tema>_<zona>.gpkg` con LEEME.
- list_conabio_downloads.

La red va en otro hilo; la conversión con GDAL también.
"""

import os
import time
import urllib.request

from .registry import Param, ToolError

MAX_THEMES = 6


def _root():
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("No descargué nada: falta elegir la carpeta de descargas.")
    return os.path.normpath(root)


def _get(url, timeout=120):
    from ..core import conabio
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": conabio.UA})
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - sólo el geoportal de CONABIO
                return resp.read()
        except OSError as exc:
            last = exc
            time.sleep(2 * (attempt + 1))
    raise ToolError("No pude consultar el geoportal de CONABIO (¿hay Internet?): %s" % last)


def write_gpkg(raw, out, layer, clip_wkt=None):
    """GeoJSON (EPSG:4326) → GPKG en EPSG:6372; con clip_wkt (6372) sólo quedan las entidades que lo tocan."""
    from osgeo import gdal, ogr
    mem = "/vsimem/owen_conabio_%d.geojson" % id(raw)
    gdal.FileFromMemBuffer(mem, raw)
    try:
        if os.path.exists(out):
            os.remove(out)
        opts = gdal.VectorTranslateOptions(format="GPKG", dstSRS="EPSG:6372", layerName=layer,
                                           geometryType="PROMOTE_TO_MULTI", options=["-gt", "65536"])
        ds = gdal.VectorTranslate(out, mem, options=opts)
        if ds is None:
            raise ToolError("No pude escribir %s." % out)
        ds = None
    finally:
        gdal.Unlink(mem)
    ds = ogr.Open(out, 1)
    lyr = ds.GetLayer(0)
    if clip_wkt:
        clip = ogr.CreateGeometryFromWkt(clip_wkt)
        drop = [f.GetFID() for f in lyr if f.GetGeometryRef() is None or not f.GetGeometryRef().Intersects(clip)]
        ds.StartTransaction()
        for fid in drop:
            lyr.DeleteFeature(fid)
        ds.CommitTransaction()
    n = lyr.GetFeatureCount()
    ds = None
    return n


def register(qtools):
    reg = qtools.registry

    from . import riesgos_tools
    riesgos_tools.register(qtools, _root)
    from . import open_feature_tools
    open_feature_tools.register(qtools, _root)

    def _geom_6372(lyr, feats):
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsProject
        xf = QgsCoordinateTransform(lyr.crs(), QgsCoordinateReferenceSystem("EPSG:6372"), QgsProject.instance())
        geoms = []
        for f in feats:
            if f.hasGeometry():
                g = QgsGeometry(f.geometry())
                g.transform(xf)
                geoms.append(g)
        return QgsGeometry.unaryUnion(geoms) if geoms else None

    def _to_ll(rect6372):
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject, QgsRectangle
        xf = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:6372"),
                                    QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
        r = xf.transformBoundingBox(QgsRectangle(*rect6372))
        return (r.xMinimum(), r.yMinimum(), r.xMaximum(), r.yMaximum())

    def _where(codes, state, area):
        """(nombre, bbox lon/lat o None = todo el país, wkt 6372 para filtrar o None)."""
        from ..core import cem, inegi, marco, usv
        codes = [codes] if isinstance(codes, str) else (codes or [])
        if codes:
            boxes, names = [], []
            for c in codes:
                c50 = inegi.valid_code(c)
                if c50:
                    bb = cem.chart_bbox(c50)
                    if not bb:
                        raise ToolError("No encontré la carta %s en el índice 1:50 000 de INEGI." % c50)
                    boxes.append(_to_ll(bb))
                    names.append(c50)
                    continue
                c250 = usv.sheet250(c)
                if c250:
                    boxes.append(usv.sheet250_bbox(c250))
                    names.append(c250)
                    continue
                raise ToolError("«%s» no parece una clave de carta (1:50 000 como F14B24 o 1:250 000 como F14-6)." % c)
            bb = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
            return " ".join(names), bb, None
        if state:
            s = str(state).strip()
            if marco.plain(s) in ("mexico", "todo el pais", "nacional", "pais", "republica mexicana", "national",
                                  "country", "00"):
                return "México", None, None
            cves = [s.zfill(2)] if s.isdigit() and marco.state(s) else marco.states_in(s)
            cves = [c for c in cves if c != "00"]
            if not cves:
                raise ToolError("No reconozco el estado «%s»." % state)
            from qgis.core import QgsCoordinateReferenceSystem, QgsVectorLayer
            root = _root()
            cve = cves[0]
            have = {d["cve"]: d for d in marco.downloaded(root)}
            if cve not in have or not marco.layer_file(have[cve]["folder"], cve, "estados"):
                reg.get("download_marco_geo").func(states=[cve], levels=["estados"], load=False)
                have = {d["cve"]: d for d in marco.downloaded(root)}
            if cve not in have:
                raise ToolError("No pude obtener el contorno de %s." % marco.state(cve)["short"])
            lyr = QgsVectorLayer(marco.layer_file(have[cve]["folder"], cve, "estados"), "tmp", "ogr")
            if not lyr.crs().authid():
                lyr.setCrs(QgsCoordinateReferenceSystem("EPSG:6372"))
            g = _geom_6372(lyr, lyr.getFeatures())
            b = g.boundingBox()
            return (marco.state(cve)["short"], _to_ll((b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum())),
                    g.asWkt())
        if area:
            lyr = qtools.resolve_layer(area)
            if not hasattr(lyr, "selectedFeatureCount"):
                raise ToolError("«%s» no es una capa vectorial." % lyr.name())
            sel = lyr.selectedFeatureCount()
            g = _geom_6372(lyr, lyr.selectedFeatures() if sel else lyr.getFeatures())
            if g is None or g.isEmpty():
                raise ToolError("La capa «%s» no tiene geometrías." % lyr.name())
            b = g.boundingBox()
            return lyr.name(), _to_ll((b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum())), g.asWkt()
        return None

    def _release(path):
        from qgis.core import QgsProject
        proj = QgsProject.instance()
        for lid, lyr in list(proj.mapLayers().items()):
            try:
                src = lyr.source().split("|")[0]
            except Exception:  # noqa: BLE001
                continue
            if os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(path)):
                proj.removeMapLayer(lid)

    def _style(lyr, key):
        from qgis.core import (QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsRendererCategory,
                               QgsSingleSymbolRenderer)
        from ..core import conabio
        t = conabio.THEME[key]
        idx = lyr.fields().indexOf(t["cat"]) if t["cat"] else -1
        if key == "anp" and idx >= 0:
            cats = []
            for v in sorted(lyr.uniqueValues(idx), key=str):
                col = conabio.ANP_COLORS.get(str(v), "#66bb6a")
                sym = QgsFillSymbol.createSimple({"color": col + "99", "outline_color": col, "outline_width": "0.4"})
                cats.append(QgsRendererCategory(v, sym, conabio.ANP_NAMES.get(str(v), str(v))))
            lyr.setRenderer(QgsCategorizedSymbolRenderer(t["cat"], cats))
            return
        if key == "ecorregiones" and idx >= 0:
            palette = ["#a6cee3", "#b2df8a", "#fb9a99", "#fdbf6f", "#cab2d6", "#ffff99", "#8dd3c7", "#bebada",
                       "#fccde5", "#d9d9d9", "#ccebc5", "#ffed6f", "#80b1d3", "#e5c494"]
            cats = []
            for i, v in enumerate(sorted(lyr.uniqueValues(idx), key=str)):
                sym = QgsFillSymbol.createSimple({"color": palette[i % len(palette)], "outline_color": "120,120,120",
                                                  "outline_width": "0.15"})
                cats.append(QgsRendererCategory(v, sym, str(v).title()))
            lyr.setRenderer(QgsCategorizedSymbolRenderer(t["cat"], cats))
            return
        col = t["color"]
        sym = QgsFillSymbol.createSimple({"color": col + "40", "outline_color": col, "outline_width": "0.5"})
        lyr.setRenderer(QgsSingleSymbolRenderer(sym))

    @reg.tool("download_conabio",
              "Descarga capas de biodiversidad del geoportal de CONABIO para una zona de México: anp (áreas naturales "
              "protegidas federales, la versión más reciente de la CONANP), anp_estatal, rtp (regiones terrestres "
              "prioritarias), rhp (regiones hidrológicas prioritarias), rmp (regiones marinas prioritarias), "
              "ecorregiones (terrestres), aicas (áreas de importancia para la conservación de las aves) y ramsar "
              "(sitios Ramsar). Zona: cartas 1:50 000 o 1:250 000, un estado («México» = todo el país) o una capa "
              "(sus entidades seleccionadas o todas). Deja GPKG en EPSG:6372 en «CONABIO/<tema>» y los carga.",
              [Param("themes", "array", "temas: anp, anp_estatal, rtp, rhp, rmp, ecorregiones, aicas, ramsar "
                                        "(o por nombre, p. ej. «áreas naturales protegidas»)"),
               Param("codes", "array", "claves de cartas 1:50 000 o 1:250 000", required=False),
               Param("state", "string", "estado por nombre o clave; «México» = todo el país", required=False),
               Param("area", "string", "capa o polígono del área (sus entidades seleccionadas o todas)",
                     required=False),
               Param("load", "boolean", "cargarlas al mapa", required=False, default=True)],
              risk="read",
              aliases={"temas": "themes", "tema": "themes", "capas": "themes", "theme": "themes", "layers": "themes",
                       "claves": "codes", "cartas": "codes", "carta": "codes", "estado": "state", "entidad": "state",
                       "states": "state", "poligono": "area", "capa": "area", "layer": "area", "cargar": "load"})
    def download_conabio(themes=None, codes=None, state=None, area=None, load=True):
        from ..core import conabio
        from . import background
        from .source_tools import _in_thread
        keys, unknown = conabio.resolve_themes(themes) if themes else ([], [])
        if not keys:
            raise ToolError("¿Qué capa de CONABIO? Tengo: áreas naturales protegidas (federales y estatales), regiones "
                            "terrestres, hidrológicas y marinas prioritarias, ecorregiones, AICAS y sitios Ramsar.")
        if len(keys) > MAX_THEMES:
            raise ToolError("Son %d temas; pídeme hasta %d a la vez." % (len(keys), MAX_THEMES))
        where = _where(codes, state, area)
        if where is None:
            raise ToolError("¿De qué zona? Dime una carta (F14B24 o F14-6), un estado («México» para todo el país) "
                            "o la capa del área de estudio.")
        name, bbox, clip = where
        root = _root()
        t0 = time.time()
        made, errors, empty = [], [], []
        for k, key in enumerate(keys):
            t = conabio.THEME[key]
            background._notify(5 + 85.0 * k / len(keys), "Pido a CONABIO: %s de %s…" % (t["name"].lower(), name))
            layer = t["layer"]
            if key == "anp":
                cache = os.path.join(root, conabio.FOLDER, "anp_version.json")
                layer = _in_thread(lambda: conabio.latest_anp(
                    lambda u: _get(u, 30).decode("utf-8", "replace"), cache))
            url = conabio.feature_url(layer, bbox)
            try:
                raw = _in_thread(lambda: _get(url))
                data = conabio.parse_features(raw)
            except (ToolError, conabio.ConabioError) as exc:
                errors.append("%s: %s" % (t["name"], exc))
                continue
            if not data.get("features"):
                empty.append(t["name"])
                continue
            out = conabio.out_path(root, key, name)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            _release(out)
            try:
                n = _in_thread(lambda: write_gpkg(raw, out, key, clip))
            except Exception as exc:  # noqa: BLE001
                errors.append("%s: no pude escribir la capa (%s)." % (t["name"], exc))
                continue
            if not n:
                empty.append(t["name"])
                continue
            with open(out[:-5] + "_" + conabio.README, "w", encoding="utf-8") as fh:
                fh.write(conabio.readme_text(key, layer, name, url, n))
            made.append((key, layer, out, n))
        if not made and errors:
            raise ToolError(" ".join(errors))
        if not made:      # no es un error: en esa zona simplemente no hay (p. ej. ninguna ANP en esa carta)
            return {"message": "En %s no hay %s según el geoportal de CONABIO." % (name, ", ".join(
                x.lower() for x in empty)), "layers": [], "files": [], "empty": empty,
                "seconds": round(time.time() - t0, 1)}
        ids, names = [], []
        if str(load).lower() not in ("false", "0", "no"):
            from qgis.core import QgsProject, QgsVectorLayer
            proj = QgsProject.instance()
            tree = proj.layerTreeRoot()
            for pos, (key, layer, out, n) in enumerate(made):
                label = conabio.layer_name(key, name, layer)
                lyr = QgsVectorLayer(out + "|layername=" + key, label, "ogr")
                if not lyr.isValid():
                    continue
                _style(lyr, key)
                proj.addMapLayer(lyr, False)
                tree.insertLayer(pos, lyr)
                lid = lyr.id()
                qtools._push_undo("capa '%s'" % label, lambda lid=lid: QgsProject.instance().removeMapLayer(lid))
                ids.append(lid)
                names.append(label)
        lines = ["Capas de CONABIO para %s:" % name]
        for key, layer, out, n in made:
            t = conabio.THEME[key]
            extra = (" (versión de %s)" % conabio.anp_date(layer)) if key == "anp" and conabio.anp_date(layer) else ""
            lines.append("- %s%s: %d. Archivo: %s" % (t["name"], extra, n, out))
        lines += ["- " + e for e in errors]
        lines += ["- %s: no hay en %s." % (e, name) for e in empty]
        if unknown:
            lines.append("No reconocí: %s." % ", ".join(unknown))
        if clip:
            lines.append("Quedaron completas las que tocan la zona (no se recortan).")
        lines.append("Fuente: geoportal de CONABIO (http://geoportal.conabio.gob.mx/).")
        return {"message": "\n".join(lines), "layers": ids, "files": [o for _k, _l, o, _n in made],
                "seconds": round(time.time() - t0, 1)}

    @reg.tool("list_conabio_downloads",
              "Lista las capas de CONABIO (ANP, regiones prioritarias, ecorregiones, AICAS, Ramsar) ya descargadas.",
              [], risk="read")
    def list_conabio_downloads():
        from ..core import conabio, settings
        root = settings.download_dir()
        got = conabio.downloaded(root) if root else []
        if not got:
            return {"message": "Todavía no hay capas de CONABIO en tu carpeta de descargas. Pídeme, p. ej., «las áreas "
                               "naturales protegidas de Colima».", "items": []}
        lines = ["Capas de CONABIO (%s):" % os.path.join(root, conabio.FOLDER), ""]
        lines += ["- **%s** de %s — %s" % (d["name"], d["where"], d["path"]) for d in got]
        return {"message": "\n".join(lines), "items": ["%s|%s" % (d["key"], d["where"]) for d in got]}

    return reg
