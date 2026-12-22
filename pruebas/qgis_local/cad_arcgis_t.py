# Planos CAD y archivos de ArcGIS Pro (2.57.0) en QGIS de verdad, con archivos creados aquí mismo.
import json
import os
import re
import sys
import tempfile
import zipfile

sys.path.insert(0, os.environ.get("OWEN_PLUGINS", os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
from osgeo import gdal, ogr, osr
from qgis.core import (QgsApplication, QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry,
                       QgsGraduatedSymbolRenderer, QgsProject, QgsRasterLayer, QgsVectorLayer)

app = QgsApplication([], True)
app.initQgis()
from processing.core.Processing import Processing
Processing.initialize()
from qgis.gui import QgsMapCanvas

canvas = QgsMapCanvas()


class Iface:
    def mapCanvas(self):
        return canvas

    def mapCanvases(self):
        return [canvas]

    def activeLayer(self):
        return None

    def setActiveLayer(self, _l):
        return True

    def mainWindow(self):
        return canvas


from owen.core import cad, settings
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

gdal.UseExceptions() if "--exc" in sys.argv else None
tools = QgisTools(Iface())
said = []                     # todo lo que contesta Owen, para revisar su traducción al final


def run(tool, args):
    out = tools.registry.execute(tool, args)
    said.append(out["message"])
    return out


P = QgsProject.instance()
tmp = tempfile.mkdtemp()
down = os.path.join(tmp, "descargas")
os.makedirs(down)
settings.download_dir = lambda: down
settings.data_dir = lambda: os.path.join(tmp, "perfil")
total = good = 0


def check(name, got, want=True):
    global total, good
    total += 1
    if got == want:
        good += 1
    else:
        print("MAL", name, "->", repr(got)[:400], "esperado", repr(want)[:200])


def fails(name, words, tool, **args):
    try:
        out = run(tool, args)
    except ToolError as exc:
        check(name, words.lower() in str(exc).lower() or str(exc))
        return
    check(name, out, "un error")


def named(name):
    found = P.mapLayersByName(name)
    return found[0] if found else None


def reset():
    P.clear()


# ================================================================== CAD
HEAD = """0
SECTION
2
HEADER
9
$ACADVER
1
%s
9
$DWGCODEPAGE
3
ANSI_1252
9
$INSUNITS
70
%d
0
ENDSEC
0
SECTION
2
TABLES
0
TABLE
2
LAYER
70
4
%s0
ENDTAB
0
ENDSEC
0
SECTION
2
BLOCKS
0
BLOCK
8
0
2
ARBOL
70
2
10
0.0
20
0.0
0
CIRCLE
100
AcDbEntity
8
0
100
AcDbCircle
10
0.0
20
0.0
40
1.0
0
ENDBLK
8
0
0
ENDSEC
0
SECTION
2
ENTITIES
%s0
ENDSEC
0
EOF
"""


def layer_row(name, color):
    return "0\nLAYER\n2\n%s\n70\n0\n62\n%d\n6\nCONTINUOUS\n" % (name, color)


def pline(layer, pts, closed):
    return "0\nLWPOLYLINE\n100\nAcDbEntity\n8\n%s\n100\nAcDbPolyline\n90\n%d\n70\n%d\n" % (layer, len(pts), closed) + "".join(
        "10\n%r\n20\n%r\n" % p for p in pts)


def text(layer, x, y, value, angle=0.0, paper=False):
    return "0\nTEXT\n100\nAcDbEntity\n%s8\n%s\n100\nAcDbText\n10\n%r\n20\n%r\n40\n2.5\n1\n%s\n50\n%r\n" % (
        "67\n1\n" if paper else "", layer, x, y, value, angle)


def line3d(layer, pts):
    return "".join("0\nLINE\n8\n%s\n10\n%r\n20\n%r\n30\n%r\n11\n%r\n21\n%r\n31\n%r\n" % ((layer,) + a + b) for a, b in zip(pts, pts[1:]))


def insert(x, y, species):
    return ("0\nINSERT\n8\nARBOLES\n66\n1\n2\nARBOL\n10\n%r\n20\n%r\n0\nATTRIB\n8\nARBOLES\n10\n%r\n20\n%r\n40\n1.0\n1\n%s\n2\nESPECIE\n70\n0\n"
            "0\nSEQEND\n8\nARBOLES\n" % (x, y, x, y, species))


def plan(path, version="AC1027", units=6, origin=(485000.0, 2160000.0), k=1.0, encoding="utf-8"):
    X, Y = origin
    q = lambda x, y: ((X + x) * k, (Y + y) * k)  # noqa: E731
    ents = ""
    for i in range(4):
        ents += pline("PREDIOS", [q(i * 20, 0), q(i * 20 + 18, 0), q(i * 20 + 18, 30), q(i * 20, 30)], 1)
        ents += text("TEXTOS", *q(i * 20 + 5, 10), "Peñón %d" % (i + 1), 15.0)
    ents += pline("EJE DE CALLE", [q(-10, -5), q(100, -5)], 0)
    a, b = q(0, 40), q(50, 45)
    ents += line3d("CURVAS", [(a[0], a[1], 1510.0), (b[0], b[1], 1510.0)])
    ents += pline("OCULTA", [q(0, 0), q(1, 1)], 0)
    for i, s in enumerate(("Encino", "Pino", "Ceiba")):
        ents += insert(*q(i * 10, 70), s)
    ents += text("TEXTOS", 10.0, 10.0, "CAJETIN", paper=True)
    layers = layer_row("PREDIOS", 1) + layer_row("EJE DE CALLE", 5) + layer_row("TEXTOS", 7) + layer_row("CURVAS", 30) + \
        layer_row("ARBOLES", 3) + layer_row("OCULTA", -2)
    with open(path, "w", encoding=encoding) as fh:
        fh.write(HEAD % (version, units, layers, ents))


dxf = os.path.join(down, "lotes sur.dxf")
plan(dxf)
r = run("inspect_file", {"path": dxf})
check("inspeccionar: versión", "2013" in r["message"] and "PREDIOS: 4 líneas" in r["message"], True)
check("inspeccionar: contornos", "Contornos cerrados que pueden ser polígonos (predios, manzanas): 4" in r["message"])
check("inspeccionar: capa apagada", "OCULTA: 1 línea, apagada" in r["message"])
check("inspeccionar no carga nada", len(P.mapLayers()), 0)
P.setCrs(QgsCoordinateReferenceSystem("EPSG:32614"))
r = run("open_cad", {"path": "lotes sur.dxf"})
print(r["message"])
txt, lin, blo = named("lotes sur · textos"), named("lotes sur · líneas"), named("lotes sur · bloques")
check("textos, líneas y bloques aparte", all((txt, lin, blo)))
if os.environ.get("OWEN_PLANO"):          # imagen del plano para verlo
    from qgis.core import QgsMapRendererParallelJob, QgsMapSettings
    from qgis.PyQt.QtCore import QSize
    ms = QgsMapSettings()
    ms.setLayers([txt, blo, lin])
    ms.setDestinationCrs(P.crs())
    box = lin.extent()
    box.scale(1.15)
    ms.setExtent(box)
    ms.setOutputSize(QSize(1000, 700))
    job = QgsMapRendererParallelJob(ms)
    job.start()
    job.waitForFinished()
    job.renderedImage().save(os.environ["OWEN_PLANO"])
check("acentos bien leídos", sorted(f["texto"] for f in txt.getFeatures() if f["texto"].startswith("Pe")), ["Peñón %d" % i for i in (1, 2, 3, 4)])
check("sin el cajetín", any(f["texto"] == "CAJETIN" for f in txt.getFeatures()), False)
check("giro del texto", {round(f["angulo"]) for f in txt.getFeatures() if f["texto"].startswith("Pe")}, {15})
check("texto como etiqueta", txt.labelsEnabled())
check("bloques con sus atributos", sorted(f["ESPECIE"] for f in blo.getFeatures()), ["Ceiba", "Encino", "Pino"])
check("SRC del proyecto en UTM", lin.crs().authid(), "EPSG:32614")
check("elevación de la curva", {f["elevacion"] for f in lin.getFeatures() if f["capa"] == "CURVAS"}, {1510.0})
cats = {c.value(): c for c in lin.renderer().categories()}
check("color del plano", cats["PREDIOS"].symbol().color().name(), "#ff0000")
check("capa apagada sigue apagada", cats["OCULTA"].renderState(), False)
check("grupo con el nombre del plano", P.layerTreeRoot().findGroup("lotes sur") is not None)
tools.undo_last() if hasattr(tools, "undo_last") else run("undo_last_change", {})
check("deshacer quita el plano", len(P.mapLayers()), 0)
r = run("open_cad", {"path": dxf, "layers": ["predios"], "closed_to_polygons": True, "crs": "EPSG:32613"})
pol = named("lotes sur · polígonos")
check("predios como polígonos", (pol.featureCount(), round(next(pol.getFeatures()).geometry().area())), (4, 540))
check("SRC pedido", pol.crs().authid(), "EPSG:32613")
check("sólo la capa pedida", len(P.mapLayers()), 1)
fails("capa que no existe", "PREDIOS", "open_cad", path=dxf, layers=["drenaje"])
reset()
r = run("open_cad", {"path": dxf, "split": "capas"})
check("una capa por cada capa del plano", named("PREDIOS (líneas)").featureCount(), 4)
check("sin zona no se inventa el SRC", "UTM 14N" in r["message"] and not named("PREDIOS (líneas)").crs().isValid())
reset()
near = QgsVectorLayer("Point?crs=EPSG:4326", "pozos", "memory")
for x, y in ((-99.2, 19.5), (-99.1, 19.6)):
    f = QgsFeature()
    f.setGeometry(QgsGeometry.fromWkt("POINT(%r %r)" % (x, y)))
    near.dataProvider().addFeature(f)
near.updateExtents()
P.addMapLayer(near)
P.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
run("open_cad", {"path": dxf})
check("la zona sale de las capas del proyecto", named("lotes sur · líneas").crs().authid(), "EPSG:32614")
r = run("open_cad", {"path": named("lotes sur · líneas").id(), "split": "capas"})
check("ordenar un plano que ya está en el proyecto", named("PREDIOS (líneas)") is not None)
reset()
plan(os.path.join(down, "mm.dxf"), units=4, k=1000.0)
P.setCrs(QgsCoordinateReferenceSystem("EPSG:32614"))
r = run("open_cad", {"path": "mm.dxf", "closed_to_polygons": True})
check("milímetros a metros", round(next(named("mm · polígonos").getFeatures()).geometry().area()), 540)
check("avisa del cambio de unidad", "milímetros" in r["message"])
reset()
plan(os.path.join(down, "local.dxf"), version="AC1015", origin=(0.0, 0.0), encoding="cp1252")
r = run("open_cad", {"path": "local.dxf"})
check("coordenadas locales: lo dice", "no está georreferido" in r["message"])
check("acentos de AutoCAD 2000", any(f["texto"] == "Peñón 1" for f in named("local · textos").getFeatures()))
reset()
# DWG y DGN que QGIS no lee
for name, data in (("nuevo.dwg", b"AC1032" + bytes(5000)), ("v8.dgn", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(5000)), ("raro.dwg", b"hola" * 50)):
    with open(os.path.join(down, name), "wb") as fh:
        fh.write(data)
if cad.find_reader(None) is None:
    fails("DWG 2018 sin lector", "instala el lector de DWG", "open_cad", path="nuevo.dwg")
fails("DGN V8", "MicroStation", "open_cad", path="v8.dgn")
fails("archivo que no es plano", "no es un plano", "open_cad", path="raro.dwg")
fails("archivo que no existe", "No encontré", "open_cad", path="nada.dwg")
if os.name != "nt":          # un lector instalado por Owen: se usa y el DXF intermedio se borra
    where = os.path.join(settings.data_dir(), "lector_dwg")
    os.makedirs(where)
    exe = os.path.join(where, "dwg2dxf")
    with open(exe, "w") as fh:
        fh.write("#!/bin/sh\ncp '%s' \"$5\"\n" % dxf)
    os.chmod(exe, 0o755)
    r = run("open_cad", {"path": "nuevo.dwg"})
    check("DWG 2018 con LibreDWG", "Lo leí con LibreDWG" in r["message"] and named("nuevo · líneas") is not None)
    check("sin archivos intermedios", os.listdir(os.path.join(down, "CAD", "_convertidos")), [])
    reset()
drv = ogr.GetDriverByName("DGN")
if drv and drv.GetMetadataItem("DCAP_CREATE") == "YES":
    ds = drv.CreateDataSource(os.path.join(down, "obra.dgn"))
    lyr = ds.CreateLayer("elements")
    f = ogr.Feature(lyr.GetLayerDefn())
    f.SetField("Level", 7)
    f.SetGeometry(ogr.CreateGeometryFromWkt("LINESTRING(485000 2160000,485050 2160010)"))
    lyr.CreateFeature(f)
    f = lyr = ds = None
    r = run("open_cad", {"path": "obra.dgn"})
    check("DGN V7 por niveles", [f["capa"] for f in named("obra · líneas").getFeatures()], ["Nivel 7"])
    reset()

# ================================================================== geodatabase
can_gdb = ogr.GetDriverByName("OpenFileGDB") and ogr.GetDriverByName("OpenFileGDB").GetMetadataItem("DCAP_CREATE") == "YES"
work = os.path.join(tmp, "proyecto")
os.makedirs(os.path.join(work, "datos"))
srs = osr.SpatialReference()
srs.ImportFromEPSG(32614)
base = os.path.join(work, "datos", "Municipio.gdb" if can_gdb else "Municipio.gpkg")
ds = gdal.GetDriverByName("OpenFileGDB" if can_gdb else "GPKG").Create(base, 0, 0, 0, gdal.GDT_Unknown)
if can_gdb:
    ds.AddFieldDomain(ogr.CreateCodedFieldDomain("d_uso", "", ogr.OFTInteger, ogr.OFSTNone, {1: "Agrícola", 2: "Urbano"}))


def table(name, kind, fields, rows, options=()):
    lyr = ds.CreateLayer(name, srs if kind != ogr.wkbNone else None, kind, list(options))
    for n, t in fields:
        fd = ogr.FieldDefn(n, t)
        if n == "USO" and can_gdb:
            fd.SetDomainName("d_uso")
        lyr.CreateField(fd)
    for wkt, values in rows:
        f = ogr.Feature(lyr.GetLayerDefn())
        for n, v in values.items():
            f.SetField(n, v)
        if wkt:
            f.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
        lyr.CreateFeature(f)


sq = lambda i: "MULTIPOLYGON(((%d 0,%d 0,%d 10,%d 10,%d 0)))" % (i * 10, i * 10 + 10, i * 10 + 10, i * 10, i * 10)  # noqa: E731
fd = ["FEATURE_DATASET=Catastro"] if can_gdb else []
table("Predios", ogr.wkbMultiPolygon, [("CLAVE", ogr.OFTString), ("USO", ogr.OFTInteger), ("AREA_HA", ogr.OFTReal)],
      [(sq(i), {"CLAVE": "P%d" % i, "USO": 1 + i % 2, "AREA_HA": 5.0 * i}) for i in range(6)], fd)
table("Pozos", ogr.wkbPoint, [("NOMBRE", ogr.OFTString), ("GASTO", ogr.OFTReal)],
      [("POINT(%d 5)" % (i * 7), {"NOMBRE": "Pozo %d" % i, "GASTO": i * 1.5}) for i in range(5)])
table("Calles", ogr.wkbMultiLineString, [("NOM", ogr.OFTString)], [("MULTILINESTRING((0 0,60 10))", {"NOM": "Juárez"})])
table("Duenos", ogr.wkbNone, [("CLAVE", ogr.OFTString), ("DUENO", ogr.OFTString)], [(None, {"CLAVE": "P1", "DUENO": "Ana"})])
ds = None
if can_gdb:
    r = run("inspect_file", {"path": base})
    check("inspeccionar gdb", "3 capas, 1 tabla" in r["message"] and "Catastro / Predios" in r["message"])
    r = run("open_arcgis", {"path": os.path.join(base, os.listdir(base)[0])})
    print(r["message"])
    check("gdb completa (aunque elijan un archivo de adentro)", sorted(r["layers"]), ["Calles", "Duenos", "Pozos", "Predios"])
    check("sólo lectura", named("Predios").readOnly() and not named("Predios").startEditing())
    check("grupo del conjunto de datos", P.layerTreeRoot().findGroup("Catastro") is not None)
    check("SRC del proyecto", P.crs().authid(), "EPSG:32614")
    w = named("Predios").editorWidgetSetup(named("Predios").fields().indexOf("USO"))
    check("dominios: Agrícola y no 1", "Agrícola" in json.dumps(w.config(), ensure_ascii=False))
    reset()
    r = run("open_arcgis", {"path": base, "layers": ["pozo"], "as_gpkg": True})
    check("copia editable en GeoPackage", (r["layers"], named("Pozos").startEditing()), (["Pozos"], True))
    named("Pozos").rollBack()
    fails("capa que no está en la gdb", "Predios", "open_arcgis", path=base, layers=["drenaje"])
    reset()
    r = run("load_folder", {"folder": work})
    check("cargar carpeta reconoce la gdb", "Predios" in r["layers"])
    reset()
empty = os.path.join(tmp, "Vacia.gdb")
os.makedirs(empty)
fails("gdb vacía", "incompleta", "open_arcgis", path=empty)

# ================================================================== simbología y proyectos
rgb = lambda r, g, b, a=100: {"type": "CIMRGBColor", "values": [r, g, b, a]}  # noqa: E731
solid = lambda c: {"type": "CIMSolidFill", "enable": True, "color": c}  # noqa: E731
stroke = lambda c, w, **k: dict({"type": "CIMSolidStroke", "enable": True, "width": w, "color": c}, **k)  # noqa: E731
sym = lambda kind, *ls: {"type": "CIMSymbolReference", "symbol": {"type": kind, "symbolLayers": list(ls)}}  # noqa: E731
con = lambda ds_, where: {"type": "CIMStandardDataConnection", "workspaceConnectionString": "DATABASE=" + where,  # noqa: E731
                          "workspaceFactory": "FileGDB" if can_gdb else "SQLite", "dataset": ds_ if can_gdb else "main." + ds_,
                          "datasetType": "esriDTFeatureClass"}
rel = "datos\\" + os.path.basename(base)
CIRCLE = {"curveRings": [[[0, 5], {"a": [[0, 5], [0, 0], 0, 1]}]]}
LABEL = {"type": "CIMLabelClass", "expression": "$feature.CLAVE + TextFormatting.NewLine + $feature.AREA_HA", "expressionEngine": "Arcade",
         "visibility": True, "name": "Clase 1", "textSymbol": sym("CIMTextSymbol")}
LABEL["textSymbol"]["symbol"].update(fontFamilyName="Tahoma", fontStyleName="Bold", height=9, haloSize=1,
                                     symbol={"type": "CIMPolygonSymbol", "symbolLayers": [solid(rgb(200, 0, 0))]},
                                     haloSymbol={"type": "CIMPolygonSymbol", "symbolLayers": [solid(rgb(255, 255, 255))]})
predios = {"type": "CIMFeatureLayer", "name": "Uso del predio", "uRI": "CIMPATH=mapa/predios.json", "visibility": True, "transparency": 20,
           "minScale": 50000, "labelVisibility": True, "labelClasses": [LABEL],
           "featureTable": {"type": "CIMFeatureTable", "dataConnection": con("Predios", rel), "definitionExpression": "AREA_HA > 0",
                            "fieldDescriptions": [{"fieldName": "AREA_HA", "alias": "Superficie (ha)"}]},
           "renderer": {"type": "CIMUniqueValueRenderer", "fields": ["USO"], "groups": [{"classes": [
               {"label": "Agrícola", "values": [{"fieldValues": ["1"]}], "symbol": sym("CIMPolygonSymbol", stroke(rgb(0, 0, 0), 0.7), solid(rgb(10, 200, 30)))},
               {"label": "Urbano", "values": [{"fieldValues": ["2"]}], "symbol": sym("CIMPolygonSymbol", stroke(rgb(0, 0, 0), 0.7), {
                   "type": "CIMHatchFill", "enable": True, "rotation": 45, "separation": 4,
                   "lineSymbol": {"type": "CIMLineSymbol", "symbolLayers": [stroke(rgb(255, 0, 0), 1)]}})}]}]}}
MARK = {"type": "CIMVectorMarker", "enable": True, "size": 8, "frame": {"xmin": -5, "ymin": -5, "xmax": 5, "ymax": 5}, "markerGraphics": [
    {"type": "CIMMarkerGraphic", "geometry": CIRCLE, "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [
        stroke(rgb(0, 0, 0), 0.5), solid(rgb(0, 0, 255))]}}]}
pozos = {"type": "CIMFeatureLayer", "name": "Gasto de pozos", "uRI": "CIMPATH=mapa/pozos.json", "visibility": False,
         "featureTable": {"dataConnection": con("Pozos", "C:\\Users\\otra\\" + rel)},          # ruta de otro equipo
         "renderer": {"type": "CIMClassBreaksRenderer", "classBreakType": "GraduatedSymbol", "field": "GASTO", "minimumBreak": 0, "breaks": [
             {"label": "bajo", "upperBound": 2, "symbol": sym("CIMPointSymbol", MARK)},
             {"label": "alto", "upperBound": 9, "symbol": sym("CIMPointSymbol", dict(MARK, size=14))}]}}
calles = {"type": "CIMFeatureLayer", "name": "Calles", "uRI": "CIMPATH=mapa/calles.json", "featureTable": {"dataConnection": con("Calles", rel)},
          "renderer": {"type": "CIMSimpleRenderer", "symbol": sym("CIMLineSymbol", stroke(rgb(255, 255, 0), 1, effects=[
              {"type": "CIMGeometricEffectDashes", "dashTemplate": [4, 2]}]), stroke(rgb(0, 0, 0), 3))}}
lost = {"type": "CIMFeatureLayer", "name": "Drenaje", "uRI": "CIMPATH=mapa/drenaje.json",
        "featureTable": {"dataConnection": con("Drenaje", "Z:\\red\\Hidro.gdb")}, "renderer": {"type": "CIMSimpleRenderer"}}
vector_tile = {"type": "CIMVectorTileLayer", "name": "Mapa base de Esri", "uRI": "CIMPATH=mapa/base.json"}
group = {"type": "CIMGroupLayer", "name": "Catastro municipal", "uRI": "CIMPATH=mapa/grupo.json", "layers": [predios["uRI"], calles["uRI"]]}
defs = [predios, pozos, calles, lost, vector_tile, group]
mapa = {"type": "CIMMap", "name": "Mapa general", "uRI": "CIMPATH=mapa/mapa.json", "spatialReference": {"wkid": 32614},
        "layers": [d["uRI"] for d in (pozos, group, lost, vector_tile)]}
aprx = os.path.join(work, "Catastro.aprx")
with zipfile.ZipFile(aprx, "w") as zf:
    zf.writestr("GISProject.json", json.dumps({"type": "CIMGISProject", "version": "3.4.0"}))
    for d in defs + [mapa, {"type": "CIMLayout", "name": "Plano 90x60", "uRI": "CIMPATH=layout/plano.json"}]:
        zf.writestr(d["uRI"][8:], json.dumps(d))
r = run("inspect_file", {"path": aprx})
check("inspeccionar aprx", "En el mapa «Mapa general» hay 5 capas" in r["message"] and "Drenaje: FALTAN" in r["message"] and "Plano 90x60" in r["message"])
r = run("open_arcgis", {"path": aprx})
print(r["message"])
u, g, c = named("Uso del predio"), named("Gasto de pozos"), named("Calles")
check("capas del proyecto", all((u, g, c)))
check("dice lo que falta y lo que no se puede", "Hidro.gdb" in r["message"] and "teselas vectoriales" in r["message"] and "Plano 90x60" in r["message"])
check("grupos y visibilidad", (P.layerTreeRoot().findGroup("Catastro municipal") is not None, P.layerTreeRoot().findLayer(g.id()).itemVisibilityChecked()), (True, False))
check("categorías con su color", [(x.label(), x.symbol().symbolLayerCount()) for x in u.renderer().categories()], [("Agrícola", 2), ("Urbano", 2)])
cats = u.renderer().categories()
check("relleno verde", cats[0].symbol().symbolLayer(0).color().name(), "#0ac81e")
check("filtro, transparencia, escala y alias", (u.featureCount(), round(u.opacity(), 2), u.minimumScale(), u.attributeAlias(u.fields().indexOf("AREA_HA"))),
      (5, 0.8, 50000.0, "Superficie (ha)"))
lab = u.labeling()
ls = lab.settings()
fmt = ls.format()
buf = fmt.buffer()
check("etiqueta de Arcade", ls.fieldName, "concat(\"CLAVE\", '\\n', \"AREA_HA\")")
check("letra de la etiqueta", (fmt.size(), buf.enabled()), (9.0, True))
rngs = g.renderer().ranges()
check("clases con tamaño", (isinstance(g.renderer(), QgsGraduatedSymbolRenderer), [(x.lowerValue(), x.upperValue()) for x in rngs]), (True, [(0.0, 2.0), (2.0, 9.0)]))
s0 = rngs[0].symbol()
check("marcador dibujado", s0.symbolLayer(0).layerType(), "SvgMarker")
sl = c.renderer().symbol()
check("línea doble con guiones", (sl.symbolLayer(0).color().name(), sl.symbolLayer(1).customDashVector()), ("#000000", [4.0, 2.0]))


def shot(path=None):
    """Dibuja el mapa y devuelve los colores que aparecen."""
    from qgis.core import QgsMapRendererParallelJob, QgsMapSettings
    from qgis.PyQt.QtCore import QSize
    ms = QgsMapSettings()
    ms.setLayers([g, c, u])
    ms.setDestinationCrs(P.crs())
    e = u.extent()
    e.scale(1.2)
    ms.setExtent(e)
    ms.setOutputSize(QSize(900, 300))
    job = QgsMapRendererParallelJob(ms)
    job.start()
    job.waitForFinished()
    img = job.renderedImage()
    if path:
        img.save(path)
    return {img.pixelColor(x, y).name() for x in range(0, 900, 3) for y in range(0, 300, 3)}


seen = shot(os.environ.get("OWEN_SHOT"))
check("se dibuja: pozos azules", "#0000ff" in seen)
run("undo_last_change", {})
check("deshacer quita el proyecto", len(P.mapLayers()), 0)
r = run("open_arcgis", {"path": aprx, "layers": ["calles"]})
check("una sola capa del proyecto", r["layers"], ["Calles"])
fails("mapa que no existe", "Mapa general", "open_arcgis", path=aprx, map="Hidrología")
reset()

# el mismo proyecto en XML (ArcGIS Pro 1 y 2)
def xml(value, tag):
    if isinstance(value, dict):
        kind = ' xsi:type="typens:%s"' % value["type"] if value.get("type") else ""
        return "<%s%s>%s</%s>" % (tag, kind, "".join(xml(v, k[:1].upper() + k[1:]) for k, v in value.items() if k != "type"), tag)
    if isinstance(value, list):
        inner = "String" if value and isinstance(value[0], str) else "Double" if value and isinstance(value[0], (int, float)) else "Item"
        return '<%s xsi:type="typens:ArrayOf%s">%s</%s>' % (tag, inner, "".join(xml(v, inner) for v in value), tag)
    from xml.sax.saxutils import escape
    return "<%s>%s</%s>" % (tag, escape({True: "true", False: "false"}.get(value, str(value)) if isinstance(value, bool) else str(value)), tag)


old = os.path.join(work, "Viejo.aprx")
with zipfile.ZipFile(old, "w") as zf:
    for d in defs + [mapa]:
        body = xml(d, d["type"]).replace(">", ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:typens="http://www.esri.com/">', 1)
        zf.writestr(d["uRI"][8:].replace(".json", ".xml"), body)
r = run("open_arcgis", {"path": old})
check("proyecto de ArcGIS Pro 2 (XML)", sorted(r["layers"]), ["Calles", "Gasto de pozos", "Uso del predio"])
check("con su simbología", isinstance(named("Uso del predio").renderer(), QgsCategorizedSymbolRenderer))
reset()

# .lyrx: datos junto al archivo, datos perdidos y estilo sobre una capa propia
lyrx = os.path.join(work, "uso.lyrx")
with open(lyrx, "w", encoding="utf-8") as fh:
    json.dump({"type": "CIMLayerDocument", "version": "3.4.0", "layers": [predios["uRI"]], "layerDefinitions": [predios]}, fh)
r = run("add_layer_from_file", {"path": lyrx})
check("lyrx con sus datos", r["layers"], ["Uso del predio"])
reset()
alone = os.path.join(down, "uso.lyrx")
with open(lyrx, encoding="utf-8") as a, open(alone, "w", encoding="utf-8") as b:
    b.write(a.read())
fails("lyrx sin datos: explica qué hacer", "aplica el estilo uso.lyrx", "open_arcgis", path="uso.lyrx")
mem = QgsVectorLayer("Polygon?crs=EPSG:32614&field=Uso:integer&field=Clave:string&field=area_ha:double", "parcelas", "memory")
P.addMapLayer(mem)
r = run("apply_arcgis_style", {"layer": "parcelas", "path": "uso.lyrx"})
check("estilo en una capa propia (otros nombres en minúsculas)", (mem.renderer().classAttribute(), len(mem.renderer().categories()), mem.labelsEnabled()), ("Uso", 2, True))
run("undo_last_change", {})
check("deshacer el estilo", isinstance(mem.renderer(), QgsCategorizedSymbolRenderer), False)
pts = QgsVectorLayer("Point?crs=EPSG:32614", "sitios", "memory")
P.addMapLayer(pts)
fails("estilo de otra geometría", "puntos", "apply_arcgis_style", layer="sitios", path="uso.lyrx")
reset()

# ráster con rampa y paquete .mpkx (ZIP y 7-Zip)
tif = os.path.join(work, "datos", "mde.tif")
rd = gdal.GetDriverByName("GTiff").Create(tif, 20, 20, 1, gdal.GDT_Float32)
rd.SetGeoTransform((0, 1, 0, 20, 0, -1))
rd.SetProjection(srs.ExportToWkt())
rd.GetRasterBand(1).WriteRaster(0, 0, 20, 20, b"".join(__import__("struct").pack("f", i) for i in range(400)))
rd = None
relief = {"type": "CIMRasterLayer", "name": "Elevación", "uRI": "CIMPATH=mapa/mde.json", "transparency": 30,
          "dataConnection": {"type": "CIMStandardDataConnection", "workspaceConnectionString": "DATABASE=..\\commondata\\raster", "workspaceFactory": "Raster",
                             "dataset": "mde.tif"},
          "colorizer": {"type": "CIMRasterStretchColorizer", "stretchStats": {"min": 0, "max": 399}, "colorRamp": {"type": "CIMMultipartColorRamp", "colorRamps": [
              {"type": "CIMLinearContinuousColorRamp", "fromColor": rgb(0, 100, 0), "toColor": rgb(255, 255, 0)},
              {"type": "CIMLinearContinuousColorRamp", "fromColor": rgb(255, 255, 0), "toColor": rgb(150, 75, 0)}], "weights": [1, 1]}}}
mapx = json.dumps({"type": "CIMMapDocument", "mapDefinition": {"type": "CIMMap", "name": "Relieve", "layers": [relief["uRI"]], "spatialReference": {"wkid": 32614}},
                   "layerDefinitions": [relief]})
pack = os.path.join(down, "relieve.mpkx")
with zipfile.ZipFile(pack, "w") as zf:
    zf.writestr("p30/relieve.mapx", mapx)
    zf.write(tif, "commondata/raster/mde.tif")
r = run("open_arcgis", {"path": "relieve.mpkx"})
e = named("Elevación")
check("paquete .mpkx con ráster y rampa", (isinstance(e, QgsRasterLayer), e.renderer().type(), round(e.renderer().opacity(), 2)), (True, "singlebandpseudocolor", 0.7))
reset()
seven = "/vsi7z/" in (gdal.GetFileSystemsPrefixes() if hasattr(gdal, "GetFileSystemsPrefixes") else [])
import shutil
if seven and shutil.which("bsdtar"):
    import subprocess
    src = os.path.join(down, "ArcGIS", "relieve")
    subprocess.run(["bsdtar", "-a", "-cf", os.path.join(tmp, "x.7z"), "-C", src] + os.listdir(src), check=True)
    os.replace(os.path.join(tmp, "x.7z"), os.path.join(down, "siete.lpkx"))
    r = run("open_arcgis", {"path": "siete.lpkx"})
    check("paquete en 7-Zip", r["layers"], ["Elevación"])
    reset()
bad = os.path.join(down, "malo.mpkx")
with zipfile.ZipFile(bad, "w") as zf:
    zf.writestr("../fuera.mapx", mapx)
fails("paquete con rutas peligrosas", "rutas no válidas", "open_arcgis", path=bad)
check("no escribió fuera", os.path.exists(os.path.join(down, "ArcGIS", "fuera.mapx")), False)
for name, word in (("viejo.mxd", "ArcMap"), ("viejo.lyr", ".lyrx"), ("base.sde", "corporativa"), ("dañado.aprx", "dañado")):
    with open(os.path.join(down, name), "wb") as fh:
        fh.write(b"\x00\x01nada")
    fails("sin lector: " + name, word, "add_layer_from_file", path=os.path.join(down, name))

# ================================================================== símbolos sueltos
from owen.tools.cim_style import apply_style
png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
pt = QgsVectorLayer("Point?crs=EPSG:32614&field=rumbo:double&field=tipo:string", "pt", "memory")
ln = QgsVectorLayer("LineString?crs=EPSG:32614", "ln", "memory")
pg = QgsVectorLayer("Polygon?crs=EPSG:32614&field=pob:double&field=area:double", "pg", "memory")
simple = lambda s, **k: {"renderer": dict({"type": "CIMSimpleRenderer", "symbol": s}, **k)}  # noqa: E731


def styled(layer, d):
    lost = apply_style(layer, d)
    r = layer.renderer()
    s = r.symbol() if hasattr(r, "symbol") else None
    return lost, [s.symbolLayer(i).layerType() for i in range(s.symbolLayerCount())] if s else r.type()


char = {"type": "CIMCharacterMarker", "enable": True, "size": 10, "characterIndex": 34, "fontFamilyName": "ESRI Default Marker",
        "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [solid(rgb(1, 2, 3))]}}
check("marcador de letra de Esri", styled(pt, simple(sym("CIMPointSymbol", char))), ([], ["SimpleMarker"]))
check("letra que no está: lo dice", "no está instalada" in styled(pt, simple(sym("CIMPointSymbol", dict(char, fontFamilyName="Letra Rara"))))[0][0])
check("marcador de imagen", styled(pt, simple(sym("CIMPointSymbol", {"type": "CIMPictureMarker", "enable": True, "size": 9, "url": png}))), ([], ["RasterMarker"]))
turn = {"type": "CIMRotationVisualVariable", "rotationTypeZ": "Geographic", "visualVariableInfoZ": {"expression": "$feature.rumbo"}}
styled(pt, simple(sym("CIMPointSymbol", MARK), visualVariables=[turn]))
s0 = pt.renderer().symbol()
check("giro por campo", s0.dataDefinedAngle().expressionString(), '"rumbo"')
uniq = {"renderer": {"type": "CIMUniqueValueRenderer", "fields": ["tipo", "rumbo"], "visualVariables": [turn], "groups": [{"classes": [
    {"label": "a", "values": [{"fieldValues": ["x", "1"]}, {"fieldValues": ["y", "2"]}], "symbol": sym("CIMPointSymbol", MARK)}]}]}}
check("categorías por dos campos", (styled(pt, uniq)[0], pt.renderer().categories()[0].value()), ([], ["x|1", "y|2"]))
check("mapa de calor", styled(pt, {"renderer": {"type": "CIMHeatMapRenderer", "radius": 15, "colorScheme": relief["colorizer"]["colorRamp"]}}), ([], "heatmapRenderer"))
along = {"type": "CIMMarkerPlacementAlongLineSameSize", "placementTemplate": [30], "angleToLine": True}
check("marcadores sobre la línea", styled(ln, simple(sym("CIMLineSymbol", dict(MARK, markerPlacement=along), stroke(rgb(0, 0, 0), 1)))), ([], ["SimpleLine", "MarkerLine"]))
end = {"type": "CIMMarkerPlacementAtExtremities", "extremityPlacement": "JustEnd"}
check("flecha al final", styled(ln, simple(sym("CIMLineSymbol", dict(MARK, markerPlacement=end)))), ([], ["MarkerLine"]))
inside = {"type": "CIMMarkerPlacementInsidePolygon", "stepX": 12, "stepY": 12, "shiftOddRows": True}
grad = {"type": "CIMGradientFill", "enable": True, "gradientMethod": "Linear", "angle": 90, "colorRamp": relief["colorizer"]["colorRamp"]}
check("relleno de puntos, degradado e imagen", styled(pg, simple(sym("CIMPolygonSymbol", dict(MARK, markerPlacement=inside), grad, {
    "type": "CIMPictureFill", "enable": True, "height": 12, "url": png}))), ([], ["RasterFill", "GradientFill", "PointPatternFill"]))
brk = {"renderer": {"type": "CIMClassBreaksRenderer", "classBreakType": "GraduatedColor", "field": "POB", "normalizationField": "AREA", "minimumBreak": 0,
                    "breaks": [{"upperBound": 5, "label": "x", "symbol": sym("CIMPolygonSymbol", solid(rgb(1, 1, 1)))}]}}
check("densidad (campo entre campo)", (styled(pg, brk)[0], pg.renderer().classAttribute()), ([], '"pob" / nullif("area", 0)'))
check("lo que no existe en QGIS se dice", styled(pg, {"renderer": {"type": "CIMDotDensityRenderer"}})[0], ["la simbología de densidad de puntos"])
for bad_def in ({}, {"renderer": None}, simple({}), simple(sym("CIMPolygonSymbol")), {"renderer": {"type": "CIMUniqueValueRenderer"}}):
    for l in (pt, ln, pg):
        apply_style(l, bad_def)
check("definiciones vacías no fallan", True)

# ---- arrastrar un archivo al chat
from owen.core import i18n
from owen.ui.chat_dock import ChatDock
dock = ChatDock(None, tools, lambda: None)
offered = []
dock.chat.add_options = lambda options, *a, **k: offered.append(list(options))
dock.attach_files([dxf])
check("arrastrar un plano ofrece separarlo", i18n.tr("Ábrelo separado por capas") in offered[-1])
dock.clear_attachments()
dock.attach_files([base])
check("arrastrar una geodatabase (es una carpeta)", offered[-1][0], i18n.tr("Ábrelo"))
dock.clear_attachments()
dock.attach_files([os.path.join(tmp, "uso.lyrx")])
check("arrastrar un .lyrx ofrece su estilo", i18n.tr("Aplica su estilo a la capa activa") in offered[-1])

# ---- batería real y mensajes en otros idiomas
from owen.core import bateria_real
reset()
data, made = {"plano": bateria_real._sample_drawing()}, []
for case in [c for c in bateria_real.CASES if c[0] == "CAD"]:
    out = bateria_real.run_case(tools, case, data, made)
    check("batería real: %s" % case[2], (out["ok"], out["nota"]), (True, ""))
for lang in ("en", "pt", "fr"):
    left = [m for m in said if re.search(r"\b(?:Abrí|Puse|Está|Lo guardé|Trae|En el mapa|geodatabase con|contornos cerrados|registros|objetos)\b"
                                         if lang != "pt" else r"\b(?:Abrí|Puse|Lo guardé|Trae|cerrados)\b", re.sub("«.*?»|'.*?'", "", i18n.translate_text(m, lang)))]
    check("mensajes traducidos: %s" % lang, [i18n.translate_text(m, lang) for m in left[:2]], [])
if os.environ.get("OWEN_SAID"):
    with open(os.environ["OWEN_SAID"], "w", encoding="utf-8") as fh:
        fh.write("\n====\n".join(i18n.translate_text(m, "en") for m in dict.fromkeys(said)))

print("RESULTADO %d / %d" % (good, total))
P.clear()
sys.stdout.flush()
os._exit(good != total)          # sin el desmontaje de Python, que a veces truena después de pasar todo
