"""Herramientas generales: una herramienta con un parámetro en lugar de muchas parecidas (puro, sin QGIS).

Antes había 21 herramientas sólo para fuentes de datos (descargar, cargar, ver índice, listar… repetidas por
INEGI, SGM, SMN, Marco Geoestadístico, CEM y cada país), 7 para estilos y 13 para layouts. Un modelo de 1.7B
aprende mejor UN patrón con un parámetro («fuente», «tipo», «acción») que 19 nombres parecidos, y el enrutador
acierta más con menos opciones. Cada fuente nueva es una opción más, no 4 herramientas nuevas.

Cómo convive con lo anterior (el modelo v7 se entrenó con los nombres viejos):

- Las herramientas viejas SIGUEN registradas y funcionando; las reglas las siguen usando.
- Cada herramienta general es una tabla de rutas: «download_data(source=inegi, …)» equivale a
  «download_inegi_charts(…)». `expand()` traduce el paso general al paso viejo ANTES de ejecutarlo, así que los
  títulos de los pasos, las revisiones, el modo clase y el riesgo (si pide confirmación) son los de siempre.
- `TOOL_API` decide qué ve el modelo: 1 = los nombres viejos (v7, idéntico a antes), 2 = las generales (v8+).
  El catálogo del modelo dice cuál usa (`"tool_api": 2`); sin el dato, 1.
- `to_general()` hace lo inverso (viejo → general): lo usa el generador de datos de entrenamiento para la v8.
"""

API_LEGACY = 1
API_GENERAL = 2
# API de los datos de entrenamiento que se generan (lo fija training/generate_dataset.py --tool-api).
DATASET_API = API_LEGACY

# Fuentes de datos: valores de «source».
COUNTRY_SOURCES = {"argentina": "argentina", "brasil": "brasil", "peru": "peru", "colombia": "colombia", "costa_rica": "costa rica", "guatemala": "guatemala"}
_COUNTRY_SYNONYMS = {"brazil": "brasil", "bresil": "brasil", "perou": "peru", "colombie": "colombia",
                     "argentine": "argentina", "ar": "argentina", "br": "brasil", "pe": "peru", "co": "colombia", "cr": "costa_rica", "gt": "guatemala"}

# Cada parámetro: (nombre, tipo, descripción, obligatorio, por omisión, enum)
_OPT = ("options", "object", "opciones poco usadas de la ruta elegida (ver la descripción)", False, None, None)

# Rutas: valor del selector -> (herramienta vieja, argumentos fijos, renombres general->viejo)
GENERAL = {
    # ------------------------------------------------------------------ fuentes de datos
    "download_data": {
        "select": "source",
        "risk": "read",
        "description": (
            "Descarga datos oficiales a la carpeta de descargas. source: inegi (cartas topográficas 1:50 000, "
            "codes=claves como F14B24 o area=capa), sgm (cartas geológico-mineras, codes como G14-C67; las "
            "vectoriza; options: vectorize, labels), smn (datos de estaciones del SMN: codes=claves de estación, "
            "themes=diarios|mensuales|extremos|normales…; o area), smn_estaciones (catálogo de estaciones), "
            "marco (Marco Geoestadístico: codes=estados, themes=estados|municipios|localidades|ageb|manzanas…), "
            "censo (Censo de Población y Vivienda unido al Marco: codes=estados, themes=variables como población, "
            "indígena, viviendas sin agua; options.level=municipios|localidades|ageb|manzanas), "
            "copernicus_dem, worldcover o sentinel2 (area, codes u options.country, para Sentinel-2 "
            "options.start, end y max_cloud), "
            "osm (calles, edificios, escuelas, hospitales o ríos por area y themes), "
            "cem (Continuo de Elevaciones: codes=cartas, area o options.state), uso_suelo (uso del suelo y "
            "vegetación 1:250 000: codes=cartas 1:50 000 o 1:250 000, area o options.state), conabio (áreas naturales "
            "protegidas, regiones prioritarias, ecorregiones, AICAS, Ramsar: themes=temas, codes=cartas, area o "
            "options.state; «México» = todo el país), ssn (sismos del Servicio Sismológico Nacional: themes=recientes|"
            "fuertes|catalogo, codes=estados o area; options: start, end, days, min_mag, max_mag, min_depth, max_depth, "
            "provider auto|emsc|usgs|csn, country para otro país en UTC, file), país de la lista (hojas topográficas por clave, themes "
            "opcional)."),
        "params": [
            ("source", "string", "de dónde: inegi, sgm, smn, smn_estaciones, marco, censo, cem, uso_suelo, "
                                 "conabio, ssn, argentina, brasil, peru, colombia, costa_rica, guatemala", True, None,
             ["inegi", "sgm", "smn", "smn_estaciones", "marco", "censo", "cem", "uso_suelo", "conabio", "ssn",
              "copernicus_dem", "sentinel2", "worldcover", "osm", "argentina", "brasil", "peru", "colombia", "costa_rica", "guatemala"]),
            ("codes", "array", "claves (cartas, hojas, estaciones o estados)", False, None, None),
            ("area", "string", "capa de área: baja lo que cae en ella (sus entidades seleccionadas o todas)",
             False, None, None),
            ("themes", "array", "qué temas o tipos de datos (si no, todos)", False, None, None),
            ("scale", "string", "escala (SGM: 50000 o 250000)", False, None, None),
            ("load", "boolean", "cargarlo al mapa (marco, censo, cem)", False, None, None),
            _OPT,
        ],
        "routes": {
            "osm": ("download_osm", {}, {}),
            "inegi": ("download_inegi_charts", {}, {}),
            "sgm": ("download_sgm_charts", {}, {}),
            "smn": ("download_smn_data", {}, {"codes": "stations", "themes": "kinds"}),
            "smn_estaciones": ("download_smn_stations", {}, {}),
            "marco": ("download_marco_geo", {}, {"codes": "states", "themes": "levels"}),
            "censo": ("download_census", {}, {"codes": "states", "themes": "variables"}),
            "copernicus_dem": ("download_copernicus_dem", {}, {}),
            "sentinel2": ("download_sentinel2", {}, {}),
            "worldcover": ("download_worldcover", {}, {}),
            "cem": ("download_cem", {}, {}),
            "uso_suelo": ("download_land_use", {}, {}),
            "conabio": ("download_conabio", {}, {}),
            "ssn": ("download_ssn_quakes", {}, {"codes": "states", "themes": "kind"}),
            "argentina": ("download_country_sheets", {"country": "argentina"}, {}),
            "brasil": ("download_country_sheets", {"country": "brasil"}, {}),
            "peru": ("download_country_sheets", {"country": "peru"}, {}),
            "colombia": ("download_country_sheets", {"country": "colombia"}, {}),
            "costa_rica": ("download_country_sheets", {"country": "costa rica"}, {}),
            "guatemala": ("download_country_sheets", {"country": "guatemala"}, {}),
        },
    },
    "load_downloaded": {
        "select": "source",
        "risk": "edit",
        "description": (
            "Carga al mapa capas de lo que ya se descargó, sin volver a bajarlo. source: inegi (what=temas como "
            "«curvas de nivel» o «ríos y caminos»), sgm (what=contactos, estructuras, datos estructurales, alteración, fondo o todo), "
            "país de la lista o paises (what=temas). Sin codes: la carta u hoja más reciente "
            "(INEGI: todas); all=true: todas."),
        "params": [
            ("source", "string", "inegi, sgm, argentina, brasil, peru, colombia, costa_rica, guatemala o paises", True, None,
             ["inegi", "sgm", "argentina", "brasil", "peru", "colombia", "costa_rica", "guatemala", "paises"]),
            ("what", "string", "qué capas o temas", False, None, None),
            ("codes", "array", "claves de las cartas u hojas", False, None, None),
            ("all", "boolean", "de todas las descargadas", False, None, None),
        ],
        "routes": {
            "inegi": ("load_inegi_layers", {}, {}),
            "sgm": ("load_sgm_layers", {}, {}),
            "argentina": ("load_country_layers", {"country": "argentina"}, {}),
            "brasil": ("load_country_layers", {"country": "brasil"}, {}),
            "peru": ("load_country_layers", {"country": "peru"}, {}),
            "colombia": ("load_country_layers", {"country": "colombia"}, {}),
            "costa_rica": ("load_country_layers", {"country": "costa rica"}, {}),
            "guatemala": ("load_country_layers", {"country": "guatemala"}, {}),
            "paises": ("load_country_layers", {}, {}),
        },
        "defaults": {"inegi": {"what": "todo"}, "argentina": {"what": "todo"}, "brasil": {"what": "todo"},
                     "peru": {"what": "todo"}, "colombia": {"what": "todo"}, "costa_rica": {"what": "todo"}, "guatemala": {"what": "todo"}, "paises": {"what": "todo"}},
    },
    "show_data_index": {
        "select": "source",
        "risk": "view",
        "description": (
            "Muestra en el mapa el índice de una fuente, con lo descargado relleno: inegi (cartas 1:50 000), sgm "
            "(cartas geológicas; scale 50000|250000), smn (estaciones climatológicas; options: situacion, estado), "
            "país de la lista (hojas; scale opcional)."),
        "params": [
            ("source", "string", "inegi, sgm, smn, argentina, brasil, peru, colombia, costa_rica o guatemala", True, None,
             ["inegi", "sgm", "smn", "argentina", "brasil", "peru", "colombia", "costa_rica", "guatemala"]),
            ("scale", "string", "escala del índice (SGM y países)", False, None, None),
            ("zoom", "boolean", "acercar el mapa al índice", False, None, None),
            _OPT,
        ],
        "routes": {
            "inegi": ("show_inegi_index", {}, {}),
            "sgm": ("show_sgm_index", {}, {}),
            "smn": ("show_smn_stations", {}, {}),
            "argentina": ("show_country_index", {"country": "argentina"}, {}),
            "brasil": ("show_country_index", {"country": "brasil"}, {}),
            "peru": ("show_country_index", {"country": "peru"}, {}),
            "colombia": ("show_country_index", {"country": "colombia"}, {}),
            "costa_rica": ("show_country_index", {"country": "costa rica"}, {}),
            "guatemala": ("show_country_index", {"country": "guatemala"}, {}),
        },
    },
    "list_downloads": {
        "select": "source",
        "risk": "read",
        "description": ("Lista lo que ya está descargado en la carpeta de descargas: inegi, sgm, smn, marco, censo, cem, uso_suelo, "
                        "conabio, ssn (sismos), país de la lista o paises. Sin source: todo."),
        "params": [
            ("source", "string", "inegi, sgm, smn, marco, censo, cem, uso_suelo, conabio, ssn, argentina, brasil, "
                                 "peru, colombia, costa_rica, guatemala, paises o todas",
             False, None, ["inegi", "sgm", "smn", "marco", "censo", "cem", "uso_suelo", "conabio", "ssn", "argentina",
                           "brasil", "peru", "colombia", "costa_rica", "guatemala", "paises", "todas"]),
            ("codes", "array", "sólo estas claves (INEGI)", False, None, None),
        ],
        "routes": {
            "inegi": ("list_inegi_downloads", {}, {}),
            "sgm": ("list_sgm_downloads", {}, {}),
            "smn": ("list_smn_downloads", {}, {}),
            "marco": ("list_marco_downloads", {}, {}),
            "censo": ("list_census_downloads", {}, {}),
            "cem": ("list_cem_downloads", {}, {}),
            "uso_suelo": ("list_land_use_downloads", {}, {}),
            "conabio": ("list_conabio_downloads", {}, {}),
            "ssn": ("list_ssn_downloads", {}, {}),
            "argentina": ("list_country_downloads", {"country": "argentina"}, {}),
            "brasil": ("list_country_downloads", {"country": "brasil"}, {}),
            "peru": ("list_country_downloads", {"country": "peru"}, {}),
            "colombia": ("list_country_downloads", {"country": "colombia"}, {}),
            "costa_rica": ("list_country_downloads", {"country": "costa rica"}, {}),
            "guatemala": ("list_country_downloads", {"country": "guatemala"}, {}),
            "paises": ("list_country_downloads", {}, {}),
        },
        # Sin fuente (o «todas»): se ejecutan todas las rutas (sin repetir los países).
        "all": ["inegi", "sgm", "smn", "marco", "censo", "cem", "uso_suelo", "conabio", "ssn", "paises"],
    },
    "data_for_area": {
        "select": "source",
        "risk": "read",
        "description": ("Qué cartas o estaciones caen en una capa de área, SIN descargar: inegi (cartas 1:50 000), "
                        "sgm (cartas geológicas; scale), smn (estaciones; options.situacion)."),
        "params": [
            ("source", "string", "inegi, sgm o smn", True, None, ["inegi", "sgm", "smn"]),
            ("area", "string", "capa de área", True, None, None),
            ("scale", "string", "escala (SGM: 50000 o 250000)", False, None, None),
            _OPT,
        ],
        "routes": {
            "inegi": ("inegi_charts_for_area", {}, {}),
            "sgm": ("sgm_charts_for_area", {}, {}),
            "smn": ("smn_stations_for_area", {}, {}),
        },
    },
    # ------------------------------------------------------------------ estilos
    "set_style": {
        "select": "kind",
        "risk": "edit",
        "description": (
            "Cambia la simbología de una capa. kind: simple (un color: color, stroke_color, stroke_width, size, "
            "opacity), categorized (un color por valor de field; ramp), graduated (clases de field numérico; "
            "classes, method jenks|quantile|equal|pretty, ramp), heatmap (mapa de calor de puntos; field = peso; "
            "options.radius_mm), proportional (círculos según field; color; options min_size, max_size), raster "
            "(rampa a un ráster o MDE; ramp, classes, options.band), auto (estilo profesional automático; "
            "options.labels)."),
        "params": [
            ("layer", "string", "capa", True, None, None),
            ("kind", "string", "simple, categorized, graduated, heatmap, proportional, raster o auto", True, None,
             ["simple", "categorized", "graduated", "heatmap", "proportional", "raster", "auto"]),
            ("field", "string", "campo (categorized, graduated, heatmap, proportional)", False, None, None),
            ("ramp", "string", "rampa de color, p. ej. Viridis, Spectral, Greens", False, None, None),
            ("classes", "integer", "número de clases", False, None, None),
            ("method", "string", "método de clases (graduated)", False, None, None),
            ("color", "string", "color (nombre o #hex)", False, None, None),
            ("stroke_color", "string", "color del borde", False, None, None),
            ("stroke_width", "number", "grosor del borde en mm", False, None, None),
            ("size", "number", "tamaño del punto en mm", False, None, None),
            ("opacity", "number", "opacidad 0–1", False, None, None),
            _OPT,
        ],
        "routes": {
            "simple": ("set_layer_style", {}, {"color": "fill_color"}),
            "categorized": ("set_categorized_style", {}, {}),
            "graduated": ("set_graduated_style", {}, {}),
            "heatmap": ("set_heatmap_style", {}, {"field": "weight_field"}),
            "proportional": ("set_proportional_symbols", {}, {}),
            "raster": ("set_raster_style", {}, {}),
            "auto": ("auto_style", {}, {}),
        },
    },
    # ------------------------------------------------------------------ layouts
    "add_layout_item": {
        "select": "kind",
        "risk": "edit",
        "description": (
            "Agrega un elemento al layout. kind: map (mapa; options.extent_layer), title o label (text; options "
            "font_size, bold), legend (text = título de la leyenda; options.layers), scalebar (options units "
            "km|m, style), north_arrow (options.size_mm), shape (options shape rectangulo|elipse|circulo|"
            "triangulo|linea|flecha, fill_color, stroke_color, around_item), picture (text = ruta de la imagen), "
            "grid (cuadrícula de coordenadas; options interval, style). position: arriba-izquierda, "
            "abajo-derecha, arriba-centro… (o x_mm/y_mm)."),
        "params": [
            ("kind", "string", "map, title, label, legend, scalebar, north_arrow, shape, picture o grid", True, None,
             ["map", "title", "label", "legend", "scalebar", "north_arrow", "shape", "picture", "grid"]),
            ("layout", "string", "nombre del layout (opcional si sólo hay uno)", False, None, None),
            ("text", "string", "texto (title, label), título (legend) o ruta (picture)", False, None, None),
            ("position", "string", "dónde ponerlo", False, None, None),
            ("x_mm", "number", "x desde la izquierda", False, None, None),
            ("y_mm", "number", "y desde arriba", False, None, None),
            ("width_mm", "number", "ancho", False, None, None),
            ("height_mm", "number", "alto", False, None, None),
            _OPT,
        ],
        "routes": {
            "map": ("add_layout_map", {}, {}),
            "title": ("add_layout_label", {}, {}),
            "label": ("add_layout_label", {}, {}),
            "legend": ("add_layout_legend", {}, {"text": "title"}),
            "scalebar": ("add_layout_scalebar", {}, {}),
            "north_arrow": ("add_layout_north_arrow", {}, {}),
            "shape": ("add_layout_shape", {}, {}),
            "picture": ("add_layout_picture", {}, {"text": "path"}),
            "grid": ("add_map_grid", {}, {}),
        },
    },
    "manage_layout": {
        "select": "action",
        "risk": "edit",
        "description": ("Administra layouts. action: list (los del proyecto), open (abre el diseñador), items "
                        "(elementos de un layout), rename o duplicate (new_name), delete. Para crear uno nuevo usa "
                        "create_layout."),
        "params": [
            ("action", "string", "list, open, items, rename, duplicate o delete", True, None,
             ["list", "open", "items", "rename", "duplicate", "delete"]),
            ("layout", "string", "nombre del layout (opcional si sólo hay uno)", False, None, None),
            ("new_name", "string", "nombre nuevo (rename, duplicate)", False, None, None),
        ],
        "routes": {
            "list": ("list_layouts", {}, {}),
            "open": ("open_layout", {}, {}),
            "items": ("list_layout_items", {}, {}),
            "rename": ("rename_layout", {}, {}),
            "duplicate": ("duplicate_layout", {}, {}),
            "delete": ("delete_layout", {}, {}),
        },
    },
}

RECIPE_TOOLS = ("run_recipe", "list_recipes")

# Herramienta vieja -> [(general, valor del selector)] (una vieja puede estar en varias rutas: los países).
LEGACY = {}
for _g, _spec in GENERAL.items():
    for _value, (_old, _fixed, _ren) in _spec["routes"].items():
        LEGACY.setdefault(_old, []).append((_g, _value))


def general_names():
    return list(GENERAL)


def general_of(old_name):
    """Nombre de la herramienta general que reemplaza a `old_name` (o None)."""
    routes = LEGACY.get(old_name)
    return routes[0][0] if routes else None


def _param_names(general):
    return [p[0] for p in GENERAL[general]["params"]]


def _empty(value):
    return value is None or value == "" or value == [] or value == {}


def normalize_selector(general, value):
    """«Brasil», «PERU», «brazil» → «brasil»; «todas» de list_downloads → None."""
    if value is None:
        return None
    import unicodedata
    v = unicodedata.normalize("NFKD", str(value))
    v = "".join(c for c in v if not unicodedata.combining(c)).strip().lower().replace(" ", "_").replace("-", "_")
    v = _COUNTRY_SYNONYMS.get(v, v)
    if v in ("pais", "otros_paises", "countries", "country"):
        v = "paises"
    if v in ("estaciones", "smn_catalogo", "catalogo_smn", "kmz"):
        v = "smn_estaciones" if general == "download_data" else "smn"
    if v in ("uso_de_suelo", "uso_del_suelo", "usv", "land_use", "landuse", "land_cover", "uso_do_solo",
             "occupation_du_sol", "vegetacion", "uso_de_suelo_y_vegetacion", "uso_del_suelo_y_vegetacion"):
        v = "uso_suelo"
    if v in ("anp", "anps", "areas_protegidas", "areas_naturales_protegidas", "biodiversidad", "conanp",
             "protected_areas", "ecorregiones", "regiones_prioritarias", "ramsar", "aicas"):
        v = "conabio"
    if v in ("sismos", "sismo", "temblores", "terremotos", "earthquakes", "quakes", "sismologico",
             "servicio_sismologico_nacional", "sismologico_nacional", "ssn_unam", "seismes", "sismicidad"):
        v = "ssn"
    if v in ("census", "recenseamento", "recensement", "poblacion"):
        v = "censo"
    if v in ("north", "norte", "flecha_norte", "northarrow"):
        v = "north_arrow"
    if v in ("todas", "todo", "all", "todos"):
        return None
    return v


class RouteError(ValueError):
    """La combinación de selector y parámetros no tiene ruta (mensaje para el usuario y el modelo)."""


def route(general, args):
    """(general, args ya validados) → lista de (herramienta vieja, args). Lanza RouteError."""
    spec = GENERAL[general]
    sel = spec["select"]
    args = dict(args or {})
    value = normalize_selector(general, args.pop(sel, None))
    if value is None and "all" in spec:
        values = spec["all"]
    elif value is None:
        raise RouteError("Falta '%s' en '%s': %s." % (sel, general, ", ".join(spec["routes"])))
    elif value not in spec["routes"]:
        raise RouteError("'%s' no es un valor de '%s' en '%s'. Usa: %s. Si el modelo lo conoce y esta versión no, "
                         "hay que actualizar el complemento."
                         % (value, sel, general, ", ".join(spec["routes"])))
    else:
        values = [value]
    options = args.pop("options", None) or {}
    if not isinstance(options, dict):
        raise RouteError("'options' debe ser un objeto, p. ej. {\"labels\": true}.")
    out = []
    for v in values:
        old, fixed, renames = spec["routes"][v]
        legacy = {}
        for k, val in list(args.items()) + list(options.items()):
            if _empty(val):
                continue
            legacy[renames.get(k, k)] = val
        for k, val in (spec.get("defaults", {}).get(v) or {}).items():
            legacy.setdefault(k, val)
        legacy.update(fixed)
        out.append((old, legacy))
    return out


def check_params(old, legacy, known, general=None, value=None):
    """Quita lo que la ruta no usa si está vacío o en falso; si trae un valor real, es un error claro."""
    clean = {}
    for k, v in legacy.items():
        if k in known:
            clean[k] = v
        elif v is False or _empty(v):
            continue
        else:
            raise RouteError("'%s' no aplica a %s='%s' (usa %s)." % (
                k, GENERAL[general]["select"] if general else "la ruta", value or old, ", ".join(sorted(known))))
    return clean


def to_general(tool, args):
    """Paso viejo → paso general equivalente: (nombre, args). Si no tiene equivalente, lo devuelve igual."""
    routes = LEGACY.get(tool)
    if not routes:
        return tool, dict(args or {})
    args = dict(args or {})
    general, value = routes[0]
    if len(routes) > 1:
        country = normalize_selector(general, args.get("country"))
        values = [v for _g, v in routes]
        if country in values:
            value = country
        elif "paises" in values:
            value = "paises"
    spec = GENERAL[general]
    _old, fixed, renames = spec["routes"][value]
    inverse = {v: k for k, v in renames.items()}
    top = set(_param_names(general))
    out = {spec["select"]: value}
    options = {}
    for k, v in args.items():
        if k in fixed or (k == "country" and value != "paises"):
            continue
        k2 = inverse.get(k, k)
        if k2 in top and k2 != spec["select"]:
            out[k2] = v
        else:
            options[k] = v
    for k, v in (spec.get("defaults", {}).get(value) or {}).items():
        if out.get(k) == v:
            del out[k]
    if options:
        out["options"] = options
    return general, out


def visible(names, api):
    """Herramientas que el modelo ve en el índice según la API: 1 = las de siempre; 2 = generales."""
    names = list(names)
    if api >= API_GENERAL:
        return [n for n in names if n not in LEGACY]
    return [n for n in names if n not in GENERAL and n not in RECIPE_TOOLS]


def map_category(members, api):
    """Lista de una categoría del enrutador con las viejas cambiadas por su general (sin repetir)."""
    if api < API_GENERAL:
        return list(members)
    out = []
    for n in members:
        g = general_of(n) or n
        if g not in out:
            out.append(g)
    return out


def steps_to_general(steps):
    """[{"tool", "args"}] viejos → generales (para el historial que ve un modelo API 2 y los datos de la v8)."""
    out = []
    for s in steps or []:
        name, args = to_general(s.get("tool"), s.get("args") or {})
        out.append({"tool": name, "args": args})
    return out


def expand(tool, args, registry):
    """Un paso del plan → lista de pasos [(herramienta, args)] con las herramientas de siempre.

    - Herramienta general: se valida con su propia definición (alias, tipos, enum) y se cambia por la vieja.
    - run_recipe: se cambia por los pasos de la receta (que a su vez pueden ser generales).
    - Cualquier otra, o si algo no cuadra: se deja igual (al ejecutarla, la general da el error claro).
    """
    if tool == "run_recipe":
        from . import recipes
        try:
            clean = registry.get(tool).validate(args)
            steps = recipes.expand(clean.get("name"), clean.get("codes"), clean.get("layer"), clean.get("text"),
                                   clean.get("options"))
        except Exception:  # noqa: BLE001 - se reporta al ejecutar
            return [(tool, args)]
        out = []
        for s in steps:
            out += expand(s["tool"], s["args"], registry)
        return out
    if tool == "run_procedure" and getattr(registry, "procedure_expand", None):
        from .plan_review import Clarification, ToolError
        from .procedures import ProcedureError
        from .i18n import translate_text
        try:
            return registry.procedure_expand(registry.get(tool).validate(args))
        except (ProcedureError, ToolError) as exc:      # falta una capa o un dato: se pregunta antes de mostrar el plan
            raise Clarification(translate_text(str(exc)))
    if tool not in GENERAL:
        return [(tool, args)]
    try:
        clean = registry.get(tool).validate(args)
        routes = route(tool, clean)
        if len(routes) != 1:
            return [(tool, args)]           # «todas las fuentes»: la general junta los resultados
        old, legacy = routes[0]
        known = {p.name for p in registry.get(old).params}
        value = normalize_selector(tool, clean.get(GENERAL[tool]["select"]))
        return [(old, check_params(old, legacy, known, tool, value))]
    except Exception:  # noqa: BLE001
        return [(tool, args)]


def canonical(tool, args):
    """Forma vieja de un paso sin registro (para comparar en el autoexamen: general y vieja cuentan igual)."""
    if tool not in GENERAL:
        return tool, dict(args or {})
    a = dict(args or {})
    sel = GENERAL[tool]["select"]
    if isinstance(a.get(sel), str):
        a[sel] = normalize_selector(tool, a[sel])
    try:
        routes = route(tool, a)
    except RouteError:
        return tool, dict(args or {})
    if len(routes) != 1:
        return tool, dict(args or {})
    return routes[0]


_TEXT_CACHE = {}


def _legacy_call_text(old):
    """«load_inegi_layers» → «load_downloaded(source=inegi)» (forma con que se nombra en textos para API 2)."""
    routes = LEGACY[old]
    general = routes[0][0]
    values = [v for _g, v in routes]
    sel = GENERAL[general]["select"]
    if len(values) == 1:
        value = values[0]
    elif "paises" in values:
        value = "paises"
    elif set(values) <= set(COUNTRY_SOURCES):
        value = "<país>"
    else:
        value = values[0]
    return "%s(%s=%s)" % (general, sel, value)


def rewrite_text(text):
    """Cambia los nombres viejos que aparecen en textos (guías, contexto, mensajes de herramientas) por su forma
    general, para que un modelo API 2 nunca vea un nombre que no está en su lista."""
    if not text or not isinstance(text, str):
        return text
    import re
    if "re" not in _TEXT_CACHE:
        names = sorted(LEGACY, key=len, reverse=True)
        _TEXT_CACHE["re"] = re.compile(r"\b(%s)\b(?!\()" % "|".join(names))
        _TEXT_CACHE["map"] = {n: _legacy_call_text(n) for n in names}
    return _TEXT_CACHE["re"].sub(lambda m: _TEXT_CACHE["map"][m.group(1)], text)
