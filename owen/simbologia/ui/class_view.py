"""Aspecto de las clases como en el panel de ArcGIS Pro: tabla con cuadrícula, división movible e histograma vertical."""

import math

from qgis.PyQt.QtCore import QEvent, QPointF, QRectF, QSize, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPalette, QPen, QPixmap, QPolygonF
from qgis.PyQt.QtWidgets import QCheckBox, QHBoxLayout, QSizePolicy, QSplitter, QSplitterHandle, QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget
from qgis.core import QgsMarkerSymbol, QgsUnitTypes

from . import theme
from .theme import ACCENT
from .widgets import HistogramWidget, event_y, symbol_icon
from ..i18n import tr

ROW_HEIGHT = 27
CHECK_WIDTH = 26
SYMBOL_WIDTH = 46
ARROW_WIDTH = 18
#: Lo que el editor de la celda no debe cambiar: se dibuja antes del texto, como «≤ 38» en ArcGIS Pro.
UPPER_PREFIX = "≤   "
#: Pestañas internas (Clases, Histograma, Escalas) y de texto (Galería, Propiedades).
TEXT_TABS = f"""
QTabBar::tab {{ border: none; background: transparent; padding: 4px 8px; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ border-bottom: 2px solid {ACCENT}; }}
QTabBar::tab:hover:!selected {{ background: rgba(128, 128, 128, 50); }}
"""


#: Iconos sueltos con una raya azul bajo la pestaña activa, como en ArcGIS Pro.
ICON_TABS = f"""
QTabBar::tab {{ border: none; background: transparent; padding: 3px 4px; border-bottom: 3px solid transparent; }}
QTabBar::tab:selected {{ border-bottom: 3px solid {ACCENT}; }}
QTabBar::tab:hover:!selected {{ background: rgba(128, 128, 128, 50); }}
"""

#: Pestañas dentro de un panel (Clases, Histograma…): cajas unidas a su página. El estilo está en ``theme.SHEET``.
INNER_TABS = "cajas"


def style_tabs(tabs, style):
    """Da el estilo solo a la barra: puesto en el QTabWidget lo recalculaban todos los controles de dentro."""
    if style == INNER_TABS:
        tabs.setObjectName(INNER_TABS)
        return
    tabs.tabBar().setDrawBase(False)
    tabs.tabBar().setStyleSheet(style)


def faded(color, alpha=90):
    result = QColor(color)
    result.setAlpha(alpha)
    return result


class ClassRowDelegate(QStyledItemDelegate):
    """Filas altas con cuadrícula; en la columna del símbolo, casilla | símbolo centrado | flecha."""

    def __init__(self, tree, symbol_column=0, upper_column=None, arrow=True):
        super().__init__(tree)
        self.arrow = arrow
        self.symbol_column = symbol_column
        self.upper_column = upper_column

    def initStyleOption(self, option, index):  # noqa: N802 - API de Qt
        super().initStyleOption(option, index)
        if index.column() == self.symbol_column and not index.data(Qt.ItemDataRole.DisplayRole):
            option.icon = QIcon()
        elif index.column() == self.upper_column and option.text:
            option.text = UPPER_PREFIX + option.text

    def sizeHint(self, option, index):  # noqa: N802
        size = super().sizeHint(option, index)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        height = icon.actualSize(QSize(64, 64)).height() + 6 if isinstance(icon, QIcon) and not icon.isNull() else 0
        width = size.width()
        if index.column() == self.symbol_column and not index.data(Qt.ItemDataRole.DisplayRole):
            width = SYMBOL_WIDTH + ARROW_WIDTH + (CHECK_WIDTH if _checkable(index) else 0)
        return QSize(width, max(ROW_HEIGHT, height, size.height()))

    def paint(self, painter, option, index):
        if not index.row() % 2:  # el fondo de la tabla es el de la página; las filas alternan otros dos
            painter.fillRect(option.rect, QColor(theme.colors()["row"]))
        super().paint(painter, option, index)
        painter.save()
        rect = option.rect
        grid = faded(option.palette.color(QPalette.ColorRole.WindowText), 45)
        painter.setPen(QPen(grid, 1))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.drawLine(rect.topRight(), rect.bottomRight())
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if index.column() == self.symbol_column and isinstance(icon, QIcon) and not index.data(Qt.ItemDataRole.DisplayRole):
            left = rect.left()
            if _checkable(index):
                left += CHECK_WIDTH
                painter.drawLine(left, rect.top(), left, rect.bottom())
            arrow = rect.right() - ARROW_WIDTH / 2
            icon.paint(painter, int(left + 2), rect.top() + 3, int(rect.right() - ARROW_WIDTH - left - 2), rect.height() - 6)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(Qt.PenStyle.NoPen if not self.arrow else QPen(faded(option.palette.color(QPalette.ColorRole.WindowText), 190), 1.3))
            middle = rect.center().y()
            painter.drawPolyline(QPolygonF([QPointF(arrow - 3.5, middle - 1.5), QPointF(arrow, middle + 2), QPointF(arrow + 3.5, middle - 1.5)]))
        painter.restore()


class ScaleRangeDelegate(ClassRowDelegate):
    """Barra de 1:100 000 000 (izquierda) a 1:100 (derecha) con la parte en la que se dibuja la clase, como en ArcGIS Pro."""

    FAR, NEAR = 8.0, 2.0  # potencias de diez de la escala

    def __init__(self, tree):
        super().__init__(tree, symbol_column=0, arrow=False)

    @classmethod
    def fraction(cls, scale, default):
        if not scale:
            return default
        return min(1.0, max(0.0, (cls.FAR - math.log10(scale)) / (cls.FAR - cls.NEAR)))

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        minimum, maximum = index.data(Qt.ItemDataRole.UserRole) or (0, 0)
        rect = QRectF(option.rect).adjusted(8, 0, -8, 0)
        middle = rect.center().y()
        color = option.palette.color(QPalette.ColorRole.WindowText)
        start = rect.left() + rect.width() * self.fraction(minimum, 0.0)
        end = rect.left() + rect.width() * self.fraction(maximum, 1.0)
        painter.save()
        painter.fillRect(QRectF(rect.left(), middle - 1, rect.width(), 2), faded(color, 70))
        painter.fillRect(QRectF(start, middle - 2, max(2.0, end - start), 4), faded(color, 200))
        for x in (start, end):
            painter.fillRect(QRectF(x - 2, middle - 6, 4, 12), color)
        painter.restore()


def _checkable(index):
    return index.data(Qt.ItemDataRole.CheckStateRole) is not None


def style_class_table(tree, symbol_column=0, upper_column=None, arrow=True):
    """Da a ``tree`` el aspecto de la tabla de clases de ArcGIS Pro."""
    delegate = ClassRowDelegate(tree, symbol_column, upper_column, arrow)
    tree.setItemDelegate(delegate)
    tree.class_delegate = delegate  # Qt no se queda con el delegado
    tree.setAlternatingRowColors(True)
    tree.setIndentation(0)
    tree.setUniformRowHeights(False)
    tree.header().setMinimumSectionSize(30)
    tree.header().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    return delegate


def add_header_check(tree, on_toggled):
    """Casilla del encabezado que enciende o apaga todas las clases (tri-estado cuando hay de los dos)."""
    header = tree.header()
    tree.headerItem().setText(0, " " * 7 + tree.headerItem().text(0) + "   ")  # hueco para la casilla
    check = QCheckBox(header)
    check.setToolTip(tr("Mostrar u ocultar todas las clases"))
    check.setGeometry(3, 0, 20, max(20, header.sizeHint().height()))
    check.clicked.connect(lambda *_: on_toggled(check.checkState() != Qt.CheckState.Unchecked))
    return check


def set_header_check(check, flags):
    flags = list(flags)
    state = Qt.CheckState.Checked if all(flags) else (Qt.CheckState.PartiallyChecked if any(flags) else Qt.CheckState.Unchecked)
    blocked = check.blockSignals(True)
    check.setTristate(state == Qt.CheckState.PartiallyChecked)
    check.setCheckState(state)
    check.blockSignals(blocked)


class _DotHandle(QSplitterHandle):
    def paintEvent(self, event):  # noqa: N802 - API de Qt
        painter = QPainter(self)
        color = self.palette().color(QPalette.ColorRole.WindowText)
        middle = self.height() // 2
        painter.setPen(QPen(faded(color, 80), 1))
        painter.drawLine(0, middle - 2, self.width(), middle - 2)
        painter.drawLine(0, middle + 2, self.width(), middle + 2)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(faded(color, 220))
        for shift in (-7, 0, 7):
            painter.drawEllipse(QPointF(self.width() / 2 + shift, middle), 2.2, 2.2)


class FitHeight(QWidget):
    """Reserva el alto que piden sus filas a este ancho: una división no lo hace y las encimaba si una etiqueta pasaba arriba."""

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._fit()

    def event(self, event):
        done = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest:
            self._fit()
        return done

    def _fit(self):
        layout = self.layout()
        if layout is not None and layout.hasHeightForWidth():
            height = layout.minimumHeightForWidth(self.width())
            if height != self.minimumHeight():
                self.setMinimumHeight(height)


class DotSplitter(QSplitter):
    """División horizontal con tres puntos, como la que separa los campos de la tabla en ArcGIS Pro."""

    def __init__(self, top, bottom, parent=None):
        super().__init__(Qt.Orientation.Vertical, parent)
        self.setChildrenCollapsible(False)
        self.setHandleWidth(11)
        self.addWidget(top)
        self.addWidget(bottom)
        self.setStretchFactor(0, 0)
        self.setStretchFactor(1, 1)
        self.handle(1).setToolTip(tr("Arrastra para dar más espacio a una parte"))

    def createHandle(self):  # noqa: N802
        return _DotHandle(self.orientation(), self)


class Switch(QCheckBox):
    """Interruptor deslizante, como los de ArcGIS Pro (*Habilitar filtros de visualización*, *Aplicar automáticamente*)."""

    PILL = QSize(32, 16)

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def sizeHint(self):  # noqa: N802
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + self.PILL.width() + 18, max(24, super().sizeHint().height()))

    def minimumSizeHint(self):  # noqa: N802
        return QSize(140, self.sizeHint().height())  # si no cabe, el texto se recorta y el interruptor sigue a la vista

    def hitButton(self, position):  # noqa: N802
        return self.rect().contains(position)

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        text = self.palette().color(QPalette.ColorRole.WindowText)
        if not self.isEnabled():
            text = faded(text, 110)
        painter.setPen(text)
        shown = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width() - self.PILL.width() - 12)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, shown)
        left = self.fontMetrics().horizontalAdvance(shown) + 8
        top = (self.height() - self.PILL.height()) / 2
        on = self.isChecked()
        painter.setPen(QPen(text, 1) if self.hasFocus() else Qt.PenStyle.NoPen)
        painter.setBrush(QColor(ACCENT) if on and self.isEnabled() else faded(text, 90))
        painter.drawRoundedRect(QRectF(left, top, self.PILL.width(), self.PILL.height()), 8, 8)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("white"))
        painter.drawEllipse(QRectF(left + (self.PILL.width() - 14 if on else 2), top + 2, 12, 12))


class Section(QWidget):
    """Sección plegable con título en negrita, como las de ArcGIS Pro. Los controles van en ``body``."""

    def __init__(self, title, collapsed=True, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.header = QToolButton()
        self.header.setText(title)
        self.header.setCheckable(True)
        self.header.setAutoRaise(True)
        self.header.setStyleSheet("QToolButton { border: none; font-weight: bold; padding: 2px 0; background: transparent; }")
        self.header.setIconSize(QSize(10, 10))
        self.header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.body = QWidget()
        layout.addWidget(self.header)
        layout.addWidget(self.body)
        self.header.toggled.connect(self._show)
        self.header.setChecked(not collapsed)
        self._show(not collapsed)

    def _show(self, opened):
        self.header.setIcon(theme.icon(("abajo_" if opened else "derecha_") + theme.colors()["tone"]))
        self.body.setVisible(opened)


def tab_page(content, more=None):
    """Página de una pestaña con ``content`` (disposición o control) y, si hay, su botón «Más» arriba a la derecha."""
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.setContentsMargins(4, 6, 4, 4)
    if more is not None:
        layout.addWidget(more, 0, Qt.AlignmentFlag.AlignRight)
    if isinstance(content, QWidget):
        layout.addWidget(content, 1)
    else:
        layout.addLayout(content)
        layout.addStretch(1)
    return page


class FieldSection(Section):
    """Sección que se enciende al elegir un campo y se apaga al quitarlo, como en *Variar la simbología por atributo*."""

    toggled = pyqtSignal(bool)

    def __init__(self, title, parent=None):
        super().__init__(title, True, parent)
        self._checked = False
        self.on_clear = None  # vacía los campos al apagar

    def isChecked(self):  # noqa: N802 - mismos nombres que QGroupBox
        return self._checked

    def setChecked(self, checked):  # noqa: N802
        if checked == self._checked:
            return
        self._checked = checked
        if not checked and self.on_clear is not None:
            self.on_clear()
        self.toggled.emit(checked)

    def setCollapsed(self, collapsed):  # noqa: N802
        self.header.setChecked(not collapsed)


class FoldBox(Section):
    """Sección plegable que puede llevar casilla, con los métodos de ``QgsCollapsibleGroupBox`` que usan los paneles."""

    toggled = pyqtSignal(bool)

    def __init__(self, title, parent=None):
        super().__init__(title, False, parent)
        self.check = None

    def setCheckable(self, _checkable):  # noqa: N802 - mismos nombres que QGroupBox
        self.check = QCheckBox()
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        layout = self.layout()
        layout.removeWidget(self.header)
        row.addWidget(self.header)
        row.addWidget(self.check)
        row.addStretch(1)
        layout.insertLayout(0, row)
        self.check.toggled.connect(self._on_checked)
        self._on_checked(False)

    def _on_checked(self, checked):
        self.body.setEnabled(checked)
        if checked:
            self.setCollapsed(False)
        self.toggled.emit(checked)

    def isChecked(self):  # noqa: N802
        return self.check is None or self.check.isChecked()

    def setChecked(self, checked):  # noqa: N802
        self.check.setChecked(checked)

    def setCollapsed(self, collapsed):  # noqa: N802
        self.header.setChecked(not collapsed)

    def isCollapsed(self):  # noqa: N802
        return not self.header.isChecked()


def flat_more_button(button):
    """«Más ▾» sin marco, a la derecha de las herramientas de la tabla."""
    button.setText(tr("Más"))
    button.setAutoRaise(True)
    button.setStyleSheet(
        f'QToolButton {{ padding: 3px 18px 3px 4px; }} QToolButton::menu-indicator {{ image: url("{theme.ICONS.replace(chr(92), "/")}/'
        f'abajo_{theme.colors()["tone"]}.svg"); width: 10px; subcontrol-position: right center; right: 4px; }}')
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
    return button


def color_swatch(color):
    """Muestra de un color para la tabla, como en ArcGIS Pro."""
    pixmap = QPixmap(22, 20)
    pixmap.fill(QColor(color))
    return QIcon(pixmap)


def class_icon(symbol):
    """Icono de una clase; los marcadores salen a su tamaño (hasta 40 px) y la fila crece con ellos, como en ArcGIS Pro."""
    side = 18
    if isinstance(symbol, QgsMarkerSymbol):
        pixels = {"pt": 96 / 72, "px": 1.0}.get(QgsUnitTypes.toAbbreviatedString(symbol.outputUnit()), 96 / 25.4)
        size = symbol.size() * pixels
        if size > 36:  # más grande no cabe: se dibuja entero, reducido
            symbol = symbol.clone()
            symbol.setSize(symbol.size() * 36 / size)
        side = int(min(40, max(side, size + 4)))
    return symbol_icon(symbol, QSize(max(24, side), side))


class ClassHistogram(HistogramWidget):
    """Histograma vertical de las clases, como el de ArcGIS Pro.

    El mínimo va arriba y el máximo abajo: barra con el color de cada clase, cortes arrastrables con su valor a la
    izquierda, conteos en gris a la derecha y la media como una línea con ``x̄``.
    """

    MARGIN_TOP = 26
    MARGIN_BOTTOM = 26
    BAR_WIDTH = 26

    def _bins(self):
        """ArcGIS Pro dibuja 10 barras con los 25 valores de prueba; con más datos se afina hasta 40."""
        return max(10, min(40, int(2 * len(self._values) ** 0.5)))

    def _low(self):
        minimum = getattr(self._classification, "minimum", None)
        return self._values[0] if minimum is None else min(self._values[0], minimum)

    def _bar_left(self):
        metrics = self.fontMetrics()
        widest = max((metrics.horizontalAdvance(self._format(v)) for v in self._movable_breaks()), default=0)
        return min(max(70, widest + 26), max(70, self.width() // 2 - self.BAR_WIDTH))

    def _plot_rect(self):
        left = self._bar_left() + self.BAR_WIDTH + 1
        return QRectF(left, self.MARGIN_TOP, max(1, self.width() - left - 28),
                      max(1, self.height() - self.MARGIN_TOP - self.MARGIN_BOTTOM))

    def _position(self, value):
        rect, (low, high) = self._plot_rect(), self._range()
        return rect.top() + (value - low) / (high - low) * rect.height()

    def _value_at(self, position):
        rect, (low, high) = self._plot_rect(), self._range()
        return low + (position - rect.top()) / rect.height() * (high - low)

    @staticmethod
    def _event_position(event):
        return event_y(event)

    DRAG_CURSOR = Qt.CursorShape.SizeVerCursor

    def paintEvent(self, event):  # noqa: N802 - API de Qt
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        text = self.palette().color(QPalette.ColorRole.WindowText)
        painter.setPen(text)
        if not self._counts:
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("Sin valores numéricos"))
            return
        left = self._bar_left()
        low, high = self._range()
        self._paint_counts(painter, text)
        start = low
        for upper, color in zip(self._classification.breaks if self._classification else [], self._colors):
            a, b = self._position(max(low, min(high, start))), self._position(max(low, min(high, upper)))
            painter.fillRect(QRectF(left, a, self.BAR_WIDTH, max(0.0, b - a)), QColor(color))
            start = upper
        self._paint_marks(painter, text, left)

    def _paint_counts(self, painter, text):
        rect, top = self._plot_rect(), max(self._counts, default=0) or 1
        for index, count in enumerate(self._counts):
            start, end = self._position(self._edges[index]), self._position(self._edges[index + 1])
            if count:
                painter.fillRect(QRectF(rect.left(), start + 0.5, max(2.0, rect.width() * count / top), max(1.0, end - start - 1)), faded(text, 60))

    def _paint_marks(self, painter, text, left):
        """La media, los cortes con su valor y los dos extremos."""
        rect, (low, high) = self._plot_rect(), self._range()
        if self._mean is not None:
            y = self._position(self._mean)
            painter.setPen(QPen(text, 1.2))
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right() + 4, y))
            painter.drawText(QRectF(rect.right() + 6, y - 9, 20, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "x̄")

        for value in self._movable_breaks():
            y = self._position(value)
            painter.setPen(QPen(QColor("white"), 1.6))
            painter.drawLine(QPointF(left, y), QPointF(left + self.BAR_WIDTH, y))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(text)
            painter.drawPolygon(QPolygonF([QPointF(left - 11, y - 5), QPointF(left - 2, y), QPointF(left - 11, y + 5)]))
            painter.setPen(text)
            painter.drawText(QRectF(0, y - 9, left - 14, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self._format(value))

        painter.setPen(text)
        if not self._counts:  # sin datos, los extremos ya están a la izquierda
            return
        center = left + self.BAR_WIDTH / 2
        painter.drawText(QRectF(center - 80, 0, 160, self.MARGIN_TOP - 4), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom, self._format(low))
        painter.drawText(QRectF(center - 80, rect.bottom() + 4, 160, 18), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, self._format(high))


class RampHistogram(ClassHistogram):
    """Barra vertical con la rampa (o una cuña que crece, en *Símbolos proporcionales*) y el histograma al lado.

    Los dos extremos del rango se arrastran, como en ArcGIS Pro; al soltarlos se emite :attr:`rangeEdited`.
    """

    rangeEdited = pyqtSignal(float, float)

    def __init__(self, wedge=False, parent=None):
        super().__init__(parent)
        self.wedge = wedge
        self._limits = [0.0, 1.0]
        self._ramp = None
        self._color = QColor("#4e79a7")
        self.breaksEdited.connect(lambda *_: self.rangeEdited.emit(*self._limits))

    def set_range(self, values, low, high, ramp=None, color=None, number_format=None):
        low, high = float(low), float(high)
        self._limits = [low, max(low, high)]
        self._ramp = ramp.clone() if ramp is not None else None
        if color is not None:
            self._color = QColor(color)
        self.set_data(values, _Limits(self._limits), [], number_format)

    def _range(self):
        if self._edges:
            return super()._range()
        low, high = self._limits
        return (low, high) if high > low else (low, low + 1)

    def _movable_breaks(self):
        return self._limits

    def _break_at(self, position):
        return super()._break_at(position) if self._values else None  # sin datos es solo una muestra de la rampa

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._dragging is None:
            super().mouseMoveEvent(event)
            return
        low, high = self._range()
        gap = (high - low) * 1e-3
        value = min(max(self._value_at(self._event_position(event)), low), high)
        if self._dragging == 0:
            self._limits[0] = min(value, self._limits[1] - gap)
        else:
            self._limits[1] = max(value, self._limits[0] + gap)
        self.update()

    def _paint_bar(self, painter, left):
        rect = self._plot_rect()
        start, end = self._position(self._limits[0]), self._position(self._limits[1])
        bar = QRectF(left, rect.top(), self.BAR_WIDTH, rect.height())
        for row in range(int(rect.height() // 5) + 1):  # cuadros: se ve lo transparente de la rampa
            for column in range(self.BAR_WIDTH // 5 + 1):
                square = QRectF(left + column * 5, rect.top() + row * 5, 5, 5).intersected(bar)
                painter.fillRect(square, QColor("#ffffff" if (row + column) % 2 else "#cccccc"))
        if self.wedge:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._color)
            right, narrow = left + self.BAR_WIDTH, left + self.BAR_WIDTH * 0.3
            painter.drawPolygon(QPolygonF([
                QPointF(left, rect.top()), QPointF(narrow, rect.top()), QPointF(narrow, start), QPointF(right, end),
                QPointF(right, rect.bottom()), QPointF(left, rect.bottom()),
            ]))
        elif self._ramp is not None:
            gradient = QLinearGradient(QPointF(left, start), QPointF(left, max(start + 1, end)))
            for step in range(33):
                gradient.setColorAt(step / 32, self._ramp.color(step / 32))
            painter.fillRect(bar, gradient)

    def paintEvent(self, event):  # noqa: N802 - API de Qt
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        text = self.palette().color(QPalette.ColorRole.WindowText)
        left = self._bar_left()
        self._paint_counts(painter, text)
        self._paint_bar(painter, left)
        self._paint_marks(painter, text, left)


class _Limits:
    """Lo mínimo de una clasificación que usa el histograma: el inicio y los cortes."""

    def __init__(self, limits):
        self.minimum = limits[0]
        self.breaks = limits
