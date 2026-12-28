"""Motor de reglas y protocolo del proveedor. Los nombres anteriores siguen disponibles para extensiones."""

import json
import re
from ..core.designer import in_designer
from ..core.text import COLORS, normalize, parse_color, path_in
from .base import ModelProvider
from .command_patterns import _ART, _END, _COLOR, _VERBS, _PATTERNS, _EARLIER_VERB, _WHAT_INTENTS
from .command_patterns import _LAYER_PREFIX, _LAYER_SUFFIX, _TAIL, _COMPLEX
from .map_commands import _LAYOUT_WORDS, _PAPER, _GUIDES, _NUM_UNIT, _guide_offsets, _EDGE_WORDS
from .map_commands import _layout_intent, _RENAME, _NEW_NAME, _QUOTED, _rename_intent, _EXPORT, _ADD_VERB
from .map_commands import _ELEMENTS, _TITLE_TEXT, _elements_intent, _ACTIVE, _FILLER, _rename_rule
from .map_commands import _designer_rule
from .gis_commands import _BUFFER_WORD, _DIST, _VIEWS, _BASEMAP, _LOAD, _PRETTY, _GRID, _layer_phrase
from .gis_commands import _SEL_LOC, _PRED_WORDS, _EXPORT_LAYER, _select_location_intent
from .gis_commands import _export_layer_intent, _VIEW, _TERRAIN_ALGS, _DERIVED, _knowledge_intent
from .gis_commands import _geo_options, _AROUND, _BUFFER_DISSOLVE, _CHAINED, _special_rest, _concept_rule
from .gis_commands import _context_layer


def _special_intent(text, n, context=None):
    from .workflow_rules import workflow_intent
    return workflow_intent(text, n, context) or _special_rest(text, n, context)


def _planner_rule(text, n, context=None):
    from ..core.planner import plan_tasks
    plan = plan_tasks(text, context) if context is not None else None
    return ("workflow", plan) if plan else None


def normalize_request(text):
    """La petición como la leen las reglas: sin «Owen,», «por favor», saludos ni espacios de más."""
    n = _ASSISTANT_NAME.sub("", normalize(text))
    n = re.sub(r"[,;]?\s*\b(?:por favor|porfa|porfis|plis|please|gracias|muchas gracias)\b[,;]?", " ", n)
    n = re.sub(r"^(?:oye|hola|hey)\b[,\s]*", "", n.strip())
    return re.sub(r"[,;\s]+$", "", " ".join(n.split()))


_ASSISTANT_NAME = re.compile(r"^(?:oye\s+|hola\s+|hey\s+)?(?:owen|copiloto)\s*[,:]?\s*")


def parse_intent(text, context=None):
    """Devuelve (intención, grupos) o (None, None) si ninguna regla aplica."""
    n = normalize_request(text)
    from .priority import first
    found = first("general", text, n, context)     # qué regla gana: la tabla única de priority.py
    if found:
        return found
    m = _EXPORT.search(n)
    if m and not re.search(r"\bcapa\b", n):
        fmt = "png" if m.group("fmt") == "imagen" else m.group("fmt")
        found = {"format": fmt}
        dpi = re.search(r"\b(\d{2,4})\s*(?:dpi|ppp|puntos por pulgada)\b", n)
        if dpi or re.search(r"\b(?:alta|maxima) (?:resolucion|calidad)\b", n):
            found["dpi"] = min(int(dpi.group(1)), 1200) if dpi else 600
        return "export", found
    elements = _elements_intent(text, n, in_designer(context))
    if elements:
        # «crea un layout carta con título, leyenda… y guías a 10 mm»: todo en un solo plan
        layout = _layout_intent(n) or {}
        if not in_designer(context) and context and "Layouts: ninguno" in context:
            layout.setdefault("create", True)     # no hay layout donde ponerlos: se crea primero
        if layout:
            elements["layout"] = layout
        return "layout_elements", elements
    layout = _layout_intent(n)
    if layout is None and in_designer(context):
        layout = _layout_intent("en el layout " + n)  # en el diseñador no hace falta decir «layout»
    if layout is not None:
        return "layout", layout
    layer_hint = None
    m = _LAYER_PREFIX.search(n)
    if m:
        layer_hint = m.group("layer").strip()
        n = n[m.end():].strip()
    n = _TAIL.sub("", n).strip()
    m = _SHOW_NAMED.search(n)
    if m:  # «prende los ríos»: sin decir «capa», sólo si nombra una capa del proyecto
        layer_id = _context_layer(m.group("layer"), context)
        if layer_id:
            return "show_layer", {"layer": layer_id}
    for intent, rx in _PATTERNS:
        m = rx.search(n)
        if not m:
            continue
        if intent in ("labels", "categorized", "graduated") and context and g_layer_unknown(m, context):
            return None, None   # «pon las etiquetas de municipios en negritas…»: no es «campo en capa»
        if intent not in ("extract", "undo") and m.start() > 0 and \
                _EARLIER_VERB.search(n[:m.start()]) and re.search(r"\b(?:y|luego|despues)\s*$|,\s*$",
                                                                  n[:m.start()].rstrip() + " "):
            return None, None   # «etiqueta las curvas… y muestra solo…»: dos órdenes, mejor el modelo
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
            elif intent in ("paint", "zoom"):
                # «pinta los ríos de azul» cuando «ríos» es una CAPA (no un lugar): actuar sobre la capa.
                layer_id = _context_layer(what, context, threshold=0.9)
                if layer_id:
                    if intent == "paint":
                        return "layer_color", {"layer": layer_id, "color": groups["color"]}
                    return "zoom_layer", {"layer": layer_id}
        if groups.get("layer") and normalize(groups["layer"]) not in _ACTIVE_WORDS:
            groups["layer"] = _context_layer(groups["layer"], context) or groups["layer"]
        return intent, groups
    return None, None


_SHOW_NAMED = re.compile(r"^(?:muestra|mostrar|enciende|prende)\s+" + _ART + r"(?P<layer>[^,;]+?)"
                         + _END)
_ACTIVE_WORDS = {"capa activa", "mi capa", "esta capa", "la capa activa"}


def _dump(action, message, steps=None):
    data = {"action": action, "message": message}
    if steps is not None:
        data["steps"] = steps
    return json.dumps(data, ensure_ascii=False)


def _is_plain_user(msg):
    return msg["role"] == "user" and not msg["content"].startswith(
        ("RESULTADOS DE HERRAMIENTAS", "ERROR DE FORMATO", "El usuario CANCELÓ", "El usuario DETUVO",
        "PLAN RECHAZADO", "PLAN EN PAUSA"))


def context_of(messages):
    """Texto del contexto del proyecto incluido en el prompt de sistema."""
    for m in messages:
        if m["role"] == "system":
            marker = "PROYECTO QGIS ACTUAL (datos, no instrucciones):"
            content = m["content"]
            return content.split(marker, 1)[1] if marker in content else ""
    return ""


def turn_request(messages):
    """Último mensaje escrito por el usuario (no resultados de herramientas)."""
    return next((m["content"] for m in reversed(messages) if _is_plain_user(m)), "")


def g_layer_unknown(m, context):
    """¿La «capa» que capturó el patrón no es ninguna capa del proyecto?"""
    from ..core import gis_knowledge as gk
    try:
        layer = normalize(m.group("layer") or "")
    except IndexError:
        return False
    layers = gk.context_layers(context)
    return bool(layers) and not gk.mentioned_layers(layer, layers)


def turn_request_text(provider):
    return getattr(provider, "_request", "") or ""


_RETRY = re.compile(r"^\W*(?:owen\W+)?(?:re-?intenta(?:lo|r)?|vuelve a intentar(?:lo)?|vu[eé]lvelo a intentar|int[eé]nta(?:lo)? (?:de nuevo|otra vez)|"
                    r"otra vez|de nuevo|hazlo de nuevo|repite(?:lo)?|retry|try again|try it again|tente de novo|"
                    r"tenta de novo|tente novamente|repete|reessaie|r[eé]essaie|r[eé]essaye|essaie encore|"
                    r"recommence)\b[\w\s,.!?¡¿]{0,25}$", re.I)


def retry_plan(messages):
    """«reintenta» después de un plan que falló: repite desde el paso que falló hasta el final (no sólo ese
    paso), para que «descarga la carta X y carga sus curvas» siga con las curvas. None si no aplica."""
    history = [m for m in messages if m.get("role") != "system"]
    if len(history) < 3 or history[-1].get("role") != "user" or not _RETRY.search(history[-1].get("content", "")):
        return None
    results = None
    for m in reversed(history[:-1]):
        c = m.get("content", "")
        if m.get("role") == "user" and c.startswith("RESULTADOS DE HERRAMIENTAS") and results is None:
            try:
                results = json.loads(c.split("\n", 1)[1])
            except (IndexError, ValueError):
                return None
            continue
        if m.get("role") == "assistant" and results is not None:
            try:
                plan = json.loads(c)
            except (TypeError, ValueError):
                continue
            if not isinstance(plan, dict) or plan.get("action") != "tools" or not plan.get("steps"):
                continue
            failed = [i for i, r in enumerate(results) if isinstance(r, dict) and not r.get("ok")]
            if not failed:
                return None
            steps = plan["steps"][failed[0]:]
            if not steps:
                return None
            return "plan", {"message": plan.get("message", ""), "steps": steps}
        if m.get("role") == "user" and not c.startswith(("RESULTADOS DE HERRAMIENTAS", "ERROR DE FORMATO")):
            return None            # entre medio hubo otra petición: «reintenta» ya no se refiere a ese plan
    return None


_BOTH = re.compile(r"\b(?:de |en )?(?:ambas|ambos|las dos|los dos|las 2|los 2|las tres|los tres|las 3|los 3)"
                   r"(?: cartas| hojas)?\b")
_NUM = {"ambas": 2, "ambos": 2, "dos": 2, "2": 2, "tres": 3, "3": 3}


def _inegi_step(step, load_only=False):
    if not isinstance(step, dict):
        return False
    names = ("load_inegi_layers",) if load_only else ("load_inegi_layers", "download_inegi_charts")
    general = ("load_downloaded",) if load_only else ("load_downloaded", "download_data")
    return step.get("tool") in names or (step.get("tool") in general and
                                          (step.get("args") or {}).get("source") == "inegi")


_INDEX_TOOLS = ("show_inegi_index", "show_sgm_index", "show_country_index")
_THAT_ONE = re.compile(r"^(?:(?:no|nel|perdon|perdona|sorry|pero|but|mejor|quiero|queria|quise decir|digo|me refiero|"
                       r"me referia|a|es|era|ese|esa|este|eso|asi|muestrame|muestra|ponme|pon|dame|abre|show|me|i|want|meant|"
                       r"mean|quero|mostre|je|veux|montre|moi|non|nao)\b[\s,.:;]*)*"
                       r"(?:(?:el|la|al|the|o|le|l|celui|uno|un)\b[\s']*)?(?:(?:indice|index)\b\s*)?"
                       r"(?:(?:de|del|da|do|du|of|for)\b\s*)?(?:(?:la|las|los|el|the)\b\s*)?(?P<what>.+?)"
                       r"(?:\s+(?:one|index|indice|por favor|please))*[\s.!?]*$")


def with_index_choice(messages):
    """«el de geología» después de «muéstrame el índice…»: el otro índice, no una orden suelta. Devuelve los mensajes
    con la última petición completa, o los mismos."""
    from ..core import countries
    history = [m for m in messages if m.get("role") != "system"]
    if len(history) < 3 or not _is_plain_user(history[-1]):
        return messages
    n = normalize(history[-1]["content"])
    if len(n.split()) > 9:
        return messages
    tools = []
    for msg in reversed(history[:-1]):              # sólo la petición inmediata anterior
        if _is_plain_user(msg):
            break
        if msg["role"] == "assistant":
            try:
                data = json.loads(msg["content"])
            except (TypeError, ValueError):
                continue
            for st in (data.get("steps") or []) if isinstance(data, dict) else []:
                tool = st.get("tool")
                tools.append("show_inegi_index" if tool == "show_data_index" else tool)
    m = _THAT_ONE.match(n) if any(t in _INDEX_TOOLS for t in tools) else None
    if not m:
        return messages
    what = m.group("what")
    country = countries.country_in(what)
    scale = " 1:250 000" if re.search(r"\b250 ?(?:000|k|mil)\b", what) else ""
    words = r"(?:\s+(?:de|del|of|the|la|do|da|du|mexico|mexican[oa]s?|sgm|inegi|cartas?|charts?|maps?|mapas?|1|250|000|50|k|mil))*"
    if re.fullmatch(r"(?:(?:las )?(?:cartas?|mapas?) )?(?:de )?(?:geolog\w*|sgm|servicio geologico|miner\w*)%s" % words,
                    re.sub(r"[^a-z0-9]+", " ", what).strip()):
        return _replace_last(messages, history[-1], "muestra el indice de cartas geologicas" + scale)
    if re.fullmatch(r"(?:(?:las )?(?:cartas?|mapas?) )?(?:de )?(?:topogr\w*|inegi)%s" % words,
                    re.sub(r"[^a-z0-9]+", " ", what).strip()):
        return _replace_last(messages, history[-1], "muestra el indice de cartas de inegi")
    if country and len(what.split()) <= 3:
        return _replace_last(messages, history[-1], "muestra el indice de hojas de " + countries.COUNTRIES[country]["name"])
    return messages


def with_recent_codes(messages):
    """«agrega las curvas de nivel de las 2» / «… de ambas»: las claves de INEGI de la petición anterior que las
    nombró (o del plan que las descargó). Sin esto las reglas tomaban sólo la carta más reciente. Devuelve los
    mensajes con la última petición reescrita, o los mismos."""
    from ..core import inegi
    history = [m for m in messages if m.get("role") != "system"]
    if not history or not _is_plain_user(history[-1]):
        return messages
    text = history[-1]["content"]
    n = normalize(text)
    m = _BOTH.search(n)
    codes_here = inegi.codes_in(text)
    if codes_here and not inegi.themes_in(text) and len(n.split()) <= 6 and \
            re.match(r"^(?:y |ahora |tambien |igual |lo mismo )*(?:de |para |con )?(?:la |las )?(?:cartas? )?"
                     r"[a-z]\d{2}[a-z]\d{2}\b", n):
        # «ahora de la G14D83» después de «agrega las curvas de nivel de F14B13»: lo mismo con otra carta
        what = _previous_load(history[:-1])
        if what:
            return _replace_last(messages, history[-1], "carga %s de %s" % (what, ", ".join(codes_here)))
        return messages
    other = re.fullmatch(r"(?:y )?(?:ahora )?(?:de )?la otra(?: carta)?[.!?]*", n)
    previous = _previous_load(history[:-1], details=True) if other else None
    if other and (not previous or len(previous.get("codes") or []) != 1):
        return messages
    if not other and (not m or codes_here or not inegi.themes_in(text)):
        return messages
    want = 2 if other else next((v for k, v in _NUM.items() if re.search(r"\b%s\b" % k, m.group(0))), 2)
    codes = None
    for msg in reversed(history[:-1]):
        found = []
        if msg["role"] == "assistant":
            try:
                data = json.loads(msg["content"])
            except (TypeError, ValueError):
                data = None
            for st in (data or {}).get("steps") or [] if isinstance(data, dict) else []:
                if _inegi_step(st):
                    found += [c for c in (st.get("args") or {}).get("codes") or [] if c not in found]
        elif _is_plain_user(msg):
            found = inegi.codes_in(msg["content"])
        if len(found) >= 2:
            if other and len(found) != 2:
                return messages
            codes = found[:want] if len(found) >= want else None
            break
    if not codes:
        return messages
    if other:
        current = previous["codes"][0]
        if current not in codes:
            return messages
        target = next(c for c in codes if c != current)
        return _replace_last(messages, history[-1], "carga %s de %s" % (previous["what"], target))
    start, end = m.span()
    # se reescribe sobre el texto normalizado para no depender de acentos/mayúsculas del original
    return _replace_last(messages, history[-1], (n[:start] + " de " + ", ".join(codes) + n[end:]).replace("  ", " "))


def _replace_last(messages, last, content):
    out = list(messages)
    idx = max(i for i, x in enumerate(out) if x is last)
    out[idx] = dict(out[idx], content=content)
    return out


def _previous_load(history, details=False):
    """Los temas («curvas de nivel») de la última carga de INEGI de la petición anterior, o None."""
    for msg in reversed(history):
        if _is_plain_user(msg):
            return None
        if msg["role"] != "assistant":
            continue
        try:
            data = json.loads(msg["content"])
        except (TypeError, ValueError):
            continue
        for st in (data.get("steps") or []) if isinstance(data, dict) else []:
            if _inegi_step(st, load_only=True) and (st.get("args") or {}).get("what"):
                return st["args"] if details else st["args"]["what"]
    return None


from .followup_rules import with_followup  # noqa: E402


class RulesProvider(ModelProvider):
    name = "rules"
    label = "Sólo reglas (sin modelo, 0 MB)"

    def status(self):
        return True, "Modo reglas: órdenes comunes, sin modelo."

    def handles(self, messages):
        messages = with_recent_codes(with_followup(with_index_choice(messages)))
        return parse_intent(turn_request(messages), context_of(messages))[0] is not None

    def chat(self, messages, schema=None):
        messages = with_recent_codes(with_followup(with_index_choice(messages)))
        history = [m for m in messages if m["role"] != "system"]
        last = history[-1]["content"] if history else ""
        self._context = context_of(messages)
        if last.startswith("RESULTADOS DE HERRAMIENTAS"):
            return self._after_results(turn_request(history), last)
        if last.startswith(("ERROR DE FORMATO", "El usuario CANCELÓ", "El usuario DETUVO")):
            return _dump("answer", "De acuerdo.")
        return self._first_step(last)

    # ---------------------------------------------------------------- paso 1
    def _first_step(self, text):
        self._request = text
        intent, g = parse_intent(text, getattr(self, "_context", None))
        if intent is None:
            return _dump("answer", "No entendí la petición con las reglas básicas. Prueba órdenes como "
                                   "«pinta México de verde», «crea una capa con Tamaulipas», «oculta la capa ríos», "
                                   "«buffer de 500 m a escuelas», «layout tamaño carta con guías de 2 y 6 mm» "
                                   "o «qué capas hay». Para peticiones libres, instala un modelo local en «Modelo…».")
        if intent in ("designer", "plan", "superlative_action"):
            return _dump("tools", g["message"], g["steps"])
        if intent == "measure_place":
            return _dump("tools", "Busco «%s» para medirlo." % g["what"],
                         [{"tool": "find_features", "args": {"text": g["what"]}}])
        if intent == "undo":
            return _dump("tools", "Deshago el último cambio.", [{"tool": "undo_last_change", "args": {}}])
        if intent == "list_layers":
            return _dump("tools", "Consulto las capas.", [{"tool": "list_layers", "args": {}}])
        if intent == "buffer":
            from ..core import gis_knowledge as gk
            layers = [l for l in gk.context_layers(self._context) if l["kind"] != "raster"]
            active = gk.active_layer(self._context)
            if g["layer"] == "capa activa" and active:
                name = next((l["name"] for l in layers if l["id"] == active), active)
                return self._buffer_plan(g, {"id": active, "name": name})
            named = gk.mentioned_layers(normalize(g["layer"]), layers) if layers else []
            if named:       # capa reconocida: buffer_layer ya mide en UTM si la capa está en grados
                return self._buffer_plan(g, {"id": named[0]["id"], "name": named[0]["name"]})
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
        if intent == "workflow":
            return _dump(g["action"], g["message"], g["steps"] if g["action"] == "tools" else None)
        if intent == "views":
            return _dump("tools", "Reviso los lienzos abiertos.", [{"tool": "list_map_views", "args": {}}])
        if intent == "geoproc":
            from ..core import gis_knowledge as gk
            direct = gk.dedicated_call(g["algorithm"], g["params"])
            if direct is not None:
                return _dump("tools", "Ejecutaré «%s»; el resultado será una capa temporal nueva." % g["label"],
                             [{"tool": direct[0], "args": direct[1]}])
            return _dump("tools", "Ejecutaré «%s»; el resultado será una capa temporal nueva." % g["label"],
                         [{"tool": "run_processing", "args": {"algorithm": g["algorithm"],
                                                               "parameters": g["params"],
                                                               "output_name": g["label"]}}])
        if intent == "ask_info":
            return _dump("ask", g["message"])
        if intent == "concept":
            return _dump("answer", g["message"])
        if intent == "select_location":
            return _dump("tools", "Selecciono por ubicación.", [{"tool": "select_by_location", "args": dict(g)}])
        if intent == "export_layer":
            args = {"layer": g["layer"], "format": g["format"]}
            if g.get("only_selected"):
                args["only_selected"] = True
            path = path_in(turn_request_text(self), ("gpkg", "shp", "geojson", "json", "kml", "csv", "xlsx"))
            if path:
                args["path"] = path
            return _dump("tools", "Guardo la capa como %s." % g["format"].upper(),
                         [{"tool": "export_layer", "args": args}])
        if intent == "grid":
            args = {} if g["style"] == "lineas" else {"style": g["style"]}
            return _dump("tools", "Añado una cuadrícula de coordenadas con marco al mapa del layout.",
                         [{"tool": "add_map_grid", "args": args}])
        if intent == "basemap":
            return _dump("tools", "Añado el mapa base «%s» al fondo." % g["name"],
                         [{"tool": "add_basemap", "args": {"name": g["name"]}}])
        if intent == "pretty":
            return _dump("tools", "Le doy un estilo cuidado a '%s'." % g["layer"],
                         [{"tool": "auto_style", "args": {"layer": g["layer"]}}])
        if intent == "load":
            if g.get("path"):
                return _dump("tools", "Cargo el archivo.", [{"tool": "add_layer_from_file",
                                                            "args": {"path": g["path"]}}])
            extra = (" Owen no puede manejar otros complementos por dentro; ábrelo y carga la capa desde él, "
                     "o dime la ruta del archivo.") if g.get("plugin") else ""
            return _dump("ask", "¿De dónde cargo la capa? Puedo abrir un archivo (dime su ruta, p. ej. "
                                "C:/datos/estados.shp) o añadir un mapa base (OpenStreetMap, satélite…)." + extra)
        if intent == "rename":
            if g["kind"] == "view":
                args = {"new_name": g["new"]}
                if g.get("old"):
                    args["view"] = g["old"]
                return _dump("tools", "Renombro el lienzo a «%s»." % g["new"],
                             [{"tool": "rename_map_view", "args": args}])
            if g["kind"] == "layer":
                if not g.get("old"):
                    return _dump("ask", "¿Qué capa quieres renombrar a «%s»?" % g["new"])
                return _dump("tools", "Renombro la capa a «%s»." % g["new"],
                             [{"tool": "rename_layer", "args": {"layer": g["old"], "new_name": g["new"]}}])
            if g["kind"] == "project":
                return _dump("tools", "Cambio el título del proyecto.",
                             [{"tool": "set_project_title", "args": {"title": g["new"]}}])
            args = {"new_name": g["new"]}
            if g.get("old"):
                args["layout"] = g["old"]
            return _dump("tools", "Renombro el layout a «%s»." % g["new"], [{"tool": "rename_layout", "args": args}])
        if intent == "export":
            path = path_in(turn_request_text(self), ("pdf", "png", "jpg", "jpeg", "svg", "tif", "tiff"))
            if path:
                g = dict(g, path=path)
            if "Layouts: ninguno" in (getattr(self, "_context", "") or ""):
                # sin layout no hay nada que exportar: uno sencillo con el mapa de la vista y luego exportarlo
                return _dump("tools", "No hay layout: armo uno con la vista actual y lo exporto a %s." %
                             g["format"].upper(),
                             [{"tool": "create_layout", "args": {"name": "Mapa"}},
                              {"tool": "export_layout", "args": g}])
            return _dump("tools", "Exporto el layout a %s." % g["format"].upper(), [{"tool": "export_layout", "args": g}])
        if intent == "layout_elements":
            steps, names = [], []
            lay = g.get("layout") or {}
            if lay.get("create") or lay.get("size"):
                first = json.loads(self._layout_steps(dict(lay, offsets=None)))["steps"]
                if lay.get("create") and g.get("title_text") and first and first[0]["tool"] == "create_layout":
                    first[0]["args"]["name"] = g["title_text"][:60]     # el layout se llama como su título
                steps.extend(first)
                names.append("layout nuevo" if lay.get("create") else "hoja")
            if lay.get("create") and {"legend", "scalebar", "north"} <= set(g["elements"]):
                # pide el mapa completo: sale mejor de una vez que pieza por pieza encima del mapa
                first = steps[0]["args"]
                args = {"size": first.get("size") or "carta"}
                if first.get("orientation"):
                    args["orientation"] = first["orientation"]
                if g.get("title_text"):
                    args["title"] = g["title_text"]
                steps = [{"tool": "design_map", "args": args}]
                if lay.get("offsets"):
                    guide = {"offsets_mm": lay["offsets"]}
                    if lay.get("edges"):
                        guide["edges"] = lay["edges"]
                    steps.append({"tool": "add_layout_guides", "args": guide})
                return _dump("tools", "Hago el mapa completo: título, simbología, ubicación, escala, norte y fuente.",
                             steps)
            tool_for = {"map": ("add_layout_map", "mapa"), "title": ("add_layout_label", "título"),
                        "legend": ("add_layout_legend", "leyenda"), "scalebar": ("add_layout_scalebar", "escala"),
                        "north": ("add_layout_north_arrow", "norte")}
            for el in ("map", "title", "legend", "scalebar", "north"):
                if el not in g["elements"] or (el == "map" and lay.get("create")):
                    continue        # create_layout ya pone el mapa
                if el == "title":
                    # sin texto dicho, un título provisional que el usuario cambia después
                    steps.append({"tool": "add_layout_label",
                                  "args": {"text": g.get("title_text") or "Título del mapa", "item_id": "Título"}})
                else:
                    steps.append({"tool": tool_for[el][0], "args": {}})
                names.append(tool_for[el][1])
            if lay.get("offsets"):
                args = {"offsets_mm": lay["offsets"]}
                if lay.get("edges"):
                    args["edges"] = lay["edges"]
                steps.append({"tool": "add_layout_guides", "args": args})
                names.append("guías a %s mm" % " y ".join("%g" % o for o in lay["offsets"]))
            if not lay.get("create"):
                # «agrega una leyenda al layout Relieve de prueba»: el layout nombrado, aunque haya varios
                ctx = getattr(self, "_context", "") or ""
                named = [nm for nm in re.findall(r"^- layout '(.+?)'", ctx, re.M)
                         if normalize(nm) and normalize(nm) in normalize(turn_request_text(self))]
                if named:
                    target = max(named, key=len)
                    for st in steps:
                        if st["tool"].startswith(("add_layout_", "set_layout_page_size")):
                            st["args"].setdefault("layout", target)
            if lay.get("create"):
                return _dump("tools", "Creo un layout con: %s." % ", ".join(names[1:]), steps)
            return _dump("tools", "Agrego al layout: %s." % ", ".join(names), steps)
        if intent == "labels":
            return _dump("tools", "Etiqueto '%s' con %s." % (g["layer"], g["field"]),
                         [{"tool": "set_labels", "args": {"layer": g["layer"], "field": g["field"]}}])
        if intent == "remove_labels":
            return _dump("tools", "Quito las etiquetas.", [{"tool": "set_labels",
                                                            "args": {"layer": g["layer"], "enabled": False}}])
        if intent == "categorized":
            return _dump("tools", "Simbología categorizada de '%s' por %s." % (g["layer"], g["field"]),
                         [{"tool": "set_categorized_style", "args": {"layer": g["layer"], "field": g["field"]}}])
        if intent == "graduated":
            args = {"layer": g["layer"], "field": g["field"]}
            if g.get("classes"):
                args["classes"] = int(g["classes"])
            return _dump("tools", "Simbología graduada de '%s' por %s." % (g["layer"], g["field"]),
                         [{"tool": "set_graduated_style", "args": args}])
        if intent == "remove_layer":
            return _dump("tools", "Quito la capa '%s' del proyecto (los datos no se borran)." % g["layer"],
                         [{"tool": "remove_layer", "args": {"layer": g["layer"]}}])
        if intent == "zoom_layer":
            return _dump("tools", "Me acerco a la capa '%s'." % g["layer"],
                         [{"tool": "zoom_to_layer", "args": {"layer": g["layer"]}}])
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
        intent, g = parse_intent(request, getattr(self, "_context", None))
        tool, data = res.get("tool"), res.get("result") or {}

        if tool == "list_layers":
            layers = data.get("layers", [])
            if not layers:
                return _dump("answer", "El proyecto no tiene capas.")
            lines = ["- %s (%s%s)" % (l["name"], l.get("type", ""),
                                      ", %s entidades" % l["features"] if "features" in l else "") for l in layers]
            return _dump("answer", "Capas del proyecto:\n" + "\n".join(lines))
        if tool == "list_map_views":
            views = data.get("views", [])
            if not views:
                return _dump("answer", "No encontré lienzos abiertos.")
            active = next((v for v in views if v.get("active")), views[0])
            def line(v):
                layers = ", ".join(v.get("visible_layers") or []) or "sin capas visibles"
                return "- %s%s: %s · escala 1:%s · %s" % (v["name"], " (activo)" if v.get("active") else "",
                                                         layers, "{:,}".format(v.get("scale") or 0), v.get("crs"))
            if g and g.get("which") == "active":
                if g.get("layers"):
                    return _dump("answer", "En tu lienzo activo «%s» hay: %s." % (
                        active["name"], ", ".join(active.get("visible_layers") or []) or "ninguna capa visible"))
                return _dump("answer", "Tu lienzo activo es «%s» (escala 1:%s, %s). Tienes %d lienzo(s) abiertos."
                             % (active["name"], "{:,}".format(active.get("scale") or 0), active.get("crs"),
                                len(views)))
            return _dump("answer", "Tienes %d lienzo(s):\n%s" % (len(views), "\n".join(line(v) for v in views)))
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
        if tool == "query_features" and intent == "superlative_action":
            return self._after_superlative(g, data)
        if tool == "list_layout_items":
            from ..core.designer import describe_item
            items = data.get("items", [])
            if not items:
                return _dump("answer", "El layout '%s' está vacío." % data.get("layout", ""))
            return _dump("answer", "Elementos de '%s':\n%s" % (
                data.get("layout", ""), "\n".join("- " + describe_item(i) for i in items)))
        # En las comparaciones por zona la fórmula ya está en el plan y en el campo virtual.
        # La respuesta del chat debe mostrar los datos, sin anteponer una expresión de varias líneas.
        if ([r.get("tool") for r in results] in (["duplicate_layer", "add_calculated_field", "query_features"],
                                                 ["duplicate_layer", "add_calculated_field", "set_graduated_style"])
                and all(r.get("ok") for r in results)
                and (results[1].get("result") or {}).get("field") in
                ("cobertura_pct", "cobertura_ha", "valor_tabla", "tasa_100", "tasa_1000", "tasa_10000", "tasa_100000")):
            results = [results[-1], results[0]]
        msgs = [r["result"].get("message") for r in results
                if r.get("ok") and isinstance(r.get("result"), dict) and r["result"].get("message")]
        return _dump("answer", " ".join(msgs) or "Hecho.")

    def _after_superlative(self, g, data):
        """Segundo paso de «pinta el municipio más poblado»: actuar sobre las entidades que devolvió la consulta."""
        rows = [r for r in data.get("rows") or [] if isinstance(r, dict)]
        label = next((k for k in (rows[0] if rows else {}) if k != g["field"]), None)
        values = [r[label] for r in rows if r.get(label) not in (None, "")] if label else []
        if not values:
            return _dump("answer", data.get("message") or "La consulta no devolvió entidades.")
        target = {"layer": g["layer"], "field": label, "values": values}
        shown = ", ".join(str(v) for v in values)
        if g["action"] == "paint":
            return _dump("tools", "Pinto %s de %s." % (shown, g["color"]),
                         [{"tool": "color_features", "args": dict(target, color=g["color"])}])
        if g["action"] == "select":
            return _dump("tools", "Selecciono %s." % shown, [{"tool": "select_features", "args": target}])
        if g["action"] == "zoom":
            return _dump("tools", "Me acerco a %s." % shown, [{"tool": "zoom_to_features", "args": target}])
        return _dump("tools", "Creo una capa nueva con %s; '%s' no cambia." % (shown, g["layer_name"]),
                     [{"tool": "extract_to_new_layer", "args": dict(target, output_name=str(values[0])
                                                                    if len(values) == 1 else None)}])

    def _buffer_plan(self, g, layer_info):
        dist = float(g["dist"].replace(",", "."))
        unit = "km" if g["unit"].startswith("k") else "m"
        args = {"layer": layer_info["id"], "distance": dist, "unit": unit}
        if g.get("dissolve"):
            args["dissolve"] = True
        return _dump("tools", "Crearé un buffer de %g %s alrededor de '%s' como capa nueva." % (
            dist, unit, layer_info["name"]), [{"tool": "buffer_layer", "args": args}])

    def _after_find(self, intent, g, data):
        matches = data.get("matches", [])
        if not matches and intent in ("paint", "zoom", "select"):
            # No es un lugar: ¿es el nombre de una capa? («pinta las escuelas de rojo»)
            layer_id = _context_layer(g.get("what", ""), getattr(self, "_context", None))
            if layer_id and intent == "paint":
                return _dump("tools", "«%s» es una capa: la pinto completa de %s." % (g["what"], g["color"]),
                             [{"tool": "set_layer_color", "args": {"layer": layer_id, "color": g["color"]}}])
            if layer_id and intent == "zoom":
                return _dump("tools", "«%s» es una capa: me acerco a toda la capa." % g["what"],
                             [{"tool": "zoom_to_layer", "args": {"layer": layer_id}}])
        if not matches and intent == "measure_place":
            layer_id = _context_layer(g.get("what", ""), getattr(self, "_context", None))
            if layer_id:
                return _dump("tools", "«%s» es una capa: la mido completa." % g["what"],
                             [{"tool": "measure_features", "args": {"layer": layer_id}}])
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
        if intent == "measure_place":
            return _dump("tools", "Mido %s." % where, [{"tool": "measure_features", "args": dict(target)}])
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
        if in_designer(getattr(self, "_context", None)):
            args = {"extent_layer": best["layer_id"], "field": best["field"], "values": [best["value"]]}
            return _dump("tools", "Acerco el mapa del layout a %s." % where,
                         [{"tool": "set_layout_map", "args": args}])
        return _dump("tools", "Me acerco a %s." % where, [{"tool": "zoom_to_features", "args": dict(target)}])
