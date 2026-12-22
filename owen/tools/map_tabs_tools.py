"""Los mapas del proyecto desde el chat: ver qué hay, cambiar de mapa, verlos lado a lado, crear, renombrar, copiar o quitar
mapas, pasar capas de uno a otro y armar un layout con varios. El trabajo lo hacen `core/maps.py` y `multimap/`."""

from ..core import maps
from ..core.i18n import tr
from .registry import RISK_EDIT, RISK_VIEW, Param, ToolError

LINKS = {"no": "none", "ninguno": "none", "centro": "center", "escala": "scale", "si": "scale"}


def _manager():
    m = maps.manager()
    if m is not None:
        return m
    if maps.standalone_active():
        raise ToolError("Los mapas los maneja el complemento Multimap Layout suelto. Desactívalo en Complementos y reinicia "
                        "QGIS para usar los de Owen.")
    raise ToolError("Los mapas con pestañas están apagados. Enciéndelos en Configuración › General › Varios mapas con pestañas.")


def _find(ref):
    found = maps.find(ref)
    if found is None:
        raise ToolError("No encontré el mapa '%s'. Mapas: %s" % (ref, ", ".join(x["name"] for x in maps.items())))
    return found


def _as_list(value):
    return [v for v in (value if isinstance(value, (list, tuple)) else [value]) if str(v or "").strip()]


def register(qtools):
    reg = qtools.registry

    def push(desc, restore, home):
        """Un deshacer que antes vuelve al mapa `home` (no al que quedó activo)."""
        def back():
            maps.focus(home)
            restore()
        qtools._undo.append((desc, back))
        del qtools._undo[:-30]

    def drop(map_id, had):
        """Quita el mapa que se creó. Si desde entonces recibió otras capas, pregunta antes: eso no se puede deshacer."""
        m = _manager()
        if m._get(map_id) is None:
            return
        extra = [l for l in maps.layers_of(map_id) if l.id() not in had]
        if not m.delete_map(map_id, ask=bool(extra)):
            raise ToolError("El mapa se queda: tiene capas que agregaste después.")

    @reg.tool("list_maps", "Lista los mapas del proyecto (las pestañas): sus nombres, cuál está activo y qué capas tiene cada uno.")
    def list_maps():
        _manager()
        found = maps.items()
        rows = []
        for x in found:
            names = [l.name() for l in maps.layers_of(x["id"])]
            rows.append({"name": x["name"], "active": x["active"], "layers": names})
        text = "\n".join("- %s%s: %s" % (r["name"], tr(" (activo)") if r["active"] else "",
                                         ", ".join(r["layers"][:8]) + (" (+%d)" % (len(r["layers"]) - 8) if len(r["layers"]) > 8
                                                                       else "") or tr("sin capas")) for r in rows)
        return {"maps": rows, "message": text or "El proyecto todavía no tiene mapas."}

    @reg.tool("show_maps",
              "Cambia al mapa (pestaña) indicado; con dos o más, los pone lado a lado; con la lista vacía cierra las vistas de al lado.",
              [Param("maps", "array", "nombres de los mapas; el primero queda activo"),
               Param("link", "string", "enlazar las vistas: no, centro o escala", required=False)], risk=RISK_VIEW)
    def show_maps(maps, link=None):  # noqa: A002 - nombre público del parámetro
        m = _manager()
        wanted = []
        for ref in _as_list(maps):
            found = _find(ref)
            if found["id"] not in [w["id"] for w in wanted]:
                wanted.append(found)
        mode = LINKS.get(str(link or "").strip().lower().replace("í", "i"), link if link in ("none", "center", "scale") else None)
        if not wanted and mode is None:
            closed = m._side_ids()
            for mid in closed:
                m._close_floating_map(mid)
            return {"message": "Cerré las vistas de al lado." if closed else "No hay vistas de al lado abiertas."}
        if wanted:
            if not m.open_map(wanted[0]["id"]):
                raise ToolError("No cambié de mapa: hay capas en edición. Guarda o descarta los cambios.")
            for other in wanted[1:]:
                m.open_side_map(other["id"])
        if mode:
            m.set_link_mode(mode)
        if len(wanted) == 1 and not mode:
            return {"message": "Ya estás en el mapa '%s'." % wanted[0]["name"]}
        if len(wanted) > 1:
            return {"message": "Puse lado a lado: %s." % ", ".join(w["name"] for w in wanted)}
        return {"message": "Las vistas quedaron sin enlazar." if mode == "none" else "Las vistas quedaron enlazadas."}

    @reg.tool("manage_map", "Crea, renombra, duplica o elimina un mapa (pestaña) del proyecto.",
              [Param("action", "string", "nuevo, renombrar, duplicar o eliminar"),
               Param("map", "string", "mapa (por defecto el activo)", required=False),
               Param("new_name", "string", "nombre nuevo", required=False)], risk=RISK_EDIT)
    def manage_map(action, map=None, new_name=None):  # noqa: A002
        from ..core.text import normalize
        m = _manager()
        kind = normalize(action)
        before = m.active_id
        new_name = str(new_name or "").strip()
        if kind.startswith(("nuev", "new", "crea", "add", "agreg")):
            made = m.add_map(new_name or (map if map and maps.find(map, exact=True) is None else None))
            if not made:
                raise ToolError("No creé el mapa: hay capas en edición. Guarda o descarta los cambios.")
            name = m._get(made)["name"]
            push("mapa '%s'" % name, lambda: drop(made, set()), before)
            return {"message": "Creé el mapa '%s' y ya estás en él. Las capas que agregues ahora son de este mapa." % name}
        target = _find(map or "activo")
        if kind.startswith(("renom", "rename", "nombr")):
            if not new_name:
                raise ToolError("¿Cómo quieres que se llame el mapa '%s'?" % target["name"])
            if new_name in [x["name"] for x in maps.items() if x["id"] != target["id"]]:
                raise ToolError("Ya hay un mapa que se llama '%s'." % new_name)
            old = target["name"]
            m.rename_map(target["id"], new_name)
            push("nombre del mapa '%s'" % old, lambda: m.rename_map(target["id"], old), before)
            return {"message": "El mapa '%s' ahora se llama '%s'." % (old, new_name)}
        if kind.startswith(("dup", "cop")):
            if not maps.focus(target["id"]):
                raise ToolError("No dupliqué el mapa: hay capas en edición. Guarda o descarta los cambios.")
            made = m.duplicate_map(new_name)
            name = m._get(made)["name"]
            had = {l.id() for l in maps.layers_of(made)}
            push("copia '%s'" % name, lambda: drop(made, had), before)
            return {"message": "Dupliqué '%s' como '%s'. Lo que cambies en la copia no toca al original." % (target["name"], name)}
        if kind.startswith(("elim", "borr", "quit", "del", "remov")):
            if len(m.maps) < 2:
                raise ToolError("Es el único mapa del proyecto: no se puede eliminar.")
            if not m.delete_map(target["id"], ask=True):
                return {"message": "No eliminé el mapa '%s'." % target["name"]}
            return {"message": "Eliminé el mapa '%s'. Sus archivos siguen en el disco." % target["name"]}
        raise ToolError("No conozco la acción '%s'. Usa nuevo, renombrar, duplicar o eliminar." % action)

    @reg.tool("send_layers_to_map", "Pasa capas del mapa activo a otro mapa del proyecto (moverlas o copiarlas).",
              [Param("layers", "array", "capas del mapa activo"), Param("map", "string", "mapa de destino"),
               Param("copy", "boolean", "true = copiar y dejarlas también aquí; false = moverlas", required=False, default=False),
               Param("create", "boolean", "true = crear el mapa de destino si no existe", required=False, default=False)],
              risk=RISK_EDIT)
    def send_layers_to_map(layers, map, copy=False, create=False):  # noqa: A002
        m = _manager()
        chosen = []
        for ref in _as_list(layers):
            layer = qtools.resolve_layer(ref)
            if layer not in chosen:
                chosen.append(layer)
        if not chosen:
            raise ToolError("¿Qué capas quieres pasar?")
        m._ensure_init()
        found, made = maps.find(map, exact=create), None
        home = m.active_id
        if found is None:
            if not create:
                raise ToolError("No encontré el mapa '%s'. Mapas: %s" % (map, ", ".join(x["name"] for x in maps.items())))
            made = m.create_empty(str(map).strip())
            found = {"id": made, "name": m._get(made)["name"]}
        if found["id"] == home:
            raise ToolError("Esas capas ya están en el mapa '%s'." % found["name"])
        was = {i for i in m._struct_layer_ids(m.stored.get(found["id"], []))}
        tree = m._capture(m._active_nodes())
        names = ", ".join(l.name() for l in chosen)
        if not m.send_layers(chosen, found["id"], move=not copy):
            if made:
                m.delete_map(made, ask=False)
            raise ToolError("No pasé las capas: revisa si alguna está en edición.")
        arrived = [i for i in m._struct_layer_ids(m.stored.get(found["id"], [])) if i not in was]

        def restore():
            m.take_back(found["id"], arrived, None if copy else tree)
            if made and m._get(made) is not None and not m.stored.get(made):
                m.delete_map(made, ask=False)

        push("capas en el mapa '%s'" % found["name"], restore, home)
        return {"message": ("Copié %s al mapa '%s'." if copy else "Moví %s al mapa '%s'.") % (names, found["name"])}

    @reg.tool("create_maps_layout",
              "Crea un layout con varios mapas del proyecto en la misma hoja, cada uno con su nombre, su escala y su leyenda.",
              [Param("maps", "array", "mapas a incluir (por defecto todos)", required=False),
               Param("title", "string", "título", required=False),
               Param("legend", "boolean", "con leyendas", required=False, default=True)], risk=RISK_EDIT)
    def create_maps_layout(maps=None, title=None, legend=True):  # noqa: A002
        from ..core import maps as project_maps
        from ..multimap.maps_layout import build
        from .layout_tools import _LAST_CREATED
        m = _manager()
        found = [_find(r) for r in _as_list(maps)] if maps else project_maps.items()
        if len(found) < 2:
            raise ToolError("Hacen falta al menos dos mapas. Para uno solo usa design_map.")
        if len(found) > 9:
            raise ToolError("Caben hasta 9 mapas en una hoja. Dime cuáles quieres.")
        title = str(title or "").strip() or " · ".join(x["name"] for x in found[:4])
        layout = build(m, [m._get(x["id"]) for x in found], title, legends=legend)
        _LAST_CREATED[0] = layout.name()
        manager, name = qtools.project.layoutManager(), layout.name()

        def remove():
            item = manager.layoutByName(name)
            if item is not None:
                manager.removeLayout(item)

        qtools._push_undo("layout '%s'" % name, remove)
        try:
            qtools.iface.openLayoutDesigner(layout)
        except Exception:  # noqa: BLE001 - sin ventana (pruebas)
            pass
        return {"layout": name, "message": "Layout '%s' con %d mapas: %s." % (name, len(found), ", ".join(x["name"] for x in found))}
