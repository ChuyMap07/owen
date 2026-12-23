"""Mis procedimientos (v17): elegir uno, darle otras capas o valores y pedirlo; guardar, compartir e importar.

La ventana no ejecuta nada: escribe la petición y el chat enseña los pasos para aceptarlos, igual que si se hubiera tecleado.
"""

import os

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                                 QMessageBox, QPushButton, QScrollArea, QTextEdit, QVBoxLayout, QWidget)

from ..core import procedures as P
from ..core.i18n import tr, translate_text
from ..tools.procedure_tools import layer_info
from ..tools.registry import ToolError
from . import icons, theme
from .widgets import DialogHead, finish

BUTTON = getattr(QMessageBox, "StandardButton", QMessageBox)
PLAIN = getattr(Qt, "TextFormat", Qt).PlainText


def _label(text, bold=False):
    label = QLabel(text)
    label.setTextFormat(PLAIN)
    label.setWordWrap(True)
    if bold:
        label.setStyleSheet("font-weight: bold;")
    return label


class Procedures(QDialog):
    def __init__(self, tools, parent=None):
        super().__init__(parent)
        self.tools = tools
        self.phrase = ""
        self.items = []
        self.inputs = {}
        self.setWindowTitle(tr("Mis procedimientos") + " · Owen")
        self.setObjectName("OwenProcedures")
        self.setStyleSheet(theme.dialog_qss(theme.tokens(self), self.objectName()))
        self.resize(820, 600)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(11)
        colors = theme.tokens(self)
        root.addWidget(DialogHead(colors, icons.list_icon, tr("Mis procedimientos"),
                                  tr("Guarda lo que Owen acaba de hacer y repítelo con otras capas, cartas o distancias.")))
        body = QHBoxLayout()
        body.setSpacing(14)
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.setMinimumWidth(210)
        self.list.currentRowChanged.connect(self._show)
        left.addWidget(self.list, 1)
        self.b_save = QPushButton(tr("Guardar los últimos pasos"))
        self.b_save.clicked.connect(self._save)
        self.b_import = QPushButton(tr("Importar un archivo"))
        self.b_import.clicked.connect(self._import)
        left.addWidget(self.b_save)
        left.addWidget(self.b_import)
        body.addLayout(left, 2)
        right = QVBoxLayout()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(getattr(self.scroll, "Shape", self.scroll).NoFrame)
        right.addWidget(self.scroll, 3)
        self.about = QTextEdit()
        self.about.setReadOnly(True)
        self.about.setAcceptRichText(False)
        t = theme.tokens(self)
        self.about.setStyleSheet("QTextEdit { background-color: %s; border: 1px solid %s; border-radius: 8px; padding: 8px; }" % (
            t["bg_surface"], t["border_subtle"]))
        right.addWidget(self.about, 4)
        body.addLayout(right, 5)
        root.addLayout(body, 1)
        self.status = _label("")
        root.addWidget(self.status)
        row = QHBoxLayout()
        self.b_delete = QPushButton(tr("Borrar"))
        self.b_delete.clicked.connect(self._delete)
        self.b_export = QPushButton(tr("Exportar"))
        self.b_export.clicked.connect(self._export)
        self.b_diagram = QPushButton(tr("Abrir como diagrama"))
        self.b_diagram.setToolTip(tr("Los pasos como cajas que puedes cambiar antes de ejecutarlos"))
        self.b_diagram.clicked.connect(self._diagram)
        self.b_use = QPushButton(tr("Ver los pasos en el chat"))
        self.b_use.setObjectName("owenPrimary")
        theme.set_class(self.b_use, "primary")
        self.b_use.clicked.connect(self._use)
        row.addWidget(self.b_delete)
        row.addWidget(self.b_export)
        row.addStretch(1)
        row.addWidget(self.b_diagram)
        row.addWidget(self.b_use)
        root.addLayout(row)
        finish(self, colors, ((self.b_save, icons.bookmark_icon), (self.b_import, icons.folder_icon),
                              (self.b_delete, icons.trash_icon), (self.b_export, icons.download_icon),
                              (self.b_diagram, icons.mindmap_icon),
                              (self.b_use, icons.chat_icon)))
        self.b_save.setEnabled(bool(P.RECORD.last()))
        if not P.RECORD.last():
            self.b_save.setToolTip(tr("Primero pide algo a Owen en esta conversación."))
        self._load()

    # ------------------------------------------------------------ lista y ficha
    def _load(self, select=None):
        self.items = P.library()
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItems([p["nombre"] for _path, p in self.items])
        self.list.blockSignals(False)
        names = [p["nombre"] for _path, p in self.items]
        self.list.setCurrentRow(names.index(select) if select in names else 0 if names else -1)
        self._show(self.list.currentRow())

    def current(self):
        row = self.list.currentRow()
        return self.items[row] if 0 <= row < len(self.items) else None

    def _show(self, _row):
        item, self.inputs = self.current(), {}
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(0, 0, 8, 0)
        for b in (self.b_use, self.b_diagram, self.b_export, self.b_delete):
            b.setEnabled(item is not None)
        if item is None:
            form.addRow(_label(tr("Todavía no tienes procedimientos. Pide algo a Owen, revisa que salga bien y pulsa «Guardar los últimos pasos».")))
            self.scroll.setWidget(page)
            self.about.setPlainText("")
            return
        from ..tools.qgis_tools import own_layers
        from .chat_view import step_title
        proc = item[1]
        infos = [x for x in (layer_info(layer) for layer in own_layers(self.tools.project)) if x]
        single = sum(1 for e in proc["entradas"] if e["tipo"] == "capa") == 1
        for e in proc["entradas"]:
            if e["tipo"] == "capa":
                field = QComboBox()
                for x in sorted(infos, key=lambda x: x["name"].lower()):
                    if x["kind"] == e["clase"] and set(e["campos"]) <= set(x["fields"]):
                        field.addItem(x["name"], x["id"])
                if not field.count():
                    field.addItem(tr("No hay una capa que sirva"), "")
                elif single and field.count() > 1:
                    field.addItem(tr("Todas las de la lista, una por una"), "*")
                at = field.findText(e["nombre"])
                field.setCurrentIndex(max(0, at))
                label = "%s (%s)" % (e["nombre"], tr(P.KINDS[e["clase"]]))
            else:
                field = QLineEdit("" if e["valor"] is None else P.show(e["valor"]))
                label = tr(e["nombre"])
            self.inputs[e["id"]] = field
            form.addRow(_label(label), field)
        if not proc["entradas"]:
            form.addRow(_label(tr("No necesita datos.")))
        self.scroll.setWidget(page)
        self.about.setPlainText(translate_text(P.describe(proc, lambda tool: step_title(tool, {}), self.tools.registry.risk_of)))
        self.status.setText("")

    # ------------------------------------------------------------ acciones
    def _diagram(self):
        self.phrase = "abre el procedimiento «%s» como diagrama" % self.current()[1]["nombre"]
        self.accept()

    def _use(self):
        """Escribe la petición con lo elegido. Los ids evitan confundir capas con el mismo nombre."""
        proc = self.current()[1]
        parts = []
        for e in proc["entradas"]:
            field = self.inputs[e["id"]]
            if e["tipo"] == "capa":
                chosen = field.currentData()
                if not chosen:
                    self.status.setText(tr("Falta una capa: %s") % e["nombre"])
                    return
                rows = range(field.count() - 1) if chosen == "*" else [field.currentIndex()]
                if len(rows) > P.MAX_REPEAT:
                    self.status.setText(tr("Se puede repetir con %d capas como máximo.") % P.MAX_REPEAT)
                    return
                names = [field.itemText(k) for k in range(field.count())]
                parts += ["«%s»" % (field.itemData(k) if names.count(names[k]) > 1 or "»" in names[k] else names[k]) for k in rows]
                continue
            value = field.text().strip().replace("«", "").replace("»", "")
            if not value:
                self.status.setText(tr("Falta un dato: %s") % tr(e["nombre"]))
                return
            if e["tipo"] == "claves":
                parts.append(value)
            elif value != P.show(e["valor"]):
                parts.append("%s = «%s»" % (e["id"], value))
        self.phrase = "usa el procedimiento «%s»%s" % (proc["nombre"], " con " + ", ".join(parts) if parts else "")
        self.accept()

    def _run(self, tool, **args):
        try:
            result = self.tools.registry.execute(tool, args)
            self.status.setText(translate_text(result["message"].split("\n")[0]))
            return result
        except ToolError as exc:
            self.status.setText(translate_text(str(exc)))
            return None

    def _ask(self, text):
        return QMessageBox.question(self, "Owen", text, BUTTON.Yes | BUTTON.No, BUTTON.No) == BUTTON.Yes

    def _save(self):
        name, ok = QInputDialog.getText(self, "Owen", tr("Nombre del procedimiento"))
        name = " ".join(name.split())
        if not ok or not name:
            return
        again = any(P.normalize(p["nombre"]) == P.normalize(name) for _x, p in self.items)
        if again and not self._ask(tr("Ya existe. ¿Reemplazarlo?")):
            return
        if self._run("save_procedure", name=name, replace=again):
            text = self.status.text()
            self._load(name)
            self.status.setText(text)

    def _export(self):
        folder = QFileDialog.getExistingDirectory(self, tr("Carpeta para el archivo"))
        if folder:
            self._run("export_procedure", name=self.current()[1]["nombre"], folder=folder)

    def _import(self):
        path, _f = QFileDialog.getOpenFileName(self, tr("Importar un archivo"), "", "Owen (*%s *.json)" % P.EXT)
        if path:
            self.import_file(path)

    def import_file(self, path):
        seen = self._run("preview_procedure_file", path=os.path.normpath(path))
        if not seen:
            return
        box = QMessageBox(self)
        box.setTextFormat(PLAIN)
        box.setWindowTitle("Owen")
        box.setText(tr("¿Guardar este procedimiento? Guardarlo no lo ejecuta."))
        box.setInformativeText(translate_text(seen["message"].split("\n\n")[0]))
        box.setStandardButtons(BUTTON.Yes | BUTTON.No)
        if (getattr(box, "exec", None) or box.exec_)() == BUTTON.Yes and self._run("import_procedure", path=os.path.normpath(path)):
            text = self.status.text()
            self._load(P.library() and P.check(P.read(path))["nombre"])
            self.status.setText(text)

    def _delete(self):
        name = self.current()[1]["nombre"]
        if self._ask(tr("¿Borrar «%s»? No se borra ninguna capa.") % name) and self._run("delete_procedure", name=name):
            text = self.status.text()
            self._load()
            self.status.setText(text)
