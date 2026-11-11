"""Componentes visuales del chat: burbujas, pasos plegables, tarjeta de plan y sugerencias.

Usa colores de la paleta de QGIS (palette(...)) para verse bien con tema claro y oscuro.
"""

import html
import json

from qgis.PyQt.QtCore import Qt, QTimer, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

ACCENT = "#0f766e"
MUTED = "#6b7280"
ERROR = "#c62828"

STEP_LABELS = {
    "list_layers": "Consultar capas", "inspect_layer": "Inspeccionar capa", "find_features": "Buscar en las capas",
    "sample_distinct_values": "Leer valores de un campo", "field_statistics": "Calcular estadísticas",
    "zoom_to_features": "Acercar el mapa", "zoom_to_layer": "Acercar a la capa", "select_features": "Seleccionar",
    "set_layer_visibility": "Cambiar visibilidad", "color_features": "Pintar entidades",
    "set_layer_color": "Cambiar color de la capa", "set_layer_style": "Cambiar estilo",
    "set_categorized_style": "Simbología categorizada", "set_graduated_style": "Simbología graduada",
    "set_labels": "Etiquetas", "set_layer_opacity": "Opacidad", "set_raster_style": "Estilo ráster",
    "list_color_ramps": "Rampas de color", "rename_layer": "Renombrar capa", "remove_layer": "Quitar capa",
    "add_layer_from_file": "Cargar capa", "add_basemap": "Mapa base", "set_project_crs": "SRC del proyecto",
    "set_project_title": "Título del proyecto", "set_layer_filter": "Filtrar capa", "clear_layer_filter": "Quitar filtro",
    "extract_to_new_layer": "Crear capa nueva", "list_layouts": "Consultar layouts", "create_layout": "Crear layout",
    "rename_layout": "Renombrar layout", "duplicate_layout": "Duplicar layout", "delete_layout": "Eliminar layout",
    "open_layout": "Abrir layout", "set_layout_page_size": "Tamaño de hoja", "add_layout_guides": "Líneas guía",
    "list_layout_items": "Elementos del layout", "add_layout_map": "Añadir mapa", "set_layout_map": "Ajustar mapa",
    "add_layout_label": "Añadir texto", "set_layout_label_text": "Cambiar texto", "add_layout_legend": "Añadir leyenda",
    "add_layout_scalebar": "Añadir escala", "add_layout_north_arrow": "Añadir norte", "add_layout_picture": "Añadir imagen",
    "add_map_grid": "Cuadrícula", "move_layout_item": "Mover elemento", "remove_layout_item": "Quitar elemento",
    "export_layout": "Exportar layout", "search_algorithms": "Buscar algoritmo", "describe_algorithm": "Revisar algoritmo",
    "run_processing": "Ejecutar geoproceso", "run_pyqgis": "Ejecutar código PyQGIS", "describe_tools": "Consultar herramientas",
    "undo_last_change": "Deshacer",
}

STYLE = """
#copilotoBody, #copilotoChat, #copilotoChatInner { background: palette(base); }
QLabel#assistantText { color: palette(text); }
QFrame#userBubble { background: palette(alternate-base); border-radius: 14px; }
QFrame#planCard { border: 1px solid palette(mid); border-radius: 12px; background: palette(base); }
QFrame#inputBox { border: 1px solid palette(mid); border-radius: 16px; background: palette(base); }
QPlainTextEdit#chatInput { border: none; background: transparent; }
QToolButton#sendBtn { background: %(accent)s; color: white; border: none; border-radius: 15px;
                      min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px; font-weight: bold; }
QToolButton#sendBtn:hover { background: #115e59; }
QToolButton#iconBtn { border: none; padding: 3px; border-radius: 6px; }
QToolButton#iconBtn:hover { background: palette(alternate-base); }
QToolButton#stepBtn { border: none; text-align: left; color: %(muted)s; padding: 1px 0; }
QToolButton#stepBtn:hover { color: palette(text); }
QToolButton#chipBtn { border: 1px solid palette(mid); border-radius: 12px; padding: 3px 10px; color: %(muted)s; }
QToolButton#chipBtn:hover { color: palette(text); }
QPushButton#suggestion { border: 1px solid palette(mid); border-radius: 12px; padding: 7px 10px; text-align: left; }
QPushButton#suggestion:hover { background: palette(alternate-base); }
QPushButton#runBtn { background: %(accent)s; color: white; border: none; border-radius: 8px; padding: 5px 14px; }
QPushButton#runBtn:disabled { background: palette(mid); }
QPushButton#cancelBtn { border: 1px solid palette(mid); border-radius: 8px; padding: 5px 14px; }
""" % {"accent": ACCENT, "muted": MUTED}


def _enum(owner, scoped, name):
    value = getattr(owner, name, None)
    return value if value is not None else getattr(getattr(owner, scoped), name)


def _selectable(label):
    label.setTextInteractionFlags(_enum(Qt, "TextInteractionFlag", "TextSelectableByMouse"))
    label.setWordWrap(True)
    return label


def _markdown(label, text):
    fmt = getattr(Qt, "MarkdownText", None)
    if fmt is None:
        fmt = getattr(getattr(Qt, "TextFormat", Qt), "MarkdownText", None)
    if fmt is not None:
        label.setTextFormat(fmt)
        label.setText(text)
    else:
        label.setText(html.escape(text).replace("\n", "<br>"))


ARG_LABELS = {
    "layer": "capa", "field": "campo", "values": "valores", "expression": "expresión", "color": "color",
    "new_name": "nuevo nombre", "name": "nombre", "size": "tamaño", "orientation": "orientación",
    "offsets_mm": "guías (mm)", "edges": "bordes", "text": "texto", "format": "formato", "scale": "escala",
    "algorithm": "algoritmo", "parameters": "parámetros", "output_name": "resultado", "opacity": "opacidad",
    "fill_color": "relleno", "stroke_color": "borde", "stroke_width": "grosor", "classes": "clases",
    "method": "método", "ramp": "rampa", "visible": "visible", "enabled": "activar", "crs": "SRC",
    "query": "búsqueda", "path": "ruta", "position": "posición", "item": "elemento", "title": "título",
}
_LAYER_NAME = [lambda ref: None]


def set_layer_name_resolver(func):
    """El panel registra cómo convertir ids de capa en nombres legibles."""
    _LAYER_NAME[0] = func


def _value(key, v):
    if key in ("layer", "INPUT", "OVERLAY", "POLYGONS", "POINTS") and isinstance(v, str):
        return _LAYER_NAME[0](v) or v
    if isinstance(v, bool):
        return "sí" if v else "no"
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    if isinstance(v, dict):
        return ", ".join("%s=%s" % (k, _value(k, x)) for k, x in v.items())
    return str(v)


def step_title(tool, args=None):
    """Nombre corto de un paso para el progreso («Ejecutar geoproceso: native:slope»)."""
    label = STEP_LABELS.get(tool, tool)
    alg = (args or {}).get("algorithm") if tool == "run_processing" else None
    return "%s: %s" % (label, alg) if alg else label


def describe_args(args, limit=160):
    parts = ["%s: %s" % (ARG_LABELS.get(k, k), _value(k, v)) for k, v in args.items()
             if k not in ("code", "item_id")]
    text = " · ".join(parts)
    return text if len(text) <= limit else text[:limit] + "…"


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
        self._refresh()

    def _refresh(self):
        mark = "✓" if self.ok else "✕"
        secs = " · %.1f s" % self._secs if self._secs is not None and self._secs >= 0.1 else ""
        arrow = "⌃" if self.btn.isChecked() else "⌄"
        self.btn.setText("%s  %s%s  %s" % (mark, self._label, secs, arrow))

    def _toggle(self, checked):
        self.detail.setVisible(checked)
        self._refresh()


class PlanCard(QFrame):
    run = pyqtSignal()
    cancel = pyqtSignal()

    def __init__(self, message, steps, parent=None):
        super().__init__(parent)
        self.setObjectName("planCard")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        title = QLabel("<b>Plan propuesto</b> <span style='color:%s'>— revisa antes de aplicar</span>" % MUTED)
        lay.addWidget(title)
        if message:
            lay.addWidget(_selectable(QLabel(html.escape(message))))
        for step in steps:
            name = STEP_LABELS.get(step.tool, step.tool)
            if step.tool == "run_pyqgis":
                warn = QLabel("<b style='color:%s'>⚠ Código PyQGIS</b> — %s<br><span style='color:%s'>"
                              "No se puede deshacer automáticamente.</span>"
                              % (ERROR, html.escape(str(step.args.get("explanation", ""))), MUTED))
                warn.setWordWrap(True)
                lay.addWidget(warn)
                code = _selectable(QLabel(html.escape(str(step.args.get("code", "")))))
                code.setStyleSheet("font-family: monospace; font-size: 11px; background: palette(alternate-base);"
                                   "padding: 6px; border-radius: 6px;")
                code.setTextFormat(_enum(Qt, "TextFormat", "PlainText"))
                code.setText(str(step.args.get("code", "")))
                lay.addWidget(code)
            else:
                line = QLabel("• <b>%s</b> <span style='color:%s'>%s</span>"
                              % (html.escape(name), MUTED, html.escape(describe_args(step.args))))
                line.setWordWrap(True)
                lay.addWidget(line)
        row = QHBoxLayout()
        row.addStretch(1)
        self.b_cancel = QPushButton("Cancelar")
        self.b_cancel.setObjectName("cancelBtn")
        self.b_run = QPushButton("Aplicar")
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
        self.b_run.setEnabled(False)
        self.b_cancel.setEnabled(False)
        self.b_run.hide()
        self.b_cancel.hide()
        self.state.setText("✓ Aplicado" if ok else "Cancelado: no se cambió nada.")
        self.state.show()
        (self.run if ok else self.cancel).emit()


class ChatView(QScrollArea):
    suggestion = pyqtSignal(str)
    feedback = pyqtSignal(bool)

    SUGGESTIONS = ["¿Qué capas hay en el proyecto?", "Pinta México de verde",
                   "Colorea los estados por región", "Crea un layout carta con título, leyenda, escala y norte",
                   "Haz un buffer de 500 m a las escuelas"]

    LAYOUT_SUGGESTIONS = ["Pon la hoja tamaño carta horizontal", "Agrega título, leyenda, escala y norte",
                          "Ponle guías a 5 mm de todos los bordes", "Exporta el layout a PDF"]

    def __init__(self, parent=None, suggestions=None):
        super().__init__(parent)
        if suggestions:
            self.SUGGESTIONS = suggestions
        self.setObjectName("copilotoChat")
        self.setWidgetResizable(True)
        self.setFrameShape(_enum(QFrame, "Shape", "NoFrame"))
        self.setHorizontalScrollBarPolicy(_enum(Qt, "ScrollBarPolicy", "ScrollBarAlwaysOff"))
        inner = QWidget()
        inner.setObjectName("copilotoChatInner")
        self.box = QVBoxLayout(inner)
        self.box.setContentsMargins(12, 10, 12, 10)
        self.box.setSpacing(8)
        self.box.addStretch(1)
        self.setWidget(inner)
        self._thinking = None
        self._dots = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._texts = []
        self.show_welcome()

    # ------------------------------------------------------------ básico
    def _add(self, widget):
        self.box.insertWidget(self.box.count() - 1, widget)
        QTimer.singleShot(30, self._scroll_bottom)
        return widget

    def _scroll_bottom(self):
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())

    def clear(self):
        self.stop_thinking()
        while self.box.count() > 1:
            item = self.box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._texts = []

    def text(self):
        return "\n".join(self._texts)

    # ------------------------------------------------------------ mensajes
    def show_welcome(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 18, 0, 0)
        heading = "¿Qué hacemos en este layout?" if self.SUGGESTIONS is self.LAYOUT_SUGGESTIONS \
            else "¿Qué hacemos en tu mapa?"
        title = QLabel("<span style='font-size:15px'><b>%s</b></span>" % heading)
        sub = QLabel("Pide tareas en lenguaje natural. Los cambios se muestran antes de aplicarse "
                     "y puedes pedir «deshaz».")
        sub.setWordWrap(True)
        sub.setStyleSheet("color:%s;" % MUTED)
        lay.addWidget(title)
        lay.addWidget(sub)
        lay.addSpacing(6)
        for text in self.SUGGESTIONS:
            b = QPushButton(text)
            b.setObjectName("suggestion")
            b.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))
            b.clicked.connect(lambda _=False, t=text: self.suggestion.emit(t))
            lay.addWidget(b)
        self._welcome = self._add(w)

    def _hide_welcome(self):
        if getattr(self, "_welcome", None) is not None:
            self._welcome.hide()
            self._welcome = None

    def add_user(self, text):
        self._hide_welcome()
        self._texts.append("Tú: " + text)
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(40, 4, 0, 4)
        h.addStretch(1)
        bubble = QFrame()
        bubble.setObjectName("userBubble")
        bl = QVBoxLayout(bubble)
        bl.setContentsMargins(12, 8, 12, 8)
        label = _selectable(QLabel())
        label.setTextFormat(_enum(Qt, "TextFormat", "PlainText"))
        label.setText(text)
        bl.addWidget(label)
        bubble.setSizePolicy(_enum(QSizePolicy, "Policy", "Maximum"), _enum(QSizePolicy, "Policy", "Preferred"))
        h.addWidget(bubble)
        return self._add(row)

    def add_assistant(self, text, feedback=True):
        self._texts.append("Owen: " + text)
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
            row = QHBoxLayout()
            row.setSpacing(2)
            for symbol, good, tip in (("👍", True, "Respuesta útil"), ("👎", False, "Salió mal: guardarlo para mejorar")):
                b = QToolButton()
                b.setObjectName("iconBtn")
                b.setText(symbol)
                b.setToolTip(tip)
                b.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))
                b.clicked.connect(lambda _=False, g=good, r=row: self._feedback(g, r))
                row.addWidget(b)
            row.addStretch(1)
            lay.addLayout(row)
        return self._add(w)

    def _feedback(self, good, row):
        for i in range(row.count()):
            widget = row.itemAt(i).widget()
            if widget is not None:
                widget.setEnabled(False)
        self.feedback.emit(good)

    def add_narration(self, text):
        """Texto intermedio del asistente («Busco Jalisco en las capas…»)."""
        if not text:
            return None
        self._texts.append(text)
        label = _selectable(QLabel())
        label.setTextFormat(_enum(Qt, "TextFormat", "PlainText"))
        label.setText(text)
        label.setStyleSheet("color: palette(text);")
        return self._add(label)

    def add_step(self, tool, detail, ok=True, secs=None):
        label = STEP_LABELS.get(tool, tool)
        self._texts.append("%s %s: %s" % ("✓" if ok else "✕", tool, detail or ""))
        return self._add(StepRow(label, detail, ok, secs))

    def add_note(self, text, error=False):
        self._texts.append(text)
        label = _selectable(QLabel())
        label.setTextFormat(_enum(Qt, "TextFormat", "PlainText"))
        label.setText(text)
        label.setStyleSheet("color:%s; font-size: 11px;" % (ERROR if error else MUTED))
        return self._add(label)

    def add_plan(self, message, steps):
        self._texts.append("Plan: %s %s" % (message, " ".join(s.tool for s in steps)))
        return self._add(PlanCard(message, steps))

    # ------------------------------------------------------------ pensando
    def start_thinking(self, text="Pensando"):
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
