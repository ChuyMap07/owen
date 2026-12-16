"""Modo clase (A3 del diagnóstico): Owen explica cada paso que hace y al final da los pasos para hacerlo a mano.

- `explain(step)`: una o dos frases: qué hice y por qué («Hice un área de influencia de 500 m alrededor de «Ríos»:
  así se ve qué queda a esa distancia…»).
- `manual(steps)`: los pasos en QGIS (menús en español, como los ve el usuario) para repetirlo sin Owen.
- Con el modo clase activado (ajuste `class_mode`, o «activa el modo clase»), el panel muestra la explicación
  después de cada paso y la guía a mano al final del turno. «¿Cómo lo hago a mano?» da la guía del último turno.

Puro (sin QGIS): los textos están en español con {campos} y se traducen con i18n.tr ANTES de rellenarlos
(scripts/tr_curso_24.py). Las herramientas que no están aquí reciben una explicación genérica.
"""

from .i18n import tr

# Herramientas que sólo consultan: no se explican ni entran en la guía a mano.
SKIP = {"list_layers", "inspect_layer", "describe_tools", "sample_distinct_values", "search_algorithms",
        "describe_algorithm", "search_help", "list_layouts", "list_layout_items", "list_color_ramps", "list_basemaps",
        "list_notes", "list_map_views", "list_inegi_downloads", "list_smn_downloads", "list_sgm_downloads",
        "list_marco_downloads", "list_cem_downloads", "list_census_downloads", "list_land_use_downloads", "list_conabio_downloads",
        "list_country_downloads", "list_db_connections", "db_tables", "list_app_actions", "describe_plugin",
        "set_class_mode", "explain_last_steps", "geoai_status", "suggest_next_tools", "crs_report"}

# Herramienta → (por qué, [pasos a mano]). Los pasos vacíos ([]) significan que no hay un menú de QGIS equivalente
# (lo hace Owen por su cuenta: descargas, paletas de Wada…).
_GEO = "Si la capa está en grados (EPSG:4326), reproyéctala antes a metros (UTM o EPSG:6372)."
TEACH = {
    "buffer_layer": (
        "Hice un área de influencia (buffer) de {distance} {unit} alrededor de «{layer}»: así se ve qué queda a esa "
        "distancia, por ejemplo la zona de protección de un río o el radio de servicio de una escuela.",
        ["Menú Vectorial › Herramientas de geoproceso › Buffer.",
         "Capa de entrada: «{layer}»; Distancia: {distance} {unit}.", _GEO, "Pulsa Ejecutar."]),
    "clip_layer": (
        "Recorté «{layer}» con «{mask}»: se queda sólo lo que cae dentro del área de estudio y la capa pesa menos.",
        ["Menú Vectorial › Herramientas de geoproceso › Cortar (para un ráster: Ráster › Extracción › Cortar ráster "
         "por capa de máscara).", "Capa de entrada: «{layer}»; Capa de superposición: «{mask}».", "Pulsa Ejecutar."]),
    "dissolve_layer": (
        "Disolví «{layer}»{by}: los polígonos que comparten valor se juntan en uno (por ejemplo, municipios → "
        "estados).",
        ["Menú Vectorial › Herramientas de geoproceso › Disolver.",
         "Capa de entrada: «{layer}»; en Campos para disolver elige {field_or_none}.", "Pulsa Ejecutar."]),
    "intersect_layers": (
        "Intersecté «{layer}» con «{overlay}»: queda sólo lo que se traslapa, con los atributos de las dos capas.",
        ["Menú Vectorial › Herramientas de geoproceso › Intersección.",
         "Capa de entrada: «{layer}»; Capa de superposición: «{overlay}».", "Pulsa Ejecutar."]),
    "difference_layers": (
        "Le quité a «{layer}» lo que cae en «{overlay}» (diferencia): queda la parte que NO se traslapa.",
        ["Menú Vectorial › Herramientas de geoproceso › Diferencia.",
         "Capa de entrada: «{layer}»; Capa de superposición: «{overlay}».", "Pulsa Ejecutar."]),
    "reproject_layer": (
        "Reproyecté «{layer}» a {crs}: en un SRC en metros las áreas y distancias salen bien y las capas coinciden.",
        ["Menú Vectorial › Herramientas de gestión de datos › Reproyectar capa (ráster: Ráster › Proyecciones › "
         "Combar).", "Capa de entrada: «{layer}»; SRC de destino: {crs}.", "Pulsa Ejecutar."]),
    "merge_layers": (
        "Junté en una sola capa {layers}: así se analizan juntas (deben tener el mismo tipo de geometría).",
        ["Menú Vectorial › Herramientas de gestión de datos › Unir capas vectoriales.",
         "Capas de entrada: {layers}.", "Pulsa Ejecutar."]),
    "centroids": (
        "Saqué los centroides de «{layer}»: un punto por polígono, útil para etiquetar o para símbolos "
        "proporcionales.",
        ["Menú Vectorial › Herramientas de geometría › Centroides.", "Capa de entrada: «{layer}».",
         "Pulsa Ejecutar."]),
    "count_points_in_polygons": (
        "Conté cuántos puntos de «{points}» caen en cada polígono de «{polygons}»: el resultado queda en un campo "
        "nuevo, listo para un mapa de coropletas.",
        ["Menú Vectorial › Herramientas de análisis › Contar puntos en polígono.",
         "Polígonos: «{polygons}»; Puntos: «{points}».", "Pulsa Ejecutar."]),
    "spatial_join": (
        "Pasé a «{layer}» los atributos de «{join}» según su posición: sirve cuando las capas no comparten un "
        "campo.",
        ["Menú Vectorial › Herramientas de gestión de datos › Unir atributos por localización.",
         "Capa base: «{layer}»; Capa a unir: «{join}»; elige la relación (intersecta, contiene…).",
         "Pulsa Ejecutar."]),
    "select_by_location": (
        "Seleccioné en «{layer}» lo que se relaciona en el espacio con «{other_layer}».",
        ["Menú Vectorial › Herramientas de investigación › Seleccionar por localización.",
         "Seleccionar objetos de: «{layer}»; comparando con: «{other_layer}».", "Pulsa Ejecutar."]),
    "hillshade": (
        "Hice el sombreado de «{dem}» con la luz desde {azimuth}° y {altitude}° de altura: da sensación de "
        "relieve; se pone debajo de otras capas con transparencia.",
        ["Menú Ráster › Análisis › Sombreado.", "Capa de entrada: «{dem}»; Azimut: {azimuth}; Altitud: {altitude}.",
         "Pulsa Ejecutar."]),
    "slope": (
        "Calculé la pendiente de «{dem}» en {unit}: cada celda dice qué tan inclinado es el terreno; es la base "
        "para riesgo, erosión o aptitud del suelo.",
        ["Menú Ráster › Análisis › Pendiente.", "Capa de entrada: «{dem}» (un MDE en metros, no en grados).",
         "Pulsa Ejecutar."]),
    "aspect": (
        "Calculé la orientación de las laderas de «{dem}» (0° = norte, 90° = este…): indica hacia dónde mira cada "
        "ladera, clave para la insolación y la humedad.",
        ["Menú Ráster › Análisis › Orientación.", "Capa de entrada: «{dem}».", "Pulsa Ejecutar."]),
    "contours": (
        "Generé curvas de nivel de «{dem}» cada {interval} m: líneas que unen puntos de igual altitud.",
        ["Menú Ráster › Extracción › Curvas de nivel.", "Capa de entrada: «{dem}»; Intervalo: {interval}.",
         "Pulsa Ejecutar."]),
    "set_categorized_style": (
        "Pinté «{layer}» por categorías del campo «{field}»: un color por valor, para datos cualitativos (tipos, "
        "nombres).",
        ["Clic derecho en «{layer}» › Propiedades › Simbología.", "Arriba elige «Categorizado» y en Valor el campo "
         "«{field}».", "Pulsa Clasificar y luego Aceptar."]),
    "set_graduated_style": (
        "Pinté «{layer}» graduado con el campo «{field}»: de claro (poco) a oscuro (mucho), para datos "
        "cuantitativos.",
        ["Clic derecho en «{layer}» › Propiedades › Simbología.", "Elige «Graduado»; Valor: «{field}».",
         "Elige el modo (cuantiles, rupturas naturales…) y el número de clases; pulsa Clasificar y Aceptar."]),
    "set_labels": (
        "Puse etiquetas a «{layer}» con el campo «{field}»: los nombres aparecen sobre el mapa.",
        ["Clic derecho en «{layer}» › Propiedades › Etiquetas.", "Elige «Etiquetas sencillas»; Valor: «{field}».",
         "En Búfer activa «Dibujar búfer del texto» para que se lean sobre cualquier fondo; Aceptar."]),
    "set_layer_color": (
        "Pinté «{layer}» de {color}: un solo color para toda la capa.",
        ["Clic derecho en «{layer}» › Propiedades › Simbología.", "Símbolo único › Color: {color}.", "Aceptar."]),
    "color_features": (
        "Resalté en «{layer}» los elementos pedidos de {color}: así destacan del resto.",
        ["Clic derecho en «{layer}» › Propiedades › Simbología › «Basado en reglas».",
         "Agrega una regla con la condición y el color {color}; deja otra regla para el resto.", "Aceptar."]),
    "set_layer_filter": (
        "Filtré «{layer}»: sólo se ven los elementos que cumplen la condición (los demás siguen en el archivo).",
        ["Clic derecho en «{layer}» › Filtrar.", "Escribe la condición (p. ej. \"CAMPO\" = 'valor') y pulsa "
         "Aceptar."]),
    "select_features": (
        "Seleccioné los elementos de «{layer}» que cumplen la condición: quedan en amarillo para trabajar sólo con "
        "ellos.",
        ["Selecciona «{layer}» en el panel de capas.", "Botón «Seleccionar objetos usando una expresión» (ε).",
         "Escribe la condición y pulsa Seleccionar objetos."]),
    "extract_to_new_layer": (
        "Copié a una capa nueva los elementos de «{layer}» que cumplen la condición.",
        ["Menú Vectorial › Herramientas de investigación › Seleccionar por expresión, en «{layer}».",
         "Luego clic derecho › Exportar › Guardar objetos seleccionados como…"]),
    "zoom_to_layer": ("Acerqué el mapa a «{layer}».", ["Clic derecho en «{layer}» › Zoom a la capa."]),
    "add_basemap": (
        "Agregué el mapa base {name} como fondo de referencia (necesita Internet).",
        ["Panel Navegador › XYZ Tiles › doble clic en {name} (si no está: clic derecho › Nueva conexión)."]),
    "set_project_crs": (
        "Cambié el SRC del proyecto a {crs}: con él se dibujan y miden todas las capas.",
        ["Abajo a la derecha, clic en el botón del SRC (EPSG:…).", "Busca {crs} y pulsa Aceptar."]),
    "add_calculated_field": (
        "Agregué el campo «{name}» a «{layer}», calculado con {expression}.",
        ["Abre la tabla de atributos de «{layer}» › Calculadora de campos (ábaco).",
         "Crear un campo nuevo: «{name}»; Expresión: {expression}.", "Aceptar."]),
    "polygon_areas": (
        "Calculé el área de cada polígono de «{layer}» en {units}; se mide en metros para que sea correcta.",
        ["Abre la tabla de atributos de «{layer}» › Calculadora de campos.",
         "Campo nuevo decimal con la expresión $area / 10000 (hectáreas) o $area / 1000000 (km²).", _GEO]),
    "export_layer": (
        "Guardé «{layer}» como archivo {format}: queda permanente y se puede compartir.",
        ["Clic derecho en «{layer}» › Exportar › Guardar objetos como.", "Formato: {format}; elige la carpeta y el "
         "nombre; Aceptar."]),
    "raster_calculator": (
        "Usé la calculadora ráster con {expression}: el cálculo se hace celda por celda.",
        ["Menú Ráster › Calculadora ráster.", "Escribe la expresión {expression} y el archivo de salida; Aceptar."]),
    "ndvi": (
        "Calculé el NDVI = (NIR − Rojo) / (NIR + Rojo): va de −1 a 1; arriba de 0.3 suele ser vegetación sana.",
        ["Menú Ráster › Calculadora ráster.", "Expresión: (\"NIR@1\" - \"Rojo@1\") / (\"NIR@1\" + \"Rojo@1\") con "
         "tus bandas del infrarrojo cercano y del rojo.", "Aceptar."]),
    "zonal_statistics": (
        "Calculé estadísticas de «{raster}» dentro de cada polígono de «{polygons}» (media, mínimo, máximo…).",
        ["Caja de herramientas de Processing (Ctrl+Alt+T) › Estadísticas de zona.",
         "Capa de entrada: «{polygons}»; Capa ráster: «{raster}»; elige las estadísticas.", "Pulsa Ejecutar."]),
    "set_heatmap_style": (
        "Hice un mapa de calor de «{layer}»: muestra dónde se concentran los puntos.",
        ["Clic derecho en «{layer}» › Propiedades › Simbología › «Mapa de calor».",
         "Ajusta el radio y la rampa de color; Aceptar."]),
    "set_layer_opacity": (
        "Cambié la opacidad de «{layer}» a {opacity}: deja ver lo que está debajo.",
        ["Clic derecho en «{layer}» › Propiedades › Simbología (o Transparencia) › Opacidad."]),
    "delineate_watersheds": (
        "Delimité las cuencas de «{dem}»: el área que drena hacia un mismo punto, sacada de la dirección del flujo "
        "del MDE.",
        ["Caja de herramientas de Processing › GRASS › r.watershed (cuencas y cauces) con «{dem}».",
         "Para una sola cuenca: r.water.outlet con el punto de salida.", "Convierte el resultado a polígonos con "
         "Ráster › Conversión › Poligonizar."]),
    "create_layout": (
        "Creé el layout «{name}» con el mapa: es la hoja que se imprime o se exporta.",
        ["Menú Proyecto › Nueva composición de impresión (Ctrl+P) y escribe el nombre.",
         "Añadir elemento › Añadir mapa y dibuja el rectángulo en la hoja."]),
    "add_layout_map": ("Agregué un mapa al layout.", ["En el diseñador: Añadir elemento › Añadir mapa."]),
    "add_layout_label": ("Agregué al layout el texto «{text}».",
                         ["En el diseñador: Añadir elemento › Añadir etiqueta; escribe el texto a la derecha."]),
    "add_layout_legend": ("Agregué la leyenda: explica qué significa cada color y símbolo.",
                          ["En el diseñador: Añadir elemento › Añadir leyenda."]),
    "add_layout_scalebar": ("Agregué la barra de escala: dice cuánto mide en la realidad una distancia del mapa.",
                            ["En el diseñador: Añadir elemento › Añadir barra de escala; Unidades: kilómetros."]),
    "add_layout_north_arrow": ("Agregué la flecha de norte: orienta el mapa.",
                               ["En el diseñador: Añadir elemento › Añadir flecha de norte."]),
    "add_map_grid": ("Agregué una cuadrícula con coordenadas al mapa del layout: sirve para ubicar lugares.",
                     ["Selecciona el mapa en el diseñador › Propiedades del elemento › Cuadrículas › +.",
                      "Modificar cuadrícula: intervalo y Dibujar coordenadas."]),
    "export_layout": ("Exporté el layout a {format}.", ["En el diseñador: menú Composición › Exportar como PDF (o "
                                                        "imagen)."]),
    "create_normed_layout": (
        "Armé un mapa con norma cartográfica: marco, cuadrícula UTM con coordenadas geográficas en el borde, título, "
        "mapa de ubicación, simbología, escala gráfica y numérica, norte y créditos (proyección, datum, fuente y "
        "fecha). Así el mapa se puede leer, medir y citar.",
        ["Proyecto › Nuevo diseño de impresión; Diseño › Configuración de página para el tamaño de hoja.",
         "Añadir elemento › Añadir mapa (deja espacio a la derecha para el bloque marginal) y en Propiedades del "
         "elemento pon el SRC en UTM y una escala redonda (1:50 000).",
         "Cuadrículas › +: una en UTM (metros) con líneas y otra en EPSG:4326 sólo con marco y coordenadas en grados "
         "y minutos.",
         "Añadir otro mapa chico para la ubicación; en Vistas generales (Overviews) › + elige el mapa principal.",
         "Añadir leyenda, barra de escala, etiqueta con la escala numérica, flecha de norte y una etiqueta de "
         "créditos: proyección, datum, fuente, autor y fecha."]),
    "write_practice_sheet": (
        "Escribí la hoja de la práctica con objetivo, datos, actividades con los menús de QGIS, preguntas y rúbrica; "
        "los datos ya quedaron cargados para que los alumnos hagan el análisis.", []),
    "review_map": ("Revisé el mapa como en una revisión de cartografía: título, escala, norte, leyenda, fuente, SRC, "
                   "colores y etiquetas.", []),
    "fix_map": ("Corregí lo que el revisor cartográfico podía arreglar solo; lo demás quedó en la lista.",
                ["Título, escala, norte y leyenda: en el diseñador, Añadir elemento.",
                 "Colores: Propiedades › Simbología (prueba la vista de daltonismo en Ver › Vista previa).",
                 "Etiquetas encimadas: Propiedades › Etiquetas › Ubicación › Superposición: Nunca superponer."]),
    "run_processing": ("Ejecuté el algoritmo {algorithm} de Processing.",
                       ["Abre la Caja de herramientas de Processing (Ctrl+Alt+T).",
                        "Busca «{algorithm}», llena los parámetros y pulsa Ejecutar."]),
    "download_inegi_charts": ("Bajé de INEGI la carta topográfica 1:50 000 {codes} y la descomprimí en tu carpeta "
                              "de descargas.", []),
    "download_census": (
        "Bajé los resultados del Censo de INEGI de ese estado y los uní por la clave geoestadística (CVEGEO) a las "
        "áreas del Marco Geoestadístico; calculé porcentajes y densidad para no mapear conteos crudos.",
        ["Capa › Añadir capa › Añadir capa de texto delimitado: el CSV del Censo (conjunto_de_datos).",
         "En la tabla del CSV crea CVEGEO con la Calculadora de campos: ENTIDAD || MUN (municipios).",
         "Propiedades de la capa del Marco › Uniones › + : campo de unión CVEGEO en las dos capas.",
         "Calculadora de campos: porcentaje = 100 * variable / total (p. ej. \"VPH_AGUAFV\" / \"TVIVPARHAB\").",
         "Propiedades › Simbología › Graduado, modo Cortes naturales (Jenks), 5 clases."]),
    "download_land_use": (
        "Bajé una vez la capa nacional de uso del suelo y vegetación de INEGI (1:250 000, la serie más reciente) y la "
        "recorté a tu zona; agregué los campos USV (tipo) y GRUPO (clase) y la coloreé por clase.",
        ["Capa › Añadir capa › Añadir capa vectorial: el SHP nacional de INEGI (conjunto_de_datos).",
         "Vectorial › Geoproceso › Cortar: capa de entrada el uso del suelo, capa de superposición tu área.",
         "Propiedades › Simbología › Categorizado por el campo de tipo de vegetación (Tip_Ecov) o de uso (Tipages)."]),
    "download_conabio": (
        "Pedí al geoportal de CONABIO (servicio WFS) sólo las entidades que caen en tu zona, las guardé como GPKG en "
        "EPSG:6372 y las coloreé (las ANP federales por categoría de manejo).",
        ["Capa › Añadir capa › Añadir capa WFS: nueva conexión con http://geoportal.conabio.gob.mx/geoservices/wfs.",
         "Conectar, elige la capa (p. ej. la de ANP más reciente) y marca «Sólo solicitar entidades que se "
         "superpongan con la extensión de la vista».",
         "Clic derecho en la capa › Exportar › Guardar entidades como… GPKG en EPSG:6372.",
         "Propiedades › Simbología › Categorizado por cat_manejo."]),
    "make_population_map": (
        "Uní la tabla nacional del Censo 2020 de INEGI a los contornos de estados o municipios del Marco Geoestadístico, "
        "calculé el indicador (densidad, porcentaje o tasa) y lo coloreé en clases (cortes naturales; los temas con "
        "signo, como el saldo migratorio, con colores divergentes alrededor de 0).",
        ["Descarga el ITER nacional del Censo 2020 (CSV) y el Marco Geoestadístico de INEGI; carga los dos en QGIS.",
         "En la tabla crea CVEGEO con la Calculadora de campos: ENTIDAD (estados) o ENTIDAD || MUN (municipios), "
         "sólo las filas de totales (LOC = 0).",
         "Propiedades de la capa del Marco › Uniones › + : campo de unión CVEGEO en las dos capas.",
         "Calculadora de campos: indicador = 100 * \"P3YM_HLI\" / \"P_3YMAS\" (o POBTOT / superficie en km² para la "
         "densidad).",
         "Propiedades › Simbología › Graduado, modo Cortes naturales (Jenks), 5 clases; para la población absoluta, "
         "Símbolo sencillo con tamaño definido por datos (círculos proporcionales).",
         "Pirámide: grupos quinquenales P_0A4_M…P_85YMAS_F como % del total, hombres a la izquierda y mujeres a la "
         "derecha."]),
    "load_inegi_layers": ("Cargué capas de las cartas de INEGI que ya tenías descargadas.",
                          ["Capa › Añadir capa › Añadir capa vectorial (Ctrl+Shift+V) y elige el .shp de la carpeta "
                           "de la carta."]),
    "load_sgm_layers": ("Cargué las capas de la carta geológica del SGM.", ["Capa › Añadir capa › Añadir capa "
                                                                           "vectorial y elige el GPKG de la carta."]),
    "apply_color_palette": ("Apliqué una combinación de colores de Sanzo Wada: colores que combinan bien entre sí.",
                            []),
    "make_climograph": ("Hice el climograma: barras de precipitación y línea de temperatura de cada mes.", []),
    "classify_climate": ("Clasifiqué el clima con Köppen modificado por García, a partir de las normales "
                         "climatológicas.", []),
    "undo_last_change": ("Deshice el último cambio.", []),
}

_UNIT = {"m": "m", "km": "km", "grados": "grados", "porcentaje": "%", "percent": "%"}


class _Values(dict):
    def __missing__(self, key):
        return "…"


def _values(step, name_of=None, lang=None):
    args = dict(step.get("args") or {})

    def nm(v):
        if isinstance(v, list):
            return ", ".join("«%s»" % nm(x) for x in v)
        if name_of and isinstance(v, str):
            try:
                return name_of(v) or v
            except Exception:  # noqa: BLE001
                return v
        return v
    out = _Values()
    for k, v in args.items():
        out[k] = nm(v) if k in ("layer", "mask", "overlay", "points", "polygons", "join", "other_layer", "dem",
                                "raster", "layers", "extent_layer") else (", ".join(map(str, v)) if isinstance(v, list)
                                                                          else v)
    out.setdefault("unit", "m")
    out["unit"] = _UNIT.get(str(out["unit"]), out["unit"])
    out.setdefault("azimuth", 315)
    out.setdefault("altitude", 45)
    out.setdefault("units", "ha")
    out.setdefault("format", "gpkg")
    field = args.get("field")
    out["by"] = (tr(" por el campo «%s»", lang) % field) if field else ""
    out["field_or_none"] = ("«%s»" % field) if field else tr("ninguno (todo en uno)", lang)
    return out


def _text(template, values, lang):
    return tr(template, lang).format_map(values)


def explain(step, name_of=None, title=None, lang=None):
    """Qué hice y por qué, en una o dos frases; None para las consultas."""
    tool = step.get("tool")
    if tool in SKIP:
        return None
    vals = _values(step, name_of, lang)
    if tool == "set_labels" and (step.get("args") or {}).get("enabled") is False:
        return _text("Quité las etiquetas de «{layer}».", vals, lang)
    if tool in TEACH:
        return _text(TEACH[tool][0], vals, lang)
    return tr("Hice: %s.", lang) % (title or tool)


def manual_steps(step, name_of=None, lang=None):
    """[pasos] para hacerlo a mano; [] si no hay menú equivalente; None si no hay que explicarlo."""
    tool = step.get("tool")
    if tool in SKIP:
        return None
    vals = _values(step, name_of, lang)
    if tool in TEACH:
        return [_text(s, vals, lang) for s in TEACH[tool][1]]
    return [tr("Busca la herramienta en la Caja de herramientas de Processing (Ctrl+Alt+T) o en los menús "
               "Vectorial y Ráster.", lang)]


def manual(steps, name_of=None, titles=None, lang=None):
    """Guía en Markdown para repetir los pasos a mano en QGIS ('' si no hay nada que explicar)."""
    blocks = []
    n = 0
    for i, step in enumerate(steps):
        lines = manual_steps(step, name_of, lang)
        if lines is None:
            continue
        n += 1
        title = (titles[i] if titles and i < len(titles) else None) or step.get("tool")
        if not lines:
            lines = [tr("Esto lo hace Owen por su cuenta: no hay un menú de QGIS equivalente.", lang)]
        blocks.append("**%s %d. %s**\n%s" % (tr("Paso", lang), n, title,
                                            "\n".join("%d. %s" % (j, l) for j, l in enumerate(lines, 1))))
    if not blocks:
        return ""
    return tr("**Para hacerlo tú en QGIS:**", lang) + "\n\n" + "\n\n".join(blocks)


# ------------------------------------------------------------------ lo último que hizo Owen (para «¿cómo lo hago?»)
LAST = {"steps": [], "titles": []}
LANG = [None]          # idioma de la respuesta (lo fija el panel en cada turno)


def remember(steps, titles=None):
    keep = [(s, t) for s, t in zip(steps, titles or [None] * len(steps))
            if isinstance(s, dict) and not s.get("failed") and s.get("tool") not in SKIP]
    if keep:
        LAST["steps"] = [s for s, _t in keep]
        LAST["titles"] = [t for _s, t in keep]


def explain_all(steps, name_of=None, titles=None, lang=None):
    """Texto completo: qué hice en cada paso y por qué, y luego cómo hacerlo a mano."""
    lines = []
    for i, step in enumerate(steps):
        e = explain(step, name_of, titles[i] if titles and i < len(titles) else None, lang)
        if e:
            lines.append("%d. %s" % (len(lines) + 1, e))
    if not lines:
        return ""
    out = tr("**Lo que hice y por qué:**", lang) + "\n" + "\n".join(lines)
    guide = manual(steps, name_of, titles, lang)
    return out + ("\n\n" + guide if guide else "")
