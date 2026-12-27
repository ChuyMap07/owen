# Tabla única de prioridades (owen/providers/priority.py): choques entre reglas en es/en/pt/fr.
# Para cada frase se consultan TODAS las reglas por separado (no sólo la primera) y se revisa:
#   1. que gane la regla esperada (y su primera herramienta);
#   2. que cualquier otra regla que también la entienda sea un choque conocido (priority.OVERLAPS);
#   3. en en/pt/fr, que la traducción la haga la misma fuente que después gana en las reglas;
#   4. que las claves de hojas (24-k, 9g, SF-23-Y-C-IV, G14-C67…) sobrevivan a la corrección de faltas.
# Correr desde la raíz:  python3 pruebas/prioridades_ml.py      (con -v imprime todos los casos)
import sys; import os as _o; _o.environ["OWEN_STRICT_RULES"] = "1"; _d=_o.path.dirname(_o.path.abspath(__file__)); sys.path[:0]=[_d, _o.path.dirname(_d)]
from bateria import CTX as BASE
from owen.core import understand
from owen.providers import priority as P
from owen.providers.rules import normalize_request, parse_intent
from owen.providers.translate_rules import to_spanish

VERBOSE = "-v" in sys.argv
DOWN = ("\n- Estaciones climatológicas SMN [id=smn1] vector/Point, campos: CLAVE:String, SITUACION:String"
        "\nCartas de INEGI descargadas (usa load_inegi_layers para cargar sus capas): F14B24, H13A11; "
        "la más reciente: F14B24"
        "\nEstaciones del SMN: catálogo descargado; con datos: 28001, 28165; la más reciente: 28165"
        "\nCartas geológicas del SGM descargadas: G14-A61, G14-C67; la más reciente: G14-C67"
        "\nHojas descargadas de otros países (usa load_country_layers): Perú 24-k, Brasil SF-23-Y-C-IV; "
        "la más reciente: Perú 24-k")
CTXS = {
    "mapas": BASE + DOWN + "\nMapas del proyecto (pestañas):\n- mapa 'Base' (activo)\n- mapa 'Geología': Fallas",
    "cad": BASE.replace("Capas:\n", "Capas:\n- lotes · líneas [id=lin1] vector/LineString, campos: capa:String\n") + DOWN,
    "cuenca": BASE.replace("Capas:\n", "Capas:\n- Cuenca El Pilón [id=pil] vector/Polygon, campos: nombre:String\n- MDE Pilón [id=mdp] raster, 1 banda\n") + DOWN,
    "bosque": BASE.replace("Capas:\n", "Capas:\n- Inventario [id=inv] vector/Point, campos: parcela:String, dap:Real, altura:Real\n") + DOWN,
    "base": BASE + DOWN,                                                      # todo descargado
    "solo": BASE,                                                             # nada descargado
    "pe": BASE + DOWN + "\nCapa activa: Índice de hojas — Perú 1:100 000 [id=idx]",   # índice de Perú activo
    "inegi": BASE + DOWN + "\nCapa activa: indice_50k_inegi [id=i50]",        # índice de INEGI activo
    "ar": BASE + DOWN.replace("Brasil SF-23-Y-C-IV; la más reciente: Perú 24-k",
                              "Argentina 3560-34-3; la más reciente: Argentina 3560-34-3"),   # la más reciente es otra
    "capas": BASE.replace("Capas:\n", "Capas:\n- Curvas de nivel 24-k (Perú) [id=cvp] vector/LineString, campos: OBJECTID:Integer\n"
                          "- Curvas de nivel F14B24 [id=cv1] vector/LineString, campos: ALTURA:Integer\n"
                          "- Contactos G14-C67 [id=ct1] vector/Polygon, campos: clave:String\n") + DOWN,
}

# (idioma, frase, contexto, regla que debe ganar, primera herramienta esperada o None)
CASES = [
    # --- clima > SMN ---
    ("es", "descarga la estación 28041 y dime su clima", "base", "clima", "download_smn_data"),
    ("en", "download station 28041 and tell me its climate", "base", "clima", "download_smn_data"),
    ("es", "descarga los datos de la estación 28001 y haz su climograma", "base", "clima", "download_smn_data"),
    ("es", "haz el climograma de la estación que acabas de descargar", "base", "clima", "make_climograph"),
    ("fr", "fais le climogramme de la station 28001", "base", "clima", "make_climograph"),
    ("pt", "qual é o clima da estação 28001?", "base", "clima", "classify_climate"),
    ("es", "clasifica el clima de las estaciones que caen en la cuenca", "base", "clima", "classify_climate"),
    ("es", "haz el mapa de climas de la cuenca", "base", "clima", "make_climate_maps"),
    ("es", "descarga los datos de la estación 28001", "base", "smn", "download_smn_data"),
    ("en", "download the daily data of station 28001", "base", "smn", "download_smn_data"),
    ("pt", "baixe os dados da estação 28001", "base", "smn", "download_smn_data"),
    ("fr", "télécharge les stations climatologiques du SMN", "base", "smn", "download_smn_stations"),
    ("es", "descarga los datos de las estaciones que caen en la cuenca", "base", "smn", "download_smn_data"),
    ("es", "¿qué estaciones climatológicas caen en la cuenca?", "base", "smn", "smn_stations_for_area"),
    # --- carbono forestal ---
    ("es", "calcula el carbono forestal del inventario, parcelas de 400 m², selva seca", "bosque", "carbono", "forest_carbon"),
    ("es", "estima la biomasa y el CO2e por hectárea, parcelas de 1000 m2, selva húmeda", "bosque", "carbono", "forest_carbon"),
    ("en", "calculate forest carbon, plots of 400 m², tropical dry forest", "bosque", "carbono", "forest_carbon"),
    ("pt", "calcule o carbono florestal, parcelas de 400 m², floresta tropical seca", "bosque", "carbono", "forest_carbon"),
    # --- geomorfología de cuencas en Excel ---
    ("es", "curva hipsométrica de la cuenca en Excel", "cuenca", "geomorfologia", "basin_geomorphology"),
    ("es", "calcula los parámetros geomorfológicos de la cuenca", "cuenca", "geomorfologia", "basin_geomorphology"),
    ("en", "geomorphological parameters of the watershed in Excel", "cuenca", "geomorfologia", "basin_geomorphology"),
    ("pt", "parâmetros geomorfológicos da bacia em Excel", "cuenca", "geomorfologia", "basin_geomorphology"),
    # --- escenas 3D ---
    ("es", "muéstrame el Cerro de la Silla en 3D", "base", "escena3d", "view_3d"),
    ("es", "haz una vista 3D de Reynosa con edificios", "base", "escena3d", "view_3d"),
    ("es", "ponme la carta F14B24 en 3D", "base", "escena3d", "view_3d"),
    ("es", "exporta a STL el Nevado de Toluca", "base", "escena3d", "export_3d"),
    ("en", "show me Grand Canyon in 3D", "base", "escena3d", "view_3d"),
    ("pt", "mostre este mapa em 3D", "base", "escena3d", "view_3d"),
    ("fr", "montre cette carte en 3D", "base", "escena3d", "view_3d"),
    # --- trazos nuevos de carreteras y vías férreas (dibujar las que ya existen es OSM o INEGI) ---
    ("es", "traza una carretera tipo C de Ciudad Victoria a Jaumave", "base", "trazo", "design_route"),
    ("es", "traza una vía férrea de carga de Reynosa a Matamoros", "base", "trazo", "design_route"),
    ("es", "¿qué pide la norma para una vía férrea a 100 km/h?", "base", "trazo", "route_standards"),
    ("en", "design a railway from Reynosa to Matamoros", "base", "trazo", "design_route"),
    ("pt", "trace uma estrada de Reynosa a Matamoros", "base", "trazo", "design_route"),
    ("fr", "trace une route de Reynosa à Matamoros", "base", "trazo", "design_route"),
    # --- mapas del proyecto (pestañas): sólo con «pestaña», un mapa del contexto o «mapa nuevo» sin tema ---
    ("es", "crea un mapa nuevo llamado Geología", "base", "mapas", "manage_map"),
    ("es", "abre el mapa Geología", "mapas", "mapas", "show_maps"),
    ("es", "pasa la capa ríos al mapa Geología", "mapas", "mapas", "send_layers_to_map"),
    ("es", "pon los dos mapas lado a lado", "mapas", "mapas", "show_maps"),
    ("es", "haz un layout con los mapas Base y Geología", "mapas", "mapas", "create_maps_layout"),
    ("en", "move the layer rivers to the map Geología", "mapas", "mapas", "send_layers_to_map"),
    ("fr", "ouvre la carte Geología", "mapas", "mapas", "show_maps"),
    # --- archivos de CAD y ArcGIS: el nombre del archivo manda sobre las capas de INEGI y las fuentes ---
    ("es", "abre el plano curvas de nivel.dwg", "base", "cad_arcgis", "open_cad"),
    ("es", "carga D:/INEGI/F14B24/ríos.dxf", "base", "cad_arcgis", "open_cad"),
    ("en", "open D:/SGM/geologia G14-C67.gdb", "base", "cad_arcgis", "open_arcgis"),
    ("pt", "abra o projeto municipios.aprx", "base", "cad_arcgis", "open_arcgis"),
    ("fr", "que contient D:/data/ville.gdb ?", "base", "cad_arcgis", "inspect_file"),
    ("es", "separa el plano por capas", "cad", "cad_arcgis", "open_cad"),
    # --- SGM > INEGI: «geológica» decide ---
    ("es", "descarga la carta geológica G14-C67", "base", "sgm", "download_sgm_charts"),
    ("en", "download the geological map G14-A61", "base", "sgm", "download_sgm_charts"),
    ("pt", "baixe a carta geológica G14-A61", "base", "sgm", "download_sgm_charts"),
    ("fr", "télécharge la carte géologique G14-A61", "base", "sgm", "download_sgm_charts"),
    ("es", "descarga la carta geológica G14C67", "base", "sgm", "download_sgm_charts"),
    ("es", "descarga la carta G14C67", "base", "inegi_descargar", "download_inegi_charts"),
    ("en", "download chart G14C67", "base", "inegi_descargar", "download_inegi_charts"),
    ("pt", "baixe a carta G14C67", "base", "inegi_descargar", "download_inegi_charts"),
    ("fr", "télécharge la carte G14C67", "base", "inegi_descargar", "download_inegi_charts"),
    ("es", "muestra el índice de cartas geológicas", "base", "sgm", "show_sgm_index"),
    ("es", "muestra el índice de cartas", "base", "inegi_indice", "show_inegi_index"),
    ("es", "muestrame el indice de geologia de mexico", "base", "sgm", "show_sgm_index"),
    ("es", "índice geológico", "base", "sgm", "show_sgm_index"),
    ("es", "muestra el índice de geología del SGM", "base", "sgm", "show_sgm_index"),
    ("en", "show the geology index of mexico", "base", "sgm", "show_sgm_index"),
    ("fr", "montre l'index de géologie du Mexique", "base", "sgm", "show_sgm_index"),
    ("en", "show the index of geological maps", "base", "sgm", "show_sgm_index"),
    ("es", "¿qué cartas geológicas tengo descargadas?", "base", "sgm", "list_sgm_downloads"),
    ("es", "¿qué cartas tengo descargadas?", "base", "inegi_lista", "list_inegi_downloads"),
    ("es", "¿qué cartas geológicas caen en la cuenca?", "base", "sgm", "sgm_charts_for_area"),
    ("es", "¿qué cartas caen en la cuenca?", "base", "inegi_area", "inegi_charts_for_area"),
    ("es", "carga los contactos de G14-C67", "base", "sgm", "load_sgm_layers"),
    ("en", "load the faults of the last geological map", "base", "sgm", "load_sgm_layers"),
    ("es", "carga las curvas de nivel de F14B24", "base", "inegi_cargar", "load_inegi_layers"),
    ("fr", "charge les courbes de niveau de la carte F14B24", "base", "inegi_cargar", "load_inegi_layers"),
    # --- otros países > INEGI: el país, la institución, la forma de la clave o el índice activo deciden ---
    ("es", "descarga las cartas seleccionadas", "base", "inegi_descargar", "download_inegi_charts"),
    ("es", "descarga las cartas seleccionadas", "inegi", "inegi_descargar", "download_inegi_charts"),
    ("es", "descarga las cartas seleccionadas", "pe", "paises", "download_country_sheets"),
    ("es", "descarga las hojas seleccionadas", "pe", "paises", "download_country_sheets"),
    ("en", "download the selected sheets", "pe", "paises", "download_country_sheets"),
    ("en", "download the selected charts", "base", "inegi_descargar", "download_inegi_charts"),
    ("pt", "baixe as folhas selecionadas", "pe", "paises", "download_country_sheets"),
    ("pt", "baixe as cartas selecionadas", "base", "inegi_descargar", "download_inegi_charts"),
    ("fr", "télécharge les feuilles sélectionnées", "pe", "paises", "download_country_sheets"),
    ("fr", "télécharge les cartes sélectionnées", "base", "inegi_descargar", "download_inegi_charts"),
    ("es", "descarga las hojas seleccionadas del índice de Perú", "base", "paises", "download_country_sheets"),
    ("es", "descarga la hoja 24-k de Perú", "base", "paises", "download_country_sheets"),
    ("en", "download sheet 24-k from Peru", "base", "paises", "download_country_sheets"),
    ("pt", "baixe a folha SF-23-Y-C-IV", "base", "paises", "download_country_sheets"),
    ("fr", "télécharge la feuille 3560-34-3 de l'Argentine", "base", "paises", "download_country_sheets"),
    ("es", "descarga la plancha 245 de Colombia", "base", "paises", "download_country_sheets"),
    ("es", "carga los ríos de la hoja 24-k", "base", "paises", "load_country_layers"),
    ("es", "carga las curvas de nivel de la última hoja", "base", "paises", "load_country_layers"),
    ("es", "carga las curvas de nivel", "base", "inegi_cargar", "load_inegi_layers"),
    ("en", "add the contour lines", "base", "inegi_cargar", "load_inegi_layers"),
    ("es", "muestra el índice de Perú", "base", "paises", "show_country_index"),
    ("pt", "mostre o índice de folhas do Brasil", "base", "paises", "show_country_index"),
    ("es", "¿qué hojas de Perú tengo descargadas?", "base", "paises", "list_country_downloads"),
    # una hoja con clave de otro país no es «la más reciente» (falla real en su QGIS, 2.27.1)
    ("es", "carga los ríos de la hoja 24-k", "ar", "paises", "load_country_layers"),
    ("fr", "charge les courbes de niveau de la feuille 24-k du Pérou", "ar", "paises", "load_country_layers"),
    ("en", "load the contour lines of sheet 24-k from Peru", "ar", "paises", "load_country_layers"),
    # --- Wada y notas van antes que las fuentes ---
    ("es", "aplica la combinación 120 de Sanzo Wada a municipios", "base", "paletas", "apply_color_palette"),
    ("en", "apply Sanzo Wada combination 45 to municipios", "base", "paletas", "apply_color_palette"),
    ("es", "recuerda que descargo las cartas en D:/Descargas", "base", "notas", "remember_note"),
    ("en", "remember that I download the charts to D:/Descargas", "base", "notas", "remember_note"),
    # --- revisor cartográfico y modo clase (2.29.0) van antes que los flujos ---
    ("es", "verifica el último resultado", "base", "resultado", "verify_result"),
    ("en", "check the active layer", "base", "resultado", "verify_result"),
    ("pt", "verifique o último resultado", "base", "resultado", "verify_result"),
    ("fr", "vérifie la couche active", "base", "resultado", "verify_result"),
    ("es", "revisa mi mapa", "base", "revisor", "review_map"),
    ("es", "¿qué le falta a mi mapa?", "base", "revisor", "review_map"),
    ("en", "review my map", "base", "revisor", "review_map"),
    ("pt", "revise o meu mapa", "base", "revisor", "review_map"),
    ("fr", "vérifie ma carte", "base", "revisor", "review_map"),
    ("es", "¿mi mapa sirve para daltónicos?", "base", "revisor", "review_map"),
    ("es", "corrige mi mapa", "base", "revisor", "fix_map"),
    ("en", "fix my map", "base", "revisor", "fix_map"),
    ("es", "agrega al layout lo que le falta", "base", "revisor", "fix_map"),
    ("fr", "corrige ma carte", "base", "revisor", "fix_map"),
    ("es", "revisa el proyecto", "base", "resto_flujos", "analyze_project"),
    ("es", "¿por qué el mapa está tan lento?", "base", "resto_flujos", "analyze_project"),
    ("es", "revisa la calidad de los datos de municipios", "base", "!revisor", None),
    ("es", "agrega un mapa al layout", "base", "!revisor", None),
    # --- recetas (2.31.0): sólo con la palabra receta ---
    ("es", "¿qué recetas hay?", "base", "recetas", "list_recipes"),
    ("es", "usa la receta de pendientes con la carta F14B24", "base", "recetas", "run_recipe"),
    ("es", "haz la receta clima_estacion de la estación 28001", "base", "recetas", "run_recipe"),
    ("es", "receta geologia_carta G14-C67", "base", "recetas", "run_recipe"),
    ("en", "use the slope recipe with chart F14B24", "base", "recetas", "run_recipe"),
    ("pt", "quais receitas você tem?", "base", "recetas", "list_recipes"),
    ("fr", "utilise la recette sombreado_carta pour F14B24", "base", "recetas", "run_recipe"),
    # recetas sin decir «receta»: lo que la gente pide de verdad
    ("es", "hazme un mapa de pendientes de la F14B24", "base", "recetas_naturales", "run_recipe"),
    ("es", "saca las pendientes de la carta F14B24", "base", "recetas_naturales", "run_recipe"),
    ("es", "mapa de sombras de la F14B24", "base", "recetas_naturales", "run_recipe"),
    ("es", "mapa base de la carta F14B24", "base", "recetas_naturales", "run_recipe"),
    ("es", "prepara una práctica para mis alumnos", "base", "recetas_naturales", "run_recipe"),
    ("es", "curvas de nivel y sombreado del mde cada 10 m", "base", "recetas_naturales", "run_recipe"),
    ("en", "make a slope map of chart F14B24", "base", "recetas_naturales", "run_recipe"),
    ("pt", "faça um mapa de declividade da carta F14B24", "base", "recetas_naturales", "run_recipe"),
    ("fr", "fais une carte des pentes de la carte F14B24", "base", "recetas_naturales", "run_recipe"),
    # --- mapa con norma (2.32.0) y prácticas para alumnos (2.33.0) ---
    ("es", "haz un gif de los municipios en el tiempo", "base", "animacion", "make_time_animation"),
    ("es", "haz un video de los sismos de Guerrero de 2015 a 2025", "base", "animacion", "download_ssn_quakes"),
    ("en", "make a gif of earthquakes in Oaxaca from 2015 to 2020", "base", "animacion", "download_ssn_quakes"),
    ("fr", "fais une vidéo des séismes de Oaxaca de 2010 à 2020", "base", "animacion", "download_ssn_quakes"),
    ("pt", "faça um gif dos municipios por ano", "base", "animacion", "make_time_animation"),
    ("es", "haz un timelapse con las capas ndvi", "base", "animacion", "make_time_animation"),
    ("es", "mapa de sismos por año", "solo", "sismos", "download_ssn_quakes"),
    ("es", "hazme un mapa bonito estilo oscuro", "base", "diseno", "design_map"),
    ("es", "embellece mi layout", "base", "diseno", "design_map"),
    ("es", "haz un mapa bonito con la combinación 120 de Wada", "base", "paletas", "design_map"),
    ("en", "make a dark map with Sanzo Wada colours 45", "base", "paletas", "design_map"),
    ("en", "make a beautiful map for instagram", "base", "diseno", "design_map"),
    ("pt", "faça um mapa bonito para redes sociais", "base", "diseno", "design_map"),
    ("fr", "fais une belle carte style atlas", "base", "diseno", "design_map"),
    ("es", "revisa mi mapa", "base", "revisor", "review_map"),
    ("es", "haz un mapa con norma", "base", "norma", "create_normed_layout"),
    ("es", "crea un layout tipo INEGI con mapa de ubicación", "base", "norma", "create_normed_layout"),
    ("en", "make an INEGI-style map layout", "base", "norma", "create_normed_layout"),
    ("fr", "fais une mise en page normalisée avec carte de situation", "base", "norma", "create_normed_layout"),
    ("es", "arma una práctica de pendientes con la carta F14B24", "base", "practica", "download_inegi_charts"),
    ("es", "prepara un ejercicio de clima con la estación 28001", "base", "practica", "download_smn_data"),
    ("es", "práctica de geología con la carta G14-C67", "base", "practica", "download_sgm_charts"),
    ("en", "make a slope exercise for my students with chart F14B24", "base", "practica", "download_inegi_charts"),
    ("pt", "faça uma prática de relevo com a carta F14B24", "base", "practica", "download_inegi_charts"),
    ("es", "activa el modo clase", "base", "clase", "set_class_mode"),
    ("es", "desactiva el modo clase", "base", "clase", "set_class_mode"),
    ("en", "turn on class mode", "base", "clase", "set_class_mode"),
    ("pt", "ative o modo aula", "base", "clase", "set_class_mode"),
    ("fr", "active le mode classe", "base", "clase", "set_class_mode"),
    ("es", "¿cómo lo hago a mano?", "base", "clase", "explain_last_steps"),
    ("en", "how do I do it by hand?", "base", "clase", "explain_last_steps"),
    ("pt", "como eu faço isso à mão?", "base", "clase", "explain_last_steps"),
    ("fr", "comment je le fais à la main ?", "base", "clase", "explain_last_steps"),
    # --- lo que NO es una fuente de datos ---
    ("es", "descarga las estaciones de bomberos", "base", None, None),
    ("es", "descarga las estaciones de servicio", "solo", None, None),
    ("en", "download the fire stations", "base", None, None),
    ("pt", "baixe as estações de metrô", "base", None, None),
    ("fr", "télécharge les stations de pompiers", "base", None, None),
    ("es", "pinta la capa de rojo", "base", None, None),
    ("es", "carga los ríos", "solo", "!fuentes", None),                  # «ríos» es una capa del proyecto
    ("es", "haz las curvas de nivel del mde cada 10 m", "base", "!fuentes", None),
    # una capa que se llama como un geoproceso («Curvas de nivel F14B24») no es pedir ese geoproceso
    ("es", "¿cuántos elementos tiene la capa Curvas de nivel F14B24?", "capas", None, None),
    ("es", "haz curvas de nivel del mde cada 10 m", "capas", "especiales", None),
    # una capa ya cargada de otro país: pintarla o etiquetarla no es volver a cargarla (batería real, 2.28.0)
    ("es", "pinta la capa Curvas de nivel 24-k (Perú) de café", "capas", None, None),
    ("es", "etiqueta la capa Curvas de nivel 24-k (Perú) con el campo OBJECTID", "capas", None, None),
    ("es", "¿cuántos elementos tiene la capa Curvas de nivel 24-k (Perú)?", "capas", None, None),
    ("es", "las curvas de nivel de la hoja 24-k", "base", "paises", "load_country_layers"),
    # --- Marco Geoestadístico y CEM (2.30.0) ---
    ("es", "descarga el uso de suelo de la carta F14B24", "base", "uso_suelo", "download_land_use"),
    ("es", "uso de suelo y vegetación de Colima", "base", "uso_suelo", "download_land_use"),
    ("es", "mapa de uso del suelo de la F14-6", "solo", "uso_suelo", "download_land_use"),
    ("es", "¿qué uso de suelo tengo descargado?", "base", "uso_suelo", "list_land_use_downloads"),
    ("en", "land use of chart F14B24", "base", "uso_suelo", "download_land_use"),
    ("pt", "uso do solo de Jalisco", "base", "uso_suelo", "download_land_use"),
    ("fr", "occupation du sol de la carte F14-6", "base", "uso_suelo", "download_land_use"),
    ("es", "descarga las áreas naturales protegidas de Colima", "base", "conabio", "download_conabio"),
    ("es", "ANP de la carta F14B24", "base", "conabio", "download_conabio"),
    ("es", "áreas protegidas de Costa Rica", "base", "datos_abiertos", None),
    ("es", "ecorregiones de México", "base", "conabio", "download_conabio"),
    ("es", "dame los sitios Ramsar y las AICAS de Nayarit", "base", "conabio", "download_conabio"),
    ("es", "¿qué capas de CONABIO tengo descargadas?", "base", "conabio", "list_conabio_downloads"),
    ("en", "download the protected areas of Jalisco", "base", "conabio", "download_conabio"),
    ("pt", "baixe as áreas naturais protegidas de Oaxaca", "base", "conabio", "download_conabio"),
    ("fr", "télécharge les aires protégées de la carte F14B24", "base", "conabio", "download_conabio"),
    # --- estudio de ubicación (2.59.0) ---
    ("es", "¿dónde conviene poner una clínica en Reynosa?", "base", "sitios", "site_study"),
    ("es", "mejores zonas para una primaria en Zapopan, Jalisco con la población del censo", "base", "sitios", "site_study"),
    ("es", "prioriza sitios para una escuela", "base", "sitios", "open_site_planner"),
    ("en", "where should I put a pharmacy in Celaya, Guanajuato?", "base", "sitios", "site_study"),
    ("fr", "où faut-il construire une école à Reynosa ?", "base", "sitios", "site_study"),
    ("es", "descarga los hospitales de Reynosa de OSM", "base", "datos_abiertos", None),
    # --- mapas de población de México (2.39.0) ---
    ("es", "Población absoluta y relativa, 2020 (escala: estatal)", "base", "poblacion_mx", "make_population_map"),
    ("es", "Crecimiento de la población, 2010-2020 (escala: estatal)", "base", "poblacion_mx", "make_population_map"),
    ("es", "Pirámide de población, 2020 (pirámide nacional)", "base", "poblacion_mx", "make_population_map"),
    ("es", "Población urbana, 2020 (escala: localidad)", "base", "poblacion_mx", "make_population_map"),
    ("es", "Población hablante de lengua indígena, 2020 (escala: municipal)", "base", "poblacion_mx",
     "make_population_map"),
    ("es", "Población afromexicana, 2020 (escala: municipal)", "base", "poblacion_mx", "make_population_map"),
    ("es", "Saldo neto migratorio, 2020 (escala: estatal)", "base", "poblacion_mx", "make_population_map"),
    ("es", "Población Económicamente Activa, 2020 (escala: estatal)", "base", "poblacion_mx", "make_population_map"),
    ("es", "haz un mapa de densidad de población de México por estado", "base", "poblacion_mx", "make_population_map"),
    ("es", "haz el mapa con la pirámide de población de Jalisco", "base", "poblacion_mx", "make_population_map"),
    ("es", "hazme el mapa de migración por estado", "solo", "poblacion_mx", "make_population_map"),
    ("en", "population pyramid of Mexico", "base", "poblacion_mx", "make_population_map"),
    ("en", "map of population growth in Mexico by state", "base", "poblacion_mx", "make_population_map"),
    ("pt", "mapa da população urbana do México", "base", "poblacion_mx", "make_population_map"),
    ("fr", "carte de la population afro-mexicaine", "base", "poblacion_mx", "make_population_map"),
    ("es", "mapa de viviendas con internet de México por estado", "base", "poblacion_mx", "make_population_map"),
    ("es", "haz el mapa de escolaridad por municipio de todo el país", "base", "poblacion_mx",
     "make_population_map"),
    ("es", "crecimiento de la población de Jalisco y Colima por municipio", "base", "poblacion_mx",
     "make_population_map"),
    ("es", "mapa de la población urbana de Nuevo León", "base", "poblacion_mx", "make_population_map"),
    ("es", "población por municipio de Colima", "base", "censo", "download_census"),
    ("es", "mapa de viviendas sin agua por AGEB de Colima", "base", "censo", "download_census"),
    ("es", "descarga el censo de Jalisco por localidad", "base", "censo", "download_census"),
    ("es", "dame la escolaridad por manzana de Aguascalientes", "solo", "censo", "download_census"),
    ("es", "¿qué datos del censo tengo descargados?", "base", "censo", "list_census_downloads"),
    ("en", "population by municipality of Oaxaca", "base", "censo", "download_census"),
    ("pt", "população indígena por município de Chiapas", "base", "censo", "download_census"),
    ("fr", "carte de la population par commune de Puebla", "base", "censo", "download_census"),
    ("es", "descarga los municipios de Tamaulipas", "base", "marco", "download_marco_geo"),
    ("es", "descarga los municipios de Jalisco", "solo", "marco", "download_marco_geo"),
    ("es", "baja los estados y municipios de Nuevo León y Coahuila", "base", "marco", "download_marco_geo"),
    ("es", "descarga los estados más recientes", "base", "marco", "download_marco_geo"),
    ("es", "descarga los estados de México", "base", "marco", "download_marco_geo"),
    ("es", "descarga los municipios de todo el país", "base", "marco", "download_marco_geo"),
    ("es", "descarga los municipios del Estado de México", "base", "marco", "download_marco_geo"),
    ("es", "descarga las localidades y AGEB de Puebla", "base", "marco", "download_marco_geo"),
    ("es", "quiero los municipios de la CDMX", "base", "marco", "download_marco_geo"),
    ("es", "descarga el marco geoestadístico de Oaxaca", "base", "marco", "download_marco_geo"),
    ("en", "download the municipalities of Oaxaca", "base", "marco", "download_marco_geo"),
    ("en", "download the states of Mexico", "base", "marco", "download_marco_geo"),
    ("pt", "baixe os municípios de Sonora", "base", "marco", "download_marco_geo"),
    ("fr", "télécharge les communes du Yucatán", "base", "marco", "download_marco_geo"),
    ("es", "¿qué estados y municipios tengo descargados?", "base", "marco", "list_marco_downloads"),
    ("es", "descarga los estados del mundo", "base", "!marco", None),
    ("es", "descarga los estados de Estados Unidos", "base", "!marco", None),
    ("es", "selecciona los municipios de Tamaulipas", "base", "!fuentes", None),
    ("es", "pinta los municipios de rojo", "base", "!fuentes", None),
    ("es", "carga los municipios", "solo", "!fuentes", None),
    ("es", "descarga las curvas de nivel de la carta F14B24", "base", "inegi_descargar", "download_inegi_charts"),
    ("es", "descarga el MDE de la carta F14B24", "base", "cem", "download_cem"),
    ("es", "descarga el continuo de elevaciones de Tamaulipas", "base", "cem", "download_cem"),
    ("es", "baja el CEM de las cartas F14B24 y F14B25", "base", "cem", "download_cem"),
    ("es", "descarga el modelo digital de elevación del área de estudio", "base", "cem", "download_cem"),
    ("es", "quiero el relieve de Michoacán", "base", "cem", "download_cem"),
    ("en", "download the DEM of chart F14B24", "base", "cem", "download_cem"),
    ("en", "download the elevation model of Jalisco", "base", "cem", "download_cem"),
    ("pt", "baixe o modelo digital de elevação da carta F14B24", "base", "cem", "download_cem"),
    ("fr", "télécharge le modèle numérique de terrain de la carte F14B24", "base", "cem", "download_cem"),
    ("es", "¿qué recortes del CEM tengo descargados?", "base", "cem", "list_cem_downloads"),
    ("es", "calcula la pendiente del MDE", "base", "!fuentes", None),
    ("es", "haz el sombreado del MDE de la carta F14B24", "base", "!cem", None),
    ("es", "carga el MDE", "solo", "!fuentes", None),
]

# argumentos que también se revisan: (idioma, frase, contexto) → args del primer paso deben incluir estos
ARGS = {("es", "carga los ríos de la hoja 24-k", "ar"): {"codes": ["24-k"]},
        ("es", "baja los estados y municipios de Nuevo León y Coahuila", "base"):
            {"states": ["Nuevo León", "Coahuila"], "levels": ["estados", "municipios"]},
        ("es", "descarga los municipios del Estado de México", "base"):
            {"states": ["Estado de México"], "levels": ["municipios"]},
        ("es", "descarga los estados más recientes", "base"): {"states": ["México"], "levels": ["estados"]},
        ("en", "download the municipalities of Oaxaca", "base"): {"states": ["Oaxaca"], "levels": ["municipios"]},
        ("fr", "télécharge les communes du Yucatán", "base"): {"states": ["Yucatán"]},
        ("es", "descarga el continuo de elevaciones de Tamaulipas", "base"): {"state": "Tamaulipas"},
        ("es", "baja el CEM de las cartas F14B24 y F14B25", "base"): {"codes": ["F14B24", "F14B25"]},
        ("en", "download the DEM of chart F14B24", "base"): {"codes": ["F14B24"]},
        ("fr", "charge les courbes de niveau de la feuille 24-k du Pérou", "ar"): {"codes": ["24-k"]},
        ("en", "load the contour lines of sheet 24-k from Peru", "ar"): {"codes": ["24-k"]}}

# Claves que la corrección de faltas (understand.fix_words / clean_keep) no debe tocar: «24-k» se volvía «24-que».
KEYS = [("descarga la hoja 24-k de Perú", "24-k"), ("descarga la hoja 9g de peru", "9g"),
        ("baixe a folha SF-23-Y-C-IV", "SF-23-Y-C-IV"), ("descarga la carta 3560-34-3", "3560-34-3"),
        ("descarga la carta geologica G14-C67", "G14-C67"), ("descarga la carta F14B24", "F14B24"),
        ("descarga la plancha 245 de colombia", "245"), ("datos de la estacion 28001", "28001"),
        ("carga los rios de la hoja 36-x", "36-x")]

FAMILY = {"paletas": "paletas", "clima": "clima", "smn": "smn", "sgm": "sgm", "paises": "paises", "cem": "cem",
          "marco": "cem"}


def owners(key, parents):
    return (key,) + tuple(parents)


def first_tool(r):
    if not r or not isinstance(r[1], dict):
        return None
    steps = r[1].get("steps") or []
    return steps[0].get("tool") if steps and isinstance(steps[0], dict) else None


def translator_of(text, ctx):
    for key, ref in P.TRANSLATORS:
        if P._translator(ref)(text, ctx):
            return key
    return None


ok = bad = 0
problems = []
seen_overlaps = set()


def check(name, good, detail=""):
    global ok, bad
    ok += bool(good)
    bad += not good
    if not good:
        problems.append(name + ("  → " + detail if detail else ""))
    if VERBOSE or not good:
        print("OK" if good else "XX", name, ("| " + detail) if detail else "")


# 1. la tabla misma
keys = [k for lv in P.LEVELS.values() for k, _r, _w in lv]
check("tabla: claves sin repetir", len(keys) == len(set(keys)), str([k for k in keys if keys.count(k) > 1]))
try:
    P.flat()
    check("tabla: todas las funciones existen", True)
except Exception as e:  # noqa: BLE001
    check("tabla: todas las funciones existen", False, repr(e))
check("tabla: choques conocidos con claves válidas", all(a in keys and b in keys for a, b in P.OVERLAPS),
      str([p for p in P.OVERLAPS if p[0] not in keys or p[1] not in keys]))
FLAT = P.flat()
order = {a: min(i for i, (k, ps, _f) in enumerate(FLAT) if k == a or a in ps) for a in keys}
check("tabla: en cada choque conocido el que gana va antes",
      all(order[a] < order[b] for a, b in P.OVERLAPS), str([p for p in P.OVERLAPS if order[p[0]] >= order[p[1]]]))
fam = [k for k, _r in P.TRANSLATORS]
src = [k for k, _ps, _f in FLAT if k in fam]
check("traducción en el mismo orden que las reglas", fam == src, "%s vs %s" % (fam, src))

# 2. choques en las frases
for lang, text, ck, want, tool in CASES:
    ctx = CTXS[ck]
    sp = (understand.clean_keep(text, understand.context_names(ctx)) or text) if lang == "es" \
        else to_spanish(text, lang, ctx)
    name = "%s [%s] %s" % (lang, ck, text)
    if not sp:
        check(name, want is None, "sin traducción")
        continue
    n = normalize_request(sp)
    found = P.matches(sp, n, ctx)
    winner = found[0] if found else None
    wkey = winner[0] if winner else None
    final = parse_intent(sp, ctx)
    if want is None:
        check(name, wkey is None, "ganó %s: %s" % (wkey, str(winner[2])[:120] if winner else ""))
        continue
    if want.startswith("!"):
        banned = want[1:]
        check(name, not winner or banned not in owners(winner[0], winner[1]),
              "ganó %s %s" % (wkey, winner[1] if winner else ""))
    else:
        got_tool = first_tool(winner[2]) if winner else None
        check(name, wkey == want and (tool is None or got_tool == tool),
              "ganó %s (%s), se esperaba %s (%s) | %s" % (wkey, got_tool, want, tool, sp))
        need = ARGS.get((lang, text, ck))
        if need and winner:
            args = (winner[2][1].get("steps") or [{}])[0].get("args", {})
            check(name + " (argumentos)", all(args.get(k) == v for k, v in need.items()), str(args))
        if winner and first_tool(final) != got_tool:
            check(name + " (camino completo)", False, "parse_intent dio %s" % first_tool(final))
    # choques: toda otra regla que también la entiende debe estar en OVERLAPS
    if winner:
        for key, parents, r in found[1:]:
            if r and r[0] == "error":
                check(name + " (regla con error)", False, "%s: %s" % (key, r[1]["error"]))
                continue
            pair = next(((a, b) for a in owners(*winner[:2]) for b in owners(key, parents)
                         if (a, b) in P.OVERLAPS), None)
            if pair:
                seen_overlaps.add(pair)
            else:
                check(name + " (choque nuevo)", False, "%s también la entiende: %s" % (key, str(r)[:140]))
    # traducción y reglas de la misma fuente
    if lang != "es" and winner:
        tk = translator_of(text, ctx)
        wfam = FAMILY.get(wkey)
        if tk and wfam and tk != wfam:
            check(name + " (traducción)", False, "tradujo %s pero ganó %s" % (tk, wkey))
        elif tk and not wfam and wkey.startswith("inegi"):
            check(name + " (traducción)", False, "tradujo %s pero ganó %s" % (tk, wkey))

# 3. choques en las frases de las otras baterías (≈500 en los 4 idiomas): sólo se revisa que no aparezca un choque
# que no esté en priority.OVERLAPS (quién gana lo revisa cada batería)
import ast


def harvest(name):
    """Las frases (idioma, texto) de la lista CASES de otra batería, sin ejecutarla."""
    path = _o.path.join(_d, name)
    tree, ns = ast.parse(open(path, encoding="utf-8").read()), {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name)] + \
                [e.id for t in node.targets if isinstance(t, ast.Tuple) for e in t.elts if isinstance(e, ast.Name)]
            if names and all(x.isupper() for x in names):
                try:
                    exec(compile(ast.Module([node], []), path, "exec"), {"BASE": "", "CTX": ""}, ns)
                except Exception:  # noqa: BLE001 - constantes que dependen de otras cosas
                    pass
    out = [(c[0], c[1]) for c in ns.get("CASES", []) if isinstance(c, tuple) and len(c) >= 2
           and c[0] in ("es", "en", "pt", "fr") and isinstance(c[1], str)]
    # laboratorio_ml.py: (frase, herramientas, args) y NOT_LAB, todo en español
    out += [("es", c[0]) for c in ns.get("CASES", []) if isinstance(c, tuple) and len(c) == 3 and
            isinstance(c[0], str) and c[0] not in ("es", "en", "pt", "fr")]
    out += [("es", t) for t in ns.get("NOT_LAB", []) if isinstance(t, str)]
    return out


def corpus():
    out = []
    for name in ("descargas_ml.py", "smn_ml.py", "clima_ml.py", "sgm_ml.py", "conexiones_ml.py", "paises_ml.py",
                 "paletas_ml.py", "notas_ml.py", "plugin_ml.py", "laboratorio_ml.py"):
        out += harvest(name)
    import bateria, bateria_ml
    out += [("es", b[1]) for b in bateria.B]
    for key, trio in bateria_ml.ML.items():
        out += list(zip(("en", "pt", "fr"), trio))
    return out


PHRASES = corpus()
check("otras baterías: frases leídas", len(PHRASES) > 400, str(len(PHRASES)))
new_pairs = {}
for lang, text in PHRASES:
    ctx = CTXS["base"]
    sp = (understand.clean_keep(text, understand.context_names(ctx)) or text) if lang == "es" \
        else to_spanish(text, lang, ctx)
    if not sp:
        continue
    found = P.matches(sp, normalize_request(sp), ctx)
    if not found:
        continue
    winner = found[0]
    for key, parents, r in found[1:]:
        if r and r[0] == "error":
            check("%s %s (regla con error)" % (lang, text), False, "%s: %s" % (key, r[1]["error"]))
            continue
        a_s, b_s = owners(*winner[:2]), owners(key, parents)
        pair = next(((a, b) for a in a_s for b in b_s if (a, b) in P.OVERLAPS), None)
        if pair:
            seen_overlaps.add(pair)
        else:
            new_pairs.setdefault((winner[0], key), []).append("%s: %s" % (lang, text))
for (a, b), where in sorted(new_pairs.items()):
    check("choque nuevo %s > %s (%d frases)" % (a, b, len(where)), False, "; ".join(where[:3]))

# cada choque conocido necesita al menos una frase que lo muestre (si ya no ocurre, se quita de la tabla)
unused = sorted(set(P.OVERLAPS) - seen_overlaps)
check("choques conocidos: todos probados con alguna frase", not unused, str(unused))

# 4. claves que no se deben «corregir»
for text, key in KEYS:
    check("clave intacta: %s (corrección para el modelo)" % key, key in understand.fix_words(text),
          understand.fix_words(text))
    check("clave intacta: %s (limpieza para las reglas)" % key, key in (understand.clean_keep(text) or text),
          understand.clean_keep(text))

if VERBOSE:
    print("\nTabla de prioridades:\n" + P.table_text())
print("\n%d frases propias + %d de las otras baterías, revisadas contra %d reglas" % (len(CASES), len(PHRASES), len(FLAT)))
print("%d / %d" % (ok, ok + bad))
if problems:
    print("Fallas:\n  " + "\n  ".join(problems))
sys.exit(1 if bad else 0)
