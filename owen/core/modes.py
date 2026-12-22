"""Modos de Owen (como las tarjetas del asistente de ArcGIS Pro) y modos de razonamiento. Puro: sin Qt ni QGIS.

Modos:
  acciones  hace cosas en QGIS con herramientas (lo de siempre)
  ayuda     contesta dudas de QGIS/SIG con la ayuda incluida y la de los algoritmos de Processing
  codigo    escribe código PyQGIS y lo muestra con «Ejecutar» y «Copiar» (no lo corre solo)
  sql       convierte una pregunta en SQL y crea una capa virtual con el resultado
  errores   explica un error (de un geoproceso, de código o de Owen) y propone cómo arreglarlo

Razonamiento (se reinicia en cada conversación nueva):
  estandar  rápido, para la mayoría de las peticiones
  mejorado  peticiones de varios pasos o con condiciones: más herramientas a la vista, más pasos y más texto
  complejo  peticiones vagas o con patrones: Owen primero piensa un plan y luego actúa
"""

import re

from .i18n import tr
ACCIONES, AYUDA, CODIGO, SQL, ERRORES = "acciones", "ayuda", "codigo", "sql", "errores"

MODES = {
    ACCIONES: {"label": tr("Acciones"), "icon": "✦", "card": tr("Haz cosas en QGIS: pintar, filtrar, geoprocesos, "
                                                          "layouts, IA geoespacial…"),
               "placeholder": tr("Pide una tarea en QGIS…")},
    AYUDA: {"label": tr("Ayuda"), "icon": "?", "card": tr("Pregunta cómo se hace algo en QGIS o qué hace una "
                                                   "herramienta."),
            "placeholder": tr("¿Cómo georreferencio un ráster?…")},
    CODIGO: {"label": tr("Código PyQGIS"), "icon": "</>", "card": tr("Escribe un script de PyQGIS que puedes revisar, "
                                                              "ejecutar o copiar."),
             "placeholder": tr("Escribe un script que exporte cada capa a GeoPackage…")},
    SQL: {"label": tr("Consulta SQL"), "icon": "⊞", "card": tr("Haz una pregunta a tus capas y te armo la consulta SQL "
                                                        "y una capa virtual."),
          "placeholder": tr("Municipios con más de 100 000 habitantes y su área…")},
    ERRORES: {"label": tr("Errores"), "icon": "!", "card": tr("Pega un error y te explico qué pasó y cómo arreglarlo."),
              "placeholder": tr("Pega aquí el mensaje de error…")},
}
CARD_ORDER = [ACCIONES, AYUDA, CODIGO, SQL]

_READ = ["list_layers", "inspect_layer", "sample_distinct_values", "describe_tools"]
# Herramientas que ve cada modo (None = todas las activas en «Enfoque»).
MODE_TOOLS = {
    ACCIONES: None,
    AYUDA: ["search_help", "search_algorithms", "describe_algorithm", "describe_tools", "list_layers",
            "inspect_layer", "describe_plugin", "list_app_actions", "list_plugins"],
    CODIGO: _READ + ["search_algorithms", "describe_algorithm", "describe_plugin", "list_plugins", "run_pyqgis"],
    SQL: _READ + ["preview_sql", "create_virtual_layer", "list_db_connections", "db_tables", "preview_db_sql",
                  "create_query_layer"],
    ERRORES: None,
}

MODE_PROMPTS = {
    AYUDA: """MODO AYUDA: el usuario pregunta CÓMO se hace algo o QUÉ es algo; NO cambies nada en QGIS.
- Contesta con "answer": pasos numerados, con la ruta de menús de QGIS en español (Menú › Submenú) y el nombre
  del algoritmo de Processing cuando aplique. Breve y concreto.
- Usa la DOCUMENTACIÓN RELEVANTE de abajo; si no alcanza, busca con search_help o search_algorithms /
  describe_algorithm. No inventes menús ni parámetros. Si no estás seguro, dilo y da el enlace de la ayuda.
- Si el usuario en realidad quiere que lo hagas tú, dile que cambie al modo Acciones (o que escriba «hazlo»).""",
    CODIGO: """MODO CÓDIGO PyQGIS: escribe un script de PyQGIS para lo que pide el usuario. NO lo ejecutes tú: el
usuario lo revisa y pulsa «Ejecutar».
- Si necesitas nombres de capas o campos, consúltalos antes con list_layers / inspect_layer.
- Entrega el código con UN paso run_pyqgis: {"code": "...", "explanation": "qué hace, en una frase"}.
- Código completo y ejecutable en la consola de QGIS: usa QgsProject.instance(), iface, processing.run(...).
  Usa los nombres REALES de capas y campos. Comenta las partes clave en español. print() para informar.
- No borres ni sobrescribas archivos salvo que lo pidan explícitamente.""",
    SQL: """MODO CONSULTA SQL: convierte la pregunta en una consulta SQL para una CAPA VIRTUAL de QGIS
(dialecto SQLite/SpatiaLite).
- Las capas del proyecto se usan como tablas por su NOMBRE entre comillas dobles: SELECT * FROM "Municipios".
  La geometría se llama "geometry". Funciones espaciales: ST_Area, ST_Length, ST_Intersects, ST_Contains,
  ST_Within, ST_Buffer, ST_Distance, ST_Centroid, ST_Union, ST_Transform(geometry, epsg).
- Revisa los campos con inspect_layer; prueba la consulta con preview_sql y corrígela si da error.
- Cuando funcione, propón create_virtual_layer con la consulta y un nombre claro; en "message" explica en una
  o dos frases qué hace la consulta.
- Si el usuario habla de una BASE DE DATOS (PostGIS, PostgreSQL, GeoPackage, una conexión o un esquema): usa
  list_db_connections y db_tables para ver tablas y columnas, escribe el SQL en el dialecto de ESA base
  (PostGIS: "esquema"."tabla", ST_Area(geom::geography), ST_Transform…; GeoPackage: SQLite), pruébalo con
  preview_db_sql y propón create_query_layer con su columna de geometría y una columna de id.""",
    ERRORES: """MODO ERRORES: el usuario trae un error de QGIS (geoproceso, Python o de Owen).
- Explica en palabras simples QUÉ pasó y POR QUÉ (causa más probable), y luego CÓMO arreglarlo en pasos.
- Usa las PISTAS DE ERRORES CONOCIDOS de abajo si alguna aplica. Puedes revisar capas con inspect_layer o
  crs_report para confirmar la causa.
- Si el arreglo se puede hacer con una herramienta (reparar geometrías, reproyectar, etc.), propónlo como plan;
  el usuario decide.""",
}

ESTANDAR, MEJORADO, COMPLEJO = "estandar", "mejorado", "complejo"
REASONING = {
    ESTANDAR: {"label": tr("Estándar"), "tip": tr("Rápido; sirve para la mayoría de las peticiones."),
               "max_iterations": 12, "history": 24, "max_tokens": 700, "plan_first": False, "wide_tools": False},
    MEJORADO: {"label": tr("Mejorado"), "tip": tr("Para tareas de varios pasos o con condiciones: ve más herramientas "
                                           "y puede encadenar más pasos."),
               "max_iterations": 20, "history": 40, "max_tokens": 1100, "plan_first": False, "wide_tools": True},
    COMPLEJO: {"label": tr("Complejo"), "tip": tr("Para peticiones vagas o con patrones: primero piensa un plan y "
                                           "después actúa (más lento)."),
               "max_iterations": 24, "history": 40, "max_tokens": 1400, "plan_first": True, "wide_tools": True},
}

_MULTI_STEP = re.compile(
    r"\b(?:luego|despu[eé]s|enseguida|al final|tambi[eé]n|then|after that|afterwards|also|depois|tamb[eé]m|"
    r"ensuite|puis|aussi)\b|\n\s*(?:\d+[.)]|[-*•])\s|;")


def auto_reasoning(request):
    """Razonamiento según la petición: «Mejorado» (ve más herramientas y encadena más pasos) si pide varias
    cosas; «Estándar» para lo demás. «Complejo» (pensar un plan antes) es más lento y no se elige solo."""
    req = (request or "").lower()
    if len(req) > 160 or _MULTI_STEP.search(req) or req.count(",") >= 2 or req.count(" y ") >= 2:
        return MEJORADO
    return ESTANDAR


PLAN_PROMPT = ("Antes de actuar, piensa la tarea: escribe en 3 a 8 viñetas breves QUÉ capas y campos vas a usar "
               "(compruébalos en el contexto), QUÉ herramientas en qué orden y QUÉ podría fallar. Solo las viñetas, "
               "sin JSON ni código.")


def tools_for(mode, enabled, all_names=None):
    """Herramientas visibles en `mode`. En Acciones y Errores, las activas en «Enfoque» (`enabled`); los demás
    modos usan siempre su juego fijo (lo que exista en `all_names`)."""
    allowed = MODE_TOOLS.get(mode)
    if allowed is None:
        return list(enabled)
    names = list(all_names) if all_names is not None else list(enabled)
    return [n for n in allowed if n in names]


def prompt_for(mode):
    return MODE_PROMPTS.get(mode, "")
