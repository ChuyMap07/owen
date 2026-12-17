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
# Censo (B3) sin Internet: ZIP del Censo y Marco Geoestadístico falsos de Colima; une, colorea y reporta.
def go():
    try:
        import io, zipfile, shutil
        from osgeo import ogr, osr
        from owen.core import settings, censo, marco
        root="/tmp/censo_dl"; shutil.rmtree(root, ignore_errors=True); settings.set_download_dir(root)
        mf=os.path.join(root, marco.FOLDER, "MG_2025", marco.state("06")["slug"]); os.makedirs(mf)
        open(os.path.join(mf, marco.README),"w",encoding="utf-8").write("Marco Geoestadístico — Colima\nProducto: Marco Geoestadístico 2025\nEntidad: 06\nUPC: 1\n")
        srs=osr.SpatialReference(); srs.ImportFromEPSG(6372)
        def shp(name, gtype, feats):
            ds=ogr.GetDriverByName("ESRI Shapefile").CreateDataSource(os.path.join(mf,name))
            l=ds.CreateLayer(name[:-4], srs, gtype); l.CreateField(ogr.FieldDefn("CVEGEO", ogr.OFTString)); l.CreateField(ogr.FieldDefn("NOMGEO", ogr.OFTString))
            for cve, nom, wkt in feats:
                f=ogr.Feature(l.GetLayerDefn()); f.SetField("CVEGEO",cve); f.SetField("NOMGEO",nom); f.SetGeometry(ogr.CreateGeometryFromWkt(wkt)); l.CreateFeature(f)
            ds=None
        sq=lambda x,y,s: "POLYGON((%d %d,%d %d,%d %d,%d %d,%d %d))"%(x,y,x+s,y,x+s,y+s,x,y+s,x,y)
        shp("06mun.shp", ogr.wkbPolygon, [("06002","Colima",sq(2400000,800000,10000)),("06001","Armería",sq(2380000,800000,20000)),("06011","Nuevo",sq(2420000,800000,5000))])
        shp("06l.shp", ogr.wkbPolygon, [("060020001","Colima",sq(2402000,802000,3000))])
        shp("06lpr.shp", ogr.wkbPoint, [("060020010","El Chanal","POINT(2405000 805000)")])
        csvt=("\ufeffENTIDAD,NOM_ENT,MUN,NOM_MUN,LOC,NOM_LOC,POBTOT,POBFEM,P_3YMAS,P3YM_HLI,GRAPROES,TVIVPARHAB,VPH_AGUAFV\n"
              "06,Colima,000,Total,0000,Total,731391,371040,700000,3000,10.4,200000,900\n"
              "06,Colima,001,Armería,0000,Total del Municipio,28000,14000,27000,100,8.9,8000,300\n"
              "06,Colima,002,Colima,0000,Total del Municipio,157048,80000,150000,500,11.6,45000,100\n"
              "06,Colima,002,Colima,0001,Colima,137383,70000,130000,400,12.0,40000,50\n"
              "06,Colima,002,Colima,0010,El Chanal,*,*,*,*,*,*,*\n")
        zp=censo.zip_path(root, censo.CENSUSES[0], "municipios", "06"); os.makedirs(os.path.dirname(zp), exist_ok=True)
        with zipfile.ZipFile(zp,"w") as z: z.writestr("iter_06_cpv2020/conjunto_de_datos/conjunto_de_datos_iter_06CSV20.csv", csvt.encode())
        R=ow.get_tools().registry
        r=R.execute("download_census",{"states":["Colima"],"variables":["población indígena","viviendas sin agua"]})
        print("OK",r["message"])
        P=QgsProject.instance()
        lyr=P.mapLayer(r["layers"][0]); print("   capa:", lyr.name(), lyr.featureCount(), lyr.crs().authid(), type(lyr.renderer()).__name__, getattr(lyr.renderer(),"classAttribute",lambda:"")())
        for f in lyr.getFeatures(): print("   ", f["CVEGEO"], f["NOMBRE"], f["POBTOT"], f["PCT_P3YM_HLI"], f["PCT_VPH_AGUAFV"], f["DENS"])
        print("   alias:", lyr.fields().field("PCT_VPH_AGUAFV").alias())
        r=R.execute("download_census",{"states":["Colima"],"variables":["población indígena","viviendas sin agua"]})
        print("OK repetida, capas en el proyecto:", [l.name() for l in P.mapLayers().values()])
        r=R.execute("download_census",{"states":["06"],"level":"localidades"})
        print("OK",r["message"])
        for lid in r["layers"]:
            l=P.mapLayer(lid); print("   ", l.name(), l.featureCount(), [ (f["CVEGEO"], f["POBTOT"]) for f in l.getFeatures()])
        print("OK lista:", R.execute("list_census_downloads",{})["message"])
        print("OK general:", R.execute("download_data",{"source":"censo","codes":["Colima"],"themes":["escolaridad"]})["message"].splitlines()[0])
        try: R.execute("download_census",{})
        except Exception as e: print("OK error claro:", e)
        ctx=ow.get_tools().project_context() if hasattr(ow.get_tools(),"project_context") else ""
        print("OK contexto:", [l for l in ctx.splitlines() if "Censo" in l])
    except Exception:
        traceback.print_exc()
    app.quit()
QTimer.singleShot(500,go); app.exec()
