"""Ejemplos del trabajo de todos los días en QGIS: ver, abrir, guardar, contar, seleccionar, campos, geoprocesos, relieve, imágenes, layouts.

Son las herramientas más viejas de Owen. Con tanto tema nuevo, desde la v9 el repaso casi no las traía: al preparar la v18, 45 de las 294
que ve el modelo no tenían ningún ejemplo y otras 84 menos de cinco. `pruebas/entrenamiento_v19_t.py` cuida que no vuelva a pasar.

La idea que debe aprender: si las capas y los campos ya están en el contexto, se hace en un paso y con los ids de verdad; no se inventan campos.

`TASKS[tema]` = (capas del proyecto, [(herramienta, frases para entrenar, de validación, de prueba, argumentos)]). En las frases, `{a}` es el
nombre de esa capa o el valor; en los argumentos, `v.a` su id y los demás valores tal cual.
"""
from types import SimpleNamespace

from ejemplos import cap, case, layer_id, project, step

PREFIX = "diario_"
OK = ("Va, lo hago.", "Lo hago con las capas del proyecto.", "Listo, ése es el paso.")

# Capas: clave → (tipo, nombres por partición, campos). `{f}`, `{h}` son campos numéricos y `{g}` uno de texto.
LAYERS = {
    "a": ("Polygon", (("Municipios", "Colonias", "Parcelas", "Ejidos"), ("Distritos",), ("Comunas",)), "NOMBRE:String, {g}:String, {f}:Real, {h}:Real"),
    "b": ("Polygon", (("Zona de estudio", "Reserva", "Polígono urbano"), ("Área de interés",), ("Perímetro",)), "id:Integer64, NOMBRE:String"),
    "p": ("Point", (("Escuelas", "Pozos", "Localidades", "Clínicas"), ("Bodegas",), ("Mercados",)), "CVE:String, {g}:String, {f}:Real"),
    "q": ("Point", (("Mediciones", "Sondeos"), ("Aforos",), ("Muestreos",)), "folio:String, {f}:Real"),
    "l": ("LineString", (("Ríos", "Caminos", "Canales"), ("Arroyos",), ("Brechas",)), "NOMBRE:String, orden:Integer"),
    "c": ("Polygon", (("Cuenca alta", "Cuenca del norte", "Microcuenca"), ("Subcuenca oeste",), ("Cuenca baja",)), "id:Integer64"),
    "u": ("Polygon", (("Uso de suelo 2010", "Coberturas 2012"), ("Vegetación 2008",), ("Ocupación 2005",)), "CLASE:String"),
    "w": ("Polygon", (("Uso de suelo 2020", "Coberturas 2022"), ("Vegetación 2018",), ("Ocupación 2015",)), "CLASE:String"),
    "s": ("Polygon", (("Muestras de campo", "Zonas de entrenamiento"), ("Polígonos de muestra",), ("Sitios verificados",)), "clase:String"),
    "o": ("Polygon", (("Litología", "Geología"), ("Unidades de roca",), ("Tipos de roca",)), "ROCA:String"),
    "k": ("Point", (("Presa", "Punto de aforo"), ("Salida de la cuenca",), ("Boquilla",)), "id:Integer64"),
    "t": ("NoGeometry", (("Tabla de población", "Censo escolar"), ("Padrón",), ("Registro anual",)), "CVE:String, total:Integer"),
    "i": ("Point", (("Sismos 2025", "Sismos de Guerrero"), ("Temblores 2024",), ("Sismicidad 2023",)), "fecha:String, magnitud:Real, profundidad:Real"),
    "d": ("raster", (("MDE", "Modelo de elevación", "CEM"), ("Terreno",), ("Altitudes",)), "1 banda"),
    "e": ("raster", (("Pendiente", "Distancia a ríos"), ("Riesgo por lluvia",), ("Peligro sísmico",)), "1 banda"),
    "r": ("raster", (("Imagen Sentinel 2019", "Landsat 2015"), ("Escena 2016",), ("Satelital 2014",)), "6 bandas"),
    "z": ("raster", (("Imagen Sentinel 2024", "Landsat 2023"), ("Escena 2021",), ("Satelital 2025",)), "6 bandas"),
}
NUMBERS = dict(f=("poblacion", "total", "SUPERFICIE", "VIVIENDAS", "costo"), h=("mujeres", "AREA_KM2", "hogares", "empleos"), g=("tipo", "estatus", "CATEGORIA", "zona"))

TASKS = {
    "vista": (("a", "p", "l", "r"), [
        ("set_layer_visibility", ("esconde {p}", "oculta la capa {p}", "no quiero ver {p} por ahora"), "apaga {p}", "que no se vea {p}", lambda v: dict(layer=v.p, visible=False)),
        ("set_layer_visibility", ("vuelve a mostrar {l}", "enciende la capa {l}", "prende {l}"), "activa {l} para que se vea", "que {l} aparezca otra vez", lambda v: dict(layer=v.l, visible=True)),
        ("zoom_full", ("quiero ver todo el mapa", "aléjate hasta que se vea todo", "zoom a la extensión completa"), "que quepan todas las capas en la vista", "enséñame el mapa entero", lambda v: {}),
        ("zoom_to_selection", ("acércate a lo que seleccioné en {a}", "zoom a la selección de {a}"), "lleva el mapa a lo seleccionado de {a}", "enfoca lo que está marcado en {a}", lambda v: dict(layer=v.a)),
        ("zoom_to_coordinates", ("centra el mapa en {lat}, {lon}", "ve a la coordenada {lat}, {lon}", "llévame a latitud {lat} y longitud {lon}"), "ubica el mapa en {lat}, {lon}",
         "muéstrame qué hay en {lat}, {lon}", lambda v: dict(lat=v.lat, lon=v.lon)),
        ("set_map_view_scale", ("pon el mapa a escala 1:{scale}", "quiero ver el lienzo a 1:{scale}"), "cambia la vista a 1:{scale}", "ajusta el lienzo a la escala 1:{scale}", lambda v: dict(scale=v.scale)),
        ("clear_selection", ("quita la selección de {p}", "deselecciona todo en {p}"), "ya no quiero nada seleccionado en {p}", "limpia lo marcado en {p}", lambda v: dict(layer=v.p)),
        ("invert_selection", ("invierte la selección de {p}", "selecciona al revés en {p}: los que no están"), "dale la vuelta a la selección de {p}", "marca en {p} justo lo que no está marcado", lambda v: dict(layer=v.p)),
        ("spatial_bookmark", ("guarda esta vista como marcador «{word}»", "crea un marcador espacial llamado «{word}»"), "recuerda este encuadre con el nombre «{word}»", "marca este sitio como «{word}» para volver después",
         lambda v: dict(action="crear", name=v.word)),
        ("spatial_bookmark", ("ve al marcador «{word}»", "regresa a la vista guardada «{word}»"), "abre el marcador «{word}»", "llévame de vuelta al marcador «{word}»", lambda v: dict(action="ir", name=v.word)),
        ("zoom_native_resolution", ("muestra {r} a su resolución nativa", "zoom al 100 % de {r}"), "ve {r} píxel por píxel", "pon {r} a tamaño real, un píxel por píxel de pantalla", lambda v: dict(layer=v.r)),
        ("set_scale_visibility", ("que {p} sólo se vea a partir de 1:{scale}", "muestra {p} nada más cuando me acerque a 1:{scale}"), "no dibujes {p} si la escala es más lejana que 1:{scale}",
         "limita {p} para que aparezca hasta estar a 1:{scale}", lambda v: dict(layer=v.p, min_scale=str(v.scale))),
        ("set_project_scales", ("agrega la escala 1:{scale} a la lista del proyecto", "añade 1:{scale} a las escalas predefinidas"), "quiero 1:{scale} en el selector de escalas",
         "mete 1:{scale} entre las escalas del proyecto", lambda v: dict(scales=[v.scale]))]),
    "panel": (("a", "p", "l", "d"), [
        ("move_layer", ("pon {p} hasta arriba", "sube {p} al principio de la lista"), "que {p} quede encima de todo", "manda {p} hasta mero arriba", lambda v: dict(layer=v.p, position="arriba")),
        ("move_layer", ("manda {d} al fondo", "baja {d} hasta abajo"), "deja {d} detrás de todo", "que {d} sea la última capa", lambda v: dict(layer=v.d, position="abajo")),
        ("move_layer", ("pon {l} debajo de {p}", "mueve {l} justo abajo de {p}"), "acomoda {l} por debajo de {p}", "quiero {l} inmediatamente debajo de {p}", lambda v: dict(layer=v.l, position="debajo", reference=v.p)),
        ("duplicate_layer", ("duplica {a}", "haz una copia de la capa {a} en el proyecto"), "quiero {a} dos veces, para probar otro estilo", "clona {a}", lambda v: dict(layer=v.a)),
        ("show_feature_count", ("muestra cuántos elementos tiene {p} junto a su nombre", "pon el conteo de entidades en el panel para {p}"), "que se vea el número de objetos de {p} en la lista de capas",
         "activa el contador de {p} en el panel", lambda v: dict(layer=v.p, show=True)),
        ("set_layer_opacity", ("pon {a} al {pct} % de opacidad", "deja {a} con opacidad de {pct}"), "opacidad {pct} para {a}", "baja la opacidad de {a} a {pct} por ciento", lambda v: dict(layer=v.a, opacity=v.pct / 100)),
        ("clear_layer_filter", ("quita el filtro de {a}", "vuelve a mostrar todos los registros de {a}"), "{a} sin filtro", "deshazte del filtro que tiene {a}", lambda v: dict(layer=v.a)),
        ("organize_layers", ("ordena el panel de capas en grupos", "agrupa mis capas por tipo"), "acomoda la lista de capas", "tengo un desorden en el panel, organízalo", lambda v: {})]),
    "proyecto": (("a", "l"), [
        ("save_project", ("guarda el proyecto", "guárdame el proyecto como está"), "salva el proyecto", "no quiero perder nada: guarda el proyecto", lambda v: {}),
        ("save_project", ("guarda el proyecto como {out}.qgz", "guardar como {out}.qgz"), "deja una copia del proyecto en {out}.qgz", "quiero el proyecto con otro nombre: {out}.qgz", lambda v: dict(path=v.out + ".qgz")),
        ("set_project_crs", ("cambia el SRC del proyecto a {crs}", "pon el proyecto en {crs}"), "que el mapa trabaje en {crs}", "usa {crs} como sistema del proyecto", lambda v: dict(crs=v.crs)),
        ("set_project_title", ("ponle de título al proyecto «{word}»", "el proyecto se llama «{word}»"), "titula el proyecto «{word}»", "que el proyecto lleve el título «{word}»", lambda v: dict(title=v.word)),
        ("export_map_image", ("guarda lo que se ve en el mapa como imagen", "saca un PNG de la vista actual"), "hazme una captura del lienzo", "quiero la vista del mapa en una imagen", lambda v: {}),
        ("undo_last_change", ("deshaz lo último", "regresa el cambio que acabas de hacer"), "anula el último cambio", "ay no, déjalo como estaba", lambda v: {}),
        ("package_project", ("empaca el proyecto para mandarlo", "prepara el proyecto con todas sus capas para compartirlo"), "mete proyecto y datos en un zip", "necesito pasarle el proyecto completo a una compañera", lambda v: {}),
        ("crs_report", ("revisa los sistemas de coordenadas de mis capas", "¿tengo SRC mezclados?"), "haz un reporte de los SRC", "¿todas mis capas están en el mismo sistema?", lambda v: {}),
        ("analyze_project", ("revisa mi proyecto y dime qué problemas tiene", "analiza el proyecto"), "¿qué está mal en este proyecto?", "hazle un chequeo general al proyecto", lambda v: {})]),
    "abrir": (("a",), [
        ("add_layer_from_file", ("abre {out}.gpkg", "carga el archivo {out}.gpkg"), "agrega {out}.gpkg al mapa", "mete al proyecto {out}.gpkg", lambda v: dict(path=v.out + ".gpkg")),
        ("add_csv_layer", ("carga el CSV {out}.csv con x en la columna {xx} y y en {yy}", "abre {out}.csv como puntos: longitud {xx}, latitud {yy}"), "pon en el mapa {out}.csv; las coordenadas son {xx} y {yy}",
         "de {out}.csv haz puntos con las columnas {xx} (x) y {yy} (y)", lambda v: dict(path=v.out + ".csv", x_field=v.xx, y_field=v.yy)),
        ("load_folder", ("carga todas las capas de la carpeta {out}", "abre todo lo que hay en {out}"), "agrega la carpeta {out} completa", "mete al mapa cuanto archivo haya en la carpeta {out}", lambda v: dict(folder=v.out)),
        ("add_basemap", ("pon {base} de fondo", "agrega el mapa base {base}"), "quiero ver {base} detrás de mis capas", "usa {base} como fondo", lambda v: dict(name=v.base)),
        ("add_world_map", ("carga el mapa del mundo", "agrega los países del mundo"), "pon el mapa mundial", "necesito un mapa de países para ubicarme", lambda v: dict(which="paises")),
        ("add_world_map", ("agrega sólo los países de {cont}", "carga los países de {cont}"), "quiero nada más {cont} por países", "pon los países de {cont}, sin los demás", lambda v: dict(which="paises", continent=v.cont)),
        ("list_basemaps", ("¿qué mapas base tienes?", "enlista los mapas base"), "¿cuáles fondos de mapa hay?", "¿qué opciones de fondo puedo usar?", lambda v: {})]),
    "guardar": (("a", "p"), [
        ("export_layer", ("exporta {a} a {ext}", "guarda {a} en formato {ext}"), "pasa {a} a {ext}", "necesito {a} en {ext}", lambda v: dict(layer=v.a, format=v.fmt)),
        ("export_layer", ("exporta sólo lo seleccionado de {p} a {ext}", "guarda en {ext} lo que tengo seleccionado en {p}"), "de {p}, pasa a {ext} nada más lo seleccionado", "saca a {ext} únicamente lo marcado de {p}",
         lambda v: dict(layer=v.p, format=v.fmt, only_selected=True)),
        ("make_layers_permanent", ("guarda todas las capas temporales", "haz permanentes las capas temporales"), "que no se pierdan las capas temporales", "las capas en memoria, pásalas a archivo", lambda v: {}),
        ("make_layers_permanent", ("haz permanente la capa {a}", "guarda {a}, que es temporal"), "{a} es temporal: consérvala", "que {a} no se borre al cerrar", lambda v: dict(layers=[v.a])),
        ("save_products", ("guarda todos los resultados en {out}", "deja los productos ordenados en la carpeta {out}"), "exporta todos los productos a {out}", "junta mapas, capas y tablas en {out}", lambda v: dict(folder=v.out)),
        ("make_output_folder", ("crea una carpeta de resultados que se llame «{word}»", "haz la carpeta «{word}» para guardar lo que salga"), "que los resultados vayan a una carpeta nueva «{word}»",
         "abre una carpeta «{word}» y guarda ahí lo que hagas", lambda v: dict(name=v.word))]),
    "contar": (("a", "p", "l", "d"), [
        ("count_features", ("¿cuántos registros tiene {p}?", "cuenta los elementos de {p}"), "¿de cuántos objetos es {p}?", "dime el total de entidades de {p}", lambda v: dict(layer=v.p)),
        ("count_features", ("¿cuántos de {a} pasan de {n} en {f}?", "cuenta en {a} los que tienen {f} mayor que {n}"), "¿cuántos hay en {a} con {f} arriba de {n}?", "número de {a} cuyo {f} supera {n}",
         lambda v: dict(layer=v.a, expression='"%s" > %d' % (v.f, v.n))),
        ("field_statistics", ("dame las estadísticas de {f} en {a}", "promedio, mínimo y máximo de {f} en {a}"), "¿cuál es la media de {f} en {a}?", "resúmeme los valores de {f} de {a}", lambda v: dict(layer=v.a, field=v.f)),
        ("summarize_by_field", ("suma {f} por {g} en {a}", "total de {f} para cada {g} de {a}"), "en {a}, ¿cuánto {f} hay por {g}?", "agrupa {a} por {g} y suma {f}", lambda v: dict(layer=v.a, group_field=v.g, value_field=v.f, stat="suma")),
        ("summarize_by_field", ("¿cuántos hay de cada {g} en {p}?", "cuenta {p} por {g}"), "conteo de {p} según {g}", "reparte {p} por {g} y dime cuántos salen", lambda v: dict(layer=v.p, group_field=v.g)),
        ("query_features", ("los {k5} de {a} con más {f}", "dime los {k5} mayores de {a} por {f}"), "¿cuáles son los {k5} primeros de {a} en {f}?", "ranking de los {k5} más altos en {f} de {a}",
         lambda v: dict(layer=v.a, order_by=v.f, descending=True, limit=v.k5)),
        ("query_features", ("los {k5} de {a} con menos {f}", "dime los {k5} de {a} que tienen el {f} más bajo"), "¿cuáles {k5} de {a} andan más abajo en {f}?", "los {k5} últimos de {a} según {f}",
         lambda v: dict(layer=v.a, order_by=v.f, descending=False, limit=v.k5)),
        ("measure_features", ("¿cuánto miden en total {l}?", "longitud total de {l}"), "¿cuántos kilómetros suman {l}?", "mide {l} completos", lambda v: dict(layer=v.l)),
        ("raster_statistics", ("¿cuál es la altitud máxima de {d}?", "mínimo y máximo de {d}"), "¿entre qué alturas anda {d}?", "dime el valor más alto que hay en {d}", lambda v: dict(layer=v.d)),
        ("sample_distinct_values", ("¿qué valores distintos hay en {g} de {a}?", "enlista los {g} que aparecen en {a}"), "¿qué {g} existen en {a}?", "muéstrame las opciones del campo {g} en {a}", lambda v: dict(layer=v.a, field=v.g))]),
    "seleccion": (("a", "b", "p", "l"), [
        ("select_by_location", ("selecciona {p} que estén dentro de {b}", "marca {p} que caen en {b}"), "de {p}, selecciona lo que está adentro de {b}", "ilumina en {p} todo lo que queda dentro de {b}",
         lambda v: dict(layer=v.p, other_layer=v.b, predicate="dentro")),
        ("select_by_location", ("selecciona {p} a menos de {m} m de {l}", "marca {p} que estén a {m} metros o menos de {l}"), "¿cuáles {p} quedan a menos de {m} m de {l}? selecciónalos", "señala {p} que están a no más de {m} m de {l}",
         lambda v: dict(layer=v.p, other_layer=v.l, distance=v.m, unit="m")),
        ("select_features", ("selecciona en {a} los de {f} mayor que {n}", "marca en {a} donde {f} pase de {n}"), "selecciona {a} con {f} por encima de {n}", "ilumina en {a} los que rebasan {n} de {f}",
         lambda v: dict(layer=v.a, expression='"%s" > %d' % (v.f, v.n))),
        ("set_layer_filter", ("filtra {a} para ver sólo los de {f} menor que {n}", "muestra en {a} nada más donde {f} sea menor que {n}"), "deja visibles en {a} los de {f} por debajo de {n}",
         "que {a} sólo enseñe los que no llegan a {n} en {f}", lambda v: dict(layer=v.a, expression='"%s" < %d' % (v.f, v.n))),
        ("extract_to_new_layer", ("pasa lo seleccionado de {a} a una capa nueva", "haz una capa con lo que seleccioné en {a}"), "crea una capa aparte con la selección de {a}", "lo marcado en {a} lo quiero en su propia capa",
         lambda v: dict(layer=v.a, only_selected=True)),
        ("extract_to_new_layer", ("saca a una capa nueva los de {a} con {f} mayor que {n}", "crea otra capa con {a} donde {f} supere {n}"), "separa en una capa los de {a} con más de {n} en {f}",
         "quiero aparte los de {a} que tienen {f} arriba de {n}", lambda v: dict(layer=v.a, expression='"%s" > %d' % (v.f, v.n)))]),
    "campos": (("a", "p", "t"), [
        ("add_calculated_field", ("agrega a {a} un campo calculado {new} que sea {f} entre {h}", "campo virtual {new} en {a}: {f} dividido entre {h}"), "calcula {new} como {f}/{h} en {a}, sin tocar el archivo",
         "en {a} necesito {new}, o sea {f} entre {h}, sin modificar los datos", lambda v: dict(layer=v.a, name=v.new, expression='"%s" / "%s"' % (v.f, v.h))),
        ("field_calculator", ("con la calculadora de campos guarda en {a} el campo {new} = {f} * {k5}", "crea en {a} el campo {new} de verdad, con {f} por {k5}"), "escribe en {a} un campo {new} con {f} multiplicado por {k5}",
         "que quede guardado en la tabla de {a} un {new} igual a {f} por {k5}", lambda v: dict(layer=v.a, field=v.new, expression='"%s" * %d' % (v.f, v.k5))),
        ("edit_fields", ("agrega a {p} un campo de texto llamado {new}", "añade la columna {new} de tipo texto a {p}"), "ponle a {p} un campo {new} para escribir texto", "le falta a {p} una columna de texto {new}",
         lambda v: dict(layer=v.p, add=[{"name": v.new, "type": "texto"}])),
        ("edit_fields", ("renombra el campo {f} de {a} a {new}", "cambia el nombre de la columna {f} por {new} en {a}"), "en {a}, que {f} se llame {new}", "el campo {f} de {a} debe llamarse {new}", lambda v: dict(layer=v.a, rename={v.f: v.new})),
        ("set_field_aliases", ("ponle el alias «{word}» al campo {f} de {a}", "que {f} aparezca como «{word}» en la tabla de {a}"), "muestra {f} con el nombre «{word}» en {a}, sin renombrarlo",
         "en {a}, {f} debe leerse «{word}» pero sin cambiar el archivo", lambda v: dict(layer=v.a, aliases={v.f: v.word})),
        ("join_table", ("une {t} a {p} con el campo CVE", "pega los datos de {t} en {p} usando CVE"), "junta {p} con {t} por CVE", "trae a {p} las columnas de {t}; coinciden en CVE", lambda v: dict(layer=v.p, table=v.t, layer_field="CVE", table_field="CVE")),
        ("add_table_relation", ("relaciona {p} con {t} por CVE, uno a muchos", "crea una relación entre {p} y {t} con la clave CVE"), "que cada registro de {p} muestre los suyos de {t} por CVE",
         "vincula {p} (uno) con {t} (muchos) mediante CVE", lambda v: dict(parent=v.p, child=v.t, parent_field="CVE", child_field="CVE")),
        ("dms_to_decimal", ("convierte a grados decimales las coordenadas en grados, minutos y segundos del campo {g} de {p}", "el campo {g} de {p} trae grados minutos segundos: pásalo a decimales"),
         "pasa {g} de {p} de sexagesimal a decimal", "en {p}, {g} está en GMS y lo ocupo en decimal", lambda v: dict(layer=v.p, field=v.g))]),
    "tabla": (("a", "p"), [
        ("open_attribute_table", ("abre la tabla de atributos de {a}", "enséñame la tabla de {a}"), "quiero ver los registros de {a} en su tabla", "ábreme los atributos de {a}", lambda v: dict(layer=v.a)),
        ("set_conditional_format", ("en la tabla de {a} resalta en {color} las filas con {f} mayor que {n}", "pinta de {color} los renglones de la tabla de {a} donde {f} pase de {n}"),
         "que en la tabla de {a} salgan en {color} las filas de {f} arriba de {n}", "marca de {color} en la tabla de {a} cada fila cuyo {f} rebase {n}",
         lambda v: dict(layer=v.a, expression='"%s" > %d' % (v.f, v.n), background=v.color)),
        ("pivot_table", ("haz una tabla dinámica de {a}: filas {g}, columnas NOMBRE", "tabla cruzada de {a} con {g} en las filas y NOMBRE en las columnas"), "cruza {g} contra NOMBRE en {a}",
         "tabla de doble entrada de {a}: {g} hacia abajo y NOMBRE a lo ancho", lambda v: dict(layer=v.a, row_field=v.g, column_field="NOMBRE")),
        ("find_empty_values", ("¿qué campos vacíos tiene {p}?", "busca registros incompletos en {p}"), "revisa si a {p} le faltan datos", "¿hay celdas en blanco en {p}?", lambda v: dict(layer=v.p)),
        ("remove_duplicates", ("quita los repetidos de {p} según CVE", "elimina duplicados de {p} por la clave CVE"), "deja un solo registro por CVE en {p}", "en {p} hay CVE repetidas, límpialas", lambda v: dict(layer=v.p, fields=["CVE"])),
        ("remove_duplicates", ("elimina las geometrías duplicadas de {a}", "quita de {a} las formas repetidas"), "borra en {a} los polígonos encimados idénticos", "en {a} hay figuras calcadas, quédate con una",
         lambda v: dict(layer=v.a, by_geometry=True)),
        ("check_data_quality", ("revisa la calidad de {a}", "¿tiene errores la capa {a}?"), "haz un control de calidad de {a}", "antes de entregar {a}, dime qué errores trae", lambda v: dict(layer=v.a))]),
    "cortes": (("a", "b", "l"), [
        ("clip_layer", ("recorta {l} con {b}", "corta {l} al límite de {b}"), "deja {l} sólo dentro de {b}", "quiero {l} hasta donde llega {b}", lambda v: dict(layer=v.l, mask=v.b)),
        ("dissolve_layer", ("disuelve {a} por {g}", "une los polígonos de {a} que comparten {g}"), "junta {a} según su {g}", "que quede un polígono de {a} por cada {g}", lambda v: dict(layer=v.a, field=v.g)),
        ("intersect_layers", ("intersecta {a} con {b}", "haz la intersección de {a} y {b}"), "¿dónde se enciman {a} y {b}? dame esa capa", "quédate con la parte común de {a} y {b}, con datos de las dos", lambda v: dict(layer=v.a, overlay=v.b)),
        ("difference_layers", ("quítale a {a} lo que cae en {b}", "resta {b} de {a}"), "deja {a} sin la parte de {b}", "de {a}, bórrale el pedazo que cubre {b}", lambda v: dict(layer=v.a, overlay=v.b)),
        ("split_by_lines", ("divide {a} con {l}", "corta los polígonos de {a} por donde pasan {l}"), "parte {a} usando {l}", "que {l} partan en pedazos {a}", lambda v: dict(layer=v.a, lines=v.l)),
        ("merge_layers", ("junta {a} y {b} en una sola capa", "combina {a} con {b} en una capa"), "haz una sola capa de {a} y {b}", "quiero {a} y {b} fusionadas en una", lambda v: dict(layers=[v.a, v.b]))]),
    "cruces": (("a", "b", "p", "l"), [
        ("count_points_in_polygons", ("¿cuántos puntos de {p} hay en cada polígono de {a}?", "cuenta {p} por cada uno de {a}"), "número de {p} en cada {a}", "a cada {a} ponle cuántos {p} le tocan", lambda v: dict(points=v.p, polygons=v.a)),
        ("spatial_join", ("pásale a {p} los atributos de {a} donde cae cada uno", "une espacialmente {p} con {a}"), "que cada registro de {p} tenga los datos de {a} donde está", "agrégale a cada registro de {p} la información de {a} según dónde cae",
         lambda v: dict(layer=v.p, join=v.a)),
        ("extract_by_location", ("crea una capa con {p} dentro de {b}", "saca a otra capa {p} que caen en {b}"), "capa nueva con lo de {p} que está dentro de {b}", "quiero en una capa aparte sólo {p} del interior de {b}",
         lambda v: dict(layer=v.p, other=v.b, predicate="dentro")),
        ("stats_by_polygon", ("suma {f} de {p} dentro de cada {a}", "estadísticas de {f} de {p} por polígono de {a}"), "¿cuánto {f} de {p} hay en cada {a}?", "resume {f} de {p} para cada {a}", lambda v: dict(layer=v.p, polygons=v.a, fields=[v.f])),
        ("near_features", ("identifica {p} a menos de {m} m de {l} y dime su distancia", "¿qué {p} están cerca de {l}, a {m} m o menos, y a qué distancia?"), "capa de {p} con su distancia a {l}, hasta {m} m",
         "¿a cuánto quedan de {l} los {p} que están a menos de {m} m?", lambda v: dict(layer=v.p, near_layer=v.l, distance_m=v.m)),
        ("centroids", ("saca los centroides de {a}", "un punto al centro de cada {a}"), "convierte {a} en sus centroides", "necesito el centro de cada polígono de {a}", lambda v: dict(layer=v.a))]),
    "geometria": (("a", "q", "l"), [
        ("convert_geometry", ("convierte {l} en puntos cada {m} metros", "pon puntos a lo largo de {l} cada {m} m"), "de {l} saca un punto cada {m} m", "siembra puntos sobre {l} con separación de {m} m", lambda v: dict(layer=v.l, to="puntos", method="intervalo", distance=v.m)),
        ("convert_geometry", ("convierte {a} de polígonos a líneas", "pasa {a} a líneas"), "quiero los bordes de {a} como líneas", "de {a} dame nada más los contornos, en líneas", lambda v: dict(layer=v.a, to="lineas")),
        ("convert_geometry", ("haz la envolvente convexa de {q}", "dibuja el polígono que encierra a {q}"), "rodea {q} con un polígono convexo", "un polígono convexo alrededor de todos los {q}", lambda v: dict(layer=v.q, to="poligonos", method="envolvente")),
        ("voronoi_polygons", ("polígonos de Voronoi de {q}", "saca los polígonos de Thiessen con {q}"), "área de influencia de cada punto de {q} con Thiessen", "reparte el territorio entre {q} con Voronoi", lambda v: dict(layer=v.q)),
        ("polygon_areas", ("calcula el área en hectáreas de {a}", "agrega a {a} su superficie en ha"), "¿cuántas hectáreas tiene cada {a}?", "ponle a {a} un campo con las hectáreas", lambda v: dict(layer=v.a, units="ha")),
        ("fix_topology", ("corrige la topología de {a}", "repara las geometrías inválidas y traslapes de {a}"), "arregla los errores topológicos de {a}", "{a} tiene traslapes y moños, límpiala", lambda v: dict(layer=v.a)),
        ("triangulate", ("haz la triangulación de Delaunay de {q}", "red de triángulos con {q}"), "triangula {q}", "une {q} en triángulos de Delaunay", lambda v: dict(layer=v.q)),
        ("reproject_layer", ("reproyecta {a} a {crs}", "convierte {a} al sistema {crs}"), "quiero una copia de {a} en {crs}", "transforma las coordenadas de {a} a {crs}", lambda v: dict(layer=v.a, crs=v.crs)),
        ("set_layer_crs", ("{l} no tiene SRC: asígnale {crs}", "define el SRC de {l} como {crs}, sin transformar"), "a {l} declárale {crs}", "{l} está mal declarada, en realidad es {crs}", lambda v: dict(layer=v.l, crs=v.crs)),
        ("create_empty_layer", ("crea una capa vacía de {geo} llamada «{word}»", "necesito una capa nueva de {geo}, «{word}», para dibujar"), "hazme una capa en blanco de {geo} con nombre «{word}»",
         "voy a digitalizar: abre una capa de {geo} «{word}»", lambda v: dict(name=v.word, geometry=v.geo_key))]),
    "superficies": (("a", "q", "l", "d"), [
        ("interpolate", ("interpola {q} con IDW usando el campo {f}", "haz una superficie IDW de {f} con {q}"), "superficie de {f} por IDW desde {q}", "de los puntos {q} estima {f} en toda la zona con IDW", lambda v: dict(layer=v.q, field=v.f, method="idw")),
        ("interpolate", ("haz un TIN de {q} con {f}", "interpola {f} de {q} por triangulación"), "superficie TIN de {q}, campo {f}", "un ráster por TIN con {f} de {q}", lambda v: dict(layer=v.q, field=v.f, method="tin")),
        ("kernel_density", ("densidad de kernel de {q} con radio de {m} m", "ráster de densidad kernel de {q}, radio {m}"), "calcula el kernel de {q} a {m} m", "¿dónde se concentran {q}? usa kernel con {m} m de radio", lambda v: dict(layer=v.q, radius=v.m)),
        ("proximity_map", ("mapa de distancia a {l}", "haz un ráster de proximidad a {l}"), "¿qué tan lejos queda cada lugar de {l}? hazlo mapa", "distancia euclidiana a {l} en ráster", lambda v: dict(layer=v.l)),
        ("zonal_statistics", ("altitud media de {d} en cada {a}", "estadística zonal: promedio de {d} por {a}"), "ponle a cada {a} la media de {d}", "¿qué altura promedio de {d} tiene cada {a}?", lambda v: dict(raster=v.d, polygons=v.a, stats=["media"])),
        ("sample_raster_values", ("extrae el valor de {d} en {q}", "ponle a {q} la altitud de {d}"), "saca de {d} la elevación de cada {q}", "¿qué marca {d} en cada punto de {q}? agrégalo", lambda v: dict(raster=v.d, points=v.q)),
        ("reclassify_raster", ("reclasifica {d} con límites {n}, {n2} y {n3}", "divide {d} en clases con cortes en {n}, {n2} y {n3}"), "agrupa {d} en rangos: {n}, {n2}, {n3}", "parte los valores de {d} en {n}, {n2} y {n3}",
         lambda v: dict(layer=v.d, breaks=[v.n, v.n2, v.n3])),
        ("raster_to_polygons", ("convierte {d} reclasificado a polígonos", "poligoniza {d}"), "pasa {d} de ráster a polígonos", "vuelve vectorial {d}, un polígono por mancha", lambda v: dict(layer=v.d)),
        ("raster_calculator", ("con la calculadora ráster, dónde {d} es mayor que {n}", "ráster con las celdas de {d} arriba de {n}"), "calcula {d} > {n}", "un ráster de sí o no: {d} por encima de {n}",
         lambda v: dict(expression='"%s@1" > %d' % (v.name_d, v.n)))]),
    "relieve": (("d", "b"), [
        ("hillshade", ("haz el sombreado de {d}", "relieve sombreado con {d}"), "sombrea el terreno con {d}", "que se noten las montañas: sombreado de {d}", lambda v: dict(dem=v.d)),
        ("hillshade", ("sombreado de {d} con el sol a {az} grados de azimut y {alt} de altitud", "hillshade de {d}, azimut {az}, altitud {alt}"), "sombrea {d} con luz desde {az}° y altura del sol {alt}°",
         "quiero el sol en azimut {az} y a {alt} de altura al sombrear {d}", lambda v: dict(dem=v.d, azimuth=v.az, altitude=v.alt)),
        ("slope", ("calcula la pendiente de {d} en porcentaje", "mapa de pendientes en % con {d}"), "pendiente en por ciento desde {d}", "¿qué tan inclinado está el terreno de {d}, en porcentaje?", lambda v: dict(dem=v.d, unit="porcentaje")),
        ("aspect", ("orientación de laderas con {d}", "mapa de exposición de {d}"), "¿hacia dónde miran las laderas en {d}?", "calcula el aspecto del terreno en {d}", lambda v: dict(dem=v.d)),
        ("contours", ("curvas de nivel cada {iv} m con {d}", "saca curvas a cada {iv} metros de {d}"), "genera isolíneas de {d} cada {iv} m", "de {d} necesito curvas con equidistancia de {iv} m", lambda v: dict(dem=v.d, interval=v.iv)),
        ("reclassify_slope", ("clasifica las pendientes de {d} y dime el área de cada clase", "rangos de pendiente de {d} con su superficie"), "¿cuánta área hay por categoría de pendiente en {d}?",
         "separa {d} en terreno plano, suave y abrupto con sus superficies", lambda v: dict(dem=v.d)),
        ("terrain_ruggedness", ("índice de rugosidad de {d}", "calcula el TRI de {d}"), "¿qué tan rugoso es el terreno de {d}?", "saca la rugosidad de Riley con {d}", lambda v: dict(dem=v.d))]),
    "agua": (("c", "l", "d", "k"), [
        ("delineate_watersheds", ("delimita las cuencas de {d}", "saca las subcuencas y la red de drenaje de {d}"), "divide {d} en cuencas", "con {d} encuentra los parteaguas", lambda v: dict(dem=v.d)),
        ("delineate_watersheds", ("delimita la cuenca que sale en {k} con {d}", "la cuenca aguas arriba de {k} usando {d}"), "¿qué área drena hacia {k}? usa {d}", "traza con {d} la cuenca cuyo punto de salida es {k}", lambda v: dict(dem=v.d, outlet=v.k)),
        ("find_depressions", ("encuentra las depresiones de {d}", "¿dónde hay sumideros en {d}?"), "zonas cerradas donde se encharca el agua en {d}", "localiza hondonadas sin salida en {d}", lambda v: dict(dem=v.d)),
        ("flow_accumulation", ("acumulación de flujo de {d}", "calcula hacia dónde escurre el agua en {d}"), "dirección y acumulación de flujo con {d}", "¿por dónde se junta el escurrimiento en {d}?", lambda v: dict(dem=v.d)),
        ("main_channel", ("¿cuál es el cauce principal de {l} en {c}?", "identifica el cauce más largo de {l} dentro de {c}"), "cauce principal de {c} con {l}", "de {l}, dime cuál es el principal de {c}", lambda v: dict(layer=v.l, basin=v.c)),
        ("basin_morphometry", ("morfometría de {c}", "calcula Gravelius, área y perímetro de {c}"), "índices de forma de {c}", "¿qué tan redonda o alargada es {c}?", lambda v: dict(basin=v.c)),
        ("hypsometric_curve", ("curva hipsométrica de {c} con {d}", "haz la hipsometría de {c} usando {d}"), "¿cómo se reparte el área por altura en {c}? curva hipsométrica con {d}", "hipsométrica para {c} a partir de {d}", lambda v: dict(basin=v.c, dem=v.d)),
        ("drainage_density", ("densidad de drenaje de {c} con {l}", "¿cuál es la densidad de drenaje en {c}? los cauces son {l}"), "km de {l} por km² en {c}", "calcula la densidad de drenaje: {l} dentro de {c}", lambda v: dict(rivers=v.l, basin=v.c))]),
    "imagen": (("r", "z", "s", "b"), [
        ("ndvi", ("calcula el NDVI de {r} con infrarrojo en la banda {b1} y rojo en la {b2}", "NDVI de {r}: NIR {b1}, rojo {b2}"), "saca NDVI de {r}, NIR = {b1} y rojo = {b2}", "vigor de la vegetación en {r}; el infrarrojo es la {b1} y el rojo la {b2}",
         lambda v: dict(nir=v.r, nir_band=v.b1, red_band=v.b2)),
        ("band_composite", ("pon {r} en color natural", "composición de color verdadero con {r}"), "muestra {r} en colores naturales", "que {r} se vea como la vería el ojo", lambda v: dict(layer=v.r, bands="natural")),
        ("band_composite", ("composición RGB {b1},{b2},2 con {r}", "muestra {r} con las bandas {b1},{b2},2"), "pon las bandas {b1},{b2},2 en {r}", "en {r} usa {b1} en rojo, {b2} en verde y 2 en azul", lambda v: dict(layer=v.r, bands="%d,%d,2" % (v.b1, v.b2))),
        ("spectral_index", ("calcula el {index} de {r}", "índice {index} con {r}"), "saca {index} a partir de {r}", "necesito el índice {index} de la imagen {r}", lambda v: dict(layer=v.r, index=v.index.lower())),
        ("unsupervised_classification", ("clasificación no supervisada de {r} en {k5} clases", "agrupa los píxeles de {r} en {k5} clases sin muestras"), "k-means de {r} con {k5} grupos", "separa {r} en {k5} tipos de cobertura sin darte ejemplos",
         lambda v: dict(layer=v.r, classes=v.k5)),
        ("classify_image", ("clasifica {r} con las muestras de {s}", "clasificación supervisada de {r} usando {s}"), "usa {s} para clasificar {r}", "ya tengo {s}: con ellas saca las coberturas de {r}", lambda v: dict(image=v.r, samples=v.s, class_field="clase")),
        ("water_mask", ("extrae el agua de {r}", "¿cuánta superficie de agua hay en {r}?"), "máscara de agua con {r}", "separa lagos y ríos en {r} y mídelos", lambda v: dict(image=v.r)),
        ("vegetation_change", ("compara la vegetación de {r} y {z}", "¿dónde se perdió vegetación entre {r} y {z}?"), "ganancia y pérdida de vegetación de {r} a {z}", "¿qué se deforestó entre {r} y {z}?", lambda v: dict(before=v.r, after=v.z)),
        ("vegetation_cover", ("cobertura vegetal de {r} en {b}", "¿qué porcentaje de {b} tiene vegetación según {r}?"), "vegetación densa y escasa dentro de {b} con {r}", "con {r}, ¿qué tan verde está {b}?", lambda v: dict(layer=v.r, area=v.b)),
        ("load_landsat", ("carga la escena de la carpeta {out}", "abre las bandas Landsat que están en {out}"), "junta las bandas de {out} en una imagen", "en {out} hay una escena con sus bandas sueltas, ábrela", lambda v: dict(folder=v.out))]),
    "comparar": (("u", "w", "d", "o", "e"), [
        ("landuse_change", ("compara {u} con {w}", "¿qué cambió de {u} a {w}?"), "matriz de cambios entre {u} y {w}", "¿qué usos se convirtieron en otros entre {u} y {w}?", lambda v: dict(before=v.u, after=v.w)),
        ("landslide_susceptibility", ("susceptibilidad a deslizamientos con {d} y {o}", "¿dónde se puede deslizar la ladera? usa {d} y {o}"), "mapa de remoción en masa con {d} y {o}", "zonas de derrumbe probables según {d} y {o}", lambda v: dict(dem=v.d, geology=v.o)),
        ("weighted_overlay", ("superposición ponderada de {d} y {e} con pesos {w1} y {w2}", "combina {d} y {e}: {w1} % y {w2} %"), "análisis multicriterio de {d} ({w1}) y {e} ({w2})", "junta {d} y {e} dándoles {w1} y {w2} por ciento",
         lambda v: dict(layers=[v.d, v.e], weights=[v.w1, v.w2])),
        ("detect_change", ("compara los rásters {e} y {d} y mide qué cambió", "detecta cambios entre las clases de {e} y {d}"), "¿qué cambió del ráster {e} al {d}?", "de {e} a {d}, mide lo que apareció y lo que se fue", lambda v: dict(before=v.e, after=v.d))]),
    "tematico": (("a", "p"), [
        ("set_diagrams", ("pon gráficas de pastel sobre {a} con {f} y {h}", "diagramas de pastel en cada {a}: {f} y {h}"), "sobre cada {a} un pastel de {f} contra {h}", "que cada {a} lleve su pastelito con {f} y {h}", lambda v: dict(layer=v.a, fields=[v.f, v.h], kind="pastel")),
        ("bivariate_map", ("mapa bivariado de {a} con {f} y {h}", "cruza {f} y {h} en un mapa de {a}"), "coropleta bivariada de {a}: {f} contra {h}", "en {a}, muestra a la vez {f} y {h} con colores combinados", lambda v: dict(layer=v.a, field1=v.f, field2=v.h)),
        ("multivariate_map", ("índice combinado de {f} y {h} en {a}", "mapa multivariado de {a} con {f} y {h}"), "junta {f} y {h} en un solo índice para {a}", "un puntaje por {a} que mezcle {f} y {h}", lambda v: dict(layer=v.a, fields=[v.f, v.h])),
        ("density_map", ("mapa de densidad de {f} en {a}", "calcula {f} por km² en {a}"), "densidad de {f} de {a}", "¿cuánto {f} hay por kilómetro cuadrado en {a}?", lambda v: dict(layer=v.a, field=v.f)),
        ("make_chart", ("gráfica de barras de {f} por {g} en {a}", "haz barras con {f} de {a} según {g}"), "barras: {g} contra {f}, de {a}", "grafícame {f} para cada {g} de {a}, en barras", lambda v: dict(layer=v.a, kind="barras", category_field=v.g, value_field=v.f)),
        ("make_chart", ("histograma de {f} en {p}", "¿cómo se distribuye {f} en {p}? haz un histograma"), "distribución de {f} de {p} en histograma", "histograma con los valores de {f} de {p}", lambda v: dict(layer=v.p, kind="histograma", value_field=v.f))]),
    "hoja": (("a", "t"), [
        ("create_layout", ("crea un layout llamado «{word}» tamaño {paper}", "layout nuevo «{word}» en {paper}"), "abre una composición «{word}» en {paper}", "prepárame una hoja {paper} con el nombre «{word}»", lambda v: dict(name=v.word, size=v.paper)),
        ("set_layout_page_size", ("cambia el layout a tamaño {paper}", "pon la hoja en {paper}"), "que la composición sea {paper}", "la hoja la quiero {paper}", lambda v: dict(size=v.paper)),
        ("set_layout_map", ("pon el mapa del layout a escala 1:{scale}", "en el layout, el mapa a 1:{scale}"), "escala 1:{scale} para el mapa de la hoja", "el mapa de la composición va a 1:{scale}", lambda v: dict(scale=v.scale)),
        ("set_layout_map", ("ajusta el mapa del layout a {a}", "encuadra el mapa de la hoja a la capa {a}"), "que en el layout quepa {a} completa", "centra el mapa de la composición en {a}", lambda v: dict(extent_layer=v.a)),
        ("move_layout_item", ("pon la {item} {corner}", "mueve la {item} del layout {corner}"), "la {item} va {corner}", "en la hoja, la {item} quedaría mejor {corner}", lambda v: dict(item=v.item, position=v.corner_key)),
        ("move_layout_item", ("haz la {item} {pct2} % de su tamaño", "agranda la {item} del layout al {pct2} por ciento"), "la {item} al {pct2} %", "sube la {item} al {pct2} % de como está", lambda v: dict(item=v.item, scale_percent=v.pct2)),
        ("remove_layout_item", ("quita la {item} del layout", "borra la {item} de la hoja"), "la composición la quiero sin {item}", "no quiero {item} en la hoja", lambda v: dict(item=v.item)),
        ("remove_map_grid", ("quita la cuadrícula del layout", "el mapa de la hoja sin cuadrícula"), "borra la gradícula del mapa del layout", "ya no quiero las líneas de coordenadas en la hoja", lambda v: {}),
        ("set_layout_label_text", ("cambia el título del layout por «{word}»", "que el título de la hoja diga «{word}»"), "pon «{word}» como título en la composición", "el encabezado de la hoja debe decir «{word}»", lambda v: dict(text=v.word)),
        ("add_layout_table", ("pon la tabla {t} en el layout", "agrega al layout la tabla de {t}"), "mete {t} como tabla en la hoja", "en la composición también quiero los datos de {t}", lambda v: dict(layer=v.t)),
        ("add_layout_guides", ("pon guías a {mm} mm de los bordes", "guías en el layout a {mm} mm"), "líneas guía a {mm} mm del margen", "ayúdame a alinear con guías a {mm} mm de la orilla", lambda v: dict(offsets_mm=[v.mm])),
        ("review_map", ("revisa mi mapa antes de imprimirlo", "¿qué le falta a mi mapa?"), "califica el mapa del layout", "dime si la hoja está lista para entregar", lambda v: {}),
        ("fix_map", ("corrige lo que le falta al mapa", "arregla el mapa del layout con lo que encontraste"), "completa lo que le falte a la hoja", "déjame el mapa sin errores", lambda v: {})]),
    "ayuda": (("a",), [
        ("remember_note", ("recuerda que siempre trabajo en {crs}", "toma nota: mi SRC de trabajo es {crs}"), "no olvides que uso {crs}", "para la próxima, ten presente que lo mío es {crs}", lambda v: dict(text="Trabaja en %s" % v.crs)),
        ("list_notes", ("¿qué recuerdas de mí?", "enséñame tus notas"), "¿qué tienes apuntado?", "¿qué cosas te he pedido recordar?", lambda v: {}),
        ("forget_note", ("olvida la nota de {crs}", "borra lo que apuntaste sobre {crs}"), "ya no tomes en cuenta la nota de {crs}", "elimina el apunte de {crs}", lambda v: dict(text=v.crs)),
        ("set_class_mode", ("activa el modo clase", "explícame cada paso mientras trabajas"), "ponte en modo clase", "quiero ir aprendiendo: ve explicando lo que haces", lambda v: dict(enabled=True)),
        ("set_class_mode", ("quita el modo clase", "ya no me expliques cada paso"), "apaga el modo clase", "trabaja sin explicaciones, por favor", lambda v: dict(enabled=False)),
        ("explain_last_steps", ("¿cómo hiciste eso?", "explícame lo que acabas de hacer"), "¿cómo lo haría yo a mano?", "enséñame los pasos de lo anterior", lambda v: {}),
        ("search_help", ("¿cómo se {how} en QGIS?", "ayuda: {how}"), "busca en la ayuda cómo {how}", "no sé cómo {how}, ¿dónde viene?", lambda v: dict(query=v.how)),
        ("list_downloads", ("¿qué tengo descargado de {src}?", "enlista mis descargas de {src}"), "¿ya bajé algo de {src}?", "¿qué hay de {src} en mi carpeta de descargas?", lambda v: dict(source=v.src_key)),
        ("data_for_area", ("¿qué cartas de INEGI tocan {a}?", "dime qué cartas topográficas de INEGI cubren {a}"), "cartas de INEGI que caen en {a}, sin bajarlas", "para {a}, ¿cuáles cartas de INEGI necesitaría?", lambda v: dict(source="inegi", area=v.a)),
        ("list_recipes", ("¿qué recetas tienes?", "enlista las recetas"), "muéstrame las recetas disponibles", "¿qué recetas sabes hacer?", lambda v: {}),
        ("reverse_geocode", ("¿qué dirección hay en {lat}, {lon}?", "dime qué lugar es {lat}, {lon}"), "dirección de {lat}, {lon}", "¿a qué sitio corresponden {lat}, {lon}?", lambda v: dict(lat=v.lat, lon=v.lon)),
        ("find_nearby", ("busca {svc} cerca de {town}", "¿qué {svc} hay alrededor de {town}?"), "{svc} en los alrededores de {town}", "ubícame {svc} próximos a {town}", lambda v: dict(category=v.svc, near=v.town)),
        ("geocode", ("localiza {town} en el mapa", "busca {town} en el mapa"), "encuentra {town} y ponlo en el mapa", "¿dónde queda {town}? márcalo", lambda v: dict(query=v.town)),
        ("geoai_status", ("¿qué tengo instalado de inteligencia artificial para imágenes?", "revisa si mi equipo puede usar GeoAI"), "¿está listo GeoAI en mi QGIS?", "¿con qué cuento para usar modelos de IA?", lambda v: {})]),
    "detalles": (("a", "p", "d"), [
        ("style_3d", ("en la escena 3D pon {p} como {form} de {m} m", "que {p} sean {form} de {m} metros en 3D"), "{p} en 3D con forma de {form}, {m} m", "en 3D, cada {p} como {form} de {m} m", lambda v: dict(layer=v.p, form=v.form_key, size=v.m)),
        ("export_3d", ("maqueta de {town} para impresora 3D, de {cm} cm", "archivo STL de {town} que mida {cm} cm"), "imprime en 3D {town} a {cm} cm", "quiero {town} en plástico, {cm} cm de lado", lambda v: dict(area=v.town, format="stl", size_mm=v.cm * 10)),
        ("apply_symbol_recipe", ("haz que {p} brillen como luciérnagas de color {color}", "luciérnagas en {color} para {p}"), "{p} como luciérnagas, en {color}", "que {p} parezcan luciérnagas pero en {color}",
         lambda v: dict(layer=v.p, recipe="luciernaga", color=v.color)),
        ("terrain_style", ("curvas de Tanaka con {d} cada {iv} m", "curvas iluminadas de {d} a cada {iv} metros"), "Tanaka desde {d}, intervalo {iv} m", "con {d} haz curvas con luz y sombra cada {iv} m", lambda v: dict(dem=v.d, style="tanaka", interval=v.iv)),
        ("set_style", ("clasifica {a} por {f} en {k5} clases con colores", "pinta {a} graduado según {f}, {k5} clases"), "{a} en {k5} rangos de {f}", "colorea {a} de menos a más {f} en {k5} intervalos", lambda v: dict(layer=v.a, kind="graduated", field=v.f, classes=v.k5)),
        ("set_style", ("un color por cada {g} en {a}", "pinta {a} por categorías de {g}"), "simbología categorizada de {a} con {g}", "distingue con colores los {g} de {a}", lambda v: dict(layer=v.a, kind="categorized", field=v.g)),
        ("apply_pastel_colors", ("pinta {a} con colores pastel según {f}", "colores pastel en {a} por {f}"), "{a} en tonos pastel de acuerdo con {f}", "dale a {a} pasteles suaves por {f}", lambda v: dict(layers=[v.a], field=v.f))]),
    "otros": (("i", "r", "d", "c", "u"), [
        ("quake_summary", ("resume {i}", "hazme un resumen de los sismos de {i}"), "¿qué dicen los datos de {i}?", "¿cuál fue el mayor de {i} y cuántos hubo? dame el resumen", lambda v: dict(layer=v.i)),
        ("make_quake_map", ("mapa de {i} por {quake}", "haz el mapa de {quake} con {i}"), "con {i}, un mapa de {quake}", "quiero ver {i} según {quake}", lambda v: dict(layer=v.i, kind=v.quake_key)),
        ("landuse_stats", ("¿cuánto de cada uso de suelo hay en {c}? usa {u}", "superficie y porcentaje de {u} dentro de {c}"), "estadísticas de {u} en {c}", "¿de qué está cubierta {c}? los datos vienen en {u}", lambda v: dict(landuse=v.u, basin=v.c)),
        ("vectorize_image", ("vectoriza {r} como mapa escaneado", "convierte {r}, que es un mapa escaneado, en vectores"), "saca vectores de {r}", "{r} es un plano escaneado, pásalo a capas", lambda v: dict(image=v.r)),
        ("make_climate_maps", ("haz los mapas de clima de {c}", "mapas de temperatura, lluvia y clima para {c}"), "clima de {c} en mapas", "quiero las isotermas e isoyetas de {c}", lambda v: dict(area=v.c)),
        ("thematic_maps", ("haz un mapa temático por cada capa: {u} y {c}", "un mapa de {u} y otro de {c}, cada uno en su hoja"), "mapas separados de {u} y {c}", "prepárame dos hojas, una con {u} y otra con {c}", lambda v: dict(layers=[v.u, v.c])),
        ("open_algorithm", ("abre la ventana de {alg} para llenarla yo", "ábreme la herramienta {alg}, yo la ejecuto"), "muéstrame el diálogo de {alg}", "quiero poner yo los parámetros de {alg}", lambda v: dict(algorithm=v.alg)),
        ("save_as_model", ("guarda estos pasos como modelo «{word}»", "haz un modelo de Processing con lo que hicimos: «{word}»"), "deja lo anterior como modelo «{word}»", "que esto quede en Modelos con el nombre «{word}»", lambda v: dict(name=v.word)),
        ("suggest_next_tools", ("¿qué sigue?", "¿qué más puedo hacer con esta capa?"), "¿qué me recomiendas hacer ahora?", "ya salió la capa, ¿y luego?", lambda v: {}),
        ("install_ai_package", ("instala {pkg}", "me falta {pkg}, instálalo"), "agrega la biblioteca {pkg}", "necesito que pongas {pkg} en QGIS", lambda v: dict(package=v.pkg)),
        ("write_practice_sheet", ("escribe una práctica de {prac} para mis alumnos", "hoja de práctica sobre {prac}"), "prepara un ejercicio de {prac} para la clase", "necesito una práctica impresa de {prac}", lambda v: dict(topic=v.prac)),
        ("describe_plugin", ("¿para qué sirve el complemento {plug}?", "explícame qué hace el complemento {plug}"), "cuéntame del complemento {plug}", "tengo {plug} instalado y no sé qué hace", lambda v: dict(plugin=v.plug))]),
}
TOPICS = tuple(TASKS)
# Estas herramientas primero se piden describir si el prompt no trae sus parámetros (son muchas para detallarlas siempre).
DESCRIBE = True
AFTER = ("undo_last_change", "explain_last_steps", "save_as_model", "suggest_next_tools")          # sólo tienen sentido después de haber hecho algo

VALUES = dict(
    word=(("Entrega final", "Zona norte", "Avance 2026", "Propuesta"), ("Borrador B",), ("Visita de mayo",)),
    out=(("D:/Trabajo/salida", "C:/SIG/proyecto_norte", "D:/Datos/entrega"), ("E:/Archivo/lote",), ("D:/Mapas/revision",)),
    crs=(("EPSG:6372", "EPSG:32614", "EPSG:4326", "EPSG:32613"), ("EPSG:32615",), ("EPSG:6369",)),
    base=(("openstreetmap", "esri satelite", "carto claro"), ("esri topografico",), ("carto oscuro",)),
    cont=(("Europa", "África", "Asia"), ("Oceanía",), ("América del Sur",)),
    new=(("indice", "razon", "clave_nueva"), ("cociente",), ("proporcion",)), xx=(("lon", "X", "coord_x"), ("este",), ("LONGITUD",)),
    yy=(("lat", "Y", "coord_y"), ("norte",), ("LATITUD",)), color=(("amarillo", "rojo", "verde"), ("naranja",), ("morado",)),
    index=(("NDWI", "SAVI", "NDBI"), ("EVI",), ("MNDWI",)), paper=(("a3", "carta", "oficio"), ("a4",), ("doble carta",)),
    item=(("leyenda", "escala"), ("escala",), ("leyenda",)), how=(("hacer un buffer", "georreferenciar una imagen", "poner etiquetas"), ("crear un atlas",), ("unir tablas",)),
    svc=(("hospitales", "escuelas", "farmacias"), ("gasolineras",), ("bancos",)),
    alg=(("native:buffer", "native:dissolve", "native:clip"), ("native:centroids",), ("native:intersection",)),
    pkg=(("onnxruntime", "scikit-learn"), ("scipy",), ("pymupdf",)), prac=(("pendientes", "relieve", "clima"), ("geologia",), ("cuenca",)),
    plug=(("QuickOSM", "Profile Tool"), ("QuickMapServices",), ("Qgis2threejs",)),
    town=(("el Zócalo de Puebla", "Valle de Bravo", "San Cristóbal de las Casas"), ("Tepoztlán",), ("Bernal, Querétaro",)))
PAIRS = dict(
    ext=(("shapefile", "shp"), ("GeoJSON", "geojson"), ("KML", "kml"), ("Excel", "xlsx"), ("CSV", "csv"), ("GeoPackage", "gpkg")),
    geo=(("puntos", "puntos"), ("líneas", "lineas"), ("polígonos", "poligonos")),
    corner=(("abajo a la derecha", "abajo-derecha"), ("arriba a la izquierda", "arriba-izquierda"), ("abajo a la izquierda", "abajo-izquierda")),
    quake=(("magnitud", "magnitud"), ("profundidad", "profundidad"), ("densidad", "densidad"), ("estado", "estado")),
    src=(("INEGI", "inegi"), ("el SGM", "sgm"), ("el SMN", "smn"), ("CONABIO", "conabio")),
    form=(("esferas", "esfera"), ("conos", "cono"), ("cilindros", "cilindro"), ("cubos", "cubo")))
SECOND = dict(ext="fmt", geo="geo_key", corner="corner_key", src="src_key", quake="quake_key", form="form_key")


def _values(split, rng):
    v = {k: rng.choice(options[split]) for k, options in VALUES.items()}
    v.update({k: rng.choice(names) for k, names in NUMBERS.items()})
    for k, options in PAIRS.items():
        v[k], v[SECOND[k]] = rng.choice(options)
    n, w1 = rng.choice((100, 250, 500, 800, 1200)), rng.choice((60, 70, 40, 55))
    v.update(n=n, n2=n * 2, n3=n * 4, m=rng.choice((50, 100, 300, 500, 750, 1000)), k5=rng.choice((3, 4, 5, 6, 8)), pct=rng.choice((30, 40, 50, 60, 75)),
             pct2=rng.choice((120, 130, 150)), scale=rng.choice((5000, 10000, 25000, 50000, 100000, 250000)), iv=rng.choice((5, 10, 20, 25, 50, 100)), mm=rng.choice((5, 8, 10, 15)),
             az=rng.choice((90, 135, 270, 315)), alt=rng.choice((30, 45, 60)), b1=rng.choice((4, 5)), b2=3, w1=w1, w2=100 - w1, cm=rng.choice((10, 12, 15, 20)),
             lat=round(rng.uniform(15, 31), 4), lon=round(rng.uniform(-115, -88), 4))
    return v


def _done(ctx, name, lid):
    """Una petición anterior ya hecha."""
    return (ctx, "pinta %s de azul" % name, [step("set_layer_color", layer=lid, color="azul")], {"message": "Pinté '%s' de azul." % name, "reply": "La pinto."})


def _project(rng, keys, names, ids, v, topic):
    lines = [(names[k], ids[k], LAYERS[k][0], LAYERS[k][2].format(**v)) for k in keys]
    layouts = "\n- layout 'Composición 1': 1 página(s), 279.4 x 215.9 mm, 0 guías" if topic == "hoja" else "ninguno"
    return project(rng, lines, layouts=layouts)


def examples(split, i, rng):
    out = []
    for topic, (keys, tasks) in TASKS.items():
        each = max(1, round(len(tasks) / 7))                 # en 32 vueltas, unos cinco ejemplos por tarea
        for j in range(each):
            tool, train, val, test, args = tasks[(i * each + j) % len(tasks)]
            v = _values(split, rng)
            names = {k: "%s %d" % (rng.choice(LAYERS[k][1][split]), i * each + j + 1) for k in keys}
            say = (rng.choice(train), val, test)[split].format(**{**v, **names})
            lids = {k: layer_id(rng, names[k]) for k in keys}
            ids = SimpleNamespace(**{**v, **lids, **{"name_" + k: n for k, n in names.items()}})
            ctx = _project(rng, keys, names, lids, v, topic)
            out.append(case(topic, ctx, cap(rng, say), rng.choice(OK), step(tool, **args(ids)), history=_done(ctx, names[keys[0]], lids[keys[0]]) if tool in AFTER else ()))
    return out


def reserved():
    """Escritas a mano: ni las frases ni los nombres salen de las listas de arriba."""
    import random
    rng = random.Random(41)

    def ctx(*layers, **kw):
        return project(rng, layers, "EPSG:32614", **kw)
    farms = ("Huertos", "hue", "Polygon", "dueno:String, cultivo:String, riego:Real, HA:Real")
    trees = ("Árboles", "arb", "Point", "especie:String, dap:Real")
    fence, relief = ("Cercas", "cer", "LineString", "material:String"), ("Topografía", "top", "raster", "1 banda")
    scene, plot = ("Dron marzo", "dro", "raster", "5 bandas"), ("Terreno del cliente", "ter", "Polygon", "id:Integer64")
    sheet = "\n- layout 'Plano': 1 página(s), 420 x 297 mm, 0 guías"
    return [
        case("vista", ctx(farms, trees), "Me estorban los Árboles, quítalos de la vista un rato.", OK[0], step("set_layer_visibility", layer="arb", visible=False)),
        case("panel", ctx(farms, scene), "El Dron marzo me tapa todo; mételo hasta el fondo.", OK[0], step("move_layer", layer="dro", position="abajo")),
        case("proyecto", ctx(farms), "¡Uy! Eso no era, échalo para atrás.", OK[0], step("undo_last_change"), history=_done(ctx(farms), "Huertos", "hue")),
        case("abrir", ctx(farms), "Trae el archivo D:/Rancho/linderos.gpkg.", OK[0], step("add_layer_from_file", path="D:/Rancho/linderos.gpkg")),
        case("guardar", ctx(farms, trees), "A mi cliente le tengo que mandar Huertos para Google Earth (KML).", OK[0], step("export_layer", layer="hue", format="kml")),
        case("contar", ctx(farms, trees), "¿Cuánta HA suma cada cultivo en Huertos?", OK[1], step("summarize_by_field", layer="hue", group_field="cultivo", value_field="HA", stat="suma")),
        case("seleccion", ctx(trees, fence), "Señálame los Árboles que estén a 20 m o menos de las Cercas.", OK[1], step("select_by_location", layer="arb", other_layer="cer", distance=20, unit="m")),
        case("campos", ctx(farms), "En Huertos quiero ver riego entre HA en un campo lamina, pero no me cambies el archivo.", OK[1],
             step("add_calculated_field", layer="hue", name="lamina", expression='"riego" / "HA"')),
        case("tabla", ctx(farms), "Hay Huertos sin capturar completos; dime dónde faltan datos.", OK[1], step("find_empty_values", layer="hue")),
        case("cortes", ctx(farms, plot), "A Huertos réstale el Terreno del cliente.", OK[1], step("difference_layers", layer="hue", overlay="ter")),
        case("cruces", ctx(farms, trees), "Anótale a cada uno de los Huertos cuántos Árboles tiene.", OK[1], step("count_points_in_polygons", points="arb", polygons="hue")),
        case("geometria", ctx(fence, farms), "Necesito un punto cada 25 m sobre las Cercas.", OK[1], step("convert_geometry", layer="cer", to="puntos", method="intervalo", distance=25)),
        case("superficies", ctx(farms, relief), "¿A qué altura promedio está cada uno de los Huertos según Topografía?", OK[1], step("zonal_statistics", raster="top", polygons="hue", stats=["media"])),
        case("relieve", ctx(relief), "Dibuja las curvas de nivel de Topografía con separación de 2 m.", OK[1], step("contours", dem="top", interval=2)),
        case("agua", ctx(relief, plot), "¿En qué partes de Topografía se estancaría la lluvia por no tener salida?", OK[1], step("find_depressions", dem="top")),
        case("imagen", ctx(scene, plot), "Agrupa Dron marzo en 7 clases, no tengo muestras de campo.", OK[1], step("unsupervised_classification", layer="dro", classes=7)),
        case("comparar", ctx(("Cultivos 1998", "c98", "Polygon", "tipo:String"), ("Cultivos 2024", "c24", "Polygon", "tipo:String")), "¿En qué se convirtieron los Cultivos 1998 para Cultivos 2024?", OK[1],
             step("landuse_change", before="c98", after="c24")),
        case("tematico", ctx(farms), "Quiero ver riego y HA de Huertos juntos en un mapa de dos variables.", OK[1], step("bivariate_map", layer="hue", field1="riego", field2="HA")),
        case("hoja", ctx(farms, layouts=sheet), "En el plano, la leyenda ponla arriba a la derecha.", OK[0], step("move_layout_item", item="leyenda", position="arriba-derecha")),
        case("ayuda", ctx(farms), "¿Me enseñas a hacer a mano lo que acabas de hacer?", OK[0], step("explain_last_steps"), history=_done(ctx(farms), "Huertos", "hue")),
        case("otros", ctx(("Temblores del Golfo", "tem", "Point", "fecha:String, magnitud:Real, profundidad:Real"), farms), "Platícame a grandes rasgos qué hay en Temblores del Golfo.", OK[1],
             step("quake_summary", layer="tem")),
        case("detalles", ctx(trees, relief), "En la escena 3D los Árboles que sean conos de 6 m.", OK[0], step("style_3d", layer="arb", form="cono", size=6))]
