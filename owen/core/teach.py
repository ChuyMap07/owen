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
        "describe_algorithm", "search_help", "find_data_sources", "compare_data_sources", "search_open_portal", "check_report", "work_log", "clear_work_log",
        "list_layouts", "list_layout_items", "list_color_ramps", "list_basemaps",
        "list_notes", "list_map_views", "list_inegi_downloads", "list_smn_downloads", "list_sgm_downloads",
        "list_marco_downloads", "list_cem_downloads", "list_census_downloads", "list_land_use_downloads", "list_conabio_downloads",
        "list_country_downloads", "list_db_connections", "db_tables", "list_app_actions", "describe_plugin",
        "set_class_mode", "explain_last_steps", "geoai_status", "suggest_next_tools", "crs_report", "inspect_file", "list_procedures",
        "describe_procedure", "save_procedure", "run_procedure", "export_procedure", "preview_procedure_file", "import_procedure",
        "delete_procedure", "review_objects"}

# Herramienta → (por qué, [pasos a mano]). Los pasos vacíos ([]) significan que no hay un menú de QGIS equivalente
# (lo hace Owen por su cuenta: descargas, paletas de Wada…).
_GEO = "Si la capa está en grados (EPSG:4326), reproyéctala antes a metros (UTM o EPSG:6372)."
TEACH = {
    "run_ai_model": (
        "Pasé la imagen por un modelo entrenado con miles de ejemplos. Marca lo que se parece a esos ejemplos, así que también se equivoca: por eso "
        "cada objeto trae su confianza y queda por revisar.",
        ["Instala el complemento Deepness y carga el modelo.",
         "Elige la imagen y la zona, y procesa.",
         "Ráster › Conversión › Poligonizar convierte el resultado en polígonos."]),
    "evaluate_objects": (
        "Comparé cada objeto con la referencia. La precisión dice cuánto de lo marcado es verdad y la exhaustividad cuánto de lo real se encontró. "
        "Hacen falta las dos: marcar todo da mucha exhaustividad y mala precisión.",
        ["Caja de herramientas › Intersección entre los objetos y la referencia.",
         "Con la calculadora de campos divide el área común entre el área de la unión de los dos polígonos.",
         "Cuenta como acierto lo que pase de 0.5, sin usar dos veces el mismo objeto."]),
    "finish_object_review": (
        "Guardé una copia sin lo que marcaste como incorrecto. La precisión sale de lo que revisaste, y su margen depende de cuántos fueron.",
        ["Abre la tabla de atributos y filtra revision <> 'Incorrecto'.",
         "Clic derecho en la capa › Exportar › Guardar objetos seleccionados como."]),
    "open_cad": (
        "Abrí el plano «{path}» y separé líneas, polígonos, bloques y textos: un plano de CAD llega con todo revuelto en una sola "
        "capa y así no se puede analizar ni pintar.",
        ["Menú Proyecto › Importar/Exportar › Importar capas de DWG/DXF.",
         "Elige el archivo y un GeoPackage de destino; pulsa Importar.",
         "Indica el SRC del plano: un DWG o DXF casi nunca lo trae escrito.",
         "Para los contornos cerrados: Vectorial › Herramientas de geometría › Líneas a polígonos."]),
    "open_arcgis": (
        "Abrí «{path}» con sus grupos y su simbología traducida a QGIS.",
        ["Una geodatabase: menú Capa › Añadir capa › Añadir capa vectorial › Directorio › OpenFileGDB, y elige la carpeta .gdb.",
         "Un .lyrx, .mapx o .aprx no se abre desde los menús de QGIS: agrega sus datos y rehaz los colores a mano."]),
    "apply_arcgis_style": (
        "Traduje la simbología de «{path}» a QGIS y la puse en «{layer}».",
        ["QGIS no lee .lyrx: abre las propiedades de «{layer}» › Simbología y rehaz las clases con los mismos campos y colores."]),
    "install_dwg_reader": (
        "Instalé LibreDWG, un lector libre: QGIS y GDAL por sí solos sólo leen algunos DWG antiguos.", []),
    "download_world_data": (
        "Bajé sólo la zona que pediste de una fuente abierta mundial. Junto al archivo queda una nota con la fuente, la fecha y la "
        "licencia, para citarla en el mapa.", []),
    "connect_data_service": (
        "Conecté un servicio de mapas: QGIS pide al servidor sólo lo que se ve en pantalla.",
        ["Menú Capa › Administrador de fuentes de datos.",
         "Elige el tipo de servicio: WMS/WMTS, WFS/OGC API o Servidor ArcGIS REST.",
         "Pulsa Nueva, pega la dirección y pulsa Conectar.", "Elige la capa y pulsa Añadir."]),
    "write_report": (
        "Medí las capas y armé un informe donde cada cifra dice de qué capa salió y cuándo. Lo que falta quedó marcado para que lo escribas tú.",
        ["Para medir a mano: abre la calculadora de campos y usa $area o $length.",
         "Exporta el mapa desde el layout: Diseño › Exportar como imagen.", "Pega las cifras y la imagen en tu documento y anota la fuente de cada capa."]),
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
    "edit_layout_item": (
        "Cambié un elemento del layout. El tamaño, el color y el lugar le dicen a quien lee qué ver primero.",
        ["En el diseñador haz clic en el elemento y abre Propiedades del elemento.",
         "Ahí están la letra, el color, Posición y tamaño, Rotación, Marco y Fondo."]),
    "apply_pastel_colors": (
        "Pinté con colores pastel: suaves y fáciles de comparar en mapas estadísticos. En los datos numéricos el orden de "
        "los colores va del valor más bajo al más alto.",
        ["Propiedades de la capa › Simbología › Graduado (números) o Categorizado (textos).",
         "En Rampa de color elige Crear nueva rampa › Degradado y pon tus colores."]),
    "manage_map": (
        "Los mapas del proyecto son pestañas: cada una tiene sus propias capas, su sistema de coordenadas y su encuadre. Así un mismo "
        "proyecto guarda, por ejemplo, el mapa base y el geológico sin mezclar sus capas.",
        ["En la barra de pestañas, arriba del mapa, pulsa + para crear un mapa vacío.",
         "Doble clic en una pestaña cambia su nombre; clic derecho la duplica, la cierra o la abre al lado.",
         "En el panel Capas, clic derecho en una capa › Owen › Mover o Copiar a otro mapa."]),
    "send_layers_to_map": (
        "Los mapas del proyecto son pestañas: cada una tiene sus propias capas, su sistema de coordenadas y su encuadre. Así un mismo "
        "proyecto guarda, por ejemplo, el mapa base y el geológico sin mezclar sus capas.",
        ["En la barra de pestañas, arriba del mapa, pulsa + para crear un mapa vacío.",
         "Doble clic en una pestaña cambia su nombre; clic derecho la duplica, la cierra o la abre al lado.",
         "En el panel Capas, clic derecho en una capa › Owen › Mover o Copiar a otro mapa."]),
    "create_maps_layout": (
        "Puse varios mapas del proyecto en una sola hoja. Cada recuadro queda enlazado a su mapa: si cambias sus capas o sus "
        "colores, la hoja se actualiza.",
        ["Complementos › Owen › Crear layout con todos los mapas.",
         "En el diseñador, la flecha del botón Añadir mapa deja elegir qué mapa del proyecto dibujar.",
         "Para cambiar el mapa de un recuadro: Layout › Asignar mapa a elementos del layout."]),
    "create_atlas": (
        "Hice los mapas en serie con el Atlas de QGIS: un solo layout que recorre la capa y en cada página cambia el lugar, el "
        "título y la escala. Si corriges el diseño una vez, se corrige en todos.",
        ["En el diseñador abre Atlas › Configuración del atlas y activa Generar un atlas.",
         "Elige la capa de cobertura (una página por entidad) y el campo con el nombre de la página.",
         "En el mapa, Propiedades del elemento › Controlado por atlas.",
         "En el título usa Insertar o editar una expresión y elige el campo del nombre: cambia solo en cada página.",
         "Atlas › Vista previa para revisarlas y Atlas › Exportar atlas como PDF."]),
    "create_dashboard": (
        "Armé el dashboard con las cifras más importantes arriba, el mapa a un lado y pocas gráficas: cada una contesta una pregunta "
        "(cuánto, cómo ha cambiado, qué lugar ocupa).",
        ["En el diseñador añade etiquetas y usa Insertar o editar una expresión para poner cada cifra.",
         "Las comparaciones salen con agregados, por ejemplo sum(\"POBTOT\") o maximum(\"POBTOT\").",
         "Las gráficas son imágenes con una expresión: Propiedades del elemento › Origen de la imagen › Definido por datos.",
         "Con Atlas › Configuración del atlas todo cambia en cada página."]),
    "export_atlas": ("Exporté todas las páginas del atlas de una vez.",
                     ["En el diseñador: Atlas › Exportar atlas como PDF (o como imágenes)."]),
    "design_map": (
        "Hice un mapa con diseño: el título manda, la simbología va ordenada a un lado, el contexto queda en tonos "
        "suaves y los datos resaltan. Los colores nuevos sólo viven en este mapa: tus capas no cambiaron. Si pediste un estilo dibujado "
        "(relieve, acuarela, plumilla…), el dibujo es una imagen hecha a la medida de la hoja y queda guardada en Mapas_artisticos.",
        ["Proyecto › Nuevo diseño de impresión y Añadir elemento › Añadir mapa.",
         "En el mapa activa Bloquear capas y Bloquear estilos de capas para darle colores propios.",
         "Añadir leyenda, barra de escala, flecha de norte y etiquetas con el título y la fuente.",
         "Usa una sola letra, dos o tres tamaños y deja márgenes amplios."]),
    "basin_geomorphology": (
        "La forma de una cuenca dice cómo responde a la lluvia: una compacta (Gravelius cerca de 1) junta el agua de todos lados casi al mismo tiempo y da "
        "crecidas más bruscas; una alargada la reparte. La curva hipsométrica y su integral dicen cuánto relieve falta por erosionar: arriba de 0.6 "
        "es una cuenca joven y abajo de 0.35 una muy gastada.",
        ["Área, perímetro y longitud: abre la calculadora de campos de la cuenca y usa $area y $perimeter; la longitud mídela con la regla.",
         "Recorta el MDE con la cuenca: Ráster › Extracción › Cortar ráster por capa de máscara.",
         "Cuenta los píxeles de cada franja: Caja de herramientas › Reclasificar por tabla y luego Informe de valores únicos de capa ráster.",
         "En Excel, multiplica los píxeles por el área de la celda, saca el porcentaje y acumúlalo de la cumbre a la salida: ésa es la curva hipsométrica.",
         "La plantilla en blanco de Owen ya trae las fórmulas y las gráficas: pide «dame la plantilla de geomorfología de cuencas»."]),
    "view_3d": (
        "Una escena 3D junta tres cosas: un modelo de elevación que da la altura, tu mapa puesto encima como una tela y los edificios levantados "
        "con su altura. El relieve se exagera porque a escala real casi no se nota: una sierra de 1 km en 40 km de ancho parece plana.",
        ["Ver › Vistas de mapa 3D › Nueva vista de mapa 3D.",
         "En la vista, Configurar › Terreno: tipo «MDE (capa ráster)», elige tu modelo de elevación y sube la Escala vertical a 2 o 3.",
         "En una capa de polígonos, Propiedades › Vista 3D › Símbolo único, y en Extrusión pon el campo de altura (o pisos × 3).",
         "Gira con el botón central del ratón y acerca con la rueda."]),
    "open_symbology": (
        "La simbología decide qué ve primero quien lee el mapa. El panel reúne en un lugar los renderizadores, las variables visuales, los "
        "efectos y las etiquetas, y cada cambio se ve al momento.",
        ["Selecciona la capa en el panel Capas.", "Pulsa el icono Simbología avanzada, arriba de la lista de capas.",
         "Elige el tipo en la primera pestaña; etiquetas, efectos, terreno y galería están en el menú ≡."]),
    "apply_symbol_recipe": (
        "Un efecto cartográfico es un símbolo de varias capas: repite la misma figura con otro tamaño, desenfoque o transparencia. Úsalo en lo "
        "que quieres destacar y deja lo demás discreto; si todo brilla, nada destaca.",
        ["Selecciona la capa y abre Simbología avanzada, arriba de la lista de capas.", "En el menú ≡ entra a Galería y elige la receta; ajusta color y tamaño.",
         "Para verlo por dentro: Propiedades › Simbología, y abre las capas del símbolo y sus Efectos."]),
    "terrain_style": (
        "Un sombreado común usa una sola luz y pierde las laderas que quedan paralelas a ella. Combinar varias luces, la pendiente o la niebla "
        "de los valles da profundidad sin tapar los datos que van encima.",
        ["Ráster › Análisis › Mapa de sombras (hillshade), con «Multidireccional».",
         "Ráster › Análisis › Pendiente, para oscurecer las laderas fuertes.",
         "Propiedades › Simbología: modo de mezcla Multiplicar, y baja la opacidad.",
         "O en Simbología avanzada, menú ≡ › Terreno, elige el relieve ya combinado."]),
    "export_arcgis_style": (
        "Un archivo .lyrx guarda cómo se ve la capa, no sus datos: quien lo reciba necesita también la capa.",
        ["Selecciona la capa y abre Simbología avanzada.", "En el menú ≡ elige exportar a .lyrx.",
         "En ArcGIS Pro: agrega la capa, abre Simbología › Importar y elige el archivo."]),
    "use_arcgis_gallery": (
        "Una galería de símbolos ahorra dibujar desde cero y hace que tus mapas se parezcan entre sí. Los símbolos son del ArcGIS Pro que "
        "tienes instalado: Owen los lee de tu equipo y no los reparte.",
        ["Selecciona la capa y abre Simbología avanzada, arriba de la lista de capas.", "En el menú ≡ entra a Galería y elige la de ArcGIS Pro.",
         "Busca por nombre o por categoría y pulsa el símbolo para aplicarlo."]),
    "relief_3d": (
        "Cada terraza agrupa el terreno entre dos altitudes y se levanta completa, como una maqueta de cartón: así se leen los desniveles sin "
        "fijarse en los colores. El intervalo decide el detalle: muchos escalones se confunden y pocos esconden las formas.",
        ["Ráster › Extracción › Curvas de nivel, con la casilla «Polígonos de contorno» y tu intervalo.",
         "Propiedades › Vista 3D de la capa nueva: altura absoluta y extrusión con el campo de altitud.",
         "Ábrela en Ver › Vistas de mapa 3D."]),
    "export_3d": (
        "El terreno se convierte en una malla de triángulos con tu mapa como textura. Para imprimir, además se cierra con paredes y piso: una "
        "impresora 3D necesita un sólido sin huecos.",
        ["En la vista 3D de QGIS: Exportar escena 3D (OBJ).",
         "Ábrela en Blender para revisarla; para imprimir, ciérrala y guárdala como STL.",
         "Revisa la escala: 10 km en 20 cm son 1:50 000."]),
    "style_3d": (
        "La extrusión levanta cada figura desde el suelo hasta el valor que indiques. Si no es una altura de verdad (por ejemplo, población), dilo en "
        "la leyenda: quien mire puede creer que son edificios.",
        ["Propiedades de la capa › Vista 3D.",
         "Elige Símbolo único y la fijación de altitud (relativa al terreno o absoluta).",
         "En Extrusión usa el botón de definido por datos para elegir un campo."]),
    "design_route": (
        "Un trazo se arma en tres pasos. En planta, tangentes unidas con curvas y espirales: la espiral deja que el volante gire poco a poco y que la "
        "sobreelevación crezca sin brincos. En perfil, una rasante con pendientes que el vehículo sí puede subir y curvas verticales para ver a "
        "tiempo. Y en sección, lo que hay que cortar y rellenar. El radio y la pendiente permitidos salen de la velocidad de proyecto: a más "
        "velocidad, curvas más abiertas y más obra en la sierra.",
        ["Carga un MDE y mira Ráster › Análisis › Pendiente: ahí se ve por dónde es caro pasar.",
         "Crea una capa de líneas y dibuja las tangentes con Añadir línea, de vértice a vértice (cada vértice será una curva).",
         "Pide «¿qué pide la norma para una carretera tipo C a 60 km/h?» para saber el radio mínimo y la pendiente máxima.",
         "Abre Ver › Perfil de elevación y revisa el terreno a lo largo de tu línea.",
         "Pide «traza una carretera tipo C con la línea de la capa …»: Owen le pone curvas, espirales y rasante a tu propia línea y revisa todo."]),
    "site_study": (
        "Comparé los lugares con tres criterios medidos en metros y personas: cuánta gente vive cerca, qué tan lejos está el servicio "
        "que ya existe y qué tan cerca pasa una vía. Cada uno se lleva a la misma escala (0 a 1) antes de sumarlo con su peso; si no, "
        "los metros pesarían más que las personas sólo por ser números más grandes.",
        ["Vectorial › Herramientas de geometría › Centroides, sobre la capa de población por AGEB.",
         "Vectorial › Herramientas de geoproceso › Buffer con tu radio de atención, y Unir atributos por localización (resumen) para sumar "
         "la población.",
         "Caja de herramientas › Distancia al eje más próximo (línea a eje), hacia los servicios que ya existen y hacia las vías.",
         "Calculadora de campos: lleva cada criterio a la escala 0–1 con (valor − mínimo) / (máximo − mínimo) y suma cada uno por su peso.",
         "Cambia los pesos y repite la suma: si el primer lugar cambia, la decisión depende de lo que más te importe."]),
    "make_time_animation": (
        "Hice una animación: un mapa por cada fecha con la misma área, la misma simbología y las mismas clases. Si cada "
        "cuadro tuviera sus propias clases, un color significaría algo distinto cada año y el cambio no se podría comparar.",
        ["Propiedades de la capa › Temporal: activa Control temporal dinámico y elige el campo con la fecha.",
         "Ver › Paneles › Controlador temporal: elige Navegación temporal animada, el periodo y el paso.",
         "Pulsa reproducir para verla y Exportar animación para guardar una imagen por cuadro.",
         "Une las imágenes en un GIF o un video con otro programa, por ejemplo ffmpeg."]),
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
    "satellite_change": (
        "Comparé dos imágenes de la misma época del año. Lo que tapan las nubes no cuenta como «sin cambio», y lo dudoso queda aparte para que lo "
        "revises.",
        ["Baja dos imágenes Sentinel-2 L2A de la misma época con pocas nubes.",
         "Ráster › Calculadora ráster: calcula el NDVI de cada fecha y réstalos.",
         "Marca como cambio lo que suba o baje más de 0.15 y comprueba las manchas en las imágenes a color."]),
    "gold_targets": (
        "Comparé la geología de la zona con la de los sitios donde el SGM ya marcó oro: suelen estar cerca de intrusivos y fallas, y donde se juntan varios "
        "contactos entre rocas. Sirve para decidir dónde revisar primero; no confirma que haya oro.",
        ["Abre la carta geológica 1:50 000 vectorizada y separa los intrusivos con Procesos › Caja de herramientas › Extraer por expresión.",
         "Convierte los contactos en líneas con Vectorial › Herramientas de geometría › Polígonos a líneas.",
         "Rasteriza intrusivos y fallas y usa Ráster › Análisis › Proximidad para la distancia.",
         "Pasa cada capa a una escala de 0 a 100 y súmalas con pesos en la Calculadora ráster."]),
    "mineral_targets": (
        "Junté señales de alteración de la roca (arcillas y óxidos de hierro) con la cercanía a fallas e intrusivos. Donde coinciden conviene mirar "
        "primero, pero sólo el campo y el laboratorio dicen si hay mineral.",
        ["Baja una imagen Sentinel-2 L2A de temporada seca con las bandas B2, B4, B8, B11 y B12.",
         "Ráster › Calculadora ráster: B11 / B12 para arcillas y B4 / B2 para óxidos de hierro. Quita lo que tenga NDVI mayor de 0.25.",
         "Rasteriza las fallas y usa Ráster › Análisis › Proximidad para la distancia.",
         "Pasa cada capa a una escala de 0 a 100 y súmalas con pesos en la Calculadora ráster."]),
    "class_change": (
        "Crucé los dos mapas de clases celda por celda y marqué los cambios que suelen ser errores.",
        ["Alinea los dos mapas: Ráster › Alinear rásters.",
         "Ráster › Calculadora ráster: antes * 1000 + después da un número por cada combinación.",
         "Caja de herramientas › Informe de valores únicos de la capa ráster para obtener la matriz."]),
    "change_check_points": (
        "Repartí puntos al azar por clase. Así también se revisan los cambios que ocupan poco.",
        ["Caja de herramientas › Puntos aleatorios en polígonos, con un número fijo por clase.",
         "Agrega un campo «real» y llénalo viendo las imágenes, sin mirar lo que dice el mapa."]),
    "change_accuracy": (
        "Comparé lo que dice el mapa con lo que viste en cada punto y pesé cada clase por su superficie.",
        ["Haz una tabla con lo que dice el mapa en las filas y lo real en las columnas.",
         "Multiplica cada fila por la parte del área que ocupa su clase y suma la diagonal: esa es la exactitud global."]),
    "compare_periods": ("Comparé las fechas en orden cronológico y resumí las superficies en hectáreas.",
                        ["Comprueba que las fechas, clases, bandas y extensión sean comparables.",
                         "Para imágenes compara el NDVI. Para polígonos cruza las clases con Intersección."]),
    "write_practice_sheet": (
        "Escribí la hoja de la práctica con objetivo, datos, actividades con los menús de QGIS, preguntas y rúbrica; "
        "los datos ya quedaron cargados para que los alumnos hagan el análisis.", []),
    "travel_time_area": ("Calculé la distancia recorrible por la red para cada intervalo a velocidad constante.",
                         ["Prepara una red con vértices en los cruces y elige el origen.",
                          "En Processing usa Área de servicio desde punto y convierte las calles en corredores."]),
    "review_map": ("Revisé el mapa como en una revisión de cartografía: título, escala, norte, leyenda, fuente, SRC, "
                   "colores y etiquetas.", []),
    "prepare_field_project": ("Creé una capa con identificador único, fecha, categoría y foto para cada punto.",
                              ["Copia al dispositivo sólo la carpeta indicada, incluidos el proyecto, los datos y DCIM.",
                               "Si Owen usó QFieldSync, conserva el original en el equipo.",
                               "Prueba el formulario y una foto con el dispositivo sin conexión."]),
    "import_field_data": ("Recibí una copia de los puntos y sus fotos. El paquete original se conserva.", []),
    "field_report": ("Generé una ficha por captura con coordenadas y ubicación dentro del conjunto.", []),
    "fix_map": ("Corregí lo que el revisor cartográfico podía arreglar solo; lo demás quedó en la lista.",
                ["Título, escala, norte y leyenda: en el diseñador, Añadir elemento.",
                 "Colores: Propiedades › Simbología (prueba la vista de daltonismo en Ver › Vista previa).",
                 "Etiquetas encimadas: Propiedades › Etiquetas › Ubicación › Superposición: Nunca superponer."]),
    "terrain_profile": ("Muestreé la elevación a lo largo de la traza y marqué las unidades geológicas que cruza.",
                        ["Selecciona la traza y abre Ver › Perfil de elevación.",
                         "Activa el MDE y compara el eje horizontal con el vertical."]),
    "viewshed": ("Calculé qué celdas del terreno puede ver el observador a la altura indicada.",
                 ["Usa un MDE en metros y selecciona un punto.",
                  "En la caja de herramientas busca Cuenca visual y fija altura y radio."]),
    "georeference_image": ("Ajusté una transformación afín a la cuadrícula. El RMS resume el error en los controles.",
                           ["En Georreferenciador elige cruces repartidos por el mapa.",
                            "Comprueba el EPSG y contrasta con un punto independiente antes de medir."]),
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
                                                                           "vectorial y elige el GPKG de la carta.",
                                                                            "Los rumbos y echados: capa "
                                                                            "datos_estructurales; en Simbología, "
                                                                            "un marcador con Rotación = \"rumbo\".",
                                                                            "Las zonas de alteración: capa alteracion; su "
                                                                            "borde es aproximado, compáralo con el fondo."]),
    "apply_color_palette": ("Apliqué una combinación de colores de Sanzo Wada: colores que combinan bien entre sí.",
                            []),
    "make_climograph": ("Hice el climograma: barras de precipitación y línea de temperatura de cada mes.", []),
    "classify_climate": ("Clasifiqué el clima con Köppen modificado por García, a partir de las normales "
                         "climatológicas.", []),
    "undo_last_change": ("Deshice el último cambio.", []),
}

# Laboratorio de SIG 1 (2.42.0): las herramientas de los ejercicios de clase.
TEACH.update({
    "spatial_bookmark": (
        "Guardé la vista como marcador espacial: así regresas a la misma zona y escala con un clic.",
        ["Menú Ver › Nuevo marcador espacial (Ctrl+B) y escribe el nombre.",
         "Para volver: Ver › Administrador de marcadores espaciales (Ctrl+Shift+B), doble clic en el marcador."]),
    "set_scale_visibility": (
        "Limité las escalas a las que se dibuja «{layer}»: un mapa general no se llena de detalle y el detalle aparece "
        "al acercarte.",
        ["Clic derecho en «{layer}» › Propiedades › Representación (para las etiquetas: pestaña Etiquetas › "
         "Representación).", "Activa Visibilidad dependiente de la escala.",
         "Mínima (más alejada): {min_scale}; Máxima (más cercana): {max_scale}.", "Pulsa Aceptar."]),
    "set_project_scales": (
        "Agregué escalas a la lista del proyecto: aparecen en el selector de escala de la barra de abajo.",
        ["Menú Proyecto › Propiedades › Vista.", "Activa Escalas predefinidas del proyecto y agrega con el botón «+»: "
         "{scales}.", "Pulsa Aceptar."]),
    "zoom_native_resolution": (
        "Puse el mapa a la resolución nativa de «{layer}»: un píxel de la imagen ocupa un píxel de la pantalla, así ves "
        "todo su detalle sin inventar información.",
        ["Clic derecho en «{layer}» › Zum a la resolución nativa (100%)."]),
    "add_table_relation": (
        "Relacioné «{parent}» (uno) con «{child}» (muchos) por {parent_field}: en el formulario de cada entidad madre "
        "ves sus hijas, sin copiar datos como en una unión.",
        ["Menú Proyecto › Propiedades › Relaciones › Añadir relación.",
         "Capa referenciada (madre): «{parent}», campo {parent_field}; Capa que referencia (hija): «{child}», campo "
         "{child_field}.", "Pulsa Aceptar; abre el formulario de una entidad de «{parent}» para ver sus hijas."]),
    "set_conditional_format": (
        "Le puse formato condicional a la tabla de «{layer}»: las filas que cumplen la condición se ven de otro color y "
        "se encuentran rápido.",
        ["Abre la tabla de atributos de «{layer}».", "Botón Formato condicional (el icono de la paleta) › «+».",
         "Condición: {expression}; elige el color de fondo y pulsa Hecho."]),
    "set_field_aliases": (
        "Cambié los nombres que se ven de los campos de «{layer}» (alias) u oculté columnas: la tabla se lee mejor y el "
        "archivo no cambia.",
        ["Clic derecho en «{layer}» › Propiedades › Formulario de atributos.",
         "Elige cada campo y escribe su Alias; para ocultarlo, en Tipo de control elige Oculto.", "Pulsa Aceptar."]),
    "field_calculator": (
        "Calculé el campo {field} de «{layer}» con {expression}: cada entidad guarda su resultado en la tabla.",
        ["Abre la tabla de atributos de «{layer}» y pulsa la Calculadora de campos (el ábaco).",
         "Crear un nuevo campo (o Actualizar campo existente): {field}; tipo y longitud si es nuevo.",
         "Expresión: {expression}. Si sólo es para algunas, primero selecciónalas y marca Sólo actualizar las "
         "entidades seleccionadas.", "Pulsa Aceptar y guarda la edición."]),
    "set_diagrams": (
        "Puse diagramas en «{layer}» con {fields}: cada entidad muestra cómo se reparte su total.",
        ["Clic derecho en «{layer}» › Propiedades › Diagramas.", "Elige Diagrama de tarta (o barras) y agrega los "
         "atributos {fields} con «+».", "En Tamaño elige Tamaño fijo o Escalado por el campo {size_field}.",
         "Pulsa Aceptar."]),
    "create_empty_layer": (
        "Creé la capa vacía «{name}» de {geometry}: ya puedes digitalizar sobre la imagen o el mapa base.",
        ["Menú Capa › Crear capa › Nueva capa GeoPackage (o Nueva capa de archivo shape).",
         "Nombre: «{name}»; Tipo de geometría: {geometry}; SRC: {crs}; agrega los campos.",
         "Pulsa Aceptar, activa la edición (lápiz) y usa Añadir entidad."]),
    "dms_to_decimal": (
        "Convertí las coordenadas de texto (grados, minutos y segundos) de «{layer}» a grados decimales: decimal = "
        "grados + minutos/60 + segundos/3600, negativo al oeste y al sur.",
        ["Abre la Calculadora de campos de «{layer}» y crea LAT (decimal) con una expresión como "
         "to_decimal(\"{lat_field}\") o con regexp_substr para grados, minutos y segundos.",
         "Haz lo mismo con LON.", "Menú Capa › Añadir capa › Añadir capa de texto delimitado o Crear puntos desde la "
         "tabla, con X = LON y Y = LAT en EPSG:4326."]),
    "kernel_density": (
        "Hice la densidad kernel de «{layer}» con radio de {radius} m: cada píxel dice cuánta concentración de puntos "
        "hay alrededor (por km²).",
        ["Caja de herramientas de Processing › Interpolación › Mapa de calor (estimación de densidad kernel).",
         "Capa de puntos: «{layer}»; Radio: {radius} m; Tamaño de píxel: {pixel_size}; Peso desde campo: "
         "{weight_field}.", "La capa debe estar en metros (UTM o EPSG:6372). Pulsa Ejecutar."]),
    "reclassify_raster": (
        "Reclasifiqué «{layer}» con los límites {breaks}: cada píxel queda con el número de su clase, listo para "
        "convertir a polígonos o medir áreas.",
        ["Caja de herramientas de Processing › Análisis ráster › Reclasificar por tabla.",
         "Capa ráster: «{layer}»; en la tabla escribe Mínimo, Máximo y Valor de cada clase ({breaks}).",
         "Pulsa Ejecutar."]),
    "raster_to_polygons": (
        "Convertí «{layer}» a polígonos: cada zona de píxeles con el mismo valor es un polígono que puedes medir y "
        "consultar.", ["Menú Ráster › Conversión › Poligonizar (ráster a vectorial).",
                       "Capa de entrada: «{layer}»; Nombre del campo: {field}.", "Pulsa Ejecutar."]),
    "pivot_table": (
        "Hice una tabla dinámica de «{layer}»: {row_field} en las filas y {column_field} en las columnas, con el {stat} "
        "en cada cruce.",
        ["Instala el complemento Group Stats (Complementos › Administrar e instalar).",
         "Vectorial › Group Stats: arrastra {row_field} a Filas, {column_field} a Columnas y el valor a Valor.",
         "Pulsa Calcular y exporta a CSV."]),
    "add_layout_table": (
        "Puse la tabla de «{layer}» en el layout con su título y fuente: así el mapa muestra los datos que lo explican.",
        ["En el diseñador: Agregar elemento › Agregar tabla de atributos y dibuja el recuadro.",
         "En Propiedades del elemento › Capa: «{layer}»; Atributos… para elegir y ordenar columnas.",
         "Agrega etiquetas de texto para el título y la fuente."]),
})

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
                                "raster", "layers", "extent_layer", "parent", "child") else (", ".join(map(str, v)) if isinstance(v, list)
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
