"""Terreno e hidrología para clases de cartografía: pendientes por categorías, depresiones, dirección y
acumulación de flujo, red de drenaje con orden de Strahler, cauce principal, morfometría de la cuenca (área,
perímetro, Gravelius, forma, relieve, densidad de drenaje) y curva hipsométrica (área entre curvas, normalizada,
integral hipsométrica). Usa GRASS (viene con QGIS) donde hace falta."""

import math
import os
import tempfile

from qgis.core import (QgsCategorizedSymbolRenderer, QgsCoordinateTransform, QgsFeature, QgsField, QgsGeometry,
                       QgsGraduatedSymbolRenderer, QgsLineSymbol, QgsPointXY, QgsProject, QgsRasterLayer,
                       QgsRendererCategory, QgsRendererRange, QgsVectorLayer, QgsWkbTypes)

from ..core.text import normalize
from .hydro_tools import _grass
from .registry import RISK_EDIT, RISK_READ, Param, ToolError

SLOPE_BREAKS = [0, 2, 5, 10, 15, 25, 35, 90]          # grados (clases usuales en geomorfología)
SLOPE_NAMES = ["Plano", "Ligera", "Moderada", "Fuerte", "Muy fuerte", "Escarpada", "Muy escarpada"]
SLOPE_COLORS = ["#1a9850", "#66bd63", "#d9ef8b", "#fee08b", "#fdae61", "#f46d43", "#a50026"]
ORDER_BLUES = ["#c6dbef", "#9ecae1", "#6baed6", "#4292c6", "#2171b5", "#08519c", "#08306b", "#041f4a"]


def _field_type(kind):
    try:
        from qgis.PyQt.QtCore import QVariant
        return {"int": QVariant.Int, "double": QVariant.Double, "str": QVariant.String}[kind]
    except (ImportError, AttributeError):
        from qgis.PyQt.QtCore import QMetaType
        return {"int": QMetaType.Type.Int, "double": QMetaType.Type.Double, "str": QMetaType.Type.QString}[kind]


def register(qtools):
    reg = qtools.registry

    def project():
        return QgsProject.instance()

    def _tmp(suffix, prefix="owen_terreno_"):
        fd, path = tempfile.mkstemp(prefix=prefix, suffix=suffix)
        os.close(fd)
        os.remove(path)
        return path

    def _run(alg, params):
        import processing
        try:
            return processing.run(alg, params)
        except Exception as exc:  # noqa: BLE001
            raise ToolError("%s falló: %s" % (alg, str(exc)[:300]))

    def _raster(ref):
        lyr = qtools.resolve_layer(ref)
        if not isinstance(lyr, QgsRasterLayer):
            raise ToolError("'%s' no es un ráster." % lyr.name())
        return lyr

    def _metric(lyr):
        if lyr.crs().isGeographic():
            raise ToolError("'%s' está en grados (%s); para medir en metros reproyéctala a UTM o EPSG:6372."
                            % (lyr.name(), lyr.crs().authid()))

    def _add(lyr, mark=True):
        project().addMapLayer(lyr)
        if mark:
            qtools.mark_result(lyr)
        return lyr.id()

    def _read(path):
        from osgeo import gdal
        import numpy as np
        ds = gdal.Open(path)
        band = ds.GetRasterBand(1)
        arr = band.ReadAsArray().astype("float64")
        nod = band.GetNoDataValue()
        if nod is not None:
            arr[arr == nod] = np.nan
        return ds, arr

    def _write_like(ds, arr, path, nodata=-9999, dtype=None):
        from osgeo import gdal
        import numpy as np
        drv = gdal.GetDriverByName("GTiff")
        dt = dtype or gdal.GDT_Float32
        out = drv.Create(path, ds.RasterXSize, ds.RasterYSize, 1, dt, ["COMPRESS=DEFLATE"])
        out.SetGeoTransform(ds.GetGeoTransform())
        out.SetProjection(ds.GetProjection())
        b = out.GetRasterBand(1)
        a = np.where(np.isnan(arr), nodata, arr)
        b.WriteArray(a)
        b.SetNoDataValue(nodata)
        out.FlushCache()
        out = None
        return path

    def _paletted(lyr, values, labels, colors):
        from qgis.core import QgsPalettedRasterRenderer
        from qgis.PyQt.QtGui import QColor
        classes = [QgsPalettedRasterRenderer.Class(v, QColor(c), lab) for v, lab, c in zip(values, labels, colors)]
        lyr.setRenderer(QgsPalettedRasterRenderer(lyr.dataProvider(), 1, classes))
        lyr.triggerRepaint()

    def _ramp(lyr, colors, log=False):
        from qgis.core import (QgsColorRampShader, QgsRasterShader, QgsSingleBandPseudoColorRenderer)
        from qgis.PyQt.QtGui import QColor
        stats = lyr.dataProvider().bandStatistics(1)
        lo, hi = stats.minimumValue, stats.maximumValue
        if log:
            hi = max(lo + 1, min(hi, stats.mean + 3 * stats.stdDev))
        items = []
        for i, c in enumerate(colors):
            f = i / float(len(colors) - 1)
            v = lo + (hi - lo) * (f ** 3 if log else f)
            items.append(QgsColorRampShader.ColorRampItem(v, QColor(c), "%.4g" % v))
        fn = QgsColorRampShader(lo, hi)
        fn.setColorRampType(getattr(QgsColorRampShader, "Interpolated", None) or QgsColorRampShader.Type.Interpolated)
        fn.setColorRampItemList(items)
        sh = QgsRasterShader()
        sh.setRasterShaderFunction(fn)
        lyr.setRenderer(QgsSingleBandPseudoColorRenderer(lyr.dataProvider(), 1, sh))
        lyr.triggerRepaint()

    def _slope_path(lyr):
        """Ráster de pendiente en grados: el mismo si ya es de pendiente, si no se calcula del MDE."""
        if normalize(lyr.name()).startswith(("pendiente", "slope")):
            return lyr.source(), False
        out = _tmp(".tif")
        _run("native:slope", {"INPUT": lyr, "Z_FACTOR": 1, "OUTPUT": out})
        return out, True

    # ------------------------------------------------------------------ pendientes por categorías
    @reg.tool("reclassify_slope",
              "Clasifica las pendientes en categorías (grados o porcentaje) y mide el área de cada una. Sirve "
              "con el MDE (calcula la pendiente) o con un ráster de pendiente. breaks: límites de clase, p. ej. "
              "'25' (≤25 / >25) o '0,5,15,25,45'; vacío = clases usuales (plano a muy escarpado).",
              [Param("dem", "string", "MDE o ráster de pendiente"),
               Param("breaks", "string", "límites de clase separados por comas (vacío = usuales)", required=False),
               Param("unit", "string", "grados o porcentaje", required=False, default="grados")],
              risk=RISK_EDIT, aliases={"layer": "dem", "slope": "dem", "raster": "dem", "limites": "breaks",
                                       "clases": "breaks", "umbral": "breaks", "unidad": "unit"})
    def reclassify_slope(dem, breaks=None, unit="grados"):
        import numpy as np
        lyr = _raster(dem)
        src, _computed = _slope_path(lyr)
        ds, slope = _read(src)
        percent = normalize(str(unit or "")).startswith(("porc", "%", "perc"))
        if percent:
            slope = np.tan(np.radians(slope)) * 100.0
        if breaks not in (None, ""):
            cuts = sorted({float(b) for b in str(breaks).replace(";", ",").split(",") if b.strip()})
            top = 1000.0 if percent else 90.0
            edges = [0.0] + [c for c in cuts if 0 < c < top] + [top]
            names = []
            for i in range(len(edges) - 1):
                if i == len(edges) - 2:
                    names.append("> %g%s" % (edges[i], "%" if percent else "°"))
                elif i == 0:
                    names.append("≤ %g%s" % (edges[1], "%" if percent else "°"))
                else:
                    names.append("%g–%g%s" % (edges[i], edges[i + 1], "%" if percent else "°"))
            palette = SLOPE_COLORS if len(names) == 7 else [
                SLOPE_COLORS[min(6, int(round(i * 6.0 / max(1, len(names) - 1))))] for i in range(len(names))]
        else:
            edges = SLOPE_BREAKS if not percent else [0, 3.5, 8.7, 17.6, 26.8, 46.6, 70, 1000]
            names = ["%s (%g–%g%s)" % (n, edges[i], edges[i + 1], "%" if percent else "°") if i < 6
                     else "%s (> %g%s)" % (n, edges[i], "%" if percent else "°") for i, n in enumerate(SLOPE_NAMES)]
            palette = SLOPE_COLORS
        cls = np.full(slope.shape, np.nan)
        for i in range(len(edges) - 1):
            m = (slope >= edges[i]) & (slope < edges[i + 1]) if i < len(edges) - 2 else (slope >= edges[i])
            cls[m] = i + 1
        from osgeo import gdal
        out = _write_like(ds, cls, _tmp(".tif"), nodata=0, dtype=gdal.GDT_Byte)
        px = abs(ds.GetGeoTransform()[1] * ds.GetGeoTransform()[5])
        res = QgsRasterLayer(out, "Pendiente por clases de %s" % lyr.name())
        _paletted(res, list(range(1, len(names) + 1)), names, palette)
        _add(res)
        total = np.count_nonzero(~np.isnan(cls))
        lines = []
        for i, n in enumerate(names):
            cnt = int(np.count_nonzero(cls == i + 1))
            lines.append("Clase %s: %.2f km² (%.1f%%)" % (n, cnt * px / 1e6, 100.0 * cnt / total if total else 0))
        return {"message": "Clasifiqué la pendiente de '%s' en %d clases: '%s'.\n%s" % (
            lyr.name(), len(names), res.name(), "\n".join(lines)), "layer_id": res.id()}

    # ------------------------------------------------------------------ depresiones
    @reg.tool("find_depressions",
              "Identifica depresiones (sumideros, zonas cerradas que acumulan agua) del MDE: rellena el MDE "
              "(GRASS r.fill.dir) y mide la profundidad de cada depresión. Crea un ráster de profundidad y "
              "polígonos de las depresiones.",
              [Param("dem", "string", "MDE"),
               Param("min_depth", "number", "profundidad mínima en metros (por defecto 0.5)", required=False)],
              risk=RISK_EDIT, aliases={"layer": "dem", "mde": "dem", "profundidad": "min_depth"})
    def find_depressions(dem, min_depth=None):
        import numpy as np
        lyr = _raster(dem)
        _metric(lyr)
        filled = _tmp(".tif")
        _run(_grass("r.fill.dir"), {"input": lyr.source(), "format": 0, "output": filled,
                                    "direction": _tmp(".tif"), "areas": _tmp(".tif"),
                                    "GRASS_REGION_PARAMETER": lyr.extent(), "GRASS_REGION_CELLSIZE_PARAMETER": 0})
        ds0, z = _read(lyr.source())
        ds1, f = _read(filled)
        depth = f - z
        thr = float(min_depth) if min_depth not in (None, "") else 0.5
        depth[~(depth >= thr)] = np.nan
        out = _write_like(ds0, depth, _tmp(".tif"))
        res = QgsRasterLayer(out, "Depresiones de %s (profundidad m)" % lyr.name())
        _ramp(res, ["#deebf7", "#6baed6", "#08306b"])
        ids = [_add(res)]
        px = abs(ds0.GetGeoTransform()[1] * ds0.GetGeoTransform()[5])
        cells = int(np.count_nonzero(~np.isnan(depth)))
        msg = "Encontré %.3f km² en depresiones de al menos %g m (máxima %.2f m): '%s'." % (
            cells * px / 1e6, thr, float(np.nanmax(depth)) if cells else 0, res.name())
        if cells:
            from osgeo import gdal
            mask = np.where(np.isnan(depth), 0, 1).astype("uint8")
            mpath = _write_like(ds0, np.where(mask == 1, 1, np.nan), _tmp(".tif"), nodata=0, dtype=gdal.GDT_Byte)
            vpath = _tmp(".gpkg")
            _run("gdal:polygonize", {"INPUT": mpath, "BAND": 1, "FIELD": "dep", "EIGHT_CONNECTEDNESS": True,
                                     "OUTPUT": vpath})
            poly = QgsVectorLayer(vpath, "Depresiones de %s" % lyr.name(), "ogr")
            if poly.isValid():
                ids.append(_add(poly))
                msg += " Son %d depresiones (polígonos)." % poly.featureCount()
        qtools._push_undo("depresiones", lambda: project().removeMapLayers(ids))
        return {"message": msg, "layer_ids": ids}

    # ------------------------------------------------------------------ dirección y acumulación
    @reg.tool("flow_accumulation",
              "Calcula la dirección de flujo y la acumulación de flujo del MDE (GRASS r.watershed, D8/MFD). La "
              "acumulación muestra por dónde escurre el agua (los cauces tienen valores altos).",
              [Param("dem", "string", "MDE")],
              risk=RISK_EDIT, aliases={"layer": "dem", "mde": "dem"})
    def flow_accumulation(dem):
        import numpy as np
        lyr = _raster(dem)
        _metric(lyr)
        acc, drain = _tmp(".tif"), _tmp(".tif")
        _run(_grass("r.watershed"), {"elevation": lyr.source(), "-s": True, "accumulation": acc, "drainage": drain,
                                     "GRASS_REGION_PARAMETER": lyr.extent(), "GRASS_REGION_CELLSIZE_PARAMETER": 0})
        ds, a = _read(acc)
        a = np.log10(np.abs(a) + 1)          # escala logarítmica: así se ven los cauces
        logp = _write_like(ds, a, _tmp(".tif"))
        la = QgsRasterLayer(logp, "Acumulación de flujo de %s (log10 celdas)" % lyr.name())
        _ramp(la, ["#ffffff", "#c6dbef", "#4292c6", "#08306b"])
        ld = QgsRasterLayer(drain, "Dirección de flujo de %s" % lyr.name())
        from qgis.core import QgsPalettedRasterRenderer
        from qgis.PyQt.QtGui import QColor
        dirs = [("NE", "#e41a1c"), ("N", "#377eb8"), ("NO", "#4daf4a"), ("O", "#984ea3"), ("SO", "#ff7f00"),
                ("S", "#ffff33"), ("SE", "#a65628"), ("E", "#f781bf")]
        ld.setRenderer(QgsPalettedRasterRenderer(ld.dataProvider(), 1, [
            QgsPalettedRasterRenderer.Class(i + 1, QColor(c), n) for i, (n, c) in enumerate(dirs)]))
        ids = [_add(ld), _add(la)]
        qtools._push_undo("flujo", lambda: project().removeMapLayers(ids))
        return {"message": "Calculé la dirección de flujo ('%s', 8 direcciones) y la acumulación de flujo ('%s', en "
                           "escala logarítmica: los valores altos son los cauces)." % (ld.name(), la.name()),
                "layer_ids": ids}

    # ------------------------------------------------------------------ Strahler
    def _endpoints(geom):
        parts = geom.asMultiPolyline() if geom.isMultipart() else [geom.asPolyline()]
        parts = [p for p in parts if len(p) >= 2]
        if not parts:
            return None
        return parts[0][0], parts[-1][-1]

    def _key(p, tol):
        return (round(p.x() / tol), round(p.y() / tol))

    def _strahler(lines, dem_layer=None, tol=1.0):
        """lines: [(fid, geom)]. Devuelve {fid: orden}, {fid: (inicio, fin)} orientados aguas abajo."""
        ends = {}
        sampler = None
        if dem_layer is not None:
            prov = dem_layer.dataProvider()

            def sampler(pt):
                v, ok = prov.sample(pt, 1)
                return v if ok else None
        for fid, g in lines:
            e = _endpoints(g)
            if e is None:
                continue
            a, b = e
            if sampler:
                za, zb = sampler(a), sampler(b)
                if za is not None and zb is not None and za < zb:
                    a, b = b, a
            ends[fid] = (a, b)
        if sampler is None:   # sin MDE: la salida es el extremo final que no es inicio de otro tramo
            pass
        starts = {}
        for fid, (a, b) in ends.items():
            starts.setdefault(_key(a, tol), []).append(fid)
        upstream = {fid: [] for fid in ends}
        for fid, (a, b) in ends.items():
            for down in starts.get(_key(b, tol), []):
                if down != fid:
                    upstream[down].append(fid)
        order = {}

        def calc(fid, depth=0):
            if fid in order:
                return order[fid]
            if depth > 5000:
                return 1
            ups = [calc(u, depth + 1) for u in upstream[fid]]
            if not ups:
                o = 1
            else:
                m = max(ups)
                o = m + 1 if ups.count(m) >= 2 else m
            order[fid] = o
            return o
        import sys
        old = sys.getrecursionlimit()
        sys.setrecursionlimit(max(old, 20000))
        try:
            for fid in ends:
                calc(fid)
        finally:
            sys.setrecursionlimit(old)
        return order, ends, upstream

    def _style_orders(lyr, field, max_order):
        ranges = []
        for o in range(1, max_order + 1):
            sym = QgsLineSymbol.createSimple({"color": ORDER_BLUES[min(o - 1, len(ORDER_BLUES) - 1)],
                                              "width": "%.2f" % (0.2 + 0.35 * (o - 1)), "capstyle": "round"})
            ranges.append(QgsRendererRange(o - 0.5, o + 0.5, sym, "Orden %d" % o))
        r = QgsGraduatedSymbolRenderer(field, ranges)
        lyr.setRenderer(r)
        lyr.triggerRepaint()

    @reg.tool("stream_order",
              "Clasifica una red de ríos por el ORDEN DE STRAHLER y le pone simbología (grosor y azul según el "
              "orden). Sirve con una capa de ríos (líneas) —con el MDE se orienta aguas abajo— o, si no hay, "
              "extrae la red del MDE. Crea una capa nueva con el campo 'strahler'.",
              [Param("layer", "string", "capa de ríos (líneas); vacío = la extraigo del MDE", required=False),
               Param("dem", "string", "MDE para orientar los tramos o extraer la red", required=False),
               Param("threshold_km2", "number", "área mínima de cauce al extraer del MDE", required=False)],
              risk=RISK_EDIT, aliases={"rivers": "layer", "rios": "layer", "streams": "layer", "mde": "dem",
                                       "umbral": "threshold_km2"})
    def stream_order(layer=None, dem=None, threshold_km2=None):
        dem_l = _raster(dem) if dem else None
        if layer:
            src = qtools.resolve_layer(layer, vector=True)
        else:
            if dem_l is None:
                raise ToolError("Dime la capa de ríos o el MDE para extraer la red.")
            _metric(dem_l)
            px = abs(dem_l.rasterUnitsPerPixelX() * dem_l.rasterUnitsPerPixelY())
            total = dem_l.width() * dem_l.height() * px / 1e6
            thr = float(threshold_km2) if threshold_km2 not in (None, "") else max(total / 200.0, 50 * px / 1e6)
            sv = _tmp(".gpkg")
            _run(_grass("r.stream.extract"), {"elevation": dem_l.source(), "threshold": max(10, int(thr * 1e6 / px)),
                                              "stream_vector": sv, "GRASS_REGION_PARAMETER": dem_l.extent(),
                                              "GRASS_OUTPUT_TYPE_PARAMETER": 2})
            src = QgsVectorLayer(sv, "Red de drenaje de %s" % dem_l.name(), "ogr")
            if not src.isValid() or not src.featureCount():
                raise ToolError("No pude extraer la red de drenaje del MDE.")
        if QgsWkbTypes.geometryType(src.wkbType()) != QgsWkbTypes.geometryType(QgsWkbTypes.LineString):
            raise ToolError("'%s' no es de líneas." % src.name())
        if dem_l is not None and dem_l.crs() != src.crs():
            dem_l = None     # no se puede muestrear sin transformar; se usa el sentido digitalizado
        tol = 1e-6 if src.crs().isGeographic() else 0.5
        lines = [(f.id(), f.geometry()) for f in src.getFeatures() if f.hasGeometry()]
        order, ends, upstream = _strahler(lines, dem_l, tol)
        wkb = QgsWkbTypes.displayString(src.wkbType())
        out = QgsVectorLayer("%s?crs=%s" % (wkb, src.crs().authid()), "%s (Strahler)" % src.name(), "memory")
        flds = src.fields().toList() + [QgsField("strahler", _field_type("int")),
                                       QgsField("long_km", _field_type("double"))]
        out.dataProvider().addAttributes(flds)
        out.updateFields()
        feats = []
        for f in src.getFeatures():
            nf = QgsFeature(out.fields())
            nf.setGeometry(f.geometry())
            nf.setAttributes(f.attributes() + [order.get(f.id(), 1), round(f.geometry().length() / 1000.0, 3)])
            feats.append(nf)
        out.dataProvider().addFeatures(feats)
        mx = max(order.values()) if order else 1
        _style_orders(out, "strahler", mx)
        ids = [_add(out)]
        counts = {}
        lens = {}
        for f in out.getFeatures():
            counts[f["strahler"]] = counts.get(f["strahler"], 0) + 1
            lens[f["strahler"]] = lens.get(f["strahler"], 0) + f["long_km"]
        table = " ".join("Orden %d: %d tramos, %.2f km." % (o, counts[o], lens[o]) for o in sorted(counts))
        bif = []
        for o in range(1, mx):
            if counts.get(o + 1):
                bif.append(counts.get(o, 0) / float(counts[o + 1]))
        msg = "Clasifiqué '%s' por orden de Strahler (máximo %d): '%s'. %s" % (src.name(), mx, out.name(), table)
        if bif:
            msg += " Relación de bifurcación media: %.2f." % (sum(bif) / len(bif))
        if dem_l is None and layer:
            msg += " Ojo: sin MDE usé el sentido en que están digitalizados los ríos; si alguno quedó al revés, " \
                   "dame también el MDE."
        qtools._push_undo("Strahler", lambda: project().removeMapLayers(ids))
        return {"message": msg, "layer_id": out.id()}

    # ------------------------------------------------------------------ cauce principal
    @reg.tool("main_channel",
              "Identifica el CAUCE PRINCIPAL (el recorrido más largo desde la cabecera hasta la salida) de una red "
              "de ríos, opcionalmente dentro de una cuenca, con su longitud y pendiente media (con el MDE).",
              [Param("layer", "string", "capa de ríos (líneas); vacío = la extraigo del MDE", required=False),
               Param("dem", "string", "MDE", required=False),
               Param("basin", "string", "cuenca (polígono) para limitar la red", required=False)],
              risk=RISK_EDIT, aliases={"rivers": "layer", "rios": "layer", "streams": "layer", "mde": "dem",
                                       "cuenca": "basin"})
    def main_channel(layer=None, dem=None, basin=None):
        dem_l = _raster(dem) if dem else None
        if layer:
            src = qtools.resolve_layer(layer, vector=True)
        else:
            res = stream_order(None, dem)
            src = project().mapLayer(res["layer_id"])
        if basin:
            b = qtools.resolve_layer(basin, vector=True)
            clipped = _run("native:clip", {"INPUT": src, "OVERLAY": b, "OUTPUT": "memory:"})["OUTPUT"]
            src_use = clipped
        else:
            src_use = src
        if dem_l is not None and dem_l.crs() != src_use.crs():
            dem_l = None
        tol = 1e-6 if src_use.crs().isGeographic() else 0.5
        geoms = {f.id(): f.geometry() for f in src_use.getFeatures() if f.hasGeometry()}
        order, ends, upstream = _strahler(list(geoms.items()), dem_l, tol)
        starts = {}
        for fid, (a, b) in ends.items():
            starts.setdefault(_key(a, tol), []).append(fid)
        outlets = [fid for fid, (a, b) in ends.items() if not [d for d in starts.get(_key(b, tol), []) if d != fid]]
        if not outlets:
            raise ToolError("No encontré la salida de la red (¿es un circuito cerrado?).")
        best_len = {}

        def longest(fid, depth=0):
            if fid in best_len:
                return best_len[fid]
            own = geoms[fid].length()
            ups = [longest(u, depth + 1) for u in upstream[fid]] if depth < 5000 else []
            best = max(ups, key=lambda t: t[0]) if ups else (0.0, [])
            best_len[fid] = (own + best[0], [fid] + best[1])
            return best_len[fid]
        import sys
        old = sys.getrecursionlimit()
        sys.setrecursionlimit(max(old, 20000))
        try:
            length, path = max((longest(o) for o in outlets), key=lambda t: t[0])
        finally:
            sys.setrecursionlimit(old)
        geom = QgsGeometry.collectGeometry([geoms[f] for f in path])
        merged = geom.mergeLines()
        out = QgsVectorLayer("MultiLineString?crs=%s" % src_use.crs().authid(), "Cauce principal", "memory")
        out.dataProvider().addAttributes([QgsField("long_km", _field_type("double")),
                                          QgsField("pend_pct", _field_type("double"))])
        out.updateFields()
        slope_txt = ""
        pend = None
        if dem_l is not None:
            a = ends[path[-1]][0]
            b = ends[path[0]][1]
            prov = dem_l.dataProvider()
            za, oka = prov.sample(a, 1)
            zb, okb = prov.sample(b, 1)
            if oka and okb and length > 0:
                pend = (za - zb) / length * 100.0
                slope_txt = ", desnivel %.1f m, pendiente media %.2f%%" % (za - zb, pend)
        f = QgsFeature(out.fields())
        f.setGeometry(merged if not merged.isEmpty() else geom)
        f.setAttributes([round(length / 1000.0, 3), round(pend, 3) if pend is not None else None])
        out.dataProvider().addFeatures([f])
        out.setRenderer(out.renderer().clone())
        out.renderer().setSymbol(QgsLineSymbol.createSimple({"color": "#d7191c", "width": "1.2"}))
        _add(out)
        qtools._push_undo("cauce principal", lambda: project().removeMapLayer(out.id()))
        return {"message": "El cauce principal mide %.2f km (%d tramos%s): 'Cauce principal'." % (
            length / 1000.0, len(path), slope_txt), "layer_id": out.id(), "length_km": length / 1000.0}

    # ------------------------------------------------------------------ morfometría
    @reg.tool("basin_morphometry",
              "Morfometría de una cuenca: área, perímetro, índice de compacidad de Gravelius (Kc), relación de "
              "circularidad, factor de forma (con el cauce principal), elevaciones y relieve (con el MDE) y "
              "densidad de drenaje (con la red de ríos). Solo lectura: responde con una tabla.",
              [Param("basin", "string", "cuenca (polígono)"),
               Param("dem", "string", "MDE", required=False),
               Param("streams", "string", "red de ríos (líneas)", required=False)],
              risk=RISK_READ, aliases={"cuenca": "basin", "layer": "basin", "mde": "dem", "rivers": "streams",
                                       "rios": "streams"})
    def basin_morphometry(basin, dem=None, streams=None):
        b = qtools.resolve_layer(basin, vector=True)
        _metric(b)
        geom = QgsGeometry.unaryUnion([f.geometry() for f in b.getFeatures() if f.hasGeometry()])
        area = geom.area()
        from .basin_tools import perimeter
        per, smooth = perimeter(geom)
        a_km, p_km = area / 1e6, per / 1000.0
        kc = 0.282 * p_km / math.sqrt(a_km) if a_km > 0 else float("nan")
        rc = 4 * math.pi * area / (per ** 2) if per else float("nan")
        shape = "casi circular (respuesta rápida, picos de crecida altos)" if kc < 1.25 else \
            "oval redonda a oval oblonga" if kc < 1.5 else "alargada (crecidas más atenuadas)"
        rows = ["- Área: %.3f km²" % a_km, "- Perímetro: %.3f km" % p_km,
                "- Índice de compacidad de Gravelius (Kc): %.3f, forma %s" % (kc, shape),
                "- Relación de circularidad (Rc): %.3f" % rc]
        if dem:
            d = _raster(dem)
            if d.crs() == b.crs():
                clip = _tmp(".tif")
                v = QgsVectorLayer("MultiPolygon?crs=%s" % b.crs().authid(), "b", "memory")
                ff = QgsFeature()
                ff.setGeometry(geom)
                v.dataProvider().addFeatures([ff])
                _run("gdal:cliprasterbymasklayer", {"INPUT": d, "MASK": v, "CROP_TO_CUTLINE": True, "NODATA": -9999,
                                                    "KEEP_RESOLUTION": True, "OUTPUT": clip})
                import numpy as np
                _ds, z = _read(clip)
                zmin, zmax, zmean = float(np.nanmin(z)), float(np.nanmax(z)), float(np.nanmean(z))
                rows += ["- Elevación mínima: %.1f m" % zmin, "- Elevación máxima: %.1f m" % zmax,
                         "- Elevación media: %.1f m" % zmean, "- Relieve (desnivel): %.1f m" % (zmax - zmin),
                         "- Integral hipsométrica: %.3f" % ((zmean - zmin) / (zmax - zmin) if zmax > zmin else 0)]
        if streams:
            s = qtools.resolve_layer(streams, vector=True)
            inside = _run("native:clip", {"INPUT": s, "OVERLAY": b, "OUTPUT": "memory:"})["OUTPUT"]
            tr = QgsCoordinateTransform(inside.crs(), b.crs(), project())
            total = 0.0
            for f in inside.getFeatures():
                g = QgsGeometry(f.geometry())
                g.transform(tr)
                total += g.length()
            rows.append("- Longitud total de cauces: %.2f km" % (total / 1000.0))
            rows.append("- Densidad de drenaje: %.3f km/km²" % ((total / 1000.0) / a_km if a_km else 0))
            try:
                mc = main_channel(streams, dem, basin)
                L = mc["length_km"]
                rows.append("- Longitud del cauce principal: %.2f km" % L)
                rows.append("- Factor de forma (Horton, A/L²): %.3f" % (a_km / L ** 2 if L else 0))
            except ToolError:
                pass
        if smooth:
            rows.append("- El contorno viene de un ráster: medí el perímetro sin los escalones de las celdas.")
        text = "\n".join(rows)
        return {"message": "Morfometría de '%s':\n%s" % (b.name(), text)}

    # ------------------------------------------------------------------ curva hipsométrica
    @reg.tool("hypsometric_curve",
              "Curva hipsométrica de una cuenca con el MDE: área entre curvas cada cierto intervalo (p. ej. 50 m), "
              "área acumulada sobre cada cota, la curva normalizada (h/H contra a/A), la integral hipsométrica "
              "y su interpretación (cuenca joven, madura o vieja). Crea una tabla y la gráfica.",
              [Param("basin", "string", "cuenca (polígono)"),
               Param("dem", "string", "MDE"),
               Param("interval", "number", "intervalo entre curvas en metros (por defecto 50)", required=False),
               Param("normalize", "boolean", "también la curva normalizada", required=False, default=True)],
              risk=RISK_EDIT, aliases={"cuenca": "basin", "mde": "dem", "intervalo": "interval",
                                       "equidistancia": "interval", "normalizada": "normalize"})
    def hypsometric_curve(basin, dem, interval=None, normalize=True):
        import numpy as np
        b = qtools.resolve_layer(basin, vector=True)
        d = _raster(dem)
        _metric(d)
        step = float(interval) if interval not in (None, "") else 50.0
        clip = _tmp(".tif")
        _run("gdal:cliprasterbymasklayer", {"INPUT": d, "MASK": b, "CROP_TO_CUTLINE": True, "KEEP_RESOLUTION": True, "NODATA": -9999,
                                            "OUTPUT": clip})
        ds, z = _read(clip)
        z = z[~np.isnan(z)]
        if z.size == 0:
            raise ToolError("El MDE no cubre la cuenca '%s'." % b.name())
        px = abs(ds.GetGeoTransform()[1] * ds.GetGeoTransform()[5])
        zmin, zmax, zmean = float(z.min()), float(z.max()), float(z.mean())
        base = math.floor(zmin / step) * step
        edges = list(np.arange(base, zmax + step, step))
        if edges[-1] < zmax:
            edges.append(edges[-1] + step)
        total = z.size * px / 1e6
        rows = []
        above = total
        for lo, hi in zip(edges[:-1], edges[1:]):
            cnt = int(np.count_nonzero((z >= lo) & (z < hi))) if hi < edges[-1] else int(np.count_nonzero(z >= lo))
            a_km = cnt * px / 1e6
            rows.append((lo, hi, a_km, 100.0 * a_km / total, above, 100.0 * above / total))
            above -= a_km
        hi_int = (zmean - zmin) / (zmax - zmin) if zmax > zmin else 0.0
        stage = "joven (en desequilibrio, fase erosiva activa)" if hi_int > 0.6 else \
            "madura (en equilibrio)" if hi_int >= 0.35 else "vieja / senil (fase sedimentaria, de monadnock)"
        tbl = QgsVectorLayer("None", "Curva hipsométrica de %s" % b.name(), "memory")
        tbl.dataProvider().addAttributes([QgsField(n, _field_type("double")) for n in
                                          ("cota_desde", "cota_hasta", "area_km2", "area_pct", "area_sobre_km2",
                                           "area_sobre_pct", "h_rel", "a_rel")])
        tbl.updateFields()
        feats = []
        for lo, hi, a, ap, ab, abp in rows:
            f = QgsFeature(tbl.fields())
            f.setAttributes([lo, hi, round(a, 4), round(ap, 2), round(ab, 4), round(abp, 2),
                             round((lo - zmin) / (zmax - zmin), 4) if zmax > zmin else 0, round(ab / total, 4)])
            feats.append(f)
        tbl.dataProvider().addFeatures(feats)
        _add(tbl)
        img = _plot_hypso(rows, zmin, zmax, total, b.name(), bool(normalize))
        lines = ["Franja de %g a %g m: %.3f km² (%.1f%%)" % (lo, hi, a, ap) for lo, hi, a, ap, _ab, _abp in rows]
        msg = ("Curva hipsométrica de '%s' con curvas cada %g m (%d franjas, de %.0f a %.0f m). Integral "
               "hipsométrica: %.3f → cuenca %s. Tabla: '%s'.\nÁrea entre curvas:\n%s") % (
            b.name(), step, len(rows), zmin, zmax, hi_int, stage, tbl.name(), "\n".join(lines))
        out = {"message": msg, "layer_id": tbl.id()}
        if img:
            out["image"] = img
        return out

    def _plot_hypso(rows, zmin, zmax, total, name, normalized):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError:
            return None
        from ..core import settings
        folder = os.path.join(settings.data_dir(), "graficas")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "hipsometrica_%d.png" % int(__import__("time").time() * 1000))
        ncols = 2 if normalized else 1
        fig, axes = plt.subplots(1, ncols, figsize=(5.2 * ncols, 4.2), dpi=120)
        axes = axes if ncols == 2 else [axes]
        xs = [r[4] for r in rows] + [0.0]
        ys = [r[0] for r in rows] + [rows[-1][1]]
        axes[0].plot(xs, ys, color="#08519c", lw=2, marker="o", ms=3)
        axes[0].set_xlabel("Área sobre la cota (km²)")
        axes[0].set_ylabel("Altitud (m)")
        axes[0].set_title("Curva hipsométrica")
        axes[0].grid(alpha=.3)
        if normalized:
            xr = [x / total for x in xs]
            yr = [(y - zmin) / (zmax - zmin) if zmax > zmin else 0 for y in ys]
            axes[1].plot(xr, yr, color="#a50f15", lw=2)
            axes[1].plot([0, 1], [1, 0], color="#999999", lw=1, ls="--")
            axes[1].set_xlim(0, 1)
            axes[1].set_ylim(0, 1)
            axes[1].set_xlabel("a/A (área relativa)")
            axes[1].set_ylabel("h/H (altura relativa)")
            axes[1].set_title("Curva normalizada")
            axes[1].grid(alpha=.3)
        fig.suptitle(name, fontsize=10)
        fig.tight_layout()
        fig.savefig(path)
        plt.close(fig)
        return path

    return reg
