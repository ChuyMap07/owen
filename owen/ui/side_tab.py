"""Pestaña vertical «Owen» pegada al borde derecho de QGIS que abre/cierra el panel."""

from qgis.PyQt.QtCore import QRect, QSize, Qt
from qgis.PyQt.QtGui import QColor, QFont, QPainter
from qgis.PyQt.QtWidgets import QSizePolicy, QToolBar, QToolButton
from ..core.i18n import tr


def _enum(owner, scoped, name):
    """Acceso a enums compatible con Qt5 (plano) y Qt6 (con ámbito)."""
    value = getattr(owner, name, None)
    return value if value is not None else getattr(getattr(owner, scoped), name)


class VerticalTabButton(QToolButton):
    """Botón con el texto girado 90° (se lee de arriba abajo), como una pestaña lateral."""

    def __init__(self, text, parent=None, icon_path=None):
        super().__init__(parent)
        self._text = text
        self._icon = None
        if icon_path:
            from qgis.PyQt.QtGui import QIcon
            self._icon = QIcon(icon_path)
        self.setCheckable(True)
        self.setToolTip(tr("Mostrar u ocultar Owen"))
        self.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))
        font = QFont(self.font())
        font.setBold(True)
        self.setFont(font)
        self.setSizePolicy(_enum(QSizePolicy, "Policy", "Fixed"), _enum(QSizePolicy, "Policy", "Fixed"))

    def sizeHint(self):
        fm = self.fontMetrics()
        width = fm.horizontalAdvance(self._text) if hasattr(fm, "horizontalAdvance") else fm.width(self._text)
        extra = 26 if self._icon is not None else 0
        return QSize(max(fm.height() + 14, 26), width + 28 + extra)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(_enum(QPainter, "RenderHint", "Antialiasing"))
        rect = self.rect().adjusted(1, 1, -1, -1)
        if self.isChecked():
            bg, fg = QColor("#0f766e"), QColor("#ffffff")
        elif self.underMouse():
            bg, fg = QColor("#ccfbf1"), QColor("#134e4a")
        else:
            bg, fg = QColor("#f0fdfa"), QColor("#134e4a")
        p.setPen(QColor("#0f766e"))
        p.setBrush(bg)
        p.drawRoundedRect(rect, 6, 6)
        top = 0
        if self._icon is not None:
            size = min(self.width() - 6, 20)
            self._icon.paint(p, QRect((self.width() - size) // 2, 6, size, size))
            top = size + 6
        p.setPen(fg)
        p.translate(self.width(), top)
        p.rotate(90)
        p.drawText(QRect(0, 0, self.height() - top, self.width()), _enum(Qt, "AlignmentFlag", "AlignCenter"),
                   self._text)
        p.end()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


class SideTabBar(QToolBar):
    """Barra fina en el borde derecho con la pestaña «Owen»."""

    def __init__(self, main_window, on_toggle):
        super().__init__("Owen", main_window)
        self.setObjectName("OwenSideTab")
        self.setProperty("owen_chat", True)     # sigue a la vista al abrir un layout en su pestaña (multimap/manager.py)
        self.setMovable(False)
        self.setFloatable(False)
        self.setOrientation(_enum(Qt, "Orientation", "Vertical"))
        self.setStyleSheet("QToolBar { border: none; spacing: 0; padding: 2px; }")
        import os
        icon = os.path.join(os.path.dirname(os.path.dirname(__file__)), "resources", "owen.svg")
        self.button = VerticalTabButton("Owen", self, icon)
        self.button.toggled.connect(on_toggle)
        self.addWidget(self.button)
        main_window.addToolBar(_enum(Qt, "ToolBarArea", "RightToolBarArea"), self)

    def set_checked(self, checked):
        if self.button.isChecked() != checked:
            self.button.blockSignals(True)
            self.button.setChecked(checked)
            self.button.blockSignals(False)
            self.button.update()
