"""Pestañas verticales pegadas al borde derecho de QGIS: «Owen», «Catálogo» (con los mapas en pestañas) y «Simbología»
(mientras está abierta). Abren y cierran su panel."""

from qgis.PyQt.QtCore import QRect, QSize, Qt
from qgis.PyQt.QtGui import QColor, QFont, QIcon, QPainter
from qgis.PyQt.QtWidgets import QSizePolicy, QToolBar, QToolButton, QWidget
from ..core.i18n import tr
from . import theme


def _enum(owner, scoped, name):
    """Acceso a enums compatible con Qt5 (plano) y Qt6 (con ámbito)."""
    value = getattr(owner, name, None)
    return value if value is not None else getattr(getattr(owner, scoped), name)


class VerticalTabButton(QToolButton):
    """Botón con el texto girado 90° (se lee de arriba abajo), como una pestaña lateral."""

    def __init__(self, text, parent=None, icon=None, tip=""):
        super().__init__(parent)
        self._text = text
        self._icon, self._drawn = icon, {}        # un QIcon, o una función que lo dibuja en el color que se le pida
        self.setCheckable(True)
        self.setToolTip(tip)
        self.setAccessibleName(text)
        self.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))
        font = QFont(self.font())
        font.setBold(True)
        self.setFont(font)
        self.setSizePolicy(_enum(QSizePolicy, "Policy", "Fixed"), _enum(QSizePolicy, "Policy", "Fixed"))

    def set_face(self, text, icon, tip):
        self._text, self._icon, self._drawn = text, icon, {}
        self.setToolTip(tip)
        self.setAccessibleName(text)
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        fm = self.fontMetrics()
        width = fm.horizontalAdvance(self._text) if hasattr(fm, "horizontalAdvance") else fm.width(self._text)
        extra = 26 if self._icon is not None else 0
        return QSize(max(fm.height() + 14, 26), width + 28 + extra)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _event):
        """Con los colores de la interfaz de Owen, según el tema claro u oscuro de QGIS. En reposo no lleva fondo, para que
        la barra se pierda en la ventana; la abierta se distingue por su tinte y la raya verde del lado del panel."""
        t = theme.tokens(self)
        p = QPainter(self)
        p.setRenderHint(_enum(QPainter, "RenderHint", "Antialiasing"))
        p.setPen(_enum(Qt, "PenStyle", "NoPen"))
        rect, on, over = self.rect().adjusted(1, 1, -1, -1), self.isChecked(), self.underMouse()
        color = t["accent_text"] if on else t["text_primary"] if over else t["text_secondary"]
        if on or over:
            p.setBrush(QColor(t["accent_soft"] if on else t["bg_elevated"]))
            p.drawRoundedRect(rect, 6, 6)
        if on:
            p.setBrush(QColor(t["accent"]))
            p.drawRoundedRect(QRect(rect.left(), rect.top() + 6, 3, rect.height() - 12), 1.5, 1.5)
        top = 0
        if self._icon is not None:
            size = min(self.width() - 8, 18)
            if not (on or over):
                p.setOpacity(0.8)
            self._icon_in(color).paint(p, QRect((self.width() - size) // 2 + 1, 8, size, size))
            p.setOpacity(1.0)
            top = size + 8
        p.setPen(QColor(color))
        p.translate(self.width(), top)
        p.rotate(90)
        p.drawText(QRect(0, 0, self.height() - top, self.width()), _enum(Qt, "AlignmentFlag", "AlignCenter"),
                   self._text)
        p.end()

    def _icon_in(self, color):
        """El icono: fijo, o dibujado en el color del texto si se dio una función `icono(color)`."""
        if not callable(self._icon):
            return self._icon
        if color not in self._drawn:
            self._drawn[color] = self._icon(color)
        return self._drawn[color]

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


class SideTabBar(QToolBar):
    """Barra fina en el borde derecho con la pestaña «Owen» y las que se le agreguen."""

    def __init__(self, main_window, on_toggle):
        super().__init__("Owen", main_window)
        self.setObjectName("OwenSideTab")
        self.setProperty("owen_chat", True)     # sigue a la vista al abrir un layout en su pestaña (multimap/manager.py)
        self.setMovable(False)
        self.setFloatable(False)
        self.setOrientation(_enum(Qt, "Orientation", "Vertical"))
        self.setStyleSheet("QToolBar { border: none; spacing: 2px; padding: 2px; }")
        from ..core import persona, settings
        from .mascot import logo_path
        who = settings.persona()
        self._gap = QWidget()
        self._gap_place = self.addWidget(self._gap)
        self._gap_place.setVisible(False)
        self.button = VerticalTabButton(who.name, self, QIcon(logo_path(who)),
                                        tip=persona.voice(tr("Mostrar u ocultar Owen"), who))
        self.button.toggled.connect(on_toggle)
        self.addWidget(self.button)
        main_window.addToolBar(_enum(Qt, "ToolBarArea", "RightToolBarArea"), self)

    def set_persona(self, who):
        """La pestaña lleva el nombre y el logo del asistente elegido."""
        from ..core import persona
        from .mascot import logo_path
        self.button.set_face(who.name, QIcon(logo_path(who)), persona.voice(tr("Mostrar u ocultar Owen"), who))

    def drop(self, height):
        """Hueco arriba: en un layout esta barra empieza más arriba y sin él las pestañas subirían."""
        height -= self.layout().spacing()            # la separación que la barra pone después del hueco
        self._gap.setFixedHeight(max(0, height))
        self._gap_place.setVisible(height > 0)

    def add_tab(self, text, icon, tip, on_toggle):
        """Otra pestaña debajo de la de Owen. Para quitarla: `removeAction(boton.place)`."""
        button = VerticalTabButton(text, self, icon, tip)
        button.toggled.connect(on_toggle)
        button.place = self.addWidget(button)
        return button

    def set_checked(self, checked, button=None):
        button = button or self.button
        if button.isChecked() != checked:
            button.blockSignals(True)
            button.setChecked(checked)
            button.blockSignals(False)
            button.update()
