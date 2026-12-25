"""Etiquetas de la capa → ``CIMLabelClass`` de ArcGIS Pro. Es el inverso de :func:`labels.from_cim_label_class`.

Se escriben las propiedades de los dos motores (estándar y Maplex), como hace ArcGIS Pro: el que se use lo decide el mapa.
"""

from qgis.core import Qgis
from qgis.PyQt.QtGui import QColor

from . import labels
from .cim_export import color_to_cim, points
from ..i18n import tr

MM = 72 / 25.4
LINE_METHODS = {"Line": "Straight", "Curved": "Curved", "Horizontal": "Horizontal"}


def _fill(color, opacity=1.0):
    return {"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMSolidFill", "enable": True, "color": color_to_cim(QColor(color), opacity)}]}


def _text_symbol(text, notes):
    font = text.font()
    style = " ".join(name for name, on in (("Bold", font.bold()), ("Italic", font.italic())) if on) or "Regular"
    size = points(text.size(), text.sizeUnit(), notes)
    symbol = {"type": "CIMTextSymbol", "fontFamilyName": font.family(), "fontStyleName": style, "height": size, "symbol": _fill(text.color(), text.opacity()),
              "horizontalAlignment": "Center", "verticalAlignment": "Center"}
    if font.underline():
        symbol["underline"] = True
    if font.strikeOut():
        symbol["strikethrough"] = True
    buffer = text.buffer()
    if buffer.enabled():
        symbol["haloSize"] = points(buffer.size(), buffer.sizeUnit(), notes)
        symbol["haloSymbol"] = _fill(buffer.color(), buffer.opacity())
    for present, name in ((text.background().enabled(), tr("fondo")), (text.shadow().enabled(), tr("sombra"))):
        if present:
            notes.append(tr("{name} de las etiquetas omitido").format(name=name))
    return symbol


def _placement_name(settings):
    names = ("Line", "Curved", "Horizontal", "OverPoint", "Free", "OutsidePolygons", "PerimeterCurved", "OrderedPositionsAroundPoint", "AroundPoint")
    return next((name for name in names if settings.placement == labels._enum(Qgis, "LabelPlacement", name)), "")


def _placement(settings, stored, kind):
    """``(propiedades Maplex, distancia en puntos)`` de la colocación nativa; ``stored`` es la importada, si la hay."""
    name = _placement_name(settings)
    result = {}
    if kind == "point":
        method = "AroundPoint"
        if name == "OverPoint":
            quadrant = settings.pointSettings().quadrant() if hasattr(settings, "pointSettings") else settings.quadOffset
            method = next((key for key, (side, _, _) in labels._QUADRANTS.items()
                           if quadrant == labels._enum(Qgis, "LabelQuadrantPosition", side)), "CenteredOnPoint")
            offset = points(max(abs(settings.xOffset), abs(settings.yOffset)), settings.offsetUnits, [])
        else:
            offset = points(settings.dist, settings.distUnits, [])
        result["pointPlacementMethod"] = method
        return result, offset
    offset = points(settings.dist, settings.distUnits, [])
    if kind == "line":
        flags = settings.lineSettings().placementFlags()
        has = {flag: bool(flags & labels._line_flags(flag)) for flag in ("OnLine", "AboveLine", "BelowLine", "MapOrientation")}
        style = LINE_METHODS.get(name, "Straight")
        centered = has["OnLine"] and not has["AboveLine"] and not has["BelowLine"]
        result["linePlacementMethod"] = f"Centered{style}OnLine" if centered else f"Offset{style}FromLine"
        if not centered and has["AboveLine"] != has["BelowLine"]:
            sides = ("AboveLine", "BelowLine") if has["MapOrientation"] else ("LeftOfLine", "RightOfLine")
            result["constrainOffset"] = sides[0] if has["AboveLine"] else sides[1]
        return result, offset
    methods = {"Free": "StraightInPolygon", "OutsidePolygons": "HorizontalAroundPolygon", "PerimeterCurved": "RepeatAlongBoundary"}
    result["polygonPlacementMethod"] = (stored or {}).get("method") or methods.get(name, "HorizontalInPolygon")
    if settings.polygonPlacementFlags() & labels._enum(Qgis, "LabelPolygonPlacementFlag", "AllowPlacementOutsideOfPolygon"):
        result["canPlaceLabelOutsidePolygon"] = True
    return result, offset


def _maplex(config, settings, kind, notes):
    result, offset = _placement(settings, config.get("cim_placement"), kind)
    result = {"type": "CIMMaplexLabelPlacementProperties", "featureType": kind.capitalize(), **result}

    def distance(key, value, unit_key):
        if value:
            result[key], result[unit_key] = round(float(value) * MM, 6), "Point"  # la configuración va en milímetros

    if offset:
        result["primaryOffset"], result["primaryOffsetUnit"] = offset, "Point"
    result["featureWeight"] = max(0, min(1000, int(config.get("feature_weight") or 0)))
    if config.get("label_buffer"):
        result["labelBuffer"] = round(config["label_buffer"])
    if config.get("remove_duplicates") is not None:
        result["thinDuplicateLabels"] = True
        distance("thinningDistance", config["remove_duplicates"], "thinningDistanceUnit")
    distance("minimumSizeForLabeling", config.get("min_feature_size"), "minimumFeatureSizeUnit")
    if kind == "line":
        if config.get("overrun"):
            result["canOverrunFeature"] = True
            distance("maximumLabelOverrun", config["overrun"], "maximumLabelOverrunUnit")
        if config.get("repeat"):
            result["repeatLabel"] = True
            distance("minimumRepetitionInterval", config["repeat"], "repetitionIntervalUnit")
    if config.get("overlap"):
        result["neverRemoveLabel"] = True
    if getattr(settings, "labelPerPart", False):
        result["multiPartOption"] = "OneLabelPerPart"
    if config.get("stack"):
        result["canStackLabel"] = True
        result["labelStackingProperties"] = {"type": "CIMMaplexLabelStackingProperties", "maximumNumberOfLines": int(config["stack"]["lines"]),
                                             "maximumNumberOfCharsPerLine": int(config["stack"]["chars"])}
    if config.get("truncate"):
        result.update(canTruncateLabel=True, truncationMinimumLength=int(config["truncate"]["max"]),
                      truncationMarkerCharacter=config["truncate"].get("marker") or ".")
    if config.get("key_numbers"):
        result["canKeyNumberLabel"] = True
    if config.get("abbreviations"):
        notes.append(tr("abreviaturas de las etiquetas omitidas: en ArcGIS el diccionario va en el mapa, no en la capa"))
    return result


def _standard(config, kind):
    result = {"type": "CIMStandardLabelPlacementProperties", "featureType": kind.capitalize(), "allowOverlappingLabels": bool(config.get("overlap"))}
    if kind == "line":
        curved = bool(config.get("curved"))
        result["lineLabelPosition"] = {"type": "CIMStandardLineLabelPosition", "above": True, "inLine": True, "parallel": True, "produceCurvedLabels": curved}
    return result


def label_classes(layer, kind, to_arcade, to_sql, notes):
    """``labelClasses`` de la capa (vacía si las etiquetas están apagadas). Lo que no se puede convertir va a ``notes``."""
    if not layer.labelsEnabled() or layer.labeling() is None:
        return []
    try:
        configs, _ = labels.read_label_classes(layer)
    except labels.LabelError as error:
        notes.append(tr("etiquetas omitidas: {error}").format(error=error))
        return []
    labeling = layer.labeling()
    if labeling.type() == "simple":
        settings = [labeling.settings()]
    else:
        root = labeling.rootRule()  # se guarda: sus reglas dependen de él
        settings = [rule.settings() for rule in root.children()]
    result = []
    for index, (config, native) in enumerate(zip(configs, settings)):
        name = config.get("name") or tr("Clase {v}").format(v=index + 1)
        try:
            expression = to_arcade(config["expression"], config["is_expression"], layer)
        except ValueError as error:
            notes.append(tr("etiquetas «{name}» omitidas: {error}").format(name=name, error=error))
            continue
        local = []
        item = {
            "type": "CIMLabelClass", "name": name, "expression": expression, "expressionEngine": "Arcade", "expressionTitle": "Custom",
            "featuresToLabel": "AllVisibleFeatures", "priority": index + 1, "visibility": bool(config.get("enabled", True)),
            "minimumScale": float(config.get("min_scale") or 0), "maximumScale": float(config.get("max_scale") or 0),
            "textSymbol": {"type": "CIMSymbolReference", "symbol": _text_symbol(config["format"], local)},
            "standardLabelPlacementProperties": _standard(config, kind), "maplexLabelPlacementProperties": _maplex(config, native, kind, local),
        }
        clause = (config.get("filter") or "").strip()
        if labels.is_else(clause):
            others = [c["filter"].strip() for c in configs if c.get("enabled", True) and (c.get("filter") or "").strip() and not labels.is_else(c["filter"])]
            clause = " AND ".join(f"NOT ({other})" for other in others)
        if clause:
            item["whereClause"] = to_sql(clause, layer, tr("consulta de la clase de etiqueta «{name}»").format(name=name), local)
        if config.get("callout"):
            local.append(tr("línea guía de las etiquetas omitida"))
        if native.dataDefinedProperties().hasActiveProperties():
            local.append(tr("propiedades definidas por datos de las etiquetas omitidas"))
        notes.extend(local)
        result.append(item)
    return result
