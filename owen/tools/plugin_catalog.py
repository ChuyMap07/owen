"""Catálogo local de complementos Python. No importa módulos de complementos ni ejecuta sus métodos privados."""
from ..core.text import normalize
from .registry import Param, RISK_EDIT, RISK_READ, ToolError


def _metadata(utils, key, field):
    try:
        value = str(utils.pluginMetadata(key, field) or "")
        return "" if "__error__" in value else " ".join(value.split())[:320]
    except Exception:  # Un metadata.txt dañado no debe ocultar los otros complementos.
        return ""


def _providers(entries, plugins):
    from qgis.core import QgsApplication
    from .processing_tools import _blocked
    active = {k for k, item in entries.items() if item["active"]}
    # Algunos proveedores tienen un ID distinto del nombre del paquete.
    owners = {}
    for key in active:
        for obj in getattr(plugins.get(key), "__dict__", {}).values():
            owners.setdefault(id(obj), set()).add(key)
    try:
        from qgis.core import Qgis
        hidden = Qgis.ProcessingAlgorithmFlag.HideFromToolbox
    except AttributeError:
        from qgis.core import QgsProcessingAlgorithm
        hidden = QgsProcessingAlgorithm.FlagHideFromToolbox
    for provider in QgsApplication.processingRegistry().providers():
        try:
            package = type(provider).__module__.split(".")[0]
            keys = owners.get(id(provider), set()).copy()
            if package in active:
                keys.add(package)
            if len(keys) != 1 or not provider.isActive():
                continue
            key = next(iter(keys))
            for alg in provider.algorithms():
                if _blocked(alg.id()):
                    continue
                if not (alg.flags() & hidden):
                    entries[key]["tools"].append({"kind": "processing", "id": alg.id(),
                                                  "name": alg.displayName(), "enabled": True})
        except (AttributeError, RuntimeError, TypeError):
            continue


def catalog():
    from qgis import utils
    from . import app_tools
    active = set(utils.active_plugins)
    entries = {}
    for key in sorted(active.union(utils.available_plugins)):
        entries[key] = {"key": key, "name": _metadata(utils, key, "name") or key,
                        "version": _metadata(utils, key, "version"), "active": key in active,
                        "about": _metadata(utils, key, "description"), "tools": []}
    _providers(entries, utils.plugins)
    for action in app_tools.collect_actions():
        key = action.get("clave")
        if key in active:
            entries[key]["tools"].append({"kind": "menu", "id": action["ruta"],
                                          "name": action["texto"], "enabled": action["activa"]})
    return sorted(entries.values(), key=lambda x: (not x["active"], normalize(x["name"]), x["key"]))


def _match(value, *parts):
    hay = normalize(" ".join(parts))
    return all(w in hay for w in normalize(value).split())


def filter_catalog(entries, plugin="", query=""):
    if plugin:
        matches = [p for p in entries if normalize(plugin) == normalize(p["key"])]
        entries = matches or [p for p in entries if normalize(plugin) == normalize(p["name"])]
    out = []
    for p in entries:
        tools = [t for t in p["tools"] if _match(query, t["id"], t["name"])]
        if tools or _match(query, p["name"], p["key"], p["about"]):
            out.append(dict(p, tools=tools or p["tools"]))
    return out


def resolve(entries, plugin, option):
    entries = filter_catalog(entries, plugin)
    if len(entries) != 1:
        raise ToolError("Indica la clave exacta de un complemento instalado.")
    p = entries[0]
    if not p["active"]:
        raise ToolError("Complemento inactivo. Actívalo en el administrador de complementos de QGIS.")
    matched = [t for t in p["tools"] if normalize(option) == normalize(t["id"])]
    matched = matched or [t for t in p["tools"] if normalize(option) == normalize(t["name"])]
    if len(matched) != 1:
        raise ToolError("Usa el identificador o la ruta de una sola herramienta de ese complemento.")
    if not matched[0]["enabled"]:
        raise ToolError("Esta opción está desactivada. Revisa la capa activa y la selección.")
    return p, matched[0]


def register(qtools):
    reg = qtools.registry

    @reg.tool("list_plugins", "Explora complementos instalados de QGIS y sus acciones y algoritmos disponibles. "
              "Filtra por tema o por complemento antes de proponer una acción.",
              [Param("plugin", "string", "nombre o clave exactos", required=False, default=""),
               Param("query", "string", "palabras para filtrar", required=False, default=""),
               Param("active", "boolean", "sólo activos o sólo inactivos", required=False)], risk=RISK_READ)
    def list_plugins(plugin="", query="", active=None):
        entries = filter_catalog(catalog(), plugin, query)
        if active is not None:
            entries = [p for p in entries if p["active"] == active]
        if not entries:
            return {"message": "Sin coincidencias. Abre Explorar complementos y revisa el nombre o el tema.",
                    "plugins": []}
        lines, items = [], []
        count = 24 if len(entries) == 1 else 3
        for p in entries[:25]:
            tools = p["tools"][:count]
            status = "%d opciones" % len(p["tools"]) if p["active"] else "inactivo"
            lines.append("%s [%s] · %s" % (p["name"], p["key"], status))
            if len(entries) == 1 and p["about"]:
                lines.append(p["about"])
            if not p["active"]:
                if len(entries) == 1:
                    lines.append("Para usarlo, actívalo en el administrador de complementos de QGIS.")
            elif not tools:
                lines.append("Sin opciones de menú o Processing identificadas.")
            elif query or plugin:
                lines.extend("• %s · %s%s" % (t["name"], t["id"], "" if t["enabled"] else " (desactivada)")
                             for t in tools)
            items.append(dict(p, tools=tools, total=len(p["tools"])))
        if len(entries) > 25 or any(item["total"] > count for item in items):
            lines.append("Lista parcial. Filtra por tema o abre Explorar complementos.")
        return {"message": "\n".join(lines), "plugins": items, "total": len(entries)}

    @reg.tool("open_plugin_tool", "Abre el formulario de Processing o activa una acción de un complemento. "
              "Una acción de menú puede tener efectos inmediatos. Usa list_plugins para obtener la opción exacta.",
              [Param("plugin", "string", "clave del complemento"),
               Param("option", "string", "ID de Processing o ruta de menú exacta")], risk=RISK_EDIT)
    def open_plugin_tool(plugin, option):
        entries = catalog()
        try:
            p, t = resolve(entries, plugin, option)
        except ToolError as exc:
            candidates = filter_catalog(entries, plugin)
            if len(candidates) == 1 and candidates[0]["active"]:
                options = candidates[0]["tools"]
                suggestions = [t["id"] for t in options if _match(option, t["id"], t["name"])]
                labels = suggestions or [t["id"] for t in options]
                if labels:
                    raise ToolError("%s Opciones de %s · %s" % (exc, plugin, " · ".join(labels[:8]))) from exc
            raise
        if t["kind"] == "menu":
            return reg.execute("run_app_action", {"plugin": p["key"], "action": t["id"]})
        try:
            import processing
            result = processing.execAlgorithmDialog(t["id"], {})
        except (ImportError, AttributeError, RuntimeError, TypeError) as exc:
            raise ToolError("No se pudo abrir el formulario. Revisa que Processing esté activo.") from exc
        return {"message": ("Formulario cerrado con resultados." if result else "Formulario cerrado sin resultados."),
                "algorithm": t["id"]}
