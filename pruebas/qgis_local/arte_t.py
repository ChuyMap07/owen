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
# Mapas como los de John Nelson (2.74.0): estilos dibujados, lugar resaltado, papel, planeta, barras por año. Sin Internet: el terreno
# sale de un MDE inventado.
import math
import tempfile
total = good = 0


def check(name, cond, extra=""):
    global total, good
    total += 1
    good += bool(cond)
    print("OK" if cond else "MAL", name, extra if not cond else "", flush=True)


def layer(kind, name, fields, rows, folder):
    mem = QgsVectorLayer("%s?crs=EPSG:4326&%s" % (kind, "&".join("field=" + f for f in fields)), name, "memory")
    fs = []
    for wkt, values in rows:
        f = QgsFeature(mem.fields())
        f.setGeometry(QgsGeometry.fromWkt(wkt))
        f.setAttributes(values)
        fs.append(f)
    mem.dataProvider().addFeatures(fs)
    path = os.path.join(folder, name + ".gpkg")
    o = QgsVectorFileWriter.SaveVectorOptions()
    o.driverName = "GPKG"
    QgsVectorFileWriter.writeAsVectorFormatV3(mem, path, QgsProject.instance().transformContext(), o)
    return QgsVectorLayer(path, name, "ogr")


def box(x, y, w, h):
    return QgsGeometry.fromRect(QgsRectangle(x, y, x + w, y + h)).asWkt()


def dem(path, low):
    import numpy as np
    from osgeo import gdal, osr
    n = 240
    yy, xx = np.mgrid[0:n, 0:n] / float(n)
    z = low + 2600 * np.exp(-((xx - .6) ** 2 + (yy - .4) ** 2) / .03) + 900 * np.exp(-((xx - .25) ** 2 + (yy - .7) ** 2) / .01)
    z += 60 * np.sin(xx * 40) * np.cos(yy * 33)
    ds = gdal.GetDriverByName("GTiff").Create(path, n, n, 1, gdal.GDT_Float32)
    ds.SetGeoTransform((-105, 2.0 / n, 0, 21, 0, -2.0 / n))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    ds.SetProjection(srs.ExportToWkt())
    ds.GetRasterBand(1).WriteArray(z.astype("float32"))
    ds = None
    return path


def picture(lay, path):
    s = QgsLayoutExporter.ImageExportSettings()
    s.dpi = 50
    if QgsLayoutExporter(lay).exportToImage(path, s) != QgsLayoutExporter.Success:
        return None
    from qgis.PyQt.QtGui import QImage
    return QImage(path)


def colors(img):
    """Cuántos colores distintos hay al centro del mapa: uno solo es un mapa en blanco."""
    w, h = img.width(), img.height()
    return len({img.pixel(int(w * (.08 + .5 * i / 40.0)), int(h * (.25 + .5 * j / 40.0))) for i in range(40) for j in range(40)})


def style_xml(lyr):
    s = QgsMapLayerStyle()
    s.readFromLayer(lyr)
    return "\n".join(ln for ln in s.xmlData().splitlines() if "<labelFormat" not in ln)


def go():
    try:
        tmp = tempfile.mkdtemp()
        from owen.core import map_style as S
        from owen.core import settings, teach
        from owen.tools import map_art_tools as ART
        settings.set_download_dir(tmp)
        teach.LANG[0] = "es"
        asked = []
        ART._fetch_tile = lambda url, path: asked.append(url) and False
        P = QgsProject.instance()
        P.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
        zones = layer("Polygon", "Municipios", ["NOMGEO:string", "POB:double"],
                      [(box(-104.9 + .6 * (i % 3), 19.1 + .9 * (i // 3), .6, .9), ["Lugar %d" % i, 10.0 * i]) for i in range(6)], tmp)
        rivers = layer("LineString", "Ríos", ["nombre:string"],
                       [("LineString(-104.8 %f, -104 %f, -103.2 %f)" % (19.3 + .4 * i, 19.6 + .4 * i, 19.4 + .4 * i), ["Río %d" % i]) for i in range(4)], tmp)
        quakes = layer("Point", "Sismos", ["magnitud:double", "fecha:string"],
                       [("Point(%f %f)" % (-104.8 + (i % 17) * .1, 19.2 + (i % 13) * .12), [3 + (i % 5) * .8, "%d-03-0%d" % (2000 + i % 12, 1 + i % 9)])
                        for i in range(120)], tmp)
        mde = QgsRasterLayer(dem(os.path.join(tmp, "MDE_prueba.tif"), 120), "MDE_prueba")
        for ly in (mde, zones, rivers, quakes):
            P.addMapLayer(ly)
        canvas.setDestinationCrs(P.crs())
        canvas.setExtent(QgsRectangle(-104.9, 19.1, -103.1, 20.9))
        R = ow.get_tools().registry
        LM = P.layoutManager()
        before = [style_xml(ly) for ly in (zones, rivers, quakes)]
        visible = {n.layerId(): n.isVisible() for n in P.layerTreeRoot().findLayers()}

        def make(tag, tool="design_map", **a):
            try:
                r = R.execute(tool, a)
            except Exception as exc:  # noqa: BLE001 - se reporta y se sigue con los demás
                check(tag, False, "%s: %s" % (type(exc).__name__, exc))
                return None, {}
            lay = LM.layoutByName(r["layout"])
            img = picture(lay, os.path.join(tmp, "x.png"))
            check(tag, img is not None and colors(img) > (12 if a.get("style") != "tipografico" else 3), img and colors(img))
            return lay, r

        for style in S.RELIEF + S.FILTERS + ("tipografico",):
            if style == "marino":
                continue
            make("estilo " + style, title="E " + style, style=style, layers=["Municipios", "Ríos", "Sismos"] + (
                ["MDE_prueba"] if style in S.RELIEF else []))
        check("con un MDE a la vista no baja terreno", not asked, asked[:2])
        try:
            R.execute("design_map", {"style": "marino", "title": "Mar", "layers": ["Ríos", "MDE_prueba"]})
            check("marino sin mar avisa", False)
        except Exception as exc:  # noqa: BLE001
            check("marino sin mar avisa", "mar" in str(exc), str(exc))
        make("oblicuo", title="Oblicuo", style="dramatico", oblique=True, layers=["Ríos", "Sismos", "MDE_prueba"])
        for effect in S.EFFECTS:
            lay, r = make("resaltar " + effect, title="F " + effect, style="atlas", focus="Lugar 4", focus_effect=effect, layers=["Municipios", "Ríos"])
        for view in S.VIEWS:
            lay, r = make("vista " + view, title="V " + view, style="brillo", view=view, size_by="magnitud", timeline="sí" if view == "polo sur" else None,
                          layers=["Sismos"])
            if lay:
                check("sin escala ni norte: " + view, not any(isinstance(i, QgsLayoutItemScaleBar) for i in lay.items()))
                if view == "polo sur":
                    check("barras por año", sum(1 for i in lay.items() if i.type() and getattr(i, "id", str)().startswith("Tiempo")) == 12)
        for texture in S.TEXTURES:
            make("papel " + texture, title="P " + texture, style="atlas", texture=texture, layers=["Municipios"])
        lay, r = make("como John Nelson", title="Nelson", style="como los de John Nelson")
        check("John Nelson elige relieve si hay MDE", r and json.loads(lay.customProperty("owen_design"))["style"] == "dramatico")
        check("las capas del proyecto no cambian", [style_xml(ly) for ly in (zones, rivers, quakes)] == before)
        check("ni lo que se ve", {n.layerId(): n.isVisible() for n in P.layerTreeRoot().findLayers()} == visible)
        # ---- cambiar el que ya existe
        lay, r = make("cambio de estilo", tool="edit_layout_page", layout="Nelson", style="acuarela")
        opts = json.loads(lay.customProperty("owen_design"))
        check("se queda con el mismo nombre", lay.name() == "Nelson" and opts["style"] == "acuarela", opts)
        lay, r = make("agrega el lugar", tool="edit_layout_page", layout="Nelson", focus="Lugar 1", focus_effect="gris")
        lay, r = make("y el papel", tool="edit_layout_page", layout="Nelson", texture="doblado")
        opts = json.loads(lay.customProperty("owen_design"))
        check("conserva lo anterior", opts.get("focus") == "Lugar 1" and opts.get("focus_effect") == "gris" and opts.get("texture") == "doblado", opts)
        lay, r = make("quita el lugar", tool="edit_layout_page", layout="Nelson", focus="no", focus_effect="no")
        check("sin lugar", not json.loads(lay.customProperty("owen_design")).get("focus"))
        try:
            R.execute("edit_layout_page", {"layout": "Nelson", "focus_effect": "elevado"})
            check("sin lugar pregunta cuál", False)
        except Exception as exc:  # noqa: BLE001
            check("sin lugar pregunta cuál", "Qué lugar" in str(exc), str(exc))
        try:
            R.execute("design_map", {"style": "dramatico", "view": "globo"})
            check("relieve en el globo avisa", False)
        except Exception as exc:  # noqa: BLE001
            check("relieve en el globo avisa", "planeta" in str(exc), str(exc))
        n = len(P.mapLayers())
        r = R.execute("design_map", {"title": "Para deshacer", "style": "plumilla"})
        ow.get_tools()._undo[-1][1]()
        check("deshacer quita el mapa y sus capas privadas", LM.layoutByName("Para deshacer") is None and len(P.mapLayers()) == n, (n, len(P.mapLayers())))
        # ---- guardar y volver a abrir: el dibujo está en archivos y no se pierde
        names = ("E dramatico", "F elevado", "F gris", "V globo", "P doblado")
        want = {x: colors(picture(LM.layoutByName(x), os.path.join(tmp, "a.png"))) for x in names}
        P.write(os.path.join(tmp, "p.qgz"))
        P.clear()
        P.read(os.path.join(tmp, "p.qgz"))
        bad = [ly.name() for ly in P.mapLayers().values() if not ly.isValid()]
        check("todas las capas abren", not bad, bad)
        for x in names:
            got = colors(picture(P.layoutManager().layoutByName(x), os.path.join(tmp, "b.png")))
            check("igual al reabrir: " + x, abs(got - want[x]) <= .15 * want[x] + 3, (want[x], got))
        # ---- sin Internet y sin MDE
        for ly in list(P.mapLayersByName("MDE_prueba")):
            P.removeMapLayer(ly.id())
        os.remove(os.path.join(tmp, "MDE_prueba.tif")) if os.name != "nt" else None

        def off(url, path):
            import urllib.error
            raise urllib.error.URLError(OSError("Network is unreachable"))
        ART._fetch_tile = off
        try:
            R.execute("design_map", {"style": "dramatico", "title": "Sin red"})
            check("sin Internet avisa", False)
        except Exception as exc:  # noqa: BLE001
            check("sin Internet avisa claro", "urlopen" not in str(exc) and "nternet" in str(exc), str(exc))
            print("   ", exc)
        check("y no deja un layout a medias", P.layoutManager().layoutByName("Sin red") is None)
    except Exception:
        traceback.print_exc()
        check("sin errores", False)
    print("RESULTADO %d / %d" % (good, total))
    app.quit()


QTimer.singleShot(500, go)
app.exec()
