"""Fase 9: imágenes externas (archivo, file:// y URL) y tinte en símbolos importados de ArcGIS."""

import pytest

from conftest import HAS_QGIS

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def red_png(path):
    from qgis.PyQt.QtGui import QColor, QImage

    image = QImage(4, 4, QImage.Format.Format_ARGB32)
    image.fill(QColor("#ffffff"))
    assert image.save(str(path), "PNG")
    return str(path)


def stroke(url, **extra):
    return {"type": "CIMLineSymbol", "symbolLayers": [dict({"type": "CIMPictureStroke", "url": url, "width": 5}, **extra)]}


def test_local_file_and_file_url(qgis_app, tmp_path):
    from owen.simbologia.core import cim

    path = red_png(tmp_path / "trazo.png")
    from qgis.PyQt.QtCore import QUrl

    for url in (path, QUrl.fromLocalFile(path).toString()):
        notes = []
        symbol = cim.convert_symbol(stroke(url), notes)
        layer = symbol.symbolLayer(0)
        assert type(layer).__name__ == "QgsRasterLineSymbolLayer", notes
        assert layer.path().endswith("trazo.png")
        assert notes == []
    notes = []
    fill = cim.convert_symbol({"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMPictureFill", "url": path, "height": 8}]}, notes)
    assert type(fill.symbolLayer(0)).__name__ == "QgsRasterFillSymbolLayer" and notes == []


def test_url_download_failure_is_reported(qgis_app, monkeypatch):
    from owen.simbologia.core import cim

    def fail(url):
        raise OSError("sin conexión")

    monkeypatch.setattr(cim, "download_image", fail)
    notes = []
    symbol = cim.convert_symbol(stroke("https://ejemplo.invalid/a.png", color={"type": "CIMRGBColor", "values": [0, 0, 0, 100]}), notes)
    assert type(symbol.symbolLayer(0)).__name__ == "QgsSimpleLineSymbolLayer"
    assert any("no se pudo descargar" in n and "sin conexión" in n for n in notes)


def test_url_download_uses_cache(qgis_app, tmp_path, monkeypatch):
    from owen.simbologia.core import cim

    monkeypatch.setattr(cim, "image_cache_dir", lambda: str(tmp_path))
    path = red_png(tmp_path / "x.png")
    monkeypatch.setattr(cim, "download_image", lambda url: path)
    notes = []
    symbol = cim.convert_symbol(stroke("https://ejemplo.invalid/a.png"), notes)
    assert symbol.symbolLayer(0).path() == path and notes == []


def test_missing_file_is_reported(qgis_app):
    from owen.simbologia.core import cim

    notes = []
    cim.convert_symbol(stroke("C:/no/existe.png", color={"type": "CIMRGBColor", "values": [0, 0, 0, 100]}), notes)
    assert any("no se encontró el archivo" in n for n in notes)


def test_tint_multiplies_colors(qgis_app, tmp_path, monkeypatch):
    from qgis.PyQt.QtGui import QColor, QImage
    from owen.simbologia.core import cim

    monkeypatch.setattr(cim, "image_cache_dir", lambda: str(tmp_path))
    path = red_png(tmp_path / "blanco.png")
    notes = []
    symbol = cim.convert_symbol(stroke(path, tintColor={"type": "CIMRGBColor", "values": [255, 0, 0, 100]}), notes)
    tinted = symbol.symbolLayer(0).path()
    assert tinted != path and tinted.startswith(str(tmp_path))
    assert QColor.fromRgba(QImage(tinted).pixel(1, 1)).name() == "#ff0000"
    assert any("tinte de imagen aproximado" in n for n in notes)
