"""Aspecto del panel como el de ArcGIS Pro 3.4: campos planos con borde fino, pestañas en caja y muestras de símbolo sin botón.

Los colores del tema oscuro se midieron en capturas del panel de ArcGIS Pro; los del claro son una aproximación. Se elige
uno u otro según el tema de QGIS, así que el resto de QGIS no cambia. Los iconos son dibujos propios (``iconos/``).
"""

import os

from qgis.PyQt.QtCore import QSize, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QCursor, QIcon, QPalette
from qgis.PyQt.QtWidgets import QApplication, QComboBox, QHBoxLayout, QLabel, QPlainTextEdit, QToolButton, QToolTip, QWidget
from qgis.core import QgsApplication
from ..i18n import tr

ICONS = os.path.join(os.path.dirname(__file__), "iconos")
#: Azul de lo que está activo.
ACCENT = "#2196f3"

DARK = {
    "window": "#333333", "page": "#3b3b3b", "field": "#1e1e1e", "border": "#7a7a7a", "box": "#676767", "text": "#e2e2e2",
    "dim": "#8a8a8a", "off": "#2b2b2b", "tab": "#494949", "header": "#434343", "row": "#242424", "other": "#474747",
    "grid": "#5a5a5a", "select": "#0d62a8", "selected": "#ffffff", "hover": "#4d4d4d", "tone": "claro",
}
LIGHT = {
    "window": "#f7f7f7", "page": "#ffffff", "field": "#ffffff", "border": "#a6a6a6", "box": "#c4c4c4", "text": "#323232",
    "dim": "#8a8a8a", "off": "#eeeeee", "tab": "#e6e6e6", "header": "#ececec", "row": "#ffffff", "other": "#f0f0f0",
    "grid": "#d0d0d0", "select": "#cde6f7", "selected": "#202020", "hover": "#e2e2e2", "tone": "oscuro",
}

SHEET = """
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QAbstractSpinBox {{
    background: {field}; color: {text}; border: 1px solid {border}; border-radius: 2px;
    selection-background-color: {select}; selection-color: {selected}; }}
QLineEdit, QComboBox, QAbstractSpinBox {{ min-height: 20px; padding: 0 2px 0 4px; }}
QAbstractSpinBox QLineEdit, QComboBox QLineEdit {{ border: none; background: transparent; min-height: 0; padding: 0; }}
QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus {{ border-color: {accent}; }}
QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled {{ background: {off}; color: {dim}; border-color: {grid}; }}
QLineEdit:read-only {{ background: transparent; color: {dim}; border-color: {grid}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox::down-arrow {{ image: url("{icons}/abajo_{tone}.svg"); width: 10px; height: 10px; }}
QComboBox::down-arrow:disabled {{ image: url("{icons}/abajo_tenue.svg"); }}
QComboBox QAbstractItemView {{ background: {field}; color: {text}; border: 1px solid {border};
    selection-background-color: {select}; selection-color: {selected}; }}
QAbstractSpinBox {{ padding-right: 16px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ border: none; background: transparent; width: 16px; }}
QAbstractSpinBox::up-arrow {{ image: url("{icons}/arriba_{tone}.svg"); width: 8px; height: 8px; }}
QAbstractSpinBox::down-arrow {{ image: url("{icons}/abajo_{tone}.svg"); width: 8px; height: 8px; }}
QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::up-arrow:off {{ image: url("{icons}/arriba_tenue.svg"); }}
QAbstractSpinBox::down-arrow:disabled, QAbstractSpinBox::down-arrow:off {{ image: url("{icons}/abajo_tenue.svg"); }}
QPushButton {{ background: {page}; color: {text}; border: 1px solid {border}; border-radius: 3px; padding: 3px 10px; }}
QPushButton:hover, QToolButton:hover {{ background: {hover}; }}
QPushButton:disabled {{ color: {dim}; border-color: {grid}; }}
QToolButton {{ background: transparent; border: none; border-radius: 2px; padding: 2px; }}
QToolButton:checked {{ background: {hover}; }}
QToolButton[popupMode="1"] {{ padding-right: 16px; }}
QToolButton::menu-button {{ border: none; width: 14px; }}
QToolButton::menu-arrow {{ image: url("{icons}/abajo_{tone}.svg"); width: 9px; height: 9px; }}
QgsColorButton, QgsColorRampButton {{ background: {field}; border: 1px solid {border}; padding: 2px; }}
QgsColorButton[popupMode="1"], QgsColorRampButton[popupMode="1"] {{ padding-right: 16px; }}
QCheckBox::indicator, QGroupBox::indicator, QTreeView::indicator, QListView::indicator {{
    width: 12px; height: 12px; border: 1px solid {border}; border-radius: 2px; background: {field}; }}
QCheckBox::indicator:checked, QGroupBox::indicator:checked, QTreeView::indicator:checked, QListView::indicator:checked {{
    image: url("{icons}/marca_{tone}.svg"); }}
QCheckBox::indicator:indeterminate, QTreeView::indicator:indeterminate {{ image: url("{icons}/parcial_{tone}.svg"); }}
QCheckBox::indicator:disabled {{ background: {off}; border-color: {grid}; }}
QCheckBox:disabled, QLabel:disabled {{ color: {dim}; }}
QLabel[tenue="true"] {{ color: {dim}; }}
QTreeView, QTableView, QListView {{ background: {page}; alternate-background-color: {other}; color: {text};
    border: 1px solid {box}; selection-background-color: {select}; selection-color: {selected}; }}
QHeaderView {{ background: {header}; border: none; }}
QHeaderView::section {{ background: {header}; color: {text}; border: none; border-right: 1px solid {grid};
    border-bottom: 1px solid {grid}; padding: 5px 6px; }}
QTabWidget::pane {{ border: none; }}
QTabWidget#cajas::pane {{ background: {page}; border: 1px solid {box}; top: -1px; }}
QTabWidget#cajas > QTabBar::tab {{ background: {tab}; color: {text}; border: 1px solid {box}; padding: 5px 9px; margin-top: 2px;
    margin-right: -1px; }}
QTabWidget#cajas > QTabBar::tab:selected {{ background: {page}; border-bottom-color: {page}; margin-top: 0; padding: 6px 9px; }}
QTabWidget#cajas > QTabBar::tab:hover:!selected {{ background: {hover}; }}
QGroupBox {{ border: none; margin-top: 20px; font-weight: bold; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 0; top: 2px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0; }}
QScrollBar::handle {{ background: {border}; border-radius: 3px; margin: 3px; }}
QScrollBar::handle:vertical {{ min-height: 24px; }}
QScrollBar::handle:horizontal {{ min-width: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QSlider::groove:horizontal {{ height: 3px; background: {box}; }}
QSlider::handle:horizontal {{ background: {border}; width: 4px; margin: -5px 0; }}
QMenu {{ background: {page}; color: {text}; border: 1px solid {border}; }}
QMenu::item {{ padding: 4px 22px; }}
QMenu::item:selected {{ background: {select}; color: {selected}; }}
QMenu::item:disabled {{ color: {dim}; }}
QMenu::separator {{ height: 1px; background: {grid}; margin: 3px 0; }}
QToolTip {{ background: {page}; color: {text}; border: 1px solid {border}; }}
"""


def colors(palette=None):
    """Los colores del tema oscuro o del claro, según el fondo de QGIS."""
    window = (palette or QApplication.palette()).color(QPalette.ColorRole.Window)
    return DARK if window.lightness() < 128 else LIGHT


def sheet(tokens):
    return SHEET.format(accent=ACCENT, icons=ICONS.replace("\\", "/"), **tokens)


def palette_for(tokens):
    palette = QPalette(QApplication.palette())
    roles = {"Window": "window", "WindowText": "text", "Base": "field", "AlternateBase": "other", "Text": "text", "Button": "page",
             "ButtonText": "text", "Highlight": "select", "HighlightedText": "selected", "Mid": "grid", "Light": "border",
             "ToolTipBase": "page", "ToolTipText": "text"}
    for role, name in roles.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(tokens[name]))
    for role in ("WindowText", "Text", "ButtonText"):
        palette.setColor(QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, role), QColor(tokens["dim"]))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(tokens["dim"]))
    return palette


def apply(widget):
    """Pone el aspecto a ``widget`` y a todo lo que tenga dentro."""
    tokens = colors()
    widget.setPalette(palette_for(tokens))
    widget.setAutoFillBackground(True)
    widget.setStyleSheet(sheet(tokens))


def icon(name):
    return QIcon(os.path.join(ICONS, name + ".svg"))


#: Icono de QGIS -> dibujo propio, más parecido al de ArcGIS Pro.
OWN = {"/symbologyAdd.svg": "mas", "/symbologyRemove.svg": "menos", "/mActionArrowUp.svg": "subir", "/mActionArrowDown.svg": "bajar",
       "/mActionRefresh.svg": "actualizar", "/propertyicons/symbology.svg": "pincel", "/mActionAddLayer.svg": "pila", "/propertyicons/settings.svg": "llave"}


def tool_icon(path):
    """El icono propio que sustituye al de QGIS o, si no hay, el de QGIS."""
    return icon(OWN[path]) if path in OWN else QgsApplication.getThemeIcon(path)


class TextBox(QPlainTextEdit):
    """Texto de varias líneas con la interfaz de ``QLineEdit``, para las descripciones."""

    editingFinished = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(48)
        self.setTabChangesFocus(True)

    def text(self):
        return self.toPlainText()

    def setText(self, text):  # noqa: N802
        self.setPlainText(text)

    def focusOutEvent(self, event):  # noqa: N802
        super().focusOutEvent(event)
        self.editingFinished.emit()


def expression_icon(field_widget):
    """Pone el botón de expresión con marco, como el de ArcGIS Pro, en un ``QgsFieldExpressionWidget``."""
    for button in field_widget.findChildren(QToolButton):
        button.setIcon(icon("expresion"))
        button.setIconSize(QSize(18, 18))
    for combo in field_widget.findChildren(QComboBox):
        combo.setIconSize(QSize(0, 0))  # sin el icono del tipo de campo: el nombre se lee entero


def heading(text, info=""):
    """Título en negrita, algo más grande que el resto, como *Primary symbology*; ``info`` va en una ⓘ al lado."""
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 2)
    layout.setSpacing(6)
    label = QLabel(text)
    label.setWordWrap(True)
    font = label.font()
    if font.pointSizeF() > 0:
        font.setPointSizeF(font.pointSizeF() + 1.5)
    font.setBold(True)
    label.setFont(font)
    layout.addWidget(label, 0 if info else 1)
    if info:
        label.setWordWrap(False)
        label.setMinimumWidth(80)  # con letra grande se corta el título antes que ensanchar el panel
        mark = QToolButton()
        mark.setIcon(icon("info"))
        mark.setIconSize(QSize(14, 14))
        mark.setToolTip(info)
        mark.clicked.connect(lambda *_: QToolTip.showText(QCursor.pos(), info, mark))
        layout.addWidget(mark)
        layout.addStretch(1)
    return row


class TitleBar(QWidget):
    """Barra de título del panel: «Simbología - capa» en grande, con desacoplar y cerrar."""

    def __init__(self, dock):
        super().__init__(dock)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 6, 2)
        layout.setSpacing(2)
        self.label = QLabel(dock.windowTitle())
        font = self.label.font()
        if font.pointSizeF() > 0:
            font.setPointSizeF(font.pointSizeF() + 2.5)
        self.label.setFont(font)
        self.label.setMinimumWidth(40)
        layout.addWidget(self.label, 1)
        for text, tip, action in (("❐", tr("Desacoplar o acoplar el panel"), lambda: dock.setFloating(not dock.isFloating())),
                                  ("✕", tr("Cerrar"), dock.close)):
            button = QToolButton()
            button.setText(text)
            button.setToolTip(tip)
            button.setFixedSize(QSize(22, 22))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda *_, action=action: action())
            layout.addWidget(button)
        dock.windowTitleChanged.connect(self._show_title)

    def _show_title(self, text):
        self.label.setText(text)
        self.label.setToolTip(text)
