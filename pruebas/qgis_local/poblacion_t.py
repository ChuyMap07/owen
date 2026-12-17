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
# Mapas de población de México (2.39.1): Owen baja de INEGI lo que falte. Aquí INEGI es falso: ITER 2020 (CSV en ZIP),
# ITER 2010 (DBF en ZIP), Marco 2020 (00ent/00mun en ZIP) y el tabulado de migración (JSON de PxWeb).
def fake_sources(src):
    import csv, io, zipfile, shutil
    from osgeo import ogr, osr
    from owen.core import poblacion_data as D
    os.makedirs(src, exist_ok=True)
    AG = D.AGES
    cols = ["ENTIDAD","NOM_ENT","MUN","NOM_MUN","LOC","NOM_LOC","LONGITUD","LATITUD"] + D.columns() + D.PYR
    def rec(ent, nom_ent, mun, nom_mun, loc, nom_loc, pob, k=0, lon="", lat=""):
        r = {c: "" for c in cols}
        r.update(ENTIDAD=ent, NOM_ENT=nom_ent, MUN=mun, NOM_MUN=nom_mun, LOC=loc, NOM_LOC=nom_loc, LONGITUD=lon, LATITUD=lat)
        r.update(POBTOT=pob, POBFEM=pob//2, POBMAS=pob-pob//2, P_3YMAS=int(pob*.95), P_5YMAS=int(pob*.92),
                 P_12YMAS=int(pob*.8), P3YM_HLI=int(pob*(0.02+0.1*k)), POB_AFRO=int(pob*.02), PEA=int(pob*.5),
                 TVIVPARHAB=pob//4, VPH_INTER=int(pob/4*(0.3+0.1*k)), GRAPROES=round(8+k, 2))
        for i, g in enumerate(AG):
            share = max(0.2, 9-0.45*i)/100.0
            r["P_%s_M" % g] = int(pob*share*.49); r["P_%s_F" % g] = int(pob*share*.51)
        return r
    rows = [rec("00","Estados Unidos Mexicanos","000","","0000","",3300000)]
    names = {"01": "Aguascalientes", "02": "Baja California", "03": "Baja California Sur"}
    for i, (e, pe) in enumerate((("01",1200000),("02",1550000),("03",550000))):
        rows.append(rec(e, names[e], "000", "", "0000", "", pe, i))
        for m in ("001", "002"):
            pm = pe//2
            rows.append(rec(e, names[e], m, "Mun %s%s" % (e, m), "0000", "", pm, i))
            rows.append(rec(e, names[e], m, "Mun %s%s" % (e, m), "0001", "Ciudad %s%s" % (e, m), int(pm*.7), i,
                            "102°%02d'00.000\" W" % (10+int(e)*3+int(m)), "21°50'00.000\" N"))
            rows.append(rec(e, names[e], m, "Mun %s%s" % (e, m), "0002", "Rancho", 300, i, "102°00'00\" W", "22°00'00\" N"))
    buf = io.StringIO(); w = csv.DictWriter(buf, cols); w.writeheader(); [w.writerow(r) for r in rows]
    with zipfile.ZipFile(os.path.join(src, "iter_00_cpv2020_csv.zip"), "w") as z:
        z.writestr("iter_00_cpv2020/conjunto_de_datos/conjunto_de_datos_iter_00CSV20.csv", "\ufeff" + buf.getvalue())
    # ITER 2010: un DBF por estado
    for n in range(1, 33):
        d = os.path.join(src, "t2010_%02d" % n); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
        ds = ogr.GetDriverByName("ESRI Shapefile").CreateDataSource(d)
        l = ds.CreateLayer("ITER_%02dDBF10" % n, None, ogr.wkbNone)
        for f in ("ENTIDAD","MUN","LOC","POBTOT"):
            l.CreateField(ogr.FieldDefn(f, ogr.OFTString))
        e = "%02d" % n
        if e in names:
            base = {"01": 1000000, "02": 1500000, "03": 500000}[e]
            for m, pob in (("000", base), ("001", base//2), ("002", base//2-1000)):
                f = ogr.Feature(l.GetLayerDefn()); f.SetField("ENTIDAD", e); f.SetField("MUN", m); f.SetField("LOC", "0000"); f.SetField("POBTOT", str(pob)); l.CreateFeature(f)
        ds = None
        with zipfile.ZipFile(os.path.join(src, "iter_%02ddbf10.zip" % n), "w") as z:
            for fn in os.listdir(d):
                z.write(os.path.join(d, fn), fn)
    # Marco 2020
    d = os.path.join(src, "marco"); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    s6372 = osr.SpatialReference(); s6372.ImportFromEPSG(6372)
    def sq(x, y, w): return ogr.CreateGeometryFromWkt("POLYGON((%f %f,%f %f,%f %f,%f %f,%f %f))" % (x,y,x+w,y,x+w,y+w,x,y+w,x,y))
    X0, Y0 = 2400000, 800000
    for stem, items, w in (("00ent", [("01",0),("02",300000),("03",600000)], 300000),
                           ("00mun", [("01001",0),("01002",150000),("02001",300000),("02002",450000),("03001",600000),("03002",750000)], 150000)):
        ds = ogr.GetDriverByName("ESRI Shapefile").CreateDataSource(os.path.join(d, stem + ".shp"))
        l = ds.CreateLayer(stem, s6372, ogr.wkbPolygon); l.CreateField(ogr.FieldDefn("CVEGEO", ogr.OFTString))
        for k, x in items:
            f = ogr.Feature(l.GetLayerDefn()); f.SetField("CVEGEO", k); f.SetGeometry(sq(X0+x, Y0, w)); l.CreateFeature(f)
        ds = None
    with zipfile.ZipFile(os.path.join(src, "mg_2020_integrado.zip"), "w") as z:
        for fn in os.listdir(d):
            z.write(os.path.join(d, fn), "mg_2020_integrado/conjunto_de_datos/" + fn)
    stub = ["Estados Unidos Mexicanos"] + [names.get("%02d" % i, "Estado %d" % i) for i in range(1, 33)]
    data = []
    for i in range(33):
        sal = {1: 25000, 2: -30000, 3: 5000}.get(i, 0)
        for per in range(3):
            data += ["%s||" % "{:,}".format(50000), "%s||" % "{:,}".format(50000 - sal), "%s||" % "{:,}".format(sal)]
    mig = {"heading": [{"label": ["2000", "2010", "2020"]}, {"label": ["Inmigrante", "Emigrante", "Saldo neto"]}],
           "stub": [{"label": stub}], "data": data}
    with open(os.path.join(src, "datatable.json"), "w") as fh:
        json.dump(mig, fh)


def go():
    try:
        import shutil, time as _t, urllib.request
        from owen.core import settings, marco, poblacion_data as D
        root = "/tmp/pob_dl"; shutil.rmtree(root, ignore_errors=True); settings.set_download_dir(root)
        src = "/tmp/pob_src"; shutil.rmtree(src, ignore_errors=True); fake_sources(src)
        fetched = []
        def fake_fetch(url, path, progress=None, cancelled=None):
            fetched.append(os.path.basename(url)); shutil.copy(os.path.join(src, os.path.basename(url)), path)
            if progress: progress(10, 10)
        marco._fetch = fake_fetch
        class Resp:
            def __init__(s, b): s.b = b
            def read(s): return s.b
            def __enter__(s): return s
            def __exit__(s, *a): return False
        asked = []
        def fake_open(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else req
            asked.append(url)
            if "tabquery" in url: return Resp(b'{"query": "x"}')
            with open(os.path.join(src, "datatable.json"), "rb") as fh: return Resp(fh.read())
        urllib.request.urlopen = fake_open
        R = ow.get_tools().registry; P = QgsProject.instance()
        cases = [({"topic": "poblacion"}, ["iter_00_cpv2020_csv.zip", "mg_2020_integrado.zip"]),
                 ({"topic": "crecimiento"}, ["iter_01dbf10.zip"]), ({"topic": "indigena"}, []),
                 ({"topic": "indigena", "level": "estados"}, []), ({"topic": "afro"}, []), ({"topic": "pea"}, []),
                 ({"topic": "migracion"}, ["datatable"]), ({"topic": "urbana"}, []),
                 ({"topic": "poblacion", "level": "municipios"}, []),
                 ({"variable": "viviendas con internet"}, []), ({"variable": "GRAPROES", "level": "municipios"}, []),
                 ({"topic": "crecimiento", "states": ["Aguascalientes", "Baja California"]}, []),
                 ({"topic": "urbana", "state": "Baja California Sur"}, [])]
        for args, want in cases:
            n0 = len(fetched) + len(asked)
            t0 = _t.time()
            r = R.execute("make_population_map", args)
            names = [P.mapLayer(i).name() for i in r["layers"]]
            feats = [P.mapLayer(i).featureCount() for i in r["layers"]]
            new = fetched[n0 - len(asked):] if False else None
            got = all(any(w in x for x in fetched + asked) for w in want)
            good = bool(r["layers"]) and all(feats) and got
            ok.append(good)
            print("OK" if good else "MAL", args, names, feats, "%.1fs" % (_t.time() - t0), "|", r["message"].replace("\n", " / ")[:300])
        print("descargas:", len(fetched), "consultas:", len(asked))
        ok.append(len([f for f in fetched if "dbf10" in f]) == 32 and fetched.count("iter_00_cpv2020_csv.zip") == 1)
        print("OK cada archivo se bajó una vez" if ok[-1] else "MAL descargas repetidas", fetched[:4])
        for a in ({"topic": "piramide"}, {"topic": "piramide", "state": "Baja California"}):
            r = R.execute("make_population_map", a); print("OK piramide", r["image"], os.path.getsize(r["image"]), "|", r["message"].replace("\n", " / ")[:200])
        for bad in ({"topic": "piramide", "state": "Narnia"}, {"topic": "clima"}, {"variable": "unicornios"}):
            try:
                R.execute("make_population_map", bad); print("MAL", bad)
            except Exception as e: print("OK error claro:", str(e)[:140])
        n0 = len(P.mapLayers()); R.execute("make_population_map", {"topic": "pea"}); print("OK repetido" if len(P.mapLayers()) == n0 else "MAL repetido", n0, len(P.mapLayers()))
        print("carpeta nacional:", sorted(os.listdir(D.folder(root)))[:12])
        print("TOTAL", sum(ok), "/", len(ok))
    except Exception:
        traceback.print_exc()
    app.quit()
QTimer.singleShot(300, go); app.exec()
