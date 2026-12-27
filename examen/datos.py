"""Datos inventados del examen: siempre los mismos (semilla fija), sin Internet.

Una región ficticia de 40 × 30 km en UTM 14N. Trae a propósito las trampas de todos los días: una capa en grados,
números guardados como texto, poblaciones vacías, un polígono inválido, predios encimados y superficies viejas.
"""
import csv
import math
import os
import random

import numpy as np
from osgeo import gdal, ogr, osr

gdal.UseExceptions()
ogr.UseExceptions()
X0, Y0, W, H = 540000.0, 2650000.0, 40000.0, 30000.0
GPKG = "region.gpkg"
_POINT, _LINE, _POLY = ogr.wkbPoint, ogr.wkbLineString, ogr.wkbPolygon
_TYPES = {"i": ogr.OFTInteger, "r": ogr.OFTReal, "s": ogr.OFTString}


def _srs(code):
    s = osr.SpatialReference()
    s.ImportFromEPSG(code)
    s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return s


def _layer(ds, name, kind, fields, rows, epsg=32614):
    lay = ds.CreateLayer(name, _srs(epsg) if epsg else None, kind)
    for f, t in fields:
        lay.CreateField(ogr.FieldDefn(f, _TYPES[t]))
    lay.StartTransaction()
    for wkt, values in rows:
        feat = ogr.Feature(lay.GetLayerDefn())
        for (f, _t), v in zip(fields, values):
            if v is not None:
                feat.SetField(f, v)
        if wkt:
            feat.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
        lay.CreateFeature(feat)
    lay.CommitTransaction()


def _poly(points):
    pts = [(X0 + x * 1000, Y0 + y * 1000) for x, y in points]
    pts.append(pts[0])
    return "POLYGON((%s))" % ",".join("%.2f %.2f" % p for p in pts)


def _line(points):
    return "LINESTRING(%s)" % ",".join("%.2f %.2f" % (X0 + x * 1000, Y0 + y * 1000) for x, y in points)


def _point(x, y):
    return "POINT(%.2f %.2f)" % (X0 + x * 1000, Y0 + y * 1000)


MUNICIPIOS = [       # nombre, habitantes 2010, 2020, viviendas, contorno en km
    ("San Marcos", 118400, 131250, 38900, [(0, 0), (16, 0), (15, 12), (0, 14)]),
    ("Valle Verde", 41200, 58730, 15820, [(16, 0), (29, 0), (28, 11), (15, 12)]),
    ("El Refugio", 23100, 21480, 6310, [(29, 0), (40, 0), (40, 13), (28, 11)]),
    ("Río Hondo", 36900, 44120, 12060, [(0, 14), (15, 12), (14, 30), (0, 30)]),
    ("La Esperanza", 60350, 71900, 20940, [(15, 12), (20, 11.62), (21, 21), (14.5, 21)]),
    ("Nuevo Porvenir", 9800, 14310, 3990, [(20, 11.62), (28, 11), (40, 13), (40, 30), (14, 30), (14.5, 21), (21, 21)]),
]


def height(x, y):
    """Altitud (m) en km de la región."""
    return (1050 + 18 * x + 260 * np.exp(-((x - 32) ** 2 + (y - 22) ** 2) / 60.0)
            + 150 * np.exp(-((x - 8) ** 2 + (y - 24) ** 2) / 25.0) + 45 * np.sin(x / 2.3) * np.cos(y / 2.9))


def _raster(path, bands, size, nodata=None, names=()):
    rows, cols = bands[0].shape
    ds = gdal.GetDriverByName("GTiff").Create(path, cols, rows, len(bands), gdal.GDT_Float32, ["COMPRESS=DEFLATE"])
    ds.SetGeoTransform((X0, size, 0, Y0 + H, 0, -size))
    ds.SetProjection(_srs(32614).ExportToWkt())
    for i, b in enumerate(bands, 1):
        band = ds.GetRasterBand(i)
        band.WriteArray(b.astype("float32"))
        if nodata is not None:
            band.SetNoDataValue(nodata)
        if names:
            band.SetDescription(names[i - 1])
    ds.FlushCache()


def build(folder):
    os.makedirs(folder, exist_ok=True)
    rng = random.Random(2026)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(os.path.join(folder, GPKG))
    _layer(ds, "municipios", _POLY, [("cve_mun", "s"), ("nombre", "s"), ("pob_2010", "i"), ("pob_2020", "i"), ("viviendas", "i")],
           [(_poly(p), ("%03d" % i, n, a, b, v)) for i, (n, a, b, v, p) in enumerate(MUNICIPIOS, 1)])

    rivers = [("Río Grande", 4, [(0, 9), (7, 8), (13, 9.5), (20, 8), (27, 9), (34, 7), (40, 8)]),
              ("Río Hondo", 3, [(3, 30), (4, 24), (6, 18), (7, 8)]),
              ("Arroyo Seco", 1, [(9, 28), (8, 22), (6, 18)]),
              ("Río Blanco", 3, [(24, 30), (23, 22), (22, 15), (20, 8)]),
              ("Arroyo El Sauz", 1, [(18, 27), (20, 24), (23, 22)]),
              ("Arroyo Las Lajas", 2, [(36, 28), (35, 19), (34, 7)]),
              ("Arroyo Chico", 1, [(38, 17), (35, 19)]),
              ("Arroyo Salado", 2, [(12, 0), (13, 5), (13, 9.5)])]
    _layer(ds, "rios", _LINE, [("nombre", "s"), ("orden", "i")], [(_line(p), (n, o)) for n, o, p in rivers])

    roads = [("México 85", "federal", 4, [(0, 5), (10, 6), (21, 4), (33, 5), (40, 4)]),
             ("México 101", "federal", 2, [(21, 4), (18, 14), (17, 22), (19, 30)]),
             ("Estatal 12", "estatal", 2, [(10, 6), (8, 15), (10, 26)]),
             ("Estatal 30", "estatal", 2, [(18, 14), (28, 16), (38, 20)]),
             ("Estatal 7", "estatal", 2, [(33, 5), (31, 12), (28, 16)]),
             ("Camino a La Loma", "terracería", 1, [(28, 16), (30, 24), (27, 29)]),
             ("Camino El Potrero", "terracería", 1, [(8, 15), (2, 18)]),
             ("Brecha Norte", "terracería", 1, [(10, 26), (17, 22)])]
    _layer(ds, "carreteras", _LINE, [("nombre", "s"), ("tipo", "s"), ("carriles", "i")],
           [(_line(p), (n, t, c)) for n, t, c, p in roads])

    names = ["Agua Fría", "Las Palmas", "El Mirador", "Santa Rita", "La Joya", "Los Encinos", "San Isidro", "El Tule", "Buenavista",
             "La Noria", "El Carmen", "Dos Ríos", "Las Flores", "Ojo de Agua", "San José", "El Porvenir Viejo", "Tres Cruces",
             "La Loma", "Piedra Parada", "Los Mangos", "Santa Elena", "El Sabino", "La Cañada", "Puerto Alto", "El Zapote",
             "Rancho Nuevo", "La Paz", "Mesa Grande", "El Limón", "Cerro Prieto", "Las Cuevas", "San Pedro", "El Huizache",
             "Corral Viejo", "La Presa", "Los Pinos", "Monte Alto", "El Arenal", "La Soledad", "Las Trojes", "Peña Blanca",
             "Santa Cruz", "El Ocote", "La Laguna", "Los Olivos"]
    loc = []
    for i, n in enumerate(names, 1):
        pop = int(round(math.exp(rng.uniform(math.log(70), math.log(9500)))))
        loc.append([i, n, rng.uniform(0.7, 39.3), rng.uniform(0.7, 29.3), None if i in (9, 21, 34) else pop])
    _layer(ds, "localidades", _POINT, [("cve_loc", "s"), ("nombre", "s"), ("poblacion", "i"), ("ambito", "s")],
           [(_point(x, y), ("L%03d" % i, n, p, None if p is None else ("urbana" if p >= 2500 else "rural"))) for i, n, x, y, p in loc])
    with open(os.path.join(folder, "censo_localidades.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["CLAVE", "POBTOT", "VIV_AGUA"])
        for i, n, x, y, p in loc:
            q = p if p is not None else rng.randint(90, 900)
            if i in (5, 17, 30, 41):
                q += rng.randint(20, 90)
            w.writerow(["L%03d" % i, q, int(q * rng.uniform(0.15, 0.27))])

    schools = []
    for i in range(1, 41):
        level = "primaria" if i <= 22 else "secundaria" if i <= 33 else "preparatoria"
        base = rng.choice([p for p in loc if p[3] < 24 or p[2] < 20])
        x = min(39.6, max(0.4, base[2] + rng.uniform(-1.6, 1.6)))
        y = min(29.6, max(0.4, base[3] + rng.uniform(-1.6, 1.6)))
        schools.append((_point(x, y), ("ESC%02d" % i, "Escuela %s %d" % (level, i), level, rng.randint(48, 690))))
    _layer(ds, "escuelas", _POINT, [("clave", "s"), ("nombre", "s"), ("nivel", "s"), ("alumnos", "i")], schools)

    to_deg = osr.CoordinateTransformation(_srs(32614), _srs(4326))
    wells = []
    for i in range(1, 19):
        lon, lat, _z = to_deg.TransformPoint(X0 + rng.uniform(1.5, 38.5) * 1000, Y0 + rng.uniform(1.5, 28.5) * 1000)
        depth = "N/D" if i in (4, 13) else "%d m" % rng.randint(35, 280)
        wells.append(("POINT(%.8f %.8f)" % (lon, lat), ("P-%02d" % i, depth, round(rng.uniform(5.8, 8.4), 1))))
    _layer(ds, "pozos", _POINT, [("clave", "s"), ("profundidad", "s"), ("ph", "r")], wells, 4326)

    classes = ["Bosque", "Agricultura", "Pastizal", "Matorral", "Zona urbana"]
    use, xs, ys = [], [0, 5, 11, 18, 24, 31, 40], [0, 6, 13, 20, 30]
    for i in range(6):
        for j in range(4):
            a, b, c, d = xs[i], xs[i + 1], ys[j], ys[j + 1]
            k = classes[(i * 3 + j * 2 + (i * j) % 3) % 5]
            pts = [(a, c), (b, c), (b, d), (a, d)]
            if (i, j) == (4, 2):             # polígono en forma de moño: inválido
                pts = [(a, c), (b, d), (b, c), (a, d)]
            use.append((_poly(pts), ("US%02d" % (len(use) + 1), k)))
    _layer(ds, "uso_suelo", _POLY, [("clave", "s"), ("clase", "s")], use)

    lots = []
    spots = [(2, 3), (6, 4.6), (9, 11), (12, 5.4), (15.5, 5.2), (18, 2), (20, 6), (22, 13), (25, 3.8), (27, 17), (29.5, 6),
             (31, 21), (33, 3.7), (35, 15), (37, 5), (18.6, 12), (17.5, 19), (5, 22), (12, 27), (38, 27)]
    for i, (x, y) in enumerate(spots, 1):
        a, b = rng.uniform(0.35, 0.9), rng.uniform(0.35, 0.9)
        lots.append([x, y, a, b])
    lots[4][:] = [12.6, 5.6, 0.7, 0.6]       # P-05 se encima con P-04
    lots[3][:] = [12.0, 5.4, 0.9, 0.5]
    lots[15][:] = [18.0, 18.8, 0.8, 0.6]     # P-16 se encima con P-17
    lots[16][:] = [17.5, 19.0, 0.8, 0.7]
    rows = []
    for i, (x, y, a, b) in enumerate(lots, 1):
        real = a * b * 100
        rows.append((_poly([(x, y), (x + a, y), (x + a, y + b), (x, y + b)]),
                     ("PR-%02d" % i, rng.choice(["ejidal", "privado", "público"]), round(real * rng.choice([1, 0.8, 1.3]), 2))))
    _layer(ds, "predios", _POLY, [("clave", "s"), ("tenencia", "s"), ("area_ha", "r")], rows)
    ds = None

    size = 50.0
    cols, nrows = int(W / size), int(H / size)
    gx, gy = np.meshgrid((np.arange(cols) + 0.5) * size / 1000, (H - (np.arange(nrows) + 0.5) * size) / 1000)
    _raster(os.path.join(folder, "mde.tif"), [height(gx, gy)], size, -9999.0)
    size = 100.0
    cols, nrows = int(W / size), int(H / size)
    gx, gy = np.meshgrid((np.arange(cols) + 0.5) * size / 1000, (H - (np.arange(nrows) + 0.5) * size) / 1000)
    veg = 0.5 + 0.45 * np.sin(gx / 4.0) * np.cos(gy / 3.0)
    _raster(os.path.join(folder, "sentinel.tif"),
            [0.08 - 0.03 * veg, 0.09 - 0.01 * veg, 0.12 - 0.09 * veg, 0.14 + 0.30 * veg], size, None, ("azul", "verde", "rojo", "infrarrojo"))

    with open(os.path.join(folder, "estaciones.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["estacion", "latitud", "longitud", "lluvia_mm"])
        for i in range(1, 13):
            lon, lat, _z = to_deg.TransformPoint(X0 + rng.uniform(1, 39) * 1000, Y0 + rng.uniform(1, 29) * 1000)
            w.writerow(["E%02d" % i, "%.6f" % lat, "%.6f" % lon, rng.randint(420, 1100)])


LAYERS = [            # de abajo hacia arriba
    ("Modelo de elevación", "mde.tif", None), ("Imagen Sentinel", "sentinel.tif", None),
    ("Uso de suelo", GPKG, "uso_suelo"), ("Municipios", GPKG, "municipios"), ("Predios", GPKG, "predios"),
    ("Ríos", GPKG, "rios"), ("Carreteras", GPKG, "carreteras"), ("Localidades", GPKG, "localidades"),
    ("Escuelas", GPKG, "escuelas"), ("Pozos", GPKG, "pozos"), ("censo_localidades", "censo_localidades.csv", "csv")]


def load(folder, project=None):
    """Abre las capas; con `project` las agrega al proyecto. Devuelve {nombre: capa}."""
    from pathlib import Path
    from qgis.core import QgsCoordinateReferenceSystem, QgsRasterLayer, QgsVectorLayer
    out = {}
    if project is not None:
        project.setCrs(QgsCoordinateReferenceSystem("EPSG:32614"))
    for name, file, table in LAYERS:
        path = os.path.join(folder, file)
        if table is None:
            lay = QgsRasterLayer(path, name)
        elif table == "csv":
            # Codificar espacios, acentos y el carácter # de algunos temporales de Windows.
            uri = Path(path).resolve().as_uri()
            lay = QgsVectorLayer(uri + "?type=csv&detectTypes=yes&geomType=none", name, "delimitedtext")
        else:
            lay = QgsVectorLayer("%s|layername=%s" % (path, table), name, "ogr")
        if not lay.isValid():
            raise RuntimeError("No abre %s" % name)
        out[name] = lay
        if project is not None:
            project.addMapLayer(lay)
    return out
