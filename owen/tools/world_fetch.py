"""Lectura y recorte de los datos mundiales con GDAL. Corre en otro hilo: aquí no se toca el proyecto ni la interfaz."""
from collections import defaultdict
import json
import math
import os

from ..core import world_data as data
from .registry import ToolError

MAX_TILES = 3000          # teselas de unos 2.4 km
MAX_ROWS = 600000
MAX_CELLS = {"cobertura": 150e6, "bosque": 150e6, "agua_superficial": 150e6, "luz_nocturna": 40e6, "poblacion_malla": 60e6}
_OPTIONS = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_MAX_RETRY": "3", "GDAL_HTTP_RETRY_DELAY": "2",
            "GDAL_HTTP_TIMEOUT": "90", "VSI_CACHE": "TRUE", "GDAL_HTTP_MULTIRANGE": "YES"}


READ = {"n": 0}                # elementos leídos: lo consulta `wait` para el avance


def _stopped():
    from . import background
    if background.cancel_requested():
        raise background.Cancelled("Descarga detenida.")


def wait(func, label):
    """Corre `func` en otro hilo; la interfaz sigue viva, ve el avance y puede detenerla."""
    import threading
    from . import background
    READ["n"] = 0
    box = {}

    def work():
        try:
            box["value"] = func()
        except BaseException as exc:  # noqa: BLE001 - se vuelve a lanzar en el hilo principal
            box["error"] = exc
        finally:
            background.close_connections()
    from qgis.PyQt.QtCore import QCoreApplication
    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    turns = 0
    while thread.is_alive():
        QCoreApplication.processEvents()
        thread.join(0.05)
        turns += 1
        if turns % 10 == 0:
            background._notify(0, "%s%s" % (label, " · %s" % data.number(READ["n"]) if READ["n"] else ""))
    if "error" in box:
        raise box["error"]
    return box.get("value")


class _Net:
    """Opciones de red de GDAL sólo en este hilo y sólo mientras se descarga."""

    def __enter__(self):
        from osgeo import gdal
        self.old = {k: gdal.GetThreadLocalConfigOption(k) for k in _OPTIONS}
        for k, v in _OPTIONS.items():
            gdal.SetThreadLocalConfigOption(k, v)

    def __exit__(self, *_exc):
        from osgeo import gdal
        for k, v in self.old.items():
            gdal.SetThreadLocalConfigOption(k, v)


def _srs(code):
    from osgeo import osr
    s = osr.SpatialReference()
    s.ImportFromEPSG(code)
    s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return s


def utm(box):
    lon, lat = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return (32600 if lat >= 0 else 32700) + min(60, int((lon + 180) // 6) + 1)


def work_crs(box):
    """UTM de la zona; si es más ancha que una zona UTM, grados."""
    return 4326 if box[2] - box[0] > 7 or box[1] < -80 or box[3] > 84 else utm(box)


def _geom(wkt, source, target):
    from osgeo import ogr, osr
    g = ogr.CreateGeometryFromWkt(wkt)
    if source != target:
        g.Transform(osr.CoordinateTransformation(_srs(source), _srs(target)))
    return g


# ------------------------------------------------------------------ vectores (Overture Maps)
def _first(value, key="primary"):
    """Valor `primary` de los campos que llegan como texto JSON."""
    try:
        obj = json.loads(value) if value else None
    except ValueError:
        return None
    if isinstance(obj, list):
        obj = obj[0] if obj else None
    return obj.get(key) if isinstance(obj, dict) else None


def _address(value):
    try:
        row = (json.loads(value) or [{}])[0] if value else {}
    except (ValueError, IndexError):
        return None
    return ", ".join(str(row[k]) for k in ("freeform", "locality") if row.get(k)) or None


# clave → [(campo, tipo, cómo se saca)]
_T, _R, _I = "String", "Real", "Integer"
SCHEMAS = {
    "edificios": [("nombre", _T, "@name"), ("tipo", _T, "class"), ("altura_m", _R, "height"), ("pisos", _I, "num_floors"),
                  ("fuente", _T, lambda f: _first(f("sources"), "dataset") or _first(f("sources"), "resource"))],
    "lugares": [("nombre", _T, "@name"), ("categoria", _T, "basic_category"), ("detalle", _T, lambda f: _first(f("taxonomy"))),
                ("confianza", _R, "confidence"), ("direccion", _T, lambda f: _address(f("addresses"))),
                ("telefono", _T, lambda f: ", ".join(json.loads(f("phones") or "[]")) or None),
                ("web", _T, lambda f: ", ".join(json.loads(f("websites") or "[]")) or None)],
    "calles": [("nombre", _T, "@name"), ("tipo", _T, "subtype"), ("clase", _T, "class"), ("superficie", _T, "road_surface")],
    "agua": [("nombre", _T, "@name"), ("tipo", _T, "subtype"), ("clase", _T, "class")],
    "uso_suelo": [("nombre", _T, "@name"), ("tipo", _T, "subtype"), ("clase", _T, "class")],
    "limites": [("nombre", _T, "@name"), ("nivel", _T, "subtype"), ("pais", _T, "country"), ("region", _T, "region")],
}
_SHAPES = {"edificios": "polygon", "lugares": "point", "calles": "line", "limites": "polygon"}


def _shape(geom):
    from osgeo import ogr
    return {ogr.wkbPoint: "point", ogr.wkbLineString: "line", ogr.wkbPolygon: "polygon"}.get(
        ogr.GT_Flatten(geom.GetGeometryType()) if ogr.GT_Flatten(geom.GetGeometryType()) < 4
        else ogr.GT_Flatten(geom.GetGeometryType()) - 3)


def _join(parts, shape):
    """Une los trozos de un mismo objeto que quedaron en teselas vecinas."""
    from osgeo import ogr
    if len(parts) == 1 or shape == "point":          # un punto cerca del borde viene repetido en la tesela vecina
        return ogr.CreateGeometryFromWkb(parts[0])
    multi = ogr.Geometry(ogr.wkbGeometryCollection)
    for raw in parts:
        g = ogr.CreateGeometryFromWkb(raw)
        for piece in ([g.GetGeometryRef(i).Clone() for i in range(g.GetGeometryCount())] if g.GetGeometryName()[:5] == "MULTI" else [g]):
            multi.AddGeometry(piece if piece.IsValid() else piece.MakeValid())
    out = multi.UnaryUnion()
    if shape == "line" and out is not None and out.GetGeometryName() == "MULTILINESTRING":
        out = ogr.ForceToLineString(out)
    return out or multi


def _finest(url):
    """Acercamiento máximo de un PMTiles: byte 101 de su encabezado (cambia de un tema a otro)."""
    from osgeo import gdal
    with _Net():
        fh = gdal.VSIFOpenL("/vsicurl/" + url, "rb")
        head = bytes(gdal.VSIFReadL(1, 127, fh)) if fh else b""
        if fh:
            gdal.VSIFCloseL(fh)
    if head[:7] != b"PMTiles" or len(head) < 102:
        raise ToolError("Overture Maps no respondió. Inténtalo más tarde.")
    return head[101]


def vectors(key, zone_wkt, box, out, kind=None, level=None, iso=None):
    """Baja un tema de Overture a un GPKG. → {"edition", "layers": {forma: cuántos}, "crs", "zoom"}."""
    from osgeo import gdal, ogr, osr
    if gdal.GetDriverByName("PMTiles") is None:
        raise ToolError("Tu QGIS no puede leer Overture Maps: necesita QGIS 3.34 o más nuevo. Para una zona de hasta 10 × 10 km usa "
                        "OpenStreetMap: «descarga los edificios de OpenStreetMap de la capa activa».")
    _title, theme, name = data.VECTORS[key]
    subtypes, lowest = data.LEVELS[level] if key == "limites" else ((), 14)
    url, edition = data.overture_url(theme)
    finest = _finest(url)
    lowest = min(lowest, finest)
    zoom = data.best_zoom(box, lowest, highest=finest) if key == "limites" else finest
    limit = MAX_TILES if key != "limites" else 800
    if data.tile_count(box, zoom) > limit:
        raise ToolError("La zona es demasiado grande para bajar %s con todo su detalle. Elige un municipio, una cuenca o una vista "
                        "más cercana." % data.VECTORS[key][0].lower())
    want = _SHAPES.get(key)
    pieces, rows = defaultdict(list), {}
    with _Net():
        src = gdal.OpenEx("/vsicurl/" + url, gdal.OF_VECTOR, open_options=["ZOOM_LEVEL=%d" % zoom])
        lyr = src.GetLayerByName(name) if src else None
        if lyr is None:
            raise ToolError("Overture Maps cambió la forma de publicar «%s». Hay que actualizar Owen." % data.VECTORS[key][0])
        area = _geom(zone_wkt, 4326, 3857)
        lyr.SetSpatialFilterRect(*[area.GetEnvelope()[i] for i in (0, 2, 1, 3)])
        have = {lyr.GetLayerDefn().GetFieldDefn(i).GetName() for i in range(lyr.GetLayerDefn().GetFieldCount())}
        for f in lyr:
            READ["n"] += 1
            if READ["n"] % 500 == 0:
                _stopped()

            def read(field, f=f):
                return f.GetField(field) if field in have else None
            if key == "limites" and (read("subtype") not in subtypes or read("is_land") == 0 or (iso and read("country") != iso)):
                continue
            if key == "lugares" and kind and not data.is_place(kind, read("basic_category"), _first(read("taxonomy"))):
                continue
            g = f.GetGeometryRef()
            shape = _shape(g) if g is not None else None
            if shape is None or (want and shape != want):
                continue
            oid = (str(read("id") or f.GetFID()), shape)
            pieces[oid].append(bytes(g.ExportToWkb()))
            if oid not in rows:
                rows[oid] = [how(read) if callable(how) else read(how) for _n, _t, how in SCHEMAS[key]]
                if len(rows) > MAX_ROWS:
                    raise ToolError("Hay más de %d elementos en la zona. Elige una más pequeña." % MAX_ROWS)
        src = None
    crs = work_crs(box)
    to_out = osr.CoordinateTransformation(_srs(3857), _srs(crs))
    exact = area.CreatePreparedGeometry()
    inner = area.Buffer(-2 * 156543 / 2 ** zoom) if key == "limites" else None      # el vecino que sólo comparte el borde no entra
    inner = inner if inner is not None and not inner.IsEmpty() else area
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(out)
    layers, counts = {}, defaultdict(int)
    ds.StartTransaction()
    for i, ((oid, shape), parts) in enumerate(pieces.items()):
        if i % 2000 == 0:
            _stopped()
        g = _join(parts, shape)
        if g is None or g.IsEmpty():
            continue
        if key in ("calles", "agua", "uso_suelo"):              # lo largo se corta en el borde; edificios y límites van enteros
            if not exact.Contains(g):
                g = g if g.IsValid() else g.MakeValid()
                g = g.Intersection(area) if g is not None else None
        elif not (inner.Intersects(g) if key == "limites" else exact.Intersects(g)):
            continue
        if g is None or g.IsEmpty() or _shape(g) != shape:
            continue
        if shape == "point" and g.GetGeometryCount():
            g = g.GetGeometryRef(0).Clone()
        g.Transform(to_out)
        if shape not in layers:
            kinds = {"point": ogr.wkbPoint, "line": ogr.wkbMultiLineString, "polygon": ogr.wkbMultiPolygon}
            new = ds.CreateLayer("%s_%s" % (key, shape), _srs(crs), kinds[shape], ["SPATIAL_INDEX=YES"])
            new.CreateField(ogr.FieldDefn("id", ogr.OFTString))
            for field, type_, _how in SCHEMAS[key]:
                new.CreateField(ogr.FieldDefn(field, getattr(ogr, "OFT" + type_)))
            if shape != "point" and crs != 4326:
                new.CreateField(ogr.FieldDefn("area_m2" if shape == "polygon" else "largo_m", ogr.OFTReal))
            layers[shape] = new
        new = layers[shape]
        feat = ogr.Feature(new.GetLayerDefn())
        feat.SetField("id", oid)
        for (field, _type, _how), value in zip(SCHEMAS[key], rows[(oid, shape)]):
            if value not in (None, ""):
                feat.SetField(field, value)
        if shape == "polygon":
            g = ogr.ForceToMultiPolygon(g)
        elif shape == "line":
            g = ogr.ForceToMultiLineString(g)
        if shape != "point" and crs != 4326:
            feat.SetField("area_m2" if shape == "polygon" else "largo_m", round(g.Area() if shape == "polygon" else g.Length(), 1))
        feat.SetGeometryDirectly(g)
        new.CreateFeature(feat)
        counts[shape] += 1
    ds.CommitTransaction()
    layers.clear()
    ds = None
    if not counts:
        os.remove(out)
    return {"edition": edition, "layers": dict(counts), "crs": crs, "zoom": zoom}


# ------------------------------------------------------------------ ráster
def _mask(tmp, zone_wkt):
    from osgeo import gdal, ogr
    path = "/vsimem/owen_zona_%d.gpkg" % id(tmp)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(path)
    lyr = ds.CreateLayer("zona", _srs(4326), ogr.wkbUnknown)
    f = ogr.Feature(lyr.GetLayerDefn())
    f.SetGeometry(ogr.CreateGeometryFromWkt(zone_wkt))
    lyr.CreateFeature(f)
    f = lyr = ds = None
    return path, lambda: gdal.Unlink(path)


def _available(urls):
    """Los cuadrantes de puro mar no existen: se quitan sin fallar."""
    from osgeo import gdal
    out = []
    for u in urls:
        try:
            ok = gdal.Open("/vsicurl/" + u) is not None
        except RuntimeError:
            ok = False
        if ok or (not ok and data.exists(u)):
            out.append("/vsicurl/" + u)
    return out


def _cells(key, box, crs, pixel):
    from osgeo import osr
    if crs == 4326:
        return (box[2] - box[0]) / pixel * (box[3] - box[1]) / pixel
    tr = osr.CoordinateTransformation(_srs(4326), _srs(crs))
    x0, y0, x1, y1 = tr.TransformBounds(box[0], box[1], box[2], box[3], 21)
    return (x1 - x0) / pixel * (y1 - y0) / pixel


def clip(key, urls, zone_wkt, box, out, nodata, pixel=None, source_nodata=None, kind="Byte"):
    """Recorta un mosaico a la zona. Con `pixel` lo pasa a UTM; sin él respeta su cuadrícula original (los conteos no se remuestrean)."""
    from osgeo import gdal
    from . import background
    _stopped()
    crs = work_crs(box) if pixel else 4326
    if pixel and crs == 4326:
        raise ToolError("La zona es demasiado ancha para %s. Elige un estado, un municipio o una cuenca." % data.RASTERS[key].lower())
    size = _cells(key, box, crs, pixel or {"poblacion_malla": 1 / 3600, "luz_nocturna": 1 / 240}[key])
    if size > MAX_CELLS[key]:
        raise ToolError("La zona es demasiado grande para %s: serían %s millones de cuadros y el máximo es %s. Elige una más pequeña." % (
            data.RASTERS[key].lower(), data.number(size / 1e6), data.number(MAX_CELLS[key] / 1e6)))
    mask, clean = _mask(object(), zone_wkt)
    part = out + ".parte.tif"
    try:
        with _Net():
            sources = _available(urls)
            if not sources:
                raise ToolError("%s no tiene datos en esta zona." % data.RASTERS[key])
            args = dict(format="GTiff", cutlineDSName=mask, cropToCutline=True, dstNodata=nodata, resampleAlg="near",
                        outputType=getattr(gdal, "GDT_" + kind), callback=lambda *_a: 0 if background.cancel_requested() else 1, creationOptions=["COMPRESS=DEFLATE", "TILED=YES", "BIGTIFF=IF_SAFER"])
            if source_nodata is not None:
                args["srcNodata"] = source_nodata
            if pixel:
                args.update(dstSRS="EPSG:%d" % crs, xRes=pixel, yRes=pixel, targetAlignedPixels=True)
            else:                                  # misma cuadrícula de la fuente: ningún cuadro se cuenta dos veces
                gt = gdal.Open(sources[0]).GetGeoTransform()
                x0, y1 = gt[0] + math.floor((box[0] - gt[0]) / gt[1]) * gt[1], gt[3] + math.floor((box[3] - gt[3]) / gt[5]) * gt[5]
                cols, lines = math.ceil((box[2] - x0) / gt[1]), math.ceil((box[1] - y1) / gt[5])
                args.update(cropToCutline=False, outputBounds=(x0, y1 + lines * gt[5], x0 + cols * gt[1], y1), width=cols, height=lines)
            try:
                ds = gdal.Warp(part, sources, options=gdal.WarpOptions(**args))
            except RuntimeError:
                _stopped()
                raise
            _stopped()
            if ds is None:
                raise ToolError("Falló el recorte de %s." % data.RASTERS[key].lower())
            ds = None
        os.replace(part, out)
    finally:
        clean()
        if os.path.exists(part):
            os.remove(part)
    return crs


def blocks(*paths, rows=512):
    """Lee varios ráster iguales por franjas → arreglos de numpy (no llena la memoria)."""
    from osgeo import gdal
    sets = [gdal.Open(p) for p in paths]
    w, h = sets[0].RasterXSize, sets[0].RasterYSize
    for y in range(0, h, rows):
        yield [d.GetRasterBand(1).ReadAsArray(0, y, w, min(rows, h - y)) for d in sets]


def counts(path):
    import numpy as np
    total = np.zeros(256, dtype="int64")
    for (a,) in blocks(path):
        total += np.bincount(a.ravel(), minlength=256)
    return {i: int(v) for i, v in enumerate(total) if v}


def same_grid(a, b):
    from osgeo import gdal
    x, y = gdal.Open(a), gdal.Open(b)
    return (x.RasterXSize, x.RasterYSize, x.GetGeoTransform()) == (y.RasterXSize, y.RasterYSize, y.GetGeoTransform())


def land_change(before, after, out):
    """Mapa de cambios (world_data.CHANGES) y cuadros por par de clases → {(antes, después): cuántos}."""
    import numpy as np
    from osgeo import gdal
    if not same_grid(before, after):
        raise ToolError("Los dos años no quedaron en la misma cuadrícula. Vuelve a pedirlo.")
    table = np.zeros((256, 256), dtype="uint8")
    for a in data.LAND:
        for b in data.LAND:
            table[a, b] = data.change_code(a, b)
    src = gdal.Open(before)
    ds = gdal.GetDriverByName("GTiff").Create(out, src.RasterXSize, src.RasterYSize, 1, gdal.GDT_Byte,
                                              ["COMPRESS=DEFLATE", "TILED=YES"])
    ds.SetProjection(src.GetProjection())
    ds.SetGeoTransform(src.GetGeoTransform())
    ds.GetRasterBand(1).SetNoDataValue(0)
    pairs, y = np.zeros(65536, dtype="int64"), 0
    for a, b in blocks(before, after):
        pairs += np.bincount(a.astype("int64").ravel() * 256 + b.ravel(), minlength=65536)
        ds.GetRasterBand(1).WriteArray(table[a, b], 0, y)
        y += a.shape[0]
    ds = None
    return {(i // 256, i % 256): int(v) for i, v in enumerate(pairs) if v}


def forest_loss(cover, loss, canopy=30):
    """(cuadros con arbolado en 2000, {año: cuadros perdidos}) contando sólo donde la copa cubría al menos `canopy` %."""
    import numpy as np
    trees, years = 0, np.zeros(256, dtype="int64")
    for c, y in blocks(cover, loss):
        wood = (c >= canopy) & (c <= 100)
        trees += int(wood.sum())
        years += np.bincount(y[wood].ravel(), minlength=256)
    return trees, {2000 + i: int(v) for i, v in enumerate(years) if v and 0 < i < 100}


def water_time(path):
    """Cuadros por frecuencia de agua: {«siempre»: ≥ 90 %, «a veces»: 10-89, «rara vez»: 1-9}."""
    c = counts(path)
    return {"siempre": sum(v for k, v in c.items() if 90 <= k <= 100), "a veces": sum(v for k, v in c.items() if 10 <= k < 90),
            "rara vez": sum(v for k, v in c.items() if 1 <= k < 10)}


def float_stats(path, nodata):
    """(suma, cuadros con dato, máximo) de un ráster decimal."""
    import numpy as np
    total, n, top = 0.0, 0, 0.0
    for (a,) in blocks(path):
        good = a[np.isfinite(a) & (a != nodata)].astype("float64")
        if good.size:
            total, n, top = total + float(good.sum()), n + int(good.size), max(top, float(good.max()))
    return total, n, top
