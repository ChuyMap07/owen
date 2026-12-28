"""Análisis enlazados con las capas y los campos declarados por el proyecto."""
import re

from ..core.gis_knowledge import is_numeric_type
from ..core.text import normalize
from .value_rules import context_values

_SHARE = re.compile(
    r"(?:que|cual) (.+?) (?:tiene|presenta|cuenta con) (?:el )?(mayor|menor) "
    r"(?:porcentaje|proporcion) (?:de (?:su )?(?:territorio|superficie|area) )?(?:con|de|ocupad[oa] por) (.+)")
_AREA = re.compile(
    r"(?:(?:dame|genera|crea|muestra|quiero|calcula) )?(?:(?:una |la )?tabla (?:con |de )?)?"
    r"(?:la |el )?(?:superficie|area|hectareas) (?:de )?(.+?) (?:de cada|en cada|por cada|por) (.+)")
_RATE = re.compile(
    r"(?:(?:quiero )?ver en colores|muestra en colores|pinta|colorea|representa en colores|mapea) "
    r"(?:cuant[oa]s |los |las )?([\w]+) (?:hay )?por (?:cada )?(mil|1000|100|cien|10000|100000) "
    r"habitantes (?:en cada|por cada|por|en) (.+?)(?: (?:en|de) ((?:19|20)\d\d))?")
_COMPARE = re.compile(
    r"(?:compara|contrasta) (?:la |el |las |los )?(\w+) de (.+?) (?:con|contra) (\w+) de (?:la )?tabla (?:del? )?(.+?)"
    r"(?:,? y (?:dime|muestra|lista|marca) (?:en )?(?:cuales|donde|los que) (?:no coinciden?|difieren|son distintos))")
_SITE = re.compile(
    r"(?:(?:busco |quiero saber )?donde (?:poner|ubicar|instalar|construir) (?:una? )?([\w ]+?)(?: nuev[oa])?[:,] |"
    r"(?:busca|identifica|extrae|encuentra) )?(?:las )?(?:zonas|areas|sitios) (.+)")
_RANGE = re.compile(r"a (mas|menos) de (\d+(?:[.,]\d{1,2})?)\s*(km|kilometros?|m|metros?) (?:de|del) (.+)")
_UNKNOWN = "Indica una sola capa por condición. Comprueba los nombres, los campos y los valores del proyecto."
_CRS = "Para este análisis necesito que ambas capas tengan el mismo SRC conocido."
_COPY = "{paso-1.1}"
_RESULT = "{paso-2.1}"


def _one(items):
    return items[0] if len(items) == 1 else None


def _literal(value):
    return "'" + value.replace("\\", "\\\\").replace("'", "''") + "'"


def _column(field):
    return '"' + field.replace('"', '""') + '"'


def _layers(name, layers, kind=None):
    name = re.sub(r"^(?:una?|la|el|los|las) ", "", name)
    forms = {name, name + ("s" if name[-1:] in "aeiou" else "es")}
    return [l for l in layers if normalize(l["name"]) in forms and (not kind or l["kind"] == kind)]


def _category(value, layers, fields, context, exclude=None):
    value = {"agricola": "agricultura", "forestal": "bosque"}.get(value, value)
    values = context_values(context)
    found = []
    for layer in layers:
        if layer["kind"] != "polygon" or layer == exclude:
            continue
        for field, _ in fields.get(layer["id"], []):
            for item in values.get(layer["id"], {}).get(field, []):
                if normalize(item) == value:
                    found.append((layer, field, item))
    return _one(found)


def _common_crs(context, *layers):
    codes = set()
    for layer in layers:
        m = re.search(r"^-.+? \[id=" + re.escape(layer["id"]) + r"\] vector/\w+, SRC (EPSG:\d+),", context, re.M)
        if not m:
            return None
        codes.add(m[1])
    return next(iter(codes)) if len(codes) == 1 else None


def _population(columns, year):
    choices = [(m[1], name) for name, typ in columns if is_numeric_type(typ)
               for m in [re.fullmatch(r"(?:pob|poblacion|pobtot|pob_total)_?((?:19|20)\d\d)?", normalize(name))] if m]
    if year:
        choices = [pair for pair in choices if pair[0] == year]
    if len(choices) > 1 and all(y for y, _ in choices):
        latest = max(y for y, _ in choices)
        choices = [pair for pair in choices if pair[0] == latest]
    return _one([name for _, name in choices])


def _computed(layer, name, formula, last, fields, message):
    if any(normalize(c) == name for c, _ in fields.get(layer["id"], [])):
        return "ask_info", {"message": _UNKNOWN}
    steps = [("duplicate_layer", dict(layer=layer["id"], new_name=layer["name"] + " · " + name)),
             ("add_calculated_field", dict(layer=_COPY, name=name, expression=formula)), last]
    return _plan(message, steps)


def _plan(message, steps):
    return "plan", {"message": message, "steps": [dict(tool=k, args=v) for k, v in steps]}


def _cover(zone, value, order, layers, fields, context):
    target = _one(_layers(zone, layers, "polygon"))
    category = _category(value, layers, fields, context, target)
    if not target or not category:
        return None
    source, field, item = category
    crs = _common_crs(context, target, source)
    if not crs:
        return "ask_info", {"message": _CRS}
    # Recortar por polígono y unir las partes evita duplicar las áreas solapadas de la misma categoría.
    regions = ("aggregate(%s, 'collect', make_valid($geometry), filter:=attribute(@feature,%s) = %s "
               "AND intersects(make_valid($geometry),make_valid(geometry(@parent))))" %
               (_literal(source["id"]), _literal(field), _literal(item)))
    # El contacto por un lado puede añadir líneas a la intersección. Medir sólo la parte poligonal.
    cut = "buffer(intersection(make_valid($geometry),buffer(@partes,0)),0)"
    def area(geom):
        return "area(transform(%s,'%s','EPSG:6933'))" % (geom, crs)
    name = "cobertura_pct" if order else "cobertura_ha"
    value = ("100.0 * %s / nullif(%s,0)" % (area(cut), area("make_valid($geometry)"))
             if order else area(cut) + " / 10000.0")
    formula = ("with_variable('partes',%s,CASE WHEN $geometry IS NULL OR area(make_valid($geometry))=0 THEN NULL "
               "WHEN coalesce(area(@partes),0)=0 OR coalesce(area(%s),0)=0 THEN 0.0 ELSE %s END)" %
               (regions, cut, value))
    last = ("query_features", dict(layer=_RESULT, order_by=name, descending=order != "menor", limit=1 if order else 50))
    msg = ("Calculo el porcentaje que ocupa «%s» en cada zona y ordeno los resultados." if order else
           "Calculo la superficie de «%s» en hectáreas por zona y muestro hasta 50 filas.")
    return _computed(target, name, formula, last, fields, msg % item)


def _rate(match, layers, fields, context):
    quantity, base, zone, year = match.groups()
    target = _one(_layers(zone, layers, "polygon"))
    value = _one([(l, c) for l in layers if l["kind"] == "point" for c, t in fields.get(l["id"], [])
                  if normalize(c) == quantity and is_numeric_type(t)])
    if not target or not value:
        return None
    source, column = value
    population = _population(fields.get(target["id"], []), year)
    if not population:
        return None
    if not _common_crs(context, target, source):
        return "ask_info", {"message": _CRS}
    base = {"mil": "1000", "cien": "100"}.get(base, base)
    name = "tasa_" + base
    total = ("aggregate(%s,'sum',attribute(@feature,%s),filter:=contains(make_valid(geometry(@parent)),$geometry))"
             % (_literal(source["id"]), _literal(column)))
    formula = "CASE WHEN %s > 0 THEN %s.0 * coalesce(%s,0) / %s END" % (
        _column(population), base, total, _column(population))
    return _computed(target, name, formula, ("set_graduated_style", dict(layer=_RESULT, field=name)),
                     fields, "Sumo «%s» por zona y coloreo la tasa por %s habitantes usando «%s»." %
                     (column, base, population))


def _compare(match, layers, fields):
    left, objects, right, table = match.groups()
    source = _one(_layers(objects, layers))
    candidates = [l for l in layers if l["kind"] == "table" and table in normalize(l["name"]).replace("_", " ").split()]
    other = _one(_layers(table, layers, "table") or candidates)
    if not source or not other or source == other:
        return None
    a, b = [fields.get(l["id"], []) for l in (source, other)]
    col = _one([c for c, t in a if normalize(c) == left and is_numeric_type(t)])
    ref = _one([c for c, t in b if normalize(c) == right and is_numeric_type(t)])
    def key(columns):
        return _one([c for c, _ in columns if re.fullmatch(r"(?:clave|cve|codigo)(?:_\w+)?|cvegeo", normalize(c))])
    ka, kb = key(a), key(b)
    if not (col and ref and ka and kb):
        return None
    values = ("aggregate(%s,'array_agg',attribute(@feature,%s),filter:="
              "to_string(attribute(@feature,%s))=to_string(attribute(@parent,%s)))" %
              (_literal(other["id"]), _literal(ref), _literal(kb), _literal(ka)))
    formula = "with_variable('datos',%s,CASE WHEN array_length(@datos)=1 THEN array_first(@datos) END)" % values
    name = "valor_tabla"
    show = [ka] + [c for c, _ in a if normalize(c) == "nombre"] + [col, name]
    last = ("query_features", dict(layer=_RESULT, expression='%s <> "valor_tabla"' % _column(col), fields=show, limit=50))
    return _computed(source, name, formula, last, fields,
                     "Comparo por «%s» y «%s». Omito nulos y claves sin una coincidencia única en la tabla." % (ka, kb))


def _site(match, layers, fields, context):
    subject, text = match.groups()
    parts = re.split(r",? y |, ", text)
    if not any(p.startswith("a mas de ") for p in parts) or not any(p.startswith("a menos de ") for p in parts):
        return None
    buffers, excluded = {}, []
    for part in parts:
        m = _RANGE.fullmatch(part)
        if m and m[1] not in buffers:
            ref = m[4]
            if subject and ref in ("las que ya existen", "los que ya existen", "las existentes", "los existentes"):
                ref = subject
            layer = _one(_layers(ref, layers))
            distance = float(m[2].replace(",", "."))
            if not layer or layer["kind"] not in ("point", "line", "polygon") or not 0 < distance < float("inf"):
                return None
            buffers[m[1]] = dict(layer=layer["id"], distance=distance,
                                 unit="km" if m[3].startswith("k") else "m", dissolve=True)
            continue
        ex = re.fullmatch(r"(?:(?:que )?no sean?|excluye|sin|excepto) (.+)", part)
        choice = _category(ex[1], layers, fields, context) if ex else None
        if not choice or excluded:
            return None
        excluded.append(choice)
    if len(buffers) != 2 or buffers["mas"]["layer"] == buffers["menos"]["layer"]:
        return None
    steps = [("buffer_layer", buffers["menos"]), ("buffer_layer", buffers["mas"]),
             ("difference_layers", dict(layer=_RESULT, overlay=_COPY))]
    if excluded:
        layer, field, item = excluded[0]
        steps += [("extract_to_new_layer", dict(layer=layer["id"], field=field, values=[item])),
                  ("fix_topology", dict(layer=_COPY, overlaps=False, duplicates=False)),
                  ("difference_layers", dict(layer="{paso-3.1}", overlay=_COPY))]
    return _plan("Delimito el área cercana, resto las exclusiones y dejo una capa de zonas candidatas sin límite administrativo.", steps)


def zones(n, layers, fields, context):
    n = n.strip("¿?¡!. ")
    share, area = _SHARE.fullmatch(n), _AREA.fullmatch(n)
    rate, compare, site = _RATE.fullmatch(n), _COMPARE.fullmatch(n), _SITE.fullmatch(n)
    if share:
        result = _cover(share[1], share[3], share[2], layers, fields, context)
    elif area:
        result = _cover(area[2], area[1], None, layers, fields, context)
        if not result:
            return None  # Puede ser el área geométrica simple de una sola capa.
    elif rate:
        result = _rate(rate, layers, fields, context)
    elif compare:
        result = _compare(compare, layers, fields)
    elif site and "a mas de " in site[2] and "a menos de " in site[2]:
        result = _site(site, layers, fields, context)
    else:
        return None
    return result or ("ask_info", {"message": _UNKNOWN})
