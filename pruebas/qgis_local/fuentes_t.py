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
ok=[]
# CONABIO (2.36.0) sin Internet: el geoportal se simula (GeoJSON en EPSG:4326 como el WFS real) y Marco falso de
# Ventana «Fuentes de datos» (2.38.0): INEGI con pestañas (cartas, Marco, Censo, CEM, uso de suelo) y CONABIO aparte.
# Se llena CONABIO y se pulsa Descargar con el geoportal simulado; se revisan los argumentos de las demás pestañas.
def go():
    try:
        import shutil
        from owen.core import settings
        from owen.tools import conabio_tools as CT
        from owen.ui.sources_dialog import SourcesDialog, SOURCES
        root="/tmp/fuentes_dl"; shutil.rmtree(root, ignore_errors=True); os.makedirs(root); settings.set_download_dir(root)
        box='{"type":"Polygon","coordinates":[[[-103.7,19.4],[-103.5,19.4],[-103.5,19.6],[-103.7,19.6],[-103.7,19.4]]]}'
        CT._get = lambda url, timeout=120: b"<ServiceExceptionReport/>" if "Describe" in url else ('{"type":"FeatureCollection","features":[{"type":"Feature","properties":{"nombre":"Volcan","cat_manejo":"PN","desecon1":"A","desecon4":"B"},"geometry":%s}]}' % box).encode()
        d=SourcesDialog(ow.get_tools(), mw); d.resize(1000,720); d.show()
        print("OK menú:", [d.nav.item(i).text().replace("\n"," |") for i in range(d.nav.count())])
        print("OK pestañas INEGI:", [d.inegi_tabs.tabText(i) for i in range(d.inegi_tabs.count())])
        mx=d.mx
        mx.w["marco"]["states"].setText("Colima y Jalisco"); print("OK marco:", mx._args("marco"))
        mx.w["censo"]["states"].setText("Tamaulipas"); mx.w["censo"]["vars"].setText("población, indígena"); print("OK censo:", mx._args("censo"))
        mx.w["cem"]["zone"].setText("F14B24"); print("OK cem:", mx._args("cem"))
        mx.w["usv"]["zone"].setText("Nuevo León"); print("OK usv:", mx._args("usv"))
        mx.w["cem"]["zone"].setText("")
        try: mx._args("cem")
        except ValueError as e: print("OK sin zona:", e)
        d.nav.setCurrentRow(3)
        mx.w["conabio"]["zone"].setText("E13B35")
        for c in mx.w["conabio"]["themes"]:
            c.setChecked(c.property("owen_value") in ("anp","ramsar"))
        print("OK conabio args:", mx._args("conabio"))
        mx.download("conabio")
        print("OK conabio:", mx.w["conabio"]["status"].text(), "|", mx.w["conabio"]["out"].toPlainText()[:160].replace("\n"," / "))
        mx.show_list({"key":"conabio","list":"list_conabio_downloads"}); print("OK lista:", mx.w["conabio"]["out"].toPlainText()[:120].replace("\n"," / "))
        app.processEvents(); d.grab().save("/tmp/fuentes_conabio.png")
        d.nav.setCurrentRow(0); d.inegi_tabs.setCurrentIndex(2); app.processEvents(); d.grab().save("/tmp/fuentes_censo.png")
    except Exception:
        traceback.print_exc()
    app.quit()
QTimer.singleShot(500,go); app.exec()
