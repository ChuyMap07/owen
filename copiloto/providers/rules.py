"""Motor de reglas: entiende las órdenes GIS más comunes SIN modelo (0 MB, instantáneo).

Habla el mismo protocolo JSON que el modelo, así que el resto del sistema no distingue
quién respondió. El proveedor híbrido lo usa primero y sólo recurre al modelo cuando
la petición no encaja en ninguna regla (o es compuesta/compleja).
"""

import json
import re

from ..core.paper import ALIASES, PAPER_SIZES, parse_orientation, parse_paper
from ..core.text import COLORS, normalize, parse_color
from .base import ModelProvider

_ART = r"(?:a\s+|al\s+|el\s+|la\s+|los\s+|las\s+)?"
_END = r"\s*[.!?]*$"
_COLOR = r"(?P<color>#[0-9a-f]{3,8}|%s)" % "|".join(
    re.escape(c) for c in sorted(COLORS, key=len, reverse=True))
_VERBS = (r"selecciona|pinta|colorea|filtra|crea|creame|haz|hazme|extrae|acercate|zoom|muestra|oculta|"
          r"busca|genera|exporta|saca|calcula|cambia|pon|ponle|agrega|anade")

# (intención, expresión regular). El orden importa: lo más específico primero.
_PATTERNS = [
    ("undo", re.compile(r"^(?:por favor\s+)?(deshaz|deshacer|revierte|revertir|regresa|vuelve atras)\b")),
    ("buffer", re.compile(r"\b(?:buffer|area de influencia|zona de influencia|radio)\s+(?:de\s+)?"
                          r"(?P<dist>\d+(?:[.,]\d+)?)\s*(?P<unit>km|kilometros?|m|metros?)\s+"
                          r"(?:a|alrededor de|para|de|en|sobre)\s+" + _ART + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("clear_filter", re.compile(r"\b(?:quita|elimina|borra|limpia)\s+(?:el\s+)?filtro\s+(?:de\s+)?" + _ART
                                + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("layer_color", re.compile(r"\b(?:pinta|colorea|cambia el color de)\s+(?:toda\s+)?la capa\s+(?P<layer>.+?)"
                               r"(?:\s+(?:de|en|a))?\s+(?:color\s+)?" + _COLOR + _END)),
    ("extract", re.compile(r"\bselecciona(?:r)?\s+" + _ART + r"(?P<what>.+?)\s+y\s+(?:luego\s+|despues\s+)?"
                           r"(?:crea|creame|haz|hazme|genera|generame|exporta|extrae|saca|sacame)\b.*\bcapa\b")),
    ("extract", re.compile(r"\b(?:crea|creame|haz|hazme|genera|generame|exporta|extrae|saca|sacame)\s+"
                           r"(?:una\s+)?(?:nueva\s+)?capa\s+(?:nueva\s+)?(?:solo\s+|solamente\s+|unicamente\s+)?"
                           r"(?:con|de|para)\s+" + _ART + r"(?P<what>.+?)" + _END)),
    ("extract", re.compile(r"\b(?:extrae|separa|saca)\s+" + _ART + r"(?P<what>.+?)\s+(?:a|en|como)\s+"
                           r"(?:una\s+)?(?:nueva\s+)?capa" + _END)),
    ("paint", re.compile(r"\b(?:pinta|pintar|colorea|colorear|resalta|resaltar|marca|marcar)(?:me)?\s+" + _ART +
                         r"(?P<what>.+?)(?:\s+(?:de|en|con))?\s+(?:(?:el\s+)?color\s+)?" + _COLOR + _END)),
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

_WHAT_INTENTS = ("paint", "filter", "select", "zoom", "extract")
_LAYER_PREFIX = re.compile(r"^(?:de|en|para|desde)\s+(?:mi|la|mis|las|esta)?\s*capa\s+(?:de\s+)?(?P<layer>.+?)"
                           r"\s*(?:,\s*|\s+(?=(?:%s)\b))" % _VERBS)
_LAYER_SUFFIX = re.compile(r"^(?P<what>.+?)\s+(?:en|de|del|desde)\s+(?:mi|la|esta)\s+capa\s+(?:de\s+)?(?P<layer>.+)$")
_TAIL = re.compile(r"[,;]?\s*(?:y\s+)?(?:manten|mantener|conserva|conservar|deja|dejando)\b.*$")
_COMPLEX = re.compile(r",|;|\b(?:y|luego|despues|ademas|tambien|pero)\s+(?:%s)\b|\b(?:donde|cuyo|cuya|mayor|menor|"
                      r"mas de|menos de|entre|que tengan|que tenga)\b" % _VERBS)

_LAYOUT_WORDS = re.compile(r"\b(?:layout|layouts|diseno|composicion|composiciones|hoja|pagina|lamina|plancha|"
                           r"guias?|lineas? guias?)\b")
_PAPER = re.compile(r"\b(?P<paper>%s)\b" % "|".join(
    re.escape(k) for k in sorted(set(ALIASES) | set(PAPER_SIZES), key=len, reverse=True)))
_GUIDES = re.compile(r"\bguias?\b(?P<seg>.*?)(?:mm|milimetros?)\b")
_EDGE_WORDS = {"top": ("arriba", "superior"), "bottom": ("abajo", "inferior"),
               "left": ("izquierd",), "right": ("derech",)}


def _layout_intent(n):
    if not _LAYOUT_WORDS.search(n):
        return None
    groups = {}
    paper = _PAPER.search(n)
    if paper and parse_paper(paper.group("paper")):
        groups["size"] = paper.group("paper")
    orient = parse_orientation(n)
    if orient:
        groups["orientation"] = orient
    g = _GUIDES.search(n)
    if g:
        nums = [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", g.group("seg"))]
        if nums:
            groups["offsets"] = nums
            if not re.search(r"\b(?:todas?|todos|cada)\b", n):
                edges = [e for e, words in _EDGE_WORDS.items() if any(w in n for w in words)]
                if edges:
                    groups["edges"] = edges
    if re.search(r"\b(?:crea|creame|nuevo|nueva|haz|hazme|genera)\b.*\b(?:layout|diseno|composicion)\b", n):
        groups["create"] = True
    elif re.search(r"\b(?:abre|abreme|abrir|muestrame|ensename)\b.*\b(?:layout|diseno|composicion)\b", n):
        groups["open"] = True
    if not ({"size", "offsets", "create", "open"} & set(groups)):
        return None
    return groups


def parse_intent(text):
    """Devuelve (intención, grupos) o (None, None) si ninguna regla aplica."""
    n = normalize(text)
    layout = _layout_intent(n)
    if layout is not None:
        return "layout", layout
    layer_hint = None
    m = _LAYER_PREFIX.search(n)
    if m:
        layer_hint = m.group("layer").strip()
        n = n[m.end():].strip()
    n = _TAIL.sub("", n).strip()
    for intent, rx in _PATTERNS:
        m = rx.search(n)
        if not m:
            continue
        groups = {k: (v or "").strip() for k, v in m.groupdict().items()}
        if "color" in groups and not parse_color(groups["color"]):
            continue
        if intent in _WHAT_INTENTS:
            what = groups["what"]
            sm = _LAYER_SUFFIX.search(what)
            if sm:
                what, layer_hint = sm.group("what").strip(), layer_hint or sm.group("layer").strip()
            # Peticiones compuestas o con condiciones: mejor que las resuelva el modelo.
            if not what or _COMPLEX.search(what) or len(what.split()) > 6:
                return None, None
            groups["what"] = what
            if layer_hint:
                groups["layer"] = layer_hint
        return intent, groups
    return None, None


def _dump(action, message, steps=None):
    data = {"action": action, "message": message}
    if steps is not None:
        data["steps"] = steps
    return json.dumps(data, ensure_ascii=False)


def _is_plain_user(msg):
    return msg["role"] == "user" and not msg["content"].startswith(
        ("RESULTADOS DE HERRAMIENTAS", "ERROR DE FORMATO", "El usuario CANCELÓ", "PLAN RECHAZADO"))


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
                                   "«pinta México de verde», «crea una capa con Tamaulipas», «oculta la capa ríos», "
                                   "«buffer de 500 m a escuelas», «layout tamaño carta con guías de 2 y 6 mm» "
                                   "o «qué capas hay». Para peticiones libres, instala un modelo local en «Modelo…».")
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
        if intent == "layout":
            return self._layout_steps(g)
        if intent == "layer_color":
            return _dump("tools", "Cambio el color de la capa '%s'." % g["layer"],
                         [{"tool": "set_layer_color", "args": {"layer": g["layer"], "color": g["color"]}}])
        # paint / filter / select / zoom / extract: primero localizar la entidad
        args = {"text": g["what"]}
        if g.get("layer"):
            args["layer"] = g["layer"]
        where = " en la capa «%s»" % g["layer"] if g.get("layer") else " en las capas"
        return _dump("tools", "Busco «%s»%s." % (g["what"], where), [{"tool": "find_features", "args": args}])

    def _layout_steps(self, g):
        if g.get("create"):
            args = {"name": "Mapa", "size": g.get("size") or "carta"}
            if g.get("orientation"):
                args["orientation"] = g["orientation"]
            steps = [{"tool": "create_layout", "args": args}]
            msg = "Crearé un layout tamaño %s con el mapa actual." % args["size"]
        elif g.get("open") and not (g.get("size") or g.get("offsets")):
            return _dump("tools", "Abro el layout.", [{"tool": "open_layout", "args": {}}])
        else:
            steps, parts = [], []
            if g.get("size"):
                args = {"size": g["size"]}
                if g.get("orientation"):
                    args["orientation"] = g["orientation"]
                steps.append({"tool": "set_layout_page_size", "args": args})
                parts.append("hoja tamaño %s" % g["size"])
            msg = "En el layout: " + ", ".join(parts) if parts else "En el layout:"
        if g.get("offsets"):
            args = {"offsets_mm": g["offsets"]}
            if g.get("edges"):
                args["edges"] = g["edges"]
            steps.append({"tool": "add_layout_guides", "args": args})
            msg += "%s guías a %s mm de %s." % (
                " y" if steps[:-1] else "", " y ".join("%g" % o for o in g["offsets"]),
                "los bordes indicados" if g.get("edges") else "todos los bordes")
        return _dump("tools", msg, steps)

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
            return _dump("answer", "No encontré «%s»%s. Revisa cómo está escrito o dime en qué capa y campo está."
                         % (g.get("what", ""), " en la capa «%s»" % g["layer"] if g.get("layer") else ""))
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
        if intent == "extract":
            return _dump("tools", "Seleccionaré %s y crearé una capa nueva sólo con eso (las demás capas no cambian)."
                         % where,
                         [{"tool": "select_features", "args": dict(target)},
                          {"tool": "extract_to_new_layer", "args": dict(target, output_name=best["value"])}])
        if intent == "filter":
            return _dump("tools", "Filtraré la capa para mostrar sólo %s." % where,
                         [{"tool": "set_layer_filter", "args": dict(target)}])
        if intent == "select":
            return _dump("tools", "Selecciono %s." % where, [{"tool": "select_features", "args": dict(target)},
                                                           {"tool": "zoom_to_features", "args": dict(target)}])
        return _dump("tools", "Me acerco a %s." % where, [{"tool": "zoom_to_features", "args": dict(target)}])
