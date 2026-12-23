# -*- coding: utf-8 -*-
"""Página de una escena 3D en la vista central, junto a los mapas y los Layouts. Arriba deja el hueco de la barra de
pestañas (viaja aquí mientras la escena está a la vista), luego los controles de Owen y debajo la vista 3D de QGIS."""

from qgis.PyQt.QtCore import QTimer, Qt
from qgis.PyQt.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QMenu, QToolButton, QVBoxLayout, QWidget

from ..core.i18n import tr
from .attribute_table import _StripHolder
from .common import qenum

SIDES = (("sur", "Desde el sur"), ("oeste", "Desde el oeste"), ("norte", "Desde el norte"), ("este", "Desde el este"), ("arriba", "Desde arriba"))
RELIEF = (1, 1.5, 2, 3, 5)


def scene_icon():
    from qgis.core import QgsApplication
    return QgsApplication.getThemeIcon("/mActionNew3DMap.svg")


class ScenePage(QWidget):
    """`book` es quien sabe de escenas (tools/scene_view.py): aquí sólo se le avisa lo que se pulsó."""

    def __init__(self, scene_id, strip_height, book, parent=None):
        super().__init__(parent)
        self.scene_id, self.book, self.content = scene_id, book, None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.header = _StripHolder(self)
        self.header.setFixedHeight(strip_height)
        lay.addWidget(self.header)
        lay.addWidget(self._controls())
        self.wait = QLabel(tr("Preparo la escena 3D…"))
        self.wait.setAlignment(qenum(Qt, "AlignmentFlag", "AlignCenter"))
        self.wait.setWordWrap(True)
        lay.addWidget(self.wait, 1)

    def _menu_button(self, text):
        b = QToolButton()
        b.setText(text)
        b.setAutoRaise(True)
        b.setPopupMode(qenum(QToolButton, "ToolButtonPopupMode", "InstantPopup"))
        b.setMenu(QMenu(b))
        return b

    def _controls(self):
        bar = QWidget(self)
        row = QHBoxLayout(bar)
        row.setContentsMargins(6, 2, 6, 2)
        self.b_relief = self._menu_button("")
        self.b_relief.setToolTip(tr("Cuántas veces se estira el relieve"))
        for k in RELIEF:
            self.b_relief.menu().addAction("×%g" % k).triggered.connect(
                lambda _c=False, k=k: self.book.change(self.scene_id, exaggeration=k))
        row.addWidget(self.b_relief)
        b = self._menu_button(tr("Vista"))
        b.setToolTip(tr("Desde dónde se mira la escena"))
        for side, text in SIDES:
            b.menu().addAction(tr(text)).triggered.connect(lambda _c=False, s=side: self.book.change(self.scene_id, side=s))
        row.addWidget(b)
        self.c_walls = QCheckBox(tr("Paredes"))
        self.c_walls.setToolTip(tr("Cierra los bordes del terreno para que se vea como un bloque macizo"))
        self.c_walls.clicked.connect(lambda on: self.book.change(self.scene_id, walls=bool(on)))
        row.addWidget(self.c_walls)
        b = self._menu_button(tr("Guardar modelo"))
        for kind, text in (("pagina", "Página web para compartir"), ("glb", "GLB para Blender"), ("stl", "STL para impresora 3D")):
            b.menu().addAction(tr(text)).triggered.connect(lambda _c=False, k=kind: self.book.export(self.scene_id, k))
        row.addWidget(b)
        row.addStretch(1)
        self.label = QLabel("")
        row.addWidget(self.label)
        return bar

    def show_state(self, exaggeration, walls, text):
        self.b_relief.setText(tr("Relieve ×%g") % exaggeration)
        self.c_walls.setChecked(walls)
        self.label.setText(text)

    def put(self, widget):
        """La vista 3D de QGIS entra en la página."""
        self.content = widget
        self.wait.hide()
        self.layout().addWidget(widget, 1)
        widget.show()

    def lost(self, text):
        """QGIS cerró la vista 3D: la página queda lista para volver a abrirla."""
        self.content = None
        self.wait.setText(text)
        self.wait.show()

    def fit_strip(self):
        self.layout().activate()
        for child in self.header.children():
            if isinstance(child, QWidget):
                child.setGeometry(0, 0, self.header.width(), self.header.height())

    def closeEvent(self, event):
        """Cerrar su ventana aparte la regresa a su pestaña."""
        if self.isWindow():
            event.ignore()
            QTimer.singleShot(0, lambda: self.book.show(self.scene_id))
        else:
            super().closeEvent(event)
