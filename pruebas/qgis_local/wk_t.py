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
        R=ow.get_tools().registry
        mun=QgsVectorLayer("Polygon?crs=EPSG:4326&field=CVE_MUN:string&field=NOMGEO:string&field=POB:integer&field=VIV:integer&field=ESC:integer","municipios","memory"); fs=[]
        import random; random.seed(1)
        for i in range(9):
            x=-99.5+0.1*(i%3); y=19.0+0.1*(i//3)
            g=QgsFeature(mun.fields()); g.setGeometry(QgsGeometry.fromWkt("POLYGON((%f %f,%f %f,%f %f,%f %f,%f %f))"%(x,y,x+0.1,y,x+0.1,y+0.1,x,y+0.1,x,y)))
            g.setAttributes(["%03d"%(i+1),"Municipio %d"%(i+1),random.randint(1000,90000),random.randint(300,20000),random.randint(1,40)]); fs.append(g)
        mun.dataProvider().addFeatures(fs); P.addMapLayer(mun)
        loc=QgsVectorLayer("Point?crs=EPSG:4326&field=NOM_LOC:string&field=POB:integer&field=CVE_MUN:string","localidades","memory"); fs=[]
        for i in range(40):
            g=QgsFeature(loc.fields()); g.setGeometry(QgsGeometry.fromWkt("POINT(%f %f)"%(-99.5+0.3*random.random(),19.0+0.3*random.random())))
            g.setAttributes(["Loc %d"%(i%35), random.choice([None,500,7000,12000,300]) if i%7==0 else random.randint(50,20000), "%03d"%random.randint(1,9)]); fs.append(g)
        loc.dataProvider().addFeatures(fs); P.addMapLayer(loc)
        car=QgsVectorLayer("LineString?crs=EPSG:4326","carreteras","memory"); g=QgsFeature(); g.setGeometry(QgsGeometry.fromWkt("LINESTRING(-99.5 19.05,-99.2 19.25)")); car.dataProvider().addFeatures([g]); P.addMapLayer(car)
        os.makedirs("/tmp/datos/sub",exist_ok=True)
        QgsVectorFileWriter.writeAsVectorFormatV3(mun,"/tmp/datos/municipios.shp",P.transformContext(),QgsVectorFileWriter.SaveVectorOptions())
        o=QgsVectorFileWriter.SaveVectorOptions(); o.driverName="GPKG"; QgsVectorFileWriter.writeAsVectorFormatV3(loc,"/tmp/datos/sub/loc.gpkg",P.transformContext(),o)
        import shutil; shutil.copy("/tmp/mde_t.tif","/tmp/datos/mde.tif")
        P.setEllipsoid("EPSG:7019")
        # Una base desechable de PostGIS sólo cuando se ha configurado explícitamente.
        if os.environ.get("OWEN_POSTGIS_TEST"):
            from qgis.core import QgsProviderRegistry
            md = QgsProviderRegistry.instance().providerMetadata("postgres")
            c = md.createConnection(os.environ["OWEN_POSTGIS_TEST"], {"saveUsername": True, "savePassword": True})
            md.saveConnection(c, "clase")
        tests=[("make_output_folder",{"name":"/tmp/res_owen","subfolders":"vectores, rasters, mapas"}),
          ("terrain_ruggedness",{"dem":"mde"}),
          ("convert_geometry",{"layer":"carreteras","to":"puntos"}),("convert_geometry",{"layer":"carreteras","to":"puntos","method":"intervalo","distance":0.05}),
          ("convert_geometry",{"layer":"localidades","to":"poligonos","field":"CVE_MUN"}),("convert_geometry",{"layer":"localidades","to":"poligonos"}),
          ("voronoi_polygons",{"layer":"localidades","clip":"municipios"}),
          ("polygon_areas",{"layer":"municipios"}),("polygon_areas",{"layer":"todas","units":"km2"}),
          ("find_empty_values",{"layer":"localidades"}),("remove_duplicates",{"layer":"localidades","fields":["NOM_LOC"]}),
          ("stats_by_polygon",{"layer":"localidades","polygons":"municipios","fields":["POB"]}),("stats_by_polygon",{"layer":"localidades","polygons":"municipios"}),
          ("density_map",{"layer":"municipios","field":"POB"}),
          ("bivariate_map",{"layer":"municipios","field1":"POB","field2":"densidad"}),
          ("multivariate_map",{"layer":"municipios","fields":["POB","VIV","ESC"]}),("multivariate_map",{"layer":"municipios","fields":["POB","VIV"],"method":"graficos"}),
          ("create_atlas",{"layer":"municipios","export":True,"folder":"/tmp/atlas"}),
          ("create_atlas",{"layer":"municipios","export":True,"single_pdf":True,"folder":"/tmp/atlas1"}),
          
          ("batch_process",{"operation":"buffer","layers":"localidades, carreteras","distance":500}),
          ("batch_process",{"operation":"reproject","crs":"EPSG:32614"}),
          ("batch_process",{"operation":"export","path":"/tmp/todo.gpkg"}),
          ("batch_process",{"operation":"check"}),("batch_process",{"operation":"areas"}),
          ("write_pyqgis_script",{"task":"cargue todas las capas de una carpeta","folder":"/tmp/datos"}),
          ("write_pyqgis_script",{"task":"calcula el área de todos los polígonos"}),
          ("write_pyqgis_script",{"task":"análisis completo sin intervención encadenando algoritmos"}),
          ("import_to_postgis",{"layer":"municipios"}),("import_to_postgis",{"layer":"localidades"}),
          ("run_postgis_sql",{"sql":"CREATE TABLE IF NOT EXISTS pozos (id serial primary key, nombre text, geom geometry(Point,4326))"}),
          ("run_postgis_sql",{"sql":"CREATE INDEX IF NOT EXISTS pozos_gix ON pozos USING GIST (geom)"}),
          ("run_postgis_sql",{"sql":"SELECT m.nomgeo, count(l.*) AS n FROM municipios m JOIN localidades l ON ST_Intersects(m.geom, l.geom) GROUP BY m.nomgeo ORDER BY n DESC"}),
          ("run_postgis_sql",{"sql":"SELECT id, nomgeo, ST_Area(geom::geography)/1e6 AS km2, geom FROM municipios"}),
          ("run_postgis_sql",{"sql":"SELECT id, ST_Buffer(geom::geography, 1000)::geometry AS geom FROM localidades","name":"buffer 1 km"}),
          ("run_postgis_sql",{"sql":"SELECT count(*) FROM municipios WHERE NOT ST_IsValid(geom)"}),
          ("run_postgis_sql",{"sql":"UPDATE municipios SET pob = pob + 1 WHERE cve_mun='001'"}),
          ]
        for n,a in tests:
            if n in ("import_to_postgis", "run_postgis_sql") and not os.environ.get("OWEN_POSTGIS_TEST"):
                print("PostGIS opcional sin configurar", n)
                continue
            try: res=R.execute(n,a); print("OK",n,res["message"][:420].replace("\n"," | ")); open("/tmp/allmsgs.txt","a").write(json.dumps(res["message"])+"\n")
            except Exception as e: traceback.print_exc(); print("ERR",n,e)
        print(os.listdir("/tmp/atlas")[:4], os.listdir("/tmp/atlas1"), os.listdir("/tmp/res_owen")[:12])
    except Exception: traceback.print_exc()
    app.quit()
QTimer.singleShot(200, go)
app.exec()
