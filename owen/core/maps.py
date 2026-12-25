"""Varios mapas en un proyecto: la puerta de entrada para el resto de Owen.

El trabajo lo hace `multimap/manager.py`. Aquí se enciende y se apaga (ajuste `multimap`, encendido de fábrica), se cuida que
no haya dos a la vez con el complemento Multimap Layout suelto y se ofrecen consultas sencillas. Con la función apagada, o si
algo falló al encenderla, todo contesta como si el proyecto tuviera un solo mapa.
"""

import re

from .text import normalize, rank_candidates

STANDALONE = "multimap_layout"       # el complemento suelto, de donde viene esta función
_STATE = {"manager": None, "error": ""}
_WATCHERS = []                       # a quién avisar cuando cambia lo que se ve (ver `watch`)


def enabled():
    from . import settings
    return str(settings.get("multimap", "true")).lower() != "false"


def set_enabled(on):
    from . import settings
    settings.set_("multimap", "true" if on else "false")


def manager():
    return _STATE["manager"]


def error():
    return _STATE["error"]


def other_active(name):
    """¿Ese complemento suelto está activo (o QGIS lo va a cargar en este arranque)?"""
    import os
    try:
        import qgis.utils as utils
        if name in getattr(utils, "plugins", {}):
            return True
        from qgis.PyQt.QtCore import QSettings
        if str(QSettings().value("PythonPlugins/" + name, "false")).lower() != "true":
            return False
        return any(os.path.isdir(os.path.join(path, name)) for path in getattr(utils, "plugin_paths", []))
    except Exception:  # noqa: BLE001
        return False


def retire(name):
    """Deja apagado ese complemento suelto para el próximo arranque (no se descarga en caliente ni se borra)."""
    from qgis.PyQt.QtCore import QSettings
    QSettings().setValue("PythonPlugins/" + name, False)


def standalone_active():
    """¿Está activo el complemento Multimap Layout suelto?"""
    return other_active(STANDALONE)


def retire_standalone():
    retire(STANDALONE)


def start(iface):
    """Enciende las pestañas. Devuelve True si quedaron encendidas. Nunca lanza errores: Owen debe cargar igual."""
    if _STATE["manager"] is not None:
        return True
    if not enabled() or standalone_active() or not _full_window(iface):
        return False
    from ..multimap.manager import MultiMapPlugin
    item = MultiMapPlugin(iface)
    try:
        item.initGui()
    except Exception as exc:  # noqa: BLE001
        _STATE["error"] = "%s: %s" % (type(exc).__name__, exc)
        _log("No se pudieron encender los mapas con pestañas: %s" % _STATE["error"])
        try:
            item.unload()
        except Exception as again:  # noqa: BLE001
            _log("Tampoco se pudieron retirar del todo: %s" % again)
        return False
    _STATE["manager"], _STATE["error"] = item, ""
    item.on_view_changed = _view_changed
    _view_changed()
    return True


def stop():
    item, _STATE["manager"] = _STATE["manager"], None
    if item is not None:
        try:
            item.unload()
        except Exception as exc:  # noqa: BLE001
            _STATE["error"] = "%s: %s" % (type(exc).__name__, exc)
            _log("Al apagar los mapas con pestañas: %s" % _STATE["error"])
        _view_changed()


def apply(iface):
    """Después de guardar la configuración: enciende o apaga sin reiniciar QGIS."""
    if enabled():
        return start(iface)
    stop()
    return False


def _full_window(iface):
    """Las pestañas van en la ventana real de QGIS; en las pruebas sin ventana no hay dónde ponerlas."""
    try:
        window = iface.mainWindow()
        return window is not None and window.centralWidget() is not None and iface.layerTreeView() is not None
    except Exception:  # noqa: BLE001
        return False


def _log(text):
    try:
        from qgis.core import QgsMessageLog
        QgsMessageLog.logMessage(text, "Owen")
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------------------------- consultas
def items():
    """[{id, name, active, open}] en el orden de las pestañas; vacío si la función está apagada."""
    m = manager()
    if m is None:
        return []
    order = [k[4:] for k in m._current_view_order() if k.startswith("map:")]
    known = sorted(m.maps, key=lambda x: order.index(x["id"]) if x["id"] in order else len(order))
    return [{"id": x["id"], "name": x["name"], "active": x["id"] == m.active_id, "open": m.is_map_open(x)} for x in known]


def active_id():
    m = manager()
    return m.active_id if m is not None else None


def find(ref, exact=False):
    """El mapa que se nombra: por nombre, por número («el mapa 2», «el segundo») o por posición. None si no está claro.
    Con `exact` no se aceptan nombres parecidos."""
    found = items()
    want = normalize(str(ref or "")).strip()
    if not want or not found:
        return None
    if want in ("activo", "actual", "este", "este mapa", "mapa activo", "mapa actual"):
        return next((x for x in found if x["active"]), None)
    if want in ("otro", "el otro", "otro mapa", "el otro mapa"):
        others = [x for x in found if not x["active"]]
        return others[0] if len(others) == 1 else None
    for x in found:
        if normalize(x["name"]) == want:
            return x
    bare = re.sub(r"^(?:el |la |al |del )?(?:mapa|pestana|map|tab|carte|onglet|aba)\s+(?:de |del |of )?", "", want)
    for x in found:
        if normalize(x["name"]) == bare:
            return x
    if bare.isdigit() and 1 <= int(bare) <= len(found):
        return found[int(bare) - 1]
    position = {"primer": 0, "primero": 0, "primera": 0, "first": 0, "segundo": 1, "segunda": 1, "second": 1,
                "tercer": 2, "tercero": 2, "tercera": 2, "third": 2, "ultimo": -1, "ultima": -1, "last": -1}
    word = re.sub(r"^(?:el |la |the )|\s+(?:mapa|map|pestana|tab)$", "", want)
    if word in position and position[word] < len(found):
        return found[position[word]]
    if exact:
        return None
    ranked = rank_candidates(bare, [x["name"] for x in found], threshold=0.72, limit=2)
    if ranked and (len(ranked) == 1 or ranked[0][1] - ranked[1][1] >= 0.1):
        return next(x for x in found if x["name"] == ranked[0][0])
    return None


def layers_of(map_id):
    """Capas de un mapa, de arriba a abajo, aunque esté guardado."""
    m = manager()
    if m is None:
        return []
    if map_id == m.active_id:
        from ..tools.qgis_tools import own_layers
        keep = {l.id() for l in own_layers()}
        return [n.layer() for n in m._root().findLayers() if n.layer() is not None and n.layerId() in keep]
    found = (m._layer(i) for i in m._struct_layer_ids(m.stored.get(map_id, [])))
    return [l for l in found if l is not None and not l.customProperty("owen_ubicacion")]


def finish_save():
    """El proyecto que se acaba de escribir queda completo en el disco (con las capas de todos los mapas)."""
    m = manager()
    if m is not None:
        m.finish_save()


def watch(function):
    """Llama a `function()` cada vez que cambia la pestaña a la vista, su nombre o la ventana donde está un layout."""
    if function not in _WATCHERS:
        _WATCHERS.append(function)


def unwatch(function):
    if function in _WATCHERS:
        _WATCHERS.remove(function)


def _view_changed():
    for function in list(_WATCHERS):
        try:
            function()
        except RuntimeError:            # el panel que lo pidió ya se borró
            unwatch(function)
        except Exception as exc:  # noqa: BLE001 - un aviso nunca debe impedir cambiar de pestaña
            _log("Al cambiar de pestaña: %s: %s" % (type(exc).__name__, exc))


def is_embedded(designer):
    """¿Ese diseñador vive en una pestaña de la ventana principal? Falso si está en su propia ventana."""
    m = manager()
    try:
        return m is not None and m.view_stack is not None and m.view_stack.indexOf(designer.window()) >= 0
    except RuntimeError:
        return False


def active_layout():
    """El layout de la pestaña que se está viendo; None si se ve un mapa o una tabla."""
    m = manager()
    return m._current_layout() if m is not None else None


def covers_layers():
    """¿La pestaña a la vista es un layout o una escena? Ahí no está el panel Capas."""
    m = manager()
    return m is not None and m.view_stack is not None and m.view_stack.currentWidget() is not m._map_page


def has_tabs():
    """¿Hay entre qué escoger? (varios mapas o algún layout en pestaña)"""
    m = manager()
    return m is not None and (len(m.maps) > 1 or any(is_embedded(d) for d in m._designers()))


def any_layer(layer_id):
    """La capa por su id aunque sea de otro mapa."""
    from qgis.core import QgsProject
    m = manager()
    return m._layer(layer_id) if m is not None else QgsProject.instance().mapLayer(layer_id)


def context_line(limit=6):
    """«Mapas del proyecto: …» para que el modelo y las reglas sepan qué hay en las otras pestañas. Nada si sólo hay uno."""
    found = items()
    if len(found) < 2:
        return ""
    lines = ["Mapas del proyecto (pestañas; las capas listadas son sólo las del mapa activo):"]
    for x in found:
        names = [l.name() for l in layers_of(x["id"])]
        text = ", ".join(names[:limit]) + (" (+%d)" % (len(names) - limit) if len(names) > limit else "")
        lines.append("- mapa '%s'%s%s" % (x["name"], " (activo)" if x["active"] else "",
                                          "" if x["active"] else ": " + (text or "sin capas")))
    return "\n".join(lines)


def focus(map_id):
    """Pasa a ese mapa si no es el activo. True si quedó activo (o si no hay nada que cambiar)."""
    m = manager()
    if m is None or not map_id or map_id == m.active_id or m._get(map_id) is None:
        return True
    shown = m.active_view_key or ""
    if not m.activate(map_id):
        return False
    if not shown.startswith(("layout:", "table:", "scene:")):      # con un layout a la vista, no se lo quita de enfrente
        m.active_view_key = "map:" + map_id
        m._refresh_tabs()
    return True


def focus_layout(layout):
    """Antes de cambiar un layout: el mapa donde se hizo, para que sus capas estén en el proyecto."""
    m = manager()
    if m is None or len(m.maps) < 2:
        return True
    from ..multimap import layout_links
    return focus(layout_links.home(layout))
