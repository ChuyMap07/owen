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
from qgis.PyQt.QtCore import QTimer
import numpy as np
from osgeo import gdal, osr
def go():
    try:
        P=QgsProject.instance(); P.setCrs(QgsCoordinateReferenceSystem("EPSG:32614"))
        nx=ny=400; px=20.0; x0,y1=500000.0,2108000.0
        xs=x0+px*(np.arange(nx)+0.5); ys=y1-px*(np.arange(ny)+0.5); X,Y=np.meshgrid(xs,ys)
        xc=504000+600*np.sin((Y-2100000)/1500.0)
        z=1400+0.035*(Y-2100000)+0.06*np.abs(X-xc)+60*np.sin((X-500000)/700)*np.cos((Y-2100000)/900)
        dem="/tmp/mde_t.tif"; ds=gdal.GetDriverByName("GTiff").Create(dem,nx,ny,1,gdal.GDT_Float32)
        ds.SetGeoTransform((x0,px,0,y1,0,-px)); s=osr.SpatialReference(); s.ImportFromEPSG(32614); ds.SetProjection(s.ExportToWkt()); ds.GetRasterBand(1).WriteArray(z.astype("float32")); ds=None
        P.addMapLayer(QgsRasterLayer(dem,"mde"))
        cu=QgsVectorLayer("Polygon?crs=EPSG:32614","cuenca","memory"); f=QgsFeature(); f.setGeometry(QgsGeometry.fromWkt("POLYGON((502000 2100500,506000 2100500,506500 2106000,501500 2106500,502000 2100500))")); cu.dataProvider().addFeatures([f]); P.addMapLayer(cu)
        # red: tributarios 1er orden a un colector
        r=QgsVectorLayer("LineString?crs=EPSG:32614&field=nombre:string","rios","memory"); feats=[]
        for w in ["LINESTRING(502500 2106000,504000 2104000)","LINESTRING(505500 2106000,504000 2104000)","LINESTRING(504000 2104000,504000 2102500)","LINESTRING(502800 2103000,504000 2102500)","LINESTRING(504000 2102500,504100 2100600)"]:
            g=QgsFeature(r.fields()); g.setGeometry(QgsGeometry.fromWkt(w)); feats.append(g)
        r.dataProvider().addFeatures(feats); P.addMapLayer(r)
        R=ow.get_tools().registry
        for n,a in [("reclassify_slope",{"dem":"mde"}),("reclassify_slope",{"dem":"mde","breaks":"25"}),("reclassify_slope",{"dem":"mde","breaks":"5,15","unit":"porcentaje"}),
                    ("stream_order",{"layer":"rios","dem":"mde"}),("main_channel",{"layer":"rios","dem":"mde"}),
                    ("basin_morphometry",{"basin":"cuenca","dem":"mde","streams":"rios"}),("hypsometric_curve",{"basin":"cuenca","dem":"mde","interval":50})]:
            try: res=R.execute(n,a); print("OK",n); open("/tmp/allmsgs.txt","a").write(json.dumps(res["message"])+"\n")
            except Exception as e: import traceback; traceback.print_exc(); print("ERR",n,e)
    except Exception: traceback.print_exc()
    app.quit()
QTimer.singleShot(200, go)
app.exec()
