"""La parte de rejilla del modelo de oro: la misma para QGIS (`tools/gold_tools.py`) y para el ajuste (`training/oro/`).

Sin QGIS: GDAL y numpy. Todo lo que cambia un resultado celda a celda (malla, bordes, qué celdas ocupa un cuerpo angosto, distancias y máscara) está
aquí una sola vez, para que los pesos se usen con las mismas medidas con que se aprendieron."""

from . import gold_sites as gold

MARGIN = 5000                   # metros alrededor de la zona: lo que hay justo afuera también cuenta


def _reference(epsg):
    from osgeo import osr
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(int(epsg))
    sr.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return sr


def grid(box):
    """((x0, y0, x1, y1), columnas, filas) con las orillas en múltiplos de la celda: dos zonas vecinas comparten la misma malla."""
    from math import ceil, floor
    c = gold.CELL
    b = tuple(f(v / c) * c for f, v in zip((floor, floor, ceil, ceil), box))
    return b, int(round((b[2] - b[0]) / c)), int(round((b[3] - b[1]) / c))


def widen(g, meters=MARGIN):
    n = int(round(meters / gold.CELL))
    b, w, h = g
    m = n * gold.CELL
    return ((b[0] - m, b[1] - m, b[2] + m, b[3] + m), w + 2 * n, h + 2 * n), n


def burn(shapes, g, epsg, values=None, touched=False):
    """Geometrías (WKB) a la rejilla. `touched`: toda celda que toquen, para no perder un dique o una falla; sin él, sólo si su centro cae dentro."""
    from osgeo import gdal, ogr
    box, width, height = g
    sr = _reference(epsg)
    ds = gdal.GetDriverByName("MEM").Create("", width, height, 1, gdal.GDT_Int32)
    ds.SetGeoTransform((box[0], gold.CELL, 0, box[3], 0, -gold.CELL))
    ds.SetProjection(sr.ExportToWkt())
    mem = ogr.GetDriverByName("Memory").CreateDataSource("g")
    lyr = mem.CreateLayer("g", sr, ogr.wkbUnknown)
    lyr.CreateField(ogr.FieldDefn("n", ogr.OFTInteger))
    for i, wkb in enumerate(shapes):
        geom = ogr.CreateGeometryFromWkb(bytes(wkb))
        if geom is None:
            continue
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetField(0, 1 if values is None else int(values[i]))
        f.SetGeometry(geom)
        lyr.CreateFeature(f)
    gdal.RasterizeLayer(ds, [1], lyr, options=["ATTRIBUTE=n"] + (["ALL_TOUCHED=TRUE"] if touched else []))
    return ds.ReadAsArray()


def distance(mask):
    """Metros a la celda marcada más cercana, o None si no hay ninguna."""
    import numpy as np
    from osgeo import gdal
    if not mask.any():
        return None
    height, width = mask.shape
    src, out = (gdal.GetDriverByName("MEM").Create("", width, height, 1, k) for k in (gdal.GDT_Byte, gdal.GDT_Float32))
    src.GetRasterBand(1).WriteArray(mask.astype("uint8"))
    gdal.ComputeProximity(src.GetRasterBand(1), out.GetRasterBand(1), ["VALUES=1", "DISTUNITS=PIXEL"])
    return np.asarray(out.ReadAsArray(), "float32") * gold.CELL


def inside(polygon, g, epsg):
    """Celdas cuyo centro cae en la zona. polygon = GeoJSON (dict o texto) en grados."""
    import json
    from osgeo import ogr, osr
    geom = ogr.CreateGeometryFromJson(polygon if isinstance(polygon, str) else json.dumps(polygon))
    geom.Segmentize(0.01)                                # las orillas de una carta son curvas al pasar a metros
    geom.Transform(osr.CoordinateTransformation(_reference(4326), _reference(epsg)))
    return burn([geom.ExportToWkb()], g, epsg) > 0


def measure(units, faults, g, epsg):
    """Todo lo que el modelo sabe de una zona. units = [(WKB, clave, descripción)], faults = [WKB], en la proyección `epsg`.

    Devuelve rock (clase de cada celda), parts (las tres medidas), ok (roca que se califica), to_body y to_fault (metros o None) y contact."""
    import numpy as np
    wide, n = widen(g)
    core = np.s_[n:n + g[2], n:n + g[1]]
    kinds, numbers, names = [gold.NOTHING], [0], {}
    for _wkb, key, desc in units:
        kinds.append(gold.kind(key, desc))
        numbers.append(names.setdefault(key or desc, len(names) + 1))
    index = burn([u[0] for u in units], wide, epsg, values=range(1, len(units) + 1))
    rock, unit = np.array(kinds, "uint8")[index], np.array(numbers, "int32")[index]
    touch = gold.contacts(unit, rock)
    bodies = burn([u[0] for u, k in zip(units, kinds[1:]) if k == gold.INTRUSIVE], wide, epsg, touched=True) > 0
    lines = burn(faults, wide, epsg, touched=True) > 0
    to_body, to_fault = distance(bodies), distance(lines)
    parts = gold.features(rock, touch, to_body, to_fault)
    return {"rock": rock[core], "unit": unit[core], "parts": {k: v[core] for k, v in parts.items()}, "ok": gold.visible(rock)[core], "contact": touch[core],
            "body": bodies[core], "to_body": None if to_body is None else to_body[core], "to_fault": None if to_fault is None else to_fault[core],
            "wide": {"grid": wide, "margin": n, "index": index, "rock": rock, "touch": touch, "parts": parts}}


def rocks(m, units, rows, epsg):
    """Las medidas del mapa «por roca y fallas» (`gold_rocks`). m = lo que devolvió `measure`; units = [(WKB, clave, descripción, edad)] en el mismo
    orden que allí; rows = [(WKB, tipo, metros)] de todas las líneas de la carta."""
    import numpy as np
    from osgeo import gdal
    from . import gold_rocks as model
    w = m["wide"]
    g, n, kinds = w["grid"], w["margin"], w["rock"]
    rock = np.array([0] + [model.rock(u[2], gold.kind(u[1], u[2])) for u in units], "uint8")[w["index"]]
    age = np.array([0] + [model.age(u[3], u[1]) for u in units], "uint8")[w["index"]]
    body = kinds == gold.INTRUSIVE
    ds = gdal.GetDriverByName("MEM").Create("", g[1], g[2], 2, gdal.GDT_Byte)
    ds.GetRasterBand(1).WriteArray(body.astype("uint8"))
    gdal.SieveFilter(ds.GetRasterBand(1), None, ds.GetRasterBand(2), model.BIG, 4)      # borra los cuerpos chicos
    big = (ds.GetRasterBand(2).ReadAsArray() > 0) & body
    masks = {"intrusivo": body, "grande": big, "chico": body & ~big, "orilla": ~body, "roca_relleno": kinds == gold.COVER,
             "roca_caliza": rock == model.LIME, "roca_metamorfica": rock == model.META, "roca_riolita": rock == model.RHYOLITE}
    masks.update((k, burn(v, g, epsg, touched=True) > 0) for k, v in model.lines(rows).items())
    far = {}
    for k, mask in masks.items():
        d = distance(mask)
        far[k] = np.full(mask.shape, 1e5, "float32") if d is None else d
    core = np.s_[n:n + m["rock"].shape[0], n:n + m["rock"].shape[1]]
    return {k: v[core] for k, v in model.features(rock, age, kinds, w["touch"], w["parts"], far).items()}
