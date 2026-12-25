"""Etiquetado al estilo de ArcGIS Pro (``CIMLabelClass``) sobre el etiquetado nativo de QGIS.

Los valores por defecto salen del CIM de ArcGIS Pro 3.x: Tahoma 10 pt, posiciones alrededor del
punto con la prioridad de ArcGIS (arriba a la derecha primero), línea paralela por encima y
polígono siempre horizontal, sin superposición.
"""

import json
import re

from qgis.PyQt.QtGui import QColor, QFont
from qgis.core import (
    Qgis,
    QgsLabeling,
    QgsPalLayerSettings,
    QgsRuleBasedLabeling,
    QgsSimpleLineCallout,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayerSimpleLabeling,
)
from ..i18n import tr

ARCGIS_FONT = "Tahoma"
ARCGIS_SIZE = 10.0

# Prioridad de ArcGIS: 1 arriba-derecha; 2 arriba-izq., arriba-centro, centro-der., abajo-der.; 3 el resto.
POINT_ORDER = ["TopRight", "TopLeft", "TopMiddle", "MiddleRight", "BottomRight", "MiddleLeft", "BottomLeft", "BottomMiddle"]


class LabelError(ValueError):
    """La etiqueta no se puede construir."""


DEFAULT_TRUNCATE_LENGTH = 15


def _enum(owner, scoped, name):
    enum = getattr(owner, scoped, None)
    if enum is not None and hasattr(enum, name):
        return getattr(enum, name)
    legacy = getattr(owner, name, None)
    if legacy is None:                      # QGIS 3.28: las banderas de colocación viven en QgsLabeling
        legacy = getattr(QgsLabeling, name, None)
    if legacy is None:
        raise LabelError(tr("QGIS no tiene {scoped}.{name}").format(scoped=scoped, name=name))
    return legacy


def _line_flags(*names):
    """Banderas de colocación de línea: en QGIS 3 hay que envolverlas en ``LabelLinePlacementFlags``."""
    members = [_enum(Qgis, "LabelLinePlacementFlag", name) for name in names]
    container = getattr(Qgis, "LabelLinePlacementFlags", None) or getattr(QgsLabeling, "LinePlacementFlags", None)
    flags = container(members[0]) if container is not None else members[0]
    for member in members[1:]:
        flags = flags | member
    return flags


def arcade_to_qgis(expression):
    """``$feature.campo`` y ``$feature["campo"]`` → ``"campo"``. Devuelve ``(expresión, convertida)``."""
    text = (expression or "").strip()
    match = re.fullmatch(r"\$feature\.([A-Za-z_][\w]*)", text) or re.fullmatch(r"\$feature\[\s*[\"']([^\"']+)[\"']\s*\]", text)
    if match:
        return '"' + match.group(1).replace('"', '""') + '"', True
    return text, False


def default_format(kind="point"):
    text = QgsTextFormat()
    font = QFont(ARCGIS_FONT)
    text.setFont(font)
    text.setSize(ARCGIS_SIZE)
    text.setSizeUnit(Qgis.RenderUnit.Points if hasattr(Qgis, "RenderUnit") else text.sizeUnit())
    text.setColor(QColor("black"))
    return text


def build_settings(config, kind, notes=None):
    """``config`` (dict) → ``QgsPalLayerSettings``.

    Claves: ``expression``, ``is_expression``, ``format`` (``QgsTextFormat``), ``min_scale``,
    ``max_scale`` (denominadores; 0 = sin límite), ``overlap``, ``priority`` (0-10). Maplex (fase 10):
    ``abbreviations`` (pares palabra/abreviatura), ``key_numbers`` (pares número/texto ya calculados),
    ``feature_weight`` (0-1000), ``label_buffer`` (% del alto), ``remove_duplicates`` (distancia en mm),
    ``min_feature_size`` (mm), ``overrun`` y ``repeat`` (mm, líneas). Las opciones que la versión de QGIS
    no tiene se avisan en ``notes``.
    """
    notes = notes if notes is not None else []
    expression = (config.get("expression") or "").strip()
    if not expression:
        raise LabelError(tr("Elige un campo o escribe una expresión para las etiquetas"))
    settings = QgsPalLayerSettings()
    is_expression = bool(config.get("is_expression", False))
    key_numbers = config.get("key_numbers")
    if key_numbers:
        expression = key_number_expression(expression, is_expression, key_numbers)
        is_expression = True
    abbreviations = config.get("abbreviations")
    if abbreviations and not key_numbers:
        expression = abbreviation_expression(expression, is_expression, abbreviations)
        is_expression = True
    stack = None if key_numbers else config.get("stack")
    if stack:
        base = expression if is_expression else '"' + expression.replace('"', '""') + '"'
        wrapped = "wordwrap({}, {})".format(base, int(stack["chars"]))
        lines = int(stack["lines"])
        expression = f"array_to_string(array_slice(string_to_array({wrapped}, char(10)), 0, {lines - 1}), char(10))"
        is_expression = True
    truncate = None if key_numbers else config.get("truncate")
    if truncate:
        # Maplex recorta solo si la etiqueta no cabe; QGIS no lo sabe al construir el texto, así que se
        # recorta a un largo fijo (aproximación).
        base = expression if is_expression else '"' + expression.replace('"', '""') + '"'
        limit = max(2, int(truncate["max"]))
        marker = str(truncate.get("marker") or ".").replace("'", "''")
        expression = f"if(length({base}) > {limit}, left({base}, {limit - len(marker)}) || '{marker}', {base})"
        is_expression = True
    settings.fieldName = expression
    settings.isExpression = is_expression
    settings.setFormat(config.get("format") or default_format(kind))
    settings.enabled = True
    settings.priority = int(config.get("priority", 5))
    settings.displayAll = bool(config.get("overlap", False))
    min_scale, max_scale = float(config.get("min_scale", 0) or 0), float(config.get("max_scale", 0) or 0)
    if min_scale or max_scale:
        settings.scaleVisibility = True
        settings.minimumScale = min_scale
        settings.maximumScale = max_scale
    placement = _enum(Qgis, "LabelPlacement", {"point": "OrderedPositionsAroundPoint", "line": "Line", "polygon": "Horizontal"}[kind])
    settings.placement = placement
    if kind == "point":
        # El orden de posiciones alrededor del punto solo se puede fijar desde QGIS 3.38
        # (QgsLabelPointSettings); en versiones anteriores se usa el orden por defecto de QGIS.
        if hasattr(settings, "pointSettings"):
            positions = [_enum(Qgis, "LabelPredefinedPointPosition", name) for name in POINT_ORDER]
            point_settings = settings.pointSettings()
            point_settings.setPredefinedPositionOrder(positions)
            settings.setPointSettings(point_settings)
    elif kind == "line":
        flags = _line_flags("AboveLine", "MapOrientation")
        line_settings = settings.lineSettings()
        line_settings.setPlacementFlags(flags)
        settings.setLineSettings(line_settings)
        if config.get("curved"):
            settings.placement = _enum(Qgis, "LabelPlacement", "Curved")
    callout = config.get("callout")
    if callout:
        line_callout = QgsSimpleLineCallout()
        line_callout.setEnabled(True)
        settings.setCallout(line_callout)
    if config.get("cim_placement"):
        _apply_placement(settings, config["cim_placement"], kind, notes)
    _apply_maplex(settings, config, kind, notes)
    return settings


def _placement_from_cim(props, kind, notes):
    """Método de colocación de Maplex → dict guardable en la capa (``cim_placement``)."""
    key = {"point": "pointPlacementMethod", "line": "linePlacementMethod", "polygon": "polygonPlacementMethod"}.get(kind)
    result = {}
    if props.get(key):
        result["method"] = str(props[key]).split(".")[-1]
    if kind == "line" and props.get("constrainOffset"):
        result["constrain"] = str(props["constrainOffset"]).split(".")[-1]
    if props.get("primaryOffset"):
        offset = _distance_mm(props, "primaryOffset", "primaryOffsetUnit", tr("desplazamiento de la etiqueta"), notes)
        if offset:
            result["offset"] = offset
    if kind == "polygon" and props.get("canPlaceLabelOutsidePolygon"):
        result["outside"] = True
    if str(props.get("multiPartOption") or "").endswith("OneLabelPerPart"):
        result["per_part"] = True
    return result


#: Colocación de Maplex en un lado del punto → cuadrante de QGIS y dirección (x, y) del desplazamiento.
_QUADRANTS = {
    "CenteredOnPoint": ("Over", 0, 0), "NorthOfPoint": ("Above", 0, -1), "NorthEastOfPoint": ("AboveRight", 1, -1),
    "EastOfPoint": ("Right", 1, 0), "SouthEastOfPoint": ("BelowRight", 1, 1), "SouthOfPoint": ("Below", 0, 1),
    "SouthWestOfPoint": ("BelowLeft", -1, 1), "WestOfPoint": ("Left", -1, 0), "NorthWestOfPoint": ("AboveLeft", -1, -1),
}
_POLYGON_METHODS = {
    "HorizontalInPolygon": "Horizontal", "StraightInPolygon": "Free", "CurvedInPolygon": "Free",
    "HorizontalAroundPolygon": "OutsidePolygons", "RepeatAlongBoundary": "PerimeterCurved", "CurvedAroundPolygon": "PerimeterCurved",
}


def _apply_placement(settings, placement, kind, notes):
    method = placement.get("method", "")
    offset = float(placement.get("offset") or 0)
    if kind == "point" and method in _QUADRANTS:
        name, x, y = _QUADRANTS[method]
        settings.placement = _enum(Qgis, "LabelPlacement", "OverPoint")
        quadrant = _enum(Qgis, "LabelQuadrantPosition", name)
        if hasattr(settings, "pointSettings"):
            point_settings = settings.pointSettings()
            point_settings.setQuadrant(quadrant)
            settings.setPointSettings(point_settings)
        else:
            settings.quadOffset = quadrant
        settings.xOffset, settings.yOffset = x * offset, y * offset
        settings.offsetUnits = _millimeters()
        return
    if kind == "line" and method:
        if "Horizontal" in method:
            settings.placement = _enum(Qgis, "LabelPlacement", "Horizontal")
        elif "Curved" in method:
            settings.placement = _enum(Qgis, "LabelPlacement", "Curved")
        elif "Perpendicular" in method:
            notes.append(tr("etiqueta perpendicular a la línea aproximada a paralela"))
        constrain = placement.get("constrain", "NoConstraint")
        flags = {"AboveLine": ("AboveLine", "MapOrientation"), "BelowLine": ("BelowLine", "MapOrientation"),
                 "LeftOfLine": ("AboveLine",), "RightOfLine": ("BelowLine",)}.get(constrain, ("AboveLine", "BelowLine", "MapOrientation"))
        if method.startswith("Centered"):
            flags = ("OnLine", "MapOrientation")
        line_settings = settings.lineSettings()
        line_settings.setPlacementFlags(_line_flags(*flags))
        settings.setLineSettings(line_settings)
    elif kind == "polygon":
        if method in _POLYGON_METHODS:
            settings.placement = _enum(Qgis, "LabelPlacement", _POLYGON_METHODS[method])
        if method == "CurvedInPolygon":
            notes.append(tr("etiqueta curva dentro del polígono aproximada a recta en ángulo libre"))
        if placement.get("outside") and method not in ("HorizontalAroundPolygon", "RepeatAlongBoundary", "CurvedAroundPolygon"):
            settings.setPolygonPlacementFlags(
                settings.polygonPlacementFlags() | _enum(Qgis, "LabelPolygonPlacementFlag", "AllowPlacementOutsideOfPolygon"))
    if placement.get("per_part"):
        if hasattr(settings, "labelPerPart"):
            settings.labelPerPart = True
        else:
            notes.append(tr("una etiqueta por parte: esta versión de QGIS no tiene la opción"))
    if offset:
        settings.dist = offset
        settings.distUnits = _millimeters()


# ---------------------------------------------------------------------------
# Maplex (fase 10)
# ---------------------------------------------------------------------------

def _millimeters():
    try:
        return _enum(Qgis, "RenderUnit", "Millimeters")
    except LabelError:
        from qgis.core import QgsUnitTypes

        return QgsUnitTypes.RenderMillimeters


def _apply_maplex(settings, config, kind, notes):
    mm = _millimeters()
    weight = config.get("feature_weight")
    if weight is not None:
        # ArcGIS: 0 = la etiqueta puede tapar la entidad; 1000 = nunca. QGIS: obstáculo con factor 0-2 (1 = normal).
        obstacle = settings.obstacleSettings()
        obstacle.setIsObstacle(float(weight) > 0)
        obstacle.setFactor(max(0.0, min(2.0, float(weight) / 500.0)))
        settings.setObstacleSettings(obstacle)
    thinning = settings.thinningSettings()
    buffer_pct = float(config.get("label_buffer") or 0)
    if buffer_pct:
        if hasattr(thinning, "setLabelMarginDistance"):
            size_mm = config["format"].size() * 0.352778 if config.get("format") is not None else ARCGIS_SIZE * 0.352778
            thinning.setLabelMarginDistance(size_mm * buffer_pct / 100.0)
            thinning.setLabelMarginDistanceUnit(mm)
        else:
            notes.append(tr("búfer de etiqueta: requiere QGIS 3.38 o posterior"))
    duplicates = config.get("remove_duplicates")
    if duplicates is not None and duplicates is not False:
        if hasattr(thinning, "setAllowDuplicateRemoval"):
            thinning.setAllowDuplicateRemoval(True)
            thinning.setMinimumDistanceToDuplicate(float(duplicates))
            thinning.setMinimumDistanceToDuplicateUnit(mm)
        else:
            notes.append(tr("quitar etiquetas duplicadas: requiere QGIS 3.38 o posterior"))
    if config.get("min_feature_size"):
        thinning.setMinimumFeatureSize(float(config["min_feature_size"]))
    settings.setThinningSettings(thinning)
    if kind == "line" and config.get("overrun"):
        line_settings = settings.lineSettings()
        line_settings.setOverrunDistance(float(config["overrun"]))
        line_settings.setOverrunDistanceUnit(mm)
        settings.setLineSettings(line_settings)
    if kind == "line" and config.get("repeat"):
        line_settings = settings.lineSettings()
        if hasattr(line_settings, "setRepeatDistance"):
            line_settings.setRepeatDistance(float(config["repeat"]))
            line_settings.setRepeatDistanceUnit(mm)
            settings.setLineSettings(line_settings)
        else:
            settings.repeatDistance = float(config["repeat"])
            settings.repeatDistanceUnit = mm


def _quoted(expression, is_expression):
    return expression if is_expression else '"' + expression.replace('"', '""') + '"'


def _literal(text):
    return "'" + str(text).replace("\\", "\\\\").replace("'", "''") + "'"


def parse_abbreviations(text):
    """Texto ``palabra=abreviatura`` (una por línea; ``#`` comenta) → lista de pares. Error si una línea no tiene ``=``."""
    pairs = []
    for number, line in enumerate((text or "").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise LabelError(tr("Abreviaturas, línea {number}: escribe palabra=abreviatura").format(number=number))
        word, short = (part.strip() for part in line.split("=", 1))
        if not word:
            raise LabelError(tr("Abreviaturas, línea {number}: falta la palabra").format(number=number))
        pairs.append([word, short])
    return pairs


def dictionaries_from_map(path):
    """Diccionarios de abreviaturas de Maplex de un mapa exportado (``.mapx``): ``{nombre: [[texto, abreviatura]]}``."""
    try:
        with open(path, encoding="utf-8-sig") as handle:
            document = json.load(handle)
    except (OSError, ValueError) as error:
        raise LabelError(tr("No se pudo leer el mapa de ArcGIS: {error}").format(error=error)) from error
    found, pending = {}, [document]
    while pending:
        item = pending.pop()
        if isinstance(item, list):
            pending.extend(item)
        elif isinstance(item, dict):
            if isinstance(item.get("maplexDictionary"), list):
                pairs = [[e["text"], e.get("abbreviation") or ""] for e in item["maplexDictionary"] if e.get("text")]
                if pairs:
                    found[item.get("name") or tr("Diccionario {v}").format(v=len(found) + 1)] = pairs
            else:
                pending.extend(item.values())
    if not found:
        raise LabelError(tr("El mapa no tiene diccionarios de abreviaturas de Maplex."))
    return found


def abbreviation_expression(expression, is_expression, pairs):
    """Reemplaza palabras completas por su abreviatura (diccionario de abreviaturas de Maplex).

    Maplex abrevia solo cuando la etiqueta no cabe; QGIS no lo sabe al armar el texto, así que se abrevia
    siempre (aproximación). Los límites de palabra son inicio/fin, espacio y puntuación (``\\b`` falla con
    letras acentuadas).
    """
    result = _quoted(expression, is_expression)
    for word, short in sorted(pairs, key=lambda pair: -len(pair[0])):  # primero las frases largas
        pattern = r"(^|[\s,;:(/-])" + re.escape(word) + r"(?=$|[\s,;:.)/-])"
        result = "regexp_replace({}, {}, {})".format(result, _literal(pattern), _literal("\\1" + short))
    return result


def key_numbers_for(layer, expression, is_expression, limit=1000, filter_expression="", start=1):
    """Numeración de claves de Maplex: un número por texto distinto, de arriba a abajo y de izquierda a derecha.

    Devuelve pares ``[número, texto]``. ArcGIS numera solo las etiquetas que no caben; aquí se numeran todas.
    ``filter_expression`` limita a las entidades de una clase; ``start`` es el primer número.
    """
    from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils, QgsFeatureRequest

    parsed = QgsExpression(_quoted(expression, is_expression))
    if parsed.hasParserError():
        raise LabelError(tr("Expresión no válida: {parserErrorString}").format(parserErrorString=parsed.parserErrorString()))
    context = QgsExpressionContext()
    context.appendScopes(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    parsed.prepare(context)
    found = {}
    request = QgsFeatureRequest()
    if filter_expression and not is_else(filter_expression):
        request.setFilterExpression(filter_expression)
    for feature in layer.getFeatures(request):
        context.setFeature(feature)
        value = parsed.evaluate(context)
        if value is None or str(value) == "" or str(value) == "NULL":
            continue
        geometry = feature.geometry()
        if geometry is None or geometry.isEmpty():
            continue
        point = geometry.pointOnSurface().asPoint()
        text = str(value)
        position = (-point.y(), point.x())
        if text not in found or position < found[text]:
            found[text] = position
        if len(found) > limit:
            raise LabelError(tr("Hay más de {limit} textos distintos: la numeración de claves es para pocas etiquetas.").format(limit=limit))
    ordered = sorted(found, key=lambda text: found[text])
    return [[index + start, text] for index, text in enumerate(ordered)]


def key_number_expression(expression, is_expression, pairs):
    base = "to_string({})".format(_quoted(expression, is_expression))
    entries = ", ".join("{}, {}".format(_literal(text), _literal(number)) for number, text in pairs)
    return "coalesce(map_get(map({}), {}), {})".format(entries, base, base)


def key_table_layer(pairs, name=tr("Tabla de claves")):
    """Capa sin geometría con ``numero`` y ``texto``: la tabla que acompaña a la numeración de claves."""
    from qgis.core import QgsFeature, QgsVectorLayer

    table = QgsVectorLayer("None?field=numero:integer&field=texto:string(254)", name, "memory")
    features = []
    for number, text in pairs:
        feature = QgsFeature(table.fields())
        feature.setAttributes([int(number), text])
        features.append(feature)
    table.dataProvider().addFeatures(features)
    table.updateExtents()
    return table


MAPLEX_PROPERTY = "simbologia_avanzada/labels_maplex"
#: Opciones que se guardan aparte porque QGIS solo ve el texto final (la expresión ya envuelta).
_TEXT_OPTIONS = ("abbreviations", "key_numbers", "stack", "truncate", "cim_placement")


def is_else(filter_expression):
    """``ELSE`` es el filtro de QGIS para "las entidades que ninguna otra regla etiqueta"."""
    return (filter_expression or "").strip().upper() == "ELSE"


def _number_class(layer, item, start=1):
    return key_numbers_for(layer, item["expression"], item.get("is_expression", False),
                           filter_expression=item.get("filter") or "", start=start)


def _with_key_numbers(layer, items):
    """Calcula la numeración de claves de cada clase; los números siguen de una clase a la siguiente."""
    result, start = [], 1
    for item in items:
        if item.get("key_numbers") is True:
            item = dict(item, key_numbers=_number_class(layer, item, start))
            start += len(item["key_numbers"])
        result.append(item)
    return result


def key_pairs(layer, config):
    """Pares ``[número, texto]`` de la tabla de claves, con la misma numeración que :func:`apply_labels`.

    Si ninguna clase tiene activada la numeración se numeran todas.
    """
    items = config if isinstance(config, list) else [config]
    chosen = [item for item in items if item.get("key_numbers")] or items
    pairs = []
    for item in chosen:
        pairs.extend(_number_class(layer, item, len(pairs) + 1))
    return pairs


def _extras(item, original, settings):
    """Lo que no se puede leer de vuelta del etiquetado nativo (``None`` si no hay nada)."""
    extras = {key: item[key] for key in _TEXT_OPTIONS if item.get(key)}
    if not extras:
        return None
    extras.update({"expression": original["expression"], "is_expression": bool(original.get("is_expression")),
                   "applied": settings.fieldName})
    return extras


def _check_filter(item, notes):
    from qgis.core import QgsExpression

    text = (item.get("filter") or "").strip()
    if text and not is_else(text):
        parsed = QgsExpression(text)
        if parsed.hasParserError():
            notes.append(tr("la consulta de la clase «{v}» no es válida en QGIS: {parserErrorString}").format(v=item['name'], parserErrorString=parsed.parserErrorString()))
    return text


def apply_labels(layer, config):
    """Pone el etiquetado nativo en la capa. Devuelve los avisos.

    ``config``: un dict (etiquetado simple), una lista de clases (reglas; cada una admite además ``name``,
    ``filter`` y ``enabled``) o ``None`` (apaga las etiquetas sin borrar sus clases, como ArcGIS Pro).
    ``key_numbers = True`` calcula la numeración de claves con las entidades de la capa.
    """
    notes = []
    if config is None:
        layer.setLabelsEnabled(False)
    else:
        from ..compat import geometry_kind

        kind = geometry_kind(layer)
        if isinstance(config, list):
            root = QgsRuleBasedLabeling.Rule(None)
            extras = []
            for index, (original, item) in enumerate(zip(config, _with_key_numbers(layer, config))):
                item = dict(item, name=item.get("name") or tr("Clase {v}").format(v=index + 1))
                try:
                    settings = build_settings(item, kind, notes)
                except LabelError as error:
                    raise LabelError(tr("Clase «{v}»: {error}").format(v=item['name'], error=error)) from error
                extras.append(_extras(item, original, settings))
                rule = QgsRuleBasedLabeling.Rule(settings)
                rule.setFilterExpression(_check_filter(item, notes))
                rule.setDescription(item["name"])
                rule.setActive(bool(item.get("enabled", True)))
                root.appendChild(rule)
            layer.setLabeling(QgsRuleBasedLabeling(root))
        else:
            item = _with_key_numbers(layer, [config])[0]
            settings = build_settings(item, kind, notes)
            layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
            extras = _extras(item, config, settings)
        if extras is None:
            layer.removeCustomProperty(MAPLEX_PROPERTY)
        else:
            layer.setCustomProperty(MAPLEX_PROPERTY, json.dumps(extras))
        layer.setLabelsEnabled(True)
    layer.triggerRepaint()
    return notes


def _stored_extras(layer):
    try:
        return json.loads(layer.customProperty(MAPLEX_PROPERTY, "") or "null")
    except ValueError:
        return None


def read_labels(layer):
    """Etiquetado simple actual de la capa → config, o ``None`` si no hay (o está apagado).

    Si el plugin envolvió la expresión (abreviaturas, numeración, apilado, truncado), se devuelve la expresión
    original con esas opciones, para que editar y reaplicar no las envuelva dos veces.
    """
    labeling = layer.labeling()
    if labeling is None or not layer.labelsEnabled() or labeling.type() != "simple":
        return None
    return _read_settings(labeling.settings(), _stored_extras(layer))


def read_label_classes(layer):
    """Clases de etiqueta de la capa ``(lista de configs, notas)``, aunque las etiquetas estén apagadas.

    El etiquetado simple es una sola clase sin nombre ni filtro. Lanza :class:`LabelError` si las reglas
    están anidadas o el etiquetado es de otro tipo: ArcGIS no tiene equivalente y el panel no lo puede editar.
    """
    labeling = layer.labeling()
    if labeling is None:
        return [], []
    extras = _stored_extras(layer)
    if labeling.type() == "simple":
        settings = labeling.settings()
        return ([_read_settings(settings, extras)] if settings.fieldName else []), []
    if labeling.type() != "rule-based":
        raise LabelError(tr("La capa usa un etiquetado de QGIS «{type}» que este panel no edita.").format(type=labeling.type()))
    root = labeling.rootRule()
    rules = root.children()
    if any(rule.children() or rule.settings() is None for rule in rules):
        raise LabelError(tr("La capa tiene reglas de etiquetado anidadas de QGIS que este panel no edita."))
    notes = []
    if not isinstance(extras, list) and rules:
        notes.append(tr("Reglas creadas en QGIS: si editas algo aquí, se rehacen con las opciones de este panel."))
    stored = extras if isinstance(extras, list) and len(extras) == len(rules) else [None] * len(rules)
    classes = []
    for index, (rule, extra) in enumerate(zip(rules, stored)):
        config = _read_settings(rule.settings(), extra)
        config["min_scale"] = config["min_scale"] or rule.minimumScale()
        config["max_scale"] = config["max_scale"] or rule.maximumScale()
        config["name"] = rule.description() or tr("Clase {v}").format(v=index + 1)
        config["filter"] = rule.filterExpression()
        config["enabled"] = rule.active()
        classes.append(config)
    return classes, notes


def _read_settings(s, extras):
    """``QgsPalLayerSettings`` + lo guardado por :func:`_extras` → config."""
    obstacle = s.obstacleSettings()
    thinning = s.thinningSettings()
    line_settings = s.lineSettings()
    config = {
        "expression": s.fieldName,
        "is_expression": s.isExpression,
        "format": s.format(),
        "min_scale": s.minimumScale if s.scaleVisibility else 0,
        "max_scale": s.maximumScale if s.scaleVisibility else 0,
        "overlap": s.displayAll,
        "priority": s.priority,
        "feature_weight": int(round(obstacle.factor() * 500)) if obstacle.isObstacle() else 0,
        "min_feature_size": thinning.minimumFeatureSize(),
        "overrun": line_settings.overrunDistance(),
        "repeat": line_settings.repeatDistance() if hasattr(line_settings, "repeatDistance") else s.repeatDistance,
    }
    if hasattr(thinning, "allowDuplicateRemoval") and thinning.allowDuplicateRemoval():
        config["remove_duplicates"] = thinning.minimumDistanceToDuplicate()
    if hasattr(thinning, "labelMarginDistance") and thinning.labelMarginDistance():
        size_mm = s.format().size() * 0.352778 or 1.0
        config["label_buffer"] = round(thinning.labelMarginDistance() / size_mm * 100.0, 1)
    if s.placement == _enum(Qgis, "LabelPlacement", "Curved"):
        config["curved"] = True
    callout = s.callout()
    if callout is not None and callout.enabled():
        config["callout"] = {"type": "line"}
    if isinstance(extras, dict) and extras.get("applied") == s.fieldName:
        config["expression"] = extras["expression"]
        config["is_expression"] = extras["is_expression"]
        for key in _TEXT_OPTIONS:
            if extras.get(key):
                config[key] = True if key == "key_numbers" else extras[key]
    return config


def from_cim_label_class(label_class, kind, maplex=False):
    """``CIMLabelClass`` (dict del CIM / .lyrx) → config de ``build_settings``. Devuelve ``(config, notas)``."""
    notes = []
    expression, converted = arcade_to_qgis(label_class.get("expression", ""))
    if not converted and label_class.get("expressionEngine") in ("Arcade", "JScript", "Python", "VBScript"):
        notes.append(tr("expresión {get} copiada tal cual: puede no ser válida en QGIS").format(get=label_class.get('expressionEngine')))
    text = default_format(kind)
    symbol = (label_class.get("textSymbol") or {}).get("symbol") or {}
    if symbol.get("fontFamilyName"):
        font = QFont(symbol["fontFamilyName"])
        style = (symbol.get("fontStyleName") or "").lower()
        font.setBold("bold" in style)
        font.setItalic("italic" in style)
        if symbol.get("letterSpacing"):  # porcentaje que se suma al ancho de cada letra
            font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 100 + float(symbol["letterSpacing"]))
        text.setFont(font)
    if symbol.get("textCase") == "Allcaps":
        text.setCapitalization(Qgis.Capitalization.AllUppercase)
    if symbol.get("height"):
        text.setSize(float(symbol["height"]))
    for layer_json in (symbol.get("symbol") or {}).get("symbolLayers") or []:
        if layer_json.get("type") == "CIMSolidFill" and layer_json.get("color"):
            from .cim import cim_color

            text.setColor(cim_color(layer_json["color"], notes))
            break
    halo = float(symbol.get("haloSize") or 0)
    if halo and "haloSymbol" in symbol:
        buffer = QgsTextBufferSettings()
        buffer.setEnabled(True)
        buffer.setSize(halo)
        buffer.setSizeUnit(text.sizeUnit())
        for layer_json in (symbol.get("haloSymbol") or {}).get("symbolLayers") or []:
            if layer_json.get("type") == "CIMSolidFill" and layer_json.get("color"):
                from .cim import cim_color

                buffer.setColor(cim_color(layer_json["color"], notes))
                break
        text.setBuffer(buffer)
    config = {
        "expression": expression,
        "is_expression": not converted,
        "format": text,
        "min_scale": float(label_class.get("minimumScale") or 0),
        "max_scale": float(label_class.get("maximumScale") or 0),
        "overlap": bool((label_class.get("standardLabelPlacementProperties") or {}).get("allowOverlappingLabels")),
        "curved": bool(((label_class.get("standardLabelPlacementProperties") or {}).get("lineLabelPosition") or {}).get("produceCurvedLabels")),
    }
    maplex_props = label_class.get("maplexLabelPlacementProperties") or {}
    if label_class.get("whereClause"):
        config["filter"] = label_class["whereClause"]
    if label_class.get("name"):
        config["name"] = label_class["name"]
    if maplex and maplex_props.get("canStackLabel"):
        stacking = maplex_props.get("labelStackingProperties") or {}
        config["stack"] = {"lines": int(stacking.get("maximumNumberOfLines", 3)), "chars": int(stacking.get("maximumNumberOfCharsPerLine", 24))}
    if maplex and maplex_props.get("canTruncateLabel"):
        config["truncate"] = {"max": max(int(maplex_props.get("truncationMinimumLength") or 1), DEFAULT_TRUNCATE_LENGTH),
                              "marker": maplex_props.get("truncationMarkerCharacter") or "."}
        notes.append(tr("truncado de etiquetas (Maplex) aproximado: se recorta a %d caracteres (ArcGIS recorta solo si no cabe)")
                     % config["truncate"]["max"])
    if maplex:
        _maplex_from_cim(maplex_props, config, kind, notes)
    callout = (label_class.get("textSymbol") or {}).get("symbol", {}).get("callout")
    if callout:
        kind_name = callout.get("type", "")
        if kind_name in ("CIMSimpleLineCallout", "CIMLineCallout", "CIMPointSymbolCallout"):
            config["callout"] = {"type": "line"}
        else:
            config["callout"] = {"type": "line"}
            notes.append(tr("llamada {kind_name} aproximada con una línea guía").format(kind_name=kind_name))
    return config, notes


POINT_TO_MM = 0.352778


def _distance_mm(props, value_key, unit_key, what, notes):
    """Distancia CIM → mm. Puntos (por defecto) se convierten; unidades de mapa no se pueden convertir aquí."""
    value = float(props.get(value_key) or 0)
    unit = str(props.get(unit_key) or "Point")
    if unit in ("Map", "MapUnits", "Meter", "Meters", "Kilometer", "Foot", "Feet", "Mile"):
        notes.append(tr("{what} en unidades de mapa ({value} {unit}) no se convierte: se usa el valor de QGIS").format(what=what, value=value, unit=unit))
        return None
    if unit == "Percentage":
        notes.append(tr("{what} en porcentaje ({value} %) no se convierte: se usa el valor de QGIS").format(what=what, value=value))
        return None
    if unit in ("MM", "Millimeter", "Millimeters"):
        return value
    if unit in ("Inch", "Inches"):
        return value * 25.4
    return value * POINT_TO_MM


def _maplex_from_cim(props, config, kind, notes):
    """Opciones de ``CIMMaplexLabelPlacementProperties`` → config (claves de la especificación pública del CIM)."""
    if "featureWeight" in props:
        config["feature_weight"] = int(props.get("featureWeight") or 0)
    if props.get("labelBuffer"):
        config["label_buffer"] = float(props["labelBuffer"])
    if props.get("thinDuplicateLabels"):
        distance = _distance_mm(props, "thinningDistance", "thinningDistanceUnit", tr("distancia entre duplicados"), notes)
        config["remove_duplicates"] = distance if distance is not None else 0.0
    if props.get("minimumSizeForLabeling"):
        size = _distance_mm(props, "minimumSizeForLabeling", "minimumFeatureSizeUnit", tr("tamaño mínimo de entidad"), notes)
        if size:
            config["min_feature_size"] = size
    if kind == "line" and props.get("canOverrunFeature"):
        overrun = _distance_mm(props, "maximumLabelOverrun", "maximumLabelOverrunUnit", "desbordamiento", notes)
        if overrun:
            config["overrun"] = overrun
    if kind == "line" and props.get("repeatLabel") and props.get("minimumRepetitionInterval"):
        repeat = _distance_mm(props, "minimumRepetitionInterval", "repetitionIntervalUnit", tr("intervalo de repetición"), notes)
        if repeat:
            config["repeat"] = repeat
    if props.get("neverRemoveLabel"):
        config["overlap"] = True  # se dibuja aunque no encuentre lugar libre
    placement = _placement_from_cim(props, kind, notes)
    if placement:
        config["cim_placement"] = placement
    if props.get("canAbbreviateLabel"):
        notes.append(tr("abreviaturas (Maplex): el diccionario '%s' está en el mapa, no en el .lyrx; "
                     "léelo de un .mapx o escríbelo en la pestaña Etiquetas") % (props.get("dictionaryName") or tr("sin nombre")))
    if props.get("canKeyNumberLabel"):
        config["key_numbers"] = True
        notes.append(tr("numeración de claves aproximada: se numeran todas las etiquetas (ArcGIS solo las que no caben)"))
    if props.get("canReduceFontSize"):
        notes.append(tr("reducir tamaño de fuente (Maplex) no tiene equivalente en QGIS: se omite"))
