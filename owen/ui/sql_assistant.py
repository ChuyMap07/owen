"""Previsualización local del SQL que se va a ejecutar en una conexión elegida."""
from qgis.PyQt.QtWidgets import (QAbstractItemView, QApplication, QDialog, QFormLayout, QHBoxLayout, QPlainTextEdit,
                                 QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)
from ..core import sql_assistant as sql
from ..core.i18n import tr
from .automations import _Picker, _label
from . import icons, theme
from .widgets import DialogHead, finish


class SqlAssistant(QDialog):
    def __init__(self, conn, schema, table, parent=None):
        super().__init__(parent)
        self.conn, self.schema, self.table = conn, schema, table
        self.columns, self.geometry = self.metadata()
        self.setObjectName("OwenSql")
        self.setWindowTitle("PostGIS · " + tr("Asistente SQL"))
        self.setStyleSheet(theme.dialog_qss(theme.tokens(self), self.objectName()))
        self.resize(680, 570)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 18, 18, 18)
        t = theme.tokens(self)
        box.addWidget(DialogHead(t, icons.code_icon, tr("Asistente SQL"), "PostGIS / " + schema + " / " + table))
        form = QFormLayout()
        self.op, self.field = _Picker(), _Picker()
        for key, label in sql.OPS.items():
            self.op.addItem(tr(label), key)
        form.addRow(tr("Operación"), self.op)
        form.addRow(tr("Campo"), self.field)
        box.addLayout(form)
        self.statement = QPlainTextEdit()
        self.statement.setReadOnly(True)
        self.statement.setStyleSheet("font-family: monospace; padding: 6px;")
        box.addWidget(self.statement)
        box.addWidget(_label("La consulta puede leer toda la tabla. Se muestran hasta 25 grupos."))
        row = QHBoxLayout()
        self.copy = QPushButton(tr("Copiar SQL"))
        self.copy.clicked.connect(self.to_clipboard)
        row.addWidget(self.copy)
        self.run = QPushButton(tr("Ejecutar resumen"))
        theme.set_class(self.run, "primary")
        self.run.clicked.connect(self.execute)
        self.run.setAutoDefault(False)
        row.addWidget(self.run)
        box.addLayout(row)
        self.grid = QTableWidget()
        self.grid.setEditTriggers(getattr(QAbstractItemView, "EditTrigger", QAbstractItemView).NoEditTriggers)
        box.addWidget(self.grid)
        self.status = _label("")
        box.addWidget(self.status)
        close = QPushButton(tr("Cerrar"))
        close.clicked.connect(self.reject)
        box.addWidget(close)
        finish(self, t, ((self.copy, icons.copy_icon),))
        self.op.currentIndexChanged.connect(self.change)
        self.field.currentIndexChanged.connect(self.refresh)
        self.change()

    def metadata(self):
        tables = [t for t in self.conn.tables(self.schema) if t.tableName() == self.table]
        if not tables:
            raise ValueError
        fields = self.conn.fields(self.schema, self.table)
        return ({f.name(): f.typeName() for f in fields},
                sorted({t.geometryColumn() for t in tables if t.geometryColumn()}))

    def change(self, *_):
        op = self.op.currentData()
        self.field.blockSignals(True)
        self.field.clear()
        self.field.addItems(sql.choices(op, self.columns, self.geometry))
        self.field.setEnabled(op != "count")
        self.field.blockSignals(False)
        self.refresh()

    def query(self):
        return sql.build(self.schema, self.table, self.columns, self.geometry,
                         self.op.currentData(), self.field.currentText())

    def refresh(self, *_):
        self.grid.clear()
        self.grid.setRowCount(0)
        self.grid.setColumnCount(0)
        try:
            query = self.query()
        except ValueError:
            query = ""
        self.status.setText("" if query else tr("No hay campos compatibles con esta operación."))
        self.statement.setPlainText(query)
        self.copy.setEnabled(bool(query))
        self.run.setEnabled(bool(query))

    def to_clipboard(self):
        QApplication.clipboard().setText(self.statement.toPlainText())

    def execute(self):
        self.grid.setRowCount(0)
        self.run.setEnabled(False)
        try:
            query = self.query()
            if self.metadata() != (self.columns, self.geometry) or query != self.statement.toPlainText():
                self.status.setText(tr("La tabla o la consulta cambió. Abre de nuevo el asistente."))
                return
            result = self.conn.execSql(query)
            columns = result.columns()
            self.grid.setColumnCount(len(columns))
            self.grid.setHorizontalHeaderLabels(columns)
            while self.grid.rowCount() < 25 and result.hasNextRow():
                row = result.nextRow()
                index = self.grid.rowCount()
                self.grid.insertRow(index)
                for j, value in enumerate(row):
                    item = QTableWidgetItem("NULL" if value is None else str(value)[:160])
                    self.grid.setItem(index, j, item)
            self.grid.resizeColumnsToContents()
            self.status.setText(tr("Filas mostradas · %d") % self.grid.rowCount())
        except Exception:
            self.grid.setRowCount(0)
            self.status.setText(tr("Revisa la conexión, los permisos y el nombre de la tabla en QGIS."))
        finally:
            self.run.setEnabled(True)

    def done(self, code):
        self.grid.clear()
        self.statement.clear()
        self.conn = None
        super().done(code)
