"""Zonas con interés minero: Sentinel-2 (arcillas y óxidos de hierro en varias fechas), fallas e intrusivos de la carta del SGM y puntos para
muestrear. Todo queda en `<descargas>/Prospeccion/<zona>` con un LEEME de imágenes, pesos y límites."""

import csv
import json
import os
import re
from datetime import datetime

from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsProject, QgsRasterLayer, QgsRectangle, QgsVectorLayer

from ..core import change
from ..core import prospecting as pros
from ..core.i18n import tr, translate_text
from ..core.text import normalize
from . import background, rkit
from .registry import RISK_EDIT, Param, ToolError

MAX_CELLS = 12000000
BANDS = ("blue", "green", "red", "nir", "swir", "swir2", "scl")
MIN_AREA_HA = 1.0
TOP_ZONES = 10                 # las que se recomienda visitar primero
MEASURES = ("arcillas", "oxidos", "contactos")   # lo que una zona puede llevar de 0 a 1, según con qué se haya calculado
MAX_ZONES = 40                 # más zonas ya no ordenan por dónde empezar


def _check():
    if background.cancel_requested():
        raise pros.ProspectError("Detuve la búsqueda.")


def _folder(name):
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("Selecciona primero la carpeta de descargas.")
    base = os.path.join(root, "Prospeccion", (re.sub(r"[^\w\-]+", "_", normalize(name)).strip("_") or "zona")[:70])
    path, i = base, 2
    while os.path.exists(path):
        path, i = "%s_%d" % (base, i), i + 1
    os.makedirs(path)
    return path


# --------------------------------------------------------------------------- geología (en el hilo principal: usa capas de QGIS)

def _read(layer, epsg, box, margin):
    """[(WKB en la proyección de la zona, entidad)] de lo que toca la zona más un margen."""
    crs = QgsCoordinateReferenceSystem("EPSG:%d" % epsg)
    there = QgsCoordinateTransform(layer.crs(), crs, QgsProject.instance())
    rect = QgsRectangle(*box).buffered(margin)
    out = []
    for f in layer.getFeatures():
        if not f.hasGeometry():
            continue
        g = QgsGeometry(f.geometry())
        try:
            if g.transform(there) != 0:
                continue
        except Exception:  # noqa: BLE001 - una geometría fuera del ámbito de la proyección no toca la zona
            continue
        if g.boundingBox().intersects(rect):
            out.append((bytes(g.asWkb()), f))
    return out


def _text(feature, *names):
    have = {normalize(f.name()): f.name() for f in feature.fields()}
    for n in names:
        if n in have and feature[have[n]] not in (None, ""):
            value = str(feature[have[n]])
            if value != "NULL":
                return value
    return ""


def _evidence(sources, epsg, box, margin=2500, is_fault=pros.FAULT.match):
    """Junta fallas, contornos de intrusivos, calizas y yacimientos conocidos de las capas que haya."""
    out = {"fallas": [], "intrusivos": [], "calizas": [], "conocidos": [], "unidades": 0}
    for kind, layer in sources:
        for wkb, f in _read(layer, epsg, box, 0 if kind == "conocidos" else margin):
            if kind == "fallas":
                name = normalize(_text(f, "tipo", "type"))
                if name and layer.fields().indexOf("inferida") >= 0 and not is_fault(name):
                    continue                             # en una carta del SGM también vienen pliegues y diques
                out["fallas"].append(wkb)
            elif kind == "unidades":
                out["unidades"] += 1
                desc = _text(f, "descripcion", "litologia", "roca", "nombre", "description", "lithology", "name")
                key = _text(f, "clave", "unidad", "code")
                if pros.is_intrusive(desc, key):
                    out["intrusivos"].append(wkb)
                elif pros.is_carbonate(desc, key):
                    out["calizas"].append(wkb)
            else:
                if layer.fields().indexOf("echado_txt") >= 0 and _text(f, "tipo") not in ("veta", "mineral"):
                    continue                             # datos estructurales del SGM: sólo vetas y cuerpos minerales
                g = QgsGeometry()
                g.fromWkb(wkb)
                p = g.centroid().asPoint()
                out["conocidos"].append((p.x(), p.y()))
    return out


# --------------------------------------------------------------------------- cálculo (en otro hilo)

def _burn(wkbs, grid, epsg, border=False, values=None):
    """Máscara de las geometrías sobre la rejilla (o sólo su contorno). Con `values`, cada geometría lleva su número y sólo ocupa las celdas cuyo
    centro cae dentro."""
    from osgeo import gdal, ogr, osr
    box, width, height = grid
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(epsg)
    ds = gdal.GetDriverByName("MEM").Create("", width, height, 1, gdal.GDT_Byte if values is None else gdal.GDT_Int32)
    ds.SetGeoTransform((box[0], (box[2] - box[0]) / width, 0, box[3], 0, -(box[3] - box[1]) / height))
    ds.SetProjection(sr.ExportToWkt())
    mem = ogr.GetDriverByName("Memory").CreateDataSource("g")
    lyr = mem.CreateLayer("g", sr, ogr.wkbUnknown)
    lyr.CreateField(ogr.FieldDefn("n", ogr.OFTInteger))
    for i, wkb in enumerate(wkbs):
        g = ogr.CreateGeometryFromWkb(wkb)
        if g is None:
            continue
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetField(0, 1 if values is None else int(values[i]))
        f.SetGeometry(g.Boundary() if border else g)
        lyr.CreateFeature(f)
    gdal.RasterizeLayer(ds, [1], lyr, options=["ATTRIBUTE=n"] + (["ALL_TOUCHED=TRUE"] if values is None else []))
    return ds


def _distance(wkbs, grid, epsg, border=False):
    """Distancia en metros a la geometría más cercana. Se calcula con un margen para que cuente lo que está justo fuera de la zona."""
    import numpy as np
    from osgeo import gdal
    if not wkbs:
        return None
    box, width, height = grid
    cell = (box[2] - box[0]) / width
    pad = int(2000 / cell) + 1
    wide = ((box[0] - pad * cell, box[1] - pad * cell, box[2] + pad * cell, box[3] + pad * cell), width + 2 * pad, height + 2 * pad)
    src = _burn(wkbs, wide, epsg, border)
    if not src.ReadAsArray().any():
        return None
    out = gdal.GetDriverByName("MEM").Create("", wide[1], wide[2], 1, gdal.GDT_Float32)
    out.SetGeoTransform(src.GetGeoTransform())
    gdal.ComputeProximity(src.GetRasterBand(1), out.GetRasterBand(1), ["VALUES=1", "DISTUNITS=GEO"])
    return np.asarray(out.ReadAsArray()[pad:pad + height, pad:pad + width], "float32")


def _covered(bbox, grid, epsg, mask):
    """Cultivos, zonas construidas y agua de ESA WorldCover 2021: ahí el color del suelo no habla de la roca. None si no se pudo leer."""
    from osgeo import gdal
    from ..core import global_rasters
    from .change_tools import _remote
    import numpy as np
    box, width, height = grid
    try:
        paths = [_remote(u) for u in global_rasters.tiles("worldcover", bbox)]
        paths = [p for p in paths if _opens(p)]
        if not paths:
            return None
        ds = gdal.Warp("", paths, format="MEM", dstSRS="EPSG:%d" % epsg, outputBounds=box, width=width, height=height, resampleAlg="mode",
                       srcNodata=0, dstNodata=0, cutlineDSName=mask)
        return np.isin(ds.ReadAsArray(), (40, 50, 80))
    except (RuntimeError, AttributeError, ValueError):
        return None


def _plain(bbox, grid, epsg):
    """Celdas casi planas (menos de 3° con el Copernicus DEM): rellenos y suelos de valle que tapan la roca. None si no se pudo leer."""
    import numpy as np
    from osgeo import gdal
    from ..core import global_rasters
    from .change_tools import _remote
    box, width, height = grid
    try:
        paths = [p for p in (_remote(u) for u in global_rasters.tiles("copernicus_dem", bbox)) if _opens(p)]
        if not paths:
            return None
        dem = gdal.Warp("", paths, format="MEM", dstSRS="EPSG:%d" % epsg, outputBounds=box, width=width, height=height, resampleAlg="bilinear",
                        dstNodata=-9999, outputType=gdal.GDT_Float32).ReadAsArray()
    except (RuntimeError, AttributeError, ValueError):
        return None
    cell = (box[2] - box[0]) / width
    ok = dem > -1000
    dem = change.smooth(change.smooth(dem, ok), ok)
    dy, dx = np.gradient(dem, cell)
    return ok & (np.hypot(dx, dy) < np.tan(np.radians(pros.FLAT)))


def _opens(path):
    from osgeo import gdal
    try:
        return gdal.Open(path) is not None
    except RuntimeError:
        return False


def _images(bbox, epsg, box, mask, step):
    """Hasta tres pasadas de temporada seca en las que la zona de verdad se ve."""
    from .change_tools import _clear
    good, looked = [], 0
    for start, end in pros.windows():
        step(tr("Busco imágenes de Sentinel-2 de %s…") % ("%s – %s" % (start.strftime("%Y-%m"), end.strftime("%Y-%m"))))
        _check()
        days = pros.spaced(change.passes(change.scenes(bbox, start, end, 30), bbox))
        for p in days:
            _check()
            looked += 1
            step(tr("Reviso las nubes del %s…") % p["day"])
            seen = _clear(p["scenes"], epsg, box, mask)
            if seen >= 0.85:
                good.append(dict(p, clear=seen))
            if len(good) == 3:
                return good
    if not good:
        raise pros.ProspectError("No encontré imágenes despejadas que cubran toda la zona en un mismo día (revisé %d). Prueba con una zona más chica, "
                                 "como una carta 1:50 000." % looked)
    return good


def _bands(p, grid, epsg, mask, step, frac):
    import numpy as np
    from .change_tools import _warp
    scenes = [dict(s, urls=dict(s["urls"], swir2=pros.swir2(s["urls"]))) for s in p["scenes"]]
    d = {}
    for j, key in enumerate(BANDS):
        _check()
        step(tr("Leo la imagen del %s…") % p["day"], frac + j / 30.0)
        for offset in sorted({s["offset"] for s in scenes}):
            a = _warp([s for s in scenes if s["offset"] == offset], key, grid, epsg, mask, near=key == "scl").ReadAsArray()
            if offset and key != "scl":
                a = np.where(a > 0, np.maximum(a.astype("int32") - offset, 1), 0)
            d[key] = a if key not in d else np.where(d[key] > 0, d[key], a)
    return d


def _search(zone, geology, points, folder, step):
    """Todo el trabajo pesado. Devuelve lo que hace falta para armar las capas y el mensaje."""
    import numpy as np
    from osgeo import gdal
    from .change_tools import _inside_mask, _tif
    _name, bbox, epsg, geojson, _size = zone
    mask = os.path.join(folder, "zona.geojson")
    with open(mask, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": json.loads(geojson)}]}, fh)
    grid = _grid(bbox, epsg)
    box, width, height = grid
    cell = (box[2] - box[0]) / width
    passes = _images(bbox, epsg, box, mask, step)
    inside = _inside_mask(grid, epsg, mask)
    step(tr("Quito cultivos, zonas construidas, agua y valles planos…"), 0.2)
    cover = _covered(bbox, grid, epsg, mask)
    flat = _plain(bbox, grid, epsg)
    clays, irons, strong, valid, picture = [], [], [], [], None
    for i, p in enumerate(passes):
        d = _bands(p, grid, epsg, mask, step, 0.25 + 0.2 * i)
        ok, _cloud = change.usable(d["scl"])
        ok = ok & (d["scl"] != 2) & inside               # 2 = sombras del terreno: casi sin luz, el cociente es ruido
        if cover is not None:
            ok &= ~cover
        if flat is not None:
            ok &= ~flat
        ok, ndvi = pros.bare(d, ok)
        if ok[inside].mean() < pros.MIN_BARE:
            continue
        clay = pros.rank(change.smooth(pros.signal(d["swir"], d["swir2"], ndvi, ok), ok), ok)
        iron = pros.rank(change.smooth(pros.signal(d["red"], d["blue"], ndvi, ok), ok), ok)
        clays.append(np.where(ok, clay, np.nan))
        irons.append(np.where(ok, iron, np.nan))
        strong.append(ok & (pros.rank(0.6 * clay + 0.4 * iron, ok) >= 0.8))
        valid.append(ok)
        if picture is None:
            picture = (p["day"], [np.clip(d[k], 0, 65535).astype("uint16") for k in ("swir2", "swir", "blue", "red", "green")])
        passes[i] = dict(p, used=True)
        del d
    if not clays:
        raise pros.ProspectError("En esta zona casi no se ve la roca: la cubren plantas, cultivos o construcciones. Desde el satélite no hay nada que "
                                 "interpretar. Prueba en una zona más seca o usa la geología de la carta.")
    n = len(clays)
    need = min(2, n)
    ok = np.sum(valid, axis=0) >= need
    if ok[inside].mean() < pros.MIN_BARE:
        raise pros.ProspectError("En esta zona casi no se ve la roca: la cubren plantas, cultivos o construcciones. Desde el satélite no hay nada que "
                                 "interpretar. Prueba en una zona más seca o usa la geología de la carta.")
    step(tr("Junto las señales con la geología…"), 0.88)

    def middle(stack):
        out = np.zeros(ok.shape, "float32")
        out[ok] = np.nanmedian(np.array([a[ok] for a in stack]), axis=0)
        return pros.rank(out, ok)
    clay, iron = middle(clays), middle(irons)
    faults = _distance(geology["fallas"], grid, epsg)
    bodies = _distance(geology["intrusivos"], grid, epsg, border=True)
    lime = _burn(geology["calizas"], grid, epsg).ReadAsArray().astype(bool) if geology["calizas"] else None
    parts = {"arcillas": clay, "oxidos": iron, "fallas": None if faults is None else pros.near(faults, pros.REACH["fallas"]),
             "intrusivos": None if bodies is None else pros.near(bodies, pros.REACH["intrusivos"])}
    points_map, weights = pros.score(parts, ok)
    alteration = pros.rank(0.6 * clay + 0.4 * iron, ok)
    cls = pros.levels(points_map, alteration, np.sum(strong, axis=0) >= need, ok)
    paths = {"favorabilidad": os.path.join(folder, "favorabilidad.tif"), "evidencias": os.path.join(folder, "evidencias.tif"),
             "imagen": os.path.join(folder, "sentinel2_%s_geologia.tif" % picture[0]), "zonas": os.path.join(folder, "zonas_y_puntos.gpkg")}
    _tif(paths["favorabilidad"], [np.where(ok, np.maximum(points_map * 100, 0.1), -1).astype("float32")], grid, epsg, gdal.GDT_Float32, nodata=-1,
         names=["Favorabilidad 0-100"])
    kept = [k for k in parts if parts[k] is not None]
    _tif(paths["evidencias"], [np.where(ok, parts[k] * 100, -1).astype("float32") for k in kept], grid, epsg, gdal.GDT_Float32, nodata=-1, names=kept)
    _tif(paths["imagen"], picture[1], grid, epsg, gdal.GDT_UInt16, names=["B12", "B11", "B02", "B04", "B03"])
    known = []
    for x, y in geology["conocidos"]:
        known.append((int((box[3] - y) // cell), int((x - box[0]) // cell)))
    checked = pros.check_known(points_map, ok, known)
    zones, chosen, left = _zones(paths["zonas"], cls, points_map, {"arcillas": clay, "oxidos": iron, "falla_m": faults, "intrusivo_m": bodies, "caliza": lime},
                                  grid, epsg, points)
    return {"paths": paths, "zones": zones, "points": chosen, "left": left, "weights": weights, "days": [p for p in passes if p.get("used")],
            "bare": float(ok[inside].mean()), "cell": cell, "epsg": epsg, "known": checked, "cover": cover is not None, "relief": flat is not None, "image": picture[0],
            "known_seen": len(known)}


def _grid(bbox, epsg, cell=20):                            # 20 m: la resolución real de B11 y B12
    import numpy as np
    from osgeo import osr
    src, dst = osr.SpatialReference(), osr.SpatialReference()
    src.ImportFromEPSG(4326)
    dst.ImportFromEPSG(epsg)
    for s in (src, dst):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    x0, y0, x1, y1 = osr.CoordinateTransformation(src, dst).TransformBounds(*bbox, 21)
    if (x1 - x0) * (y1 - y0) / cell ** 2 > MAX_CELLS:
        raise pros.ProspectError("La zona es demasiado grande. Prueba con un municipio, una carta o una parte.")
    box = tuple(float(v) for v in (np.floor(x0 / cell) * cell, np.floor(y0 / cell) * cell, np.ceil(x1 / cell) * cell, np.ceil(y1 / cell) * cell))
    return box, max(1, int(round((box[2] - box[0]) / cell))), max(1, int(round((box[3] - box[1]) / cell)))


def _zones(path, cls, points_map, parts, grid, epsg, count, least=MIN_AREA_HA, gap=200.0):
    """Zonas (polígonos con su porqué) y puntos de muestreo en un GeoPackage. Devuelve ([zonas], [puntos], cuántas zonas más se dejaron fuera)."""
    import numpy as np
    from osgeo import gdal, ogr, osr
    box, width, height = grid
    cell = (box[2] - box[0]) / width
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(epsg)
    gt = (box[0], cell, 0, box[3], 0, -cell)

    def raster(kind, array=None):
        ds = gdal.GetDriverByName("MEM").Create("", width, height, 1, kind)
        ds.SetGeoTransform(gt)
        ds.SetProjection(sr.ExportToWkt())
        if array is not None:
            ds.GetRasterBand(1).WriteArray(array)
        return ds
    # una zona = celdas de nivel medio o alto que se tocan; su nivel es alto si tiene dentro un núcleo alto de media hectárea o más
    body = raster(gdal.GDT_Byte, (cls > 0).astype("uint8"))
    mem = ogr.GetDriverByName("Memory").CreateDataSource("m")
    lyr = mem.CreateLayer("m", sr, ogr.wkbPolygon)
    gdal.Polygonize(body.GetRasterBand(1), body.GetRasterBand(1), lyr, -1, ["8CONNECTED=8"])
    every = [f.GetGeometryRef().Clone() for f in lyr]
    keep = [g for g in every if g.GetArea() >= least * 1e4 * 0.999]
    burn = ogr.GetDriverByName("Memory").CreateDataSource("b")
    bl = burn.CreateLayer("b", sr, ogr.wkbPolygon)
    bl.CreateField(ogr.FieldDefn("n", ogr.OFTInteger))
    for i, g in enumerate(keep, 1):
        f = ogr.Feature(bl.GetLayerDefn())
        f.SetField(0, i)
        f.SetGeometry(g)
        bl.CreateFeature(f)
    ids = raster(gdal.GDT_Int32)
    gdal.RasterizeLayer(ids, [1], bl, options=["ATTRIBUTE=n"])
    ids = np.where(cls > 0, ids.ReadAsArray(), 0)
    rows, cols = np.nonzero(ids)
    order = np.argsort(ids[rows, cols], kind="stable")
    rows, cols = rows[order], cols[order]
    numbers = ids[rows, cols]
    starts = np.searchsorted(numbers, np.arange(1, len(keep) + 2))
    zones = []
    for i, g in enumerate(keep, 1):
        r, c = rows[starts[i - 1]:starts[i]], cols[starts[i - 1]:starts[i]]
        if not len(r):
            continue
        v = points_map[r, c]
        core = int((cls[r, c] == 3).sum())
        z = {"cells": (r, c, v), "geom": g, "area_ha": g.GetArea() / 1e4, "nivel": 3 if core * cell * cell >= 5000 else 2, "alta_ha": core * cell * cell / 1e4,
             "puntaje": float(np.sort(v)[-max(1, len(v) // 10):].mean()) * 100}
        for k in MEASURES:
            z[k] = None if parts.get(k) is None else float(np.median(parts[k][r, c]))
        for k in ("falla_m", "intrusivo_m", "alteracion_m"):
            z[k] = None if parts.get(k) is None else float(parts[k][r, c].min())
        z["caliza"] = bool(parts.get("caliza") is not None and parts["caliza"][r, c].mean() > 0.5)
        zones.append(z)
    # primero las altas; dentro de cada nivel, por puntaje y por el tamaño de su núcleo
    zones.sort(key=lambda z: (-z["nivel"], -(z["puntaje"] + 3 * np.log10(1 + z["alta_ha"]))))
    left, zones = len(zones) - MAX_ZONES, zones[:MAX_ZONES]
    cells = []
    for i, z in enumerate(zones, 1):
        z["prioridad"] = i
        z["nivel"] = 3 if z["nivel"] == 3 and i <= TOP_ZONES else 2
        r, c, v = z.pop("cells")
        best = np.argsort(-v)[:400]
        cells += [(i, float(v[k]), box[0] + (c[k] + 0.5) * cell, box[3] - (r[k] + 0.5) * cell) for k in best]
    chosen = pros.choose(cells, count, gap)
    wgs = osr.SpatialReference()
    wgs.ImportFromEPSG(4326)
    wgs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    sr.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    to_wgs = osr.CoordinateTransformation(sr, wgs)
    out = ogr.GetDriverByName("GPKG").CreateDataSource(path)
    zl = out.CreateLayer("zonas", sr, ogr.wkbMultiPolygon)
    for name, kind in (("prioridad", ogr.OFTInteger), ("nivel", ogr.OFTString), ("puntaje", ogr.OFTReal), ("area_ha", ogr.OFTReal),
                       *((k, ogr.OFTReal) for k in MEASURES if parts.get(k) is not None), ("falla_m", ogr.OFTReal), ("intrusivo_m", ogr.OFTReal),
                       *([("alteracion_m", ogr.OFTReal)] if parts.get("alteracion_m") is not None else []), ("por_que", ogr.OFTString), ("revision", ogr.OFTString),
                       ("nota", ogr.OFTString)):
        zl.CreateField(ogr.FieldDefn(name, kind))
    pl = out.CreateLayer("puntos_muestreo", sr, ogr.wkbPoint)
    for name, kind in (("punto", ogr.OFTInteger), ("zona", ogr.OFTInteger), ("nivel", ogr.OFTString), ("puntaje", ogr.OFTReal), ("x", ogr.OFTReal),
                       ("y", ogr.OFTReal), ("latitud", ogr.OFTReal), ("longitud", ogr.OFTReal), ("por_que", ogr.OFTString), ("visitado", ogr.OFTString),
                       ("muestra", ogr.OFTString), ("nota", ogr.OFTString)):
        pl.CreateField(ogr.FieldDefn(name, kind))
    out.StartTransaction()

    def put(layer, geom, values):
        f = ogr.Feature(layer.GetLayerDefn())
        f.SetGeometry(geom)
        for k, v in values.items():
            if v is not None:
                f.SetField(k, v)
        layer.CreateFeature(f)
    for z in zones:
        z["por_que"] = "; ".join(translate_text(s) for s in pros.reasons(z))
        put(zl, ogr.ForceToMultiPolygon(z.pop("geom")), {
            "prioridad": z["prioridad"], "nivel": tr(pros.LEVELS[z["nivel"]][0]), "puntaje": round(z["puntaje"], 1), "area_ha": round(z["area_ha"], 2),
            **{k: round(z[k] * 100, 1) for k in MEASURES if z[k] is not None},
            "falla_m": None if z["falla_m"] is None else round(z["falla_m"], 0), "intrusivo_m": None if z["intrusivo_m"] is None else round(z["intrusivo_m"], 0),
            **({} if z["alteracion_m"] is None else {"alteracion_m": round(z["alteracion_m"], 0)}),
            "por_que": z["por_que"], "revision": tr("Por revisar")})
    points = []
    for i, (n, v, x, y) in enumerate(chosen, 1):
        lon, lat = to_wgs.TransformPoint(x, y)[:2]
        z = zones[n - 1]
        row = {"punto": i, "zona": n, "nivel": tr(pros.LEVELS[z["nivel"]][0]), "puntaje": round(v * 100, 1), "x": round(x, 1), "y": round(y, 1),
               "latitud": round(lat, 6), "longitud": round(lon, 6), "por_que": z["por_que"], "visitado": tr("No")}
        g = ogr.Geometry(ogr.wkbPoint)
        g.AddPoint_2D(x, y)
        put(pl, g, row)
        points.append(row)
    out.CommitTransaction()
    out = None
    return zones, points, max(0, left)


def register(qtools):
    reg = qtools.registry

    def sgm_sources(zone_box, epsg, codes, only_50k=False):
        """Capas de las cartas del SGM ya vectorizadas que tocan la zona; con una clave que falta, se baja la carta. `only_50k` deja fuera las
        1:250 000, que son mucho más burdas."""
        from ..core import inegi, sgm
        from .source_tools import ask_download_dir
        root, notes, out, used = ask_download_dir(), [], [], []
        if codes:
            have = {sgm.norm_code(d["clave"]) for d in sgm.downloaded(root) if d["vector"]}
            row = sgm.lookup(codes[0])
            if row and sgm.norm_code(row["clave"]) not in have:
                try:
                    background._notify(2, tr("Bajo la carta geológica %s…") % row["clave"])
                    reg.get("download_sgm_charts").func(codes=[row["clave"]], reports=True)
                except Exception as exc:  # noqa: BLE001 - sin la carta se sigue sólo con el satélite, y se dice
                    notes.append("No pude bajar la carta geológica %s, así que faltan sus fallas y rocas: %s" % (row["clave"], " ".join(str(exc).split())[:140]))
        for d in sgm.downloaded(root):
            if not d["vector"] or (only_50k and not inegi.codes_in(str(d["clave"]).replace("-", ""))):
                continue
            touched = False
            for name, kind in (("estructuras", "fallas"), ("unidades", "unidades"), ("datos_estructurales", "conocidos")):
                lyr = QgsVectorLayer("%s|layername=%s" % (d["vector"], name), name, "ogr")
                if not lyr.isValid() or not lyr.featureCount():
                    continue
                there = QgsCoordinateTransform(lyr.crs(), QgsCoordinateReferenceSystem("EPSG:%d" % epsg), QgsProject.instance())
                try:
                    if not there.transformBoundingBox(lyr.extent()).intersects(QgsRectangle(*zone_box)):
                        continue
                except Exception:  # noqa: BLE001 - carta de otra región, fuera de esta proyección
                    continue
                out.append((kind, lyr))
                touched = True
            if touched:
                used.append(d["clave"])
        return out, used, notes

    def vector(ref, kinds, what):
        lyr = qtools.resolve_layer(ref, vector=True)
        from qgis.core import QgsWkbTypes
        if QgsWkbTypes.displayString(QgsWkbTypes.singleType(QgsWkbTypes.flatType(lyr.wkbType()))) not in kinds:
            raise ToolError("«%s» no sirve como %s: debe ser una capa de %s." % (lyr.name(), what, {"LineString": "líneas", "Polygon": "polígonos", "Point": "puntos"}[kinds[0]]))
        return lyr

    def add(layers, name="mineral_targets"):
        ids = []
        for lyr in reversed(layers):
            if not lyr.isValid():
                raise ToolError("No pude cargar %s." % lyr.name())
            QgsProject.instance().addMapLayer(lyr)
            ids.append(lyr.id())
        qtools.mark_result(layers[0])
        qtools._push_undo(name, lambda: [QgsProject.instance().removeMapLayer(i) for i in ids])
        return [lyr.name() for lyr in layers]

    def style_zones(path, name):
        from qgis.core import QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsRendererCategory
        lyr = QgsVectorLayer(path + "|layername=zonas", name, "ogr")
        cats = [QgsRendererCategory(tr(t), QgsFillSymbol.createSimple({"color": color, "outline_color": "#1a1a1a", "outline_width": "0.3"}), tr("Prioridad %s") % tr(t).lower())
                for t, color in (pros.LEVELS[3], pros.LEVELS[2])]
        lyr.setRenderer(QgsCategorizedSymbolRenderer("nivel", cats))
        lyr.setOpacity(0.75)
        choices(lyr, "revision", ("Por revisar", "Interesante", "Descartada"))
        return lyr

    def style_points(path, name):
        from qgis.core import QgsMarkerSymbol, QgsPalLayerSettings, QgsSingleSymbolRenderer, QgsTextBufferSettings, QgsTextFormat, QgsVectorLayerSimpleLabeling
        from qgis.PyQt.QtGui import QColor
        lyr = QgsVectorLayer(path + "|layername=puntos_muestreo", name, "ogr")
        lyr.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({"name": "diamond", "color": "#ffd23f", "outline_color": "#1a1a1a", "outline_width": "0.4",
                                                                              "size": "3.6"})))
        s, f, b = QgsPalLayerSettings(), QgsTextFormat(), QgsTextBufferSettings()
        s.fieldName = "punto"
        b.setEnabled(True)
        b.setSize(0.8)
        b.setColor(QColor("#ffffff"))
        f.setBuffer(b)
        f.setSize(9)
        s.setFormat(f)
        lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))
        lyr.setLabelsEnabled(True)
        choices(lyr, "visitado", ("No", "Sí"))
        return lyr

    def choices(lyr, field, values):
        from .change_tools import _value_map
        _value_map(lyr, field, [tr(v) for v in values])

    def geology_picture(path, name):
        from qgis.core import QgsContrastEnhancement, QgsMultiBandColorRenderer
        from osgeo import gdal
        import numpy as np
        lyr = QgsRasterLayer(path, name)
        r = QgsMultiBandColorRenderer(lyr.dataProvider(), 1, 2, 3)
        ds = gdal.Open(path)
        for band, setter in ((1, r.setRedContrastEnhancement), (2, r.setGreenContrastEnhancement), (3, r.setBlueContrastEnhancement)):
            a = ds.GetRasterBand(band).ReadAsArray(buf_xsize=min(ds.RasterXSize, 500), buf_ysize=min(ds.RasterYSize, 500))
            a = a[a > 0]
            low, high = (np.percentile(a, (2, 98)) if a.size else (0, 4000))
            e = QgsContrastEnhancement(lyr.dataProvider().dataType(band))
            e.setMinimumValue(float(low))
            e.setMaximumValue(float(max(high, low + 1)))
            kind = getattr(QgsContrastEnhancement, "ContrastEnhancementAlgorithm", QgsContrastEnhancement)
            e.setContrastEnhancementAlgorithm(kind.StretchToMinimumMaximum)
            setter(e)
        lyr.setRenderer(r)
        lyr.setCustomProperty("owen/bands", json.dumps({"swir2": 1, "swir1": 2, "blue": 3, "red": 4, "green": 5}))
        lyr.setCustomProperty("owen/sensor", "Sentinel-2 L2A")
        return lyr

    @reg.tool("mineral_targets",
              "Prospección minera: busca en una zona los lugares con más interés para explorar. Baja sola varias imágenes Sentinel-2 de temporada seca "
              "(sin cuenta), mide señales de arcillas y óxidos de hierro (alteración de la roca), les suma las fallas y los intrusivos de la carta "
              "geológica del SGM (con una clave la baja si falta) y entrega un mapa de favorabilidad, zonas ordenadas por prioridad con su porqué y "
              "puntos para muestrear. No confirma que haya mineral.",
              [Param("area", "string", "capa de polígonos (respeta la selección), «vista» o un lugar", required=False),
               Param("codes", "array", "una clave de carta 1:50 000, p. ej. [\"G14-C67\"]", required=False),
               Param("points", "integer", "cuántos puntos de muestreo proponer", required=False, default=15),
               Param("faults", "string", "capa de líneas propia con fallas o fracturas", required=False),
               Param("geology", "string", "capa de polígonos propia con las rocas", required=False),
               Param("known", "string", "capa con minas o yacimientos conocidos, para comprobar el resultado", required=False)],
              risk=RISK_EDIT, aliases={"zona": "area", "zone": "area", "layer": "area", "puntos": "points", "fallas": "faults", "geologia": "geology",
                                       "conocidos": "known", "minas": "known", "yacimientos": "known", "clave": "codes", "carta": "codes"})
    def mineral_targets(area=None, codes=None, points=15, faults=None, geology=None, known=None):
        from .change_tools import _zone
        from .source_tools import _in_thread
        points = int(points or 15)
        if not 1 <= points <= 200:
            raise ToolError("Pide entre 1 y 200 puntos de muestreo.")
        if isinstance(codes, str):
            codes = [codes]
        codes = [str(c).upper().replace("-", "").replace(" ", "") for c in codes or []] or None
        own = [("fallas", vector(faults, ("LineString",), "fallas"))] if faults else []
        own += [("unidades", vector(geology, ("Polygon",), "geología"))] if geology else []
        own += [("conocidos", vector(known, ("Point", "Polygon"), "yacimientos conocidos"))] if known else []
        zone = _zone(qtools, area, codes, None)
        try:
            box = _grid(zone[1], zone[2])[0]
        except pros.ProspectError as exc:
            raise ToolError(str(exc))
        charts, used, notes = sgm_sources(box, zone[2], codes)
        mine = {k for k, _l in own}
        found = _evidence(own + [(k, lyr) for k, lyr in charts if k not in mine], zone[2], box)
        folder = _folder(zone[0])
        now = {"text": "", "pct": 3.0}

        def step(text, frac=None):                       # lo llama el otro hilo: sólo anota; el aviso sale del hilo de QGIS
            now.update(text=text, pct=now["pct"] if frac is None else 100.0 * frac)

        def tick(last=[None]):
            if now["text"] != last[0]:
                last[0] = now["text"]
                background._notify(now["pct"], now["text"])
        try:
            r = _in_thread(lambda: _search(zone, found, points, folder, step), tick=tick)
        except (pros.ProspectError, change.ChangeError, RuntimeError, OSError, ValueError) as exc:
            import shutil
            shutil.rmtree(folder, ignore_errors=True)      # carpeta recién creada por esta misma llamada
            if isinstance(exc, (pros.ProspectError, change.ChangeError)):
                raise ToolError(str(exc))
            raise ToolError("No pude leer las imágenes de Sentinel-2. Revisa tu conexión y vuelve a intentarlo. %s" % str(exc)[:160])
        fav = QgsRasterLayer(r["paths"]["favorabilidad"], tr("Favorabilidad minera %s") % zone[0])
        rkit.ramp(fav, [(20, "#f7f7f7", "20"), (45, "#fee8c8", "45"), (60, "#fdbb84", "60"), (75, "#e34a33", "75"), (90, "#7f0000", tr("90 o más"))])
        picture = geology_picture(r["paths"]["imagen"], tr("Imagen geológica %s") % r["image"])
        layers = [fav, picture]
        if r["zones"]:
            layers = [style_points(r["paths"]["zonas"], tr("Puntos de muestreo %s") % zone[0]),
                      style_zones(r["paths"]["zonas"], tr("Zonas prioritarias %s") % zone[0])] + layers
        names = add(layers)
        high = [z for z in r["zones"] if z["nivel"] == 3]
        days = ", ".join(p["day"] for p in r["days"])
        lines = []
        if r["zones"]:
            if len(r["zones"]) == 1:
                lines.append("Encontré una zona para revisar en «%s»." % zone[0])
            else:
                lines.append("Encontré %d zonas para revisar en «%s»: %d de prioridad alta y %d media." % (len(r["zones"]), zone[0], len(high), len(r["zones"]) - len(high)))
            for z in r["zones"][:5]:
                lines.append(tr("- Zona %d (%s): %s.") % (z["prioridad"], rkit.fmt_ha(z["area_ha"]), z["por_que"] or tr("señales moderadas que coinciden")))
            lines.append("Propongo %d puntos de muestreo, con sus coordenadas en puntos_muestreo.csv." % len(r["points"]))
        else:
            lines.append("No encontré zonas donde las señales coincidan en «%s». Dejé el mapa de favorabilidad para que lo revises." % zone[0])
        lines.append("Esto ordena dónde mirar primero dentro de la zona. No confirma que haya mineral: falta ir al campo y analizar muestras.")
        if len(r["days"]) == 1:
            notes.append("Sólo encontré una imagen despejada, así que no pude comprobar si las señales se repiten.")
        k = r["known"]
        if k:
            notes.append("Comprobación: de %d vetas o yacimientos conocidos a la vista, %d (%d %%) caen en el 20 %% de la zona con más puntaje; al azar serían %d %%." % (
                k["total"], k["hits"], k["percent"], k["chance"]))
            if k["percent"] < 40:
                notes.append("El mapa casi no reconoce lo que ya se conoce aquí: tómalo con mucha reserva.")
        else:
            notes.append("No lo pude comprobar con yacimientos conocidos de la zona: hacen falta al menos cinco a la vista.")
        if used and not mine >= {"fallas", "unidades"}:
            notes.append("Usé la geología del SGM de %s." % ", ".join(used))
        missing = [t for t, key in (("fallas", "fallas"), ("intrusivos", "intrusivos")) if key not in r["weights"]]
        if len(missing) == 2 and not found["unidades"]:
            notes.append("No usé geología: no hay una carta del SGM vectorizada en la zona. Pide «descarga la carta geológica» con su clave y repite.")
        elif missing:
            notes.append("En la geología de la zona no hay %s cerca, así que no contaron." % " ni ".join(missing))
        if r["left"]:
            notes.append("Había otras %d zonas con menos puntaje. No las dibujé, pero están en el mapa de favorabilidad." % r["left"])
        if r["bare"] < 0.6:
            notes.append("Evalué el %d %% de la zona. El resto son plantas, cultivos, construcciones, agua o valles planos, donde no se ve la roca." % round(100 * r["bare"]))
        if any(z["caliza"] for z in r["zones"]):
            notes.append("Hay zonas sobre caliza, que imita la señal de arcillas. Lo dice el campo por_que.")
        if not r["cover"]:
            notes.append("No pude quitar cultivos ni zonas construidas (WorldCover no respondió): algunas zonas pueden ser techos o parcelas.")
        if not r["relief"]:
            notes.append("No pude quitar los valles planos (el modelo de elevación no respondió): algunas zonas pueden ser suelo acarreado.")
        lines += notes
        if r["points"]:
            with open(os.path.join(folder, "puntos_muestreo.csv"), "w", encoding="utf-8-sig", newline="") as fh:
                w = csv.DictWriter(fh, ["punto", "zona", "nivel", "puntaje", "latitud", "longitud", "x", "y", "por_que", "visitado"])
                w.writeheader()
                w.writerows(r["points"])
        with open(os.path.join(folder, "LEEME_Owen.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join([
                "Zonas con interés minero, hecho con Owen el %s" % datetime.now().strftime("%Y-%m-%d %H:%M"), "",
                "Imágenes: Copernicus Sentinel-2 L2A modificadas, en AWS (sentinel-cogs): %s" % days,
                "  " + ", ".join(s["id"] for p in r["days"] for s in p["scenes"]),
                "Se quitaron nubes, sombras, agua y vegetación (NDVI ≥ %g)%s%s." % (pros.MAX_NDVI, "; cultivos y construcciones con ESA WorldCover 2021" if r["cover"] else "",
                                                                                   "; y pendientes menores de %g° con Copernicus DEM GLO-30" % pros.FLAT if r["relief"] else ""), "",
                "Señales, cada una como lugar de 0 a 100 dentro de la zona:",
                "- arcillas y micas: B11/B12; óxidos de hierro: B4/B2. A las dos se les resta lo que explica la vegetación (NDVI);",
                "- fallas y fracturas: 100 encima, 0 a 1 km; intrusivos: 100 en su borde, 0 a 2 km.",
                "Pesos usados: " + ", ".join("%s %.0f %%" % (k2, 100 * w2) for k2, w2 in r["weights"].items()) + ". Son un criterio de Owen, no están ajustados con yacimientos.",
                "Una zona junta celdas del 5 % con más puntaje y alteración fuerte (el 20 % más alto) que se repite en al menos dos fechas.",
                "Prioridad alta: hasta %d zonas, las primeras que tienen un núcleo del 2 %% con más puntaje; media: las siguientes, hasta %d en total." % (TOP_ZONES, MAX_ZONES),
                "Zona mínima: %g ha. Celdas de %d m. EPSG:%d." % (MIN_AREA_HA, round(r["cell"]), r["epsg"]), "",
                "Límites:",
                "- el puntaje es relativo a esta zona: no es una probabilidad ni sirve para comparar dos zonas;",
                "- Sentinel-2 no distingue minerales. Las calizas y el pasto seco imitan la señal de arcillas, y el suelo rojo la de óxidos;",
                "- sólo se ve la superficie: un yacimiento cubierto no aparece;",
                "- en los valles planos el suelo viene de otro lado, así que no se evalúan aunque haya mineral debajo;",
                "- antes de muestrear revisa las concesiones y pide permiso al dueño del terreno.", ""] + ["- " + n for n in notes]) + "\n")
        return {"message": "\n".join(lines), "layers": names, "folder": folder, "zones": len(r["zones"]), "high": len(high), "points": len(r["points"]),
                "known": r["known"], "days": [p["day"] for p in r["days"]]}

    from . import gold_tools
    gold_tools.register(qtools, sgm_sources, vector, add, style_zones, style_points)
