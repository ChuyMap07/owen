# Escenas 3D en pestañas: paredes, capas del mapa, guardar y reabrir el proyecto, ventana aparte y cierre. Ver correr.sh
import os, sys, time, traceback
import numpy as np
from osgeo import gdal, osr
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import QApplication, QMessageBox
from qgis.core import QgsFeature, QgsGeometry, QgsProject, QgsRasterLayer, QgsRectangle, QgsVectorLayer, QgsVectorFileWriter
import qgis.utils
import ayuda

OUT, WORK = os.environ["OWEN_OUT"], os.environ["OWEN_WORK"]
import faulthandler
TRACE = open(OUT + ".pila", "w")
faulthandler.dump_traceback_later(60, file=TRACE)          # si algo se traba, dónde
SHOTS = os.environ.get("OWEN_CAPTURAS")
lines = []


def log(text):
    lines.append(text)
    with open(OUT, "w") as f:
        f.write("\n".join(lines) + "\n")


def ck(name, ok, extra=""):
    log(("OK   " if ok else "FAIL ") + name + ("  -> %s" % (extra,) if extra != "" and not ok else ""))


def pump(seconds=.4):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, 52)      # los borrados aplazados: dentro de esta espera Qt no los hace solo
        time.sleep(.02)


def shot(name):
    pump(.3)
    image = QApplication.primaryScreen().grabWindow(0).toImage()
    if SHOTS:
        image.save(os.path.join(SHOTS, name + ".png"))
    return image


def brown(image):
    """Cuántos puntos tienen el color de las paredes."""
    n = 0
    for x in range(0, image.width(), 4):
        for y in range(0, image.height(), 4):
            c = image.pixelColor(x, y)
            r, g, b = c.red(), c.green(), c.blue()
            n += 60 < r < 180 and .75 < g / r < .92 and .55 < b / r < .8
    return n


def ground(path):
    n, cell = 300, 30
    y, x = np.mgrid[0:n, 0:n]
    z = 900 + 500 * np.exp(-((x - 150) ** 2 + (y - 120) ** 2) / 3500) + 60 * np.sin(x / 22) * np.cos(y / 30)
    ds = gdal.GetDriverByName("GTiff").Create(path, n, n, 1, gdal.GDT_Float32)
    srs = osr.SpatialReference(); srs.ImportFromEPSG(32614)
    ds.SetProjection(srs.ExportToWkt()); ds.SetGeoTransform((500000, cell, 0, 2500000, 0, -cell))
    ds.GetRasterBand(1).WriteArray(z)
    ds = None
    return QgsRasterLayer(path, "MDE de prueba")


def houses(path):
    mem = QgsVectorLayer("Polygon?crs=EPSG:32614&field=pisos:integer", "Casas", "memory")
    feats = []
    for i in range(36):
        f = QgsFeature(mem.fields())
        x, y = 501500 + (i % 6) * 500, 2492600 + (i // 6) * 500
        f.setGeometry(QgsGeometry.fromRect(QgsRectangle(x, y, x + 220, y + 220))); f.setAttributes([10 + i])
        feats.append(f)
    mem.dataProvider().addFeatures(feats)
    opt = QgsVectorFileWriter.SaveVectorOptions(); opt.layerName = "casas"
    QgsVectorFileWriter.writeAsVectorFormatV3(mem, path, QgsProject.instance().transformContext(), opt)
    return QgsVectorLayer(path, "Casas", "ogr")


def python_error(kind, value, trace, *_a, **_k):
    log("PYTHON " + "".join(traceback.format_exception(kind, value, trace)))


sys.excepthook = python_error
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)


def run():
    iface, prj, win = qgis.utils.iface, QgsProject.instance(), qgis.utils.iface.mainWindow()
    try:
        win.showMaximized()
        ayuda.encender(); pump(1)
        from owen.core import maps, settings
        from owen.tools import scene_view
        settings.set_("download_dir", WORK)
        plugin = qgis.utils.plugins["owen"]
        t = plugin.get_tools()
        do = lambda tool, **a: t.registry.execute(tool, a)
        dem = ground(os.path.join(WORK, "mde.tif")); prj.setCrs(dem.crs()); prj.addMapLayer(dem)
        casas = houses(os.path.join(WORK, "casas.gpkg")); prj.addMapLayer(casas)
        iface.mapCanvas().setExtent(dem.extent()); pump(1)
        if not scene_view.ready(iface):
            ck("en esta versión la escena sale como página web", True)
            return
        m, book = maps.manager(), scene_view.book()
        r = do("view_3d", area="MDE de prueba", layer="Casas", exaggeration=2)
        log("     " + r["message"].replace("\n", " | ")); pump(4)
        ck("hay una escena", len(book.items()) == 1, book.items())
        sid = book.items()[0][0]
        scene = book.scenes[sid]
        ck("en su propia pestaña", m.active_view_key == "scene:" + sid and m.view_stack.currentWidget() is m.scene_pages[sid], m.active_view_key)
        ck("la barra de pestañas está en la escena", m.strip.isVisible() and m.strip.window() is win)
        names = [x.name() for x in scene.canvas.mapSettings().layers()]
        ck("lleva paredes, casas, mapa y relieve", names[0] == "Paredes" and "Casas" in names and names[-1] == "Relieve", names)
        a = brown(shot("escena"))
        ck("se ven las paredes", a > 250, a)
        book.change(sid, walls=False); pump(2)
        b = brown(shot("sin_paredes"))
        ck("y se quitan", b < a / 3, (a, b))
        book.change(sid, walls=True, exaggeration=3, side="oeste"); pump(3)
        shot("oeste_x3")
        ck("cambian relieve y vista", scene.canvas.mapSettings().terrainSettings().verticalScale() == 3 and scene.data["side"] == "oeste")
        m._show_map_view(m.active_id); m.active_view_key = "map:" + m.active_id; m._sync_tab(); pump(1)
        shot("mapa")
        prj.layerTreeRoot().findLayer(casas.id()).setItemVisibilityChecked(False); pump(1)
        ck("la escena sigue las capas del mapa", "Casas" not in [x.name() for x in scene.canvas.mapSettings().layers()]
           and scene.canvas.mapSettings().layers()[0].name() == "Paredes", [x.name() for x in scene.canvas.mapSettings().layers()])
        prj.layerTreeRoot().findLayer(casas.id()).setItemVisibilityChecked(True); pump(1)
        m.catalog_open("scene:" + sid); pump(3)
        c = brown(shot("de_regreso"))
        ck("al volver a la pestaña se ve la escena", c > 200, c)
        m.add_map(); pump(1)
        ck("otro mapa no le quita sus capas", "Casas" in [x.name() for x in scene.canvas.mapSettings().layers()], [x.name() for x in scene.canvas.mapSettings().layers()])
        m.catalog_open("scene:" + sid); pump(2); shot("con_otro_mapa")
        m.open_map(m.maps[0]["id"]); pump(1)
        m.scene_to_window(sid, 0); pump(3); shot("ventana")
        page = m.scene_pages[sid]
        ck("sale a su propia ventana", page.isWindow() and page.isVisible())
        page.close(); pump(3); shot("regresa")
        ck("al cerrar la ventana regresa a su pestaña", not page.isWindow() and m.view_stack.currentWidget() is page)
        do("view_3d", area="MDE de prueba", look_from="norte"); pump(2)
        ck("la misma zona usa la misma pestaña", len(book.items()) == 1, book.items())
        book.rename(sid, "Cerro"); m._refresh_tabs()
        path = os.path.join(WORK, "p.qgz"); prj.write(path); pump(1)
        prj.clear(); pump(1)
        ck("al vaciar el proyecto no queda nada", not book.items() and not m.scene_pages and not iface.mapCanvases3D(), (book.items(), m.scene_pages))
        iface.addProject(path); pump(3)
        ck("el proyecto recuerda la escena", book.items() == [(sid, "Cerro")] and sid in m.scene_pages, (book.items(), list(m.scene_pages)))
        ck("sin abrir la vista 3D todavía", not iface.mapCanvases3D(), len(iface.mapCanvases3D()))
        ck("con su cámara", bool(book.scenes[sid].data["camera"]), book.scenes[sid].data)
        m.catalog_open("scene:" + sid); pump(4)
        d = brown(shot("reabierta"))
        ck("y se abre al entrar", len(iface.mapCanvases3D()) == 1 and d > 200, d)
        m.catalog_close("scene:" + sid); pump(1)
        ck("cerrar la vista la deja en el Catálogo", book.items() and not m.scene_pages and not iface.mapCanvases3D())
        m.catalog_open("scene:" + sid); pump(3)
        iface.closeMapCanvas3D(book.scenes[sid].native); pump(1)
        ck("si QGIS cierra la vista, la pestaña lo dice", m.scene_pages[sid].wait.isVisible() and book.scenes[sid].canvas is None,
           (m.scene_pages[sid].wait.isVisible(), book.scenes[sid].native, scene_view._alive(book.scenes[sid].widget), iface.mapCanvases3D()))
        m.catalog_delete("scene:" + sid); pump(1)
        ck("se elimina", not book.items() and not m.scene_pages)
        do("view_3d", area="MDE de prueba"); pump(2)
        qgis.utils.unloadPlugin("owen"); pump(1)
        ck("al apagar Owen no quedan vistas 3D", not iface.mapCanvases3D() and win.centralWidget() is not None, (iface.mapCanvases3D(), win.centralWidget()))
    except Exception:
        log("EXC " + traceback.format_exc())
    finally:
        log("FIN")
        os._exit(0)


QTimer.singleShot(3000, run)
