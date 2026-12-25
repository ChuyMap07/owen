"""Halo de los símbolos de punto: el borde de relleno que ArcGIS Pro dibuja detrás del símbolo.

Usa el que trae QGIS desde la 3.40 (``QgsSymbolBufferSettings``); en versiones anteriores no hay equivalente.
"""

from qgis.core import QgsFillSymbol, QgsMarkerSymbol
from ..i18n import tr

DEFAULT_SIZE = 1.0  # puntos, como en ArcGIS Pro
NEEDS = tr("Necesita QGIS 3.40 o posterior")


def available():
    return hasattr(QgsMarkerSymbol, "setBufferSettings")


def default_fill():
    return QgsFillSymbol.createSimple({"color": "#ffffff", "outline_style": "no"})


def read(symbol):
    """``(símbolo de relleno, tamaño, unidad)``, o ``None`` si el símbolo no tiene halo."""
    settings = symbol.bufferSettings() if available() else None
    if settings is None or not settings.enabled():
        return None
    fill = settings.fillSymbol()
    return fill.clone() if fill is not None else default_fill(), settings.size(), settings.sizeUnit()


def write(symbol, fill, size, unit):
    """Pone el halo en ``symbol``; con ``fill=None`` lo quita."""
    from qgis.core import QgsSymbolBufferSettings

    if fill is None:
        symbol.setBufferSettings(None)
        return
    settings = QgsSymbolBufferSettings()
    settings.setEnabled(True)
    settings.setSize(float(size))
    settings.setSizeUnit(unit)
    settings.setFillSymbol(fill.clone())
    symbol.setBufferSettings(settings)
