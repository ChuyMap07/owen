"""Fase 7: copiar simbología entre capas, deshacer y restablecer."""

import pytest

from conftest import HAS_QGIS, make_layer, make_raster

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def categorized(layer, field="tipo"):
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core import renderers

    base = renderers.default_symbol(layer)
    classes = [
        {"values": ["A"], "symbol": renderers.colored(base, QColor("#ff0000")), "label": "A"},
        {"values": ["B"], "symbol": renderers.colored(base, QColor("#0000ff")), "label": "B"},
    ]
    layer.setRenderer(renderers.build_unique_values(field, classes))


def other_layer(geometry="Polygon", rename=None):
    """Misma capa de prueba con un campo con otro nombre (``tipo`` → ``categoria``)."""
    from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer

    names = {"tipo": rename or "tipo"}
    layer = QgsVectorLayer(
        f"{geometry}?crs=EPSG:4326&field=id:integer&field={names['tipo']}:string&field=pob:double", "otra", "memory"
    )
    feature = QgsFeature(layer.fields())
    feature.setAttributes([1, "A", 10.0])
    feature.setGeometry(QgsGeometry.fromWkt("POLYGON((0 0,1 0,1 1,0 1,0 0))") if geometry == "Polygon" else QgsGeometry.fromWkt("POINT(0 0)"))
    layer.dataProvider().addFeatures([feature])
    return layer


def test_used_fields_and_missing(qgis_app):
    from owen.simbologia.core import transfer

    source = make_layer("Polygon")
    categorized(source)
    assert transfer.used_fields(source) == ["tipo"]
    target = other_layer(rename="categoria")
    assert transfer.missing_fields(source, target) == ["tipo"]
    assert transfer.missing_fields(source, other_layer()) == []


def test_transfer_same_fields(qgis_app):
    from owen.simbologia.core import transfer

    source, target = make_layer("Polygon"), other_layer()
    categorized(source)
    transfer.transfer_symbology(source, target)
    assert target.renderer().type() == "categorizedSymbol" and target.renderer().classAttribute() == "tipo"
    assert [c.label() for c in target.renderer().categories()] == ["A", "B"]


def test_transfer_with_field_mapping_updates_everything(qgis_app):
    from owen.simbologia.core import state, transfer
    from owen.simbologia.core.state import save_config

    source, target = make_layer("Polygon"), other_layer(rename="categoria")
    categorized(source)
    save_config(source, {"renderer": "unique_values", "fields": ["tipo"], "expression": None})
    with pytest.raises(ValueError, match="tipo"):
        transfer.transfer_symbology(source, target)  # falta la correspondencia
    transfer.transfer_symbology(source, target, {"tipo": "categoria"})
    assert target.renderer().classAttribute() == "categoria"
    assert state.load_config(target)["fields"] == ["categoria"]  # la configuración del plugin también


def test_remap_covers_expressions_labels_and_properties(qgis_app):
    from qgis.core import QgsFillSymbol, QgsProperty, QgsSingleSymbolRenderer, QgsPalLayerSettings, QgsVectorLayerSimpleLabeling
    from owen.simbologia.core import transfer

    source, target = make_layer("Polygon"), other_layer(rename="categoria")
    symbol = QgsFillSymbol.createSimple({"color": "#00ff00"})
    symbol.setDataDefinedProperty(
        __import__("owen.simbologia.compat", fromlist=["x"]).symbol_property("Opacity"), QgsProperty.fromExpression('if("tipo"=\'A\', 100, 20)')
    )
    source.setRenderer(QgsSingleSymbolRenderer(symbol))
    settings = QgsPalLayerSettings()
    settings.fieldName = "tipo"
    source.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    source.setLabelsEnabled(True)
    assert transfer.used_fields(source) == ["tipo"]
    transfer.transfer_symbology(source, target, {"tipo": "categoria"})
    prop = target.renderer().symbol().dataDefinedProperties().property(
        __import__("owen.simbologia.compat", fromlist=["x"]).symbol_property("Opacity")
    )
    assert prop.expressionString() == "if(\"categoria\"='A', 100, 20)"
    assert target.labeling().settings().fieldName == "categoria" and target.labelsEnabled()


def test_transfer_validation(qgis_app, tmp_path):
    from owen.simbologia.core import transfer

    polygons, points = make_layer("Polygon"), make_layer("Point")
    with pytest.raises(ValueError, match="geometría"):
        transfer.transfer_symbology(polygons, points)
    raster = make_raster(tmp_path / "r.tif")
    with pytest.raises(ValueError, match="ráster"):
        transfer.transfer_symbology(polygons, raster)
    names = [layer.name() for layer in transfer.compatible_layers(polygons, [polygons, points, other_layer(), raster])]
    assert names == ["otra"]


def test_transfer_raster_symbology(qgis_app, tmp_path):
    from owen.simbologia.core import raster as rr
    from owen.simbologia.core import transfer

    source, target = make_raster(tmp_path / "a.tif", 3), make_raster(tmp_path / "b.tif", 3)
    source.setRenderer(rr.build_hillshade(source, 1, 200, 30, 2))
    transfer.transfer_symbology(source, target)
    assert target.renderer().type() == "hillshade" and target.renderer().azimuth() == 200


def test_history_undo_and_reset(qgis_app):
    from owen.simbologia.core import transfer

    layer = make_layer("Polygon")
    history = transfer.StyleHistory()
    history.remember_baseline(layer)
    original = layer.renderer().type()
    assert not history.can_undo(layer) and not history.can_reset(layer)
    history.push(layer)
    categorized(layer)
    history.push(layer)
    assert history.can_undo(layer) and history.can_reset(layer)
    history.undo(layer)
    assert layer.renderer().type() == "categorizedSymbol"  # volvió al estado anterior al último push
    history.reset(layer)
    assert layer.renderer().type() == original and not history.can_undo(layer)
    with pytest.raises(ValueError):
        history.undo(layer)
