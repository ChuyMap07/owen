"""Selecciona qué herramientas mostrar al modelo según la petición (puro, sin QGIS).

Un modelo pequeño se confunde con 90 herramientas detalladas y además no caben en su
contexto. Por eso se describen en detalle sólo las de las categorías relevantes, y el resto
aparece como índice de nombres; el modelo puede pedir detalles con describe_tools.
"""

import re

from . import site_study, timeline, toolset
from .text import COLORS, normalize

CATEGORIES = {
    "base": ["list_layers", "inspect_layer", "find_features", "sample_distinct_values", "zoom_to_features",
             "describe_tools", "undo_last_change"],
    "vista": ["zoom_to_features", "zoom_to_layer", "select_features", "set_layer_visibility", "list_map_views",
              "rename_map_view", "set_map_view_scale", "zoom_full", "zoom_to_selection", "clear_selection",
              "invert_selection", "zoom_to_coordinates", "spatial_bookmark", "set_scale_visibility", "set_project_scales", "zoom_native_resolution"],
    "estilo": ["color_features", "set_layer_color", "set_layer_style", "set_categorized_style",
               "set_graduated_style", "set_labels", "set_layer_opacity", "set_raster_style", "list_color_ramps",
               "auto_style", "find_color_palettes", "apply_color_palette", "set_heatmap_style", "set_proportional_symbols", "density_map", "bivariate_map",
               "multivariate_map", "set_diagrams", "apply_pastel_colors", "open_symbology", "apply_symbol_recipe", "export_arcgis_style"],
    "capas": ["make_output_folder", "load_folder", "rename_layer", "remove_layer", "add_layer_from_file", "add_basemap", "list_basemaps", "add_world_map", "add_points_from_table", "set_project_crs",
              "select_by_location", "export_layer",
              "set_project_title", "field_statistics", "set_layer_filter", "clear_layer_filter",
              "extract_to_new_layer", "move_layer", "duplicate_layer", "add_csv_layer", "set_layer_crs",
              "show_feature_count", "save_project", "export_map_image", "make_layers_permanent", "create_empty_layer", "dms_to_decimal"],
    "mapas": ["list_maps", "show_maps", "manage_map", "send_layers_to_map", "create_maps_layout"],
    "versiones": ["compare_versions", "map_version_changes", "measure_point_shifts", "map_point_shifts"],
    "datos": ["find_empty_values", "remove_duplicates", "polygon_areas", "stats_by_polygon",
              "count_features", "query_features", "summarize_by_field", "measure_features", "field_statistics",
              "add_calculated_field", "join_table", "open_attribute_table", "sample_distinct_values", "field_calculator", "set_field_aliases", "add_table_relation", "set_conditional_format", "pivot_table"],
    "raster": ["raster_statistics", "raster_calculator", "ndvi", "zonal_statistics", "sample_raster_values",
               "set_raster_style", "clip_layer", "reproject_layer", "kernel_density", "reclassify_raster", "raster_to_polygons"],
    "layout": ["list_layouts", "create_layout", "rename_layout", "duplicate_layout", "delete_layout",
               "open_layout", "set_layout_page_size", "add_layout_guides", "list_layout_items", "add_layout_map",
               "set_layout_map", "add_layout_label", "set_layout_label_text", "add_layout_legend",
               "add_layout_scalebar", "add_layout_north_arrow", "add_layout_picture", "add_map_grid",
               "add_layout_shape", "move_layout_item", "remove_layout_item", "export_layout", "create_atlas",
               "create_dashboard", "export_atlas",
               "create_normed_layout", "design_map", "make_time_animation", "list_time_layers", "comparison_layout", "add_layout_table",
               "edit_layout_item", "edit_layout_legend", "edit_layout_page", "set_layout_text", "remove_map_grid"],
    "series": ["create_atlas", "create_dashboard", "export_atlas", "edit_layout_page", "set_layout_text", "download_census",
               "download_marco_geo"],
    "geoproceso": ["travel_time_area", "convert_geometry", "voronoi_polygons", "split_by_lines", "buffer_layer", "clip_layer", "dissolve_layer", "intersect_layers", "difference_layers",
                   "merge_layers", "reproject_layer", "centroids", "count_points_in_polygons", "spatial_join",
                   "select_by_location"],
    "terreno": ["terrain_profile", "viewshed", "terrain_style", "georeference_image", "interpolate", "triangulate", "delineate_watersheds", "hillshade", "slope", "aspect", "contours", "clip_layer", "reproject_layer", "raster_statistics",
                "set_raster_style", "reclassify_slope", "terrain_ruggedness", "find_depressions", "flow_accumulation",
                "stream_order", "main_channel", "basin_geomorphology", "basin_morphometry", "hypsometric_curve", "drainage_density",
                "raster_calculator"],
    "teledeteccion": ["satellite_change", "class_change", "change_check_points", "change_accuracy", "compare_periods", "load_landsat", "band_composite", "spectral_index", "unsupervised_classification",
                      "classify_image", "create_training_layer", "vegetation_change", "vegetation_cover", "ndvi_trend",
                      "detect_change", "water_mask", "raster_calculator", "clip_layer", "raster_statistics"],
    "riesgo": ["flood_zones", "landslide_susceptibility", "proximity_map", "weighted_overlay", "landuse_change",
               "extract_by_location", "vegetation_change", "stream_order"],
    "lote": ["batch_process", "load_folder", "write_pyqgis_script", "polygon_areas", "make_output_folder",
             "save_as_model", "create_atlas"],
    "geoia": ["geoai_status", "classify_image", "create_training_layer", "water_mask", "detect_change",
              "weighted_overlay", "run_ai_model", "evaluate_objects", "review_objects", "finish_object_review", "download_ai_model", "install_ai_package", "vectorize_image", "import_map_pdf", "ndvi", "slope",
              "clip_layer", "raster_statistics"],
    "procesos": ["search_algorithms", "describe_algorithm", "run_processing", "extract_to_new_layer"],
    "analisis": ["site_study", "open_site_planner", "design_route", "route_standards", "view_3d", "export_3d", "relief_3d", "style_3d", "crs_report", "organize_layers", "drainage_density", "landuse_stats", "near_features",
                 "thematic_maps", "save_products", "run_processing", "search_algorithms"],
    "proyecto": ["analyze_project", "package_project", "save_project", "crs_report"],
    "calidad": ["verify_result", "check_data_quality", "fix_topology", "edit_fields", "run_processing", "inspect_layer"],
    "flujo": ["save_as_model", "open_algorithm", "suggest_next_tools", "search_algorithms", "describe_algorithm"],
    "sql": ["import_to_postgis", "run_postgis_sql", "preview_sql", "create_virtual_layer", "list_db_connections", "db_tables", "preview_db_sql",
            "create_query_layer"],
    "geocodificar": ["geocode", "reverse_geocode", "find_nearby", "zoom_to_coordinates"],
    "graficas": ["make_chart", "summarize_by_field", "export_layout", "add_layout_picture", "pivot_table", "add_layout_table"],
    "ayuda": ["search_help"],
    "menus": ["list_plugins", "open_plugin_tool", "list_app_actions", "run_app_action", "read_open_window",
              "fill_open_window", "describe_plugin", "describe_algorithm", "run_processing"],
    "notas": ["remember_note", "list_notes", "forget_note"],
    "fuentes": ["search_zone", "prepare_offline_data", "download_osm", "download_biodiversity", "species_richness",
                "download_inegi_charts", "load_inegi_layers", "list_inegi_downloads", "show_inegi_index",
                "inegi_charts_for_area", "download_country_sheets", "load_country_layers", "list_country_downloads",
                "show_country_index", "download_census_country", "download_marco_geo", "list_marco_downloads", "download_census",
                "list_census_downloads", "download_copernicus_dem", "download_sentinel2", "download_worldcover",
                "download_cem", "list_cem_downloads", "download_land_use",
                "list_land_use_downloads", "download_conabio", "list_conabio_downloads", "make_population_map"],
    "clima": ["download_smn_stations", "show_smn_stations", "download_smn_data", "smn_stations_for_area",
              "list_smn_downloads", "make_climograph", "classify_climate", "make_climate_maps"],
    "sismos": ["download_ssn_quakes", "make_quake_map", "quake_summary", "list_ssn_downloads", "make_chart",
               "download_marco_geo"],
    "geologia": ["mineral_targets", "gold_targets", "download_sgm_charts", "load_sgm_layers", "show_sgm_index", "sgm_charts_for_area", "list_sgm_downloads",
                 "import_map_pdf"],
    "archivos": ["inspect_file", "open_cad", "open_arcgis", "apply_arcgis_style", "install_dwg_reader", "add_layer_from_file"],
    "codigo": ["run_pyqgis"],
    "recetas": ["run_recipe", "list_recipes"],
    "mundo": ["find_data_sources", "compare_data_sources", "download_world_data", "connect_data_service", "search_open_portal"],
    "informes": ["write_report", "check_report", "work_log", "clear_work_log", "export_layout", "review_map"],
    "procedimientos": ["run_procedure", "save_procedure", "list_procedures", "describe_procedure", "export_procedure", "preview_procedure_file",
                       "import_procedure", "delete_procedure"],
    "practicas": ["write_practice_sheet", "create_normed_layout", "download_inegi_charts", "load_inegi_layers",
                  "download_sgm_charts", "download_smn_data"],
    "revision": ["prepare_field_project", "import_field_data", "field_report", "review_field_project", "review_map", "fix_map", "list_layout_items", "crs_report", "set_class_mode", "explain_last_steps"],
}

KEYWORDS = {
    "vista": ["acerca", "zoom", "selecciona", "seleccion", "oculta", "muestra", "ve a", "centra", "ubica", "visible",
              "activa", "enciende", "prende", "apaga", "esconde", "desactiva", "llevame", "busca", "lienzo",
              "vista de mapa", "vistas", "canvas", "deselecciona", "invierte", "seleccionad", "todo el mapa",
              "extension completa", "vista completa", "ver todo", "coordenada", "latitud", "lat ", "marcador", "bookmark", "resolucion nativa", "escalas predefinidas", "se vea a escala", "visibilidad"],
    "estilo": ["pinta", "color", "colorea", "estilo", "simbolo", "simbologia", "categoriz", "graduad", "rampa",
               "transparen", "opacidad", "borde", "contorno", "relleno", "etiqueta", "rotul", "label", "grosor",
               "coropleta", "clases", "jenks", "cuantil", "resalta", "dem", "raster", "hillshade", "nombres",
               "completa", "toda la capa", "marca", "bonit", "diseno", "que se vea", "lind", "profesional",
               "mapa de calor", "heatmap", "proporcional", "burbuja", "tamano segun", "paleta", "wada", "sanzo",
               "combinacion de colores", "armonic", "estiliza", "diagrama", "pastel", "colores vivos", "pay "],
    "capas": ["renombra", "nombre", "llama", "elimina la capa", "quita la capa", "borra la capa", "carga",
              "agrega la capa", "anade la capa", "abre el archivo", "shp", "gpkg", "geojson", "tif", "src", "crs",
              "proyeccion", "epsg", "sistema de referencia", "mapa base", "openstreetmap", "satelit",
              "estadistic", "promedio", "suma", "total", "maximo", "minimo", "filtra", "filtro", "capa nueva",
              "nueva capa", "crea una capa", "creame una capa", "capa solo", "capa aparte", "una capa con",
              "titulo del proyecto", "solo", "unicamente", "coordenadas", "utm", "wgs", "itrf", "mercator",
              "quick", "qms", "mapa mundial", "carga", "osm", "google", "dentro de", "que tocan", "que cruzan",
              "guarda", "exporta la capa", "shapefile", "geopackage", "kml", "csv", "excel", "archivo",
              "duplica", "copia de", "sube", "baja la", "encima", "debajo", "al fondo", "hasta arriba", "hasta abajo",
              "al frente", "orden de", "proyecto", "captura", "imagen del mapa", "conteo", "txt", "delimitado",
              "define el src", "asigna el src", "sin src", "sin proyeccion", "permanente", "temporal",
              "independiente", "conviertela en", "convierte en capa", "vacia", "digitaliz", "grados decimales", "sexagesimal", "minutos y segundos", "gms"],
    "mapas": ["pestana", "otro mapa", "mapa nuevo", "nuevo mapa", "otros mapas", "los mapas", "dos mapas", "tres mapas", "todos los mapas",
              "lado a lado", "mapas del proyecto", "que mapas", "este mapa se llame", "duplica el mapa", "duplica este mapa",
              "side by side", "both maps", "new map", "other map", "the maps", "map tab", "novo mapa", "outro mapa", "os mapas",
              "dois mapas", "cote a cote", "nouvelle carte", "autre carte", "deux cartes", "les cartes", "onglet", " aba "],
    "versiones": ["desplazamientos", "versiones", "altas y bajas", "mapa de cambios entre", "inventario"],
    "datos": ["vacio", "duplicad", "repetid", "nulos",
              "estadisticas", "agrupa", "hectareas", "por municipio",
              "cuant", "cuales", "cual es", "mayor", "menor", "mas grande", "mas pequen", "mas larg", "mas cort",
              "mas poblad", "mas alt", "mas baj", "primeros", "ranking", "ordena", "por tipo", "por cada",
              "por estado", "por municipio", "resumen", "tabla", "atributos", "superficie", "mide", "medir",
              "hectarea", "km2", "kilometros", "perimetro", "longitud", "campo nuevo", "nuevo campo",
              "campo calculado", "calculadora de campos", "un campo", "columna", "une la tabla", "unir tabla",
              "join", "densidad de poblacion", "promedio", "suma", "total", "estadistic", "que valor", "lista los",
              "listame", "dime los", "dime cual", "calculadora", "campo", "alias", "relacion", "formato condicional", "concatena", "tabla dinamica", "columna"],
    "raster": ["raster", " dem", "mde", "altitud", "elevacion", "altura", "ndvi", "banda", "infrarrojo", "landsat",
               "sentinel", "zonal", "pixel", "calculadora raster", "msnm", "imagen satelital", "pendiente media",
               "valor del raster", "kernel", "reclasific", "poligoniz", "densidad de puntos", "clases cada"],
    "layout": ["layout", "diseno", "composicion", "hoja", "pagina", "leyenda", "escala grafica",
               "barra de escala", "norte", "titulo", "imprimi", "pdf", "png", "jpg", "exporta", "guia", "marco",
               "cuadricula", "grid", "logo", "imagen", "carta", "oficio", "a4", "a3", "plano", "lamina",
               "flecha", "rosa de los vientos", "subtitulo", "fuente:", "elementos del", "reticula", "forma",
               "figura", "rectangulo", "recuadro", "circulo", "elipse", "triangulo", "ovalo", "cuadro",
               "norma", "normad", "tipo inegi", "mapa de ubicacion", "mapa de localizacion", "plantilla"],
    "series": ["atlas", "dashboard", "tablero", "panel de indicadores", "panel de control", "panel con", "cuadro de mando",
               "infografia", "mapas en serie", "mapas en masa", "serie de mapas", "mapa por cada", "mapa para cada", "mapa de cada",
               "lamina por cada", "pagina por cada", "ficha por cada", "pdf por cada", "por cada municipio", "por cada colonia", "un mapa de todas", "mapas de todos",
               "mapas de todas", "mapas de los", "mapas de las", "en hojas", "hojas a escala", "map for each", "map per", "map series", "scoreboard",
               "infographic", "mapa para cada", "painel", "infografico", "em folhas", "carte par", "carte pour chaque",
               "tableau de bord", "serie de cartes", "en feuilles", "into sheets"],
    "procesos": ["buffer", "area de influencia", "recorta", "clip", "interseccion", "union", "une ", "disuelve",
                 "disolver", "centroide", "reproyecta", "distancia", "calcula", "calculo", "campo calculado",
                 "cuenta", "contar", "poligono", "voronoi", "densidad", "ndvi", "pendiente", "slope", "sombreado",
                 "interpol", "geoproceso", "algoritmo", "processing", "convierte", "vectoriza", "rasteriza",
                 "simplifica", "suaviza", "fusiona", "combina", "extrae", "ubicacion", "dentro de", "cerca de",
                 "a menos de", "intersect", "punto", "lineas", "red", "ruta", "isocrona", "heatmap", "calor",
                 "teselas", "malla", "grilla", "hexagon", "join", "unir", "spatial", "espacial", "area", "longitud",
                 "repara", "corrig", "geometr", "invalid", "envolvente", "convex", "aleatori", "centro de cada",
                 "bufer", "centroide"],
    "analisis": ["prioriza sitios", "mejores sitios", "mejores zonas", "mejor lugar", "mejores lugares", "ubicaciones candidatas",
                 "donde conviene", "donde pon", "donde constru", "donde falta", "donde hace falta", "estudio de ubicacion",
                 "cuenca", "drenaje", "uso de suelo", "vegetacion", "localidades", "proxim", "cercan", "tematic",
                 "carpeta", "productos", "organiza", "grupos", "sistemas de coordenadas", "src de", "inspecciona",
                 "estadisticas de uso", "hidrograf", "flujo de trabajo"],
    "mundo": ["fuentes de datos", "que datos hay", "que fuentes", "bases de datos abiert", "datos abiertos", "overture", "hansen", "viirs",
              "worldpop", "hrsl", "luz nocturna", "luces nocturnas", "deforestacion", "perdida de bosque", "mancha urbana", "agua superficial",
              "cuadricula de poblacion", "cuanta gente vive", "cobertura del suelo de", "https://", "http://", "geoserver", "geoservicio", "wms", "wfs", "wmts",
              "stac", "ckan", "hdx", "datos.gob", "data sources", "night lights", "nighttime lights", "forest loss", "land cover of", "surface water",
              "how many people live", "fontes de dados", "luzes noturnas", "desmatamento", "sources de donnees", "lumieres nocturnes"],
    "informes": ["informe", "reporte tecnico", "memoria tecnica", "bitacora", "en word", "docx", "como se obtuvo", "report", "in word", "work log",
                 "relatorio", "em word", "rapport"],
    "archivos": ["dwg", "dxf", "dgn", "autocad", "microstation", "civil 3d", "plano de cad", "archivo cad", "dibujo cad", "libredwg", "arcgis",
                 "esri", ".gdb", "geodatabase", "lyrx", "mapx", "aprx", "mpkx", "lpkx", "ppkx", ".mxd", ".lyr", ".mdb", "cad drawing",
                 "cad file", "cad layer", "arquivo cad", "desenho cad", "fichier cao", "dessin cao", "contornos cerrados", "closed outlines",
                 "contornos fechados", "contours fermes", "open_cad", "open_arcgis"],
    "codigo": ["codigo", "python", "pyqgis", "script"],
    "procedimientos": ["procedimiento", "procedimientos", "procedure", "procedures", "procedimento", "procedimentos"],
    "recetas": ["receta", "recetas", "recipe", "recipes", "recette", "recettes", "practica para", "practica de",
                "pendientes de la carta", "sombreado de la carta", "mapa base de la carta", "layout completo",
                "mapa de pendientes de", "pendientes de la", "mapa de sombras de", "mapa base de la", "alumnos",
                "estudiantes", "students", "alunos", "eleves", "slope map of", "mapa de declividade",
                "carte des pentes"],
    "practicas": ["practica", "ejercicio", "alumnos", "estudiantes", "exercise", "students", "pratica", "alunos",
                  "exercice", "eleves"],
    "revision": ["revisa mi mapa", "revisa el mapa", "revisa mi layout", "revisa el layout", "le falta", "que falta",
                 "corrige mi mapa", "corrige el mapa", "arregla mi mapa", "daltonic", "revision cartografica",
                 "modo clase", "a mano", "lo que hiciste", "paso a paso", "review my map", "fix my map",
                 "class mode"],
    "sql": ["postgis", "postgre", "st_", "indice espacial", "tabla espacial", "sql", "capa virtual", "consulta sql", "select ", "virtual layer", "postgis", "postgres", "base de datos",
            "geopackage", "conexion", "tabla de la base", "query layer", "capa de consulta", "esquema"],
    "geocodificar": ["direccion", "domicilio", "calle ", "avenida", "av.", "colonia", "codigo postal", "geocodif",
                     "ubica la direccion", "donde queda", "que hay en", "que direccion", "cerca de aqui",
                     "cercanos", "cercanas", "mas cercan", "a la redonda", "alrededor", "hospitales", "farmacias",
                     "gasolineras", "bancos", "restaurantes", "supermercados", "hoteles", "paradas", "openstreetmap",
                     "nominatim", "lugares cerca"],
    "graficas": ["grafica", "grafico", "graficame", "chart", "barras", "pastel", "pay", "histograma",
                 "dispersion", "diagrama de", "plot", "apilad", "tabla dinamica", "tabla resumen", "tabla en el layout"],
    "proyecto": ["revisa el proyecto", "revisa mi proyecto", "analiza el proyecto", "analiza mi mapa", "revisa el mapa",
                 "lento", "tarda en dibujar", "problemas del mapa", "problemas del proyecto", "capas rotas",
                 "empaqueta", "empaquetar", "paquete", "compartir el proyecto", "comparte el proyecto",
                 "llevar el proyecto", "mandar el proyecto", "zip del proyecto", "comprime el proyecto"],
    "calidad": ["calidad", "invalid", "duplicad", "topolog", "traslap", "huecos", "corrige", "repara", "limpia", "encima", "astilla", "nulos", "vacios",
                "revisa la capa", "revisa los datos", "errores en la capa", "agrega un campo", "agrega el campo",
                "renombra el campo", "renombra la columna", "borra el campo", "elimina el campo", "quita el campo",
                "esquema", "columnas"],
    "menus": ["complemento", "plugin", "menu", "boton", "abre el", "abre la", "abre los", "abreme", "abrir el",
              "lanza", "ventana", "dialogo", "cuadro de dialogo", "llena", "rellena", "formulario", "barra de "
              "herramientas", "que complementos", "para que sirve el"],
    "flujo": ["modelo", "modelador", "flujo", "guarda los pasos", "guarda el proceso", "automatiza",
              "abre la herramienta", "abre el algoritmo", "abre la ventana", "ventana de", "que sigue",
              "siguiente paso", "que hago despues", "que mas puedo hacer"],
    "ayuda": ["como se", "como hago", "como puedo", "donde esta", "que es ", "para que sirve", "ayuda",
              "manual", "documentacion", "tutorial", "explicame"],
    "geoproceso": ["buffer", "bufer", "area de influencia", "zona de influencia", "alrededor de", "recorta", "recorte",
                   "clip", "corta ", "disuelve", "disolver", "disolucion", "intersect", "diferencia", "quita de",
                   "quita lo que", "fuera de", "junta", "fusiona", "combina", "une las capas", "reproyect",
                   "transforma a", "pasa a utm", "a utm", "epsg", "centroide", "centro de cada", "punto dentro",
                   "en cada", "por cada", "cuantas hay en", "cuantos hay en", "union espacial", "join espacial",
                   "une los atributos", "donde cae", "en que municipio", "en que estado", "a cada"],
    "geoia": ["objetos", "aciertos", ".pdf", "carta geologica", "pdf", "vectoriza", "vectorizar", "digitaliza", "a vector", "a poligonos", "escaneado", "escaneada", "con ia", "la ia", "de ia", "usando ia", "una ia", "ia geoespacial", "inteligencia artificial", "geoia", "geoai", "aprendizaje", "machine learning",
              "deep learning", "modelo preentrenado", "modelo entrenado", "red neuronal", "onnx", "clasifica la imagen",
              "clasifica el raster", "clasificacion supervisada", "clasificacion de cobertura", "cobertura de suelo",
              "cobertura del suelo", "uso de suelo", "manglar", "muestras", "entrenamiento", "random forest",
              "agua", "inundac", "inundad", "cuerpos de agua", "ndwi", "sar", "radar", "sentinel-1", "cambio",
              "cambios", "antes y despues", "susceptib", "deslizamiento", "deslave", "remocion en masa",
              "multicriterio", "ponderad", "aptitud", "riesgo", "detecta", "detectar", "deteccion", "segmenta",
              "arboles", "copas", "autos", "carros", "aviones", "barcos", "edificios", "huellas", "techos",
              "caminos", "onnxruntime", "instala", "descarga el modelo", "sam ", "segment anything"],
    "teledeteccion": ["satelite", "que cambio", "zonas dudosas", "exactitud", "landsat", "sentinel", "ndvi", "ndwi", "ndbi", "mndwi", "ndsi", "savi", "evi", "nbr", "banda",
                      "composicion", "falso color", "color natural", "rgb", "satelit", "imagen", "clasificacion",
                      "supervisad", "k-means", "kmeans", "deforest", "cobertura vegetal", "vegetacion", "espectral",
                      "reflectancia", "escena"],
    "riesgo": ["inundab", "inundacion", "deslizamient", "remocion", "riesgo", "peligro", "susceptib", "proximidad",
               "cercania", "multicriterio", "ponderad", "uso de suelo", "cambio de uso", "conservacion"],
    "lote": ["todas las capas", "en lote", "script", "pyqgis", "automatiza", "carpeta", "todos los poligonos",
             "sin intervencion", "encadena", "por cada", "atlas"],
    "terreno": ["geomorfolog", "strahler", "hipsometr", "gravelius", "compacidad", "morfometr", "depresion", "acumulacion",
                "rugosidad", "cauce principal", "algebra de mapas", "calculadora raster", "pendiente", "slope", "sombread", "cuenca", "subcuenca", "drenaje", "escurrimiento", "parteaguas", "hillshade", "relieve", "orientacion", "aspect", "laderas",
                " tin", "interpola", "triangula", "idw", "delaunay",
                "curvas de nivel", "curvas cada", "isolinea", "isohipsa", "contorno", " mde", "dem", "modelo digital",
                "modelo de elevacion", "terreno", "topograf", "altimetr"],
}

# Palabras clave en inglés, portugués y francés (sin acentos, como las deja normalize).
KEYWORDS_I18N = {
    "revision": ["check my map", "whats missing", "what is missing", "colorblind", "color blind", "revise o meu mapa",
                 "revise meu mapa", "verifique meu mapa", "corrija meu mapa", "o que falta", "modo aula", "a mao",
                 "verifie ma carte", "revise ma carte", "corrige ma carte", "ce qui manque", "mode classe",
                 "a la main", "by hand", "daltonien", "daltonico"],
    "fuentes": ["eonet", "metar", "nasa", "noaa", "buscar por zona",
                "piramide de poblacion", "piramide de edades", "population pyramid", "piramide etaria",
                "pyramide des ages", "saldo migratorio", "migracion interna", "net migration", "afromexican",
                "afrodescendiente", "lengua indigena", "poblacion urbana", "crecimiento de la poblacion",
                "population growth", "crescimento populacional", "economicamente activa", "todo el pais",
                "descarga", "descargar", "descargame", "bajame", "baja la carta", "baja las cartas", "inegi",
                "marco geoestadistico", "continuo de elevaciones", "cem ", "municipios de", "estados de mexico",
                "fuentes de datos", "carta topografica", "cartas topograficas", "download", "fetch the chart",
                "data sources", "baixe", "baixar", "fontes de dados", "telecharge", "telecharger",
                "sources de donnees", "de todas las cartas", "de las cartas", "cartas descargadas",
                "de cada carta", "all charts", "downloaded charts", "todas as cartas", "cartas baixadas",
                "toutes les cartes", "cartes telechargees", "cartas", "charts", "les cartes", "the chart",
                "a carta h", "la carta h", "indice de cartas", "chart index", "colombia", "igac", "brasil", "brazil",
                "ibge", "peru", "argentina", "ign", "plancha", "planchas", "folha", "folhas", "hoja", "hojas",
                "censo", "census", "recenseamento", "recensement", "por municipio", "por ageb", "por manzana",
                "por localidad", "by municipality", "par commune", "uso de suelo", "uso del suelo", "land use",
                "land cover", "uso do solo", "occupation du sol", "usv", "conabio", "conanp", "areas naturales protegidas",
                "areas protegidas", "anp", "ramsar", "aicas", "ecorregion", "ecoregion", "regiones prioritarias",
                "terrestres prioritarias", "hidrologicas prioritarias", "marinas prioritarias", "protected areas",
                "areas protegidas", "aires protegees"],
    "clima": ["estacion", "estaciones", "smn", "conagua", "climatologic", "weather station", "climate station",
              "estacao", "estacoes", "stations climatolog", "station meteo", "normales climatologicas",
              "datos diarios", "estaciones meteorologicas", "station", "stations", "climograma", "climogram",
              "climograph", "ombrotermico", "koppen", "garcia", "clima de la estacion", "climate of station",
              "climogramme", "climat de la station", "mapa de climas", "mapa de clima", "isoyetas", "isotermas",
              "climate map", "isohyets", "isotherms", "carte des climats", "rasters de clima"],
    "sismos": ["sismo", "sismos", "temblor", "temblores", "terremoto", "terremotos", "sismologico", "ssn",
               "sismicidad", "epicentro", "epicentros", "earthquake", "earthquakes", "seismic", "seismicity",
               "quake", "quakes", "terremoto", "terremotos", "sismicidade", "tremor", "tremores", "seisme",
               "seismes", "sismicite", "gutenberg", "richter", "hipocentro", "subduccion", "emsc", "usgs"],
    "geologia": ["prospecc", "potencial minero", "zonas mineralizadas", "alteracion hidrotermal", "yacimiento", "geologic", "geologica", "geologicas", "geologico", "geological", "geologique", "sgm",
                 "servicio geologico", "carta geologica", "cartas geologicas", "geologico-minera", "contactos",
                 "fallas", "estructuras geologicas"],
    "notas": ["recuerda que", "recuerdalo", "anota que", "toma nota", "tus notas", "mis notas", "olvida la nota",
              "que recuerdas", "remember that", "your notes", "my notes", "forget the note", "what do you remember",
              "lembre que", "lembre-se", "anote que", "suas notas", "esqueca a nota", "souviens-toi", "rappelle-toi",
              "retiens que", "tes notes", "mes notes", "oublie la note"],
    "vista": ["zoom to", "zoom in", "zoom out", "select ", "selection", "hide", "show ", "center on", "centre sur",
              "go to", "turn on", "turn off", "visible", "map view", "full extent", "coordinate", "latitude",
              "seleciona", "selecao", "esconde", "mostra", "centraliza", "liga a", "desliga", "extensao total",
              "selectionne", "selection", "masque", "affiche", "centre la", "emprise", "coordonnee", "vue de carte"],
    "estilo": ["paint", "colour", "color ", "style", "symbol", "categoriz", "graduated", "ramp", "transparen",
               "opacity", "outline", "fill", "label", "choropleth", "classes", "highlight", "pretty", "nicer",
               "heat map", "heatmap", "proportional", "pinte", "colore", "estilo", "simbolog", "rotulo", "rotule",
               "opacidade", "mapa de calor", "peins", "colorie", "symbolog", "etiquet", "opacite", "carte de chaleur",
               "contour", "remplissage", "joli", "green", "blue", "yellow", "vert ", "bleu", "jaune", "rouge",
               "vermelho", "amarelo", "azul", "palette", "paleta", "wada", "sanzo", "harmon"],
    "capas": ["rename", "remove the layer", "delete the layer", "load ", "add the layer", "open the file", "crs",
              "projection", "epsg", "basemap", "base map", "satellite", "filter", "new layer", "save", "export",
              "duplicate", "move the layer", "to the top", "to the bottom", "project title", "renomeie", "renomeia",
              "remova a camada", "carregue", "carrega", "nova camada", "salve", "salva", "exporte", "mapa base",
              "filtre", "filtro", "duplique", "renomme", "supprime la couche", "retire la couche", "charge",
              "nouvelle couche", "enregistre", "exporte", "fond de carte", "filtre", "duplique", "scr", "src"],
    "versiones": ["point shifts", "deslocamentos", "deplacements", "versions", "versoes", "map changes between",
                  "mapa de mudancas", "carte des changements"],
    "datos": ["empty field", "duplicate", "null", "statistics", "group by", "hectares", "campos vazios", "duplicad",
              "estatistica", "champs vides", "doublon", "statistique", "how many", "how much", "which ", "largest", "smallest", "biggest", "highest", "lowest", "most populated",
              "top ", "rank", "sort", "summary", "summarize", "table", "attribute", "area", "measure", "hectare",
              "perimeter", "length", "new field", "calculated field", "field calculator", "column", "join",
              "average", "mean", "total", "statistic", "quant", "quais", "qual e", "maior", "menor", "mais popul",
              "resuma", "resumo", "tabela", "atribut", "meca", "medir", "comprimento", "campo novo", "novo campo",
              "media", "estatistic", "combien", "quel", "quelle", "plus grand", "plus petit", "plus peupl",
              "resume", "attributaire", "superficie", "mesure", "longueur", "nouveau champ", "champ calcule",
              "moyenne", "statistique"],
    "raster": ["raster", "dem", "elevation", "altitude", "ndvi", "band", "infrared", "landsat", "sentinel", "zonal",
               "pixel", "raster calculator", "mde", "elevacao", "banda", "infravermelho", "mnt", "bande",
               "infrarouge", "calculatrice raster"],
    "layout": ["layout", "print", "page", "legend", "scale bar", "north arrow", "title", "pdf", "png", "export",
               "guides", "grid", "logo", "letter size", "landscape", "portrait", "a4", "a3", "frame", "shape",
               "rectangle", "circle", "legenda", "barra de escala", "seta", "titulo", "folha", "paisagem", "retrato",
               "imprim", "mise en page", "legende", "barre d'echelle", "fleche", "titre", "feuille", "paysage",
               "reperes", "quadrillage", "cadre"],
    "procesos": ["buffer", "clip", "intersect", "union", "dissolve", "centroid", "reproject", "distance", "calculate",
                 "count", "polygon", "voronoi", "density", "slope", "interpolat", "geoprocess", "algorithm",
                 "processing", "convert", "vectoriz", "rasteriz", "simplif", "smooth", "merge", "extract",
                 "within", "near", "repair", "fix geometr", "convex hull", "random", "recorte", "interseca",
                 "dissolva", "centroide", "reproje", "calcule", "conte", "poligono", "algoritmo", "processamento",
                 "converta", "simplifique", "junte", "extraia", "tampon", "decoupe", "intersection", "fusionne",
                 "centroide", "reprojet", "calcule", "compte", "polygone", "traitement", "algorithme", "convertis",
                 "simplifie", "extrais"],
    "analisis": ["best place", "best location", "best site", "where should", "melhores locais", "onde conv", "meilleurs endroits",
                 "basin", "watershed", "drainage", "land use", "vegetation", "nearest", "thematic", "folder",
                 "products", "organize", "groups", "workflow", "bacia", "drenagem", "uso do solo", "vegetacao",
                 "tematic", "pasta", "organize", "bassin", "occupation du sol", "thematique", "dossier", "organise"],
    "codigo": ["code", "python", "pyqgis", "script", "codigo"],
    "sql": ["postgis", "postgre", "st_", "spatial index", "spatial table", "indice espacial", "tabela espacial",
            "index spatial", "table spatiale", "sql", "virtual layer", "query", "postgis", "postgres", "database", "geopackage", "connection", "schema",
            "camada virtual", "consulta", "banco de dados", "conexao", "couche virtuelle", "requete",
            "base de donnees", "connexion"],
    "geocodificar": ["address", "street", "avenue", "zip code", "postal code", "geocod", "where is", "what is at",
                     "nearby", "closest", "around", "hospitals", "pharmacies", "gas stations", "restaurants",
                     "hotels", "endereco", "rua ", "proximo", "perto de", "hospitais", "farmacias", "adresse",
                     "rue ", "pres de", "a proximite", "hopitaux", "pharmacies"],
    "graficas": ["chart", "graph", "plot", "bar chart", "pie", "histogram", "scatter", "grafico", "histograma",
                 "dispersao", "graphique", "diagramme", "camembert", "histogramme", "nuage de points"],
    "proyecto": ["review the project", "check the project", "check my project", "analyze the project", "slow",
                 "broken layers", "package", "zip the project", "share the project", "revise o projeto",
                 "analise o projeto", "lento", "empacot", "compartilhar o projeto", "verifie le projet",
                 "analyse le projet", "lent", "empaquet", "partager le projet"],
    "calidad": ["quality", "invalid", "duplicate", "topolog", "overlap", "sliver", "null", "empty", "check the layer",
                "check the data", "add a field", "rename the field", "delete the field", "remove the field",
                "columns", "qualidade", "invalid", "duplicad", "sobrepost", "nulos", "vazios", "revise a camada",
                "adicione um campo", "renomeie o campo", "apague o campo", "qualite", "invalide", "doublon",
                "chevauch", "nulles", "vides", "ajoute un champ", "renomme le champ", "supprime le champ"],
    "menus": ["plugin", "menu", "button", "open the", "launch", "window", "dialog", "fill in", "form", "toolbar",
              "complemento", "botao", "abra o", "abra a", "janela", "preencha", "formulario", "barra de ferramentas",
              "extension", "bouton", "ouvre le", "ouvre la", "fenetre", "remplis", "formulaire", "barre d'outils"],
    "flujo": ["model", "modeler", "workflow", "save the steps", "automate", "open the tool", "open the algorithm",
              "what next", "next step", "modelo", "modelador", "fluxo", "automatiz", "proximo passo", "o que segue",
              "modele", "modeleur", "flux", "automatis", "etape suivante", "et ensuite"],
    "ayuda": ["how do i", "how to", "how can i", "where is", "what is ", "what does", "help", "manual",
              "documentation", "tutorial", "explain", "como faco", "como posso", "onde fica", "o que e ", "ajuda",
              "explique", "comment ", "ou est", "qu'est-ce", "a quoi sert", "aide", "explique"],
    "geoproceso": ["buffer", "clip", "dissolve", "intersect", "difference", "merge", "reproject", "to utm",
                   "centroid", "points in polygon", "spatial join", "in each", "for each", "recorte", "dissolva",
                   "diferenca", "junte", "reproje", "centroide", "uniao espacial", "em cada", "tampon", "decoupe",
                   "fusionne", "difference", "reprojet", "jointure spatiale", "dans chaque"],
    "geoia": ["pdf", "vectoriz", "digitiz", "scanned", "with ai", "artificial intelligence", "geoai", "machine learning",
              "deep learning", "pretrained", "neural", "onnx", "classify the image", "supervised classification",
              "land cover", "mangrove", "samples", "training", "random forest", "water", "flood", "ndwi", "sar",
              "radar", "change detection", "before and after", "susceptib", "landslide", "multicriteria",
              "weighted", "suitability", "risk", "detect", "segment", "trees", "cars", "planes", "ships", "boats",
              "buildings", "footprints", "roofs", "roads", "com ia", "inteligencia artificial", "classifique a imagem",
              "cobertura do solo", "manguezal", "amostras", "agua", "inundac", "deslizamento", "detecte", "arvores",
              "carros", "avioes", "navios", "edificios", "estradas", "avec l'ia", "intelligence artificielle",
              "classe l'image", "classification supervisee", "occupation du sol", "echantillons", "eau ",
              "inondation", "glissement", "detecte", "arbres", "voitures", "avions", "navires", "batiments",
              "routes"],
    "teledeteccion": ["landsat", "sentinel", "ndvi", "ndwi", "ndbi", "band", "composite", "false colo", "satellite",
                      "image", "classif", "supervis", "k-means", "deforest", "vegetation", "spectral", "imagem",
                      "bandas", "composicao", "falsa cor", "desmatamento", "vegetacao", "bande", "composition",
                      "fausses couleurs", "satellit", "vegetal", "spectral"],
    "riesgo": ["flood", "landslide", "mass movement", "risk", "hazard", "suscept", "proximity", "multicriteria",
               "weighted", "land use", "conservation", "inundac", "inundav", "deslizament", "escorregament", "risco",
               "proximidade", "multicriterio", "uso do solo", "inondab", "inondation", "glissement", "risque",
               "proximite", "multicritere", "occupation du sol"],
    "lote": ["all layers", "batch", "script", "pyqgis", "automat", "folder", "all polygons", "for each", "atlas",
             "todas as camadas", "lote", "pasta", "para cada", "toutes les couches", "lot", "dossier", "pour chaque"],
    "terreno": ["geomorpholog", "geomorfolog", "strahler", "hypsometr", "hipsometr", "gravelius", "compactness", "compacidade", "compacite",
                "morphometr", "morfometr", "depression", "depresso", "flow accumulation", "flow direction",
                "ruggedness", "rugosidade", "rugosite", "main channel", "canal principal", "chenal principal",
                "map algebra", "algebra de mapas", "algebre", "raster calculator", "slope", "hillshade", "watershed", "basin", "catchment", "drainage", "relief", "aspect", "contour", "dem", "terrain", "topograph", "elevation model",
                "declividade", "sombreamento", "curvas de nivel", "pente", "ombrage", "courbes de niveau",
                "exposition", "mnt"],
}
for _cat, _words in KEYWORDS_I18N.items():
    KEYWORDS.setdefault(_cat, [])
    KEYWORDS[_cat].extend(w for w in _words if w not in KEYWORDS[_cat])

# «hazme un mapa…», «fais une carte…»: un mapa terminado. No lo son el mapa base, el de calor o el de pendientes.
_MAKE_MAP = re.compile(
    r"\b(?:haz\w*|hace\w*|quiero|ocupo|arma\w*|necesito|prepara\w*|genera\w*|crea\w*|ayud\w*|saca\w*|disena\w*|monta\w*|dame|entrega\w*|"
    r"representa\w*|ver|make|create|need|want|design|put together|prepare|build|faca|faz|preciso|monte|crie|quero|fais|faut|cree\w*|veux)\b"
    r".{0,60}\b(?:mapas?|maps?|cartes?|laminas?|planos?|layouts?|poster|diapositivas?|plantillas?)\b|"
    r"^\W*(?:un |una |el |a |une |um )?(?:mapas?|maps?|cartes?|laminas?)\b|\b(?:mapa|map|carte)\b.*\b(?:mexico|pais|nacional|country)\b")
_OTHER_MAP = re.compile(
    r"\b(?:mapas?|maps?|cartes?) (?:base|de (?:calor|fondo|bits|climas?|pendientes?|sombras|isoyetas|isotermas|densidad|riesgo|cobertura)|"
    r"mundial|of slopes?|de chaleur)\b|\b(?:base|heat|slope|climate)[ -]?maps?\b|\bfond de carte\b")
_LOOK = re.compile(
    r"\b(?:pastel\w*|wada|sanzo|lamina|bivariad\w*|bivariate|layouts?|mise en page|leyenda|simbologia|legend\w*|encabezado|titular|titulos?|subtitulos?|"
    r"title|titre|rosa de los vientos|barra de escala|escala grafica|scale ?bar|ranking|tonos? (?:suaves?|claros?)|colores (?:suaves|tenues|claros)|"
    r"(?:colores )?suavecit[oa]s?|elabor[oa]\w*|protagonista|mi nombre|en un mapa|representa\w* .*\ben el pais|mont\w+ en una hoja)\b")
# mapas dibujados: el estilo se dice sin nombrar el mapa («los estados en acuarela», «algo como lo de John Nelson»)
_DRAWN = re.compile(
    r"\bnelson\b|\bacuarelas?\b|\bwater ?colou?r\w*|\baquarel\w+|\btolkien\b|\btierra media\b|\bmiddle earth\b|\bterra media\b|\bterre du milieu\b|"
    r"\banillos\b|\bplumilla\b|\ba (?:pura )?tinta\b|\bachurad\w*|\bhachur\w*|\btanaka\b|\blego\b|\bladrillitos\b|\bjoy division\b|\bcinematograf\w*|"
    r"\b(?:a|de) lapiz\b|\bboceto\b|\bafiches?\b|\bcartel\b|\b(?:papel|hoja) (?:viejo|doblad|arrugad|gastad|desgastad|con dobleces)\w*|"
    r"\b(?:lo demas|el resto|todo|todo lo demas) (?:en |y )?(?:gris|blanco y negro|borros\w*)\b|\bdesenfoc\w*|\bdesenfoque\b|\bflot(?:e|ando)\b|"
    r"\bhundid[oa]\b|\brelieve (?:muy |bien )?(?:dramatic|cinematograf|oblicu)\w*|\b(?:polo|pole) (?:sur|norte|sud|nord)\b|\b(?:south|north) pole\b|\bplanisferio\b|"
    r"\b(?:en|como) un globo\b|\bdesde el espacio\b|\b(?:orillas|bordes) oscur\w*|\bbarras por ano\b|\bmapa de cuento\b")
# con un layout abierto en el proyecto, estas palabras hablan de él aunque no lo digan («y ahora en oscuro»)
_ABOUT_LAYOUT = re.compile(
    r"\b(?:resalt\w*|destac\w*|destaque|ilumin\w*|enfoc\w*|enfoque|apag\w*|opac\w*|atencion|zona|fondo|hoja|pagina|papel|marco|recuadro|cuadricula|"
    r"reticula|coordenadas|norte|flecha|escala|letras?|textos?|tipografia|negritas?|nota|notita|letrero|fuente|autor|firma|fecha|creditos|logo\w*|"
    r"mapita|ubicacion|localizacion|columnas|segmentos|tramos|barra|primeros|mayores|mas altos|top|historias?|stories|instagram|facebook|linkedin|tiktok|publicacion|cuadro de simbolos|redes|"
    r"diapositiva|presentacion|proyect\w*|imprimir|impresion|vertical|horizontal|estilo|modo|oscur\w*|claro|colores|combinacion|paleta|version|"
    r"ahora|mejor|tambien|mismo|otro|otra|lo pones|lo quiero|se vea|origen de los datos|cambialo|ponle|mapa|carta|exporta\w*|esquina|arriba|abajo|debajo|dentro)\b")


def wants_map(request, context=None):
    """¿Pide un mapa terminado, o cambiar el aspecto de uno? (aunque no diga «layout» ni nombre el estilo)."""
    n = normalize(request)
    if _LOOK.search(n) or (_MAKE_MAP.search(n) and not _OTHER_MAP.search(n)) or _DRAWN.search(n):
        return True
    best = max(category_scores(request).values(), default=0)
    layouts = re.findall(r"^\s*- layout '([^'\n]+)'", context or "", re.M)
    if _OTHER_MAP.search(n):
        return False
    if not best and re.search(r"\b(?:arma\w*|haz\w*|hazme|crea\w*|prepara\w*|disena\w*|make|design|faca|fais)\b", n):
        return True                         # «arma algo limpio donde se note…»: no habla de otra herramienta
    if not layouts:
        return False
    named = any(re.search(r"\b%s\b" % re.escape(normalize(x)), n) for x in layouts if len(x) > 3)
    return best < 8 and (named or bool(_ABOUT_LAYOUT.search(n)))


_TAB_WORDS = re.compile(r"\b(?:mapas?|pestanas?|maps?|tabs?|onglets?|cartes?|abas?|lado|side|junto|hoja|lamina|izquierda|derecha)\b")
_TAB_LINE = re.compile(r"^- mapa '(.+?)'(?: \(activo\)|: |$)", re.M)


def tab_tools(request, context=None):
    """Las herramientas de los mapas con pestañas, si el proyecto tiene varios y la petición habla de ellos («lo de Pesca»)."""
    names = _TAB_LINE.findall(context or "")
    if len(names) < 2:
        return []
    n = normalize(request)
    words = {w for name in names for w in normalize(name).split() if len(w) > 3 and not w.isdigit()}
    return list(CATEGORIES["mapas"]) if _TAB_WORDS.search(n) or words & set(re.findall(r"\w+", n)) else []


# Herramientas que se piden sin nombrar su tema («¿cuánta gente vive en Quito?», «ése no es», «repite Zona de escuelas»): se describen por
# lo que dice la frase o por lo que hay en el proyecto. Orden: patrón de la frase, patrón del contexto (None = no importa), herramientas.
_PICK = r"^(?:(?:si|y|ahora|quiero|usa\w*|baja\w*|trae\w*|descarga\w*|compara\w*|abre|carga\w*|agrega\w*|open|load)\s+)*(?:la|el|the)?\s*" \
        r"(?:(?:opcion|numero|number)\s+)?(?:\d{1,2}|primera|segunda|tercera|cuarta|ultima)\b"
_PROC = r"Procedimientos guardados"
_FOUND = r"campos: [^\n]*revision:String"
_CHANGES = r"\n\s*- [^\n]*(?:Cambios|→)[^\n]*raster"
_CHARTS = r"Cartas geológicas del SGM descargadas"
_TASKS = [
    (_PICK + r"|\bla \d{1,2} (?:con|y|esta|va) |\b(?:primera|segunda) (?:con|y)\b|cuadricula mundial|de la cuadricula", None,
     ("download_world_data", "compare_data_sources", "connect_data_service")),
    (r"(?=.*\b(?:carreteras?|autopistas?|caminos?|libramientos?|vias?|tren(?:es)?|ferrocarril\w*|ferrovia\w*|rieles|roads?|highways?|rail\w*|"
     r"rodovias?|estradas?|routes?|autoroutes?|voies?|chemins?)\b)"
     r"(?=.*\b(?:tra[zs]\w*|trac\w*|disen\w*|design\w*|proyect\w*|projet\w*|prop[ou]n\w*|comuni[cq]\w*|conect\w*|normas?|especificacion\w*|standards?|"
     r"radio|curvas?(?! de nivel)|rasante|anteproyecto|alignment|ruta|nuev[oa]s?|new|cumplen?)\b)|"
     r"\b(?:carretera|autopista|camino|tren|ferrocarril|road|railway)\b.*\b(?:de|entre|desde|from|between|una)\b.+\b(?:a|y|hasta|to|and|con)\b|"
     r"\bcurvas?\b.*\btipo (?:et|[abcd])\d?\b", None, ("design_route", "route_standards")),
    (r"^(?:y |ahora|lo mismo|now|repit\w*|prueba)\b|\bevit\w*|\bkm/h|\bvelocidad\b|pendiente", r"Cortes y terraplenes", ("design_route",)),
    (r"^(?:y |ahora|mejor|now|gira\w*|hazl[oa])\b|\bdesde\b|\bfrom the\b|relieve|paredes|escalon\w*|\bcurvas\b|gruesas|estira\w*|exagera\w*|sube\w*|vuelta|guarda\w*|"
     r"archivo|pagina web|telefono|\bglb\b|\bconos?|cilindros?|esferas?|tubos?|muros?|\balt[ao]\b|altura", r"Escena 3D abierta", ("view_3d", "export_3d", "relief_3d", "style_3d")),
    (r"geomor(?:f|ph)|morfometr|morphometr|hipsometr|hypsometr|gravelius|\b(?:franjas?|rangos) de \d+ ?m|\botra vez, cada \d+ ?m|"
     r"(?=.*\b(?:cuencas?|subcuencas?|watersheds?|basins?|bacias?|bassins?)\b)(?=.*(?:excel|graficas?|forma|tabla|altitud|drenaje|medir|mide|compara))", None,
     ("basin_geomorphology", "basin_morphometry", "hypsometric_curve")),
    (r"\b3 ?-?d\b|tres dimensiones|tridimensional|three dimensions|trois dimensions|\b(?:escena|scene|cena|maqueta|blender|stl|extru\w+|volumen)\b|"
     r"\bimpr\w+ 3|\bterrazas\b|\b(?:levanta\w*|raise|eleva\w*)\b", None, ("view_3d", "export_3d", "relief_3d", "style_3d")),
    (r"simbologia avanzada|advanced symbology|symbologie avancee|\barc ?gis\b|\.?lyrx\b", None, ("open_symbology", "export_arcgis_style")),
    (r"\barc ?gis\b|\b(?:galeria|gallery|galerie)\b", None, ("use_arcgis_gallery",)),
    (r"\befectos?\b|\beffects?\b|\befeitos?\b|\beffets?\b|luciernaga|firefl|vaga-?lume|luciole|acuarela|watercolo|aquarel|tanaka|punteado|stippl|pontilhado|pointill|"
     r"papel recortado|paper ?cut|esferas? de|canicas|marbles|oleaje|achurad|hachur|punto de cruz|cross.stitch|grabado|wood ?cut|humo|smoke|neon|glow|brill|"
     r"\bcubos\b|\bcubes\b|dibujad|drawn|a pluma|desvanec|\bfade\b|ensanch|iluminad|illuminat|lineas de agua|water ?lines", None, ("apply_symbol_recipe",)),
    (r"punto de cruz|cross.stitch|ponto cruz|point de croix|bordad|grabado|wood ?cut|despeg|peel|calcomania", r"\n\s*- layout '", ("edit_layout_page",)),
    (r"luces de colores|colou?red lights|grafito|graphite|grafite|cromatic|chromati|bruma|niebla|neblina|\bmist\b|\bfog\b|nevoa|brume|brouillard|guijarro|pebble|seixo|galet|falso 3|fake 3|faux 3|"
     r"achurad|hachur|terrazas|terraces|oblicu|obliqu|(?:sombreado|relieve|hillshade|relief|relevo) (?:artistic|bonit|difer|ambient|estilo)", None, ("terrain_style",)),
    (r"cuant\w* (?:gente|personas|habitantes)|how many people|poblacion (?:estimada|que vive)|\bestima\w* la poblacion|"
     r"\b(?:edificios|construcciones|buildings|batiments|predios|calles|streets|ruas|rios y lagos|rivers and lakes|uso del suelo de overture|"
     r"farmacias|pharmacies|hospital\w*|escuelas|schools|restaurantes|hoteles|gasolineras|bancos)\b[^?]* (?:de|en|a|in|of|del|do|da|cerca|alrededor) |"
     r"\b(?:limites|municipios|barrios|localidades|provincias|estados) de |divisi\w* en |"
     r"cobertura|cubierto|cubria|mancha urbana|urbaniz\w*|se extendio|deforest\w*|bosque|arbol\w*|forest\w*|"
     r"luz nocturna|luces de noche|night lights?|brillo nocturno|ilumin\w*|poblacion en cuadricula|"
     r"-?\d{1,2}\.\d+,? -?\d{1,3}\.\d+", None, ("download_world_data",)),
    (r"\bfuentes?\b|que (?:datos|informacion)|datos abiertos|(?:sacar|consigo|consigue|existe|hay publicado)|what data|quais dados|quelles donnees", None,
     ("find_data_sources", "compare_data_sources")),
    (r"\b(?:compar\w*|cruza\w*|combina\w*|mezcla\w*|compatib\w*|diferencia)\b", None, ("compare_data_sources",)),
    (r"\b(?:hdx|portal\w*|datos abiertos|datos\.gob\.mx)\b", None, ("search_open_portal",)),
    (r"\bbitacora|historial|registro de (?:operaciones|pasos)|que (?:has|hemos|llevamos) hecho|operaciones (?:que hiciste|dieron)|"
     r"(?:como|con que pasos) (?:se )?(?:hice|hizo|obtuvo|salio)|de donde salio|origen de|how did i|work log", None, ("work_log", "clear_work_log")),
    (r"\binforme|\breporte|documento tecnico|\breport\b|relatorio|rapport", None, ("write_report", "check_report")),
    (r"satelit\w*|sentinel|desde el espacio|satellite", None, ("satellite_change",)),
    (r"\b(?:prospec\w*|minerales?|mineraliz\w*|yacimientos?|explora\w* miner\w*|potencial minero|oro|plata|cobre|gold|silver|copper|ouro|prata|cuivre|"
     r"zinc|litio|alterac\w*|alterad\w*|hidrotermal\w*|muestre\w*|muestras|sampling|sample|blancos? de explorac\w*|mineral|minier\w*)\b", None, ("mineral_targets", "gold_targets")),
    (r"\b(?:cambi\w*|volvi\w*|gan\w* y perd\w*|matriz|transicion\w*|compar\w*|dudosas|pasa de)\b", r"\n\s*- [^\n]*\] raster[^\n]*\n\s*- [^\n]*\] raster",
     ("class_change", "compare_periods")),
    (r"\b(?:puntos?|sitios?|exactitud|acierta|acierto|comprobar|validar|como salio)\b", _CHANGES, ("change_check_points", "change_accuracy")),
    (r"procedimientos?|procedures?|procedimentos?|\bpasos\b|\bpeticiones\b|\bpedidos\b|\brecetas?\b|\bflujo\b|lo que (?:hiciste|hicimos|acabas)|"
     r"\brepetir\b|\bguard(?:a|ar|alo|es)\b|\bgraba\w*|owen\.json", None,
     ("save_procedure", "list_procedures", "describe_procedure", "run_procedure", "preview_procedure_file", "import_procedure")),
    (r"\bimport\w*|\bguardalo\b|quedate con el|agregalo", None, ("import_procedure", "preview_procedure_file")),
    (r"\b(?:correcto|incorrecto|dudoso|siguiente|bien|mal|equivoc\w*|no se|si es|ese|esa|eso|salta\w*|nada que ver|sombra|distingue|"
     r"revis\w*|calific\w*|objetos?|incorrectos|buenos|limpia|marcaste|encontraste|review|correct|wrong)\b", _FOUND, ("review_objects", "finish_object_review")),
    (r"\b(?:compar\w*|mide|medir|evalua\w*|precision|aciertos?|atin\w*|detect\w*|encontro|creer|porcentaje|calcula)\b", _FOUND, ("evaluate_objects",)),
    (r"\b(?:edificios|casas|construcciones|arboles|autos|buildings|trees|cars|edificios|batiments)\b", r"\] raster", ("run_ai_model", "download_ai_model")),
    (r"rumbos?|echados?|alterac\w*|alterad\w*|alteration|datos estructurales|structural data|strikes?|dados estruturais|donnees structurales|se inclinan|actitudes", _CHARTS,
     ("load_downloaded", "download_data")),
    (r"rumbos?|echados?|geologi\w*|estructurales", None, ("download_data",)),
]
_TASKS = [(re.compile(a), re.compile(b) if b else None, tools) for a, b, tools in _TASKS]


def task_tools(request, context=None):
    """Herramientas que el modelo necesita ver descritas aunque la frase no traiga palabras de su categoría."""
    n, ctx, out = normalize(request), "\n" + (context or ""), []
    for asked, there, tools in _TASKS:
        if asked.search(n) and (there is None or there.search(ctx)):
            out += [t for t in tools if t not in out]
    saved = re.search(_PROC + r"[^\n]*", ctx)
    if saved:                                   # nombra uno de los suyos: «repite Zona de escuelas con Pozos»
        names = [normalize(x) for x in re.findall(r"«([^»]+)»", saved.group(0))]
        if any(x and x in n for x in names):
            out += [t for t in ("run_procedure", "describe_procedure", "export_procedure", "delete_procedure", "save_procedure") if t not in out]
    return out


def map_tools(request, context=None):
    """Herramientas de mapas que se describen para esta petición (sólo las que vienen al caso)."""
    tabs = tab_tools(request, context)
    if not wants_map(request, context):
        return tabs
    n = normalize(request)
    has_layout = bool(re.search(r"^\s*- layout '", context or "", re.M))
    out = ["design_map", "create_normed_layout"]
    if has_layout or re.search(r"\b(?:layouts?|leyenda|simbologia|legend\w*|titulos?|title|titre|encabezado|norte|escala)\b", n):
        out += ["edit_layout_item", "edit_layout_legend", "edit_layout_page", "set_layout_text", "remove_layout_item", "remove_map_grid",
                "export_layout"]
    if re.search(r"\b(?:pastel\w*|wada|sanzo|paletas?|palettes?|combinacion\w*|colou?r\w*|cores|couleurs?|tonos?|tons?|suave\w*)\b", n):
        out += ["apply_pastel_colors", "apply_color_palette", "find_color_palettes"]
    if re.search(r"\b(?:mexico|mexique|pais|nacional|country|censo|census|poblacion|population|populacao|habitantes|viviendas)\b", n):
        out.append("make_population_map")
    if re.search(r"\b(?:bivaria\w*|cruza\w*|relaciona\w*|junto con)\b", n):
        out.append("bivariate_map")
    if _SERIES.search(n) or re.search(r"\b(?:laminas?|hojas?|tableros?|cada)\b", n):
        out += ["create_atlas", "create_dashboard", "export_atlas"]
    return out + [t for t in tabs if t not in out]


DEFAULT_CATEGORIES = ("vista", "estilo", "capas")


_COLOR_WORDS = [c for c in COLORS if len(c) > 3]


# Categorías especializadas: si la frase las nombra, van primero (sus palabras son muy específicas).
_SPECIAL = {"recetas", "teledeteccion", "riesgo", "terreno", "lote", "sql", "geoia", "fuentes", "clima", "geologia", "sismos",
            "practicas", "archivos", "series", "mapas", "mundo", "informes", "procedimientos"}
# Tope de herramientas detalladas: con más, el prompt no cabe bien en la ventana del modelo pequeño. Las demás
# siguen en el índice (con su nombre), así que se pueden usar igual.
MAX_DETAILED = 46
MAX_WITH_MAPS = 40      # las de mapas tienen muchos parámetros: con ellas caben menos de las otras


_CAD_FILE = re.compile(r"\.(?:dwg|dxf|dgn|gdb|mdb|geodatabase|lyrx?|mapx|aprx|pagx|[mlp]pkx?|mxd)\b")
_SERIES = re.compile(
    r"\batlas\b(?! de (?:riesgos?|peligros?))|\bdash ?boards?\b|\btableros?\b|\b(?:en|em) (?:masa|serie)\b.*\bmapas?\b|\bmapas?\b.*\ben (?:masa|serie)\b|"
    r"\b(?:en|in|into|em) (?:\d+|varias|several) (?:hojas|laminas|sheets|folhas|feuilles)\b|"
    r"\b(?:mapas?|laminas?|paginas?|hojas?|maps?|pages?|cartes?|folhas?) (?:\w+ )?(?:por|para|de|for|per|of|pour|par) (?:cada|each|every|chaque)?\b.{0,12}"
    r"\b(?:municip|estado|colonia|cuenca|manzana|block|feature|entidad|localidad|commune)|"
    r"\b(?:un[ao]?|one|une?|um[a]?) (?:mapa|lamina|pagina|hoja|map|page|carte|folha) (?:\w+ )?(?:por|para|de|for|per|of|pour|par) (?:cada|each|every|chaque)\b|"
    r"\b(?:one|a) (?:map|page|sheet) per\b")


def category_scores(request, api=1):
    """{categoría: puntaje} — cuántas palabras clave distintas aparecen (las largas y las especializadas pesan más)."""
    n = normalize(request)
    scores = {}
    for cat, words in KEYWORDS.items():
        if cat == "recetas" and api < 2:     # el modelo v7 no conoce las recetas: su enrutado sigue igual
            continue
        hits = {w for w in words if w in n}
        if hits:
            sc = sum(2 if len(w) >= 7 else 1 for w in hits)
            scores[cat] = sc * (2 if cat in _SPECIAL else 1)
    if "estilo" not in scores and any(c in n for c in _COLOR_WORDS):
        scores["estilo"] = 1
    if api >= 2 and "estilo" in scores and re.search(r"\bpint\w+ .+ de (?:color )?(?:%s)\b" % "|".join(map(re.escape, _COLOR_WORDS)), n):
        scores["estilo"] = max(scores.values()) + 1      # «pinta Brechas de rojo» aunque el mapa se llame «Relieve»
    if _SERIES.search(n):       # mapas en serie y dashboards: sus tres herramientas siempre detalladas
        scores["series"] = scores.get("series", 0) + 8
    if re.search(r"\b[a-i]\s?\d{2}\s?[a-d]\s?\d{2}\b", n):   # una clave de carta 1:50 000 (H13A11)
        scores["fuentes"] = scores.get("fuentes", 0) + 6
    if re.search(r"\bdwgs?\b", n) and "archivos" in KEYWORDS:   # «pon lo que falta para leer DWG»
        scores["archivos"] = max(scores.get("archivos", 0), 6)
    if _CAD_FILE.search(n):      # el archivo manda sobre las palabras de su ruta («D:/Descargas/Cuenca.gdb»)
        scores["archivos"] = max([scores.get("archivos", 0)] + [s + 1 for s in scores.values()])
    return scores


def categories_for(request, api=1):
    scores = category_scores(request, api)
    found = sorted(scores, key=lambda c: -scores[c])
    if found:
        top = scores[found[0]]
        # Una palabra suelta no arrastra una categoría entera cuando otra domina claramente («calcula el NDVI de
        # la imagen» no necesita las 24 herramientas de layout por la palabra «imagen»). Siguen en el índice.
        if top >= 6:
            found = [c for c in found if scores[c] > 1 or scores[c] * 5 > top]
    return found or list(DEFAULT_CATEGORIES)


def _canonical(names, api=1):
    """Orden fijo (el de CATEGORIES), sin importar el puntaje: así dos peticiones distintas comparten trozos
    idénticos del prompt y el motor reaprovecha lo ya leído en vez de volver a leerlo todo."""
    pos = {}
    for i, (cat, members) in enumerate(CATEGORIES.items()):
        for j, nm in enumerate(toolset.map_category(members, api)):
            pos.setdefault(nm, (i, j))
    tail = (len(CATEGORIES) + 1, 0)
    return sorted(names, key=lambda n: (n == "run_pyqgis",) + pos.get(n, tail))


def select_tools(request, available, code_enabled=False, designer=False, wide=False, api=1, maps=(), tasks=()):
    """Devuelve (detalladas, resto) — listas de nombres de herramientas disponibles.

    En el diseñador de layouts las herramientas de layout van siempre (y primero): ahí «el mapa», «mueve»,
    «agranda» o «cambia el texto» se refieren al layout aunque la frase no lo diga.
    """
    cats = ["base"] + (["_terminados"] if maps else []) + (["layout"] if designer else []) + categories_for(request, api)
    if wide:   # razonamiento Mejorado/Complejo: también las categorías vecinas (peticiones de varios pasos)
        cats += [c for c in ("datos", "capas", "geoproceso", "procesos", "estilo") if c not in cats]
    if code_enabled:
        cats.append("codigo")
    chosen = []
    fixed = 1 + (1 if designer else 0)          # base (y layout en el diseñador) siempre completas
    limit = MAX_WITH_MAPS if set(maps) - set(CATEGORIES["mapas"]) else MAX_DETAILED
    for i, cat in enumerate(cats):
        members = list(maps) if cat == "_terminados" else CATEGORIES.get(cat, [])
        names = [nm for nm in toolset.map_category(members, api) if nm in available and nm not in chosen]
        if i > fixed and len(chosen) + len(names) > limit and cat != "codigo":
            continue                            # categoría secundaria que ya no cabe: queda en el índice
        chosen += names
    # «Quiero ver cómo cambia con los años» no trae palabras de ninguna categoría: la animación va detallada.
    if timeline.over_time(normalize(request)):
        chosen += [nm for nm in ("make_time_animation", "list_time_layers") if nm in available and nm not in chosen]
    if site_study.siting(normalize(request)):         # «¿dónde haría falta un centro de salud?»
        chosen += [nm for nm in ("site_study", "open_site_planner") if nm in available and nm not in chosen]
    chosen += [nm for nm in tasks if nm in available and nm not in chosen]
    # Herramientas nuevas sin categoría: siempre detalladas.
    known = {n for names in CATEGORIES.values() for n in toolset.map_category(names, api)}
    chosen += [n for n in available if n not in known and n not in chosen]
    if not code_enabled:
        chosen = [n for n in chosen if n != "run_pyqgis"]
    rest = [n for n in available if n not in chosen and (code_enabled or n != "run_pyqgis")]
    return chosen, rest


def tools_text(registry, request, code_enabled=False, context=None, available=None, wide=False, api=1, compact=False):
    """api 1 = herramientas de siempre (modelo v7, idéntico a antes); api 2 = generales (ver core/toolset.py)."""
    from .designer import in_designer
    allowed = None if available is None else set(available)
    names = [n for n in registry.names() if (allowed is None or n in allowed) and (code_enabled or n != "run_pyqgis")]
    names = toolset.visible(names, api)
    if available is not None and len(names) <= 14:   # modos con pocas herramientas: todas en detalle
        return registry.describe_some(names)
    designer = in_designer(context)
    tasks = task_tools(request, context) if api >= 2 else ()
    chosen, rest = select_tools(request, names, code_enabled, designer=designer, wide=wide, api=api,
                                maps=map_tools(request, context) if api >= 2 else (), tasks=tasks)
    if compact and api >= 2 and not designer and rest:
        from .assistant_context import shortlist
        pool = set(chosen + rest)
        picks = shortlist(registry, request, pool, api, chosen, 15 if wide else 10, context, tasks)
        if picks:
            # Para las categorías originales se conservan parámetros, tipos y riesgo.
            # Solo se acortan las descripciones, nunca se pierde una firma por el límite de diez.
            extra = [n for n in chosen if n not in picks]
            text = "Herramientas candidatas. Si falta una, pide describe_tools o aclara la petición.\n"
            text += registry.describe_some(picks)
            if extra:
                text += "\nOtras firmas disponibles\n" + "\n".join(registry.get(n).signature() for n in extra)
            return text
    if not designer:              # en el diseñador las de layout van primero a propósito
        chosen = _canonical(chosen, api)
    if not rest:
        return registry.describe_some(chosen)
    # Primero lo que casi no cambia entre preguntas (el índice completo, siempre igual, y las herramientas
    # base); al final lo que depende de la petición. El motor reaprovecha la parte fija ya leída y sólo lee
    # lo nuevo: varios segundos menos por pregunta en CPU.
    return ("ÍNDICE DE TODAS (si una no aparece detallada abajo, pide sus parámetros con describe_tools antes "
            "de usarla): " + ", ".join(names) + "\n\nDETALLADAS PARA ESTA PETICIÓN:\n"
            + registry.describe_some(chosen))
