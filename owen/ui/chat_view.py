"""Componentes visuales del chat: burbujas, pasos plegables, tarjeta de plan y sugerencias.

Usa colores de la paleta de QGIS (palette(...)) para verse bien con tema claro y oscuro.
"""

import html
import re
import json

from qgis.PyQt.QtCore import Qt, QTimer, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from ..core import persona, settings as _prefs
from ..core.chat_log import ChatLog
from ..core.i18n import tr

from . import theme as _theme

T = _theme.tokens()
ACCENT = T["accent"]
MUTED = T["text_secondary"]
ERROR = T["danger"]

STEP_LABELS = {
    "list_layers": tr("Consultar capas"), "inspect_layer": tr("Inspeccionar capa"), "find_features": tr("Buscar en las capas"),
    "sample_distinct_values": tr("Leer valores de un campo"), "field_statistics": tr("Calcular estadísticas"),
    "zoom_to_features": tr("Acercar el mapa"), "zoom_to_layer": tr("Acercar a la capa"), "select_features": tr("Seleccionar"),
    "set_layer_visibility": tr("Cambiar visibilidad"), "color_features": tr("Pintar entidades"),
    "set_layer_color": tr("Cambiar color de la capa"), "set_layer_style": tr("Cambiar estilo"),
    "set_categorized_style": tr("Simbología categorizada"), "set_graduated_style": tr("Simbología graduada"),
    "set_labels": tr("Etiquetas"), "set_layer_opacity": tr("Opacidad"), "set_raster_style": tr("Estilo ráster"),
    "list_color_ramps": tr("Rampas de color"), "rename_layer": tr("Renombrar capa"), "remove_layer": tr("Quitar capa"),
    "add_layer_from_file": tr("Cargar capa"), "add_basemap": tr("Mapa base"), "add_world_map": tr("Mapa del mundo"), "add_points_from_table": tr("Puntos desde tabla"), "set_project_crs": tr("SRC del proyecto"),
    "set_project_title": tr("Título del proyecto"), "set_layer_filter": tr("Filtrar capa"), "clear_layer_filter": tr("Quitar filtro"),
    "extract_to_new_layer": tr("Crear capa nueva"), "list_layouts": tr("Consultar layouts"), "create_layout": tr("Crear layout"),
    "rename_layout": tr("Renombrar layout"), "duplicate_layout": tr("Duplicar layout"), "delete_layout": tr("Eliminar layout"),
    "open_layout": tr("Abrir layout"), "set_layout_page_size": tr("Tamaño de hoja"), "add_layout_guides": tr("Líneas guía"),
    "list_layout_items": tr("Elementos del layout"), "add_layout_map": tr("Añadir mapa"), "set_layout_map": tr("Ajustar mapa"),
    "add_layout_label": tr("Añadir texto"), "set_layout_label_text": tr("Cambiar texto"), "add_layout_legend": tr("Añadir leyenda"),
    "add_layout_scalebar": tr("Añadir escala"), "add_layout_north_arrow": tr("Añadir norte"), "add_layout_picture": tr("Añadir imagen"),
    "add_map_grid": tr("Cuadrícula"), "move_layout_item": tr("Mover elemento"), "remove_layout_item": tr("Quitar elemento"),
    "export_layout": tr("Exportar layout"), "search_algorithms": tr("Buscar algoritmo"), "describe_algorithm": tr("Revisar algoritmo"),
    "run_processing": tr("Ejecutar geoproceso"), "run_pyqgis": tr("Ejecutar código PyQGIS"), "describe_tools": tr("Consultar herramientas"),
    "undo_last_change": tr("Deshacer"),
    "count_features": tr("Contar entidades"), "query_features": tr("Consultar la tabla"), "summarize_by_field": tr("Resumir por categoría"),
    "measure_features": tr("Medir"), "add_calculated_field": tr("Campo calculado"), "join_table": tr("Unir tabla"),
    "add_csv_layer": tr("Cargar CSV"), "open_attribute_table": tr("Abrir tabla de atributos"),
    "clear_selection": tr("Quitar selección"), "invert_selection": tr("Invertir selección"),
    "zoom_to_selection": tr("Acercar a la selección"), "zoom_full": tr("Ver todo el mapa"),
    "zoom_to_coordinates": tr("Ir a coordenadas"), "export_map_image": tr("Guardar imagen del mapa"),
    "move_layer": tr("Reordenar capa"), "duplicate_layer": tr("Duplicar capa"), "set_layer_crs": tr("Definir SRC de la capa"),
    "show_feature_count": tr("Conteo de entidades"), "save_project": tr("Guardar proyecto"),
    "raster_statistics": tr("Estadísticas del ráster"), "raster_calculator": tr("Calculadora ráster"), "ndvi": tr("Calcular NDVI"),
    "zonal_statistics": tr("Estadísticas zonales"), "sample_raster_values": tr("Muestrear ráster en puntos"),
    "set_heatmap_style": tr("Mapa de calor"), "set_proportional_symbols": tr("Símbolos proporcionales"),
    "select_by_location": tr("Seleccionar por ubicación"), "export_layer": tr("Guardar capa"),
    "search_help": tr("Buscar en la ayuda"), "preview_sql": tr("Probar la consulta SQL"),
    "create_virtual_layer": tr("Crear capa virtual"), "analyze_project": tr("Revisar el proyecto"),
    "comparison_layout": tr("Mapa comparativo"),
    "compare_versions": tr("Comparar versiones"),
    "map_version_changes": tr("Cambios por clave"),
    "measure_point_shifts": tr("Medir desplazamientos"),
    "map_point_shifts": tr("Mapa de desplazamientos"),
    "ndvi_trend": tr("Tendencia de NDVI"),
    "verify_result": tr("Comprobar resultado"),
    "check_data_quality": tr("Revisar la calidad de los datos"), "fix_topology": tr("Corregir topología"), "delineate_watersheds": tr("Delimitar cuencas"), "edit_fields": tr("Cambiar campos"),
    "open_algorithm": tr("Abrir algoritmo"), "suggest_next_tools": tr("Sugerir siguiente paso"),
    "save_as_model": tr("Guardar como modelo"), "package_project": tr("Empaquetar proyecto"),
    "geocode": tr("Buscar dirección"), "reverse_geocode": tr("Dirección de un punto"), "find_nearby": tr("Lugares cercanos"),
    "make_chart": tr("Hacer gráfica"), "list_db_connections": tr("Conexiones a bases de datos"),
    "db_tables": tr("Tablas de la base"), "preview_db_sql": tr("Probar SQL en la base"),
    "create_query_layer": tr("Crear capa de consulta"),
    "add_layout_shape": tr("Agregar forma al layout"),
    "review_map": tr("Revisar el mapa"), "create_normed_layout": tr("Mapa con norma"), "design_map": tr("Mapa con diseño"), "write_practice_sheet": tr("Hoja de la práctica"), "download_census": tr("Censo de INEGI"), "download_land_use": tr("Uso de suelo y vegetación"), "download_conabio": tr("Capas de CONABIO"), "download_ssn_quakes": tr("Sismos del SSN"), "make_quake_map": tr("Mapa de sismos"), "quake_summary": tr("Resumen de los sismos"), "list_ssn_downloads": tr("Sismos descargados"), "make_population_map": tr("Mapa de población de México"), "fix_map": tr("Corregir el mapa"),
    "set_class_mode": tr("Modo clase"), "explain_last_steps": tr("Explicar lo que hice"),
    "auto_style": tr("Dar estilo automático"), "find_color_palettes": tr("Buscar paletas de Wada"),
    "apply_color_palette": tr("Aplicar paleta de Wada"),
    "list_basemaps": tr("Consultar mapas base"),
    "list_map_views": tr("Consultar vistas de mapa"),
    "rename_map_view": tr("Renombrar vista de mapa"),
    "set_map_view_scale": tr("Cambiar escala de la vista"),
    "crs_report": tr("Revisar sistemas de coordenadas"),
    "organize_layers": tr("Organizar capas"),
    "drainage_density": tr("Densidad de drenaje"),
    "landuse_stats": tr("Uso de suelo en la cuenca"),
    "near_features": tr("Buscar entidades cercanas"),
    "thematic_maps": tr("Crear mapas temáticos"),
    "save_products": tr("Guardar productos"),
    "buffer_layer": tr("Crear buffer"),
    "clip_layer": tr("Recortar capa"),
    "dissolve_layer": tr("Disolver capa"),
    "intersect_layers": tr("Intersecar capas"),
    "difference_layers": tr("Diferencia de capas"),
    "merge_layers": tr("Juntar capas"),
    "reproject_layer": tr("Reproyectar capa"),
    "centroids": tr("Crear centroides"),
    "count_points_in_polygons": tr("Contar puntos en polígonos"),
    "spatial_join": tr("Unión espacial"),
    "hillshade": tr("Relieve sombreado"),
    "slope": tr("Calcular pendiente"),
    "aspect": tr("Calcular orientación"),
    "contours": tr("Curvas de nivel"),
    "geoai_status": tr("Revisar IA geoespacial"),
    "install_ai_package": tr("Instalar biblioteca de IA"),
    "create_training_layer": tr("Crear capa de muestras"),
    "classify_image": tr("Clasificar imagen"),
    "water_mask": tr("Extraer agua"),
    "detect_change": tr("Detectar cambios"),
    "weighted_overlay": tr("Superposición ponderada"),
    "download_ai_model": tr("Descargar modelo de IA"),
    "run_ai_model": tr("Aplicar modelo de IA"),
    "vectorize_image": tr("Vectorizar imagen"),
    "import_map_pdf": tr("Importar carta en PDF"),
    "list_app_actions": tr("Consultar menús"),
    "run_app_action": tr("Abrir opción del menú"),
    "read_open_window": tr("Leer la ventana abierta"),
    "fill_open_window": tr("Llenar la ventana"),
    "describe_plugin": tr("Describir complemento"),
    "list_plugins": tr("Explorar complementos"),
    "open_plugin_tool": tr("Abrir herramienta de complemento"),
    "search_zone": tr("Buscar por zona"),
    "open_site_planner": tr("Priorizar sitios"),
    "interpolate": tr("Interpolar superficie"),
    "triangulate": tr("Triangulación de Delaunay"),
}

from .step_names import MORE as _MORE_STEPS  # noqa: E402
for _tool, _name in _MORE_STEPS.items():
    STEP_LABELS.setdefault(_tool, tr(_name))


def style(t=None):
    """Hoja de estilos del panel del chat con los colores del tema (ver ui/theme.py)."""
    t = t or T
    return """
#owenBody, #owenChat, #owenChatInner { background-color: %(bg_base)s; color: %(text_primary)s; }
QLabel { color: %(text_primary)s; }
QLabel#assistantText { color: %(text_primary)s; }
QFrame#userBubble { background-color: %(bg_elevated)s; border: 1px solid %(border_bubble)s; border-radius: 12px;
                    border-bottom-right-radius: 4px; }
QFrame#planCard { border: 1px solid %(border_subtle)s; border-radius: 8px; background-color: %(bg_surface)s; }
QFrame#inputBox { border: 1px solid %(border_subtle)s; border-radius: 12px; background-color: %(bg_surface)s; }
QFrame#inputBox[focus="true"] { border: 1px solid %(accent)s; }
QPlainTextEdit#chatInput { border: none; background: transparent; color: %(text_primary)s;
                           selection-background-color: %(accent)s; }
QToolButton#sendBtn { background-color: %(accent)s; border: none; border-radius: 14px;
                      min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px; }
QToolButton#sendBtn:hover { background-color: %(accent_hover)s; }
QToolButton#micBtn { background-color: transparent; border: 1px solid transparent; border-radius: 14px;
                     min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px; }
QToolButton#micBtn:hover { background-color: %(bg_elevated)s; }
QToolButton#micBtn:checked { background-color: %(danger)s; border: none; }
QToolButton#iconBtn { border: none; padding: 4px; border-radius: 6px; background: transparent; }
QToolButton#iconBtn:hover { background-color: %(bg_elevated)s; }
QToolButton#actBtn { border: none; border-radius: 6px; background: transparent;
                     min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px; }
QToolButton#actBtn:hover { background-color: %(bg_elevated)s; }
QToolButton#actBtn:disabled { background: transparent; }
QToolButton#stepBtn { border: none; text-align: left; color: %(text_secondary)s; padding: 3px 0; background: transparent; }
QToolButton#stepBtn:hover { color: %(text_primary)s; }
QToolButton#toolChip { background-color: transparent; color: %(text_secondary)s; border: 1px solid transparent;
                       border-radius: 8px; padding: 4px 6px; font-size: 12px; min-height: 18px; }
QToolButton#toolChip:hover, QToolButton#toolChip:focus { background-color: %(bg_elevated)s; color: %(text_primary)s; }
QToolButton#connectBtn { background-color: %(bg_surface)s; color: %(text_chip)s; border: 1px solid %(border_subtle)s;
                         border-radius: 12px; padding: 2px 9px 2px 7px; font-size: 12px; }
QToolButton#connectBtn:hover { border-color: %(accent)s; background-color: %(bg_elevated)s; }
QToolButton::menu-indicator { image: none; width: 0px; }
QPushButton#suggestion, QPushButton#promptCard {
    background-color: %(bg_surface)s; color: %(text_chip)s; border: 1px solid %(border_subtle)s;
    border-radius: 8px; padding: 7px 10px; text-align: left; font-weight: normal; }
QPushButton#suggestion:hover, QPushButton#promptCard:hover, QPushButton#suggestion:focus, QPushButton#promptCard:focus {
    background-color: %(bg_elevated)s; border-color: %(accent)s; }
QLabel#stepNumber { background-color: %(accent_soft)s; color: %(accent_text)s; border-radius: 10px; font-size: 11px;
                    font-weight: 600; }
QPushButton#runBtn { background-color: %(accent)s; color: %(on_accent)s; border: none; border-radius: 8px;
                     padding: 5px 14px; font-weight: 600; }
QPushButton#runBtn:hover { background-color: %(accent_hover)s; }
QPushButton#runBtn:disabled { background-color: %(border_subtle)s; color: %(text_muted)s; }
QPushButton#cancelBtn { background-color: %(bg_surface)s; color: %(text_chip)s; border: 1px solid %(border_strong)s;
                        border-radius: 8px; padding: 5px 14px; }
QPushButton#cancelBtn:hover { border-color: %(accent)s; }
QPushButton#modeCard { background-color: %(bg_surface)s; border: 1px solid %(border_subtle)s; border-radius: 12px;
                       padding: 9px 10px; text-align: left; color: %(text_primary)s; }
QPushButton#modeCard:hover { background-color: %(bg_elevated)s; border-color: %(accent)s; }
QLabel#codeBox { font-family: Consolas, monospace; font-size: 11px; background-color: %(bg_field)s;
                 padding: 8px; border-radius: 6px; border: 1px solid %(border_subtle)s; }
QMenu { background-color: %(bg_surface)s; color: %(text_primary)s; border: 1px solid %(border_subtle)s; padding: 4px; }
QMenu::item { padding: 6px 14px 6px 10px; border-radius: 6px; }
QMenu::item:selected { background-color: %(accent_soft)s; color: %(accent_text)s; }
""" % t + _theme.base_qss(t)


STYLE = style()


def _enum(owner, scoped, name):
    value = getattr(owner, name, None)
    return value if value is not None else getattr(getattr(owner, scoped), name)


def _selectable(label):
    label.setTextInteractionFlags(_enum(Qt, "TextInteractionFlag", "TextSelectableByMouse"))
    label.setWordWrap(True)
    return label


_TAGLIKE = re.compile(r"<(?=[A-Za-zÁÉÍÓÚáéíóúñÑ/!?])")


def _escape_tags(text):
    """«<clave>» en una respuesta no es HTML: se escapa «<» (fuera del código) para que el lector de Markdown no lo
    tome como etiqueta y se coma el resto del texto."""
    out, fence = [], False
    for line in str(text).split("\n"):
        if line.lstrip().startswith("```"):
            fence = not fence
            out.append(line)
            continue
        if fence:
            out.append(line)
            continue
        parts = line.split("`")
        for i in range(0, len(parts), 2):          # fuera de `código en línea`
            parts[i] = _TAGLIKE.sub(r"\\<", parts[i])
        out.append("`".join(parts))
    return "\n".join(out)


_LONG = re.compile(r"[^\s]{28,}")
_CUT = re.compile(r"([\\/_.,;:=&?-])(?=[^\s])")
ZWSP = "\u200b"


def _breakable(text):
    """Las rutas y nombres de archivo largos no tienen espacios y QLabel no puede partirlos: el renglón quedaba más
    ancho que el panel y el chat se cortaba por los dos lados. Se mete un espacio de ancho cero después de los
    separadores (\\ / _ . -) de las palabras muy largas para que se puedan partir. Los enlaces se dejan igual."""
    def cut(m):
        word = m.group(0)
        if "://" in word or "](" in word or "www." in word:
            return word
        word = _CUT.sub(lambda c: c.group(1) + ZWSP, word)
        return re.sub(r"[^\s\u200b]{24}(?=[^\s\u200b]{4})", lambda c: c.group(0) + ZWSP, word)
    return _LONG.sub(cut, str(text))


def _markdown(label, text):
    """Markdown → texto enriquecido. (Sin interlineado extra: con line-height, QLabel calcula mal su alto y corta
    el final de las respuestas largas.)"""
    fmt = getattr(Qt, "MarkdownText", None)
    if fmt is None:
        fmt = getattr(getattr(Qt, "TextFormat", Qt), "MarkdownText", None)
    if fmt is not None:
        text = _breakable(_escape_tags(text))
        if "http" in text or "](" in text:
            from qgis.PyQt.QtGui import QTextDocument
            doc = QTextDocument()
            doc.setMarkdown(text)
            page = re.sub(r"<body[^>]*>", "<body>", doc.toHtml())
            page = re.sub(r'(<a href="[^"]*"><span style="[^"]*color:)#[0-9a-fA-F]{6}',
                          lambda m: m.group(1) + T["accent_text"], page)
            label.setTextFormat(_enum(Qt, "TextFormat", "RichText"))
            label.setText(page)
            return
        label.setTextFormat(fmt)
        label.setText(text)
    else:
        label.setText(_breakable(html.escape(text)).replace("\n", "<br>"))


ARG_LABELS = {
    "left": "Izquierda", "right": "Derecha", "source": "Fuente",
    "distance": "distancia", "dissolve": "disolver",
    "layer": "capa", "field": "campo", "values": "valores", "expression": tr("expresión"), "color": "color",
    "new_name": tr("nuevo nombre"), "name": "nombre", "size": tr("tamaño"), "orientation": tr("orientación"),
    "offsets_mm": tr("guías (mm)"), "edges": "bordes", "text": "texto", "format": "formato", "scale": "escala",
    "algorithm": "algoritmo", "parameters": tr("parámetros"), "output_name": "resultado", "opacity": "opacidad",
    "fill_color": "relleno", "stroke_color": "borde", "stroke_width": "grosor", "classes": "clases",
    "method": tr("método"), "ramp": "rampa", "visible": "visible", "enabled": "activar", "crs": "SRC",
    "query": tr("búsqueda"), "path": "ruta", "position": tr("posición"), "item": "elemento", "title": tr("título"),
    "order_by": tr("ordenar por"), "descending": tr("de mayor a menor"), "limit": tr("máximo"), "fields": "campos",
    "group_field": tr("agrupar por"), "value_field": tr("campo de valores"), "stat": tr("estadística"),
    "only_selected": tr("sólo seleccionadas"), "table": "tabla", "join": tr("datos de"), "layer_field": tr("clave en la capa"),
    "table_field": tr("clave en la tabla"), "reference": "referencia", "lat": "latitud", "lon": "longitud",
    "raster": tr("ráster"), "polygons": tr("polígonos"), "points": "puntos", "stats": tr("estadísticas"), "band": "banda",
    "nir": "NIR", "red": "rojo", "nir_band": tr("banda NIR"), "red_band": tr("banda roja"), "weight_field": "peso",
    "radius_mm": tr("radio (mm)"), "show": "mostrar", "prefix": "prefijo", "sql": "SQL",
    "pixel_size": tr("resolución"), "break_lines": tr("líneas extra"), "break_type": "tipo", "dem": "MDE",
    "interval": "intervalo", "multidirectional": "multidireccional", "z_factor": tr("exageración"),
    "azimuth": "azimut", "unit": "unidad", "mask": tr("máscara"), "where": tr("sólo"), "bold": tr("negrita"), "buffer": tr("halo"),
    "which": tr("cuál"), "tolerance": tr("tolerancia"), "outlet": tr("salida"), "threshold_km2": tr("área mínima (km²)"),
    "streams": tr("red de drenaje"), "gaps": tr("huecos hasta"), "overlaps": tr("traslapes"), "country": tr("país"), "continent": tr("continente"),
}
_LAYER_NAME = [lambda ref: None]


def set_layer_name_resolver(func):
    """El panel registra cómo convertir ids de capa en nombres legibles."""
    _LAYER_NAME[0] = func


def _value(key, v):
    if isinstance(v, str) and v.startswith("{paso-"):
        from ..core.procedures import TOKEN
        m = TOKEN.match(v)
        if m:
            return tr("el resultado del paso anterior") if m[1] == "1" else tr("el resultado de %d pasos antes") % int(m[1])
    if key in ("left", "right", "layer", "INPUT", "OVERLAY", "POLYGONS", "POINTS", "table", "reference", "raster", "polygons",
               "points", "nir", "red", "other_layer", "break_lines", "dem", "mask", "join", "table", "outlet") and isinstance(v, str):
        if v == "mde interpolado":
            return tr("el MDE recién interpolado")
        return _LAYER_NAME[0](v) or v
    if key == "unit" and v in ("grados", "porcentaje"):
        return tr(v)
    if isinstance(v, bool):
        return tr("sí") if v else tr("no")
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    if isinstance(v, dict):
        return ", ".join("%s=%s" % (k, _value(k, x)) for k, x in v.items())
    return str(v)


def step_title(tool, args=None):
    """Nombre corto de un paso para el progreso («Ejecutar geoproceso: native:slope»)."""
    label = tr(STEP_LABELS.get(tool, tool))
    alg = (args or {}).get("algorithm") if tool == "run_processing" else None
    return "%s: %s" % (label, alg) if alg else label


def describe_args(args, limit=160):
    if (isinstance(args.get("layers"), list) and isinstance(args.get("dates"), list)
            and len(args["layers"]) == len(args["dates"]) and 3 <= len(args["dates"]) <= 8):
        return " · ".join("%s — %s" % (d, _value("layer", k)) for d, k in zip(args["dates"], args["layers"]))
    parts = ["%s: %s" % (tr(ARG_LABELS.get(k, k)), _value(k, v)) for k, v in args.items()
             if k not in ("code", "item_id")]
    text = " · ".join(parts)
    return text if {"left", "right", "source", "title"} <= args.keys() or len(text) <= limit else text[:limit] + "…"


def _code_label(code):
    label = _selectable(QLabel())
    label.setObjectName("codeBox")
    label.setTextFormat(_enum(Qt, "TextFormat", "PlainText"))
    label.setText(code)
    return label


def _copy_button(text, caption=tr("Copiar")):
    b = QPushButton(caption)
    b.setObjectName("cancelBtn")
    b.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))

    def copy():
        from qgis.PyQt.QtWidgets import QApplication
        QApplication.clipboard().setText(text)
        b.setText(tr("✓ Copiado"))
        QTimer.singleShot(1500, lambda: b.setText(caption))
    b.clicked.connect(copy)
    row = QWidget()
    h = QHBoxLayout(row)
    h.setContentsMargins(0, 0, 0, 0)
    h.addStretch(1)
    h.addWidget(b)
    return row


class CodeCard(QFrame):
    """Código PyQGIS propuesto (modo Código): se revisa y se ejecuta con un botón, como en ArcGIS Pro."""

    run = pyqtSignal(str, str)      # código, explicación
    fix = pyqtSignal(str)           # error a corregir

    def __init__(self, code, explanation, parent=None):
        super().__init__(parent)
        self.setObjectName("planCard")
        self.code = code
        self.explanation = explanation
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.addWidget(QLabel(tr("<b>Código PyQGIS</b> <span style='color:%s'>— revísalo y ejecútalo si te sirve</span>")
                             % MUTED))
        if explanation:
            lay.addWidget(_selectable(QLabel(html.escape(explanation))))
        lay.addWidget(_code_label(code))
        row = QHBoxLayout()
        self.b_copy = QPushButton(tr("Copiar"))
        self.b_copy.setObjectName("cancelBtn")
        self.b_save = QPushButton(tr("Guardar .py"))
        self.b_save.setObjectName("cancelBtn")
        self.b_run = QPushButton(tr("Ejecutar"))
        self.b_run.setObjectName("runBtn")
        for b in (self.b_copy, self.b_save, self.b_run):
            b.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))
        self.b_copy.clicked.connect(self._copy)
        self.b_save.clicked.connect(self._save)
        self.b_run.clicked.connect(lambda: self.run.emit(self.code, self.explanation))
        row.addWidget(self.b_copy)
        row.addWidget(self.b_save)
        row.addStretch(1)
        row.addWidget(self.b_run)
        lay.addLayout(row)
        self.out = _selectable(QLabel())
        self.out.setObjectName("codeBox")
        self.out.setTextFormat(_enum(Qt, "TextFormat", "PlainText"))
        self.out.hide()
        lay.addWidget(self.out)
        self.b_fix = QPushButton(persona.voice(tr("Pedir a Owen que lo corrija"), _prefs.persona()))
        self.b_fix.setObjectName("suggestion")
        self.b_fix.hide()
        self.b_fix.clicked.connect(self._ask_fix)
        lay.addWidget(self.b_fix)
        self._error = ""

    def _copy(self):
        from qgis.PyQt.QtWidgets import QApplication
        QApplication.clipboard().setText(self.code)
        self.b_copy.setText(tr("✓ Copiado"))
        QTimer.singleShot(1500, lambda: self.b_copy.setText(tr("Copiar")))

    def _save(self):
        from qgis.PyQt.QtWidgets import QFileDialog
        path, _f = QFileDialog.getSaveFileName(self, tr("Guardar script"), "script_owen.py", tr("Python (*.py)"))
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.code)
            self.b_save.setText(tr("✓ Guardado"))

    def show_result(self, ok, text):
        self.out.setText(("✓ " if ok else "✕ ") + (text or ""))
        self.out.setStyleSheet("" if ok else "color:%s;" % ERROR)
        self.out.show()
        self._error = "" if ok else text
        self.b_fix.setVisible(not ok)

    def _ask_fix(self):
        self.b_fix.setEnabled(False)
        self.fix.emit(self._error)


class ModeCards(QWidget):
    """Tarjetas de modo de la bienvenida (Acciones, Ayuda, Código PyQGIS, Consulta SQL)."""

    chosen = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        from ..core.modes import CARD_ORDER, MODES
        from qgis.PyQt.QtWidgets import QGridLayout
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 6, 0, 0)
        grid.setSpacing(6)
        for i, key in enumerate(CARD_ORDER):
            m = MODES[key]
            b = QPushButton("%s  %s\n%s" % (m["icon"], m["label"], m["card"]))
            b.setObjectName("modeCard")
            b.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))
            b.setSizePolicy(_enum(QSizePolicy, "Policy", "Expanding"), _enum(QSizePolicy, "Policy", "Preferred"))
            b.setStyleSheet("QPushButton { text-align: left; }")
            b.clicked.connect(lambda _=False, k=key: self.chosen.emit(k))
            grid.addWidget(b, i // 2, i % 2)


class StepRow(QWidget):
    """«✓ Pintar entidades · 0.3 s ⌄» que se despliega para mostrar el detalle."""

    def __init__(self, label, detail, ok=True, secs=None, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.ok = ok
        self._label = label
        self._secs = secs
        self.btn = QToolButton()
        self.btn.setObjectName("stepBtn")
        self.btn.setCheckable(True)
        self.btn.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))
        self.btn.toggled.connect(self._toggle)
        self.detail = _selectable(QLabel())
        self.detail.setStyleSheet("color:%s; font-family: monospace; font-size: 11px; padding-left: 18px;" % MUTED)
        self.detail.setText(html.escape(detail or "").replace("\n", "<br>"))
        self.detail.hide()
        lay.addWidget(self.btn)
        lay.addWidget(self.detail)
        if not ok:
            self.btn.setStyleSheet("color:%s;" % ERROR)
        from qgis.PyQt.QtCore import QSize
        from . import icons
        self.btn.setIcon(icons.check_icon(ACCENT, 14) if ok else icons.close_icon(ERROR, 14))
        self.btn.setIconSize(QSize(14, 14))
        self.btn.setToolButtonStyle(_enum(Qt, "ToolButtonStyle", "ToolButtonTextBesideIcon"))
        self._refresh()

    def _refresh(self):
        secs = " · %.1f s" % self._secs if self._secs is not None and self._secs >= 0.1 else ""
        self.btn.setText(" %s%s  %s" % (self._label, secs, "▴" if self.btn.isChecked() else "▾"))

    def _toggle(self, checked):
        self.detail.setVisible(checked)
        self._refresh()


class PlanCard(QFrame):
    run = pyqtSignal()
    cancel = pyqtSignal()
    on_decide = None        # la copia del chat (ver core/chat_log.py)
    log_id = None

    def __init__(self, message, steps, parent=None):
        super().__init__(parent)
        self.setObjectName("planCard")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        title = QLabel(tr("<b>Plan propuesto</b> <span style='color:%s'>— revisa antes de aplicar</span>") % MUTED)
        lay.addWidget(title)
        if message:
            lay.addWidget(_selectable(QLabel(html.escape(message))))
        for number, step in enumerate(steps, 1):
            name = tr(STEP_LABELS.get(step.tool, step.tool))
            if step.tool == "run_pyqgis":
                warn = QLabel(tr("<b style='color:%s'>⚠ Código PyQGIS</b> — %s<br><span style='color:%s'>"
                              "No se puede deshacer automáticamente.</span>")
                              % (ERROR, html.escape(str(step.args.get("explanation", ""))), MUTED))
                warn.setWordWrap(True)
                lay.addWidget(warn)
                code = _selectable(QLabel(html.escape(str(step.args.get("code", "")))))
                code.setStyleSheet("font-family: monospace; font-size: 11px; background: palette(alternate-base);"
                                   "padding: 6px; border-radius: 6px;")
                code.setTextFormat(_enum(Qt, "TextFormat", "PlainText"))
                code.setText(str(step.args.get("code", "")))
                lay.addWidget(code)
            elif step.tool in ("create_virtual_layer", "preview_sql"):
                line = QLabel(tr("• <b>%s</b> <span style='color:%s'>%s</span>")
                              % (html.escape(name), MUTED, html.escape(str(step.args.get("name", "")))))
                line.setWordWrap(True)
                lay.addWidget(line)
                lay.addWidget(_code_label(str(step.args.get("sql", ""))))
                lay.addWidget(_copy_button(str(step.args.get("sql", "")), tr("Copiar SQL")))
            else:
                args = describe_args(step.args)
                line = QLabel("<b>%s</b>%s" % (html.escape(name), "<br><span style='color:%s; font-size:11px'>%s</span>" % (
                    MUTED, html.escape(args)) if args else ""))
                line.setWordWrap(True)
                badge = QLabel(str(number))
                badge.setObjectName("stepNumber")
                badge.setFixedSize(20, 20)
                badge.setAlignment(_enum(Qt, "AlignmentFlag", "AlignCenter"))
                pair = QHBoxLayout()
                pair.setSpacing(10)
                pair.addWidget(badge, 0, _enum(Qt, "AlignmentFlag", "AlignTop"))
                pair.addWidget(line, 1)
                lay.addLayout(pair)
        row = QHBoxLayout()
        row.addStretch(1)
        self.b_cancel = QPushButton(tr("Cancelar"))
        self.b_cancel.setObjectName("cancelBtn")
        self.b_run = QPushButton(tr("Aplicar"))
        self.b_run.setObjectName("runBtn")
        self.b_run.setDefault(True)
        self.b_cancel.clicked.connect(lambda: self._decide(False))
        self.b_run.clicked.connect(lambda: self._decide(True))
        row.addWidget(self.b_cancel)
        row.addWidget(self.b_run)
        lay.addLayout(row)
        self.state = QLabel()
        self.state.setStyleSheet("color:%s;" % MUTED)
        self.state.hide()
        lay.addWidget(self.state)

    def _decide(self, ok):
        if self.on_decide:
            self.on_decide(ok)
        self.b_run.setEnabled(False)
        self.b_cancel.setEnabled(False)
        self.b_run.hide()
        self.b_cancel.hide()
        self.state.setText(tr("Plan aprobado") if ok else tr("Plan cancelado"))
        self.state.show()
        (self.run if ok else self.cancel).emit()


class GeoAICard(QFrame):
    """Tarjeta de bienvenida: instala con un botón los modelos de IA geoespacial y las bibliotecas que usan
    (onnxruntime, pymupdf para cartas en PDF, rapidocr para leer leyendas)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("planCard")
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 10, 12, 10)
        v.setSpacing(6)
        title = QLabel(tr("<b>Modelos de IA geoespacial</b>"))
        self.info = QLabel(tr("Detecta árboles, autos, barcos y más, delimita edificios o caminos en tus imágenes y "
                           "convierte cartas en PDF a capas. Se instala una sola vez (unos 700 MB) y funciona sin "
                           "internet."))
        self.info.setWordWrap(True)
        self.info.setStyleSheet("color:%s;" % MUTED)
        self.btn = QPushButton(tr("Instalar modelos de IA geoespacial"))
        self.btn.setObjectName("runBtn")
        self.btn.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))
        self.btn.clicked.connect(self._start)
        self.bar = QProgressBar()
        self.bar.setTextVisible(True)
        self.bar.hide()
        v.addWidget(title)
        v.addWidget(self.info)
        v.addWidget(self.btn)
        v.addWidget(self.bar)
        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._poll)
        if self._running():
            self._show_progress()

    @staticmethod
    def _missing():
        from ..core import geoai_models as gm
        have = gm.installed()
        return [k for k in gm.CATALOG if k not in have and k not in gm.EXPERIMENTAL]

    def needed(self):
        from ..core import geoai_models as gm
        try:
            return bool(self._missing()) or bool(gm.missing_packages()) or self._running()
        except Exception:  # noqa: BLE001
            return False

    @staticmethod
    def _running():
        from .setup_dialog import _AI_STATE
        return _AI_STATE.get("task") is not None and not _AI_STATE.get("done")

    def _start(self):
        from .setup_dialog import start_ai_download
        start_ai_download(self._missing())
        self._show_progress()

    def _show_progress(self):
        self.btn.hide()
        self.bar.show()
        self.bar.setValue(0)
        self.info.setText(tr("Descargando en segundo plano: puedes seguir trabajando. Primero se busca en el respaldo "
                          "de Owen y, si no está, en el sitio original de cada modelo."))
        self._timer.start()

    def _poll(self):
        from .setup_dialog import _AI_STATE
        task = _AI_STATE.get("task")
        if _AI_STATE.get("done"):
            self._timer.stop()
            from ..core import geoai_models as gm
            if self._missing() or gm.missing_packages():
                self.bar.hide()
                self.btn.setText(tr("Reintentar la descarga"))
                self.btn.show()
                self.info.setText(tr("Algunos modelos no se pudieron descargar. Revisa tu conexión y reintenta."))
            else:
                self.bar.hide()
                self.info.setText(tr("✓ Listo: ya puedes pedir, por ejemplo, «detecta los edificios en la ortofoto»."))
            return
        try:
            self.bar.setValue(int(task.progress()))
            self.bar.setFormat("%s… %%p%%" % (task.label or "preparando"))
        except (RuntimeError, AttributeError):
            pass


def model_version(model_id):
    """«owen-1.7b-v8» → «v8» (el nombre corto que se le dice al usuario)."""
    import re
    m = re.search(r"(?:^|[-_])(v\d+(?:\.\d+)?)(?:$|[-_])", str(model_id or ""))
    return m.group(1) if m else str(model_id or "")


def _x_text(text):
    try:
        from ..core import i18n
        return i18n.translate_text(text, i18n.lang())
    except Exception:  # noqa: BLE001
        return text


class StartCard(QFrame):
    """Primera vez: instala el modelo de Owen (y, si se marca, los de IA geoespacial) desde el propio chat, sin abrir
    otra ventana. Muestra el avance ahí mismo; si se cierra con «Ahora no», vuelve a aparecer la próxima vez."""

    installed = pyqtSignal()
    closed = False                   # «Ahora no» o ya instalado
    downloading = False              # una tarjeta está bajando el modelo: no ofrecer otra
    dismissed_session = False        # «Ahora no»: no volver a mostrarla hasta reiniciar QGIS

    def __init__(self, parent=None, update=None):
        super().__init__(parent)
        from ..core import settings
        self.setObjectName("planCard")
        self.installer = settings.installer()
        self.who = settings.persona(self.installer)
        self.model_id = settings.model_id(self.installer)
        if update is None:                 # ya había un modelo anterior: es una actualización, no la primera vez
            try:
                update = self.installer.update_pending(self.who.key)
            except Exception:  # noqa: BLE001
                update = False
        self.update = bool(update)
        try:
            size = float(self.installer.model(self.model_id).get("size_gb") or 1.1)
        except Exception:  # noqa: BLE001
            size = 1.1
        self.size_gb = size
        self._worker = None
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(8)
        if self.update:
            title = QLabel(self._voice(tr("<span style='font-size:14px'><b>Hay un modelo nuevo de Owen: %s</b></span>"))
                           % html.escape(model_version(self.model_id)))
            info = (tr("Descárgalo desde aquí (%.1f GB) con el botón de abajo; no hace falta ir a Configuración.")
                    % size) + " " + self._voice(tr("Mientras se descarga sigues usando el modelo actual. Al terminar, Owen "
                                                   "cambia al nuevo y borra el anterior."))
        else:
            title = QLabel(self._voice(
                tr("<span style='font-size:14px'><b>Para empezar, instala el cerebro de Owen</b></span>")))
            info = (tr("Es un modelo abierto de %.1f GB que se descarga una sola vez.") % size) + " " + \
                self._voice(tr("Después Owen funciona sin Internet y tus datos no salen de tu computadora."))
        title.setWordWrap(True)
        self.info = QLabel(info)
        desc = (self.installer.model(self.model_id).get("desc") or "") if self.update else ""
        self.info.setWordWrap(True)
        self.info.setStyleSheet("color:%s;" % MUTED)
        from qgis.PyQt.QtWidgets import QCheckBox
        self.chk_ai = QCheckBox()          # el texto va en una etiqueta aparte para que se parta en líneas
        ai_text = QLabel(tr("También los modelos de IA geoespacial (opcional, unos 700 MB): detectar edificios, "
                            "árboles o barcos y convertir cartas en PDF a capas."))
        ai_text.setWordWrap(True)
        ai_text.mousePressEvent = lambda _e: self.chk_ai.toggle() if self.chk_ai.isEnabled() else None
        self.ai_row = QWidget()
        ar = QHBoxLayout(self.ai_row)
        ar.setContentsMargins(0, 0, 0, 0)
        ar.addWidget(self.chk_ai, 0, _enum(Qt, "AlignmentFlag", "AlignTop"))
        ar.addWidget(ai_text, 1)
        self.ai_row.setVisible(GeoAICard().needed() and not self.update)
        self.desc = QLabel(_x_text(desc))
        self.desc.setWordWrap(True)
        self.desc.setStyleSheet("font-size:11px;")
        self.desc.setVisible(bool(desc))
        row = QHBoxLayout()
        self.btn = QPushButton(tr("Descargar el modelo nuevo") if self.update else tr("Instalar"))
        self.btn.setObjectName("runBtn")
        self.btn.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))
        self.btn.clicked.connect(self._start)
        self.btn_later = QPushButton(tr("Ahora no"))
        self.btn_later.setFlat(True)
        self.btn_later.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))
        self.btn_later.setStyleSheet("color:%s; border:none; text-decoration: underline;" % MUTED)
        self.btn_later.clicked.connect(self._later)
        self.btn_cancel = QPushButton(tr("Cancelar"))
        self.btn_cancel.clicked.connect(self._cancel)
        self.btn_cancel.hide()
        row.addWidget(self.btn)
        row.addWidget(self.btn_cancel)
        row.addStretch(1)
        row.addWidget(self.btn_later)
        self.bar = QProgressBar()
        self.bar.setTextVisible(True)
        self.bar.hide()
        self.note = QLabel(tr("También puedes hacerlo después en Configuración › Modelo.") if self.update
                           else self._voice(tr("Sin el modelo, Owen sólo entiende órdenes comunes (reglas).")))
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color:%s; font-size:11px;" % MUTED)
        for wdg in (title, self.info, self.desc, self.ai_row):
            v.addWidget(wdg)
        v.addLayout(row)
        v.addWidget(self.bar)
        v.addWidget(self.note)

    def _voice(self, text):
        return persona.voice(text, self.who)

    def _with_ai(self):
        return self.chk_ai.isChecked() and not self.ai_row.isHidden()

    @staticmethod
    def needed():
        """Se muestra si Owen usa el modelo local y todavía falta el motor o el modelo."""
        from ..core import settings
        if StartCard.dismissed_session or StartCard.downloading:
            return False
        try:
            if settings.mode() != settings.MODE_LOCAL:
                return False
            inst = settings.installer()
            return not (inst.runtime_installed() and inst.model_installed(settings.model_id(inst)))
        except Exception:  # noqa: BLE001
            return False

    def _later(self):
        from ..core import settings
        StartCard.dismissed_session = True
        if not self.update:
            settings.set_("first_run_done", "true")
        self.closed = True
        self.hide()

    def _start(self):
        from ..core import settings
        from ..installer.system import free_disk_gb
        from .workers import InstallWorker
        need = self.size_gb * 1.2 + 0.2 + (0.8 if self._with_ai() else 0)
        free = free_disk_gb(settings.data_dir())
        if free is not None and free < need:
            self._error(tr("No hay espacio suficiente: se necesitan unos %.1f GB y hay %.1f GB.") % (need, free))
            return
        self.btn.hide()
        self.btn_later.hide()
        self.chk_ai.setEnabled(False)
        self.btn_cancel.show()
        self.bar.show()
        self.bar.setRange(0, 0)
        self.note.setText(tr("Puedes seguir usando QGIS mientras se descarga."))
        StartCard.downloading = True
        self._worker = InstallWorker(self.installer, self.model_id, self)
        self._worker.progress.connect(self._progress)
        self._worker.finished_ok.connect(self._done)
        self._worker.failed.connect(self._error)
        self._worker.start()

    def _progress(self, label, done, total):
        if total > 0:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(1000 * done / total))
            self.bar.setFormat(tr("%s — %.0f / %.0f MB") % (label, done / 1e6, total / 1e6))
        else:
            self.bar.setRange(0, 0)
            self.bar.setFormat(label)

    def _cancel(self):
        if self._worker is not None:
            self._worker.cancel()

    def _reset_buttons(self):
        StartCard.downloading = False
        self._worker = None
        self.btn_cancel.hide()
        self.bar.hide()
        self.btn.show()
        self.btn_later.show()
        self.chk_ai.setEnabled(True)

    def _error(self, message):
        self._reset_buttons()
        self.btn.setText(tr("Reintentar"))
        self.note.setText("<span style='color:%s'>%s</span>" % (ERROR, html.escape(str(message))))

    def _done(self):
        from ..core import settings
        self._reset_buttons()
        if settings.OFFICIAL_ONLY:
            try:
                from ..providers.llamacpp import SERVER
                SERVER.stop()
                self.installer.remove_others(self.model_id)
            except Exception:  # noqa: BLE001
                pass
        settings.set_("model_id", self.model_id)
        settings.set_("first_run_done", "true")
        extra = ""
        if self._with_ai():
            from .setup_dialog import start_ai_download
            start_ai_download(GeoAICard._missing())
            extra = " " + tr("Los modelos de IA geoespacial se siguen descargando en segundo plano.")
        self.btn.hide()
        self.btn_later.hide()
        self.ai_row.hide()
        self.desc.hide()
        if self.update:
            self.info.setText(self._voice(tr("¡Listo! Owen ya usa el modelo nuevo (%s).")) % model_version(self.model_id))
        else:
            self.info.setText(self._voice(tr("¡Listo! Owen ya funciona sin Internet.")) + extra)
        self.note.hide()
        self.closed = True
        self.installed.emit()
        QTimer.singleShot(6000, self.hide)


class _BubbleLabel(QLabel):
    """Texto de la burbuja del usuario: tan ancha como el mensaje, hasta 4/5 del panel (QLabel con renglones
    automáticos pide un ancho cuadrado y partía los mensajes en columnas angostas)."""

    def __init__(self, view):
        super().__init__()
        self._view = view

    def sizeHint(self):  # noqa: N802
        from qgis.PyQt.QtCore import QSize
        metrics = self.fontMetrics()
        natural = max(metrics.horizontalAdvance(line) for line in (self.text().split("\n") or [""])) + 4
        width = min(natural, max(120, int(self._view.viewport().width() * 0.8) - 26))
        return QSize(width, self.heightForWidth(width))


class ChatView(QScrollArea):
    suggestion = pyqtSignal(str)
    feedback = pyqtSignal(bool)
    speak = pyqtSignal(str)          # 🔊 leer una respuesta
    mode_chosen = pyqtSignal(str)    # tarjeta de modo
    model_installed = pyqtSignal()   # la tarjeta de inicio terminó de instalar el modelo
    explain_error = pyqtSignal(str)  # «¿Por qué falló?» en un paso

    SUGGESTIONS = [tr("¿Qué capas hay en el proyecto?"), tr("Pinta México de verde"),
                   tr("Colorea los estados por región"), tr("Crea un layout carta con título, leyenda, escala y norte"),
                   tr("Haz un buffer de 500 m a las escuelas"), tr("¿Cuáles son los 5 municipios más poblados?"),
                   tr("Calcula el área en km² de cada municipio")]

    LAYOUT_SUGGESTIONS = [tr("Pon la hoja tamaño carta horizontal"), tr("Agrega título, leyenda, escala y norte"),
                          tr("Ponle guías a 5 mm de todos los bordes"), tr("Exporta el layout a PDF")]

    def __init__(self, parent=None, suggestions=None):
        super().__init__(parent)
        self._in_designer = bool(suggestions)       # vive en la ventana de un layout: sin tarjetas de instalación
        if suggestions:
            self.SUGGESTIONS = suggestions
        self.setObjectName("owenChat")
        self.setWidgetResizable(True)
        self.setFrameShape(_enum(QFrame, "Shape", "NoFrame"))
        self.setHorizontalScrollBarPolicy(_enum(Qt, "ScrollBarPolicy", "ScrollBarAlwaysOff"))
        inner = QWidget()
        inner.setObjectName("owenChatInner")
        # El contenido siempre mide lo que mide el panel: sin esto, un renglón que no se puede partir (una ruta larga)
        # hacía el chat más ancho que el panel, sin barra horizontal, y se cortaba por los lados.
        inner.setSizePolicy(_enum(QSizePolicy, "Policy", "Ignored"), _enum(QSizePolicy, "Policy", "Preferred"))
        self.box = QVBoxLayout(inner)
        self.box.setSizeConstraint(_enum(QLayout, "SizeConstraint", "SetNoConstraint"))
        self.box.setContentsMargins(12, 10, 12, 10)
        self.box.setSpacing(8)
        self.box.addStretch(1)
        self.setWidget(inner)
        self._thinking = None
        self._dots = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self.who = _prefs.persona()
        self._texts = []
        self.log = ChatLog()        # lo mismo que se ve aquí, en datos: lo lee QField
        self.show_welcome()

    def _tell(self, kind, text="", **data):
        """Anota en la copia del chat lo que se acaba de mostrar, sin carpetas del equipo."""
        from ..core.remote_full import clean
        if text and kind != "user":
            rich = kind in ("owen", "lesson")
            text = clean(text, 6000, markdown=rich, translate=False)
            if rich:
                text = _escape_tags(text).replace("![", "[")
        return self.log.add(kind, text=text, **data)

    # ------------------------------------------------------------ básico
    def _add(self, widget, stretch=0):
        self.box.insertWidget(self.box.count() - 1, widget, stretch)
        QTimer.singleShot(30, self._scroll_bottom)
        return widget

    def _scroll_bottom(self):
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())

    def clear(self):
        self.stop_thinking()
        keep = []
        while self.box.count() > 1:
            item = self.box.takeAt(0)
            w = item.widget()
            if w is not None and getattr(w, "_worker", None) is not None:
                keep.append(w)              # una descarga del modelo en curso no se corta con «conversación nueva»
            elif w is not None:
                w.deleteLater()
        for w in keep:
            self.box.insertWidget(self.box.count() - 1, w)
        if getattr(self, "update_card", None) is not None and self.update_card not in keep:
            self.update_card = None
        self._texts = []
        self.log.clear()

    def text(self):
        return "\n".join(self._texts)

    # ------------------------------------------------------------ mensajes
    def show_welcome(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 12, 0, 12)
        lay.setSpacing(6)
        lay.addStretch(1)
        heading = self._heading_text()
        center = _enum(Qt, "AlignmentFlag", "AlignHCenter")
        title = self._heading = QLabel(heading)
        title.setStyleSheet("font-size: 18px; font-weight: 600;")
        sub = QLabel(tr("Te muestro cada cambio antes de aplicarlo."))
        sub.setStyleSheet("color:%s;" % MUTED)
        for label in (title, sub):
            label.setWordWrap(True)
            label.setAlignment(center)
        from ..core import settings as _settings
        from .mascot import mascot, welcome_size
        self.welcome_owl = mascot(self.who, welcome_size(self.who), lively=_settings.mascot_enabled())
        lay.addWidget(self.welcome_owl, 0, center)
        lay.addSpacing(8)
        lay.addWidget(title)
        lay.addWidget(sub)
        if not self._in_designer and StartCard.needed():
            lay.addSpacing(10)
            self.start_card = StartCard()
            self.start_card.installed.connect(self.model_installed.emit)
            lay.addWidget(self.start_card)
        if not self._in_designer and not _settings.SIMPLE_UI:
            cards = ModeCards()
            cards.chosen.connect(self.mode_chosen.emit)
            lay.addWidget(cards)
            card = GeoAICard()
            if card.needed():
                lay.addSpacing(10)
                lay.addWidget(card)
        lay.addStretch(1)
        self._welcome = self._add(w, 100)       # ocupa el alto libre para que el saludo quede centrado
        if callable(getattr(self, "on_empty", None)):
            self.on_empty(True)

    def _heading_text(self):
        return (tr("¿Qué quieres hacer en este layout?") if self.SUGGESTIONS is self.LAYOUT_SUGGESTIONS
                else tr("¿Qué quieres hacer hoy?"))

    def set_layout_mode(self, on):
        """El panel pasó de un mapa a un layout o al revés: cambia el saludo, sin tocar la conversación."""
        self.SUGGESTIONS = self.LAYOUT_SUGGESTIONS if on else type(self).SUGGESTIONS
        if getattr(self, "_welcome", None) is not None:
            self._heading.setText(self._heading_text())

    def set_persona(self, who):
        """Cambió con quién se habla: el saludo lleva su dibujo y lo que sigue, su nombre."""
        if who == self.who:
            return
        self.who = who
        old = getattr(self, "welcome_owl", None)
        if old is not None:
            from ..core import settings
            from .mascot import mascot, welcome_size
            self.welcome_owl = mascot(who, welcome_size(who), lively=settings.mascot_enabled())
            old.parentWidget().layout().replaceWidget(old, self.welcome_owl)
            old.hide()
            old.deleteLater()

    def add_model_update(self):
        """Avisa en el propio chat que hay un modelo nuevo, con el botón para bajarlo (una tarjeta a la vez)."""
        if StartCard.downloading:           # ya se está bajando desde otra tarjeta
            return None
        cards = [getattr(self, "update_card", None)]
        if getattr(self, "_welcome", None) is not None:      # la bienvenida sigue a la vista con su tarjeta
            cards.insert(0, getattr(self, "start_card", None))
        for card in cards:
            try:
                if card is not None and not card.closed:    # ya hay una tarjeta a la vista (o descargando)
                    return card
            except RuntimeError:            # se borró con una conversación nueva
                pass
        self.update_card = StartCard(update=True)
        self.update_card.installed.connect(self.model_installed.emit)
        self._add(self.update_card)
        self._scroll_bottom()
        return self.update_card

    def _hide_welcome(self):
        if getattr(self, "_welcome", None) is not None and callable(getattr(self, "on_empty", None)):
            self.on_empty(False)
        self.welcome_owl = None
        if getattr(self, "_welcome", None) is not None:
            self._welcome.hide()
            self._welcome = None

    def _x(self, text):
        """Mensajes de herramientas y reglas (en español) traducidos al idioma del usuario, si se conocen."""
        from ..core import i18n
        return persona.voice(i18n.translate_text(text, getattr(self, "reply_lang", None) or i18n.lang()), self.who)

    def add_user(self, text):
        self._hide_welcome()
        self._texts.append(tr("Tú: ") + text)
        self._tell("user", text)
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(24, 4, 0, 4)
        h.addStretch(1)
        bubble = QFrame()
        bubble.setObjectName("userBubble")
        bl = QVBoxLayout(bubble)
        bl.setContentsMargins(12, 8, 12, 8)
        label = _selectable(_BubbleLabel(self))
        label.setObjectName("userText")
        label.setTextFormat(_enum(Qt, "TextFormat", "PlainText"))
        label.setText(_breakable(text))
        bl.addWidget(label)
        bubble.setSizePolicy(_enum(QSizePolicy, "Policy", "Maximum"), _enum(QSizePolicy, "Policy", "Preferred"))
        h.addWidget(bubble)
        return self._add(row)

    def add_assistant(self, text, feedback=True):
        text = self._x(text)
        self._texts.append(persona.voice(tr("Owen: "), self.who) + text)
        self._tell("owen", text)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(2)
        label = _selectable(QLabel())
        label.setObjectName("assistantText")
        _markdown(label, text)
        label.setOpenExternalLinks(True)
        lay.addWidget(label)
        if feedback:
            from qgis.PyQt.QtCore import QSize
            from . import icons
            ink, hot = T["text_secondary"], T["text_primary"]
            row = QHBoxLayout()
            row.setSpacing(2)

            def act(icon, tip):
                b = QToolButton()
                b.setObjectName("actBtn")
                b.setIcon(icon)
                b.setIconSize(QSize(15, 15))
                b.setToolTip(tip)
                b.setAutoRaise(True)
                b.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))
                row.addWidget(b)
                return b
            for icon, good, tip in ((icons.thumbs_up_icon(ink, 15, hot), True, tr("Respuesta útil")),
                                    (icons.thumbs_down_icon(ink, 15, hot), False,
                                     tr("Salió mal: guardarlo para mejorar"))):
                b = act(icon, tip)
                b.clicked.connect(lambda _=False, g=good, r=row, btn=b: self._feedback(g, r, btn))
            sp = act(icons.speaker_icon(ink, 15, hot), tr("Leer en voz alta (clic otra vez para detener)"))
            sp.clicked.connect(lambda _=False, t=text: self.speak.emit(t))
            cp = act(icons.copy_icon(ink, 15, hot), tr("Copiar la respuesta"))

            def _copy(_=False, t=text, btn=cp):
                from qgis.PyQt.QtWidgets import QApplication
                QApplication.clipboard().setText(t)
                btn.setIcon(icons.check_icon(T["accent"], 15))
                btn.setToolTip(tr("Copiado"))
                QTimer.singleShot(1600, lambda: (btn.setIcon(icons.copy_icon(ink, 15, hot)),
                                                 btn.setToolTip(tr("Copiar la respuesta"))))
            cp.clicked.connect(_copy)
            row.addStretch(1)
            lay.addLayout(row)
        return self._add(w)

    def add_options(self, options):
        """Botones con las interpretaciones de una pregunta aclaratoria: al pulsar uno se envía como petición."""
        self._tell("options", options=list(options))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 4)
        lay.setSpacing(4)
        buttons = []
        for text in options:
            b = QPushButton(text)
            b.setObjectName("suggestion")
            b.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))
            buttons.append(b)
            lay.addWidget(b)

        def pick(t):
            for btn in buttons:
                btn.setEnabled(False)
            self.suggestion.emit(t)
        for b, text in zip(buttons, options):
            b.clicked.connect(lambda _=False, t=text: pick(t))
        return self._add(w)

    def _feedback(self, good, row, chosen=None):
        from . import icons
        for i in range(row.count()):
            widget = row.itemAt(i).widget()
            if widget is not None and widget.objectName() == "actBtn" and i < 2:
                widget.setEnabled(False)
        if chosen is not None:          # la elegida queda marcada en el color de acento
            maker = icons.thumbs_up_icon if good else icons.thumbs_down_icon
            ink = T["accent"] if good else T["danger"]
            from qgis.PyQt.QtGui import QIcon
            ic = maker(ink, 15)
            pix = ic.pixmap(15, 15)
            mode = getattr(getattr(QIcon, "Mode", QIcon), "Disabled")
            ic.addPixmap(pix, mode)
            chosen.setIcon(ic)
        self.feedback.emit(good)

    def add_narration(self, text):
        """Texto intermedio del asistente («Busco Jalisco en las capas…»)."""
        if not text:
            return None
        text = self._x(text)
        self._texts.append(text)
        self._tell("text", text)
        label = _selectable(QLabel())
        label.setTextFormat(_enum(Qt, "TextFormat", "PlainText"))
        label.setText(_breakable(text))
        label.setStyleSheet("color: palette(text);")
        return self._add(label)

    def add_quality(self, checks, warnings):
        """Resultados de controles reales. Los textos dinámicos se pintan como texto plano."""
        box = QFrame()
        box.setObjectName("qualityCard")
        accent = "#c28920" if warnings else T["accent"]
        box.setStyleSheet("#qualityCard { background: %s; border: 1px solid %s; border-left: 4px solid %s;"
                          "border-radius: 8px; }" % (T["bg_surface"], T["border_subtle"], accent))
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 11, 12, 12)
        lay.setSpacing(7)
        title = tr("Resultado para revisar") if warnings else tr("Comprobación de la salida")
        for text, bold in ((title, True), ("\n".join(checks), False), (warnings, True)):
            if not text:
                continue
            label = _selectable(QLabel())
            label.setTextFormat(_enum(Qt, "TextFormat", "PlainText"))
            translated = self._x(text)
            label.setText(_breakable(translated))
            label.setStyleSheet("background: transparent; border: none; font-weight: %s;" % ("600" if bold else "400"))
            self._texts.append(translated)
            lay.addWidget(label)
        self._tell("note", "\n".join(self._x(t) for t in (title, "\n".join(checks), warnings) if t))
        return self._add(box)

    def add_lesson(self, text):
        """Modo clase: explicación de un paso o guía para hacerlo a mano (ya viene en el idioma del usuario)."""
        if not text:
            return None
        self._texts.append(text)
        self._tell("lesson", text)
        box = QFrame()
        box.setObjectName("lessonCard")
        box.setStyleSheet("#lessonCard { background: %s; border: 1px solid %s; border-left: 3px solid %s; "
                          "border-radius: 8px; }" % (T["bg_surface"], T["border_subtle"], T["accent"]))
        lay = QVBoxLayout(box)
        lay.setContentsMargins(10, 6, 10, 6)
        label = _selectable(QLabel())
        label.setObjectName("assistantText")
        _markdown(label, "🎓 " + text)
        label.setStyleSheet("background: transparent; border: none;")
        lay.addWidget(label)
        return self._add(box)

    def add_step(self, tool, detail, ok=True, secs=None):
        label = tr(STEP_LABELS.get(tool, tool))
        detail = self._x(detail) if detail else detail
        self._texts.append("%s %s: %s" % ("✓" if ok else "✕", tool, detail or ""))
        self._tell("step", detail or "", title=label, ok=bool(ok))
        row = self._add(StepRow(label, detail, ok, secs))
        if not ok:
            b = QPushButton(persona.voice(tr("¿Por qué falló? Pregúntale a Owen"), self.who))
            b.setObjectName("suggestion")
            b.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))

            def ask(_=False, t="%s: %s" % (label, detail or "")):
                b.setEnabled(False)
                self.explain_error.emit(t)
            b.clicked.connect(ask)
            self._add(b)
        return row

    def add_image(self, path, max_width=360):
        """Imagen en el chat (gráficas); clic para abrirla."""
        from qgis.PyQt.QtGui import QPixmap
        pix = QPixmap(path)
        if pix.isNull():
            return None
        label = QLabel()
        smooth = getattr(Qt, "SmoothTransformation", None) or Qt.TransformationMode.SmoothTransformation
        label.setPixmap(pix.scaledToWidth(min(max_width, pix.width()), smooth))
        label.setToolTip(tr("Clic para abrir: %s") % path)
        label.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))

        def open_it(_e=None, p=path):
            from qgis.PyQt.QtCore import QUrl
            from qgis.PyQt.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))
        label.mousePressEvent = open_it
        self._texts.append(tr("Imagen: %s") % path)
        self._tell("image", _path=path)
        return self._add(label)

    def add_code(self, code, explanation):
        self._texts.append(tr("Código: %s") % explanation)
        self._tell("note", tr("Código listo para revisar en QGIS: %s") % explanation)
        return self._add(CodeCard(code, explanation))

    def add_note(self, text, error=False):
        text = self._x(text)
        self._texts.append(text)
        self._tell("error" if error else "note", text)
        label = _selectable(QLabel())
        label.setTextFormat(_enum(Qt, "TextFormat", "PlainText"))
        label.setText(_breakable(text))
        label.setStyleSheet("color:%s; font-size: 11px;" % (ERROR if error else MUTED))
        return self._add(label)

    def add_plan(self, message, steps, desk=False):
        """`desk`: el plan sólo se puede aceptar aquí, no desde el teléfono."""
        message = self._x(message)
        self._texts.append(tr("Plan: %s %s") % (message, " ".join(s.tool for s in steps)))
        from ..core.remote_full import clean
        card = PlanCard(message, steps)
        entry = card.log_id = self._tell("plan", message, desk=desk, done="", steps=[
            {"title": step_title(s.tool, s.args), "detail": clean(describe_args(s.args, 300), 320, translate=False)}
            for s in steps])
        card.on_decide = lambda ok: self.log.update(entry, done="yes" if ok else "no")
        return self._add(card)

    # ------------------------------------------------------------ pensando
    def start_thinking(self, text=tr("Pensando")):
        self.stop_thinking()
        self._thinking_text = text
        self._thinking = QLabel()
        self._thinking.setStyleSheet("color:%s;" % MUTED)
        self._dots = 0
        self._tick()
        self._add(self._thinking)
        self._timer.start(400)

    def set_thinking_text(self, text):
        """Cambia el texto del indicador «pensando» (progreso de un paso largo)."""
        self._thinking_text = text
        if self._thinking is not None:
            self._thinking.setText("✦ %s%s" % (text, "." * self._dots))

    def _tick(self):
        if self._thinking is not None:
            self._dots = (self._dots + 1) % 4
            self._thinking.setText("✦ %s%s" % (self._thinking_text, "." * self._dots))

    def stop_thinking(self):
        self._timer.stop()
        if self._thinking is not None:
            self._thinking.hide()
            self._thinking.deleteLater()
            self._thinking = None
