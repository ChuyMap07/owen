"""Estudio de ubicación completo con INEGI y OpenStreetMap simulados: datos, cuentas, recuperación, capas propias y deshacer."""
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile
from unittest.mock import patch
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature, QgsGeometry, QgsPointXY,
                       QgsProject, QgsVectorLayer)
from osgeo import ogr, osr
from owen.core import censo, i18n, marco, settings, site_study as S
from owen.tools import geocode_tools, site_study_tools as T
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

X0, Y0, SIDE, N = 2800000, 1500000, 1000, 6         # cuadrícula de AGEB de 1 km en la proyección de INEGI


def square(x, y, s=SIDE):
    return "POLYGON((%d %d,%d %d,%d %d,%d %d,%d %d))" % (x, y, x + s, y, x + s, y + s, x, y + s, x, y)


def inegi(root):
    folder = Path(root) / marco.FOLDER / "MG_2025" / marco.state("28")["slug"]
    folder.mkdir(parents=True)
    (folder / marco.README).write_text("Marco Geoestadístico — Tamaulipas\nProducto: Marco Geoestadístico 2025\nEntidad: 28\nUPC: 1\n", encoding="utf-8")
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(6372)
    ds = ogr.GetDriverByName("ESRI Shapefile").CreateDataSource(str(folder / "28a.shp"))
    lyr = ds.CreateLayer("28a", srs, ogr.wkbPolygon)
    lyr.CreateField(ogr.FieldDefn("CVEGEO", ogr.OFTString))
    rows = ["\ufeffENTIDAD,NOM_ENT,MUN,NOM_MUN,LOC,NOM_LOC,AGEB,MZA,POBTOT,P_6A11"]
    for i in range(N * N):
        x, y = i % N, i // N
        ageb = "%03d%d" % (i + 1, i % 10)
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetField("CVEGEO", "280320001" + ageb)
        f.SetGeometry(ogr.CreateGeometryFromWkt(square(X0 + x * SIDE, Y0 + y * SIDE)))
        lyr.CreateFeature(f)
        # el oriente está más poblado; una AGEB confidencial y una sin nadie
        people = "*" if i == 0 else "0" if i == 1 else str(500 + 400 * x)
        rows.append("28,Tamaulipas,032,Reynosa,0001,Reynosa,%s,000,%s,%s" % (ageb, people, 50 + 10 * x))
    f = ogr.Feature(lyr.GetLayerDefn())
    f.SetField("CVEGEO", "2802200010011")
    f.SetGeometry(ogr.CreateGeometryFromWkt(square(X0 + 60000, Y0)))
    lyr.CreateFeature(f)
    rows.append("28,Tamaulipas,022,Matamoros,0001,Matamoros,0011,000,9000,900")
    ds = None
    path = censo.zip_path(root, censo.CENSUSES[0], "ageb", "28")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("ageb/conjunto_de_datos/conjunto_de_datos_ageb_28.csv", "\n".join(rows).encode())


def lonlat(x, y):
    t = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:6372"), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
    p = t.transform(QgsPointXY(x, y))
    return p.x(), p.y()


class Overpass:
    """Contesta como el servidor: clínicas al poniente y una avenida norte-sur."""
    def __init__(self):
        self.calls, self.fail, self.empty, self.down = [], set(), False, ""

    def __call__(self, url, data=None, timeout=0):
        kind = "vias" if "highway" in data else "servicios"
        self.calls.append(kind)
        if kind in self.fail or self.down and self.down in url:
            raise OSError("504 Gateway Timeout")
        if kind == "servicios":
            if self.empty:
                return json.dumps({"elements": []})
            a, b = lonlat(X0 + 500, Y0 + 500), lonlat(X0 + 500, Y0 + 5500)
            return json.dumps({"elements": [
                {"type": "node", "id": 1, "lon": a[0], "lat": a[1], "tags": {"name": "Clínica Uno"}},
                {"type": "way", "id": 2, "center": {"lon": a[0] + 0.0001, "lat": a[1]}, "tags": {"name": "Clinica uno"}},
                {"type": "node", "id": 3, "lon": b[0], "lat": b[1], "tags": {}}]})
        line = [lonlat(X0 + 3000, Y0 - 1000 + k * 2000) for k in range(5)]
        return json.dumps({"elements": [{"type": "way", "id": 9, "geometry": [{"lon": x, "lat": y} for x, y in line],
                                         "tags": {"highway": "primary"}}]})


def names(params_topic, params, get):
    yield "28032", {"NOM_MUN": "Reynosa"}, None
    yield "28022", {"NOM_MUN": "Matamoros"}, None
    yield "10024", {"NOM_MUN": "San Juan de Guadalupe"}, None


def memory(kind, crs, fields, rows, name):
    lyr = QgsVectorLayer("%s?crs=%s%s" % (kind, crs, "".join("&field=" + f for f in fields)), name, "memory")
    feats = []
    for wkt, values in rows:
        f = QgsFeature(lyr.fields())
        f.setGeometry(QgsGeometry.fromWkt(wkt))
        f.setAttributes(values)
        feats.append(f)
    assert lyr.dataProvider().addFeatures(feats)[0]
    lyr.updateExtents()
    QgsProject.instance().addMapLayer(lyr)
    return lyr


def failure(registry, args):
    try:
        registry.execute("site_study", args)
    except ToolError as exc:
        return str(exc)
    raise AssertionError("debía avisar: %s" % args)


def test(root):
    i18n._STATE["lang"] = "es"
    settings.set_download_dir(root)
    inegi(root)
    project, tools, web = QgsProject.instance(), QgisTools(None), Overpass()
    run = lambda **args: tools.registry.execute("site_study", args)     # noqa: E731
    with patch.object(geocode_tools, "_get", web), patch("owen.core.riesgos_mx.query", names), patch.object(T.time, "sleep", lambda s: None):
        out = run(service="clínica", place="Reynosa")
        print(out["message"])
        assert web.calls == ["servicios", "vias"] and len(project.mapLayers()) == 4
        layers = {l.name(): l for l in project.mapLayers().values()}
        zones = next(l for n, l in layers.items() if n.startswith("Prioridad"))
        best = next(l for n, l in layers.items() if n.startswith("Zonas recomendadas"))
        assert zones.crs().authid() == "EPSG:32614" and zones.featureCount() == N * N - 2, zones.featureCount()
        assert next(l for n, l in layers.items() if n.startswith("Ya existen")).featureCount() == 2     # la repetida no cuenta
        rows = list(zones.getFeatures())
        # la cuenta de población: en el interior, el círculo de 1 km reparte bien los polígonos vecinos
        top = min(rows, key=lambda f: f["orden"])
        assert sum(f["orden"] == 1 for f in rows) == 1 and 0 <= min(f["puntos"] for f in rows) <= max(f["puntos"] for f in rows) <= 100
        inner = next(f for f in rows if f["id_origen"] and abs(f["poblacion"] - math.pi * 1300) < 60)
        assert inner is not None
        # las recomendadas no se estorban: 2 km o más entre sí, numeradas
        pts = {f["lugar"]: f.geometry().asPoint() for f in best.getFeatures()}
        assert sorted(pts) == list(range(1, len(pts) + 1)) and len(pts) >= 3
        assert all(pts[a].distance(pts[b]) >= 1999 for a in pts for b in pts if a < b)
        assert top.geometry().contains(QgsGeometry.fromPointXY(pts[1]))
        readme = (Path(out["folder"]) / "LEEME_Owen.txt").read_text(encoding="utf-8")
        assert "36 AGEB urbanas de Reynosa" in readme and "ODbL" in readme and "1 polígonos sin dato" in readme, readme
        assert "Pesos: población 40 %, lejanía del servicio 35 %" in out["message"] and "línea recta" in out["message"]
        # deshacer retira las cuatro capas de una vez
        tools.registry.execute("undo_last_change", {})
        assert not project.mapLayers()
        # repetir usa lo guardado y no pisa el estudio anterior
        again = run(service="clinica", place="Reynosa", state="Tamaulipas", weights=[60, 30, 10], count=2)
        assert web.calls == ["servicios", "vias"] and again["folder"] != out["folder"] and again["count"] == 2
        assert S.LAST["weights"] == [60, 30, 10] and S.LAST["place"] == "Reynosa"
        project.removeAllMapLayers()
        # punto de recuperación: si caen los servicios se avisa y nada queda a medias; al volver, sigue
        web.calls.clear()
        web.fail = {"servicios"}
        text = failure(tools.registry, dict(service="farmacia", place="Reynosa"))
        assert web.calls == ["servicios"] * S.TRIES and "reintenta" in text and not project.mapLayers(), text
        web.fail = set()
        web.calls.clear()
        run(service="farmacia", place="Reynosa")
        assert web.calls == ["servicios"], web.calls            # las vías ya estaban
        project.removeAllMapLayers()
        # si el servidor principal está caído, contesta el segundo
        web.down = "overpass-api.de"
        web.calls.clear()
        run(service="mercado", place="Reynosa")
        assert web.calls == ["servicios"] * 2, web.calls
        web.down = ""
        project.removeAllMapLayers()
        # sin vías se entrega y se dice; sin servicios registrados, la lejanía no cuenta
        for old in (Path(root) / S.FOLDER / "fuentes").glob("vias*"):
            old.unlink()
        web.fail, web.empty = {"vias"}, True
        partial = run(service="biblioteca", place="Reynosa")
        assert "no contó esta vez" in partial["message"] and "No significa que no existan" in partial["message"], partial["message"]
        assert "el servicio más cercano" not in partial["message"]
        project.removeAllMapLayers()
        web.fail, web.empty = set(), False
        # evitar zonas: el mejor lugar de antes ya no sale
        p = pts[1]
        avoid = memory("Polygon", "EPSG:32614", ["n:integer"], [(square(p.x() - 700, p.y() - 700, 1400), [1])], "Inundable")
        safe = run(service="clinica", place="Reynosa", exclude="Inundable")
        found = project.mapLayer(safe["layer_id"])
        area = next(avoid.getFeatures()).geometry()
        assert found.featureCount() and not any(area.intersects(f.geometry()) for f in found.getFeatures())
        project.removeAllMapLayers()
        # otro grupo de edad
        primary = run(service="primaria", place="28032")
        assert "niños de 6 a 11 años" in primary["message"]
        project.removeAllMapLayers()
        # errores claros antes de bajar nada
        web.calls.clear()
        assert "municipio" in failure(tools.registry, dict(service="clinica"))
        assert "No sé qué servicio" in failure(tools.registry, dict(service="aeropuerto", place="Reynosa"))
        assert "No encontré" in failure(tools.registry, dict(service="clinica", place="Reinosa del Mar"))
        assert "Inexistente" in failure(tools.registry, dict(service="clinica", place="Reynosa", exclude="Inexistente"))
        assert "al menos dos" in failure(tools.registry, dict(service="clinica", place="Matamoros"))
        assert not web.calls and not project.mapLayers()
    # otro país y sin Internet: barrios de Buenos Aires en grados, todo con capas propias
    d = 0.01
    barrios = memory("Polygon", "EPSG:4326", ["nombre:string", "pob:integer"],
                     [("POLYGON((%f %f,%f %f,%f %f,%f %f,%f %f))" % (x, y, x + d, y, x + d, y + d, x, y + d, x, y), ["b", 1000 + 300 * i])
                      for i in range(12) for x, y in [(-58.45 + d * (i % 4), -34.62 + d * (i // 4))]], "Barrios")
    memory("Point", "EPSG:4326", [], [("Point(-58.449 -34.619)", [])], "Salas")
    memory("LineString", "EPSG:4326", [], [("LineString(-58.45 -34.60, -58.41 -34.60)", [])], "Avenidas")
    lots = memory("Point", "EPSG:3857", ["n:integer"], [], "Lotes")
    t = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), lots.crs(), project)
    for i, (x, y) in enumerate(((-58.445, -34.615), (-58.415, -34.595), (-58.43, -34.61))):
        f = QgsFeature(lots.fields())
        f.setAttributes([i])
        f.setGeometry(QgsGeometry.fromPointXY(t.transform(QgsPointXY(x, y))))
        lots.dataProvider().addFeature(f)
    own = dict(service="hospital", population="Barrios", services="Salas", roads="Avenidas")
    assert "campo" in failure(tools.registry, own)
    with patch.object(geocode_tools, "_get", side_effect=AssertionError("no debe usar Internet")):
        res = run(**own, field="pob", sites="Lotes", radius_m=800)
    found = project.mapLayer(res["layer_id"])
    assert found.crs().authid() == "EPSG:32721" and found.featureCount() >= 2
    assert next(f for f in found.getFeatures() if f["lugar"] == 1)["id_origen"] == sorted(f.id() for f in lots.getFeatures())[1]
    assert barrios.featureCount() == 12 and len(project.mapLayers()) == 6
    return found


if __name__ == "__main__":
    app = QgsApplication([], True)
    app.initQgis()
    with TemporaryDirectory() as tmp:
        test(tmp)
        QgsProject.instance().clear()
    print("OK 1 BAD 0")
    QgsProject.instance().clear()
    app.exitQgis()
