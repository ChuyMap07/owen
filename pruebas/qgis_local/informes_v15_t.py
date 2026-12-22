"""Informes rastreables (2.61.0) en QGIS: cifras contra medidas conocidas, Word y PDF, revisión de cifras y bitácora."""
import json
import os
import re
import shutil
import sys
import traceback
import zipfile
from types import SimpleNamespace
from xml.dom import minidom

sys.path.insert(0, os.environ.get("OWEN_PLUGINS", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))))
import numpy as np
from osgeo import gdal, osr
from qgis.core import (QgsApplication, QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem, QgsFeature, QgsFillSymbol, QgsGeometry,
                       QgsPalettedRasterRenderer, QgsPrintLayout, QgsProject, QgsRasterLayer, QgsRectangle, QgsRendererCategory, QgsVectorFileWriter,
                       QgsVectorLayer)
from qgis.gui import QgsMapCanvas
from qgis.PyQt.QtGui import QColor

app = QgsApplication([], True)
app.initQgis()
gdal.UseExceptions()
from processing.core.Processing import Processing
Processing.initialize()
from owen.core import i18n, settings
i18n._STATE["lang"] = "es"
ROOT = "/tmp/owen_informes_v15"
shutil.rmtree(ROOT, ignore_errors=True)
os.makedirs(ROOT)
settings.data_dir = lambda: ROOT + "/datos"
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

good = bad = 0


def check(name, value, extra=""):
    global good, bad
    good, bad = good + bool(value), bad + (not value)
    print("OK" if value else "MAL", name, "" if value else str(extra)[:700], flush=True)


P = QgsProject.instance()
utm = QgsCoordinateReferenceSystem("EPSG:32614")
canvas = QgsMapCanvas()
canvas.resize(900, 600)
iface = SimpleNamespace(mapCanvas=lambda: canvas, activeLayer=lambda: None, setActiveLayer=lambda l: None, mainWindow=lambda: None,
                        messageBar=lambda: None, layerTreeView=lambda: None, addDockWidget=lambda *a: None, openLayoutDesigner=lambda l: None,
                        mapCanvases=lambda: [canvas], layoutDesignerOpened=canvas.extentsChanged, layoutDesignerClosed=canvas.extentsChanged)
tools = QgisTools(iface)
run = tools.registry.execute


def read(folder):
    with open(folder + "/informe.json", encoding="utf-8") as fh:
        return json.load(fh)


def polygons(name, rows, path):
    layer = QgsVectorLayer("Polygon?crs=EPSG:32614&field=uso:string&field=pob:integer", name, "memory")
    feats = []
    for uso, pob, box in rows:
        f = QgsFeature(layer.fields())
        f.setAttributes([uso, pob])
        if box:
            f.setGeometry(QgsGeometry.fromRect(QgsRectangle(*box)))
        feats.append(f)
    layer.dataProvider().addFeatures(feats)
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = "GPKG"
    QgsVectorFileWriter.writeAsVectorFormatV3(layer, path, P.transformContext(), options)
    out = QgsVectorLayer(path, name, "ogr")
    out.setRenderer(QgsCategorizedSymbolRenderer("uso", [QgsRendererCategory(v, QgsFillSymbol.createSimple({"color": c}), v.capitalize())
                                                         for v, c in (("bosque", "#207040"), ("urbano", "#c03020"))]))
    P.addMapLayer(out)
    return out


try:
    P.setCrs(utm)
    P.setEllipsoid("EPSG:7030")
    lots = polygons("Predios & «lotes»", [("bosque", 10, (500000, 2800000, 502000, 2801000)), ("urbano", 30, (502000, 2800000, 503000, 2801000)),
                                         ("urbano", 50, None)], ROOT + "/predios.gpkg")
    rivers = QgsVectorLayer("LineString?crs=EPSG:32614&field=id:integer", "Ríos", "memory")
    f = QgsFeature(rivers.fields())
    f.setGeometry(QgsGeometry.fromWkt("LINESTRING(500000 2800000, 503000 2800000)"))
    rivers.dataProvider().addFeatures([f])
    P.addMapLayer(rivers)
    ds = gdal.GetDriverByName("GTiff").Create(ROOT + "/clases.tif", 100, 50, 1, gdal.GDT_Byte)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(32614)
    ds.SetProjection(srs.ExportToWkt())
    ds.SetGeoTransform((500000, 10, 0, 2800500, 0, -10))
    data = np.ones((50, 100), "uint8")
    data[:, 60:] = 2
    data[0, :10] = 0
    ds.GetRasterBand(1).WriteArray(data)
    ds.GetRasterBand(1).SetNoDataValue(0)
    ds = None
    ras = QgsRasterLayer(ROOT + "/clases.tif", "Clases")
    C = QgsPalettedRasterRenderer.Class
    ras.setRenderer(QgsPalettedRasterRenderer(ras.dataProvider(), 1, [C(1, QColor("green"), "Bosque"), C(2, QColor("red"), "Urbano")]))
    P.addMapLayer(ras)
    canvas.setDestinationCrs(utm)
    canvas.setLayers([lots, rivers, ras])
    canvas.setExtent(QgsRectangle(499500, 2799500, 503500, 2801500))

    # antes de guardar el proyecto, la bitácora vive en la memoria
    run("buffer_layer", {"layer": "Ríos", "distance": 100})
    check("bitácora sin proyecto guardado", len(tools.worklog.pending) == 1 and tools.worklog.pending[0]["args"]["layer"] == "Ríos", tools.worklog.pending)
    P.write(ROOT + "/proyecto.qgz")
    log = tools.worklog.rows(tools.project_key())
    check("al guardarlo pasa a su archivo", len(log) == 1 and not tools.worklog.pending and os.listdir(ROOT + "/datos/bitacora"), log)
    made = log[0]["layers"][0]
    r = run("work_log", {"layer": made})
    check("origen de una capa", "100" in r["message"] and "Ríos" in r["message"], r)
    check("capa hecha a mano", "No tengo registrado" in run("work_log", {"layer": "Clases"})["message"])
    P.removeMapLayer(P.mapLayersByName(made)[0].id())

    r = run("write_report", {"title": "Prueba <1> & más", "layers": ["Predios & «lotes»", "Ríos", "Clases"], "author": "Ana"})
    folder = r["folder"]
    print(r["message"])
    saved = read(folder)
    fig = {(x["layer"], x["key"][0], x["key"][-1]): x for x in saved["figures"]}
    area = fig[("Predios & «lotes»", "area", "area")]
    check("superficie de los polígonos (3 km² en plano)", area["unit"] == "ha" and abs(area["value"] - 300) < 0.6, area)
    check("clase por superficie", abs(fig[("Predios & «lotes»", "class", "bosque")]["value"] - 200) < 0.4, fig.keys())
    check("longitud", abs(fig[("Ríos", "length", "length")]["value"] - 3) < 0.01)
    check("ráster por clase sin contar vacíos", abs(fig[("Clases", "class", "1")]["value"] - 29.9) < 0.01 and
          abs(fig[("Clases", "class", "2")]["value"] - 20) < 0.01, [x for x in saved["figures"] if x["layer"] == "Clases"])
    check("se guarda junto al proyecto", folder.startswith(ROOT + "/Informes/"))
    with zipfile.ZipFile(folder + "/informe.docx") as z:
        names = z.namelist()
        for n in names:
            if n.endswith((".xml", ".rels")):
                minidom.parseString(z.read(n))
        xml = z.read("word/document.xml").decode("utf-8")
    text = re.sub(r"<[^>]+>", " ", xml)
    check("Word con mapa y texto escapado", "word/media/img1.png" in names and "Prueba &lt;1&gt; &amp; más" in xml)
    links = set(re.findall(r'w:anchor="(R\d+)"', xml))
    marks = re.findall(r'w:bookmarkStart w:id="\d+" w:name="(R\d+)"', xml)
    check("cada clave lleva a su fila", links and links <= set(marks) and len(marks) == len(set(marks)) == len(saved["figures"]), (links, marks))
    check("metodología con lo que hizo Owen", "100" in text and made in text)
    check("lo que falta se marca y no se inventa", len(r["pending"]) >= 3 and text.count("PENDIENTE:") >= len(r["pending"]) - 1 and
          any("Ríos" in p for p in r["pending"]), r["pending"])
    check("límites: capa temporal y registro sin geometría", "«Ríos» es una capa temporal" in text and "sin geometría" in text and "10 × 10 m" in text)
    check("PDF", os.path.getsize(folder + "/informe.pdf") > 5000)

    r = run("check_report", {})
    check("cifras al día", r["changed"] == 0, r)
    lots.startEditing()
    ids = [x.id() for x in lots.getFeatures() if x["uso"] == "urbano" and x.hasGeometry()]
    lots.deleteFeatures(ids)
    lots.commitChanges()
    r = run("check_report", {})
    print(r["message"])
    check("dice qué cifras cambiaron", r["changed"] >= 3 and "«Predios" in r["message"] and "«Clases»" not in r["message"], r)
    r = run("write_report", {"update": True})
    again = read(r["folder"])
    check("actualizar conserva título, autor y capas", again["options"]["title"] == "Prueba <1> & más" and again["options"]["author"] == "Ana"
          and again["layer_ids"] == saved["layer_ids"] and r["folder"] != folder, again["options"])
    check("el informe actualizado coincide", run("check_report", {})["changed"] == 0)
    P.removeMapLayer(rivers.id())
    r = run("check_report", {"path": folder})
    check("capa que ya no está", r["missing"] == ["Ríos"], r)
    # idioma
    from owen.core import teach
    teach.LANG[0] = "en"
    r = run("write_report", {"layers": ["Clases"], "title": "Test", "format": "word"})
    with zipfile.ZipFile(r["folder"] + "/informe.docx") as z:
        xml = z.read("word/document.xml").decode("utf-8")
    check("informe en inglés", "Methodology" in xml and "Metodolog" not in xml and "PENDIENTE" not in xml and not os.path.exists(r["folder"] + "/informe.pdf"),
          re.sub(r"<[^>]+>", " ", xml)[:600])
    teach.LANG[0] = None
    # layouts: figuras, texto recortado y página vacía
    layout = QgsPrintLayout(P)
    layout.initializeDefaults()
    layout.setName("Lámina")
    P.layoutManager().addLayout(layout)
    from qgis.core import QgsLayoutItemLabel, QgsLayoutItemPage, QgsLayoutPoint, QgsLayoutSize
    label = QgsLayoutItemLabel(layout)
    label.setText("Un texto largo que no cabe en su recuadro de ninguna manera")
    layout.addLayoutItem(label)
    label.attemptMove(QgsLayoutPoint(20, 20))
    label.attemptResize(QgsLayoutSize(30, 5))
    page = QgsLayoutItemPage(layout)
    page.setPageSize("A4")
    layout.pageCollection().addPage(page)
    r = run("review_map", {"layout": "Lámina"})
    texts = " ".join(i["texto"] for i in r["issues"])
    check("revisor: texto recortado y página vacía", "recortado" in texts and "página 2" in texts, texts)
    run("fix_map", {"layout": "Lámina", "scope": "layout"})
    check("agranda el recuadro", label.sizeWithUnits().height() > 8, label.sizeWithUnits().height())
    r = run("write_report", {"layers": ["Clases"], "format": "pdf"})
    check("el layout es la figura", os.path.exists(r["folder"] + "/figura_1.png") and not os.path.exists(r["folder"] + "/informe.docx"))
    try:
        run("write_report", {"layers": ["Clases"], "layouts": ["Otro"]})
        check("layout que no existe", False)
    except ToolError as exc:
        check("layout que no existe", "Lámina" in str(exc), exc)
    # bitácora: guardar como, borrar y otro proyecto
    before = len(tools.worklog.rows(tools.project_key()))
    P.write(ROOT + "/copia.qgz")
    check("«Guardar como» conserva la historia", len(tools.worklog.rows(tools.project_key())) == before and before)
    run("clear_work_log", {})
    check("borrar la bitácora", not tools.worklog.rows(tools.project_key()))
    tools.worklog.add({"tool": "x", "when": "2026-01-01"}, None)
    P.clear()
    check("otro proyecto empieza limpio", not tools.worklog.rows(None))
except Exception:  # noqa: BLE001
    traceback.print_exc()
    bad += 1
print("%d / %d" % (good, good + bad), flush=True)
os._exit(1 if bad else 0)
