"""Accesos de datos para el panel de Owen. La vista previa permanece en este diálogo."""
from pathlib import Path
from functools import partial
import re

from qgis.core import (QgsProject, QgsProviderRegistry, QgsCoordinateReferenceSystem,
                       QgsFeatureRequest, QgsFeature, QgsField, QgsVectorLayer, QgsRasterLayer)
from qgis.gui import QgsProjectionSelectionWidget
from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
    QPushButton, QSizePolicy, QStackedWidget, QTableWidget, QTableWidgetItem,
    QToolButton, QVBoxLayout, QWidget, QWidgetAction,
)

from ..core.data_access import field_hint, new_table, table_name
from ..core.i18n import tr, translate_text
from ..tools.coords_tools import X_HINTS, Y_HINTS
from ..tools.registry import ToolError
from . import data_icons, icons, theme

PAGES = (("postgres", "PostGIS"), ("pgadmin", "pgAdmin"), ("excel", "Excel y CSV"),
         ("gpkg", "GeoPackage"), ("save", "Exportar"), ("join", "Revisar unión"),
         ("versions", "Comparar versiones"), ("gdb", "Geodatabase"))
PLAIN = getattr(Qt, "TextFormat", Qt).PlainText
POLICY = getattr(QSizePolicy, "Policy", QSizePolicy)


def connect_button(open_page, colors, sections=()):
    """Botón «Conexiones» del encabezado: las páginas de Datos y conexiones y, en `sections`, lo demás que se
    conecta con Owen: (título, ((clave, etiqueta, función), …)). Las acciones quedan en `button.links`."""
    button = QToolButton()
    button.setObjectName("connectBtn")
    button.setText(" " + tr("Conexiones"))
    button.setIconSize(QSize(18, 18))
    button.setAccessibleName(tr("Datos y conexiones"))
    button.setPopupMode(getattr(QToolButton, "ToolButtonPopupMode", QToolButton).InstantPopup)
    button.hint = tr("Datos y conexiones") + " · PostGIS, Excel, GeoPackage"
    if sections:
        button.hint += ", QField, Telegram"
    button.colors = colors
    menu = QMenu(button)
    menu.setStyleSheet("QMenu { menu-scrollable: 1; }")     # en pantallas bajas se desplaza; no se parte en columnas
    if sections:
        _menu_title(menu, tr("Datos"), colors)
    for key, label in PAGES:
        if key == "save":
            menu.addSeparator()
        menu.addAction(data_icons.icon(key), tr(label)).triggered.connect(lambda _=False, k=key: open_page(k))
    button.links = {}
    for title, items in sections:
        menu.addSeparator()
        _menu_title(menu, tr(title), colors)
        for key, label, call in items:
            action = button.links[key] = menu.addAction(data_icons.icon(key), tr(label))
            action.triggered.connect(lambda _=False, f=call: f())
    button.setMenu(menu)
    mark(button, "", "")
    return button


def _menu_title(menu, text, colors):
    """Título de una sección del menú (QMenu.addSection no se dibuja en todos los estilos)."""
    label = QLabel(text)
    label.setStyleSheet("color: %s; font-size: 11px; font-weight: 600; padding: 5px 10px 3px 10px;"
                        % colors["text_secondary"])
    action = QWidgetAction(menu)
    action.setDefaultWidget(label)
    action.setEnabled(False)
    menu.addAction(action)


def mark(button, key, state):
    """Con un teléfono conectado el botón se pone verde y su ayuda dice cuál es. `state` vacío = desconectado."""
    linked = button.__dict__.setdefault("linked", {})
    linked.pop(key, None)
    if state:
        linked[key] = state
    colors = getattr(button, "colors", None) or theme.tokens()
    ink = colors["accent_text"] if linked else colors["text_secondary"]
    button.setIcon(icons.plug_icon(ink, 18, colors["accent_text" if linked else "text_primary"]))
    button.setToolTip("\n".join([getattr(button, "hint", "")] + list(linked.values())).strip())


def _text(value):
    label = QLabel()
    label.setTextFormat(PLAIN)
    label.setText(tr(value))
    label.setWordWrap(True)
    return label


def _row(*items):
    row = QHBoxLayout()
    row.setSpacing(8)
    for widget in items:
        row.addWidget(widget)
    return row


def _combo():
    c = QComboBox()
    c.setSizeAdjustPolicy(getattr(QComboBox, "SizeAdjustPolicy", QComboBox).AdjustToMinimumContentsLengthWithIcon)
    c.setMinimumContentsLength(6)
    c.setSizePolicy(POLICY.Expanding, POLICY.Fixed)
    return c


class DataHub(QDialog):
    def __init__(self, tools, parent=None, busy=None):
        super().__init__(parent)
        self.tools = tools
        self.busy = busy or (lambda: False)
        self.loading = False
        self.setObjectName("owenDataHub")
        self.setWindowTitle(tr("Datos y conexiones")+" · Owen")
        self.resize(780, 530)
        t = self.colors = theme.tokens(self)
        self.setStyleSheet(theme.dialog_qss(t, self.objectName()) + """
            QDialog#owenDataHub QWidget#workspace { background: %(bg_surface)s;
                border: 1px solid %(border_subtle)s; border-radius: 8px; }
            QDialog#owenDataHub QTableWidget { background: %(bg_field)s; color: %(text_primary)s;
                gridline-color: %(border_subtle)s; border: 1px solid %(border_subtle)s; }
            QDialog#owenDataHub QHeaderView::section { color: %(text_secondary)s;
                background: %(bg_elevated)s; border: none; padding: 5px; }
        """ % t)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 14)
        middle = QHBoxLayout()
        self.nav = QListWidget()
        self.nav.setIconSize(QSize(24, 24))
        self.nav.setFixedWidth(max(178, self.nav.fontMetrics().horizontalAdvance(tr("Comparar versiones")) + 62))
        from .widgets import style_nav
        style_nav(self.nav, t, 46)
        self.nav.setSpacing(2)
        self.stack = QStackedWidget()
        self.pages = {}
        self.files = {}
        for key, title in PAGES:
            self.nav.addItem(QListWidgetItem(data_icons.icon(key), tr(title)))
            page = QWidget()
            page.setObjectName("workspace")
            v = QVBoxLayout(page)
            v.setSpacing(11)
            v.setContentsMargins(20, 17, 20, 18)
            heading = _text(title)
            heading.setStyleSheet("font-size: 20px; font-weight: 600;")
            v.addWidget(heading)
            self.pages[key] = v
            self.stack.addWidget(page)
        middle.addWidget(self.nav)
        middle.addWidget(self.stack, 1)
        root.addLayout(middle, 1)
        self.status = _text("")
        self.status.setMinimumHeight(36)
        self.status.setSizePolicy(POLICY.Expanding, POLICY.Preferred)
        root.addLayout(_row(self.status, self.button("Cerrar", self.close)))
        self._postgres()
        self._admin()
        self._files("excel")
        self._files("gpkg")
        self._files("gdb")
        self._export()
        self._join()
        from .version_panel import VersionPanel
        self.versions = VersionPanel(self)
        self.nav.currentRowChanged.connect(self._change)

    def done(self, result):
        # Liberar los lectores OGR y los valores de muestra al cerrar, también con Escape.
        for page in self.files.values():
            page["sheet"].clear()
            page["preview"].clear()
            page["label"].setText("")
            page.update(layer=None, path=None, header=None)
        self.db.clear()
        self.versions.clear()
        self.status.clear()
        super().done(result)

    def button(self, text, fn, primary=False):
        b = QPushButton(tr(text))
        b.setAutoDefault(False)
        theme.set_class(b, "primary" if primary else "secondary")
        b.clicked.connect(lambda _: self.perform(fn))
        return b

    def message(self, text="", error=False):
        self.status.setStyleSheet("color: %s;" % self.colors["danger" if error else "accent_text"])
        self.status.setText(translate_text(str(text)))

    def perform(self, fn):
        if self.loading:
            return
        if self.busy() and fn != self.close:
            self.message(tr("Termina o cancela el plan del chat antes de continuar."), True)
            return
        self.loading = True
        try:
            self.message()
            fn()
        except ToolError as exc:
            # Las excepciones del proveedor pueden contener la URI de la base.
            self.message(tr("Revisa la conexión, los permisos y el nombre de la tabla en QGIS.")
                         if self.nav.currentRow() == 0 else str(exc)[:350], True)
        except Exception:
            self.message(tr("No se pudo completar la operación. Revisa el origen y los permisos."), True)
        finally:
            self.loading = False

    def open_page(self, key):
        idx = list(self.pages).index(key)
        if self.nav.currentRow() == idx:
            self._change(idx)
        else:
            self.nav.setCurrentRow(idx)

    def _change(self, idx):
        self.stack.setCurrentIndex(idx)
        self.message()
        self.versions.clear()
        if idx == list(self.pages).index("versions"):
            self.versions.refresh()
        if idx == 0:
            self.perform(self.refresh)
        if idx == 4:
            self._layers(self.output_layer)
        if idx == 5:
            self._layers(self.left)
            self._layers(self.right)
            if self.right.count() > 1 and self.left.currentData() == self.right.currentData():
                self.right.setCurrentIndex(1 if self.left.currentIndex() == 0 else 0)
            self._columns()

    def _layers(self, combo):
        old = combo.currentData()
        combo.clear()
        project = QgsProject.instance()
        for layer in project.mapLayers().values():
            if isinstance(layer, QgsVectorLayer) and layer.isValid():
                name = layer.name()
                if len(project.mapLayersByName(name)) > 1:
                    role = tr("Con geometría") if layer.isSpatial() else tr("Tabla")
                    name += " · %s · %s" % (role, layer.id()[-6:])
                combo.addItem(name, layer.id())
        if combo.findData(old) >= 0:
            combo.setCurrentIndex(combo.findData(old))

    def _add(self, layer):
        if not layer.isValid():
            raise ToolError(tr("No se pudo abrir la capa."))
        project = QgsProject.instance()
        project.addMapLayer(layer)
        self.tools.mark_result(layer)
        key = layer.id()
        self.tools._push_undo(layer.name(), lambda: project.removeMapLayer(key))
        self.message(tr("Capa añadida al proyecto.")+" "+layer.name())

    def _postgres(self):
        v = self.pages["postgres"]
        v.addWidget(_text("Usa una conexión guardada en QGIS. Tus claves se gestionan allí."))
        self.db = _combo()
        self.db.currentIndexChanged.connect(self._clear_db)
        v.addLayout(_row(self.db, self.button("Conectar", self.connect_db, True)))
        v.addLayout(_row(self.button("Nueva conexión en QGIS", self.manage),
                         self.button("Actualizar", self.refresh)))
        self.schema, self.table = _combo(), _combo()
        self.schema.currentIndexChanged.connect(lambda _: self.perform(self.list_tables))
        self.table.setEditable(True)
        self.table.setInsertPolicy(getattr(QComboBox, "InsertPolicy", QComboBox).NoInsert)
        self.table.completer().setFilterMode(getattr(Qt, "MatchFlag", Qt).MatchContains)
        grid = QFormLayout()
        grid.addRow(tr("Esquema"), self.schema)
        grid.addRow(tr("Tabla o vista"), self.table)
        v.addLayout(grid)
        v.addLayout(_row(self.button("Añadir tabla al mapa", self.add_table),
                         self.button("Asistente SQL", self.sql_assistant)))
        v.addSpacing(5)
        v.addWidget(_text("Guardar una capa en PostGIS"))
        self.pg_layer = _combo()
        self.dest = QLineEdit()
        self.pg_layer.currentTextChanged.connect(lambda s: self.dest.setText(table_name(s)))
        form = QFormLayout()
        form.addRow(tr("Capa"), self.pg_layer)
        form.addRow(tr("Tabla nueva"), self.dest)
        v.addLayout(form)
        v.addWidget(self.button("Revisar antes de importar", self.upload))
        v.addStretch()

    def _clear_db(self, *_):
        self.connected = None
        self.schema.clear()
        self.table.clear()

    def refresh(self):
        previous = self.db.currentData()
        self._clear_db()
        self.db.clear()
        self.db.addItem(tr("Elegir conexión…"), None)
        self._layers(self.pg_layer)
        md = QgsProviderRegistry.instance().providerMetadata("postgres")
        for name in sorted(md.connections(False) if md else {}):
            self.db.addItem(name, name)
        if previous and self.db.findData(previous) > 0:
            self.db.setCurrentIndex(self.db.findData(previous))
        elif self.db.count() == 2:
            self.db.setCurrentIndex(1)
        if self.db.count() == 1:
            self.message(tr("Crea una conexión en QGIS y pulsa Actualizar."))

    def manage(self):
        from qgis.utils import iface
        if hasattr(iface, "openDataSourceManagerPage"):
            iface.openDataSourceManagerPage("postgres")
        else:
            self.message(tr("En el Navegador de QGIS, pulsa con el botón derecho sobre PostgreSQL y elige Nueva conexión."))

    def connection(self):
        name = self.db.currentData()
        md = QgsProviderRegistry.instance().providerMetadata("postgres")
        conn = md.connections().get(name) if md and name else None
        if conn is None:
            raise ToolError("PostGIS")
        return conn

    def connect_db(self):
        self._clear_db()
        if not self.db.currentData():
            self.message(tr("Elegir conexión…"), True)
            return
        schemas = sorted(s for s in self.connection().schemas() if s not in ("pg_catalog", "information_schema")
                         and not s.startswith("pg_toast"))
        self.connected = self.db.currentData()
        self.schema.blockSignals(True)
        self.schema.addItems(schemas)
        if "public" in schemas:
            self.schema.setCurrentText("public")
        self.schema.blockSignals(False)
        self.list_tables()

    def list_tables(self):
        self.table.clear()
        schema = self.schema.currentText()
        if not schema or not self.connected:
            return
        names = sorted(set(t.tableName() for t in self.connection().tables(schema)))
        self.table.addItems(names)
        self.message(tr("Tablas disponibles en el esquema") + " · %d" % len(names))

    def sql_assistant(self):
        from .sql_assistant import SqlAssistant
        name = self.table.currentText()
        if (not self.connected or self.connected != self.db.currentData() or not name
                or self.table.findText(name) < 0 or not self.schema.currentText()):
            self.message(tr("Conecta y elige una tabla de la lista."), True)
            return
        dialog = SqlAssistant(self.connection(), self.schema.currentText(), name, self)
        try:
            (getattr(dialog, "exec", None) or dialog.exec_)()
        finally:
            dialog.deleteLater()

    def add_table(self):
        name = self.table.currentText()
        if not self.connected or not name or self.table.findText(name) < 0:
            self.message(tr("Conecta y elige una tabla de la lista."), True)
            return
        uri = self.connection().tableUri(self.schema.currentText(), name)
        self._add(QgsVectorLayer(uri, name, "postgres"))

    def upload(self):
        schema, name = self.schema.currentText(), self.dest.text().strip()
        layer = QgsProject.instance().mapLayer(self.pg_layer.currentData() or "")
        if not self.connected or not schema or not layer:
            self.message(tr("Conecta y elige una capa del proyecto."), True)
            return
        if not new_table(name):
            self.message(tr("Usa letras minúsculas, números y guiones bajos. Empieza con una letra."), True)
            return
        if any(t.tableName() == name for t in self.connection().tables(schema)):
            self.message(tr("Esa tabla ya existe. Escribe un nombre nuevo."), True)
            return
        question = "%s (%d) → %s / %s.%s" % (layer.name(), layer.featureCount(), self.connected, schema, name)
        box = QMessageBox(self)
        box.setTextFormat(PLAIN)
        box.setWindowTitle(tr("Crear tabla en PostGIS"))
        box.setText(question)
        box.setInformativeText(tr("Se copiará la capa completa. La tabla quedará en la base de datos."))
        buttons = getattr(QMessageBox, "StandardButton", QMessageBox)
        box.setStandardButtons(buttons.Yes | buttons.No)
        box.setDefaultButton(buttons.No)
        if (box.exec() if hasattr(box, "exec") else box.exec_()) != buttons.Yes:
            return
        result = self.tools.registry.execute("import_to_postgis",
                    dict(connection=self.connected, layer=layer.id(), schema=schema, table=name, overwrite=False))
        self.list_tables()
        self.table.setCurrentText(name)
        self.message(translate_text(result["message"]))

    def _admin(self):
        v = self.pages["pgadmin"]
        v.addWidget(_text("Administra PostgreSQL en pgAdmin. Owen no le envía tu contraseña ni ejecuta SQL al abrirlo."))
        v.addWidget(self.button("Abrir pgAdmin", partial(self.launch, "pgadmin"), True))
        v.addSpacing(15)
        v.addWidget(_text("Para trabajar con una tabla en el mapa, guarda la conexión en QGIS y elige su esquema."))
        v.addWidget(self.button("Ir a PostGIS", partial(self.open_page, "postgres")))
        v.addStretch()

    def launch(self, key):
        if not data_icons.launch(key):
            self.message(tr("No se encontró la aplicación. Puedes seguir trabajando aquí con tus datos."), True)

    def _files(self, key):
        v = self.pages[key]
        is_sheet = key == "excel"
        sheet = _combo()
        if key == "gdb":
            from .automations import _Picker
            sheet = _Picker()
            sheet.setSizePolicy(POLICY.Expanding, POLICY.Fixed)
            sheet.setSizeAdjustPolicy(getattr(QComboBox, "SizeAdjustPolicy", QComboBox).AdjustToMinimumContentsLengthWithIcon)
            sheet.setStyleSheet("QComboBox::down-arrow {image: none;}")
            v.addWidget(_text("Abre una geodatabase de ArcGIS para revisar sus capas vectoriales y tablas en modo de lectura."))
        btn = self.button("Elegir carpeta .gdb" if key == "gdb" else "Elegir archivo", partial(self.browse, key), True)
        label = _text({"excel": "Excel, CSV o LibreOffice", "gpkg": "GeoPackage · .gpkg",
                       "gdb": "Geodatabase · .gdb"}[key])
        v.addLayout(_row(btn, label))
        v.addLayout(_row(_text("Hoja" if is_sheet else "Capa"), sheet))
        preview = QTableWidget()
        preview.setEditTriggers(getattr(QAbstractItemView, "EditTrigger", QAbstractItemView).NoEditTriggers)
        preview.setMinimumHeight(100)
        preview.setAlternatingRowColors(True)
        v.addWidget(preview, 1)
        self.files[key] = dict(sheet=sheet, label=label, preview=preview, layer=None)
        sheet.currentIndexChanged.connect(lambda _: self.perform(partial(self.preview, key)))
        if is_sheet:
            self.x, self.y = _combo(), _combo()
            v.addLayout(_row(_text("X · Longitud"), self.x, _text("Y · Latitud"), self.y))
            self.crs = QgsProjectionSelectionWidget()
            self.crs.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
            crs_label = _text("SRC")
            crs_label.setToolTip(tr("Sistema de coordenadas"))
            v.addLayout(_row(crs_label, self.crs))
            v.addLayout(_row(self.button("Añadir como tabla", partial(self.load_file, key)),
                             self.button("Crear puntos", self.points, True)))
            v.addLayout(_row(self.button("Abrir Excel", partial(self.launch, "excel")),
                             self.button("Revisar unión", partial(self.open_page, "join")),
                             self.button("Exportar capa", partial(self.open_page, "save"))))
        elif key == "gdb":
            v.addWidget(self.button("Añadir en modo de lectura", partial(self.load_file, key), True))
            v.addLayout(_row(self.button("Comparar versiones", partial(self.open_page, "versions")),
                             self.button("Copiar a GeoPackage", self.copy_gdb)))
        else:
            v.addLayout(_row(self.button("Añadir al mapa", partial(self.load_file, key), True),
                             self.button("Exportar capa", partial(self.open_page, "save"))))

    def copy_gdb(self):
        source = self.files["gdb"]["layer"]
        matches = [l for l in QgsProject.instance().mapLayers().values()
                   if source is not None and isinstance(l, QgsVectorLayer) and l.source() == source.source()]
        if len(matches) != 1:
            raise ToolError("Añade primero la capa elegida y comprueba que no esté duplicada.")
        self.open_page("save")
        self.output_layer.setCurrentIndex(self.output_layer.findData(matches[0].id()))
        self.format.setCurrentIndex(self.format.findData("gpkg"))
        self.selected.setChecked(False)

    def browse(self, key):
        if key == "gdb":
            path = QFileDialog.getExistingDirectory(self, tr("Elegir carpeta .gdb"))
            if path:
                self.set_file(key, path)
            return
        filters = "Excel / CSV / LibreOffice (*.xlsx *.xls *.ods *.csv)" if key == "excel" else "GeoPackage (*.gpkg)"
        path, _ = QFileDialog.getOpenFileName(self, tr("Elegir archivo"), "", filters)
        if path:
            self.set_file(key, path)

    def set_file(self, key, path):
        f = self.files[key]
        sheet = f["sheet"]
        sheet.clear()
        f["label"].setText("")
        f["preview"].clear()
        f.update(layer=None, path=None, header=None)
        f["preview"].setRowCount(0)
        f["preview"].setColumnCount(0)
        if key == "gdb":
            from ..core.local_gdb import catalog
            from ..tools.source_tools import _in_thread
            self.message(tr("Leyendo el catálogo local…"))
            try:
                names = _in_thread(lambda: catalog(path))
            except ValueError as exc:
                raise ToolError(str(exc)) from None
            if not names:
                raise ToolError(tr("No encontré hojas ni capas compatibles en el archivo."))
            f.update(path=path)
            f["label"].setText(Path(path).name)
            sheet.blockSignals(True)
            for name in names:
                sheet.addItem(name, ("ogr", str(path)+"|layername="+name))
            sheet.blockSignals(False)
            self.preview(key)
            return
        if key == "excel":
            self.x.clear()
            self.y.clear()
        allowed = (".xlsx", ".xls", ".ods", ".csv") if key == "excel" else (".gpkg",)
        if not Path(path).is_file() or Path(path).suffix.lower() not in allowed:
            raise ToolError(tr("Elige un archivo compatible guardado en el equipo."))
        layers = [l for l in QgsProviderRegistry.instance().querySublayers(path)
                  if l.providerKey() in ("ogr", "gdal")]
        if not layers:
            raise ToolError(tr("No encontré hojas ni capas compatibles en el archivo."))
        f.update(path=path)
        f["label"].setText(Path(path).name)
        sheet.blockSignals(True)
        for info in layers:
            sheet.addItem(info.name(), (info.providerKey(), info.uri()))
        sheet.blockSignals(False)
        self.preview(key)

    @staticmethod
    def _gdb_layer(uri, name):
        options = QgsVectorLayer.LayerOptions()
        if hasattr(options, "forceReadOnly"):
            options.forceReadOnly = True
        layer = QgsVectorLayer(uri, name, "ogr", options)
        if not layer.isValid():
            raise ToolError(tr("No se pudo abrir la capa."))
        layer.setReadOnly(True)
        if not layer.readOnly():
            raise ToolError("No se pudo activar el modo de lectura.")
        return layer

    def preview(self, key):
        f = self.files[key]
        f.update(layer=None, header=None)
        grid, sheet = f["preview"], f["sheet"]
        grid.clear()
        grid.setRowCount(0)
        grid.setColumnCount(0)
        if key == "excel":
            self.x.clear()
            self.y.clear()
        if not sheet.currentData():
            return
        provider, uri = sheet.currentData()
        name = sheet.currentText()
        if provider == "gdal":
            layer = QgsRasterLayer(uri, name)
            if not layer.isValid():
                raise ToolError(tr("No se pudo abrir la capa."))
            f["layer"] = layer
            self.message("%s · %d × %d · %s" % (name, layer.width(), layer.height(), layer.crs().authid()))
            return
        layer = self._gdb_layer(uri, name) if key == "gdb" else QgsVectorLayer(uri, name, "ogr")
        if not layer.isValid():
            raise ToolError(tr("No se pudo abrir la capa."))
        f["layer"] = layer
        fields = layer.fields().names()
        rows = list(layer.getFeatures(QgsFeatureRequest().setLimit(7)))
        if key == "excel" and rows and all(re.fullmatch(r"Field\d+|[A-Z]", s) for s in fields):
            names = [str(v).strip() for v in rows[0].attributes()]
            if all(names) and len(set(names)) == len(names) and all(re.search(r"[^\W\d_]", s) for s in names):
                fields = f["header"] = names
                rows.pop(0)
        visible = fields[:30]
        grid.setColumnCount(len(visible))
        grid.setHorizontalHeaderLabels(visible)
        for i, feature in enumerate(rows[:6]):
            grid.insertRow(i)
            for j, column in enumerate(visible):
                secret = re.search("passw|contrase|secret|token|api.?key", column, re.I)
                grid.setItem(i, j, QTableWidgetItem("••••" if secret else str(feature[j])[:100]))
        grid.resizeColumnsToContents()
        if key == "excel":
            for box, hints in ((self.x, X_HINTS), (self.y, Y_HINTS)):
                box.addItem("—", None)
                for field in fields:
                    box.addItem(field, field)
                box.setCurrentIndex(max(0, box.findData(field_hint(fields, hints))))
        self.message(tr("Vista previa local") + " · " + tr("Hasta 6 filas y 30 columnas"))
        if key == "gdb":
            self.message(tr("Sólo lectura · %d capas y tablas · %d campos") % (sheet.count(), len(fields))
                         + " · " + (layer.crs().authid() or tr("Tabla")))

    def load_file(self, key):
        f = self.files[key]
        if not f["layer"]:
            self.message(tr("Elige un archivo primero."), True)
            return
        source = f["layer"]
        if f.get("header"):
            layer = QgsVectorLayer("None", source.name(), "memory")
            fields = []
            for title, field in zip(f["header"], source.fields()):
                copy = QgsField(field)
                copy.setName(title)
                fields.append(copy)
            provider = layer.dataProvider()
            if not provider.addAttributes(fields):
                raise ToolError(tr("No se pudo abrir la capa."))
            layer.updateFields()
            batch = []
            for i, item in enumerate(source.getFeatures()):
                if i == 0:
                    continue
                row = QgsFeature(layer.fields())
                row.setAttributes(item.attributes())
                batch.append(row)
                if len(batch) == 1000:
                    if not provider.addFeatures(batch)[0]:
                        raise ToolError(tr("No se pudo abrir la capa."))
                    batch = []
            if batch and not provider.addFeatures(batch)[0]:
                raise ToolError(tr("No se pudo abrir la capa."))
        else:
            if any(l.source() == source.source() for l in QgsProject.instance().mapLayers().values()):
                self.message(tr("Esta capa ya está en el proyecto."))
                return
            layer = self._gdb_layer(source.source(), source.name()) if key == "gdb" else source.clone()
        self._add(layer)

    def points(self):
        f = self.files["excel"]
        x, y = self.x.currentData(), self.y.currentData()
        if f["layer"] and not f.get("header") and all(re.fullmatch(r"Field\d+|[A-Z]", field.name())
                                                     for field in f["layer"].fields()):
            raise ToolError(tr("Pon nombres de columna distintos en la primera fila."))
        if not f["layer"] or not x or not y or x == y:
            raise ToolError(tr("Elige dos columnas distintas para X e Y."))
        crs = self.crs.crs().authid()
        if not crs:
            raise ToolError(tr("Elige el sistema de coordenadas de la tabla."))
        args = dict(path=f["path"], x_field=x, y_field=y, crs=crs)
        if Path(f["path"]).suffix.lower() != ".csv":
            args.update(sheet=f["sheet"].currentText(), name=f["sheet"].currentText())
        self.message(self.tools.registry.execute("add_points_from_table", args)["message"])

    def _export(self):
        v = self.pages["save"]
        v.addWidget(_text("Crea una copia sin reemplazar archivos existentes. Para conservar la geometría usa GeoPackage."))
        self.output_layer, self.format = _combo(), _combo()
        for title, fmt in (("GeoPackage", "gpkg"), ("Excel", "xlsx"), ("CSV", "csv"), ("GeoJSON", "geojson")):
            self.format.addItem(title, fmt)
        self.selected = QCheckBox(tr("Sólo la selección"))
        form = QFormLayout()
        form.addRow(tr("Capa"), self.output_layer)
        form.addRow(tr("Formato"), self.format)
        v.addLayout(form)
        v.addWidget(self.selected)
        v.addWidget(self.button("Guardar copia…", self.save_copy, True))
        v.addWidget(self.button("Actualizar", lambda: self._layers(self.output_layer)))
        v.addStretch()

    def save_copy(self):
        layer = QgsProject.instance().mapLayer(self.output_layer.currentData() or "")
        if not layer:
            raise ToolError(tr("Elige una capa vectorial del proyecto."))
        if self.selected.isChecked() and not layer.selectedFeatureCount():
            raise ToolError(tr("Selecciona entidades antes de exportar."))
        fmt = self.format.currentData()
        name = table_name(layer.name())+"."+fmt
        path, _ = QFileDialog.getSaveFileName(self, tr("Guardar copia…"), name, "%s (*.%s)" % (fmt.upper(), fmt))
        if path:
            result = self.tools.registry.execute("export_layer", dict(layer=layer.id(), format=fmt, path=path,
                           only_selected=self.selected.isChecked(), add_to_project=False, overwrite=False))
            self.message(result["message"])

    def _join(self):
        v = self.pages["join"]
        v.addWidget(_text("Elige dos capas cargadas y sus claves. La revisión utiliza todas las filas."))
        self.left, self.right, self.lkey, self.rkey = (_combo() for _ in range(4))
        form = QFormLayout()
        form.addRow(tr("Capa de destino"), self.left)
        form.addRow(tr("Clave de la capa"), self.lkey)
        form.addRow(tr("Tabla de origen"), self.right)
        form.addRow(tr("Clave de la tabla"), self.rkey)
        v.addLayout(form)
        self.apply_join = self.button("Unir en el proyecto", partial(self.review, True))
        v.addLayout(_row(self.button("Comparar claves", self.review, True), self.apply_join))
        self.review_text = _text("")
        self.review_text.setWordWrap(True)
        v.addWidget(self.review_text)
        v.addStretch(1)
        v.addWidget(self.button("¿Qué debo revisar en mi proyecto?", self.advice))
        for combo in (self.left, self.right):
            combo.currentIndexChanged.connect(self._columns)
        for combo in (self.lkey, self.rkey):
            combo.currentIndexChanged.connect(self._invalidate)
        self._invalidate()

    def advice(self):
        self._invalidate()
        self.review_text.setText(translate_text(self.tools.registry.execute("project_next_steps", {})["message"]))

    def _invalidate(self, *_):
        self.apply_join.setEnabled(False)
        self.review_text.clear()

    def _columns(self, *_):
        self._invalidate()
        for combo, keys in ((self.left, self.lkey), (self.right, self.rkey)):
            layer = QgsProject.instance().mapLayer(combo.currentData() or "")
            keys.clear()
            if layer:
                keys.addItems(layer.fields().names())
        common = [self.lkey.itemText(i) for i in range(self.lkey.count())
                  if self.rkey.findText(self.lkey.itemText(i)) >= 0]
        hint = field_hint(common, ["cvegeo", "clave", "codigo", "cve", "code"])
        for keys in (self.lkey, self.rkey):
            if hint:
                keys.setCurrentText(hint)
            elif len(common) == 1:
                keys.setCurrentText(common[0])
            else:
                keys.setCurrentIndex(-1)

    def review(self, apply=False):
        self._invalidate()
        args = dict(layer=self.left.currentData(), table=self.right.currentData(),
                    layer_field=self.lkey.currentText(), table_field=self.rkey.currentText())
        if not all(args.values()):
            raise ToolError(tr("Elige dos capas cargadas y sus claves. La revisión utiliza todas las filas."))
        checked = self.tools.registry.execute("preview_join", args)
        self.review_text.setText(translate_text(checked["message"]))
        if not checked["ready"]:
            return
        if not apply:
            self.apply_join.setEnabled(True)
            return
        project = QgsProject.instance()
        dest = project.mapLayer(args["layer"])
        if any(item.joinLayerId() == args["table"] for item in dest.vectorJoins()):
            raise ToolError(tr("La tabla ya está unida a esta capa."))
        result = self.tools.registry.execute("join_table", dict(args, prefix="tabla_"))
        self.review_text.setText(translate_text(result["message"]))
