"""Objetos reconocidos en imágenes (v18): de manchas de píxeles a polígonos, aciertos contra una referencia y revisión a la vista (sin QGIS).

- `trace`: la clasificación del modelo → un polígono por objeto con la confianza media de sus píxeles.
- `match`/`scores`/`sweep`: aciertos, falsos y omitidos uno a uno (un objeto de referencia sólo cuenta una vez), precisión,
  exhaustividad, F1 y qué confianza mínima conviene.
- `wilson`: margen de error de una precisión sacada de una muestra al azar.
"""

import math
import random

PENDING, GOOD, BAD, DOUBT = "Por revisar", "Correcto", "Incorrecto", "Dudoso"
STATES = (PENDING, GOOD, BAD, DOUBT)
FIELD = "revision"
# Modelos que marcan un solo tipo de objeto: su mapa de clases se entrega como polígonos. (mínimo en m², esquinas rectas)
SHAPES = {"edificios": (12.0, True), "caminos": (40.0, False)}
REVIEW = {"layer": None, "fid": None}        # revisión en curso desde el chat


def probability(out):
    """Salida [clases, alto, ancho] → probabilidades. Algunos modelos ya las dan y otros entregan valores sin normalizar."""
    import numpy as np
    out = np.asarray(out, dtype="float32")
    if out.shape[0] == 1:
        return out if out.min() >= 0 and out.max() <= 1 else 1 / (1 + np.exp(-np.clip(out, -50, 50)))
    if out.min() >= 0 and abs(float(out.sum(0).mean()) - 1) < 0.02:
        return out
    e = np.exp(out - out.max(0, keepdims=True))
    return e / e.sum(0, keepdims=True)


def trace(mask, conf, geotransform, wkt, min_area, pixel_area, canceled=lambda: False):
    """Polígonos [(wkb, confianza 0-1)] de las manchas de `mask` (0/1) con al menos `min_area` m². `pixel_area` = m² por píxel."""
    import numpy as np
    from osgeo import gdal, ogr, osr
    h, w = mask.shape
    raster = gdal.GetDriverByName("MEM").Create("", w, h, 1, gdal.GDT_Int32)
    raster.SetGeoTransform(geotransform)
    raster.SetProjection(wkt)
    band = raster.GetRasterBand(1)
    small = max(2, int(math.ceil(min_area / max(pixel_area, 1e-9))))
    band.WriteArray(mask.astype("int32"))
    gdal.SieveFilter(band, None, band, small, 4)        # quita motas sueltas y tapa huecos chicos
    clean = band.ReadAsArray() == 1
    srs = osr.SpatialReference()
    srs.ImportFromWkt(wkt)
    ds = ogr.GetDriverByName("MEM" if int(gdal.VersionInfo()) >= 3110000 else "Memory").CreateDataSource("m")
    layer = ds.CreateLayer("p", srs, ogr.wkbPolygon)
    layer.CreateField(ogr.FieldDefn("v", ogr.OFTInteger))
    band.WriteArray(clean.astype("int32"))
    gdal.Polygonize(band, band, layer, 0, [])
    if canceled() or not layer.GetFeatureCount():
        return []
    layer.CreateField(ogr.FieldDefn("n", ogr.OFTInteger))
    for f in list(layer):
        f.SetField("n", f.GetFID() + 1)
        layer.SetFeature(f)
    band.Fill(0)
    gdal.RasterizeLayer(raster, [1], layer, options=["ATTRIBUTE=n"])
    ids = band.ReadAsArray().ravel()
    count = np.bincount(ids)
    total = np.bincount(ids, weights=conf.ravel().astype("float64"))
    out = []
    layer.ResetReading()
    for f in layer:
        n = f.GetField("n")
        if n < len(count) and count[n] >= small:
            out.append((bytes(f.GetGeometryRef().ExportToWkb()), round(float(total[n] / count[n]), 3)))
    return out


def match(overlaps, confidences, threshold=0.5):
    """Empareja detecciones y referencia uno a uno. `overlaps`: [(detección, referencia, IoU)]. Devuelve {detección: referencia}.

    Primero eligen las detecciones más seguras, como en los concursos de reconocimiento; cada una toma la referencia libre que más se le parece."""
    by_det = {}
    for d, r, iou in overlaps:
        if iou >= threshold:
            by_det.setdefault(d, []).append((iou, r))
    taken, out = set(), {}
    for d in sorted(by_det, key=lambda k: (-(confidences.get(k) or 0), k)):
        for _iou, r in sorted(by_det[d], key=lambda x: (-x[0], x[1])):
            if r not in taken:
                out[d] = r
                taken.add(r)
                break
    return out


def scores(found, false, missed):
    """Precisión (de lo que marcó, cuánto es verdad), exhaustividad (de lo que hay, cuánto encontró) y F1."""
    precision = found / (found + false) if found + false else None
    recall = found / (found + missed) if found + missed else None
    f1 = 2 * found / (2 * found + false + missed) if found + false + missed else None
    return precision, recall, f1


def sweep(overlaps, confidences, n_ref, threshold=0.5):
    """[(confianza mínima, precisión, exhaustividad, F1, cuántos quedan)] al subir la confianza mínima."""
    values = sorted({round(c, 2) for c in confidences.values() if c is not None})
    if len(values) < 3:
        return []
    if len(values) > 20:
        values = [values[int(i * (len(values) - 1) / 19)] for i in range(20)]
    out = []
    for low in sorted(set(values)):
        keep = {d: c for d, c in confidences.items() if c is not None and c >= low}
        good = len(match([o for o in overlaps if o[0] in keep], keep, threshold))
        out.append((low,) + scores(good, len(keep) - good, n_ref - good) + (len(keep),))
    return out


def advice(rows, now_f1):
    """La confianza mínima con mejor F1, sólo si mejora de verdad (2 puntos o más)."""
    best = max(rows, key=lambda r: (r[3] or 0, -r[0])) if rows else None
    return best if best and (best[3] or 0) >= (now_f1 or 0) + 0.02 else None


def wilson(good, n, z=1.96):
    """Intervalo del 95 % para una proporción; sirve también con muestras chicas o sin errores."""
    if not n:
        return None
    p, z2 = good / n, z * z
    middle = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return max(0.0, middle - half), min(1.0, middle + half)


def order(fids, seed="owen"):
    """Orden al azar pero siempre el mismo: lo que se revisa es una muestra de todos, no los primeros del archivo."""
    fids = sorted(fids)
    random.Random("%s-%d" % (seed, len(fids))).shuffle(fids)
    return fids


def verdict(text):
    """«correcto», «está mal», «no sé», «siguiente» → estado o 'saltar'."""
    from .text import normalize
    n = normalize(str(text or "")).strip(" .!¡")
    if n in ("incorrecto", "mal", "esta mal", "falso", "no es", "error", "wrong", "incorrect", "errado", "incorreto", "faux", "no"):
        return BAD
    if n in ("correcto", "bien", "esta bien", "si", "si es", "acierto", "right", "correct", "correto", "certo", "juste", "yes", "sim", "oui"):
        return GOOD
    if n in ("dudoso", "duda", "no se", "no se ve", "unsure", "not sure", "duvidoso", "nao sei", "douteux", "je ne sais pas"):
        return DOUBT
    if n in ("siguiente", "saltar", "salta", "otro", "next", "skip", "proximo", "seguinte", "pular", "suivant", "passer"):
        return "saltar"
    return None


def percent(value):
    return "—" if value is None else "%.0f %%" % (100 * value)
