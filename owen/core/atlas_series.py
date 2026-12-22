"""Mapas en serie y dashboards con el atlas de QGIS (2.56.0): páginas, medidas, campos y gráficas. Puro, sin QGIS.

Las gráficas son imágenes SVG que arma una expresión de QGIS (`'base64:' || to_base64(…)`): se dibujan solas en cada
página del atlas, leen los datos de la capa en ese momento, no dejan archivos sueltos y se ven igual en otra computadora
aunque no tenga Owen. `tools/atlas_series_tools.py` las coloca en el layout.
"""

import math
import re

from .text import normalize

MAX_ROWS = 10


def q(field):
    """Campo entre comillas dobles para una expresión."""
    return '"%s"' % str(field).replace('"', '""')


def s(text):
    """Texto entre comillas simples para una expresión."""
    return "'%s'" % str(text).replace("\\", "\\\\").replace("'", "''").replace("\n", "\\n")


# --------------------------------------------------------------------------------------------------------- páginas
def template(text, fields, name_field=None, numbers=None, lang="es"):
    """«Municipio de {nombre}» → «Municipio de [% "NOMGEO" %]». Las llaves aceptan un campo o «nombre»/«name».
    `numbers` = {campo numérico: decimales}: esos salen con miles separados."""
    known = {normalize(f): f for f in fields}

    def swap(m):
        key = normalize(m.group(1))
        field = known.get(key)
        if field is None and key in ("nombre", "name", "nome", "nom", "titulo", "pagina") and name_field:
            field = name_field
        if field in (numbers or {}):
            return "[%% %s %%]" % number_expression(q(field), numbers[field], lang)
        return "[%% %s %%]" % q(field) if field else m.group(0)
    return re.sub(r"\{\s*([^{}]+?)\s*\}", swap, str(text))


def fill(text, fields, values, name_field=None):
    """La misma plantilla ya con los valores de una página (para medir el título más largo)."""
    known = {normalize(f): f for f in fields}

    def swap(m):
        key = normalize(m.group(1))
        field = known.get(key) or (name_field if key in ("nombre", "name", "nome", "nom", "titulo", "pagina") else None)
        return str(values.get(field, "")) if field else m.group(0)
    return re.sub(r"\{\s*([^{}]+?)\s*\}", swap, str(text))


def match_names(wanted, existing):
    """(encontrados tal como están en la capa, los que no aparecen) sin fijarse en acentos ni mayúsculas."""
    index = {}
    for name in existing:
        index.setdefault(normalize(str(name)), []).append(name)
    found, missing = [], []
    for w in wanted:
        n = normalize(str(w))
        hits = index.get(n) or [x for key, names in index.items() if len(n) >= 4 and n in key for x in names]
        if hits:
            found.extend(x for x in hits if x not in found)
        else:
            missing.append(str(w))
    return found, missing


def grid_shape(count, width, height, aspect):
    """(filas, columnas) para cubrir un área con unas `count` hojas de proporción `aspect` (ancho/alto)."""
    count = max(1, int(count))
    best = None
    for rows in range(1, count + 1):
        cols = max(1, int(math.ceil(count / float(rows))))
        w = max(width / cols, height / rows * aspect)       # ancho de hoja que cubre todo
        waste = rows * cols * w * w / aspect
        key = (waste, abs(rows * cols - count))
        if best is None or key < best[0]:
            best = (key, rows, cols)
    return best[1], best[2]


def grid_cells(bounds, cell_w, cell_h):
    """[(nombre, fila, columna, (x0, y0, x1, y1))] de arriba a abajo; la cuadrícula queda centrada en el área."""
    x0, y0, x1, y1 = bounds
    cols = max(1, int(math.ceil((x1 - x0) / cell_w - 1e-6)))
    rows = max(1, int(math.ceil((y1 - y0) / cell_h - 1e-6)))
    ox = (x0 + x1) / 2.0 - cols * cell_w / 2.0
    oy = (y0 + y1) / 2.0 + rows * cell_h / 2.0
    out = []
    for r in range(rows):
        for c in range(cols):
            out.append(("%s%d" % (letters(r), c + 1), r, c, (ox + c * cell_w, oy - (r + 1) * cell_h,
                                                              ox + (c + 1) * cell_w, oy - r * cell_h)))
    return out


def letters(i):
    """0 → A, 25 → Z, 26 → AA."""
    out = ""
    i += 1
    while i:
        i, rest = divmod(i - 1, 26)
        out = chr(65 + rest) + out
    return out


def file_name(text, used=None, limit=80):
    """Nombre de archivo limpio y que no se repite: «San José/Iturbide» → «San José Iturbide»."""
    base = re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(text or ""))).strip(" .")[:limit].strip() or "pagina"
    if used is None:
        return base
    name, i = base, 2
    while name.lower() in used:
        name, i = "%s (%d)" % (base, i), i + 1
    used.add(name.lower())
    return name


_NICE = (1, 1.1, 1.25, 1.4, 1.5, 1.6, 1.8, 2, 2.25, 2.5, 3, 3.5, 4, 4.5, 5, 6, 7, 7.5, 8, 9, 10)


def frame_geometry(src, target):
    """Geometría que encuadra la página, en el SRC del mapa: la parte principal y las que están cerca. Las islas muy lejanas
    (Revillagigedo en Manzanillo, Colima) no alejan el mapa hasta que no se vea nada."""
    return ("with_variable('o', transform(@atlas_geometry, %s, %s), if(coalesce(num_geometries(@o), 1) < 2, @o, "
            "with_variable('b', array_first(array_sort(array_foreach(generate_series(1, num_geometries(@o)), "
            "area(geometry_n(@o, @element))), false)), with_variable('m', array_first(array_filter(array_foreach("
            "generate_series(1, num_geometries(@o)), geometry_n(@o, @element)), area(@element) >= @b * 0.999999)), "
            "collect_geometries(array_filter(array_foreach(generate_series(1, num_geometries(@o)), geometry_n(@o, @element)), "
            "area(@element) >= @b * 0.35 or distance(@element, @m) <= if(area(@element) >= @b * 0.1, 5, 0.3) * "
            "max(bounds_width(@m), bounds_height(@m))))))))"
            % (src, target))


def _near_parts(boxes):
    """Los rectángulos de las partes que no son chicas y lejanas a la mayor."""
    big, (x0, y0, x1, y1) = max(boxes, key=lambda b: b[0])
    size = max(x1 - x0, y1 - y0)
    # isla Socorro es la sexta parte de Tecomán, pero está a 700 km: una parte mediana se queda si no está lejísimos
    return [b for a, b in boxes if a >= big * 0.35 or
            max(b[0] - x1, x0 - b[2], b[1] - y1, y0 - b[3]) <= (5 if a >= big * 0.1 else 0.3) * size]


def far_parts(boxes):
    """¿Hay partes chicas y lejanas que convenga dejar fuera del encuadre? `boxes` = [(área, (x0, y0, x1, y1))]."""
    return len(boxes) > 1 and len(_near_parts(boxes)) < len(boxes)


def main_extent(features):
    """Rectángulo de todas las entidades sin sus partes chicas y lejanas: las islas Revillagigedo son de Manzanillo, pero
    con ellas el mapa de ubicación de Colima sería casi puro mar. `features` = [boxes de cada entidad] o None si no hay."""
    near = [b for boxes in features if boxes for b in _near_parts(boxes)]
    if not near:
        return None
    return min(b[0] for b in near), min(b[1] for b in near), max(b[2] for b in near), max(b[3] for b in near)


def bar_expression(scale, width_mm, unit_m=1000.0):
    """Lo que mide la barra de escala, en sus unidades: el 1, 2 o 5 seguido de ceros más grande que cabe en `width_mm`.
    `scale` es la expresión con la escala de la página."""
    return ("with_variable('m', (%s) * %.6f, with_variable('e', 10 ^ floor(log10(@m) + 1e-9), "
            "@e * if(@m >= 5 * @e, 5, if(@m >= 2 * @e, 2, 1))))" % (scale, width_mm / 1000.0 / unit_m))


def scale_expression(width_mm, height_mm, src, target, minimum=500, margin=1.12, geometry=None):
    """Escala redonda en la que cabe la entidad de cada página. `src` y `target` son expresiones con el SRC."""
    return ("with_variable('g', {geom}, with_variable('d', max({minimum}, {margin} * 1000 "
            "* max((x_max(@g) - x_min(@g)) / {w:.4f}, (y_max(@g) - y_min(@g)) / {h:.4f})), "
            "with_variable('p', 10 ^ floor(log10(@d)), @p * array_first(array_filter(array({nice}), "
            "@element * @p >= @d * 0.999)))))").format(
                geom=geometry or "transform(@atlas_geometry, %s, %s)" % (src, target), minimum=repr(float(minimum)),
                margin=margin, w=width_mm, h=height_mm, nice=", ".join("%g" % x for x in _NICE))


def page_crs_expression(src):
    """SRC de cada página en mapas de todo un país: la zona UTM del centro de la entidad."""
    return ("with_variable('c', transform(centroid(@atlas_geometry), %s, 'EPSG:4326'), 'EPSG:' || to_string(if(y(@c) < 0, "
            "32700, 32600) + min(60, floor((x(@c) + 180) / 6) + 1)))" % src)


# ---------------------------------------------------------------------------------------------------------- campos
_CODE = re.compile(r"^(?:cve\w*|clave\w*|codigo\w*|cod\w{0,4}|id|id_\w+|\w+_id|fid\w*|gid|objectid\w*|ogc_fid|shape_\w+|st_\w+|"
                   r"oid|geoid|ageb|loc|mun|ent|entidad|cp|codpost\w*|anio|ano|year|fecha\w*|date|mes|dia|lat\w*|lon\w*|"
                   r"x|y|xcoord|ycoord|coord\w*|altitud|orden|order|num|numero|perimet\w*|bivariado|zona|fila|columna|"
                   r"objectid_?\d*|\w*rank\w*|\w+num|\w*zoom\w*|natscale|\w*_?id_?\w{0,3}|telefono|tel|phone|index|indice|rango)$")
_AREA = re.compile(r"^(?:area\w*|superficie\w*|sup_\w+|hectareas|has|km2|area_km2)$")
_FIRST = (r"^pob(?:_?tot\w*|lacion\w*)?(?:_?(?:19|20)\d\d)?$|^pop\w*$|^population$|^habitantes$|^total\w*$", r"viv|hogar|house|dwell|menage|domicil",
          r"^pct|porc|tasa|rate|percent", r"dens", r"grad?o|escolar|school|ingreso|income|pib|gdp|produc|venta|sales")


def numeric_fields(fields):
    """Los campos numéricos que sí son un dato (no claves, coordenadas ni fechas), del más al menos importante.
    `fields` = [(nombre, etiqueta, es_numérico)]."""
    pool = [(name, label or name) for name, label, numeric in fields if numeric and not _CODE.match(normalize(name))]

    def rank(item):
        n, label = normalize(item[0]), normalize(item[1])
        for i, rx in enumerate(_FIRST):
            if re.search(rx, n) or re.search(rx, label):
                return i
        return 9 if _AREA.match(n) else 8
    order = {name: i for i, (name, _l) in enumerate(pool)}
    return [name for name, _l in sorted(pool, key=lambda it: (rank(it), order[it[0]]))]


def year_series(fields, least=3):
    """[(tema, [(año, campo)…])] con 3 o más años (o los que pida «least»): «pob_2000, pob_2010, pob_2020» → («pob», …)."""
    groups = {}
    for name, label, numeric in fields:
        if not numeric:
            continue
        m = re.search(r"(?<!\d)((?:18|19|20)\d\d)(?!\d)", name) or re.search(r"(?<!\d)((?:18|19|20)\d\d)(?!\d)", label or "")
        if not m:
            continue
        src = name if m.group(1) in name else label
        base = re.sub(r"[\s_\-.]+", " ", src.replace(m.group(1), " ", 1)).strip()
        groups.setdefault(normalize(base), (base, []))[1].append((int(m.group(1)), name))
    out = [(base, sorted(items)) for base, items in groups.values() if len({y for y, _f in items}) >= least]
    return sorted(out, key=lambda g: -len(g[1]))


_PARTS = (
    ("sexo", ((r"^(?:pobfem|mujeres|fem\w*|women|female|mulheres|femmes)$"), (r"^(?:pobmas|hombres|masc\w*|men|male|homens|hommes)$"))),
    ("edad", (r"^pob_?0_?14$", r"^pob_?15_?64$", r"^pob_?65_?\w*$")),
)


def parts_of_whole(fields):
    """(tema, [campos]) que juntos son un total conocido (sexo, grupos de edad); None si no hay."""
    names = [name for name, _l, numeric in fields if numeric]
    for key, wanted in _PARTS:
        found = [next((n for n in names if re.match(rx, normalize(n))), None) for rx in wanted]
        if all(found):
            return key, found
    return None


def value_kind(name, label=""):
    """total | pct | mean: un total se puede sumar; un porcentaje, una tasa o un promedio, no."""
    n = normalize("%s %s" % (name, label or "")).replace("_", " ")
    if re.search(r"^pct|%|\bporcentaje\b|\bpercent\w*\b|\bporc\b", n):
        return "pct"
    if re.search(r"\b(?:dens\w*|promedio|media|mean|average|tasa|rate|grad?o|graproes|prom|indice|index|edad mediana|per capita|"
                 r"mediana|median|temp\w*|precip\w*|elev\w*|altura|magnitud|profundidad|pendiente)\b", n):
        return "mean"
    return "total"


def decimals_for(values, kind="total"):
    vals = [abs(v) for v in values if v is not None and math.isfinite(v)]
    if not vals or (kind == "total" and all(float(v).is_integer() for v in vals)):
        return 0
    top = max(vals)
    return 0 if top >= 1000 else 1 if top >= 10 or kind == "pct" else 2


# --------------------------------------------------------------------------------------------------------- textos
WORDS = {
    "es": {"of": "de", "rank": "lugar", "total": "del total", "avg": "promedio", "none": "sin dato", "area": "Superficie",
           "count": "Elementos", "evolution": "Evolución de %s", "ranking": "%s: los más altos", "compare": "Comparación",
           "sexo": "Población por sexo", "edad": "Población por edad", "by": "%s por %s", "table": "Datos", "sum": "Suma",
           "range": "de %s a %s", "color": "Color del mapa", "page": "página", "inside": "dentro", "top": "%s: los principales",
           "other": "Otros", "main": "Resumen", "length": "Longitud de %s", "km": "Longitud (km)"},
    "en": {"of": "of", "rank": "rank", "total": "of the total", "avg": "average", "none": "no data", "area": "Area",
           "count": "Features", "evolution": "Trend of %s", "ranking": "%s: highest values", "compare": "Comparison",
           "sexo": "Population by sex", "edad": "Population by age", "by": "%s by %s", "table": "Data", "sum": "Sum",
           "range": "from %s to %s", "color": "Map color", "page": "page", "inside": "inside", "top": "%s: main ones",
           "other": "Other", "main": "Summary", "length": "Length of %s", "km": "Length (km)"},
    "pt": {"of": "de", "rank": "lugar", "total": "do total", "avg": "média", "none": "sem dado", "area": "Área",
           "count": "Elementos", "evolution": "Evolução de %s", "ranking": "%s: os mais altos", "compare": "Comparação",
           "sexo": "População por sexo", "edad": "População por idade", "by": "%s por %s", "table": "Dados", "sum": "Soma",
           "range": "de %s a %s", "color": "Cor do mapa", "page": "página", "inside": "dentro", "top": "%s: os principais",
           "other": "Outros", "main": "Resumo", "length": "Comprimento de %s", "km": "Comprimento (km)"},
    "fr": {"of": "sur", "rank": "rang", "total": "du total", "avg": "moyenne", "none": "sans donnée", "area": "Superficie",
           "count": "Éléments", "evolution": "Évolution de %s", "ranking": "%s : les plus élevés", "compare": "Comparaison",
           "sexo": "Population par sexe", "edad": "Population par âge", "by": "%s par %s", "table": "Données", "sum": "Somme",
           "range": "de %s à %s", "color": "Couleur de la carte", "page": "page", "inside": "à l’intérieur",
           "top": "%s : les principaux", "other": "Autres", "main": "Résumé", "length": "Longueur de %s", "km": "Longueur (km)"},
}


def words(lang):
    return WORDS.get(lang or "es", WORDS["es"])


def number_expression(value, decimals=0, lang="es", unit="", none="—"):
    """Número con miles separados según el idioma (igual en cualquier computadora); sin dato → `none`."""
    text = "format_number(@x, %d, 'en')" % decimals
    if lang in ("pt", "fr"):
        text = "replace(replace(replace(%s, ',', '~'), '.', ','), '~', '\u202f')" % text
    elif lang != "en":
        text = "replace(%s, ',', '\u202f')" % text
    if unit:
        text += " || " + s(unit)
    return "with_variable('x', %s, if(@x is null, %s, %s))" % (value, s(none), text)


# -------------------------------------------------------------------------------------------------------- gráficas
def _safe(expr):
    """Texto dentro de un SVG: sin <, > ni & sueltos."""
    return "replace(replace(replace(%s, '&', '&amp;'), '<', '&lt;'), '>', '&gt;')" % expr


def _cut(expr, chars):
    return "if(length(%s) > %d, left(%s, %d) || '…', %s)" % (expr, chars, expr, max(chars - 1, 1), expr)


def _svg(body, w, h, variables, font):
    """Expresión completa: variables → SVG → imagen. Las medidas van en décimas de milímetro. QGIS convierte en imagen lo
    que llega en base64 con el tamaño que dice el SVG: 12 puntos por milímetro son 300 ppp (en mm salía a 90)."""
    head = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %.1f %.1f" '
            'font-family="%s">' % (w * 12, h * 12, w * 10, h * 10, font))
    text = "%s || (%s) || '</svg>'" % (s(head), body)
    for name, value in reversed(variables):
        text = "with_variable('%s', %s, %s)" % (name, value, text)
    return "'base64:' || to_base64(%s)" % text


def _each(items, body, sep="''"):
    return "if(array_length(%s) = 0, '', array_to_string(array_foreach(%s, %s), %s))" % (items, items, body, sep)


def _n(expr, dec=1):
    return "to_string(round(%s, %d))" % (expr, dec)


class Look:
    """Colores y letra de las gráficas: salen del estilo del mapa."""

    def __init__(self, ink, muted, rule, accent, card, series, font, soft):
        self.ink, self.muted, self.rule, self.accent, self.card = ink, muted, rule, accent, card
        self.series, self.font, self.soft = series, font, soft


def rows_that_fit(h, k, step=7.2):
    return max(1, min(MAX_ROWS, int((h + 1.2 * k) / (step * k))))


def bars(names, values, w, h, k, look, decimals=0, lang="es", unit="", focus=None, prefix=None, rows=MAX_ROWS):
    """Barras horizontales con el nombre arriba y el valor a la derecha. `names`/`values` son expresiones de lista;
    `focus` = expresión (con @element) que dice qué fila se resalta; `prefix` = texto antes del nombre."""
    W, step = w * 10, 72.0 * k
    rows = min(rows, rows_that_fit(h, k))
    size = 27.0 * k
    chars = int((W * 0.66) / (size * 0.5))
    value = number_expression("array_get(@v, @element)", decimals, lang, unit)
    label = _safe(_cut("(%scoalesce(to_string(array_get(@n, @element)), '—'))" % (prefix + " || " if prefix else ""), chars))
    color = "if(%s, %s, %s)" % (focus, s(look.accent), s(look.soft)) if focus else s(look.accent)
    ink = "if(%s, '600', '400')" % focus if focus else "'500'"
    y = "(@element * %.1f)" % step
    bar = "if(coalesce(array_get(@v, @element), 0) <= 0, 0, max(3, array_get(@v, @element) / @m * %.1f))" % W
    body = ("'<text x=\"0\" y=\"' || {ty} || '\" font-size=\"{fs:.1f}\" font-weight=\"' || {weight} || '\" fill=\"{ink}\">' || {label} || "
            "'</text><text x=\"{W:.1f}\" y=\"' || {ty} || '\" text-anchor=\"end\" font-size=\"{fs:.1f}\" font-weight=\"' || {weight} || "
            "'\" fill=\"{ink}\">' || {value} || '</text><rect x=\"0\" y=\"' || {by} || '\" width=\"{W:.1f}\" height=\"{bh:.1f}\" "
            "rx=\"{r:.1f}\" fill=\"{rule}\"/><rect x=\"0\" y=\"' || {by} || '\" width=\"' || {bw} || '\" height=\"{bh:.1f}\" "
            "rx=\"{r:.1f}\" fill=\"' || {color} || '\"/>'").format(
                ty=_n("%s + %.1f" % (y, 26.0 * k)), by=_n("%s + %.1f" % (y, 37.0 * k)), fs=size, ink=look.ink, label=label,
                value=value, W=W, bh=13.0 * k, r=6.5 * k, rule=look.rule, bw=_n(bar), color=color, weight=ink)
    items = "if(array_length(@v) = 0, array(), generate_series(0, min(array_length(@v), %d) - 1))" % rows
    return _svg(_each("@i", body), w, h, [("n", names), ("v", values), ("m", "max(coalesce(array_max(@v), 0), 0.000001)"),
                                           ("i", items)], look.font)


def line(labels, values, w, h, k, look, decimals=0, lang="es", unit=""):
    """Línea con área suave para una serie de años; valores en los extremos y en el máximo. `labels` = textos fijos."""
    W, H = w * 10, h * 10
    n = len(labels)
    fs = 26.0 * k
    left, right, top, bottom = 34.0 * k, W - 34.0 * k, 52.0 * k, H - 44.0 * k
    step = (right - left) / max(n - 1, 1)
    x = "(%.2f + @element * %.4f)" % (left, step)
    y = "(%.2f - (coalesce(array_get(@v, @element), 0) - @lo) / (@hi - @lo) * %.2f)" % (bottom, bottom - top)
    points = _each("@i", "%s || ',' || %s" % (_n(x), _n(y)), "' '")
    grid = "".join('<line x1="0" x2="%.1f" y1="%.1f" y2="%.1f" stroke="%s" stroke-width="%.1f"/>' % (
        W, yy, yy, look.rule, 2.0 * k) for yy in (top, (top + bottom) / 2.0, bottom))
    every = max(1, int(math.ceil(n * fs * 2.6 / max(W, 1.0))))
    axis = "".join('<text x="%.1f" y="%.1f" text-anchor="%s" font-size="%.1f" fill="%s">%s</text>' % (
        0 if i == 0 else W if i == n - 1 else left + i * step, H - 8.0 * k,
        "start" if i == 0 else "end" if i == n - 1 else "middle", fs * 0.95, look.muted, labels[i])
        for i in range(n) if i == n - 1 or (i % every == 0 and n - 1 - i >= every * 0.7) or i == 0)
    shown = ("if(@element in (0, %d) or array_get(@v, @element) = @top, '<text x=\"' || %s || '\" y=\"' || %s || '\" "
             "text-anchor=\"' || if(@element = 0, 'start', if(@element = %d, 'end', 'middle')) || '\" font-size=\"%.1f\" "
             "font-weight=\"600\" fill=\"%s\">' || %s || '</text>', '')" % (
                 n - 1, _n("if(@element = 0, 0, if(@element = %d, %.1f, %s))" % (n - 1, W, x)), _n("%s - %.1f" % (y, 17.0 * k)),
                 n - 1, fs, look.ink, number_expression("array_get(@v, @element)", decimals, lang, unit)))
    dots = "'<circle cx=\"' || %s || '\" cy=\"' || %s || '\" r=\"%.1f\" fill=\"%s\" stroke=\"%s\" stroke-width=\"%.1f\"/>'" % (
        _n(x), _n(y), 8.0 * k, look.accent, look.card, 4.0 * k)
    body = ("%s || '<polygon points=\"%.1f,%.1f ' || %s || ' %.1f,%.1f\" fill=\"%s\" fill-opacity=\"0.13\"/><polyline points=\"' "
            "|| %s || '\" fill=\"none\" stroke=\"%s\" stroke-width=\"%.1f\" stroke-linejoin=\"round\" stroke-linecap=\"round\"/>'"
            " || %s || %s || %s" % (s(grid), left, bottom, points, right, bottom, look.accent, points, look.accent, 7.0 * k,
                                       _each("@i", dots), _each("@i", shown), s(axis)))
    variables = [("v", values), ("top", "array_max(@v)"), ("low", "array_min(@v)"),
                 ("lo", "min(0, @low)"),      # el eje siempre empieza en cero: el área no exagera los cambios
                 ("hi", "max(@top, @lo + 0.000001)"), ("i", "array_filter(generate_series(0, %d), array_get(@v, @element) is not null)" % (n - 1))]
    return _svg(body, w, h, variables, look.font)


def donut(names, values, w, h, k, look, decimals=0, lang="es", colors=None):
    """Dona con su lista: color, nombre, porcentaje. Hasta 6 partes; `names`/`values` son expresiones de lista."""
    W, H = w * 10, h * 10
    colors = list(colors or look.series)
    side = W >= H * 1.25                          # la lista cabe a la derecha
    size = min(H, W * 0.46) if side else min(W, H * 0.58)
    r, cx = size / 2.0 - 2.0 * k, size / 2.0 if side else W / 2.0
    cy = H / 2.0 if side else size / 2.0
    inner = r * 0.62
    fs = 26.0 * k
    lx = size + 26.0 * k if side else 0.0
    room = W - lx
    row = min(54.0 * k, H / 6.0) if side else min(44.0 * k, (H - size - 12.0 * k) / 6.0)
    fs = min(fs, row * 0.72)
    palette = "array(%s)" % ", ".join(s(c) for c in colors)
    # suma de lo anterior a cada parte: ángulo inicial (en radianes, desde arriba, en el sentido del reloj)
    before = "coalesce(array_sum(array_slice(array_prepend(@v, 0), 0, @element)), 0) / @t * 6.283185307"
    after = "coalesce(array_sum(array_slice(array_prepend(@v, 0), 0, @element + 1)), 0) / @t * 6.283185307"

    def point(radius, angle):
        return "%s || ' ' || %s" % (_n("%.2f + %.2f * sin(%s)" % (cx, radius, angle), 2),
                                    _n("%.2f - %.2f * cos(%s)" % (cy, radius, angle), 2))
    arc = ("with_variable('a', {b}, with_variable('z', min({e}, @a + 6.2830), if(@z - @a < 0.0005, '', '<path d=\"M ' || {p1} || ' A "
           "{r:.2f} {r:.2f} 0 ' || if(@z - @a > 3.14159265, '1', '0') || ' 1 ' || {p2} || ' L ' || {p3} || ' A {ri:.2f} {ri:.2f} 0 ' || "
           "if(@z - @a > 3.14159265, '1', '0') || ' 0 ' || {p4} || ' Z\" fill=\"' || array_get({pal}, @element % {np}) || "
           "'\" stroke=\"{card}\" stroke-width=\"{gap:.1f}\"/>')))").format(
               b=before, e=after, p1=point(r, "@a"), p2=point(r, "@z"), p3=point(inner, "@z"), p4=point(inner, "@a"), r=r,
               ri=inner, pal=palette, np=len(colors), card=look.card, gap=5.0 * k)
    y0 = "(%.2f - array_length(@v) * %.2f + @element * %.2f)" % (H / 2.0, row / 2.0, row) if side else \
        "(%.2f + @element * %.2f)" % (size + 12.0 * k, row)
    chars = max(6, int((room - 40.0 * k - fs * 3.0) / (fs * 0.5)))
    share = number_expression("array_get(@v, @element) / @t * 100", 0, lang, " %")
    item = ("'<rect x=\"{x:.1f}\" y=\"' || {ry} || '\" width=\"{b:.1f}\" height=\"{b:.1f}\" rx=\"{rr:.1f}\" fill=\"' || "
            "array_get({pal}, @element % {np}) || '\"/><text x=\"{tx:.1f}\" y=\"' || {ty} || '\" font-size=\"{fs:.1f}\" fill=\"{ink}\">' "
            "|| {name} || '</text><text x=\"{W:.1f}\" y=\"' || {ty} || '\" text-anchor=\"end\" font-size=\"{fs:.1f}\" font-weight=\"600\" "
            "fill=\"{ink}\">' || {share} || '</text>'").format(
                x=lx, ry=_n("%s + %.2f" % (y0, row / 2.0 - fs * 0.38)), b=fs * 0.72, rr=fs * 0.2, pal=palette, np=len(colors),
                tx=lx + fs * 1.1, ty=_n("%s + %.2f" % (y0, row / 2.0 + fs * 0.27)), fs=fs, ink=look.ink,
                name=_safe(_cut("coalesce(to_string(array_get(@n, @element)), '—')", chars)), W=W, share=share)
    body = "%s || %s" % (_each("@i", arc), _each("@i", item))
    return _svg("if(coalesce(array_sum(@v), 0) <= 0, '<text x=\"0\" y=\"%.1f\" font-size=\"%.1f\" fill=\"%s\">%s</text>', %s)" % (
        40 * k, fs, look.muted, words(lang)["none"], body), w, h,
        [("n", names), ("v", "array_foreach(%s, max(coalesce(@element, 0), 0))" % values),
         ("t", "max(coalesce(array_sum(@v), 0), 0.000001)"),
         ("i", "if(array_length(@v) = 0, array(), generate_series(0, min(array_length(@v), 6) - 1))")], look.font)


def table(names, columns, w, h, k, look, lang="es", headers=("", "")):
    """Tabla: nombre y una o dos columnas de números. `columns` = [(expresión de lista, decimales, unidad)]."""
    W, step = w * 10, 56.0 * k
    size = 25.0 * k
    cols = columns[:2]
    head = 46.0 * k if any(headers) else 0.0
    rows = max(1, int((h * 10 - head) / step))
    right = [W] if len(cols) == 1 else [W * 0.76, W] if cols else []
    share = 0.7 if len(cols) == 1 else 0.48 if cols else 1.0
    chars = max(6, int(W * share / (size * 0.5)))
    y = "(%.1f + @element * %.1f)" % (head, step)
    title = ""
    if head:
        cells = [(0.0, "start", headers[0])] + [(x, "end", t) for x, t in zip(right, headers[1:])]
        widths = [chars] + [max(6, int(W * (0.28 if len(cols) == 1 else 0.25) / (size * 0.5)))] * 2
        title = "".join('<text x="%.1f" y="%.1f" text-anchor="%s" font-size="%.1f" fill="%s">%s</text>' % (
            x, 24.0 * k, a, size * 0.92, look.muted, _xml(clip(t, c))) for (x, a, t), c in zip(cells, widths) if t)
        title += '<line x1="0" x2="%.1f" y1="%.1f" y2="%.1f" stroke="%s" stroke-width="%.1f"/>' % (
            W, head - 8.0 * k, head - 8.0 * k, look.muted, 2.0 * k)
    body = "'<text x=\"0\" y=\"' || %s || '\" font-size=\"%.1f\" fill=\"%s\">' || %s || '</text>" % (
        _n("%s + %.1f" % (y, 30.0 * k)), size, look.ink, _safe(_cut("coalesce(to_string(array_get(@n, @element)), '—')", chars)))
    variables = [("n", names)]
    for j, (expr, dec, unit) in enumerate(cols):
        variables.append(("c%d" % j, expr))
        body += "<text x=\"%.1f\" y=\"' || %s || '\" text-anchor=\"end\" font-size=\"%.1f\" font-weight=\"600\" fill=\"%s\">' || %s || " \
                "'</text>" % (right[j], _n("%s + %.1f" % (y, 30.0 * k)), size, look.ink,
                              number_expression("array_get(@c%d, @element)" % j, dec, lang, unit))
    body += "<line x1=\"0\" x2=\"%.1f\" y1=\"' || %s || '\" y2=\"' || %s || '\" stroke=\"%s\" stroke-width=\"%.1f\"/>'" % (
        W, _n("%s + %.1f" % (y, 45.0 * k)), _n("%s + %.1f" % (y, 45.0 * k)), look.rule, 2.0 * k)
    variables.append(("i", "if(array_length(@n) = 0, array(), generate_series(0, min(array_length(@n), %d) - 1))" % rows))
    empty = '<text x="0" y="%.1f" font-size="%.1f" fill="%s">%s</text>' % (head + 30.0 * k, size, look.muted, words(lang)["none"])
    return _svg("%s || if(array_length(@n) = 0, %s, %s)" % (s(title), s(empty), _each("@i", body)), w, h, variables, look.font)


def clip(text, chars):
    text = str(text)
    return text if len(text) <= chars else text[:max(chars - 1, 1)].rstrip() + "…"


def _xml(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ------------------------------------------------------------------------------------------------- hoja del dashboard
def dashboard_frames(pw, ph, k, kpis, panels, legend=False):
    """Rectángulos (x, y, ancho, alto en mm): encabezado, tarjetas de cifras, mapa y hasta 4 paneles de gráficas."""
    m, gap = 9.0 * k, 4.0 * k
    w = pw - 2 * m
    out = {"title": (m, m - 1.0 * k, w * 0.8, 9.0 * k), "subtitle": (m, m + 8.6 * k, w * 0.8, 5.5 * k),
           "page": (m + w * 0.8, m + 0.6 * k, w * 0.2, 5.0 * k), "source": (m, ph - m + 1.2 * k, w * 0.68, 4.5 * k),
           "made": (m + w * 0.7, ph - m + 1.2 * k, w * 0.3, 4.5 * k)}
    top, bottom = m + 17.0 * k, ph - m - 1.5 * k
    kpis, panels = min(int(kpis), 6), min(int(panels), 4)
    wide = pw > ph * 1.05
    out["kpi"] = []
    if kpis:
        per = kpis if wide or kpis <= 3 else (kpis + 1) // 2
        rows = int(math.ceil(kpis / float(per)))
        card_h = 21.0 * k
        for i in range(kpis):
            r, c = divmod(i, per)
            count = per if r < rows - 1 or kpis % per == 0 else kpis % per
            cw = (w - gap * (count - 1)) / count
            out["kpi"].append((m + c * (cw + gap), top + r * (card_h + gap), cw, card_h))
        top += rows * (card_h + gap)
    out["panel"] = []
    area_h = bottom - top
    if wide:
        cols = 0 if not panels else 1 if panels <= 2 else 2
        map_w = w if not cols else (w - gap * cols) * (0.58 if cols == 1 else 0.44)
        out["map"] = (m, top, map_w, area_h)
        if cols:
            cw = (w - map_w - gap * cols) / cols
            for i in range(panels):
                c, r = (0, i) if cols == 1 else (i // 2, i % 2)
                count = panels if cols == 1 else 2 if c == 0 or panels == 4 else 1
                h = (area_h - gap * (count - 1)) / count
                out["panel"].append((m + map_w + gap + c * (cw + gap), top + r * (h + gap), cw, h))
    else:
        rows = 0 if not panels else 1 if panels <= 2 else 2
        share = {0: 1.0, 1: 0.62, 2: 0.48}[rows]
        map_h = (area_h - gap * rows) * share if rows else area_h
        out["map"] = (m, top, w, map_h)
        if rows:
            h = (area_h - map_h - gap * rows) / rows
            for i in range(panels):
                r, c = divmod(i, 2)
                count = 1 if panels == 1 or (panels == 3 and i == 2) else 2
                cw = (w - gap * (count - 1)) / count
                out["panel"].append((m + c * (cw + gap), top + map_h + gap + r * (h + gap), cw, h))
    return out
