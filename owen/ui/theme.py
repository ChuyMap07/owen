"""Sistema de diseño de Owen: colores (tokens), hojas de estilo (QSS) y ayudas para botones.

La paleta oscura es la de la especificación de diseño (fondo grafito, acento verde esmeralda). Como QGIS también se usa con
tema claro, hay una versión clara equivalente; `tokens()` elige según el color de fondo del tema de QGIS.

Sólo usa propiedades de QSS que entienden Qt5 y Qt6 (nada de box-shadow, transition ni gap).
"""

import os

DARK = {
    "bg_base": "#181a19",        # fondo del panel y los diálogos
    "bg_side": "#1d201f",        # menú lateral de los diálogos
    "bg_surface": "#222524",     # tarjetas y caja de texto
    "bg_elevated": "#2c302e",    # hover, chips, burbuja del usuario
    "bg_field": "#141615",       # campos de texto
    "border_subtle": "#303533",  # bordes de tarjetas y divisores
    "border_strong": "#4a524e",  # casillas y bordes que deben notarse
    "border_bubble": "#383e3b",
    "accent": "#10b981",         # verde esmeralda de Owen
    "accent_hover": "#059669",
    "accent_pressed": "#047857",
    "accent_soft": "#1b3129",    # rgba(16, 185, 129, 0.12) sobre el menú lateral
    "accent_text": "#34d399",    # texto sobre la selección
    "on_accent": "#052e16",      # texto e iconos sobre el acento
    "text_primary": "#f3f4f6",
    "text_chip": "#e5e7eb",
    "text_secondary": "#9ca3af",
    "text_muted": "#737a84",
    "danger": "#f87171",
    "warning": "#fbbf24",
    "dark": True,
}

LIGHT = {
    "bg_base": "#f7f8f7",
    "bg_side": "#eff2f0",
    "bg_surface": "#ffffff",
    "bg_elevated": "#ecefed",
    "bg_field": "#ffffff",
    "border_subtle": "#dce2de",
    "border_strong": "#aeb8b2",
    "border_bubble": "#d3dad6",
    "accent": "#059669",
    "accent_hover": "#047857",
    "accent_pressed": "#065f46",
    "accent_soft": "#dcf1e8",
    "accent_text": "#047857",
    "on_accent": "#ffffff",
    "text_primary": "#1c211f",
    "text_chip": "#2f3633",
    "text_secondary": "#5a635e",
    "text_muted": "#88918c",
    "danger": "#c62828",
    "warning": "#b45309",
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


def _chevron(t, up=False):
    """Flecha de listas desplegables y contadores (sin esto, un QComboBox con QSS se queda sin flecha)."""
    d = "M4 10l4-4 4 4" if up else "M4 6l4 4 4-4"
    return _asset("chevron_%s_%s.svg" % ("up" if up else "down", t["text_secondary"].lstrip("#")),
                  "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'><path d='%s' fill='none' stroke='%s' "
                  "stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'/></svg>" % (d, t["text_secondary"]))


def base_qss(t):
    """Estilos comunes: campos, botones (primario, secundario, fantasma), casillas, listas y barras de desplazamiento."""
    return """
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: %(bg_field)s; border: 1px solid %(border_subtle)s; border-radius: 8px;
    padding: 5px 10px; color: %(text_primary)s; selection-background-color: %(accent)s;
    selection-color: %(on_accent)s; min-height: 20px; }
QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover { border-color: %(border_strong)s; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus { border: 1px solid %(accent)s; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled { color: %(text_muted)s; }
QAbstractSpinBox QLineEdit, QComboBox QLineEdit { background: transparent; border: none; padding: 0px;
    min-height: 0px; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: url(%(down)s); width: 14px; height: 14px; }
QComboBox QAbstractItemView { background-color: %(bg_surface)s; color: %(text_primary)s; outline: 0;
    selection-background-color: %(accent_soft)s; selection-color: %(accent_text)s; border: 1px solid %(border_subtle)s; }
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {
    border: none; background: transparent; width: 20px; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url(%(up)s); width: 11px; height: 11px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url(%(down)s); width: 11px; height: 11px; }
QPushButton {
    background-color: transparent; color: %(text_chip)s; border: 1px solid %(border_strong)s;
    border-radius: 8px; padding: 5px 12px; min-height: 20px; }
QPushButton:focus { border-color: %(text_secondary)s; }
QPushButton:hover { border-color: %(accent)s; }
QPushButton:hover { background-color: %(bg_elevated)s; }
QPushButton:pressed { background-color: %(accent_soft)s; }
QPushButton:disabled { color: %(text_muted)s; border-color: %(border_subtle)s; background-color: transparent; }
QPushButton[class="primary"], QPushButton#owenPrimary {
    background-color: %(accent)s; color: %(on_accent)s; border: 1px solid %(accent)s; font-weight: 600;
    padding: 5px 16px; }
QPushButton[class="primary"]:hover, QPushButton#owenPrimary:hover { background-color: %(accent_hover)s;
    border-color: %(accent_hover)s; }
QPushButton[class="primary"]:focus, QPushButton#owenPrimary:focus { border-color: %(text_primary)s; }
QPushButton[class="primary"]:pressed, QPushButton#owenPrimary:pressed { background-color: %(accent_pressed)s; }
QPushButton[class="primary"]:disabled, QPushButton#owenPrimary:disabled {
    background-color: %(bg_elevated)s; border-color: %(bg_elevated)s; color: %(text_muted)s; }
QPushButton[class="secondary"] { font-size: 11px; padding: 3px 10px; min-height: 18px;
    border-color: %(border_subtle)s; color: %(text_chip)s; }
QPushButton[class="secondary"]:focus { border-color: %(text_secondary)s; }
QPushButton[class="secondary"]:hover { border-color: %(accent)s; }
QPushButton[class="secondary"]:disabled { color: %(text_muted)s; }
QPushButton[class="row"] {
    text-align: left; padding: 0px 12px; min-height: 52px; max-height: 54px; border-radius: 8px;
    background-color: %(bg_surface)s; border: 1px solid %(border_subtle)s; color: %(text_primary)s; }
QPushButton[class="row"]:hover, QPushButton[class="row"]:focus { border-color: %(accent)s;
    background-color: %(bg_elevated)s; }
QPushButton[class="example"] { text-align: left; padding: 7px 10px; border: 1px solid transparent;
    background-color: %(bg_elevated)s; font-weight: normal; }
QPushButton[class="example"]:hover, QPushButton[class="example"]:focus { border-color: %(accent)s; }
QToolButton[class="ghost"], QToolButton#iconBtn {
    background-color: transparent; border: none; border-radius: 6px; padding: 4px; color: %(text_secondary)s; }
QToolButton[class="ghost"]:hover, QToolButton#iconBtn:hover { background-color: %(bg_elevated)s; color: %(text_primary)s; }
QToolButton[class="ghost"]:disabled, QToolButton#iconBtn:disabled { background-color: transparent; }
QCheckBox, QRadioButton { color: %(text_primary)s; spacing: 8px; }
QCheckBox:disabled, QRadioButton:disabled { color: %(text_muted)s; }
QCheckBox::indicator, QListWidget::indicator { width: 16px; height: 16px; border-radius: 4px;
    border: 1.5px solid %(border_strong)s; background-color: %(bg_field)s; }
QCheckBox::indicator:hover, QCheckBox::indicator:focus { border-color: %(accent)s; }
QCheckBox::indicator:checked, QListWidget::indicator:checked { border: 1.5px solid %(accent)s;
    background-color: %(accent)s; image: url(%(check)s); }
QCheckBox::indicator:disabled { background-color: %(bg_elevated)s; border-color: %(border_subtle)s; }
QRadioButton::indicator { width: 14px; height: 14px; border-radius: 9px; border: 2px solid %(border_strong)s;
    background-color: %(bg_field)s; }
QRadioButton::indicator:hover { border-color: %(accent)s; }
QRadioButton::indicator:checked { width: 8px; height: 8px; border: 5px solid %(accent)s;
    background-color: %(on_accent)s; }
QProgressBar { border: none; border-radius: 3px; background-color: %(bg_elevated)s; max-height: 6px;
    text-align: center; color: transparent; }
QProgressBar::chunk { border-radius: 3px; background-color: %(accent)s; }
QFrame[class="card"], QGroupBox { background-color: %(bg_surface)s; border: 1px solid %(border_subtle)s;
    border-radius: 8px; }
QGroupBox { margin-top: 24px; padding: 6px 4px 4px 4px; color: %(text_primary)s; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 1px; padding: 0px 0px 6px 0px; }
QFrame[class="divider"] { background-color: %(border_subtle)s; border: none; max-height: 1px; min-height: 1px; }
QTextBrowser, QPlainTextEdit#owenLog { background-color: %(bg_surface)s; border: 1px solid %(border_subtle)s;
    border-radius: 8px; padding: 6px; color: %(text_primary)s; }
QTabWidget#owenSegmented::pane { border: none; }
QTabWidget#owenSegmented::tab-bar { left: 0px; }
QTabWidget#owenSegmented QTabBar { background-color: %(bg_field)s; border: 1px solid %(border_subtle)s;
    border-radius: 8px; }
QTabWidget#owenSegmented QTabBar::tab { background: transparent; color: %(text_secondary)s; border: none;
    border-radius: 6px; padding: 6px 14px; margin: 3px 2px 3px 3px; }
QTabWidget#owenSegmented QTabBar::tab:hover:!selected { color: %(text_primary)s; background-color: %(bg_surface)s; }
QTabWidget#owenSegmented QTabBar::tab:selected { background-color: %(accent_soft)s; color: %(accent_text)s; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0px; }
QScrollBar::handle:vertical { background: %(border_strong)s; border-radius: 3px; min-height: 24px; margin: 0px 1px; }
QScrollBar::handle:vertical:hover { background: %(text_muted)s; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 0px; }
QScrollBar::handle:horizontal { background: %(border_strong)s; border-radius: 3px; min-width: 24px; margin: 1px 0px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QToolTip { background-color: %(bg_elevated)s; color: %(text_primary)s; border: 1px solid %(border_subtle)s;
    padding: 4px 6px; }
""" % dict(t, check=check_image(t), down=_chevron(t), up=_chevron(t, True))


def dialog_qss(t, name):
    """Fondo y texto de un diálogo de Owen (objectName = name) más los estilos comunes."""
    return ("QDialog#%(n)s { background-color: %(bg_base)s; color: %(text_primary)s; }"
            "QDialog#%(n)s QLabel { color: %(text_primary)s; font-weight: normal; }"
            "QDialog#%(n)s QScrollArea, QDialog#%(n)s QScrollArea > QWidget > QWidget, "
            "QDialog#%(n)s QStackedWidget { background: transparent; }"
            "QDialog#%(n)s QListWidget { background-color: %(bg_field)s; color: %(text_primary)s; outline: 0;"
            " border: 1px solid %(border_subtle)s; border-radius: 8px; padding: 4px; }"
            "QDialog#%(n)s QListWidget::item { padding: 5px 6px; border-radius: 6px; }"
            "QDialog#%(n)s QListWidget::item:selected { background-color: %(accent_soft)s; color: %(accent_text)s; }"
            "QDialog#%(n)s QListWidget#owenNav { background: transparent; border: none; padding: 0px; }"
            % dict(t, n=name)) + base_qss(t)


def dress(dialog, t, name):
    """Viste un diálogo de Owen: nombre, hoja de estilos y enlaces en verde (los de Qt son azul oscuro)."""
    dialog.setObjectName(name)
    link_color(dialog, t)
    dialog.setStyleSheet(dialog_qss(t, name))
    return dialog


def links(html_text, t):
    """HTML con el color de cada enlace puesto en la etiqueta: Qt ignora «a {color}» en la hoja de estilos."""
    return html_text.replace("<a href=", "<a style='color: %s;' href=" % t["accent_text"])


def link_color(widget, t):
    """Enlaces en verde en una etiqueta (los de su texto actual) o en un visor de texto (todos)."""
    from qgis.PyQt.QtGui import QColor, QPalette
    roles = getattr(QPalette, "ColorRole", QPalette)
    pal = widget.palette()
    pal.setColor(roles.Link, QColor(t["accent_text"]))
    pal.setColor(roles.LinkVisited, QColor(t["accent_text"]))
    widget.setPalette(pal)
    if hasattr(widget, "document"):
        widget.document().setDefaultStyleSheet("a { color: %s; }" % t["accent_text"])
    elif hasattr(widget, "setOpenExternalLinks") and "<a href=" in widget.text():
        widget.setText(links(widget.text(), t))


def set_class(button, name):
    """Marca un botón como «primary», «secondary», «row», «example» o «ghost» para la hoja de estilos."""
    button.setProperty("class", name)
    try:
        button.style().unpolish(button)
        button.style().polish(button)
    except Exception:  # noqa: BLE001
        pass
    return button


def muted(t, size=None):
    return "color: %s;%s" % (t["text_secondary"], (" font-size: %dpx;" % size) if size else "")


def outline(button, icon_maker=None, t=None):
    """Botón secundario: contorno fino y un icono de línea opcional (ver ui/icons.py)."""
    set_class(button, "secondary")
    if icon_maker is not None:
        from qgis.PyQt.QtCore import QSize
        t = t or tokens()
        button.setIcon(icon_maker(t["text_secondary"], 14, t["accent_text"]))
        button.setIconSize(QSize(14, 14))
        button.setText(" " + button.text())     # QSS no deja separar el icono del texto
    return button


def field_label(text, width=78):
    """Etiqueta de un campo: gris y del mismo ancho en todas las filas, para que los campos queden alineados."""
    from qgis.PyQt.QtWidgets import QLabel
    label = QLabel(text)
    label.setStyleSheet(muted(tokens()))
    if width:
        label.setMinimumWidth(width)
    return label
