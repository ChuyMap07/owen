"""Zonas de alteración (2.81.3) en QGIS: del rayado al GeoPackage con su rótulo, su simbología y load_sgm_layers, con una carta falsa."""
import os
import shutil
import sys
import traceback
from types import SimpleNamespace

sys.path.insert(0, os.environ.get("OWEN_PLUGINS", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))))
from osgeo import gdal, ogr, osr
from qgis.core import QgsApplication, QgsProject, QgsVectorLayer
from qgis.gui import QgsMapCanvas

app = QgsApplication([], True)
app.initQgis()
gdal.UseExceptions()
from owen.core import alteration, geo_style, i18n, settings
i18n._STATE["lang"] = "es"
ROOT = "/tmp/owen_alteracion"
shutil.rmtree(ROOT, ignore_errors=True)
os.makedirs(ROOT)
settings.data_dir = lambda: ROOT + "/datos"
import owen.tools.source_tools as source_tools
source_tools.ask_download_dir = lambda *a, **k: ROOT
from owen.tools.qgis_tools import QgisTools

P = QgsProject.instance()
canvas = QgsMapCanvas()
reg = QgisTools(SimpleNamespace(mapCanvas=lambda: canvas, activeLayer=lambda: None, setActiveLayer=lambda layer: True, mainWindow=lambda: None)).registry
good = bad = 0


def check(name, ok, extra=""):
    global good, bad
    good, bad = good + bool(ok), bad + (not ok)
    print("OK " if ok else "MAL", name, "" if ok else str(extra)[:600], flush=True)


def hatch(x0, y0, side, gap=5):
    """Un rombo rayado a 45°, como en las cartas: rayas sueltas, negras y delgadas."""
    out, i = [], 0.0
    while i < side:
        a, b = SimpleNamespace(x=x0 + i, y=y0), SimpleNamespace(x=x0 + i + side * 0.7, y=y0 + side * 0.7)
        out.append({"type": "s", "color": (0, 0, 0), "width": 0.2, "items": [("l", a, b)]})
        i += gap
    return out


def chart(code, found):
    folder = os.path.join(ROOT, "SGM_Cartas", code)
    os.makedirs(folder)
    with open(os.path.join(folder, "1_%s_GM.pdf" % code), "wb") as fh:
        fh.write(b"%PDF-1.4")
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(6369)
    path = os.path.join(folder, "contactos.gpkg")
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(path)
    lyr = ds.CreateLayer("unidades", sr, ogr.wkbPolygon)
    lyr.CreateField(ogr.FieldDefn("clave", ogr.OFTString))
    f = ogr.Feature(lyr.GetLayerDefn())
    f.SetField("clave", "KaCz")
    f.SetGeometry(ogr.CreateGeometryFromWkt("POLYGON((400000 2700000,420000 2700000,420000 2720000,400000 2700000))"))
    lyr.CreateFeature(f)
    if found is not None:
        alteration.write(ds, sr, found)
    ds = None
    return path


try:
    T = [17.64, 0, 400000, 0, -17.64, 2720000]                                    # 1:50 000
    geo = {"T": T, "frame": (0, 0, 1000, 1000)}
    marks = hatch(100, 100, 120) + hatch(600, 600, 120) + hatch(300, 700, 20)     # la última mide menos de 0.3 km²
    words = [(190, 135, 210, 145, "ARGI-OXID"), (500, 20, 520, 30, "SILI"), (640, 640, 670, 650, "CARBONERAS")]
    found = alteration.extract(marks, geo, words)
    check("dos zonas; la chica no", len(found) == 2, [g.GetArea() for g, _c in found])
    area = 120 * 120 * 0.7 * 17.64 ** 2 / 1e6
    check("área parecida a la del rayado", all(0.75 * area < g.GetArea() / 1e6 < 1.35 * area for g, _c in found), (area, [g.GetArea() / 1e6 for g, _c in found]))
    codes = sorted((c for _g, c in found), key=len)
    check("sólo el rótulo que está cerca", codes == [[], ["ARGI", "OXID"]], codes)
    clip = ogr.CreateGeometryFromWkt("POLYGON((400000 2715000,410000 2715000,410000 2720000,400000 2720000,400000 2715000))")
    check("se recorta al marco", len(alteration.extract(marks, dict(geo, clip=clip), words)) == 1)
    check("carta sin rayado", alteration.extract([], geo, words) == [])
    check("se puede detener", alteration.extract(marks, geo, words, lambda: True) is None)

    path = chart("G14-C67", found)
    chart("G14-A61", [])
    chart("F14-C39", None)
    r = reg.execute("load_sgm_layers", {"what": "alteración", "codes": ["G14-C67"]})
    lyr = P.mapLayersByName("Zonas de alteración G14-C67")
    check("se carga sola", len(lyr) == 1 and len(P.mapLayers()) == 1 and lyr[0].featureCount() == 2, r)
    rows = {f["rotulo"]: f for f in lyr[0].getFeatures()}
    check("campos", rows["ARGI-OXID"]["tipo"] == "argilización, oxidación" and rows[""]["tipo"] == alteration.NO_LABEL and rows[""]["area_km2"] > 1, [f.attributes() for f in rows.values()])
    cats = [c.label() for c in lyr[0].renderer().categories()]
    check("una categoría por tipo", cats == ["Argilización, oxidación", "Sin rótulo (revisar)"], cats)
    geo_style.save_default(lyr[0], "alteracion")
    again = QgsVectorLayer(path + "|layername=alteracion", "x", "ogr")
    check("el estilo queda en el archivo", len(again.renderer().categories()) == 2)
    for code, words_ in (("G14-A61", "no trae zonas de alteración"), ("F14-C39", "vuelve a descargar")):
        try:
            r = reg.execute("load_sgm_layers", {"what": "alteración", "codes": [code]})
            text = str(r)
        except Exception as exc:  # noqa: BLE001
            text = str(exc)
        check("%s: %s" % (code, words_), words_ in text, text)
    r = reg.execute("load_sgm_layers", {"what": "contactos, estructuras, datos estructurales, alteración, fondo", "codes": ["G14-C67"]})
    check("con todas las capas no la repite", len(P.mapLayersByName("Zonas de alteración G14-C67")) == 1 and P.mapLayersByName("Contactos G14-C67"), r)
except Exception:  # noqa: BLE001
    traceback.print_exc()
    bad += 1
print("RESULTADO %d / %d" % (good, good + bad), flush=True)
os._exit(1 if bad else 0)
