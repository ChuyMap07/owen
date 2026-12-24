"""Mapa, layout y escena: las pestañas de arriba y las de la orilla (Owen, Catálogo) no se mueven al pasar de una vista a otra."""
import os
import ayuda
exec(open(os.path.join(os.path.dirname(ayuda.__file__), "escena.py"), encoding="utf-8").read().split("def run():")[0])


def run():
    try:
        iface, prj, win = qgis.utils.iface, QgsProject.instance(), qgis.utils.iface.mainWindow()
        ayuda.encender(); pump(1)
        win.setGeometry(0, 0, 1440, 889); pump(1)
        from owen.core import maps
        from owen.tools import scene_view
        prj.clear(); prj.setCrs(QgsCoordinateReferenceSystem("EPSG:32613"))
        m = maps.manager(); pump(.5)
        side = qgis.utils.plugins["owen"].side_tab.button
        views = {"mapa": "map:" + m.maps[0]["id"]}
        m.new_layout(); pump(1)
        views["layout"] = m.active_view_key
        if scene_view.ready(iface):
            views["escena"] = "scene:" + scene_view.book().create(); pump(1)

        def go(name):
            if name == "mapa":
                m.open_map(m.maps[0]["id"])
            else:
                m.catalog_open(views[name])
            pump(.7)
            bar = m.layout_tabbar if name == "layout" else m.tabbar
            a, b = bar.mapTo(win, bar.rect().topLeft()), side.mapTo(win, side.rect().topLeft())
            return a.x(), a.y(), b.x(), b.y()

        first = go("mapa")
        for name in ("layout", "mapa", "escena", "layout", "escena", "mapa", "layout", "mapa"):
            if name in views:
                now = go(name); shot("alturas_" + name)
                ck("%s: pestañas y barra lateral en su lugar" % name, now == first, (first, now))
    except Exception:
        log("EXC " + traceback.format_exc())
    finally:
        log("FIN"); os._exit(0)


QTimer.singleShot(3000, run)
