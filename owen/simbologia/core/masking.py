"""Enmascaramiento: ocultar partes del símbolo donde hay polígonos de una capa de máscaras.

ArcGIS Pro tiene dos formas y aquí están las dos:

* **De capa** (*Masking* / *Advanced Masking*): todos los polígonos de las capas de máscara, sobre todas
  las capas de símbolo o solo algunas.
* **Por entidad** (*Feature level masking*): cada entidad se oculta solo bajo las máscaras relacionadas
  con ella. ArcGIS usa una clase de relación de muchos a muchos; aquí, un campo en común o una tabla
  intermedia con las dos claves.

La geometría de la capa no cambia: cada capa de símbolo se envuelve en un generador de geometría que
resta las máscaras al dibujar. La capa de máscaras puede estar apagada, pero debe seguir en el proyecto.

Diferencia con ArcGIS: él borra píxeles y aquí se recorta geometría. En líneas y polígonos el resultado
es el mismo salvo el remate del trazo en el corte; un punto se oculta entero si su centro cae en la máscara.

Configuración::

    {
      "enabled": bool,
      "sources": [id de capa, ...],
      "symbol_layers": [índice, ...] | None,          # None = todas
      "relation": None
                | {"type": "field", "field", "mask_field"}
                | {"type": "table", "field", "mask_field", "table", "table_field", "table_mask_field"},
    }
"""

from qgis.core import (
    QgsExpression,
    QgsFillSymbol,
    QgsGeometryGeneratorSymbolLayer,
    QgsLineSymbol,
    QgsLineSymbolLayer,
    QgsMarkerSymbol,
    QgsProject,
    QgsProperty,
    QgsSimpleFillSymbolLayer,
    QgsSimpleLineSymbolLayer,
)
from qgis.PyQt.QtCore import Qt

from ..compat import geometry_kind, symbol_layer_property
from .class_details import layer_positions
from .variation import for_each_symbol
from ..i18n import tr

MARK = "/*simbologia_avanzada:mascara*/"
MARK_STROKE = "/*simbologia_avanzada:mascara contorno*/"

BY_FIELD = "field"
BY_TABLE = "table"


def is_active(config):
    config = config or {}
    return bool(config.get("enabled")) and bool(config.get("sources"))


def _layer(layer_id, what):
    layer = QgsProject.instance().mapLayer(layer_id or "")
    if layer is None:
        raise ValueError(tr("Enmascaramiento: {what} ya no está en el proyecto.").format(what=what))
    return layer


def _check_field(layer, name):
    if not name or layer.fields().lookupField(name) < 0:
        raise ValueError(tr("Enmascaramiento: la capa «{name}» no tiene el campo {name2!r}.").format(name=layer.name(), name2=name))


def validate(layer, config):
    if not (config or {}).get("enabled"):
        return
    if not config.get("sources"):
        raise ValueError(tr("Enmascaramiento: elige al menos una capa de máscaras."))
    if config.get("symbol_layers") is not None and not config["symbol_layers"]:
        raise ValueError(tr("Enmascaramiento: marca al menos una capa de símbolo."))
    relation = config.get("relation")
    for layer_id in config["sources"]:
        mask = _layer(layer_id, tr("la capa de máscaras"))
        if geometry_kind(mask) != "polygon":
            raise ValueError(tr("Enmascaramiento: «{name}» no es una capa de polígonos.").format(name=mask.name()))
        if mask.id() == layer.id():
            raise ValueError(tr("Enmascaramiento: una capa no puede ser su propia máscara."))
        if relation:
            _check_field(mask, relation.get("mask_field"))
    if relation:
        _check_field(layer, relation.get("field"))
        if relation.get("type") == BY_TABLE:
            table = _layer(relation.get("table"), tr("la tabla de relación"))
            _check_field(table, relation.get("table_field"))
            _check_field(table, relation.get("table_mask_field"))


def mask_geometry_expression(layer, config):
    """Geometría (en el SRC de ``layer``) de las máscaras de la entidad que se dibuja; NULL si no tiene."""
    quote, column = QgsExpression.quotedString, QgsExpression.quotedColumnRef
    relation = config.get("relation")
    parts = []
    for layer_id in config["sources"]:
        # overlay_intersects ya devuelve la geometría en el SRC de la capa que se dibuja.
        if not relation:
            parts.append(f"overlay_intersects({quote(layer_id)}, $geometry)")
            continue
        found = (f"overlay_intersects({quote(layer_id)}, "
                 f"map('clave', to_string({column(relation['mask_field'])}), 'forma', $geometry))")
        parts.append(f"array_foreach(array_filter({found}, array_contains(@sa_claves, @element['clave'])), @element['forma'])")
    shapes = parts[0] if len(parts) == 1 else f"array_cat({', '.join(f'coalesce({p}, array())' for p in parts)})"
    # buffer 0: une los polígonos que se enciman, que si no formarían una geometría inválida.
    expression = f"buffer(collect_geometries({shapes}), 0)"
    if relation:
        field = relation["field"]
        if relation["type"] == BY_TABLE:
            keys = (f"aggregate(layer:={quote(relation['table'])}, aggregate:='array_agg', "
                    f"expression:=to_string({column(relation['table_mask_field'])}), "
                    f"filter:=to_string({column(relation['table_field'])}) = to_string(attribute(@parent, {quote(field)})))")
            # La comparación menciona el campo para que QGIS lo lea aunque ningún símbolo lo use.
            keys = f"if({column(field)} IS NULL, array(), coalesce({keys}, array()))"
        else:
            keys = f"if({column(field)} IS NULL, array(), array(to_string({column(field)})))"
        expression = f"with_variable('sa_claves', {keys}, {expression})"
    return expression


def _masked(geometry, mask, mark=MARK):
    # try(): si se quita la capa de máscaras del proyecto, el símbolo se dibuja completo.
    return (f"{mark} with_variable('sa_mascara', try({mask}), "
            f"if(@sa_mascara IS NULL, {geometry}, difference({geometry}, @sa_mascara)))")


def _generator(expression, symbol_type, inner_layer, outer):
    symbol = {"Marker": QgsMarkerSymbol, "Line": QgsLineSymbol, "Fill": QgsFillSymbol}[symbol_type]()
    symbol.changeSymbolLayer(0, inner_layer)
    generator = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": expression, "SymbolType": symbol_type})
    generator.setSubSymbol(symbol)
    generator.setRenderingPass(outer.renderingPass())
    generator.setEnabled(outer.enabled())
    generator.setLocked(outer.isLocked())
    enabled = symbol_layer_property("LayerEnabled")
    generator.setDataDefinedProperty(enabled, outer.dataDefinedProperties().property(enabled))
    return generator


_NO_PEN = Qt.PenStyle.NoPen


def _split_stroke(fill):
    """Separa el contorno de un relleno simple: ``(relleno sin contorno, línea)``.

    Si no, el contorno se dibujaría también a lo largo del borde de la máscara.
    """
    line = QgsSimpleLineSymbolLayer(fill.strokeColor(), fill.strokeWidth(), fill.strokeStyle())
    line.setWidthUnit(fill.strokeWidthUnit())
    line.setWidthMapUnitScale(fill.strokeWidthMapUnitScale())
    line.setPenJoinStyle(fill.penJoinStyle())
    for source, target in (("StrokeColor", "StrokeColor"), ("StrokeWidth", "StrokeWidth"),
                           ("StrokeStyle", "StrokeStyle"), ("LayerEnabled", "LayerEnabled")):
        prop = fill.dataDefinedProperties().property(symbol_layer_property(source))
        if prop.isActive():
            line.setDataDefinedProperty(symbol_layer_property(target), prop)
    fill.setStrokeStyle(_NO_PEN)
    fill.setDataDefinedProperty(symbol_layer_property("StrokeStyle"), QgsProperty())
    return fill, line


def mask_symbol(symbol, mask, only=None):
    """Envuelve las capas de símbolo indicadas (``None`` = todas) para restarles la geometría ``mask``."""
    positions = layer_positions(symbol)
    for index in reversed(range(symbol.symbolLayerCount())):
        if only is not None and positions[index] not in only:
            continue
        layer = symbol.symbolLayer(index)
        inner = layer.clone()
        if isinstance(symbol, QgsMarkerSymbol):
            symbol.changeSymbolLayer(index, _generator(_masked("$geometry", mask), "Marker", inner, layer))
        elif isinstance(symbol, QgsLineSymbol):
            symbol.changeSymbolLayer(index, _generator(_masked("$geometry", mask), "Line", inner, layer))
        elif isinstance(layer, QgsLineSymbolLayer):  # contorno con capa de línea
            symbol.changeSymbolLayer(index, _generator(_masked("boundary($geometry)", mask), "Line", inner, layer))
        elif isinstance(layer, QgsSimpleFillSymbolLayer) and layer.strokeStyle() != _NO_PEN:
            fill, line = _split_stroke(inner)
            outline = _generator(_masked("boundary($geometry)", mask, MARK_STROKE), "Line", line, layer)
            symbol.changeSymbolLayer(index, _generator(_masked("$geometry", mask), "Fill", fill, layer))
            symbol.insertSymbolLayer(index + 1, outline)
        else:
            symbol.changeSymbolLayer(index, _generator(_masked("$geometry", mask), "Fill", inner, layer))
    return symbol


def _expression(layer):
    return layer.geometryExpression() if isinstance(layer, QgsGeometryGeneratorSymbolLayer) else ""


def clear_symbol(symbol):
    """Quita las máscaras de un símbolo y lo deja como estaba."""
    index = 0
    while index < symbol.symbolLayerCount():
        layer = symbol.symbolLayer(index)
        if _expression(layer).startswith(MARK) and layer.subSymbol() is not None and layer.subSymbol().symbolLayerCount():
            sub = layer.subSymbol()
            inner = sub.symbolLayer(0).clone()
            following = symbol.symbolLayer(index + 1) if index + 1 < symbol.symbolLayerCount() else None
            if following is not None and _expression(following).startswith(MARK_STROKE):
                line_symbol = following.subSymbol()
                line = line_symbol.symbolLayer(0)
                if isinstance(inner, QgsSimpleFillSymbolLayer) and isinstance(line, QgsSimpleLineSymbolLayer):
                    inner.setStrokeStyle(line.penStyle())
                    key = symbol_layer_property("StrokeStyle")
                    inner.setDataDefinedProperty(key, line.dataDefinedProperties().property(key))
                symbol.deleteSymbolLayer(index + 1)
            symbol.changeSymbolLayer(index, inner)
        index += 1
    return symbol


def apply_to_renderer(renderer, layer, config):
    """Enmascara todos los símbolos del renderizador (en sitio). Se aplica al final, sobre los efectos."""
    if not (config or {}).get("enabled"):
        return renderer
    validate(layer, config)
    mask = mask_geometry_expression(layer, config)
    only = config.get("symbol_layers")
    try:
        return for_each_symbol(renderer, lambda symbol: mask_symbol(symbol, mask, only))
    except ValueError as error:
        raise ValueError(tr("Este tipo de simbología no admite enmascaramiento.")) from error


def strip_renderer(renderer):
    return for_each_symbol(renderer, clear_symbol)
