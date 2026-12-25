"""Modelos, edificios y flechas de norte de la galería: conversión, medidas y paso al panel 3D. Todo con datos propios."""

import base64
import json
import os
import sqlite3
import struct
import zlib

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def image(width=64, height=64, half=True):
    """PNG con la mitad izquierda verde y la otra transparente (o blanca)."""
    from qgis.PyQt.QtCore import QBuffer, QByteArray, QIODevice
    from qgis.PyQt.QtGui import QColor, QImage, QPainter

    picture = QImage(width, height, QImage.Format.Format_ARGB32)
    picture.fill(QColor(0, 0, 0, 0) if half else QColor("white"))
    painter = QPainter(picture)
    painter.fillRect(0, 0, width // 2, height, QColor(0, 200, 0))
    painter.end()
    content = QByteArray()
    buffer = QBuffer(content)
    buffer.open(getattr(QIODevice, "OpenModeFlag", QIODevice).WriteOnly)
    picture.save(buffer, "PNG")
    return bytes(content)


def glb(textured=True):
    """Un letrero de 2 × 4 × 0 (un cuadro de 2 × 2 al doble de alto) con imagen recortada, o rojo oscuro liso."""
    pieces = [struct.pack("<12f", 0, 0, 0, 2, 0, 0, 2, 2, 0, 0, 2, 0), struct.pack("<8f", 0, 1, 1, 1, 1, 0, 0, 0), struct.pack("<6H", 0, 1, 2, 0, 2, 3), image()]
    views, binary = [], b""
    for piece in pieces:
        views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(piece)})
        binary += piece + b"\0" * (-len(piece) % 4)
    material = {"alphaMode": "MASK", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}} if textured else {
        "extras": {"ESRI_externalColorMixMode": "tint"}, "pbrMetallicRoughness": {"baseColorFactor": [0.5, 0, 0, 1]}}
    document = {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "buffers": [{"byteLength": len(binary)}], "bufferViews": views,
        "nodes": [{"mesh": 0, "scale": [1, 2, 1]}], "materials": [material], "textures": [{"source": 0}],
        "images": [{"bufferView": 3, "mimeType": "image/png"}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2, "material": 0}]}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3", "min": [0, 0, 0], "max": [2, 2, 0]},
                      {"bufferView": 1, "componentType": 5126, "count": 4, "type": "VEC2"},
                      {"bufferView": 2, "componentType": 5123, "count": 6, "type": "SCALAR"}]}
    text = json.dumps(document).encode()
    text += b" " * (-len(text) % 4)
    return (b"glTF" + struct.pack("<II", 2, 28 + len(text) + len(binary)) + struct.pack("<II", len(text), 0x4E4F534A) + text
            + struct.pack("<II", len(binary), 0x004E4942) + binary)


def model(uri="aa", **more):
    return {"type": "CIMPointSymbol", "symbolLayers": [{
        "type": "CIMglTFMarker3D", "size": 8, "width": 4, "depth": 4, "modelURI": f"STYLEPATH={uri}",
        "thumbnail": "data:image/png;base64," + base64.b64encode(image()).decode(), **more}]}


def rules(name):
    return {"type": "CIMPolygonSymbol", "symbolLayers": [{
        "type": "CIMProceduralSymbolLayer", "rulePackageName": name, "rulePackage": "data:application/octet-stream;base64," + base64.b64encode(b"7z propio").decode()}]}


ROWS = [
    ("Letrero_Calle_3", model(useAnchorPoint=True, anchorPoint={"x": 0, "y": 0, "z": -0.5}, anchorPointUnits="Relative")),
    ("Reservado_Calle_3", model(isRestricted=True)),
    ("Perdido_Calle_3", model("zz")),
    ("Bloques_Edificio_5", rules("Stacked Vertical Blocks")),
    ("Jaula_Edificio_5", rules("Parcel Cage")),
    ("Fachada_Edificio_5", rules("International Building")),
    ("Otro_Edificio_5", rules("Reglas desconocidas")),
]


@pytest.fixture
def library(qgis_app, tmp_path):
    from owen.simbologia.core import arcgis_gallery

    source = str(tmp_path / "Styles.stylx")
    connection = sqlite3.connect(source)
    connection.execute("CREATE TABLE DATA (ID INTEGER PRIMARY KEY, CONTENT BLOB, SIZE INTEGER, KEY TEXT)")
    connection.execute("CREATE TABLE BINARIES (ID INTEGER PRIMARY KEY, MD5 STRING UNIQUE, CLASS INTEGER, CONTENT BLOB, SIZE INTEGER)")
    for key, data in ROWS:
        connection.execute("INSERT INTO DATA (KEY, CONTENT) VALUES (?, ?)", (key, zlib.compress(json.dumps(data).encode())))
    connection.execute("INSERT INTO BINARIES (MD5, CONTENT) VALUES ('aa', ?)", (zlib.compress(glb()),))
    connection.commit()
    connection.close()
    target = str(tmp_path / "galeria.db")
    *_, report = arcgis_gallery.build(source, target)
    assert [name for name, _ in report["failed"]] == ["Otro"]
    yield arcgis_gallery.library(target)
    arcgis_gallery.close_library()


def test_model_is_cut_and_measured(qgis_app, tmp_path):
    from qgis.PyQt.QtGui import QColor, QImage
    from owen.simbologia.core import gltf_model

    assert gltf_model.bounds(gltf_model.read(glb())[0]) == ([0, 0, 0], [2, 4, 0])
    path = gltf_model.write_obj(glb(), str(tmp_path / "nuevo" / "a.obj"))
    rows = [line.split() for line in open(path, encoding="utf-8")]
    places = [[float(v) for v in row[1:]] for row in rows if row[0] == "v"]
    # Queda la mitad que se ve, con el doble de alto del nodo; la transparente se recorta.
    assert max(p[0] for p in places) == pytest.approx(1, abs=0.15) and max(p[1] for p in places) == 4
    assert QImage(str(tmp_path / "nuevo" / "a_0.png")).pixelColor(3, 3).getRgb()[:3] == (0, 200, 0)
    # El matiz multiplica el color, que en los modelos de ArcGIS ya está en sRGB.
    gltf_model.write_obj(glb(textured=False), str(tmp_path / "b.obj"), QColor(128, 255, 255))
    assert "Kd 0.2510 0.0000 0.0000" in (tmp_path / "b.mtl").read_text()
    with pytest.raises(gltf_model.ModelError):
        gltf_model.read(b"otra cosa")


def test_models_of_the_library(library):
    from owen.simbologia.core.arcgis_3d import Gallery3DError

    found = library.symbol_3d("Letrero")["model"]
    assert os.path.isfile(found["model"]) and found["scale"] == [2, 2, 2]  # el fondo no mide nada: sigue al ancho
    assert found["origin"] == [1, 0, 0]  # al centro y abajo
    with pytest.raises(Gallery3DError, match="restringido"):
        library.symbol_3d("Reservado")
    with pytest.raises(Gallery3DError, match="actualiza"):
        library.symbol_3d("Perdido")
    assert library.symbol("Reservado").symbolLayer(0).layerType() == "RasterMarker"


def test_buildings_of_the_library(library, monkeypatch):
    from qgis.PyQt.QtGui import QImage
    from owen.simbologia.core import arcgis_3d

    assert library.symbol("Bloques").color().name() == "#cccccc"
    blocks = library.symbol_3d("Bloques")["parts"]
    assert max(p["base"] + p["height"] for p in blocks) == 40 and [p["faces"] for p in blocks] == ["walls", "walls", "roof"]
    cage = library.symbol_3d("Jaula")["parts"]
    assert len(cage) == 5 and cage[4]["base"] == 40 and all(p["opacity"] == 0 and p["edges"] for p in cage)
    # Si el paquete no se puede abrir, colores lisos y se avisa.
    plain = library.symbol_3d("Fachada")
    assert not any("texture" in p for p in plain["parts"]) and any("colores lisos" in note for note in plain["notes"])
    seen = []

    def reader(content, names):
        seen.append(content)
        return {name: image(half=False) for name in names}

    monkeypatch.setattr(arcgis_3d, "read_package", reader)
    wall = library.symbol_3d("Fachada")["parts"][0]
    picture = QImage(wall["texture"])
    assert seen == [b"7z propio"] and wall["texture_size"] == 15 and (picture.width(), picture.height()) != (256, 256)
    library.symbol_3d("Fachada")
    assert len(seen) == 1  # la segunda vez ya está armada


def test_gallery_to_3d_panel(library):
    pytest.importorskip("qgis._3d")
    from qgis.core import QgsSingleSymbolRenderer
    from owen.simbologia.simbologia_3d import engine
    from owen.simbologia.simbologia_3d.panel import Symbology3DPanel

    layer, symbol = make_layer("Point"), library.symbol("Letrero")
    layer.setRenderer(QgsSingleSymbolRenderer(symbol.clone()))
    panel = Symbology3DPanel()
    failures = []
    panel.failed.connect(failures.append)
    panel.set_layer(layer)
    assert panel.use_gallery(symbol, library.symbol_3d("Letrero")) and failures == []
    shown = layer.renderer3D().symbol()
    assert shown.shapeProperties()["model"].endswith("aa.obj") and shown.shapeProperties()["overwriteMaterial"] is False
    assert engine.load_options(layer)["models"][engine.model_key(symbol)]["scale"] == [2, 2, 2]
    # Un símbolo sin modelo queda con su imagen; al volver a la capa se conserva lo elegido.
    layer.setRenderer(QgsSingleSymbolRenderer(library.symbol("Reservado").clone()))
    symbol_2d = library.symbol("Bloques")
    other = make_layer("Polygon")
    other.setRenderer(QgsSingleSymbolRenderer(symbol_2d.clone()))
    panel.set_layer(other)
    assert panel.options()["models"] == {} and panel.use_gallery(symbol_2d, library.symbol_3d("Bloques")) and failures == []
    rules_3d = other.renderer3D().rootRule().children()
    assert len(rules_3d) == 3
    heights = [rule.symbol().dataDefinedProperties().property(engine._property_key("ExtrusionHeight")).expressionString() for rule in rules_3d]
    assert heights == ["20.0", "20.0", "40.0"]
    # Con una expresión, los pisos se estiran en proporción.
    engine.apply_to_layer(other, {**panel.options(), "expression": "pob"})
    first = other.renderer3D().rootRule().children()[0].symbol().dataDefinedProperties()
    assert "0.5" in first.property(engine._property_key("ExtrusionHeight")).expressionString()


def test_gallery_panel_sends_3d(library, qgis_app, tmp_path):
    from qgis.core import QgsStyle
    from qgis.gui import QgsSymbolButton
    from owen.simbologia.ui.panel_gallery import GalleryPanel
    from owen.simbologia.ui.widgets import symbol_type

    panel = GalleryPanel(style=QgsStyle(), library_path=str(tmp_path / "galeria.db"))
    button = QgsSymbolButton()
    button.setSymbolType(symbol_type("point"))
    panel.set_target(button, "prueba")
    sent = []
    panel.apply_3d = lambda symbol, found: sent.append(found) or True
    for name in ("Letrero", "Reservado"):
        panel._select(name)
        panel.apply_selected()
        assert ("restringido" in panel.notice.text()) == (name == "Reservado")
    assert len(sent) == 1 and "model" in sent[0]
    panel.apply_3d = None
    panel._select("Letrero")
    panel.apply_selected()
    assert "no tiene vista 3D" in panel.notice.text()


def test_texture_that_qgis_cannot_draw_is_reported(qgis_app, tmp_path):
    pytest.importorskip("qgis._3d")
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.simbologia_3d import engine

    for side in (256, 300):
        notes, path = [], tmp_path / f"{side}.png"
        path.write_bytes(image(side, side))
        engine.build_material({**engine.DEFAULTS, "material": "texture", "texture": str(path)}, QColor("red"), notes)
        assert bool(notes) == (side == 256)


# -- Flechas de norte ------------------------------------------------------------------------

def test_magnetic_declination():
    from owen.simbologia.core import magnetic

    # Valores de prueba publicados con el WMM2025 (altura 0): lat 80, lon 0 y lat 0, lon 120, año 2025.0.
    assert magnetic.declination(0, 80, 2025.0) == pytest.approx(1.28, abs=0.05)
    assert magnetic.declination(120, 0, 2025.0) == pytest.approx(-0.16, abs=0.05)


@pytest.mark.parametrize("data", [
    {"type": "CIMTopoNorthArrow", "productSpecification": "TLM"}, {"type": "CIMTopoNorthArrow", "productSpecification": "ICM"},
    {"type": "CIMTopoNorthArrow", "productSpecification": "USTOPO"}, {"type": "CIMTopoCompassRose"}, {"type": "CIMAviationNorthArrow"}])
def test_north_arrow_uses_the_place(qgis_app, data):
    from qgis.core import QgsCoordinateReferenceSystem, QgsPointXY
    from owen.simbologia.core import arcgis_import, cim, north_arrows
    from test_arcgis_gallery import text_symbol
    from test_phase5_arcgis import DASHED_LINE

    place = north_arrows.Place.at(QgsPointXY(360000, 2850000), QgsCoordinateReferenceSystem("EPSG:32614"))
    assert abs(place.convergence) == pytest.approx(0.6, abs=0.05) and 3 < place.declination < 5 and "°" in place.text()
    assert arcgis_import._other_kind(data) == "point"
    data = {**data, "textSymbol": text_symbol(), "lineSymbol": DASHED_LINE, "magneticNorthPositiveSymbol": DASHED_LINE, "magneticNorthNegativeSymbol": DASHED_LINE}
    data.update({key: {"enableArrow": True, "lineSymbol": DASHED_LINE} for key in ("trueNorthArrow", "magneticNorthArrow")})
    drawn = [north_arrows.symbol(data, north_arrows.Place(angle, 0.6, place.day, 0.1, "14")) for angle in (4, -9)]
    assert drawn[0] != drawn[1]  # la declinación cambia el dibujo
    notes = []
    assert cim.convert_symbol(drawn[0], notes).symbolLayerCount() == 1
