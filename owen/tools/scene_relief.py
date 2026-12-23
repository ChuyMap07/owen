"""Relieve con volumen para una escena 3D: terrazas apiladas (como una maqueta de cartón) y curvas de nivel gruesas a su altura.

Las dos salen del terreno de la escena, quedan como capas del proyecto en la carpeta de la escena y llevan su simbología 3D.
"""
import math
import os
from pathlib import Path

from ..core import symbol3d
from ..core.i18n import tr
from .registry import ToolError

GRID = 900                                   # celdas por lado para trazar: más sólo agrega vértices
KINDS = {"terrazas": "Terrazas", "curvas": "Curvas con volumen"}
_COLORS = ((0, "#5f8f62"), (.25, "#a3b873"), (.5, "#dcc98a"), (.75, "#b58a5e"), (1, "#f1ece4"))


def nice_interval(drop, classes=12):
    """Intervalo redondo para que salgan cerca de `classes` escalones."""
    raw = max(drop, 1e-6) / classes
    base = 10 ** math.floor(math.log10(raw))
    return next(base * k for k in (1, 2, 2.5, 5, 10) if raw <= base * k * 1.0001)


def _color(t):
    from qgis.PyQt.QtGui import QColor
    t = max(0.0, min(1.0, t))
    for (a, ca), (b, cb) in zip(_COLORS, _COLORS[1:]):
        if t <= b:
            f, p, q = (t - a) / (b - a), QColor(ca), QColor(cb)
            return QColor(*(round(x + (y - x) * f) for x, y in ((p.red(), q.red()), (p.green(), q.green()), (p.blue(), q.blue()))))
    return QColor(_COLORS[-1][1])


def _trace(dem, path, kind, interval, low, stop=None):
    """Traza las franjas o las curvas en un GeoPackage. Corre en otro hilo. → [altitudes]"""
    from osgeo import gdal, ogr, osr
    source = gdal.Open(str(dem))
    k = max(source.RasterXSize, source.RasterYSize) / GRID
    if k > 1:
        source = gdal.Translate("", source, format="MEM", width=round(source.RasterXSize / k), height=round(source.RasterYSize / k), resampleAlg="average")
    band = source.GetRasterBand(1)
    srs = osr.SpatialReference(wkt=source.GetProjection())
    flat = ogr.GetDriverByName("MEM" if ogr.GetDriverByName("MEM") else "Memory").CreateDataSource("x")
    terraces = kind == "terrazas"
    raw = flat.CreateLayer("x", srs, ogr.wkbMultiPolygon if terraces else ogr.wkbLineString)
    for name in ("id", "desde", "hasta"):
        raw.CreateField(ogr.FieldDefn(name, ogr.OFTInteger if name == "id" else ogr.OFTReal))
    fields = ["ELEV_FIELD_MIN=1", "ELEV_FIELD_MAX=2", "POLYGONIZE=YES"] if terraces else ["ELEV_FIELD=1"]
    base = math.floor(low / interval) * interval
    gdal.ContourGenerateEx(band, raw, options=["LEVEL_INTERVAL=%.12g" % interval, "LEVEL_BASE=%.12g" % base, "ID_FIELD=0"] + fields,
                           callback=(lambda *_: 0 if stop is not None and stop() else 1))
    out = ogr.GetDriverByName("GPKG").CreateDataSource(str(path))
    layer = out.CreateLayer(kind, srs, ogr.wkbMultiPolygon25D)
    for name in ("desde", "hasta", "altitud"):
        layer.CreateField(ogr.FieldDefn(name, ogr.OFTReal))
    layer.StartTransaction()
    gt = source.GetGeoTransform()
    cell, levels = abs(gt[1]), set()
    x0, y1, x1, y0 = gt[0], gt[3], gt[0] + gt[1] * source.RasterXSize, gt[3] + gt[5] * source.RasterYSize
    frame = ogr.CreateGeometryFromWkt("POLYGON((%r %r,%r %r,%r %r,%r %r,%r %r))" % (x0, y0, x1, y0, x1, y1, x0, y1, x0, y0))
    wide = max(x1 - x0, y1 - y0) / 700           # media cinta
    for f in raw:
        g = f.GetGeometryRef()
        if g is None or g.IsEmpty() or not terraces and g.Length() < 12 * cell:
            continue
        if terraces:
            start = math.floor(f.GetField(1) / interval + 1e-6) * interval
            end = start + interval               # la tapa va en la altitud más alta de la franja: el terreno queda adentro
            level, z = end, base
        else:
            # QGIS no aplica la exageración a la Z de las líneas y sí a la de los polígonos: la curva se guarda como cinta
            start = end = level = f.GetField(1)
            z = level - interval / 2             # se hunde medio intervalo para no quedar en el aire ladera abajo
            g = g.SimplifyPreserveTopology(cell * .2).Buffer(wide, 3)
            g = g.Intersection(frame) if g is not None else None
            if g is None or g.IsEmpty():
                continue
        g = ogr.ForceToMultiPolygon(g.Clone())
        g.Set3D(True)
        for part in range(g.GetGeometryCount()):
            piece = g.GetGeometryRef(part)
            for ring in [piece.GetGeometryRef(r) for r in range(piece.GetGeometryCount())]:
                for i in range(ring.GetPointCount()):
                    x, y = ring.GetPoint(i)[:2]
                    ring.SetPoint(i, x, y, z)
        new = ogr.Feature(layer.GetLayerDefn())
        for name, value in (("desde", start), ("hasta", end), ("altitud", level)):
            new.SetField(name, value)
        new.SetGeometry(g)
        layer.CreateFeature(new)
        levels.add(round(level, 6))
    layer.CommitTransaction()
    layer = out = raw = flat = None
    return sorted(levels), base


def make(scene, kind, interval=None):
    """La capa de terrazas o curvas de una escena (`scene.data`), con su simbología. → (capa, intervalo, cuántos escalones)"""
    from qgis.core import QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsSymbol, QgsVectorLayer
    from . import background
    from .scene_view import _edges
    d = scene.data
    _e, low, high = _edges(d["dem"])
    if high - low < 1:
        raise ToolError("El terreno de esta escena es casi plano: no hay relieve para %s." % ("terrazas" if kind == "terrazas" else "curvas"))
    step = float(interval) if interval else nice_interval(high - low)
    if not 0 < step < high - low:
        raise ToolError("El intervalo debe ser menor que el desnivel de la escena, que es de %.0f m." % (high - low))
    if (high - low) / step > symbol3d.MAX_CLASSES:
        raise ToolError("Con un intervalo de %g m saldrían %d escalones. Usa %g m o más." % (
            step, (high - low) / step, nice_interval(high - low, symbol3d.MAX_CLASSES - 5)))
    path = Path(background.free_file(str(Path(d["dem"]).parent / ("%s_%sm.gpkg" % (kind, ("%g" % step).replace(".", "_"))))))
    if path.exists():
        os.remove(path)
    levels, _base = background.run_function(lambda _p, stop: _trace(d["dem"], path, kind, step, low, stop if callable(stop) else None),
                                            tr("Trazo el relieve con volumen…"))
    layer = QgsVectorLayer("%s|layername=%s" % (path, kind), "%s · %s" % (tr(KINDS[kind]), d["name"]), "ogr")
    if not layer.isValid() or not levels:
        raise ToolError("No salieron %s con ese intervalo." % ("terrazas" if kind == "terrazas" else "curvas"))
    categories = []
    for level in levels:
        symbol = QgsSymbol.defaultSymbol(layer.geometryType())
        color = _color((level - low) / (high - low))
        symbol.setColor(color)
        symbol.symbolLayer(0).setStrokeColor(color.darker(125))
        categories.append(QgsRendererCategory(level, symbol, "%g m" % level))
    layer.setRenderer(QgsCategorizedSymbolRenderer("altitud", categories))
    layer.setCustomProperty("owen_relieve3d", kind)
    top = '"altitud"' if kind == "terrazas" else '"altitud" + %.12g' % (step * .3)
    config = {"elevation": "absoluta", "extrusion": "plana", "height": "%s - z_min($geometry)" % top, "scaled": True}
    symbol3d.apply(layer, config, d["exaggeration"])
    layer.setCustomProperty("owen_escala3d", d["exaggeration"])
    return layer, step, len(levels)
