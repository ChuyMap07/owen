"""Los ejemplos de varios pasos con que se entrena Owen se pueden hacer de verdad: cada plan se revisa como en el chat y se ejecuta en QGIS."""
import json
import os
import random
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "training")]
import numpy as np  # noqa: E402
from osgeo import gdal, osr  # noqa: E402
from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsProject, QgsRasterLayer, QgsVectorLayer  # noqa: E402

app = QgsApplication([], False)
app.initQgis()
from qgis.gui import QgsMapCanvas  # noqa: E402
from processing.core.Processing import Processing  # noqa: E402
Processing.initialize()
from owen.core import guards, settings, toolset  # noqa: E402
from owen.core.schema import Step  # noqa: E402
from owen.tools import procedure_tools  # noqa: E402
from owen.tools.qgis_tools import QgisTools  # noqa: E402
import familias_cadenas as F  # noqa: E402

P = QgsProject.instance()
CRS = QgsCoordinateReferenceSystem("EPSG:32614")
FOLDER = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["USERPROFILE"] = FOLDER      # lo que se exporta no se queda en la carpeta de la persona
settings.set_download_dir(FOLDER)
canvas = QgsMapCanvas()
X, Y = 500000, 2600000
LINE = re.compile(r"^- (.+?) \[id=([^\]]+)\] (raster|vector/(\w+)).*?(?:campos: (.*)|(\d+) bandas?)$", re.M)


class Iface:
    def mapCanvas(self):
        return canvas

    def __getattr__(self, _name):
        return lambda *a, **k: None


def square(x, y, side):
    return "POLYGON((%d %d,%d %d,%d %d,%d %d,%d %d))" % (X + x, Y + y, X + x + side, Y + y, X + x + side, Y + y + side, X + x, Y + y + side, X + x, Y + y)


def raster(name, bands):
    path = os.path.join(FOLDER, "r%d_%d.tif" % (abs(hash(name)) % 99999, bands))
    if not os.path.exists(path):
        ds = gdal.GetDriverByName("GTiff").Create(path, 200, 200, bands, gdal.GDT_Float32)
        ds.SetGeoTransform((X, 20, 0, Y + 4000, 0, -20))
        ref = osr.SpatialReference()
        ref.ImportFromEPSG(32614)
        ds.SetProjection(ref.ExportToWkt())
        yy, xx = np.mgrid[0:200, 0:200]
        for k in range(bands):
            ds.GetRasterBand(k + 1).WriteArray(500 + 300 * np.sin(xx / 30.) * np.cos(yy / 25.) + xx * 2 if bands == 1 else .1 + .3 * ((xx * (k + 1) + yy) % 97) / 97)
        ds = None
    return QgsRasterLayer(path, name)


def vector(name, geom, fields, values):
    kinds = {"String": "string", "Real": "double", "Integer": "integer", "Integer64": "integer"}
    fields = [f.strip().split(":") for f in fields.split(",")]
    layer = QgsVectorLayer("%s?crs=EPSG:32614&%s" % (geom, "&".join("field=%s:%s" % (f, kinds[k]) for f, k in fields)), name, "memory")
    if geom == "Polygon":
        shapes = [square(700, 700, 2300)]
    elif "Polygon" in geom:
        shapes = [square(i * 1000, j * 1000, 1000) for i in range(4) for j in range(4)]
    elif "Line" in geom:
        shapes = ["LINESTRING(%d %d,%d %d)" % (X, Y + 500 + 900 * i, X + 4000, Y + 900 + 800 * i) for i in range(4)]
    else:
        shapes = ["POINT(%d %d)" % (X + 137 * i % 4000, Y + 311 * i % 4000) for i in range(60)]
    for n, w in enumerate(shapes):
        f = QgsFeature(layer.fields())
        g = QgsGeometry.fromWkt(w)
        if geom.startswith("Multi"):
            g.convertToMultiType()
        f.setGeometry(g)
        f.setAttributes([values[n % len(values)] if k == "String" else 10 + n * 37 for _f, k in fields])
        layer.dataProvider().addFeature(f)
    layer.updateExtents()
    return layer


def run(case):
    """Lo que hace el chat con un plan del modelo: revisar, separar las generales y cambiar cada `{paso-N.k}` por lo que salió."""
    P.clear()
    P.setCrs(CRS)
    canvas.setDestinationCrs(CRS)
    tools = QgisTools(Iface())
    plan = json.dumps(case.steps, ensure_ascii=False)
    # el valor que se filtra en el ejemplo existe en los datos
    values = re.findall(r"= '([^']+)'", " ".join(str(s["args"].get("expression", "")) for s in case.steps)) + ["uno", "dos"]
    for name, lid, kind, geom, fields, bands in LINE.findall(case.context):
        layer = P.addMapLayer(raster(name, int(bands or 1)) if kind == "raster" else vector(name, geom, fields, values))
        plan = plan.replace('"%s"' % lid, '"%s"' % layer.id())
    canvas.setExtent(P.mapLayers()[next(iter(P.mapLayers()))].extent())
    steps = [Step(t, a) for s in json.loads(plan) for t, a in toolset.expand(s["tool"], s["args"], tools.registry)]
    assert len(steps) == len(case.steps), "una general se abrió en varios pasos: las distancias ya no valen"
    context = "\n".join("- %s [id=%s] %s" % (x.name(), x.id(), "raster" if x.type() == 1 else "vector/Polygon") for x in P.mapLayers().values())
    problem = guards.check_steps(case.request, steps, context)
    assert not problem, problem
    for i, now in enumerate(steps):
        assert "{paso-" not in json.dumps(now.args), "quedó sin resolver: %s" % now.args
        known, used = procedure_tools.snapshot(tools, now.args)
        result = tools.registry.execute(now.tool, now.args)
        made, extra = procedure_tools.finish(tools, known, now.tool, now.args, used, result)
        assert result.get("ok", True) is not False, result
        procedure_tools.advance(steps, i, made, extra)


bad = done = 0
seen = {}
rounds = int(os.environ.get("OWEN_VUELTAS", "2"))
cases = [c for s in (0, 1, 2) for i in range(rounds) for c in F.examples(s, i, random.Random(100 * s + i))] + F.reserved()
for c in cases:
    if not c.steps:
        continue
    done += 1
    try:
        run(c)
        seen[c.topic] = seen.get(c.topic, 0) + 1
    except Exception as e:
        bad += 1
        print("MAL", c.topic, "|", c.request, "|", [s["tool"] for s in c.steps], "|", type(e).__name__, str(e)[:300])
missing = set(F.TOPICS) - set(seen) - {"falta"}
if missing:
    bad += 1
    print("MAL sin probar:", sorted(missing))
print("%s %d planes de varios pasos, %d con problemas" % ("MAL" if bad else "OK", done, bad))
sys.stdout.flush()
os._exit(bool(bad))
