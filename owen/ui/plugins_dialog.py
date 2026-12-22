"""Explorador local de opciones expuestas a QGIS por los complementos instalados."""
import os

from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                                 QPushButton, QVBoxLayout)
from ..core.i18n import tr, translate_text
from ..tools import plugin_catalog
from ..tools.registry import ToolError
from . import icons, theme
from .data_hub import _row, _text
from .widgets import DialogHead, finish, style_nav

_MODE = getattr(QIcon, "Mode", QIcon)


def plugin_icon(key):
    """El icono que el propio complemento declara en su metadata.txt; None si no trae uno que se pueda abrir."""
    from qgis import utils
    name = plugin_catalog._metadata(utils, key, "icon")
    if not name:
        return None
    for base in getattr(utils, "plugin_paths", []):
        folder = os.path.realpath(os.path.join(base, key))
        path = os.path.realpath(os.path.join(folder, name))
        if path.startswith(folder + os.sep) and os.path.isfile(path):
            icon = QIcon(path)
            return None if icon.pixmap(24, 24).isNull() else icon
    return None


def menu_icons():
    """{ruta de menú: icono de la acción}, tal como se ven en los menús y barras de QGIS."""
    from ..tools import app_tools
    found = {}
    for action in app_tools.collect_actions():
        try:
            icon = action["accion"].icon()
        except RuntimeError:            # la acción ya se destruyó
            continue
        if not icon.isNull():
            found[action["ruta"]] = icon
    return found


def faded(icon, side):
    """Versión apagada de un icono, para lo inactivo."""
    return QIcon(icon.pixmap(QSize(side, side), _MODE.Disabled))


class PluginsDialog(QDialog):
    def __init__(self, tools, parent=None):
        super().__init__(parent)
        self.tools = tools
        self.entries, self.filtered, self.options = [], [], []
        self.icons, self.menu_icons = {}, {}
        self.setWindowTitle(tr("Owen · Complementos de QGIS"))
        self.setObjectName("OwenPlugins")
        self.resize(820, 560)
        colors = self.colors = theme.tokens()
        self.setStyleSheet(theme.dialog_qss(colors, self.objectName()))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(DialogHead(colors, icons.extensions_icon, tr("Explorar complementos"),
                                    tr("Lo que tienes instalado en QGIS y lo que puede hacer cada uno.")))
        self.query = QLineEdit()
        self.query.setPlaceholderText(tr("Busca un complemento, una acción o un algoritmo…"))
        place = getattr(QLineEdit, "ActionPosition", QLineEdit).LeadingPosition
        self.query.addAction(icons.search_icon(colors["text_secondary"], 16), place)
        self.query.setClearButtonEnabled(True)
        reload_btn = QPushButton(tr("Actualizar lista"))
        layout.addLayout(_row(self.query, reload_btn))
        row = QHBoxLayout()
        row.setSpacing(16)
        layout.addLayout(row, 1)
        self.plugins, self.actions = QListWidget(), QListWidget()
        for box, side, height in ((self.plugins, 26, 48), (self.actions, 20, 44)):
            style_nav(box, colors, height)
            box.setIconSize(QSize(side, side))
        self.plugins.setMinimumWidth(225)
        row.addWidget(self.plugins, 2)
        detail = QVBoxLayout()
        detail.setSpacing(8)
        row.addLayout(detail, 3)
        self.picture = QLabel()
        self.picture.setFixedSize(28, 28)
        self.heading = _text("")
        self.heading.setStyleSheet("font-weight: 600; font-size: 15px;")
        self.version = _text("")
        self.version.setStyleSheet(theme.muted(colors, 11))
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(self.heading)
        names.addWidget(self.version)
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(self.picture)
        top.addLayout(names, 1)
        detail.addLayout(top)
        self.about, self.detail = _text(""), _text("")
        self.detail.setStyleSheet(theme.muted(colors, 11))
        detail.addWidget(self.about)
        detail.addWidget(self.actions, 1)
        detail.addWidget(self.detail)
        self.info = _text("")
        self.info.setStyleSheet(theme.muted(colors, 11))
        self.launch = theme.set_class(QPushButton(tr("Abrir herramienta")), "primary")
        self.launch.setAutoDefault(False)
        foot = _row(self.info, self.launch)
        foot.setStretch(0, 1)
        layout.addLayout(foot)
        finish(self, colors, ((reload_btn, icons.refresh_icon), (self.launch, icons.arrow_up_right_icon)))
        self.plugins.currentRowChanged.connect(self.show_plugin)
        self.actions.currentRowChanged.connect(self.show_option)
        reload_btn.clicked.connect(self.refresh)
        self.query.textChanged.connect(self.filter)
        self.launch.clicked.connect(self.activate)
        self.refresh()

    def icon_of(self, plugin):
        """Icono del complemento (una sola lectura del disco por complemento); apagado si está inactivo."""
        key = plugin["key"]
        if key not in self.icons:
            self.icons[key] = plugin_icon(key) or icons.extensions_icon(self.colors["text_secondary"], 28)
        return self.icons[key] if plugin["active"] else faded(self.icons[key], 28)

    def icon_of_option(self, option):
        icon = None
        if option["kind"] == "processing":
            from qgis.core import QgsApplication
            alg = QgsApplication.processingRegistry().algorithmById(option["id"])
            icon = alg.icon() if alg else None
        else:
            icon = self.menu_icons.get(option["id"])
        if icon is None or icon.isNull():
            icon = (icons.gear_icon if option["kind"] == "processing" else icons.list_icon)(
                self.colors["text_secondary"], 20)
        return icon if option["enabled"] else faded(icon, 20)

    def refresh(self):
        self.entries = plugin_catalog.catalog()
        self.menu_icons = menu_icons()
        self.filter()

    def filter(self):
        self.plugins.clear()
        self.filtered = plugin_catalog.filter_catalog(self.entries, query=self.query.text())
        for p in self.filtered:
            label = (tr("1 opción") if len(p["tools"]) == 1 else tr("%d opciones") % len(p["tools"]))
            if not p["active"]:
                label = tr("Inactivo")
            self.plugins.addItem(QListWidgetItem(self.icon_of(p), "%s\n%s" % (p["name"], label)))
        self.info.setText(tr("%d complementos encontrados · Los inactivos se gestionan en QGIS.") % len(self.filtered))
        if self.filtered:
            self.plugins.setCurrentRow(0)
        else:
            self.show_plugin(-1)

    def show_plugin(self, index):
        self.actions.clear()
        self.options = []
        self.heading.clear()
        self.version.clear()
        self.picture.clear()
        self.about.clear()
        self.show_option(-1)
        if index < 0:
            return
        p = self.filtered[index]
        self.heading.setText(p["name"])
        self.version.setText(" · ".join(x for x in (p["version"], tr("Activo") if p["active"] else tr("Inactivo")) if x))
        self.picture.setPixmap(self.icon_of(p).pixmap(28, 28))
        self.about.setText(p["about"][:185])
        self.options = p["tools"]
        if not self.options:
            self.detail.setText(tr("Sin opciones de menú o Processing identificadas.") if p["active"] else
                                tr("Complemento inactivo. Actívalo en el administrador de complementos de QGIS."))
        for option in self.options:
            kind = "Processing" if option["kind"] == "processing" else tr("Menú")
            label = "" if option["enabled"] else tr(" · desactivada")
            self.actions.addItem(QListWidgetItem(self.icon_of_option(option), "%s\n%s%s" % (option["name"], kind, label)))
        if self.options:
            self.actions.setCurrentRow(0)

    def show_option(self, index):
        self.launch.setEnabled(False)
        self.launch.setText(tr("Abrir herramienta"))
        self.detail.clear()
        if index < 0:
            return
        option = self.options[index]
        self.detail.setText(option["id"])
        if not option["enabled"]:
            return
        if option["kind"] == "processing":
            from qgis.core import QgsApplication
            alg = QgsApplication.processingRegistry().algorithmById(option["id"])
            if not alg:
                return
            params = [p.description() for p in alg.parameterDefinitions()]
            self.detail.setText(option["id"] + "\n" + " · ".join(params)[:200])
            self.launch.setText(tr("Abrir formulario de Processing"))
        else:
            self.launch.setText(tr("Revisar acción de menú…"))
        self.launch.setEnabled(True)

    def confirm_action(self, name, path):
        ask = QMessageBox(self)
        ask.setWindowTitle(tr("Confirmar acción de complemento"))
        ask.setTextFormat(self.detail.textFormat())
        ask.setText(tr("Esta acción puede modificar datos de inmediato. ¿Ejecutarla?") + "\n\n" + name + "\n" + path)
        buttons = getattr(QMessageBox, "StandardButton", QMessageBox)
        ask.setStandardButtons(buttons.Yes | buttons.Cancel)
        ask.setDefaultButton(buttons.Cancel)
        return ask.exec() == buttons.Yes

    def activate(self):
        if not self.launch.isEnabled():
            return
        p = self.filtered[self.plugins.currentRow()]
        option = self.options[self.actions.currentRow()]
        if option["kind"] == "menu" and not self.confirm_action(p["name"], option["id"]):
            return
        try:
            self.launch.setEnabled(False)
            self.tools.registry.execute("open_plugin_tool", {"plugin": p["key"], "option": option["id"]})
            self.accept()
        except (ToolError, RuntimeError) as exc:
            self.refresh()
            self.info.setText(translate_text(str(exc)))
