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
# Cartas del SGM (2.65.0): capa de datos estructurales con su simbología, y load_sgm_layers, sin Internet ni PDF.
def go():
    try:
        import tempfile
        from osgeo import ogr, osr
        from owen.core import datos_estructurales as D, geo_style as G, settings, sgm, structures as S
        n = [0, 0]

        def check(name, cond, extra=""):
            n[1] += 1
            n[0] += bool(cond)
            print("OK " if cond else "XX ", name, "" if cond else extra, flush=True)
        root = tempfile.mkdtemp()
        settings.set_download_dir(root)
        folder = os.path.join(root, sgm.FOLDER, "G14-C67")
        os.makedirs(folder)
        with open(os.path.join(folder, "1591_G14-C67_GM.pdf"), "wb") as fh:
            fh.write(b"%PDF-1.4")
        path = os.path.join(folder, "contactos_g14-c67.gpkg")
        srs = osr.SpatialReference()
        srs.ImportFromEPSG(6369)
        ds = ogr.GetDriverByName("GPKG").CreateDataSource(path)
        for name, kind in (("unidades", ogr.wkbPolygon), ("estructuras", ogr.wkbLineString)):
            lyr = ds.CreateLayer(name, srs, kind)
            for f in ("clave", "tipo"):
                lyr.CreateField(ogr.FieldDefn(f, ogr.OFTString))
            lyr.CreateField(ogr.FieldDefn("inferida", ogr.OFTInteger))
            for i, t in enumerate(S.TYPES if name == "estructuras" else ["x"]):
                ft = ogr.Feature(lyr.GetLayerDefn())
                ft.SetField("tipo", t)
                ft.SetField("inferida", i % 2)
                y = 2720000 + 300 * i
                ft.SetGeometry(ogr.CreateGeometryFromWkt("LINESTRING(420000 %d,430000 %d)" % (y, y) if name ==
                               "estructuras" else "POLYGON((420000 2720000,430000 2720000,430000 2730000,420000 2720000))"))
                lyr.CreateFeature(ft)
        base = {"fuente": "carta", "tipo": "estratificacion", "cita": "SGM", "X": 425000.0, "nota": ""}
        rows = [dict(base, Y=2721000.0, rumbo=45.0, echado=30, dir_echado=135.0),
                dict(base, Y=2722000.0, rumbo=45.0, echado=90, dir_echado=None),
                dict(base, Y=2723000.0, rumbo=0.0, echado=0, dir_echado=None),
                dict(base, Y=2724000.0, rumbo=45.0, echado=None, dir_echado=135.0),
                dict(base, Y=2725000.0, rumbo=45.0, echado=60, dir_echado=135.0, tipo="foliacion"),
                dict(base, Y=2726000.0, rumbo=45.0, echado=61, dir_echado=135.0, tipo="fractura"),
                dict(base, Y=2727000.0, rumbo=45.0, echado=90, dir_echado=None, tipo="falla"),
                dict(base, Y=2728000.0, rumbo=45.0, echado=62, dir_echado=135.0, tipo="veta"),
                dict(base, Y=2729000.0, rumbo=45.0, echado=63, dir_echado=135.0, tipo="flujo"),
                dict(base, Y=2729500.0, rumbo=45.0, echado=64, dir_echado=135.0, tipo="veta", fuente="carta",
                     comparacion="distinta", en_carta="N45°E 20°SE")]
        D.write(ds, srs, rows)
        ds = None
        for table, style in (("estructuras", G.style_structures), ("datos_estructurales", G.style_measures)):
            tmp = QgsVectorLayer("%s|layername=%s" % (path, table), table, "ogr")
            style(tmp)
            check("guarda el estilo de " + table, G.save_default(tmp, table))
            del tmp
        tool = ow.get_tools().registry.get("load_sgm_layers").func
        out = tool(what="contactos, estructuras, datos estructurales", codes=["G14-C67"])
        names = [x.name() for x in QgsProject.instance().layerTreeRoot().layerOrder()]
        check("orden de arriba abajo", names[:3] == ["Datos estructurales G14-C67 (símbolos de la carta)", "Estructuras G14-C67",
                                                    "Contactos G14-C67"], names)
        pts = QgsProject.instance().mapLayersByName("Datos estructurales G14-C67 (símbolos de la carta)")[0]
        ctx = QgsRenderContext()
        ctx.expressionContext().appendScopes(QgsExpressionContextUtils.globalProjectLayerScopes(pts))
        r = pts.renderer().clone()
        r.startRender(ctx, pts.fields())
        got = {}
        for f in pts.getFeatures():
            ctx.expressionContext().setFeature(f)
            got[f["echado"] if f["tipo"] in ("estratificacion", "fractura", "veta", "flujo") else f["tipo"][:3]] = list(r.legendKeysForFeature(f, ctx))
        r.stopRender(ctx)
        labels = {x.ruleKey(): x.label() for x in r.rootRule().children()}
        kinds = {str(k): [labels[i] for i in v if i in labels] for k, v in got.items()}
        ring = sorted(kinds.pop("64.0", []))
        check("cada medición con UN símbolo", all(len(v) == 1 for v in kinds.values()) and len(kinds) == 9, kinds)
        check("en rojo donde la carta dibuja otro valor", ring == ["Revisar: la carta dibuja otro valor", "Veta, dique o cuerpo mineral"], ring)
        ut = QgsVectorLayer("Polygon?field=clave:string&field=color:string", "u", "memory")
        G.style_units(ut, [("Kace", "#00a650", ""), ("Kace", "#a0c4a8", ""), ("Qh", "#ffffff", "")])
        check("la misma clave con dos colores no se pinta igual", len(ut.renderer().categories()) == 3)
        G.style_units(ut, [("PpiCz", "#a7be39", ""), ("Qh", "#ffffff", "")],
                      hatches={("PpiCz", "#a7be39"): ("#ed1c24", 0, 0.7, 0.1)})
        layers = {c.value(): [x.layerType() for x in c.symbol().symbolLayers()] for c in ut.renderer().categories()}
        check("el rayado de la carta va encima de su unidad", layers["PpiCz"] == ["SimpleFill", "LinePatternFill"] and
              layers["Qh"] == ["SimpleFill"], layers)
        check("el que corresponde", kinds.get("90.0") == ["Echado vertical"] and kinds.get("0.0") ==
              ["Capas horizontales"] and kinds.get("fol") == ["Foliación"], kinds)
        check("fracturas, fallas, vetas y flujos con su propio símbolo", (kinds.get("61.0"), kinds.get("fal"),
              kinds.get("62.0"), kinds.get("63.0")) == (["Fractura"], ["Plano de falla vertical"],
              ["Veta, dique o cuerpo mineral"], ["Flujo de lava"]), kinds)
        lines = QgsProject.instance().mapLayersByName("Estructuras G14-C67")[0]
        cats = {c.value() for c in lines.renderer().categories()}
        check("todos los tipos de estructura tienen símbolo", all("%s_%d" % (t, i) in cats for t in S.TYPES
                                                                    for i in (0, 1)), sorted(cats))
        check("dos símbolos en los pliegues", all(G.structure_symbol(t, False).symbolLayerCount() == 2 for t in S.TYPES
                                                if "clinal" in t))
        again = None
        try:
            tool(what="datos estructurales", codes=["G14-C67"])
        except Exception as e:  # noqa: BLE001
            again = str(e)
        check("no la repite", again and "ya estaba" in again, again)
        print("RESULTADO %d / %d" % tuple(n), flush=True)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    finally:
        sys.stdout.flush()
        os._exit(0)
QTimer.singleShot(200, go)
app.exec()
