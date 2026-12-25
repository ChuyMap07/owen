"""Filtros de visualización y orden de dibujo de las capas de símbolo.

* **Filtros de visualización** (ArcGIS Pro: *Display filters*): qué entidades se dibujan
  según una consulta y/o la escala. Se implementan con la propiedad "capa activada"
  definida por datos de cada capa de símbolo (se evalúa por entidad), así funcionan con
  cualquier simbología primaria sin cambiar su tipo, las entidades filtradas no se dibujan
  y la leyenda no se altera.
* **Dibujo de capas de símbolo** (ArcGIS Pro: *Symbol layer drawing*): los niveles de símbolo
  de QGIS. Al activarlos, las capas inferiores de todos los símbolos se dibujan antes que las
  superiores (por ejemplo, el contorno de todas las carreteras antes que su relleno).
* **Orden de dibujo de entidades** (ArcGIS Pro: *Feature drawing order*, ``featureSortInfos``): el
  "orden de renderizado" de QGIS. Ascendente = el valor más alto se dibuja al final, encima. Los
  nulos cuentan como el valor más bajo, igual que en ArcGIS con geodatabases de archivo y shapefiles.
  Sin orden elegido, ArcGIS Pro dibuja los valores únicos en el orden de sus clases (la última, encima;
  «todos los demás», debajo) y lo demás en el orden de la tabla: :func:`class_order` hace lo mismo.

Configuración::

    {
      "filters": [{"name", "expression", "min_scale", "max_scale", "enabled"}],
      "symbol_levels": bool,
      "levels": [{"key", "join"}] o None,  # de arriba abajo; None = todas las clases fusionadas
      "order": [{"expression", "ascending"}],
    }

``min_scale`` es la escala más alejada (denominador grande) y ``max_scale`` la más cercana,
como en ArcGIS Pro. 0 significa "sin límite".
"""

from qgis.core import QgsExpression, QgsFeatureRequest, QgsProperty

from ..compat import is_null, symbol_layer_property
from . import class_details
from .class_table import is_heading
from .variation import for_each_symbol
from ..i18n import tr

CLASS_ORDER = "/*sa:orden de clases*/"  # marca del orden automático: no es un orden elegido por el usuario


def _scale_condition(min_scale, max_scale):
    parts = []
    if float(min_scale or 0) > 0:
        parts.append(f"@map_scale <= {float(min_scale)!r}")
    if float(max_scale or 0) > 0:
        parts.append(f"@map_scale >= {float(max_scale)!r}")
    return " AND ".join(parts)


def filter_expression(filters):
    """Expresión que vale verdadero si la entidad pasa algún filtro activo (o ``None`` si no hay)."""
    clauses = []
    for item in filters or []:
        if not item.get("enabled", True):
            continue
        parts = []
        query = (item.get("expression") or "").strip()
        if query:
            parts.append(f"({query})")
        scale = _scale_condition(item.get("min_scale"), item.get("max_scale"))
        if scale:
            parts.append(f"({scale})")
        clauses.append(" AND ".join(parts) if parts else "TRUE")
    if not clauses:
        return None
    # Sin entidad (p. ej. al dibujar la leyenda) se muestra el símbolo.
    combined = " OR ".join(f"({clause})" for clause in clauses)
    return f"CASE WHEN @feature IS NULL THEN TRUE ELSE coalesce({combined}, FALSE) END"


def validate(config):
    for item in (config or {}).get("order") or []:
        expression = QgsExpression(item.get("expression") or "")
        if expression.hasParserError():
            raise ValueError(tr("Orden de dibujo '{get}': {parserErrorString}").format(get=item.get('expression', ''), parserErrorString=expression.parserErrorString()))
    for item in (config or {}).get("filters", []):
        if not item.get("enabled", True):
            continue
        query = (item.get("expression") or "").strip()
        if query:
            expression = QgsExpression(query)
            if expression.hasParserError():
                raise ValueError(tr("Filtro '{get}': {parserErrorString}").format(get=item.get('name', ''), parserErrorString=expression.parserErrorString()))
        low, high = float(item.get("max_scale") or 0), float(item.get("min_scale") or 0)
        if low and high and low > high:
            raise ValueError(
                tr("Filtro '{get}': la escala máxima (más cercana) debe ser menor que la mínima.").format(get=item.get('name', ''))
            )


def clear_symbol(symbol):
    """Quita el filtro de visualización de un símbolo suelto (p. ej. una plantilla)."""
    from qgis.core import QgsProperty as _Property

    class_details.remove_alternates(symbol)
    return _set_enabled(symbol, _Property())


def _set_enabled(symbol, prop):
    key = symbol_layer_property("LayerEnabled")
    for index in range(symbol.symbolLayerCount()):
        symbol.symbolLayer(index).setDataDefinedProperty(key, prop)
    return symbol


def apply_drawing(renderer, config):
    """Aplica filtros y niveles de símbolo al renderizador (en sitio)."""
    config = config or {}
    expression = filter_expression(config.get("filters"))
    if expression:
        for_each_symbol(renderer, lambda symbol: class_details.with_filter(symbol, expression))
    if config.get("symbol_levels"):
        enable_symbol_levels(renderer, config.get("levels"))
    if config.get("symbol_levels") and not config.get("order"):
        return renderer  # ya ordena las clases por pasadas; con un orden de entidades QGIS ignora las pasadas
    apply_order(renderer, config.get("order"))
    return renderer


def class_order(renderer):
    """Expresión con el lugar de la clase de cada entidad, o ``""`` si no es de valores únicos o no hay nada que ordenar."""
    if renderer.type() != "categorizedSymbol" or len(renderer.categories()) < 2:
        return ""
    source = renderer.classAttribute()
    if QgsExpression(source).hasParserError():  # nombre de campo suelto, con espacios o acentos
        source = QgsExpression.quotedColumnRef(source)
    pairs = []
    for index, category in enumerate(renderer.categories(), 1):
        value = category.value()
        for item in value if isinstance(value, (list, tuple)) else [value]:
            if not is_null(item) and item != "":  # el valor vacío es «todos los demás»: queda en 0, debajo
                pairs.append(f"to_string({QgsExpression.quotedValue(item)}),{index}")
    if len(pairs) < 2:
        return ""
    return f"{CLASS_ORDER} coalesce(map_get(map({','.join(pairs)}), to_string({source})), 0)"


def apply_order(renderer, order):
    """Pone en el renderizador el orden de dibujo; sin campos, el de las clases de valores únicos o ninguno."""
    clauses = []
    for item in order or []:
        expression = (item.get("expression") or "").strip()
        if expression:
            ascending = bool(item.get("ascending", True))
            clauses.append(QgsFeatureRequest.OrderByClause(expression, ascending, ascending))
    if not clauses and class_order(renderer):
        clauses.append(QgsFeatureRequest.OrderByClause(class_order(renderer), True, True))
    renderer.setOrderBy(QgsFeatureRequest.OrderBy(clauses))
    renderer.setOrderByEnabled(bool(clauses))
    return renderer


def read_order(renderer):
    """Orden de dibujo activo del renderizador (también el puesto a mano en QGIS)."""
    from .aggregation import unwrap

    if renderer is None:
        return []
    renderer, _ = unwrap(renderer)
    if not renderer.orderByEnabled():
        return []
    order = renderer.orderBy()
    return [{"expression": clause.expression().expression(), "ascending": clause.ascending()} for clause in order.list()
            if not clause.expression().expression().startswith(CLASS_ORDER)]


def order_from_cim(sort_infos, layer, notes):
    """``featureSortInfos`` (``CIMFeatureSortInfo``) → lista ``order``; los campos ausentes se avisan."""
    order = []
    for info in sort_infos or []:
        name = info.get("fieldName") or ""
        index = layer.fields().lookupField(name)
        if index < 0:
            notes.append(tr("orden de dibujo: la capa no tiene el campo «{name}»").format(name=name))
            continue
        order.append({
            "expression": QgsExpression.quotedColumnRef(layer.fields().at(index).name()),
            "ascending": info.get("sortDirection", "Ascending") not in ("Descending", 1),
        })
    return order


def filters_from_cim(definition, layer, notes):
    """Filtros de visualización de una ``CIMFeatureLayer`` → lista ``filters`` (en las de elección, solo la activa queda encendida)."""
    if not definition.get("enableDisplayFilters"):
        return []
    by_scale = definition.get("displayFiltersType", "ByChoice") in ("ByScale", 1)
    result = []
    for item in definition.get("displayFilters" if by_scale else "displayFilterChoices") or []:
        name, query = item.get("name") or tr("Filtro"), (item.get("whereClause") or "").strip()
        expression = QgsExpression(query)
        if query and (expression.hasParserError() or any(layer.fields().lookupField(c) < 0 for c in expression.referencedColumns())):
            notes.append(tr("filtro «{name}» omitido: QGIS no entiende «{query}» en esta capa").format(name=name, query=query))
            continue
        result.append({"name": name, "expression": query, "enabled": by_scale or name == definition.get("displayFilterName"),
                       "min_scale": float(item.get("minScale") or 0), "max_scale": float(item.get("maxScale") or 0)})
    return result


def apply_to_diagrams(layer, config):
    """Aplica los filtros de visualización a los diagramas de la capa (simbología Gráficos).

    Los diagramas no son símbolos: sin esto, el gráfico de una entidad filtrada se seguiría dibujando.
    """
    from qgis.core import QgsDiagramLayerSettings

    if layer.diagramRenderer() is None:
        return
    enum = getattr(QgsDiagramLayerSettings, "Property", QgsDiagramLayerSettings)
    key = getattr(enum, "Show")
    expression = filter_expression((config or {}).get("filters"))
    settings = QgsDiagramLayerSettings(layer.diagramLayerSettings())
    properties = settings.dataDefinedProperties()
    properties.setProperty(key, QgsProperty.fromExpression(expression) if expression else QgsProperty())
    settings.setDataDefinedProperties(properties)
    layer.setDiagramLayerSettings(settings)


JOIN, MERGE = "join", "merge"


def level_classes(renderer):
    """Clases que se pueden ordenar en *Dibujo de capa de símbolos*: ``[{"key", "label", "symbol"}]`` en el orden de la tabla.

    Los símbolos son copias: los de QGIS mueren con la lista de categorías o rangos de la que salen.
    """
    def item(key, label, symbol, heading=False):
        return {"key": key, "label": label, "symbol": symbol.clone() if symbol is not None else None, "heading": heading}

    kind = renderer.type() if renderer is not None else ""
    if kind == "singleSymbol":
        return [item("0", tr("Símbolo"), renderer.symbol())]
    if kind == "categorizedSymbol":
        categories = renderer.categories()
        return [item(f"{type(c.value()).__name__}:{c.value()}", c.label() or str(c.value()), c.symbol(), is_heading(c.value())) for c in categories]
    if kind == "graduatedSymbol":
        ranges = renderer.ranges()
        return [item(str(i), r.label(), r.symbol()) for i, r in enumerate(ranges)]
    return []


def _depth(symbol):
    return max(class_details.layer_positions(symbol), default=0) + 1 if symbol is not None else 1


def resolve_levels(levels, classes):
    """Orden guardado ajustado a las clases que hay hoy: ``[{"key", "join"}]``, la primera es la que queda encima.

    Las clases nuevas van al final. Como en ArcGIS Pro, la de arriba no puede fusionarse: no tiene otra encima.
    """
    classes = [item for item in classes if not item.get("heading")]
    known = {item["key"] for item in classes}
    result, seen = [], set()
    for item in levels or []:
        if item["key"] in known and item["key"] not in seen:
            seen.add(item["key"])
            result.append({"key": item["key"], "join": MERGE if item.get("join") == MERGE else JOIN})
    result += [{"key": item["key"], "join": JOIN} for item in classes if item["key"] not in seen]
    if result:
        result[0]["join"] = JOIN
    return result


def level_passes(levels, classes, depth=None):
    """``{clave: primera pasada}``. *Unir*: la clase completa va encima de las de abajo; *Unir y fusionar*: comparte pasadas con la de arriba.

    ``depth``: capas de cada clase, si no son las de sus símbolos (en el CIM un relleno con contorno son dos)."""
    depth = depth or {item["key"]: _depth(item["symbol"]) for item in classes}
    groups = []
    for item in resolve_levels(levels, classes):
        if item["join"] == MERGE and groups:
            groups[-1].append(item["key"])
        else:
            groups.append([item["key"]])
    result, base = {}, 0
    for group in reversed(groups):
        result.update(dict.fromkeys(group, base))
        base += max(depth[key] for key in group)
    return result


def enable_symbol_levels(renderer, levels=None):
    """Dibuja por pasadas. Sin ``levels``, cada capa va en la pasada de su posición en todo el mapa (todo fusionado)."""
    classes = level_classes(renderer) if levels is not None else []
    passes = level_passes(levels, classes)
    bases = iter([passes.get(item["key"], 0) for item in classes])

    def assign(symbol):
        base = next(bases, 0)
        for index, position in enumerate(class_details.layer_positions(symbol)):
            symbol.symbolLayer(index).setRenderingPass(base + position)
        return symbol

    for_each_symbol(renderer, assign)
    renderer.setUsingSymbolLevels(True)


def strip_drawing(renderer):
    """Quita lo que aplicó :func:`apply_drawing` (el rango de escala de cada clase se conserva)."""
    for_each_symbol(renderer, lambda symbol: class_details.with_filter(symbol, ""))
    renderer.setUsingSymbolLevels(False)
    apply_order(renderer, [])
    return renderer


def is_active(config):
    config = config or {}
    return bool(filter_expression(config.get("filters")) or config.get("symbol_levels") or config.get("order"))
