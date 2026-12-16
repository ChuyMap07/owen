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
# Mapas de población de México (2.39.0) con datos falsos: 3 estados (cuadros) y 6 municipios en EPSG:6372, tablas
# como las de resources/censo_mx (scripts/build_poblacion_mx.py) y localidades urbanas con coordenadas.
def go():
    try:
        import shutil, csv
        from osgeo import ogr, osr
        from owen.core import settings, poblacion as Pm
        root="/tmp/pob_dl"; shutil.rmtree(root, ignore_errors=True); settings.set_download_dir(root)
        data="/tmp/pob_data"; shutil.rmtree(data, ignore_errors=True); os.makedirs(data)
        s6372=osr.SpatialReference(); s6372.ImportFromEPSG(6372)
        ds=ogr.GetDriverByName("GPKG").CreateDataSource(os.path.join(data, Pm.GEOMETRY))
        def sq(x,y,w): return ogr.CreateGeometryFromWkt("MULTIPOLYGON(((%f %f,%f %f,%f %f,%f %f,%f %f)))"%(x,y,x+w,y,x+w,y+w,x,y+w,x,y))
        X0,Y0=2400000,800000
        for name, items in (("estados",[("01",0,0),("02",300000,0),("03",600000,0)]),
                            ("municipios",[("01001",0,0),("01002",150000,0),("02001",300000,0),("02002",450000,0),("03001",600000,0),("03002",750000,0)])):
            l=ds.CreateLayer(name, s6372, ogr.wkbMultiPolygon); l.CreateField(ogr.FieldDefn("CVEGEO", ogr.OFTString)); l.CreateField(ogr.FieldDefn("AREA_KM2", ogr.OFTReal))
            for k,x,y in items:
                w=300000 if name=="estados" else 150000
                f=ogr.Feature(l.GetLayerDefn()); f.SetField("CVEGEO",k); f.SetField("AREA_KM2", w*w/1e6); f.SetGeometry(sq(X0+x,Y0+y,w)); l.CreateFeature(f)
        ds=None
        AG=Pm.AGES
        scols=["CVEGEO","NOMBRE","AREA_KM2","POB2010","POBTOT","POBFEM","POBMAS","P_3YMAS","P3YM_HLI","POB_AFRO","P_5YMAS","P_12YMAS","PEA","POB_URB","INMIG","EMIG","SALDO"]+["P_%s_%s"%(g,s) for g in AG for s in "MF"]
        def pyr(tot):
            out={}
            for i,g in enumerate(AG):
                share=max(0.2, 9-0.45*i)/100.0
                out["P_%s_M"%g]=int(tot*share*0.49); out["P_%s_F"%g]=int(tot*share*0.51)
            return out
        rows=[]
        for k,nm,p10,p20,sal in (("00","Estados Unidos Mexicanos",3000000,3300000,0),("01","Uno",1000000,1200000,25000),("02","Dos",1500000,1550000,-30000),("03","Tres",500000,550000,5000)):
            r={"CVEGEO":k,"NOMBRE":nm,"AREA_KM2":"","POB2010":p10,"POBTOT":p20,"POBFEM":p20//2,"POBMAS":p20//2,"P_3YMAS":int(p20*.95),"P3YM_HLI":int(p20*(.02 if k!="03" else .3)),
               "POB_AFRO":int(p20*.02),"P_5YMAS":int(p20*.92),"P_12YMAS":int(p20*.8),"PEA":int(p20*.5),"POB_URB":int(p20*.7),"INMIG":50000,"EMIG":50000-sal,"SALDO":sal}
            r.update(pyr(p20)); rows.append(r)
        with open(os.path.join(data,"entidades.csv"),"w",newline="",encoding="utf-8") as fh:
            w=csv.DictWriter(fh,scols); w.writeheader(); [w.writerow(r) for r in rows]
        with open(os.path.join(data,"municipios.csv"),"w",newline="",encoding="utf-8") as fh:
            w=csv.writer(fh); w.writerow(["CVEGEO","NOMBRE","ENTIDAD","AREA_KM2","POB2010","POBTOT","P_3YMAS","P3YM_HLI","POB_AFRO","P_12YMAS","PEA","POB_URB"])
            for i,k in enumerate(["01001","01002","02001","02002","03001","03002"]):
                w.writerow([k,"Mun %s"%k,"Estado %s"%k[:2],"",100000+i*1000,120000+i*5000,110000,1000*(i+1)**2,500*i,90000,45000+i*100,60000])
        with open(os.path.join(data,"localidades_urbanas.csv"),"w",newline="",encoding="utf-8") as fh:
            w=csv.writer(fh); w.writerow(["CVEGEO","NOMBRE","MUNICIPIO","ENTIDAD","POBTOT","LON","LAT"])
            w.writerow(["010010001","Ciudad Uno","Mun 1","Uno",800000,-102.29,21.88]); w.writerow(["020010001","Pueblo Dos","Mun 2","Dos",3000,-102.0,22.0])
        Pm.DATA=data
        R=ow.get_tools().registry; P=QgsProject.instance()
        for topic,level in (("poblacion",None),("crecimiento",None),("indigena",None),("indigena","estados"),("afro",None),("pea",None),("migracion",None),("urbana",None),("poblacion","municipios")):
            r=R.execute("make_population_map",{"topic":topic,"level":level} if level else {"topic":topic})
            names=[P.mapLayer(i).name() for i in r["layers"]]
            rend=[P.mapLayer(i).renderer().type() for i in r["layers"]]
            ok.append(bool(r["layers"]))
            print("OK" if r["layers"] else "MAL", topic, level, names, rend, "|", r["message"].replace("\n"," / ")[:260])
        r=R.execute("make_population_map",{"topic":"piramide"}); print("OK piramide", r["image"], os.path.getsize(r["image"]), "|", r["message"].replace("\n"," / ")[:300])
        r=R.execute("make_population_map",{"topic":"piramide","state":"Uno"}) if False else None
        try:
            R.execute("make_population_map",{"topic":"piramide","state":"Narnia"}); print("MAL estado raro")
        except Exception as e: print("OK error claro:", e)
        try:
            R.execute("make_population_map",{"topic":"clima"}); print("MAL tema raro")
        except Exception as e: print("OK error claro:", str(e)[:120])
        # repetir no duplica capas
        n0=len(P.mapLayers()); R.execute("make_population_map",{"topic":"pea"}); print("OK repetido" if len(P.mapLayers())==n0 else "MAL repetido", n0, len(P.mapLayers()))
        import shutil as sh; sh.copy(r["image"] if r else os.path.join(root,"INEGI_Censo","mapas_mexico","piramide_nacional.png"), "/tmp/piramide.png")
    except Exception:
        traceback.print_exc()
    app.quit()
QTimer.singleShot(300, go); app.exec()
