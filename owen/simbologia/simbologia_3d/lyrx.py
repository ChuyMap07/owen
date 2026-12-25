"""Propiedades 3D de una capa de ArcGIS Pro (``.lyrx``) → opciones de ``engine``.

Las claves salen de la especificación pública del CIM (github.com/Esri/cim-spec, ``docs/v3``).
"""

import json
import re
from .i18n import tr

#: Unidades lineales (código EPSG) → unidad del panel.
_UNITS = {9001: "m", 9002: "ft", 9003: "ft", 9036: "km"}
_EXTRUSIONS = {"Base": "base", "MinZ": "min", "MaxZ": "max", "Absolute": "absolute"}
_CULLING = {"None": "none", "Backface": "back", "Frontface": "front"}
_LINES = {"Tube": "square", "Strip": "strip", "Wall": "wall", "Square": "square", "Rectangle": "rectangle"}
_ANCHORS = {"Center": "center", "Bottom": "bottom", "Top": "top"}
_SHAPES = {"Cone": "cone", "Cube": "cube", "Cylinder": "cylinder", "Sphere": "sphere"}
#: ``Shape.Z`` y su forma en Arcade: la elevación es la Z de la geometría.
_SHAPE_Z = re.compile(r"\s*(\[?Shape\]?\.Z|Geometry\(\$feature\)\.Z)\s*;?\s*", re.IGNORECASE)
_TOKEN = re.compile(r"\$feature\.(\w+)|\$feature\[\s*[\"']([^\"']+)[\"']\s*\]|\[([^\[\]]+)\]")


def read(path):
    try:
        with open(path, encoding="utf-8-sig") as handle:
            return json.load(handle)
    except (OSError, ValueError) as error:
        raise ValueError(tr("No se pudo leer la capa de ArcGIS: {error}").format(error=error)) from error


def to_expression(text):
    """Campos y aritmética de Arcade o VBScript → expresión de QGIS; ``None`` si tiene algo más."""
    text = re.sub(r"^\s*return\s+", "", (text or "").strip()).rstrip("; \n")
    rest = _TOKEN.sub("1", text)
    if not text or not re.fullmatch(r"[\d\s.+\-*/()]+", rest):
        return None

    def column(match):
        name = next(group for group in match.groups() if group)
        return '"' + name.replace('"', '""') + '"'

    return _TOKEN.sub(column, text)


def _expression(definition, key, what, notes):
    info = definition.get(key + "Info") or {}
    text = info.get("expression") or definition.get(key) or ""
    if not text.strip() or _SHAPE_Z.fullmatch(text):
        return ""
    converted = to_expression(text)
    if converted is None:
        notes.append(tr("la expresión de {what} «{text}» no se convierte: escríbela en el panel").format(what=what, text=text))
        return ""
    return converted


def _unit(value, notes):
    code = (value or {}).get("uwkid") or (value or {}).get("wkid")
    if code is None:
        return "m"
    if code not in _UNITS:
        notes.append(tr("la unidad de extrusión {code} no está en el panel: se usaron metros").format(code=code))
    return _UNITS.get(code, "m")


def _first_symbol(renderer):
    """Primer símbolo del renderizador (el estilo 3D es el mismo en todas las clases del panel)."""
    candidates = [renderer.get("symbol")]
    for group in renderer.get("groups") or []:
        candidates += [item.get("symbol") for item in group.get("classes") or []]
    candidates += [item.get("symbol") for item in renderer.get("breaks") or []]
    candidates.append(renderer.get("defaultSymbol"))
    for reference in candidates:
        symbol = (reference or {}).get("symbol") if isinstance(reference, dict) else None
        if symbol:
            return symbol
    return {}


def _marker(layer, real_size, options, notes):
    kind = layer.get("primitiveShapeType") or "Unknown"
    if kind in _SHAPES:
        options["shape"] = _SHAPES[kind]
    else:
        notes.append(tr("el modelo 3D del símbolo no se importa: guárdalo como glTF y elígelo en el panel")
                     if kind == "Unknown" else tr("QGIS no tiene la forma «{kind}»: elige otra o un modelo glTF").format(kind=kind))
    if "z" in (layer.get("anchorPoint") or {}):
        options["anchor_base"] = float(layer["anchorPoint"]["z"]) < 0
    size = float(layer.get("size") or 0)
    if size and real_size:
        options["height"] = size
        options["width"] = float(layer.get("width") or size)
    elif size:
        notes.append(tr("el tamaño del símbolo está en puntos de pantalla y QGIS usa metros: ajústalo en el panel"))
    options["tilt"], options["roll"] = float(layer.get("angleX") or 0), float(layer.get("angleY") or 0)
    rotation = float(layer.get("rotation") or 0)
    options["heading"] = rotation if layer.get("rotateClockwise") else -rotation


def _stroke(layer, real_size, options, notes):
    style = layer.get("lineStyle3D")
    if style is None:
        return
    if style == "Tube":
        notes.append(tr("QGIS no tiene líneas de tubo redondo: se usó el perfil cuadrado"))
    options["line_style"] = _LINES.get(style, "strip")
    options["line_anchor"] = _ANCHORS.get(layer.get("anchor3D"), "center")
    width = float(layer.get("width") or 0)
    if not real_size:
        notes.append(tr("el ancho de la línea está en puntos de pantalla y QGIS usa metros: ajústalo en el panel"))
        return
    options["line_width"] = width or 1.0
    options["line_height"] = width if style == "Wall" else float(layer.get("height3D") or width)


def options_from_document(document):
    """``(opciones, avisos)``; las opciones son ``None`` si la capa no trae nada de 3D."""
    definitions = document.get("layerDefinitions") or [document]
    definition = next((item for item in definitions if item.get("renderer")), None)
    if definition is None:
        raise ValueError(tr("El archivo .lyrx no contiene una capa de entidades con simbología."))
    options, notes = {}, []

    extrusion = definition.get("extrusion") or {}
    mode = _EXTRUSIONS.get(extrusion.get("extrusionType"))
    if mode:
        text = _expression(extrusion, "extrusionExpression", tr("extrusión"), notes)
        if text:
            options.update(extrusion=mode, expression=text, unit=_unit(extrusion.get("extrusionUnit"), notes))

    for variable in (definition.get("renderer") or {}).get("visualVariables") or []:
        if variable.get("type") == "CIMSizeVisualVariable" and variable.get("axis") == "HeightAxis" and not mode:
            text = _expression(variable, "valueExpression", tr("altura"), notes)
            if text and variable.get("variableType") == "Expression":
                options.update(extrusion="base", expression=text, unit=_unit(variable.get("valueUnits"), notes))

    elevation = definition.get("layerElevation") or {}
    symbol = _first_symbol(definition.get("renderer") or {})
    real_size = bool(symbol.get("useRealWorldSymbolSizes"))
    marker_found = False
    for layer in symbol.get("symbolLayers") or []:
        if layer.get("enable") is False:
            continue
        if layer.get("type") == "CIMglTFMarker3D" and not marker_found:
            marker_found = True
            _marker(layer, real_size, options, notes)
        elif layer.get("type") == "CIMSolidStroke" and symbol.get("type") == "CIMLineSymbol" and "line_style" not in options:
            _stroke(layer, real_size, options, notes)
        elif layer.get("type") == "CIMProceduralSymbolLayer":
            notes.append(tr("los símbolos por reglas (CityEngine) no existen en QGIS"))
        elif layer.get("type") == "CIMWaterFill":
            notes.append(tr("el relleno de agua animada no existe en QGIS: se usó el color"))
        elif layer.get("type") == "CIMMaterialSymbolLayer":
            notes.append(tr("los materiales de multiparche se toman como un color"))

    properties = definition.get("layer3DProperties") or {}
    culling = _CULLING.get(properties.get("layerFaceCulling"))
    offset = float(elevation.get("offsetZ") or 0)
    if not options and not offset and not marker_found:
        return None, notes

    # Lo que sigue también está en capas de mapas 2D: solo se usa si la capa tiene algo propio de 3D.
    options["offset"] = offset
    text = definition.get("featureElevationExpression") or ""
    info = (definition.get("featureElevationExpressionInfo") or {}).get("expression") or text
    if info.strip() in ("", "0"):
        options["altitude"] = "ground"
    else:
        options["altitude"] = "relative" if elevation.get("elevationSurfaceLayerURI") else "absolute"
        options["elevation"] = _expression(definition, "featureElevationExpression", tr("elevación"), notes)
    if culling:
        options["culling"] = culling
    if properties.get("isLayerLit") is False:
        options["material"] = "flat"
    exaggeration = float(properties.get("verticalExaggeration") or 1)
    if exaggeration != 1:
        options["exaggeration"] = exaggeration
    if properties.get("maxDistance") and float(properties["maxDistance"]) > 0:
        notes.append(tr("QGIS no oculta una capa 3D por distancia a la cámara"))
    return options, notes


def options_from_lyrx(path):
    return options_from_document(read(path))
