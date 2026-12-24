# Escenas 3D en pestañas: paredes, capas del mapa, guardar y reabrir el proyecto, ventana aparte y cierre. Ver correr.sh
import os, sys, time, traceback
import numpy as np
from osgeo import gdal, osr
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import QApplication, QMessageBox
from qgis.core import QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsProject, QgsRasterLayer, QgsRectangle, QgsVectorLayer, QgsVectorFileWriter
import qgis.utils
import ayuda

OUT, WORK = os.environ["OWEN_OUT"], os.environ["OWEN_WORK"]
import faulthandler
TRACE = open(OUT + ".pila", "w")
faulthandler.dump_traceback_later(200, file=TRACE)          # si algo se traba, dónde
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


def ground_at(path, place):
    from qgis.core import QgsCoordinateTransform, QgsPointXY
    layer = QgsRasterLayer(path, "x")
    way = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), layer.crs(), QgsProject.instance())
    return layer.dataProvider().sample(way.transform(QgsPointXY(*place[:2])), 1)[0]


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
        for crs in ("", "EPSG:4326"):        # con el proyecto vacío QGIS se quedaba trabado al crear su vista
            prj.clear(); prj.setCrs(QgsCoordinateReferenceSystem(crs)); pump(.3)
            sid0, _f = scene_view.start(iface).open({"name": "Vacío", "dem": os.path.join(WORK, "mde.tif"), "rect": [500000, 2491000, 509000, 2500000], "epsg": 32614,
                                                     "exaggeration": 2.0, "side": "sur", "walls": True})
            pump(1)
            ck("abre con el proyecto vacío «%s»" % crs, book.scenes[sid0].canvas is not None and prj.viewSettings().presetFullExtent().isNull())
        prj.clear(); pump(.3)
        blank = book.create(); pump(.5); shot("vacia")
        ck("sin mapa, la escena pregunta la zona en su pestaña", m.scene_pages[blank].setup is not None and m.scene_pages[blank].setup.isVisible())
        ck("y no se guarda hasta tenerla", book._text() == "[]", book._text())
        m.catalog_close("scene:" + blank); pump(.3)
        ck("cerrarla no deja rastro", not book.items(), book.items())
        prj.clear(); prj.setCrs(QgsCoordinateReferenceSystem("EPSG:32614")); pump(.5)
        dem = ground(os.path.join(WORK, "mde2.tif")); prj.addMapLayer(dem)
        casas = houses(os.path.join(WORK, "casas2.gpkg")); prj.addMapLayer(casas); iface.mapCanvas().setExtent(dem.extent()); pump(.5)
        # ---- escena nueva desde la barra de pestañas
        ck("«Escena» está en la barra y en «+»", m.btn_scene.text() == "Escena" and any("escena" in a.text().lower() for a in m.btn_add.menu().actions()))
        m.btn_scene.click(); pump(5)
        new = book.items()
        ck("un clic abre la «Escena 1» con lo que se ve en el mapa", [n for _k, n in new] == ["Escena 1"] and book.scenes[new[0][0]].canvas is not None, new)
        page = m.scene_pages[new[0][0]]
        log("     " + (page.setup.said.text() if page.setup else ""))
        shot("nueva")
        from qgis.PyQt.QtWidgets import QToolBar
        ck("la cinta sustituye a las barras de QGIS", page.ribbon.isVisible() and not any(b.isVisible() for b in win.findChildren(QToolBar) if b.parent() is win and b.objectName() not in ("OwenSideTab", "OwenSceneRibbon"))
           and win.menuBar().isVisible(), [b.objectName() for b in win.findChildren(QToolBar) if b.isVisible()])
        for i in range(page.ribbon.bar.count()):
            page.ribbon.bar.setCurrentIndex(i); shot("cinta_%d" % i)
        page.ribbon.bar.setCurrentIndex(0)
        ck("el Contenido separa 3D, 2D y suelo", [page.contents.tree.topLevelItem(0).child(i).text(0) for i in range(3)] == ["Capas 3D", "Capas 2D", "Superficies de elevación"])
        ck("las casas empiezan tendidas", [page.contents.tree.topLevelItem(0).child(1).child(i).text(0) for i in range(2)] == ["Casas", "MDE de prueba"]
           and page.contents.tree.topLevelItem(0).child(0).childCount() == 0)
        page.lift(casas.id(), True); pump(1)
        ck("y se pueden levantar", page.contents.tree.topLevelItem(0).child(0).childCount() == 1 and casas.renderer3D() is not None)
        page._put(extrusion="plana", height="pisos", unit="pisos"); pump(1.5); shot("levantadas")
        page.show_layer(casas.id(), False); pump(1)
        ck("la casilla apaga la capa en el mapa", not prj.layerTreeRoot().findLayer(casas.id()).isVisible())
        page.show_layer(casas.id(), True); pump(.5)
        nsid = new[0][0]
        was = book.camera(nsid); page.act("acercar"); pump(.4)
        ck("acerca", book.camera(nsid)[3] < was[3], (was, book.camera(nsid)))
        book.turn(nsid, 40); pump(.4)
        ck("gira", abs(book.camera(nsid)[5] - 40) < 1, book.camera(nsid))
        page.act("al_norte"); pump(.4)
        ck("vuelve al norte", book.camera(nsid)[5] < 1 or book.camera(nsid)[5] > 359, book.camera(nsid))
        book.zoom(nsid, distance=5000); pump(.5)
        ck("la barra de estado dice la distancia", page.height_box.currentText() == "5 000 m", page.height_box.currentText())
        book.add_bookmark(nsid, "Cima"); page.act("todo"); pump(.4); book.go_bookmark(nsid, 0); pump(.4)
        ck("un marcador regresa la cámara", abs(book.camera(nsid)[3] - 5000) < 5, book.camera(nsid))
        from qgis.PyQt.QtCore import QPoint
        page.act("arriba"); pump(1)
        found = book.under(nsid, page.glass.mapToGlobal(QPoint(page.glass.width() // 2, page.glass.height() // 2)))
        ck("las coordenadas bajo el ratón", found is None if not hasattr(book.scenes[nsid].canvas, "castRay") else found is not None and abs(found[2] - ground_at(book.scenes[nsid].data["dem"], found)) < 25, found)
        log("     bajo el ratón: %s" % (found,))
        ck("el navegador está sobre la vista", page.navigator is not None and page.navigator.isVisible(), page.navigator)
        for name, key in (("m3DActionEnableShadows", "sombras"), ("m3DActionIdentify", "identificar")):
            page.ribbon.named[key].click(); pump(.4)
            ck("la cinta maneja la vista: " + key, book.action(nsid, name).isChecked() and page.ribbon.named[key].isChecked())
        shot("sombras")
        m.open_map(m.maps[0]["id"]); pump(1)
        plugin = qgis.utils.plugins["owen"]
        at = lambda: [w.mapTo(win, w.rect().topLeft()) for w in (m.tabbar, plugin.main.tab.button, plugin.catalog_tab)]
        first = at(); shot("altura_mapa")
        m.catalog_open("scene:" + nsid); pump(1.5)
        ck("nada brinca de mapa a escena: ni las pestañas ni Owen", at() == first, (first, at())); shot("altura_escena")
        page.ribbon.bar.setCurrentIndex(0); pump(.3); shot("altura_mapa_cinta")
        page.ribbon.bar.setCurrentIndex(1); pump(.3); shot("altura_vista")
        ck("ni al cambiar de pestaña en la cinta", at() == first, (first, at()))
        m.open_map(m.maps[0]["id"]); pump(.5)
        ck("ni al regresar", at() == first and page.ribbon.parentWidget() is page, (first, at()))
        m.catalog_open("scene:" + nsid); pump(1)
        # QGIS 4.0 no pone nombre a esas acciones: se encuentran por su texto
        from qgis.PyQt.QtWidgets import QToolBar
        named = {n: book.action(nsid, n) for n in scene_view.ACTION_TEXT}
        ck("todas las acciones existen por nombre", all(named.values()), [n for n, a in named.items() if a is None])
        for n, a in named.items():
            a.setObjectName("")
        ck("sin nombre se encuentran por su texto", all(book.action(nsid, n) is a for n, a in named.items()),
           [n for n, a in named.items() if book.action(nsid, n) is not a])
        for n, a in named.items():
            a.setObjectName(n)
        ck("no se ve ninguna barra de QGIS en la escena", not any(b.isVisible() for b in page.content.findChildren(QToolBar)))
        page.new_zone(); pump(.5); shot("zona")
        ck("cambiar de zona se puede cancelar", page.setup.b_back.isVisible())
        page.setup.b_back.click(); pump(.5)
        ck("y la escena sigue ahí", page.setup is None and page.content.isVisible())
        m.open_map(m.maps[0]["id"]); pump(1)
        ck("al volver al mapa regresan las barras de QGIS", any(b.isVisible() for b in win.findChildren(QToolBar) if b.parent() is win))
        ck("el navegador se va con la escena", not page.navigator.isVisible())
        shot("mapa_con_boton")
        m.catalog_delete("scene:" + nsid); pump(.5)
        from owen.core import symbol3d
        casas.setRenderer3D(None); casas.removeCustomProperty(symbol3d.KEY)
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
        r = do("relief_3d", kind="terrazas"); pump(3); shot("terrazas")
        log("     " + r["message"])
        terraces = [x for x in prj.mapLayers().values() if x.customProperty("owen_relieve3d") == "terrazas"][0]
        ck("las terrazas quitan las paredes sueltas", "Paredes" not in [x.name() for x in scene.canvas.mapSettings().layers()])
        ck("las terrazas cubren toda la zona", abs(sum(f.geometry().area() for f in terraces.getFeatures()) / 81e6 - 1) < .01,
           sum(f.geometry().area() for f in terraces.getFeatures()))
        book.change(sid, exaggeration=4); pump(2); shot("terrazas_x4")
        ck("crecen con el relieve", terraces.customProperty("owen_escala3d") == 4, terraces.customProperty("owen_escala3d"))
        r = do("relief_3d", kind="curvas", interval=50); pump(3); shot("curvas")
        log("     " + r["message"])
        ck("las curvas ocultan las terrazas", not prj.layerTreeRoot().findLayer(terraces.id()).isVisible()
           and "Paredes" in [x.name() for x in scene.canvas.mapSettings().layers()])
        page.show_panel(True); pump(1); page.panel.pick.setCurrentIndex(page.panel.pick.findText("Casas")); pump(1)
        ck("el panel lee la capa", page.panel.layer is casas and page.panel.fields["extrusion"].currentData() == "plana", page.panel.config())
        page.panel.fields["height"].setField("pisos"); page.panel.fields["unit"].setCurrentIndex(page.panel.fields["unit"].findData("pisos"))
        page.panel.fields["colors"].setCurrentIndex(0); page.panel.fields["edges"].setChecked(True); pump(3); shot("panel")
        from owen.core import symbol3d
        now = symbol3d.saved(casas)
        ck("y la cambia", now["unit"] == "pisos" and now["height"] == "pisos" and now["edges"], now)
        r = do("style_3d", layer="Casas", height="300", color="rojo"); pump(2); shot("rojo")
        ck("también desde el chat", symbol3d.saved(casas)["height_value"] == 300 and symbol3d.saved(casas)["color"] == "#e31a1c" and page.panel.fields["height_value"].value() == 300, (r, symbol3d.saved(casas)))
        page.show_panel(False)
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
