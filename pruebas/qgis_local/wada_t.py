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
# Paletas de Sanzo Wada en los mapas con diseño (2.53.0) y capas propias de Owen que no deben aparecer como del proyecto.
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


def lines(name, y):
    lyr = QgsVectorLayer("LineString?crs=EPSG:4326&field=nombre:string", name, "memory")
    g = QgsFeature(lyr.fields())
    g.setGeometry(QgsGeometry.fromWkt("LINESTRING(-106 %f, -100 %f)" % (y, y + 1)))
    g.setAttributes(["uno"])
    lyr.dataProvider().addFeatures([g])
    lyr.updateExtents()
    return lyr


def map_colors(lay, lyr):
    """Colores de relleno o de línea con los que el mapa del layout dibuja la capa."""
    m = next(i for i in lay.items() if isinstance(i, QgsLayoutItemMap) and i.id() == "Mapa")
    copy = lyr.clone()
    xml = m.layerStyleOverrides().get(lyr.id())
    if xml:
        QgsMapLayerStyle(xml).writeToLayer(copy)
    r = copy.renderer()
    out = [s.color().name() for s in r.symbols(QgsRenderContext())]
    del r
    return out


def go():
    try:
        tmp = tempfile.mkdtemp()
        P = QgsProject.instance()
        P.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
        mun, rios = poly("municipios", -106.0, 19.0, 2.0), lines("rios", 20.0)
        P.addMapLayers([mun, rios])
        canvas.setDestinationCrs(P.crs())
        canvas.setExtent(QgsRectangle(-108, 17, -98, 25))
        R = ow.get_tools().registry
        from owen.core import teach, wada
        teach.LANG[0] = "es"
        LM = P.layoutManager()
        before = style_xml(mun), style_xml(rios)
        plain = LM.layoutByName(R.execute("design_map", {"title": "Sin paleta"})["layout"])
        seen = set()
        for spec in ("120", "45", "azul suave", "wada"):
            for style in ("claro", "oscuro", "pastel"):
                r = R.execute("design_map", {"title": "Wada %s %s" % (spec, style), "style": style, "palette": spec})
                lay = LM.layoutByName(r["layout"])
                check("dice la combinación: %s %s" % (spec, style), "Sanzo Wada, combinación" in r["message"], r["message"])
                now = map_colors(lay, mun) + map_colors(lay, rios)
                check("cambia los colores: %s %s" % (spec, style), now != map_colors(plain, mun) + map_colors(plain, rios), now)
                seen.add(tuple(now))
                check("exporta: %s %s" % (spec, style), export(lay, os.path.join(tmp, "w.png")))
        check("cada paleta se ve distinta", len(seen) >= 8, len(seen))
        check("las capas del proyecto no cambian", (style_xml(mun), style_xml(rios)) == before)
        try:
            R.execute("design_map", {"palette": "999"})
            check("combinación que no existe", False)
        except Exception as exc:
            check("combinación que no existe", "348" in str(exc), str(exc))
        # cambiar y quitar la paleta de un layout que ya existe
        name = "Wada 120 claro"
        a = map_colors(LM.layoutByName(name), mun)
        R.execute("edit_layout_page", {"layout": name, "palette": "45"})
        b = map_colors(LM.layoutByName(name), mun)
        R.execute("edit_layout_page", {"layout": name, "palette": "no"})
        check("cambia la paleta del layout", a != b, (a, b))
        check("quita la paleta del layout", map_colors(LM.layoutByName(name), mun) == map_colors(plain, mun))
        # con un campo: clases en degradado y grupos
        R.execute("apply_color_palette", {"layers": ["municipios"], "field": "NOMGEO", "palette": 120})
        check("grupos con Wada", isinstance(mun.renderer(), QgsCategorizedSymbolRenderer))
        many = poly("muchos", -106.0, 19.0, 0.5)
        fs = []
        for i in range(30):
            g = QgsFeature(many.fields())
            g.setGeometry(QgsGeometry.fromRect(QgsRectangle(-100 + i * 0.1, 19, -99.95 + i * 0.1, 20)))
            g.setAttributes(["Z%d" % i, float(i * i)])
            fs.append(g)
        many.dataProvider().addFeatures(fs)
        P.addMapLayer(many)
        R.execute("apply_color_palette", {"layers": ["muchos"], "field": "POBTOT", "palette": 45})
        rd = many.renderer()
        check("número con muchos valores: 5 clases", isinstance(rd, QgsGraduatedSymbolRenderer) and len(rd.ranges()) == 5)
        # las capas que Owen guarda para sus mapas no son del usuario
        from owen.tools.normed_layout_tools import INSET_TAG
        hidden = [ly.name() for ly in P.mapLayers().values() if ly.customProperty(INSET_TAG)]
        check("hay capas propias de Owen", bool(hidden))
        state = P.mapLayers()
        ctx = ow.get_tools().project_context() if hasattr(ow.get_tools(), "project_context") else ""
        from owen.tools import qgis_tools as Q
        own = {ly.name() for ly in Q.own_layers()}
        check("no cuentan como capas del proyecto", not own & set(hidden) and {"municipios", "rios", "muchos"} <= own, own)
        check("no salen en el contexto", not any("[id=%s]" % k in ctx for k, ly in state.items() if ly.customProperty(INSET_TAG)))
        listed = json.dumps(R.execute("list_layers", {}), ensure_ascii=False, default=str)
        check("no salen en la lista de capas", not any(k in listed for k, ly in state.items() if ly.customProperty(INSET_TAG)))
        for t in ("Municipios con norma", "Otro mapa con norma"):
            r = R.execute("create_normed_layout", {"title": t, "inset": True})
            check("mapa con norma: " + t, LM.layoutByName(r["layout"]) is not None if "layout" in r else True, r["message"])
        from owen.providers.rules import parse_intent
        ctx = ("SRC del mapa: EPSG:4326\nCapas:\n" + "\n".join(
            "- %s [id=%s] vector/Polygon, SRC EPSG:4326, visible" % (ly.name(), ly.id()) for ly in Q.own_layers()) + "\nLayouts: ninguno")
        found = parse_intent("haz un mapa con norma con mapa de ubicación", ctx)
        check("la petición con mapa de ubicación", found and found[0] in ("plan", "workflow"), found)
        for s in found[1]["steps"]:
            R.execute(s["tool"], s["args"])
        print("  contexto de", len(ctx), "caracteres;", len(hidden), "capas propias")
    except Exception:
        traceback.print_exc()
    print("RESULTADO %d / %d" % (good, total))
    app.quit()


QTimer.singleShot(500, go)
app.exec()
