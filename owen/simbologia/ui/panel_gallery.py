"""Pestaña "Galería": buscar y aplicar símbolos de los estilos de QGIS (como la galería de ArcGIS Pro).

El símbolo elegido se aplica al botón de símbolo principal de la simbología primaria
(el símbolo único o la plantilla). El editor completo de propiedades (capas, efectos,
estructura) es el editor nativo de QGIS, que se abre desde cada botón de símbolo.
"""

import sqlite3

from qgis.PyQt.QtCore import QElapsedTimer, QSize, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import QColor, QIcon, QPen
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from qgis.core import QgsApplication, QgsCsException, QgsStyle, QgsSymbolLayerUtils

from .inline import ask
from .class_view import ACCENT
from ..core import arcgis_3d, arcgis_gallery, north_arrows
from .panel_base import RendererPanel
from ..i18n import tr

ALL = "__all__"
FAVORITES = "__favorites__"
ICON = QSize(48, 48)
ARCGIS_ALL = "__arcgis__"  # grupo con toda la galería de ArcGIS Pro; "__arcgis__/categoría" es una parte
NAME, SOURCE = Qt.ItemDataRole.UserRole, Qt.ItemDataRole.UserRole + 1


def symbol_entity():
    container = getattr(QgsStyle, "StyleEntity", None)
    if container is not None and hasattr(container, "SymbolEntity"):
        return container.SymbolEntity
    return QgsStyle.SymbolEntity


class CardDelegate(QStyledItemDelegate):
    """Tarjeta blanca con el símbolo y su nombre, tres por fila, como la galería de ArcGIS Pro.

    El icono se dibuja la primera vez que la tarjeta queda a la vista: la galería puede tener miles de símbolos.
    """

    HEIGHT = 92

    def __init__(self, parent, make_icon):
        super().__init__(parent)
        self.make_icon = make_icon
        self.icons = {}

    def icon(self, index):
        key = (index.data(SOURCE), index.data(NAME))
        if key not in self.icons:
            self.icons[key] = self.make_icon(*key)
        return self.icons[key]

    def sizeHint(self, option, index):  # noqa: N802 - API de Qt
        view = self.parent()
        width = view.viewport().width() - 8
        return QSize(max(80, width // max(3, width // 130) - 2 * view.spacing() - 1), self.HEIGHT)

    def paint(self, painter, option, index):
        painter.save()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        rect = option.rect.adjusted(1, 1, -1, -1)
        painter.fillRect(rect, QColor("white"))
        painter.setPen(QPen(QColor(ACCENT if selected else "#b4b4b4"), 2 if selected else 1))
        painter.drawRect(rect)
        self.icon(index).paint(painter, rect.adjusted(6, 6, -6, -28))
        painter.setPen(QColor("#333333"))
        text = rect.adjusted(4, rect.height() - 24, -4, -2)
        name = option.fontMetrics.elidedText(index.data(Qt.ItemDataRole.DisplayRole), Qt.TextElideMode.ElideRight, text.width())
        painter.drawText(text, Qt.AlignmentFlag.AlignCenter, name)
        painter.restore()


class GalleryPanel(QWidget):
    #: Se emite con el símbolo elegido (una copia).
    symbolChosen = pyqtSignal(object)
    #: Se emite con la ruta de un .lyrx que el usuario quiere aplicar a la capa activa.
    lyrxRequested = pyqtSignal(str)

    def __init__(self, style=None, parent=None, library_path=None):
        super().__init__(parent)
        self.library_path = library_path  # None = la del perfil
        self.style = style or QgsStyle.defaultStyle()
        self.target = None  # QgsSymbolButton al que se aplica el símbolo
        self.apply_3d = None  # función (símbolo, resultado de Library.symbol_3d) que lo pone en la vista 3D de la capa
        self.map_center = None  # función que da (punto, sistema de coordenadas) del centro del mapa, para las flechas de norte
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.notice = RendererPanel.hint("")
        layout.addWidget(self.notice)

        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Buscar símbolos…"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        self.group = RendererPanel.compact(QComboBox())
        self.group.currentIndexChanged.connect(self.refresh)
        row.addWidget(self.search, 1)
        row.addWidget(self.group, 1)
        layout.addLayout(row)

        self.found = QLabel()
        layout.addWidget(self.found)
        self.list = QListWidget()
        self.list.setViewMode(QListView.ViewMode.IconMode)
        self.list.setIconSize(ICON)
        self.list.setItemDelegate(CardDelegate(self.list, self._make_icon))
        self.list.setSpacing(3)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setResizeMode(QListView.ResizeMode.Adjust)
        self.list.setMovement(QListView.Movement.Static)
        self.list.setWordWrap(True)
        self.list.setMinimumHeight(260)
        self.list.itemDoubleClicked.connect(lambda item: self.apply_selected())
        self.list.currentItemChanged.connect(self._update_buttons)
        layout.addWidget(self.list, 1)

        buttons = QHBoxLayout()
        self.apply_button = QPushButton(QgsApplication.getThemeIcon("/symbologyEdit.svg"), tr("Aplicar"))
        self.apply_button.clicked.connect(self.apply_selected)
        self.favorite_button = QToolButton()
        self.favorite_button.setIcon(QgsApplication.getThemeIcon("/mIconFavorites.svg"))
        self.favorite_button.setToolTip(tr("Marcar o quitar de favoritos"))
        self.favorite_button.clicked.connect(self.toggle_favorite)
        self.save_button = QPushButton(QgsApplication.getThemeIcon("/mActionFileSave.svg"), tr("Guardar el actual…"))
        self.save_button.setToolTip(tr("Guardar el símbolo actual en tu galería de QGIS"))
        self.save_button.clicked.connect(self._ask_save)
        buttons.addWidget(self.apply_button)
        buttons.addWidget(self.favorite_button)
        buttons.addStretch(1)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)
        self.hint = RendererPanel.hint(tr("Doble clic en un símbolo para aplicarlo. La galería usa los estilos de QGIS (Configuración → Gestor de estilos)."))
        layout.addWidget(self.hint)

        arcgis = QHBoxLayout()
        self.import_stylx_button = QPushButton(QgsApplication.getThemeIcon("/mActionFileOpen.svg"), tr("Importar .stylx…"))
        self.import_stylx_button.setToolTip(tr("Agregar los símbolos, esquemas de color y colores de un estilo de ArcGIS Pro"))
        self.import_stylx_button.clicked.connect(self._ask_import_stylx)
        self.lyrx_button = QPushButton(QgsApplication.getThemeIcon("/mActionAddLayer.svg"), tr("Aplicar .lyrx…"))
        self.lyrx_button.setToolTip(tr("Aplicar a la capa activa la simbología de una capa de ArcGIS Pro"))
        self.lyrx_button.clicked.connect(self._ask_lyrx)
        arcgis.addWidget(self.import_stylx_button)
        arcgis.addWidget(self.lyrx_button)
        arcgis.addStretch(1)
        layout.addLayout(arcgis)
        self._add_arcgis_gallery(layout)
        self._populate_groups()
        self.set_target(None)

    # -- destino ---------------------------------------------------------------------
    def set_target(self, button, description=""):
        chosen = self.group.currentText()
        self.target = button
        if self._kind() != self.shown_kind:  # las categorías de ArcGIS Pro dependen de si es punto, línea o polígono
            first_time = self.shown_kind is None
            self._populate_groups()
            self.group.blockSignals(True)
            if not (first_time and chosen == tr("Todos los estilos")) and self.group.findText(chosen) >= 0:
                self.group.setCurrentIndex(self.group.findText(chosen))
            self.group.blockSignals(False)
        enabled = button is not None
        for widget in (self.list, self.search, self.group, self.apply_button, self.save_button, self.favorite_button):
            widget.setEnabled(enabled)
        self.notice.setText(
            tr("Se aplica a: {description}.").format(description=description) if enabled else tr("Esta simbología no usa un símbolo editable desde la galería.")
        )
        self.refresh()

    def target_type(self):
        return self.target.symbolType() if self.target is not None else None

    # -- contenido ---------------------------------------------------------------------
    def _populate_groups(self):
        self.shown_kind = self._kind()
        self.group.blockSignals(True)
        self.group.clear()
        self.group.addItem(tr("Todos los estilos"), ALL)
        self.group.addItem(tr("Favoritos"), FAVORITES)
        for tag in sorted(self.style.tags(), key=str.lower):
            self.group.addItem(tag, tag)
        library, start = self.library(), 0
        if library is not None and self._kind() is not None:
            self.group.insertSeparator(self.group.count())
            self.group.addItem(tr("ArcGIS Pro: todos"), ARCGIS_ALL)
            start = self.group.count() - 1  # con la galería traída, es lo primero que se ve
            for category in library.categories(self._kind()):
                self.group.addItem(f"ArcGIS Pro: {category or tr('Otros')}", f"{ARCGIS_ALL}/{category}")
        self.group.setCurrentIndex(start)
        self.group.blockSignals(False)

    def _names_in_group(self):
        key = self.group.currentData()
        if key == FAVORITES:
            return set(self.style.symbolsOfFavorite(symbol_entity()))
        if key and key != ALL:
            tag_id = self.style.tagId(key)
            return set(self.style.symbolsWithTag(symbol_entity(), tag_id))
        return None

    def matching_names(self):
        """Símbolos de los estilos de QGIS que tocan mostrar (los de ArcGIS Pro: :meth:`arcgis_entries`)."""
        wanted = self.target_type()
        if wanted is None or str(self.group.currentData()).startswith(ARCGIS_ALL):
            return []
        allowed = self._names_in_group()
        text = self.search.text().strip().lower()
        names = []
        for name in self.style.symbolNames():
            if allowed is not None and name not in allowed:
                continue
            if text and text not in name.lower() and not any(text in tag.lower() for tag in self.style.tagsOfSymbol(symbol_entity(), name)):
                continue
            symbol = self.style.symbol(name)
            if symbol is None or symbol.type() != wanted:
                continue
            names.append(name)
        favorites = set(self.style.symbolsOfFavorite(symbol_entity()))
        return sorted(names, key=lambda name: (name not in favorites, name.lower()))  # favoritos primero, como en ArcGIS Pro

    def _kind(self):
        """Tipo de símbolo del destino, con los nombres de la galería de ArcGIS Pro."""
        from .widgets import symbol_type

        wanted = self.target_type()
        return next((kind for kind in ("point", "line", "polygon") if wanted is not None and symbol_type(kind) == wanted), None)

    def arcgis_entries(self):
        group, library = self.group.currentData(), self.library()
        inside = str(group).startswith(ARCGIS_ALL)
        if library is None or self._kind() is None or not (inside or group in (None, ALL)):
            return []
        return library.entries(self._kind(), group[len(ARCGIS_ALL) + 1:] if inside and group != ARCGIS_ALL else None, self.search.text())

    def _make_icon(self, source, name):
        symbol = self._symbol(source, name)
        if symbol is None:
            return QIcon()
        if hasattr(symbol, "size"):  # un marcador más grande que la tarjeta se ve entero, reducido
            pixels = symbol.size() * _pixels_per_unit(symbol)
            if pixels > ICON.height():
                symbol = symbol.clone()
                symbol.setSize(symbol.size() * ICON.height() / pixels)
        return QgsSymbolLayerUtils.symbolPreviewIcon(symbol, ICON)

    def _symbol(self, source, name):
        if source == "arcgis":
            library = self.library()
            return library.symbol(name) if library is not None else None
        return self.style.symbol(name)

    def refresh(self, *_):
        self.list.clear()
        icons = self.list.itemDelegate().icons
        for key in [key for key in icons if key[0] == "qgis"]:  # los de los estilos del usuario pueden haber cambiado
            del icons[key]
        favorites = set(self.style.symbolsOfFavorite(symbol_entity()))
        for name in self.matching_names():
            item = QListWidgetItem(("★ " if name in favorites and self.group.currentData() != FAVORITES else "") + name)
            item.setData(NAME, name)
            item.setData(SOURCE, "qgis")
            item.setToolTip(name)
            self.list.addItem(item)
        for name, label, category in self.arcgis_entries():
            item = QListWidgetItem(label)
            item.setData(NAME, name)
            item.setData(SOURCE, "arcgis")
            item.setToolTip(f"{label}\nArcGIS Pro: {category or tr('Otros')}")
            self.list.addItem(item)
        self.found.setText(tr("Símbolos encontrados: {count}").format(count=self.list.count()))
        self._update_buttons()

    def _update_buttons(self, *_):
        has = self.list.currentItem() is not None and self.target is not None
        self.apply_button.setEnabled(has)
        self.favorite_button.setEnabled(has)

    # -- acciones ---------------------------------------------------------------------
    def selected_name(self):
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def selected_symbol(self):
        item = self.list.currentItem()
        return self._symbol(item.data(SOURCE), item.data(NAME)) if item is not None else None

    def apply_selected(self):
        if self.selected_name() is None or self.target is None:
            return
        symbol, text = self._located_arrow()
        symbol = symbol or self.selected_symbol()
        if symbol is None:
            return
        self.target.setSymbol(symbol.clone())  # el botón emite "changed": el panel se actualiza
        self.symbolChosen.emit(symbol.clone())
        text = text or self._apply_3d(symbol)
        if text:
            self.notice.setText(text)

    def _apply_3d(self, symbol):
        """Si lo elegido es un modelo o un edificio, lo pone también en 3D. Devuelve el aviso."""
        item = self.list.currentItem()
        library = self.library() if item is not None and item.data(SOURCE) == "arcgis" else None
        if library is None:
            return ""
        try:
            found = library.symbol_3d(item.data(NAME))
        except arcgis_3d.Gallery3DError as error:
            return f"⚠ {item.text()}: {error}."
        if found is None:
            return ""
        if self.apply_3d is None or not self.apply_3d(symbol, found):
            return tr("⚠ Este QGIS no tiene vista 3D: queda solo el símbolo del mapa.")
        return tr("{text} quedó también en 3D: se ve en Simbología 3D → Abrir vista 3D. ").format(text=item.text()) + " ".join(f"⚠ {note[:1].upper()}{note[1:]}." for note in found["notes"])

    def _located_arrow(self):
        """``(símbolo, aviso)`` si lo elegido es una flecha con declinación: se arma para el centro del mapa y la fecha de hoy."""
        item = self.list.currentItem()
        library = self.library() if item is not None and item.data(SOURCE) == "arcgis" else None
        if library is None or not library.is_north_arrow(item.data(NAME)):
            return None, ""
        frozen = tr("⚠ La flecha tiene la declinación de ejemplo de ArcGIS Pro, no la de tu mapa")
        if self.map_center is None:
            return None, frozen + "."
        try:
            place = north_arrows.Place.at(*self.map_center())
            symbol = library.north_arrow(item.data(NAME), place)
        except (ValueError, QgsCsException) as error:
            return None, f"{frozen}: {error}."
        text = tr("Flecha para el centro del mapa: {text}. Si cambias de zona, vuelve a aplicarla.").format(text=place.text())
        return symbol, text if place.in_range() else text + tr(" ⚠ La fecha está fuera de los años del modelo magnético (2025 a 2030).")

    def toggle_favorite(self):
        name = self.selected_name()
        if name is None:
            return
        entity = symbol_entity()
        if self.list.currentItem().data(SOURCE) == "arcgis":  # la galería de ArcGIS Pro no se modifica: se copia a los estilos del usuario
            if name not in self.style.symbolNames():
                self.style.addSymbol(name, self.selected_symbol(), True)
            self.style.addFavorite(entity, name)
            self.notice.setText(tr("«{name}» quedó en tus favoritos y en tus estilos de QGIS.").format(name=name))
            self.refresh()
            self._select(name)
            return
        if name in self.style.symbolsOfFavorite(entity):
            self.style.removeFavorite(entity, name)
        else:
            self.style.addFavorite(entity, name)
        self.refresh()
        self._select(name)

    def save_current(self, name, favorite=False):
        """Guarda el símbolo del destino en el estilo. Devuelve el nombre usado."""
        if self.target is None or self.target.symbol() is None:
            raise ValueError(tr("No hay símbolo que guardar."))
        name = (name or "").strip()
        if not name:
            raise ValueError(tr("Escribe un nombre para el símbolo."))
        if name in self.style.symbolNames():
            raise ValueError(tr("Ya existe un símbolo llamado «{name}».").format(name=name))
        if not self.style.addSymbol(name, self.target.symbol().clone(), True):
            raise ValueError(tr("QGIS no pudo guardar el símbolo."))
        if favorite:
            self.style.addFavorite(symbol_entity(), name)
        self.refresh()
        self._select(name)
        return name

    def _ask_save(self):
        def save(name):
            try:
                self.save_current(name, favorite=True)
            except ValueError as error:
                self.notice.setText(f"⚠ {error}")

        ask(self, tr("Guardar símbolo"), tr("Nombre del símbolo:"), save)

    # -- Galería de ArcGIS Pro ----------------------------------------------------------
    def library(self):
        """La galería traída de ArcGIS Pro, o ``None``."""
        try:
            return arcgis_gallery.library(self.library_path)
        except (OSError, sqlite3.Error) as error:
            self.notice.setText(tr("⚠ No se pudo abrir la galería de ArcGIS Pro: {error}").format(error=error))
            return None

    def _add_arcgis_gallery(self, layout):
        """Botón para traer la galería del ArcGIS Pro instalado aquí; sin ArcGIS Pro no aparece."""
        self.builder, self.failures = None, []
        self.gallery_button = QPushButton()
        self.gallery_button.setToolTip(tr("Lee los estilos del ArcGIS Pro instalado en esta computadora y los convierte para tu QGIS"))
        self.gallery_button.clicked.connect(self._toggle_build)
        self.progress = QProgressBar()
        self.progress.hide()
        layout.insertWidget(1, self.gallery_button)
        layout.insertWidget(2, self.progress)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._build_some)
        self._update_gallery_button()

    def _update_gallery_button(self):
        source, library = arcgis_gallery.installed_style(), self.library()
        self.gallery_button.setVisible(bool(source) and (library is None or library.outdated(source)))
        self.gallery_button.setText(tr("Traer la galería de ArcGIS Pro") if library is None else tr("Actualizar la galería de ArcGIS Pro"))

    def _toggle_build(self):
        if self.builder is not None:
            self._stop_build(tr("Se canceló: no se cambió nada."))
            return
        self.start_build(arcgis_gallery.installed_style())

    def start_build(self, source):
        """Empieza a traer la galería, por partes para no congelar QGIS."""
        self.builder = arcgis_gallery.build(source, self.library_path)
        self.gallery_button.setText(tr("Cancelar"))
        self.progress.setValue(0)
        self.progress.show()
        self.timer.start(0)

    def _stop_build(self, text):
        self.timer.stop()
        if self.builder is not None:
            self.builder.close()
        self.builder = None
        self.progress.hide()
        self._update_gallery_button()
        self.notice.setText(text)
        self.notice.show()

    def _build_some(self):
        clock = QElapsedTimer()
        clock.start()
        try:
            while clock.elapsed() < 80:
                step = next(self.builder)
                if isinstance(step, dict):
                    self._finish_build(step)
                    return
                self.progress.setMaximum(step[1])
                self.progress.setValue(step[0])
        except Exception as error:  # se detiene y se dice; queda la galería anterior
            self._stop_build(tr("⚠ No se pudo traer la galería: {error}").format(error=error))

    def _finish_build(self, report):
        report["failed"] += arcgis_gallery.install_extras(report)
        self.list.itemDelegate().icons.clear()
        self._populate_groups()
        self.group.setCurrentIndex(max(0, self.group.findData(ARCGIS_ALL)))
        self._stop_build(gallery_summary(report))
        self.notice.setToolTip(stylx_details(report))
        self.refresh()

    # -- ArcGIS ----------------------------------------------------------------------
    def import_stylx(self, path):
        """Importa un .stylx al estilo de la galería y muestra sus símbolos. Devuelve el reporte."""
        from ..core import arcgis_import

        report = arcgis_import.import_stylx(path, self.style)
        if report["colors"]:
            try:
                arcgis_import.save_palette(report["tag"], report["colors"])
            except (OSError, ValueError) as error:
                report["failed"].append((tr("Colores"), str(error)))
                report["colors"] = []
        self._populate_groups()
        index = self.group.findData(report["tag"])
        if index >= 0:
            self.group.setCurrentIndex(index)
        self.refresh()
        self.notice.setText(stylx_summary(report))
        return report

    def _ask_import_stylx(self):
        from qgis.PyQt.QtWidgets import QFileDialog, QMessageBox

        path, _ = QFileDialog.getOpenFileName(self, tr("Importar estilo de ArcGIS Pro"), "", tr("Estilos de ArcGIS Pro (*.stylx)"))
        if not path:
            return
        try:
            report = self.import_stylx(path)
        except ValueError as error:
            QMessageBox.warning(self, tr("No se pudo importar"), str(error))
            return
        box = QMessageBox(self)
        box.setWindowTitle(tr("Estilo importado"))
        box.setText(stylx_summary(report))
        details = stylx_details(report)
        if details:
            box.setDetailedText(details)
        box.exec() if hasattr(box, "exec") else box.exec_()

    def _ask_lyrx(self):
        from qgis.PyQt.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(self, tr("Aplicar capa de ArcGIS Pro"), "", tr("Capas de ArcGIS Pro (*.lyrx)"))
        if path:
            self.lyrxRequested.emit(path)

    def _select(self, name):
        for index in range(self.list.count()):
            if self.list.item(index).data(Qt.ItemDataRole.UserRole) == name:
                self.list.setCurrentRow(index)
                return


def _pixels_per_unit(symbol):
    """Píxeles de pantalla por unidad de tamaño del símbolo (puntos o milímetros)."""
    from ..core.cim import points_unit

    return 96 / 72 if symbol.sizeUnit() == points_unit() else 96 / 25.4


def gallery_summary(report):
    counts = report["counts"]
    symbols = sum(counts.get(kind, 0) for kind in ("point", "line", "polygon"))
    colors = sum(len(group) for group in report["colors"].values())
    text = (tr("Galería de ArcGIS Pro: {symbols} símbolos, {get} esquemas de color (en el menú de cada rampa), "
               "{colors} colores (paletas del selector de color), {v} estilos de texto y {v2} de colocación.").format(symbols=symbols, get=counts.get('ramp', 0), colors=colors, v=len(report['texts']), v2=len(report['labels'])))
    if report["failed"]:
        text += tr(" {v} no se pudieron convertir.").format(v=len(report['failed']))
    if report["skipped"]:
        text += tr(" {values} son elementos de composición o de otro tipo sin equivalente.").format(values=sum(report['skipped'].values()))
    return text


def stylx_summary(report):
    parts = [tr("{v} símbolos importados en la etiqueta «{v2}»").format(v=len(report['imported']), v2=report['tag'])]
    if report["ramps"]:
        parts.append(tr("{v} esquemas de color, en las rampas con esa etiqueta").format(v=len(report['ramps'])))
    if report["colors"]:
        parts.append(tr("{v} colores, en la paleta «{v2}» del selector de color").format(v=len(report['colors']), v2=report['tag']))
    if report["approximated"]:
        parts.append(tr("{v} con aproximaciones").format(v=len(report['approximated'])))
    if report["failed"]:
        parts.append(tr("{v} no se pudieron convertir").format(v=len(report['failed'])))
    if report["skipped"]:
        parts.append(tr("{v} elementos de otro tipo (etiquetas, leyendas…) se omitieron").format(v=report['skipped']))
    return ". ".join(parts) + "."


def stylx_details(report):
    lines = []
    if report["approximated"]:
        lines.append(tr("Aproximaciones:"))
        lines += [f"  • {name}: {', '.join(notes)}" for name, notes in report["approximated"]]
    if report["failed"]:
        lines.append(tr("No convertidos:"))
        lines += [f"  • {name}: {reason}" for name, reason in report["failed"]]
    return "\n".join(lines)
