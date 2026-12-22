"""Objetos reconocidos en QGIS con un modelo falso: polígonos, confianza, aciertos contra una referencia, revisión y vista de la capa."""
import importlib.machinery
import os
import sys
import tempfile
import types

import numpy as np
from osgeo import gdal, osr
from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsProject, QgsRasterLayer, QgsVectorLayer
from qgis.gui import QgsMapCanvas

ok = n = 0
KIND = ["edificios"]


def check(name, good, extra=""):
    global ok, n
    n, ok = n + 1, ok + bool(good)
    if not good:
        print("MAL", name, str(extra)[:900])


class Session:
    """Modelo de mentira: lo claro es objeto. La banda verde da la confianza."""

    def __init__(self, path, providers=None):
        if providers and providers[0] != "CPUExecutionProvider":
            raise RuntimeError("tarjeta gráfica sin memoria")
        self.boxes = "autos" in path

    def get_modelmeta(self):
        meta = {"resolution": "50", "model_type": '"Detector"', "class_names": '{"0": "car"}', "det_conf": "0.3"} if self.boxes else \
            {"resolution": "50", "model_type": '"Segmentor"', "class_names": '{"0": "Background", "1": "Building"}', "tiles_overlap": "25"}
        return types.SimpleNamespace(custom_metadata_map=meta)

    def get_inputs(self):
        return [types.SimpleNamespace(name="input", shape=[1, 3, 64, 64])]

    def get_outputs(self):
        return [types.SimpleNamespace(name="output", shape=[1, 200, 6] if self.boxes else [1, 2, 64, 64])]

    def run(self, _names, feed):
        x = next(iter(feed.values()))[0]
        if self.boxes:
            ys, xs = np.where(x[0] > 0.6)
            if not len(ys):
                return [np.zeros((1, 200, 6), "float32")]
            box = [(xs.min() + xs.max() + 1) / 2, (ys.min() + ys.max() + 1) / 2, xs.max() - xs.min() + 1, ys.max() - ys.min() + 1, 0.8, 1]
            return [np.array([[box] + [[0] * 6] * 199], "float32")]
        p = np.where(x[0] > 0.6, np.clip(x[1], 0.51, 0.99), 0.05)
        return [np.log(np.stack([1 - p, p]))[None].astype("float32")]          # sin normalizar, como muchos modelos


fake = types.ModuleType("onnxruntime")
fake.__spec__ = importlib.machinery.ModuleSpec("onnxruntime", None)
fake.InferenceSession = Session
fake.get_available_providers = lambda: ["DmlExecutionProvider", "CPUExecutionProvider"]
sys.modules["onnxruntime"] = fake


class Iface:
    def __init__(self):
        self.canvas = QgsMapCanvas()

    def mapCanvas(self):
        return self.canvas

    def mapCanvases(self):
        return [self.canvas]

    def activeLayer(self):
        return None

    def setActiveLayer(self, _layer):
        return True

    def mainWindow(self):
        return self.canvas


X0, Y0 = 560000, 2885000
HOUSES = [(10, 10, 30, 22, 230), (50, 12, 70, 30, 200), (90, 60, 120, 80, 240), (20, 90, 44, 110, 150), (100, 100, 102, 102, 220)]


def image(path):
    """Ortofoto de 150 × 130 píxeles de 50 cm con casas claras: (x0, y0, x1, y1, verde)."""
    a = np.full((3, 130, 150), 40, "uint8")
    for x0, y0, x1, y1, green in HOUSES:
        a[0, y0:y1, x0:x1], a[1, y0:y1, x0:x1], a[2, y0:y1, x0:x1] = 220, green, 180
    ds = gdal.GetDriverByName("GTiff").Create(path, 150, 130, 3, gdal.GDT_Byte)
    ds.SetGeoTransform((X0, 0.5, 0, Y0, 0, -0.5))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(32614)
    ds.SetProjection(srs.ExportToWkt())
    for i in range(3):
        ds.GetRasterBand(i + 1).WriteArray(a[i])
    ds = None
    layer = QgsRasterLayer(path, "ortofoto")
    QgsProject.instance().addMapLayer(layer)
    return layer


def rectangle(x0, y0, x1, y1):
    return QgsGeometry.fromWkt("POLYGON((%f %f,%f %f,%f %f,%f %f,%f %f))" % (
        X0 + x0 / 2, Y0 - y0 / 2, X0 + x1 / 2, Y0 - y0 / 2, X0 + x1 / 2, Y0 - y1 / 2, X0 + x0 / 2, Y0 - y1 / 2, X0 + x0 / 2, Y0 - y0 / 2))


def vector(name, shapes, kind="Polygon", crs="EPSG:32614"):
    layer = QgsVectorLayer("%s?crs=%s" % (kind, crs), name, "memory")
    rows = []
    for g in shapes:
        f = QgsFeature()
        f.setGeometry(g)
        rows.append(f)
    layer.dataProvider().addFeatures(rows)
    layer.updateExtents()
    QgsProject.instance().addMapLayer(layer)
    return layer


def main(folder):
    from owen.core import i18n, objects as O, settings
    from owen.tools.object_tools import ZONE
    from owen.tools.qgis_tools import QgisTools
    from owen.tools.registry import ToolError
    i18n._STATE["lang"] = "es"
    settings.data_dir = lambda: folder
    settings.download_dir = lambda: folder
    os.makedirs(os.path.join(folder, "modelos_ia"))
    for key in ("edificios", "autos"):
        with open(os.path.join(folder, "modelos_ia", key + ".onnx"), "wb") as fh:
            fh.write(b"0" * 20000)
    project = QgsProject.instance()
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32614"))
    iface = Iface()
    iface.canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:32614"))
    tools = QgisTools(iface)
    run = tools.registry.execute
    img = image(os.path.join(folder, "orto.tif"))

    def fails(tool, **args):
        try:
            run(tool, args)
        except ToolError as exc:
            return str(exc)
        return ""

    check("sin objetos lo dice", "No hay una capa de objetos" in fails("review_objects"))
    r = run("run_ai_model", {"image": img.id(), "model": "edificios"})
    lyr = project.mapLayersByName(r["layers"][0])[0]
    rows = list(lyr.getFeatures())
    check("un polígono por casa y sin la mota", r["count"] == 4 and len(rows) == 4, r)
    check("usa el procesador si falla la tarjeta", r["count"] == 4)
    check("campos", [f.name() for f in lyr.fields()][-4:] == ["clase", "confianza", "area_m2", "revision"], lyr.fields().names())
    areas = sorted(f["area_m2"] for f in rows)
    real = sorted((x1 - x0) * (y1 - y0) / 4 for x0, y0, x1, y1, _g in HOUSES[:4])
    check("superficie correcta", all(abs(a - b) / b < 0.06 for a, b in zip(areas, real)), (areas, real))
    check("esquinas rectas", all(f.geometry().constGet().nCoordinates() <= 6 for f in rows), [f.geometry().asWkt(0) for f in rows])
    conf = sorted(f["confianza"] for f in rows)
    check("confianza por objeto", abs(conf[0] - 150 / 255) < 0.03 and abs(conf[-1] - 240 / 255) < 0.03, conf)
    check("guardado y por revisar", os.path.dirname(lyr.source().split("|")[0]) == os.path.join(folder, "Objetos") and {f["revision"] for f in rows} == {O.PENDING})
    check("recuerda la zona", lyr.customProperty(ZONE).startswith("Polygon"), lyr.customProperty(ZONE))
    check("más confianza, menos objetos", run("run_ai_model", {"image": img.id(), "model": "edificios", "confidence": 0.75, "output_name": "Seguros"})["count"] == 3)
    check("superficie mínima", run("run_ai_model", {"image": img.id(), "model": "edificios", "min_area": 100, "output_name": "Grandes"})["count"] == 2)
    zone = vector("mitad", [rectangle(0, 0, 80, 40)])
    check("sólo la zona", run("run_ai_model", {"image": img.id(), "model": "edificios", "area": zone.id(), "output_name": "En zona"})["count"] == 2)
    raster = run("run_ai_model", {"image": img.id(), "model": "edificios", "output": "raster", "output_name": "Clases"})
    check("mapa de clases si se pide", isinstance(project.mapLayersByName("Clases")[0], QgsRasterLayer), raster)
    cars = run("run_ai_model", {"image": img.id(), "model": "autos", "area": zone.id()})
    boxes = project.mapLayersByName(cars["layers"][0])[0]
    check("detección con revisión", cars["count"] >= 1 and boxes.fields().indexOf("revision") >= 0, cars)
    check("no se vectoriza dos veces", "ya son polígonos" in run("vectorize_image", {"image": lyr.id()})["message"])
    check("confianza imposible", "entre 0 y 1" in fails("run_ai_model", image=img.id(), model="edificios", confidence=3))

    # aciertos: 3 bien, 1 falso (nadie lo dibujó), 1 omitido, y uno fuera de la imagen que no cuenta
    shapes = [rectangle(*h[:4]) for h in HOUSES[:3]] + [rectangle(130, 10, 145, 30), rectangle(900, 900, 950, 950)]
    ref = vector("Edificios verificados", shapes)
    e = run("evaluate_objects", {"detected": lyr.id(), "reference": ref.id()})
    check("cuenta bien", (e["found"], e["false"], e["missed"]) == (3, 1, 1), e)
    check("precisión y F1", e["precision"] == 0.75 and e["recall"] == 0.75 and e["f1"] == 0.75)
    check("aconseja la confianza", "Con confianza mínima de" in e["message"] and "precisión 100 %" in e["message"], e["message"])
    check("avisa si son pocos", "pocos objetos" in e["message"])
    made = project.mapLayersByName(e["layers"][0])[0]
    check("capa con cada caso", sorted(f["resultado"] for f in made.getFeatures()) == ["Acierto"] * 3 + ["Falso", "Omitido"])
    dots = vector("Puntos", [rectangle(*h[:4]).centroid() for h in HOUSES[:2]], "Point")
    e = run("evaluate_objects", {"detected": lyr.id(), "reference": dots.id()})
    check("con puntos", (e["found"], e["false"], e["missed"]) == (2, 2, 0) and "superficie" not in e["message"], e)
    from qgis.core import QgsCoordinateTransform
    move = QgsCoordinateTransform(ref.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), project)
    degrees = []
    for g in shapes:
        g = QgsGeometry(g)
        g.transform(move)
        degrees.append(g)
    e = run("evaluate_objects", {"detected": lyr.id(), "reference": vector("En grados", degrees, crs="EPSG:4326").id()})
    check("referencia en grados", (e["found"], e["false"], e["missed"]) == (3, 1, 1), e)
    check("referencia en otro lado", "no tiene objetos en la zona" in fails("evaluate_objects", detected=lyr.id(), reference=vector(
        "Lejos", [rectangle(900, 900, 950, 950)]).id()))
    check("la misma capa no vale", "otra capa" in fails("evaluate_objects", detected=lyr.id(), reference=lyr.id()))

    # revisión uno por uno
    r = run("review_objects", {"layer": lyr.id()})
    first = O.REVIEW["fid"]
    check("empieza y acerca el mapa", "Objeto 1 de 4" in r["message"] and iface.canvas.extent().intersects(lyr.getFeature(first).geometry().boundingBox())
          and iface.canvas.extent().width() < 60 and lyr.selectedFeatureIds() == [first], (r, iface.canvas.extent().toString()))
    r = run("review_objects", {"mark": "correcto"})
    check("guarda y avanza", lyr.getFeature(first)["revision"] == O.GOOD and O.REVIEW["fid"] != first and "Objeto 2 de 4" in r["message"], r)
    second = O.REVIEW["fid"]
    run("review_objects", {"mark": "siguiente"})
    check("saltar no califica", lyr.getFeature(second)["revision"] == O.PENDING and O.REVIEW["fid"] not in (first, second))
    third = O.REVIEW["fid"]
    run("review_objects", {"mark": "está mal"})
    check("incorrecto", lyr.getFeature(third)["revision"] == O.BAD)
    run("undo_last_change", {})
    check("se puede deshacer", lyr.getFeature(third)["revision"] == O.PENDING, lyr.getFeature(third)["revision"])
    O.REVIEW.update(layer=lyr.id(), fid=third)
    run("review_objects", {"mark": "incorrecto"})
    done = run("finish_object_review", {})
    out = project.mapLayersByName(done["layers"][0])[0]
    check("quita los incorrectos", out.featureCount() == 3 and lyr.featureCount() == 4 and done["precision"] == 0.5, done)
    check("da el margen", "entre 9 % y 91 %" in done["message"] and "según los 2 que revisaste" in done["message"], done["message"])
    check("cierra la revisión", O.REVIEW["fid"] is None and "No hay un objeto en revisión" in fails("review_objects", mark="correcto"))
    run("review_objects", {"layer": out.id()})
    for _ in range(2):
        r = run("review_objects", {"mark": "correcto"})
    check("llega al final", "Ya revisaste los 3 objetos" in r["message"] and O.REVIEW["fid"] is None, r)
    check("contexto para las frases", "confianza:" in tools.project_context() and "revision:" in tools.project_context())
    from owen.providers.rules import parse_intent
    found = parse_intent("revisa los objetos detectados", tools.project_context())
    check("la frase llega a la herramienta", found and found[0] == "plan" and found[1]["steps"][0]["tool"] == "review_objects", found)


if __name__ == "__main__":
    app = QgsApplication([], True)
    app.initQgis()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        main(tmp)
        QgsProject.instance().clear()
    print("RESULTADO %d / %d" % (ok, n))
    sys.stdout.flush()
    os._exit(ok != n)
