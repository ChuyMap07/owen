"""Sistema de diseño de Owen: colores (tokens), hojas de estilo (QSS) y ayudas para botones.

La paleta oscura es la de la especificación de diseño (fondo grafito, acento verde menta). Como QGIS también se usa con
tema claro, hay una versión clara equivalente; `tokens()` elige según el color de fondo del tema de QGIS.

Sólo usa propiedades de QSS que entienden Qt5 y Qt6 (nada de box-shadow, transition ni gap).
"""

import os

DARK = {
    "bg_base": "#1e2024",        # fondo del panel y los diálogos
    "bg_surface": "#26292e",     # tarjetas, caja de texto, menú lateral
    "bg_elevated": "#31353c",    # hover, chips, burbuja del usuario
    "bg_field": "#181a1d",       # campos de texto
    "border_subtle": "#383d45",  # bordes de tarjetas y divisores
    "border_strong": "#4b5563",  # bordes de botones secundarios y casillas
    "border_bubble": "#3f444e",
    "accent": "#10b981",         # verde menta de Owen
    "accent_hover": "#34d399",
    "accent_pressed": "#059669",
    "accent_soft": "#163832",    # fondo de la selección
    "accent_text": "#34d399",    # texto sobre la selección
    "on_accent": "#052e16",      # texto e iconos sobre el acento
    "text_primary": "#f3f4f6",
    "text_chip": "#e5e7eb",
    "text_secondary": "#9ca3af",
    "text_muted": "#6b7280",
    "danger": "#f87171",
    "dark": True,
}

LIGHT = {
    "bg_base": "#f7f8fa",
    "bg_surface": "#ffffff",
    "bg_elevated": "#eef0f3",
    "bg_field": "#ffffff",
    "border_subtle": "#dfe3e8",
    "border_strong": "#b9c0ca",
    "border_bubble": "#d5dae1",
    "accent": "#059669",
    "accent_hover": "#047857",
    "accent_pressed": "#065f46",
    "accent_soft": "#e3f5ee",
    "accent_text": "#047857",
    "on_accent": "#ffffff",
    "text_primary": "#1f2328",
    "text_chip": "#30353c",
    "text_secondary": "#5b6270",
    "text_muted": "#8a919c",
    "danger": "#c62828",
    "dark": False,
}

RESOURCES = os.path.join(os.path.dirname(os.path.dirname(__file__)), "resources", "ui")


def is_dark(widget=None):
    """¿El tema de QGIS es oscuro? (por la luminosidad del color de fondo de las ventanas)."""
    try:
        from qgis.PyQt.QtGui import QPalette
        from qgis.PyQt.QtWidgets import QApplication
        pal = widget.palette() if widget is not None else QApplication.palette()
        role = QPalette.ColorRole.Window if hasattr(QPalette, "ColorRole") else QPalette.Window
        return pal.color(role).lightness() < 128
    except Exception:  # noqa: BLE001
        return True


def tokens(widget=None):
    return DARK if is_dark(widget) else LIGHT


def _asset(name, svg):
    """Escribe (una vez) un SVG pequeño para usarlo en QSS y devuelve su ruta con «/» (Qt la acepta así)."""
    os.makedirs(RESOURCES, exist_ok=True)
    path = os.path.join(RESOURCES, name)
    try:
        previous = None
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                previous = fh.read()
        if previous != svg:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(svg)
    except OSError:
        pass
    return path.replace("\\", "/")


def check_image(t):
    color = t["on_accent"]
    return _asset("check_%s.svg" % color.lstrip("#"),
                  "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'><path d='M3.5 8.5l3 3 6-7' "
                  "fill='none' stroke='%s' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/>"
                  "</svg>" % color)


def base_qss(t):
    """Estilos comunes: campos, botones (primario, secundario, fantasma), casillas, listas y barras de desplazamiento."""
    return """
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: %(bg_field)s; border: 1px solid %(border_subtle)s; border-radius: 6px;
    padding: 5px 9px; color: %(text_primary)s; selection-background-color: %(accent)s; min-height: 18px; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus { border: 1px solid %(accent)s; }
QComboBox::drop-down { border: none; width: 20px; }
QComboBox QAbstractItemView { background-color: %(bg_surface)s; color: %(text_primary)s;
    selection-background-color: %(accent_soft)s; selection-color: %(accent_text)s; border: 1px solid %(border_subtle)s; }
QPushButton {
    background-color: %(bg_surface)s; color: %(text_chip)s; border: 1px solid %(border_strong)s;
    border-radius: 6px; padding: 5px 12px; min-height: 18px; }
QPushButton:hover { border-color: %(accent)s; background-color: %(bg_elevated)s; }
QPushButton:pressed { background-color: %(bg_elevated)s; }
QPushButton:disabled { color: %(text_muted)s; border-color: %(border_subtle)s; }
QPushButton[class="primary"], QPushButton#owenPrimary {
    background-color: %(accent)s; color: %(on_accent)s; border: none; font-weight: 600; padding: 6px 14px; }
QPushButton[class="primary"]:hover, QPushButton#owenPrimary:hover { background-color: %(accent_hover)s; }
QPushButton[class="primary"]:pressed, QPushButton#owenPrimary:pressed { background-color: %(accent_pressed)s; }
QPushButton[class="primary"]:disabled, QPushButton#owenPrimary:disabled {
    background-color: %(border_subtle)s; color: %(text_muted)s; }
QPushButton[class="secondary"] { font-size: 11px; padding: 4px 10px; color: %(text_chip)s; }
QPushButton[class="row"] {
    text-align: left; padding: 0px 12px; min-height: 42px; max-height: 44px; border-radius: 8px;
    background-color: %(bg_surface)s; border: 1px solid %(border_subtle)s; color: %(text_primary)s; }
QPushButton[class="row"]:hover { border-color: %(accent)s; background-color: %(bg_elevated)s; }
QToolButton[class="ghost"], QToolButton#iconBtn {
    background-color: transparent; border: none; border-radius: 6px; padding: 4px; color: %(text_secondary)s; }
QToolButton[class="ghost"]:hover, QToolButton#iconBtn:hover { background-color: %(bg_elevated)s; color: %(text_primary)s; }
QToolButton[class="ghost"]:disabled, QToolButton#iconBtn:disabled { background-color: transparent; }
QCheckBox, QRadioButton { color: %(text_primary)s; spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px;
    border: 1.5px solid %(border_strong)s; background-color: %(bg_surface)s; }
QCheckBox::indicator:hover { border-color: %(accent)s; }
QCheckBox::indicator:checked { border: 1.5px solid %(accent)s; background-color: %(accent)s; image: url(%(check)s); }
QCheckBox::indicator:disabled { background-color: %(bg_elevated)s; border-color: %(border_subtle)s; }
QProgressBar { border: none; border-radius: 3px; background-color: %(bg_elevated)s; max-height: 6px;
    text-align: center; color: transparent; }
QProgressBar::chunk { border-radius: 3px; background-color: %(accent)s; }
QTextBrowser, QPlainTextEdit#owenLog { background-color: %(bg_surface)s; border: 1px solid %(border_subtle)s;
    border-radius: 10px; padding: 6px; color: %(text_primary)s; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0px; }
QScrollBar::handle:vertical { background: %(border_subtle)s; border-radius: 3px; min-height: 24px; margin: 0px 1px; }
QScrollBar::handle:vertical:hover { background: %(border_strong)s; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 0px; }
QScrollBar::handle:horizontal { background: %(border_subtle)s; border-radius: 3px; min-width: 24px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
QToolTip { background-color: %(bg_elevated)s; color: %(text_primary)s; border: 1px solid %(border_subtle)s;
    padding: 4px 6px; }
""" % dict(t, check=check_image(t))


def dialog_qss(t, name):
    """Fondo y texto de un diálogo de Owen (objectName = name) más los estilos comunes."""
    return ("QDialog#%(n)s { background-color: %(bg_base)s; color: %(text_primary)s; }"
            "QDialog#%(n)s QLabel { color: %(text_primary)s; }"
            "QDialog#%(n)s QScrollArea, QDialog#%(n)s QScrollArea > QWidget > QWidget, "
            "QDialog#%(n)s QStackedWidget { background: transparent; }" % dict(t, n=name)) + base_qss(t)


def nav_qss(t, item_height=36):
    """Menú lateral: ítems de 36 px, selección en tinte de acento (no un bloque sólido)."""
    return ("QListWidget { background: transparent; border: none; outline: 0; font-size: 13px; }"
            "QListWidget::item { min-height: %(h)dpx; padding-left: 12px; border-radius: 8px; color: %(text_primary)s;"
            " border: 1px solid transparent; }"
            "QListWidget::item:hover:!selected { background-color: %(bg_elevated)s; }"
            "QListWidget::item:selected { background-color: %(accent_soft)s; color: %(accent_text)s;"
            " font-weight: bold; }" % dict(t, h=item_height))


def set_class(button, name):
    """Marca un botón como «primary», «secondary», «row» o «ghost» para la hoja de estilos."""
    button.setProperty("class", name)
    try:
        button.style().unpolish(button)
        button.style().polish(button)
    except Exception:  # noqa: BLE001
        pass
    return button


def muted(t, size=None):
    return "color: %s;%s" % (t["text_secondary"], (" font-size: %dpx;" % size) if size else "")
