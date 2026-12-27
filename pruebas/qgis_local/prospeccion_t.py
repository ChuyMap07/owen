"""Prospección minera (2.82.0) en QGIS con escenas Sentinel-2 y una carta del SGM falsas: zonas, porqués, puntos, comprobación y deshacer."""
import csv
import os
import shutil
import sys
import traceback
from types import SimpleNamespace

sys.path.insert(0, os.environ.get("OWEN_PLUGINS", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))))
import numpy as np
from osgeo import gdal, ogr, osr
from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsRectangle, QgsVectorLayer
from qgis.gui import QgsMapCanvas

app = QgsApplication([], True)
app.initQgis()
gdal.UseExceptions()
from owen.core import change, i18n, settings
i18n._STATE["lang"] = "es"
ROOT = "/tmp/owen_prospeccion"
shutil.rmtree(ROOT, ignore_errors=True)
os.makedirs(ROOT)
settings.data_dir = lambda: ROOT + "/datos"
import owen.tools.source_tools as source_tools
source_tools.ask_download_dir = lambda *a, **k: ROOT
from owen.tools import prospecting_tools as pt
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

good = bad = 0


def check(name, value, extra=""):
    global good, bad
    good, bad = good + bool(value), bad + (not value)
    print("OK" if value else "MAL", name, "" if value else str(extra)[:900], flush=True)


P = QgsProject.instance()
utm = QgsCoordinateReferenceSystem("EPSG:32614")
P.setCrs(utm)
canvas = QgsMapCanvas()
canvas.setDestinationCrs(utm)
iface = SimpleNamespace(mapCanvas=lambda: canvas, activeLayer=lambda: None, setActiveLayer=lambda l: None, mainWindow=lambda: None,
                        messageBar=lambda: None, layerTreeView=lambda: None, addDockWidget=lambda *a: None, openLayoutDesigner=lambda l: None,
                        mapCanvases=lambda: [canvas], layoutDesignerOpened=canvas.extentsChanged, layoutDesignerClosed=canvas.extentsChanged)
tools = QgisTools(iface)
run = tools.registry.execute
X0, Y1, N = 400000, 2700000, 300                          # 6 × 6 km, celdas de 20 m
ROCK = {"blue": 1200, "green": 1500, "red": 1800, "nir": 2100, "swir": 3000, "swir2": 2800}
TARGET, ONCE, FARM = (100, 120, 100, 120), (200, 220, 50, 70), (30, 50, 230, 250)


def tif(path, a):
    ds = gdal.GetDriverByName("GTiff").Create(path, a.shape[1], a.shape[0], 1, gdal.GDT_UInt16)
    ds.SetGeoTransform((X0 - 1000, 20, 0, Y1 + 1000, 0, -20))
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(32614)
    ds.SetProjection(sr.ExportToWkt())
    ds.GetRasterBand(1).WriteArray(a.astype("uint16"))


def scene(day, seed, spots, cloud=1, offset=0, scl=4):
    rng = np.random.default_rng(seed)
    d = {k: v + rng.normal(0, 40, (N + 100, N + 100)) for k, v in ROCK.items()}
    for r0, r1, c0, c1 in spots:
        s = np.s_[r0 + 50:r1 + 50, c0 + 50:c1 + 50]
        d["swir2"][s] /= 1.2
        d["red"][s] *= 1.3
        d["nir"][s] *= 1.3
    urls = {}
    for k, a in d.items():
        urls[k] = "%s/%s_%s.tif" % (ROOT, day, k)
        tif(urls[k], a + offset)
    urls["scl"] = "%s/%s_scl.tif" % (ROOT, day)
    tif(urls["scl"], np.full((N + 100, N + 100), scl))
    return {"id": "S2_" + day, "day": day, "cloud": cloud, "offset": offset, "tile": "13RGH", "baseline": (5, 10), "urls": urls,
            "ring": [(-101, 23), (-98, 23), (-98, 26), (-101, 26), (-101, 23)]}


SCENES = [scene("2026-01-10", 1, [TARGET, ONCE, FARM]), scene("2026-03-01", 2, [TARGET, FARM], offset=1000), scene("2026-04-20", 3, [TARGET, FARM]),
          scene("2026-02-05", 4, [TARGET], cloud=0, scl=9)]                    # casi sin nubes según la escena, pero la zona está tapada
change.scenes = lambda bbox, a, b, cloud=40, get=None: [s for s in SCENES if "2026-01-01" <= s["day"] and str(a) <= s["day"] <= str(b)]
pt.pros.windows = lambda *a, **k: [(__import__("datetime").date(2025, 12, 1), __import__("datetime").date(2026, 5, 31))]
farm = np.zeros((N, N), bool)
farm[FARM[0] - 3:FARM[1] + 3, FARM[2] - 3:FARM[3] + 3] = True
pt._covered = lambda bbox, grid, epsg, mask: _fit(farm, grid)
pt._plain = lambda bbox, grid, epsg: np.zeros((grid[2], grid[1]), bool)


def _fit(a, grid):
    """La máscara de prueba en la rejilla de la herramienta, que puede tener una celda más por lado."""
    box, w, h = grid
    out = np.zeros((h, w), bool)
    r, c = int(round((box[3] - Y1) / 20)), int(round((X0 - box[0]) / 20))
    for i, j in np.argwhere(a):
        if 0 <= i + r < h and 0 <= j + c < w:
            out[i + r, j + c] = True
    return out


def at(row, col):
    return X0 + 20 * col, Y1 - 20 * row


def sgm_chart():
    """Carta «G14-C67» vectorizada: una falla junto a la mancha, un pliegue, un granito, caliza y seis vetas."""
    folder = os.path.join(ROOT, "SGM_Cartas", "G14-C67")
    os.makedirs(folder)
    with open(os.path.join(folder, "1_G14-C67_GM.pdf"), "wb") as fh:
        fh.write(b"%PDF-1.4")
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(6369)
    utm_sr = osr.SpatialReference()
    utm_sr.ImportFromEPSG(32614)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(os.path.join(folder, "contactos.gpkg"))

    def layer(name, kind, fields, rows):
        lyr = ds.CreateLayer(name, utm_sr, kind)
        for f in fields:
            lyr.CreateField(ogr.FieldDefn(f, ogr.OFTInteger if f == "inferida" else ogr.OFTString))
        for wkt, values in rows:
            ft = ogr.Feature(lyr.GetLayerDefn())
            ft.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
            for k, v in zip(fields, values):
                ft.SetField(k, v)
            lyr.CreateFeature(ft)
    a, b, c, d = at(0, 125), at(300, 125), at(0, 20), at(300, 20)
    layer("estructuras", ogr.wkbLineString, ("tipo", "inferida"), [("LINESTRING(%f %f,%f %f)" % (a + b), ("falla_normal", 0)), ("LINESTRING(%f %f,%f %f)" % (c + d), ("anticlinal", 0))])

    def square(r0, r1, c0, c1):
        (x0, y1), (x1, y0) = at(r0, c0), at(r1, c1)
        return "POLYGON((%f %f,%f %f,%f %f,%f %f,%f %f))" % (x0, y0, x1, y0, x1, y1, x0, y1, x0, y0)
    layer("unidades", ogr.wkbPolygon, ("clave", "descripcion"), [(square(130, 160, 90, 130), ("TeGd", "Granodiorita")), (square(0, 300, 200, 300), ("KaCz", "Caliza")),
                                                                 (square(0, 300, 0, 90), ("QhoAl", "Aluvión con clastos de granito"))])
    layer("datos_estructurales", ogr.wkbPoint, ("tipo", "echado_txt"),
          [("POINT(%f %f)" % at(103 + 2 * i, 104 + 2 * i), ("veta", "60")) for i in range(6)] + [("POINT(%f %f)" % at(250, 250), ("estratificacion", "20"))] * 9)
    ds = None


try:
    zone = QgsVectorLayer("Polygon?crs=EPSG:32614&field=id:integer", "Concesión", "memory")
    f = QgsFeature(zone.fields())
    f.setGeometry(QgsGeometry.fromRect(QgsRectangle(X0, Y1 - 20 * N, X0 + 20 * N, Y1)))
    zone.dataProvider().addFeatures([f])
    P.addMapLayer(zone)

    # 1. sin geología
    r = run("mineral_targets", {"area": "Concesión", "points": 5})
    print(r["message"])
    check("descarta la fecha tapada por nubes", sorted(r["days"]) == ["2026-01-10", "2026-03-01", "2026-04-20"], r["days"])
    check("dice que no usó geología", "No usé geología" in r["message"] and "No lo pude comprobar" in r["message"])
    check("dice que no confirma mineral", "No confirma que haya mineral" in r["message"])
    lay = {name.split(" ")[0]: P.mapLayersByName(name)[0] for name in r["layers"]}
    check("cuatro capas", set(lay) == {"Puntos", "Zonas", "Favorabilidad", "Imagen"} and all(x.isValid() for x in lay.values()), r["layers"])
    inside = lambda box, x, y: box[2] <= (x - X0) / 20 <= box[3] and box[0] <= (Y1 - y) / 20 <= box[1]  # noqa: E731
    first = next(x for x in lay["Zonas"].getFeatures() if x["prioridad"] == 1)
    c = first.geometry().centroid().asPoint()
    check("la primera zona es la mancha que se repite", inside(TARGET, c.x(), c.y()) and first["nivel"] == "Alta" and 15 < first["area_ha"] < 21, first.attributes())
    check("lo que sale en una sola fecha no es zona", not any(inside(ONCE, *(lambda p: (p.x(), p.y()))(x.geometry().centroid().asPoint())) and x["area_ha"] > 5 for x in lay["Zonas"].getFeatures()))
    check("un cultivo tampoco", not any(inside(FARM, *(lambda p: (p.x(), p.y()))(x.geometry().centroid().asPoint())) for x in lay["Zonas"].getFeatures()))
    pts = list(lay["Puntos"].getFeatures())
    check("puntos separados y dentro", 1 <= len(pts) <= 5 and all(p.geometry().distance(q.geometry()) >= 199 for p in pts for q in pts if p.id() != q.id()), len(pts))
    with open(os.path.join(r["folder"], "puntos_muestreo.csv"), encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    check("CSV con coordenadas", len(rows) == len(pts) and 24 < float(rows[0]["latitud"]) < 25 and -101 < float(rows[0]["longitud"]) < -99, rows[:1])
    raw = gdal.Open(os.path.join(r["folder"], "favorabilidad.tif")).ReadAsArray()
    check("puntaje de 0 a 100 y sin dato fuera", raw.max() <= 100 and (raw == -1).any(), (raw.min(), raw.max()))
    readme = open(os.path.join(r["folder"], "LEEME_Owen.txt"), encoding="utf-8").read()
    check("el LEEME dice imágenes, pesos y límites", all(x in readme for x in ("S2_2026-03-01", "arcillas 58 %", "Límites", "concesiones")), readme)

    # 2. con la carta del SGM ya vectorizada
    sgm_chart()
    r = run("mineral_targets", {"area": "Concesión", "points": 5})
    print(r["message"])
    zones = P.mapLayersByName(r["layers"][1])
    first = next(x for lyr in zones for x in lyr.getFeatures() if x["prioridad"] == 1 and x["falla_m"] not in (None,) and str(x["falla_m"]) != "NULL")
    check("la zona dice su falla y su intrusivo", "falla o fractura a" in first["por_que"] and "borde de un intrusivo a" in first["por_que"], first["por_que"])
    check("distancia a la falla", 60 <= first["falla_m"] <= 120, first["falla_m"])
    check("usa la geología del SGM", "Usé la geología del SGM de G14-C67" in r["message"], r["message"])
    check("las vetas comprueban el mapa; la estratificación no cuenta", r["known"] and r["known"]["total"] == 6 and r["known"]["percent"] == 100, r["known"])
    check("cuatro pesos", "intrusivos 15 %" in open(os.path.join(r["folder"], "LEEME_Owen.txt"), encoding="utf-8").read())
    check("otra carpeta, no encima", r["folder"].endswith("concesion_2"), r["folder"])

    # 3. capas propias, deshacer y errores
    mines = QgsVectorLayer("Point?crs=EPSG:32614", "Minas", "memory")
    feats = []
    for i in range(6):
        f = QgsFeature()
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(*at(270, 100 + 20 * i))))
        feats.append(f)
    mines.dataProvider().addFeatures(feats)
    P.addMapLayer(mines)
    before = len(P.mapLayers())
    r = run("mineral_targets", {"area": "Concesión", "known": "Minas"})
    check("minas lejos de la mancha: lo admite", r["known"]["total"] == 6 and r["known"]["percent"] < 60, r["known"])
    check("se deshace de una vez", len(P.mapLayers()) == before + len(r["layers"]))
    run("undo_last_change", {})
    check("y quita sus capas", len(P.mapLayers()) == before, len(P.mapLayers()))
    for name, args in (("pide zona", {}), ("capa que no es de líneas", {"area": "Concesión", "faults": "Minas"}), ("demasiados puntos", {"area": "Concesión", "points": 900})):
        try:
            run("mineral_targets", args)
            check(name, False)
        except ToolError as exc:
            check(name, len(str(exc)) > 15, exc)
    pt._covered = lambda bbox, grid, epsg, mask: np.ones((grid[2], grid[1]), bool)
    folders = set(os.listdir(os.path.join(ROOT, "Prospeccion")))
    try:
        run("mineral_targets", {"area": "Concesión"})
        check("zona cubierta", False)
    except ToolError as exc:
        check("zona cubierta: lo explica y no deja basura", "casi no se ve la roca" in str(exc) and set(os.listdir(os.path.join(ROOT, "Prospeccion"))) == folders, exc)
except Exception:  # noqa: BLE001
    traceback.print_exc()
    bad += 1
print("RESULTADO %d / %d" % (good, good + bad), flush=True)
os._exit(1 if bad else 0)
