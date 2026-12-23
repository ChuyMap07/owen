"""Recortes de COG públicos en UTM y enmascarados con el área pedida."""
import json
import urllib.parse
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from ..core import global_rasters as data
from ..core.text import normalize
from . import rkit
from .registry import Param, ToolError


def _state_layer(qtools, state):
    """Contorno del estado del Marco Geoestadístico (lo baja sin cargarlo si falta), como CONABIO."""
    from qgis.core import QgsCoordinateReferenceSystem, QgsVectorLayer
    from ..core import marco
    from .source_tools import ask_download_dir
    s = str(state).strip()
    cves = [s.zfill(2)] if s.isdigit() and marco.state(s) else [c for c in marco.states_in(s) if c != "00"]
    if not cves:
        raise ToolError("No reconozco el estado «%s»." % state)
    cve, root = cves[0], ask_download_dir()
    if not root:
        raise ToolError("Selecciona primero la carpeta de descargas.")
    have = {d["cve"]: d for d in marco.downloaded(root)}
    if cve not in have or not marco.layer_file(have[cve]["folder"], cve, "estados"):
        qtools.registry.get("download_marco_geo").func(states=[cve], levels=["estados"], load=False)
        have = {d["cve"]: d for d in marco.downloaded(root)}
    if cve not in have or not marco.layer_file(have[cve]["folder"], cve, "estados"):
        raise ToolError("No pude obtener el contorno de %s." % marco.state(cve)["short"])
    lyr = QgsVectorLayer(marco.layer_file(have[cve]["folder"], cve, "estados"), "tmp", "ogr")
    if not lyr.crs().authid():
        lyr.setCrs(QgsCoordinateReferenceSystem("EPSG:6372"))
    return lyr


def _region(qtools, area, codes, country, state=None):
    from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry,
                           QgsProject, QgsRectangle, QgsVectorLayer)
    if sum(map(bool, [area, codes, country, state])) != 1:
        raise ToolError("Elige una sola carta, estado, país o capa de polígonos.")
    wgs = QgsCoordinateReferenceSystem("EPSG:4326")
    if codes:
        from ..core import cem
        box = cem.chart_bbox(codes[0]) if len(codes) == 1 else None
        if not box:
            raise ToolError("Indica una sola carta INEGI de 1:50 000.")
        geom = QgsGeometry.fromRect(QgsRectangle(*box))
        crs = QgsCoordinateReferenceSystem("EPSG:6372")
    else:
        if country:
            db = os.path.join(QgsApplication.pkgDataPath(), "resources", "data", "world_map.gpkg")
            lyr = QgsVectorLayer(db + "|layername=countries", "País", "ogr")
            keys = [k for k in ("iso_a2", "iso_a3", "name", "name_es", "admin") if k in lyr.fields().names()]
            features = (f for f in lyr.getFeatures() if any(normalize(str(f[k])) == normalize(country) for k in keys))
        elif state:
            lyr = _state_layer(qtools, state)
            features = lyr.getFeatures()
        else:
            lyr = qtools.resolve_layer(area)
            if not isinstance(lyr, QgsVectorLayer):
                raise ToolError("Indica una capa de polígonos.")
            features = lyr.getSelectedFeatures() if lyr.selectedFeatureCount() else lyr.getFeatures()
        geom = QgsGeometry.unaryUnion([f.geometry() for f in features if f.hasGeometry()])
        crs = lyr.crs()
    kind = geom.type()
    if geom.isEmpty() or int(getattr(kind, "value", kind)) != 2:
        raise ToolError("No hay un límite poligonal válido. Usa una capa de área o el código ISO del país.")
    geom.transform(QgsCoordinateTransform(crs, wgs, QgsProject.instance()))
    b = geom.boundingBox()
    box = [b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum()]
    c = b.center()
    zone = min(60, int((c.x()+180)//6)+1)
    epsg = (32600 if c.y() >= 0 else 32700) + zone
    dst = QgsCoordinateReferenceSystem("EPSG:%s" % epsg)
    r = QgsCoordinateTransform(wgs, dst, QgsProject.instance()).transformBoundingBox(b)
    return box, epsg, geom.asJson(), r.width()*r.height()


def _remote(url):
    return "/vsicurl?empty_dir=yes&max_retry=1&timeout=45&url=" + urllib.parse.quote(url, safe="")


def _warp(key, bbox, epsg, polygon, path, start, end, max_cloud, hill):
    from osgeo import gdal
    label = data.SOURCES[key]
    pixel = 30 if key == "copernicus_dem" else 10
    if key == "sentinel2":
        cloud, scene_id, urls = data.scene(bbox, start, end, max_cloud)
        label += " · %s · %.2f %% de nubes en la escena" % (scene_id, cloud)
    else:
        urls = list(data.tiles(key, bbox))
    with TemporaryDirectory() as tmp:
        mask = Path(tmp) / "area.geojson"
        mask.write_text(json.dumps({"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {}, "geometry": json.loads(polygon)}]}), encoding="utf-8")
        inputs = [] if key == "sentinel2" else [_remote(u) for u in urls]
        if key == "sentinel2":
            # GDAL 3.4 no reconoce strict. Comprobamos que ninguna banda se haya omitido.
            for bands in urls:
                stack = gdal.BuildVRT("", [_remote(u) for u in bands], separate=True)
                if stack is None or stack.RasterCount != 4:
                    raise ToolError("No se pudieron leer las cuatro bandas de Sentinel.")
                inputs.append(stack)
        output = gdal.Warp(path, inputs, format="GTiff", dstSRS="EPSG:%d" % epsg, xRes=pixel, yRes=pixel,
                           cutlineDSName=str(mask), cropToCutline=True, dstNodata=-9999 if pixel == 30 else 0,
                           outputType=gdal.GDT_Float32 if pixel == 30 else gdal.GDT_Unknown,
                           resampleAlg="near" if key == "worldcover" else "bilinear",
                           creationOptions=["COMPRESS=DEFLATE", "TILED=YES"])
        if output is None:
            raise ToolError("Falló el recorte del mosaico.")
        if output.GetRasterBand(1).GetStatistics(False, True) is None:
            raise ToolError("No hay píxeles válidos en el área.")
        if key == "worldcover":
            import numpy as np
            values, counts = np.unique(output.GetRasterBand(1).ReadAsArray(), return_counts=True)
            label += " · " + ", ".join("%s %.2f ha" % (data.CLASSES[v][0], count/100)
                                     for v, count in zip(values, counts) if v in data.CLASSES)
        output = stack = inputs = None
    if key == "copernicus_dem":
        ds = gdal.DEMProcessing(hill, path, "hillshade", computeEdges=True)
        if ds is None:
            raise ToolError("No se pudo calcular el sombreado.")
        ds = None
        return label, [path, hill]
    return label, [path]


def _out(key, name):
    """Los recortes se quedan en la carpeta de descargas (como INEGI o CONABIO), no en una temporal:
    una capa en la carpeta temporal se rompe al reiniciar la computadora."""
    import re
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("Selecciona primero la carpeta de descargas.")
    folder = Path(root) / "Mundo_Raster" / {"copernicus_dem": "Copernicus_DEM", "sentinel2": "Sentinel-2",
                                            "worldcover": "WorldCover"}[key]
    folder.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^\w\-]+", "_", normalize(name)).strip("_") or "recorte"
    path, i = folder / (slug + ".tif"), 2
    while path.exists():
        path, i = folder / ("%s_%d.tif" % (slug, i)), i + 1
    return str(path)


def register(qtools):
    common = [Param("area", "string", "capa poligonal, se respeta la selección", required=False),
              Param("codes", "array", "una clave INEGI de 1:50 000", required=False),
              Param("country", "string", "ISO del país para zonas pequeñas", required=False),
              Param("state", "string", "estado de México por nombre o clave (contorno del Marco)", required=False),
              Param("load", "boolean", "añadir al proyecto", required=False, default=True)]
    dates = [Param("start", "string", "inicio AAAA-MM-DD"),
             Param("end", "string", "fin AAAA-MM-DD", required=False),
             Param("max_cloud", "number", "máximo de nubes en porcentaje", required=False, default=20)]

    def make_tool(key):
        @qtools.registry.tool("download_"+key, "Recorta %s en UTM por área o carta." % data.SOURCES[key],
                              common + (dates if key == "sentinel2" else []))
        def download(area=None, codes=None, country=None, load=True, start=None, end=None, max_cloud=20, state=None):
            from qgis.core import QgsProject, QgsRasterLayer
            from .source_tools import _in_thread
            from ..core.i18n import tr
            bbox, epsg, geom, size = _region(qtools, area, codes, country, state)
            pixel = 30 if key == "copernicus_dem" else 10
            if not 0 < size <= 40000000 * pixel**2 or bbox[1] < -80 or bbox[3] > 84:
                raise ToolError("El recorte excede 40 millones de celdas (unos %s km² con píxel de %d m) o el ámbito UTM. "
                                "Selecciona un área menor, por ejemplo una carta o un municipio." % (
                                    "{:,}".format(int(40 * pixel**2)), pixel))
            path = _out(key, data.SOURCES[key])
            hill = _out(key, "Sombreado Copernicus") if key == "copernicus_dem" else None
            try:
                label, paths = _in_thread(lambda: _warp(key, bbox, epsg, geom, path, start, end, max_cloud, hill))
            except (OSError, RuntimeError, ValueError, KeyError) as exc:
                raise ToolError("No pude obtener el recorte de %s. %s" % (data.SOURCES[key], str(exc)[:200]))
            layers = []
            for i, file in enumerate(paths if load else []):
                title = "Sombreado Copernicus" if i else data.SOURCES[key]
                if key == "sentinel2":
                    title = label.split(" · ")[1]
                lyr = QgsRasterLayer(file, title)
                if not lyr.isValid():
                    raise ToolError("No pude cargar el recorte.")
                if key == "sentinel2":
                    lyr.setCustomProperty("owen/bands", json.dumps(rkit.SENSOR_BANDS["rgbn"]))
                    lyr.setCustomProperty("owen/sensor", "Sentinel-2 L2A")
                if key == "worldcover":
                    rows = list(data.CLASSES.values())
                    rkit.paletted(lyr, list(data.CLASSES), [r[0] for r in rows], [r[1] for r in rows])
                QgsProject.instance().addMapLayer(lyr)
                qtools.mark_result(lyr)
                layers.append(lyr.name())
                qtools._push_undo(title, lambda lid=lyr.id(): QgsProject.instance().removeMapLayer(lid))
            return {"message": "%s · %s · EPSG:%d · %s" % (tr("Recorte en UTM"), label, epsg, path),
                    "layers": layers, "paths": paths}

    for key in data.SOURCES:
        make_tool(key)
