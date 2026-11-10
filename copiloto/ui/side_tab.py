"""Pestaña vertical «Copiloto» pegada al borde derecho de QGIS que abre/cierra el panel."""

from qgis.PyQt.QtCore import QRect, QSize, Qt
from qgis.PyQt.QtGui import QColor, QFont, QPainter
from qgis.PyQt.QtWidgets import QSizePolicy, QToolBar, QToolButton


def _enum(owner, scoped, name):
    """Acceso a enums compatible con Qt5 (plano) y Qt6 (con ámbito)."""
    value = getattr(owner, name, None)
    return value if value is not None else getattr(getattr(owner, scoped), name)


class VerticalTabButton(QToolButton):
    """Botón con el texto girado 90° (se lee de arriba abajo), como una pestaña lateral."""

    def __init__(self, text, parent=None):
        super().__init__(parent)
        self._text = text
        self.setCheckable(True)
        self.setToolTip("Mostrar u ocultar Copiloto")
        self.setCursor(_enum(Qt, "CursorShape", "PointingHandCursor"))
        font = QFont(self.font())
        font.setBold(True)
        self.setFont(font)
        self.setSizePolicy(_enum(QSizePolicy, "Policy", "Fixed"), _enum(QSizePolicy, "Policy", "Fixed"))

    def sizeHint(self):
        fm = self.fontMetrics()
        width = fm.horizontalAdvance(self._text) if hasattr(fm, "horizontalAdvance") else fm.width(self._text)
        return QSize(fm.height() + 14, width + 28)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(_enum(QPainter, "RenderHint", "Antialiasing"))
        rect = self.rect().adjusted(1, 1, -1, -1)
        if self.isChecked():
            bg, fg = QColor("#2e7d32"), QColor("#ffffff")
        elif self.underMouse():
            bg, fg = QColor("#c8e6c9"), QColor("#1b5e20")
        else:
            bg, fg = QColor("#e8f5e9"), QColor("#1b5e20")
        p.setPen(QColor("#2e7d32"))
        p.setBrush(bg)
        p.drawRoundedRect(rect, 6, 6)
        p.setPen(fg)
        p.translate(self.width(), 0)
        p.rotate(90)
        p.drawText(QRect(0, 0, self.height(), self.width()), _enum(Qt, "AlignmentFlag", "AlignCenter"), self._text)
        p.end()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


class SideTabBar(QToolBar):
    """Barra fina en el borde derecho con la pestaña «Copiloto»."""

    def __init__(self, main_window, on_toggle):
        super().__init__("Copiloto", main_window)
        self.setObjectName("CopilotoSideTab")
        self.setMovable(False)
        self.setFloatable(False)
        self.setOrientation(_enum(Qt, "Orientation", "Vertical"))
        self.setStyleSheet("QToolBar { border: none; spacing: 0; padding: 2px; }")
        self.button = VerticalTabButton("Copiloto", self)
        self.button.toggled.connect(on_toggle)
        self.addWidget(self.button)
        main_window.addToolBar(_enum(Qt, "ToolBarArea", "RightToolBarArea"), self)

    def set_checked(self, checked):
        if self.button.isChecked() != checked:
            self.button.blockSignals(True)
            self.button.setChecked(checked)
            self.button.blockSignals(False)
            self.button.update()
