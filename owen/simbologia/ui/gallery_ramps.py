"""Submenú «Esquemas de ArcGIS Pro» en los botones de rampa: los de la galería traída del ArcGIS Pro del usuario."""

from qgis.PyQt.QtCore import QSize
from qgis.core import QgsSymbolLayerUtils

from ..core import arcgis_gallery
from ..i18n import tr

ICON = QSize(90, 14)


def add_gallery_menu(button):
    """QGIS rehace el menú del botón cada vez que se abre: el submenú se agrega justo después."""
    menu = button.menu()
    if menu is not None:
        menu.aboutToShow.connect(lambda: _extend(button, menu))


def _extend(button, menu):
    library = arcgis_gallery.library()
    if library is None:
        return
    menu.addSeparator()
    root = menu.addMenu(tr("Esquemas de ArcGIS Pro"))
    for category in library.categories(arcgis_gallery.RAMP):
        submenu = root.addMenu(category or tr("Otros"))
        submenu.aboutToShow.connect(lambda submenu=submenu, category=category: _fill(button, submenu, library, category))


def _fill(button, submenu, library, category):
    """Las rampas de una categoría, con su muestra; se arman al abrirla."""
    if submenu.actions():
        return
    for name, label, _category in library.entries(arcgis_gallery.RAMP, category):
        ramp = library.ramp(name)
        if ramp is None:
            continue
        action = submenu.addAction(QgsSymbolLayerUtils.colorRampPreviewIcon(ramp, ICON), label)
        action.triggered.connect(lambda *_, name=name: _choose(button, library, name))


def _choose(button, library, name):
    ramp = library.ramp(name)
    button.setColorRamp(ramp)
    button.setColorRampName(name)
