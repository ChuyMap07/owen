"""Componentes de interfaz compartidos por los paneles."""

from qgis.PyQt import sip
from qgis.PyQt.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QPainter, QPalette, QPen
from qgis.PyQt.QtWidgets import QApplication, QMenu, QSizePolicy, QToolButton, QWidget
from qgis.core import Qgis, QgsApplication, QgsFieldProxyModel, QgsStyle, QgsSymbol, QgsSymbolLayerUtils
from qgis.gui import QgsSymbolButton, QgsSymbolSelectorDialog

from . import theme
from ..compat import dialog_accepted, exec_dialog
from ..core import classification as cls
from ..i18n import tr

ICON_SIZE = QSize(18, 18)


def symbol_icon(symbol, size=ICON_SIZE):
    return QgsSymbolLayerUtils.symbolPreviewIcon(symbol, size)


class SymbolButton(QgsSymbolButton):
    """Botón de símbolo que no deja objetos de Python apuntando a símbolos que QGIS ya borró.

    ``setSymbol`` entrega el símbolo a QGIS, que lo borra al cambiarlo, pero su objeto de Python seguía vivo. Si otro símbolo
    ocupaba esa memoria, Python lo confundía con el viejo (un relleno en lugar de una línea) y fallaban otras herramientas.
    """

    def setSymbol(self, symbol):  # noqa: N802
        if symbol is None:
            super().setSymbol(None)
            return
        given = symbol.clone()
        super().setSymbol(given)
        sip.setdeleted(given)


def symbol_layer_names(symbol):
    """Nombre de cada capa del símbolo, de abajo hacia arriba."""
    names = []
    for index in range(symbol.symbolLayerCount()):
        layer = symbol.symbolLayer(index)
        if layer.layerType() == "GeometryGenerator" and layer.subSymbol() is not None and layer.subSymbol().symbolLayerCount():
            layer = layer.subSymbol().symbolLayer(0)  # la capa a la que ya se le aplicó un efecto
        metadata = QgsApplication.symbolLayerRegistry().symbolLayerMetadata(layer.layerType())
        names.append(tr("Capa {v}: {v2}").format(v=index + 1, v2=metadata.visibleName() if metadata is not None else layer.layerType()))
    return names


def symbol_type(kind):
    enum = getattr(Qgis, "SymbolType", None)
    name = {"point": "Marker", "line": "Line", "polygon": "Fill"}[kind]
    if enum is not None and hasattr(enum, name):
        return getattr(enum, name)
    return getattr(QgsSymbol, name)


def numeric_field_filter():
    container = getattr(QgsFieldProxyModel, "Filter", None)
    if container is not None and hasattr(container, "Numeric"):
        return container.Numeric
    return QgsFieldProxyModel.Numeric


def polygon_layer_filter():
    from qgis.core import QgsMapLayerProxyModel

    return getattr(QgsMapLayerProxyModel, "Filter", QgsMapLayerProxyModel).PolygonLayer


def all_field_filter():
    container = getattr(QgsFieldProxyModel, "Filter", None)
    if container is not None and hasattr(container, "AllTypes"):
        return container.AllTypes
    return QgsFieldProxyModel.AllTypes


def edit_symbol(symbol, layer, parent, title=tr("Dar formato al símbolo")):
    """Abre el editor de símbolos nativo. Devuelve el símbolo editado o ``None`` si se cancela."""
    working = symbol.clone()
    dialog = QgsSymbolSelectorDialog(working, QgsStyle.defaultStyle(), layer, parent)
    dialog.setWindowTitle(title)
    if dialog_accepted(exec_dialog(dialog)):
        return working.clone()
    return None


#: Editores abiertos dentro del panel y el símbolo que edita cada uno.
_EDITED_SYMBOLS = []


def keep_symbol(editor, symbol):
    """Conserva ``symbol`` mientras exista ``editor`` y suelta los de editores que Qt ya destruyó.

    La limpieza se hace aquí y no con la señal ``destroyed``: si el editor se destruye mientras corre un
    algoritmo de Procesos, llamar a Python desde esa señal cierra QGIS.
    """
    _EDITED_SYMBOLS[:] = [pair for pair in _EDITED_SYMBOLS if not sip.isdeleted(pair[0])]
    _EDITED_SYMBOLS.append((editor, symbol))


def edit_symbol_inline(symbol, layer, parent, on_change, title="", canvas=None, label=""):
    """Edita ``symbol`` dentro del panel, como ArcGIS Pro; ``on_change(símbolo)`` recibe cada cambio.

    Trabaja sobre una copia. Devuelve el panel abierto; si ``parent`` no está dentro de un panel acoplado,
    abre la ventana de siempre, llama a ``on_change`` una vez al aceptar y devuelve ``None``.
    """
    from .inline import FormatSymbolPanel, format_title, open_page, panel_stack

    host = panel_stack(parent)
    if host is None:
        edited = edit_symbol(symbol, layer, parent, title or format_title(symbol, label))
        if edited is not None:
            on_change(edited)
        return None
    editor = FormatSymbolPanel(symbol, layer, on_change, title or format_title(symbol, label), canvas)
    open_page(host, editor)
    return editor


def open_symbol_on_click(tree, column, slot):
    """Un clic en el símbolo de una clase abre su formato, como en ArcGIS Pro (la casilla solo la enciende o apaga)."""
    pressed = {}

    def remember(item, _column):
        pressed["state"] = item.checkState(column)

    def clicked(item, clicked_column):
        plain = QApplication.keyboardModifiers() == Qt.KeyboardModifier.NoModifier
        if clicked_column == column and plain and pressed.get("state") == item.checkState(column):
            slot(item, clicked_column)

    tree.itemPressed.connect(remember)
    tree.itemClicked.connect(clicked)


def color_options_button(combo):
    """Botón de opciones del esquema de color (*Aplicar a relleno / contorno / ambos*) que maneja ``combo``."""
    button = QToolButton()
    button.setIcon(theme.icon("engrane"))
    button.setToolTip(tr("Opciones de esquema de color"))
    button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    menu = QMenu(button)

    def fill():
        menu.clear()
        for index in range(combo.count()):
            action = menu.addAction(tr("Aplicar a ") + combo.itemText(index).lower())
            action.setCheckable(True)
            action.setChecked(index == combo.currentIndex())
            action.triggered.connect(lambda *_, index=index: combo.setCurrentIndex(index))

    menu.aboutToShow.connect(fill)
    fill()
    button.setMenu(menu)
    return button


def event_x(event):
    position = event.position() if hasattr(event, "position") else event.pos()
    return position.x()


def event_y(event):
    position = event.position() if hasattr(event, "position") else event.pos()
    return position.y()


class HistogramWidget(QWidget):
    """Histograma de los valores con los cortes de clase arrastrables (como en ArcGIS Pro).

    Emite :attr:`breaksEdited` con la nueva lista de límites al soltar un corte.
    """

    breaksEdited = pyqtSignal(list)

    MARGIN_LEFT = 8
    MARGIN_RIGHT = 8
    MARGIN_TOP = 8
    MARGIN_BOTTOM = 34
    HANDLE_TOLERANCE = 6

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self._values = []
        self._counts = []
        self._edges = []
        self._classification = None
        self._colors = []
        self._mean = None
        self._dragging = None
        self._format = lambda v: cls.format_number(v, 2, trim_zeros=True)

    def set_data(self, values, classification, colors, number_format=None):
        self._values = cls.clean_values(values)
        self._classification = classification
        self._colors = list(colors)
        if number_format is not None:
            self._format = number_format
        if self._values:
            high = self._values[-1]
            if classification is not None and classification.breaks:
                high = max(high, classification.breaks[-1])
            self._counts, self._edges = cls.histogram(self._values, self._bins(), self._low(), high)
            self._mean = sum(self._values) / len(self._values)
        else:
            self._counts, self._edges, self._mean = [], [], None
        self.update()

    def _bins(self):
        return 40

    def _low(self):
        return self._values[0]

    # -- geometría ---------------------------------------------------------
    DRAG_CURSOR = Qt.CursorShape.SizeHorCursor

    @staticmethod
    def _event_position(event):
        return event_x(event)

    def _plot_rect(self):
        return QRectF(
            self.MARGIN_LEFT,
            self.MARGIN_TOP,
            max(1, self.width() - self.MARGIN_LEFT - self.MARGIN_RIGHT),
            max(1, self.height() - self.MARGIN_TOP - self.MARGIN_BOTTOM),
        )

    def _range(self):
        if not self._edges:
            return 0.0, 1.0
        low, high = self._edges[0], self._edges[-1]
        return (low, high) if high > low else (low, low + 1)

    def _position(self, value):
        rect = self._plot_rect()
        low, high = self._range()
        return rect.left() + (value - low) / (high - low) * rect.width()

    def _value_at(self, x):
        rect = self._plot_rect()
        low, high = self._range()
        return low + (x - rect.left()) / rect.width() * (high - low)

    def _movable_breaks(self):
        if self._classification is None:
            return []
        return self._classification.breaks[:-1]

    def _break_at(self, x):
        for index, value in enumerate(self._movable_breaks()):
            if abs(self._position(value) - x) <= self.HANDLE_TOLERANCE:
                return index
        return None

    # -- pintura -------------------------------------------------------------
    def paintEvent(self, event):  # noqa: N802 - API de Qt
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        palette = self.palette()
        text_color = palette.color(QPalette.ColorRole.WindowText)
        rect = self._plot_rect()
        painter.fillRect(self.rect(), palette.color(QPalette.ColorRole.Base))

        if not self._counts:
            painter.setPen(text_color)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("Sin valores numéricos"))
            return

        top = max(self._counts) or 1
        breaks = self._classification.breaks if self._classification else []
        for index, count in enumerate(self._counts):
            left = self._position(self._edges[index])
            right = self._position(self._edges[index + 1])
            height = rect.height() * count / top
            center = (self._edges[index] + self._edges[index + 1]) / 2
            class_index = cls.class_index(center, breaks) if breaks else 0
            color = QColor(self._colors[class_index]) if 0 <= class_index < len(self._colors) else QColor("#9aa5b1")
            painter.fillRect(QRectF(left, rect.bottom() - height, max(1.0, right - left - 1), height), color)

        axis_pen = QPen(text_color)
        axis_pen.setWidthF(1)
        painter.setPen(axis_pen)
        painter.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.right(), rect.bottom()))

        if self._mean is not None:
            mean_pen = QPen(QColor("#d23c3c"))
            mean_pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(mean_pen)
            x = self._position(self._mean)
            painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))

        handle_pen = QPen(text_color)
        handle_pen.setWidthF(1.5)
        for value in self._movable_breaks():
            x = self._position(value)
            painter.setPen(handle_pen)
            painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            painter.setBrush(palette.color(QPalette.ColorRole.Highlight))
            painter.drawRect(QRectF(x - 3, rect.top(), 6, 8))

        painter.setPen(text_color)
        low, high = self._range()
        label_rect = QRectF(rect.left(), rect.bottom() + 4, rect.width(), 16)
        painter.drawText(label_rect, Qt.AlignmentFlag.AlignLeft, self._format(low))
        painter.drawText(label_rect, Qt.AlignmentFlag.AlignRight, self._format(high))
        if self._mean is not None:
            painter.drawText(
                QRectF(rect.left(), rect.bottom() + 18, rect.width(), 16),
                Qt.AlignmentFlag.AlignHCenter,
                tr("Media: {format}   ·   n = {values}").format(format=self._format(self._mean), values=len(self._values)),
            )

    # -- arrastre ------------------------------------------------------------
    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = self._break_at(self._event_position(event))

    def mouseMoveEvent(self, event):  # noqa: N802
        x = self._event_position(event)
        if self._dragging is None:
            cursor = self.DRAG_CURSOR if self._break_at(x) is not None else Qt.CursorShape.ArrowCursor
            self.setCursor(cursor)
            return
        breaks = self._classification.breaks
        index = self._dragging
        lower = breaks[index - 1] if index > 0 else self._classification.minimum
        upper = breaks[index + 1]
        span = upper - lower
        epsilon = span * 1e-3 if span > 0 else 1e-9
        value = min(max(self._value_at(x), lower + epsilon), upper - epsilon)
        breaks[index] = value
        self.update()

    def mouseReleaseEvent(self, event):  # noqa: N802
        if self._dragging is not None:
            self._dragging = None
            self.breaksEdited.emit(list(self._classification.breaks))
