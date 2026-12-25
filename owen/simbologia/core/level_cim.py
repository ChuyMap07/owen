"""*Dibujo de capa de símbolos* del complemento ↔ ``CIMSymbolLayerDrawing`` de ArcGIS Pro.

ArcGIS da un nombre a cada capa de símbolo (``CIMSymbolLayer.name``) y guarda la lista ``symbolLayers`` de nombres, la primera encima. Las
capas con el mismo nombre se dibujan juntas.
"""

from ..compat import is_null
from . import drawing
from .class_table import is_heading
from ..i18n import tr


def _class_references(data, renderer):
    """Símbolos CIM de cada clase, en el orden de :func:`drawing.level_classes` (``None`` en los encabezados)."""
    kind = data.get("type")
    default, exclusion = data.get("defaultSymbol"), data.get("exclusionSymbol")
    if kind == "CIMSimpleRenderer":
        return [[data.get("symbol")]]
    if kind == "CIMUniqueValueRenderer":
        items = iter([item for group in data.get("groups") or [] for item in group.get("classes") or []])
        result = []
        for category in renderer.categories():
            value = category.value()
            if is_heading(value):
                result.append(None)
            elif is_null(value) or value == "":  # «todos los demás»
                result.append([default])
            else:
                item = next(items, {})
                result.append([item.get("symbol"), *(item.get("alternateSymbols") or [])])
        return result
    if kind == "CIMClassBreaksRenderer":
        from .renderers import split_special_ranges

        ranges = renderer.ranges()
        normal, excluded, outside = split_special_ranges(ranges)
        special = [[symbol] for present, symbol in ((excluded, exclusion), (outside, default)) if present is not None]
        return [[item.get("symbol"), *(item.get("alternateSymbols") or [])] for item in data.get("breaks") or []] + special
    return []


def _layers(reference):
    return ((reference or {}).get("symbol") or {}).get("symbolLayers") or []


def to_cim(data, renderer, config, notes):
    """Pone nombre a las capas de símbolo de ``data`` y devuelve ``{"symbolLayerDrawing": …}``, o ``{}`` si no está activo."""
    if not (config or {}).get("symbol_levels"):
        return {}
    classes = drawing.level_classes(renderer)
    references = _class_references(data, renderer)
    if len(references) != len(classes) or not classes:
        notes.append(tr("dibujo de capa de símbolos omitido: esta simbología no lo admite"))
        return {}
    levels = config.get("levels")
    if levels is None:  # todas fusionadas
        keys = [item["key"] for item in classes if not item.get("heading")]
        levels = [{"key": key, "join": drawing.MERGE} for key in keys]
    depth = {item["key"]: max((len(_layers(r)) for r in refs or []), default=1) for item, refs in zip(classes, references)}
    passes = drawing.level_passes(levels, classes, depth)
    names = set()
    for item, refs in zip(classes, references):
        for reference in refs or []:
            layers = _layers(reference)
            for index, layer in enumerate(layers):  # en el CIM la primera es la de encima
                number = passes[item["key"]] + len(layers) - 1 - index
                layer["name"] = f"Grupo_{number + 1}"
                names.add(number)
    return {"symbolLayerDrawing": {"type": "CIMSymbolLayerDrawing", "useSymbolLayerDrawing": True, "symbolLayers": [
        {"type": "CIMSymbolLayerIdentifier", "symbolLayerName": f"Grupo_{number + 1}"} for number in sorted(names, reverse=True)]}}


def from_cim(definition, renderer, notes):
    """``levels`` para el panel, o ``None`` si la capa no usa dibujo de capa de símbolos."""
    drawn = definition.get("symbolLayerDrawing") or {}
    if not drawn.get("useSymbolLayerDrawing"):
        return None
    rank = {}
    for item in drawn.get("symbolLayers") or []:
        rank.setdefault(item.get("symbolLayerName"), len(rank))
    classes = drawing.level_classes(renderer)
    references = _class_references(definition.get("renderer") or {}, renderer)
    if len(references) != len(classes) or not classes:
        notes.append(tr("dibujo de capa de símbolos omitido: esta simbología no lo admite"))
        return None
    placed = []
    for item, refs in zip(classes, references):
        if refs is None:
            continue
        ranks = [rank.get(layer.get("name"), len(rank)) for layer in _layers(refs[0])] or [len(rank)]
        if len(ranks) > 1 and len(set(ranks)) == 1 and ranks[0] < len(rank):
            notes.append(tr("{v}: «No unir» quedó como «Unir» (QGIS dibuja por capas y no puede dejarla suelta)").format(v=item['label']))
        placed.append((min(ranks), max(ranks), item["key"]))
    placed.sort(key=lambda entry: entry[0])
    levels, lowest = [], None
    for top, bottom, key in placed:
        merged = lowest is not None and top <= lowest and (top, bottom) != (len(rank), len(rank))
        levels.append({"key": key, "join": drawing.MERGE if merged else drawing.JOIN})
        lowest = max(lowest, bottom) if merged else bottom
    return levels
