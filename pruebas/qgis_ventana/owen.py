# Owen con varios mapas: herramientas del chat, layouts, atlas, tablas, deshacer, encender y apagar. Ver correr.sh
import os, sys, time, traceback
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import QApplication, QMessageBox
from qgis.core import (QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsLayoutFrame, QgsLayoutItemAttributeTable,
                       QgsLayoutItemLegend, QgsLayoutItemMap, QgsPrintLayout, QgsProject, QgsRectangle, QgsVectorLayer,
                       QgsVectorFileWriter)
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


def names():
    return sorted(l.name() for l in QgsProject.instance().mapLayers().values() if not l.customProperty("owen_ubicacion"))


def tree():
    return [n.name() for n in QgsProject.instance().layerTreeRoot().findLayers() if n.layer() and not n.layer().customProperty("owen_ubicacion")]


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


def run():
    iface = qgis.utils.iface
    prj = QgsProject.instance()
    try:
        ayuda.encender(); pump(30)
        from owen.core import maps, settings
        settings.set_("download_dir", WORK)
        plugin = qgis.utils.plugins["owen"]
        ck("viene encendido", maps.enabled() and maps.manager() is not None, maps.error())
        t = plugin.get_tools()
        do = lambda tool, **a: (t.registry.execute(tool, a), pump())[0]

        def fails(tool, **a):
            try:
                do(tool, **a)
            except Exception as e:  # noqa: BLE001
                return str(e)
            return ""

        prj.addMapLayers([layer("Municipios"), layer("Rios", "LineString")]); pump()
        ck("con un mapa el contexto no cambia", "Mapas del proyecto" not in t.project_context())
        first = maps.items()[0]["name"]
        do("manage_map", action="renombrar", map=first, new_name="Base")
        ck("renombra", [x["name"] for x in maps.items()] == ["Base"])
        do("undo_last_change")
        ck("deshace el nombre", [x["name"] for x in maps.items()] == [first])
        do("manage_map", action="renombrar", new_name="Base")

        # layouts de Owen: mapa con diseño, atlas y tabla
        r = do("design_map", title="Municipios", layer="Municipios")
        design = next(l for l in prj.layoutManager().printLayouts())
        dmap = next(i for i in design.items() if isinstance(i, QgsLayoutItemMap) and i.layers())
        had, styles = [l.id() for l in dmap.layers()], dict(dmap.layerStyleOverrides())
        maps.manager().open_map(maps.active_id()); pump()
        extra = QgsPrintLayout(prj); extra.initializeDefaults(); extra.setName("Tabla"); prj.layoutManager().addLayout(extra)
        table = QgsLayoutItemAttributeTable.create(extra); extra.addMultiFrame(table)
        muni = next(l for l in prj.mapLayers().values() if l.name() == "Municipios")
        table.setVectorLayer(muni); frame = QgsLayoutFrame(extra, table); frame.attemptSetSceneRect(frame.rect()); table.addFrame(frame)
        extra.atlas().setCoverageLayer(muni); extra.atlas().setEnabled(True); extra.atlas().updateFeatures()
        ncol = len(table.columns())
        follow = QgsLayoutItemMap(extra); extra.addLayoutItem(follow)
        auto = QgsLayoutItemLegend(extra); extra.addLayoutItem(auto); auto.setLinkedMap(follow); pump()

        r = do("manage_map", action="nuevo", new_name="Geología")
        ck("mapa nuevo activo y vacío", [x["name"] for x in maps.items() if x["active"]] == ["Geología"] and names() == [], names())
        ck("el mapa con diseño conserva sus capas", [l.id() for l in dmap.layers()] == had, (had, [l.id() for l in dmap.layers()]))
        ck("y sus estilos", dict(dmap.layerStyleOverrides()) == styles)
        ck("la tabla conserva su capa y columnas", table.vectorLayer() is not None and len(table.columns()) == ncol)
        ck("el atlas sigue encendido", extra.atlas().enabled() and extra.atlas().coverageLayer() is not None and extra.atlas().count() == 4)
        ck("el mapa que seguía al proyecto muestra su mapa", sorted(l.name() for l in follow.layers()) == ["Municipios", "Rios"],
           [l.name() for l in follow.layers()])
        ck("su leyenda también", len(auto.model().rootGroup().findLayers()) == 2)
        prj.addMapLayer(layer("Fallas", "LineString")); prj.addMapLayer(layer("Contactos")); pump()
        ctx = t.project_context()
        ck("el contexto dice los mapas", "- mapa 'Geología' (activo)" in ctx and "- mapa 'Base': " in ctx and "Municipios" in ctx, ctx[:600])
        ck("dice en qué mapa está la capa", "mapa 'Base'" in fails("zoom_to_layer", layer="Municipios"))

        # pasar capas
        before = tree()
        do("send_layers_to_map", layers=["Fallas"], map="Base")
        ck("mueve la capa", "Fallas" not in names() and "Fallas" in [l.name() for l in maps.layers_of(maps.find("Base")["id"])])
        do("undo_last_change")
        ck("deshacer la regresa a su lugar", tree() == before and "Fallas" not in [l.name() for l in maps.layers_of(maps.find("Base")["id"])], tree())
        do("send_layers_to_map", layers=["Fallas", "Contactos"], map="Estructuras", copy=True, create=True)
        ck("copia a un mapa que no existía", [l.name() for l in maps.layers_of(maps.find("Estructuras")["id"])] == ["Fallas", "Contactos"]
           and tree() == before, [l.name() for l in maps.layers_of(maps.find("Estructuras")["id"])])
        do("undo_last_change")
        ck("deshacer quita copias y mapa", maps.find("Estructuras") is None and tree() == before, [x["name"] for x in maps.items()])
        ck("mapa que no existe: lo dice", "Base" in fails("send_layers_to_map", layers=["Fallas"], map="Zzz"))

        # estilo en un mapa, cambio de mapa, deshacer
        do("set_layer_color", layer="Fallas", color="#ff0000")
        color = lambda: next(l for l in maps.layers_of(maps.find("Geología")["id"]) if l.name() == "Fallas").renderer().symbol().color().name()
        ck("pinta", color() == "#ff0000", color())
        do("show_maps", maps=["Base"])
        do("undo_last_change")
        ck("deshacer vuelve al mapa del cambio", maps.find("activo")["name"] == "Geología" and color() != "#ff0000")

        # lado a lado
        do("show_maps", maps=["Base", "Geología"], link="escala")
        m = maps.manager()
        ck("dos mapas lado a lado", m._side_ids() == [maps.find("Geología")["id"]] and m.link_mode == "scale")
        view = m._map_windows[maps.find("Geología")["id"]]
        ck("la vista muestra sus capas", sorted(l.name() for l in view.canvas.layers()) == ["Contactos", "Fallas"])
        ck("Owen sigue en el mapa activo", t.active_canvas() is iface.mapCanvas())
        ck("la vista se llama como su mapa", t.canvases.name(view.canvas) == "Geología", t.canvases.name(view.canvas))
        do("show_maps", maps=[])
        ck("cierra las vistas", m._side_ids() == [])

        # layout con varios mapas
        r = do("create_maps_layout", title="Comparación")
        lay = prj.layoutManager().layoutByName(r["layout"])
        items = [i for i in lay.items() if isinstance(i, QgsLayoutItemMap)]
        ck("layout con dos mapas y sus capas", sorted(sorted(l.name() for l in i.layers()) for i in items)
           == [["Contactos", "Fallas"], ["Municipios", "Rios"]], [[l.name() for l in i.layers()] for i in items])
        page = lay.pageCollection().page(0).pageSize()
        out = [i.displayName() for i in lay.items() if hasattr(i, "positionWithUnits") and i.type() != 65638 and
               (i.positionWithUnits().x() + i.sizeWithUnits().width() > page.width() + .1 or
                i.positionWithUnits().y() + i.sizeWithUnits().height() > page.height() + .1)]
        ck("todo cabe en la hoja", not out, out)
        dock = plugin.main.ensure_dock(); plugin.toggle(True); pump()
        ck("el chat sigue a la vista con un layout abierto", dock.isVisible())
        if os.environ.get("OWEN_SHOTS"):
            iface.mainWindow().grab().save(os.path.join(os.environ["OWEN_SHOTS"], "layout_varios.png"))

        # cambiar un layout de otro mapa desde el chat
        do("show_maps", maps=["Geología"])
        do("set_layout_text", layout=design.name(), **{"title": "Otro"}) if False else do("list_layout_items", layout=design.name())
        ck("trabajar con un layout activa su mapa", maps.find("activo")["name"] == "Base", maps.find("activo"))

        # duplicar
        do("show_maps", maps=["Base"])
        do("manage_map", action="duplicar", new_name="Base B")
        ck("duplica con capas propias", tree() == ["Municipios", "Rios"] and maps.find("activo")["name"] == "Base B", tree())
        do("undo_last_change")
        ck("deshace el duplicado", "Base B" not in [x["name"] for x in maps.items()] and maps.find("activo")["name"] == "Base", maps.items())

        # guardar, abrir
        path = os.path.join(WORK, "p.qgz")
        prj.setCrs(QgsCoordinateReferenceSystem("EPSG:6372")); pump()
        prj.write(path); pump(40)
        stamp = os.path.getmtime(path)
        ck("QGIS no cree que el archivo cambió por fuera", abs(prj.lastModified().toMSecsSinceEpoch() / 1000 - stamp) < 1.5)
        prj.addMapLayer(layer("Extra")); prj.setDirty(False)
        iface.addProject(path); pump(60)
        ck("abre los dos mapas", [x["name"] for x in maps.items()] == ["Base", "Geología"] and names() == ["Municipios", "Rios"], (names(), maps.items()))
        ck("recién abierto no está «modificado»", not prj.isDirty())
        lay = prj.layoutManager().layoutByName("Comparación")
        ck("el layout de varios mapas vuelve completo", all(i.layers() for i in lay.items() if isinstance(i, QgsLayoutItemMap)))
        extra = prj.layoutManager().layoutByName("Tabla")
        do("show_maps", maps=["Geología"])
        ck("el atlas aguanta tras reabrir", extra.atlas().enabled() and extra.atlas().count() == 4)
        ck("cada mapa con su SRC", iface.mapCanvas().mapSettings().destinationCrs().authid() == "EPSG:4326",
           iface.mapCanvas().mapSettings().destinationCrs().authid())

        # empaquetar: van las capas de todos los mapas
        r = do("package_project", folder=WORK, name="Todo", zip=False)
        pack = QgsProject(); found = [os.path.join(d, f) for d, _s, fs in os.walk(WORK) for f in fs if f.lower() == "todo.qgz"]
        ck("el paquete lleva las capas de todos los mapas", bool(found) and pack.read(found[0]) and sorted(l.name() for l in pack.mapLayers().values() if not l.customProperty("owen_ubicacion"))
           == ["Contactos", "Fallas", "Municipios", "Rios"] and all("datos" in l.source() for l in pack.mapLayers().values()),
           [(l.name(), l.source()) for l in pack.mapLayers().values()])
        ck("empaquetar no cambia el proyecto abierto", prj.fileName() == path and names() == ["Contactos", "Fallas"])

        # apagar y encender con el proyecto abierto
        from qgis.PyQt.QtWidgets import QDockWidget
        wide = lambda: {d.objectName(): d.width() for d in iface.mainWindow().findChildren(QDockWidget)
                        if d.isVisible() and d.objectName() in ("Layers", "Browser", "OwenChatDock")}
        docks = wide()
        maps.set_enabled(False); maps.apply(iface); pump(30)
        ck("al apagar, los paneles conservan su ancho", all(abs(wide().get(k, 0) - w) < 12 for k, w in docks.items()), (docks, wide()))
        ck("apagado: todas las capas en el proyecto", names() == ["Contactos", "Fallas", "Municipios", "Rios"], names())
        ck("apagado: sin barra ni errores", maps.manager() is None and not maps.error() and iface.mapCanvas().isVisible())
        ck("apagado: lo dice", "apagados" in fails("list_maps"))
        ck("apagado: el layout sigue completo", all(i.layers() for i in lay.items() if isinstance(i, QgsLayoutItemMap)))
        maps.set_enabled(True); maps.apply(iface); pump(30)
        do("show_maps", maps=["Geología"]); pump(20)       # abrió en el layout que seguía abierto (y pudo apretar un poco los paneles)
        ck("al encender, los paneles conservan su ancho", docks and all(abs(wide().get(k, 0) - w) < 60 for k, w in docks.items()), (docks, wide(), maps.manager().active_view_key))
        ck("encendido otra vez: mismos mapas", [x["name"] for x in maps.items()] == ["Base", "Geología"] and names() == ["Contactos", "Fallas"],
           (names(), maps.items()))
        ck("sin grupos sobrantes", [g.name() for g in prj.layerTreeRoot().findGroups()] == [], [g.name() for g in prj.layerTreeRoot().findGroups()])

        # abrir con un QGIS sin Owen, cambiar y guardar
        maps.set_enabled(False); maps.apply(iface); pump(30)
        prj.setDirty(False); iface.addProject(path); pump(40)
        ck("sin Owen se ven todas las capas", names() == ["Contactos", "Fallas", "Municipios", "Rios"], names())
        prj.addMapLayer(layer("Nueva")); prj.write(path); pump(30)
        maps.set_enabled(True); prj.setDirty(False); prj.clear(); maps.apply(iface); pump(20)
        iface.addProject(path); pump(50)
        ck("con Owen vuelven los mapas y la capa nueva", names() == ["Municipios", "Nueva", "Rios"]
           and sorted(l.name() for l in maps.layers_of(maps.find("Geología")["id"])) == ["Contactos", "Fallas"], names())

        # eliminar
        do("manage_map", action="eliminar", map="Geología")
        ck("eliminar pregunta y borra", ASKED and maps.find("Geología") is None and [x["name"] for x in maps.items()] == ["Base"])
        ck("no elimina el único", "único" in fails("manage_map", action="eliminar"))
    except Exception:  # noqa: BLE001
        log("EXC " + traceback.format_exc())
    log("FIN")
    QgsProject.instance().setDirty(False)
    os._exit(0)


QTimer.singleShot(1500, run)
