import os, sys, json, traceback
sys.path.insert(0,os.environ.get("OWEN_PLUGINS","/tmp/qt44/plugins"))
from qgis.core import *
from qgis.gui import QgsMapCanvas, QgsMessageBar, QgsLayerTreeView, QgsLayerTreeMapCanvasBridge
app=QgsApplication([],True); app.initQgis()
from processing.core.Processing import Processing; Processing.initialize()
from qgis.PyQt.QtWidgets import QMainWindow, QToolBar, QDockWidget, QWidget, QVBoxLayout
from qgis.PyQt.QtCore import QSize, QTimer, Qt
from qgis.PyQt.QtGui import QImage, QPainter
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
# GIF y video de mapas en el tiempo (2.52.0): fechas, término, columnas por año, tablas largas, capas y bandas por fecha.
import datetime
import random
import tempfile
total = good = 0


def check(name, cond, extra=""):
    global total, good
    total += 1
    good += bool(cond)
    print("OK" if cond else "MAL", name, extra if not cond else "")


def fails(name, call, words):
    try:
        out = call()
        check(name, False, out)
    except Exception as exc:  # noqa: BLE001
        check(name, words in str(exc), str(exc))


def layer(geom, fields, rows, name, crs="EPSG:4326"):
    lyr = QgsVectorLayer("%s?crs=%s&%s" % (geom, crs, "&".join("field=" + f for f in fields)), name, "memory")
    fs = []
    for g, attrs in rows:
        f = QgsFeature(lyr.fields())
        f.setGeometry(g)
        f.setAttributes(attrs)
        fs.append(f)
    ok, _ = lyr.dataProvider().addFeatures(fs)
    assert ok, name
    lyr.updateExtents()
    QgsProject.instance().addMapLayer(lyr)
    return lyr


def pt(x, y):
    return QgsGeometry.fromPointXY(QgsPointXY(x, y))


def cells(x0, y0, step, n=3):
    return [QgsGeometry.fromRect(QgsRectangle(x0 + step * (i % n), y0 + step * (i // n), x0 + step * (i % n + 1),
                                              y0 + step * (i // n + 1))) for i in range(n * n)]


def raster(path, bands, names=None):
    from osgeo import gdal, osr
    import numpy as np
    ds = gdal.GetDriverByName("GTiff").Create(path, 60, 40, len(bands), gdal.GDT_Float32)
    ds.SetGeoTransform((-101.0, 0.01, 0, 21.0, 0, -0.01))
    s = osr.SpatialReference()
    s.ImportFromEPSG(4326)
    ds.SetProjection(s.ExportToWkt())
    yy, xx = np.mgrid[0:40, 0:60]
    for i, v in enumerate(bands, 1):
        ds.GetRasterBand(i).WriteArray((v + 0.3 * np.sin(xx / 9.0) * np.cos(yy / 7.0)).astype("float32"))
        if names:
            ds.GetRasterBand(i).SetDescription(names[i - 1])
    ds = None


def gif_info(path):
    from PIL import Image
    with Image.open(path) as im:
        ms = 0
        for i in range(im.n_frames):
            im.seek(i)
            ms += im.info.get("duration", 0)
        return im.size, im.n_frames, ms / 1000.0


def go():
    try:
        tmp = tempfile.mkdtemp()
        P = QgsProject.instance()
        P.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
        P.writeEntry("owen", "output_folder", tmp)
        T = ow.get_tools()
        R = T.registry
        from owen.core import teach
        from owen.tools import animation_tools as A
        teach.LANG[0] = "es"
        random.seed(4)
        run = lambda **a: R.execute("make_time_animation", a)  # noqa: E731
        fails("proyecto vacío", run, "No hay capas")
        plain = layer("Point", ["nombre:string"], [(pt(-100, 20), ["a"])], "oficinas")
        fails("sin fechas lo explica", run, "campo con fecha o año")
        fails("capa sin fechas", lambda: run(layer="oficinas"), "no tiene fechas")
        P.removeMapLayer(plain.id())

        # 1. entidades con fecha
        rows = []
        for i in range(400):
            d = datetime.date(2019, 1, 1) + datetime.timedelta(days=int(1500 * random.random() ** 0.7))
            rows.append((pt(random.gauss(-101, 1.2), random.gauss(20, 0.8)), [d.isoformat(), random.choice("ABC"), d.year, "2025-01-01"]))
        fires = layer("Point", ["fecha:date", "causa:string", "anio:integer", "fecha_actualizacion:date"], rows, "incendios")
        before = fires.renderer().dump() if hasattr(fires.renderer(), "dump") else ""
        n_layers = len(P.mapLayers())
        r = run(layer="incendios")
        size, n, secs = gif_info(r["path"])
        print(r["message"])
        check("gif 16:9", size == (960, 540), size)
        check("paso automático por mes", r["frames"] == 50 and "mes" in r["message"], r)
        check("duración real del gif", abs(secs - r["seconds"]) < 0.6, (secs, r["seconds"]))
        check("acumulado", r["mode"] == "acumulado")
        check("la capa y el proyecto no cambian", len(P.mapLayers()) == n_layers and before == (
            fires.renderer().dump() if hasattr(fires.renderer(), "dump") else ""), len(P.mapLayers()))
        check("portada para el chat", os.path.exists(r["image"]))
        r = run(layer="incendios", step="año", mode="periodo", size="cuadrado", style="brillo", title="Incendios por año")
        check("por año", r["frames"] == 5 and r["labels"] == ["2019", "2023"], r)
        check("cuadrado", gif_info(r["path"])[0] == (720, 720))
        r = run(layer="incendios", start="2020", end="2020-06", step="semana")
        check("periodo pedido", r["frames"] in (26, 27) and "2020" in r["labels"][0], r["labels"])
        r = run(layer="incendios", step="hora")
        check("no inventa horas", "Los datos sólo dicen el día" in r["message"] and r["frames"] <= 300, r["message"])
        r = run(layer="incendios", step="trimestre", seconds=6)
        check("dura lo pedido", abs(gif_info(r["path"])[2] - 6) < 0.5, gif_info(r["path"]))
        fails("periodo sin datos", lambda: run(layer="incendios", start="1990", end="1995"), "No hay datos")
        fails("campo que no existe", lambda: run(layer="incendios", time_field="nada"), "no tiene el campo")
        fires.setRenderer(QgsCategorizedSymbolRenderer("causa", [QgsRendererCategory(c, QgsMarkerSymbol.createSimple(
            {"color": k}), "Causa " + c) for c, k in zip("ABC", ("#d1495b", "#2a7fa8", "#edae49"))]))
        r = run(layer="incendios", style="oscuro")
        check("respeta los colores de la persona", os.path.getsize(r["path"]) > 20000)
        # el dibujo por partes da lo mismo que dibujar todo
        same = []
        for parts in (True, False):
            job = A._Animation(T, "claro", "presentacion", "gif", None)
            job.load(A._pick(T, "incendios", None, None, None), None, None, None, "año", None, None, None)
            job.texts(None, None, None)
            job.place("datos")
            job._prepare()
            job.by_parts = parts
            imgs = list(job._data_images())[-1]
            whole = A._blank(QSize(*job.map_rect[2:]))
            p = QPainter(whole)
            for img, _o in imgs:
                p.drawImage(0, 0, img)
            p.end()
            same.append(whole.scaled(48, 27).convertToFormat(QImage.Format.Format_RGBA8888))
        diff = sum(abs(same[0].pixelColor(x, y).alpha() - same[1].pixelColor(x, y).alpha()) for x in range(48) for y in range(27))
        check("por partes = completo", diff / (48.0 * 27) < 6, diff / (48.0 * 27))
        P.removeMapLayer(fires.id())

        # 2. fechas en texto día/mes y con término
        rows = []
        for i in range(60):
            d = datetime.date(2021, 1, 1) + datetime.timedelta(days=i * 10)
            e = d + datetime.timedelta(days=45)
            rows.append((pt(-99 + 0.02 * (i % 10), 19 + 0.02 * (i // 10)), [d.strftime("%d/%m/%Y"), e.strftime("%d/%m/%Y") if i % 5
                                                                      else None]))
        works = layer("Point", ["fecha_inicio:string", "fecha_fin:string"], rows, "obras")
        job = A._Animation(T, "claro", "carta", "gif", None)
        job.load(A._pick(T, "obras", None, None, None), None, None, None, "mes", None, None, None)
        check("reconoce el término", job.interval and job.mode == "periodo", (job.interval, job.mode))
        live = len(sum(job.enter[:12], [])) - len(sum(job.leave[:12], []))
        check("se van al terminar", 0 < live < len(sum(job.enter[:12], [])), live)
        r = run(layer="obras", size="historia")
        check("vertical", gif_info(r["path"])[0] == (540, 960))
        P.removeMapLayer(works.id())

        # 3. una columna por año
        rows = [(g, ["Municipio %d" % i, 1000 * (i + 1), 1500 * (i + 1), 2100 * (i + 1), i]) for i, g in enumerate(cells(-104, 18, 1.5))]
        muni = layer("Polygon", ["NOMGEO:string", "POB_2000:integer", "POB_2010:integer", "POB_2020:integer", "CVE:integer"],
                     rows, "municipios")
        r = run(layer="municipios", style="pastel")
        print(r["message"])
        check("columnas por año", r["frames"] == 3 and r["labels"] == ["2000", "2020"], r)
        r = run(layer="municipios", value="POB")
        check("por el nombre de la variable", r["frames"] == 3)
        fails("variable que no está", lambda: run(layer="municipios", value="VIV"), "no tiene columnas por año")

        # 4. cada zona repetida en cada año
        rows = []
        for y in range(2015, 2021):
            rows += [(g, ["Mun %d" % i, y, 5.0 * i + y - 2015]) for i, g in enumerate(cells(-104, 18, 1.5))]
        panel = layer("Polygon", ["NOMGEO:string", "anio:integer", "tasa:double"], rows, "pobreza")
        r = run(layer="pobreza")
        check("tabla larga", r["frames"] == 6 and r["mode"] == "periodo", r)
        P.removeMapLayer(panel.id())

        # 5. una capa por fecha, y bandas con fecha
        for y, v in ((2018, 0.2), (2020, 0.4), (2021, 0.35), (2024, 0.6)):
            path = os.path.join(tmp, "n%d.tif" % y)
            raster(path, [v])
            P.addMapLayer(QgsRasterLayer(path, "NDVI_%d" % y))
        r = run(layer="ndvi")
        print(r["message"])
        check("una capa por fecha", r["frames"] == 4 and r["labels"] == ["2018", "2024"], r)
        r = run(layers=["NDVI_2018", "NDVI_2024"], style="academico")
        check("dos capas elegidas", r["frames"] == 2)
        fails("capas sin fecha en el nombre", lambda: run(layers=["NDVI_2018", "municipios"]), "su año o su fecha")
        path = os.path.join(tmp, "pila.tif")
        raster(path, [1, 5, 9], ["lluvia 2020-01", "lluvia 2020-02", "lluvia 2020-03"])
        P.addMapLayer(QgsRasterLayer(path, "chirps"))
        r = run(layer="chirps")
        check("bandas con fecha", r["frames"] == 3 and r["labels"] == ["enero 2020", "marzo 2020"], r)
        found = R.execute("list_time_layers", {})
        print(found["message"])
        check("lista lo que se puede animar", {"NDVI", "municipios", "chirps"} <= {x["name"].upper() if x["name"] == "ndvi" else
                                                                                  x["name"] for x in found["layers"]}, found)

        # 6. video, si la computadora tiene ffmpeg; sin él y sin red queda el GIF
        from owen.core import anim_export as X
        exe = X.find_ffmpeg(tmp)
        if exe:
            r = run(layer="municipios", format="ambos", size="cuadrado", seconds=4)
            check("video y gif juntos", [p[-3:] for p in r["paths"]] == ["gif", "mp4"] and all(
                os.path.getsize(p) > 5000 for p in r["paths"]), r)
            with open(r["paths"][1], "rb") as fh:
                check("mp4 de verdad", fh.read(12)[4:8] == b"ftyp")
        find, inst = X.find_ffmpeg, X.install_ffmpeg

        def broken(*a):
            raise OSError("sin red")
        X.find_ffmpeg, X.install_ffmpeg = (lambda folder: None), broken
        r = run(layer="municipios", format="mp4")
        X.find_ffmpeg, X.install_ffmpeg = find, inst
        check("sin red queda el gif y lo dice", r["path"].endswith(".gif") and "No pude bajar ffmpeg" in r["message"], r)
        # Detener no deja archivos a medias
        from owen.tools import background
        have = set(os.listdir(tmp))
        background.cancel_current()
        try:
            run(layer="municipios")
            check("detener", False)
        except background.Cancelled:
            check("detener", set(os.listdir(tmp)) == have, set(os.listdir(tmp)) - have)
        background.reset_cancel()
        first = run(layer="municipios")["path"]
        with open(first, "rb") as fh:
            before = fh.read()
        second = run(layer="municipios")["path"]
        with open(first, "rb") as fh:
            check("no pisa archivos", second != first and os.path.exists(second) and fh.read() == before, (first, second))
        teach.LANG[0] = "en"
        r = run(layer="chirps")
        check("cuadros en inglés", r["labels"] == ["January 2020", "March 2020"], r["labels"])
        out = os.environ.get("OWEN_ANIM_OUT")
        if out:
            import shutil
            for f in os.listdir(tmp):
                if f.endswith((".gif", ".mp4", ".png")):
                    shutil.copy(os.path.join(tmp, f), out)
    except Exception:
        traceback.print_exc()
    print("RESULTADO %d / %d" % (good, total))
    app.quit()


QTimer.singleShot(500, go)
app.exec()
app.exitQgis()
