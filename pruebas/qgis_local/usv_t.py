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
# Uso del suelo y vegetación (2.35.0) sin Internet: capa nacional falsa en Albers ITRF92 (como la de INEGI) y Marco
# falso de Colima; recorte por carta 1:250 000, 1:50 000, estado y área.
def go():
    try:
        import shutil
        from osgeo import ogr, osr
        from owen.core import settings, usv, marco
        root="/tmp/usv_dl"; shutil.rmtree(root, ignore_errors=True); settings.set_download_dir(root)
        nf=os.path.join(root, usv.FOLDER, "Serie_VIII", "nacional"); os.makedirs(nf)
        alb=osr.SpatialReference(); alb.ImportFromWkt('PROJCS["Albers_Equal_Area_ITRF92",GEOGCS["GCS_ITRF_1992",DATUM["D_ITRF_1992",SPHEROID["GRS_1980",6378137.0,298.257222101]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],PROJECTION["Albers"],PARAMETER["False_Easting",2500000.0],PARAMETER["False_Northing",0.0],PARAMETER["central_meridian",-102.0],PARAMETER["Standard_Parallel_1",17.5],PARAMETER["Standard_Parallel_2",29.5],PARAMETER["latitude_of_origin",12.0],UNIT["Meter",1.0]]')
        ll=osr.SpatialReference(); ll.ImportFromEPSG(4326); ll.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        alb.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        tr=osr.CoordinateTransformation(ll, alb)
        ds=ogr.GetDriverByName("ESRI Shapefile").CreateDataSource(os.path.join(nf,"usv250s8_union.shp"))
        l=ds.CreateLayer("usv250s8_union", alb, ogr.wkbPolygon)
        F=["cve_union","TIP_INFO","Tip_Ecov","Tip_veg","Desveg","Fase_vs","Tipages","Comp","TIP_CUL1","TIP_CUL2"]
        for f in F:
            fd=ogr.FieldDefn(f, ogr.OFTString); fd.SetWidth(254); l.CreateField(fd)
        recs=[{"cve_union":"BQ","Tip_Ecov":"Bosque de encino","Tip_veg":"Bosque de encino","Desveg":"Primaria"},
              {"cve_union":"TA","Tipages":"Temporal","TIP_CUL1":"Anual","TIP_CUL2":"Ninguno"},
              {"cve_union":"VSA/SBC","Tip_Ecov":"Selva caducifolia","Tip_veg":"Selva baja caducifolia","Desveg":"Secundaria","Fase_vs":"Arbórea"},
              {"cve_union":"H2O","TIP_INFO":"Complementaria"}]
        k=0
        for i in range(16):
            for j in range(10):
                x0=-105.0+i*0.2; y0=18.0+j*0.2
                g=ogr.CreateGeometryFromWkt("POLYGON((%f %f,%f %f,%f %f,%f %f,%f %f))"%(x0,y0,x0+0.2,y0,x0+0.2,y0+0.2,x0,y0+0.2,x0,y0))
                g.Transform(tr)
                f=ogr.Feature(l.GetLayerDefn()); r=recs[k%4]; k+=1
                for a in F: f.SetField(a, r.get(a,"No aplicable"))
                f.SetGeometry(g); l.CreateFeature(f)
        ds=None
        mf=os.path.join(root, marco.FOLDER, "MG_2025", marco.state("06")["slug"]); os.makedirs(mf)
        open(os.path.join(mf, marco.README),"w",encoding="utf-8").write("Marco Geoestadístico — Colima\nProducto: MG 2025\nEntidad: 06\nUPC: 1\n")
        s6372=osr.SpatialReference(); s6372.ImportFromEPSG(6372); s6372.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        t2=osr.CoordinateTransformation(ll, s6372)
        d2=ogr.GetDriverByName("ESRI Shapefile").CreateDataSource(os.path.join(mf,"06ent.shp"))
        l2=d2.CreateLayer("06ent", s6372, ogr.wkbPolygon); l2.CreateField(ogr.FieldDefn("CVEGEO", ogr.OFTString))
        g=ogr.CreateGeometryFromWkt("POLYGON((-104.6 18.7,-103.5 18.7,-103.5 19.5,-104.6 19.5,-104.6 18.7))"); g.Transform(t2)
        f=ogr.Feature(l2.GetLayerDefn()); f.SetField("CVEGEO","06"); f.SetGeometry(g); l2.CreateFeature(f); d2=None
        def _sin_red(*a, **k): raise usv.UsvError("sin Internet en la prueba")
        usv.latest = _sin_red                  # la prueba no consulta INEGI: usa la serie ya «descargada»
        R=ow.get_tools().registry; P=QgsProject.instance()
        for args in ({"codes":["E13-3"]}, {"state":"Colima"}, {"codes":["E13B35"]}):
            try:
                r=R.execute("download_land_use", args); print("OK", args); print(r["message"])
                for lid in r["layers"]:
                    lyr=P.mapLayer(lid); print("   ", lyr.name(), lyr.featureCount(), lyr.crs().authid(), type(lyr.renderer()).__name__, [c.label() for c in lyr.renderer().categories()], lyr.extent().toString(0))
            except Exception as e:
                traceback.print_exc()
        # área: capa en memoria (un polígono en grados)
        a=QgsVectorLayer("Polygon?crs=EPSG:4326","Área de estudio","memory"); P.addMapLayer(a)
        ft=QgsFeature(); ft.setGeometry(QgsGeometry.fromWkt("POLYGON((-104.3 19.0,-104.0 19.0,-104.0 19.3,-104.3 19.0))")); a.dataProvider().addFeatures([ft])
        r=R.execute("download_land_use", {"area":"Área de estudio"}); print("OK área:", r["message"].splitlines()[1][:200])
        r=R.execute("download_land_use", {"codes":["E13-3"]}); print("OK repetido, capas:", len(P.mapLayers()))
        print("OK lista:", R.execute("list_land_use_downloads",{})["message"])
        print("OK general:", R.execute("download_data",{"source":"uso de suelo","options":{"state":"Colima"}})["message"].splitlines()[0])
        try: R.execute("download_land_use",{"codes":["X99"]})
        except Exception as e: print("OK error claro:", e)
        ctx=ow.get_tools().project_context(); print("OK contexto:", [x for x in ctx.splitlines() if "Uso del suelo" in x])
    except Exception:
        traceback.print_exc()
    app.quit()
QTimer.singleShot(500,go); app.exec()
