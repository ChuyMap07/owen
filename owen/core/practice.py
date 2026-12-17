"""Prácticas para alumnos (A4): hoja de instrucciones lista para imprimir y los datos ya preparados (puro, sin QGIS).

«Arma una práctica de pendientes con la carta F14B24»: Owen baja y carga los datos (los pasos de datos de la receta
del tema, NO el análisis: eso lo hacen los alumnos) y escribe la hoja de la práctica con objetivo, datos y su fuente,
actividades con los menús de QGIS, preguntas, entregable (un mapa con norma) y rúbrica. La hoja sale en HTML (se abre
en cualquier navegador) y la herramienta la convierte también a PDF con Qt.

Cada tema dice qué palabras lo piden, qué clave necesita (carta de INEGI, carta del SGM o estación del SMN) y qué
pasos de datos lleva el plan.
"""

import datetime
import html
import re

from .text import normalize

# Cada actividad: (título, [pasos]). {clave} se cambia por la(s) clave(s) de la práctica.
TOPICS = {
    "pendientes": {
        "title": "Práctica: Pendientes de la carta {clave}",
        "words": ["pendiente", "pendientes", "declividad", "inclinacion", "slope", "slopes", "declividade", "pentes"],
        "name": "Mapa de pendientes",
        "needs": "inegi",
        "load": "curvas de nivel",
        "objective": "Obtener un modelo digital de elevación a partir de las curvas de nivel de la carta topográfica "
                     "{clave}, calcular la pendiente del terreno, clasificarla en rangos y elaborar un mapa con norma "
                     "cartográfica que muestre dónde el terreno es plano, ondulado o escarpado.",
        "concepts": ["Curva de nivel y equidistancia", "Modelo digital de elevación (MDE) e interpolación TIN",
                     "Pendiente en grados y en porcentaje", "Clasificación de pendientes"],
        "activities": [
            ("Revisar los datos", [
                "En el panel de capas abre las propiedades de «Curvas de nivel {clave}» › Información: anota su SRC y "
                "cuántas curvas tiene.",
                "Abre la tabla de atributos y localiza el campo de la altura. ¿Cuál es la equidistancia entre curvas?",
                "Proyecto › Propiedades › SRC: usa una proyección en metros (EPSG:6372, México ITRF2008 / LCC, o la "
                "zona UTM de la carta)."]),
            ("Interpolar el MDE", [
                "Caja de herramientas de Processing (Ctrl+Alt+T) › Interpolación › Interpolación TIN.",
                "Capa de entrada: «Curvas de nivel {clave}»; atributo de interpolación: la altura; tipo: líneas de "
                "estructura.",
                "Extensión: la de la capa; tamaño de píxel: 15 m. Guarda el resultado como MDE_{clave}.tif."]),
            ("Calcular la pendiente", [
                "Ráster › Análisis › Pendiente (o Processing › Análisis del terreno ráster › Pendiente).",
                "Capa de entrada: MDE_{clave}; guarda Pendiente_{clave}.tif en grados.",
                "Simbología › Pseudocolor monobanda con una rampa de verde a rojo."]),
            ("Clasificar las pendientes", [
                "Processing › Análisis ráster › Reclasificar por tabla, con estos rangos (en grados): 0–2 plano, "
                "2–6 suave, 6–15 moderado, 15–30 fuerte y más de 30 escarpado.",
                "Simbología › Paletizado/valores únicos con un color por clase y el nombre de cada rango.",
                "Processing › Análisis ráster › Informe de capa ráster de valores únicos: anota el área de cada clase."]),
            ("Mapa con norma", [
                "Pídele a Owen «haz un mapa con norma titulado Pendientes de la carta {clave}» o arma el layout a mano: "
                "título, mapa de ubicación, cuadrícula UTM, simbología, escala gráfica y numérica, norte y créditos.",
                "Exporta el mapa en PDF: Composición › Exportar como PDF."]),
        ],
        "questions": [
            "¿Qué porcentaje del área de la carta tiene pendientes mayores de 15°? ¿Dónde se concentran?",
            "¿Qué relación ves entre la separación de las curvas de nivel y la pendiente calculada?",
            "¿Qué zonas serían aptas para agricultura mecanizada y cuáles para conservación? Justifica con el mapa.",
            "¿Cómo cambiaría el resultado con un tamaño de píxel de 50 m? ¿Por qué?"],
    },
    "relieve": {
        "title": "Práctica: Relieve de la carta {clave}",
        "words": ["relieve", "sombreado", "sombras", "hillshade", "hipsometric", "hipsometrico", "hipsometria",
                  "altimetria", "shaded relief", "relevo", "ombrage"],
        "name": "Relieve sombreado e hipsometría",
        "needs": "inegi",
        "load": "curvas de nivel",
        "objective": "Representar el relieve de la carta topográfica {clave} con un MDE interpolado de sus curvas de "
                     "nivel, un sombreado y una rampa hipsométrica, y explicar las formas del terreno.",
        "concepts": ["Curvas de nivel", "MDE e interpolación", "Sombreado (azimut y altitud del sol)",
                     "Tintas hipsométricas"],
        "activities": [
            ("Revisar los datos", [
                "Propiedades de «Curvas de nivel {clave}» › Información: SRC y número de curvas; tabla de atributos: "
                "campo de altura y equidistancia.",
                "Proyecto › Propiedades › SRC: usa una proyección en metros (EPSG:6372 o la zona UTM)."]),
            ("Interpolar el MDE", [
                "Processing › Interpolación › Interpolación TIN con «Curvas de nivel {clave}» como líneas de "
                "estructura; píxel de 15 m; guarda MDE_{clave}.tif."]),
            ("Sombreado", [
                "Ráster › Análisis › Mapa de sombras (Hillshade) con MDE_{clave}: azimut 315°, altitud 45°.",
                "Prueba la opción multidireccional y compara."]),
            ("Hipsometría", [
                "Duplica MDE_{clave} › Simbología › Pseudocolor monobanda con una rampa de verdes a cafés.",
                "Ponla encima del sombreado con modo de mezcla «Multiplicar» o 50 % de opacidad."]),
            ("Mapa con norma", [
                "Pídele a Owen «haz un mapa con norma titulado Relieve de la carta {clave}» o arma el layout a mano.",
                "Exporta el mapa en PDF."]),
        ],
        "questions": [
            "¿Cuál es la altitud mínima y máxima de la carta? ¿Dónde están?",
            "Identifica en el mapa una sierra, un valle y una llanura y describe cómo se ven en el sombreado.",
            "¿Por qué se usa por convención la luz desde el noroeste (315°)? ¿Qué pasa con 135°?"],
    },
    "cuenca": {
        "title": "Práctica: Cuenca en la carta {clave}",
        "words": ["cuenca", "cuencas", "hidrologia", "hidrologica", "hidrografia", "morfometria", "watershed",
                  "basin", "bacia", "bassin"],
        "name": "Delimitación y morfometría de una cuenca",
        "needs": "inegi",
        "load": "curvas de nivel, ríos y cuerpos de agua",
        "objective": "Delimitar una cuenca de la carta topográfica {clave} a partir de un MDE y calcular sus "
                     "parámetros morfométricos (área, perímetro, compacidad, densidad de drenaje).",
        "concepts": ["Parteaguas", "Dirección y acumulación del flujo", "Orden de corrientes (Strahler)",
                     "Índice de compacidad de Gravelius"],
        "activities": [
            ("Preparar el MDE", [
                "Proyecto en metros (EPSG:6372 o UTM).",
                "Processing › Interpolación › Interpolación TIN con «Curvas de nivel {clave}»; píxel de 15 m.",
                "Processing › SAGA › Fill sinks (Wang & Liu) para quitar las depresiones."]),
            ("Delimitar la cuenca", [
                "Processing › GRASS › r.watershed con el MDE corregido: obtén dirección de flujo y cauces.",
                "Elige el punto de salida sobre un río de «Ríos {clave}» y usa r.water.outlet.",
                "Ráster › Conversión › Poligonizar para tener la cuenca como polígono."]),
            ("Morfometría", [
                "Calculadora de campos: área ($area / 1e6, km²) y perímetro ($perimeter / 1000, km).",
                "Índice de compacidad Kc = 0.28 × P / √A.",
                "Recorta los ríos con la cuenca y calcula la densidad de drenaje = longitud total / área."]),
            ("Mapa con norma", [
                "Pídele a Owen «haz un mapa con norma titulado Cuenca en la carta {clave}» o arma el layout a mano."]),
        ],
        "questions": [
            "¿Qué forma tiene la cuenca según Kc (redonda u alargada)? ¿Qué implica para las crecidas?",
            "¿Cuál es el orden de la corriente principal?",
            "¿Qué actividades humanas ves dentro de la cuenca que podrían afectar la calidad del agua?"],
    },
    "lectura": {
        "title": "Práctica: Lectura de la carta topográfica {clave}",
        "words": ["lectura", "leer la carta", "interpretacion", "carta topografica", "mapa base", "coordenadas",
                  "reading", "map reading", "leitura", "lecture"],
        "name": "Lectura e interpretación de la carta topográfica",
        "needs": "inegi",
        "load": "curvas de nivel, ríos, cuerpos de agua, caminos, vialidades y localidades",
        "objective": "Leer la carta topográfica {clave}: ubicar lugares con coordenadas, medir distancias y "
                     "desniveles, interpretar el relieve y la red de comunicaciones.",
        "concepts": ["Escala y equidistancia", "Coordenadas UTM y geográficas", "Rumbo y distancia",
                     "Perfil topográfico"],
        "activities": [
            ("Explorar la carta", [
                "Revisa las capas cargadas de la carta {clave} y apaga y prende cada una.",
                "Vista › Paneles › Barra de estado: observa las coordenadas al mover el cursor."]),
            ("Ubicar y medir", [
                "Anota las coordenadas UTM y geográficas de la localidad más poblada (herramienta Identificar).",
                "Herramienta Medir línea (Ctrl+Shift+M): distancia en línea recta entre dos localidades y por camino.",
                "Calcula la pendiente media entre dos puntos: desnivel / distancia × 100."]),
            ("Perfil topográfico", [
                "Interpola un MDE (Processing › Interpolación TIN con las curvas, píxel de 15 m).",
                "Vista › Perfil de elevación: traza un perfil que cruce la carta de lado a lado y expórtalo."]),
            ("Mapa con norma", [
                "Pídele a Owen «haz un mapa con norma titulado Carta {clave}» o arma el layout a mano."]),
        ],
        "questions": [
            "¿Cuál es la escala de la carta y qué distancia real representa 1 cm?",
            "¿Cuál es la equidistancia de las curvas? ¿Cómo la calculaste?",
            "Describe el relieve a lo largo del perfil que trazaste.",
            "¿Qué localidades tienen mejor acceso por carretera y por qué?"],
    },
    "geologia": {
        "title": "Práctica: Geología de la carta {clave}",
        "words": ["geologia", "geologica", "geologico", "litologia", "fallas", "geology", "geologie"],
        "name": "Geología de una carta del SGM",
        "needs": "sgm",
        "load": None,
        "objective": "Interpretar la carta geológico-minera {clave} del Servicio Geológico Mexicano: unidades, "
                     "edades, estructuras y su relación con el relieve.",
        "concepts": ["Unidad litoestratigráfica", "Escala del tiempo geológico", "Fallas y fracturas",
                     "Contacto geológico"],
        "activities": [
            ("Revisar los datos", [
                "Abre la tabla de atributos de «Contactos {clave}»: identifica los campos de clave, descripción y edad.",
                "Compara con la carta de fondo («Carta {clave} (fondo)»): ¿coinciden los polígonos?"]),
            ("Simbología", [
                "Propiedades › Simbología › Categorizado por la clave de la unidad.",
                "Usa colores de la escala del tiempo geológico (Cuaternario amarillo, Neógeno naranja, Cretácico "
                "verde…).",
                "Estructuras: líneas negras; fallas más gruesas que fracturas."]),
            ("Análisis", [
                "Calculadora de campos: área de cada unidad en km²; Vectorial › Herramientas de análisis › "
                "Estadísticas básicas por edad."]),
            ("Mapa con norma", [
                "Pídele a Owen «haz un mapa con norma titulado Geología de la carta {clave}» o arma el layout a mano."]),
        ],
        "questions": [
            "¿Cuál es la unidad más antigua y la más joven de la carta?",
            "¿Qué tipo de roca ocupa más área? ¿Qué implica para el uso del suelo?",
            "¿Qué orientación dominante tienen las fallas? ¿Qué esfuerzos podrían explicarla?"],
    },
    "clima": {
        "title": "Práctica: Clima de la estación {clave}",
        "words": ["clima", "climograma", "climatologia", "koppen", "climate", "climogram", "climat"],
        "name": "Climograma y clima de una estación",
        "needs": "smn",
        "load": None,
        "objective": "Con las normales climatológicas de la estación {clave} del SMN, elaborar su climograma y "
                     "clasificar su clima con el sistema de Köppen modificado por Enriqueta García.",
        "concepts": ["Normal climatológica", "Climograma de Gaussen (P = 2T)", "Régimen de lluvias",
                     "Köppen modificado por García"],
        "activities": [
            ("Revisar los datos", [
                "Abre la carpeta de la estación {clave} (SMN_Estaciones) y el archivo de normales en una hoja de "
                "cálculo.",
                "Copia en una tabla la temperatura media y la precipitación de cada mes."]),
            ("Climograma", [
                "En la hoja de cálculo: barras para la precipitación (eje izquierdo) y línea para la temperatura (eje "
                "derecho, con la escala P = 2T).",
                "Sombrea los meses secos (donde la barra queda debajo de la línea)."]),
            ("Clasificación", [
                "Calcula la temperatura media anual, la del mes más frío y la del más cálido, la precipitación anual y "
                "el porcentaje de lluvia invernal.",
                "Sigue las claves de García: grupo (A, B, C), subtipo de humedad, régimen de lluvias y oscilación.",
                "Compara con la clasificación de Owen: «explícame el clima de la estación {clave} paso a paso»."]),
        ],
        "questions": [
            "¿Cuántos meses secos tiene la estación? ¿Coinciden con la temporada de estiaje de la región?",
            "¿Qué fórmula climática obtuviste? Explica cada letra.",
            "¿Qué factores geográficos (altitud, latitud, distancia al mar) explican ese clima?"],
    },
}

GENERIC_RUBRIC = [
    ("Datos y procedimiento", 30, "Siguió los pasos, con el SRC correcto y los parámetros justificados."),
    ("Resultados", 25, "Los resultados son correctos y están completos (tablas, áreas, clasificaciones)."),
    ("Mapa con norma", 25, "Título, mapa de ubicación, cuadrícula, simbología, escalas, norte y créditos completos."),
    ("Respuestas", 20, "Las respuestas se apoyan en el mapa y en los datos."),
]

_INEGI = re.compile(r"\b([a-i])(\d{2})[- ]?([a-d])(\d{2})\b", re.I)
_SGM = re.compile(r"\b([a-i]\d{2})-?([a-d]\d{2}|\d{1,2}(?:-\d{1,2})?)\b", re.I)
_SMN = re.compile(r"\b(?:estacion(?:es)?|station|estacao)\s+(\d{4,5})\b|\b(\d{5})\b")


def topic_of(text):
    """Clave del tema que nombra la frase (ya normalizada o no), o None."""
    n = " " + normalize(text) + " "
    best = None
    for key, spec in TOPICS.items():
        for w in spec["words"]:
            if re.search(r"\b%s\b" % re.escape(w), n):
                pos = n.find(w)
                if best is None or pos < best[0]:
                    best = (pos, key)
    return best[1] if best else None


def codes_for(topic, text):
    """Claves de la frase que sirven al tema: cartas de INEGI, cartas del SGM (con guion) o estaciones del SMN."""
    n = normalize(text)
    need = TOPICS[topic]["needs"]
    if need == "inegi":
        return ["".join(m.groups()).upper() for m in _INEGI.finditer(n)]
    if need == "sgm":
        out = []
        for m in _SGM.finditer(n):
            out.append(("%s-%s" % (m.group(1), m.group(2))).upper())
        return out
    out = []
    for m in _SMN.finditer(n):
        out.append(m.group(1) or m.group(2))
    return out


def data_steps(topic, codes):
    """Pasos del plan que bajan y cargan los datos (sin el análisis: ése lo hacen los alumnos)."""
    spec = TOPICS[topic]
    if spec["needs"] == "inegi":
        steps = [{"tool": "download_inegi_charts", "args": {"codes": list(codes)}}]
        if spec.get("load"):
            steps.append({"tool": "load_inegi_layers", "args": {"what": spec["load"], "codes": list(codes)}})
        return steps
    if spec["needs"] == "sgm":
        return [{"tool": "download_sgm_charts", "args": {"codes": list(codes)}}]
    return [{"tool": "download_smn_data", "args": {"stations": list(codes)}}]


def _fill(text, codes):
    return text.replace("{clave}", ", ".join(codes) if codes else "de la práctica")


def sheet(topic, codes, title=None, author=None, course=None, date=None, sources=None, layers=None, folder=None):
    """Contenido de la hoja como dict (título, secciones…) listo para `to_html`."""
    spec = TOPICS[topic]
    date = date or datetime.date.today()
    title = title or _fill(spec["title"], codes)
    title = title.strip()
    data = []
    if layers:
        data.append("Capas ya cargadas en el proyecto: " + ", ".join("«%s»" % l for l in layers) + ".")
    if folder:
        data.append("Archivos en: %s" % folder)
    if sources:
        data.append("Fuente: %s." % "; ".join(sources))
    acts = [(t, [_fill(s, codes) for s in steps]) for t, steps in spec["activities"]]
    return {
        "title": title, "author": author, "course": course,
        "date": "%d de %s de %d" % (date.day, ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
                                               "agosto", "septiembre", "octubre", "noviembre", "diciembre")[
            date.month - 1], date.year),
        "objective": _fill(spec["objective"], codes),
        "concepts": list(spec["concepts"]),
        "data": data,
        "activities": acts,
        "questions": list(spec["questions"]),
        "deliverable": ["Mapa con norma en PDF (título, mapa de ubicación, cuadrícula, simbología, escala gráfica y "
                        "numérica, norte y créditos con la fuente de los datos).",
                        "Respuestas a las preguntas (máximo dos cuartillas), con tablas o capturas si ayudan.",
                        "Antes de entregar, pídele a Owen «revisa mi mapa» y corrige lo que te señale."],
        "rubric": list(GENERIC_RUBRIC),
    }


def to_html(s):
    """Hoja de la práctica en HTML sencillo (también es la entrada para el PDF de Qt)."""
    e = html.escape
    out = ["<html><head><meta charset='utf-8'><title>%s</title>" % e(s["title"]),
           "<style>body{font-family:'Segoe UI',Arial,sans-serif;font-size:10.5pt;line-height:1.35;margin:28px;}"
           "h1{font-size:17pt;margin:0 0 4px 0;}h2{font-size:12.5pt;margin:16px 0 6px 0;border-bottom:1px solid #999;}"
           "h3{font-size:11pt;margin:10px 0 4px 0;}.meta{color:#444;font-size:9.5pt;}"
           "table{border-collapse:collapse;width:100%;}td,th{border:1px solid #888;padding:4px 6px;font-size:9.5pt;}"
           "th{background:#eee;text-align:left;}li{margin:2px 0;}</style></head><body>"]
    out.append("<h1>%s</h1>" % e(s["title"]))
    meta = [x for x in (s.get("course"), ("Profesor(a): %s" % s["author"]) if s.get("author") else None,
                        s.get("date")) if x]
    out.append("<p class='meta'>%s</p>" % e(" · ".join(meta)))
    out.append("<p class='meta'>Alumno(a): ____________________________________ &nbsp; Grupo: ________</p>")
    out.append("<h2>Objetivo</h2><p>%s</p>" % e(s["objective"]))
    out.append("<h2>Conceptos</h2><ul>%s</ul>" % "".join("<li>%s</li>" % e(c) for c in s["concepts"]))
    if s["data"]:
        out.append("<h2>Datos</h2><ul>%s</ul>" % "".join("<li>%s</li>" % e(d) for d in s["data"]))
    out.append("<h2>Actividades</h2>")
    for i, (t, steps) in enumerate(s["activities"], 1):
        out.append("<h3>%d. %s</h3><ol>%s</ol>" % (i, e(t), "".join("<li>%s</li>" % e(x) for x in steps)))
    out.append("<h2>Preguntas</h2><ol>%s</ol>" % "".join("<li>%s</li>" % e(q) for q in s["questions"]))
    out.append("<h2>Entregable</h2><ul>%s</ul>" % "".join("<li>%s</li>" % e(d) for d in s["deliverable"]))
    out.append("<h2>Rúbrica</h2><table><tr><th>Criterio</th><th>Puntos</th><th>Qué se evalúa</th></tr>%s"
               "<tr><th>Total</th><th>%d</th><th></th></tr></table>" % (
                   "".join("<tr><td>%s</td><td>%d</td><td>%s</td></tr>" % (e(c), p, e(d)) for c, p, d in s["rubric"]),
                   sum(p for _c, p, _d in s["rubric"])))
    out.append("<p class='meta'>Preparada con Owen, asistente de QGIS.</p></body></html>")
    return "".join(out)


def slug(text):
    s = normalize(text or "practica")
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return (s or "practica")[:60]
