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
# Cambios a un layout que ya existe, colores pastel y estilos nuevos (2.49.0), en QGIS de verdad.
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


def test():
    from qgis.PyQt.QtGui import QColor
    prj = QgsProject.instance()
    reg = ow.get_tools().registry

    def run(tool, **args):
        return reg.execute(tool, args)

    def undo():
        run("undo_last_change")

    prj.clear()
    prj.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
    lyr = QgsVectorLayer("Polygon?crs=EPSG:4326&field=nombre:string&field=pob:double&field=cambio:double", "Municipios", "memory")
    feats = []
    for i in range(6):
        for j in range(4):
            f = QgsFeature(lyr.fields())
            x, y = -104 + i, 19 + j
            f.setGeometry(QgsGeometry.fromWkt("POLYGON((%f %f,%f %f,%f %f,%f %f,%f %f))" % (
                x, y, x + 1, y, x + 1, y + 1, x, y + 1, x, y)))
            f.setAttributes(["Zona %d%d" % (i, j), float(100 * (i + 1) * (j + 2)), float(i * 4 + j - 11)])
            feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    lyr.updateExtents()
    prj.addMapLayer(lyr)
    rios = QgsVectorLayer("LineString?crs=EPSG:4326&field=id:integer", "Ríos", "memory")
    f = QgsFeature(rios.fields())
    f.setGeometry(QgsGeometry.fromWkt("LINESTRING(-103.5 19.2,-101 21,-98.5 22.5)"))
    rios.dataProvider().addFeatures([f])
    prj.addMapLayer(rios)
    canvas.setExtent(lyr.extent())

    def colors():
        ranges = lyr.renderer().ranges()        # la lista debe vivir mientras se leen sus símbolos
        return [r.symbol().color().name().upper() for r in ranges]

    # ------------------------------------------------------------------------------------------ colores pastel
    from owen.core import pastel
    out = run("apply_pastel_colors", layers=["Municipios"], field="pob")
    rend = lyr.renderer()
    check("pastel: graduado por el campo", rend.type(), "graduatedSymbol")
    names = colors()
    check("pastel: el orden de Chuy", (names[0], names[-1]), (pastel.RAMPS["pastel"][0], pastel.RAMPS["pastel"][-1]))
    undo()
    check("pastel: se deshace", lyr.renderer().type(), "singleSymbol")
    run("apply_pastel_colors", layers=["Municipios"], field="cambio")
    check("pastel: con negativos es divergente", lyr.renderer().type(), "graduatedSymbol")
    run("apply_pastel_colors", layers=["Municipios"], field="nombre")
    check("pastel: texto es categorizado", lyr.renderer().type(), "categorizedSymbol")
    run("apply_pastel_colors", layers=["Municipios"], field="pob", colors="vivo")
    check("pastel: colores vivos", colors()[-1], pastel.RAMPS["vivo"][-1])
    out = run("bivariate_map", layer="Municipios", field1="pob", field2="cambio", palette="pastel")
    check("bivariado pastel", bool(out.get("message")))
    run("apply_pastel_colors", layers=["Municipios"], field="pob")

    # ------------------------------------------------------------------------------------------ el layout
    out = run("design_map", title="Población", subtitle="Por municipio", source="INEGI")
    name = out["layout"]

    def lay():
        return prj.layoutManager().layoutByName(name)

    def item(cls, ident=None):
        got = [i for i in lay().items() if isinstance(i, cls) and (ident is None or i.id() == ident)]
        return max(got, key=lambda i: i.rect().width() * i.rect().height()) if got else None

    def box(i):
        p, s = i.pagePositionWithUnits(), i.sizeWithUnits()
        return round(p.x(), 1), round(p.y(), 1), round(s.width(), 1), round(s.height(), 1)

    def title():
        return item(QgsLayoutItemLabel, "Título")
    size = title().textFormat().size()
    sub = box(item(QgsLayoutItemLabel, "Subtítulo"))
    run("edit_layout_item", item="titulo", size_percent=150, color="rojo", bold=False, italic=True)
    f = title().textFormat()
    check("título más grande", round(f.size() / size, 2), 1.5)
    check("título rojo", f.color().name(), "#e31a1c")
    check("título en cursiva", f.font().italic() or "talic" in f.namedStyle())
    check("el subtítulo baja si el título crece", box(item(QgsLayoutItemLabel, "Subtítulo"))[1] >= sub[1])
    undo()
    check("deshacer regresa el título", (round(title().textFormat().size(), 1), title().textFormat().color().name() != "#e31a1c"),
          (round(size, 1), True))
    check("deshacer regresa el subtítulo", box(item(QgsLayoutItemLabel, "Subtítulo")), sub)
    run("edit_layout_item", item="titulo", align="centro")
    b = box(title())
    pw = lay().pageCollection().pages()[0].pageSize().width()
    check("título centrado en la hoja", abs(b[0] + b[2] / 2 - pw / 2) < 0.3)
    try:
        run("edit_layout_item", item="titulo", font="Letra Que No Existe")
        check("letra que no está", "sin error", "error")
    except Exception as e:
        check("letra que no está: dice cuáles hay", "No tienes instalada" in str(e))
    have = __import__("owen.tools.layout_edit_tools", fromlist=["x"]).font_families()
    if "DejaVu Sans" in have:
        run("edit_layout_item", item="textos", font="DejaVu Sans")
        check("toda la letra", {i.textFormat().font().family() for i in lay().items() if isinstance(i, QgsLayoutItemLabel)}, {"DejaVu Sans"})
        undo()

    leg = item(QgsLayoutItemLegend)
    run("edit_layout_item", item="leyenda", columns=2)
    check("leyenda en dos columnas", item(QgsLayoutItemLegend).columnCount(), 2)
    undo()
    check("deshacer columnas", item(QgsLayoutItemLegend).columnCount(), 1)
    before = box(item(QgsLayoutItemLegend))
    run("edit_layout_item", item="leyenda", inside="mapa", position="abajo-izquierda")
    mp, leg = box(item(QgsLayoutItemMap)), box(item(QgsLayoutItemLegend))
    check("leyenda dentro del mapa", mp[0] <= leg[0] and leg[0] + leg[2] <= mp[0] + mp[2] and leg[1] + leg[3] <= mp[1] + mp[3])
    check("leyenda sobre el mapa con fondo", item(QgsLayoutItemLegend).hasBackground())
    undo()
    check("deshacer el lugar", box(item(QgsLayoutItemLegend)), before)
    run("edit_layout_legend", title="Simbología", rename={"Municipios": "Habitantes"}, remove=["Ríos"])
    lg = item(QgsLayoutItemLegend)
    names = [n.customProperty("legend/title-label") or n.name() for n in lg.model().rootGroup().findLayers()]
    check("leyenda: título", lg.title(), "Simbología")
    check("leyenda: nombre nuevo y capa fuera", names, ["Habitantes"])
    check("la capa del proyecto no cambia", lyr.name(), "Municipios")
    undo()
    check("deshacer la leyenda", len(item(QgsLayoutItemLegend).model().rootGroup().findLayers()) >= 2)
    try:
        run("edit_layout_legend", remove=["Volcanes"])
        check("capa que no está en la leyenda", "sin error", "error")
    except Exception as e:
        check("capa que no está: dice cuáles hay", "Tiene:" in str(e))

    run("edit_layout_item", item="escala", units="millas", segments=3)
    bar = item(QgsLayoutItemScaleBar)
    check("barra en millas", (bar.unitLabel().strip(), bar.numberOfSegments()), ("mi", 3))
    check("barra dentro de la hoja", box(bar)[0] + box(bar)[2] <= pw)
    undo()
    run("edit_layout_item", item="norte", rotation=15, move_x_mm=-5)
    run("edit_layout_item", item="norte", symbol="otro")
    pics = [i for i in lay().items() if isinstance(i, QgsLayoutItemPicture) and i.id().lower().startswith("nort")]
    check("otra flecha de norte", "NorthArrow" in (pics[0].picturePath() if pics else ""))
    undo()
    check("deshacer la flecha", "NorthArrow" in pics[0].picturePath(), False)
    scale = item(QgsLayoutItemMap).scale()
    run("edit_layout_item", item="mapa", zoom_percent=200)
    check("acercar el mapa", round(scale / item(QgsLayoutItemMap).scale(), 1), 2.0)
    undo()
    check("deshacer el acercamiento", abs(item(QgsLayoutItemMap).scale() / scale - 1) < 0.01)
    run("edit_layout_item", item="mapa", rotation=30, frame="negro", frame_width_mm=0.6, locked=True)
    m = item(QgsLayoutItemMap)
    check("mapa girado, con marco y bloqueado", (m.mapRotation(), m.frameEnabled(), m.isLocked()), (30.0, True, True))
    undo()
    count = len(lay().items())
    run("remove_layout_item", item="norte")
    check("quitar el norte", len(lay().items()) < count)
    undo()
    check("deshacer: el norte vuelve", len(lay().items()), count)

    # ------------------------------------------------------------------------------------------ textos
    run("set_layout_text", role="titulo", text="Habitantes de la región")
    check("cambia el título, no agrega otro", [i.text() for i in lay().items() if isinstance(i, QgsLayoutItemLabel) and i.id() == "Título"],
          ["Habitantes de la región"])
    out = run("design_map", title="Sin subtítulo", source="INEGI")
    other = prj.layoutManager().layoutByName(out["layout"])
    run("set_layout_text", role="subtitulo", text="Uno nuevo", layout=out["layout"])
    big = max((i for i in other.items() if isinstance(i, QgsLayoutItemMap)), key=lambda i: i.rect().width())
    north = [i for i in other.items() if isinstance(i, QgsLayoutItemPicture)][0]
    check("el norte baja con el mapa", box(north)[1] >= box(big)[1])
    run("set_layout_text", role="autor", text="Jesús Mora", layout=name)
    run("set_layout_text", role="autor", text="J. Mora", layout=name)
    texts = " | ".join(i.text() for i in lay().items() if isinstance(i, QgsLayoutItemLabel))
    check("un solo autor", ("J. Mora" in texts, "Jesús Mora" in texts), (True, False))
    run("set_layout_text", role="nota", text="Zona de estudio", position="arriba-derecha", layout=name)
    check("nota", bool(item(QgsLayoutItemLabel, "Nota")))
    undo()
    check("deshacer la nota", item(QgsLayoutItemLabel, "Nota"), None)

    # ------------------------------------------------------------------------------------------ hoja, estilo y foco
    run("edit_layout_page", background="crema", layout=name)
    check("fondo de la hoja", lay().pageCollection().pageStyleSymbol().color().name(), "#fbf6e9")
    undo()
    out = run("edit_layout_page", orientation="vertical", layout=name)
    name = out["layout"]
    ps = lay().pageCollection().pages()[0].pageSize()
    check("hoja vertical", ps.height() > ps.width())
    check("conserva el título al rehacerse", any("oblaci" in i.text() or "abitantes" in i.text() for i in lay().items()
                                                   if isinstance(i, QgsLayoutItemLabel)))
    for style in ("pastel", "brillo", "recorte", "academico", "suizo", "oscuro"):
        out = run("edit_layout_page", style=style, layout=name)
        name = out["layout"]
        check("estilo " + style, json.loads(lay().customProperty("owen_design"))["style"], style)
    check("las capas del proyecto siguen igual", (lyr.renderer().type(), colors()[0]),
          ("graduatedSymbol", pastel.RAMPS["pastel"][0]))
    out = run("edit_layout_page", style="claro", focus="Zona 21", layout=name)
    name = out["layout"]
    check("lugar resaltado", json.loads(lay().customProperty("owen_design")).get("focus"), "Zona 21")
    try:
        run("edit_layout_page", focus="Narnia", layout=name)
        check("lugar que no existe", "sin error", "error")
    except Exception:
        check("lugar que no existe: avisa", bool(lay()))
    run("edit_layout_page", add_page=True, layout=name)
    check("segunda página", lay().pageCollection().pageCount(), 2)
    undo()
    check("deshacer la página", lay().pageCollection().pageCount(), 1)

    # un layout hecho a mano (no por Owen) también se puede girar
    run("create_layout", name="A mano")
    run("edit_layout_page", layout="A mano", orientation="vertical")
    ps = prj.layoutManager().layoutByName("A mano").pageCollection().pages()[0].pageSize()
    check("layout hecho a mano en vertical", ps.height() > ps.width())
    run("add_map_grid", layout="A mano")
    run("remove_map_grid", layout="A mano")
    mm = [i for i in prj.layoutManager().layoutByName("A mano").items() if isinstance(i, QgsLayoutItemMap)][0]
    check("quitar la cuadrícula", any(g.enabled() for g in mm.grids().asList()), False)
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "mapa.png")
    a = run("export_layout", layout="A mano", format="png", path=path, dpi=60)
    check("exporta", os.path.exists(path), True)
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
