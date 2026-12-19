"""Fuente de datos: Continuo de Elevaciones Mexicano (CEM) de INEGI, recortado por carta, área o estado.

- download_cem: MDE de una o varias cartas 1:50 000 (por clave), de un polígono (sus entidades seleccionadas o todas)
  o de un estado. La primera vez baja el CEM nacional más reciente (~9 GB, se reanuda si se corta) a
  «INEGI_CEM/<versión>/nacional»; después cada recorte tarda segundos y no usa Internet.
- list_cem_downloads: recortes ya hechos y si el nacional está descargado.

El recorte lo hace gdalwarp en otro proceso (no congela QGIS) y queda en EPSG:6372 a la resolución del CEM.
"""

import os
import shutil
import subprocess  # nosec B404 - sólo gdalwarp de la instalación de QGIS
import sys
import time
import zipfile

from .registry import Param, ToolError

_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _root():
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("No descargué nada: falta elegir la carpeta de descargas.")
    return os.path.normpath(root)


def gdalwarp_exe():
    exe = shutil.which("gdalwarp")
    if exe:
        return exe
    for d in (os.path.dirname(sys.executable), os.path.join(sys.prefix, "bin"), sys.prefix):
        for name in ("gdalwarp.exe", "gdalwarp"):
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
    return None


def run_warp(args, cancelled=None, tmpdir=None):
    """gdalwarp en otro proceso. Devuelve (código, salida)."""
    exe = gdalwarp_exe()
    if not exe:
        raise ToolError("No encontré gdalwarp en la instalación de QGIS.")
    env = dict(os.environ)
    if tmpdir:
        env["CPL_TMPDIR"] = tmpdir          # el disco C: puede estar casi lleno
    proc = subprocess.Popen([exe] + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,  # nosec B603
                            env=env, creationflags=_FLAGS)
    while proc.poll() is None:
        if cancelled and cancelled():
            proc.kill()
            return -1, "cancelado"
        time.sleep(0.2)
    out = proc.stdout.read().decode("utf-8", "replace") if proc.stdout else ""
    return proc.returncode, out


def download_national(edition, root, progress=None, cancelled=None):
    """Baja el ZIP nacional (reanudable: el .part se queda si se corta) y descomprime el TIF y sus pirámides."""
    from ..core import cem, marco
    folder = cem.national_folder(root, edition)
    have = cem.local_source(root, edition)
    if have:
        return have, True
    os.makedirs(folder, exist_ok=True)
    part = os.path.join(root, cem.FOLDER, edition["slug"], "cem_nacional.zip.part")
    marco._fetch(edition["url"], part, progress, cancelled)
    try:
        zf = zipfile.ZipFile(part)
    except zipfile.BadZipFile:
        os.remove(part)
        raise ToolError("El ZIP del CEM llegó dañado; lo borré. Vuelve a pedirlo.")
    with zf:
        for info in zf.infolist():
            name = info.filename
            if info.is_dir() or "/" not in name or not name.lower().startswith("conjunto_de_datos/"):
                continue
            target = os.path.join(folder, os.path.basename(name))
            if progress:
                progress(-1, info.file_size)       # aviso: descomprimiendo
            with zf.open(info) as src, open(target + ".tmp", "wb") as dst:
                while True:
                    if cancelled and cancelled():
                        raise ToolError("Detenido mientras descomprimía el CEM.")
                    chunk = src.read(4 * 1048576)
                    if not chunk:
                        break
                    dst.write(chunk)
            os.replace(target + ".tmp", target)
    try:
        os.remove(part)                         # 9 GB: se borra el ZIP ya descomprimido
    except OSError:
        pass
    with open(os.path.join(folder, cem.README), "w", encoding="utf-8") as fh:
        fh.write("Continuo de Elevaciones Mexicano nacional — descargado por Owen\n\nProducto: %s\nEdición: %s\n"
                 "UPC: %s\nFicha en INEGI: %s\nLiga: %s\nDescargado: %s\n" % (
                     edition["title"], edition["edition"], edition["upc"], edition["page_url"], edition["url"],
                     time.strftime("%Y-%m-%d %H:%M")))
    return cem.local_source(root, edition), False


def register(qtools):
    reg = qtools.registry

    from . import global_raster_tools
    global_raster_tools.register(qtools)

    def _layer_bbox(layer):
        """Rectángulo en EPSG:6372 de las entidades seleccionadas (o todas) de una capa."""
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject, QgsRectangle
        lyr = qtools.resolve_layer(layer)
        if hasattr(lyr, "selectedFeatureCount") and lyr.selectedFeatureCount():
            ext = QgsRectangle()
            for f in lyr.selectedFeatures():
                if f.hasGeometry():
                    ext.combineExtentWith(f.geometry().boundingBox())
            what = "%d entidad(es) seleccionadas de «%s»" % (lyr.selectedFeatureCount(), lyr.name())
        else:
            ext = lyr.extent()
            what = "«%s»" % lyr.name()
        if ext.isEmpty():
            raise ToolError("La capa «%s» no tiene extensión." % lyr.name())
        xf = QgsCoordinateTransform(lyr.crs(), QgsCoordinateReferenceSystem("EPSG:6372"), QgsProject.instance())
        b = xf.transformBoundingBox(ext)
        return (b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum()), lyr.name(), what

    def _state_bbox(cve):
        """Rectángulo del estado según el Marco Geoestadístico (lo baja si hace falta)."""
        from qgis.core import QgsVectorLayer
        from ..core import marco
        root = _root()
        have = {d["cve"]: d for d in marco.downloaded(root)}
        if cve not in have:
            reg.get("download_marco_geo").func(states=[cve], levels=["estados"], load=False)
            have = {d["cve"]: d for d in marco.downloaded(root)}
        if cve not in have:
            raise ToolError("No pude obtener el contorno del estado %s." % cve)
        shp = marco.layer_file(have[cve]["folder"], cve, "estados")
        lyr = QgsVectorLayer(shp, "tmp", "ogr")
        if not lyr.isValid():
            raise ToolError("No pude abrir el contorno de %s." % marco.state(cve)["short"])
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject
        xf = QgsCoordinateTransform(lyr.crs(), QgsCoordinateReferenceSystem("EPSG:6372"), QgsProject.instance())
        b = xf.transformBoundingBox(lyr.extent())
        return (b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum())

    @reg.tool("download_cem",
              "Descarga el modelo digital de elevación (MDE) del Continuo de Elevaciones Mexicano de INEGI, versión "
              "más reciente (CEM 4.0, 15 m), recortado por carta 1:50 000 (clave como F14B24), por un polígono o "
              "capa (sus entidades seleccionadas o todas) o por estado. La primera vez baja el CEM nacional (~9 GB, "
              "una sola vez, se reanuda si se corta); después cada recorte tarda segundos. Deja un GeoTIFF en "
              "EPSG:6372 en «INEGI_CEM/<versión>/recortes» y lo carga al mapa con sombreado del relieve.",
              [Param("codes", "array", "claves de cartas 1:50 000, p. ej. [\"F14B24\"]", required=False),
               Param("area", "string", "capa o polígono del área (sus entidades seleccionadas o todas)",
                     required=False),
               Param("state", "string", "estado de México por nombre o clave", required=False),
               Param("load", "boolean", "cargarlo al mapa", required=False, default=True)],
              risk="read",
              aliases={"claves": "codes", "clave": "codes", "cartas": "codes", "carta": "codes", "code": "codes",
                       "charts": "codes", "poligono": "area", "polygon": "area", "layer": "area", "capa": "area",
                       "estado": "state", "entidad": "state", "states": "state", "cargar": "load"})
    def download_cem(codes=None, area=None, state=None, load=True):
        from ..core import cem, inegi, marco
        from . import background
        from .source_tools import _in_thread
        if isinstance(codes, str):
            codes = inegi.codes_in(codes) or [codes]
        codes = [c for c in (inegi.valid_code(c) for c in (codes or [])) if c]
        jobs = []                                       # (nombre, bbox 6372)
        for c in codes:
            bb = cem.chart_bbox(c)
            if not bb:
                raise ToolError("No encontré la carta %s en el índice 1:50 000 de INEGI." % c)
            jobs.append((c, cem.grow(bb)))
        if not jobs and state:
            cves = marco.states_in(state) if not str(state).strip().isdigit() else [str(state).strip().zfill(2)]
            if not cves or not marco.state(cves[0]):
                raise ToolError("No reconozco el estado «%s»." % state)
            jobs.append((marco.state(cves[0])["short"], cem.grow(_state_bbox(cves[0]))))
        if not jobs and area:
            bb, name, _what = _layer_bbox(area)
            jobs.append((name, cem.grow(bb)))
        if not jobs:
            raise ToolError("Dime la carta (p. ej. F14B24), el estado o la capa del área para recortar el CEM.")
        if len(jobs) > 30:
            raise ToolError("Son %d cartas; pídelas de 30 en 30 como máximo." % len(jobs))
        root = _root()
        t0 = time.time()
        background._notify(1, "Busco en INEGI la versión más reciente del Continuo de Elevaciones…")
        try:
            edition = _in_thread(lambda: cem.latest())
        except inegi.InegiError as exc:
            edition = _offline_edition(root)
            if not edition:
                raise ToolError("No pude consultar INEGI: %s" % exc)
        src = cem.local_source(root, edition)
        fresh = False
        if not src:
            def prog(got, total):
                if got < 0:
                    background._notify(92, "Descomprimo el CEM nacional (%.1f GB)…" % (total / 1e9))
                else:
                    background._notify(2 + 88.0 * (got / float(total) if total else 0),
                                       "Bajo el CEM nacional de INEGI, una sola vez: %.2f de %.2f GB…" % (
                                           got / 1e9, (total or 0) / 1e9))
            try:
                src, _had = _in_thread(lambda: download_national(edition, root, prog,
                                                                 background.cancel_requested))
            except inegi.Cancelled:
                raise ToolError("Detenido. Lo que ya bajó del CEM se queda guardado: la próxima vez sigue donde "
                                "se quedó.")
            except OSError as exc:
                raise ToolError("Se cortó la descarga del CEM (%s). Lo bajado se queda: pídelo otra vez y sigue "
                                "donde se quedó." % exc)
            fresh = True
        made, errors = [], []
        for k, (name, bb) in enumerate(jobs):
            dst = cem.out_path(root, edition, name)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            background._notify(95 if fresh else 10 + 85.0 * k / len(jobs), "Recorto el CEM: %s…" % name)
            args = cem.warp_args(src, dst, bb)
            if edition.get("resolution", "").startswith("15"):
                args = ["-tr", "15", "15", "-tap"] + args
            code, out = _in_thread(lambda args=args: run_warp(args, background.cancel_requested,
                                                              os.path.dirname(dst)))
            if code != 0 or not os.path.isfile(dst):
                errors.append("%s: gdalwarp falló (%s)" % (name, out.strip()[-300:]))
                continue
            with open(dst[:-4] + "_LEEME.txt", "w", encoding="utf-8") as fh:
                fh.write(cem.readme_text(edition, name, bb, "recorte del CEM nacional descargado", src))
            made.append((name, dst))
        if not made:
            raise ToolError("No pude recortar el CEM. " + " ".join(errors))
        ids = []
        if str(load).lower() not in ("false", "0", "no"):
            ids = _load(made)
        lines = ["Continuo de Elevaciones Mexicano (%s, %s): %d recorte(s)." % (
            edition["title"], edition.get("resolution") or "", len(made))]
        lines += ["- **%s** → %s" % (n, p) for n, p in made]
        lines += ["- ✗ " + e for e in errors]
        if fresh:
            lines.append("El CEM nacional quedó en %s: los próximos recortes ya no necesitan Internet." %
                         cem.national_folder(root, edition))
        lines.append("Ficha en INEGI: %s" % edition["page_url"])
        return {"message": "\n".join(lines), "layers": ids, "files": [p for _n, p in made],
                "seconds": round(time.time() - t0, 1)}

    def _offline_edition(root):
        """Sin Internet: la versión ya descargada más nueva (si hay)."""
        from ..core import cem
        base = os.path.join(root, cem.FOLDER)
        if not os.path.isdir(base):
            return None
        for slug in sorted(os.listdir(base), reverse=True):
            ed = {"slug": slug, "title": "Continuo de Elevaciones Mexicano (%s)" % slug.replace("CEM_", "")
                  .replace("_", "."), "edition": "", "upc": "", "page_url": "", "url": "", "resolution": ""}
            if cem.local_source(root, ed):
                return ed
        return None

    def _load(made):
        """Cada recorte como capa sola arriba, con sombreado + color hipsométrico (pseudocolor encima del relieve)."""
        from qgis.core import QgsProject, QgsRasterLayer
        proj = QgsProject.instance()
        tree = proj.layerTreeRoot()
        ids = []
        for pos, (name, path) in enumerate(made):
            label = "MDE CEM %s" % name
            old = [n for n in tree.findLayers() if n.layer() is not None and
                   os.path.normcase(n.layer().source()) == os.path.normcase(path)]
            if old:
                old[0].layer().reload()
                old[0].layer().triggerRepaint()
                ids.append(old[0].layerId())
                continue
            lyr = QgsRasterLayer(path, label)
            if not lyr.isValid():
                continue
            try:
                from qgis.core import QgsHillshadeRenderer
                r = QgsHillshadeRenderer(lyr.dataProvider(), 1, 315, 45)
                r.setMultiDirectional(True)
                lyr.setRenderer(r)
            except Exception:  # noqa: BLE001 - si falla se queda en gris
                pass
            proj.addMapLayer(lyr, False)
            tree.insertLayer(pos, lyr)
            lid = lyr.id()
            qtools._push_undo("capa '%s'" % label, lambda lid=lid: QgsProject.instance().removeMapLayer(lid))
            ids.append(lid)
        return ids

    @reg.tool("list_cem_downloads",
              "Lista los recortes del Continuo de Elevaciones Mexicano (MDE de INEGI) ya hechos y si el CEM "
              "nacional ya está descargado.", [], risk="read")
    def list_cem_downloads():
        from ..core import cem, settings
        root = settings.download_dir()
        got = cem.downloaded(root) if root else []
        base = os.path.join(root or "", cem.FOLDER)
        national = [s for s in (os.listdir(base) if os.path.isdir(base) else [])
                    if os.path.isdir(os.path.join(base, s, "nacional"))]
        if not got and not national:
            return {"message": "Todavía no hay nada del CEM en tu carpeta de descargas. Pídeme, p. ej., «descarga "
                               "el MDE de la carta F14B24».", "files": []}
        lines = []
        if national:
            lines.append("CEM nacional descargado: %s (los recortes no necesitan Internet)." % ", ".join(
                s.replace("CEM_", "CEM ").replace("_", ".") for s in national))
        if got:
            lines += ["Recortes del CEM:", ""] + ["- **%s** — %s" % (d["name"], d["path"]) for d in got]
        return {"message": "\n".join(lines), "files": [d["path"] for d in got]}

    return reg
