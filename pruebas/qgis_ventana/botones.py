# Todos los botones de la escena 3D, pulsados uno por uno: cinta, menús, Contenido, navegador, panel de simbología y barra de estado.
# De cada uno se mira su efecto (la cámara, la capa, la imagen o el archivo), no sólo que no truene. Ver correr.sh
import os, sys, time, traceback
import numpy as np
from osgeo import gdal, osr
from qgis.PyQt.QtCore import QEvent, QPoint, QPointF, Qt, QTimer
from qgis.PyQt.QtGui import QColor, QImage, QMouseEvent
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtWidgets import QApplication, QColorDialog, QDialog, QDialogButtonBox, QDockWidget, QFileDialog, QInputDialog, QLineEdit, QMessageBox
from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsRasterLayer, QgsRectangle, QgsVectorLayer
import qgis.utils
import ayuda
import faulthandler

OUT, WORK, SHOTS = os.environ["OWEN_OUT"], os.environ["OWEN_WORK"], os.environ.get("OWEN_CAPTURAS")
faulthandler.dump_traceback_later(600, file=open(OUT + ".pila", "w"))
lines, LEFT = [], Qt.MouseButton.LeftButton


def log(text):
    lines.append(text)
    with open(OUT, "w") as f:
        f.write("\n".join(lines) + "\n")


def ck(name, ok, extra=""):
    log(("OK   " if ok else "FAIL ") + name + ("  -> %s" % (extra,) if not ok else ""))


def pump(seconds=.4):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, 52)
        time.sleep(.02)


def pixels(name=""):
    win = qgis.utils.iface.mainWindow()
    if not win.isActiveWindow() and QApplication.activeWindow() is None:      # otra ventana la tapa: la imagen sería la de otro programa
        win.raise_(); win.activateWindow(); pump(.4)
        if QApplication.activeWindow() is None:
            log("     AVISO: otra ventana tapa a QGIS; lo que se mira en la imagen no vale")
            name = ""
    pump(.3)
    win = qgis.utils.iface.mainWindow()          # sólo la ventana de QGIS: en la PC de alguien no se toca lo demás de su pantalla
    at = win.mapToGlobal(QPoint(0, 0)) - win.screen().geometry().topLeft()
    image = win.screen().grabWindow(0, at.x(), at.y(), win.width(), win.height()).toImage().convertToFormat(QImage.Format.Format_RGB32)
    if SHOTS and name:
        image.save(os.path.join(SHOTS, "b_" + name + ".png"))
    bits = image.constBits()
    bits.setsize(image.sizeInBytes())
    return np.frombuffer(bits, np.uint8).reshape(image.height(), image.width(), 4)[..., :3].astype(int).copy()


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


def memory(kind, name, shapes):
    layer = QgsVectorLayer("%s?crs=EPSG:32614&field=pisos:integer" % kind, name, "memory")
    feats = []
    for i, g in enumerate(shapes):
        f = QgsFeature(layer.fields()); f.setGeometry(g); f.setAttributes([10 + i]); feats.append(f)
    layer.dataProvider().addFeatures(feats); layer.updateExtents()
    QgsProject.instance().addMapLayer(layer)
    return layer


sys.excepthook = lambda k, v, t, *_: log("PYTHON " + "".join(traceback.format_exception(k, v, t)))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)


def popup(open_it, path, seen=None):
    """Abre un menú de verdad y elige una de sus opciones (`path`: textos, por si hay submenú)."""
    did = []

    def choose():
        menu = QApplication.activePopupWidget()
        if menu is None:
            did.append("no se abrió el menú")
            return
        top = menu
        for i, text in enumerate(path):
            a = next((a for a in menu.actions() if a.text().replace("&", "").startswith(text)), None)
            if a is None:
                did.append("no está «%s»: %s" % (text, [x.text() for x in menu.actions()]))
                break
            if a.menu() is not None and i < len(path) - 1:
                menu = a.menu()
            else:
                QTimer.singleShot(0, a.trigger)
        if seen is not None:
            seen.extend((x.text(), x.isChecked()) for x in top.actions())
        top.close()
    QTimer.singleShot(250, choose)
    open_it(); pump(.6)
    if did:
        log("FAIL menú  -> %s" % did)


def run():
    iface, prj, win = qgis.utils.iface, QgsProject.instance(), qgis.utils.iface.mainWindow()
    try:
        win.showMaximized(); win.resize(1590, 960); ayuda.encender(); pump(1)
        from owen.core import maps, settings, symbol3d, symbology
        from owen.tools import scene_view
        settings.set_("download_dir", WORK)
        plugin = qgis.utils.plugins["owen"]
        if not scene_view.ready(iface):
            ck("en esta versión la escena sale como página web", True)
            return
        dem = ground(os.path.join(WORK, "mde.tif")); prj.setCrs(dem.crs()); prj.addMapLayer(dem)
        casas = memory("Polygon", "Casas", [QgsGeometry.fromRect(QgsRectangle(x, y, x + 400, y + 400)) for y in range(2492600, 2495600, 700) for x in range(501500, 507000, 800)])
        ruta = memory("LineString", "Ruta", [QgsGeometry.fromPolylineXY([QgsPointXY(500500, 2497000), QgsPointXY(508500, 2498500)])])
        pozos = memory("Point", "Pozos", [QgsGeometry.fromPointXY(QgsPointXY(501000 + i * 1200, 2499000)) for i in range(6)])
        iface.mapCanvas().setExtent(dem.extent()); pump(1)
        m, book = maps.manager(), scene_view.book()
        log("     lienzo %dx%d, extensión %s" % (iface.mapCanvas().width(), iface.mapCanvas().height(), iface.mapCanvas().extent().toString(0)))
        QTest.mouseClick(m.btn_scene, LEFT); pump(5)
        sid = book.items()[0][0]; page = m.scene_pages[sid]; scene = book.scenes[sid]; r = page.ribbon
        log("     terreno: %s; luces: %s" % (book.state(sid)["dem"], [(type(x).__name__, x.direction().toString(2) if hasattr(x, "direction") else "") for x in scene.canvas.mapSettings().lightSources()]))
        cam = lambda: book.camera(sid)

        def view(name=""):
            """Los puntos de la vista 3D en la pantalla, sin el navegador."""
            g, p, all_ = page.glass, page.glass.mapToGlobal(QPoint(0, 0)) - win.mapToGlobal(QPoint(0, 0)), pixels(name)
            k = all_.shape[1] / win.width()      # la pantalla puede estar al 150 %
            return all_[int(p.y() * k):int((p.y() + g.height() - 140) * k), int(p.x() * k):int((p.x() + g.width()) * k)]

        def changed(a, b):
            return 0 if a.shape != b.shape else float((np.abs(a - b).max(axis=2) > 12).mean())

        def go(key):
            """A la pestaña donde está el botón."""
            b = r.named[key]
            for i, (p, _g) in enumerate(r.pages):
                if p.isAncestorOf(b):
                    r.bar.setCurrentIndex(i)
            pump(.15)
            return b

        def click(key, wait=.5):
            b = go(key)
            if not b.isEnabled() or not b.isVisible():
                ck("«%s» se puede pulsar" % key, False, (b.isEnabled(), b.isVisible()))
            QTest.mouseClick(b, LEFT); pump(wait)

        def pick(key, *path, seen=None):
            b = go(key)
            popup(lambda: QTest.mouseClick(b, LEFT), path, seen)

        def mouse(kind, x, y, button=LEFT, held=None):
            c = scene.canvas
            p = QPointF(x, y)
            QApplication.sendEvent(c, QMouseEvent(kind, p, QPointF(c.mapToGlobal(QPoint(int(x), int(y)))), button, held if held is not None else button, Qt.KeyboardModifier.NoModifier))

        def heard():
            from qgis.PyQt.QtWidgets import QTreeWidget
            dock = next((d for d in win.findChildren(QDockWidget) if d.objectName() == "IdentifyResultsDock"), None)
            return {t.topLevelItem(i).text(0) for t in (dock.findChildren(QTreeWidget) if dock else ()) for i in range(t.topLevelItemCount())} - {""}

        def tap(x, y, wait=.5):
            mouse(QEvent.Type.MouseMove, x, y, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton)
            mouse(QEvent.Type.MouseButtonPress, x, y); mouse(QEvent.Type.MouseButtonRelease, x, y, held=Qt.MouseButton.NoButton); pump(wait)

        def apply_plan():
            """El botón escribe la petición en el chat: falta «Aplicar»."""
            from qgis.PyQt.QtWidgets import QPushButton
            for _ in range(20):
                b = next((b for b in plugin.main.dock.findChildren(QPushButton) if b.isVisible() and b.isEnabled() and b.text() == "Aplicar"), None)
                if b is not None:
                    b.click()
                    return
                pump(.3)

        def part(name, work):
            log("-- " + name)
            try:
                work()
            except Exception:
                log("EXC " + traceback.format_exc())

        def mapa():
            click("explorar"); ck("Explorar", book.action(sid, "m3DActionCameraControl").isChecked() and r.named["explorar"].isChecked())
            a = cam(); click("acercar"); b = cam(); ck("Acercar", b[3] < a[3] * .8, (a, b))
            click("alejar"); ck("Alejar", abs(cam()[3] / a[3] - 1) < .02, (a, cam()))
            book.zoom(sid, distance=3000); click("todo"); ck("Ver todo", cam()[3] > 8000, cam())
            QInputDialog.getText = staticmethod(lambda *x, **k: ("Cima", True))
            book.zoom(sid, distance=4000); pump(.3)
            pick("marcadores", "Guardar esta vista"); ck("Marcadores: guardar", [n for n, _c in book.bookmarks(sid)] == ["Cima"], book.bookmarks(sid))
            click("todo"); pick("marcadores", "Cima"); ck("Marcadores: volver", abs(cam()[3] - 4000) < 10, cam())
            pick("marcadores", "Quitar", "Cima"); ck("Marcadores: quitar", not book.bookmarks(sid), book.bookmarks(sid))
            click("todo")
            click("datos", 1.5)
            new = [w for w in QApplication.topLevelWidgets() if w.isVisible() and "DataSource" in w.metaObject().className()]
            ck("Agregar datos", bool(new), [w.metaObject().className() for w in QApplication.topLevelWidgets() if w.isVisible()])
            for w in new:
                w.close()
            pump(.3)

        def base():
            for text, key in (("Imagen de satélite", "esri satelite"), ("OpenStreetMap", "openstreetmap")):
                pick("base", text); pump(.8)
                on = [n.layer().customProperty("owen_mapa_base") for n in prj.layerTreeRoot().findLayers() if n.layer() and "type=xyz" in n.layer().source() and n.isVisible()]
                ck("Mapa base: " + text, on == [key], on)
            pick("base", "Sólo el relieve")
            ck("Mapa base: sólo el relieve", not [n for n in prj.layerTreeRoot().findLayers() if n.layer() and "type=xyz" in n.layer().source() and n.isVisible()])

        def consultar():
            page.lift(casas.id(), True); page._put(extrusion="plana", height="pisos", unit="pisos"); pump(1)
            click("todo", 2)
            click("identificar"); ck("Identificar se marca", book.action(sid, "m3DActionIdentify").isChecked() and "Paredes" not in [x.name() for x in scene.canvas.mapSettings().layers()])
            book.scenes[sid].canvas.cameraController(); book.zoom_layer(sid, casas.id()); pump(2); view("identificar")
            w, h = page.glass.width(), page.glass.height()
            page.contents.refresh()
            flat = page.contents.tree.topLevelItem(0).child(1)
            for name in ("MDE de prueba",):
                page.contents.tree.setCurrentItem(next(flat.child(i) for i in range(flat.childCount()) if flat.child(i).text(0) == name)); pump(.2)
                ck("Elegir en el Contenido la vuelve la capa activa", iface.activeLayer().name() == name)
                answers = set()
                for x in range(2, 9):
                    for y in range(3, 9, 2):
                        tap(w * x / 10, h * y / 10, .06); answers |= {a.strip() for a in heard()}
                ck("Identificar encuentra lo levantado y lo tendido, nunca las paredes", answers == {"Casas", name}, answers)
            view("identificado")
            dock = next((d for d in win.findChildren(QDockWidget) if d.objectName() == "IdentifyResultsDock"), None)
            from qgis.PyQt.QtWidgets import QTreeWidget
            ck("Identificar abre su panel", dock is not None and dock.isVisible(), dock)
            if dock:
                dock.close()
            click("medir"); ck("Medir se marca y regresan las paredes", book.action(sid, "m3DActionMeasurementLine").isChecked() and "Paredes" in [x.name() for x in scene.canvas.mapSettings().layers()])
            tap(w / 2 - 150, h / 2 + 60); tap(w / 2 + 150, h / 2 + 60); pump(.6)
            dialogs = [x for x in QApplication.topLevelWidgets() if x.isVisible() and isinstance(x, QDialog)]
            tables = [t for d in dialogs for t in d.findChildren(QTreeWidget)]
            view("medir")
            ck("Medir da la distancia", any(t.topLevelItemCount() for t in tables), [(d.metaObject().className(), d.windowTitle()) for d in dialogs])
            measuring = lambda: [x for x in QApplication.topLevelWidgets() if x.isVisible() and x.metaObject().className() == "Qgs3DMeasureDialog"]
            del dialogs, tables                  # QGIS puede borrar su ventana al cambiar de herramienta: no se guarda para después
            click("explorar"); pump(.5); log("     al pulsar Explorar, la ventana de medir %s" % ("sigue" if measuring() else "se va"))
            for how in ("botón", "X"):
                click("medir"); tap(w / 2 - 150, h / 2 + 60); tap(w / 2 + 150, h / 2 + 60); pump(.6)
                log("     cerrar con %s" % how)
                for d in measuring():
                    if how == "X":
                        d.close()
                    else:
                        d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Close).click()
                pump(.5); ck("Medir: su ventana se cierra con " + how, not measuring())
            click("explorar"); pump(.5); click("todo", 1.5)
            a = view()
            pick("corte", "Dibujar el corte"); pump(1)
            ck("Corte: lleva al mapa", m.active_view_key.startswith("map:"), m.active_view_key)
            canvas = iface.mapCanvas(); tool = canvas.mapTool()
            log("     herramienta en el mapa: %s" % (type(tool).__name__ if tool else None))
            to = canvas.getCoordinateTransform()
            for x, y in ((501000, 2495500), (508000, 2495500), (508000, 2493500)):
                p = to.transform(QgsPointXY(x, y)); at = QPoint(int(p.x()), int(p.y()))
                QTest.mouseMove(canvas.viewport(), at); pump(.1); QTest.mouseClick(canvas.viewport(), LEFT, pos=at); pump(.4)
            m.catalog_open("scene:" + sid); pump(2.5)
            b = view("corte"); ck("Corte: corta la escena", changed(a, b) > .05, changed(a, b))
            pick("corte", "Quitar el corte"); pump(1); click("todo", 1.5)
            c = view("sin_corte"); ck("Corte: se quita", changed(a, c) < .03, changed(a, c))

        def escena():
            click("zona"); ck("Zona", page.setup is not None and page.setup.isVisible())
            QTest.mouseClick(page.setup.b_back, LEFT); pump(.6); ck("Zona: regresar", page.setup is None and page.content.isVisible())
            click("nueva", 5); other = [k for k, _n in book.items() if k != sid]
            ck("Nueva escena", len(other) == 1 and book.scenes[other[0]].canvas is not None, book.items())
            for k in other:
                m.catalog_delete("scene:" + k)
            m.catalog_open("scene:" + sid); pump(1.5)
            path = os.path.join(WORK, "p.qgz"); prj.setFileName(path)
            click("guardar", 1.5); ck("Guardar", os.path.exists(path))

        def vista():
            for side, yaw in (("sur", 0), ("oeste", 90), ("norte", 180), ("este", 270)):
                click(side); now = cam()
                ck("Desde el " + side, scene.data["side"] == side and abs(now[4] - 58) < 1, now); log("     yaw %.0f" % now[5])
            click("arriba"); ck("Desde arriba", cam()[4] < 1, cam())
            click("sur", 1.5)
            for key, name in (("sombras", "m3DActionEnableShadows"), ("oclusion", "m3DActionEnableAmbientOcclusion"), ("contornos", "m3DActionEnableEyeDome")):
                a = view(); click(key, 2); b = view(key)
                ck("%s se enciende y se ve" % key, r.named[key].isChecked() and changed(a, b) > .002, (r.named[key].isChecked(), changed(a, b)))
                click(key, 1.5); c = view(); ck("%s se apaga" % key, not r.named[key].isChecked() and changed(a, c) < .002 + changed(a, b) / 3, changed(a, c))
            for text in ("Azul cielo", "Blanco", "Oscuro", "Claro"):
                a = view(); pick("fondo", text); pump(1); b = view("fondo_" + text[:4]); ck("Fondo: " + text, changed(a, b) > .05, changed(a, b))
            ext = iface.mapCanvas().extent()
            click("sigue_mapa"); book.zoom(sid, distance=3500); pump(1.5)
            ck("El mapa sigue a la escena", iface.mapCanvas().extent() != ext and r.named["sigue_mapa"].isChecked(), ext.toString(0)); click("sigue_mapa")
            iface.mapCanvas().setExtent(dem.extent()); pump(.5); click("todo")
            click("sigue_escena"); a = cam(); iface.mapCanvas().setExtent(QgsRectangle(503000, 2494000, 504000, 2495000)); iface.mapCanvas().refresh(); pump(1.5)
            ck("La escena sigue al mapa", abs(cam()[3] - a[3]) > 500, (a, cam())); click("sigue_escena")
            iface.mapCanvas().setExtent(dem.extent()); pump(.5)
            items = len(iface.mapCanvas().items()); click("area", 1); ck("Ver mi cámara en el mapa", r.named["area"].isChecked(), items); 
            from qgis.gui import QgsRubberBand
            n = [i for i in iface.mapCanvas().scene().items() if isinstance(i, QgsRubberBand) and i.isVisible() and i.numberOfVertices()]
            ck("y se dibuja en el mapa", bool(n), len(iface.mapCanvas().scene().items())); click("area")
            click("todo", 1)
            click("contenido"); ck("Contenido se esconde", not page.contents.isVisible()); click("contenido"); ck("Contenido vuelve", page.contents.isVisible())
            click("simbologia", 1); ck("Simbología se abre", page.panel.isVisible()); click("simbologia"); ck("Simbología se cierra", not page.panel.isVisible())
            click("navegador"); ck("Navegador se esconde", not page.navigator.isVisible()); click("navegador"); ck("Navegador vuelve", page.navigator.isVisible())
            click("ventana", 2.5); ck("En su ventana", page.isWindow() and page.isVisible())
            page.close(); pump(2.5); ck("y regresa", not page.isWindow() and page.isVisible())

        def superficie():
            for k in ("×1.5", "×3", "×1"):
                pick("exageracion", k); pump(1.2)
                ck("Exageración " + k, scene.canvas.mapSettings().terrainSettings().verticalScale() == float(k[1:]) and r.named["exageracion"].text().startswith(k), r.named["exageracion"].text())
            go("exageracion"); page.spin.setValue(2.5); pump(1.2); ck("Exageración escrita", scene.canvas.mapSettings().terrainSettings().verticalScale() == 2.5)
            was = scene.data["walls"]; click("paredes", 1.5); ck("Paredes", scene.data["walls"] != was and r.named["paredes"].isChecked() == scene.data["walls"]); click("paredes", 1.5)
            ck("Paredes otra vez", scene.data["walls"] == was)
            click("terreno"); ck("Cambiar terreno", page.setup is not None and page.setup.isVisible() and page.setup.dem.count() >= 2); QTest.mouseClick(page.setup.b_back, LEFT); pump(.6)
            QInputDialog.getDouble = staticmethod(lambda *x, **k: (100.0, True))
            for key, word in (("terrazas", "terrazas"), ("curvas", "curvas")):
                click(key, 1); apply_plan(); waited = time.time()
                while time.time() - waited < 25 and not [x for x in prj.mapLayers().values() if x.customProperty("owen_relieve3d") == word]:
                    pump(1)
                made = [x for x in prj.mapLayers().values() if x.customProperty("owen_relieve3d") == word]
                pump(2); view(word)
                ck("%s con el botón" % word.capitalize(), len(made) == 1 and made[0].featureCount() > 1, made)
                for x in made:
                    prj.removeMapLayer(x.id())
                pump(1)

        def capa():
            casas.setRenderer3D(None); casas.removeCustomProperty(symbol3d.KEY); pump(.5)
            get = lambda layer=casas: symbol3d.saved(layer) or {}
            go("elevation"); page.contents.refresh(); pump(.4)
            i = page.pick.findText("Casas"); page.pick.setCurrentIndex(i); page.pick.activated.emit(i); pump(.4)
            ck("Elegir la capa en la cinta", page.chosen == casas.id())
            for key in ("extrusion", "elevation", "unit", "material"):
                for value, text in symbol3d.OPTIONS[key].items():
                    text = text[0] if isinstance(text, tuple) else text
                    pick(key, text); pump(.3)
                    ck("Capa 3D › %s: %s" % (key, text), get().get(key) == value and casas.renderer3D() is not None, get())
            pick("extrusion", "Tapa plana"); pick("elevation", "Sobre el suelo"); pick("unit", "Pisos")
            pick("height", "pisos"); ck("Campo de altura", get().get("height") == "pisos", get())
            book.zoom_layer(sid, casas.id()); pump(1.5); a = view("campo")
            QInputDialog.getDouble = staticmethod(lambda *x, **k: (200.0, True))
            pick("height", "La misma altura"); pump(1.5); b = view("fija"); ck("La misma altura para todas", get().get("height_value") == 200 and changed(a, b) > .005, (get(), changed(a, b)))
            QColorDialog.getColor = staticmethod(lambda *x, **k: QColor("#ff0000"))
            pick("material", "Estándar"); pick("colors", "Un solo color"); pump(1.5); c = view("un_color"); ck("Un solo color", get().get("color") == "#ff0000" and changed(b, c) > .005, (get(), changed(b, c)))
            pick("colors", "Colores del mapa"); ck("Colores del mapa", get().get("colors") == "mapa")
            click("mas", 1); ck("Simbología de la capa", page.panel.isVisible() and page.panel.layer is casas)

        def panel():
            page.show_panel(True); pump(.5)
            f = page.panel.fields
            for layer, plan in ((casas, (("edges", True), ("opacity", 50), ("offset", 30), ("extrusion", "base"), ("extrusion", "ninguna"), ("enabled", False), ("enabled", True))),
                                (ruta, [("enabled", True)] + [("line", k) for k in symbol3d.LINES] + [("line_width", 60), ("line", "muro"), ("line_height", 300)]),
                                (pozos, [("enabled", True)] + [("shape", k) for k in symbol3d.SHAPES if k != "modelo"] + [("shape", "cono"), ("size", 400)])):
                page.panel.pick.setCurrentIndex(page.panel.pick.findText(layer.name())); pump(.4)
                ck("El panel elige " + layer.name(), page.panel.layer is layer)
                for key, value in plan:
                    w = f[key]
                    (w.setChecked if hasattr(w, "setChecked") else w.setCurrentIndex if hasattr(w, "findData") else w.setValue)(w.findData(value) if hasattr(w, "findData") else value)
                    pump(.6)
                    now = symbol3d.saved(layer) or {}
                    ck("Panel %s › %s = %s" % (layer.name(), key, value), now.get(key) == (value / 100 if key == "opacity" else value) and not page.panel.note.text(), (now.get(key), page.panel.note.text()))
                view("panel_" + layer.name())
            f["shape"].setCurrentIndex(f["shape"].findData("modelo")); pump(.6)
            ck("Panel: el modelo pide su archivo", bool(page.panel.note.text()) and f["model"].isVisible())
            obj = os.path.join(WORK, "m.obj")
            open(obj, "w").write("v 0 0 0\nv 100 0 0\nv 0 100 0\nv 0 0 300\nf 1 3 2\nf 1 2 4\nf 2 3 4\nf 1 4 3\n")
            f["model"].setFilePath(obj); pump(1.5); ck("Panel: modelo 3D", (symbol3d.saved(pozos) or {}).get("model") == obj, page.panel.note.text())
            from qgis.PyQt.QtWidgets import QPushButton
            from owen.simbologia.simbologia_3d import engine
            page.panel.pick.setCurrentIndex(page.panel.pick.findText("Casas")); pump(.4)
            a = view(); page.panel.more.click(); pump(.4); full = page.panel.full
            ck("Todas las opciones: sale el panel completo", full is not None and full.isVisible() and full.layer is casas and not page.panel.g1.isVisible())
            for key, w in (("extrusion", "min"), ("faces", "walls"), ("material", "glossy"), ("color_source", "single")):
                full._widgets[key].setCurrentIndex(full._widgets[key].findData(w))
            full._widgets["expression"].setExpression("600"); full.box.setChecked(True); pump(1.5)
            now = engine.load_options(casas) or {}
            ck("y cambia la capa", (now.get("faces"), now.get("material"), now.get("expression")) == ("walls", "glossy", "600"), now)
            ck("y se ve en la escena", changed(a, view("panel_completo")) > 0)
            page.panel.more.click(); pump(.4)
            ck("El sencillo lee lo del completo", page.panel.g1.isVisible() and "600" in f["height"].currentField()[0], f["height"].currentField())
            f["offset"].setValue(45); pump(.8); now = engine.load_options(casas) or {}
            ck("El sencillo no borra lo fino", (now.get("offset"), now.get("faces"), now.get("material")) == (45, "walls", "glossy"), now)
            symbology.show(casas, "3d"); pump(.5); dock3d = symbology.panel().dock.panel_3d
            if dock3d.layer is not casas:
                dock3d.set_layer(casas)
            f["offset"].setValue(60); pump(1); ck("El panel de Capas se entera al momento", dock3d._widgets["offset"].value() == 60, dock3d._widgets["offset"].value())
            dock3d._widgets["offset"].setValue(5); pump(1); ck("y al revés", f["offset"].value() == 5, f["offset"].value())
            n = len(book.items()); m.activate(m.maps[0]["id"]) if hasattr(m, "activate") else None; pump(.8)
            dock3d.terrain.setCurrentIndex(0); dock3d.terrain.setLayer(None); dock3d.sun_azimuth.setValue(90); dock3d.open_button.click(); pump(1.5)
            ck("«Abrir vista 3D» abre la Escena", len(book.items()) == n and page.isVisible() and m.active_view_key == "scene:" + sid, (book.items(), m.active_view_key))
            symbology.panel().dock.hide()
            page.show_panel(False)

        def contenido():
            tree = page.contents.tree
            page.lift(casas.id(), True); page.contents.refresh(); pump(.3)

            def row(text):
                it = [tree.topLevelItem(0)]
                while it:
                    n = it.pop()
                    if n.text(0) == text:
                        return n
                    it += [n.child(i) for i in range(n.childCount())]

            def menu(text, *path):
                tree.scrollToItem(row(text)); pump(.1)
                popup(lambda: tree.customContextMenuRequested.emit(tree.visualItemRect(row(text)).center()), path)
            row("Casas").setCheckState(0, Qt.CheckState.Unchecked); pump(.8); ck("Casilla apaga", not prj.layerTreeRoot().findLayer(casas.id()).isVisible())
            row("Casas").setCheckState(0, Qt.CheckState.Checked); pump(.8); ck("Casilla enciende", prj.layerTreeRoot().findLayer(casas.id()).isVisible())
            row("Paredes").setCheckState(0, Qt.CheckState.Unchecked); pump(1); ck("Casilla de paredes", not scene.data["walls"]); row("Paredes").setCheckState(0, Qt.CheckState.Checked); pump(1)
            page.contents.find.setText("poz"); pump(.3); ck("Buscar capa", row("Casas").isHidden() and not row("Pozos").isHidden()); page.contents.find.clear(); pump(.3)
            book.zoom(sid, distance=20000); pump(.3); a = cam(); menu("Casas", "Acercar a la capa"); ck("Menú: acercar a la capa", cam()[3] < a[3], (a, cam()))
            menu("Casas", "Pasar a Capas 2D"); pump(.5); ck("Menú: a 2D", row("Casas").parent().text(0) == "Capas 2D"); menu("Casas", "Pasar a Capas 3D"); pump(.5); ck("Menú: a 3D", row("Casas").parent().text(0) == "Capas 3D")
            menu("Casas", "Simbología 3D"); pump(.5); ck("Menú: simbología", page.panel.isVisible() and page.panel.layer is casas); page.show_panel(False)
            had = {id(w) for w in QApplication.allWidgets() if w.isVisible() and "AttributeTable" in w.metaObject().className()}
            menu("Casas", "Tabla de atributos"); pump(2); pixels("tabla")
            tables = [w.metaObject().className() for w in QApplication.allWidgets() if w.isVisible() and "AttributeTable" in w.metaObject().className() and id(w) not in had]
            ck("Menú: tabla de atributos a la vista", bool(tables), m.active_view_key); ck("sin salir de la escena", page.isVisible(), m.active_view_key)
            for w in QApplication.allWidgets():
                if w.metaObject().className() == "QgsAttributeTableDialog":
                    w.close()
            m.catalog_open("scene:" + sid); pump(1.5)
            seen = []

            def props():
                d = QApplication.activeModalWidget()
                seen.append(d and d.metaObject().className())
                if d:
                    d.reject()
            QTimer.singleShot(1800, props); menu("Casas", "Propiedades"); pump(2); ck("Menú: propiedades", bool(seen and seen[0]), seen)
            menu("Suelo", "Cambiar la zona"); ck("Menú: cambiar el terreno", page.setup is not None); page.setup.b_back.click(); pump(.5)
            QInputDialog.getText = staticmethod(lambda *x, **k: ("Cerro", True))
            menu("Escena 1", "Renombrar"); pump(.5); ck("Menú: renombrar", book.items()[0][1] == "Cerro", book.items())
            page.contents.refresh(); book.zoom(sid, distance=2000); menu("Cerro", "Ver la escena completa"); ck("Menú: escena completa", cam()[3] > 8000, cam())
            menu("Capas 3D", "Agregar datos"); pump(1); new = [w for w in QApplication.topLevelWidgets() if w.isVisible() and "DataSource" in w.metaObject().className()]; ck("Menú: agregar datos", bool(new))
            for w in new:
                w.close()
            tree.itemDoubleClicked.emit(row("Casas"), 0); pump(.6); ck("Doble clic abre la simbología", page.panel.isVisible()); page.show_panel(False)

        def navegador():
            n = page.navigator
            at = lambda key: n.boxes[key].center()
            click("sur", .8)
            a = cam(); QTest.mouseClick(n, LEFT, pos=at("acercar")); pump(.4); ck("Navegador: acercar", cam()[3] < a[3])
            QTest.mouseClick(n, LEFT, pos=at("alejar")); pump(.4); ck("Navegador: alejar", abs(cam()[3] / a[3] - 1) < .02)
            QTest.mouseClick(n, LEFT, pos=at("arriba")); pump(.5); ck("Navegador: desde arriba", cam()[4] < 1, cam())
            click("sur", .5); c = n.ring.center().toPoint()

            def drag(p, q):
                QTest.mousePress(n, LEFT, pos=p); 
                for k in range(1, 6):
                    QApplication.sendEvent(n, QMouseEvent(QEvent.Type.MouseMove, QPointF(p + (q - p) * k / 5), QPointF(n.mapToGlobal(p + (q - p) * k / 5)), Qt.MouseButton.NoButton, LEFT, Qt.KeyboardModifier.NoModifier)); pump(.05)
                QTest.mouseRelease(n, LEFT, pos=q); pump(.4)
            a = cam(); drag(c + QPoint(36, 0), c + QPoint(0, 36)); ck("Navegador: girar con el aro", abs((cam()[5] - a[5] + 180) % 360 - 180) > 40, (a, cam()))
            n.act("al_norte"); pump(.3); a = cam(); drag(c, c + QPoint(0, 20)); ck("Navegador: inclinar", abs(cam()[4] - a[4]) > 5, (a, cam()))
            book.turn(sid, 20); pump(.5)
            import math
            ang = math.radians(-n.yaw); p = c + QPoint(int(36 * math.sin(ang)), int(-36 * math.cos(ang))); QTest.mouseClick(n, LEFT, pos=p); pump(.4)
            ck("Navegador: norte arriba", min(cam()[5], 360 - cam()[5]) < 1, cam())
            QTest.mouseClick(n, LEFT, pos=at("todo")); pump(.5); ck("Navegador: ver todo", cam()[3] > 8000, cam())

        def estado():
            i = page.height_box.findText("5 000 m"); page.height_box.setCurrentIndex(i); page.height_box.activated.emit(i); pump(.5); ck("Barra de estado: elegir distancia", abs(cam()[3] - 5000) < 5, cam())
            page.height_box.setEditText("7200"); page.height_box.lineEdit().returnPressed.emit(); pump(.5); ck("Barra de estado: escribir distancia", abs(cam()[3] - 7200) < 5, cam())
            casas.selectByIds([1, 2, 3]); pump(.5); ck("Barra de estado: seleccionadas", page.selected.text().endswith("3"), page.selected.text()); casas.removeSelection()
            from qgis.PyQt.QtWidgets import QToolButton
            from qgis.PyQt.QtGui import QCursor
            b = [x for x in page.findChildren(QToolButton) if "Contenido" in x.toolTip() and x is not r.named["contenido"] and not r.isAncestorOf(x)][0]
            QTest.mouseClick(b, LEFT); pump(.4); off = not page.contents.isVisible(); QTest.mouseClick(b, LEFT); pump(.4); ck("Barra de estado: botón Contenido", off and page.contents.isVisible())
            click("todo", 1.5); QCursor.setPos(page.glass.mapToGlobal(QPoint(page.glass.width() * 6 // 10, page.glass.height() // 2)))      # no en el centro justo: QGIS no resuelve un rayo que va derecho al norte
            pump(1); log("     bajo el ratón: %s, cámara %s" % ([book.under(sid, page.glass.mapToGlobal(QPoint(page.glass.width() * 6 // 10, page.glass.height() * k // 10))) for k in range(3, 9)], cam())); ck("Barra de estado: coordenadas", "°" in page.where.text() or not hasattr(scene.canvas, "castRay"), page.where.text())
            QTest.mouseClick(r.fold, LEFT); pump(.4); off = not r.body.isVisible(); QTest.mouseClick(r.fold, LEFT); pump(.4); ck("Plegar la cinta", off and r.body.isVisible())

        def compartir():
            root = [WORK]

            def files(ext):
                return [os.path.join(d, f) for x in root for d, _s, fs in os.walk(x) for f in fs if f.lower().endswith(ext)]
            for key, ext in (("pagina", ".html"), ("glb", ".glb"), ("stl", ".stl")):
                had = set(files(ext)); click(key, 1); apply_plan(); start = time.time()
                while time.time() - start < 40 and not set(files(ext)) - had:
                    pump(1)
                new = [f for f in files(ext) if f not in had]
                ck("Compartir: " + key, bool(new) and os.path.getsize(new[0]) > 10000, new); pump(1.5)
                log("     %s" % [(os.path.basename(f), os.path.getsize(f)) for f in new])
                m.catalog_open("scene:" + sid); pump(1)

        def presentar():
            QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)      # la ventana de guardar de Windows no se maneja desde Qt
            target = os.path.join(WORK, "vista.png"); seen = []

            def save(tries=0):
                d = QApplication.activeModalWidget(); seen.append(d and (d.metaObject().className(), d.windowTitle())); log("     ventana: %s" % (seen[-1],)); pixels("dialogo")
                if isinstance(d, QFileDialog):
                    d.findChild(QLineEdit, "fileNameEdit").setText(target)
                    QTimer.singleShot(200, d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click)
                elif d is None and tries < 8:
                    QTimer.singleShot(400, lambda: save(tries + 1))
                elif d is not None:
                    d.close()
            QTimer.singleShot(800, save); click("imagen", 5); ck("Imagen", os.path.exists(target) and os.path.getsize(target) > 10000, (seen, os.path.exists(target)))
            click("animacion", 1); view("animacion")
            anim = [w for w in page.content.findChildren(__import__("qgis.PyQt.QtWidgets", fromlist=["QWidget"]).QWidget) if w.metaObject().className() == "Qgs3DAnimationWidget"]
            ck("Animación abre su panel", bool(anim) and anim[0].isVisible(), anim); click("animacion"); ck("y lo cierra", not anim or not anim[0].isVisible())

        only = os.environ.get("OWEN_SOLO", "").split()
        for name, work in (("Mapa", mapa), ("Mapa base", base), ("Consultar", consultar), ("Escena", escena), ("Vista", vista), ("Superficie", superficie),
                           ("Capa 3D", capa), ("Panel de simbología", panel), ("Contenido", contenido), ("Navegador", navegador), ("Barra de estado", estado), ("Compartir", compartir), ("Presentar", presentar)):
            if not only or work.__name__ in only:
                part(name, work)
    except Exception:
        log("EXC " + traceback.format_exc())
    finally:
        log("FIN")
        os._exit(0)


QTimer.singleShot(3000, run)
