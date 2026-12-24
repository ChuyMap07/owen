"""Fase 18: pestañas, orden y menús del panel como en ArcGIS Pro (nombres de la ayuda en español de Esri)."""

import pytest

from conftest import HAS_QGIS, make_layer, symbol_of, too_wide
from test_graduated_options import dock, open_panel  # noqa: F401

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")

TABS = ["Simbología principal", "Variar la simbología por atributo", "Dibujo de capa de símbolos", "Filtros de visualización",
        "Opciones avanzadas de simbología"]
TYPES = ["Símbolo único", "Valores únicos", "Colores graduados", "Símbolos graduados", "Colores bivariantes", "Colores sin clasificar",
         "Símbolos proporcionales", "Densidad de puntos", "Gráficos", "Mapa de calor", "Diccionario"]


def test_tabs_and_types_follow_arcgis(dock):  # noqa: F811
    assert [dock.tabs.tabToolTip(i) for i in range(5)] == TABS
    assert not any(dock.tabs.tabText(i) for i in range(dock.tabs.count()))  # solo iconos: caben sin flechas
    assert not any(dock.tabs.tabIcon(i).pixmap(16, 16).isNull() for i in range(dock.tabs.count()))
    assert [dock.renderer_combo.itemText(i) for i in range(len(TYPES))] == TYPES


def test_every_tab_fits(dock):  # noqa: F811
    dock.set_layer(make_layer("Point"))
    assert dock.tabs.tabBar().sizeHint().width() <= 380
    assert not too_wide(dock)


def test_advanced_options_follow_the_type(dock):  # noqa: F811
    panel = open_panel(dock, make_layer("Polygon"))
    page = dock.tabs.widget(4)
    assert dock.advanced_stack.currentWidget() is panel.advanced_page
    for widget in (panel.exclusion, panel.sample_size, panel.decimals, dock.masking_panel, dock.drawing_panel.order_box):
        assert page.isAncestorOf(widget)
    assert [panel.tabs.tabText(i) for i in range(panel.tabs.count())] == ["Clases", "Histograma", "Escalas"]
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("single_symbol"))
    assert dock.advanced_stack.isHidden()


def test_more_menu(dock):  # noqa: F811
    panel = open_panel(dock, make_layer("Polygon"))
    actions = {action.text(): action for action in panel.more_menu.actions() if action.text()}
    # El mismo orden que el menú More de ArcGIS Pro 3.4.
    assert list(actions)[:12] == [
        "Mostrar valores fuera de rango", "Mostrar valores excluidos", "Mostrar recuento", "Refrescar recuento", "Mostrar estadísticas",
        "Refrescar valores", "Utilizar valores de entidades en etiquetas", "Actualizar siempre las etiquetas de clase",
        "Mostrar descripción", "Dar formato a todos los símbolos", "Regenerar todos los símbolos", "Invertir orden de símbolos"]
    actions["Mostrar valores excluidos"].setChecked(True)
    assert panel.show_excluded.isChecked()
    actions["Mostrar recuento"].setChecked(False)
    assert panel.tree.isColumnHidden(3) and not panel.tree.isColumnHidden(2)
    assert "media" not in panel.summary.text()  # apagadas al abrir, como en ArcGIS Pro
    actions["Mostrar estadísticas"].setChecked(True)
    assert "media" in panel.summary.text()


@pytest.mark.parametrize("offset", [0, 1])
def test_insert_cut_beside(dock, offset):  # noqa: F811
    panel = open_panel(dock, make_layer("Polygon"))
    before = panel.classification.breaks
    low, high = panel.classification.ranges()[1 + offset]
    panel.tree.topLevelItem(1).setSelected(True)
    panel._insert_beside(offset)
    assert sorted(set(panel.classification.breaks) - set(before)) == [pytest.approx((low + high) / 2)]


@pytest.mark.parametrize("renderer", ["unclassed_colors", "proportional_symbols"])
def test_more_menu_of_unclassed_and_proportional(dock, renderer):  # noqa: F811
    dock.set_layer(make_layer("Polygon"))
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData(renderer))
    panel = next(p for p in dock.panels if p.renderer_id == renderer)
    actions = {action.text(): action for action in panel.more_menu.actions()}
    assert "Refrescar valores" in actions
    actions["Mostrar valores nulos"].setChecked(True)
    assert panel.outside.check.isChecked() and panel.outside.value()
    actions["Refrescar valores"].trigger()
    if renderer == "unclassed_colors":
        before = panel.ramp_button.colorRamp()
        actions["Invertir esquema de colores"].trigger()
        after = panel.ramp_button.colorRamp()
        assert after.color(0) == before.color(1) and after.color(1) == before.color(0)


def test_names_of_arcgis_pro():
    """Textos de los recursos en español de ArcGIS Pro 3.4."""
    from owen.simbologia.core import classification, raster
    from owen.simbologia.ui import panel_raster

    assert classification.METHODS[classification.NATURAL_BREAKS] == "Rupturas naturales (Jenks)"
    assert classification.METHODS[classification.EQUAL_INTERVAL] == "Intervalos iguales"
    assert raster.STRETCHES[raster.PERCENT_CLIP] == "Porcentaje recortado"
    titles = {name: getattr(panel_raster, name).title for name in
              ("RasterStretchPanel", "RasterRgbPanel", "RasterColormapPanel", "RasterHillshadePanel")}
    assert list(titles.values()) == ["Extender", "RGB", "Mapa de color", "Relieve con sombra"]


def test_class_labels_from_features():
    from owen.simbologia.core import classification as cls

    breaks = cls.Classification(0.0, [10.0, 20.0, 30.0, 40.0])
    assert cls.feature_labels(breaks, [-5, 1, 9.5, 12, 33, 38], 1)[0] == "1.0 - 9.5"
    assert cls.feature_labels(breaks, [1, 12, 33, 38], 0) == ["1", "12", cls.range_labels(breaks, 0)[2], "33 - 38"]


def test_label_options_of_graduated(dock):  # noqa: F811
    layer = make_layer("Polygon")
    panel = open_panel(dock, layer)
    ranges = list(panel.labels)
    panel.feature_labels.setChecked(True)
    assert panel.labels != ranges and all("≤" not in label for label in panel.labels)
    panel.labels[1] = "a mano"
    panel.custom_labels.add(1)
    panel._regenerate()
    assert panel.labels[1] == "a mano"
    panel.always_labels.setChecked(True)
    assert panel.labels[1] != "a mano"
    _, config = panel.build()
    assert config["always_labels"] and config["feature_labels"]


def pie_colors(values, **options):
    """Colores presentes en el gráfico circular de una entidad."""
    from qgis.core import (QgsFeature, QgsGeometry, QgsMapRendererSequentialJob, QgsMapSettings, QgsPointXY, QgsRectangle,
                           QgsVectorLayer)
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core import advanced

    layer = QgsVectorLayer("Point?crs=EPSG:32614&field=a:double&field=b:double&field=c:double", "p", "memory")
    feature = QgsFeature(layer.fields())
    feature.setAttributes(values)
    feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(50, 50)))
    layer.dataProvider().addFeature(feature)
    fields = [{"field": name, "color": color} for name, color in (("a", "#ff0000"), ("b", "#00ff00"), ("c", "#0000ff"))]
    advanced.apply_charts(layer, advanced.build_diagram_renderer(advanced.CHART_PIE, fields, size=30, outline_width=0, **options))
    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setExtent(QgsRectangle(0, 0, 100, 100))
    settings.setDestinationCrs(layer.crs())
    settings.setOutputSize(QSize(200, 200))
    settings.setBackgroundColor(QColor("white"))
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    image = job.renderedImage()
    count = {}
    for x in range(200):
        for y in range(200):
            name = image.pixelColor(x, y).name()
            count[name] = count.get(name, 0) + 1
    return {name for name, total in count.items() if total > 40} - {"#ffffff"}


def test_pie_threshold_and_invalid_values(qgis_app):
    assert pie_colors([90, 6, 4]) == {"#ff0000", "#00ff00", "#0000ff"}
    assert pie_colors([90, 6, 4], slice_threshold=5, threshold_color="#ffff00") == {"#ff0000", "#00ff00", "#ffff00"}
    assert pie_colors([90, 6, 4], slice_threshold=10, threshold_color="#ffff00") == {"#ff0000", "#ffff00"}
    assert pie_colors([0, None, -3], show_invalid=True, invalid_color="#ff00ff") == {"#ff00ff"}
    assert "#ff00ff" not in pie_colors([90, 6, 4], show_invalid=True, invalid_color="#ff00ff")


def test_pie_threshold_from_the_panel(dock):  # noqa: F811
    dock.set_layer(make_layer("Polygon"))
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("charts"))
    panel = next(p for p in dock.panels if p.renderer_id == "charts")
    panel.use_threshold.setChecked(True)
    panel.threshold.setValue(12)
    panel.show_invalid.setChecked(True)
    renderer, config = panel.build()
    assert config["slice_threshold"] == 12 and config["show_invalid"]
    assert list(panel.diagram_renderer().diagramSettings()[0].categoryLabels)[-2:] == ["Otros valores", "<Invalid>"]
    panel.use_threshold.setChecked(False)
    assert panel.load(dock.layer, renderer, config) and panel.threshold.value() == 12 and panel.use_threshold.isChecked()


def icons_are_missing(names):
    from qgis.core import QgsApplication

    return [name for name in names if QgsApplication.getThemeIcon(name).pixmap(16, 16).isNull()]


def test_only_five_tabs_and_tools_open_inside(dock):  # noqa: F811
    dock.set_layer(make_layer("Polygon"))
    assert dock.tabs.count() == len(TABS)
    assert not icons_are_missing(panel.icon_name for panel in dock.panels)
    for key, action in dock.tool_actions.items():
        action.trigger()  # con una ventana, aquí la prueba se quedaría detenida
        page = dock.panel_stack.currentPanel()
        assert page.isAncestorOf(dock.tools[key]) and page.panelTitle() == action.text()
        assert dock.tools[key].minimumSizeHint().width() <= 360
    dock.set_layer(make_layer("Point"))
    page = dock.panel_stack.currentPanel()
    assert page.isAncestorOf(dock.tools[key])  # cambiar de capa no cierra la herramienta
    page.acceptPanel()  # la flecha de volver
    assert dock.panel_stack.currentPanel() is dock.main_panel
    dock.set_layer(make_layer("Polygon"))
    assert dock.panel_stack.currentPanel() is dock.main_panel


def test_tool_closes_when_the_layer_has_none(dock):  # noqa: F811
    dock.set_layer(make_layer("Polygon"))
    dock.open_tool("labels")
    dock.set_layer(None)
    assert dock.panel_stack.currentPanel() is dock.main_panel


def test_class_symbol_opens_with_one_click(dock):  # noqa: F811
    from qgis.PyQt.QtCore import QPoint, Qt
    from qgis.PyQt.QtTest import QTest

    open_panel(dock, make_layer("Polygon"))
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("unique_values"))  # graduados va sin casillas
    panel = dock.current_panel()
    dock.resize(380, 760)
    dock.show()
    row = panel.tree.visualItemRect(panel.tree.topLevelItem(0))
    left = Qt.MouseButton.LeftButton
    QTest.mouseClick(panel.tree.viewport(), left, pos=QPoint(10, row.center().y()))  # la casilla
    assert dock.panel_stack.currentPanel() is dock.main_panel
    QTest.mouseClick(panel.tree.viewport(), left, pos=QPoint(48, row.center().y()))
    assert dock.panel_stack.currentPanel().editor is not None
    dock.hide()


def test_gallery_inside_symbol_format(dock):  # noqa: F811
    from qgis.core import QgsFillSymbol, QgsStyle

    dock.set_layer(make_layer("Polygon"))
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("single_symbol"))
    button = dock.current_panel().symbol_button
    button.click()
    opened = dock.panel_stack.currentPanel()
    opened.tabs.setCurrentIndex(opened.GALLERY)
    style = QgsStyle()
    assert style.createMemoryDatabase()
    assert style.addSymbol("rojo", QgsFillSymbol.createSimple({"color": "#ff0000"}), True)
    opened.gallery.style = style
    opened.gallery.group.setCurrentIndex(0)
    opened.gallery.refresh()
    opened.gallery.list.setCurrentRow(0)
    opened.gallery.apply_selected()
    assert button.symbol().color().name() == "#ff0000" and opened.editor.symbol().color().name() == "#ff0000"


def test_values_are_asked_inside_the_panel(dock):  # noqa: F811
    from qgis.PyQt.QtWidgets import QDialog, QDoubleSpinBox

    panel = open_panel(dock, make_layer("Polygon"))
    count = panel.classification.class_count
    panel.tree.topLevelItem(count - 1).setSelected(True)
    panel._ask_insert()
    page = dock.panel_stack.currentPanel()
    assert page is not dock.main_panel and page.findChild(QDoubleSpinBox, "value") is not None
    page.findChild(QDialog).accept()
    assert panel.classification.class_count == count + 1
    assert dock.panel_stack.currentPanel() is dock.main_panel
    panel._ask_minimum()
    dock.panel_stack.currentPanel().acceptPanel()  # volver sin aceptar no cambia nada
    assert panel.classification.class_count == count + 1


def test_main_page_does_not_scroll(dock):  # noqa: F811
    from qgis.PyQt.QtWidgets import QScrollArea

    dock.resize(380, 760)
    dock.show()
    dock.set_layer(make_layer("Polygon"))
    for renderer in ("single_symbol", "unique_values", "graduated_colors"):
        dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData(renderer))
        dock.main_panel.findChild(QScrollArea).widget().layout().activate()
        assert dock.main_panel.findChild(QScrollArea).widget().minimumSizeHint().height() <= 700
    dock.hide()


def test_open_tools_survive_the_garbage_collector(dock):
    """Python borraba la página abierta (y la herramienta de dentro) al pasar el recolector; en Windows salió como QTimer borrado."""
    import gc

    from qgis.PyQt import sip
    from qgis.PyQt.QtWidgets import QApplication

    for geometry in ("Point", "Polygon", "Point"):
        dock.set_layer(make_layer(geometry))
        for key, action in dock.tool_actions.items():
            action.trigger()
            gc.collect()
            QApplication.processEvents()
            assert all(not sip.isdeleted(content) for content in dock.tools.values()), key


def test_questions_survive_the_garbage_collector(dock):
    import gc

    from qgis.PyQt.QtWidgets import QApplication, QDialog, QLineEdit
    from qgis.PyQt.QtCore import QCoreApplication
    from owen.simbologia.ui import inline

    answers, before = [], len(inline._OPEN)
    for number in range(5):
        inline.ask(dock.tabs, "Prueba", "Valor", answers.append, str(number))
        gc.collect()
        page = dock.panel_stack.currentPanel()
        assert page.findChild(QLineEdit, "value").text() == str(number)
        dialog = page.findChild(QDialog)
        del page
        gc.collect()
        dialog.accept()
        QApplication.processEvents()
        assert dock.panel_stack.currentPanel() is dock.main_panel
    assert answers == ["0", "1", "2", "3", "4"]
    QCoreApplication.sendPostedEvents(None, 52)  # DeferredDelete
    assert len(inline._OPEN) <= before


# -- 0.43.0: igual que las capturas del panel de ArcGIS Pro 3.4 ------------------------------

def test_dock_title_names_the_layer(dock):  # noqa: F811
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    assert dock.windowTitle() == f"Simbología - {layer.name()}"
    assert dock.tabs.cornerWidget() is dock.more_button
    dock.set_layer(None)
    assert dock.windowTitle() == "Simbología"


def test_graduated_table_has_no_checks_and_short_limits(dock):  # noqa: F811
    from qgis.PyQt.QtCore import Qt

    panel = open_panel(dock, make_layer("Polygon"))
    item = panel.tree.topLevelItem(0)
    assert item.data(0, Qt.ItemDataRole.CheckStateRole) is None and item.text(1) == "140"
    panel._refresh_views([True, False, True])  # QGIS trae una clase apagada: ahí sí salen
    assert panel._visible_flags() == [True, False, True]
    assert [r.renderState() for r in panel.build()[0].ranges()] == [True, False, True]


def test_unique_header_check_and_heading(dock):  # noqa: F811
    from qgis.PyQt.QtCore import Qt

    open_panel(dock, make_layer("Polygon"))
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("unique_values"))
    panel = dock.current_panel()
    assert f"{len(panel.entries)} clases de símbolos" in panel.heading_label.text()
    assert panel.header_check.checkState() == Qt.CheckState.Checked
    panel.header_check.click()
    assert not any(entry["visible"] for entry in panel.entries)
    panel.header_check.click()
    assert all(entry["visible"] for entry in panel.entries)
    panel.entries[0]["visible"] = False
    panel._refresh_tree()
    assert panel.header_check.checkState() == Qt.CheckState.PartiallyChecked


def test_histogram_is_vertical_and_drags(dock):  # noqa: F811
    from qgis.PyQt.QtCore import QEvent, QPointF, Qt
    from qgis.PyQt.QtGui import QMouseEvent

    panel = open_panel(dock, make_layer("Polygon"))
    chart = panel.histogram
    chart.resize(300, 400)
    assert not chart.grab().isNull()
    first, second = (chart._position(value) for value in panel.classification.breaks[:2])
    assert chart._position(panel.classification.minimum) < first < second  # el mínimo va arriba
    left, none = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    for kind, handler, shift in ((QEvent.Type.MouseButtonPress, chart.mousePressEvent, 0), (QEvent.Type.MouseMove, chart.mouseMoveEvent, 30),
                                 (QEvent.Type.MouseButtonRelease, chart.mouseReleaseEvent, 30)):
        point = QPointF(chart._bar_left() + 5, first + shift)
        handler(QMouseEvent(kind, point, point, left, left, none))
    assert panel.method.currentData() == "manual" and panel.classification.breaks[0] > 150


def test_graduated_symbols_show_scales_only_with_limits(dock):  # noqa: F811
    panel = open_panel(dock, make_layer("Point"), "graduated_symbols")
    scales = panel.tabs.indexOf(panel.scales)
    assert not panel.tabs.isTabVisible(scales) and panel.min_size.suffix() == " mm"
    panel.details[0]["min_scale"] = 50000.0
    panel._refresh_views()
    assert panel.tabs.isTabVisible(scales)


@pytest.mark.parametrize("kind", ["Point", "LineString", "Polygon"])
def test_symbol_properties_tabs(dock, kind):  # noqa: F811
    from qgis.PyQt.QtCore import Qt
    from qgis.PyQt.QtGui import QColor
    from qgis.gui import QgsColorButton

    dock.set_layer(make_layer(kind))
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("single_symbol"))
    button = dock.current_panel().symbol_button
    button.click()
    opened = dock.panel_stack.currentPanel()
    opened.tabs.setCurrentIndex(opened.PROPERTIES)
    page = opened.properties
    assert [page.tabs.tabToolTip(i) for i in range(3)] == ["Símbolo", "Capas", "Estructura"]
    assert page.minimumSizeHint().width() <= 360

    page.tabs.setCurrentIndex(page.SYMBOL)
    page.pages[page.SYMBOL].findChildren(QgsColorButton)[0].setColor(QColor("#12ab34"))
    assert button.symbol().color().name() == "#12ab34"
    page.tabs.setCurrentIndex(page.LAYERS)
    page.layers_page.rows[page.symbol.symbolLayerCount() - 1].check.setChecked(False)
    assert not button.symbol().symbolLayer(button.symbol().symbolLayerCount() - 1).enabled()
    page.tabs.setCurrentIndex(page.STRUCTURE)  # se rehace con lo cambiado en las otras
    assert opened.editor.symbol().color().name() == "#12ab34"

    page.auto_apply.setChecked(False)
    page.tabs.setCurrentIndex(page.SYMBOL)
    page.pages[page.SYMBOL].findChildren(QgsColorButton)[0].setColor(QColor("#0000ff"))
    assert button.symbol().color().name() == "#12ab34" and page.apply_button.isEnabled()
    page.apply_button.click()
    assert button.symbol().color().name() == "#0000ff"
    page.tabs.setCurrentIndex(page.SYMBOL)


def test_layer_type_changes_from_layers_tab(dock):  # noqa: F811
    from qgis.core import QgsFillSymbol
    from owen.simbologia.ui.inline import FormatSymbolPanel

    received = []
    opened = FormatSymbolPanel(QgsFillSymbol.createSimple({}), make_layer("Polygon"), received.append, "x")
    page = opened.properties
    page.tabs.setCurrentIndex(page.LAYERS)
    page.layers_page.change_type(0, "LinePatternFill")
    assert received[-1].symbolLayer(0).layerType() == "LinePatternFill"
    page.tabs.setCurrentIndex(page.SYMBOL)


def test_single_symbol_label_reaches_the_legend(dock):  # noqa: F811
    from qgis.core import QgsMapLayerLegendUtils, QgsProject

    layer = make_layer("Polygon")
    QgsProject.instance().addMapLayer(layer)
    try:
        dock.set_layer(layer)
        dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("single_symbol"))
        panel = dock.current_panel()
        panel.label.setText("Colonias")
        panel.description_text.setText("INEGI")
        dock.apply()
        node = QgsProject.instance().layerTreeRoot().findLayer(layer.id())
        assert QgsMapLayerLegendUtils.legendNodeUserLabel(node, 0) == "Colonias\nINEGI"
        dock.set_layer(None)
        dock.set_layer(layer)
        assert panel.label.text() == "Colonias" and panel.description_text.text() == "INEGI"
        panel.label.clear()
        panel.description_text.clear()
        dock.apply()
        assert not QgsMapLayerLegendUtils.hasLegendNodeUserLabel(node, 0)
    finally:
        dock.set_layer(None)
        QgsProject.instance().removeMapLayer(layer.id())


def test_filters_switch_enables_the_table(dock):  # noqa: F811
    dock.set_layer(make_layer("Polygon"))
    panel = dock.drawing_panel
    assert not panel.filters_box.isChecked() and not panel.filters_body.isEnabled()
    panel.filters_box.click()
    assert panel.filters_body.isEnabled()
    panel.add_filter("a", '"pob" > 20')
    assert [f["name"] for f in panel.config()["filters"]] == ["a"]


def test_class_breaks_lyrx_keeps_method_ramp_and_decimals(dock):  # noqa: F811
    from owen.simbologia.core import arcgis_import

    symbol = {"type": "CIMSymbolReference", "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [
        {"type": "CIMSolidFill", "enable": True, "color": {"type": "CIMRGBColor", "values": [255, 0, 0, 100]}}]}}
    data = {
        "type": "CIMClassBreaksRenderer", "classBreakType": "GraduatedColor", "field": "pob", "minimumBreak": 0,
        "classificationMethod": "NaturalBreaks", "alwaysUpdateClassLabels": True,
        "numberFormat": {"type": "CIMNumericFormat", "roundingOption": "esriRoundNumberOfDecimals", "roundingValue": 6},
        "colorRamp": {"type": "CIMLinearContinuousColorRamp", "fromColor": {"type": "CIMRGBColor", "values": [255, 255, 0, 100]},
                      "toColor": {"type": "CIMRGBColor", "values": [255, 0, 0, 100]}},
        "breaks": [{"type": "CIMClassBreak", "label": "a", "symbol": symbol, "upperBound": 100},
                   {"type": "CIMClassBreak", "label": "b", "symbol": symbol, "upperBound": 400}],
    }
    renderer, config, _ = arcgis_import._class_breaks(data, make_layer("Polygon"), [])
    assert (config["method"], config["decimals"], config["always_labels"]) == ("natural_breaks", 6, True)
    ramp = renderer.sourceColorRamp()
    assert (ramp.color(0).name(), ramp.color(1).name()) == ("#ffff00", "#ff0000")


# -- 0.44.0: dibujo de capa de símbolos, filtro activo y variaciones por campo ---------------

def _roads(count=3):
    from qgis.core import QgsCategorizedSymbolRenderer, QgsLineSymbol, QgsRendererCategory, QgsSimpleLineSymbolLayer
    from qgis.PyQt.QtGui import QColor

    categories = []
    for i in range(count):
        symbol = symbol_of(QgsLineSymbol, [QgsSimpleLineSymbolLayer(QColor("black"), 2.0), QgsSimpleLineSymbolLayer(QColor(["red", "blue", "green"][i]), 1.2)])
        categories.append(QgsRendererCategory("ABC"[i], symbol, "ABC"[i]))
    return QgsCategorizedSymbolRenderer("tipo", categories)


def _passes(renderer):
    categories = renderer.categories()
    return {c.value(): [c.symbol().symbolLayer(i).renderingPass() for i in range(c.symbol().symbolLayerCount())] for c in categories}


@pytest.mark.parametrize("levels, expected", [
    (None, {"A": [0, 1], "B": [0, 1], "C": [0, 1]}),  # capas guardadas hasta la 0.43
    ([], {"A": [4, 5], "B": [2, 3], "C": [0, 1]}),  # Unir: la primera de la lista queda encima
    ([("C", "join"), ("A", "merge"), ("B", "join")], {"C": [2, 3], "A": [2, 3], "B": [0, 1]}),
    ([("A", "merge"), ("X", "join")], {"A": [4, 5], "B": [2, 3], "C": [0, 1]}),  # la de arriba no se fusiona; clases nuevas, al final
])
def test_symbol_levels_order(dock, levels, expected):  # noqa: F811
    from owen.simbologia.core import drawing

    renderer = _roads()
    if levels is not None:
        levels = [{"key": f"str:{key}", "join": join} for key, join in levels]
    drawing.apply_drawing(renderer, {"symbol_levels": True, "levels": levels})
    assert renderer.usingSymbolLevels() and _passes(renderer) == expected
    assert not renderer.orderByEnabled()  # con un orden de entidades QGIS ignoraría las pasadas


def test_symbol_levels_panel(dock):  # noqa: F811
    layer = make_layer("LineString")
    dock.set_layer(layer)
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("unique_values"))
    dock.apply()
    panel = dock.drawing_panel
    names = [panel.levels_tree.topLevelItem(i).text(1) for i in range(panel.levels_tree.topLevelItemCount())]
    assert len(names) >= 2 and not panel.levels_body.isEnabled()
    panel.symbol_levels.click()
    assert panel.levels_body.isEnabled()
    panel.levels_tree.setCurrentItem(panel.levels_tree.topLevelItem(1))
    panel.move_level(-1)
    dock.apply()
    assert [panel.levels_tree.topLevelItem(i).text(1) for i in range(2)] == [names[1], names[0]]
    assert layer.renderer().usingSymbolLevels()
    dock.set_layer(None)
    dock.set_layer(layer)  # se conserva al volver a abrir la capa
    assert panel.symbol_levels.isChecked() and panel.levels_tree.topLevelItem(0).text(1) == names[1]
    panel.reset_levels.click()
    assert panel.levels_tree.topLevelItem(0).text(1) == names[0]


def test_symbol_levels_round_trip_lyrx(dock):  # noqa: F811
    from owen.simbologia.core import level_cim

    symbol = {"symbol": {"symbolLayers": [{"type": "CIMSolidStroke"}, {"type": "CIMSolidStroke"}]}}
    data = {"type": "CIMUniqueValueRenderer", "groups": [{"classes": [{"symbol": {"symbol": {"symbolLayers": [dict(x) for x in symbol["symbol"]["symbolLayers"]]}}}
                                                                     for _ in range(3)]}]}
    levels = [{"key": "str:C", "join": "join"}, {"key": "str:A", "join": "merge"}, {"key": "str:B", "join": "join"}]
    drawn = level_cim.to_cim(data, _roads(), {"symbol_levels": True, "levels": levels}, [])
    classes = data["groups"][0]["classes"]
    names = [[layer["name"] for layer in item["symbol"]["symbol"]["symbolLayers"]] for item in classes]
    assert names == [["Grupo_4", "Grupo_3"], ["Grupo_2", "Grupo_1"], ["Grupo_4", "Grupo_3"]]
    order = [item["symbolLayerName"] for item in drawn["symbolLayerDrawing"]["symbolLayers"]]
    assert order == ["Grupo_4", "Grupo_3", "Grupo_2", "Grupo_1"]
    back = level_cim.from_cim({"renderer": data, **drawn}, _roads(), [])
    assert {(item["key"]) for item in back[:2]} == {"str:A", "str:C"} and [item["join"] for item in back] == ["join", "merge", "join"]
    assert back[2]["key"] == "str:B"


def test_active_filter_combo(dock):  # noqa: F811
    dock.set_layer(make_layer("Polygon"))
    panel = dock.drawing_panel
    panel.filters_box.click()
    for name in ("a", "b"):
        panel.add_filter(name, '"pob" > 20')
    assert [panel.active_filter.itemText(i) for i in range(3)] == ["Por escala", "a", "b"] and panel.active_filter.currentIndex() == 0
    panel.active_filter.setCurrentIndex(2)
    assert [f["enabled"] for f in panel.config()["filters"]] == [False, True] and panel.active_filter.currentText() == "b"
    panel.active_filter.setCurrentIndex(0)
    assert [f["enabled"] for f in panel.config()["filters"]] == [True, True]


def test_variation_turns_on_with_a_field(dock):  # noqa: F811
    dock.set_layer(make_layer("Polygon"))
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("single_symbol"))
    vary = dock.vary_panel
    assert vary.config() == {}
    vary.transparency.field_widget.setField("pob")
    assert vary.groups["transparency"].isChecked() and "transparency" in vary.config()
    vary.transparency.field_widget.setField("")
    assert not vary.groups["transparency"].isChecked() and vary.config() == {}


def test_switch_shrinks_with_long_text(dock):  # noqa: F811
    """El texto de un interruptor no ensancha el panel con letras más grandes (falló en QGIS LTR en GitHub)."""
    switch = dock.drawing_panel.symbol_levels
    font = switch.font()
    font.setPointSize(font.pointSize() * 2)
    switch.setFont(font)
    assert switch.sizeHint().width() > 360
    assert dock.drawing_panel.levels_page.minimumSizeHint().width() <= 360


# -- 0.45.0: los demás tipos, según las capturas de ArcGIS Pro 3.4 -----------------------

def subtabs(panel):
    from qgis.PyQt.QtWidgets import QTabWidget

    return [[tabs.tabText(i) for i in range(tabs.count())] for tabs in panel.findChildren(QTabWidget)]


@pytest.mark.parametrize("renderer_id, expected", [
    ("proportional_symbols", ["Clases", "Histograma"]),
    ("bivariate_colors", ["Histograma 1", "Histograma 2", "Leyenda"]),
])
def test_tabs_of_each_type(dock, renderer_id, expected):  # noqa: F811
    dock.set_layer(make_layer("Point"))
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData(renderer_id))
    assert expected in subtabs(dock.current_panel())


def test_raster_pages(dock, tmp_path):  # noqa: F811
    from conftest import make_raster

    dock.set_layer(make_raster(str(tmp_path / "r.tif"), 3))
    expected = {"raster_stretch": ["Estadísticas", "Máscara", "Histograma"], "raster_classify": ["Clases", "Máscara", "Histograma"],
                "raster_unique": ["Valores", "Máscara"], "raster_discrete": ["Colores", "Máscara"], "raster_hillshade": ["Sombreado", "Máscara"],
                "raster_rgb": ["Estadísticas", "Máscara"]}
    for renderer_id, tabs in expected.items():
        dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData(renderer_id))
        assert tabs in subtabs(dock.current_panel()), renderer_id
        assert dock.tabs.widget(0).minimumSizeHint().width() <= 360, renderer_id


def test_heatmap_method_and_quality(dock):  # noqa: F811
    layer = make_layer("Point")
    dock.set_layer(layer)
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("heatmap"))
    panel = dock.current_panel()
    assert panel.method.currentText() == "Dinámico" and panel.maximum.isHidden()
    panel.method.setCurrentIndex(1)
    panel.quality.setValue(1)
    assert not panel.maximum.isHidden() and panel.maximum.value() == 1
    dock.apply_timer.stop()
    dock.apply()
    assert (layer.renderer().maximumValue(), layer.renderer().renderQuality()) == (1, 1)
    dock.set_layer(layer)
    assert panel.method.currentText() == "Constante" and panel.quality.value() == 1
    panel.method.setCurrentIndex(0)
    assert panel.maximum.value() == 0


def test_ramp_histogram_moves_the_range(qgis_app):
    from owen.simbologia.ui.class_view import RampHistogram

    bar = RampHistogram()
    bar.set_range([1, 2, 3, 10], 2, 8, color="#ff0000")
    bar.resize(300, 400)
    assert [float(b) for b in bar._movable_breaks()] == [2, 8]
    assert not bar.grab().isNull()


def test_raster_values_with_one_color_are_explained(dock, tmp_path):  # noqa: F811
    """Con una tabla .vat.dbf de ArcGIS (Value y Count), QGIS pinta todos los valores iguales y pone la cuenta de etiqueta."""
    from qgis.core import QgsPalettedRasterRenderer
    from qgis.PyQt.QtGui import QColor

    from conftest import make_raster

    layer = make_raster(str(tmp_path / "r.tif"), 1)
    classes = [QgsPalettedRasterRenderer.Class(float(v), QColor("#35f095"), "256") for v in range(3)]
    layer.setRenderer(QgsPalettedRasterRenderer(layer.dataProvider(), 1, classes))
    dock.set_layer(layer)
    panel = dock.current_panel()
    assert panel.renderer_id == "raster_unique" and "mismo color" in panel.summary.text()


def test_symbol_buttons_leave_no_stale_symbols(dock):  # noqa: F811
    """Un símbolo reemplazado no queda vivo en Python: su memoria la reutiliza otro y se confundían."""
    import gc

    from qgis.PyQt import sip
    from qgis.core import QgsSymbol
    from qgis.gui import QgsSymbolButton

    for geometry in ("Polygon", "Line", "Point"):
        dock.set_layer(make_layer(geometry if geometry != "Line" else "LineString"))
        for renderer_id in ("single_symbol", "graduated_colors", "charts", "proportional_symbols", "unclassed_colors"):
            index = dock.renderer_combo.findData(renderer_id)
            if index >= 0:
                dock.renderer_combo.setCurrentIndex(index)
                dock.apply_timer.stop()
                dock.apply()
    gc.collect()
    stale = [o for o in gc.get_objects() if isinstance(o, QgsSymbol) and not sip.isdeleted(o) and not sip.ispyowned(o)
             and any(isinstance(r, QgsSymbolButton) for r in gc.get_referrers(o))]
    assert not stale


# -- 0.48.0: aspecto de ArcGIS Pro --------------------------------------------------------

def test_theme_follows_qgis_and_icons_exist(qgis_app):
    import os
    import re

    from qgis.PyQt.QtGui import QColor, QPalette

    from owen.simbologia.ui import theme

    for color, expected in (("#1e1e1e", theme.DARK), ("#f0f0f0", theme.LIGHT)):
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Window, QColor(color))
        assert theme.colors(palette) is expected
        for path in re.findall(r'url\("([^"]+)"\)', theme.sheet(expected)):
            assert os.path.exists(path), path
    for name in [*theme.OWN.values(), "simbologia", "variar", "capas", "filtro", "avanzado", "engrane", "info", "expresion"]:
        assert not theme.icon(name).pixmap(16, 16).isNull(), name


def test_panel_only_styles_itself(dock, qgis_app):  # noqa: F811
    assert dock.styleSheet() and not qgis_app.styleSheet()
    dock.set_layer(make_layer("Polygon"))
    assert dock.titleBarWidget().label.text() == dock.windowTitle()


def test_symbol_button_is_a_small_swatch(dock):  # noqa: F811
    dock.set_layer(make_layer("Polygon"))
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("single_symbol"))
    panel = dock.current_panel()
    assert panel.symbol_button.maximumWidth() <= 60
    panel.description_text.setText("una\ndos")
    assert panel._legend()["description"] == "una\ndos"


def test_split_rows_are_not_clipped(dock):  # noqa: F811
    """Si una etiqueta pasa arriba de su campo, la parte de arriba de la división crece en vez de encimar filas."""
    dock.set_layer(make_layer("Point"))
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("proportional_symbols"))
    top = dock.current_panel().splitter.widget(0)
    top.resize(170, 100)
    top._fit()  # sin mostrarse, Qt no entrega el cambio de tamaño
    assert top.minimumHeight() >= top.layout().minimumHeightForWidth(170)


def test_optional_band(dock, tmp_path):  # noqa: F811
    from conftest import make_raster

    for bands in (1, 3):
        dock.set_layer(make_raster(str(tmp_path / f"b{bands}.tif"), bands))
        dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("raster_discrete"))
        assert dock.current_panel().band.isHidden() == (bands == 1)
