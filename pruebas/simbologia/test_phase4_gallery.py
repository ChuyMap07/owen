"""Fase 4: galería de símbolos."""

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


@pytest.fixture
def style(qgis_app):
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol, QgsStyle

    style = QgsStyle()
    style.createMemoryDatabase()
    marker = QgsMarkerSymbol.createSimple({"color": "#ff0000"})
    style.addSymbol("círculo rojo", marker, True)
    style.addSymbol("línea azul", QgsLineSymbol.createSimple({"color": "#0000ff"}), True)
    fill = QgsFillSymbol.createSimple({"color": "#00ff00"})
    style.addSymbol("relleno verde", fill, True)
    style.addSymbol("relleno agua", QgsFillSymbol.createSimple({"color": QColor("#3399ff").name()}), True)
    tag = style.addTag("Hidrografía")
    style.tagSymbol(style.SymbolEntity if hasattr(style, "SymbolEntity") else 0, "relleno agua", ["Hidrografía"])
    style.addFavorite(style.SymbolEntity, "relleno verde")
    assert tag
    return style


@pytest.fixture
def dock(qgis_app, style):
    from owen.simbologia.ui.dock import SymbologyDock
    from owen.simbologia.ui.panel_gallery import GalleryPanel

    widget = SymbologyDock(None)
    # Galería con un estilo de prueba en memoria (no se toca el estilo del usuario).
    widget.gallery_panel = GalleryPanel(style)
    yield widget
    widget.deleteLater()


def choose(dock, renderer_id):
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData(renderer_id))
    dock.apply_timer.stop()
    dock.apply()
    return dock.current_panel()


def names(gallery):
    return [gallery.list.item(i).data(256) for i in range(gallery.list.count())]


def test_gallery_filters_by_geometry_search_and_group(dock):
    dock.set_layer(make_layer("Polygon"))
    choose(dock, "single_symbol")
    gallery = dock.gallery_panel
    assert names(gallery) == ["relleno verde", "relleno agua"]
    gallery.search.setText("agua")
    assert names(gallery) == ["relleno agua"]
    gallery.search.setText("hidro")  # también busca en etiquetas
    assert names(gallery) == ["relleno agua"]
    gallery.search.clear()
    gallery.group.setCurrentIndex(gallery.group.findData("__favorites__"))
    assert names(gallery) == ["relleno verde"]


def test_gallery_applies_to_single_symbol(dock):
    layer = make_layer("Point")
    dock.set_layer(layer)
    choose(dock, "single_symbol")
    gallery = dock.gallery_panel
    assert names(gallery) == ["círculo rojo"]
    gallery.list.setCurrentRow(0)
    gallery.apply_selected()
    dock.apply_timer.stop()
    dock.apply()
    assert layer.renderer().symbol().color().name() == "#ff0000"


def test_gallery_applies_template_to_graduated(dock):
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    choose(dock, "graduated_colors")
    gallery = dock.gallery_panel
    assert "plantilla" in gallery.notice.text()
    before = [r.symbol().color().name() for r in layer.renderer().ranges()]
    gallery.list.setCurrentRow(0)
    gallery.apply_selected()
    dock.apply_timer.stop()
    dock.apply()
    # La plantilla cambia, pero los colores siguen viniendo de la rampa.
    assert [r.symbol().color().name() for r in layer.renderer().ranges()] == before


def test_gallery_favorite_and_save(dock, style):
    dock.set_layer(make_layer("Polygon"))
    choose(dock, "single_symbol")
    gallery = dock.gallery_panel
    gallery.list.setCurrentRow(1)  # relleno agua (los favoritos van primero)
    gallery.toggle_favorite()
    assert "relleno agua" in style.symbolsOfFavorite(style.SymbolEntity)
    saved = gallery.save_current("Mi relleno", favorite=True)
    assert saved in style.symbolNames() and saved in style.symbolsOfFavorite(style.SymbolEntity)
    with pytest.raises(ValueError):
        gallery.save_current("Mi relleno")
    with pytest.raises(ValueError):
        gallery.save_current("   ")


def test_gallery_disabled_for_heatmap_and_raster(dock, tmp_path):
    from conftest import make_raster

    dock.set_layer(make_layer("Point"))
    choose(dock, "heatmap")
    assert not dock.gallery_panel.list.isEnabled()
    dock.set_layer(make_raster(tmp_path / "r.tif"))
    assert not dock.tool_actions["gallery"].isVisible()
