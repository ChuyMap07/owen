"""Libro de Excel con los parámetros geomorfológicos (2.75.0): cuencas simuladas con medidas conocidas."""
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from osgeo import gdal, osr
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature, QgsGeometry, QgsProject, QgsRasterLayer, QgsVectorLayer)
from owen.core import basin_excel as X, i18n, settings
from owen.tools import basin_tools as T
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

gdal.UseExceptions()
ok = total = 0


def check(name, cond, extra=""):
    global ok, total
    total += 1
    ok += bool(cond)
    if not cond:
        print("MAL", name, extra)


def near(name, a, b, tol):
    check(name, abs(a - b) <= tol, "%s ≈ %s" % (a, b))


def layer(kind, name, crs, rows, fields=""):
    lyr = QgsVectorLayer("%s?crs=%s%s" % (kind, crs, fields), name, "memory")
    for wkt, attrs in rows:
        f = QgsFeature(lyr.fields())
        f.setGeometry(QgsGeometry.fromWkt(wkt))
        f.setAttributes(attrs)
        lyr.dataProvider().addFeatures([f])
    lyr.updateExtents()
    QgsProject.instance().addMapLayer(lyr)
    return lyr


def main(folder):
    from openpyxl import load_workbook
    i18n._STATE["lang"] = "es"
    P = QgsProject.instance()
    P.setCrs(QgsCoordinateReferenceSystem("EPSG:32614"))
    x0, y1, n, px = 500000.0, 2110000.0, 500, 20.0
    X_, Y_ = np.meshgrid(x0 + px * (np.arange(n) + .5), y1 - px * (np.arange(n) + .5))
    z = 1000 + .05 * (Y_ - 2100000) + .1 * np.abs(X_ - 505000)              # valle en V que baja al sur
    dem = os.path.join(folder, "mde.tif")
    ds = gdal.GetDriverByName("GTiff").Create(dem, n, n, 1, gdal.GDT_Float32)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(32614)
    ds.SetGeoTransform((x0, px, 0, y1, 0, -px))
    ds.SetProjection(srs.ExportToWkt())
    ds.GetRasterBand(1).WriteArray(z.astype("float32"))
    ds = None
    P.addMapLayer(QgsRasterLayer(dem, "mde"))
    box = "POLYGON((503000 2101000,507000 2101000,507000 2109000,503000 2109000,503000 2101000))"
    small = "POLYGON((501000 2101000,502500 2101000,502500 2104000,501000 2104000,501000 2101000))"
    layer("Polygon", "cuencas", "EPSG:32614", [(box, ["Río Seco"]), (small, ["La Mesa / norte"])], "&field=nombre:string(40)")
    layer("Polygon", "cuenca sola", "EPSG:32614", [(box, [])])
    layer("LineString", "corrientes", "EPSG:32614", [
        ("LINESTRING(505000 2109000,505000 2105000,505000 2100500)", []), ("LINESTRING(503500 2106500,505000 2105000)", []),
        ("LINESTRING(505000 2105000,506500 2106500)", [])])
    from qgis.gui import QgsMapCanvas

    class Iface:
        def __init__(self):
            self.canvas = QgsMapCanvas()

        def mapCanvas(self):
            return self.canvas

        def __getattr__(self, _n):
            return lambda *a, **k: None
    q = QgisTools(Iface())
    run = lambda **a: q.registry.execute("basin_geomorphology", a)  # noqa: E731
    with patch.object(settings, "download_dir", lambda: folder), patch.object(T, "_open", lambda p: None):
        rows, notes = T.study(q, ["cuencas"], "mde", "corrientes")
        a = rows[0]
        near("área", a["area"], 32e6, 1)
        near("perímetro", a["perimetro"], 24000, .01)
        near("longitud máxima", a["longitud"], math.hypot(4000, 8000), .01)
        near("mínima", a["zmin"], 1051.5, 1)
        near("máxima", a["zmax"], 1649, 2)
        near("pendiente del terreno", a["pend_pct"], 100 * math.hypot(.05, .1), .2)
        check("píxeles", sum(a["counts"]) == 80000, sum(a["counts"]))
        near("corrientes dentro de la cuenca", a["corrientes_km"], 8 + 2 * 2.1213, .01)
        near("cauce principal", a["cauce_km"], 8, .001)
        check("Strahler", [(o, c) for o, c, _k in a["orders"]] == [(1, 3), (2, 1)], a["orders"])
        near("nace arriba", a["cauce_zini"] - a["cauce_zfin"], 400, 3)
        r = X.compute(a)
        near("altitud media = media de los píxeles", r["media"], 1000 + .05 * 5000 + .1 * 1000, 3)
        near("cobertura", r["cobertura"], 100, .01)
        check("sin corrientes en la otra", "corrientes_km" not in rows[1] and any("Ninguna corriente" in t for t in notes), notes)
        check("mismo intervalo para comparar", rows[0]["step"] == rows[1]["step"])

        out = run(basins=["cuencas"], dem="mde", streams="corrientes", interval=50)
        check("archivo", os.path.isfile(out["path"]) and out["path"].startswith(folder), out)
        wb = load_workbook(out["path"])
        check("hojas", wb.sheetnames == ["Resumen", "Río Seco", "La Mesa   norte", "Guía"], wb.sheetnames)
        check("gráficas y mapa", (len(wb["Río Seco"]._charts), len(wb["Río Seco"]._images)) == (8, 1), (len(wb["Río Seco"]._charts), len(wb["Río Seco"]._images)))
        check("sin drenaje: seis gráficas", len(wb["La Mesa   norte"]._charts) == 6)
        check("mensaje", "Río Seco" in out["message"] and "densidad de drenaje" in out["message"], out["message"])
        if os.environ.get("OWEN_COPIA"):
            import shutil
            shutil.copy(out["path"], os.environ["OWEN_COPIA"])

        # en grados: se mide en UTM y da lo mismo
        g = QgsGeometry.fromWkt(box).densifyByDistance(100)
        g.transform(QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:32614"), QgsCoordinateReferenceSystem("EPSG:4326"), P))
        layer("Polygon", "en grados", "EPSG:4326", [(g.asWkt(12), [])])
        deg = T.study(q, ["en grados"], "mde")[0][0]
        near("área desde grados", deg["area"], 32e6, 200)
        near("media desde grados", X.compute(deg)["media"], r["media"], 2)

        # contorno en escalones: el perímetro no se infla
        cells = [(i, j) for i in range(-60, 60) for j in range(-60, 60) if (i + .5) ** 2 + (j + .5) ** 2 < 58 ** 2]
        circle = QgsGeometry.unaryUnion([QgsGeometry.fromWkt("POLYGON((%d %d,%d %d,%d %d,%d %d,%d %d))" % (i, j, i + 1, j, i + 1, j + 1, i, j + 1, i, j)) for i, j in cells])
        circle = circle.simplify(0)
        per, smooth = T.perimeter(circle)
        check("contorno de ráster", smooth and abs(per / (2 * math.pi * 58) - 1) < .06, (per / (2 * math.pi * 58), smooth, circle.length()))
        check("un rectángulo no es un ráster", T.perimeter(QgsGeometry.fromWkt(box)) == (24000.0, False))

        blank = run(template=True)
        check("plantilla", load_workbook(blank["path"]).sheetnames == ["Resumen", "Cuenca 1", "Cuenca 2", "Cuenca 3", "Guía"])
        for name, text, args in (("falta el MDE", "Necesito", dict(basins=["cuencas"])), ("intervalo mínimo", "franjas", dict(basins=["cuencas"], dem="mde", interval=1)),
                                 ("no son polígonos", "polígonos", dict(basins=["corrientes"], dem="mde")), ("campo", "no tiene el campo", dict(basins=["cuencas"], dem="mde", name_field="x"))):
            try:
                run(**args)
                check(name, False)
            except ToolError as exc:
                check(name, text in str(exc), exc)
        layer("Polygon", "lejos", "EPSG:32614", [("POLYGON((600000 2101000,601000 2101000,601000 2102000,600000 2101000))", [])])
        try:
            run(basins=["lejos"], dem="mde")
            check("fuera del MDE", False)
        except ToolError as exc:
            check("fuera del MDE", "no cubre" in str(exc), exc)
        m = q.registry.execute("basin_morphometry", {"basin": "cuenca sola", "dem": "mde"})
        check("morfometría rápida sigue igual", "32.000 km²" in m["message"], m["message"])


if __name__ == "__main__":
    app = QgsApplication([], True)
    app.initQgis()
    import sys
    sys.path.insert(0, os.path.join(QgsApplication.prefixPath(), "share", "qgis", "python", "plugins"))
    from processing.core.Processing import Processing
    Processing.initialize()
    with TemporaryDirectory() as tmp:
        main(str(Path(tmp).resolve()))
        QgsProject.instance().clear()
    print("RESULTADO %d/%d" % (ok, total), flush=True)
    os._exit(0 if ok == total else 1)
