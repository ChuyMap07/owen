import os, traceback, time
import ayuda
from qgis.PyQt.QtCore import QTimer, QPoint
from qgis.PyQt.QtWidgets import QApplication, QMessageBox
from qgis.core import QgsProject, QgsVectorLayer, QgsApplication
import qgis.utils
out = open(os.environ["OWEN_OUT"], "w")
def log(m): out.write(m + "\n"); out.flush()
def pump(n=10):
    for _ in range(n): QApplication.processEvents(); time.sleep(0.03)
def ck(name, cond, extra=""): log(("OK   " if cond else "FAIL ") + name + ("  -> %s" % (extra,) if extra != "" else ""))
def _msg(message, tag, level):
    if "Traceback" in message or tag.startswith("Python"): log("PYTHON: " + message[-900:])
QgsApplication.messageLog().messageReceived.connect(_msg)
def run():
    try:
        iface = qgis.utils.iface; win = iface.mainWindow()
        win.showMaximized(); pump(20)
        import ayuda; ayuda.encender()
        p = ayuda.mapas()
        QgsProject.instance().addMapLayer(QgsVectorLayer("Point?crs=EPSG:4326", "a", "memory")); pump(20)
        p.add_map(); pump(20)
        shot = os.environ.get("MM_SHOT")
        if shot: win.grab().save(shot + "_mapas.png")
        mpos = p.tabbar.mapTo(win, QPoint(0, 0))
        p.new_layout(); pump(40)
        lpos = p.layout_tabbar.mapTo(win, QPoint(0, 0))
        if shot: win.grab().save(shot + "_layout.png")
        ck("pestañas en el mismo lugar (x)", abs(mpos.x() - lpos.x()) <= 2, (mpos.x(), lpos.x()))
        ck("pestañas en el mismo lugar (y)", abs(mpos.y() - lpos.y()) <= 2, (mpos.y(), lpos.y()))
        # Con espacio salen Guardar/Nueva/Aplicar; en una ventana angosta, el menú compacto «Plantillas».
        ck("plantillas visibles (completas o menú)", p._tpl_full.isVisible() != p.layout_templates.isVisible()
           and (p._tpl_full.isVisible() or p._layout_filler.width() < p._tpl_full.sizeHint().width() + 8),
           (p._tpl_full.isVisible(), p.layout_templates.isVisible(), p._layout_filler.width()))
        # Owen y el Catálogo comparten la barra lateral y se alternan, también con un layout a la vista
        plugin = qgis.utils.plugins["owen"]
        owen, cat = plugin.main.tab.button, plugin.catalog_tab
        seen = lambda: (plugin.main.visible(), p.catalog.isVisible(), owen.isChecked(), cat.isChecked())
        ck("los dos empiezan cerrados", seen() == (False, False, False, False) and cat.isVisible(), seen())
        cat.click(); pump()
        ck("«Catálogo» lo abre", seen() == (False, True, False, True), seen())
        if shot: win.grab().save(shot + "_catalogo.png")
        owen.click(); pump(20)
        ck("«Owen» toma su lugar", seen() == (True, False, True, False), seen())
        place = plugin.main.dock.geometry()
        if shot: win.grab().save(shot + "_owen.png")
        cat.click(); pump(20)
        ck("y el Catálogo vuelve al mismo hueco", seen() == (False, True, False, True) and p.catalog.width() == place.width() and p.catalog.x() == place.x(),
           (seen(), p.catalog.geometry(), place))
        plugin.toggle(True); pump()
        ck("abrir Owen por el menú o con el atajo también alterna", seen() == (True, False, True, False), seen())
        p.act_catalog.trigger(); pump()
        ck("y el Catálogo por el menú", seen() == (False, True, False, True), seen())
        cat.click(); pump()
        ck("otro clic lo cierra", seen() == (False, False, False, False), seen())
        ck("sin iconos de tabla ni de catálogo en la barra de pestañas", not hasattr(p, "btn_table") and not hasattr(p, "btn_catalog"))
        from owen.core import maps
        maps.stop(); plugin._place_catalog_tab(); pump()
        ck("sin mapas en pestañas no hay «Catálogo»", plugin.catalog_tab is None and owen.isVisible())
        maps.start(iface); plugin._place_catalog_tab(); pump(20); p = maps.manager()
        ck("al encenderlos vuelve", plugin.catalog_tab.isVisible())
        p._on_tab_changed(next(i for i in range(p.tabbar.count()) if p._tab_key(i).startswith("layout:"))); pump(30)
        # volver a mapas, cambiar ancho del panel de capas y volver al Layout: se realinea
        p._on_tab_changed(next(i for i in range(p.tabbar.count()) if p._tab_key(i).startswith("map:"))); pump(20)
        dock = next(d for d in win.findChildren(__import__("qgis.PyQt.QtWidgets", fromlist=["QDockWidget"]).QDockWidget) if d.objectName() == "Layers")
        win.resizeDocks([dock], [dock.width() + 120], __import__("qgis.PyQt.QtCore", fromlist=["Qt"]).Qt.Orientation.Horizontal); pump(20)
        mpos = p.tabbar.mapTo(win, QPoint(0, 0))
        p._on_tab_changed(next(i for i in range(p.tabbar.count()) if p._tab_key(i).startswith("layout:"))); pump(30)
        lpos = p.layout_tabbar.mapTo(win, QPoint(0, 0))
        ck("se realinea si cambia el ancho del panel de capas", abs(mpos.x() - lpos.x()) <= 2 and abs(mpos.y() - lpos.y()) <= 2, (mpos, lpos))
        # lado a lado desde el boton
        p._on_tab_changed(next(i for i in range(p.tabbar.count()) if p._tab_key(i).startswith("map:"))); pump(20)
        from qgis.PyQt.QtWidgets import QMenu
        m = QMenu(); p._fill_side_menu(m)
        other = [x["name"] for x in p.maps if x["id"] != p.active_id]
        ck("menu Lado a lado lista el otro mapa", [a.text() for a in m.actions()][:1] == other, [a.text() for a in m.actions()])
        m.actions()[0].trigger(); pump(30)
        ck("Lado a lado abre la vista", p._side_ids() != [])
        if shot: win.grab().save(shot + "_lado.png")
    except Exception:
        log("EXC " + traceback.format_exc())
    log("FIN"); os._exit(0)
QTimer.singleShot(3000, run)
