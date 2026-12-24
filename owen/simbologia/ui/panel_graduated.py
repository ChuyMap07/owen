"""Paneles "Colores graduados" y "Símbolos graduados" (equivalentes de ArcGIS Pro)."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QSpinBox,
    QTabWidget,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
    QVBoxLayout,
)
from qgis.core import QgsExpression, QgsFeatureRequest, QgsGradientColorRamp, QgsGraduatedSymbolRenderer, QgsUnitTypes
from qgis.gui import QgsDoubleSpinBox, QgsExpressionBuilderDialog, QgsFieldExpressionWidget

from ..compat import dialog_accepted, exec_dialog
from ..core import classification as cls
from ..core import class_details, class_table, data, expressions, renderers
from .class_details import ClassDetailsMixin
from .class_view import INNER_TABS, ClassHistogram, class_icon, flat_more_button, style_class_table, style_tabs
from .panel_base import RendererPanel
from .sources import normalization_key
from .inline import ask
from .widgets import color_options_button, edit_symbol_inline, open_symbol_on_click, numeric_field_filter
from ..i18n import tr

COL_SYMBOL, COL_UPPER, COL_LABEL, COL_COUNT, COL_DESCRIPTION = range(5)

MANY_VALUES = 2_000_000_000

DEFAULT_RAMP = ("#fff5d6", "#9e2a2b")


class GraduatedPanel(ClassDetailsMixin, RendererPanel):
    """Base común: elegir campo, normalizar, clasificar, ver histograma y editar clases."""

    size_mode = False

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        self.all_values = []  # todos los valores no nulos ni excluidos (para los recuentos)
        self.values = []  # la muestra con la que se calculan cortes y estadísticas
        self.null_count = self.excluded_count = 0
        self.classification = cls.Classification(0.0, [])
        self.critical = None  # índice de la clase cuyo límite superior es el corte crítico
        self.symbols = []  # símbolos por clase (pueden editarse a mano)
        self.labels = []  # etiquetas por clase
        self.details = []  # escala, descripción y parche por clase (ver core/class_details.py)
        self.custom_labels = set()  # índices de clase con etiqueta escrita por el usuario
        self.custom_symbols = set()

        form = self.form()
        self.field_widget = QgsFieldExpressionWidget()
        self.field_widget.setFilters(numeric_field_filter())
        self.field_widget.fieldChanged.connect(self._on_source_changed)
        form.addRow(tr("Campo"), self.field_widget)

        self.normalization = self.compact(QComboBox())
        self.normalization.currentIndexChanged.connect(self._on_source_changed)
        form.addRow(tr("Normalización"), self.normalization)

        self.method = self.compact(QComboBox())
        for key, name in cls.METHODS.items():
            self.method.addItem(name, key)
        self.method.setCurrentIndex(self.method.findData(cls.NATURAL_BREAKS))
        self.method.currentIndexChanged.connect(self._on_method_changed)
        form.addRow(tr("Método"), self.method)

        self.classes = QSpinBox()
        self.classes.setRange(1, cls.MAX_CLASSES)
        self.classes.setValue(5)
        self.classes.valueChanged.connect(self._reclassify_and_apply)
        self.classes_label = QLabel(tr("Clases"))
        form.addRow(self.classes_label, self.classes)

        self.interval = QgsDoubleSpinBox()
        self.interval.setDecimals(6)
        self.interval.setRange(1e-9, 1e15)
        self.interval.setShowClearButton(False)
        self.interval.editingFinished.connect(self._reclassify_and_apply)
        self.interval_label = QLabel(tr("Tamaño del intervalo"))
        form.addRow(self.interval_label, self.interval)

        self.std_fraction = self.compact(QComboBox())
        for value, name in cls.STD_DEV_FRACTIONS.items():
            self.std_fraction.addItem(name, value)
        self.std_fraction.currentIndexChanged.connect(self._reclassify_and_apply)
        self.std_label = QLabel(tr("Tamaño del intervalo"))
        form.addRow(self.std_label, self.std_fraction)

        self._build_appearance_rows(form)

        self.decimals = QSpinBox()
        self.decimals.setRange(0, 10)
        self.decimals.setValue(2)
        self.decimals.valueChanged.connect(self._on_decimals_changed)

        self.tabs = QTabWidget()
        style_tabs(self.tabs, INNER_TABS)
        classes_page = QWidget()
        classes_layout = QVBoxLayout(classes_page)
        classes_layout.setContentsMargins(0, 4, 0, 0)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Símbolo"), tr("Valor superior"), tr("Etiqueta"), tr("Recuento"), tr("Descripción")])
        self.tree.setRootIsDecorated(False)
        style_class_table(self.tree, COL_SYMBOL, COL_UPPER)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(COL_SYMBOL, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_UPPER, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(COL_LABEL, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_COUNT, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setColumnWidth(COL_UPPER, 118)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        open_symbol_on_click(self.tree, COL_SYMBOL, self._on_double_click)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._show_context_menu)
        self.class_menu = QMenu(self)
        self._build_class_menu()
        self.more_button = QToolButton()
        self.more_button.setToolTip(tr("Cortes, símbolos y columnas de la tabla (los cortes, también con clic derecho)"))
        self.more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        flat_more_button(self.more_button)
        classes_layout.addWidget(self.more_button, 0, Qt.AlignmentFlag.AlignRight)
        classes_layout.addWidget(self.tree, 1)
        self.more_menu = QMenu(self.more_button)
        self.more_button.setMenu(self.more_menu)
        self.tabs.addTab(classes_page, tr("Clases"))

        self.histogram = ClassHistogram()
        self.histogram.breaksEdited.connect(self._on_histogram_edited)
        histogram_page = QWidget()
        histogram_layout = QVBoxLayout(histogram_page)
        histogram_layout.setContentsMargins(0, 4, 0, 0)
        histogram_more = flat_more_button(QToolButton())  # el mismo menú que en Clases
        histogram_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        histogram_more.setMenu(self.more_menu)
        histogram_layout.addWidget(histogram_more, 0, Qt.AlignmentFlag.AlignRight)
        histogram_layout.addWidget(self.histogram, 1)
        self.tabs.addTab(histogram_page, tr("Histograma"))
        self.tabs.addTab(self.make_scales_page(), tr("Escalas"))
        self.advanced_page = self._build_options_page()  # el panel principal la pone en «Opciones avanzadas de simbología»
        self.advanced_page.setParent(self)
        self.advanced_page.hide()
        self._build_more_menu()
        self.add_split(form, self.tabs)

        self.summary = self.hint("")
        self.main_layout.addWidget(self.summary)
        self._update_method_widgets()

    # -- opciones avanzadas (exclusión, fuera de rango y muestra) ------------------
    def _build_options_page(self):
        page = QWidget()
        sections = QVBoxLayout(page)
        sections.setContentsMargins(0, 0, 0, 0)
        labels, sample, form = (self.section(sections, title) for title in (tr("Formato de etiquetas"), tr("Tamaño de muestra"), tr("Exclusión de datos")))
        labels.addRow(tr("Decimales"), self.decimals)

        row = QHBoxLayout()
        self.exclusion = QLineEdit()
        self.exclusion.setPlaceholderText('p. ej. "pob" = 0')
        self.exclusion.setToolTip(tr("Las entidades que cumplen esta condición no se clasifican ni entran en las estadísticas"))
        self.exclusion.editingFinished.connect(self._on_exclusion_edited)
        builder = QToolButton()
        builder.setText("ε")
        builder.setToolTip(tr("Construir la condición"))
        builder.clicked.connect(self._open_exclusion_builder)
        row.addWidget(self.exclusion, 1)
        row.addWidget(builder)
        form.addRow(tr("Condición"), row)
        sections.addStretch(1)
        self._last_exclusion = ""

        self.show_excluded, self.excluded_symbol, self.excluded_label = self._special_row(form, tr("Mostrar valores excluidos"))
        self.show_outside, self.outside_symbol, self.outside_label = self._special_row(form, tr("Mostrar valores fuera de rango"))
        self.show_outside.setToolTip(tr("Dibuja los nulos y los valores que no caen en ninguna clase"))
        self._special_visible = {"excluded": True, "outside": True}

        self.sample_size = QSpinBox()
        self.sample_size.setRange(0, MANY_VALUES)
        self.sample_size.setSingleStep(1000)
        self.sample_size.setSpecialValueText(tr("Todos los valores"))
        self.sample_size.setValue(cls.DEFAULT_SAMPLE_SIZE)
        self.sample_size.setKeyboardTracking(False)
        self.sample_size.setToolTip(tr("Máximo de valores para calcular cortes y estadísticas (0 = todos)"))
        self.sample_size.valueChanged.connect(self._on_data_options_changed)
        sample.addRow(tr("Tamaño máximo"), self.sample_size)
        return page

    def _special_row(self, form, title):
        check = QCheckBox(title)
        button = self.make_symbol_button(title)
        label = QLineEdit()
        row = QHBoxLayout()
        row.addWidget(button)
        row.addWidget(label, 1)
        form.addRow(check)
        form.addRow(row)
        for widget in (button, label):
            widget.setEnabled(False)
            check.toggled.connect(widget.setEnabled)
        check.toggled.connect(lambda *_: self.emit_changed())
        button.changed.connect(self.emit_changed)
        label.editingFinished.connect(self.emit_changed)
        return check, button, label

    def _load_options(self, config, excluded=None, outside=None):
        """Restablece las opciones desde la configuración y las clases especiales del renderizador."""
        self.exclusion.setText(config.get("exclusion") or "")
        self._last_exclusion = self.exclusion.text()
        self.sample_size.setValue(int(config.get("sample_size", cls.DEFAULT_SAMPLE_SIZE)))
        for key, item, check, button, label, default, color in (
            ("excluded", excluded, self.show_excluded, self.excluded_symbol, self.excluded_label, renderers.EXCLUDED_LABEL, "#d9d9d9"),
            ("outside", outside, self.show_outside, self.outside_symbol, self.outside_label, renderers.OUT_OF_RANGE_LABEL, "#828282"),
        ):
            self.set_symbol_type(button, self.kind)
            button.setLayer(self.layer)
            button.setSymbol(
                item.symbol().clone() if item is not None
                else renderers.colored(renderers.default_symbol(self.layer), _qcolor(color))
            )
            label.setText(item.label() if item is not None else default)
            check.setChecked(item is not None)
            self._special_visible[key] = item.renderState() if item is not None else True

    def _exclusion_text(self):
        """Condición de exclusión validada (vacía si no hay)."""
        text = self.exclusion.text().strip()
        if not text:
            return ""
        expression = QgsExpression(text)
        if expression.hasParserError():
            raise ValueError(tr("Exclusión de datos no válida: {parserErrorString}").format(parserErrorString=expression.parserErrorString()))
        missing = [
            name for name in expression.referencedColumns()
            if name != getattr(QgsFeatureRequest, "ALL_ATTRIBUTES", "#!allattributes!#") and self.layer.fields().lookupField(name) < 0
        ]
        if missing:
            raise ValueError(tr("Exclusión de datos: la capa no tiene los campos ") + ", ".join(sorted(missing)))
        return text

    def _open_exclusion_builder(self):
        if self.layer is None:
            return
        dialog = QgsExpressionBuilderDialog(self.layer, self.exclusion.text(), self, "generic")
        dialog.setWindowTitle(tr("Excluir datos"))
        if dialog_accepted(exec_dialog(dialog)):
            self.exclusion.setText(dialog.expressionText())
            self._on_exclusion_edited()

    def _on_exclusion_edited(self):
        if self.exclusion.text() == self._last_exclusion:
            return  # solo perdió el foco
        self._last_exclusion = self.exclusion.text()
        self._on_data_options_changed()

    def _on_data_options_changed(self, *_):
        if self._loading or self.layer is None:
            return
        self._run(self._reload_data)

    def _reload_data(self):
        self._load_values()
        if self._method_key() != cls.MANUAL:  # los cortes manuales no dependen de los datos
            self._classify()
        self._regenerate()

    # -- edición de clases -----------------------------------------------------------
    def _build_class_menu(self):
        menu = self.class_menu
        self.insert_above_action = menu.addAction(tr("Insertar corte encima"), lambda: self._insert_beside(0))
        self.insert_below_action = menu.addAction(tr("Insertar corte debajo"), lambda: self._insert_beside(1))
        self.insert_action = menu.addAction(tr("Insertar corte en un valor…"), self._ask_insert)
        self.merge_action = menu.addAction(tr("Combinar cortes"), self._merge_selected)
        self.minimum_action = menu.addAction(tr("Cambiar valor mínimo…"), self._ask_minimum)
        menu.addSeparator()
        self.critical_action = menu.addAction(tr("Establecer como ruptura crítica"), self._toggle_critical)
        self.critical_action.setVisible(not self.size_mode)  # solo cambia el reparto de la rampa
        self.fixed_actions = menu.actions()
        menu.aboutToShow.connect(self._update_class_menu)

    def _build_more_menu(self):
        """Menú «Más», con los comandos y el orden de ArcGIS Pro."""
        menu = self.more_menu
        for text, check in ((tr("Mostrar valores fuera de rango"), self.show_outside), (tr("Mostrar valores excluidos"), self.show_excluded)):
            action = menu.addAction(text)
            action.setCheckable(True)
            action.toggled.connect(check.setChecked)
            check.toggled.connect(action.setChecked)
        menu.addSeparator()
        self._add_column_action(menu, tr("Mostrar recuento"), COL_COUNT)
        menu.addAction(tr("Refrescar recuento"), lambda: self._refresh_views())
        self.statistics_action = menu.addAction(tr("Mostrar estadísticas"))
        self.statistics_action.setCheckable(True)  # apagadas al abrir, como en ArcGIS Pro
        self.statistics_action.toggled.connect(lambda *_: self._refresh_views())
        menu.addAction(tr("Refrescar valores"), lambda: self._run(self._reload_data))
        menu.addSeparator()
        self.feature_labels = menu.addAction(tr("Utilizar valores de entidades en etiquetas"))
        self.feature_labels.setToolTip(tr("Las etiquetas muestran el menor y el mayor valor que hay en cada clase, no los cortes"))
        self.always_labels = menu.addAction(tr("Actualizar siempre las etiquetas de clase"))
        self.always_labels.setToolTip(tr("Al cambiar los cortes también se reescriben las etiquetas editadas a mano"))
        for action in (self.always_labels, self.feature_labels):
            action.setCheckable(True)
            action.toggled.connect(self._on_decimals_changed)
        menu.addSeparator()
        self._add_column_action(menu, tr("Mostrar descripción"), COL_DESCRIPTION)
        menu.addSeparator()
        menu.addAction(tr("Dar formato a todos los símbolos"), self.template_button.click)
        menu.addAction(tr("Regenerar todos los símbolos"), self._regenerate_and_apply)
        menu.addSeparator()
        menu.addAction(tr("Invertir orden de símbolos"), self.reverse_symbols)
        menu.addSeparator()
        cuts = menu.addMenu(tr("Clase seleccionada"))
        cuts.aboutToShow.connect(lambda: (self._update_class_menu(), cuts.clear(), cuts.addActions(self.class_menu.actions())))

    def _add_column_action(self, menu, text, column):
        action = menu.addAction(text)
        action.setCheckable(True)  # apagadas al abrir, como en ArcGIS Pro
        self.tree.setColumnHidden(column, True)
        action.toggled.connect(lambda shown: self.tree.setColumnHidden(column, not shown))

    def _selected_indexes(self):
        return sorted(self.tree.indexOfTopLevelItem(item) for item in self.tree.selectedItems())

    def _merge_span(self):
        """Clases a combinar: las seleccionadas o, con una sola, esa y la siguiente."""
        selected = self._selected_indexes()
        if len(selected) == 1:
            selected.append(selected[0] + 1)
        if len(selected) < 2 or selected[-1] >= self.classification.class_count:
            return None
        contiguous = selected[-1] - selected[0] == len(selected) - 1
        return (selected[0], selected[-1]) if contiguous else None

    def _update_class_menu(self):
        for action in self.class_menu.actions():
            if action not in self.fixed_actions:
                self.class_menu.removeAction(action)
        self.class_menu.addSeparator()
        self.fill_details_menu(self.class_menu)
        selected = self._selected_indexes()
        single = len(selected) == 1
        for action in (self.insert_action, self.insert_above_action, self.insert_below_action):
            action.setEnabled(single)
        self.merge_action.setText(tr("Combinar corte con el siguiente") if single else tr("Combinar cortes"))
        self.merge_action.setEnabled(self._merge_span() is not None)
        self.minimum_action.setEnabled(bool(self.classification.breaks))
        is_critical = single and selected[0] == self.critical
        self.critical_action.setText(tr("Quitar corte crítico") if is_critical else tr("Establecer como ruptura crítica"))
        self.critical_action.setEnabled(single and selected[0] < self.classification.class_count - 1)

    def _show_context_menu(self, position):
        self.class_menu.popup(self.tree.viewport().mapToGlobal(position))

    def _ask_number(self, title, value, on_accept):
        return ask(self, title, tr("Valor"), on_accept, value, decimals=max(6, self.decimals.value()))

    def _ask_insert(self):
        selected = self._selected_indexes()
        if len(selected) == 1:
            lower, upper = self.classification.ranges()[selected[0]]
            self._ask_number(tr("Insertar corte"), (lower + upper) / 2, self.insert_break)

    def _insert_beside(self, offset):
        """Parte a la mitad la clase seleccionada (0) o la siguiente (1); la última siempre se parte a sí misma."""
        selected = self._selected_indexes()
        if len(selected) == 1:
            lower, upper = self.classification.ranges()[min(selected[0] + offset, self.classification.class_count - 1)]
            self.insert_break((lower + upper) / 2)

    def _ask_minimum(self):
        self._ask_number(tr("Valor mínimo"), self.classification.minimum, self.set_minimum)

    def _merge_selected(self):
        span = self._merge_span()
        if span is not None:
            self.merge_classes(*span)

    def _toggle_critical(self):
        selected = self._selected_indexes()
        if len(selected) == 1:
            self.set_critical(None if selected[0] == self.critical else selected[0])

    def insert_break(self, value):
        """Divide la clase que contiene ``value``; las demás conservan etiqueta y símbolo editados."""
        def action():
            classification, index = cls.insert_break(self.classification, value)
            old = range(self.classification.class_count)
            critical = self.critical
            if critical is not None and critical >= index:
                critical += 1
            self._restructure(classification, [*old[: index + 1], *old[index:]], {index, index + 1}, critical)

        self._run(action)

    def merge_classes(self, first, last):
        """Combina las clases contiguas ``first``…``last`` (con el símbolo de la primera)."""
        def action():
            classification = cls.merge_classes(self.classification, first, last)
            old = range(self.classification.class_count)
            critical = self.critical
            if critical is not None and critical >= first:
                critical = None if critical < last else critical - (last - first)
            self._restructure(classification, [*old[: first + 1], *old[last + 1:]], {first}, critical)

        self._run(action)

    def _restructure(self, classification, origins, relabel, critical):
        """Cambia las clases; ``origins[i]`` es la clase anterior de la que sale la clase ``i``."""
        visible = self._visible_flags()
        self.symbols = [self.symbols[o] for o in origins]
        self.labels = [self.labels[o] for o in origins]
        self.details = [class_details.copy_details(self.details[o]) for o in origins]
        self.custom_symbols = {i for i, o in enumerate(origins) if o in self.custom_symbols}
        self.custom_labels = {i for i, o in enumerate(origins) if o in self.custom_labels and i not in relabel}
        self._set_manual(classification)
        self.critical = critical if critical is not None and critical < classification.class_count - 1 else None
        self._regenerate([visible[o] for o in origins])

    def reverse_symbols(self):
        """Invierte qué símbolo toca a cada clase, incluidos los editados a mano."""
        last = self.classification.class_count - 1
        with self.loading():
            self.reverse_appearance()
        self.symbols.reverse()
        self.custom_symbols = {last - i for i in self.custom_symbols}
        self._run(self._regenerate)

    def set_minimum(self, value):
        """Límite inferior de la primera clase; los valores menores quedan fuera de rango."""
        def action():
            self._set_manual(cls.custom_breaks(value, self.classification.breaks))
            self._regenerate()

        self._run(action)

    def set_critical(self, index):
        """Corte crítico: el límite superior de la clase ``index`` queda al centro de la rampa."""
        self.critical = index
        self._run(self._regenerate)

    def _set_manual(self, classification):
        self.classification = classification
        with self.loading():
            self.method.setCurrentIndex(self.method.findData(cls.MANUAL))
            self._update_method_widgets()
        self._show_class_count()

    def _show_class_count(self):
        count = max(1, self.classification.class_count)
        with self.loading():
            self.classes.setMaximum(max(cls.MAX_CLASSES, count))
            self.classes.setValue(count)

    # -- apariencia (cambia entre colores y símbolos) ---------------------------
    def _build_appearance_rows(self, form):
        self.template_button = self.make_symbol_button(tr("Formato de símbolo de todas las clases"))
        if self.canvas is not None:
            self.template_button.setMapCanvas(self.canvas)
        self.template_button.changed.connect(self._regenerate_and_apply)
        self.template_button.setParent(self)  # Más → Dar formato a todos los símbolos
        self.template_button.hide()

        self.ramp_button = self.make_ramp_button()
        self.ramp_button.setColorRamp(QgsGradientColorRamp(*map(_qcolor, DEFAULT_RAMP)))
        self.ramp_button.colorRampChanged.connect(self._regenerate_and_apply)

        self.color_target = QComboBox(self)  # se maneja con el botón de opciones
        self.color_target.hide()
        for key, name in class_table.COLOR_TARGETS.items():
            self.color_target.addItem(name, key)
        self.color_target.setToolTip(tr("Parte del polígono que recibe el esquema de color"))
        self.color_target.currentIndexChanged.connect(self._regenerate_and_apply)
        self.target_button = color_options_button(self.color_target)
        scheme = QHBoxLayout()
        scheme.addWidget(self.ramp_button, 1)
        scheme.addWidget(self.target_button)
        form.addRow(tr("Esquema de color"), scheme)

    def _set_target(self, target):
        """Solo los polígonos eligen entre relleno y contorno."""
        self.color_target.setCurrentIndex(max(0, self.color_target.findData(target)))
        for widget in (self.target_button,):
            widget.setVisible(self.kind == "polygon")

    def _target(self):
        return self.color_target.currentData() if self.kind == "polygon" else class_table.FILL

    def class_color(self, symbol):
        return class_table.target_color(symbol, self._target())

    def reverse_appearance(self):
        ramp = self.ramp_button.colorRamp().clone()
        ramp.invert()
        self.ramp_button.setColorRamp(ramp)

    # -- datos -----------------------------------------------------------------------
    def _source(self):
        field, is_expression, is_valid = self.field_widget.currentField()
        if not field or not is_valid:
            return None, False
        return field, is_expression

    def _normalization_choice(self):
        data_value = self.normalization.currentData()
        if not data_value:
            return expressions.NORMALIZE_NONE, None
        mode, _, name = str(data_value).partition("|")
        return mode, (name or None)

    def expression(self):
        source, is_expression = self._source()
        if source is None:
            return None
        mode, field = self._normalization_choice()
        return expressions.normalized_expression(source, is_expression, mode, field)

    def value_expression(self):
        """Expresión siempre evaluable (un campo simple va entre comillas)."""
        source, is_expression = self._source()
        if source is None:
            return None
        return expressions.value_expression(source, is_expression, *self._normalization_choice())

    def _populate_normalization(self, layer, current=None):
        self.normalization.blockSignals(True)
        self.normalization.clear()
        for key in (expressions.NORMALIZE_NONE, expressions.NORMALIZE_PERCENT, expressions.NORMALIZE_LOG):
            self.normalization.addItem(expressions.NORMALIZATIONS[key], normalization_key(key))
        self.normalization.insertSeparator(self.normalization.count())
        for field in layer.fields():
            if field.isNumeric():
                self.normalization.addItem(field.name(), normalization_key(expressions.NORMALIZE_FIELD, field.name()))
        index = self.normalization.findData(current) if current else 0
        self.normalization.setCurrentIndex(max(0, index))
        self.normalization.blockSignals(False)

    def _load_values(self):
        expression = self.value_expression()
        values, self.null_count, self.excluded_count = (
            data.graduated_values(self.layer, expression, self._exclusion_text()) if expression else ([], 0, 0)
        )
        self.all_values = cls.clean_values(values)
        self.values = cls.sample_values(self.all_values, self.sample_size.value())

    # -- clasificación -----------------------------------------------------------------
    def _method_key(self):
        return self.method.currentData()

    def _update_method_widgets(self):
        method = self._method_key()
        uses_classes = method in (cls.NATURAL_BREAKS, cls.EQUAL_INTERVAL, cls.QUANTILE, cls.GEOMETRIC_INTERVAL, cls.MANUAL)
        self.classes.setVisible(uses_classes)
        self.classes_label.setVisible(uses_classes)
        self.interval.setVisible(method == cls.DEFINED_INTERVAL)
        self.interval_label.setVisible(method == cls.DEFINED_INTERVAL)
        self.std_fraction.setVisible(method == cls.STANDARD_DEVIATION)
        self.std_label.setVisible(method == cls.STANDARD_DEVIATION)

    def _classify(self, refit=False):
        """``refit``: los datos cambiaron, así que los cortes manuales se ajustan a su mínimo y máximo."""
        method = self._method_key()
        self.critical = self.critical if method == cls.MANUAL and not refit else None
        if method == cls.MANUAL:
            breaks = list(self.classification.breaks)
            wanted = self.classes.value()
            if len(breaks) != wanted or not breaks:
                # Al cambiar el número de clases en modo manual se parte de intervalos iguales.
                self.classification = cls.equal_interval(self.values, wanted)
                self.critical = None
            elif refit:
                self.classification = cls.manual(self.values, breaks)
        else:
            self.classification = cls.classify(
                self.values,
                method,
                classes=self.classes.value(),
                interval=self.interval.value(),
                std_fraction=self.std_fraction.currentData(),
            )
        self.custom_labels.clear()
        self.custom_symbols.clear()
        for detail in self.details:
            detail["description"] = ""
        if method != cls.MANUAL:
            self._show_class_count()

    def _auto_labels(self):
        auto = cls.range_labels(self.classification, self.decimals.value())
        if self._method_key() == cls.STANDARD_DEVIATION and self.classification.labels:
            auto = list(self.classification.labels)
        elif self.feature_labels.isChecked():
            auto = cls.feature_labels(self.classification, self.all_values, self.decimals.value())
        return auto

    def _regenerate(self, visible=None):
        """Recalcula símbolos y etiquetas automáticas (respeta lo editado a mano)."""
        count = self.classification.class_count
        new_symbols = self.generate_symbols(count)
        self.symbols = [
            self.symbols[i] if i in self.custom_symbols and i < len(self.symbols) else new_symbols[i]
            for i in range(count)
        ]
        if self.always_labels.isChecked():
            self.custom_labels.clear()
        auto = self._auto_labels()
        self.labels = [
            self.labels[i] if i in self.custom_labels and i < len(self.labels) else auto[i]
            for i in range(count)
        ]
        self._fit_details()
        self._refresh_views(visible)

    def _fit_details(self):
        """Un juego de detalles por clase. Al reclasificar se conservan por posición, menos la descripción."""
        count = self.classification.class_count
        self.details = (self.details + [class_details.new_details() for _ in range(count)])[:count]

    def detail_rows(self):
        return list(zip(self.symbols, self.labels, self.details))

    def refresh_details(self):
        selected = self._selected_indexes()
        self._refresh_views()
        for i in selected:
            self.tree.topLevelItem(i).setSelected(True)

    def legend_patches(self):
        return [detail["patch"] for detail in self.details]

    def generate_symbols(self, count):
        template = self.template_button.symbol()
        colors = renderers.ramp_colors(self.ramp_button.colorRamp(), count, self.critical)
        return [class_table.paint(template, color, self._target()) for color in colors]

    # -- respuestas a la interfaz ------------------------------------------------------
    def _on_source_changed(self, *_):
        if self._loading:
            return
        self._run(lambda: (self._load_values(), self._suggest_interval(), self._classify(refit=True), self._regenerate()))

    def _on_method_changed(self, *_):
        self._update_method_widgets()
        if self._loading:
            return
        if self._method_key() == cls.DEFINED_INTERVAL:
            self._suggest_interval()
        self._reclassify_and_apply()

    def _suggest_interval(self):
        with self.loading():
            self.interval.setValue(cls.suggested_interval(self.values, self.classes.value()))

    def _reclassify_and_apply(self, *_):
        if self._loading:
            return
        self._run(lambda: (self._classify(), self._regenerate()))

    def _regenerate_and_apply(self, *_):
        if self._loading:
            return
        self.custom_symbols.clear()
        self._run(self._regenerate)

    def _on_decimals_changed(self, *_):
        if self._loading:
            return
        self._run(self._regenerate)

    def _switch_to_manual(self, breaks):
        try:
            classification = cls.custom_breaks(self.classification.minimum, breaks)
        except ValueError as error:
            self._refresh_views()  # devuelve la tabla al valor anterior
            self.summary.setText(f"⚠ {error}")
            return
        if classification.class_count != self.classification.class_count:
            self.critical = None  # dos cortes coincidieron
        self._set_manual(classification)
        self._regenerate()
        self.emit_changed()

    def _on_histogram_edited(self, breaks):
        self._switch_to_manual(breaks)

    def _on_item_changed(self, item, column):
        if self._loading:
            return
        index = self.tree.indexOfTopLevelItem(item)
        if column == COL_LABEL:
            self.labels[index] = item.text(COL_LABEL)
            self.custom_labels.add(index)
            self.emit_changed()
        elif column == COL_DESCRIPTION:
            self.details[index]["description"] = item.text(COL_DESCRIPTION).strip()
            self.emit_changed()
        elif column == COL_UPPER:
            try:
                value = float(item.text(COL_UPPER).replace(",", ""))
            except ValueError:
                self._refresh_views()
                return
            breaks = list(self.classification.breaks)
            breaks[index] = value
            self._switch_to_manual(breaks)
        elif column == COL_SYMBOL:
            self.emit_changed()

    def _on_double_click(self, item, column):
        if column != COL_SYMBOL:
            return
        index = self.tree.indexOfTopLevelItem(item)

        def update(symbol):
            self.symbols[index] = symbol
            self.custom_symbols.add(index)
            self._refresh_views()
            self.emit_changed()

        edit_symbol_inline(self.symbols[index], self.layer, self, update, label=self.labels[index])

    def _run(self, action):
        try:
            action()
        except ValueError as error:
            self.summary.setText(f"⚠ {error}")
            return
        self.emit_changed()

    # -- vistas ------------------------------------------------------------------------
    def _format(self, value):
        return cls.format_number(value, self.decimals.value())

    def _short(self, value):
        """Límite sin ceros de más: «38» y no «38.00», como la columna de ArcGIS Pro."""
        return cls.format_number(value, max(6, self.decimals.value()), trim_zeros=True)

    def _refresh_views(self, visible=None):
        counts, outside = cls.class_counts_and_outside(self.all_values, self.classification)
        with self.loading():
            visible = dict(enumerate(self._visible_flags() if visible is None else visible))
            hidden = not all(visible.values())
            self.tree.clear()
            flags = Qt.ItemFlag.ItemIsEditable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable
            for i, (symbol, label, upper) in enumerate(zip(self.symbols, self.labels, self.classification.breaks)):
                item = QTreeWidgetItem()
                item.setFlags(flags)
                if hidden:  # como ArcGIS Pro, sin casillas; salen solo si QGIS trae alguna clase apagada
                    item.setCheckState(COL_SYMBOL, Qt.CheckState.Checked if visible.get(i, True) else Qt.CheckState.Unchecked)
                item.setIcon(COL_SYMBOL, class_icon(symbol))
                item.setText(COL_UPPER, self._short(upper))
                item.setText(COL_LABEL, label)
                item.setText(COL_DESCRIPTION, self.details[i]["description"])
                item.setText(COL_COUNT, str(counts[i] if i < len(counts) else 0))
                item.setTextAlignment(COL_COUNT, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if i == self.critical:
                    font = item.font(COL_UPPER)
                    font.setBold(True)
                    item.setFont(COL_UPPER, font)
                    item.setToolTip(COL_UPPER, tr("Corte crítico: centro de la rampa de colores"))
                self.tree.addTopLevelItem(item)
        self.tree.setColumnHidden(COL_DESCRIPTION, not any(detail["description"] for detail in self.details))
        self.update_scales()
        colors = [self.class_color(symbol) for symbol in self.symbols]
        drawn = self.values
        if outside:  # el histograma solo muestra lo que cae en las clases
            low, high = self.classification.minimum, self.classification.breaks[-1] if self.classification.breaks else 0
            drawn = [value for value in self.values if low <= value <= high]
        self.histogram.set_data(drawn, self.classification, colors, self._short)
        stats = cls.statistics(self.values)
        if stats["count"]:
            sampled = len(self.all_values) > stats["count"]
            count = tr("muestra de {v} de {all_values}").format(v=stats['count'], all_values=len(self.all_values)) if sampled else str(stats["count"])
            notes = [
                f"{number} {name}"
                for number, name in (
                    (self.null_count, tr("nulos")), (self.excluded_count, tr("excluidos")), (outside, tr("fuera de rango")),
                )
                if number
            ]
            self.summary.setText(" · ".join(([tr("{count} valores").format(count=count)] if sampled else []) + notes) if not self.statistics_action.isChecked() else
                tr("{count} valores · mín. {format} · máx. {format2} · media {format3} · desv. est. {format4}").format(count=count, format=self._format(stats['minimum']), format2=self._format(stats['maximum']), format3=self._format(stats['mean']), format4=self._format(stats['std_dev'])) + "".join(f" · {note}" for note in notes)
            )
        else:
            self.summary.setText(tr("El campo no tiene valores numéricos."))

    def _visible_flags(self):
        """Clases encendidas; las filas sin casilla lo están."""
        states = [self.tree.topLevelItem(i).data(COL_SYMBOL, Qt.ItemDataRole.CheckStateRole) for i in range(self.tree.topLevelItemCount())]
        return [state is None or Qt.CheckState(state) == Qt.CheckState.Checked for state in states]

    # -- ciclo de vida -----------------------------------------------------------------
    def _prepare(self, layer, template):
        self._set_layer(layer)
        self.field_widget.setLayer(layer)
        self.template_button.setLayer(layer)
        self.set_symbol_type(self.template_button, self.template_kind())
        self.template_button.setSymbol(template.clone())

    def template_kind(self):
        return self.kind

    def template_from(self, symbol):
        return symbol if renderers.is_compatible(symbol, self.layer) else renderers.default_symbol(self.layer)

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._set_layer(layer)
            self._prepare(layer, self.template_from(template_symbol))
            self._populate_normalization(layer)
            self.field_widget.setField(_default_numeric_field(layer) or "")
            self.method.setCurrentIndex(self.method.findData(cls.NATURAL_BREAKS))
            self.classes.setValue(5)
            self._update_method_widgets()
            self.custom_labels.clear()
            self.custom_symbols.clear()
            self.symbols, self.labels, self.details = [], [], []
            self._load_options({})
            self.reset_appearance()
            self._load_values()
            self._suggest_interval()
            self._classify()
            self._regenerate()

    def load(self, layer, renderer, config):
        if not isinstance(renderer, QgsGraduatedSymbolRenderer):
            return False
        ranges, excluded, outside = renderers.split_special_ranges(renderer.ranges())
        if not ranges:
            return False
        ours = config.get("renderer") == self.renderer_id
        with self.loading():
            self._set_layer(layer)
            self._prepare(layer, self.template_from(self.template_from_range_symbol(class_details.without_scales(ranges[0].symbol()))))
            normalization = normalization_key(*config["normalization"]) if ours and config.get("normalization") else None
            self._populate_normalization(layer, normalization)
            if ours and config.get("source"):
                if config.get("source_is_expression"):
                    self.field_widget.setExpression(config["source"])
                else:
                    self.field_widget.setField(config["source"])
            else:
                self.field_widget.setField(renderer.classAttribute())
            method = config.get("method", cls.MANUAL) if ours else cls.MANUAL
            self.method.setCurrentIndex(max(0, self.method.findData(method)))
            self.interval.setValue(float(config.get("interval", 1.0)) if ours else 1.0)
            fraction_index = self.std_fraction.findData(config.get("std_fraction", 1.0)) if ours else 0
            self.std_fraction.setCurrentIndex(max(0, fraction_index))
            self.decimals.setValue(int(config.get("decimals", 2)) if ours else 2)
            self.always_labels.setChecked(ours and bool(config.get("always_labels")))
            self.feature_labels.setChecked(ours and bool(config.get("feature_labels")))
            self.classes.setMaximum(max(cls.MAX_CLASSES, len(ranges)))
            self.classes.setValue(len(ranges))
            self._update_method_widgets()
            if renderer.sourceColorRamp() is not None and hasattr(self, "ramp_button"):
                self.ramp_button.setColorRamp(renderer.sourceColorRamp())
            self.load_appearance(renderer, config if ours else {})
            self._load_options(config if ours else {}, excluded, outside)

            try:
                self._load_values()
            except ValueError:
                self.all_values, self.values = [], []
                self.null_count = self.excluded_count = 0
            critical = config.get("critical") if ours else None
            self.critical = critical if isinstance(critical, int) and 0 <= critical < len(ranges) - 1 else None
            self.classification = cls.Classification(ranges[0].lowerValue(), [r.upperValue() for r in ranges])
            patches = self.saved_patches(config if ours else {}, len(ranges))
            clean = [class_details.read(r.symbol(), r.label(), patch) for r, patch in zip(ranges, patches)]
            self.symbols = [symbol for symbol, _, _ in clean]
            self.details = [details for _, _, details in clean]
            self.custom_symbols = set(range(len(ranges)))
            auto = self._auto_labels()
            self.labels = [label for _, label, _ in clean]
            self.custom_labels = {i for i, label in enumerate(self.labels) if i >= len(auto) or label != auto[i]}
            self._refresh_views([r.renderState() for r in ranges])
            # Se conservan los símbolos tal como estaban; un cambio de plantilla o rampa los regenera.
            self.custom_symbols.clear()
        class_details.apply_legend(layer, self.legend_patches())
        return True

    def template_from_range_symbol(self, symbol):
        return symbol

    def reset_appearance(self):
        self._set_target(class_table.FILL)

    def load_appearance(self, renderer, config):
        self._set_target(config.get("color_target"))

    def build(self):
        expression = self.expression()
        if expression is None:
            raise ValueError(tr("Elige un campo numérico."))
        if not self.classification.breaks:
            raise ValueError(tr("El campo no tiene valores numéricos para clasificar."))
        visible = self._visible_flags()
        for label, detail in zip(self.labels, self.details):
            class_details.validate({**detail, "label": label})
        ranges = [
            class_details.native(
                {
                    "lower": lower,
                    "upper": upper,
                    "symbol": self.symbols[i],
                    "label": self.labels[i],
                    "visible": visible[i] if i < len(visible) else True,
                    **self.details[i],
                }
            )
            for i, (lower, upper) in enumerate(self.classification.ranges())
        ]
        exclusion = self._exclusion_text()
        show_excluded = bool(exclusion) and self.show_excluded.isChecked()
        show_outside = self.show_outside.isChecked()
        if exclusion or show_outside:
            limits = (self.classification.minimum, self.classification.breaks[-1]) if show_outside else None
            expression = expressions.guarded_expression(self.value_expression(), exclusion, limits, show_excluded)
        for shown, key, value, button, label in (
            (show_excluded, "excluded", expressions.EXCLUDED_VALUE, self.excluded_symbol, self.excluded_label),
            (show_outside, "outside", expressions.OUT_OF_RANGE_VALUE, self.outside_symbol, self.outside_label),
        ):
            if shown:
                special = {"symbol": button.symbol(), "label": label.text(), "visible": self._special_visible[key]}
                ranges.append(renderers.special_range(value, special))
        renderer = renderers.build_graduated(
            expression, ranges, getattr(self, "ramp_button", None) and self.ramp_button.colorRamp(), self.size_mode
        )
        source, is_expression = self._source()
        mode, field = self._normalization_choice()
        config = {
            "renderer": self.renderer_id,
            "source": source,
            "source_is_expression": is_expression,
            "normalization": [mode, field],
            "method": self._method_key(),
            "classes": self.classification.class_count,
            "interval": self.interval.value(),
            "std_fraction": self.std_fraction.currentData(),
            "decimals": self.decimals.value(),
            "always_labels": self.always_labels.isChecked(),
            "feature_labels": self.feature_labels.isChecked(),
            "exclusion": exclusion,
            "critical": self.critical,
            "sample_size": self.sample_size.value(),
        }
        config.update(self.appearance_config())
        if any(self.legend_patches()):
            config["patches"] = self.legend_patches()
        return renderer, config

    def appearance_config(self):
        return {"color_target": self._target()}


class GraduatedColorsPanel(GraduatedPanel):
    renderer_id = "graduated_colors"
    title = tr("Colores graduados")
    description = tr("Clasifica un campo numérico y asigna a cada clase un color de la rampa.")
    icon_name = "/rendererGraduatedSymbol.svg"


class GraduatedSymbolsPanel(GraduatedPanel):
    renderer_id = "graduated_symbols"
    title = tr("Símbolos graduados")
    description = tr("Clasifica un campo numérico y asigna a cada clase un tamaño de símbolo.")
    icon_name = "/rendererGraduatedSymbol.svg"
    size_mode = True

    def _build_appearance_rows(self, form):
        self.min_size = QgsDoubleSpinBox()
        self.max_size = QgsDoubleSpinBox()
        self.size_labels = QLabel(), QLabel()
        for spin, value, label in zip((self.min_size, self.max_size), (2.0, 8.0), self.size_labels):
            spin.setDecimals(2)
            spin.setRange(0.01, 500)
            spin.setSingleStep(0.5)
            spin.setValue(value)
            spin.setShowClearButton(False)
            spin.editingFinished.connect(self._regenerate_and_apply)
            form.addRow(label, spin)

        self.template_button = self.make_symbol_button(tr("Plantilla de símbolo"))
        if self.canvas is not None:
            self.template_button.setMapCanvas(self.canvas)
        self.template_button.changed.connect(self._regenerate_and_apply)
        self.template_button.changed.connect(self._show_unit)
        self.background_button = self.make_symbol_button(tr("Símbolo de fondo"))
        self.set_symbol_type(self.background_button, "polygon")
        self.background_button.setSymbol(renderers.default_background())
        self.background_button.changed.connect(self._regenerate_and_apply)
        self.background_label = QLabel(tr("Fondo"))
        row = QHBoxLayout()
        row.addWidget(self.template_button, 1)
        row.addWidget(self.background_label)
        row.addWidget(self.background_button, 1)
        form.addRow(tr("Plantilla"), row)

    def _show_unit(self):
        """El tamaño está en la unidad del símbolo: puntos en lo que viene de ArcGIS Pro, milímetros en QGIS."""
        symbol = self.template_button.symbol()
        unit = QgsUnitTypes.toAbbreviatedString(symbol.outputUnit()) if symbol is not None else ""
        for spin in (self.min_size, self.max_size):
            spin.setSuffix(f" {unit}" if unit else "")

    def _refresh_views(self, visible=None):
        super()._refresh_views(visible)
        # ArcGIS Pro no tiene «Escalas» en este tipo: solo sale si la capa ya trae límites por clase.
        limited = any(d["min_scale"] or d["max_scale"] or d["alternates"] for d in self.details)
        self.tabs.setTabVisible(self.tabs.indexOf(self.scales), limited)

    def reset_appearance(self):
        pass  # los tamaños por defecto los pone _prepare

    def class_color(self, symbol):
        return symbol.color()

    def reverse_appearance(self):
        low, high = self.min_size.value(), self.max_size.value()
        self.min_size.setValue(high)
        self.max_size.setValue(low)

    def template_kind(self):
        # En polígonos la plantilla es el marcador que se dibuja en el centroide.
        return "point" if self.kind == "polygon" else self.kind

    def template_from(self, symbol):
        if self.kind == "polygon":
            from qgis.core import QgsMarkerSymbol

            return symbol if isinstance(symbol, QgsMarkerSymbol) else renderers.default_marker()
        return super().template_from(symbol)

    def template_from_range_symbol(self, symbol):
        if self.kind == "polygon":
            marker = renderers.size_marker_from(symbol)
            return marker if marker is not None else renderers.default_marker()
        return symbol

    def _prepare(self, layer, template):
        super()._prepare(layer, template)
        is_polygon = self.kind == "polygon"
        self.background_button.setVisible(is_polygon)
        self.background_label.setVisible(is_polygon)
        self.background_button.setLayer(layer)
        for label, limit in zip(self.size_labels, (tr("mínimo"), tr("máximo"))):
            label.setText(f"{tr('Ancho') if self.kind == 'line' else tr('Tamaño')} {limit}")
        self._show_unit()
        low, high = (0.5, 3.0) if self.kind == "line" else (2.0, 8.0)
        self.min_size.setValue(low)
        self.max_size.setValue(high)

    def generate_symbols(self, count):
        template = self.template_button.symbol()
        low, high = self.min_size.value(), self.max_size.value()
        background = self.background_button.symbol() if self.kind == "polygon" else None
        symbols = []
        for i in range(count):
            size = low if count == 1 else low + (high - low) * i / (count - 1)
            symbols.append(renderers.sized_symbol(template, self.kind, size, background))
        return symbols

    def load_appearance(self, renderer, config):
        ranges = renderers.split_special_ranges(renderer.ranges())[0]
        if config.get("min_size") is not None:
            self.min_size.setValue(float(config["min_size"]))
            self.max_size.setValue(float(config["max_size"]))
        elif ranges:
            sizes = [_symbol_size(class_details.without_scales(r.symbol()), self.kind) for r in ranges]
            sizes = [s for s in sizes if s is not None]
            if sizes:
                self.min_size.setValue(min(sizes))
                self.max_size.setValue(max(sizes))
        if self.kind == "polygon" and ranges:
            self.background_button.setSymbol(renderers.background_from(class_details.without_scales(ranges[0].symbol())))

    def appearance_config(self):
        return {"min_size": self.min_size.value(), "max_size": self.max_size.value()}


def _symbol_size(symbol, kind):
    if kind == "point" and hasattr(symbol, "size"):
        return symbol.size()
    if kind == "line" and hasattr(symbol, "width"):
        return symbol.width()
    if kind == "polygon":
        marker = renderers.size_marker_from(symbol)
        return marker.size() if marker is not None else None
    return None


def _default_numeric_field(layer):
    skip = ("fid", "objectid", "id", "ogc_fid", "gid")
    numeric = [f for f in layer.fields() if f.isNumeric()]
    for field in numeric:
        if field.name().lower() not in skip:
            return field.name()
    return numeric[0].name() if numeric else None


def _qcolor(text):
    from qgis.PyQt.QtGui import QColor

    return QColor(text)
