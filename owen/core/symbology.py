"""El panel Simbología avanzada: la puerta de entrada para el resto de Owen.

El trabajo lo hace `simbologia/` (el complemento Simbología Avanzada de Jesús Mora). Aquí se enciende y se apaga (ajuste
`simbologia`, encendido de fábrica) y se cuida que no haya dos a la vez con el complemento suelto. Su botón va donde siempre: en la
barra del panel Capas, junto al de estilo de capas; no en el chat.
"""

STANDALONE = "simbologia_avanzada"          # el complemento suelto, de donde viene este panel
_STATE = {"plugin": None, "error": "", "provider": None}
TABS = {"primaria": "Simbología principal", "variar": "Variar la simbología por atributo", "dibujo": "Dibujo de capa de símbolos",
        "filtros": "Filtros de visualización", "avanzadas": "Opciones avanzadas de simbología"}
# herramientas del menú ≡ del panel
TOOLS = {"agregacion": "aggregation", "etiquetas": "labels", "efectos": "effects", "terreno": "terrain", "galeria": "gallery", "3d": "3d"}
PLACES = tuple(TABS) + tuple(TOOLS)


def enabled():
    from . import settings
    return str(settings.get("simbologia", "true")).lower() != "false"


def panel():
    """El complemento interno encendido, o None."""
    return _STATE["plugin"]


def error():
    return _STATE["error"]


def standalone_active():
    from . import maps
    return maps.other_active(STANDALONE)


def retire_standalone():
    from . import maps
    maps.retire(STANDALONE)


def start(iface):
    """Pone el botón, el clic derecho, los menús y las herramientas de cartografía. Nunca lanza errores: Owen debe cargar igual."""
    if _STATE["plugin"] is not None:
        return True
    if not enabled() or standalone_active() or iface is None or iface.mainWindow() is None:
        return False
    item = None
    try:
        from ..simbologia.plugin import SimbologiaAvanzadaPlugin
        stop_provider()                     # QGIS pudo pedir antes sólo las herramientas de Procesos
        item = SimbologiaAvanzadaPlugin(iface)
        item.initGui()
        from ..simbologia import simbologia_3d
        if simbologia_3d.available():
            from ..simbologia.simbologia_3d import scene
            scene.OPENER = _open_scene
    except Exception as exc:  # noqa: BLE001
        _STATE["error"] = "%s: %s" % (type(exc).__name__, exc)
        _log("No se pudo encender Simbología avanzada: %s" % _STATE["error"])
        if item is not None:
            try:
                item.unload()
            except Exception as again:  # noqa: BLE001
                _log("Tampoco se pudo retirar del todo: %s" % again)
        return False
    _STATE["plugin"], _STATE["error"] = item, ""
    return True


def stop():
    item, _STATE["plugin"] = _STATE["plugin"], None
    if item is not None:
        try:
            item.unload()
        except Exception as exc:  # noqa: BLE001
            _STATE["error"] = "%s: %s" % (type(exc).__name__, exc)
            _log("Al apagar Simbología avanzada: %s" % _STATE["error"])
    stop_provider()


def apply(iface):
    """Después de guardar la configuración: enciende o apaga sin reiniciar QGIS."""
    if enabled():
        return start(iface)
    stop()
    return False


def start_provider():
    """Sólo las herramientas de Procesos, sin ventana (qgis_process)."""
    if _STATE["plugin"] is not None or _STATE["provider"] is not None or not enabled() or standalone_active():
        return
    from qgis.core import QgsApplication
    from ..simbologia.carto.provider import CartographyProvider
    from ..simbologia.plugin import plugin_icon
    _STATE["provider"] = CartographyProvider(plugin_icon())
    QgsApplication.processingRegistry().addProvider(_STATE["provider"])


def stop_provider():
    provider, _STATE["provider"] = _STATE["provider"], None
    if provider is not None:
        from qgis.core import QgsApplication
        QgsApplication.processingRegistry().removeProvider(provider)


def show(layer=None, tab=None):
    """Abre el panel, con esa capa y en esa pestaña. False si está apagado."""
    item = _STATE["plugin"]
    if item is None:
        return False
    if layer is not None:
        item.iface.setActiveLayer(layer)
    item.show_for_active_layer()
    if layer is not None and item.dock.layer is not layer:
        item.dock.set_layer(layer)
    if tab in TOOLS:
        key = TOOLS[tab]
        if key not in item.dock.tools or not item.dock.tool_actions[key].isVisible():
            return False
        item.dock.open_tool(key)
    elif tab:
        from ..simbologia.i18n import tr
        tabs, title = item.dock.tabs, tr(TABS[tab])
        i = next((i for i in range(tabs.count()) if tabs.tabToolTip(i) == title), None)
        if i is None or not tabs.isTabVisible(i):
            return False
        item.dock.open_tool_key = None
        item.dock.close_editors()
        tabs.setCurrentIndex(i)
    return True


def apply_3d(layer, options):
    """Pone en la capa las opciones 3D de este panel (las que cambian; el resto son las de fábrica)."""
    from ..simbologia.simbologia_3d import engine
    from .symbol3d import Symbol3DError
    try:
        engine.apply_to_layer(layer, {**engine.DEFAULTS, **options})
    except ValueError as exc:
        raise Symbol3DError(str(exc)) from exc


def panel_3d(parent=None):
    """La pestaña 3D de este panel, suelta, para ponerla dentro de una escena; None si está apagado o QGIS no trae 3D."""
    if not enabled():
        return None
    from ..simbologia import simbologia_3d
    if not simbologia_3d.available():
        return None
    from ..simbologia.simbologia_3d.panel import Symbology3DPanel
    out = Symbology3DPanel(None, parent)
    out.view_box.hide()                      # el terreno y la luz son de la escena
    return out


def _open_scene(terrain, scale, azimuth, altitude, outline):
    """«Abrir vista 3D» del panel: la escena de Owen en su pestaña. False si aquí no se puede y debe abrir la de QGIS."""
    from ..tools import scene_view
    book = scene_view.book()
    if book is None or not scene_view.ready(book.iface):
        return False
    sid = book.open_from_panel(terrain, scale, outline)
    canvas = book.scenes[sid].canvas if sid else None
    if canvas is not None:
        from ..simbologia.simbologia_3d.scene import configure
        settings = canvas.mapSettings()
        configure(settings, {"azimuth": azimuth, "altitude": altitude, "outline": settings.eyeDomeLightingEnabled()})
    return bool(sid)


def gallery():
    """(galería de ArcGIS Pro ya traída a este QGIS o None, estilo del ArcGIS Pro instalado o None)."""
    from ..simbologia.core import arcgis_gallery
    return arcgis_gallery.library(), arcgis_gallery.installed_style()


def bring_gallery():
    """Empieza a traer la galería del ArcGIS Pro instalado, con su barra de avance en el panel. False si el panel está apagado."""
    from ..simbologia.core import arcgis_gallery
    if not show() or not show(None, "galeria"):
        return False
    page = _STATE["plugin"].dock.gallery_panel
    if page.builder is None:
        page.start_build(arcgis_gallery.installed_style())
    return True


def beside(window, dock):
    """El chat se abre en pestañas con el panel si ya estaba abierto en ese lado: uno sobre otro no caben."""
    item = _STATE["plugin"]
    mine = item.dock if item is not None else None
    if mine is not None and not mine.isHidden() and not mine.isFloating() and window.dockWidgetArea(mine) == window.dockWidgetArea(dock):
        window.tabifyDockWidget(mine, dock)


def _log(text):
    try:
        from qgis.core import QgsMessageLog
        QgsMessageLog.logMessage(text, "Owen")
    except Exception:  # noqa: BLE001
        pass
