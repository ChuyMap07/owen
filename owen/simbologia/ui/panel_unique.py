"""Panel "Valores únicos" (equivalente a Unique Values de ArcGIS Pro)."""

import html

from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtGui import QFont
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QSizePolicy,
    QTabWidget,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
    QVBoxLayout,
)
from qgis.core import QgsCategorizedSymbolRenderer, QgsLimitedRandomColorRamp, QgsStyle
from qgis.gui import QgsFieldComboBox, QgsFieldExpressionWidget

from ..compat import python_value
from ..core import class_details, class_table, data, renderers, style_match
from ..core.arcgis_import import cast_value
from ..core.expressions import NULL_LABEL, unique_values_expression
from . import theme
from .class_details import ClassDetailsMixin
from .class_view import INNER_TABS, add_header_check, class_icon, flat_more_button, set_header_check, style_class_table, style_tabs
from .panel_base import RendererPanel
from .inline import ask, open_dialog
from .widgets import (
    all_field_filter, color_options_button, edit_symbol_inline, open_symbol_on_click, symbol_type,
)
from ..i18n import tr

COL_SYMBOL, COL_VALUE, COL_LABEL, COL_COUNT, COL_DESCRIPTION = range(5)
MAX_FIELDS = 3
MAX_AUTO_CLASSES = 500
ALL_SYMBOLS = tr("Todos los símbolos")
INDEX_ROLE = Qt.ItemDataRole.UserRole  # posición de la clase; en los encabezados, su nombre


def value_text(key):
    return NULL_LABEL if key is None else str(key)


class UniqueValuesPanel(ClassDetailsMixin, RendererPanel):
    renderer_id = "unique_values"
    title = tr("Valores únicos")
    description = tr("Un símbolo distinto por cada valor (o combinación de hasta 3 campos).")
    icon_name = "/rendererCategorizedSymbol.svg"

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        self.entries = []  # dicts: values, symbol, label, count, visible, custom_label
        self.has_nulls = False
        self.omitted_values = 0  # valores que no entraron en las clases automáticas

        form = self.form()
        self.field_widget = QgsFieldExpressionWidget()
        self.field_widget.setFilters(all_field_filter())
        self.field_widget.fieldChanged.connect(self._on_fields_changed)
        self.add_field_button = QPushButton(tr("Agregar campo"))
        self.add_field_button.setToolTip(tr("Combinar los valores de otro campo (hasta 3)"))
        self.add_field_button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.add_field_button.clicked.connect(self._show_next_field)
        form.addRow(tr("Campo 1"), self.field_widget)

        self.extra_fields = []
        self.extra_labels = []
        self.extra_count = 0  # campos adicionales activos (no depende de la visibilidad del panel)
        for number in range(2, MAX_FIELDS + 1):
            combo = QgsFieldComboBox()
            combo.setAllowEmptyFieldName(True)
            combo.fieldChanged.connect(self._on_fields_changed)
            label = QLabel(tr("Campo {number}").format(number=number))
            form.addRow(label, combo)
            combo.setVisible(False)
            label.setVisible(False)
            self.extra_fields.append(combo)
            self.extra_labels.append(label)
        form.addRow("", self.add_field_button)

        self.ramp_button = self.make_ramp_button()
        self.ramp_button.setShowRandomColorRamp(True)
        # Aleatorio de tonos claros, como el que pone ArcGIS Pro al elegir Valores únicos (saturación 15–30 %, valor 99–100 %).
        self.ramp_button.setColorRamp(QgsLimitedRandomColorRamp(12, 359, 0, 77, 38, 255, 252))
        self.ramp_button.colorRampChanged.connect(self._recolor)

        self.color_target = QComboBox(self)  # se maneja con el botón de opciones
        self.color_target.hide()
        for key, name in class_table.COLOR_TARGETS.items():
            self.color_target.addItem(name, key)
        self.color_target.setToolTip(tr("Parte del polígono que recibe el esquema de color"))
        self.color_target.currentIndexChanged.connect(self._on_target_changed)
        self.target_button = color_options_button(self.color_target)
        self._target = class_table.FILL
        scheme = QHBoxLayout()
        scheme.addWidget(self.ramp_button, 1)
        scheme.addWidget(self.target_button)
        form.addRow(tr("Esquema de color"), scheme)

        # ArcGIS Pro no la muestra: se llega a ella con Más → Dar formato a todos los símbolos.
        self.template_button = self.make_symbol_button(tr("Formato de símbolo de todas las clases"))
        self.template_button.setParent(self)
        self.template_button.hide()
        if canvas is not None:
            self.template_button.setMapCanvas(canvas)
        self.template_button.changed.connect(self._apply_template)

        # Barra de acciones sobre las clases
        tools = QHBoxLayout()
        self.add_all_button = self._tool("/symbologyAdd.svg", tr("Agregar todos los valores"), self._add_all_values)
        self.remove_button = self._tool("/symbologyRemove.svg", tr("Quitar valores seleccionados"), self._remove_selected)
        self.group_button = self._tool("/mActionMergeFeatures.svg", tr("Agrupar valores seleccionados"), self._group_selected)
        self.ungroup_button = self._tool("/mActionSplitFeatures.svg", tr("Desagrupar"), self._ungroup_selected)
        self.up_button = self._tool("/mActionArrowUp.svg", tr("Subir"), lambda: self._move_selected(-1))
        self.down_button = self._tool("/mActionArrowDown.svg", tr("Bajar"), lambda: self._move_selected(1))
        tools.setSpacing(2)
        tools.addStretch(1)
        for button in (self.add_all_button, self.remove_button, self.group_button, self.ungroup_button, self.up_button, self.down_button):
            tools.addWidget(button)
        self.more_button = QToolButton()
        flat_more_button(self.more_button)
        self.more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more_menu = QMenu(self.more_button)
        self.more_menu.aboutToShow.connect(lambda: self._fill_menu(self.more_menu))
        self.more_button.setMenu(self.more_menu)
        tools.addWidget(self.more_button)
        classes_page = QWidget()
        classes_layout = QVBoxLayout(classes_page)
        classes_layout.setContentsMargins(0, 4, 0, 0)
        classes_layout.addLayout(tools)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Símbolo"), tr("Valor"), tr("Etiqueta"), tr("Recuento"), tr("Descripción")])
        self.tree.setRootIsDecorated(False)
        style_class_table(self.tree, COL_SYMBOL)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(COL_SYMBOL, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_VALUE, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(COL_LABEL, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_COUNT, QHeaderView.ResizeMode.ResizeToContents)
        self.header_check = add_header_check(self.tree, self._show_all)
        self.tree.setColumnHidden(COL_COUNT, True)  # Más → Mostrar recuento, como en ArcGIS Pro
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        open_symbol_on_click(self.tree, COL_SYMBOL, self._on_double_click)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._show_context_menu)
        self.tabs = QTabWidget()
        style_tabs(self.tabs, INNER_TABS)
        self.heading_label = QLabel()  # como el encabezado del grupo en ArcGIS Pro: campo y número de clases
        self.heading_label.setContentsMargins(4, 2, 4, 2)
        classes_layout.addWidget(self.heading_label)
        classes_layout.addWidget(self.tree, 1)
        self.tabs.addTab(classes_page, tr("Clases"))
        self.tabs.addTab(self.make_scales_page(), tr("Escalas"))
        self.add_split(form, self.tabs)

        self.other_check = QCheckBox(tr("Incluir todos los demás valores"))
        self.other_check.toggled.connect(self._on_other_toggled)
        self.other_check.setParent(self)  # se enciende en el menú Más, como en ArcGIS Pro
        self.other_check.hide()
        other_row = QHBoxLayout()
        self.other_symbol = self.make_symbol_button(tr("Símbolo para todos los demás valores"))
        self.other_symbol.setMaximumWidth(90)
        self.other_symbol.changed.connect(self.emit_changed)
        self.other_label = QLineEdit(renderers.OTHER_VALUES_LABEL)
        self.other_label.editingFinished.connect(self.emit_changed)
        other_row.addWidget(self.other_symbol)
        other_row.addWidget(self.other_label, 1)
        self.other_widget = QWidget()
        self.other_widget.setLayout(other_row)
        other_row.setContentsMargins(0, 0, 0, 0)
        self.other_widget.hide()
        self.other_check.toggled.connect(self.other_widget.setVisible)
        classes_layout.addWidget(self.other_widget)

        self.summary = self.hint("")
        self.main_layout.addWidget(self.summary)
        self._update_buttons()

    def _tool(self, icon, tooltip, slot, text=False):
        button = QToolButton()
        button.setAutoRaise(True)
        button.setIcon(theme.tool_icon(icon))
        button.setToolTip(tooltip)
        if text:
            button.setText(tooltip)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.clicked.connect(slot)
        return button

    # -- selección de campos ---------------------------------------------------------
    def _primary(self):
        field, is_expression, is_valid = self.field_widget.currentField()
        if not field or not is_valid:
            return None, False
        return field, is_expression

    def _fields_and_expression(self):
        primary, is_expression = self._primary()
        if primary is None:
            return [], None
        if is_expression:
            return [], primary
        fields = [primary] + [combo.currentField() for combo in self.extra_fields[: self.extra_count] if combo.currentField()]
        unique = []
        for name in fields:
            if name not in unique:
                unique.append(name)
        return unique, None

    def _show_next_field(self):
        if self.extra_count < len(self.extra_fields):
            self.extra_fields[self.extra_count].setVisible(True)
            self.extra_labels[self.extra_count].setVisible(True)
            self.extra_count += 1
        self._update_buttons()

    def _on_fields_changed(self, *_):
        if self._loading:
            return
        self._reset_classes()
        self.emit_changed()

    # -- construcción de clases ----------------------------------------------------------
    def _template(self):
        return self.template_button.symbol()

    def _value_counts(self):
        fields, expression = self._fields_and_expression()
        if not fields and not expression:
            return [], False
        return data.unique_value_counts(self.layer, fields, expression)

    def _reset_classes(self):
        items, self.has_nulls = self._value_counts()
        self.omitted_values = max(0, len(items) - MAX_AUTO_CLASSES)
        if self.omitted_values:
            items = items[:MAX_AUTO_CLASSES]
            # Sin esta clase, las entidades de los valores omitidos no se dibujarían.
            self.other_check.setChecked(True)
            self.other_symbol.setEnabled(True)
            self.other_label.setEnabled(True)
        colors = renderers.ramp_colors(self.ramp_button.colorRamp(), len(items))
        self.entries = [self._new_entry(key, count, color) for (key, count), color in zip(items, colors)]
        self._refresh_tree()

    def _new_entry(self, value, count, color):
        return {
            "values": [value],
            "symbol": class_table.paint(self._template(), color, self._target),
            "label": value_text(value),
            "count": count,
            "visible": True,
            "custom_label": False,
            "heading": "",
            **class_details.new_details(),
        }

    def _unlisted(self):
        """Valores de la capa que no están en ninguna clase; de paso actualiza los recuentos."""
        items, has_nulls = self._value_counts()
        self.has_nulls = self.has_nulls or has_nulls
        counts = {_hashable(key): count for key, count in items}
        known = {_hashable(v) for entry in self.entries for v in entry["values"]}
        for entry in self.entries:
            entry["count"] = sum(counts.get(_hashable(v), 0) for v in entry["values"])
        return [(key, count) for key, count in items if _hashable(key) not in known]

    def _append_values(self, items):
        total = len(self.entries) + len(items)
        colors = renderers.ramp_colors(self.ramp_button.colorRamp(), total)[len(self.entries):]
        new = [self._new_entry(key, count, color) for (key, count), color in zip(items, colors)]
        self.entries = class_table.arrange(self.entries + new)
        self.omitted_values = max(0, self.omitted_values - len(items))

    def _add_all_values(self):
        self._append_values(self._unlisted())
        self.omitted_values = 0
        self._refresh_tree()
        self.emit_changed()

    def _recolor(self):
        """Aplica el esquema a las clases seleccionadas (si hay varias) o a todas, como ArcGIS Pro."""
        if self._loading:
            return
        selected = self._selected_indexes()
        entries = [self.entries[i] for i in selected] if len(selected) > 1 else self.entries
        colors = renderers.ramp_colors(self.ramp_button.colorRamp(), len(entries))
        for entry, color in zip(entries, colors):
            entry["symbol"] = class_table.paint(entry["symbol"], color, self._target)
        self._refresh_tree(select=selected)
        self.emit_changed()

    def _apply_template(self):
        if self._loading:
            return
        self._restyle(self.entries, self._template())

    def _restyle(self, entries, symbol, read_target=None):
        """Pone ``symbol`` en las clases y conserva el color de cada una."""
        for entry in entries:
            color = class_table.target_color(entry["symbol"], read_target or self._target)
            entry["symbol"] = class_table.paint(symbol, color, self._target)
        self._refresh_tree(select=self._selected_indexes())
        self.emit_changed()

    def _on_target_changed(self, *_):
        if self._loading:
            return
        previous, self._target = self._target, self.color_target.currentData()
        self._restyle(self.entries, self._template(), previous)

    def _set_target(self, target):
        index = max(0, self.color_target.findData(target))
        self.color_target.setCurrentIndex(index)
        self._target = self.color_target.itemData(index)
        for widget in (self.target_button,):
            widget.setVisible(self.kind == "polygon")

    # -- menú "Más" y menú contextual ------------------------------------------------
    def _fill_menu(self, menu, context=False):
        menu.clear()
        selected = self._selected_indexes()

        def add(target, text, slot, enabled=True):
            action = target.addAction(text)
            action.triggered.connect(lambda *_: slot())
            action.setEnabled(bool(enabled))

        add(menu, tr("Formatear símbolo"), lambda: self._format(selected), selected)
        self.fill_details_menu(menu)
        headings = menu.addMenu(tr("Mover al encabezado"))
        headings.setEnabled(bool(selected))
        add(headings, tr("Nuevo encabezado"), self._ask_heading)
        for name in class_table.headings_of(self.entries):
            add(headings, name.replace("&", "&&"), lambda name=name: self._set_heading(name))
        add(headings, tr("Sin encabezado"), lambda: self._set_heading(""))
        if context:
            add(menu, tr("Agrupar valores"), self._group_selected, self.group_button.isEnabled())
            add(menu, tr("Desagrupar valores"), self._ungroup_selected, self.ungroup_button.isEnabled())
            add(menu, tr("Quitar"), self._remove_selected, selected)
        add(menu, tr("Borrar selección"), self.tree.clearSelection, self.tree.selectedItems())
        menu.addSeparator()
        sort = menu.addMenu(tr("Ordenar por"))
        for key, name in (("value", tr("Valor")), ("label", tr("Etiqueta")), ("count", tr("Recuento"))):
            add(sort, f"{name}, ascendente", lambda key=key: self._sort(key))
            add(sort, f"{name}, descendente", lambda key=key: self._sort(key, True))
        add(menu, tr("Invertir orden de símbolos"), self._reverse_symbols, len(self.entries) > 1)
        if context:
            return
        menu.addSeparator()
        others = menu.addAction(tr("Incluir todos los demás valores"))
        others.setCheckable(True)
        others.setChecked(self.other_check.isChecked())
        others.toggled.connect(self.other_check.setChecked)
        add(menu, tr("Agregar valores no registrados"), lambda: self._run(self._add_unlisted))
        count = menu.addAction(tr("Mostrar recuento"))
        count.setCheckable(True)
        count.setChecked(not self.tree.isColumnHidden(COL_COUNT))
        count.toggled.connect(lambda shown: self.tree.setColumnHidden(COL_COUNT, not shown))
        add(menu, tr("Actualizar recuento"), lambda: self._run(self._refresh_counts))
        add(menu, tr("Dar formato a todos los símbolos"), lambda: self._format(range(len(self.entries))), self.entries)
        add(menu, tr("Regenerar todos los símbolos"), self._regenerate, self.entries)
        add(menu, tr("Hacer coincidir la simbología con un estilo…"), self._ask_match_style, self.entries)

    def _show_context_menu(self, position):
        menu = QMenu(self.tree)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._fill_menu(menu, context=True)
        menu.popup(self.tree.viewport().mapToGlobal(position))

    def _run(self, action):
        """Ejecuta una acción que lee la capa y muestra el error en el resumen del panel."""
        try:
            action()
        except ValueError as error:
            self.summary.setText(str(error))

    def _format(self, indexes):
        entries = [self.entries[i] for i in indexes]
        self._edit(entries)

    def _edit(self, entries):
        """Abre el editor dentro del panel; cada cambio se ve en el mapa."""

        def update(symbol):
            if len(entries) == 1:
                entries[0]["symbol"] = symbol
                self._refresh_tree(select=self._selected_indexes())
                self.emit_changed()
            else:
                self._restyle(entries, symbol)

        edit_symbol_inline(entries[0]["symbol"], self.layer, self, update, label=entries[0]["label"] if len(entries) == 1 else tr("varios símbolos"))

    def _regenerate(self):
        template = self._template()
        colors = renderers.ramp_colors(self.ramp_button.colorRamp(), len(self.entries))
        for entry, color in zip(self.entries, colors):
            entry["symbol"] = class_table.paint(template, color, self._target)
        self._refresh_tree(select=self._selected_indexes())
        self.emit_changed()

    def _ask_match_style(self):
        tags = sorted(QgsStyle.defaultStyle().tags(), key=lambda tag: (not tag.startswith("ArcGIS: "), tag.casefold()))
        ask(self, tr("Hacer coincidir con un estilo"),
            tr("Cada clase toma el símbolo que se llama como su valor. Buscar en (los .stylx se importan en la Galería):"),
            lambda tag: self.match_to_style("" if tag == ALL_SYMBOLS else tag),
            tags[0] if tags and tags[0].startswith("ArcGIS: ") else ALL_SYMBOLS, choices=[ALL_SYMBOLS] + tags)

    def match_to_style(self, tag="", style=None):
        """Pone a cada clase el símbolo del estilo con el nombre de su valor. Devuelve las clases sin símbolo."""
        symbols = style_match.StyleSymbols(style or QgsStyle.defaultStyle(), symbol_type(self.kind), tag)
        fields, _ = self._fields_and_expression()
        missing = style_match.match_entries(self.entries, symbols, self.layer, fields[0] if len(fields) == 1 else "")
        matched = len(self.entries) - len(missing)
        if matched:
            self._refresh_tree(select=self._selected_indexes())
            self.emit_changed()
        text = tr("{matched} de {entries} clases tomaron su símbolo del estilo").format(matched=matched, entries=len(self.entries))
        if missing:
            names = ", ".join(entry["label"] for entry in missing[:5]) + ("…" if len(missing) > 5 else "")
            text += tr(". Sin símbolo con su nombre (quedaron como estaban): {names}").format(names=names)
        self.summary.setText(text + ".")
        return missing

    def _sort(self, key, descending=False):
        self.entries = class_table.sort_entries(self.entries, key, descending)
        self._refresh_tree()
        self.emit_changed()

    def _reverse_symbols(self):
        class_table.reverse_symbols(self.entries)
        self._refresh_tree(select=self._selected_indexes())
        self.emit_changed()

    def _refresh_counts(self):
        self._unlisted()
        self._refresh_tree(select=self._selected_indexes())

    def _add_unlisted(self):
        missing = self._unlisted()
        self._ask_values(missing, self._add_chosen)

    def _add_chosen(self, chosen):
        if chosen:
            self._append_values(chosen)
            self._refresh_tree()
            self.emit_changed()

    def _ask_values(self, missing, on_accept):
        """Página "Agregar valores no registrados"; ``on_accept`` recibe ``[(valor, recuento)]``."""
        dialog = QDialog()
        dialog.setWindowTitle(tr("Agregar valores no registrados"))
        layout = QVBoxLayout(dialog)
        listing = QListWidget()
        for key, count in missing:
            item = QListWidgetItem(f"{value_text(key)} ({count})")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            listing.addItem(item)
        layout.addWidget(QLabel(tr("Valores de la capa sin clase:") if missing else tr("Todos los valores de la capa ya tienen clase.")))
        layout.addWidget(listing)
        layout.addWidget(QLabel(tr("Agregar un valor que aún no está en los datos:")))
        typed = QLineEdit()
        layout.addWidget(typed)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        def accept():
            chosen = [pair for i, pair in enumerate(missing) if listing.item(i).checkState() == Qt.CheckState.Checked]
            if typed.text().strip():
                chosen += self._typed_value(typed.text().strip(), missing, chosen)
            on_accept(chosen)

        open_dialog(self, dialog, lambda: self._run(accept))

    def _typed_value(self, text, missing, chosen):
        """Convierte el texto al tipo del campo. Si el valor ya tiene clase, avisa con ``ValueError``."""
        fields, _ = self._fields_and_expression()
        value = text
        if len(fields) == 1:
            field = self.layer.fields().field(fields[0])
            value = cast_value(text, field)
            if field.isNumeric() and not isinstance(value, (int, float)):
                raise ValueError(tr("«{text}» no es un número y el campo {v} es numérico.").format(text=text, v=fields[0]))
        if any(_hashable(value) == _hashable(v) for entry in self.entries for v in entry["values"]):
            raise ValueError(tr("El valor «{text}» ya tiene clase.").format(text=text))
        if any(_hashable(value) == _hashable(key) for key, _ in chosen):
            return []
        return [(value, next((count for key, count in missing if _hashable(key) == _hashable(value)), 0))]

    # -- encabezados -------------------------------------------------------------------
    def _ask_heading(self):
        """Como en ArcGIS Pro: se crea «Encabezado» y su nombre se edita en la misma tabla."""
        taken, name, number = class_table.headings_of(self.entries), tr("Encabezado"), 2
        while name in taken:
            name, number = tr("Encabezado {number}").format(number=number), number + 1
        self._set_heading(name)
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            if item.data(COL_SYMBOL, INDEX_ROLE) == name:
                self.tree.editItem(item, COL_SYMBOL)

    def _set_heading(self, name):
        moved = [self.entries[i] for i in self._selected_indexes()]
        if not moved:
            return
        for entry in moved:
            entry["heading"] = name
        self._arrange_and_select(moved)

    def _arrange_and_select(self, moved, headings=None):
        self.entries = class_table.arrange(self.entries, headings)
        ids = {id(entry) for entry in moved}
        self._refresh_tree(select=[i for i, entry in enumerate(self.entries) if id(entry) in ids])
        self.emit_changed()

    def _rename_heading(self, old, new):
        for entry in self.entries:
            if entry["heading"] == old:
                entry["heading"] = new
        self.entries = class_table.arrange(self.entries)
        # La tabla se rehace al terminar la edición: borrar aquí el elemento editado cerraría QGIS.
        QTimer.singleShot(0, self._refresh_tree)
        self.emit_changed()

    def _move_headings(self, names, step):
        order = class_table.headings_of(self.entries)
        positions = [i for i, name in enumerate(order) if name in names]
        if not positions or step < 0 and positions[0] == 0 or step > 0 and positions[-1] == len(order) - 1:
            return
        for i in positions if step < 0 else reversed(positions):
            order[i], order[i + step] = order[i + step], order[i]
        self.entries = class_table.arrange(self.entries, order)
        self._refresh_tree(select_headings=names)
        self.emit_changed()

    # -- acciones de la tabla ----------------------------------------------------
    def _selected_indexes(self):
        rows = (item.data(COL_SYMBOL, INDEX_ROLE) for item in self.tree.selectedItems())
        return sorted(row for row in rows if isinstance(row, int))

    def _selected_headings(self):
        rows = (item.data(COL_SYMBOL, INDEX_ROLE) for item in self.tree.selectedItems())
        return [row for row in rows if isinstance(row, str)]

    def _remove_selected(self):
        for index in reversed(self._selected_indexes()):
            del self.entries[index]
        self._refresh_tree()
        self.emit_changed()

    def _group_selected(self):
        indexes = self._selected_indexes()
        if len(indexes) < 2:
            return
        first = self.entries[indexes[0]]
        group = {
            **first,
            "values": [v for i in indexes for v in self.entries[i]["values"]],
            "symbol": first["symbol"].clone(),
            "count": sum(self.entries[i]["count"] for i in indexes),
            "visible": True,
            "custom_label": False,
        }
        group["label"] = _group_label(group["values"])
        for index in reversed(indexes):
            del self.entries[index]
        self.entries.insert(indexes[0], group)
        self._refresh_tree(select=[indexes[0]])
        self.emit_changed()

    def _ungroup_selected(self):
        counts = None
        new_entries = []
        selected = set(self._selected_indexes())
        for index, entry in enumerate(self.entries):
            if index in selected and len(entry["values"]) > 1:
                if counts is None:
                    items, _ = self._value_counts()
                    counts = {_hashable(k): c for k, c in items}
                for value in entry["values"]:
                    new_entries.append(
                        {
                            **class_details.copy_details(entry),
                            "values": [value],
                            "symbol": entry["symbol"].clone(),
                            "label": value_text(value),
                            "count": counts.get(_hashable(value), 0),
                            "custom_label": False,
                        }
                    )
            else:
                new_entries.append(entry)
        self.entries = new_entries
        self._refresh_tree()
        self.emit_changed()

    def _move_selected(self, step):
        indexes = self._selected_indexes()
        if not indexes:
            self._move_headings(self._selected_headings(), step)
            return
        if step < 0 and indexes[0] == 0 or step > 0 and indexes[-1] == len(self.entries) - 1:
            return
        if any(self.entries[i]["heading"] != self.entries[i + step]["heading"] for i in indexes):
            return  # para cambiar de encabezado está "Mover al encabezado"
        order = indexes if step < 0 else list(reversed(indexes))
        for index in order:
            self.entries[index + step], self.entries[index] = self.entries[index], self.entries[index + step]
        self._refresh_tree(select=[i + step for i in indexes])
        self.emit_changed()

    def _on_double_click(self, item, column):
        if column != COL_SYMBOL:
            return
        index = item.data(COL_SYMBOL, INDEX_ROLE)
        if not isinstance(index, int):
            return
        self._edit([self.entries[index]])

    def _on_item_changed(self, item, column):
        if self._loading:
            return
        index = item.data(COL_SYMBOL, INDEX_ROLE)
        if not isinstance(index, int):
            if item.text(COL_SYMBOL) != index:
                self._rename_heading(index, item.text(COL_SYMBOL).strip())
            return
        entry = self.entries[index]
        if column == COL_LABEL:
            entry["label"] = item.text(COL_LABEL)
            entry["custom_label"] = True
            self.emit_changed()
        elif column == COL_DESCRIPTION:
            entry["description"] = item.text(COL_DESCRIPTION).strip()
            self.emit_changed()
        elif column == COL_SYMBOL:
            entry["visible"] = item.checkState(COL_SYMBOL) == Qt.CheckState.Checked
            self.emit_changed()

    def _on_other_toggled(self, checked):
        self.other_symbol.setEnabled(checked)
        self.other_label.setEnabled(checked)
        self.emit_changed()

    def _update_buttons(self):
        selected = self._selected_indexes() if hasattr(self, "tree") else []
        self.remove_button.setEnabled(bool(selected))
        self.group_button.setEnabled(len(selected) >= 2)
        self.ungroup_button.setEnabled(any(len(self.entries[i]["values"]) > 1 for i in selected))
        movable = bool(selected or (hasattr(self, "tree") and self._selected_headings()))
        self.up_button.setEnabled(movable)
        self.down_button.setEnabled(movable)
        _, is_expression = self._primary()
        self.add_field_button.setEnabled(not is_expression and self.extra_count < MAX_FIELDS - 1)
        for combo in self.extra_fields:
            combo.setEnabled(not is_expression)

    def _show_all(self, visible):
        """Casilla del encabezado: enciende o apaga todas las clases."""
        for entry in self.entries:
            entry["visible"] = visible
        self._refresh_tree()
        self.emit_changed()

    def _refresh_tree(self, select=None, select_headings=()):
        with self.loading():
            self.tree.clear()
            editable = Qt.ItemFlag.ItemIsEditable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            rows = {}
            heading = ""
            for index, entry in enumerate(self.entries):
                if entry["heading"] and entry["heading"] != heading:
                    title = QTreeWidgetItem([entry["heading"]])
                    title.setFlags(editable)
                    title.setData(COL_SYMBOL, INDEX_ROLE, entry["heading"])
                    title.setToolTip(COL_SYMBOL, tr("Encabezado: doble clic para cambiarle el nombre (vacío = quitarlo)"))
                    font = QFont(title.font(COL_SYMBOL))
                    font.setBold(True)
                    title.setFont(COL_SYMBOL, font)
                    self.tree.addTopLevelItem(title)
                    title.setFirstColumnSpanned(True)
                    title.setSelected(entry["heading"] in select_headings)
                heading = entry["heading"]
                item = rows[index] = QTreeWidgetItem()
                item.setData(COL_SYMBOL, INDEX_ROLE, index)
                item.setFlags(editable | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(COL_SYMBOL, Qt.CheckState.Checked if entry["visible"] else Qt.CheckState.Unchecked)
                item.setIcon(COL_SYMBOL, class_icon(entry["symbol"]))
                item.setText(COL_VALUE, "; ".join(value_text(v) for v in entry["values"]))
                item.setText(COL_LABEL, entry["label"])
                item.setText(COL_DESCRIPTION, entry["description"])
                item.setText(COL_COUNT, str(entry["count"]))
                item.setTextAlignment(COL_COUNT, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if len(entry["values"]) > 1:
                    font = QFont(item.font(COL_VALUE))
                    font.setItalic(True)
                    item.setFont(COL_VALUE, font)
                self.tree.addTopLevelItem(item)
            for index in select or []:
                if index in rows:
                    rows[index].setSelected(True)
        set_header_check(self.header_check, [entry["visible"] for entry in self.entries])
        fields, expression = self._fields_and_expression()
        name = html.escape(" + ".join(fields) if fields else str(expression or ""))
        count = len(self.entries)
        self.heading_label.setText(tr("<b>{name}</b>   {count} {v} de símbolos").format(name=name, count=count, v=tr('clase') if count == 1 else tr('clases')))
        total = sum(entry["count"] for entry in self.entries)
        text = tr("{entries} clases · {total} entidades").format(entries=len(self.entries), total=total)
        if self.omitted_values:
            text += (
                tr(". Hay {omitted_values} valores más: se agrupan en «todos los demás valores» (usa «Agregar todos los "
                   "valores» para verlos uno por uno).").format(omitted_values=self.omitted_values)
            )
        self.summary.setText(text)
        self.tree.setColumnHidden(COL_DESCRIPTION, not any(entry["description"] for entry in self.entries))
        self.update_scales()
        self._update_buttons()

    # -- escalas, descripción y parche de leyenda ------------------------------------
    def detail_rows(self):
        return [(entry["symbol"], entry["label"], entry) for entry in self.entries]

    def refresh_details(self):
        self._refresh_tree(select=self._selected_indexes())

    def legend_patches(self):
        return [entry.get("patch", "") for entry in class_table.with_headings(self.entries)]

    # -- ciclo de vida -------------------------------------------------------------
    def _prepare(self, layer, template):
        self._set_layer(layer)
        self.field_widget.setLayer(layer)
        for combo in self.extra_fields:
            combo.setLayer(layer)
            combo.setField("")
        self.set_symbol_type(self.template_button, self.kind)
        self.template_button.setLayer(layer)
        self.template_button.setSymbol(template.clone())
        self.set_symbol_type(self.other_symbol, self.kind)
        self.other_symbol.setLayer(layer)

    def _set_extra_fields(self, names):
        self.extra_count = len([n for n in names if n])
        for index, (combo, label) in enumerate(zip(self.extra_fields, self.extra_labels)):
            name = names[index] if index < len(names) else ""
            combo.setField(name)
            combo.setVisible(bool(name))
            label.setVisible(bool(name))

    def initialize(self, layer, template_symbol):
        with self.loading():
            template = template_symbol if renderers.is_compatible(template_symbol, layer) else renderers.default_symbol(layer)
            self._prepare(layer, template)
            self._set_extra_fields([])
            self._set_target(class_table.FILL)
            self.field_widget.setField(_default_field(layer) or "")
            other = renderers.colored(template, renderers.random_colors(1, seed=99)[0])
            other.setColor(other.color().lighter(140))
            self.other_symbol.setSymbol(other)
            self.other_label.setText(renderers.OTHER_VALUES_LABEL)
            self.other_check.setChecked(False)
            self._on_other_toggled(False)
            self._reset_classes()

    def load(self, layer, renderer, config):
        if not isinstance(renderer, QgsCategorizedSymbolRenderer):
            return False
        categories = renderer.categories()
        regular = [c for c in categories if not _is_other(c) and not class_table.is_heading(c.value())]
        others = [c for c in categories if _is_other(c)]
        template = class_details.without_scales(regular[0].symbol()) if regular else renderers.default_symbol(layer)
        with self.loading():
            self.omitted_values = 0
            self._prepare(layer, template)
            self._set_target(config.get("color_target") if config.get("renderer") == self.renderer_id else None)
            fields = config.get("fields") if config.get("renderer") == self.renderer_id else None
            expression = config.get("expression") if config.get("renderer") == self.renderer_id else None
            if expression:
                self.field_widget.setExpression(expression)
                self._set_extra_fields([])
            elif fields:
                self.field_widget.setField(fields[0])
                self._set_extra_fields(fields[1:])
            else:
                self.field_widget.setField(renderer.classAttribute())
                self._set_extra_fields([])
            if renderer.sourceColorRamp() is not None:
                self.ramp_button.setColorRamp(renderer.sourceColorRamp())

            try:
                items, self.has_nulls = self._value_counts()
                counts = {_hashable(k): c for k, c in items}
            except ValueError:
                counts, self.has_nulls = {}, False
            self.entries = []
            heading = ""
            patches = iter(self.saved_patches(config, len(regular)))
            for category in categories:
                if class_table.is_heading(category.value()):
                    heading = category.label()
                    continue
                if _is_other(category):
                    continue
                values = _category_values(category)
                symbol, label, details = class_details.read(category.symbol(), category.label(), next(patches))
                self.entries.append(
                    {
                        "values": values,
                        "symbol": symbol,
                        "label": label,
                        "count": sum(counts.get(_hashable(v), 0) for v in values),
                        "visible": category.renderState(),
                        "custom_label": label != _group_label(values),
                        "heading": heading,
                        **details,
                    }
                )
            if others:
                self.other_symbol.setSymbol(others[0].symbol().clone())
                self.other_label.setText(others[0].label() or renderers.OTHER_VALUES_LABEL)
            else:
                fallback = renderers.colored(template, renderers.random_colors(1, seed=99)[0])
                self.other_symbol.setSymbol(fallback)
            self.other_check.setChecked(bool(others))
            self._on_other_toggled(bool(others))
            self._refresh_tree()
        class_details.apply_legend(layer, self.legend_patches())
        return True

    def build(self):
        fields, expression = self._fields_and_expression()
        if not fields and not expression:
            raise ValueError(tr("Elige un campo para los valores únicos."))
        uses_nulls = self.has_nulls or any(v is None for e in self.entries for v in e["values"])
        class_expression = unique_values_expression(fields, uses_nulls, expression)
        classes = []
        for entry in self.entries:
            class_details.validate(entry)
        for entry in class_table.with_headings(self.entries):
            values = [NULL_LABEL if v is None else v for v in entry["values"]]
            classes.append(class_details.native({**entry, "values": values}))
        other = None
        if self.other_check.isChecked():
            other = (self.other_symbol.symbol(), self.other_label.text())
        renderer = renderers.build_unique_values(class_expression, classes, other, self.ramp_button.colorRamp())
        config = {"renderer": self.renderer_id, "fields": fields, "expression": expression}
        if self.kind == "polygon":
            config["color_target"] = self._target
        if any(entry["patch"] for entry in self.entries):
            config["patches"] = [entry["patch"] for entry in self.entries]
        return renderer, config


def _hashable(value):
    return tuple(value) if isinstance(value, list) else value


def _group_label(values):
    return "; ".join(value_text(v) for v in values)


def _is_other(category):
    value = python_value(category.value())
    return value is None or value == ""


def _category_values(category):
    value = category.value()
    raw = value if isinstance(value, list) else [value]
    result = []
    for item in raw:
        item = python_value(item)
        result.append(None if item == NULL_LABEL else item)
    return result


def _default_field(layer):
    """Como ArcGIS Pro: el primer campo de texto que no sea un identificador."""
    candidates = []
    for field in layer.fields():
        name = field.name()
        if name.lower() in ("fid", "objectid", "id", "ogc_fid", "gid", "shape_length", "shape_area"):
            continue
        candidates.append(field)
    for field in candidates:
        if field.type() == 10 or "string" in field.typeName().lower() or "char" in field.typeName().lower():
            return field.name()
    return candidates[0].name() if candidates else (layer.fields()[0].name() if layer.fields().count() else None)
