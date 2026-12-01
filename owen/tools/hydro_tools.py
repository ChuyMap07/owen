"""Hidrología con el MDE: delimitar cuencas (todas las subcuencas o la de un punto de salida) y la red de
drenaje, con GRASS (r.watershed, r.water.outlet, r.stream.extract), que viene con QGIS."""

import math
import os
import tempfile

from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFillSymbol,
                       QgsLineSymbol, QgsPointXY, QgsProject, QgsRasterLayer, QgsVectorLayer)

from ..core.text import normalize
from .registry import RISK_EDIT, Param, ToolError


def _grass(name):
    reg = QgsApplication.processingRegistry()
    for prov in ("grass", "grass7"):
        if reg.algorithmById("%s:%s" % (prov, name)) is not None:
            return "%s:%s" % (prov, name)
    raise ToolError("Para delimitar cuencas hace falta GRASS (viene con QGIS en Windows con OSGeo4W o el "
                    "instalador oficial). Actívalo en Complementos › GRASS / Procesos › Opciones › Proveedores.")


def register(qtools):
    reg = qtools.registry

    def project():
        return QgsProject.instance()

    def _tmp(suffix):
        fd, path = tempfile.mkstemp(prefix="owen_cuenca_", suffix=suffix)
        os.close(fd)
        os.remove(path)
        return path

    def _run(alg, params):
        import processing
        try:
            return processing.run(alg, params)
        except Exception as exc:  # noqa: BLE001
            raise ToolError("%s falló: %s" % (alg, str(exc)[:300]))

    def _outlet_points(outlet, crs):
        """Puntos de salida: «x,y» (en el SRC del MDE o lat/lon) o una capa de puntos (seleccionados o todos)."""
        text = str(outlet).strip()
        nums = text.replace(";", ",").split(",")
        if len(nums) == 2:
            try:
                x, y = float(nums[0]), float(nums[1])
            except ValueError:
                x = y = None
            if x is not None:
                if abs(x) <= 90 and abs(y) <= 180 and not crs.isGeographic() and abs(y) > abs(x):
                    x, y = y, x      # «lat, lon»
                if abs(x) <= 180 and abs(y) <= 90 and not crs.isGeographic():
                    tr = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), crs, project())
                    p = tr.transform(QgsPointXY(x, y))
                    return [(p.x(), p.y(), "%.5f, %.5f" % (y, x))]
                return [(x, y, "%.1f, %.1f" % (x, y))]
        lyr = qtools.resolve_layer(text, vector=True)
        feats = list(lyr.getSelectedFeatures()) or list(lyr.getFeatures())
        if not feats:
            raise ToolError("La capa '%s' no tiene puntos." % lyr.name())
        if len(feats) > 20:
            raise ToolError("'%s' tiene %d puntos; selecciona los de salida (hasta 20)." % (lyr.name(), len(feats)))
        tr = QgsCoordinateTransform(lyr.crs(), crs, project())
        out = []
        for f in feats:
            p = tr.transform(f.geometry().centroid().asPoint())
            raw = next((f[n] for n in lyr.fields().names()
                        if normalize(n).startswith(("nom", "name", "id", "clave"))), f.id())
            label = str(int(raw)) if isinstance(raw, float) and raw.is_integer() else str(raw)
            if label.replace(".", "").isdigit():
                label = "%s %s" % (lyr.name(), label)
            out.append((p.x(), p.y(), label))
        return out

    def _snap(acc_path, x, y, radius_cells):
        """Mueve el punto a la celda con más acumulación cerca (si no, la cuenca sale diminuta)."""
        from osgeo import gdal
        ds = gdal.Open(acc_path)
        gt = ds.GetGeoTransform()
        band = ds.GetRasterBand(1)
        col, row = int((x - gt[0]) / gt[1]), int((y - gt[3]) / gt[5])
        r = radius_cells
        c0, r0 = max(0, col - r), max(0, row - r)
        c1, r1 = min(ds.RasterXSize, col + r + 1), min(ds.RasterYSize, row + r + 1)
        if c1 <= c0 or r1 <= r0:
            raise ToolError("El punto de salida (%.1f, %.1f) cae fuera del MDE." % (x, y))
        arr = band.ReadAsArray(c0, r0, c1 - c0, r1 - r0)
        import numpy as np
        a = np.abs(np.nan_to_num(arr.astype("float64")))
        i, j = np.unravel_index(int(np.argmax(a)), a.shape)
        sx, sy = gt[0] + (c0 + j + 0.5) * gt[1], gt[3] + (r0 + i + 0.5) * gt[5]
        return sx, sy, math.hypot(sx - x, sy - y), float(a[i, j])

    def _polygons(raster_path, name, field="cuenca"):
        out = _tmp(".gpkg")
        _run("gdal:polygonize", {"INPUT": raster_path, "BAND": 1, "FIELD": field, "EIGHT_CONNECTEDNESS": False,
                                 "OUTPUT": out})
        dis = _tmp(".gpkg")
        _run("native:dissolve", {"INPUT": out, "FIELD": [field], "OUTPUT": dis})
        lyr = QgsVectorLayer(dis, name, "ogr")
        if not lyr.isValid() or lyr.featureCount() == 0:
            raise ToolError("No pude convertir las cuencas a polígonos.")
        return lyr

    def _add(lyr, style):
        if style == "basin":
            lyr.setRenderer(lyr.renderer().clone())
            sym = QgsFillSymbol.createSimple({"color": "255,255,255,0", "outline_color": "#c0392b",
                                              "outline_width": "0.6"})
            lyr.renderer().setSymbol(sym) if hasattr(lyr.renderer(), "setSymbol") else None
        elif style == "stream":
            sym = QgsLineSymbol.createSimple({"color": "#1f78b4", "width": "0.45"})
            lyr.renderer().setSymbol(sym) if hasattr(lyr.renderer(), "setSymbol") else None
        project().addMapLayer(lyr)
        qtools.mark_result(lyr)
        return lyr.id()

    @reg.tool("delineate_watersheds",
              "Delimita cuencas con el MDE (GRASS r.watershed). Sin punto de salida: todas las subcuencas y la red "
              "de drenaje. Con outlet (una capa de puntos o coordenadas «x,y» / «lat,lon»): la cuenca que drena a "
              "ese punto, con su área. threshold_km2 = área mínima de las subcuencas y de los cauces.",
              [Param("dem", "string", "ráster MDE"),
               Param("outlet", "string", "punto de salida: capa de puntos o coordenadas", required=False),
               Param("threshold_km2", "number", "área mínima de subcuenca/cauce en km² (por defecto ~1/200 del MDE)",
                     required=False),
               Param("streams", "boolean", "también la red de drenaje", required=False, default=True)],
              risk=RISK_EDIT, aliases={"mde": "dem", "layer": "dem", "raster": "dem", "punto": "outlet",
                                       "salida": "outlet", "pour_point": "outlet", "point": "outlet",
                                       "umbral": "threshold_km2", "threshold": "threshold_km2",
                                       "area_minima": "threshold_km2", "rios": "streams", "drenaje": "streams"})
    def delineate_watersheds(dem, outlet=None, threshold_km2=None, streams=True):
        lyr = qtools.resolve_layer(dem)
        if not isinstance(lyr, QgsRasterLayer):
            raise ToolError("'%s' no es un ráster (MDE)." % lyr.name())
        if lyr.crs().isGeographic():
            raise ToolError("El MDE '%s' está en grados (%s); para cuencas reproyéctalo a metros (UTM o EPSG:6372)."
                            % (lyr.name(), lyr.crs().authid()))
        px = abs(lyr.rasterUnitsPerPixelX() * lyr.rasterUnitsPerPixelY())
        total_km2 = lyr.width() * lyr.height() * px / 1e6
        thr = float(threshold_km2) if threshold_km2 not in (None, "") else max(total_km2 / 200.0, 50 * px / 1e6)
        cells = max(10, int(round(thr * 1e6 / px)))
        src = lyr.source()
        acc, drain, basin, stream_r = _tmp(".tif"), _tmp(".tif"), _tmp(".tif"), _tmp(".tif")
        _run(_grass("r.watershed"), {"elevation": src, "threshold": cells, "-s": True, "accumulation": acc,
                                     "drainage": drain, "basin": basin, "stream": stream_r,
                                     "GRASS_REGION_PARAMETER": lyr.extent(), "GRASS_REGION_CELLSIZE_PARAMETER": 0})
        ids, notes = [], []
        if streams and project().mapLayersByName("Red de drenaje de %s" % lyr.name()):
            streams = False      # ya está en el proyecto (de una corrida anterior)
        if streams:
            sv = _tmp(".gpkg")
            try:
                _run(_grass("r.stream.extract"), {"elevation": src, "threshold": cells, "stream_vector": sv,
                                                  "GRASS_REGION_PARAMETER": lyr.extent(),
                                                  "GRASS_OUTPUT_TYPE_PARAMETER": 2})
                sl = QgsVectorLayer(sv, "Red de drenaje de %s" % lyr.name(), "ogr")
                if sl.isValid() and sl.featureCount():
                    ids.append(_add(sl, "stream"))
                    km = sum(f.geometry().length() for f in sl.getFeatures()) / 1000.0
                    notes.append("red de drenaje de %.1f km" % km)
            except ToolError as exc:
                notes.append("no pude extraer los cauces (%s)" % str(exc)[:80])
        if outlet:
            pts = _outlet_points(outlet, lyr.crs())
            msgs = []
            for x, y, label in pts:
                sx, sy, moved, _a = _snap(acc, x, y, radius_cells=max(3, int(150 / math.sqrt(px))))
                out_r = _tmp(".tif")
                _run(_grass("r.water.outlet"), {"input": drain, "coordinates": "%f,%f [%s]" % (
                    sx, sy, lyr.crs().authid()), "output": out_r, "GRASS_REGION_PARAMETER": lyr.extent(),
                    "GRASS_REGION_CELLSIZE_PARAMETER": 0})
                poly = _polygons(out_r, "Cuenca de %s" % label)
                feats = list(poly.getFeatures())
                area = sum(f.geometry().area() for f in feats) / 1e6
                per = sum(f.geometry().length() for f in feats) / 1000.0
                ids.append(_add(poly, "basin"))
                msgs.append("'%s': %.2f km², perímetro %.2f km%s" % (
                    poly.name(), area, per, " (moví la salida %.0f m al cauce más cercano)" % moved
                    if moved > 1 else ""))
            msg = "Delimité %s: %s." % ("la cuenca" if len(msgs) == 1 else "%d cuencas" % len(msgs),
                                        "; ".join(msgs))
        else:
            poly = _polygons(basin, "Subcuencas de %s" % lyr.name())
            ids.append(_add(poly, "basin"))
            msg = "Delimité %d subcuenca(s) de '%s' (área mínima %.2f km²): '%s'." % (
                poly.featureCount(), lyr.name(), thr, poly.name())
        if notes:
            msg += " También: %s." % "; ".join(notes)
        qtools._push_undo("cuencas", lambda: project().removeMapLayers(ids))
        return {"message": msg, "layer_ids": ids}
