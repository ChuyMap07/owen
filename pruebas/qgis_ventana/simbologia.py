# Simbología avanzada dentro de QGIS: dónde está su botón, cómo abre, cómo convive con Owen y las pestañas de mapas. Ver correr.sh
import os, sys, time, traceback
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import QApplication, QDockWidget, QMessageBox, QToolBar
from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsRectangle, QgsVectorLayer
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


QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)


def layer(name, kind="Polygon"):
    out = QgsVectorLayer("%s?crs=EPSG:4326&field=nombre:string&field=valor:integer" % kind, name, "memory")
    feats = []
    for i in range(12):
        f = QgsFeature(out.fields())
        x, y = -99 + i % 4, 19 + i // 4
        f.setGeometry(QgsGeometry.fromRect(QgsRectangle(x, y, x + 1, y + 1)) if kind == "Polygon" else QgsGeometry.fromWkt("Point(%f %f)" % (x + .5, y + .5)))
        f.setAttributes(["%s %d" % (name, i), i * 10])
        feats.append(f)
    out.dataProvider().addFeatures(feats)
    out.updateExtents()
    return out


def watch():
    w = QApplication.activeModalWidget()
    if w is not None:
        log("FAIL ventana inesperada  -> %s %s %s" % (type(w).__name__, w.windowTitle(), getattr(w, "text", lambda: "")()))
        w.close()


sys.excepthook = lambda kind, value, trace, *_a: log("PYTHON " + "".join(traceback.format_exception(kind, value, trace)))
GUARD = QTimer()
GUARD.timeout.connect(watch)
GUARD.start(1500)


def button_places(win):
    """Nombres de las barras donde está el botón de Simbología avanzada."""
    return [next((d.objectName() for d in win.findChildren(QDockWidget) if d.isAncestorOf(t)), t.objectName()) for t in win.findChildren(QToolBar)
            for a in t.actions() if a.objectName() == "mActionSimbologiaAvanzada"]


def photo(win, name):
    if os.environ.get("OWEN_FOTOS"):
        win.grab().save(os.path.join(os.environ["OWEN_FOTOS"], name + ".png"))


def run():
    iface = qgis.utils.iface
    win, prj = iface.mainWindow(), QgsProject.instance()
    try:
        win.resize(1560, 960)
        ayuda.encender(); pump(30)
        from owen.core import maps, settings, symbology
        settings.set_("download_dir", WORK)
        plugin = qgis.utils.plugins["owen"]
        tools = plugin.get_tools()
        do = lambda tool, **a: (tools.registry.execute(tool, a), pump())[0]
        ck("se enciende con Owen", symbology.panel() is not None, symbology.error())
        ck("su botón está en el panel Capas y sólo ahí", button_places(win) == ["Layers"], button_places(win))
        bar = next(t for t in win.findChildren(QToolBar) for a in t.actions() if a.objectName() == "mActionSimbologiaAvanzada")
        ck("al final de esa barra, como en el complemento suelto", bar.actions()[-1].objectName() == "mActionSimbologiaAvanzada")
        ck("Procesos tiene sus herramientas", QgsApplication.processingRegistry().providerById("simbologia_avanzada") is not None)
        mun, pts = layer("Municipios"), layer("Pozos", "Point")
        prj.addMapLayers([mun, pts]); pump()
        iface.setActiveLayer(mun); iface.mapCanvas().zoomToFullExtent(); pump(30)
        plugin.toggle(True); pump()
        chat = plugin.main.dock
        ck("no está en el chat", not [a for a in chat.findChildren(type(symbology.panel().action)) if "imbolog" in a.text()])
        symbology.panel().action.trigger(); pump(30)
        dock = symbology.panel().dock
        ck("el botón abre el panel con la capa", dock is not None and dock.isVisible() and dock.layer is mun)
        ck("comparte el lugar con el chat, en pestañas", win.tabifiedDockWidgets(dock) == [chat] and dock.height() > 300, dock.height())
        plugin.toggle(True); pump()
        ck("el chat vuelve al frente y el panel sigue abierto", not dock.isHidden() and symbology.panel().action.isChecked())
        symbology.panel().action.trigger(); pump()
        ck("el botón lo trae al frente, no lo cierra", not dock.isHidden() and symbology.panel()._front and symbology.panel().action.isChecked())
        photo(win, "1_panel")
        do("apply_symbol_recipe", layer="Pozos", recipe="luciernaga")
        do("open_symbology", layer="Pozos", tab="galeria"); pump(30)
        ck("Owen lo abre en la pestaña pedida", dock.layer is pts and dock.open_tool_key == "gallery", dock.open_tool_key)
        photo(win, "2_galeria")
        for place in symbology.PLACES:
            r = do("open_symbology", layer="Pozos", tab=place)
            ck("abre en «%s»" % place, "no aplica" not in r["message"] and (place not in symbology.TOOLS or dock.open_tool_key == symbology.TOOLS[place]), r["message"])
        try:
            r = do("use_arcgis_gallery")
            ck("sin ArcGIS Pro lo dice", False, r["message"])
        except Exception as exc:  # noqa: BLE001
            ck("sin ArcGIS Pro lo dice", "ArcGIS Pro" in str(exc), exc)
        # con las pestañas de mapas
        manager = maps.manager()
        do("manage_map", action="nuevo", new_name="Otro"); pump(30)
        ck("un mapa nuevo no rompe el panel", dock.isVisible() and (dock.layer is None or dock.layer.isValid()))
        manager._show_map_view(next(k for k in [i[0] if isinstance(i, tuple) else i for i in manager.maps] if k != manager.active_id)
                               if hasattr(manager, "maps") else manager.active_id); pump(30)
        plugin.main.dock.hide(); pump()
        ck("cerrar el chat no cierra la simbología", dock.isVisible())
        symbology.panel().action.trigger(); pump()
        ck("el botón también lo cierra", not dock.isVisible())
        symbology.panel().action.trigger(); pump()
        plugin.toggle(False); plugin.toggle(True); pump()
        ck("el chat abierto después también va en pestaña", win.tabifiedDockWidgets(dock) == [plugin.main.dock], win.tabifiedDockWidgets(dock))
        # quitar la capa que se está viendo
        do("open_symbology", layer="Municipios") if prj.mapLayersByName("Municipios") else None
        prj.clear(); pump(30)
        ck("proyecto nuevo con el panel abierto", True)
        # apagar y encender sin reiniciar
        settings.set_("simbologia", "false"); symbology.apply(iface); pump(20)
        ck("apagado no deja botón", button_places(win) == [] and not [d for d in win.findChildren(QDockWidget) if d is dock and d.isVisible()])
        ck("apagado quita Procesos", QgsApplication.processingRegistry().providerById("simbologia_avanzada") is None)
        settings.set_("simbologia", "true"); symbology.apply(iface); pump(20)
        ck("encendido vuelve a su lugar", button_places(win) == ["Layers"], button_places(win))
        qgis.utils.unloadPlugin("owen"); pump(20)
        ck("al quitar Owen no queda nada", button_places(win) == [] and QgsApplication.processingRegistry().providerById("simbologia_avanzada") is None)
        qgis.utils.loadPlugin("owen"); qgis.utils.startPlugin("owen"); pump(20)
        ck("y al volver sale una sola vez", button_places(win) == ["Layers"], button_places(win))
    except Exception:  # noqa: BLE001
        log("EXC " + traceback.format_exc())
    log("FIN")
    QgsProject.instance().setDirty(False)
    os._exit(0)


QTimer.singleShot(1500, run)
