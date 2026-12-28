"""Parecido a sitios con oro (2.83.0) en QGIS, con una carta del SGM falsa: zonas, límites en el mensaje, 1:250 000 fuera, comprobación y deshacer."""
import csv
import os
import shutil
import sys
import traceback
from types import SimpleNamespace

sys.path.insert(0, os.environ.get("OWEN_PLUGINS", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))))
import numpy as np
from osgeo import gdal, ogr, osr
from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsProject, QgsRectangle, QgsVectorLayer
from qgis.gui import QgsMapCanvas

app = QgsApplication([], True)
app.initQgis()
gdal.UseExceptions()
from owen.core import alteration, i18n, settings
i18n._STATE["lang"] = "es"
ROOT = "/tmp/owen_oro"
shutil.rmtree(ROOT, ignore_errors=True)
os.makedirs(ROOT)
settings.data_dir = lambda: ROOT + "/datos"
import owen.tools.source_tools as source_tools
source_tools.ask_download_dir = lambda *a, **k: ROOT
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

P = QgsProject.instance()
P.setCrs(QgsCoordinateReferenceSystem("EPSG:32614"))
canvas = QgsMapCanvas()
tools = QgisTools(SimpleNamespace(mapCanvas=lambda: canvas, activeLayer=lambda: None, setActiveLayer=lambda layer: True, mainWindow=lambda: None))
reg = tools.registry
good = bad = 0
X0, Y0, SIDE = 400000.0, 2700000.0, 20000.0


def check(name, ok, extra=""):
    global good, bad
    good, bad = good + bool(ok), bad + (not ok)
    print("OK " if ok else "MAL", name, "" if ok else str(extra)[:600], flush=True)


def run(name, args):
    r = reg.execute(name, args)
    if isinstance(r, dict) and r.get("error"):
        raise ToolError(str(r["error"]))
    return r


def square(x0, y0, x1, y1):
    a = [X0 + v * 1000 for v in (x0, x1)] + [Y0 + v * 1000 for v in (y0, y1)]
    return "POLYGON((%f %f,%f %f,%f %f,%f %f,%f %f))" % (a[0], a[2], a[1], a[2], a[1], a[3], a[0], a[3], a[0], a[2])


def chart(code, units, faults, veins, altered=None):
    folder = os.path.join(ROOT, "SGM_Cartas", code)
    os.makedirs(folder)
    with open(os.path.join(folder, "1_%s_GM.pdf" % code), "wb") as fh:
        fh.write(b"%PDF-1.4")
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(32614)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(os.path.join(folder, "contactos.gpkg"))
    for name, kind, fields, rows in (("unidades", ogr.wkbPolygon, ("clave", "descripcion"), units), ("estructuras", ogr.wkbLineString, ("tipo", "inferida"), faults),
                                     ("datos_estructurales", ogr.wkbPoint, ("tipo", "echado_txt"), veins)):
        lyr = ds.CreateLayer(name, sr, kind)
        for f in fields:
            lyr.CreateField(ogr.FieldDefn(f, ogr.OFTString))
        for wkt, values in rows:
            ft = ogr.Feature(lyr.GetLayerDefn())
            ft.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
            for k, v in zip(fields, values):
                ft.SetField(k, v)
            lyr.CreateFeature(ft)
    if altered is not None:
        alteration.write(ds, sr, [(ogr.CreateGeometryFromWkt(wkt), codes) for wkt, codes in altered])
    ds = None


def zone(name, x0, y0, x1, y1):
    lyr = QgsVectorLayer("Polygon?crs=EPSG:32614", name, "memory")
    f = QgsFeature()
    f.setGeometry(QgsGeometry.fromRect(QgsRectangle(X0 + 1000 * x0, Y0 + 1000 * y0, X0 + 1000 * x1, Y0 + 1000 * y1)))
    lyr.dataProvider().addFeatures([f])
    P.addMapLayer(lyr)


try:
    zone("Concesión", 0, 0, 20, 20)
    zone("Valle", 14.5, 1, 19.5, 19)
    zone("Lejos", 60, 60, 70, 70)
    folders = lambda: set(os.listdir(os.path.join(ROOT, "Prospeccion"))) if os.path.isdir(os.path.join(ROOT, "Prospeccion")) else set()  # noqa: E731
    # sólo hay una carta 1:250 000: no se usa
    chart("G14-2", [(square(0, 0, 20, 20), ("KaCz", "Caliza"))], [], [])
    try:
        run("gold_targets", {"area": "Concesión"})
        check("sin carta 1:50 000 no calcula", False)
    except ToolError as exc:
        check("sin carta 1:50 000 lo pide y no deja carpetas", "1:50 000" in str(exc) and not folders(), exc)

    # caliza al oeste, un granito con su falla y varias rocas en el centro, aluvión al este
    chart("G14-C67", [(square(0, 0, 14, 20), ("KaCz", "Caliza")), (square(5, 9, 7, 11), ("TeGd", "Granodiorita")), (square(7, 9, 8, 11), ("TeR", "Riolita")),
                      (square(8, 9, 9, 11), ("TeA", "Andesita")), (square(14, 0, 20, 20), ("QhoAl", "Aluvión"))],
          [("LINESTRING(%f %f,%f %f)" % (X0 + 7500, Y0 + 7000, X0 + 7500, Y0 + 13000), ("falla_normal", "0")),
           ("LINESTRING(%f %f,%f %f)" % (X0 + 1000, Y0 + 1000, X0 + 1000, Y0 + 5000), ("anticlinal", "0")),
           ("LINESTRING(%f %f,%f %f)" % (X0 + 3000, Y0 + 3000, X0 + 3400, Y0 + 3200), ("fractura", "0"))],
          [("POINT(%f %f)" % (X0 + 7000 + 150 * i, Y0 + 9600 + 150 * i), ("veta", "60")) for i in range(6)])
    # la carta 1:250 000 dice «caliza» en todos lados; si se usara, taparía el granito
    r = run("gold_targets", {"area": "Concesión", "points": 6})
    print(r["message"])
    text = r["message"]
    lay = {n.split(" ")[0]: P.mapLayersByName(n)[0] for n in r["layers"]}
    check("tres capas", set(lay) == {"Puntos", "Zonas", "Parecido"} and all(x.isValid() for x in lay.values()), r["layers"])
    first = next(f for f in lay["Zonas"].getFeatures() if f["prioridad"] == 1)
    c = first.geometry().centroid().asPoint()
    check("la primera zona está donde se juntan granito, falla y contactos", 5 <= (c.x() - X0) / 1000 <= 9.5 and 8 <= (c.y() - Y0) / 1000 <= 12, (c.x() - X0, c.y() - Y0))
    check("dice por qué", "la cruza una falla" in first["por_que"] and "contactos entre rocas" in first["por_que"] and "toca el borde de un intrusivo" in first["por_que"], first["por_que"])
    names = [f.name() for f in lay["Zonas"].fields()]
    check("sin campos de satélite", "contactos" in names and "arcillas" not in names, names)
    check("los límites van en el mensaje", all(x in text for x in ("No es una probabilidad", "48 %", "En 37 de ellas", "tapado por aluvión")), text)
    check("sólo usa la carta 1:50 000", "G14-C67" in text and "G14-2" not in text, text)
    check("las vetas lo comprueban", r["known"] and r["known"]["total"] == 6 and r["known"]["percent"] == 100, r["known"])
    ds = gdal.Open(os.path.join(r["folder"], "parecido_a_sitios_con_oro.tif"))
    a, gt = ds.ReadAsArray(), ds.GetGeoTransform()
    at = lambda x, y: a[int((gt[3] - (Y0 + y * 1000)) / -gt[5]), int((X0 + x * 1000 - gt[0]) / gt[1])]  # noqa: E731
    check("el relleno no se califica", at(17, 10) == -1 and at(2, 18) >= 0, (at(17, 10), at(2, 18)))
    check("celdas de 100 m, de 0 a 100", abs(gt[1] - 100) < 1 and a.max() <= 100 and at(7.5, 10) > 95 > 50 > at(1, 18), (gt[1], a.max(), at(7.5, 10), at(1, 18)))
    # el ajuste lee la misma carta con GDAL, sin QGIS: tiene que salir la misma medida en cada celda
    from owen.core import gold_raster, gold_sites
    src = ogr.Open(os.path.join(ROOT, "SGM_Cartas", "G14-C67", "contactos.gpkg"))
    units = [(bytes(f.GetGeometryRef().ExportToWkb()), f["clave"], f["descripcion"]) for f in src.GetLayerByName("unidades")]
    faults = [bytes(f.GetGeometryRef().ExportToWkb()) for f in src.GetLayerByName("estructuras") if f["tipo"].startswith("falla")]
    ms = gdal.Open(os.path.join(r["folder"], "medidas.tif"))
    mine = gold_raster.measure(units, faults, ((gt[0], gt[3] - 100 * ms.RasterYSize, gt[0] + 100 * ms.RasterXSize, gt[3]), ms.RasterXSize, ms.RasterYSize), 32614)
    bands = ms.ReadAsArray()
    seen = bands[0] >= 0
    gap = max(float(abs(bands[i] - mine["parts"][k])[seen].max()) for i, k in enumerate(gold_sites.FEATURES))
    check("el ajuste y QGIS miden lo mismo celda a celda", seen.sum() > 5000 and gap < 1e-5 and not (seen & ~mine["ok"]).any(), (seen.sum(), gap))
    dike = [(ogr.CreateGeometryFromWkt(square(2.03, 2, 2.06, 8)).ExportToWkb(), "TeGd", "Granodiorita")]
    thin = gold_raster.measure(units + dike, [], ((X0, Y0, X0 + 20000, Y0 + 20000), 200, 200), 32614)
    check("un dique de 30 m no se pierde entre los centros de las celdas", thin["body"][150, 20] and thin["to_body"][150, 20] == 0)
    pts = list(lay["Puntos"].getFeatures())
    check("puntos separados", 1 <= len(pts) <= 6 and all(p.geometry().distance(q.geometry()) >= 499 for p in pts for q in pts if p.id() != q.id()), len(pts))
    with open(os.path.join(r["folder"], "puntos_muestreo.csv"), encoding="utf-8-sig") as fh:
        check("CSV", len(list(csv.DictReader(fh))) == len(pts))
    readme = open(os.path.join(r["folder"], "LEEME_Owen.txt"), encoding="utf-8").read()
    check("LEEME con pesos, prueba y límites", all(x in readme for x in ("56 cartas", "Peñasquito", "minas grandes", "No es una probabilidad", "concesiones")), readme)
    check("sin pedirlas, las zonas de alteración no entran", "alteración" not in text and gdal.Open(os.path.join(r["folder"], "medidas.tif")).RasterCount == 3, text)
    before = len(P.mapLayers())
    run("undo_last_change", {})
    check("se deshace de una vez", len(P.mapLayers()) == before - 3, len(P.mapLayers()))

    check("aclara que las vetas conocidas no son sólo de oro", "cualquier sustancia" in text, text)

    # opción aparte: por roca y fallas
    r = run("gold_targets", {"area": "Concesión", "rocks": True})
    print(r["message"])
    check("por roca y fallas: prueba y límites a la vista", all(x in r["message"] for x in ("90 cartas", "57 de cada 100", "normal, 52", "1 punto", "a 9", "No es una probabilidad")), r["message"])
    check("nombre y carpeta aparte", all("por roca y fallas" in x for x in r["layers"]) and r["folder"].rstrip("/").split("_oro_")[-1].startswith("roca_y_fallas"), (r["layers"], r["folder"]))
    ds = gdal.Open(os.path.join(r["folder"], "medidas.tif"))
    from owen.core import gold_rocks
    names = [ds.GetRasterBand(i + 1).GetDescription() for i in range(ds.RasterCount)]
    check("se guardan sus medidas", names == list(gold_rocks.MODEL), names)
    bands = ds.ReadAsArray()
    m = gold_raster.measure(units, faults, ((gt[0], gt[3] - 100 * ds.RasterYSize, gt[0] + 100 * ds.RasterXSize, gt[3]), ds.RasterXSize, ds.RasterYSize), 32614)
    lines = [(bytes(f.GetGeometryRef().ExportToWkb()), f["tipo"], f.GetGeometryRef().Length()) for f in src.GetLayerByName("estructuras")]
    mine = gold_raster.rocks(m, [u + ("",) for u in units], lines, 32614)
    seen = bands[0] >= 0
    gap = max(float(abs(bands[i] - mine[k])[seen].max()) for i, k in enumerate(names))
    check("el ajuste y QGIS miden lo mismo también aquí", seen.sum() > 5000 and gap < 1e-4, (seen.sum(), gap))
    b = gdal.Open(os.path.join(r["folder"], "parecido_a_sitios_con_oro.tif")).ReadAsArray()
    check("califica las mismas celdas y las ordena distinto", np.array_equal(a < 0, b < 0) and not np.array_equal(a, b))
    check("LEEME de la opción", all(x in open(os.path.join(r["folder"], "LEEME_Owen.txt"), encoding="utf-8").read() for x in ("1026 minas", "140 cartas", "526 minas", "de 1 a 9", "Peñasquito")))
    r = run("gold_targets", {"area": "Concesión", "rocks": True, "alteration": True})
    check("no combina las dos opciones y lo dice", "Usé sólo las zonas" in r["message"] and "57 de cada" not in r["message"], r["message"])
    r = run("gold_targets", {"area": "Concesión"})
    check("sin pedirla, el mapa normal queda igual", np.array_equal(gdal.Open(os.path.join(r["folder"], "parecido_a_sitios_con_oro.tif")).ReadAsArray(), a) and "roca y fallas" not in r["message"])

    # opción aparte: zonas de alteración
    r = run("gold_targets", {"area": "Concesión", "alteration": True})
    check("carta vieja: lo dice y el resultado no cambia", "vuelve a descargarlas" in r["message"] and "no hay ninguna" in r["message"] and "Cuidado" not in r["message"], r["message"])
    check("sin zonas queda igual", np.array_equal(gdal.Open(os.path.join(r["folder"], "parecido_a_sitios_con_oro.tif")).ReadAsArray(), a))
    P.clear()
    zone("Concesión", 0, 0, 20, 20)
    zone("Valle", 14.5, 1, 19.5, 19)
    zone("Lejos", 60, 60, 70, 70)
    shutil.rmtree(os.path.join(ROOT, "SGM_Cartas", "G14-C67"))
    chart("G14-C67", [(square(0, 0, 14, 20), ("KaCz", "Caliza")), (square(5, 9, 7, 11), ("TeGd", "Granodiorita")), (square(14, 0, 20, 20), ("QhoAl", "Aluvión"))], [], [],
          [(square(1, 1, 3, 3), ["ARGI", "OXID"])])
    r = run("gold_targets", {"area": "Concesión", "alteration": True})
    print(r["message"])
    b = gdal.Open(os.path.join(r["folder"], "parecido_a_sitios_con_oro.tif")).ReadAsArray()
    was, now = a[int((gt[3] - (Y0 + 2000)) / -gt[5]), int((X0 + 2000 - gt[0]) / gt[1])], b[int((gt[3] - (Y0 + 2000)) / -gt[5]), int((X0 + 2000 - gt[0]) / gt[1])]
    check("la zona de alteración sube", now > 90 > was, (was, now))
    check("el cuidado va a la vista", all(x in r["message"] for x in ("212", "312", "157", "Cuidado", "minas que ya conoce", "68", "1 km")), r["message"])
    zl = next(P.mapLayersByName(x)[0] for x in r["layers"] if x.startswith("Zonas"))
    check("dice por qué con alteración", any("alteración" in f["por_que"] for f in zl.getFeatures()) and "alteracion_m" in zl.fields().names(), [f["por_que"] for f in zl.getFeatures()])
    pl = next(P.mapLayersByName(x)[0] for x in r["layers"] if x.startswith("Puntos"))
    at = [f.geometry().asPoint() for f in pl.getFeatures()]
    check("con alteración los puntos van a 1 km o más", len(at) > 1 and min(p.distance(q) for i, p in enumerate(at) for q in at[:i]) >= 999, len(at))
    check("nombre y carpeta aparte", "con alteración" in zl.name() and "alteracion" in os.path.basename(r["folder"]), (zl.name(), r["folder"]))
    ds = gdal.Open(os.path.join(r["folder"], "medidas.tif"))
    check("la medida se guarda", ds.RasterCount == 4 and ds.GetRasterBand(4).GetDescription() == "alteracion", ds.RasterCount)
    ds = None
    check("LEEME con el límite", all(x in open(os.path.join(r["folder"], "LEEME_Owen.txt"), encoding="utf-8").read() for x in ("cartas nuevas", "62 %", "0.74", "1000 m")))

    chart("G14-C68", [(square(200, 0, 220, 20), ("KaCz", "Caliza"))], [], [])
    zone("Pareja", 205, 5, 215, 15)
    had = folders()
    for name, area, words in (("puro relleno", "Valle", "relleno"), ("todo igual", "Pareja", "No hay base"), ("sin carta encima", "Lejos", "carta geológica")):
        try:
            run("gold_targets", {"area": area})
            check(name, False)
        except ToolError as exc:
            check(name + ": lo explica y no deja basura", words in str(exc) and folders() == had, exc)
except Exception:  # noqa: BLE001
    traceback.print_exc()
    bad += 1
print("RESULTADO %d / %d" % (good, good + bad), flush=True)
os._exit(1 if bad else 0)
