"""Buscador mundial: qué fuentes hay de un tema en una zona, si dos se pueden cruzar, bajarlas y conectar servicios.

Usa las mismas herramientas que el chat (find/compare/download_world_data y connect_data_service)."""
from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QFormLayout, QHeaderView, QLineEdit, QListWidget, QPushButton,
                                 QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from ..core import services, world_catalog as catalog, world_data as data
from ..core.friendly import message as friendly
from ..core.i18n import tr, translate_text
from . import icons, theme
from .widgets import DialogHead, finish
from .data_hub import _row, _text

_VIEW = getattr(QAbstractItemView, "EditTrigger", QAbstractItemView)
_SELECT = getattr(QAbstractItemView, "SelectionBehavior", QAbstractItemView)
_RESIZE = getattr(QHeaderView, "ResizeMode", QHeaderView)
_DATED = {"cobertura": 2, "bosque": 2, "luz_nocturna": 1}      # cuántos años acepta cada descarga


def _to_html(text):
    from .sources_dialog import _md_html
    return _md_html(text)


class FinderDialog(QDialog):
    def __init__(self, tools, parent=None):
        super().__init__(parent)
        self.tools, self.rows, self.busy = tools, [], False
        self.colors = colors = theme.tokens()
        self.setObjectName("OwenFinder")
        self.setWindowTitle(tr("Owen · Buscador mundial"))
        self.setStyleSheet(theme.dialog_qss(colors, self.objectName()) + """
            QTableWidget, QListWidget, QTextBrowser {background: %(bg_field)s; color: %(text_primary)s;
                border: 1px solid %(border_subtle)s; border-radius: 8px;}
            QTableWidget::item {padding: 4px 6px;}
            QTableWidget::item:selected, QListWidget::item:selected {background: %(accent_soft)s; color: %(accent_text)s;}
            QHeaderView::section {color: %(text_secondary)s; background: %(bg_elevated)s; padding: 6px; border: none;}
        """ % colors)
        self.resize(860, 640)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(10)
        box.addWidget(DialogHead(colors, icons.globe_icon, tr("Buscador mundial"),
                                 tr("Busca datos de cualquier país o conecta un servicio de mapas.")))
        tabs = QTabWidget()
        tabs.setObjectName("owenSegmented")
        tabs.tabBar().setDrawBase(False)
        tabs.addTab(self._find_page(), tr("Buscar datos"))
        tabs.addTab(self._service_page(), tr("Conectar un servicio"))
        self.tabs = tabs
        box.addWidget(tabs, 1)
        self.status = _text("")
        self.status.setStyleSheet(theme.muted(colors))
        self.stop = theme.set_class(QPushButton(tr("Detener")), "secondary")
        self.stop.hide()
        self.stop.clicked.connect(self._stop)
        foot = _row(self.status, self.stop)
        foot.setStretch(0, 1)
        box.addLayout(foot)
        finish(self, colors, ((self.find, icons.search_icon), (self.get, icons.download_icon),
                              (self.page, icons.globe_icon), (self.stop, icons.stop_icon)))
        self.search()

    # ------------------------------------------------------------ buscar
    def _find_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        form = QFormLayout()
        self.topic = QComboBox()
        for key, (name, _rx) in catalog.TOPICS.items():
            text = tr(name)
            self.topic.addItem(text[:1].upper() + text[1:], key)
        self.zone = QComboBox()
        self.zone.setEditable(True)
        self.zone.addItem(tr("Vista actual del mapa"))
        from qgis.core import QgsVectorLayer
        from ..tools.qgis_tools import own_layers
        for lyr in own_layers():
            if isinstance(lyr, QgsVectorLayer) and int(getattr(lyr.geometryType(), "value", lyr.geometryType())) == 2:
                self.zone.addItem(lyr.name(), lyr.id())
        self.zone.lineEdit().setPlaceholderText(tr("Lugar, capa o «26.08, -98.28, 5 km»"))
        self.year, self.year2 = QLineEdit(), QLineEdit()
        for edit, hint in ((self.year, "Año"), (self.year2, "Comparar con el año")):
            edit.setPlaceholderText(tr(hint))
            edit.setMaximumWidth(170)
        self.find = theme.set_class(QPushButton(tr("Buscar fuentes")), "primary")
        form.addRow(tr("Tema"), self.topic)
        form.addRow(tr("Zona"), self.zone)
        dates = _row(self.year, self.year2, self.find)
        dates.addStretch(1)
        form.addRow(tr("Fecha"), dates)
        lay.addLayout(form)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels([tr("Fuente"), tr("Fechas"), tr("Detalle"), tr("Licencia"), tr("Acceso")])
        self.table.setEditTriggers(_VIEW.NoEditTriggers)
        self.table.setSelectionBehavior(_SELECT.SelectRows)
        self.table.setWordWrap(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(_RESIZE.Stretch)
        head.setSectionResizeMode(1, _RESIZE.ResizeToContents)
        lay.addWidget(self.table, 3)
        self.detail = QTextBrowser()
        self.detail.setOpenExternalLinks(True)
        lay.addWidget(self.detail, 2)
        self.kind = QComboBox()
        self.get = theme.set_class(QPushButton(tr("Descargar la zona")), "primary")
        self.page = theme.set_class(QPushButton(tr("Abrir su página")), "secondary")
        lay.addLayout(_row(self.kind, self.get, self.page))
        self.find.clicked.connect(self.search)
        self.topic.currentIndexChanged.connect(self.search)
        self.table.itemSelectionChanged.connect(self.describe)
        self.get.clicked.connect(self.download)
        self.page.clicked.connect(self.open_page)
        return page

    def zone_text(self):
        text = self.zone.currentText().strip()
        i = self.zone.findText(text)
        if i == 0:
            return "vista"
        return self.zone.itemData(i) if i > 0 else text

    def _year(self, edit):
        text = edit.text().strip()
        if not text:
            return None
        if not (text.isdigit() and len(text) == 4):
            raise ValueError("Escribe el año con cuatro números, por ejemplo 2020.")
        return int(text)

    def search(self, *_args):
        if self.busy:
            return
        try:
            year = self._year(self.year)
            place = self._quiet_zone()
        except Exception as exc:  # noqa: BLE001 - se enseña en la ventana
            self.say(translate_text(friendly(exc) or str(exc)))
            return
        self.rows = [e for e, _f in catalog.find(self.topic.currentData(), place, year)]
        self.table.setRowCount(len(self.rows))
        for i, e in enumerate(self.rows):
            for j, text in enumerate((tr(e["name"]), catalog.period(e), tr(e["detail"]), tr(e["license"]), tr(catalog.ACCESS[e["access"]]))):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.table.setItem(i, j, item)
        self.table.resizeRowsToContents()
        if self.rows:
            self.table.selectRow(0)
        self.describe()                     # si la fila 0 ya estaba elegida, Qt no avisa del cambio
        self.say(tr("Hay %d fuentes. Elige dos o más con Ctrl para compararlas.") % len(self.rows))

    def _quiet_zone(self):
        """País de la zona para dejar sólo las fuentes que la cubren; un mapa vacío no impide buscar."""
        from ..tools.registry import ToolError
        from ..tools.world_zone import resolve
        zone = self.zone_text()
        if not zone:
            return "MX"
        try:
            return resolve(self.tools, zone).iso
        except ToolError:
            if zone == "vista":
                return "MX"
            raise

    def picked(self):
        return [self.rows[i] for i in sorted({x.row() for x in self.table.selectedIndexes()}) if i < len(self.rows)]

    def describe(self):
        rows = self.picked()
        one = rows[0] if len(rows) == 1 else None
        source = one.get("source") if one else None
        if len(rows) > 1:
            self.detail.setHtml(_to_html(catalog.comparison(rows[:4])))
        elif one:
            how = tr("Owen la baja con el botón de abajo.") if source else (
                tr("Pídela en el chat así: «%s».") % one["phrase"].replace("{z}", tr("tu zona")) if one.get("phrase")
                else tr("Owen todavía no la baja. Abre su página."))
            self.detail.setHtml(_to_html("**%s**\n%s.\n%s\n%s" % (tr(one["name"]), tr(one["what"]), tr(one["note"]), how)))
        else:
            self.detail.clear()
        self.kind.clear()
        if source == "lugares":
            self.kind.addItem(tr("Todos los lugares"), None)
            for name in data.PLACES:
                self.kind.addItem(tr(name[:1].upper() + name[1:]), name)
        elif source == "limites":
            for key, name in data.LEVEL_NAMES.items():
                self.kind.addItem(tr(name), key)
        self.kind.setVisible(source in ("lugares", "limites"))
        self.get.setEnabled(bool(source))
        self.page.setEnabled(bool(one))
        self.year2.setEnabled(_DATED.get(source, 0) == 2)

    def open_page(self):
        rows = self.picked()
        if rows:
            QDesktopServices.openUrl(QUrl(rows[0]["url"]))

    def download(self):
        rows = self.picked()
        if len(rows) != 1 or not rows[0].get("source"):
            return
        source = rows[0]["source"]
        args = {"source": source, "zone": self.zone_text()}
        try:
            for i, (key, edit) in enumerate((("year", self.year), ("year2", self.year2))):
                value = self._year(edit) if i < _DATED.get(source, 0) else None
                if value:
                    args[key] = value
        except ValueError as exc:
            self.say(tr(str(exc)))
            return
        if self.kind.currentData():
            args["category" if source == "lugares" else "level"] = self.kind.currentData()
        out = self.run("download_world_data", args)
        if out:
            self.detail.setHtml(_to_html(out["message"]))

    # ------------------------------------------------------------ servicios
    def _service_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(_text("Pega la dirección de un servicio o de un archivo. Owen reconoce WMS, WMTS, WFS, OGC API, ArcGIS, STAC, CKAN, "
                            "teselas y archivos GeoJSON, GPKG, KML, TIF o ZIP."))
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://…")
        self.check = theme.set_class(QPushButton(tr("Revisar")), "primary")
        row = _row(self.url, self.check)
        row.setStretch(0, 1)
        lay.addLayout(row)
        self.layers = QListWidget()
        lay.addWidget(self.layers, 1)
        self.search_text = QLineEdit()
        self.search_text.setPlaceholderText(tr("Qué buscar en ese portal, por ejemplo hospitales"))
        self.search_text.hide()
        lay.addWidget(self.search_text)
        self.open = theme.set_class(QPushButton(tr("Añadir al mapa")), "primary")
        self.open.setEnabled(False)
        lay.addWidget(self.open, 0, Qt.AlignmentFlag.AlignLeft)
        self.check.clicked.connect(self.inspect)
        self.url.returnPressed.connect(self.inspect)
        self.search_text.returnPressed.connect(self.inspect)
        self.open.clicked.connect(self.add_layer)
        self.url.textChanged.connect(self._new_address)
        self.layers.itemSelectionChanged.connect(lambda: self.open.setEnabled(bool(self.layers.selectedItems()) and not self.busy))
        self.layers.itemDoubleClicked.connect(lambda _item: self.add_layer())
        return page

    def _new_address(self, *_args):
        self.layers.clear()
        self.search_text.clear()
        self.search_text.hide()

    def inspect(self):
        url, text = self.url.text().strip(), self.search_text.text().strip()
        if not url:
            return
        services.LAST["at"] = 0
        out = self.run("connect_data_service", {"url": url, **({"layer": text} if text else {})})
        self._fill(out)

    def _fill(self, out):
        if not out:
            return
        self.layers.clear()
        if out.get("layers"):                       # sólo había una capa: ya está en el mapa
            return
        if services.LAST["at"]:
            for r in services.LAST["layers"]:
                extra = " · ".join(str(r[k]) for k in ("group", "format", "period", "date") if r.get(k) and "/" not in str(r[k]))
                self.layers.addItem(r["title"] + (" (%s)" % extra if extra else ""))
        else:
            self.search_text.show()
            self.search_text.setFocus()
        self.say(out["message"].split("\n")[0])

    def add_layer(self):
        i = self.layers.currentRow()
        if i < 0 or self.busy:
            return
        services.LAST["at"] = 0
        out = self.run("connect_data_service", {"layer": str(i + 1)})
        if out and not out.get("layers"):
            self._fill(out)

    # ------------------------------------------------------------ correr
    def say(self, text):
        self.status.setText(text)

    def _stop(self):
        from ..tools import background
        background.cancel_current()
        self.say(tr("Deteniendo…"))

    def run(self, tool, args):
        """Corre una herramienta de Owen sin cerrar ni repetir la ventana. → resultado o None (y el motivo abajo)."""
        if self.busy:
            return None
        from ..tools import background
        background.reset_cancel()
        old = background._listener
        background.set_progress_listener(lambda _pct, text="": self.say(text))
        self.busy = True
        self.tabs.setEnabled(False)
        self.stop.show()
        self.say(tr("Consultando…") if tool == "connect_data_service" else tr("Descargando…"))
        try:
            out = self.tools.registry.execute(tool, args)
            self.say(out["message"].split("\n")[0])
            return out
        except Exception as exc:  # noqa: BLE001 - se enseña en la ventana
            self.say(translate_text(friendly(exc) or str(exc)))
            return None
        finally:
            background.set_progress_listener(old)
            background.reset_cancel()
            self.busy = False
            self.tabs.setEnabled(True)
            self.stop.hide()

    def reject(self):
        if not self.busy:
            super().reject()
