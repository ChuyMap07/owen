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
# Página SSN de Fuentes de datos (2.41.0) con el RSS simulado. Antes: CONABIO (2.36.0) sin Internet: el geoportal se simula (GeoJSON en EPSG:4326 como el WFS real) y Marco falso de
# Ventana «Fuentes de datos» (2.38.0): INEGI con pestañas (cartas, Marco, Censo, CEM, uso de suelo) y CONABIO aparte.
# Se llena CONABIO y se pulsa Descargar con el geoportal simulado; se revisan los argumentos de las demás pestañas.
def go():
    try:
        import shutil
        from owen.core import settings
        from owen.tools import ssn_tools as ST
        from owen.ui.sources_dialog import SourcesDialog
        root="/tmp/ssn_dl"; shutil.rmtree(root, ignore_errors=True); os.makedirs(root); settings.set_download_dir(root)
        items="".join("<item><title>%s, %s</title><description>Fecha: 2026-12-1%d 0%d:10:00 Lat/Lon: %s/%s Profundidad: %s km</description></item>" % (m,ref,i,i,la,lo,p)
            for i,(m,ref,la,lo,p) in enumerate([("4.1","12 km al SUR de PINOTEPA NACIONAL, OAX",16.2,-98.0,16),("3.8","30 km al SUROESTE de ACAPULCO, GRO",16.7,-100.0,22),("5.0","80 km al SUR de SALINA CRUZ, OAX",15.4,-95.2,40),("4.4","20 km al NORTE de CD HIDALGO, CHIS",14.9,-92.2,90)]))
        ST._get = lambda url, timeout=90, tries=4: ("<rss><channel>%s</channel></rss>" % items).encode()
        d=SourcesDialog(ow.get_tools(), mw); d.resize(1000,720); d.show()
        names=[d.nav.item(i).text().replace("\n"," |") for i in range(d.nav.count())]
        print("OK menú:", names)
        mx=d.mx
        w=mx.w["ssn"]
        w["kind"].setCurrentIndex([w["kind"].itemData(i) for i in range(w["kind"].count())].index("recientes"))
        print("OK args:", mx._args("ssn"))
        w["zone"].setText("Oaxaca, Guerrero"); w["mag"].setText("4"); print("OK args2:", mx._args("ssn"))
        w["map"].setCurrentIndex(1)
        mx.download("ssn")
        for _ in range(60):
            app.processEvents(); import time; time.sleep(0.1)
        print("OK status:", w["status"].text()); print("OUT:", w["out"].toPlainText()[:400].replace("\n"," / "))
        print("Capas:", [l.name()+":"+str(l.featureCount()) for l in QgsProject.instance().mapLayers().values()])
        idx=[i for i,n in enumerate(names) if "SSN" in n or "Sism" in n]
        if idx: d.nav.setCurrentRow(idx[0])
        app.processEvents(); d.grab().save("/tmp/fuentes_ssn.png")
    except Exception:
        traceback.print_exc()
    app.quit()
QTimer.singleShot(500,go); app.exec()
