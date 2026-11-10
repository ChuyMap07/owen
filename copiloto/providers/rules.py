"""Motor de reglas: entiende las órdenes GIS más comunes SIN modelo (0 MB, instantáneo).

Habla el mismo protocolo JSON que el modelo, así que el resto del sistema no distingue
quién respondió. El proveedor híbrido lo usa primero y sólo recurre al modelo cuando
la petición no encaja en ninguna regla.
"""

import json
import re

from ..core.text import normalize, parse_color
from .base import ModelProvider

_ART = r"(?:a\s+|al\s+|el\s+|la\s+|los\s+|las\s+)?"
_END = r"\s*[.!?]*$"

# (intención, expresión regular). El orden importa: lo más específico primero.
_PATTERNS = [
    ("undo", re.compile(r"\b(deshaz|deshacer|revierte|revertir|regresa|vuelve atras)\b")),
    ("buffer", re.compile(r"\b(?:buffer|area de influencia|zona de influencia|radio)\s+(?:de\s+)?"
                          r"(?P<dist>\d+(?:[.,]\d+)?)\s*(?P<unit>km|kilometros?|m|metros?)\s+"
                          r"(?:a|alrededor de|para|de|en|sobre)\s+" + _ART + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("clear_filter", re.compile(r"\b(?:quita|elimina|borra|limpia)\s+(?:el\s+)?filtro\s+(?:de\s+)?" + _ART
                                + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("layer_color", re.compile(r"\b(?:pinta|colorea|cambia el color de)\s+(?:toda\s+)?la capa\s+(?P<layer>.+?)\s+"
                               r"(?:de|en|a)\s+(?:color\s+)?(?P<color>#?[\w ]+?)" + _END)),
    ("paint", re.compile(r"\b(?:pinta|pintar|colorea|colorear|resalta|resaltar|marca|marcar)\s+" + _ART +
                         r"(?P<what>.+?)\s+(?:de|en)\s+(?:color\s+)?(?P<color>#?[\w ]+?)" + _END)),
    ("hide", re.compile(r"\b(?:oculta|ocultar|esconde|apaga|desactiva)\s+" + _ART + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("show_layer", re.compile(r"\b(?:muestra|mostrar|enciende|prende|activa)\s+la capa\s+(?P<layer>.+?)" + _END)),
    ("filter", re.compile(r"\b(?:filtra|filtrar|deja solo|muestra solo|muestrame solo)\s+" + _ART
                          + r"(?P<what>.+?)" + _END)),
    ("count", re.compile(r"\bcuant[oa]s\s+(?:entidades|elementos|registros|objetos|features)?\s*"
                         r"(?:hay en|tiene)\s+" + _ART + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("fields", re.compile(r"\b(?:que\s+)?(?:campos|atributos|columnas)\s+(?:tiene|hay en|de)\s+" + _ART
                          + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("list_layers", re.compile(r"\b(?:que|cuales|lista|listar|muestra|muestrame|dime)\b.*\bcapas\b|^capas" + _END)),
    ("select", re.compile(r"\bselecciona(?:r)?\s+" + _ART + r"(?P<what>.+?)" + _END)),
    ("zoom", re.compile(r"\b(?:acercate|acerca|zoom|ve|ir|vamos|llevame|muestrame|centra|ubica|encuentra|busca)\b"
                        r"(?:\s+(?:a|en|al|el mapa en))?\s+" + _ART + r"(?P<what>.+?)" + _END)),
]


def parse_intent(text):
    """Devuelve (intención, grupos) o (None, None) si ninguna regla aplica."""
    n = normalize(text)
    for intent, rx in _PATTERNS:
        m = rx.search(n)
        if not m:
            continue
        groups = {k: (v or "").strip() for k, v in m.groupdict().items()}
        if intent in ("paint", "layer_color") and not parse_color(groups.get("color")):
            continue
        return intent, groups
    return None, None


def _dump(action, message, steps=None):
    data = {"action": action, "message": message}
    if steps is not None:
        data["steps"] = steps
    return json.dumps(data, ensure_ascii=False)


def _is_plain_user(msg):
    return msg["role"] == "user" and not msg["content"].startswith(
        ("RESULTADOS DE HERRAMIENTAS", "ERROR DE FORMATO", "El usuario CANCELÓ"))


def turn_request(messages):
    """Último mensaje escrito por el usuario (no resultados de herramientas)."""
    return next((m["content"] for m in reversed(messages) if _is_plain_user(m)), "")


class RulesProvider(ModelProvider):
    name = "rules"
    label = "Sólo reglas (sin modelo, 0 MB)"

    def status(self):
        return True, "Modo reglas: órdenes comunes, sin modelo."

    def handles(self, messages):
        return parse_intent(turn_request(messages))[0] is not None

    def chat(self, messages, schema=None):
        history = [m for m in messages if m["role"] != "system"]
        last = history[-1]["content"] if history else ""
        if last.startswith("RESULTADOS DE HERRAMIENTAS"):
            return self._after_results(turn_request(history), last)
        if last.startswith(("ERROR DE FORMATO", "El usuario CANCELÓ")):
            return _dump("answer", "De acuerdo.")
        return self._first_step(last)

    # ---------------------------------------------------------------- paso 1
    def _first_step(self, text):
        intent, g = parse_intent(text)
        if intent is None:
            return _dump("answer", "No entendí la petición con las reglas básicas. Prueba órdenes como "
                                   "«pinta México de verde», «acércate a Jalisco», «oculta la capa ríos», "
                                   "«buffer de 500 m a escuelas» o «qué capas hay». Para peticiones libres, "
                                   "instala un modelo local en «Modelo…».")
        if intent == "undo":
            return _dump("tools", "Deshago el último cambio.", [{"tool": "undo_last_change", "args": {}}])
        if intent == "list_layers":
            return _dump("tools", "Consulto las capas.", [{"tool": "list_layers", "args": {}}])
        if intent in ("count", "fields", "buffer"):
            return _dump("tools", "Reviso la capa '%s'." % g["layer"],
                         [{"tool": "inspect_layer", "args": {"layer": g["layer"]}}])
        if intent == "hide":
            return _dump("tools", "Oculto la capa.", [{"tool": "set_layer_visibility",
                                                      "args": {"layer": g["layer"], "visible": False}}])
        if intent == "show_layer":
            return _dump("tools", "Muestro la capa.", [{"tool": "set_layer_visibility",
                                                       "args": {"layer": g["layer"], "visible": True}}])
        if intent == "clear_filter":
            return _dump("tools", "Quito el filtro.", [{"tool": "clear_layer_filter", "args": {"layer": g["layer"]}}])
        if intent == "layer_color":
            return _dump("tools", "Cambio el color de la capa '%s'." % g["layer"],
                         [{"tool": "set_layer_color", "args": {"layer": g["layer"], "color": g["color"]}}])
        # paint / filter / select / zoom: primero localizar la entidad
        return _dump("tools", "Busco «%s» en las capas." % g["what"],
                     [{"tool": "find_features", "args": {"text": g["what"]}}])

    # ------------------------------------------------------------ siguientes
    def _after_results(self, request, last):
        try:
            results = json.loads(last.split("\n", 1)[1])
        except (IndexError, ValueError):
            results = []
        if not results:
            return _dump("answer", "No hubo resultados.")
        res = results[-1]
        if not res.get("ok"):
            return _dump("answer", "No se pudo completar: %s" % res.get("error"))
        intent, g = parse_intent(request)
        tool, data = res.get("tool"), res.get("result") or {}

        if tool == "list_layers":
            layers = data.get("layers", [])
            if not layers:
                return _dump("answer", "El proyecto no tiene capas.")
            lines = ["- %s (%s%s)" % (l["name"], l.get("type", ""),
                                      ", %s entidades" % l["features"] if "features" in l else "") for l in layers]
            return _dump("answer", "Capas del proyecto:\n" + "\n".join(lines))
        if tool == "inspect_layer":
            if intent == "count":
                return _dump("answer", "La capa '%s' tiene %s entidades." % (data["name"], data.get("features", "?")))
            if intent == "fields":
                fields = ", ".join("%s (%s)" % (f["name"], f["type"]) for f in data.get("fields", []))
                return _dump("answer", "Campos de '%s': %s." % (data["name"], fields or "ninguno"))
            if intent == "buffer":
                return self._buffer_plan(g, data)
        if tool == "find_features":
            return self._after_find(intent, g, data)
        msgs = [r["result"].get("message") for r in results
                if r.get("ok") and isinstance(r.get("result"), dict) and r["result"].get("message")]
        return _dump("answer", " ".join(msgs) or "Hecho.")

    def _buffer_plan(self, g, layer_info):
        dist = float(g["dist"].replace(",", "."))
        if g["unit"].startswith("k"):
            dist *= 1000
        if layer_info.get("crs_units_geographic"):
            return _dump("ask", "La capa '%s' está en %s (grados), así que %g m no se pueden aplicar directamente. "
                                "¿La reproyecto primero a un SRC en metros (p. ej. «reproyecta %s a EPSG:6372»)?"
                         % (layer_info["name"], layer_info.get("crs"), dist, layer_info["name"]))
        return _dump("tools", "Crearé un buffer de %g m alrededor de '%s' como capa nueva." % (dist, layer_info["name"]),
                     [{"tool": "run_processing", "args": {
                         "algorithm": "native:buffer",
                         "parameters": {"INPUT": layer_info["id"], "DISTANCE": dist, "SEGMENTS": 8, "DISSOLVE": False},
                         "output_name": "Buffer %g m %s" % (dist, layer_info["name"])}}])

    def _after_find(self, intent, g, data):
        matches = data.get("matches", [])
        if not matches:
            return _dump("answer", "No encontré «%s» en las capas vectoriales del proyecto." % g.get("what", ""))
        best = matches[0]
        # Rival = coincidencia casi igual de buena en otra capa o con otro valor.
        rivals = [m for m in matches[1:] if m["score"] >= best["score"] - 0.05
                  and (m["layer_id"] != best["layer_id"] or m["value"] != best["value"])]
        if rivals:
            opts = "; ".join("«%s» en %s.%s" % (m["value"], m["layer"], m["field"]) for m in [best] + rivals[:4])
            return _dump("ask", "Encontré varias coincidencias: %s. ¿Cuál quieres?" % opts)
        target = {"layer": best["layer_id"], "field": best["field"], "values": [best["value"]]}
        where = "«%s» (%s.%s)" % (best["value"], best["layer"], best["field"])
        if intent == "paint":
            return _dump("tools", "Pintaré %s de %s." % (where, g["color"]),
                         [{"tool": "color_features", "args": dict(target, color=g["color"])},
                          {"tool": "zoom_to_features", "args": dict(target)}])
        if intent == "filter":
            return _dump("tools", "Filtraré la capa para mostrar sólo %s." % where,
                         [{"tool": "set_layer_filter", "args": dict(target)}])
        if intent == "select":
            return _dump("tools", "Selecciono %s." % where, [{"tool": "select_features", "args": dict(target)},
                                                           {"tool": "zoom_to_features", "args": dict(target)}])
        return _dump("tools", "Me acerco a %s." % where, [{"tool": "zoom_to_features", "args": dict(target)}])
