"""API para que OTROS complementos le den acciones a Owen (como las «custom actions» del asistente de ArcGIS Pro).

Forma 1 — registrar desde tu complemento (en initGui), esté o no cargado Owen todavía:

    try:
        from owen import api as owen_api
    except ImportError:
        owen_api = None
    if owen_api is not None:
        owen_api.register_tool(
            "geologia_vectorizar_carta",
            "Vectoriza una carta geológica del SGM en PDF: unidades, fallas y pliegues, en ITRF2008.",
            [{"name": "pdf", "type": "string", "description": "ruta del PDF"}],
            self.vectorizar_desde_owen,            # función(pdf) -> dict {"message": "..."} o texto
            plugin="Geología MX", risk="edit",
            keywords=["carta geologica", "sgm", "geologia"])

  y en unload():  owen_api.unregister_plugin("Geología MX")

Forma 2 — sin importar a Owen: define en el módulo de tu complemento (o en la clase del complemento) una función
`owen_extension(api)`; Owen la llama al arrancar con este mismo módulo como `api`.

La función recibe los argumentos ya validados y debe devolver un dict con "message" (lo que Owen le dice al
usuario) o un texto. Para avisar de un error lanza `api.ToolError("mensaje")`. Riesgos: "read" (solo consulta, se
ejecuta sin preguntar), "view" (cambia la vista) o "edit" (Owen muestra el plan y pide confirmación).
"""

from .tools.registry import Param, Tool, ToolError

__all__ = ["register_tool", "unregister_tool", "unregister_plugin", "tools", "ToolError"]

TYPES = {"string", "number", "integer", "boolean", "array", "object"}
_PENDING = {}       # nombre -> (Tool, plugin, keywords)
_REGISTRIES = []    # registros de Owen vivos (normalmente uno)


def _param(spec):
    if isinstance(spec, Param):
        return spec
    if isinstance(spec, str):
        return Param(spec, "string", spec)
    t = spec.get("type", "string")
    if t not in TYPES:
        raise ValueError("Tipo de parámetro no válido: %s (usa %s)" % (t, ", ".join(sorted(TYPES))))
    return Param(spec["name"], t, spec.get("description", spec["name"]), spec.get("required", "default" not in spec),
                 spec.get("default"), spec.get("enum"))


def register_tool(name, description, params, func, plugin="Otro complemento", risk="edit", aliases=None,
                  keywords=None):
    """Agrega una acción a Owen. `name` debe ser único (sugerencia: prefijo con el nombre de tu complemento)."""
    import re
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,60}", name or ""):
        raise ValueError("El nombre debe ser minúsculas, números y _ (p. ej. «geologia_vectorizar_carta»).")
    if risk not in ("read", "view", "edit"):
        raise ValueError("risk debe ser read, view o edit.")

    def call(**kwargs):
        out = func(**kwargs)
        if isinstance(out, dict):
            return out if "message" in out else dict(out, message="Listo (%s)." % plugin)
        return {"message": str(out) if out is not None else "Listo (%s)." % plugin}
    tool = Tool(name, "[%s] %s" % (plugin, description), [_param(p) for p in params or []], risk, call,
                aliases or {})
    _PENDING[name] = (tool, plugin, [k.lower() for k in (keywords or [])])
    for reg in _REGISTRIES:
        reg.register(tool)
    _update_router()
    return tool


def unregister_tool(name):
    _PENDING.pop(name, None)
    for reg in _REGISTRIES:
        getattr(reg, "_tools", {}).pop(name, None)
    _update_router()


def unregister_plugin(plugin):
    for name in [n for n, (_t, p, _k) in _PENDING.items() if p == plugin]:
        unregister_tool(name)


def tools():
    """[(nombre, complemento)] de las acciones agregadas por otros complementos."""
    return [(n, p) for n, (_t, p, _k) in _PENDING.items()]


def attach(registry):
    """Owen conecta su registro: recibe las acciones ya registradas y las futuras."""
    if registry not in _REGISTRIES:
        _REGISTRIES.append(registry)
    for tool, _p, _k in _PENDING.values():
        registry.register(tool)
    _discover()


def _update_router():
    """Las acciones de otros complementos van en la categoría «complementos» (y su lista de palabras clave)."""
    from .core import router
    router.CATEGORIES["complementos"] = list(_PENDING)
    words = []
    for _t, plugin, keys in _PENDING.values():
        words += keys + [plugin.lower()]
    router.KEYWORDS["complementos"] = sorted(set(w for w in words if w))


_DISCOVERED = set()


def _discover():
    """Llama `owen_extension(api)` en los complementos cargados que la definan (una vez por complemento)."""
    import sys
    try:
        from qgis.utils import plugins
    except ImportError:
        return
    me = sys.modules[__name__]
    for key, obj in list(plugins.items()):
        if key in _DISCOVERED or key == __name__.split(".")[0]:
            continue
        hook = getattr(obj, "owen_extension", None) or getattr(sys.modules.get(key), "owen_extension", None)
        if callable(hook):
            _DISCOVERED.add(key)
            try:
                hook(me)
            except Exception as exc:  # noqa: BLE001 - un complemento ajeno nunca debe tumbar a Owen
                try:
                    from qgis.core import Qgis, QgsMessageLog
                    QgsMessageLog.logMessage("La extensión de «%s» falló: %s" % (key, exc), "Owen", Qgis.Warning)
                except Exception:  # noqa: BLE001
                    pass
    try:   # los nombres de TODOS los complementos instalados también eligen las herramientas de menús
        from .tools import app_tools
        app_tools.update_keywords()
    except Exception:  # noqa: BLE001
        pass
