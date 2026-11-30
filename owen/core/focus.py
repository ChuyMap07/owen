"""«Enfoque»: qué grupos de herramientas (o herramientas sueltas) puede usar Owen. Puro: sin Qt ni QGIS.

Como en el asistente de ArcGIS Pro: con menos herramientas activas el modelo elige mejor, responde más rápido y
el prompt es más corto. Lo básico (consultar capas, buscar, deshacer) no se puede apagar.
"""

from .i18n import tr
from .router import CATEGORIES

ALWAYS = {"list_layers", "inspect_layer", "find_features", "describe_tools", "undo_last_change", "search_help"}

GROUPS = [
    ("vista", tr("Navegación y selección")),
    ("estilo", tr("Simbología y etiquetas")),
    ("capas", tr("Capas y proyecto")),
    ("datos", tr("Consultas a la tabla")),
    ("geoproceso", tr("Geoprocesos vectoriales")),
    ("raster", tr("Ráster")),
    ("terreno", tr("Terreno (pendiente, curvas…)")),
    ("analisis", tr("Análisis y flujos de trabajo")),
    ("procesos", tr("Algoritmos de Processing")),
    ("layout", tr("Layouts y exportación")),
    ("geoia", tr("IA geoespacial y cartas en PDF")),
    ("sql", tr("Consultas SQL y capas virtuales")),
    ("proyecto", tr("Revisar y empaquetar el proyecto")),
    ("calidad", tr("Calidad de datos y campos")),
    ("flujo", tr("Modelos y ventanas de algoritmos")),
    ("geocodificar", tr("Direcciones y lugares cercanos (Internet)")),
    ("graficas", tr("Gráficas")),
    ("complementos", tr("Acciones de otros complementos")),
    ("menus", tr("Menús y ventanas de cualquier complemento")),
    ("codigo", tr("Código PyQGIS (último recurso)")),
]


def groups(all_names):
    """[(clave, etiqueta, [herramientas])] con cada herramienta en su primer grupo; las que no tienen grupo van
    en «Otras»."""
    seen = set(ALWAYS)
    out = []
    for key, label in GROUPS:
        names = [n for n in CATEGORIES.get(key, []) if n in all_names and n not in seen]
        seen.update(names)
        if names:
            out.append((key, label, names))
    rest = [n for n in all_names if n not in seen]
    if rest:
        out.append(("otras", "Otras", rest))
    return out


def enabled(all_names, disabled):
    disabled = set(disabled or ()) - ALWAYS
    return [n for n in all_names if n not in disabled]


def parse(text):
    return {t.strip() for t in (text or "").split(",") if t.strip()}


def dump(names):
    return ",".join(sorted(set(names) - ALWAYS))
