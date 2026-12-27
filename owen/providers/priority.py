"""Tabla única de prioridades de las reglas: qué regla gana cuando dos entienden la misma petición.

Antes el orden estaba repartido en cadenas «a or b or c» dentro de rules.py, workflow_rules.py, source_rules.py y
translate_rules.py (y la traducción no seguía el mismo orden que las reglas). Ahora todas leen estas listas:

- La primera regla de la lista que entiende la petición gana; las de abajo ya no se consultan.
- Cada nivel puede contener otro nivel completo (p. ej. «flujos» contiene «fuentes»).
- Las regiones de en/pt/fr se traducen con el MISMO orden de «fuentes» (ver translate_rules._download_phrase).
- `OVERLAPS` lista los choques conocidos y aceptados: dos reglas que entienden la misma frase y por qué gana la
  primera. pruebas/prioridades_ml.py falla si aparece un choque que no esté aquí: así una regla nueva no le roba
  frases a otra sin que nadie lo note.

Para agregar una regla: ponla en el nivel que le toca, en el lugar donde debe ganar, y corre
`python3 pruebas/prioridades_ml.py`.
"""

import importlib
import inspect
import re

from ..core.text import normalize

# (clave, «módulo:función» o «@nivel», qué atiende)
LEVELS = {
    # parse_intent (rules.py): antes de los patrones generales (exportar, layout, pintar, zoom…)
    "general": [
        ("analisis_enlazado", "linked_analysis:linked", "cambios porcentuales, filtros por campos, distancias y zonas, estadísticas por zona"),
        ("procedimientos", "procedure_rules:procedure_intent", "guardar, usar, explicar y compartir los procedimientos del usuario"),
        ("concepto", "gis_commands:_concept_rule", "preguntas de concepto curadas (¿qué es un DEM?)"),
        ("mapas", "map_tabs_rules:map_tabs_intent", "los mapas del proyecto (pestañas): crear, abrir, lado a lado, renombrar, pasar "
                                                     "capas de uno a otro, un layout con varios"),
        ("renombrar", "map_commands:_rename_rule", "renombra la capa X a Y"),
        ("simbologia", "symbology_rules:symbology_intent", "Simbología avanzada: abrir el panel, efectos para una capa, relieve artístico y "
                                                           "guardar la simbología para ArcGIS Pro"),
        ("cad_arcgis", "exchange_rules:exchange_intent", "archivos de CAD (DWG, DXF, DGN) y de ArcGIS (.gdb, .lyrx, .aprx, "
                                                          "paquetes): abrir, revisar, separar por capas, poner su estilo"),
        ("valores", "value_rules:value_intent", "contar, medir, seleccionar o ver sólo lo que cumple un valor de las capas del "
                                                  "proyecto («primarias con más de 300 alumnos», «carretera federal»)"),
        ("operaciones", "ops_rules:ops_intent", "recortar con una entidad, cruzar dos capas, reparar geometrías, un color por valor, tamaño "
                                                "según un campo, colores de altitud y gráficas por categoría"),
        ("servicios", "world_rules:service_intent", "una dirección web (WMS, WFS, ArcGIS, STAC, CKAN…), un portal de datos o «abre la 3»"),
        ("informes", "report_rules:report_intent", "informe técnico en Word y PDF, revisar sus cifras, bitácora y origen de una capa"),
        ("catalogo_plugins", "plugin_rules:plugin_intent", "complementos instalados y opciones por clave"),
        ("prospeccion", "prospecting_rules:prospecting_intent", "zonas con interés minero: satélite, fallas y geología, con puntos de muestreo"),
        ("sitios", "site_rules:site_intent", "dónde conviene poner un servicio (busca los datos) y comparar sitios propios"),
        ("trazo", "route_rules:route_intent", "trazar una carretera o vía férrea nueva y qué pide la norma"),
        ("escena3d", "scene3d_rules:scene3d_intent", "ver una zona en 3D, cambiar la escena, darle volumen a una capa y guardar el modelo"),
        ("geomorfologia", "basin_rules:basin_intent", "parámetros geomorfológicos de cuencas en Excel y su plantilla en blanco"),
        ("terreno_local", "terrain_rules:terrain_intent", "perfil sobre línea, cuenca visual y escaneo con controles"),
        ("atlas", "atlas_rules:atlas_intent", "mapas en serie (un mapa por cada…), dividir en hojas, dashboards con gráficas y "
                                              "exportar el atlas, con cualquier capa"),
        ("paletas", "palette_rules:palette_intent", "Sanzo Wada, combinación N, paleta armónica"),
        ("pastel", "pastel_rules:pastel_intent", "colores pastel en capas y mapas estadísticos del país"),
        ("objetos", "object_rules:object_intent", "revisar los objetos que reconoció la IA y medir sus aciertos con una referencia"),
        ("resultado", "workflow_rules:verify_intent", "comprobación del último resultado o capa activa"),
        ("versiones", "version_rules:version_intent", "altas y bajas de inventarios por clave"),
        ("diagnostico", "join_review_rules:join_review_intent", "Diagnóstico de proyecto y uniones"),
        ("revisor", "review_rules:review_intent", "revisa / corrige mi mapa (revisor cartográfico)"),
        ("mundo", "world_rules:world_intent", "buscador mundial: qué fuentes hay, compararlas y bajar datos sin cuenta"),
        ("raster_global", "global_raster_rules:global_raster_intent", "Copernicus GLO-30, Sentinel-2 y WorldCover"),
        ("clase", "teach_rules:teach_intent", "activa el modo clase, ¿cómo lo hago a mano?"),
        ("zona", "zone_rules:zone_intent", "Eventos, estaciones y datos de la vista actual"),
        ("animacion", "anim_rules:anim_intent", "GIF y video de mapas en el tiempo con cualquier capa con fechas o años"),
        ("peligros", "riesgos_rules:riesgos_intent", "Indicadores municipales de la RMGIR"),
        ("datos_abiertos", "open_feature_rules:open_feature_intent", "OpenStreetMap por área y GBIF"),
        ("editar_layout", "edit_layout_rules:edit_intent", "cambios a un layout que ya existe: letra, color, lugar, "
                                                              "leyenda, hoja, textos, estilo, resaltar un lugar"),
        ("norma", "layout_rules:normed_intent", "mapa/layout con norma o tipo INEGI, con mapa de ubicación"),
        ("diseno", "layout_rules:design_intent", "mapa bonito, estilo oscuro/atlas, para redes; embellece mi layout"),
        ("cambios_satelite", "change_rules:change_intent", "cambios entre dos fechas con Sentinel-2, zonas dudosas, puntos y exactitud"),
        ("periodos", "period_rules:period_intent", "comparación explícita de imágenes y uso de suelo"),
        ("practica", "practice_rules:practice_intent", "práctica para alumnos de un tema con su carta o estación"),
        ("disenador", "map_commands:_designer_rule", "órdenes dentro del diseñador de layouts"),
        ("campo", "field_rules:field_intent", "preparar y recibir captura o crear fichas de QField"),
        ("seleccion", "selection_rules:selection_intent", "lo seleccionado a capa nueva, recortar con lo "
                                                             "seleccionado, capas temporales a permanentes"),
        ("traslado", "travel_rules:travel_intent", "isócronas y zonas a N minutos por calles"),
        ("laboratorio", "lab_rules:lab_intent", "ejercicios de Laboratorio de SIG 1 con cualquier capa: marcadores, "
                                                 "visibilidad por escala, relaciones, formato condicional, alias, "
                                                 "calculadora de campos, selección por atributos/ubicación, diagramas, "
                                                 "capa vacía, GMS, kernel, reclasificar, tabla dinámica…"),
        ("recetas", "recipe_rules:recipe_intent", "¿qué recetas hay?, usa la receta X (sólo con la palabra receta)"),
        ("planificador", "rules:_planner_rule", "peticiones de varios pasos («recorta… y luego…»)"),
        ("flujos", "@flujos", "notas, fuentes de datos, complementos, ejercicios del curso…"),
        ("especiales", "gis_commands:_special_rest", "buffer, selección por ubicación, datos, mapa base, vistas…"),
    ],
    # workflow_intent (workflow_rules.py)
    "flujos": [
        ("notas", "workflow_rules:note_intent", "recuerda que…, borra la nota…"),
        ("fuentes", "@fuentes", "descargar y cargar datos de INEGI, SMN, SGM y otros países; clima"),
        ("complemento", "workflow_rules:plugin_option_intent", "desde el complemento X, carga Y"),
        ("curso", "course_dispatch:course_intent", "ejercicios del curso (hidrología, álgebra, PostGIS…)"),
        ("interpolacion", "workflow_rules:interpolation_intent", "TIN, IDW"),
        ("cortar", "workflow_rules:cut_intent", "corta una capa con otra"),
        ("recortar_uno", "workflow_rules:clip_one_intent", "recorta por un elemento"),
        ("filtro", "workflow_rules:compare_filter_intent", "filtra por comparación de campos"),
        ("estad_raster", "workflow_rules:raster_stats_intent", "estadísticas de un ráster"),
        ("estilo_etiquetas", "workflow_rules:label_style_intent", "etiquetas en negritas, de color…"),
        ("mapa_mundial", "workflow_rules:world_map_intent", "capa de países/estados del mundo"),
        ("topologia", "workflow_rules:topology_intent", "corrige la topología"),
        ("cuenca", "workflow_rules:watershed_intent", "delimita la cuenca"),
        ("unir", "workflow_rules:join_intent", "une por atributos"),
        ("lugares", "workflow_rules:_geo_intent", "geocodificar, qué hay cerca"),
        ("recetas_naturales", "recipe_rules:natural_plan", "mapa de pendientes / relieve sombreado / mapa base de una "
                                                           "carta, práctica para alumnos (recetas sin decir «receta»)"),
        ("resto_flujos", "workflow_rules:_workflow_rest", "qué sigue, empaquetar, calidad, abrir algoritmos…"),
    ],
    # download_intent (source_rules.py). Lo más específico arriba: el clima usa datos del SMN, el SGM y otros
    # países piden su palabra («geológica», el país, «folha»…); INEGI es lo que queda.
    "fuentes": [
        ("sin_conexion", "offline_rules:offline_intent", "paquete de datos de un estado para trabajar sin red"),
        ("sismos", "ssn_rules:ssn_intent", "sismos del Servicio Sismológico Nacional: recientes, fuertes, catálogo por "
                                           "periodo/magnitud/profundidad/estado, mapas, perfil y resumen"),
        ("clima", "climate_rules:climate_intent", "climograma, clima Köppen-García, mapas de clima"),
        ("smn", "smn_rules:smn_intent", "estaciones climatológicas y sus datos"),
        ("sgm", "sgm_rules:sgm_intent", "cartas geológico-mineras («carta geológica» + clave)"),
        ("paises", "country_rules:country_intent", "hojas de otros países (país, institución o folha)"),
        ("censo_mundial", "census_world_rules:world_census_intent", "IBGE, INE de Chile y DANE"),
        ("poblacion_mx", "poblacion_rules:population_intent", "mapas de población de todo México (absoluta y "
                                                               "relativa, crecimiento, pirámide, urbana, indígena, "
                                                               "afromexicana, migración, PEA)"),
        ("censo", "censo_rules:censo_intent", "datos del Censo (población, viviendas…) por municipio, localidad, "
                                              "AGEB o manzana de un estado"),
        ("uso_suelo", "usv_rules:usv_intent", "uso del suelo y vegetación 1:250 000 por carta, estado o área"),
        ("conabio", "conabio_rules:conabio_intent", "ANP, regiones prioritarias, ecorregiones, AICAS y Ramsar de "
                                                     "CONABIO por carta, estado, área o todo el país"),
        ("cem", "mexico_rules:cem_intent", "MDE del Continuo de Elevaciones Mexicano por carta, estado o área"),
        ("marco", "mexico_rules:marco_intent", "estados, municipios, localidades y AGEB del Marco Geoestadístico"),
        ("inegi_indice", "source_rules:index_intent", "índice de cartas 1:50 000 de INEGI"),
        ("inegi_area", "source_rules:area_intent", "cartas de INEGI que caen en un área"),
        ("inegi_lista", "source_rules:list_intent", "¿qué cartas tengo descargadas?"),
        ("inegi_cargar", "source_rules:load_intent", "carga temas de cartas ya descargadas"),
        ("inegi_descargar", "source_rules:inegi_download_intent", "descarga cartas por clave o seleccionadas"),
    ],
}

# Traducción de en/pt/fr a la forma de las reglas: mismo orden que «general» (paletas, revisor, clase) y «fuentes».
# Cada módulo traduce sólo lo que su regla entiende; INEGI va al final en translate_rules._download_phrase.
TRANSLATORS = [
    ("procedimientos", "procedure_rules:to_spanish_phrase"),
    ("mapas", "map_tabs_rules:to_spanish_phrase"),
    ("simbologia", "symbology_rules:to_spanish_phrase"),
    ("cad_arcgis", "exchange_rules:to_spanish_phrase"),
    ("informes", "report_rules:to_spanish_phrase"),
    ("prospeccion", "prospecting_rules:to_spanish_phrase"),
    ("sitios", "site_rules:to_spanish_phrase"),
    ("trazo", "route_rules:to_spanish_phrase"),
    ("escena3d", "scene3d_rules:to_spanish_phrase"),
    ("geomorfologia", "basin_rules:to_spanish_phrase"),
    ("atlas", "atlas_rules:to_spanish_phrase"),
    ("paletas", "palette_rules:to_spanish_phrase"),
    ("pastel", "pastel_rules:to_spanish_phrase"),
    ("objetos", "object_rules:to_spanish_phrase"),
    ("resultado", "workflow_rules:translate_verify"),
    ("revisor", "review_rules:to_spanish_phrase"),
    ("mundo", "world_rules:to_spanish_phrase"),
    ("clase", "teach_rules:to_spanish_phrase"),
    ("animacion", "anim_rules:to_spanish_phrase"),
    ("editar_layout", "edit_layout_rules:to_spanish_phrase"),
    ("norma", "layout_rules:to_spanish_phrase"),
    ("diseno", "layout_rules:design_to_spanish"),
    ("cambios_satelite", "change_rules:to_spanish_phrase"),
    ("practica", "practice_rules:to_spanish_phrase"),
    ("recetas", "recipe_rules:to_spanish_phrase"),
    ("sin_conexion", "offline_rules:to_spanish_phrase"),
    ("sismos", "ssn_rules:to_spanish_phrase"),
    ("clima", "climate_rules:to_spanish_phrase"),
    ("smn", "smn_rules:to_spanish_phrase"),
    ("sgm", "sgm_rules:to_spanish_phrase"),
    ("paises", "country_rules:to_spanish_phrase"),
    ("poblacion_mx", "poblacion_rules:to_spanish_phrase"),
    ("censo", "censo_rules:to_spanish_phrase"),
    ("uso_suelo", "usv_rules:to_spanish_phrase"),
    ("conabio", "conabio_rules:to_spanish_phrase"),
    ("cem", "mexico_rules:to_spanish_phrase"),        # también traduce «marco» (mismo módulo)
]

# Choques conocidos y aceptados: (gana, pierde) → por qué. Sólo entre reglas del mismo nivel o anidadas.
OVERLAPS = {
    ("trazo", "especiales"): "«traza una carretera de A a B»: es una obra nueva; «trazar» también es vectorizar una imagen",
    ("trazo", "inegi_cargar"): "«traza una vía férrea de Reynosa a Matamoros»: no pide abrir las vías que ya trae una carta",
    ("sitios", "censo"): "«mejores zonas para una primaria en Zapopan, Jalisco con la población del censo»: el estudio completo, que "
                         "baja el Censo él mismo",
    ("animacion", "curso"): "«haz un timelapse con las capas NDVI»: las capas ya existen; el curso preguntaría de qué imagen "
                            "calcular el NDVI",
    ("animacion", "sismos"): "«haz un gif de los sismos de Guerrero de 2015 a 2025»: baja los sismos con la misma regla y "
                             "después los anima",
    ("cad_arcgis", "inegi_cargar"): "«abre el plano curvas de nivel.dwg»: el archivo que nombra, no las curvas de una carta",
    ("cad_arcgis", "especiales"): "«abre el plano curvas de nivel.dwg»: tampoco pide crear curvas",
    ("cad_arcgis", "curso"): "«carga …/ríos.dxf»: open_cad ordena el plano; el curso sólo lo agrega",
    ("cad_arcgis", "sgm"): "«open geologia G14-C67.gdb»: el archivo, no la carta descargada",
    ("diseno", "especiales"): "«hazme un mapa bonito»: el mapa completo; dar estilo bonito a una capa la nombra a ella",
    ("paletas", "diseno"): "«haz un mapa bonito con la combinación 120 de Wada»: las paletas arman el mismo mapa y le ponen los colores",
    ("paletas", "especiales"): "«haz un mapa bonito con la combinación 120 de Wada»: el mapa completo, no el estilo de una capa",
    ("clima", "smn"): "«descarga la estación 28041 y dime su clima»: el clima descarga y clasifica en un plan",
    ("sgm", "inegi_descargar"): "«descarga la carta geológica G14C67» (sin guion INEGI también la reconoce): la palabra "
                                "«geológica» manda al SGM",
    ("sgm", "inegi_area"): "«¿qué cartas geológicas caen en la cuenca?»",
    ("sgm", "inegi_lista"): "«¿qué cartas geológicas tengo descargadas?»",
    ("paises", "inegi_descargar"): "«descarga las hojas seleccionadas» con el índice de otro país activo, o nombrando "
                                   "el país: son de ese país, no de INEGI",
    ("paises", "inegi_cargar"): "«carga los ríos de la hoja 24-k de Perú»: nombra el país",
    ("poblacion_mx", "censo"): "«pirámide de población de Jalisco»: la pirámide sale de la tabla nacional del Censo "
                               "dentro del complemento; los mapas de un estado («población por municipio de Jalisco») "
                               "siguen bajando su Censo",
    ("poblacion_mx", "curso"): "«mapa de densidad de población de México por estado»: es el mapa nacional del Censo, no "
                               "el ejercicio de densidad con una capa de polígonos",
    ("censo", "marco"): "«población por municipio de Oaxaca»: con una variable del Censo (población, viviendas…) son "
                        "los datos del Censo unidos al Marco; «descarga los municipios de Oaxaca» sigue siendo el Marco",
    ("uso_suelo", "inegi_descargar"): "«descarga el uso de suelo de la carta F14B24»: con «uso de suelo» es la capa "
                                      "1:250 000 recortada a esa carta, no la carta topográfica",
    ("datos_abiertos", "conabio"): "«áreas protegidas de Costa Rica»: fuera de México no hay CONABIO; con otro país "
                                   "se usa la capa WDPA local (México sigue en CONABIO)",
    ("conabio", "inegi_descargar"): "«descarga las áreas protegidas de la carta F14B24»: con un tema de CONABIO (ANP, "
                                    "regiones prioritarias, Ramsar…) son esas capas en la zona de la carta",
    ("cem", "inegi_descargar"): "«descarga el MDE de la carta F14B24»: con MDE/CEM/relieve es el Continuo de "
                                "Elevaciones recortado a esa carta, no la carta topográfica",
    ("revisor", "resto_flujos"): "«revisa mi mapa»: revisión cartográfica (título, escala, colores…); «revisa el "
                                 "proyecto» sigue siendo analyze_project",
    ("recetas_naturales", "especiales"): "«hazme un mapa de pendientes de la F14B24»: con la clave de una carta es la "
                                         "receta completa (baja, interpola, clasifica), no preguntar por un DEM; «mapa base "
                                         "de la carta F14B24» son las capas de la carta, no OpenStreetMap",
    ("practica", "recetas_naturales"): "«arma una práctica de pendientes con la carta F14B24»: con práctica/ejercicio "
                                        "se bajan los datos y se escribe la hoja; el análisis lo hacen los alumnos",
    ("practica", "especiales"): "«práctica de pendientes con la carta F14B24»: no es calcular la pendiente de un DEM",
    ("recetas", "especiales"): "«usa la receta de pendientes con la carta F14B24»: con la palabra receta es la receta "
                               "completa (baja la carta, interpola y clasifica), no pedir un DEM",
    ("laboratorio", "curso"): "«filtra las localidades con población superior a 5,000 habitantes»: el mismo filtro; la "
                              "regla del laboratorio entiende además «de Jalisco», «entre A y B», «contenga», «X por "
                              "cada 100 Y» y varias condiciones con y/o",
    ("laboratorio", "censo"): "«diagramas de pastel de población indígena y no indígena en <capa>»: los campos ya "
                              "están en una capa del proyecto; no hay que bajar el Censo",
    ("laboratorio", "poblacion_mx"): "«gráficas de pastel con POBMAS y POBFEM en cada municipio»: diagramas sobre una "
                                     "capa del proyecto, no el mapa nacional de población",
    ("laboratorio", "especiales"): "capa vacía para digitalizar, centroides y clases de un ráster: herramientas propias "
                                   "(create_empty_layer, centroids, set_raster_style discreto) en vez del algoritmo "
                                   "genérico",
    ("laboratorio", "interpolacion"): "«clasifica el ráster IDW … en 8 clases»: el nombre de la capa dice IDW pero se "
                                      "pide pintarla por clases, no interpolar",
    ("censo", "curso"): "«mapa graduado de densidad de población de X en 7 clases» sin una capa propia con población: "
                        "datos del Censo; con la capa en el proyecto lo atiende «laboratorio» (antes de los dos)",
    ("clima", "interpolacion"): "«interpola la precipitación … por IDW» sin una capa de puntos propia que la nombre: mapas "
                                "de clima con el SMN; con la capa (pluviómetros, estaciones) gana «laboratorio»",
    ("fuentes", "especiales"): "las fuentes de datos van antes que «carga capa…» genérico",
    ("clima", "cuenca"): "«haz el mapa de climas de la cuenca»: «cuenca» es el área, no pedir delimitarla",
    ("geomorfologia", "cuenca"): "«parámetros geomorfológicos de la cuenca» mide la cuenca que ya está dibujada; no delimita otra",
    ("geomorfologia", "curso"): "«calcula la morfometría de la cuenca» con el MDE en el proyecto: el libro de Excel trae lo mismo y las "
                                "gráficas; Gravelius o la curva hipsométrica solos siguen en el curso",
    ("curso", "cuenca"): "«calcula el área / la curva hipsométrica de la cuenca»: morfometría de una cuenca que ya "
                         "existe, no delimitar otra (la regla de cuenca es amplia: debe ir después del curso)",
    ("curso", "especiales"): "el curso trae planes completos (NDVI con las bandas de Landsat, morfometría); los "
                             "especiales son el algoritmo genérico de Processing",
}


# Reglas que traen datos de Internet: no se quedan con una petición que ya nombra una capa del proyecto.
_SOURCES = {"raster_global", "datos_abiertos", "peligros"} | {k for k, _r, _w in LEVELS["fuentes"]}
_FETCH = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|alo|ala|en|es)|trae\w*|consig\w*|obten\w*|carga\w*|abre\w*|agrega\w*|anade\w*|import\w*|busca\w*|"
                    r"download|get|load|fetch|baix\w*|telecharg\w*|find|internet|inegi|sgm|smn|conagua|conabio|ssn|sismologico|osm|openstreetmap|gbif|cenapred|rmgir|wdpa|emsc|usgs|overture|copernicus|"
                    r"worldcover|sentinel|censo|censal|marco geoestadistico|continuo|serie [ivx\d]+|cartas?|hojas?|estaciones|catalogo|indice|"
                    r"climograma|koppen|clima|pais|mexico|nacional|escala)\b|\b[a-i]\d{2}-?[a-d]\d{2}\b")


def _names_own_layer(n, context):
    """¿La petición nombra completa una capa del proyecto («recorta el uso de suelo…» con la capa Uso de suelo)?"""
    from ..core import gis_knowledge as gk
    from ..core.text import _stem
    layers = gk.context_layers(context)
    n = re.sub(r"\b(?:por|en|para)?\s*(?:cada|por) [a-z]+", " ", n)      # «por municipio» es cómo agrupar, no la capa
    said = {_stem(w) for w in re.findall(r"[a-z0-9]+", n)}
    for layer in gk.mentioned_layers(n, layers):
        name = re.sub(r"\([^)]*\)", " ", normalize(layer["name"]))
        tokens = [_stem(t) for t in re.findall(r"[a-z0-9]+", name) if len(t) > 2]
        if tokens and all(t in said for t in tokens):
            return True
    return False


def _mine(key, n, context, found):
    """La petición es sobre las capas que ya están abiertas: no hay que descargar nada."""
    if key not in _SOURCES or not context or _FETCH.search(n) or not _names_own_layer(n, context):
        return False
    kind, data = found
    steps = data.get("steps") or []
    if kind != "ask_info" and not any(re.match(r"download_|site_study$|make_population_map$", s.get("tool") or "") for s in steps):
        return False
    from ..core import countries, marco
    return not marco.states_in(n) and not countries.country_in(n)


def _resolve(ref):
    module, func = ref.split(":")
    fn = getattr(importlib.import_module("." + module, __package__), func)
    try:
        two = len(inspect.signature(fn).parameters) == 2
    except (TypeError, ValueError):
        two = False
    return (lambda text, n, context: fn(text, n)) if two else fn


_CACHE = {}


def rules(level):
    """[(clave, función(text, n, context))] del nivel, con los niveles anidados como una sola función."""
    if level not in _CACHE:
        out = []
        for key, ref, _what in LEVELS[level]:
            if ref.startswith("@"):
                sub = ref[1:]
                out.append((key, lambda text, n, context, sub=sub: first(sub, text, n, context)))
            else:
                out.append((key, _resolve(ref)))
        _CACHE[level] = out
    return _CACHE[level]


def first(level, text, n, context=None):
    """La respuesta de la primera regla del nivel que entiende la petición, o None."""
    import os
    for key, fn in rules(level):
        try:
            found = fn(text, n, context)
        except Exception as exc:  # noqa: BLE001 - una regla con un error no debe tumbar el chat («hola owen», 18-dic)
            if os.environ.get("OWEN_STRICT_RULES"):      # las pruebas lo encienden para ver el error
                raise
            import sys
            print("Owen: la regla «%s» falló con «%s»: %s" % (key, text[:80], exc), file=sys.stderr)
            continue
        if found and not _mine(key, n, context, found):
            return found
    return None


def flat(level="general"):
    """Todas las reglas en su orden efectivo, con los niveles anidados desplegados: [(clave, padres, función)]."""
    out = []
    for key, ref, _what in LEVELS[level]:
        if ref.startswith("@"):
            for k, parents, fn in flat(ref[1:]):
                out.append((k, (key,) + parents, fn))
        else:
            out.append((key, (), _resolve(ref)))
    return out


def matches(text, n, context=None, level="general"):
    """Todas las reglas que entienden la petición, en orden de prioridad (la primera es la que gana)."""
    found = []
    for key, parents, fn in flat(level):
        try:
            r = fn(text, n, context)
        except Exception as e:  # noqa: BLE001 - una regla que truena también es un hallazgo de la prueba
            r = ("error", {"error": repr(e)})
        if r and not _mine(key, n, context, r):
            found.append((key, parents, r))
    return found


def translate(text, context=None):
    """en/pt/fr → frase de las reglas con el traductor de la primera fuente que la entiende (o None)."""
    n = normalize(text)
    for key, ref in TRANSLATORS:
        out = _translator(ref)(text, context)
        if not out:
            continue
        if key in _SOURCES and context:       # el mismo cuidado que en español: no descargar lo que ya está abierto
            rule = next((r for k, r, _w in LEVELS["fuentes"] if k == key and not r.startswith("@")), None)
            found = _resolve(rule)(out, normalize(out), context) if rule else None
            if found and _mine(key, n, context, found):
                continue
        return out
    return None


def _translator(ref):
    module, func = ref.split(":")
    return getattr(importlib.import_module("." + module, __package__), func)


def table_text():
    """La tabla legible (para el README de pruebas y para depurar)."""
    lines = []

    def walk(level, depth):
        for i, (key, ref, what) in enumerate(LEVELS[level], 1):
            lines.append("%s%d. %s — %s" % ("   " * depth, i, key, what))
            if ref.startswith("@"):
                walk(ref[1:], depth + 1)
    walk("general", 0)
    return "\n".join(lines)
