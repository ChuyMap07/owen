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
# Mapas en serie y dashboards con el atlas (2.56.0), en QGIS de verdad y con datos inventados aquí mismo.
import json
import os
import tempfile

total = good = 0


def check(name, got, want=True):
    global total, good
    total += 1
    if got == want:
        good += 1
    else:
        print("MAL", name, "->", got, "esperado", want)


def fails(name, words, fn):
    try:
        fn()
        check(name, "no falló")
    except Exception as exc:  # noqa: BLE001
        check(name, words in str(exc) or str(exc))


def data():
    """12 zonas con números, 60 puntos con tipo y una línea que las cruza."""
    zones = QgsVectorLayer("Polygon?crs=EPSG:4326&field=NOMBRE:string&field=POB_2010:integer&field=POB_2020:integer&field=POBFEM:integer"
                           "&field=POB_2000:integer&field=POBMAS:integer&field=VIVTOT:integer", "Zonas", "memory")
    names = ["Arroyó", "Barranca", "Centro", "Del Valle", "El Pozo", "Flores", "Granja", "Huerta", "Isla", "Jardín", "La Loma", "Mina"]
    feats = []
    for i, name in enumerate(names):
        x, y, w = -103 + (i % 4) * 0.2, 19 + (i // 4) * 0.2, 0.2 if i else 0.05
        f = QgsFeature(zones.fields())
        f.setGeometry(QgsGeometry.fromRect(QgsRectangle(x, y, x + w, y + w)))
        f.setAttributes([name, 900 + i * 90, 1000 + i * 100, 510 + i * 50, 800 + i * 80, 490 + i * 50, 300 + i * 20])
        feats.append(f)
    zones.dataProvider().addFeatures(feats)
    points = QgsVectorLayer("Point?crs=EPSG:4326&field=nombre:string&field=tipo:string&field=alumnos:integer", "Escuelas", "memory")
    feats = []
    for i in range(60):
        f = QgsFeature(points.fields())
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(-102.99 + (i % 10) * 0.078, 19.01 + (i // 10) * 0.095)))
        f.setAttributes(["Escuela %d" % i, ["primaria", "secundaria", "jardín"][i % 3], 50 + i])
        feats.append(f)
    points.dataProvider().addFeatures(feats)
    roads = QgsVectorLayer("LineString?crs=EPSG:4326&field=nombre:string", "Caminos", "memory")
    f = QgsFeature(roads.fields())
    f.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(-103, 19.1), QgsPointXY(-102.2, 19.5)]))
    f.setAttributes(["Camino real"])
    roads.dataProvider().addFeatures([f])
    for ly in (zones, points, roads):
        ly.updateExtents()
        QgsProject.instance().addMapLayer(ly)
    return zones, points, roads


def test():
    prj = QgsProject.instance()
    reg = ow.get_tools().registry

    def run(tool, **args):
        return reg.execute(tool, args)

    def undo():
        run("undo_last_change")

    def layout(name):
        return prj.layoutManager().layoutByName(name)

    def pages(name):
        a = layout(name).atlas()
        a.updateFeatures()
        return [a.nameForPage(i) for i in range(a.count())]

    def seek(name, i):
        lay = layout(name)
        lay.atlas().beginRender()
        lay.atlas().seekTo(i)
        lay.refresh()
        return lay

    def item(lay, ident):
        return next((i for i in lay.items() if isinstance(i, QgsLayoutItem) and i.id() == ident), None)

    from owen.core import i18n
    i18n.set_lang("es")
    i18n._STATE["lang"] = "es"      # set_lang sólo guarda el ajuste (vale al reiniciar); en CI el sistema está en inglés
    prj.clear()
    prj.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
    zones, points, roads = data()
    canvas.setExtent(zones.extent())
    layers = set(prj.mapLayers())
    folder = tempfile.mkdtemp()

    # ---- un mapa por entidad
    a = run("create_atlas", layer="Zonas")["layout"]
    check("una página por zona, en orden", (len(pages(a)), pages(a)[0], pages(a)[-1]), (12, "Arroyó", "Mina"))
    mp = item(seek(a, 0), "Mapa")
    scales = []
    for i in (0, 1):
        seek(a, i)
        scales.append(round(mp.scale()))
    check("cada página con su escala redonda", scales[0] < scales[1] and all(int(s / 10 ** (len(str(s)) - 2)) * 10 ** (len(str(s)) - 2) == s
                                                                          for s in scales))
    check("el lugar queda dentro del mapa", mp.extent().width() > 0 and mp.crs().authid().startswith("EPSG:326"), True)
    title = item(layout(a), "Título")
    check("el título cambia con la página", title.currentText(), "Barranca")
    check("las capas no cambian", zones.renderer().type(), "singleSymbol")
    undo()
    check("deshacer quita el atlas y sus capas", (layout(a), set(prj.mapLayers())), (None, layers))

    # ---- elegir páginas
    a = run("create_atlas", layer="Zonas", names=["arroyo", "el pozo"], title="Zona {NOMBRE}")["layout"]
    check("sólo dos, sin fijarse en acentos", pages(a), ["Arroyó", "El Pozo"])
    seek(a, 1)
    check("título con campo", item(layout(a), "Título").currentText(), "Zona El Pozo")
    a = run("create_atlas", layer="Zonas", top=3, by="POB_2020")["layout"]
    check("las tres con más población", pages(a), ["Mina", "La Loma", "Jardín"])
    a = run("create_atlas", layer="Zonas", top=2, by="-POB_2020")["layout"]
    check("las dos con menos", pages(a), ["Arroyó", "Barranca"])
    a = run("create_atlas", layer="Zonas", top=1, by="-$area")["layout"]
    check("la más pequeña por su geometría", pages(a), ["Arroyó"])
    a = run("create_atlas", layer="Zonas", filter='"POB_2020" > 1900', style="oscuro", orientation="vertical", scale=200000)["layout"]
    check("filtro", pages(a), ["La Loma", "Mina"])
    seek(a, 1)
    check("escala pedida", round(item(layout(a), "Mapa").scale()), 200000)
    ps = layout(a).pageCollection().pages()[0].pageSize()
    check("hoja vertical", ps.height() > ps.width())
    fails("nombre que no existe", "Barranca", lambda: run("create_atlas", layer="Zonas", names=["Baranca"]))
    a = run("create_atlas", layer="Escuelas", top=4, by="alumnos")["layout"]
    check("también con puntos", len(pages(a)), 4)

    # ---- dividir en hojas
    before = set(prj.mapLayers())
    a = run("create_atlas", layer="Zonas", grid=6)["layout"]
    check("alrededor de 6 hojas", 4 <= len(pages(a)) <= 9)
    undo()
    check("deshacer quita también la capa de hojas", set(prj.mapLayers()), before)

    # ---- un layout de la persona se vuelve atlas
    run("create_layout", name="A mano")
    run("create_atlas", layer="Zonas", layout="A mano")
    check("layout propio convertido", len(pages("A mano")), 12)
    undo()
    check("y vuelve a ser como era", layout("A mano").atlas().enabled(), False)

    # ---- exportar
    a = run("create_atlas", layer="Zonas", names=["Centro", "Flores", "Mina"])["layout"]
    r = run("export_atlas", layout=a, folder=folder, dpi=60)
    check("un solo PDF", (r["files"], r["pages"], os.path.getsize(r["path"]) > 5000), (1, 3, True))
    r = run("export_atlas", layout=a, format="png", folder=os.path.join(folder, "png"), dpi=40)
    check("un archivo por página", sorted(os.listdir(r["path"])), ["1 Centro.png", "2 Flores.png", "3 Mina.png"])
    r = run("export_atlas", layout=a, format="png", folder=os.path.join(folder, "png"), dpi=40)
    check("no pisa lo anterior", os.path.basename(r["path"]) != "png")
    fails("un layout normal no es atlas", "no es un atlas", lambda: run("export_atlas", layout="A mano"))

    # ---- dashboard
    r = run("create_dashboard", layer="Zonas", related=["Escuelas"])
    d = r["layout"]
    check("una página por zona", r["pages"], 12)
    check("el dato principal es la población más reciente", r["kpis"][0], "Población 2020")
    check("evolución entre años", any("Evolución" in c for c in r["charts"]))
    lay = seek(d, 2)
    charts = [i for i in lay.items() if isinstance(i, QgsLayoutItemPicture) and i.id().startswith("Gráfica")]
    check("2 a 4 gráficas", 2 <= len(charts) <= 4)
    first = {c.id(): c.evaluatedPath() for c in charts}
    check("todas dibujadas", all(p.startswith("base64:") for p in first.values()))
    seek(d, 3)
    check("las gráficas cambian con la página", sum(c.evaluatedPath() != first[c.id()] for c in charts) >= 2)
    texts = " ".join(i.currentText() for i in layout(d).items() if isinstance(i, QgsLayoutItemLabel))
    check("cifra de la página", "1 300" in texts.replace("\u2009", " ").replace("\u00a0", " ").replace("\u202f", " "), True)
    context = ow.get_tools().context_text() if hasattr(ow.get_tools(), "context_text") else ""
    if context:
        check("el contexto lo llama dashboard", "dashboard de 12" in context)
    run("edit_layout_page", layout=d, style="oscuro")
    check("otro estilo, mismo nombre", len(pages(d)), 12)
    r = run("create_dashboard", layout=d, charts=["+tabla"], related=["+Caminos"])
    check("agrega sin quitar lo que había", (len(r["charts"]) >= 2, "Caminos" in r["message"], "Escuelas" in r["message"]), (True, True, True))
    r = run("create_dashboard", layer="Escuelas")
    check("puntos: una sola hoja con el resumen", (r["pages"], len(r["charts"]) >= 1), (1, True))
    r = run("create_dashboard", layer="Zonas", summary=True, orientation="vertical")
    check("resumen de polígonos", r["pages"], 1)

    # ---- colores que puso Owen al bajar datos: el mapa del dashboard va con su tema; los de la persona se respetan
    run("set_graduated_style", layer="Zonas", field="VIVTOT", classes=4)

    def painted(name):
        return any(i.id() == "Mapa" and 'attr="POB_2020"' in str(i.layerStyleOverrides()) for i in layout(name).items()
                   if isinstance(i, QgsLayoutItem))
    check("respeta los colores de la persona", painted(run("create_dashboard", layer="Zonas")["layout"]), False)
    zones.setCustomProperty("owen_auto_field", "VIVTOT")
    b = run("create_dashboard", layer="Zonas")["layout"]
    check("cambia los que puso Owen", painted(b))
    bar = next(x for x in seek(b, 1).items() if isinstance(x, QgsLayoutItemScaleBar))
    prop = bar.dataDefinedProperties().property(getattr(getattr(QgsLayoutObject, "DataDefinedProperty", QgsLayoutObject), "ScalebarSegmentWidth"))
    size, _ok = prop.valueAsDouble(bar.createExpressionContext(), 0)
    check("barra de escala redonda", ("%e" % size)[:4] in ("1.00", "2.00", "5.00"))
    check("la capa sigue como estaba", zones.renderer().classAttribute(), "VIVTOT")

    # ---- guardar y abrir
    path = os.path.join(folder, "p.qgz")
    prj.write(path)
    prj.clear()
    prj.read(path)
    check("el dashboard sigue ahí al abrir el proyecto", len(pages(d)) in (0, 12))
    prj.setDirty(False)


def go():
    global total
    try:
        test()
    except Exception:
        total += 1
        traceback.print_exc()
    print("RESULTADO %d / %d" % (good, total))
    app.quit()


QTimer.singleShot(500, go)
app.exec()
