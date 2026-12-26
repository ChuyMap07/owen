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
        r=QgsVectorLayer("LineString?crs=EPSG:32614&field=nombre:string","rios","memory"); feats=[]
        for w in ["LINESTRING(502500 2106000,504000 2104000)","LINESTRING(505500 2106000,504000 2104000)","LINESTRING(504000 2104000,504000 2102500)","LINESTRING(502800 2103000,504000 2102500)","LINESTRING(504000 2102500,504100 2100600)"]:
            g=QgsFeature(r.fields()); g.setGeometry(QgsGeometry.fromWkt(w)); feats.append(g)
        r.dataProvider().addFeatures(feats); P.addMapLayer(r)
        os.makedirs("/tmp/ls/LC08_L2SP_026046_20230115_02_T1",exist_ok=True)
        veg=(np.hypot(X-503000,Y-2104000)<1500); wat=(np.hypot(X-506500,Y-2102000)<600); urb=(np.abs(X-501000)<500)&(np.abs(Y-2101500)<500)
        def refl(b,year):
            base={1:.08,2:.07,3:.09,4:.12,5:.25,6:.28,7:.2}[b]
            a=np.full(X.shape,base)
            v=veg if year==2015 else veg&(X<503300)
            if b==4: a[v]=.04; a[wat]=.03; a[urb]=.18
            if b==5: a[v]=.45; a[wat]=.02; a[urb]=.2
            if b==3: a[v]=.07; a[wat]=.06; a[urb]=.15
            if b==6: a[v]=.18; a[wat]=.01; a[urb]=.32
            if b==7: a[urb]=.3; a[wat]=.01
            return a+np.random.default_rng(b).normal(0,.005,X.shape)
        s=osr.SpatialReference(); s.ImportFromEPSG(32614)
        def wr(path,arrs,dt):
            d=gdal.GetDriverByName("GTiff").Create(path,nx,ny,len(arrs),dt); d.SetGeoTransform((x0,px,0,y1,0,-px)); d.SetProjection(s.ExportToWkt())
            for i,a in enumerate(arrs): d.GetRasterBand(i+1).WriteArray(a)
            if len(arrs)==7:
                for i in range(1,8): d.GetRasterBand(i).SetScale(0.0001)
            d=None
        for b in range(1,8):
            wr("/tmp/ls/LC08_L2SP_026046_20230115_02_T1/LC08_L2SP_026046_20230115_20230125_02_T1_SR_B%d.TIF"%b,[((refl(b,2023)+0.2)/0.0000275).astype("uint16")],gdal.GDT_UInt16)
        wr("/tmp/landsat_2015.tif",[(refl(b,2015)*10000).astype("uint16") for b in range(1,8)],gdal.GDT_UInt16)
        wr("/tmp/landsat_2023.tif",[(refl(b,2023)*10000).astype("uint16") for b in range(1,8)],gdal.GDT_UInt16)
        P.addMapLayer(QgsRasterLayer("/tmp/landsat_2015.tif","landsat_2015")); P.addMapLayer(QgsRasterLayer("/tmp/landsat_2023.tif","landsat_2023"))
        geo=QgsVectorLayer("Polygon?crs=EPSG:32614&field=LITOLOGIA:string","geologia","memory"); fs=[]
        for w,t in [("POLYGON((500000 2100000,504000 2100000,504000 2108000,500000 2108000,500000 2100000))","Lutita-arenisca"),("POLYGON((504000 2100000,508000 2100000,508000 2108000,504000 2108000,504000 2100000))","Granito")]:
            g=QgsFeature(geo.fields()); g.setGeometry(QgsGeometry.fromWkt(w)); g.setAttributes([t]); fs.append(g)
        geo.dataProvider().addFeatures(fs); P.addMapLayer(geo)
        for yr,cl in ((2015,["Bosque","Agricultura"]),(2023,["Agricultura","Agricultura"])):
            u=QgsVectorLayer("Polygon?crs=EPSG:32614&field=USO:string","uso_suelo_%d"%yr,"memory"); fs=[]
            for w,t in [("POLYGON((500000 2100000,504000 2100000,504000 2108000,500000 2108000,500000 2100000))",cl[0]),("POLYGON((504000 2100000,508000 2100000,508000 2108000,504000 2108000,504000 2100000))",cl[1])]:
                g=QgsFeature(u.fields()); g.setGeometry(QgsGeometry.fromWkt(w)); g.setAttributes([t]); fs.append(g)
            u.dataProvider().addFeatures(fs); P.addMapLayer(u)
        R=ow.get_tools().registry
        tests=[("load_landsat",{"folder":"/tmp/ls"}),("band_composite",{"layer":"landsat_2023","bands":"infrarrojo"}),("band_composite",{"layer":"landsat_2023","bands":"4 3 2"}),
               ("spectral_index",{"layer":"landsat_2023"}),("spectral_index",{"layer":"Landsat 8/9 2023-01-15","index":"ndwi"}),("spectral_index",{"layer":"landsat_2023","index":"ndbi"}),("spectral_index",{"layer":"landsat_2023","index":"evi"}),
               ("unsupervised_classification",{"layer":"landsat_2023","classes":5}),
               ("vegetation_change",{"before":"landsat_2015","after":"landsat_2023"}),("vegetation_cover",{"layer":"landsat_2023","area":"cuenca"}),
               ("flood_zones",{"dem":"mde","streams":"rios"}),("proximity_map",{"layer":"rios"}),("proximity_map",{"layer":"rios","distances":"100,300","extent_layer":"cuenca"}),
               ("landslide_susceptibility",{"dem":"mde","geology":"geologia","vegetation":"landsat_2023"}),
               ("landslide_susceptibility",{"dem":"mde","geology":"geologia","vegetation":"uso_suelo_2023"}),
               ("landuse_change",{"before":"uso_suelo_2015","after":"uso_suelo_2023"})]
        for n,a in tests:
            try: res=R.execute(n,a); print("OK",n,res["message"][:700].replace("\n"," | ")); open("/tmp/allmsgs.txt","a").write(json.dumps(res["message"])+"\n")
            except Exception as e: traceback.print_exc(); print("ERR",n,e)
        from qgis.PyQt.QtCore import QSize
        for i,nm in enumerate(["Landsat 8/9 2023-01-15","landsat_2023 (RGB 5-4-3)","Clasificación no supervisada landsat_2023 (5 clases)","Susceptibilidad a inundación (mde)","Susceptibilidad a deslizamientos","Proximidad a rios (m)"]):
            L=P.mapLayersByName(nm)
            if not L: print("no",nm); continue
            ms=QgsMapSettings(); ms.setLayers([L[0]]); ms.setExtent(L[0].extent()); ms.setOutputSize(QSize(300,300)); ms.setDestinationCrs(L[0].crs())
            j=QgsMapRendererSequentialJob(ms); j.start(); j.waitForFinished(); j.renderedImage().save("/tmp/rs_%d.png"%i)
    except Exception: traceback.print_exc()
    app.quit()
QTimer.singleShot(200, go)
app.exec()
