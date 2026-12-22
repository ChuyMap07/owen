"""Explorador local de opciones expuestas a QGIS por los complementos instalados."""
from qgis.PyQt.QtWidgets import (QDialog, QHBoxLayout, QLineEdit, QListWidget, QMessageBox,
                                 QPushButton, QVBoxLayout)
from ..core.i18n import tr, translate_text
from ..tools import plugin_catalog
from ..tools.registry import ToolError
from . import theme
from .data_hub import _row, _text


class PluginsDialog(QDialog):
    def __init__(self, tools, parent=None):
        super().__init__(parent)
        self.tools = tools
        self.entries, self.filtered, self.options = [], [], []
        self.setWindowTitle(tr("Owen · Complementos de QGIS"))
        self.setObjectName("OwenPlugins")
        self.resize(780, 500)
        colors = theme.tokens()
        self.setStyleSheet(theme.dialog_qss(colors, self.objectName()) + """
            QListWidget {background: %(bg_field)s; color: %(text_primary)s; border-radius: 8px;
                         border: 1px solid %(border_subtle)s; outline: none;}
            QListWidget::item {padding: 8px; border-radius: 6px;}
            QListWidget::item:selected {background: %(accent_soft)s; color: %(accent_text)s;}
        """ % colors)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(11)
        title = _text("Explorar complementos")
        title.setStyleSheet("font-size: 20px; font-weight: bold;")
        layout.addWidget(title)
        self.query = QLineEdit()
        self.query.setPlaceholderText(tr("Busca un complemento, una acción o un algoritmo…"))
        reload_btn = theme.set_class(QPushButton(tr("Actualizar lista")), "secondary")
        layout.addLayout(_row(self.query, reload_btn))
        row = QHBoxLayout()
        layout.addLayout(row, 1)
        self.plugins, self.actions = QListWidget(), QListWidget()
        self.plugins.setMinimumWidth(225)
        row.addWidget(self.plugins, 2)
        detail = QVBoxLayout()
        row.addLayout(detail, 3)
        self.heading = _text("")
        self.heading.setStyleSheet("font-weight: bold; font-size: 15px;")
        self.about, self.detail = _text(""), _text("")
        detail.addWidget(self.heading)
        detail.addWidget(self.about)
        detail.addWidget(self.actions, 1)
        detail.addWidget(self.detail)
        self.info = _text("")
        self.info.setStyleSheet(theme.muted(colors))
        layout.addWidget(self.info)
        self.launch = theme.set_class(QPushButton(tr("Abrir herramienta")), "primary")
        self.launch.setAutoDefault(False)
        layout.addWidget(self.launch)
        self.plugins.currentRowChanged.connect(self.show_plugin)
        self.actions.currentRowChanged.connect(self.show_option)
        reload_btn.clicked.connect(self.refresh)
        self.query.textChanged.connect(self.filter)
        self.launch.clicked.connect(self.activate)
        self.refresh()

    def refresh(self):
        self.entries = plugin_catalog.catalog()
        self.filter()

    def filter(self):
        self.plugins.clear()
        self.filtered = plugin_catalog.filter_catalog(self.entries, query=self.query.text())
        for p in self.filtered:
            label = (tr("1 opción") if len(p["tools"]) == 1 else tr("%d opciones") % len(p["tools"]))
            if not p["active"]:
                label = tr("Inactivo")
            self.plugins.addItem("%s\n%s" % (p["name"], label))
        self.info.setText(tr("%d complementos encontrados · Los inactivos se gestionan en QGIS.") % len(self.filtered))
        if self.filtered:
            self.plugins.setCurrentRow(0)
        else:
            self.show_plugin(-1)

    def show_plugin(self, index):
        self.actions.clear()
        self.options = []
        self.heading.clear()
        self.about.clear()
        self.show_option(-1)
        if index < 0:
            return
        p = self.filtered[index]
        self.heading.setText("%s  %s" % (p["name"], p["version"]))
        self.about.setText(p["about"][:185])
        self.options = p["tools"]
        if not self.options:
            self.detail.setText(tr("Sin opciones de menú o Processing identificadas.") if p["active"] else
                                tr("Complemento inactivo. Actívalo en el administrador de complementos de QGIS."))
        for option in self.options:
            kind = "Processing" if option["kind"] == "processing" else tr("Menú")
            label = "" if option["enabled"] else tr(" · desactivada")
            self.actions.addItem("%s   ·   %s%s" % (kind, option["name"], label))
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
