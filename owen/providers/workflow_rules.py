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


def workflow_intent(text, n, context):
    interp = interpolation_intent(text, n, context) or clip_one_intent(text, n, context) or \
        compare_filter_intent(text, n, context) or raster_stats_intent(text, n, context)
    if interp:
        return interp
    geo = _geo_intent(text, n, context)
    if geo:
        return geo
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


def interpolation_intent(text, n, context):
    """«TIN con las curvas a 10 m, con el río como líneas de estructura, y luego un sombreado»."""
    if not context:
        return None
    every = gk.context_layers(context)
    bare = n         # la frase sin nombres de capas («IDW 50 m de puntos» no pide un IDW)
    for l in sorted(every, key=lambda l: -len(l["name"])):
        bare = bare.replace(normalize(l["name"]), " capa ")
    if not _INTERP.search(bare) or re.search(r"\bcurvas(?: de nivel)? cada\b|\b(?:genera|crea|saca|haz|traza)\w*\s+"
                                              r"(?:unas |las )?(?:curvas|isolineas|contornos)\b", bare):
        return None     # «genera curvas de nivel cada 20 m del IDW»: son curvas, no una interpolación
    layers = [l for l in every if l["kind"] in ("point", "line")]
    if not layers:
        return None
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
    mains = [l for l in named if l is not break_layer]
    if not mains:
        hint = "line" if re.search(r"\b(?:curvas?|contours?|courbes?)\b", n) else \
            "point" if re.search(r"\b(?:puntos|cotas|points|pontos)\b", n) else None
        pool = [l for l in layers if l is not break_layer and (hint is None or l["kind"] == hint)]
        if hint == "line":
            curvy = [l for l in pool if re.search(r"curva|contour|isolinea", normalize(l["name"]))]
            pool = curvy or pool
        if len(pool) != 1:
            return None     # capas dudosas: que decida el modelo (o pregunte)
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
    tail = bare[_INTERP.search(bare).end():]
    derived = []
    if re.search(r"\b(?:sombread\w*|hillshade|relieve sombreado|sombreamento|ombrage)\b", tail):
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
    if gk.mentioned_layers(val, layers):
        return None          # «con la capa X»: recorte normal, no una entidad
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
    named = gk.mentioned_layers(what, layers)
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
    want = m.group("field")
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
