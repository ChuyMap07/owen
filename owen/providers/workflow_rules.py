"""Reglas para revisar el proyecto, la calidad de una capa, empaquetar, guardar el flujo como modelo, abrir un
algoritmo ya llenado y «¿qué sigue?». Solo frases claras; lo demás lo decide el modelo."""

import re

from ..core import gis_knowledge as gk
from ..core.text import normalize

_ANALYZE = re.compile(r"\b(?:revis|analiz|diagnostic|chec|cheque|audit)\w*\b.*\b(?:proyecto|mapa)\b|"
                      r"\bpor ?que\b.*\b(?:lento|tarda)\b|\b(?:capas rotas|problemas del (?:mapa|proyecto))\b")
_QUALITY = re.compile(r"\b(?:revis|analiz|chec|cheque|valid|verific|evalu|diagnostic)\w*\b.*\b(?:calidad|geometrias?|"
                      r"topologia|datos|errores|duplicad\w*|invalid\w*)\b|\bcalidad de (?:los datos|la capa)\b")
_PACKAGE = re.compile(r"\bempaquet\w*\b|\b(?:comprim\w*|haz un zip|zip)\b.*\bproyecto\b|"
                      r"\b(?:compart\w*|manda\w*|envia\w*|lleva\w*|pasa\w*)\b.*\bproyecto\b.*\b(?:con (?:sus|los|todos los) "
                      r"datos|completo|otra (?:compu|computadora|maquina|pc)|colega|cliente)\b")
_MODEL = re.compile(r"\b(?:guarda|convierte|haz|crea|vuelve|pasa)\w*\b.*\b(?:flujo|pasos|procesos?|esto|lo que hicimos)\b"
                    r".*\bmodelo\b|\bguarda\w* (?:este |el |ese )?flujo\b|\bmodelo de processing\b")
_MODEL_NAME = re.compile(r"\b(?:llamado|que se llame|con (?:el )?nombre(?: de)?|nombre)\s+[«\"']?(?P<name>[^«»\"']+?)"
                         r"[»\"']?$")
_OPEN = re.compile(r"\b(?:abre|abrir|abreme|muestrame|ensename)\b.*\b(?:herramienta|algoritmo|ventana|dialogo)\b"
                   r"(?:\s+(?:de|del|para))?\s+(?P<what>.+)")
_COMMON = [(r"\bbu?f+er\b|area de influencia", "native:buffer", "Buffer"),
           (r"\brecort\w*|\bclip\b|\bcortar\b", "native:clip", "Cortar"),
           (r"\breproyect\w*", "native:reprojectlayer", "Reproyectar capa"),
           (r"\bunir atributos por localizacion|union espacial|join espacial", "native:joinattributesbylocation",
            "Unir atributos por localización"),
           (r"\bcalculadora de campos\b", "native:fieldcalculator", "Calculadora de campos"),
           (r"\bcalculadora raster\b", "native:rastercalc", "Calculadora ráster"),
           (r"\bpoligonizar|raster a vector", "gdal:polygonize", "Poligonizar")]
_LAUNCH = re.compile(r"^(?:abre|abreme|abrir|lanza|inicia|ejecuta|arranca)\s+(?:el |la |los )?(?:complemento |plugin |"
                     r"menu (?:de )?|ventana (?:de |del )?)?(?P<what>[^,.;]{3,60})$")
# Notas fijas: «recuerda que trabajo en EPSG:6372», «¿qué notas tienes?», «olvida la nota del SRC»
_NOTE_ADD = re.compile(r"^(?:owen,?\s+)?(?:por favor,?\s+)?(?:recuerda|recuerdalo|anota|apunta|toma nota(?: de)?|"
                       r"guarda (?:en tu memoria|como nota))\s*(?:que\b|:|(?<=nota) de\b)\s*(?P<note>\S.{2,239})$")
_NOTE_LIST = re.compile(r"^[¿]?(?:que|cuales)\s+(?:notas tienes|son tus notas|recuerdas(?: de mi)?)\b|"
                        r"^(?:muestra|ensena|dime|lista)(?:me)?\s+(?:tus|mis|las)\s+notas\b")
_NOTE_DEL = re.compile(r"^(?:olvida|borra|elimina|quita)(?:\s+de tus notas|\s+(?P<all>todas )?(?:las|la|mis|tus) "
                       r"notas?)\s*(?:del|de la|de los|de|sobre|que dice|:)?\s*(?P<q>.*)$")


def note_intent(text, n):
    m = _NOTE_DEL.search(n)
    if m:
        q = m.group("q").strip(" ?.!«»\"'")
        if not q or m.group("all"):
            q = "todas"
        return _plan("Borro la nota.", [{"tool": "forget_note", "args": {"text": q}}])
    if _NOTE_LIST.search(n):
        return _plan("Reviso mis notas.", [{"tool": "list_notes", "args": {}}])
    m = _NOTE_ADD.search(n)
    if not m:
        return None
    note = m.group("note").strip()
    flat = re.sub(r"\s+", " ", text or "").strip()
    at = normalize(flat).rfind(note)
    if at >= 0 and len(normalize(flat)) == len(flat):   # el texto original, con sus mayúsculas y acentos
        note = flat[at:at + len(note)]
    note = note.strip(" .«»\"'")
    return _plan("Lo anoto.", [{"tool": "remember_note", "args": {"text": note}}])


# «desde el complemento de índices, carga las zonas utm» / «carga las zonas utm con el complemento índices»
_PLUG_WORD = r"(?:el |la |the |o |le )?(?:complemento|plugin|extension)s? (?:de |del |of |d )?"
_VIA_PLUGIN = re.compile(r"^(?:desde|con|en|usando|mediante|from|with|using|in|com|avec|depuis|dans) " + _PLUG_WORD +
                         r"(?P<rest>[^.;]{5,120})$")
_VIA_PLUGIN_END = re.compile(r"^(?P<what>[^,.;]{3,80}?)\s*,?\s+(?:desde|con|en|usando|mediante|del|from|with|"
                             r"using|in|com|avec|depuis|dans|du) " + _PLUG_WORD + r"(?P<plugin>[^,.;]{2,40})$")
_JOIN = re.compile(r"^(?:,|:|y|and|et|e)\s+")


def _plugin_splits(n):
    m = _VIA_PLUGIN.search(n)
    if m:
        rest = m.group("rest").strip().replace(":", ",", 1)
        if "," in rest:
            a, b = rest.split(",", 1)
            yield a.strip(), _JOIN.sub("", b.strip())
        else:
            words = rest.split()
            for k in range(1, min(4, len(words) - 1) + 1):   # «indices inegi carga …»: el nombre puede tener varias palabras
                yield " ".join(words[:k]), _JOIN.sub("", " ".join(words[k:]))
    m = _VIA_PLUGIN_END.search(n)
    if m:
        yield m.group("plugin").strip(), m.group("what").strip()


def plugin_option_intent(text, n, context):
    """Una opción concreta de un complemento cualquiera, nombrando el complemento en la frase."""
    if not _VIA_PLUGIN.search(n) and not _VIA_PLUGIN_END.search(n):
        return None
    try:
        from ..tools import app_tools
        acts = app_tools.collect_actions()
    except Exception:  # noqa: BLE001 - fuera de QGIS
        return None
    best, tied = None, False
    for plugin, what in _plugin_splits(n):
        mine = app_tools.plugin_actions(plugin, acts)
        if not mine or not what:
            continue
        exact = [a for a in mine if plugin in (normalize(a.get("clave")), normalize(a["complemento"]))]
        for candidate in exact or mine:
            act, score = app_tools.find_action(what, [candidate])
            if act is not None and (best is None or score > best[1]):
                best, tied = (act, score), False
            elif act is not None and score == best[1] and act is not best[0]:
                tied = True
    if best is None or best[1] < 0.75 or not best[0]["activa"]:
        return None
    if tied:
        return "ask_info", {"message": "Hay varias opciones. Indica el complemento y la ruta de menú exacta."}
    act = best[0]
    return _plan("Abro «%s» del complemento %s." % (act["texto"], act["complemento"]),
                 [{"tool": "run_app_action", "args": {"action": act["ruta"],
                                                        "plugin": act.get("clave") or act["complemento"]}}])


_NEXT = re.compile(r"\bque (?:sigue|hago (?:despues|ahora)|mas (?:puedo|podria) hacer)\b|\bsiguiente paso\b")


_GEOCODE = re.compile(r"^(?:ubica|busca|encuentra|localiza|geocodifica|llevame a|ve a|muestrame)\s+(?:la )?"
                      r"(?:direccion|domicilio|calle|avenida|codigo postal|cp)\s*:?\s*(?P<q>.+)$|"
                      r"\bdonde (?:queda|esta)\s+(?:la )?(?:direccion|calle|avenida)\s+(?P<q2>.+)$")
_REVERSE = re.compile(r"\b(?:que direccion (?:es|hay|tiene)|que (?:hay|calle es) (?:aqui|en el centro)|en que calle "
                      r"(?:estoy|esta esto)|direccion de (?:aqui|este punto|el centro del mapa))\b")
_NEARBY = re.compile(r"^(?:busca|encuentra|muestrame|ubica|dame|cuales son|que|hay)?\s*(?:los |las |el |la )?"
                     r"(?P<cat>[a-z]+?)\s+(?:mas )?(?:cercan\w*|cerca)\b(?:\s+(?:de|a|al|del)\s+(?P<near>.+?))?"
                     r"(?:\s+a (?:menos de )?(?P<r>\d+(?:\.\d+)?)\s*(?P<u>km|m|metros|kilometros))?$|"
                     r"^(?:busca|encuentra|muestrame|ubica|dame)?\s*(?:los |las )?(?P<cat2>[a-z]+?)\s+a\s+(?:menos "
                     r"de\s+)?(?P<r2>\d+(?:\.\d+)?)\s*(?P<u2>km|m|metros|kilometros)\s+(?:de|a la redonda de)"
                     r"\s+(?P<near2>.+)$")


def _plan(message, steps):
    return "plan", {"message": message, "steps": steps}


def _geo_intent(text, n, context=None):
    from ..tools.geocode_tools import CATEGORIES
    layers = gk.context_layers(context) if context else []
    m = _GEOCODE.search(n)
    if m:
        q = (m.group("q") or m.group("q2") or "").strip(" .")
        # se busca con lo que escribió el usuario (con acentos y mayúsculas)
        raw = re.search(r"(?:direcci[oó]n|domicilio|calle|avenida|c[oó]digo postal|cp)\s*:?\s*(.+)$", text,
                        re.IGNORECASE)
        q = (raw.group(1) if raw else q).strip(" .?¿!")
        if q:
            return _plan("Busco «%s» en OpenStreetMap." % q, [{"tool": "geocode", "args": {"query": q}}])
    if _REVERSE.search(n):
        return _plan("Busco la dirección del centro del mapa.", [{"tool": "reverse_geocode", "args": {}}])
    m = _NEARBY.search(n)
    if m:
        cat = m.group("cat") or m.group("cat2")
        near = (m.group("near") or m.group("near2") or "").strip(" .")
        in_project = layers and (gk.mentioned_layers(cat, layers) or (near and gk.mentioned_layers(near, layers)))
        if cat and (cat in CATEGORIES or cat.rstrip("s") in CATEGORIES) and not in_project:
            r = m.group("r") or m.group("r2")
            u = m.group("u") or m.group("u2") or "m"
            args = {"category": cat}
            if r:
                args["radius_m"] = float(r) * (1000 if u.startswith("k") else 1)
            if near and near not in ("aqui", "aca", "este punto", "el centro del mapa", "mi ubicacion"):
                args["near"] = near
            return _plan("Busco %s cercanos en OpenStreetMap." % cat, [{"tool": "find_nearby", "args": args}])
    return None


def translate_verify(text, context=None):
    n = normalize(text).strip(" .!?¿")
    if re.fullmatch(r"(?:(?:check|verify|review) (?:the )?(?:last|latest) result|"
                    r"(?:verifique|confira) (?:o )?ultimo resultado|"
                    r"(?:verifie|verifier) (?:le )?dernier resultat)", n):
        return "verifica el ultimo resultado"
    if re.fullmatch(r"(?:(?:check|verify|review) (?:the )?active layer|"
                    r"(?:verifique|confira) (?:a )?camada ativa|"
                    r"(?:verifie|verifier) (?:la )?couche active)", n):
        return "verifica la capa activa"


def verify_intent(text, n, context=None):
    m = re.fullmatch(r"(?:revisa|verifica|comprueba|valida) (?:el |la )?"
                     r"(ultimo resultado|resultado final|capa activa)[?.!]*", n)
    if m:
        args = {"layer": "capa activa"} if m[1] == "capa activa" else {}
        return _plan("Compruebo la salida sin modificarla.", [{"tool": "verify_result", "args": args}])


def workflow_intent(text, n, context):
    from .priority import first
    return first("flujos", text, n, context)     # el orden está en priority.LEVELS["flujos"]


def _workflow_rest(text, n, context):
    """Lo que va al final de los flujos: qué sigue, empaquetar, modelo, calidad, abrir algoritmos o complementos."""
    if _NEXT.search(n):
        return _plan("Busco qué suele seguir.", [{"tool": "suggest_next_tools", "args": {}}])
    if _PACKAGE.search(n):
        return _plan("Empaqueto el proyecto con sus datos en un .zip.", [{"tool": "package_project", "args": {}}])
    if _MODEL.search(n):
        m = _MODEL_NAME.search(n)
        name = m.group("name").strip().capitalize() if m else "Flujo de Owen"
        return _plan("Guardo los geoprocesos de esta conversación como modelo.",
                     [{"tool": "save_as_model", "args": {"name": name}}])
    layers = [l for l in gk.context_layers(context) if l["kind"] not in ("raster", "table")]
    if _QUALITY.search(n) and not _ANALYZE.search(n):
        named = [l for l in gk.mentioned_layers(text, layers)] if layers else []
        if named:
            return _plan("Reviso la calidad de «%s»." % named[0]["name"],
                         [{"tool": "check_data_quality", "args": {"layer": named[0]["id"]}}])
        if re.search(r"\b(?:esta|mi|la) capa\b|\bcapa activa\b", n) and gk.active_layer(context):
            return _plan("Reviso la calidad de la capa activa.",
                         [{"tool": "check_data_quality", "args": {"layer": "capa activa"}}])
        return None
    if _ANALYZE.search(n):
        return _plan("Reviso el proyecto completo.", [{"tool": "analyze_project", "args": {}}])
    m = _OPEN.search(n)
    if m:
        found = gk.match(m.group("what"))
        if not found:
            for rx, alg_id, label in _COMMON:
                if re.search(rx, m.group("what")):
                    found = (alg_id, label)
                    break
        if found:
            alg = found[0]
            params = {}
            named = gk.mentioned_layers(m.group("what"), layers) if layers else []
            if named:
                params["INPUT"] = named[0]["id"]
            return _plan("Abro «%s» para que revises los parámetros." % found[1],
                         [{"tool": "open_algorithm", "args": {"algorithm": alg, "parameters": params}}])
    m = _LAUNCH.search(n)
    if m and not gk.match(m.group("what")):
        try:   # cualquier complemento o menú de QGIS, sin que esté adaptado a Owen
            from ..tools import app_tools
            acts = app_tools.collect_actions()
            act, score = app_tools.find_action(m.group("what"), acts)
            what = normalize(m.group("what"))
            if act is not None and act["complemento"] and what not in normalize(act["texto"]) and \
                    sum(1 for a in acts if a["complemento"] == act["complemento"]) > 1:
                act = None   # solo dijo el complemento y tiene varias entradas: que el modelo pregunte o liste
        except Exception:  # noqa: BLE001 - fuera de QGIS
            act, score = None, 0
        if act is not None and score >= 0.9 and act["activa"]:
            return _plan("Abro «%s»." % act["ruta"], [{"tool": "run_app_action", "args": {"action": act["ruta"]}}])
    return None


# ------------------------------------------------------------------ interpolar (TIN / IDW) y derivados
_INTERP = re.compile(r"\b(?:tin|idw|interpol\w*|triangulacion irregular|red irregular de triangulos)\b|"
                     r"\b(?:mde|mdt|dem|dtm|mnt|modelo digital(?: de (?:elevacion|terreno))?|superficie|surface|"
                     r"elevation model)\b.*\b(?:a partir de|desde|con|de|from|with|com|a partir des|avec) "
                     r"(?:las |los |la |el |the |as |os |les )?(?:curvas|puntos|cotas|contours?|contour lines|courbes|"
                     r"points|pontos)\b")
_BREAK = re.compile(r"\b(?:lineas?|linhas?|lignes?) (?:de )?(?P<kind>estructura|estrutura|structure|ruptura|"
                    r"rupture|quiebre|quebra|rotura)\b|\b(?P<en>structure|break) ?lines?\b")
_RES = re.compile(r"\b(?:resolucion|resolucao|resolution|pixel(?:es|s)?|celdas?|cell(?: size)?|tamano de (?:pixel|"
                  r"celda))\s*(?:de\s*|of\s*)?"
                  r"(?P<a>\d+(?:[.,]\d+)?)\s*(?:m|metros?|mts?)?\b|"
                  r"\b(?:a|de|at|of|com|a) (?P<b>\d+(?:[.,]\d+)?)\s*(?:m|metros?|mts?|meters?|metres?|metres)\b")
_FIELD = re.compile(r"\bcampo\s+(?P<f>[a-z_][\w]*)")


def _pos(n, layer):
    name = normalize(layer["name"])
    i = n.find(name)
    if i >= 0:
        return i
    for tok in re.findall(r"[a-z]{4,}", name):
        i = n.find(tok[:-1] if tok.endswith("s") else tok)
        if i >= 0:
            return i
    return -1


_CODE = re.compile(r"\b[a-z]\d{2}[a-z]\d{2}\b|\b[a-z]\d{2}-?[a-z]-?\d{2}\b")


def _narrow(n, layers):
    """Si varias capas sirven, la(s) cuyo nombre trae la clave que dice la frase: «G14D83 crea un TIN con las curvas
    de nivel de esa carta» → «Curvas de nivel G14D83», no también «Curvas de nivel F14B13». Si hay una sola
    cuyo nombre completo está en la frase, ésa."""
    if len(layers) < 2:
        return layers
    full = [l for l in layers if normalize(l["name"]) in n]
    if len(full) == 1:
        return full
    codes = set(c.replace("-", "") for c in _CODE.findall(n))
    if codes:
        hit = [l for l in layers if codes & set(c.replace("-", "") for c in _CODE.findall(normalize(l["name"])))]
        if hit:
            return hit
    return layers


def interpolation_intent(text, n, context):
    """«TIN con las curvas a 10 m, con el río como líneas de estructura, y luego un sombreado»."""
    if not context:
        return None
    every = gk.context_layers(context)
    bare = n         # la frase sin nombres de capas («IDW 50 m de puntos» no pide un IDW)
    for l in sorted(every, key=lambda l: -len(l["name"])):
        bare = bare.replace(normalize(l["name"]), " capa ")
    if re.match(r"^[¿?]?\s*(?:que|cual|cuales|como|para que|por que)\s+(?:es|son|significa|funciona|se hace|hago|"
                r"sirve)\b", n) and not re.search(r"\b(?:elevacion|altura|resolucion|valor)\b", n):
        return None     # «¿qué es un TIN?» es una duda, no una orden
    if not _INTERP.search(bare) or re.search(r"\bcurvas(?: de nivel)? cada\b|\b(?:genera|crea|saca|haz|traza)\w*\s+"
                                              r"(?:unas |las )?(?:curvas|isolineas|contornos)\b", bare):
        return None     # «genera curvas de nivel cada 20 m del IDW»: son curvas, no una interpolación
    layers = [l for l in every if l["kind"] in ("point", "line")]
    if not layers:
        return ("ask_info", {"message": "Para interpolar necesito una capa de puntos con cota o de curvas de nivel "
                                        "y no hay ninguna en el proyecto. Cárgala y lo vuelvo a intentar."})
    named = gk.mentioned_layers(n, layers)
    brk = _BREAK.search(n)
    break_layer = None
    if brk and named:
        if re.search(r"\b(?:como|as|comme)\s*(?:las |the |les |as )?$", n[:brk.start()]):
            # «el río como líneas de estructura» / «the rio layer as break lines»
            before = [l for l in named if 0 <= _pos(n, l) < brk.start() and brk.start() - _pos(n, l) < 45]
            break_layer = max(before, key=lambda l: _pos(n, l)) if before else None
        else:                                                # «líneas de estructura del río»
            after = [l for l in named if brk.end() <= _pos(n, l) < brk.end() + 25]
            break_layer = min(after, key=lambda l: _pos(n, l)) if after else None
    mains = _narrow(n, [l for l in named if l is not break_layer])
    if len(mains) > 1 and not any(normalize(l["name"]) in n for l in mains):
        return ("ask_info", {"message": "¿Con cuál capa interpolo? Encontré varias: %s." % ", ".join(
            "«%s»" % l["name"] for l in mains[:6])})
    if not mains:
        hint = "line" if re.search(r"\b(?:curvas?|contours?|courbes?)\b", n) else \
            "point" if re.search(r"\b(?:puntos|cotas|points|pontos)\b", n) else None
        pool = [l for l in layers if l is not break_layer and (hint is None or l["kind"] == hint)]
        if hint == "line":
            pool = [l for l in pool if re.search(r"curva|contour|isolinea|cota|nivel", normalize(l["name"]))]
        if not pool:
            what = "curvas de nivel" if hint == "line" else "puntos con cota" if hint == "point" else \
                "puntos o curvas de nivel"
            return ("ask_info", {"message": "Para interpolar necesito una capa de %s y no encontré ninguna en el "
                                            "proyecto. Cárgala (o dime cuál es) y lo vuelvo a intentar." % what})
        pool = _narrow(n, pool)
        if len(pool) > 1:
            return ("ask_info", {"message": "¿Con cuál capa interpolo? Encontré varias: %s." % ", ".join(
                "«%s»" % l["name"] for l in pool[:6])})
        mains = pool
    if brk and break_layer is None:
        others = [l for l in layers if l["kind"] == "line" and l is not mains[0]]
        if len(others) != 1:
            return None
        break_layer = others[0]
    main = mains[0]
    args = {"layer": main["id"], "method": "idw" if re.search(r"\b(?:idw|inverso de la distancia|inverse distance)\b", bare) else "tin"}
    m = _RES.search(re.sub(r"\bcada \d+(?:[.,]\d+)?\s*(?:m|metros?|mts?)\b", " ", bare))
    if m:
        args["pixel_size"] = float((m.group("a") or m.group("b")).replace(",", "."))
    f = _FIELD.search(n)
    if f:
        args["field"] = f.group("f")
    if break_layer is not None:
        args["break_lines"] = break_layer["id"]
        kind = (brk.group("kind") or brk.group("en") or "") if brk else ""
        args["break_type"] = "estructura" if (not kind or kind.startswith(("estru", "struct"))) else "ruptura"
    steps = [{"tool": "interpolate", "args": args}]
    label = args["method"].upper()
    if "pixel_size" in args:
        msg = "Interpolo un %s con «%s», con píxel de %g." % (label, main["name"], args["pixel_size"])
    else:
        msg = "Interpolo un %s con «%s»." % (label, main["name"])
    if break_layer is not None:
        msg += (" Uso «%s» como líneas de estructura." if args["break_type"] == "estructura" else
                " Uso «%s» como líneas de ruptura.") % break_layer["name"]
    hit = _INTERP.search(bare)
    # lo que se pide después del TIN; «crea un dem tin y después un mapa de sombras con las curvas»: el _INTERP
    # largo («dem … con las curvas») se come el «después…», así que se cuenta desde la primera palabra clave
    first_kw = re.search(r"\b(?:tin|idw|interpol\w*|mde|mdt|dem|dtm|mnt|modelo digital|triangulacion)\b", bare)
    tail = bare[(first_kw.end() if first_kw and first_kw.start() <= hit.start() else hit.end()):]
    derived = []
    if re.search(r"\b(?:sombread\w*|hillshade|relieve sombreado|(?:mapa|modelo) de sombras?|sombras|"
                 r"sombreamento|ombrage)\b", tail):
        opts = {}
        if re.search(r"\b(?:multidireccional|multidirectional|multidirecional|multidirectionnel)\b", tail):
            opts["multidirectional"] = True
        m2 = re.search(r"\b(?:exagera\w*|z ?factor|factor z)\s*(?:de|of|por)?\s*(\d+(?:[.,]\d+)?)", tail)
        if m2:
            opts["z_factor"] = float(m2.group(1).replace(",", "."))
        m2 = re.search(r"\b(?:sol|sun|azimut\w*)\s*(?:a|en|at|de|of)?\s*(\d{1,3})\b", tail)
        if m2:
            opts["azimuth"] = int(m2.group(1))
        derived.append(("hillshade", opts, "Después calculo el sombreado del resultado."))
    if re.search(r"\b(?:pendientes?|slope|declividade|pente)\b", tail):
        opts = {"unit": "porcentaje"} if re.search(r"\b(?:porcentaje|por ciento|percent|porcentagem|pourcentage)\b|%",
                                                   tail) else {}
        derived.append(("slope", opts, "Después calculo la pendiente del resultado."))
    if re.search(r"\b(?:orientacion|aspecto|aspect|exposicao)\b", tail):
        derived.append(("aspect", {}, "Después calculo la orientación del resultado."))
    for tool, opts, sentence in derived:
        steps.append({"tool": tool, "args": dict({"dem": "mde interpolado"}, **opts)})
        msg += " " + sentence
    return _plan(msg, steps)


_CLIP_ONE = re.compile(r"^(?:recorta|recortame|corta|cortame|clip|recortar|haz un recorte de|extrae)\s+(?P<what>.+?)\s+"
                       r"(?:con|por|a|al|dentro de|en)\s+(?:el |la |los |las )?(?P<noun>[a-z]{4,})\s+"
                       r"(?:de |del |llamad[oa] |con clave |clave |numero |n )?(?P<val>.+?)$")


def clip_one_intent(text, n, context):
    """«Recorta el MDE con el municipio 003» / «…con el estado de Oaxaca»: sólo esa entidad como máscara."""
    m = _CLIP_ONE.search(n)
    if not m or not context:
        return None
    layers = gk.context_layers(context)
    targets = gk.mentioned_layers(m.group("what"), layers)
    noun = m.group("noun")
    stem = noun[:-1] if noun.endswith("s") else noun
    polys = [l for l in layers if l["kind"] == "polygon" and
             any(t.startswith(stem[:6]) for t in re.findall(r"[a-z]{4,}", normalize(l["name"])))]
    val = m.group("val").strip(" .")
    if len(polys) > 1:      # «municipios» antes que «puntos por municipios»
        best = [l for l in polys if normalize(l["name"]) in (noun, stem, stem + "s", stem + "es")] or \
            [l for l in polys if normalize(l["name"]).startswith(stem[:6])]
        polys = best if len(best) == 1 else polys
    if not targets or len(polys) != 1 or not val or val in ("vista", "la vista", "actual"):
        return None
    if gk.mentioned_layers(val, layers) or any(normalize(l["name"]) in "%s %s" % (noun, val) or
                                               normalize(l["name"]) in "%s de %s" % (noun, val) for l in layers):
        return None          # «con la capa X» o «con la cuenca de 504200, 2100300» (otra capa): recorte normal
    raw = re.search(re.escape(val).replace("\\ ", "\\s+"), normalize(text))
    # el valor tal como lo escribió el usuario (con acentos y mayúsculas)
    orig = text[raw.start():raw.end()] if raw and len(normalize(text)) == len(text) else val
    return _plan("Recorto «%s» con %s «%s» de «%s»." % (targets[0]["name"], noun, orig, polys[0]["name"]),
                 [{"tool": "clip_layer", "args": {"layer": targets[0]["id"], "mask": polys[0]["id"], "where": orig}}])


_CMP = re.compile(r"^(?P<verb>filtra|filtrar|deja solo|deja solamente|muestra solo|muestrame solo|muestra solamente|"
                  r"selecciona|seleccionar)\s+(?:las |los |la |el |a las |a los )?(?P<what>.+?)\s+"
                  r"(?:(?:con|de|cuy[oa]|que tengan?)\s+(?:(?:el|la|su)\s+)?(?:campo\s+)?(?P<field>[a-z_]\w*)\s+)?"
                  r"(?:(?:sea|es|son|este|esten)\s+)?(?P<op>mayor(?:es)? (?:a|que|de)|menor(?:es)? (?:a|que|de)|"
                  r"(?:por )?(?:arriba|encima|debajo) de|de mas de|de menos de|mas de|menos de|"
                  r"igual(?:es)? a|entre|de|>=|<=|>|<|=)\s*(?P<num>-?\d+(?:[.,]\d+)?)"
                  r"(?:\s+(?:y|a)\s+(?P<num2>-?\d+(?:[.,]\d+)?))?\s*(?:m|metros|msnm)?\s*[.!]*$")
_FIELDS = re.compile(r"campos: (?P<f>.+)$")
_HEIGHT_WORDS = ("elev", "cota", "altura", "altitud", "z", "elevacion")


def _layer_fields(context, layer_id):
    for line in (context or "").splitlines():
        if "[id=%s]" % layer_id in line:
            m = _FIELDS.search(line)
            if m:
                return [tuple(x.split(":", 1)) if ":" in x else (x, "") for x in m.group("f").split(", ")]
    return []


def compare_filter_intent(text, n, context):
    """«Muestra solo las curvas mayores a 1500», «selecciona los municipios con POB de más de 5000»."""
    m = _CMP.search(n)
    if not m or not context:
        return None
    layers = [l for l in gk.context_layers(context) if l["kind"] in ("point", "line", "polygon")]
    what = m.group("what")
    want_field = m.group("field")
    named = gk.mentioned_layers(what, layers)
    if want_field:
        # «selecciona las curvas de nivel mayores a 2000»: «de nivel» es parte del nombre, no el campo «nivel»
        longer = gk.mentioned_layers("%s de %s" % (what, want_field), layers)
        if longer and not any(normalize(f) == want_field for f, _t in _layer_fields(context, longer[0]["id"])):
            named, want_field = longer[:1], None
    if not named:
        stem = what.split()[0].rstrip("s")[:5]
        named = [l for l in layers if any(t.startswith(stem) for t in re.findall(r"[a-z]{4,}",
                                                                                   normalize(l["name"])))]
    if len(named) != 1:
        return None
    lyr = named[0]
    fields = _layer_fields(context, lyr["id"])
    numeric = [f for f, t in fields if re.search(r"int|real|double|float|decimal|numeric", t, re.I)
               and normalize(f) not in ("fid", "id", "objectid")]
    want = want_field
    field = None
    if want:
        field = next((f for f, _t in fields if normalize(f) == want), None) or \
            next((f for f in numeric if normalize(f).startswith(want[:4]) or want.startswith(normalize(f)[:4])), None)
        if field is None and want in _HEIGHT_WORDS + ("elevacion", "altitud"):
            field = next((f for f in numeric if normalize(f).startswith(_HEIGHT_WORDS)), None)
    if field is None:
        tall = [f for f in numeric if normalize(f).startswith(_HEIGHT_WORDS)]
        field = tall[0] if len(tall) == 1 else (numeric[0] if len(numeric) == 1 else None)
    if field is None:
        return None
    op_word = m.group("op")
    num = m.group("num").replace(",", ".")
    if m.group("num2"):
        expr = '"%s" BETWEEN %s AND %s' % (field, num, m.group("num2").replace(",", "."))
    else:
        op = ">" if re.match(r"mayor|(?:por )?(?:arriba|encima)|de mas|mas de|>", op_word) else \
            "<" if re.match(r"menor|(?:por )?debajo|de menos|menos de|<", op_word) else "="
        if op_word in (">=", "<="):
            op = op_word
        expr = '"%s" %s %s' % (field, op, num)
    if m.group("verb").startswith("selecc"):
        return _plan("Selecciono en «%s» donde %s." % (lyr["name"], expr),
                     [{"tool": "select_features", "args": {"layer": lyr["id"], "expression": expr}}])
    return _plan("Filtro «%s» para mostrar sólo %s." % (lyr["name"], expr),
                 [{"tool": "set_layer_filter", "args": {"layer": lyr["id"], "expression": expr}}])


_RSTATS = re.compile(r"^(?:dame |dime |calcula |saca |muestrame |cuales son |cual es |que )?(?:las |el |la )?"
                     r"(?:estadisticas|"
                     r"valores? (?:minimo|maximo|min|max)|altura (?:minima|maxima)|elevacion (?:minima|maxima)|"
                     r"(?:minimo|maximo) y (?:minimo|maximo)|rango de (?:valores|alturas|elevacion\w*))\b"
                     r"(?:.*?\b(?:del|de la|de|en el|en la|tiene el|tiene la)\s+(?P<what>.+?))?\s*[?.!]*$")


def raster_stats_intent(text, n, context):
    """«Estadísticas del MDE», «¿qué altura máxima tiene el TIN 10 m…?»."""
    m = _RSTATS.search(n)
    if not m or not context:
        return None
    rasters = [l for l in gk.context_layers(context) if l["kind"] == "raster"]
    what = m.group("what") or ""
    named = gk.mentioned_layers(what, rasters) if what else []
    full = [l for l in named if normalize(l["name"]) in normalize(what)]
    if full:        # «TIN 10 m de Curvas 10 IDW 50 m…» contiene también el nombre «IDW 50 m…»: el más largo
        named = [max(full, key=lambda l: len(l["name"]))]
    pick = named[0] if named else (rasters[0] if len(rasters) == 1 else None)
    if pick is None:
        return None
    return _plan("Calculo las estadísticas de «%s»." % pick["name"],
                 [{"tool": "raster_statistics", "args": {"layer": pick["id"]}}])


_LBL_STYLE = re.compile(r"\b(?:negrit\w*|tamano|halo|contorno blanco|sin halo|letra|fuente|\d+\s*(?:pt|puntos)\b|"
                        r"de color|en (?:rojo|azul|verde|negro|blanco|gris|amarillo|naranja|morado|cafe))")
_COLORS = ("rojo", "azul", "verde", "negro", "blanco", "gris", "amarillo", "naranja", "morado", "cafe", "rosa")


def label_style_intent(text, n, context):
    """«Pon las etiquetas de municipios en negritas, tamaño 12 y con halo blanco», «etiqueta escuelas con nombre
    en rojo tamaño 8»."""
    if not re.search(r"\betiquet\w*|\brotul\w*", n) or not _LBL_STYLE.search(n) or not context:
        return None
    if re.search(r"\b(?:quita|elimina|borra|desactiva|apaga)\b", n):
        return None
    layers = [l for l in gk.context_layers(context) if l["kind"] in ("point", "line", "polygon")]
    named = gk.mentioned_layers(n, layers)
    if len(named) != 1:
        return None
    lyr = named[0]
    args = {"layer": lyr["id"]}
    fm = re.search(r"\b(?:con|por|usando)\s+(?:el\s+|la\s+|su\s+|sus\s+)?(?:campo\s+|columna\s+)?([a-z_]\w*)", n)
    if fm and fm.group(1) not in ("halo", "negritas", "negrita", "tamano", "letra", "color", "contorno", "fuente"):
        args["field"] = fm.group(1)
    sz = re.search(r"\btamano\s*(?:de\s*)?(\d+(?:[.,]\d+)?)|\b(\d+(?:[.,]\d+)?)\s*(?:pt|puntos)\b", n)
    if sz:
        args["size"] = float((sz.group(1) or sz.group(2)).replace(",", "."))
    if re.search(r"\bnegrit", n):
        args["bold"] = True
    if re.search(r"\bsin (?:halo|contorno)", n):
        args["buffer"] = False
    elif re.search(r"\b(?:halo|contorno)", n):
        args["buffer"] = True
    col = re.search(r"\b(?:de color|color|en)\s+(%s)\b" % "|".join(_COLORS), n)
    if col:
        args["color"] = col.group(1)
    return _plan("Ajusto las etiquetas de «%s»." % lyr["name"], [{"tool": "set_labels", "args": args}])


_WORLD = re.compile(r"\b(?:capa|mapa|limites|division|paises|estados|provincias)\b.*\b(?:del mundo|mundial(?:es)?|"
                    r"world(?: map)?)\b|\bworld map\b|\bmapa del mundo\b|\bpaises del mundo\b|"
                    r"\b(?:capa|mapa) (?:del mundo )?(?:que trae|de|incluid[ao] en|integrad[ao] en) qgis\b")


def world_map_intent(text, n):
    """«Carga la capa del mundo que trae QGIS», «agrega los estados del mundo sólo de México»."""
    if not _WORLD.search(n) or not re.search(r"\b(?:carga|cargar|agrega|anade|pon|abre|mete|trae|añade|quiero|"
                                             r"dame|muestra)\w*\b", n):
        return None
    if re.search(r"\bmapa base\b|\bsatelit|\bosm\b|openstreetmap|google|esri", n):
        return None
    which = "estados" if re.search(r"\b(?:estados|provincias|entidades)\b", n) else \
        "fronteras" if re.search(r"\bfronteras?\b|\bdisputa", n) else \
        "todo" if re.search(r"\b(?:todas las capas|todo)\b", n) else "paises"
    args = {"which": which}
    m = re.search(r"\b(?:solo|solamente|nada mas|unicamente)\s+(?:de\s+|el\s+|la\s+)?([a-z][a-z ]+?)\s*$", n) or \
        re.search(r"\bde\s+(mexico|estados unidos|canada|espana|brasil|guatemala|belice|colombia|argentina|"
                  r"chile|peru)\b", n)
    if m:
        place = re.sub(r"^(?:de la|del|de|da|do|du)\s+", "", m.group(1).strip())
        if place == "mexique":  # Sólo el filtro del mapa mundial, no nombres de capas.
            place = "mexico"
        conts = ("america", "america del norte", "norteamerica", "sudamerica", "america del sur", "europa",
                 "africa", "asia", "oceania", "antartida")
        args["continent" if place in conts else "country"] = place
    return _plan("Cargo el mapa del mundo que trae QGIS.", [{"tool": "add_world_map", "args": args}])


_TOPO = re.compile(r"\b(?:corrige|corregir|corrigeme|repara|reparar|arregla|arreglar|limpia|limpiar|depura|depurar|"
                   r"quita|quitar|elimina|eliminar|rellena|rellenar|cierra|cerrar)\w*\b.*\b(?:topolog\w*|traslap\w*|"
                   r"huecos?|geometr\w* (?:invalid\w*|mal\w*|rot\w*)|errores (?:topologicos|de geometria)|"
                   r"sobreposicion\w*|encimad\w*)")


def topology_intent(text, n, context):
    """«Corrige la topología de parcelas», «quita los traslapes y rellena huecos de hasta 5000 m² en parcelas»."""
    if not _TOPO.search(n) or not context or re.search(r"\b(?:revisa|revisar|checa|verifica|dime si)\b", n):
        return None
    layers = [l for l in gk.context_layers(context) if l["kind"] in ("point", "line", "polygon")]
    named = gk.mentioned_layers(n, layers)
    if len(named) != 1:
        return None
    args = {"layer": named[0]["id"]}
    t = re.search(r"\btolerancia\s*(?:de\s*)?(\d+(?:[.,]\d+)?)\s*(cm|m|metros?|km)?", n)
    if t:
        v = float(t.group(1).replace(",", "."))
        args["tolerance"] = v / 100 if t.group(2) == "cm" else v * 1000 if t.group(2) == "km" else v
    g = re.search(r"\bhuecos?\b.*?(\d+(?:[.,]\d+)?)\s*(m2|m²|metros cuadrados|ha|hectareas?)?", n)
    if g:
        v = float(g.group(1).replace(",", "."))
        args["gaps"] = v * 10000 if (g.group(2) or "").startswith(("ha", "hect")) else v
    elif re.search(r"\bhuecos?\b", n):
        args["gaps"] = 1000.0
    if re.search(r"\bsin quitar (?:los )?traslapes|\bdeja (?:los )?traslapes", n):
        args["overlaps"] = False
    return _plan("Corrijo la topología de «%s» en una capa nueva." % named[0]["name"],
                 [{"tool": "fix_topology", "args": args}])


_BASIN = re.compile(r"\b(?:delimita\w*|traza\w*|saca\w*|calcula\w*|genera\w*|obten\w*|haz\w*|crea\w*|dame)\b.*"
                    r"\b(?:cuencas?|subcuencas?|microcuencas?|parteaguas|watersheds?)\b")


def watershed_intent(text, n, context):
    """«Delimita las cuencas del MDE», «delimita la cuenca con salida en el punto 504000, 2100500»,
    «saca la cuenca que drena a los pozos con un área mínima de 0.5 km²»."""
    if not _BASIN.search(n) or not context:
        return None
    if re.search(r"\b(?:densidad de drenaje|uso de suelo|analisis de (?:la )?cuenca)\b", n):
        return None       # eso lo arma el planificador
    every = gk.context_layers(context)
    rasters = [l for l in every if l["kind"] == "raster"]
    # sólo nombres completos: «cuenca» o «drenaje» en la petición no señalan a «X recortado por Cuenca…»
    named = [l for l in rasters if normalize(l["name"]) in n]
    named = [max(named, key=lambda l: len(l["name"]))] if named else []
    derived = r"^(?:pendiente|sombreado|orientacion|aspect|slope|hillshade|curvatura|rugosidad|ndvi|clasif)"
    dems = named or [l for l in rasters if re.search(r"mde|mdt|dem|elev|srtm|alos|lidar|tin|idw|cem",
                                                     normalize(l["name"]))
                     and not re.search(derived, normalize(l["name"]))]
    if len(dems) > 1 and not named:      # el original antes que sus recortes o reproyecciones
        plain = [l for l in dems if not re.search(r"recortad|cortad|\(epsg|reproyect|copia", normalize(l["name"]))]
        dems = plain if len(plain) == 1 else sorted(dems, key=lambda l: len(l["name"]))[:1]
    if len(dems) != 1:
        dems = rasters[:1] if len(rasters) == 1 else dems
    if len(dems) != 1:
        return None
    args = {"dem": dems[0]["id"]}
    xy = re.search(r"(-?\d+(?:\.\d+)?)\s*[,;]\s*(-?\d+(?:\.\d+)?)", n)
    if xy:
        args["outlet"] = "%s,%s" % (xy.group(1), xy.group(2))
    else:
        points = [l for l in every if l["kind"] == "point"]
        pts = [l for l in points if normalize(l["name"]) in n]
        pts = [max(pts, key=lambda l: len(l["name"]))] if pts else gk.mentioned_layers(
            re.sub(r"\b(?:cuencas?|subcuencas?|drenaje|salida)\b", " ", n), points)
        if pts and re.search(r"\b(?:salida|desemboca\w*|drena\w*|punto|pour|aforo|estacion)", n):
            args["outlet"] = pts[0]["id"]
    t = re.search(r"\b(?:area minima|umbral|minimo|de al menos|mayores? (?:a|de))\s*(?:de\s*)?(\d+(?:[.,]\d+)?)\s*"
                  r"(km2|km²|kilometros cuadrados|ha|hectareas?)?", n)
    if t:
        v = float(t.group(1).replace(",", "."))
        args["threshold_km2"] = v / 100.0 if (t.group(2) or "").startswith(("ha", "hect")) else v
    if re.search(r"\bsin (?:la )?red|\bsin (?:los )?(?:cauces|rios|drenaje)", n):
        args["streams"] = False
    what = "la cuenca que drena a ese punto" if "outlet" in args else "las subcuencas y la red de drenaje"
    return _plan("Delimito %s con «%s»." % (what, dems[0]["name"]),
                 [{"tool": "delineate_watersheds", "args": args}])


_JOIN_VERB = re.compile(r"\b(?:une|unir|uneme|unelo|unela|juntalo|junta|juntar|vincula|vincular|enlaza|enlazar|pega|pegar|join|relaciona|"
                        r"relacionar|cruza|cruzar|pasa|pasale|pasar|copia|copiale|agrega|agregale|anade)\b")
_SPATIAL = re.compile(r"\b(?:union espacial|join espacial|spatial join|por (?:ubicacion|localizacion|posicion)|"
                      r"donde (?:esta|estan|cae|caen|se ubica\w*|queda\w*)|en (?:el|la) que (?:esta|estan|cae|caen)|"
                      r"al que pertenece\w*|a la que pertenece\w*|que (?:le|les) toca|que (?:lo|los|la|las) contiene)\b")
_FILE = re.compile(r"([a-zA-Z]:[\\/][^\n\"'«»]*?\.(?:csv|txt|xlsx|xls|ods|dbf)|(?:/|~/)[^\s\"'«»]+\.(?:csv|txt|"
                   r"xlsx|xls|ods|dbf))", re.I)


def join_intent(text, n, context):
    """Uniones: por atributos («une la tabla población.csv a municipios por CVE_MUN y clave») y espacial
    («une a las escuelas los datos del municipio donde están»)."""
    if not _JOIN_VERB.search(n) or not context:
        return None
    if re.search(r"\b(?:en una sola|en una capa|fusiona\w*|combina\w*|merge|juntas? (?:las|los) capas)\b", n):
        return None       # eso es combinar capas, no una unión de atributos
    if not _SPATIAL.search(n) and not re.search(
            r"\b(?:tabla|datos|atributos|informacion|campos|csv|excel|union|join|une|unir|junta)\b", n):
        return None
    every = [l for l in gk.context_layers(context) if l["kind"] in ("point", "line", "polygon", "table")]
    vec = [l for l in every if l["kind"] in ("point", "line", "polygon")]
    if _SPATIAL.search(n):
        named = gk.mentioned_layers(n, vec)
        if len(named) < 2:
            # «del municipio» → la capa «municipios»
            for l in vec:
                stem = re.findall(r"[a-z]{4,}", normalize(l["name"]))
                if l not in named and stem and re.search(r"\b%s" % stem[0][:5], n):
                    named.append(l)
        if len(named) != 2:
            return None
        pos = {l["id"]: (n.find(normalize(l["name"])[:5])) for l in named}
        # la que recibe: la que va tras «a las/a los» o la primera nombrada
        recv = next((l for l in named if re.search(r"\ba (?:las |los |la |el )?%s" % re.escape(
            normalize(l["name"])[:5]), n)), None) or min(named, key=lambda l: pos[l["id"]])
        other = next(l for l in named if l is not recv)
        return _plan("A cada entidad de «%s» le copio los datos de «%s» donde cae." % (recv["name"], other["name"]),
                     [{"tool": "spatial_join", "args": {"layer": recv["id"], "join": other["id"]}}])
    f = _FILE.search(text)
    named = gk.mentioned_layers(n, every)
    keys = re.search(r"\b(?:por|usando|con)\s+(?:el\s+)?(?:campo\s+|clave\s+)?([a-z_][\w]*)\s*(?:y|=|con|contra)\s*"
                     r"(?:el\s+)?(?:campo\s+)?([a-z_][\w]*)\b", n) or \
        re.search(r"\b(?:por|usando)\s+(?:el\s+)?(?:campo\s+|clave\s+)?([a-z_][\w]*)\b()", n)
    if f:
        targets = [l for l in named if l["kind"] != "table"]
        if len(targets) != 1:
            return None
        args = {"layer": targets[0]["id"], "table": f.group(1).strip()}
    else:
        tables = [l for l in named if l["kind"] == "table"] or (named[1:] if keys else [])
        targets = [l for l in named if l not in tables and l["kind"] != "table"]
        if len(tables) != 1 or len(targets) != 1:
            return None
        args = {"layer": targets[0]["id"], "table": tables[0]["id"]}
    if keys:
        orig = {normalize(w): w for w in re.findall(r"[\w]+", text)}
        args["layer_field"] = orig.get(keys.group(1), keys.group(1))
        if keys.group(2):
            args["table_field"] = orig.get(keys.group(2), keys.group(2))
    return _plan("Uno la tabla a «%s»%s." % (targets[0]["name"], " por %s" % args["layer_field"]
                                              if "layer_field" in args else " (busco la clave en común)"),
                 [{"tool": "join_table", "args": args}])


def _one(phrase, layers):
    """La capa que nombra una frase («la cuenca de 504200.0, 2100300.0», «las escuelas»): la del nombre más
    largo que aparezca completo; si no, la única que coincida."""
    p = normalize(phrase)
    full = [l for l in layers if normalize(l["name"]) in p]
    if full:
        return max(full, key=lambda l: len(l["name"]))
    named = gk.mentioned_layers(p, layers)
    if len(named) == 1:
        return named[0]
    stem = [w for w in re.findall(r"[a-z]{4,}", p) if w not in ("capa", "capas", "mascara", "area", "parte")]
    hits = [l for l in layers if stem and any(t.startswith(stem[0][:5]) for t in
                                              re.findall(r"[a-z]{4,}", normalize(l["name"])))]
    return hits[0] if len(hits) == 1 else None


_CUT_VERB = r"(?:recorta|recortame|recortar|corta|cortame|cortar|clip|enmascara|enmascarar|extrae|extraer|divide|" \
            r"dividir|parte|partir|separa|separar|quita|quitale|quitar|borra|borrale|borrar|elimina|eliminale|" \
            r"eliminar|resta|restale|restar|saca|sacame|deja)"


def cut_intent(text, n, context):
    """Todos los cortes: por máscara (contorno), por la extensión de otra capa, con la selección, con líneas
    (dividir), diferencia (quitar lo que cae en otra) y extraer por ubicación."""
    if not context or not re.match(r"^(?:por favor\s+)?(?:%s\b|(?:\w+\s+)?(?:la\s+)?diferencia entre\b)" % _CUT_VERB, n):
        return None
    every = gk.context_layers(context)
    vec = [l for l in every if l["kind"] in ("point", "line", "polygon")]
    m = re.match(r"^(?:por favor\s+)?%s\w*\s+(?:a\s+)?(?P<a>.+?)\s+(?:a|al|con|por|segun|usando)\s+(?:la\s+|el\s+)?"
                 r"(?:extension|rectangulo|caja|limites? rectangular\w*|bbox)\s+(?:de\s+|del\s+)?(?P<b>.+?)\s*[.!]*$"
                 % _CUT_VERB, n)
    if m:
        a, b = _one(m.group("a"), every), _one(m.group("b"), every)
        if a and b and a is not b:
            return _plan("Recorto «%s» al rectángulo (extensión) de «%s»." % (a["name"], b["name"]),
                         [{"tool": "clip_layer", "args": {"layer": a["id"], "mask": b["id"], "by_extent": True}}])
    m = re.match(r"^(?:por favor\s+)?%s\w*\s+(?P<a>.+?)\s+(?:con|por|usando|segun)\s+(?:la\s+|el\s+|los\s+|las\s+)?"
                 r"(?:seleccion|seleccionad[oa]s?|elementos seleccionados|entidades seleccionadas|poligonos "
                 r"seleccionados)\s+(?:de\s+|del\s+|en\s+)?(?P<b>.+?)\s*[.!]*$" % _CUT_VERB, n)
    if m:
        a, b = _one(m.group("a"), every), _one(m.group("b"), vec)
        if a and b and a is not b:
            return _plan("Recorto «%s» con lo seleccionado en «%s»." % (a["name"], b["name"]),
                         [{"tool": "clip_layer", "args": {"layer": a["id"], "mask": b["id"], "where": "seleccion"}}])
    m = re.match(r"^(?:por favor\s+)?%s\w*\s+(?P<a>.+?)\s+(?:con|por|usando)\s+(?:la\s+|una\s+)?mascara\s+"
                 r"(?:de\s+|del\s+)?(?:la capa\s+)?(?P<b>.+?)\s*[.!]*$" % _CUT_VERB, n)
    if m:
        a, b = _one(m.group("a"), every), _one(m.group("b"), vec)
        if a and b and a is not b:
            return _plan("Recorto «%s» con la máscara «%s»." % (a["name"], b["name"]),
                         [{"tool": "clip_layer", "args": {"layer": a["id"], "mask": b["id"]}}])
    # Diferencia: «quita a los municipios el área de las parcelas», «borra de X lo que cae en Y»
    m = re.match(r"^(?:por favor\s+)?(?:quita|quitale|quitar|borra|borrale|borrar|elimina|eliminale|eliminar|resta|"
                 r"restale|restar|saca|sacale)\w*\s+(?:a|de|del|al)\s+(?P<a>.+?)\s+(?:el area de|la parte de|las partes "
                 r"de|lo que (?:cae|esta|queda|se encima|se traslapa) (?:en|dentro de|con|sobre)|la superficie de|"
                 r"lo de|donde (?:hay|estan|esta))\s+(?P<b>.+?)\s*[.!]*$", n)
    if m:
        a, b = _one(m.group("a"), vec), _one(m.group("b"), vec)
        if a and b and a is not b:
            return _plan("Quito de «%s» lo que cae en «%s» (diferencia)." % (a["name"], b["name"]),
                         [{"tool": "difference_layers", "args": {"layer": a["id"], "overlay": b["id"]}}])
    # «Diferencia entre municipios y zonas inundables»: a la primera se le quita la segunda
    m = re.match(r"^(?:por favor\s+)?(?:(?:haz|calcula|saca|obten)\w*\s+)?(?:la\s+)?diferencia\s+entre\s+(?P<a>.+?)\s+y\s+"
                 r"(?P<b>.+?)\s*[.!]*$", n)
    if m:
        polys = [l for l in vec if l["kind"] == "polygon"]
        a, b = _one(m.group("a"), polys), _one(m.group("b"), polys)
        if a and b and a is not b:
            return _plan("Quito de «%s» lo que cae en «%s» (diferencia)." % (a["name"], b["name"]),
                         [{"tool": "difference_layers", "args": {"layer": a["id"], "overlay": b["id"]}}])
    # Dividir con líneas: «corta las parcelas con la red de drenaje»
    m = re.match(r"^(?:por favor\s+)?(?:corta|cortame|cortar|divide|dividir|parte|partir|separa|separar)\w*\s+(?P<a>.+?)"
                 r"\s+(?:con|por|usando|segun)\s+(?P<b>.+?)\s*[.!]*$", n)
    if m:
        a, b = _one(m.group("a"), vec), _one(m.group("b"), vec)
        if a and b and a is not b and b["kind"] == "line" and a["kind"] in ("polygon", "line"):
            return _plan("Corto «%s» con las líneas de «%s»." % (a["name"], b["name"]),
                         [{"tool": "split_by_lines", "args": {"layer": a["id"], "lines": b["id"]}}])
    # Máscara general: «recorta el MDE con la cuenca de 504200.0, 2100300.0»
    m = re.match(r"^(?:por favor\s+)?(?:recorta|recortame|recortar|corta|cortame|cortar|clip|enmascara)\w*\s+(?P<a>.+?)\s+"
                 r"(?:con|por|usando|a|al|dentro de)\s+(?P<b>.+?)\s*[.!]*$", n)
    if m and not re.search(r"\b(?:vista|pantalla|lienzo|lo que se ve)\b", m.group("b")):
        a, b = _one(m.group("a"), every), _one(m.group("b"), vec)
        if a and b and a is not b and b["kind"] == "polygon" and normalize(b["name"]) in normalize(m.group("b")):
            return _plan("Recorto «%s» con el contorno de «%s»." % (a["name"], b["name"]),
                         [{"tool": "clip_layer", "args": {"layer": a["id"], "mask": b["id"]}}])
    # Extraer por ubicación: «extrae las escuelas que están dentro de la cuenca»
    m = re.match(r"^(?:por favor\s+)?(?:extrae|extraer|saca|sacame|deja|crea una capa con)\w*\s+(?:solo\s+)?(?P<a>.+?)\s+"
                 r"que (?:estan|esten|caen|caigan|quedan|queden|estan ubicad\w+|se encuentran)\s+(?P<rel>dentro de|en|"
                 r"fuera de|afuera de|sobre|cerca de)\s+(?:la\s+|el\s+|los\s+|las\s+)?(?P<b>.+?)\s*[.!]*$", n)
    if m and m.group("rel") != "cerca de":
        a, b = _one(m.group("a"), vec), _one(m.group("b"), vec)
        if a and b and a is not b:
            pred = "fuera" if m.group("rel").startswith(("fuera", "afuera")) else \
                "dentro" if b["kind"] == "polygon" and a["kind"] != "polygon" else "intersecta"
            return _plan("Extraigo de «%s» lo que está %s «%s»." % (
                a["name"], "fuera de" if pred == "fuera" else "en", b["name"]),
                [{"tool": "extract_by_location", "args": {"layer": a["id"], "other": b["id"], "predicate": pred}}])
    return None
