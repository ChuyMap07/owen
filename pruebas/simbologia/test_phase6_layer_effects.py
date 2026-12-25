"""Efectos de capa de ArcGIS Pro."""

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def test_effect_values(qgis_app):
    from owen.simbologia.core import layer_effects as le

    notes = []
    assert le.build_effect({"type": "CIMBrightnessEffect", "strength": 150}, notes).brightness() == 128
    assert le.build_effect({"type": "CIMContrastEffect", "strength": 80}).contrast() == -20
    assert le.build_effect({"type": "CIMSaturateEffect", "strength": 130}).saturation() == 30
    assert le.build_effect({"type": "CIMBlurEffect", "blurRadius": 4}).blurLevel() == 4
    shadow = le.build_effect({"type": "CIMDropShadowEffect", "xOffset": 3, "yOffset": -4, "shadowRadius": 2})
    assert shadow.offsetDistance() == 5 and shadow.blurLevel() == 2
    assert le.build_effect({"type": "CIMSepiaEffect", "strength": 60}).colorizeStrength() == 60
    assert abs(le.build_effect({"type": "CIMTransparencyEffect", "strength": 25}).opacity() - 0.75) < 1e-9
    assert le.build_effect({"type": "CIMInvertEffect", "strength": 100}, notes) is None and not notes  # lo aplica composite
    assert le.build_effect({"type": "CIMFooEffect"}, notes) is None and notes


def test_apply_to_renderer_and_dock_persistence(qgis_app):
    from owen.simbologia.core import layer_effects as le
    from owen.simbologia.core.state import load_config
    from owen.simbologia.ui.dock import SymbologyDock

    layer = make_layer("Point")
    le.apply_layer_effects(layer.renderer(), [{"type": "CIMBlurEffect", "blurRadius": 3}])
    assert layer.renderer().paintEffect().effectList().__len__() == 1
    le.apply_layer_effects(layer.renderer(), [])
    assert layer.renderer().paintEffect() is None or layer.renderer().paintEffect().effectList().__len__() == 0

    dock = SymbologyDock(None)
    layer = make_layer("Point")
    dock.set_layer(layer)
    dock.layer_effects_panel.set_effects([{"type": "CIMBrightnessEffect", "strength": 150}])
    dock.apply()
    assert layer.renderer().paintEffect().effectList().__len__() == 1
    assert load_config(layer)["layer_effects"][0]["type"] == "CIMBrightnessEffect"
    dock.set_layer(None)
    dock.set_layer(layer)
    assert dock.layer_effects_panel.effects()[0]["strength"] == 150
    dock.clear_layer_effects()
    assert layer.renderer().paintEffect() is None or layer.renderer().paintEffect().effectList().__len__() == 0
    dock.deleteLater()


def test_layer_effects_from_real_arcgis_cim_structure(qgis_app, tmp_path):
    """Estructura leída del CIM de ArcGIS Pro: ``layerEffects = [{effects: [...]}]`` con ``enableLayerEffects``."""
    import json
    from owen.simbologia.core import arcgis_import
    from owen.simbologia.core.state import load_config
    from owen.simbologia.ui.dock import SymbologyDock

    effects = [
        {"type": "CIMDropShadowEffect", "enabled": True, "xOffset": 3, "yOffset": -4, "shadowRadius": 2, "color": {"type": "CIMRGBColor", "values": [10, 20, 30, 100]}},
        {"type": "CIMBlurEffect", "enabled": True, "blurRadius": 4},
        {"type": "CIMBrightnessEffect", "enabled": False, "strength": 150},
        {"type": "CIMGrayScaleEffect", "enabled": True, "strength": 60},
    ]
    point = {"type": "CIMSymbolReference", "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [
        {"type": "CIMSolidFill", "enable": True, "color": {"type": "CIMRGBColor", "values": [9, 9, 9, 100]}}]}}
    document = {"layerDefinitions": [{"renderer": {"type": "CIMSimpleRenderer", "symbol": point},
                                      "enableLayerEffects": True, "layerEffectsMode": "Layer", "layerEffects": [{"effects": effects}]}]}
    path = tmp_path / "e.lyrx"
    path.write_text(json.dumps(document), encoding="utf-8")
    assert [e["type"] for e in arcgis_import.layer_effects_from_lyrx(str(path))] == ["CIMDropShadowEffect", "CIMBlurEffect", "CIMGrayScaleEffect"]
    document["layerDefinitions"][0]["enableLayerEffects"] = False
    path.write_text(json.dumps(document), encoding="utf-8")
    assert arcgis_import.layer_effects_from_lyrx(str(path)) == []

    document["layerDefinitions"][0]["enableLayerEffects"] = True
    path.write_text(json.dumps(document), encoding="utf-8")
    layer = make_layer("Polygon")
    dock = SymbologyDock(None)
    dock.set_layer(layer)
    assert dock.apply_lyrx(str(path))
    assert layer.renderer().paintEffect().effectList().__len__() == 3
    assert [e["type"] for e in load_config(layer)["layer_effects"]][0] == "CIMDropShadowEffect"
    dock.deleteLater()
