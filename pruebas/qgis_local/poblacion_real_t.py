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
iface=Iface(); qu.iface=iface
ok=[]
QgsApplication.messageLog().messageReceived.connect(lambda m,t,l: print('LOG',t,m[:300].replace(chr(10),' '),flush=True) if l>=1 else None)
mod=__import__("owen"); ow=mod.classFactory(iface); ow.initGui()
# Mapas de población con los datos REALES de resources/censo_mx: los 8 temas + imágenes para revisar.
def go():
    try:
        import shutil
        from owen.core import settings
        root="/tmp/pobreal_dl"; shutil.rmtree(root, ignore_errors=True); settings.set_download_dir(root)
        R=ow.get_tools().registry; P=QgsProject.instance()
        from qgis.core import QgsMapSettings, QgsMapRendererParallelJob
        from qgis.PyQt.QtCore import QSize
        for topic,level in (("poblacion",None),("crecimiento",None),("urbana",None),("indigena",None),("afro",None),("migracion",None),("pea",None),("crecimiento","municipios")):
            for l in list(P.mapLayers().values()): P.removeMapLayer(l.id())
            r=R.execute("make_population_map",{"topic":topic,"level":level} if level else {"topic":topic})
            print("OK", topic, level, r["seconds"], "|", r["message"].replace("\n"," / ")[:600])
            lays=[P.mapLayer(i) for i in r["layers"]]
            ms=QgsMapSettings(); ms.setLayers(lays[::-1]); ms.setDestinationCrs(lays[0].crs())
            ms.setExtent(lays[0].extent().buffered(50000)); ms.setOutputSize(QSize(1200,800))
            job=QgsMapRendererParallelJob(ms); job.start(); job.waitForFinished(); job.renderedImage().save("/tmp/pob_%s_%s.png"%(topic, level or "x"))
        for st in (None,"Jalisco"):
            r=R.execute("make_population_map",{"topic":"piramide","state":st} if st else {"topic":"piramide"})
            print("OK piramide", st, "|", r["message"].replace("\n"," / "))
            shutil.copy(r["image"], "/tmp/pir_%s.png"%(st or "nac"))
    except Exception:
        traceback.print_exc()
    app.quit()
QTimer.singleShot(300, go); app.exec()
