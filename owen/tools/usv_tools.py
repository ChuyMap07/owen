"""Fuente de datos: Uso del suelo y vegetación de INEGI 1:250 000 (serie más reciente), recortado por carta, estado
o área.

- download_land_use: recorte por cartas 1:50 000 (F14B24) o 1:250 000 (F14-6), por estado (con su contorno del
  Marco Geoestadístico) o por una capa (sus entidades seleccionadas o todas). La primera vez baja la capa nacional de
  INEGI (~600 MB, se reanuda si se corta) a «INEGI_Uso_Suelo/<Serie>/nacional» y le hace un índice espacial; después
  cada recorte tarda segundos y no usa Internet. Resultado: GPKG en EPSG:6372 con los campos USV y GRUPO, cargado con
  los colores de la leyenda.
- list_land_use_downloads: recortes ya hechos y si la capa nacional está descargada.

ogr2ogr y ogrinfo corren en otro proceso (no congelan QGIS); lo demás, en otro hilo.
"""

import os
import shutil
import subprocess  # nosec B404 - sólo ogr2ogr/ogrinfo de la instalación de QGIS
import sys
import time
import zipfile

from .registry import Param, ToolError

_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_JOBS = 12


def _root():
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("No descargué nada: falta elegir la carpeta de descargas.")
    return os.path.normpath(root)


def _exe(name):
    exe = shutil.which(name)
    if exe:
        return exe
    for d in (os.path.dirname(sys.executable), os.path.join(sys.prefix, "bin"), sys.prefix):
        for n in (name + ".exe", name):
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
    return None


def run(name, args, cancelled=None):
    """ogr2ogr/ogrinfo en otro proceso. Devuelve (código, salida)."""
    exe = _exe(name)
    if not exe:
        raise ToolError("No encontré %s en la instalación de QGIS." % name)
    proc = subprocess.Popen([exe] + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,  # nosec B603
                            creationflags=_FLAGS)
    while proc.poll() is None:
        if cancelled and cancelled():
            proc.kill()
            return -1, "cancelado"
        time.sleep(0.2)
    out = proc.stdout.read().decode("utf-8", "replace") if proc.stdout else ""
    return proc.returncode, out


def download_national(edition, root, progress=None, cancelled=None):
    """Baja el ZIP nacional (reanudable), descomprime el SHP y le crea el índice espacial (.qix)."""
    from ..core import marco, usv
    have = usv.local_source(root, edition)
    if have:
        return have, True
    folder = usv.national_folder(root, edition)
    os.makedirs(folder, exist_ok=True)
    part = os.path.join(root, usv.FOLDER, edition["slug"], "usv_nacional.zip.part")
    marco._fetch(edition["url"], part, progress, cancelled)
    try:
        zf = zipfile.ZipFile(part)
    except zipfile.BadZipFile:
        os.remove(part)
        raise ToolError("El ZIP de uso del suelo llegó dañado; lo borré. Vuelve a pedirlo.")
    with zf:
        for info in zf.infolist():
            name = info.filename
            low = name.lower()
            if info.is_dir() or not (low.startswith("conjunto_de_datos/") or low.startswith("diccionario")):
                continue
            if low.endswith(".lock"):
                continue
            target = os.path.join(folder, os.path.basename(name))
            if progress:
                progress(-1, info.file_size)
            with zf.open(info) as src, open(target + ".tmp", "wb") as dst:
                while True:
                    if cancelled and cancelled():
                        raise ToolError("Detenido mientras descomprimía el uso del suelo.")
                    chunk = src.read(4 * 1048576)
                    if not chunk:
                        break
                    dst.write(chunk)
            os.replace(target + ".tmp", target)
    try:
        os.remove(part)
    except OSError:
        pass
    src = usv.local_source(root, edition)
    if not src:
        raise ToolError("El ZIP de uso del suelo no traía el SHP esperado.")
    if progress:
        progress(-2, 0)                                 # aviso: índice espacial
    layer = os.path.splitext(os.path.basename(src))[0]
    run("ogrinfo", [src, "-sql", "CREATE SPATIAL INDEX ON %s" % layer], cancelled)
    with open(os.path.join(folder, usv.README), "w", encoding="utf-8") as fh:
        fh.write("Uso del suelo y vegetación nacional — descargado por Owen\n\nProducto: %s\nSerie: %s\nUPC: %s\n"
                 "Ficha en INEGI: %s\nLiga: %s\nDescargado: %s\n" % (
                     edition["title"], edition["slug"], edition["upc"], edition["page_url"], edition["url"],
                     time.strftime("%Y-%m-%d %H:%M")))
    return src, False


def clip_file(wkt, path):
    """GPKG con un polígono en EPSG:6372 para -clipdst (contorno del estado o del área)."""
    from osgeo import ogr, osr
    if os.path.exists(path):
        os.remove(path)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(path)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(6372)
    lyr = ds.CreateLayer("clip", srs, ogr.wkbMultiPolygon)
    f = ogr.Feature(lyr.GetLayerDefn())
    f.SetGeometry(ogr.ForceToMultiPolygon(ogr.CreateGeometryFromWkt(wkt)))
    lyr.CreateFeature(f)
    ds = None
    return path


def ogr2ogr_args(src, dst, bbox, clip=None):
    xmin, ymin, xmax, ymax = bbox
    args = ["-f", "GPKG", dst, src, "-spat", "%.1f" % xmin, "%.1f" % ymin, "%.1f" % xmax, "%.1f" % ymax,
            "-spat_srs", "EPSG:6372", "-t_srs", "EPSG:6372", "-nln", "usv", "-nlt", "PROMOTE_TO_MULTI",
            "-gt", "65536", "-overwrite"]
    if clip:
        args += ["-clipdst", clip]
    else:
        args += ["-clipdst", "%.1f" % xmin, "%.1f" % ymin, "%.1f" % xmax, "%.1f" % ymax]
    return args


def add_fields(path):
    """USV y GRUPO legibles en el recorte. Devuelve {grupo: número de polígonos}."""
    from osgeo import ogr
    from ..core import usv
    ds = ogr.Open(path, 1)
    if ds is None:
        raise ToolError("No pude abrir el recorte %s." % path)
    lyr = ds.GetLayer(0)
    names = [lyr.GetLayerDefn().GetFieldDefn(i).GetName() for i in range(lyr.GetLayerDefn().GetFieldCount())]
    for f, w in (("USV", 120), ("GRUPO", 60)):
        if f not in names:
            fd = ogr.FieldDefn(f, ogr.OFTString)
            fd.SetWidth(w)
            lyr.CreateField(fd)
    want = [n for n in names if n in ("cve_union", "CLAVE", "DESCRIPCIO", "Tip_Ecov", "Tip_veg", "Desveg", "Fase_vs",
                                      "Tipages", "Comp", "TIP_CUL1", "TIP_CUL2", "TIP_CUL3", "TIP_INFO")]
    count = {}
    ds.StartTransaction()
    lyr.ResetReading()
    for feat in lyr:
        rec = {n: (feat.GetField(n) or "") for n in want}
        g = usv.group_of(rec)
        feat.SetField("USV", usv.label_of(rec))
        feat.SetField("GRUPO", g)
        lyr.SetFeature(feat)
        count[g] = count.get(g, 0) + 1
    ds.CommitTransaction()
    ds = None
    return count


def register(qtools):
    reg = qtools.registry

    def _geom_6372(lyr, feats):
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsProject
        xf = QgsCoordinateTransform(lyr.crs(), QgsCoordinateReferenceSystem("EPSG:6372"), QgsProject.instance())
        geoms = []
        for f in feats:
            if f.hasGeometry():
                g = QgsGeometry(f.geometry())
                g.transform(xf)
                geoms.append(g)
        if not geoms:
            return None
        u = QgsGeometry.unaryUnion(geoms)
        return u if not u.isEmpty() else None

    def _area_job(area):
        lyr = qtools.resolve_layer(area)
        if not hasattr(lyr, "selectedFeatureCount"):
            raise ToolError("«%s» no es una capa vectorial; dime una capa de polígonos o una carta." % lyr.name())
        sel = lyr.selectedFeatureCount()
        g = _geom_6372(lyr, lyr.selectedFeatures() if sel else lyr.getFeatures())
        if g is None:
            raise ToolError("La capa «%s» no tiene geometrías." % lyr.name())
        b = g.boundingBox()
        poly = g.type() == 2 or str(g.type()).endswith("Polygon")
        return (lyr.name(), (b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum()),
                g.asWkt() if poly else None,
                "%d entidad(es) seleccionadas de «%s»" % (sel, lyr.name()) if sel else "capa «%s»" % lyr.name())

    def _state_job(cve):
        from qgis.core import QgsCoordinateReferenceSystem, QgsVectorLayer
        from ..core import marco
        root = _root()
        have = {d["cve"]: d for d in marco.downloaded(root)}
        if cve not in have or not marco.layer_file(have[cve]["folder"], cve, "estados"):
            reg.get("download_marco_geo").func(states=[cve], levels=["estados"], load=False)
            have = {d["cve"]: d for d in marco.downloaded(root)}
        if cve not in have:
            raise ToolError("No pude obtener el contorno de %s." % marco.state(cve)["short"])
        shp = marco.layer_file(have[cve]["folder"], cve, "estados")
        lyr = QgsVectorLayer(shp, "tmp", "ogr")
        if not lyr.isValid():
            raise ToolError("No pude abrir el contorno de %s." % marco.state(cve)["short"])
        if not lyr.crs().authid():
            lyr.setCrs(QgsCoordinateReferenceSystem("EPSG:6372"))
        g = _geom_6372(lyr, lyr.getFeatures())
        b = g.boundingBox()
        name = marco.state(cve)["short"]
        return name, (b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum()), g.asWkt(), "estado de %s" % name

    def _bbox_ll(bb):
        from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject, QgsRectangle)
        xf = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"),
                                    QgsCoordinateReferenceSystem("EPSG:6372"), QgsProject.instance())
        r = xf.transformBoundingBox(QgsRectangle(*bb))
        return (r.xMinimum(), r.yMinimum(), r.xMaximum(), r.yMaximum())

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

    def _style(lyr):
        from qgis.core import QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsRendererCategory
        from ..core import usv
        present = set(lyr.uniqueValues(lyr.fields().indexOf("GRUPO")))
        cats = []
        for g, color in usv.GROUPS:
            if g in present:
                sym = QgsFillSymbol.createSimple({"color": color, "outline_color": "120,120,120,120",
                                                  "outline_width": "0.06"})
                cats.append(QgsRendererCategory(g, sym, g))
        for g in sorted(present - set(usv.COLOR)):
            cats.append(QgsRendererCategory(g, QgsFillSymbol.createSimple({"color": "#9e9e9e"}), str(g)))
        lyr.setRenderer(QgsCategorizedSymbolRenderer("GRUPO", cats))

    def _load(made, edition):
        from qgis.core import QgsProject, QgsVectorLayer
        proj = QgsProject.instance()
        tree = proj.layerTreeRoot()
        ids = []
        for pos, (name, path, _c) in enumerate(made):
            label = "Uso de suelo y vegetación %s (%s)" % (name, edition["slug"].replace("_", " "))
            lyr = QgsVectorLayer(path + "|layername=usv", label, "ogr")
            if not lyr.isValid():
                continue
            fields = lyr.fields()
            for f, alias in (("USV", "Uso del suelo y vegetación"), ("GRUPO", "Clase")):
                i = fields.indexOf(f)
                if i >= 0:
                    lyr.setFieldAlias(i, alias)
            _style(lyr)
            proj.addMapLayer(lyr, False)
            tree.insertLayer(pos, lyr)
            lid = lyr.id()
            qtools._push_undo("capa '%s'" % label, lambda lid=lid: QgsProject.instance().removeMapLayer(lid))
            ids.append(lid)
        return ids

    def _offline_edition(root):
        from ..core import usv
        base = os.path.join(root, usv.FOLDER)
        if not os.path.isdir(base):
            return None
        for slug in sorted(os.listdir(base), key=lambda s: usv.roman(s.split("_")[-1].lower()), reverse=True):
            ed = {"slug": slug, "title": "Uso del suelo y vegetación 1:250 000 (%s)" % slug.replace("_", " "),
                  "edition": "", "upc": "", "page_url": "", "url": ""}
            if usv.local_source(root, ed):
                return ed
        return None

    @reg.tool("download_land_use",
              "Descarga el uso del suelo y vegetación de INEGI escala 1:250 000 (la serie más reciente) recortado por "
              "cartas 1:50 000 (F14B24) o 1:250 000 (F14-6), por estado (con su contorno) o por un polígono o capa "
              "(sus entidades seleccionadas o todas). La primera vez baja la capa nacional (~600 MB, una sola vez, se "
              "reanuda); después cada recorte tarda segundos. Deja un GPKG en EPSG:6372 con los campos USV (tipo de "
              "uso o vegetación) y GRUPO (clase), y lo carga con los colores de la leyenda.",
              [Param("codes", "array", "claves de cartas 1:50 000 o 1:250 000, p. ej. [\"F14B24\"] o [\"F14-6\"]",
                     required=False),
               Param("area", "string", "capa o polígono del área (sus entidades seleccionadas o todas)",
                     required=False),
               Param("state", "string", "estado de México por nombre o clave", required=False),
               Param("load", "boolean", "cargarlo al mapa", required=False, default=True)],
              risk="read",
              aliases={"claves": "codes", "clave": "codes", "cartas": "codes", "carta": "codes", "code": "codes",
                       "charts": "codes", "poligono": "area", "polygon": "area", "layer": "area", "capa": "area",
                       "estado": "state", "entidad": "state", "states": "state", "cargar": "load"})
    def download_land_use(codes=None, area=None, state=None, load=True):
        from ..core import cem, inegi, marco, usv
        from . import background
        from .source_tools import _in_thread
        if isinstance(codes, str):
            codes = [codes]
        jobs = []                         # (nombre, bbox 6372, wkt de recorte o None, cómo)
        for c in codes or []:
            c50 = inegi.valid_code(c) or (inegi.codes_in(str(c)) or [None])[0]
            if c50:
                bb = cem.chart_bbox(c50)
                if not bb:
                    raise ToolError("No encontré la carta %s en el índice 1:50 000 de INEGI." % c50)
                jobs.append((c50, bb, None, "carta 1:50 000 %s" % c50))
                continue
            c250 = usv.sheet250(c)
            if c250:
                jobs.append((c250, _bbox_ll(usv.sheet250_bbox(c250)), None, "carta 1:250 000 %s" % c250))
                continue
            raise ToolError("«%s» no parece una clave de carta (1:50 000 como F14B24 o 1:250 000 como F14-6)." % c)
        if not jobs and state:
            s = str(state).strip()
            cves = [s.zfill(2)] if s.isdigit() and marco.state(s) else marco.states_in(s)
            cves = [c for c in cves if c != "00"]
            if not cves:
                raise ToolError("No reconozco el estado «%s»." % state)
            jobs.append(_state_job(cves[0]))
        if not jobs and area:
            jobs.append(_area_job(area))
        if not jobs:
            raise ToolError("Dime la carta (F14B24 o F14-6), el estado o la capa del área para recortar el uso del "
                            "suelo.")
        if len(jobs) > MAX_JOBS:
            raise ToolError("Son %d cartas; pídelas de %d en %d como máximo." % (len(jobs), MAX_JOBS, MAX_JOBS))
        root = _root()
        t0 = time.time()
        background._notify(1, "Busco en INEGI la serie más reciente de uso del suelo y vegetación…")
        try:
            edition = _in_thread(lambda: usv.latest())
        except (inegi.InegiError, usv.UsvError) as exc:
            edition = _offline_edition(root)
            if not edition:
                raise ToolError("No pude consultar INEGI: %s" % exc)
        src = usv.local_source(root, edition)
        fresh = False
        if not src:
            def prog(got, total):
                if got == -1:
                    background._notify(88, "Descomprimo el uso del suelo nacional (%.1f GB)…" % (total / 1e9))
                elif got == -2:
                    background._notify(94, "Hago el índice espacial (una sola vez)…")
                else:
                    background._notify(2 + 84.0 * (got / float(total) if total else 0),
                                       "Bajo el uso del suelo nacional de INEGI, una sola vez: %.0f de %.0f MB…" % (
                                           got / 1048576.0, (total or 0) / 1048576.0))
            try:
                src, _had = _in_thread(lambda: download_national(edition, root, prog, background.cancel_requested))
            except inegi.Cancelled:
                raise ToolError("Detenido. Lo que ya bajó se queda guardado: la próxima vez sigue donde se quedó.")
            except OSError as exc:
                raise ToolError("Se cortó la descarga del uso del suelo (%s). Lo bajado se queda: pídelo otra vez y "
                                "sigue donde se quedó." % exc)
            fresh = True
        made, errors = [], []
        for k, (name, bb, wkt, how) in enumerate(jobs):
            dst = usv.out_path(root, edition, name)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            background._notify(96 if fresh else 10 + 85.0 * k / len(jobs), "Recorto el uso del suelo: %s…" % name)
            tmp = dst[:-5] + "_tmp.gpkg"
            clip = None
            try:
                if wkt:
                    clip = _in_thread(lambda wkt=wkt, p=dst[:-5] + "_corte.gpkg": clip_file(wkt, p))
                if os.path.exists(tmp):
                    os.remove(tmp)
                code, out = _in_thread(lambda: run("ogr2ogr", ogr2ogr_args(src, tmp, bb, clip),
                                                   background.cancel_requested))
                if code != 0 or not os.path.isfile(tmp):
                    errors.append("%s: ogr2ogr falló (%s)" % (name, out.strip()[-300:]))
                    continue
                count = _in_thread(lambda: add_fields(tmp))
                if not count:
                    errors.append("%s: no hay polígonos de uso del suelo ahí (¿está fuera de México?)." % name)
                    os.remove(tmp)
                    continue
                _release(dst)
                os.replace(tmp, dst)
            except OSError as exc:
                errors.append("%s: %s" % (name, exc))
                continue
            finally:
                if clip and os.path.exists(clip):
                    try:
                        os.remove(clip)
                    except OSError:
                        pass
            with open(dst[:-5] + "_LEEME.txt", "w", encoding="utf-8") as fh:
                fh.write(usv.readme_text(edition, name, bb, how, src))
            made.append((name, dst, count))
        if not made:
            raise ToolError("No pude recortar el uso del suelo. " + " ".join(errors))
        ids = []
        if str(load).lower() not in ("false", "0", "no"):
            ids = _load(made, edition)
        lines = ["Uso del suelo y vegetación de INEGI, escala 1:250 000 (%s): %d recorte(s)." % (
            edition["slug"].replace("_", " "), len(made))]
        for name, path, count in made:
            top = sorted(count.items(), key=lambda kv: -kv[1])[:4]
            lines.append("- %s: %d polígonos. Lo que más hay: %s. Archivo: %s" % (
                name, sum(count.values()), ", ".join(g.lower() for g, _n in top), path))
        lines += ["- " + e for e in errors]
        if fresh:
            lines.append("La capa nacional quedó en %s: los próximos recortes ya no necesitan Internet." %
                         usv.national_folder(root, edition))
        lines.append("Colores por clase (campo GRUPO); el tipo detallado está en el campo USV.")
        if edition.get("page_url"):
            lines.append("Ficha en INEGI: %s" % edition["page_url"])
        return {"message": "\n".join(lines), "layers": ids, "files": [p for _n, p, _c in made],
                "seconds": round(time.time() - t0, 1)}

    @reg.tool("list_land_use_downloads",
              "Lista los recortes de uso del suelo y vegetación de INEGI ya hechos y si la capa nacional ya está "
              "descargada.", [], risk="read")
    def list_land_use_downloads():
        from ..core import settings, usv
        root = settings.download_dir()
        got = usv.downloaded(root) if root else []
        base = os.path.join(root or "", usv.FOLDER)
        national = [s for s in (os.listdir(base) if os.path.isdir(base) else [])
                    if usv.local_source(root, {"slug": s})]
        if not got and not national:
            return {"message": "Todavía no hay uso del suelo en tu carpeta de descargas. Pídeme, p. ej., «uso de "
                               "suelo de la carta F14B24» o «uso de suelo y vegetación de Colima».", "items": []}
        lines = ["Uso del suelo y vegetación (%s):" % base, ""]
        lines += ["- **%s** (%s) — %s" % (d["name"], d["serie"].replace("_", " "), d["path"]) for d in got]
        if national:
            lines.append("Capa nacional descargada: %s." % ", ".join(s.replace("_", " ") for s in national))
        return {"message": "\n".join(lines), "items": [d["name"] for d in got]}

    return reg
