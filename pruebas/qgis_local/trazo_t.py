"""Trazo de carreteras y vías férreas completo, con terreno, OpenStreetMap y buscador de lugares simulados."""
import csv
import gc
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse
import numpy as np
from osgeo import gdal, ogr, osr
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature, QgsGeometry, QgsPointXY,
                       QgsProject, QgsRasterLayer, QgsVectorLayer)
from owen.core import global_rasters, i18n, route_norms as N, settings
from owen.tools import geocode_tools, global_raster_tools, route_tools as T
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

gdal.UseExceptions()
X0, Y0, SIZE, CELL = 480000, 2600000, 420, 30.0
UTM = "EPSG:32614"


def lonlat(x, y):
    p = QgsCoordinateTransform(QgsCoordinateReferenceSystem(UTM), QgsCoordinateReferenceSystem("EPSG:4326"),
                               QgsProject.instance()).transform(QgsPointXY(x, y))
    return p.x(), p.y()


def raster(path, data, kind=gdal.GDT_Float32):
    ds = gdal.GetDriverByName("GTiff").Create(str(path), SIZE, SIZE, 1, kind)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(32614)
    ds.SetProjection(srs.ExportToWkt())
    ds.SetGeoTransform((X0, CELL, 0, Y0 + SIZE * CELL, 0, -CELL))
    ds.GetRasterBand(1).WriteArray(data)
    ds = None


def terrain():
    y, x = np.mgrid[0:SIZE, 0:SIZE] * CELL
    ridge = 170 * np.exp(-((x - 6300) / 1500) ** 2) * (1 + .5 * np.sin(y / 1700))
    return ridge + 9 * np.sin(x / 600) * np.cos(y / 800) + 300


PLACES = {"Villa Uno": (X0 + 2500, Y0 + 3000), "Villa Dos": (X0 + 10000, Y0 + 9000), "El Medio": (X0 + 5000, Y0 + 9000)}


class Web:
    """Nominatim y Overpass: dos lugares, una carretera y un río que cruzan de sur a norte."""
    def __init__(self):
        self.fail, self.calls = False, []

    def __call__(self, url, data=None, timeout=0):
        self.calls.append("cruces" if data else "lugar")
        if data:
            if self.fail:
                raise OSError("504 Gateway Timeout")
            rows = []
            for x, tags in ((8000, {"highway": "primary", "name": "Carretera vieja"}), (8010, {"highway": "primary", "name": "Carretera vieja"}),
                            (4000, {"waterway": "river", "name": "Río Seco"}), (9000, {"railway": "rail"})):
                line = [lonlat(X0 + x, Y0 + y) for y in (500, 6000, 12000)]
                rows.append({"type": "way", "id": x, "tags": tags, "geometry": [{"lon": a, "lat": b} for a, b in line]})
            return json.dumps({"elements": rows})
        q = parse_qs(urlparse(url).query)["q"][0]
        if q not in PLACES:
            return "[]"
        lon, lat = lonlat(*PLACES[q])
        return json.dumps([{"lat": "24.9", "lon": "-120.0", "display_name": q + ", lejos", "importance": .9, "type": "city"}] * (q == "Villa Dos") +
                          [{"lat": str(lat), "lon": str(lon), "display_name": q + ", Tamaulipas", "importance": .4, "type": "town"}])


def check_places():
    """Respuestas reales de Nominatim (23-dic-2026): el municipio salía antes que el pueblo, y Tampico era el de Illinois."""
    def row(lat, lon, kind, name):
        return {"lat": lat, "lon": lon, "tipo": kind, "nombre": name, "importancia": None}
    county, town = "boundary/administrative", "place/town"
    jaumave = [row(23.472, -99.426, county, "Jaumave, Tamaulipas, México"), row(23.405, -99.381, town, "Jaumave, Tamaulipas, 87930, México")]
    tampico = [row(41.632, -89.785, county, "Tampico, Whiteside County, Illinois, United States"),
               row(22.270, -97.895, county, "Tampico, Tamaulipas, México"), row(40.049, -84.793, "place/hamlet", "Tampico, Ohio, United States"),
               row(22.216, -97.858, "place/city", "Tampico, Tamaulipas, 89080, México")]
    tula = [row(22.948, -99.806, county, "Tula, Tamaulipas, 87900, México")]
    cabecera = [row(23.0, -99.717, town, "Ciudad Tula, Tula, Tamaulipas, México")]
    assert T._best_place("Jaumave", jaumave) == (jaumave[1], False)
    assert T._best_place("Tampico", tampico) == (tampico[3], False)
    with patch.object(T, "_search_place", lambda t: cabecera if t == "Ciudad Tula" else []):
        assert T._best_place("Tula", tula) == (cabecera[0], False)
    with patch.object(T, "_search_place", lambda t: []):
        assert T._best_place("Tula", tula) == (tula[0], True)
    laredo = [row(27.5, -99.5, "place/city", "Laredo, Texas, United States")]
    assert T._best_place("Laredo", laredo) == (laredo[0], False)


def memory(kind, rows, name, crs=UTM):
    lyr = QgsVectorLayer("%s?crs=%s" % (kind, crs), name, "memory")
    feats = []
    for wkt in rows:
        f = QgsFeature(lyr.fields())
        f.setGeometry(QgsGeometry.fromWkt(wkt))
        feats.append(f)
    assert lyr.dataProvider().addFeatures(feats)[0]
    lyr.updateExtents()
    QgsProject.instance().addMapLayer(lyr)
    return lyr


def failure(run, **args):
    try:
        run(**args)
    except ToolError as exc:
        return str(exc)
    raise AssertionError("debía avisar: %s" % args)


def table(folder, name):
    with open(Path(folder) / name, encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def shape(res):
    lyr = QgsProject.instance().mapLayer(res["layer_id"])
    return next(lyr.getFeatures()).geometry()


def test(root):
    i18n._STATE["lang"] = "es"
    settings.set_download_dir(root)
    dem, soil = Path(root) / "mde.tif", Path(root) / "suelo.tif"
    raster(dem, terrain())
    cover = np.full((SIZE, SIZE), 30, "uint8")
    cover[:, 130:134] = 80                                                  # el río, 120 m de ancho
    raster(soil, cover, gdal.GDT_Byte)
    project, tools, web = QgsProject.instance(), QgisTools(None), Web()
    run = lambda **a: tools.registry.execute("design_route", a)     # noqa: E731
    tiles = lambda key, *_a, **_k: [str(soil if key == "worldcover" else dem)]     # noqa: E731
    with patch.object(geocode_tools, "_get", web), patch.object(global_rasters, "tiles", tiles), \
            patch.object(global_raster_tools, "_remote", lambda u: u), patch("time.sleep", lambda s: None):
        check_places()
        # --- carretera completa
        res = run(kind="carretera", start="Villa Uno", end="Villa Dos", type="C", speed=80)
        print(res["message"])
        assert res["ok"] and "Cumple los" in res["message"], res["message"]
        names = [l.name() for l in project.mapLayers().values()]
        assert "Carretera Villa Uno - Villa Dos" in names and "Puentes y túneles" in names and len(names) == 7, names
        assert all(l.isValid() and l.crs().authid() == UTM for l in project.mapLayers().values())
        g = shape(res)
        first, last = g.vertexAt(0), g.vertexAt(g.constGet().nCoordinates() - 1)
        # sale y llega donde se pidió, aunque el buscador ponga primero un «Villa Dos» lejano
        assert math.dist((first.x(), first.y()), PLACES["Villa Uno"]) < 1 and math.dist((last.x(), last.y()), PLACES["Villa Dos"]) < 1
        assert first.is3D() and 290 < first.z() < 330 and abs(g.length() - res["length_m"]) < 1
        folder = res["folder"]
        for f in ("trazo.gpkg", "trazo.dxf", "perfil.png", "memoria.docx", "memoria.pdf"):
            assert os.path.getsize(Path(folder) / f) > 2000, f
        p = N.road("C", "lomerio", 80)
        curves = table(folder, "curvas_horizontales.csv")
        assert curves and all(float(c["radio_m"]) >= p["rmin"] for c in curves)
        grades = [abs(float(r["pendiente_salida_pct"])) for r in table(folder, "rasante.csv") if r["pendiente_salida_pct"]]
        assert max(grades) <= 6.0001
        # la geometría dibujada tiene el radio que dice la tabla
        arcs = [f for l in project.mapLayers().values() if l.name().startswith("Tangentes") for f in l.getFeatures() if f["tipo"] == "arco"]
        for f in arcs:
            arc = f.geometry()
            v = [(q.x(), q.y()) for q in arc.vertices()]
            if arc.length() < 60:
                continue
            a, b, c = v[1], v[len(v) // 2], v[-2]
            area = abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])) / 2
            radius = math.dist(a, b) * math.dist(b, c) * math.dist(a, c) / (4 * area)
            assert abs(radius - f["radio_m"]) < .02 * f["radio_m"], (radius, f["radio_m"])
        spots = [f for l in project.mapLayers().values() if l.name() == "Cruces y alcantarillas" for f in l.getFeatures()]
        kinds = [f["tipo"] for f in spots]
        assert kinds.count("carretera o camino") == 1 and kinds.count("corriente de agua") == 1 and kinds.count("vía férrea") == 1, kinds
        assert "7.50" in next(f["recomendacion"] for f in spots if f["tipo"] == "vía férrea") or \
            "viaducto" in next(f["recomendacion"] for f in spots if f["tipo"] == "vía férrea")
        # sobre el río va un puente
        river = next(f for f in spots if f["tipo"] == "corriente de agua")
        assert river["recomendacion"].startswith(("Pasa bajo el viaducto", "Pasa por encima")), river["recomendacion"]
        dxf = ogr.Open(str(Path(folder) / "trazo.dxf"))
        layers = {f.GetField("Layer") for f in dxf.GetLayer(0)}
        assert {"EJE", "DERECHO_DE_VIA", "CADENAMIENTO"} <= layers, layers
        dxf = None
        # --- lo mismo evitando una zona; el terreno ya no se baja; sin OpenStreetMap se dice
        mid = g.interpolate(g.length() / 2).asPoint()
        zone = memory("Polygon", [QgsGeometry.fromPointXY(mid).buffer(900, 12).asWkt()], "Reserva")
        web.fail = True
        with patch.object(global_rasters, "tiles", side_effect=AssertionError("ya estaba guardado")):
            res2 = run(kind="carretera", start="Villa Uno", end="Villa Dos", type="C", speed=80, avoid="Reserva")
        assert "OpenStreetMap no respondió" in res2["message"] and res2["folder"] != folder
        assert not shape(res2).intersects(next(zone.getFeatures()).geometry()), "entró en la zona que se evita"
        assert T.LAST["avoid"] == "Reserva" and T.LAST["speed"] == 80
        before = len(project.mapLayers())
        tools.registry.execute("undo_last_change", {})
        assert len(project.mapLayers()) == before - len(res2["layers"]) and os.path.isdir(res2["folder"])
        # --- vía férrea con un MDE propio y puntos de una capa
        own = QgsRasterLayer(str(dem), "Mi relieve")
        project.addMapLayer(own)
        memory("Point", ["Point(%d %d)" % PLACES[n] for n in ("Villa Uno", "El Medio", "Villa Dos")], "Estaciones")
        with patch.object(geocode_tools, "_get", side_effect=OSError("sin red")):
            res3 = run(kind="ferrocarril", line="Estaciones", type="carga", dem="Mi relieve", max_grade=1.2)
        print(res3["message"])
        assert "«Mi relieve»" in open_docx(Path(res3["folder"]) / "memoria.docx")
        assert max(abs(float(r["pendiente_salida_pct"])) for r in table(res3["folder"], "rasante.csv") if r["pendiente_salida_pct"]) <= 1.2001
        assert shape(res3).distance(QgsGeometry.fromPointXY(QgsPointXY(*PLACES["El Medio"]))) < 400
        # --- mi propia línea: el eje la sigue
        mine = memory("LineString", ["LineString(%d %d,%d %d,%d %d)" % (PLACES["Villa Uno"] + PLACES["El Medio"] + PLACES["Villa Dos"])], "Trazo a mano")
        res4 = run(kind="carretera", line="Trazo a mano", type="D", speed=50)
        axis, asked = shape(res4), next(mine.getFeatures()).geometry()
        off = max(QgsGeometry.fromPointXY(QgsPointXY(v.x(), v.y())).distance(asked) for v in axis.vertices())
        assert off < 200, off
        # --- lo que no se puede, se explica antes de bajar nada
        n = len(web.calls)
        assert "De dónde a dónde" in failure(run, kind="carretera", start="Villa Uno")
        assert "de 10 en 10" in failure(run, kind="carretera", start="Villa Uno", end="Villa Dos", speed=85)
        assert "ET, A, B, C o D" in failure(run, kind="carretera", start="Villa Uno", end="Villa Dos", type="Z")
        assert "polígonos" in failure(run, kind="carretera", start="Villa Uno", end="Villa Dos", avoid="Estaciones")
        assert len(web.calls) == n
        assert "No encontré «Atlántida»" in failure(run, kind="carretera", start="Atlántida", end="Villa Dos")
        assert "en línea recta" in failure(run, kind="carretera", start="19.4, -99.1", end="25.7, -100.3")
        assert "en línea recta" in failure(run, kind="carretera", start="Villa Uno", end="Villa Uno")
    text = tools.registry.execute("route_standards", {"kind": "ferrocarril"})["message"]
    assert "NOM-003-ARTF-2023" in text and "1 435 mm" in text
    text = tools.registry.execute("route_standards", {"kind": "carretera", "type": "B", "speed": 90, "terrain": "plano"})["message"]
    print(text)
    assert "Grado máximo de curvatura: 4°" in text and "Manual de Proyecto Geométrico" in text


def open_docx(path):
    import zipfile
    with zipfile.ZipFile(path) as z:
        return z.read("word/document.xml").decode("utf-8")


if __name__ == "__main__":
    app = QgsApplication([], True)
    app.initQgis()
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        test(tmp)
        QgsProject.instance().clear()
    gc.collect()                    # suelta las capas antes de cerrar QGIS
    print("OK 1 BAD 0")
    app.exitQgis()
