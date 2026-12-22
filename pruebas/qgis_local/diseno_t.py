import os, sys, json, traceback
sys.path.insert(0,os.environ.get("OWEN_PLUGINS","/tmp/qt44/plugins"))
from qgis.core import *
from qgis.gui import QgsMapCanvas, QgsMessageBar, QgsLayerTreeView, QgsLayerTreeMapCanvasBridge
app=QgsApplication([],True); app.initQgis()
from processing.core.Processing import Processing; Processing.initialize()
from qgis.PyQt.QtWidgets import QMainWindow, QToolBar, QDockWidget, QWidget, QVBoxLayout
from qgis.PyQt.QtCore import QTimer, Qt
from qgis.core import QgsLayerTreeModel
import qgis.utils as qu
mw=QMainWindow(); mbar=mw.menuBar(); plugm=mbar.addMenu("&Complementos"); vecm=mbar.addMenu("&Vectorial"); mbar.addMenu("&Web")
tb=QToolBar("Complementos"); mw.addToolBar(tb)
canvas=QgsMapCanvas(); bar=QgsMessageBar(); c=QWidget(); lay=QVBoxLayout(c); lay.addWidget(bar); lay.addWidget(canvas); mw.setCentralWidget(c)
root=QgsProject.instance().layerTreeRoot(); bridge=QgsLayerTreeMapCanvasBridge(root, canvas)
view=QgsLayerTreeView(); ltm=QgsLayerTreeModel(root); view.setModel(ltm)
mw.resize(1400,900); mw.show()
class Iface:
    def __init__(s): s.active=None; s.handlers=[]
    def mainWindow(s): return mw
    def mapCanvas(s): return canvas
    def mapCanvases(s): return [canvas]
    def messageBar(s): return bar
    def layerTreeView(s): return view
    def activeLayer(s): return s.active
    def setActiveLayer(s,l): s.active=l; return True
    def _menu(s, top, name, act):
        for a in top.actions():
            if a.menu() and a.text()==name: a.menu().addAction(act); return
        top.addMenu(name).addAction(act)
    def addPluginToMenu(s,name,act): s._menu(plugm,name,act)
    def addPluginToVectorMenu(s,name,act): s._menu(vecm,name,act)
    def removePluginMenu(s,name,act): pass
    def removePluginVectorMenu(s,name,act): pass
    def addToolBarIcon(s,act): tb.addAction(act)
    def removeToolBarIcon(s,act): tb.removeAction(act)
    def addDockWidget(s,area,d): mw.addDockWidget(area,d)
    def removeDockWidget(s,d): mw.removeDockWidget(d)
    def registerCustomDropHandler(s,h): s.handlers.append(h)
    def unregisterCustomDropHandler(s,h): pass
    def showAttributeTable(s,l,*a): print("  [attr table]", l.name())
    def openLayoutDesigner(s,l): print("  [designer]", l.name())
iface=Iface(); qu.iface=iface
ok=[]
QgsApplication.messageLog().messageReceived.connect(lambda m,t,l: print('LOG',t,m[:300].replace(chr(10),' '),flush=True) if l>=1 else None)
mod=__import__("owen"); ow=mod.classFactory(iface); ow.initGui()
# Mapa con diseño (2.48.0): estilos, capas intactas, rediseño de un layout, leyenda al reabrir el proyecto y deshacer.
import tempfile
total = good = 0


def check(name, cond, extra=""):
    global total, good
    total += 1
    good += bool(cond)
    print("OK" if cond else "MAL", name, extra if not cond else "")


def poly(name, x0, y0, step, crs="EPSG:4326"):
    lyr = QgsVectorLayer("Polygon?crs=%s&field=NOMGEO:string&field=POBTOT:double" % crs, name, "memory")
    fs = []
    for i in range(6):
        g = QgsFeature(lyr.fields())
        x, y = x0 + step * (i % 3), y0 + step * (i // 3)
        g.setGeometry(QgsGeometry.fromRect(QgsRectangle(x, y, x + step, y + step)))
        g.setAttributes(["Municipio %d" % i, 1000.5 * (i + 1) ** 3])
        fs.append(g)
    lyr.dataProvider().addFeatures(fs)
    lyr.updateExtents()
    return lyr


def style_xml(lyr):
    s = QgsMapLayerStyle()
    s.readFromLayer(lyr)
    # QGIS cambia solo trimtrailingzeroes al dibujar un mapa con estilos propios: no afecta a la capa
    return "\n".join(ln for ln in s.xmlData().splitlines() if "<labelFormat" not in ln)


def labels(lay):
    legend = next(i for i in lay.items() if isinstance(i, QgsLayoutItemLegend))
    out = []
    for node in legend.model().rootGroup().findLayers():
        out += [n.data(Qt.ItemDataRole.DisplayRole if hasattr(Qt, "ItemDataRole") else Qt.DisplayRole)
                for n in legend.model().layerLegendNodes(node)]
    return out


def export(lay, path):
    s = QgsLayoutExporter.ImageExportSettings()
    s.dpi = 60
    return QgsLayoutExporter(lay).exportToImage(path, s) == QgsLayoutExporter.Success


def go():
    try:
        tmp = tempfile.mkdtemp()
        P = QgsProject.instance()
        P.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
        big = poly("poblacion_municipal", -106.0, 19.0, 2.0)
        path = os.path.join(tmp, "datos.gpkg")
        o = QgsVectorFileWriter.SaveVectorOptions()
        o.driverName = "GPKG"
        QgsVectorFileWriter.writeAsVectorFormatV3(big, path, P.transformContext(), o)
        lyr = QgsVectorLayer(path, "poblacion_municipal", "ogr")
        P.addMapLayer(lyr)
        canvas.setDestinationCrs(P.crs())
        canvas.setExtent(QgsRectangle(-108, 17, -98, 25))
        T = ow.get_tools()
        R = T.registry
        from owen.core import teach
        teach.LANG[0] = "es"
        LM = P.layoutManager()
        R.execute("set_graduated_style", {"layer": lyr.name(), "field": "POBTOT"})
        before, n = style_xml(lyr), len(P.mapLayers())
        for style in ("claro", "oscuro", "atlas"):
            for size in ("carta", "cuadrado", "historia", "presentacion"):
                r = R.execute("design_map", {"title": "Prueba %s %s" % (style, size), "style": style, "size": size})
                lay = LM.layoutByName(r["layout"])
                page = lay.pageCollection().pages()[0].pageSize()
                inside = all(i.pagePositionWithUnits().x() >= -0.1 and i.pagePositionWithUnits().y() >= -0.1 and
                             i.pagePositionWithUnits().x() + i.sizeWithUnits().width() <= page.width() + 0.6 and
                             i.pagePositionWithUnits().y() + i.sizeWithUnits().height() <= page.height() + 0.6
                             for i in lay.items() if isinstance(i, QgsLayoutItem) and
                             not isinstance(i, QgsLayoutItemPage))
                check("todo dentro de la hoja: %s %s" % (style, size), inside)
                check("exporta: %s %s" % (style, size), export(lay, os.path.join(tmp, "%s_%s.png" % (style, size))))
        check("las capas del proyecto no cambian", style_xml(lyr) == before)
        lay = LM.layoutByName("Prueba claro carta")
        check("clases con números legibles", any(" – " in str(x) and "." not in str(x) for x in labels(lay)), labels(lay))
        rv = R.execute("review_map", {"layout": lay.name()})
        missing = [i for i in rv["issues"] if i.get("nivel") == "falta" or i.get("level") == "falta"]
        check("el revisor no encuentra faltantes", not missing, missing)
        # rediseñar uno hecho a mano: conserva título, fuente y encuadre, y no lo toca
        R.execute("create_layout", {"name": "Viejo"})
        first = next(i for i in LM.layoutByName("Viejo").items() if isinstance(i, QgsLayoutItemMap))
        box = first.extent()
        check("el mapa nuevo no sale en blanco", box.isFinite() and box.contains(QgsRectangle(-108, 17, -98, 25)) and
              abs(first.sizeWithUnits().height() - 195.9) < 0.5, (box.toString(), first.sizeWithUnits().height()))
        R.execute("add_layout_label", {"text": "Mi título", "layout": "Viejo", "item_id": "Título"})
        R.execute("add_layout_label", {"text": "Fuente: Censo 2020", "layout": "Viejo", "font_size": 8})
        R.execute("add_layout_scalebar", {"layout": "Viejo"})
        bar = next(i for i in LM.layoutByName("Viejo").items() if isinstance(i, QgsLayoutItemScaleBar))
        check("la barra dice km", bar.unitLabel().strip() == "km", bar.unitLabel())
        count = len(LM.layoutByName("Viejo").items())
        r = R.execute("design_map", {"layout": "Viejo", "style": "oscuro"})
        texts = [i.text() for i in LM.layoutByName(r["layout"]).items() if isinstance(i, QgsLayoutItemLabel)]
        check("rediseño: título y fuente", "Mi título" in texts and "Fuente: Censo 2020." in texts, texts)
        check("rediseño: el original sigue igual", len(LM.layoutByName("Viejo").items()) == count)
        T._undo[-1][1]()
        check("deshacer quita el mapa", LM.layoutByName(r["layout"]) is None)
        # color pedido por la persona
        zones = poly("zonas", -104.0, 20.0, 0.5)
        P.addMapLayer(zones)
        R.execute("set_layer_color", {"layer": "zonas", "color": "rojo"})
        r = R.execute("design_map", {"title": "Con rojo", "layers": ["zonas"]})
        check("respeta el color pedido", "zonas" not in r["message"], r["message"])
        R.execute("thematic_maps", {"layers": ["zonas"]})
        check("mapas temáticos", LM.layoutByName("Mapa - zonas") is not None)
        # reabrir el proyecto: la leyenda conserva los estilos del mapa
        want = labels(LM.layoutByName("Prueba claro carta"))
        P.write(os.path.join(tmp, "p.qgz"))
        P.clear()
        P.read(os.path.join(tmp, "p.qgz"))
        lay = P.layoutManager().layoutByName("Prueba claro carta")
        export(lay, os.path.join(tmp, "otra.png"))
        check("leyenda igual al reabrir", labels(lay) == want, labels(lay))
    except Exception:
        traceback.print_exc()
    print("RESULTADO %d / %d" % (good, total))
    app.quit()


QTimer.singleShot(500, go)
app.exec()
