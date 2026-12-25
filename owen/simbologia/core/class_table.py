"""Operaciones de la tabla de clases de Valores únicos (menú "Más" de ArcGIS Pro).

Cada clase es un dict ``{"values", "symbol", "label", "count", "visible", "custom_label", "heading"}``.

**Encabezados.** El renderizador categorizado de QGIS no tiene grupos. Un encabezado se guarda
como una categoría nativa cuyo valor no puede coincidir con ningún dato (:data:`HEADING_PREFIX`),
con el símbolo apagado: así la leyenda de QGIS muestra el título aunque el plugin no esté.
"""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from ..i18n import tr

HEADING_PREFIX = "\u2063simbologia_avanzada:encabezado:"

FILL, OUTLINE, FILL_OUTLINE = "Fill", "Outline", "FillOutline"  # nombres de PolygonSymbolColorTarget (CIM)
COLOR_TARGETS = {FILL: tr("Relleno"), OUTLINE: tr("Contorno"), FILL_OUTLINE: tr("Relleno y contorno")}


# -- encabezados -------------------------------------------------------------------

def heading_value(index):
    return f"{HEADING_PREFIX}{index}"


def is_heading(value):
    return isinstance(value, str) and value.startswith(HEADING_PREFIX)


def heading_symbol(symbol):
    """Copia del símbolo que no dibuja nada en la leyenda."""
    result = symbol.clone()
    for index in range(result.symbolLayerCount()):
        result.symbolLayer(index).setEnabled(False)
    return result


def headings_of(entries):
    """Encabezados en su orden de aparición (sin el grupo sin encabezado)."""
    return list(dict.fromkeys(e["heading"] for e in entries if e.get("heading")))


def arrange(entries, headings=None):
    """Junta las clases de cada encabezado. Las que no tienen van primero: en una leyenda plana,
    puestas después parecerían del último encabezado."""
    order = {name: i for i, name in enumerate(headings if headings is not None else headings_of(entries), 1)}
    return sorted(entries, key=lambda e: order.get(e.get("heading") or "", 0))


def with_headings(entries):
    """Clases para :func:`renderers.build_unique_values`, con una categoría por encabezado."""
    result, current = [], ""
    for entry in entries:
        name = entry.get("heading") or ""
        if name and name != current:
            result.append(
                {
                    "values": [heading_value(len(result))],
                    "symbol": heading_symbol(entry["symbol"]),
                    "label": name,
                    "visible": True,
                }
            )
        current = name
        result.append(entry)
    return result


# -- orden -------------------------------------------------------------------------

def _natural(value):
    if value is None:
        return (2, 0, "")
    if isinstance(value, (int, float)):  # incluye bool
        return (0, value, "")
    text = str(value)
    try:
        return (0, float(text), text)
    except ValueError:
        return (1, 0, text.casefold())


SORT_KEYS = {
    "value": lambda e: _natural(e["values"][0] if e["values"] else None),
    "label": lambda e: _natural(e["label"]),
    "count": lambda e: (0, e["count"], ""),
}


def sort_entries(entries, key, descending=False):
    """Ordena dentro de cada encabezado. Los nulos quedan al final en los dos sentidos."""
    function = SORT_KEYS[key]
    last = [e for e in entries if function(e)[0] == 2]
    rest = [e for e in entries if function(e)[0] != 2]
    return arrange(sorted(rest, key=function, reverse=descending) + last, headings_of(entries))


def reverse_symbols(entries):
    """Invierte qué símbolo toca a cada clase, sin mover las clases."""
    symbols = [e["symbol"].clone() for e in reversed(entries)]
    for entry, symbol in zip(entries, symbols):
        entry["symbol"] = symbol


# -- color a relleno o contorno ----------------------------------------------------

def _is_line_layer(layer):
    from qgis.core import QgsLineSymbolLayer

    return isinstance(layer, QgsLineSymbolLayer)


def target_color(symbol, target=FILL):
    """Color actual de la parte que recibe el esquema de color."""
    if target == OUTLINE:
        for index in range(symbol.symbolLayerCount()):
            layer = symbol.symbolLayer(index)
            if hasattr(layer, "strokeStyle") and layer.strokeStyle() == Qt.PenStyle.NoPen:
                continue  # relleno sin borde: el contorno lo dibuja otra capa
            color = layer.color() if _is_line_layer(layer) else layer.strokeColor()
            if color.isValid():
                return QColor(color)
    return QColor(symbol.color())


def paint(symbol, color, target=FILL):
    """Copia del símbolo con ``color`` en el relleno, el contorno o ambos.

    ``target`` solo importa en polígonos. Como en ``QgsSymbol.setColor``, no se tocan las capas
    con el color bloqueado.
    """
    from qgis.core import QgsFillSymbol

    result = symbol.clone()
    if target == FILL or not isinstance(result, QgsFillSymbol):
        result.setColor(color)
        return result
    for index in range(result.symbolLayerCount()):
        layer = result.symbolLayer(index)
        if layer.isLocked():
            continue
        if _is_line_layer(layer):
            layer.setColor(color)
            continue
        if target == FILL_OUTLINE:
            layer.setColor(color)
        layer.setStrokeColor(color)
    return result
