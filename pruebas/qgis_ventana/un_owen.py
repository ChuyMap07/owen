# Un solo Owen con los layouts en pestañas: qué panel se ve, sobre qué trabaja y qué pasa al sacarlos a su ventana. Ver correr.sh
import os, sys, time, traceback
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import QApplication, QDockWidget, QMessageBox, QToolBar
from qgis.core import QgsFeature, QgsGeometry, QgsLayoutItemLabel, QgsProject, QgsRectangle, QgsVectorLayer, QgsVectorFileWriter
import qgis.utils
import ayuda

OUT, WORK = os.environ["OWEN_OUT"], os.environ["OWEN_WORK"]
lines = []


def log(text):
    lines.append(text)
    with open(OUT, "w") as f:
        f.write("\n".join(lines) + "\n")


def ck(name, ok, extra=""):
    log(("OK   " if ok else "FAIL ") + name + ("  -> %s" % (extra,) if extra != "" and not ok else ""))


def pump(n=15):
    for _ in range(n):
        QApplication.processEvents()
        time.sleep(0.02)


ASKED = []
QMessageBox.question = staticmethod(lambda *a, **k: (ASKED.append(a[2]), QMessageBox.StandardButton.Yes)[1])


def layer(name, kind="Polygon"):
    path = os.path.join(WORK, name + ".gpkg")
    if not os.path.exists(path):
        mem = QgsVectorLayer("%s?crs=EPSG:4326&field=nombre:string&field=valor:integer" % kind, name, "memory")
        feats = []
        for i in range(4):
            f = QgsFeature(mem.fields())
            x, y = -99 + i % 2, 19 + i // 2
            f.setGeometry(QgsGeometry.fromRect(QgsRectangle(x, y, x + 1, y + 1)) if kind == "Polygon"
                          else QgsGeometry.fromWkt("LineString(%f %f, %f %f)" % (x, y, x + 1, y + 1)))
            f.setAttributes(["%s %d" % (name, i), i * 10])
            feats.append(f)
        mem.dataProvider().addFeatures(feats)
        opt = QgsVectorFileWriter.SaveVectorOptions()
        opt.layerName = name
        QgsVectorFileWriter.writeAsVectorFormatV3(mem, path, QgsProject.instance().transformContext(), opt)
    return QgsVectorLayer(path, name, "ogr")


def watch():
    """Una ventana modal inesperada dejaría la prueba colgada: se anota y se cierra."""
    w = QApplication.activeModalWidget()
    if w is not None:
        log("FAIL ventana inesperada  -> %s %s %s" % (type(w).__name__, w.windowTitle(), getattr(w, "text", lambda: "")()))
        w.close()


def python_error(kind, value, trace, *_args, **_kw):
    log("PYTHON " + "".join(traceback.format_exception(kind, value, trace)))


sys.excepthook = python_error      # sin esto QGIS abre una ventana por cada error
GUARD = QTimer()
GUARD.timeout.connect(watch)
GUARD.start(1500)


def owens(window):
    """(pestañas laterales, paneles) de Owen que se ven en esa ventana, con los de sus layouts incrustados."""
    tabs = [t for t in window.findChildren(QToolBar) if t.objectName() == "OwenSideTab" and t.isVisible()]
    docks = [d for d in window.findChildren(QDockWidget) if d.objectName() == "OwenChatDock" and d.isVisible()]
    return len([t for t in tabs if t.window() is window]), len([d for d in docks if d.window() is window])


def title_of(layout):
    return [i.text() for i in layout.items() if isinstance(i, QgsLayoutItemLabel)]


def wait_turn(dock, seconds=60):
    end = time.time() + seconds
    pump(5)
    while dock.busy and time.time() < end:
        if dock._pending is not None:
            dock._confirm_plan()
        pump(5)
    pump(10)


def run():
    iface = qgis.utils.iface
    prj = QgsProject.instance()
    win = iface.mainWindow()
    try:
        ayuda.encender(); pump(30)
        from owen.core import maps, settings
        settings.set_("download_dir", WORK)
        plugin = qgis.utils.plugins["owen"]
        t = plugin.get_tools()
        do = lambda tool, **a: (t.registry.execute(tool, a), pump())[0]
        prj.addMapLayer(layer("Municipios")); pump()
        do("manage_map", action="renombrar", new_name="Base")
        plugin.toggle(True); pump()
        dock = plugin.main.dock
        ck("con un solo mapa no estorba la línea", not dock.scope_row.isVisible())
        ck("un Owen en el mapa", owens(win) == (1, 1), owens(win))
        dock.chat.add_user("primera pregunta"); dock.input.setPlainText("borrador"); pump()

        do("create_layout", name="Plano A")
        do("create_layout", name="Plano B")
        mgr = prj.layoutManager()
        A, B = mgr.layoutByName("Plano A"), mgr.layoutByName("Plano B")
        iface.openLayoutDesigner(A); pump(20); iface.openLayoutDesigner(B); pump(20)
        ck("un solo Owen con el layout en pestaña", owens(win) == (1, 1), owens(win))
        ck("es el mismo panel, con su conversación y su borrador", plugin.main.dock is dock and dock.isVisible()
           and "primera pregunta" in dock.chat.text() and dock.input.toPlainText() == "borrador")
        ck("dice sobre qué trabaja", dock.scope_row.isVisible() and "Layout «Plano B»" in dock.scope_label.text(), dock.scope_label.text())
        ck("trabaja en ese layout", dock.layout_target is B)
        ck("la caja lo dice", "layout" in dock.input.placeholderText(), dock.input.placeholderText())
        m = maps.manager()
        m.catalog_open("layout:Plano A"); pump()
        ck("al cambiar de layout, cambia", "Plano A" in dock.scope_label.text() and dock.layout_target is A, dock.scope_label.text())
        A.setName("Plano Uno"); pump()
        ck("sigue el nombre nuevo", "Plano Uno" in dock.scope_label.text(), dock.scope_label.text())

        # la pestaña lateral, dentro de un layout, abre y cierra el único panel
        plugin.main.tab.button.click(); pump()
        ck("se cierra desde el layout", owens(win) == (1, 0), owens(win))
        plugin.main.tab.button.click(); pump()
        ck("y se vuelve a abrir", owens(win) == (1, 1), owens(win))
        plugin.action.trigger(); pump()
        ck("el atajo también lo cierra", owens(win) == (1, 0), owens(win))
        plugin.action.trigger(); pump()

        # una petición de verdad cae en el layout a la vista
        dock.input.clear()
        dock._send_text("Pon la hoja tamaño carta vertical"); 
        m.catalog_open("layout:Plano B")            # cambia de pestaña a media petición
        ck("a media petición no cambia de layout", dock.layout_target is A or not dock.busy)
        wait_turn(dock)
        size = lambda l: (round(l.pageCollection().page(0).pageSize().width()), round(l.pageCollection().page(0).pageSize().height()))
        ck("la petición cambió sólo el layout donde se pidió", size(A) == (216, 279) and size(B) != (216, 279), (size(A), size(B), dock.chat.text()[-400:]))
        ck("al terminar sigue la pestaña a la vista", dock.layout_target is B and "Plano B" in dock.scope_label.text(), dock.scope_label.text())

        # el mapa
        m._show_map_view(m.active_id); pump()
        ck("en el mapa lo dice", dock.layout_target is None and "Mapa «Base»" in dock.scope_label.text(), dock.scope_label.text())
        ck("un solo Owen al volver al mapa", owens(win) == (1, 1), owens(win))
        do("manage_map", action="nuevo", new_name="Geología")
        ck("sigue al mapa nuevo", "Mapa «Geología»" in dock.scope_label.text(), dock.scope_label.text())

        # lo que Owen acaba de crear gana sobre el layout a la vista
        m.catalog_open("layout:Plano B"); pump()
        dock._follow_view(); dock._made_before = "Plano B"
        do("create_layout", name="Recién hecho")
        ck("los pasos siguientes van al layout recién creado", dock._work_layout().name() == "Recién hecho")

        # a su propia ventana
        dB = m._designer_by_layout[id(B)]
        m.catalog_open("layout:Plano B"); pump()
        m._move_layout_to_screen(B, 0); pump(20)
        wB = dB.window()
        ck("sale a su ventana", wB.isWindow() and wB.isVisible() and not maps.is_embedded(dB))
        ck("la principal vuelve al mapa con su Owen", m._active_designer is None and owens(win) == (1, 1) and dock.layout_target is None, owens(win))
        ck("la ventana aparte tiene su pestaña", owens(wB) == (1, 0), owens(wB))
        sB = plugin.designers[id(dB)]
        sB.toggle(True); pump()
        sB.dock.chat.add_user("pregunta del plano"); pump()
        ck("y su panel trabaja en ese layout", owens(wB) == (1, 1) and sB.dock.layout_target is B and "Plano B" in sB.dock.scope_label.text())
        plugin.toggle(False); pump()
        m.catalog_open("layout:Plano B"); pump(20)
        ck("un clic en su pestaña lo regresa", maps.is_embedded(dB) and not wB.isWindow() and wB.isVisible())
        ck("otra vez un solo Owen, y a la vista", owens(win) == (1, 1) and dock.isVisible() and dock.layout_target is B, owens(win))
        m._move_layout_to_screen(B, 0); pump(20)
        ck("su conversación no se perdió", sB.dock.isVisible() and "pregunta del plano" in sB.dock.chat.text())
        ck("la del panel principal tampoco", "primera pregunta" in dock.chat.text())
        dB.close(); pump(20)
        ck("se puede cerrar desde su ventana", id(dB) not in plugin.designers and "layout:Plano B" not in m._current_view_order(m.tabbar), m._current_view_order(m.tabbar))

        # sin pestañas de mapas, cada layout lleva su Owen, como siempre
        m.catalog_open("layout:Plano Uno"); pump(20)
        dA = m._designer_by_layout[id(A)]
        maps.set_enabled(False); maps.apply(iface); pump(30)
        ck("apagado: el layout en su ventana, con su Owen", dA.window().isWindow() and owens(dA.window()) == (1, 0), owens(dA.window()))
        ck("apagado: el principal, sin línea", dock.layout_target is None and not dock.scope_row.isVisible())
        maps.set_enabled(True); maps.apply(iface); pump(30)
        m = maps.manager(); m.catalog_open("layout:Plano Uno"); pump(20)
        ck("encendido otra vez: un solo Owen", owens(win) == (1, 1), owens(win))
        qgis.utils.unloadPlugin("owen"); pump(20)
        ck("al quitar Owen no queda ninguno", owens(win) == (0, 0) and owens(dA.window()) == (0, 0))
    except Exception:  # noqa: BLE001
        log("EXC " + traceback.format_exc())
    log("FIN")
    QgsProject.instance().setDirty(False)
    os._exit(0)


QTimer.singleShot(1500, run)
