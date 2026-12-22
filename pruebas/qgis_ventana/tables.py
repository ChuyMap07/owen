import os, traceback, time
import ayuda
from qgis.PyQt.QtCore import QTimer, QPoint, QEvent, Qt
from qgis.PyQt.QtWidgets import QApplication, QMessageBox, QAction
from qgis.core import QgsProject, QgsVectorLayer, QgsApplication, QgsFeature, QgsGeometry, QgsPointXY, QgsSettings
import qgis.utils
out = open(os.environ["OWEN_OUT"], "w")
def log(m): out.write(m + "\n"); out.flush()
def pump(n=10):
    for _ in range(n):
        QApplication.processEvents(); QApplication.sendPostedEvents(None, ayuda.enum(QEvent, "Type", "DeferredDelete")); time.sleep(0.03)
def ck(name, cond, extra=""): log(("OK   " if cond else "FAIL ") + name + ("  -> %s" % (extra,) if extra != "" else ""))
def _msg(message, tag, level):
    if "Traceback" in message or tag.startswith("Python"): log("PYTHON: " + message[-900:])
QgsApplication.messageLog().messageReceived.connect(_msg)
def layer(name, n=3):
    l = QgsVectorLayer("Point?crs=EPSG:4326&field=id:integer&field=nom:string", name, "memory")
    fs = []
    for i in range(n):
        f = QgsFeature(l.fields()); f.setAttributes([i + 1, "f%d" % i])
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(i, i))); fs.append(f)
    l.dataProvider().addFeatures(fs); l.updateExtents()
    return l
def keys(p, bar=None): return [p._tab_key(i, bar) for i in range((bar or p.tabbar).count())]
def natives():
    return [w for w in QApplication.allWidgets() if w.metaObject().className() == "QgsAttributeTableDialog"]
def visible_windows():
    return [w for w in natives() if w.window().isVisible() and w.window() is not qgis.utils.iface.mainWindow()]
def run():
    try:
        iface = qgis.utils.iface; win = iface.mainWindow()
        win.showMaximized(); pump(20)
        QgsSettings().remove("multimap_layout/table_mode")
        import ayuda; ayuda.encender()
        p = ayuda.mapas()
        a = layer("a"); QgsProject.instance().addMapLayer(a); pump(20)
        b = layer("b", 5); QgsProject.instance().addMapLayer(b); pump(10)
        iface.setActiveLayer(a)
        mpos = p.tabbar.mapTo(win, QPoint(0, 0))
        pane = p.open_table(None); pump(20)
        ck("tabla de QGIS abajo", pane is not None and p.tables.dock.isVisible() and p.tables.dock.panes() == [pane])
        ck("es la tabla original de QGIS", pane.native.metaObject().className() == "QgsAttributeTableDialog")
        ck("trae la calculadora de campos", any(x.objectName() == "mActionOpenFieldCalculator" for x in pane.native.findChildren(QAction)))
        ck("su ventana propia queda oculta", not visible_windows(), visible_windows())
        ck("panel abajo", win.dockWidgetArea(p.tables.dock) == ayuda.enum(Qt, "DockWidgetArea", "BottomDockWidgetArea"))
        # forma normal de QGIS: F6 / Abrir tabla de atributos
        iface.setActiveLayer(b)
        iface.actionOpenTable().trigger(); pump(20)
        ck("F6 (Abrir tabla de QGIS) llega al panel de abajo", len(p.tables.dock.panes()) == 2 and not visible_windows(), (len(p.tables.dock.panes()), visible_windows()))
        pb = p.tables.pane_for_layer(b.id())
        ck("reconoce la capa de la tabla abierta con F6", pb is not None)
        # a pestaña
        p.tables.set_mode(pane.uid, "tab"); pump(20)
        ck("pestaña de tabla en la barra", "table:" + pane.uid in keys(p), keys(p))
        ck("vista central es la tabla", p.view_stack.currentWidget() is p.tables.pages[pane.uid])
        tpos = p.tabbar.mapTo(win, QPoint(0, 0))
        ck("barra de pestañas en el mismo lugar", abs(tpos.x() - mpos.x()) <= 2 and abs(tpos.y() - mpos.y()) <= 2, (mpos, tpos))
        ck("la tabla sigue dentro", pane.native.isVisible() and pane.native.parentWidget() is pane)
        p.tabbar.setCurrentIndex(keys(p).index("map:" + p.active_id)); pump(20)
        ck("clic en mapa vuelve al lienzo", p.view_stack.currentWidget() is p._map_page and p.strip.parent() is p.placer.host)
        p.tabbar.setCurrentIndex(keys(p).index("table:" + pane.uid)); pump(20)
        ck("clic en pestaña de tabla la muestra", p.view_stack.currentWidget() is p.tables.pages[pane.uid])
        # edición con la herramienta de QGIS
        act = next(x for x in pane.native.findChildren(QAction) if x.objectName() == "mActionToggleEditing")
        act.trigger(); pump(5)
        ck("editar desde la tabla de QGIS", a.isEditable())
        a.changeAttributeValue(1, 1, "cambiado"); a.commitChanges(); pump(5)
        ck("cambios guardados", a.getFeature(1)["nom"] == "cambiado")
        # otro mapa: aviso
        m1 = p.active_id
        p.add_map(); pump(20)
        ck("tabla sigue tras cambiar de mapa", "table:" + pane.uid in keys(p) and pane.native is not None)
        ck("aviso de mapa inactivo", pane.banner_btn.isVisibleTo(pane), pane.banner_label.text())
        pane.banner_btn.click(); pump(20)
        ck("Activar vuelve al mapa de la capa", p.active_id == m1 and not pane.banner_btn.isVisibleTo(pane))
        # ventana normal
        p.tables.set_mode(pb.uid, "window"); pump(20)
        ck("ventana normal de QGIS", pb.uid not in p.tables.panes and len(visible_windows()) == 1, visible_windows())
        ck("no se vuelve a recoger", len(p.tables.panes) == 1)
        visible_windows()[0].window().close(); pump(20)
        # preferencia: abrir siempre en ventana
        from owen.multimap.attribute_table import set_default_mode
        set_default_mode("window"); iface.setActiveLayer(b); iface.actionOpenTable().trigger(); pump(20)
        ck("preferencia «ventana normal» respeta a QGIS", len(visible_windows()) == 1 and len(p.tables.panes) == 1)
        visible_windows()[0].window().close(); pump(20)
        set_default_mode("dock")
        # Layout
        p.new_layout(); pump(30)
        ck("pestaña de tabla en la barra del Layout", "table:" + pane.uid in keys(p, p.layout_tabbar))
        p.layout_tabbar.setCurrentIndex(keys(p, p.layout_tabbar).index("table:" + pane.uid)); pump(30)
        ck("desde el Layout se abre la tabla", p.view_stack.currentWidget() is p.tables.pages[pane.uid] and win.menuBar().isVisible())
        p.open_table(b, "dock"); pump(10)
        # guardar y abrir
        path = os.path.join(os.environ["OWEN_WORK"], "tablas.qgz")
        QgsProject.instance().write(path); pump(10)
        iface.newProject(False); pump(30)
        ck("cerrar proyecto cierra las tablas", not p.tables.panes and not natives(), (p.tables.panes, natives()))
        iface.addProject(path); pump(60)
        ck("al abrir vuelven las tablas", sorted(e["mode"] for e in p.tables.state()) == ["dock", "tab"], p.tables.state())
        tab_uid = p.tables.tab_ids()[0]
        ck("pestaña de tabla restaurada en su lugar", keys(p).index("table:" + tab_uid) == 1, keys(p))
        ck("ninguna ventana suelta", not visible_windows())
        # quitar capa con tabla abierta
        b2 = p.tables.panes[next(u for u, x in p.tables.panes.items() if x.mode == "dock")].layer
        QgsProject.instance().removeMapLayer(b2.id()); pump(20)
        ck("quitar la capa cierra su tabla", len(p.tables.dock.panes()) == 0 and not p.tables.dock.isVisible())
        # borrar un mapa con la tabla de una capa oculta
        p.add_map(); pump(10)
        c = layer("c"); QgsProject.instance().addMapLayer(c); pump(10)
        cp = p.open_table(c, "tab"); pump(10)
        mid = p.active_id
        p.activate(next(m["id"] for m in p.maps if m["id"] != mid)); pump(10)
        QMessageBox.question = staticmethod(lambda *a, **k: ayuda.enum(QMessageBox, "StandardButton", "Yes"))
        p.delete_map(mid); pump(20)
        ck("borrar mapa cierra la tabla de su capa", cp.uid not in p.tables.panes and "table:" + cp.uid not in keys(p), keys(p))
        # cerrar con la X de la pestaña
        n0 = len(natives())
        p._on_tab_close(keys(p).index("table:" + tab_uid)); pump(20)
        ck("la X cierra la tabla de QGIS", tab_uid not in p.tables.panes and len(natives()) == n0 - 1 and p.view_stack.currentWidget() is p._map_page)
        a3 = next(l for l in QgsProject.instance().mapLayers().values() if l.name() == "a")
        p.open_table(a3, "tab"); pump(10)
        qgis.utils.unloadPlugin("owen"); pump(20)
        ck("al descargar, la tabla vuelve a su ventana normal", len(visible_windows()) == 1 and win.centralWidget() is not None, visible_windows())
    except Exception:
        log("EXC " + traceback.format_exc())
    log("FIN"); os._exit(0)
QTimer.singleShot(3000, run)
