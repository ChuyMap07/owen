"""Selecciona qué herramientas mostrar al modelo según la petición (puro, sin QGIS).

Un modelo pequeño se confunde con 60 herramientas detalladas y además no caben en su
contexto. Por eso se describen en detalle sólo las de las categorías relevantes, y el resto
aparece como índice de nombres; el modelo puede pedir detalles con describe_tools.
"""

from .text import COLORS, normalize

CATEGORIES = {
    "base": ["list_layers", "inspect_layer", "find_features", "sample_distinct_values", "zoom_to_features",
             "describe_tools", "undo_last_change"],
    "vista": ["zoom_to_features", "zoom_to_layer", "select_features", "set_layer_visibility", "list_map_views",
              "rename_map_view", "set_map_view_scale"],
    "estilo": ["color_features", "set_layer_color", "set_layer_style", "set_categorized_style",
               "set_graduated_style", "set_labels", "set_layer_opacity", "set_raster_style", "list_color_ramps",
               "auto_style"],
    "capas": ["rename_layer", "remove_layer", "add_layer_from_file", "add_basemap", "list_basemaps", "set_project_crs",
              "select_by_location", "export_layer",
              "set_project_title", "field_statistics", "set_layer_filter", "clear_layer_filter",
              "extract_to_new_layer"],
    "layout": ["list_layouts", "create_layout", "rename_layout", "duplicate_layout", "delete_layout",
               "open_layout", "set_layout_page_size", "add_layout_guides", "list_layout_items", "add_layout_map",
               "set_layout_map", "add_layout_label", "set_layout_label_text", "add_layout_legend",
               "add_layout_scalebar", "add_layout_north_arrow", "add_layout_picture", "add_map_grid",
               "add_layout_shape", "move_layout_item", "remove_layout_item", "export_layout"],
    "procesos": ["search_algorithms", "describe_algorithm", "run_processing", "extract_to_new_layer"],
    "analisis": ["crs_report", "organize_layers", "drainage_density", "landuse_stats", "near_features",
                 "thematic_maps", "save_products", "run_processing", "search_algorithms"],
    "codigo": ["run_pyqgis"],
}

KEYWORDS = {
    "vista": ["acerca", "zoom", "selecciona", "seleccion", "oculta", "muestra", "ve a", "centra", "ubica", "visible",
              "activa", "enciende", "prende", "apaga", "esconde", "desactiva", "llevame", "busca", "lienzo",
              "vista de mapa", "vistas", "canvas"],
    "estilo": ["pinta", "color", "colorea", "estilo", "simbolo", "simbologia", "categoriz", "graduad", "rampa",
               "transparen", "opacidad", "borde", "contorno", "relleno", "etiqueta", "rotul", "label", "grosor",
               "coropleta", "clases", "jenks", "cuantil", "resalta", "dem", "raster", "hillshade", "nombres",
               "completa", "toda la capa", "marca", "bonit", "diseno", "que se vea", "lind", "profesional"],
    "capas": ["renombra", "nombre", "llama", "elimina la capa", "quita la capa", "borra la capa", "carga",
              "agrega la capa", "anade la capa", "abre el archivo", "shp", "gpkg", "geojson", "tif", "src", "crs",
              "proyeccion", "epsg", "sistema de referencia", "mapa base", "openstreetmap", "satelit",
              "estadistic", "promedio", "suma", "total", "maximo", "minimo", "filtra", "filtro", "capa nueva",
              "nueva capa", "crea una capa", "creame una capa", "capa solo", "capa aparte", "una capa con",
              "titulo del proyecto", "solo", "unicamente", "coordenadas", "utm", "wgs", "itrf", "mercator",
              "quick", "qms", "mapa mundial", "carga", "osm", "google", "dentro de", "que tocan", "que cruzan",
              "guarda", "exporta la capa", "shapefile", "geopackage", "kml", "csv", "excel", "archivo"],
    "layout": ["layout", "diseno", "composicion", "hoja", "pagina", "leyenda", "escala grafica",
               "barra de escala", "norte", "titulo", "imprimi", "pdf", "png", "jpg", "exporta", "guia", "marco",
               "cuadricula", "grid", "logo", "imagen", "carta", "oficio", "a4", "a3", "plano", "lamina",
               "flecha", "rosa de los vientos", "subtitulo", "fuente:", "elementos del", "reticula", "forma",
               "figura", "rectangulo", "recuadro", "circulo", "elipse", "triangulo", "ovalo", "cuadro"],
    "procesos": ["buffer", "area de influencia", "recorta", "clip", "interseccion", "union", "une ", "disuelve",
                 "disolver", "centroide", "reproyecta", "distancia", "calcula", "calculo", "campo calculado",
                 "cuenta", "contar", "poligono", "voronoi", "densidad", "ndvi", "pendiente", "slope", "sombreado",
                 "interpol", "geoproceso", "algoritmo", "processing", "convierte", "vectoriza", "rasteriza",
                 "simplifica", "suaviza", "fusiona", "combina", "extrae", "ubicacion", "dentro de", "cerca de",
                 "a menos de", "intersect", "punto", "lineas", "red", "ruta", "isocrona", "heatmap", "calor",
                 "teselas", "malla", "grilla", "hexagon", "join", "unir", "spatial", "espacial", "area", "longitud",
                 "repara", "corrig", "geometr", "invalid", "envolvente", "convex", "aleatori", "centro de cada",
                 "bufer", "centroide"],
    "analisis": ["cuenca", "drenaje", "uso de suelo", "vegetacion", "localidades", "proxim", "cercan", "tematic",
                 "carpeta", "productos", "organiza", "grupos", "sistemas de coordenadas", "src de", "inspecciona",
                 "estadisticas de uso", "hidrograf", "flujo de trabajo"],
    "codigo": ["codigo", "python", "pyqgis", "script"],
}

DEFAULT_CATEGORIES = ("vista", "estilo", "capas")


_COLOR_WORDS = [c for c in COLORS if len(c) > 3]


def categories_for(request):
    n = normalize(request)
    found = [cat for cat, words in KEYWORDS.items() if any(w in n for w in words)]
    if "estilo" not in found and any(c in n for c in _COLOR_WORDS):
        found.append("estilo")
    return found or list(DEFAULT_CATEGORIES)


def select_tools(request, available, code_enabled=False, designer=False):
    """Devuelve (detalladas, resto) — listas de nombres de herramientas disponibles.

    En el diseñador de layouts las herramientas de layout van siempre (y primero): ahí «el mapa», «mueve»,
    «agranda» o «cambia el texto» se refieren al layout aunque la frase no lo diga.
    """
    cats = ["base"] + (["layout"] if designer else []) + categories_for(request)
    if code_enabled:
        cats.append("codigo")
    chosen = []
    for cat in cats:
        for name in CATEGORIES.get(cat, []):
            if name in available and name not in chosen:
                chosen.append(name)
    # Herramientas nuevas sin categoría: siempre detalladas.
    known = {n for names in CATEGORIES.values() for n in names}
    chosen += [n for n in available if n not in known and n not in chosen]
    if not code_enabled:
        chosen = [n for n in chosen if n != "run_pyqgis"]
    rest = [n for n in available if n not in chosen and (code_enabled or n != "run_pyqgis")]
    return chosen, rest


def tools_text(registry, request, code_enabled=False, context=None):
    from .designer import in_designer
    chosen, rest = select_tools(request, registry.names(), code_enabled, designer=in_designer(context))
    text = registry.describe_some(chosen)
    if rest:
        text += ("\nOTRAS HERRAMIENTAS (pide sus parámetros con describe_tools antes de usarlas): "
                 + ", ".join(rest))
    return text
