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
iface=Iface(); qu.iface=iface
QgsApplication.messageLog().messageReceived.connect(lambda m,t,l: print('LOG',t,m[:300].replace(chr(10),' '),flush=True) if l>=1 else None)
mod=__import__("owen"); ow=mod.classFactory(iface); ow.initGui()
# Páginas nuevas de «Fuentes de datos» (2.45.1): peligros de México (CENAPRED), censos de otros países, relieve e
# imágenes del mundo y mapas abiertos. Se revisa el menú, los argumentos de cada página y que «Descargar» llame a
# la herramienta del chat (la red se sustituye por un registro falso).
def go():
    n = 0; bad = 0
    def check(name, got, want):
        nonlocal n, bad
        n += 1
        if got == want: print("OK", name, got)
        else: bad += 1; print("MAL", name, got, "!=", want)
    try:
        import shutil
        from owen.core import settings
        from owen.ui.sources_dialog import SourcesDialog
        root="/tmp/fuentes_mundo_dl"; shutil.rmtree(root, ignore_errors=True); os.makedirs(root); settings.set_download_dir(root)
        tools=ow.get_tools()
        area=QgsVectorLayer("Polygon?crs=EPSG:4326","Mi área","memory"); QgsProject.instance().addMapLayer(area); iface.active=area
        d=SourcesDialog(tools, mw); d.resize(1000,760); d.show()
        names=[d.nav.item(i).text().split("\n")[0].strip() for i in range(d.nav.count())]
        from owen.core.i18n import tr
        check("menú", names, [tr(x) for x in ["INEGI","SMN · CONAGUA","SGM","CONABIO","SSN · UNAM","Peligros de México","Otros países",
                              "Censos de otros países","Relieve e imágenes del mundo","Mapas abiertos y biodiversidad"]])
        check("páginas", d.pages.count(), d.nav.count())
        for name in ("download_mx_hazards","download_census_country","download_copernicus_dem","download_worldcover",
                     "download_sentinel2","download_osm","download_biodiversity"):
            check("existe "+name, name in tools.registry.names(), True)
        w=d.world
        w.w["cenapred"]["mun"].setText("Reynosa"); w.w["cenapred"]["state"].setText("Tamaulipas")
        check("cenapred", w._args("cenapred"), ("download_mx_hazards", {"load": True, "themes": ["ciclones","frio","nevadas","granizo","sequia"], "municipality": "Reynosa", "state": "Tamaulipas"}))
        w.w["cenapred"]["area"].setChecked(True)
        check("cenapred área", w._args("cenapred")[1].get("area"), "Mi área")
        cw=w.w["censos"]; cw["country"].setCurrentIndex(cw["country"].findData("cl"))
        check("niveles Chile", [cw["level"].itemData(i) for i in range(cw["level"].count())], ["regiones","comunas","zonas","manzanas"])
        cw["level"].setCurrentIndex(1); cw["code"].setText("13")
        check("censo Chile", w._args("censos"), ("download_census_country", {"country":"cl","level":"comunas","variable":"poblacion","load":True,"code":"13"}))
        mw_=w.w["mundo"]
        check("fechas ocultas", (not mw_["dates"].isHidden()), False)
        mw_["zone"].setText("F14B24"); check("mundo carta", w._args("mundo"), ("download_copernicus_dem", {"load": True, "codes": ["F14B24"]}))
        mw_["zone"].setText("Colima"); check("mundo estado", w._args("mundo")[1], {"load": True, "state": "Colima"})
        mw_["zone"].setText("Costa Rica"); check("mundo país", w._args("mundo")[1], {"load": True, "country": "Costa Rica"})
        mw_["product"].setCurrentIndex(mw_["product"].findData("sentinel2"))
        check("fechas visibles", (not mw_["dates"].isHidden()), True)
        try: w._args("mundo"); check("sentinel sin fecha", "sin error", "error")
        except ValueError as e: check("sentinel sin fecha", "error", "error")
        mw_["start"].setText("2025-01-01"); mw_["cloud"].setText("15")
        check("sentinel", w._args("mundo"), ("download_sentinel2", {"load": True, "country": "Costa Rica", "start": "2025-01-01", "max_cloud": 15.0}))
        ab=w.w["abiertos"]
        for c in ab["themes"]: c.setChecked(c.property("owen_value") in ("calles","escuelas"))
        check("osm", w._args("abiertos"), ("download_osm", {"area":"Mi área","themes":["calles","escuelas"],"load":True}))
        ab["kind"].setCurrentIndex(ab["kind"].findData("gbif")); ab["taxon"].setText("aves"); ab["area"].setChecked(False)
        check("gbif", w._args("abiertos"), ("download_biodiversity", {"source":"gbif","load":True,"taxon":"aves"}))
        check("gbif visibles", (not ab["gbif"].isHidden(), not ab["osm"].isHidden(), not ab["wdpa"].isHidden()), (True, False, False))
        ab["kind"].setCurrentIndex(ab["kind"].findData("wdpa"))
        try: w._args("abiertos"); check("wdpa sin capa", "sin error", "error")
        except ValueError: check("wdpa sin capa", "error", "error")
        wd=QgsVectorLayer("Polygon?crs=EPSG:4326","WDPA_Dec2026","memory"); QgsProject.instance().addMapLayer(wd)
        ab["iso3"].setText("cri")
        check("wdpa", w._args("abiertos"), ("download_biodiversity", {"source":"areas_protegidas","layer":"WDPA_Dec2026","load":True,"country":"CRI"}))
        # «Descargar» llama a la herramienta con el registro (sin red)
        calls=[]
        orig=tools.registry.execute
        tools.registry.execute=lambda t,a: calls.append((t,a)) or {"message":"Listo **falso** "+t}
        try:
            w.download("censos")
        finally:
            tools.registry.execute=orig
        check("descargar llama", calls[:1] and calls[0][0], "download_census_country")
        from owen.core.i18n import tr; check("estado", w.w["censos"]["status"].text(), tr("Listo."))
        for i, key in ((5,"cenapred"),(7,"censos"),(8,"mundo"),(9,"abiertos")):
            d.nav.setCurrentRow(i); app.processEvents(); d.grab().save("/tmp/fuentes_%s.png" % key)
    except Exception:
        traceback.print_exc()
    print("RESULTADO %d / %d" % (n-bad, n))
    app.quit()
QTimer.singleShot(500,go); app.exec()
