"""Operaciones frecuentes dichas en lenguaje de todos los días sobre las capas del proyecto. Sólo actúan si la petición nombra las
capas (o hay una única posible) y los campos se reconocen; si no, decide el modelo.

- «corta el modelo de elevación con la forma del municipio Río Hondo»       (una entidad como molde)
- «cruza municipios con uso de suelo», «intersecta predios con zonas de riesgo»
- «hay geometrías inválidas en predios, corrígelas»
- «cada tipo de camino con un color distinto», «círculos más grandes entre más habitantes»
- «ponle colores de altitud al modelo de elevación», «quiero ver los ríos en azul fuerte»
- «gráfica de barras con el total de alumnos por nivel»"""

import re

from ..core import gis_knowledge as gk
from ..core.text import normalize, parse_color
from .value_rules import context_values, find_values, root

_CUT = re.compile(r"^(?:recorta|recortame|recortar|corta|cortame|cortar|clip)\s+(?P<a>.+?)\s+(?:con|por|usando|segun|dentro de|a)\s+(?P<b>.+)$")
_SHAPE = set("la el los las del de al a forma contorno limite limites poligono silueta borde area superficie molde que ocupa solo solamente "
             "por favor mascara como territorio".split())
_CROSS = re.compile(r"^(?:cruza|cruzame|cruzar|intersecta|intersectar|interseca|intersecar|sobrepon|superpon)\s+(?:la capa (?:de )?|las capas (?:de )?)?(?P<a>.+?)\s+"
                    r"(?:con|y|sobre)\s+(?P<b>.+?)(?:\s+(?:para que|de forma que|de modo que|y que|a fin de)\b.*)?$")
_BROKEN = re.compile(r"\bgeometr\w+ (?:in|no )valid\w*|\bgeometr\w+ (?:con errores|danad\w+|rot[ao]s?|mal)\b|\binvalid\w+ geometr\w+")
_REPAIR = re.compile(r"\b(?:corri[gj]\w*|corregi\w*|repar\w*|arregl\w*|compon\w*)\b")
_EACH = re.compile(r"\bcada\s+(?P<f>[a-z_]+)\b.*\b(?:colou?r(?:es)?)\s+(?:distint|diferent|propio)\w*|"
                   r"\bcada\s+(?P<g>[a-z_]+)\b.*\b(?:distint|diferent)\w*\s+colou?r")
_BIGGER = re.compile(r"\b(?:mas (?P<what>grandes?|grues[oa]s?)|mayor(?:es)? tamano|tamano mayor)\s+(?:entre|mientras|cuanto|conforme|segun)\s+(?:mas|mayor)\s+"
                     r"(?P<f>[a-z_ ]+?)(?:\s+(?:tengan?|haya|sea|sean|tienen))?$")
_HEIGHT = re.compile(r"\b(?:colores?|rampa|tintas|pint\w+|colore\w+)\b.*\b(?:altitud\w*|altura\w*|elevacion\w*|hipsometric\w*|relieve)\b")
_CHART = re.compile(r"\b(?:grafic\w+|diagrama|pastel|barras)\b.*?\b(?:el |la |del |de |con )*(?P<agg>total|suma|promedio|media|maximo|minimo)\s+(?:de )?"
                    r"(?:las? |los? |el )?(?P<v>[a-z_ ]+?)\s+(?:por|segun|en|de)\s+(?:cada )?(?P<c>[a-z_ ]+)$")
_SEE = re.compile(r"^(?:quiero (?:ver )?|quisiera (?:ver )?|pon(?:me)? |deja |necesito |que se vean? |ver )(?:la |el |los |las )?(?:la capa (?:de )?)?(?P<a>.+?)\s+(?:en|de|con)\s+(?:color )?"
                  r"(?P<c>[a-z]+(?: [a-z]+)?)$")


def _plan(message, tool, args):
    return "plan", {"message": message, "steps": [{"tool": tool, "args": args}]}


def _only(phrase, layers):
    """La capa que nombra una frase COMPLETA («el modelo de elevación»); None si dice algo más que no es la capa."""
    named = gk.mentioned_layers(phrase, layers)
    if len(named) != 1:
        return None
    tokens = {root(t) for t in re.findall(r"[a-z0-9]+", normalize(named[0]["name"]))}
    extra = [w for w in re.findall(r"[a-z0-9]+", phrase) if root(w) not in tokens and w not in _SHAPE and w not in ("capa", "mi", "mis")]
    return None if extra else named[0]


def _field(phrase, fields, layer, numeric=None):
    from .lab_rules import field_in
    phrase = re.sub(r"^(?:el|la|los|las|su|sus|cada)\s+", "", phrase.strip())
    pool = [(f, t) for f, t in fields if numeric is None or gk.is_numeric_type(t) == numeric]
    return gk.field_for(pool, phrase) or field_in(phrase, pool, layer["name"]) or (gk.concept_field(pool, phrase) if numeric else None)


def _clip_with_value(q, layers, values):
    m = _CUT.match(q)
    if not m:
        return None
    target = _only(m.group("a"), layers)
    if target is None:
        return None
    words, found = re.findall(r"[^\W_]+", m.group("b")), []
    for poly in (l for l in layers if l["kind"] == "polygon" and l["id"] != target["id"]):
        hits = find_values(words, values.get(poly["id"], {}))
        if not hits or len(hits) != 1:
            continue
        _f, value, a, b = hits[0]
        tokens = {root(t) for t in re.findall(r"[a-z0-9]+", normalize(poly["name"]))}
        if all(i in range(a, b) or w in _SHAPE or root(w) in tokens for i, w in enumerate(words)):
            found.append((poly, value))
    if len(found) != 1:
        return None
    poly, value = found[0]
    return _plan("Recorto «%s» con «%s» de «%s»." % (target["name"], value, poly["name"]), "clip_layer",
                 {"layer": target["id"], "mask": poly["id"], "where": value})


def ops_intent(text, n, context=None):  # noqa: C901 - una rama por operación
    if not context:
        return None
    q = " ".join(re.sub(r"[¿?¡!.;:]+(?=\s|$)|[¿¡]", " ", n).split())
    q = re.sub(r"^(?:oye |owen |por favor |ahora )+|\s+por favor$", "", q)
    layers = gk.context_layers(context)
    vectors = [l for l in layers if l["kind"] in ("point", "line", "polygon")]
    fields = gk.context_fields(context)
    done = _clip_with_value(q, layers, context_values(context))
    if done:
        return done
    m = _CROSS.match(q)
    if m:
        a, b = _only(m.group("a"), vectors), _only(m.group("b"), vectors)
        if a and b and a is not b and "polygon" in (a["kind"], b["kind"]):
            if a["kind"] == "polygon" and b["kind"] != "polygon":
                a, b = b, a
            return _plan("Cruzo «%s» con «%s»: cada pedazo queda con los datos de las dos." % (a["name"], b["name"]), "intersect_layers",
                         {"layer": a["id"], "overlay": b["id"]})
    if _BROKEN.search(q) and _REPAIR.search(q):
        named = gk.mentioned_layers(q, vectors)
        if len(named) == 1:
            return "plan", {"message": "Reparo las geometrías de «%s» en una capa nueva." % named[0]["name"], "steps": [
                {"tool": "run_processing", "args": {"algorithm": "native:fixgeometries", "parameters": {"INPUT": named[0]["id"]},
                                                    "output_name": "%s (geometrías reparadas)" % named[0]["name"]}}]}
    if re.search(r"\b(?:layout|leyenda|composicion|atlas)\b", q):
        return None
    m = _EACH.search(q)
    if m:
        named = gk.mentioned_layers(q, vectors)
        if len(named) == 1:
            field = _field(m.group("f") or m.group("g"), [(f, t) for f, t in fields.get(named[0]["id"], []) if normalize(f) != "fid"], named[0])
            if field:
                return _plan("Pinto «%s» con un color por cada valor de %s." % (named[0]["name"], field), "set_categorized_style",
                             {"layer": named[0]["id"], "field": field})
    m = _BIGGER.search(q)
    if m:
        named = [l for l in gk.mentioned_layers(q[:m.start()], vectors) if l["kind"] in ("point", "line")]
        field = _field(m.group("f"), fields.get(named[0]["id"], []), named[0], True) if len(named) == 1 else None
        if field:
            return _plan("Doy a «%s» un tamaño según %s." % (named[0]["name"], field), "set_proportional_symbols",
                         {"layer": named[0]["id"], "field": field})
    if _HEIGHT.search(q) and not re.search(r"\b(?:curvas?|clases|sombre\w*|3d|mapa)\b", q):
        rasters = [l for l in gk.mentioned_layers(q, layers) if l["kind"] == "raster"]
        if len(rasters) == 1 and gk.context_bands(context).get(rasters[0]["id"], 1) == 1:
            return _plan("Pinto «%s» con colores según la altitud." % rasters[0]["name"], "set_raster_style",
                         {"layer": rasters[0]["id"], "ramp": "terreno", "classes": 10})
    m = _CHART.search(q)
    if m:
        for layer in gk.mentioned_layers(q, vectors) or vectors:
            own = fields.get(layer["id"], [])
            value, cat = _field(m.group("v"), own, layer, True), _field(m.group("c"), own, layer, False)
            if cat and re.match(r"cve|clave|cv_|id|code|cod", normalize(cat)) and not re.search(r"clave|codigo", m.group("c")):
                cat = next((f for f, _t in own if re.match(r"nom|name", normalize(f))), cat)      # «por municipio»: su nombre, no su clave
            if value and cat:
                agg = {"total": "suma", "media": "promedio"}.get(m.group("agg"), m.group("agg"))
                kind = "pastel" if "pastel" in q else "barras"
                return _plan("Grafico %s de %s por %s." % (agg, value, cat), "make_chart",
                             {"layer": layer["id"], "kind": kind, "category_field": cat, "value_field": value, "aggregate": agg})
    m = _SEE.match(q)
    if m and parse_color(m.group("c")):
        layer = _only(m.group("a"), vectors)
        if layer:
            return _plan("Pinto «%s» de %s." % (layer["name"], m.group("c")), "set_layer_color", {"layer": layer["id"], "color": m.group("c")})
    return None
