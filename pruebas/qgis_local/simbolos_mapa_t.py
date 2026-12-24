"""Las simbologías de Simbología avanzada dentro de los mapas con diseño, y la galería de ArcGIS Pro (2.80.0). Terreno, capas y
símbolos inventados: aquí no hay nada de Esri."""
import json
import os
import sqlite3
import zlib
from tempfile import TemporaryDirectory
from unittest.mock import patch
from qgis.PyQt.QtXml import QDomDocument
from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsLayoutItemLegend, QgsMapLayerLegendUtils, QgsProject, QgsReadWriteContext, QgsVectorLayer
from qgis.gui import QgsMapCanvas
from owen.core import i18n, map_style, settings, symbology
from owen.simbologia.core import arcgis_gallery
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

i18n._STATE["lang"] = "es"
app = QgsApplication([], True)
app.initQgis()
canvas = QgsMapCanvas()


class Iface:
    def mainWindow(self):
        return None

    def mapCanvas(self):
        return canvas

    def mapCanvases(self):
        return [canvas]

    def activeLayer(self):
        return None

    def openLayoutDesigner(self, _layout):
        return None

    def layerTreeView(self):
        return None

    def messageBar(self):
        return None


ok = total = 0


def check(name, got, extra=""):
    global ok, total
    total += 1
    ok += bool(got)
    if not got:
        print("MAL", name, extra)


def run(tool, **args):
    return qt.registry.execute(tool, args)


def fails(what, text, tool, **args):
    try:
        check(what, False, "no falló: %s" % (run(tool, **args),))
    except ToolError as exc:
        check(what, text in str(exc), str(exc))


def look(layer):
    doc = QDomDocument()
    doc.appendChild(layer.renderer().save(doc, QgsReadWriteContext()))
    return doc.toString()


def vector(name, kind, shapes):
    layer = QgsVectorLayer("%s?crs=EPSG:32614&field=nombre:string&field=valor:double" % kind, name, "memory")
    feats = []
    for i, wkt in enumerate(shapes):
        f = QgsFeature(layer.fields())
        f.setGeometry(QgsGeometry.fromWkt(wkt))
        f.setAttributes(["n%d" % i, 10.0 * (i + 1)])
        feats.append(f)
    layer.dataProvider().addFeatures(feats)
    layer.updateExtents()
    QgsProject.instance().addMapLayer(layer)
    return layer


def drawn(layout_name, layer):
    """El estilo con el que el mapa del layout dibuja esa capa, o "" si usa el del proyecto."""
    lay = QgsProject.instance().layoutManager().layoutByName(layout_name)
    return lay.itemById("Mapa").layerStyleOverrides().get(layer.id(), "")


def rgb(*c):
    return {"type": "CIMRGBColor", "values": [*c, 100]}


with TemporaryDirectory() as folder:
    settings.set_download_dir(folder)
    qt = QgisTools(Iface())
    square = "POLYGON((%d %d, %d %d, %d %d, %d %d, %d %d))"
    polys = vector("Predios", "Polygon", [square % (x, y, x + 900, y, x + 900, y + 900, x, y + 900, x, y) for x in (0, 900, 1800) for y in (0, 900)])
    lines = vector("Arroyos", "LineString", ["LINESTRING(0 100, 1500 900, 2700 1700)"])
    points = vector("Pozos", "Point", ["POINT(%d %d)" % (400 + 900 * i, 700) for i in range(3)])
    QgsProject.instance().setCrs(polys.crs())
    canvas.setDestinationCrs(polys.crs())
    canvas.setExtent(polys.extent())
    before = [look(x) for x in (polys, lines, points)]
    base = drawn(run("design_map", title="Base", layers=["Predios"])["layout"], polys)
    kinds = {"polygon": polys, "line": lines, "point": points}
    for key, (allowed, *_rest) in map_style.SYMBOLS.items():
        layer = kinds[allowed.split()[0]]
        r = run("design_map", title="Mapa " + key, symbols="%s:%s" % (key, layer.name()), layers=[layer.name()])
        check("dibuja " + key, drawn(r["layout"], layer) not in ("", base), r["message"])
    check("las capas del proyecto no cambian", [look(x) for x in (polys, lines, points)] == before)
    lay = QgsProject.instance().layoutManager().layoutByName(run("design_map", title="Dos", layers=["Arroyos", "Predios"], symbols="rio:Arroyos, cruz:Predios")["layout"])
    legend = next(i for i in lay.items() if isinstance(i, QgsLayoutItemLegend))
    said = [QgsMapLayerLegendUtils.legendNodeUserLabel(n, 0) for n in legend.model().rootGroup().findLayers()]
    check("cada renglón de la leyenda dice su capa", said[0] == "Arroyos" and said[1] in ("", "Predios"), said)      # vacío = el nombre de la capa
    r = run("design_map", title="Orilla", layers=["Predios"], focus_effect="despegado")
    check("la orilla despegada de toda la capa", r["layout"])
    r = run("design_map", title="Uno", layers=["Predios"], focus="n2", focus_effect="despegado")
    check("la orilla despegada de un lugar", r["layout"])
    r = run("design_map", title="Cambia", layers=["Predios"], symbols="cruz")
    crossed = drawn("Cambia", polys)
    run("edit_layout_page", layout="Cambia", symbols="madera")
    wood = drawn("Cambia", polys)
    run("edit_layout_page", layout="Cambia", symbols="no")
    check("se cambia y se quita hablando", len({crossed, wood, drawn("Cambia", polys)}) == 3)
    fails("símbolo de otra geometría", "no sirve", "design_map", title="X", symbols="orbe:Predios")
    fails("símbolo que no existe", "No conozco", "design_map", title="X", symbols="unicornio")

    # ---- galería de ArcGIS Pro
    with patch.object(arcgis_gallery, "installed_style", lambda: None), patch.object(arcgis_gallery, "library", lambda *a: None):
        fails("sin ArcGIS Pro", "No encontré ArcGIS Pro", "use_arcgis_gallery", layer="Pozos", name="escuela")
    circle = {"type": "CIMPointSymbol", "symbolLayers": [{
        "type": "CIMVectorMarker", "enable": True, "size": 8, "frame": {"xmin": -5, "ymin": -5, "xmax": 5, "ymax": 5},
        "markerGraphics": [{"type": "CIMMarkerGraphic", "geometry": {"rings": [[[-5, -5], [-5, 5], [5, 5], [5, -5], [-5, -5]]]},
                            "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMSolidFill", "enable": True, "color": rgb(200, 0, 0)}]}}]}]}
    ramp = {"type": "CIMLinearContinuousColorRamp", "fromColor": rgb(0, 0, 255), "toColor": rgb(255, 255, 0)}
    style, target = os.path.join(folder, "propio.stylx"), os.path.join(folder, "galeria.db")
    con = sqlite3.connect(style)
    con.execute("CREATE TABLE DATA (ID INTEGER PRIMARY KEY, CONTENT BLOB, SIZE INTEGER, KEY TEXT)")
    for key, data in (("School_Civic_1", circle), ("Elevation propia_Mapas_2", ramp)):
        con.execute("INSERT INTO DATA (KEY, CONTENT) VALUES (?, ?)", (key, zlib.compress(json.dumps(data).encode())))
    con.commit()
    con.close()
    list(arcgis_gallery.build(style, target))
    real = arcgis_gallery.library(target)
    with patch.object(symbology, "gallery", lambda: (real, None)):
        r = run("use_arcgis_gallery")
        check("dice cuántos hay", "1 símbolos de punto" in r["message"], r["message"])
        r = run("use_arcgis_gallery", layer="Pozos", name="escuela", size=7)
        check("«escuela» encuentra School", "School" in r["message"] and abs(points.renderer().symbol().size() - 7) < .01, r["message"])
        qt.undo_last() if hasattr(qt, "undo_last") else run("undo_last_change")
        check("deshacer lo deja igual", look(points) == before[2])
        fails("un nombre que no está", "Categorías", "use_arcgis_gallery", layer="Pozos", name="zeppelin")
        fails("rampa sin clases", "no tiene clases", "use_arcgis_gallery", layer="Predios", name="Elevation", kind="ramp")
        run("set_graduated_style", layer="Predios", field="valor")
        r = run("use_arcgis_gallery", layer="Predios", name="Elevation", kind="ramp")
        ranges = polys.renderer().ranges()
        check("la rampa pinta las clases", ranges[0].symbol().color().blue() > 200 and ranges[-1].symbol().color().red() > 200, r["message"])
    arcgis_gallery.close_library()
print("RESULTADO %d / %d" % (ok, total), flush=True)
os._exit(0 if ok == total else 1)
