"""Cambios entre fechas (2.62.0) en QGIS con escenas Sentinel-2 falsas: superficies conocidas, dudas, manchas, puntos y exactitud."""
import csv
import json
import os
import shutil
import sys
import traceback
from types import SimpleNamespace

sys.path.insert(0, os.environ.get("OWEN_PLUGINS", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))))
import numpy as np
from osgeo import gdal, osr
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsProject, QgsRasterLayer, QgsRectangle,
                       QgsVectorLayer)
from qgis.gui import QgsMapCanvas

app = QgsApplication([], True)
app.initQgis()
gdal.UseExceptions()
from owen.core import change, i18n, settings
i18n._STATE["lang"] = "es"
ROOT = "/tmp/owen_cambios_v16"
shutil.rmtree(ROOT, ignore_errors=True)
os.makedirs(ROOT)
settings.data_dir = lambda: ROOT + "/datos"
import owen.tools.source_tools as source_tools
source_tools.ask_download_dir = lambda *a, **k: ROOT
from owen.tools import rkit
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

good = bad = 0


def check(name, value, extra=""):
    global good, bad
    good, bad = good + bool(value), bad + (not value)
    print("OK" if value else "MAL", name, "" if value else str(extra)[:800], flush=True)


P = QgsProject.instance()
utm = QgsCoordinateReferenceSystem("EPSG:32614")
P.setCrs(utm)
canvas = QgsMapCanvas()
canvas.resize(700, 700)
canvas.setDestinationCrs(utm)
iface = SimpleNamespace(mapCanvas=lambda: canvas, activeLayer=lambda: None, setActiveLayer=lambda l: None, mainWindow=lambda: None,
                        messageBar=lambda: None, layerTreeView=lambda: None, addDockWidget=lambda *a: None, openLayoutDesigner=lambda l: None,
                        mapCanvases=lambda: [canvas], layoutDesignerOpened=canvas.extentsChanged, layoutDesignerClosed=canvas.extentsChanged)
tools = QgisTools(iface)
run = tools.registry.execute
X0, Y1, N = 560000, 2880000, 300           # 3 × 3 km en Reynosa, celdas de 10 m
KEYS = ("blue", "green", "red", "nir", "swir")
VEG, BARE, WATER = (300, 600, 400, 3500, 1500), (1500, 1800, 2200, 2600, 3300), (500, 600, 400, 200, 100)


def tif(path, a, cell):
    ds = gdal.GetDriverByName("GTiff").Create(path, a.shape[1], a.shape[0], 1, gdal.GDT_UInt16)
    ds.SetGeoTransform((X0 - 500, cell, 0, Y1 + 500, 0, -cell))
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(32614)
    ds.SetProjection(sr.ExportToWkt())
    ds.GetRasterBand(1).WriteArray(a)
    ds.GetRasterBand(1).SetNoDataValue(0)


def scene(day, cloud, blocks, offset=0):
    rng = np.random.default_rng(3)
    noise = rng.integers(0, 60, (N + 100, N + 100))
    urls, sc = {}, {"id": "S2_" + day, "day": day, "cloud": cloud, "offset": offset, "tile": "14RNP", "baseline": (5, 10),
                    "ring": [(-100, 25), (-97, 25), (-97, 27), (-100, 27), (-100, 25)]}
    scl = np.full((N + 100, N + 100), 4, "uint16")
    for i, k in enumerate(KEYS):
        a = np.full((N + 100, N + 100), VEG[i], "uint16") + noise.astype("uint16")
        for (r0, r1, c0, c1), color, code in blocks:
            a[r0 + 50:r1 + 50, c0 + 50:c1 + 50] = color[i]
            scl[r0 + 50:r1 + 50, c0 + 50:c1 + 50] = code
        urls[k] = "%s/%s_%s.tif" % (ROOT, day, k)
        tif(urls[k], a + offset, 10)
    urls["scl"] = "%s/%s_scl.tif" % (ROOT, day)
    tif(urls["scl"], scl[::2, ::2], 20)
    return dict(sc, urls=urls)


LAKE = (0, 60, 0, 60)
OLD = [scene("2019-12-20", 1, [(LAKE, WATER, 6)]), scene("2019-07-01", 0, [(LAKE, WATER, 6)])]
NEW = [scene("2024-12-25", 1, [(LAKE, WATER, 6), ((0, 60, 60, 120), WATER, 6), ((100, 200, 100, 200), BARE, 5), ((250, 300, 250, 300), (9000,) * 5, 9),
                               ((260, 263, 20, 23), BARE, 5)], offset=1000),
       scene("2024-12-15", 0, [((0, N, 0, N), (9000,) * 5, 9)])]     # casi sin nubes en la escena, pero tapa justo la zona
change.scenes = lambda bbox, a, b, cloud=40, get=None: [s for s in OLD + NEW if str(a) <= s["day"] <= str(b) and s["cloud"] <= cloud]
try:
    zone = QgsVectorLayer("Polygon?crs=EPSG:32614&field=id:integer", "Zona", "memory")
    f = QgsFeature(zone.fields())
    f.setGeometry(QgsGeometry.fromRect(QgsRectangle(X0, Y1 - 10 * N, X0 + 10 * N, Y1)))
    zone.dataProvider().addFeatures([f])
    P.addMapLayer(zone)
    r = run("satellite_change", {"before": "2024", "after": "2019", "area": "Zona"})
    print(r["message"])
    area = {k: v for k, v in r["areas_ha"]}
    check("elige la misma época y la imagen despejada en la zona", "2019-12-20" in r["message"] and "2024-12-25" in r["message"])
    bare = area.get(change.CLASSES[6][0], 0) + area.get(change.CLASSES[1][0], 0)
    check("terreno limpio: 100 ha", abs(bare - 100) < 5, area)
    check("agua nueva: 36 ha", abs(area.get("Agua nueva", 0) - 36) < 3, area)
    check("la nube es «no se sabe»", "No se sabe qué pasó en 2" in r["message"], r["message"])
    check("la mancha de 9 celdas sale del mapa", "Dejé fuera del mapa" in r["message"])
    by = {n.split(" ")[0]: P.mapLayersByName(n)[0] for n in r["layers"]}
    doubt = gdal.Open(rkit.source_path(by["Zonas"])).ReadAsArray()
    check("y queda como dudosa", (doubt == 3).any() and (doubt == 1).sum() > 2000)
    patches = by["Manchas"]
    rows = [(x["cambio"], x["area_ha"], x["confianza"], x["revision"]) for x in patches.getFeatures()]
    check("manchas con confianza", len(rows) >= 2 and rows[0][1] > 90 and rows[0][2] == "alta" and rows[0][3] == "Por revisar", rows)
    check("archivos", all(os.path.exists(os.path.join(r["folder"], x)) for x in ("cambios.csv", "LEEME_Owen.txt", "cambios.tif", "zonas_dudosas.tif")))
    raw = gdal.Open(r["folder"] + "/sentinel2_2024-12-25.tif").ReadAsArray()
    check("se resta el valor que ESA suma desde 2022", abs(int(raw[3][150, 150]) - 2600) < 5, raw[3][150, 150])
    order = [n.name() for n in P.layerTreeRoot().children()]
    check("las dudas quedan sobre el mapa", order.index(r["layers"][0]) < order.index(r["layers"][1]) < order.index(r["layers"][2]) < order.index("Sentinel-2 2024-12-25"), order)
    # puntos y exactitud
    p = run("change_check_points", {"per_class": 15})
    pts = P.mapLayersByName(p["layers"][0])[0]
    maps = [x["mapa"] for x in pts.getFeatures()]
    check("puntos en todas las clases", "Sin cambio" in maps and "Agua nueva" in maps and min(maps.count(m) for m in set(maps)) >= 5, {m: maps.count(m) for m in set(maps)})
    check("la lista de opciones", len(pts.editorWidgetSetup(pts.fields().indexOf("real")).config()["map"]) == len(set(maps)) + 1)
    try:
        run("change_accuracy", {})
        check("sin revisar avisa", False)
    except ToolError as exc:
        check("sin revisar avisa", "Quedan %d" % len(maps) in str(exc), exc)
    pts.startEditing()
    col = pts.fields().indexOf("real")
    wrong = 0
    for x in list(pts.getFeatures()):
        value = x["mapa"]
        if value == "Agua nueva" and wrong < 3:
            value, wrong = "Sin cambio", wrong + 1
        pts.changeAttributeValue(x.id(), col, value)
    check("guarda la revisión", pts.commitChanges(), pts.commitErrors())
    r2 = run("change_accuracy", {})
    print(r2["message"])
    check("exactitud con los tres errores", 0.97 < r2["overall"] < 1 and r2["margin"] > 0 and os.path.exists(r2["path"]), r2)
    # otras zonas y errores claros
    canvas.setExtent(QgsRectangle(X0 + 800, Y1 - 2200, X0 + 2200, Y1 - 800))
    r = run("satellite_change", {"before": "2019-12", "after": "2024-12", "area": "vista", "topic": "agua"})
    check("vista y un solo tema", "No encontré cambios" in r["message"], r["message"])
    for args, text in (({"before": "2016", "after": "2024", "area": "Zona"}, "2017"), ({"before": "2019", "after": "2023", "area": "Zona"}, "No hay imágenes"),
                       ({"before": "2019", "after": "2024", "area": "Nada"}, "Nada")):
        n = len(os.listdir(ROOT + "/Cambios"))
        try:
            run("satellite_change", args)
            check("error claro " + text, False)
        except ToolError as exc:
            check("error claro " + text, text in str(exc) and len(os.listdir(ROOT + "/Cambios")) == n, exc)
    # dos mapas de clases
    old = np.ones((100, 100), "uint8")
    old[:, 50:] = 2
    old[:20, :20] = 5
    new = old.copy()
    new[40:60, 0:20] = 2                    # cultivo → pastizal (se confunden)
    new[0:10, 0:10] = 1                     # construido → cultivo (casi nunca ocurre)
    new[:, 50] = 1                          # un borde de una celda
    new[80:95, 70:95] = 5                   # pastizal → construido, claro
    layers = []
    for name, a in (("Cobertura 2018", old), ("Cobertura 2024", new)):
        path = ROOT + "/%s.tif" % name.replace(" ", "_")
        tif(path, a.astype("uint16"), 10)
        lyr = QgsRasterLayer(path, name)
        rkit.paletted(lyr, [1, 2, 5], ["Cultivos", "Pastizal", "Construido"], ["#f096ff", "#ffff4c", "#fa0000"])
        P.addMapLayer(lyr)
        layers.append(lyr)
    r = run("class_change", {"before": "Cobertura 2018", "after": "Cobertura 2024"})
    print(r["message"])
    d = gdal.Open(r["folder"] + "/zonas_dudosas.tif").ReadAsArray()
    check("razones de duda", d[50, 10] == 3 and d[5, 5] == 4 and d[30, 50] in (1, 2) and d[88, 80] == 0, (d[50, 10], d[5, 5], d[30, 50], d[88, 80]))
    with open(r["folder"] + "/matriz.csv", encoding="utf-8-sig") as fh:
        rows = {x[0]: x[1:] for x in csv.reader(fh)}
    check("matriz", rows["Pastizal"] == ["1.0", "45.25", "3.75"] and rows["Construido"][0] == "1.0", rows)
    check("superficie del cambio", abs(r["areas_ha"][0][1] - 9.75) < 0.01, r["areas_ha"])
    p = run("change_check_points", {"layer": "Cobertura 2024", "per_class": 10})
    check("también sirve para cualquier clasificación", json.loads(P.mapLayersByName(p["layers"][0])[0].customProperty("owen_exactitud"))["Cultivos"] > 40)
    try:
        run("class_change", {"before": "Cobertura 2018", "after": "Cobertura 2018"})
        check("misma capa", False)
    except ToolError as exc:
        check("misma capa", "misma capa" in str(exc), exc)
except Exception:  # noqa: BLE001
    traceback.print_exc()
    bad += 1
print("%d / %d" % (good, good + bad), flush=True)
os._exit(1 if bad else 0)
