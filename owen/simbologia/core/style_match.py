"""Igualar clases a los símbolos de un estilo ("Match Layer Symbology To A Style" de ArcGIS Pro).

Cada clase toma el símbolo cuyo nombre es igual a su valor, o a la descripción del valor si el campo
tiene un mapa de valores (el equivalente en QGIS de un dominio de valores codificados).
"""

import re

from qgis.core import QgsApplication, QgsStyle

# "Río (2)": sufijo que pone la importación de un .stylx cuando el nombre ya existe
# (en ArcGIS Pro un punto, una línea y un polígono pueden llamarse igual; en QGIS no).
_SUFFIX = re.compile(r"^(.*\S) \((\d+)\)$")


def symbol_entity():
    container = getattr(QgsStyle, "StyleEntity", None)
    return getattr(container, "SymbolEntity", None) or QgsStyle.SymbolEntity


def normalized(text):
    return " ".join(str(text).split()).casefold()


class StyleSymbols:
    """Busca símbolos por nombre y tipo. ``tag`` limita la búsqueda a una etiqueta del estilo."""

    def __init__(self, style, symbol_type, tag=""):
        self.style = style
        self.symbol_type = symbol_type
        if tag:
            names = style.symbolsWithTag(symbol_entity(), style.tagId(tag))
        else:
            names = style.symbolNames()
        self._exact = set(names)
        self._loose = {}
        for name in names:
            match = _SUFFIX.match(name)
            base, copy = (match[1], int(match[2])) if match else (name, 0)
            self._loose.setdefault(normalized(name), []).append((0, name))
            if copy:
                self._loose.setdefault(normalized(base), []).append((copy, name))

    def _candidates(self, text):
        if text in self._exact:
            yield text
        # Primero los que respetan mayúsculas; después, el número de copia menor.
        found = self._loose.get(normalized(text), [])
        yield from (name for _, name in sorted(found, key=lambda pair: (not pair[1].startswith(text), pair)))

    def find(self, texts):
        """Copia del primer símbolo del tipo pedido que se llame como alguno de ``texts``, o ``None``."""
        for text in texts:
            for name in self._candidates(text):
                symbol = self.style.symbol(name)
                if symbol is not None and symbol.type() == self.symbol_type:
                    return symbol.clone()
        return None


def _value_map(layer, field_name):
    """Función valor → descripción si el campo usa un mapa de valores; si no, ``None``."""
    index = layer.fields().lookupField(field_name) if layer is not None and field_name else -1
    if index < 0:
        return None
    setup = layer.editorWidgetSetup(index)
    if setup.type() != "ValueMap":
        return None
    formatter = QgsApplication.fieldFormatterRegistry().fieldFormatter("ValueMap")
    return lambda value: formatter.representValue(layer, index, setup.config(), None, value)


def names_for(value, describe=None):
    """Nombres de símbolo que corresponden a un valor, del más al menos preferido."""
    if value is None:
        return []
    names = [describe(value)] if describe else []
    if isinstance(value, float) and value.is_integer():
        names.append(str(int(value)))
    names.append(str(value))
    # QGIS devuelve "(valor)" cuando el valor no está en el mapa.
    return [n for n in dict.fromkeys(names) if n.strip() and n != f"({value})"]


def match_entries(entries, symbols, layer=None, field_name=""):
    """Cambia el símbolo de las clases que tienen uno con su nombre. Devuelve las que no lo tienen."""
    describe = _value_map(layer, field_name)
    missing = []
    for entry in entries:
        symbol = symbols.find([name for value in entry["values"] for name in names_for(value, describe)])
        if symbol is None:
            missing.append(entry)
        else:
            entry["symbol"] = symbol
    return missing
