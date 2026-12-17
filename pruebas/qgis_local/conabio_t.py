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
# Colima; por carta 1:50 000 y 1:250 000, estado (filtra las que no lo tocan), área, todo el país y lista.
def go():
    try:
        import shutil
        from osgeo import ogr, osr
        from owen.core import settings, marco
        from owen.tools import conabio_tools as CT
        root="/tmp/conabio_dl"; shutil.rmtree(root, ignore_errors=True); settings.set_download_dir(root)
        mf=os.path.join(root, marco.FOLDER, "MG_2025", marco.state("06")["slug"]); os.makedirs(mf)
        open(os.path.join(mf, marco.README),"w",encoding="utf-8").write("Marco Geoestadístico — Colima\nProducto: MG 2025\nEntidad: 06\nUPC: 1\n")
        ll=osr.SpatialReference(); ll.ImportFromEPSG(4326); ll.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        s6372=osr.SpatialReference(); s6372.ImportFromEPSG(6372); s6372.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        t2=osr.CoordinateTransformation(ll, s6372)
        d2=ogr.GetDriverByName("ESRI Shapefile").CreateDataSource(os.path.join(mf,"06ent.shp"))
        l2=d2.CreateLayer("06ent", s6372, ogr.wkbPolygon); l2.CreateField(ogr.FieldDefn("CVEGEO", ogr.OFTString))
        g=ogr.CreateGeometryFromWkt("POLYGON((-104.6 18.7,-103.5 18.7,-103.5 19.5,-104.6 19.5,-104.6 18.7))"); g.Transform(t2)
        f=ogr.Feature(l2.GetLayerDefn()); f.SetField("CVEGEO","06"); f.SetGeometry(g); l2.CreateFeature(f); d2=None
        def box(x0,y0,x1,y1): return {"type":"Polygon","coordinates":[[[x0,y0],[x1,y0],[x1,y1],[x0,y1],[x0,y0]]]}
        FEATS=[{"type":"Feature","properties":{"nombre":"Volcán de Colima","cat_manejo":"PN","desecon1":"SIERRAS TEMPLADAS","desecon4":"Sierra"},"geometry":box(-103.7,19.4,-103.5,19.6)},
               {"type":"Feature","properties":{"nombre":"Sierra de Manantlán","cat_manejo":"RB","desecon1":"SELVAS CALIDO-SECAS","desecon4":"Selva"},"geometry":box(-104.4,19.4,-103.9,19.7)},
               {"type":"Feature","properties":{"nombre":"Lejos (sólo en el rectángulo)","cat_manejo":"APFF","desecon1":"X","desecon4":"Y"},"geometry":box(-104.79,18.61,-104.75,18.65)}]
        URLS=[]
        def fake_get(url, timeout=120):
            URLS.append(url)
            if "DescribeFeatureType" in url: return b"<ServiceExceptionReport/>"
            return json.dumps({"type":"FeatureCollection","features":FEATS}).encode()
        CT._get = fake_get
        R=ow.get_tools().registry; P=QgsProject.instance()
        for args in ({"themes":["anp"],"codes":["E13B35"]}, {"themes":["áreas naturales protegidas","ecorregiones"],"state":"Colima"},
                     {"themes":["rtp"],"codes":["E13-3"]}, {"themes":["ramsar"],"state":"México"}):
            try:
                r=R.execute("download_conabio", args); print("OK", args); print(r["message"])
                for lid in r["layers"]:
                    lyr=P.mapLayer(lid); print("   ", lyr.name(), lyr.featureCount(), lyr.crs().authid(), type(lyr.renderer()).__name__, [c.label() for c in getattr(lyr.renderer(),"categories",lambda:[])()])
            except Exception:
                traceback.print_exc()
        print("URL ejemplo:", [u for u in URLS if "GetFeature" in u][0][:200])
        a=QgsVectorLayer("Polygon?crs=EPSG:4326","Área de estudio","memory"); P.addMapLayer(a)
        ft=QgsFeature(); ft.setGeometry(QgsGeometry.fromWkt("POLYGON((-104.3 19.3,-104.0 19.3,-104.0 19.5,-104.3 19.5,-104.3 19.3))")); a.dataProvider().addFeatures([ft])
        r=R.execute("download_conabio", {"themes":["anp"],"area":"Área de estudio"}); print("OK área:", r["message"].splitlines()[1])
        n0=len(P.mapLayers()); R.execute("download_conabio", {"themes":["anp"],"state":"Colima"}); print("OK repetido, capas:", n0, len(P.mapLayers()))
        print("OK lista:", R.execute("list_conabio_downloads",{})["message"])
        print("OK general:", R.execute("download_data",{"source":"ANP","themes":["anp"],"options":{"state":"Colima"}})["message"].splitlines()[0])
        for bad in ({"themes":["anp"],"codes":["X99"]}, {"themes":["anp"]}, {"codes":["E13B35"]}):
            try: R.execute("download_conabio",bad); print("MAL sin error", bad)
            except Exception as e: print("OK error claro:", e)
        CT._get = lambda url, timeout=120: b"<ServiceExceptionReport/>" if "Describe" in url else b'{"type":"FeatureCollection","features":[]}'
        r=R.execute("download_conabio", {"themes":["anp"],"codes":["F14B13"]}); print("OK vacío sin error:", r["message"], r["layers"])
        ctx=ow.get_tools().project_context(); print("OK contexto:", [x for x in ctx.splitlines() if "CONABIO" in x])
    except Exception:
        traceback.print_exc()
    app.quit()
QTimer.singleShot(500,go); app.exec()
