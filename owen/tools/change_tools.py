"""Cambios entre fechas (v16): Sentinel-2, mapas de clases, puntos para revisar a la vista y exactitud.

Cada comparación deja en `<descargas>/Cambios/<zona>_<fechas>` las dos imágenes, el mapa de cambio, el de zonas dudosas, las manchas
con su superficie y confianza, y un LEEME con las escenas y los criterios."""

import csv
import json
import os
import random
import re
from datetime import datetime

from qgis.core import QgsFeature, QgsGeometry, QgsProject, QgsRasterLayer, QgsVectorLayer

from ..core import change
from ..core.i18n import tr
from ..core.text import normalize
from . import background, rkit
from .registry import RISK_EDIT, Param, ToolError

MAX_CELLS = 30000000
TOPICS = ["todo", "vegetacion", "agua", "construccion"]
NOT_SEEN = "No se alcanza a ver"


def _check():
    if background.cancel_requested():
        raise change.ChangeError("Detuve la comparación.")


def _zone(qtools, area, codes, state):
    """(nombre, rectángulo en grados, EPSG de UTM, GeoJSON en grados, m²)."""
    from .global_raster_tools import _region
    text = str(area or "").strip()
    if not (codes or state) and normalize(text) in ("vista", "esta vista", "view", "mapa", "la vista", "vista actual", ""):
        if not text:
            raise ToolError("¿De qué zona? Puede ser una capa de polígonos, una clave de carta, un estado o «esta vista».")
        canvas = qtools.iface.mapCanvas()
        crs = canvas.mapSettings().destinationCrs()
        if canvas.extent().isEmpty() or not crs.isValid():
            raise ToolError("El mapa está vacío. Acércate a la zona que quieres comparar.")
        tmp = QgsVectorLayer("Polygon?crs=%s" % (crs.authid() or "EPSG:4326"), "vista", "memory")
        tmp.setCrs(crs)
        f = QgsFeature()
        f.setGeometry(QgsGeometry.fromRect(canvas.extent()))
        tmp.dataProvider().addFeatures([f])
        name, layer = "vista", tmp
    elif codes or state:
        return ("_".join(codes) if codes else str(state),) + _swap(_region(qtools, None, codes, None, state))
    else:
        try:
            layer = qtools.resolve_layer(text)
            name = layer.name()
        except ToolError:
            try:                                # con el buscador mundial (v14) también vale el nombre de un lugar
                from .world_zone import resolve
            except ImportError:
                raise ToolError("No encuentro la capa «%s». Usa una capa de polígonos, una clave de carta, un estado o «esta vista»." % text)
            zone = resolve(qtools, text)
            layer = QgsVectorLayer("MultiPolygon?crs=EPSG:4326", "zona", "memory")
            f = QgsFeature()
            f.setGeometry(zone.geom)
            layer.dataProvider().addFeatures([f])
            name = zone.name
    if isinstance(layer, QgsRasterLayer):
        tmp = QgsVectorLayer("Polygon?crs=%s" % layer.crs().authid(), "zona", "memory")
        tmp.setCrs(layer.crs())
        f = QgsFeature()
        f.setGeometry(QgsGeometry.fromRect(layer.extent()))
        tmp.dataProvider().addFeatures([f])
        layer = tmp

    class Only:                                 # `_region` pide la capa por su nombre; aquí ya la tenemos
        registry = qtools.registry

        @staticmethod
        def resolve_layer(_ref):
            return layer
    return (name,) + _swap(_region(Only, "zona", None, None))


def _swap(region):
    box, epsg, geom, size = region
    if box[1] < -80 or box[3] > 84:
        raise ToolError("La zona queda fuera del ámbito de UTM.")
    return box, epsg, geom, size


def _folder(name):
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("Selecciona primero la carpeta de descargas.")
    base = os.path.join(root, "Cambios", (re.sub(r"[^\w\-]+", "_", normalize(name)).strip("_") or "cambio")[:70])
    path, i = base, 2
    while os.path.exists(path):
        path, i = "%s_%d" % (base, i), i + 1
    os.makedirs(path)
    return path


def _remote(url):
    from .global_raster_tools import _remote as remote
    return remote(url) if url.startswith("https://") else url


def _warp(scenes, key, grid, epsg, mask, near=False):
    """Una banda de todas las escenas del día sobre la rejilla común."""
    from osgeo import gdal
    box, width, height = grid
    out = gdal.Warp("", [_remote(s["urls"][key]) for s in scenes], format="MEM", dstSRS="EPSG:%d" % epsg, outputBounds=box, width=width,
                    height=height, resampleAlg="near" if near else "bilinear", srcNodata=0, dstNodata=0, cutlineDSName=mask, multithread=True)
    if out is None:
        raise change.ChangeError("No pude leer la banda %s. Revisa tu conexión y vuelve a intentarlo." % key)
    return out


def _clear(scenes, epsg, box, mask):
    """Parte de la zona que se ve sin nubes ni sombras, con una lectura rápida."""
    import numpy as np
    w, h = box[2] - box[0], box[3] - box[1]
    cell = max(w, h) / 250.0
    grid = (box, max(1, int(w / cell)), max(1, int(h / cell)))
    scl = _warp(scenes, "scl", grid, epsg, mask, near=True).ReadAsArray()
    inside = _inside_mask(grid, epsg, mask)
    ok, _cloud = change.usable(scl)
    return float((ok & inside).sum()) / max(1, int(inside.sum())) if inside.any() else float(np.mean(ok))


def _inside_mask(grid, epsg, mask):
    from osgeo import gdal, osr
    box, width, height = grid
    ds = gdal.GetDriverByName("MEM").Create("", width, height, 1, gdal.GDT_Byte)
    ds.SetGeoTransform((box[0], (box[2] - box[0]) / width, 0, box[3], 0, -(box[3] - box[1]) / height))
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(epsg)
    ds.SetProjection(sr.ExportToWkt())
    full = gdal.GetDriverByName("MEM").Create("", width, height, 1, gdal.GDT_Byte)
    full.SetGeoTransform(ds.GetGeoTransform())
    full.SetProjection(ds.GetProjection())
    full.GetRasterBand(1).Fill(1)
    gdal.Warp(ds, full, cutlineDSName=mask)
    return ds.ReadAsArray().astype(bool)


def _tif(path, arrays, grid, epsg, dtype, nodata=0, names=None):
    from osgeo import gdal, osr
    box, width, height = grid
    ds = gdal.GetDriverByName("GTiff").Create(path, width, height, len(arrays), dtype, ["COMPRESS=DEFLATE", "TILED=YES", "BIGTIFF=IF_SAFER"])
    ds.SetGeoTransform((box[0], (box[2] - box[0]) / width, 0, box[3], 0, -(box[3] - box[1]) / height))
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(epsg)
    ds.SetProjection(sr.ExportToWkt())
    for i, a in enumerate(arrays, 1):
        band = ds.GetRasterBand(i)
        band.WriteArray(a)
        band.SetNoDataValue(nodata)
        if names:
            band.SetDescription(names[i - 1])
    ds = None
    return path


def _best_pair(options, epsg, box, mask, step):
    """La mejor pareja según lo que de verdad se ve en la zona, no según las nubes de la escena completa."""
    seen, best = {}, None
    for b, a in options:
        _check()
        for p in (b, a):
            if p["day"] not in seen:
                step(tr("Reviso las nubes del %s…") % p["day"])
                seen[p["day"]] = _clear(p["scenes"], epsg, box, mask)
        worst = min(seen[b["day"]], seen[a["day"]])
        score = seen[b["day"]] + seen[a["day"]] - change.season_gap(b["day"], a["day"]) / 400.0
        if best is None or score > best[0]:
            best = (score, b, a, seen[b["day"]], seen[a["day"]])
        if worst > 0.97 and change.season_gap(b["day"], a["day"]) <= 20:
            break
    return best[1:]


def _compare(zone, windows, threshold, topic, min_ha, max_cloud, folder, step):
    """Todo el trabajo pesado, en otro hilo. Devuelve lo que hace falta para armar las capas y el mensaje."""
    import numpy as np
    from osgeo import gdal, osr
    _name, bbox, epsg, geojson, _size = zone
    mask = os.path.join(folder, "zona.geojson")
    with open(mask, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": json.loads(geojson)}]}, fh)
    found = []
    for a, b, kind in windows:
        step(tr("Busco imágenes de Sentinel-2 de %s…") % (str(a.year) if kind == "anio" else a.strftime("%Y-%m")))
        _check()
        days = change.passes(change.scenes(bbox, a, b, max_cloud), bbox)
        if not days:
            raise change.ChangeError("No hay imágenes de Sentinel-2 con menos de %d %% de nubes que cubran la zona entre %s y %s. Amplía las "
                                     "fechas, sube max_cloud o elige una zona menor." % (max_cloud, a, b))
        found.append(days)
    options = change.pairs(found[0], found[1])
    if not options:
        raise change.ChangeError("La segunda fecha debe ser posterior a la primera.")
    src, dst = osr.SpatialReference(), osr.SpatialReference()
    src.ImportFromEPSG(4326)
    dst.ImportFromEPSG(epsg)
    for s in (src, dst):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    x0, y0, x1, y1 = osr.CoordinateTransformation(src, dst).TransformBounds(*bbox, 21)
    cell = 10
    while (x1 - x0) * (y1 - y0) / cell ** 2 > MAX_CELLS:
        cell += 10
    if cell > 60:
        raise change.ChangeError("La zona es demasiado grande. Prueba con un municipio, una carta o una parte.")
    box = (np.floor(x0 / cell) * cell, np.floor(y0 / cell) * cell, np.ceil(x1 / cell) * cell, np.ceil(y1 / cell) * cell)
    box = tuple(float(v) for v in box)
    grid = (box, int(round((box[2] - box[0]) / cell)), int(round((box[3] - box[1]) / cell)))
    before, after, clear_b, clear_a = _best_pair(options, epsg, box, mask, step)
    data = []
    for i, p in enumerate((before, after)):
        d = {}
        for j, key in enumerate(("blue", "green", "red", "nir", "swir", "scl")):
            _check()
            step(tr("Leo la imagen del %s…") % p["day"], (i * 6 + j) / 12.0)
            groups = {}
            for s in p["scenes"]:
                groups.setdefault(s["offset"], []).append(s)
            for offset, items in groups.items():
                a = _warp(items, key, grid, epsg, mask, near=key == "scl").ReadAsArray()
                if offset and key != "scl":
                    a = np.where(a > 0, np.maximum(a.astype("int32") - offset, 1), 0)
                d[key] = a if key not in d else np.where(d[key] > 0, d[key], a)
        data.append(d)
    step(tr("Comparo las dos imágenes…"), 0.95)
    inside = _inside_mask(grid, epsg, mask)
    cls, doubt, stats = change.classify(data[0], data[1], threshold, topic)
    seen_both = float((cls > 0)[inside].mean()) if inside.any() else 0.0
    if seen_both < 0.02:
        raise change.ChangeError("Las nubes tapan casi toda la zona en estas fechas. Prueba con otro mes.")
    cls[~inside] = 0
    doubt[~inside] = 0
    small = max(1, int(round(min_ha * 1e4 / cell ** 2)))
    dropped = 0.0
    if small > 1:                                # menores que la superficie mínima: salen del mapa y quedan como dudosas
        mem = _mem(np.where((cls > 0) & (cls < 7), cls, 0).astype("uint8"))
        out = _mem(np.zeros(cls.shape, "uint8"))
        gdal.SieveFilter(mem.GetRasterBand(1), None, out.GetRasterBand(1), small, 8)
        gone = (cls > 0) & (cls < 7) & (out.ReadAsArray() == 0)
        doubt[gone] = 3
        cls[gone] = 7
        dropped = float(gone.sum()) * cell * cell / 1e4
    moved = change.shift(data[0]["nir"], data[1]["nir"])
    paths = {"antes": os.path.join(folder, "sentinel2_%s.tif" % before["day"]), "despues": os.path.join(folder, "sentinel2_%s.tif" % after["day"]),
             "cambios": os.path.join(folder, "cambios.tif"), "dudas": os.path.join(folder, "zonas_dudosas.tif"),
             "manchas": os.path.join(folder, "manchas.gpkg")}
    for d, key in zip(data, ("antes", "despues")):
        _tif(paths[key], [np.clip(d[k], 0, 65535).astype("uint16") for k in ("blue", "green", "red", "nir", "swir")], grid, epsg, gdal.GDT_UInt16,
             names=["Azul", "Verde", "Rojo", "Infrarrojo cercano", "Infrarrojo medio"])
    _tif(paths["cambios"], [cls], grid, epsg, gdal.GDT_Byte)
    _tif(paths["dudas"], [doubt], grid, epsg, gdal.GDT_Byte)
    ha = cell * cell / 1e4
    areas = {k: float((cls == k).sum()) * ha for k in change.CLASSES}
    sure = {k: float(((cls == k) & (doubt == 0)).sum()) * ha for k in change.CLASSES}
    unknown = float((inside & (cls == 0)).sum()) * ha
    patches = _patches(paths, cls, doubt, small, cell, epsg)
    return {"before": before, "after": after, "clear": (clear_b, clear_a), "paths": paths, "areas": areas, "sure": sure, "unknown": unknown,
            "dropped": dropped, "cell": cell, "stats": stats, "shift": moved, "patches": patches, "epsg": epsg,
            "doubts": {k: float((doubt == k).sum()) * ha for k in change.DOUBTS}}


def _mem(array):
    from osgeo import gdal
    ds = gdal.GetDriverByName("MEM").Create("", array.shape[1], array.shape[0], 1, gdal.GDT_Byte)
    ds.GetRasterBand(1).WriteArray(array)
    return ds


def _patches(paths, cls, doubt, small, cell, _epsg):
    """Una entidad por mancha de cambio con su clase, superficie y confianza (según cuánto de ella es dudoso)."""
    import numpy as np
    from osgeo import gdal, ogr, osr
    src = gdal.Open(paths["cambios"])
    gt = src.GetGeoTransform()
    ident = np.where((cls > 0) & (cls < 7), cls, 0).astype("uint8")
    raster = _mem(ident)
    raster.SetGeoTransform(gt)
    raster.SetProjection(src.GetProjection())
    sr = osr.SpatialReference(wkt=src.GetProjection())
    mem = ogr.GetDriverByName("Memory").CreateDataSource("m")
    lyr = mem.CreateLayer("m", sr, ogr.wkbPolygon)
    lyr.CreateField(ogr.FieldDefn("clase", ogr.OFTInteger))
    gdal.Polygonize(raster.GetRasterBand(1), raster.GetRasterBand(1), lyr, 0, ["8CONNECTED=8"])
    keep = []
    for f in lyr:
        g = f.GetGeometryRef()
        if g.GetArea() >= small * cell * cell * 0.999:
            keep.append((g.GetArea(), f.GetField(0), g.Clone()))
    keep.sort(key=lambda r: -r[0])
    keep = keep[:20000]
    # celdas dudosas de cada mancha: se dibujan todas con su número y se cuentan de una vez
    burn = ogr.GetDriverByName("Memory").CreateDataSource("b")
    bl = burn.CreateLayer("b", sr, ogr.wkbPolygon)
    bl.CreateField(ogr.FieldDefn("n", ogr.OFTInteger))
    for i, (_a, _c, g) in enumerate(keep, 1):
        f = ogr.Feature(bl.GetLayerDefn())
        f.SetField(0, i)
        f.SetGeometry(g)
        bl.CreateFeature(f)
    ids = gdal.GetDriverByName("MEM").Create("", cls.shape[1], cls.shape[0], 1, gdal.GDT_Int32)
    ids.SetGeoTransform(gt)
    ids.SetProjection(src.GetProjection())
    gdal.RasterizeLayer(ids, [1], bl, options=["ATTRIBUTE=n"])
    ids = ids.ReadAsArray().ravel()
    whole = np.bincount(ids, minlength=len(keep) + 1)
    bad = np.bincount(ids, weights=(doubt.ravel() > 0), minlength=len(keep) + 1)
    out = ogr.GetDriverByName("GPKG").CreateDataSource(paths["manchas"])
    ol = out.CreateLayer("manchas", sr, ogr.wkbMultiPolygon)
    for name, kind in (("clase", ogr.OFTInteger), ("cambio", ogr.OFTString), ("area_ha", ogr.OFTReal), ("dudoso_pct", ogr.OFTReal),
                       ("confianza", ogr.OFTString), ("revision", ogr.OFTString), ("nota", ogr.OFTString)):
        ol.CreateField(ogr.FieldDefn(name, kind))
    ol.StartTransaction()
    for i, (area, c, g) in enumerate(keep, 1):
        pct = 100.0 * bad[i] / whole[i] if whole[i] else 100.0
        f = ogr.Feature(ol.GetLayerDefn())
        f.SetGeometry(ogr.ForceToMultiPolygon(g))
        for k, v in (("clase", c), ("cambio", tr(change.CLASSES[c][0])), ("area_ha", round(area / 1e4, 3)), ("dudoso_pct", round(pct, 1)),
                     ("confianza", tr("alta") if pct < 20 else tr("media") if pct < 50 else tr("baja")), ("revision", tr("Por revisar"))):
            f.SetField(k, v)
        ol.CreateFeature(f)
    ol.CommitTransaction()
    out = None
    return len(keep)


def _value_map(layer, field, values):
    from qgis.core import QgsEditorWidgetSetup
    layer.setEditorWidgetSetup(layer.fields().indexOf(field), QgsEditorWidgetSetup("ValueMap", {"map": [{v: v} for v in values]}))


def register(qtools):
    reg = qtools.registry

    def add(layers, title):
        """Agrega las capas (la primera queda arriba) y deja un solo «deshacer»."""
        ids = []
        for lyr in reversed(layers):
            if not lyr.isValid():
                raise ToolError("No pude cargar %s." % lyr.name())
            QgsProject.instance().addMapLayer(lyr)
            ids.append(lyr.id())
        qtools.mark_result(layers[0])
        qtools._push_undo(title, lambda: [QgsProject.instance().removeMapLayer(i) for i in ids])
        return [lyr.name() for lyr in layers]

    def natural(path, name):
        from qgis.core import QgsContrastEnhancement, QgsMultiBandColorRenderer
        lyr = QgsRasterLayer(path, name)
        r = QgsMultiBandColorRenderer(lyr.dataProvider(), 3, 2, 1)
        for band, setter in ((3, r.setRedContrastEnhancement), (2, r.setGreenContrastEnhancement), (1, r.setBlueContrastEnhancement)):
            e = QgsContrastEnhancement(lyr.dataProvider().dataType(band))
            e.setMinimumValue(200)
            e.setMaximumValue(3000)               # el mismo contraste en las dos fechas, para que los colores se puedan comparar
            kind = getattr(QgsContrastEnhancement, "ContrastEnhancementAlgorithm", QgsContrastEnhancement)
            e.setContrastEnhancementAlgorithm(kind.StretchToMinimumMaximum)
            setter(e)
        lyr.setRenderer(r)
        lyr.setCustomProperty("owen/bands", json.dumps({"blue": 1, "green": 2, "red": 3, "nir": 4, "swir1": 5}))
        lyr.setCustomProperty("owen/sensor", "Sentinel-2 L2A")
        return lyr

    def classes_layer(path, name, table, areas):
        lyr = QgsRasterLayer(path, name)
        keys = [k for k in table if areas.get(k)]
        rkit.paletted(lyr, keys, ["%s (%s)" % (tr(table[k][0]), rkit.fmt_ha(areas[k])) for k in keys], [table[k][1] for k in keys])
        return lyr

    def patches_layer(path, name, count):
        from qgis.core import QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsRendererCategory
        lyr = QgsVectorLayer(path + "|layername=manchas", name, "ogr")
        styles = ((tr("alta"), {"outline_style": "solid"}), (tr("media"), {"outline_style": "dash"}), (tr("baja"), {"outline_style": "dot"}))
        cats = [QgsRendererCategory(v, QgsFillSymbol.createSimple(dict({"style": "no", "outline_color": "#1a1a1a", "outline_width": "0.35"}, **s)),
                                    tr("Confianza %s") % v) for v, s in styles]
        lyr.setRenderer(QgsCategorizedSymbolRenderer("confianza", cats))
        _value_map(lyr, "revision", [tr("Por revisar"), tr("Correcto"), tr("Incorrecto")])
        return lyr if count else None

    @reg.tool("satellite_change",
              "Compara dos fechas con imágenes Sentinel-2 que Owen busca y baja solo (sin cuenta): elige la misma época del año y las imágenes "
              "con menos nubes en la zona, mapea vegetación perdida o ganada, agua y suelo desnudo o construcción nueva, y marca aparte las "
              "ZONAS DUDOSAS (nubes, cambios cerca del límite, manchas pequeñas). Para imágenes que ya están abiertas usa compare_periods.",
              [Param("before", "string", "primera fecha: 2019, 2019-03 o 2019-03-15"),
               Param("after", "string", "segunda fecha, igual"),
               Param("area", "string", "capa de polígonos (respeta la selección) o «vista»", required=False),
               Param("codes", "array", "una clave INEGI 1:50 000", required=False),
               Param("state", "string", "estado de México", required=False),
               Param("topic", "string", "qué buscar", required=False, default="todo", enum=TOPICS),
               Param("threshold", "number", "cambio mínimo del índice de vegetación", required=False, default=0.15),
               Param("min_area_ha", "number", "mancha mínima en hectáreas", required=False, default=0.5),
               Param("max_cloud", "number", "nubes máximas de la escena en porcentaje", required=False, default=40)],
              risk=RISK_EDIT, aliases={"antes": "before", "start": "before", "despues": "after", "end": "after", "zona": "area", "layer": "area",
                                       "tema": "topic", "umbral": "threshold", "min_ha": "min_area_ha"})
    def satellite_change(before, after, area=None, codes=None, state=None, topic="todo", threshold=0.15, min_area_ha=0.5, max_cloud=40):
        from .source_tools import _in_thread
        try:
            windows = [change.window(before), change.window(after)]
        except change.ChangeError as exc:
            raise ToolError(str(exc))
        if windows[0][0] >= windows[1][0]:
            windows.reverse()
            before, after = after, before
        zone = _zone(qtools, area, codes, state)
        folder = _folder("%s_%s_%s" % (zone[0], before, after))
        progress = reg.progress if callable(getattr(reg, "progress", None)) else None

        def step(text, frac=None):
            if progress:
                progress(text, frac)
        try:
            r = _in_thread(lambda: _compare(zone, windows, threshold, topic, float(min_area_ha), float(max_cloud), folder, step))
        except (change.ChangeError, RuntimeError, OSError, ValueError) as exc:
            import shutil
            shutil.rmtree(folder, ignore_errors=True)      # carpeta recién creada por esta misma llamada
            if isinstance(exc, change.ChangeError):
                raise ToolError(str(exc))
            raise ToolError("No pude leer las imágenes de Sentinel-2. Revisa tu conexión y vuelve a intentarlo. %s" % str(exc)[:160])
        d0, d1 = r["before"]["day"], r["after"]["day"]
        label = "%s · %s → %s" % (zone[0], d0, d1)
        changes = classes_layer(r["paths"]["cambios"], tr("Cambios %s") % label, change.CLASSES, r["areas"])
        changes.setCustomProperty("owen_cambio", json.dumps({"areas": {tr(change.CLASSES[k][0]): v for k, v in r["areas"].items() if v}, "folder": folder}))
        doubts = classes_layer(r["paths"]["dudas"], tr("Zonas dudosas %s") % label, change.DOUBTS, r["doubts"])
        doubts.renderer().setOpacity(0.75)
        patches = patches_layer(r["paths"]["manchas"], tr("Manchas de cambio %s") % label, r["patches"])
        names = add([x for x in (patches, doubts if any(r["doubts"].values()) else None, changes, natural(r["paths"]["despues"], "Sentinel-2 %s" % d1),
                                 natural(r["paths"]["antes"], "Sentinel-2 %s" % d0)) if x is not None], "satellite_change")
        rows = [(k, r["areas"][k], r["sure"][k]) for k in range(1, 7) if r["areas"][k]]
        lines = ["Comparé Sentinel-2 del %s y del %s en «%s»." % (d0, d1, zone[0])]
        if rows:
            lines += ["- %s: %s (sin dudas: %s)." % (change.CLASSES[k][0], rkit.fmt_ha(a), rkit.fmt_ha(s))
                      for k, a, s in sorted(rows, key=lambda x: -x[1])]
        else:
            lines.append("No encontré cambios mayores que el límite de %.2f." % threshold)
        notes = []
        if r["unknown"]:
            notes.append("No se sabe qué pasó en %s: había nubes, sombras o falta la imagen." % rkit.fmt_ha(r["unknown"]))
        if r["dropped"]:
            notes.append("Dejé fuera del mapa %s en manchas menores de %g ha. Están en la capa de zonas dudosas." % (rkit.fmt_ha(r["dropped"]), min_area_ha))
        gap = change.season_gap(d0, d1)
        if gap > 30:
            notes.append("Las fechas son de épocas distintas del año (%d días de diferencia): parte del cambio puede ser de temporada." % gap)
        if abs(r["stats"]["median"]) > 0.07:
            notes.append("En general la vegetación está %s que antes: puede ser por las lluvias de ese año, no por cambio de uso." %
                         ("más verde" if r["stats"]["median"] > 0 else "más seca"))
        if r["shift"] and max(abs(v) for v in r["shift"]) > 0.6:
            notes.append("Las imágenes están corridas unos %d m entre sí: desconfía de las tiras delgadas." % round(max(abs(v) for v in r["shift"]) * r["cell"]))
        if r["cell"] > 10:
            notes.append("La zona es grande, así que usé celdas de %d m." % r["cell"])
        lines += notes
        lines.append("Las imágenes de las dos fechas quedaron cargadas para comparar a simple vista. Para medir qué tan bien quedó, pide "
                     "«crea puntos para revisar los cambios».")
        with open(os.path.join(folder, "cambios.csv"), "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow([tr("Cambio"), "ha", tr("ha sin duda")])
            w.writerows([[tr(change.CLASSES[k][0]), round(a, 2), round(s, 2)] for k, a, s in rows])
            w.writerow([tr("No se sabe"), round(r["unknown"], 2), ""])
        with open(os.path.join(folder, "LEEME_Owen.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join([
                "Cambios hechos con Owen el %s" % datetime.now().strftime("%Y-%m-%d %H:%M"), "",
                "Imágenes: Copernicus Sentinel-2 L2A modificadas, en AWS (sentinel-cogs).",
                "Antes: " + ", ".join(s["id"] for s in r["before"]["scenes"]) + " · %.0f %% de la zona visible" % (100 * r["clear"][0]),
                "Después: " + ", ".join(s["id"] for s in r["after"]["scenes"]) + " · %.0f %% de la zona visible" % (100 * r["clear"][1]), "",
                "Criterios: cambio de NDVI de %.2f o más; vegetación perdida = NDVI ≥ 0.40 antes y < 0.30 después;" % threshold,
                "agua = MNDWI > 0.10 con NDVI < 0.20 y oscura en el infrarrojo; suelo o construcción = pierde vegetación y el infrarrojo medio",
                "supera al cercano, o el suelo queda mucho más claro que antes (0.06 de reflectancia). Los valores se promedian en 3 × 3 celdas.",
                "Con Sentinel-2 no se distingue una construcción de un terreno limpio: revísalo a la vista.",
                "Mancha mínima: %s ha. Celdas de %d m. EPSG:%d." % (min_area_ha, r["cell"], r["epsg"]), ""] + ["- " + n for n in notes]) + "\n")
        return {"message": "\n".join(lines), "layers": names, "folder": folder, "areas_ha": [[change.CLASSES[k][0], a] for k, a, _s in rows]}

    @reg.tool("class_change",
              "Compara dos mapas de clases ráster (WorldCover, coberturas, clasificaciones) con matriz de cambios, ganancias y pérdidas por "
              "clase y una capa de ZONAS DUDOSAS: bordes entre clases, manchas pequeñas y cambios que casi nunca ocurren o entre clases que "
              "se confunden. Para polígonos usa landuse_change.",
              [Param("before", "string", "mapa de clases anterior"), Param("after", "string", "mapa de clases posterior"),
               Param("min_area_ha", "number", "mancha mínima en hectáreas", required=False, default=0.5)],
              risk=RISK_EDIT, aliases={"antes": "before", "despues": "after", "layer1": "before", "layer2": "after"})
    def class_change(before, after, min_area_ha=0.5):
        import numpy as np
        from osgeo import gdal
        from .geoai_tools import _row_areas
        lb, la = qtools.resolve_layer(before), qtools.resolve_layer(after)
        if not (isinstance(lb, QgsRasterLayer) and isinstance(la, QgsRasterLayer)):
            raise ToolError("Usa dos mapas de clases ráster. Para polígonos pide el cambio de uso de suelo.")
        if lb.id() == la.id():
            raise ToolError("Son la misma capa. Indica dos fechas distintas.")
        db, da = rkit.open_ds(lb), rkit.open_ds(la)
        if db.RasterXSize * db.RasterYSize > 60000000:
            raise ToolError("El mapa es muy grande. Recórtalo primero a tu zona.")
        labels = {}
        for lyr in (lb, la):
            try:
                labels.update({int(c.value): c.label for c in lyr.renderer().classes()})
            except AttributeError:
                pass
        warped = da if rkit.same_grid(da, db) else rkit.warp_like(da, db)
        b, a = db.GetRasterBand(1).ReadAsArray(), warped.GetRasterBand(1).ReadAsArray()
        if b.dtype.kind == "f" and np.nanmax(np.abs(b - np.round(b))) > 0:
            raise ToolError("«%s» no es un mapa de clases: tiene decimales." % lb.name())
        valid = np.ones(b.shape, bool)
        for arr, ds in ((b, db), (a, da)):
            nodata = ds.GetRasterBand(1).GetNoDataValue()
            valid &= np.isfinite(arr) & ((arr != nodata) if nodata is not None else (arr != 0))
        b, a = np.where(valid, b, 0).astype("int64"), np.where(valid, a, 0).astype("int64")
        if not valid.any():
            raise ToolError("Los dos mapas no se tocan o no tienen datos en común.")
        if max(b.max(), a.max()) > 9999 or min(b.min(), a.min()) < 0:
            raise ToolError("Las clases deben ser números enteros de 0 a 9999.")
        rows = _row_areas(db.GetGeoTransform(), db.GetProjection(), db.RasterYSize)
        trans = change.transitions(b, a, valid, rows)
        changed = valid & (a != b)
        name = lambda v: labels.get(v) or str(v)  # noqa: E731
        doubt = np.zeros(b.shape, "uint8")
        odd = {}
        for (vb, va) in trans:
            kind = change.doubtful_transition(name(vb), name(va)) if va != vb else 0
            if kind:
                odd[(vb, va)] = kind
                doubt[changed & (b == vb) & (a == va)] = 4 if kind == 2 else 3
        doubt[change.thin(changed)] = 1
        cell = float(np.mean(rows))
        small = max(1, int(round(float(min_area_ha) * 1e4 / cell)))
        if small > 1:
            mem, out = _mem(changed.astype("uint8")), _mem(np.zeros(b.shape, "uint8"))
            gdal.SieveFilter(mem.GetRasterBand(1), None, out.GetRasterBand(1), small, 8)
            doubt[changed & (out.ReadAsArray() == 0)] = 2
        folder = _folder("%s_%s" % (lb.name(), la.name()))
        cmap = np.where(valid, np.where(changed, 1, 2), 0).astype("uint8")
        pc, pd = os.path.join(folder, "cambios.tif"), os.path.join(folder, "zonas_dudosas.tif")
        rkit.write_like(db, cmap, pc, nodata=0, dtype=gdal.GDT_Byte)
        rkit.write_like(db, doubt, pd, nodata=0, dtype=gdal.GDT_Byte)
        size = lambda m: float((m.sum(1) * np.broadcast_to(rows, (b.shape[0],))).sum()) / 1e4  # noqa: E731
        table = {1: ("Cambió", "#d7301f"), 2: ("Sin cambio", "#00000000")}
        reasons = {1: ("Borde entre clases", "#ffd23f"), 2: ("Mancha pequeña", "#ff7f0e"), 3: ("Clases que se confunden", "#c5b0d5"),
                   4: ("Cambio que casi nunca ocurre", "#8c564b")}
        areas = {k: size(cmap == k) for k in table}
        label = "%s → %s" % (lb.name(), la.name())
        lc = classes_layer(pc, tr("Cambios %s") % label, table, areas)
        lc.setCustomProperty("owen_cambio", json.dumps({"areas": {tr(table[k][0]): v for k, v in areas.items() if v}, "folder": folder}))
        ld = classes_layer(pd, tr("Zonas dudosas %s") % label, reasons, {k: size(doubt == k) for k in reasons})
        names = add([ld, lc], "class_change")
        classes = sorted({k for pair in trans for k in pair})
        with open(os.path.join(folder, "matriz.csv"), "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow([tr("Antes \\ después (ha)")] + [name(c) for c in classes])
            w.writerows([[name(x)] + [round(trans.get((x, y), 0) / 1e4, 2) for y in classes] for x in classes])
        bal = change.balance(trans)
        with open(os.path.join(folder, "balance.csv"), "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow([tr("Clase"), tr("ha antes"), tr("ha después"), tr("ha que gana"), tr("ha que pierde"), tr("cambio neto")])
            w.writerows([[name(k)] + [round(v / 1e4, 2) for v in (r["antes"], r["despues"], r["gana"], r["pierde"], r["despues"] - r["antes"])]
                         for k, r in sorted(bal.items())])
        unsure = size(changed & (doubt > 0))
        lines = ["Comparé «%s» con «%s»: cambió %s, y de eso %s es dudoso." % (lb.name(), la.name(), rkit.fmt_ha(areas[1]), rkit.fmt_ha(unsure))]
        for (vb, va), m2 in sorted((x for x in trans.items() if x[0][0] != x[0][1]), key=lambda x: -x[1])[:6]:
            why = {1: " (estas clases se confunden)", 2: " (casi nunca ocurre: revisa)"}.get(odd.get((vb, va)), "")
            lines.append("- %s → %s: %s%s" % (name(vb), name(va), rkit.fmt_ha(m2 / 1e4), why))
        gb, ga = db.GetGeoTransform()[1], da.GetGeoTransform()[1]
        if lb.crs() == la.crs() and max(gb, ga) / min(gb, ga) > 1.5:
            lines.append("Los mapas tienen celdas de distinto tamaño (%g y %g): parte del cambio puede venir de ahí." % (gb, ga))
        lines.append("Dos mapas hechos con métodos distintos muestran cambios que no ocurrieron. Revisa sus fichas antes de publicar.")
        lines.append("La matriz y el balance por clase están en %s." % folder)
        return {"message": "\n".join(lines), "layers": names, "folder": folder, "areas_ha": [[tr("Cambió"), areas[1]], [tr("Sin cambio"), areas[2]]]}

    def change_layer(ref):
        """El mapa de cambios indicado o el más reciente que hizo Owen."""
        if ref:
            lyr = qtools.resolve_layer(ref)
        else:
            mine = [x for x in QgsProject.instance().mapLayers().values() if x.customProperty("owen_cambio") and isinstance(x, QgsRasterLayer)]
            if not mine:
                raise ToolError("Primero compara dos fechas. Por ejemplo: «qué cambió en esta vista entre 2019 y 2024 con Sentinel-2».")
            mine.sort(key=lambda x: os.path.getmtime(rkit.source_path(x)) if os.path.exists(rkit.source_path(x)) else 0)
            lyr = mine[-1]
        if not isinstance(lyr, QgsRasterLayer) or not hasattr(lyr.renderer(), "classes"):
            raise ToolError("«%s» no es un mapa de clases." % lyr.name())
        return lyr

    @reg.tool("change_check_points",
              "Crea puntos al azar, repartidos por clase, para revisar a la vista un mapa de cambios o de clases: en cada punto se elige qué "
              "hay de verdad (campo «real»). Después change_accuracy calcula la exactitud.",
              [Param("layer", "string", "mapa de cambios (vacío = el último)", required=False),
               Param("per_class", "integer", "puntos por clase, mínimo", required=False, default=20)],
              risk=RISK_EDIT, aliases={"capa": "layer", "puntos": "per_class", "n": "per_class"})
    def change_check_points(layer=None, per_class=20):
        import numpy as np
        from .geoai_tools import _row_areas
        lyr = change_layer(layer)
        ds = rkit.open_ds(lyr)
        if ds.RasterXSize * ds.RasterYSize > 60000000:
            raise ToolError("El mapa es muy grande. Recórtalo primero a tu zona.")
        arr = ds.GetRasterBand(1).ReadAsArray()
        labels = {int(c.value): re.sub(r" \([\d,.]+ (?:ha|km²)\)$", "", c.label) for c in lyr.renderer().classes()}
        nodata = ds.GetRasterBand(1).GetNoDataValue()
        rows = np.broadcast_to(np.asarray(_row_areas(ds.GetGeoTransform(), ds.GetProjection(), ds.RasterYSize)).ravel(), (ds.RasterYSize,))
        areas = {v: float(((arr == v).sum(1) * rows).sum()) / 1e4 for v in labels if v != nodata}
        plan = change.allocation(areas, max(5, min(200, int(per_class))))
        if not plan:
            raise ToolError("El mapa no tiene clases con superficie.")
        gt, rnd, picks = ds.GetGeoTransform(), random.Random(20261222), []
        for v, n in plan.items():
            cells = np.flatnonzero(arr == v)
            for i in rnd.sample(range(cells.size), min(n, cells.size)):
                y, x = divmod(int(cells[i]), ds.RasterXSize)
                picks.append((v, gt[0] + (x + .5) * gt[1], gt[3] + (y + .5) * gt[5]))
        rnd.shuffle(picks)                               # mezclados: al revisar no se adivina la clase por el orden
        folder = os.path.dirname(rkit.source_path(lyr))
        path, i = os.path.join(folder, "puntos_revision.gpkg"), 2
        while os.path.exists(path):
            path, i = os.path.join(folder, "puntos_revision_%d.gpkg" % i), i + 1
        from osgeo import ogr, osr
        out = ogr.GetDriverByName("GPKG").CreateDataSource(path)
        ol = out.CreateLayer("puntos", osr.SpatialReference(wkt=ds.GetProjection()), ogr.wkbPoint)
        for field in ("mapa", "real", "nota"):
            ol.CreateField(ogr.FieldDefn(field, ogr.OFTString))
        ol.StartTransaction()
        for v, x, y in picks:
            f = ogr.Feature(ol.GetLayerDefn())
            f.SetField("mapa", labels[v])
            f.SetGeometry(ogr.CreateGeometryFromWkt("POINT(%.6f %.6f)" % (x, y)))
            ol.CreateFeature(f)
        ol.CommitTransaction()
        out = None
        pts = QgsVectorLayer(path + "|layername=puntos", tr("Puntos para revisar %s") % lyr.name(), "ogr")
        _value_map(pts, "real", list(labels.values()) + [tr(NOT_SEEN)])
        pts.setCustomProperty("owen_exactitud", json.dumps({labels[v]: a for v, a in areas.items()}))
        from qgis.core import QgsMarkerSymbol, QgsRuleBasedRenderer
        root = QgsRuleBasedRenderer.Rule(None)
        for expr, color, text in (('"real" IS NULL OR "real" = \'\'', "#ffd23f", tr("Por revisar")),
                                  ('"real" IS NOT NULL AND "real" <> \'\'', "#2e9e5b", tr("Revisado"))):
            root.appendChild(QgsRuleBasedRenderer.Rule(QgsMarkerSymbol.createSimple({"name": "circle", "color": color, "outline_color": "#1a1a1a",
                                                                                      "size": "2.6"}), filterExp=expr, label=text))
        pts.setRenderer(QgsRuleBasedRenderer(root))
        names = add([pts], "change_check_points")
        return {"message": "Puse %d puntos al azar en «%s». Para revisarlos:\n1. Activa la edición de la capa.\n2. Abre cada punto y elige en "
                           "«real» lo que ves en las imágenes, sin mirar antes el campo «mapa».\n3. Si no se distingue, elige «%s».\n4. Guarda y pide "
                           "«calcula la exactitud»." % (len(picks), names[0], tr(NOT_SEEN)), "layers": names, "path": path}

    @reg.tool("change_accuracy",
              "Calcula qué tan exacto es un mapa de cambios o de clases con los puntos ya revisados: exactitud global, por clase y superficie "
              "corregida, con su margen de error al 95 %.",
              [Param("layer", "string", "capa de puntos revisados (vacío = la última)", required=False)], risk=RISK_EDIT, aliases={"points": "layer", "puntos": "layer"})
    def change_accuracy(layer=None):
        if layer:
            pts = qtools.resolve_layer(layer)
        else:
            mine = [x for x in QgsProject.instance().mapLayers().values() if x.customProperty("owen_exactitud")]
            if not mine:
                raise ToolError("No hay puntos de revisión. Pide «crea puntos para revisar los cambios».")
            pts = max(mine, key=lambda x: os.path.getmtime(rkit.source_path(x)) if os.path.exists(rkit.source_path(x)) else 0)
        if not pts.customProperty("owen_exactitud") or not {"mapa", "real"} <= set(pts.fields().names()):
            raise ToolError("«%s» no es una capa de puntos de revisión de Owen." % pts.name())
        areas = json.loads(pts.customProperty("owen_exactitud"))
        counts, pending, unseen = {}, 0, 0
        for f in pts.getFeatures():
            real = "" if f["real"] is None or str(f["real"]) == "NULL" else str(f["real"]).strip()
            if not real:
                pending += 1
            elif real == tr(NOT_SEEN) or real not in areas:
                unseen += 1
            else:
                counts.setdefault(f["mapa"], {}).setdefault(real, 0)
                counts[f["mapa"]][real] += 1
        try:
            r = change.accuracy(counts, areas)
        except change.ChangeError as exc:
            raise ToolError("%s Quedan %d por revisar." % (exc, pending))
        lines = ["Exactitud global: %.0f %% ± %.0f %% con %d puntos revisados." % (100 * r["global"][0], 100 * r["global"][1], r["n"])]
        pct = lambda v: "—" if v is None else "%.0f %%" % (100 * v)  # noqa: E731
        rows = []
        for name, c in sorted(r["clases"].items(), key=lambda kv: -kv[1]["area"]):
            lines.append("- %s: acierta %s, encuentra %s, superficie corregida %s ± %s (el mapa decía %s)" % (
                name, pct(c["usuario"]), pct(c["productor"]), rkit.fmt_ha(c["area"]), rkit.fmt_ha(c["margen"]), rkit.fmt_ha(c["mapa"])))
            rows.append([name, c["puntos"], c["usuario"], c["productor"], c["mapa"], c["area"], c["margen"]])
        lines.append("«Acierta» es cuánto de lo que marca el mapa es cierto. «Encuentra» es cuánto de lo real aparece en el mapa.")
        if pending:
            lines.append("Quedan %d puntos por revisar." % pending)
        if unseen:
            lines.append("No conté %d puntos que no se alcanzan a ver." % unseen)
        missing = [k for k in areas if sum(counts.get(k, {}).values()) < 2]
        if missing:
            lines.append("Sin puntos suficientes en: %s. Sus superficies no entraron en la cuenta." % ", ".join(missing))
        if r["n"] < 30:
            lines.append("Son pocos puntos: toma el resultado como una idea, no como una medida.")
        path = os.path.join(os.path.dirname(rkit.source_path(pts)), "exactitud.csv")
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow([tr(h) for h in ("Clase", "puntos", "exactitud del usuario", "exactitud del productor", "ha en el mapa", "ha corregidas", "± ha (95 %)")])
            w.writerows([[round(v, 4) if isinstance(v, float) else "" if v is None else v for v in row] for row in rows])
        return {"message": "\n".join(lines), "path": path, "overall": round(r["global"][0], 4), "margin": round(r["global"][1], 4)}


