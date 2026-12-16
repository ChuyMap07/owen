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
# Plantilla con norma (A2): crea el layout en un proyecto en grados, lo revisa con el revisor y lo exporta.
def go():
    try:
        P=QgsProject.instance(); P.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
        os.makedirs("/tmp/norma/F14B24",exist_ok=True)
        mun=QgsVectorLayer("Polygon?crs=EPSG:4326&field=NOMGEO:string","municipios","memory"); fs=[]
        for i in range(6):
            x=-99.5+0.1*(i%3); y=19.0+0.1*(i//3)
            g=QgsFeature(mun.fields()); g.setGeometry(QgsGeometry.fromWkt("POLYGON((%f %f,%f %f,%f %f,%f %f,%f %f))"%(x,y,x+0.1,y,x+0.1,y+0.1,x,y+0.1,x,y))); g.setAttributes(["M%d"%i]); fs.append(g)
        mun.dataProvider().addFeatures(fs)
        o=QgsVectorFileWriter.SaveVectorOptions(); o.driverName="ESRI Shapefile"
        QgsVectorFileWriter.writeAsVectorFormatV3(mun,"/tmp/norma/F14B24/curva_nivel_l.shp",P.transformContext(),o)
        P.addMapLayer(QgsVectorLayer("/tmp/norma/F14B24/curva_nivel_l.shp","Curvas de nivel F14B24","ogr"))
        P.addMapLayer(mun)
        canvas.setDestinationCrs(P.crs()); canvas.setExtent(QgsRectangle(-99.55,18.95,-99.15,19.25)); canvas.refresh()
        R=ow.get_tools().registry; from owen.core import teach; teach.LANG[0]="es"
        for args in ({"title":"Municipios del área de estudio","author":"Jesús Mora","subtitle":"Práctica 3"},
                     {"layer":"municipios","size":"carta","orientation":"vertical"}):
            r=R.execute("create_normed_layout",args); print("OK",r["message"])
        lays=P.layoutManager().printLayouts()
        for L in lays:
            print(L.name(), sorted((i.id(), type(i).__name__) for i in L.items() if hasattr(i,"id") and i.id()))
            rv=R.execute("review_map",{"layout":L.name()}); print("REVIEW", rv["message"][:600])
            ex=QgsLayoutExporter(L); s=QgsLayoutExporter.ImageExportSettings(); s.dpi=110
            print("export", ex.exportToImage("/tmp/norma/%s.png"%L.name().replace(" ","_"),s))
        ow.get_tools()._undo[-1][1](); print("undo ->", [l.name() for l in P.layoutManager().printLayouts()], len(P.mapLayers()))
    except Exception:
        traceback.print_exc()
    app.quit()
QTimer.singleShot(500,go); app.exec()
