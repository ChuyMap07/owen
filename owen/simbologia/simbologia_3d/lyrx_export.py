"""Simbología 3D guardada en la capa → propiedades 3D de una capa CIM (lo contrario de ``lyrx``).

``add_3d`` completa la definición que ya armó el exportador 2D. Recibe de él la función que pasa expresiones a
Arcade, para no depender del resto del complemento. Las claves salen de la especificación pública del CIM.
"""

from . import stored_options
from .options import DEFAULTS, UNITS
from .i18n import tr

_UNIT_CODES = {"m": 9001, "ft": 9002, "km": 9036}
_EXTRUSIONS = {"base": "Base", "min": "MinZ", "max": "MaxZ", "absolute": "Absolute"}
_CULLING = {"none": "None", "back": "Backface", "front": "Frontface"}
_LINES = {"strip": "Strip", "wall": "Wall", "square": "Square", "rectangle": "Rectangle"}
_ANCHORS = {"bottom": "Bottom", "center": "Center", "top": "Top"}
_SHAPES = {"cone": "Cone", "cube": "Cube", "cylinder": "Cylinder", "sphere": "Sphere"}
_SYMBOLS = {"point": "CIMPointSymbol", "line": "CIMLineSymbol", "polygon": "CIMPolygonSymbol"}


def _info(text):
    return {"type": "CIMExpressionInfo", "title": "Custom", "expression": text, "returnType": "Numeric"}


def _scaled(text, factor):
    return text if factor == 1 else f"({text}) * {factor:g}"


def _arcade(source, layer, to_arcade, what, notes):
    """Campo o expresión → Arcade; ``""`` (con aviso) si no se puede pasar."""
    is_expression = layer.fields().indexFromName(source) < 0
    try:
        return to_arcade(source, is_expression, layer)
    except ValueError as error:
        notes.append(tr("{what} omitida: {error}").format(what=what, error=error))
        return ""


def _symbols(data, kind):
    """Símbolos principales de un renderizador CIM (sin entrar en los gráficos de los marcadores)."""
    if isinstance(data, dict):
        if data.get("type") == kind:
            return [data]
        data = list(data.values())
    return [found for item in data for found in _symbols(item, kind)] if isinstance(data, list) else []


def _main_color(data):
    """Color del primer relleno de un símbolo o, si no tiene, el de su primer trazo."""
    found = {}

    def walk(item):
        if isinstance(item, dict):
            if isinstance(item.get("color"), dict):
                found.setdefault("fill" if "Fill" in str(item.get("type")) else "other", item["color"])
            item = list(item.values())
        if isinstance(item, list):
            for child in item:
                walk(child)

    walk(data.get("symbolLayers"))
    return found.get("fill") or found.get("other")


def _single_color(options):
    if options["color_source"] != "single":
        return None
    from qgis.PyQt.QtGui import QColor

    color = QColor(options["color"])
    return {"type": "CIMRGBColor", "values": [color.red(), color.green(), color.blue(), round(color.alphaF() * 100, 2)]}


def _marker(symbol, options, color, notes):
    shape = options["shape"]
    if shape == "billboard":
        for layer in symbol.get("symbolLayers") or []:
            layer["billboardMode3D"] = "FaceNearPlane"
        return
    if shape not in _SHAPES:
        notes.append(tr("el modelo 3D no va en el archivo: elígelo en ArcGIS") if shape == "model"
                     else tr("ArcGIS no tiene las formas Plano ni Aro: se dejó el símbolo 2D"))
        return
    marker = {
        "type": "CIMglTFMarker3D", "enable": True, "primitiveShapeType": _SHAPES[shape],
        "size": options["height"], "width": options["width"], "depth": options["width"],
        "anchorPoint": {"x": 0, "y": 0, "z": -0.5 if options["anchor_base"] else 0}, "anchorPointUnits": "Relative",
        "angleX": options["tilt"], "angleY": options["roll"], "rotation": options["heading"], "rotateClockwise": True,
        "dominantSizeAxis3D": "Z", "billboardMode3D": "None",
    }
    color = color or _main_color(symbol)
    if color is not None:
        marker["tintColor"] = color
    symbol.update(symbolLayers=[marker], useRealWorldSymbolSizes=True)
    notes.append(tr("la forma 3D «{v}» va sin comprobar en ArcGIS Pro: si no aparece, elígela en la galería de símbolos 3D").format(v=_SHAPES[shape]))


def _line(symbol, options, color):
    strokes = [layer for layer in symbol.get("symbolLayers") or [] if layer.get("type") == "CIMSolidStroke"]
    if not strokes:
        return
    style = options["line_style"]
    for stroke in strokes[1:]:
        stroke["enable"] = False  # en 3D es un solo perfil: el contorno del símbolo 2D lo taparía
    stroke = strokes[0]
    main = color or stroke.get("color")
    stroke.update(lineStyle3D=_LINES[style], width=options["line_height" if style == "wall" else "line_width"],
                  anchor3D=_ANCHORS[options["line_anchor"]], closeCaps3D=True, color=main)
    if style == "rectangle":
        stroke["height3D"] = options["line_height"]
    symbol["useRealWorldSymbolSizes"] = True


def _height_variable(definition, options, text, notes):
    """En QGIS la extrusión de un punto es el alto de su forma; en ArcGIS sería una línea vertical."""
    renderer = definition["renderer"]
    variables = renderer.get("visualVariables") or []
    if any(item.get("type") == "CIMSizeVisualVariable" for item in variables) or renderer.get("type") == "CIMProportionalRenderer":
        notes.append(tr("alto 3D por atributo omitido: la simbología ya varía el tamaño por otro campo"))
        return
    renderer["visualVariables"] = variables + [{
        "type": "CIMSizeVisualVariable", "variableType": "Expression", "axis": "AllAxes" if options["proportional"] else "HeightAxis",
        "valueExpressionInfo": _info(text), "valueUnits": {"uwkid": _UNIT_CODES[options["unit"]]},
    }]


def _elevation(definition, options, layer, to_arcade, notes):
    from qgis.core import QgsWkbTypes

    definition["layerElevation"] = {"type": "CIMLayerElevationSurface", "offsetZ": options["offset"]}
    if options["altitude"] == "ground" and not options["elevation"]:
        definition["featureElevationExpression"] = "0"
        return
    if options["altitude"] != "absolute":
        notes.append(tr("la superficie de la escena no va en el archivo: en ArcGIS elige Elevación → Relativa al suelo"))
    text = _arcade(options["elevation"], layer, to_arcade, tr("elevación por campo"), notes) if options["elevation"] else ""
    if not text:
        definition["featureElevationExpression"] = "Shape.Z"
        return
    if QgsWkbTypes.hasZ(layer.wkbType()) and options["altitude"] != "ground":
        notes.append(tr("la elevación por campo reemplaza en ArcGIS a la Z de la geometría; en QGIS se suman"))
    definition["featureElevationExpressionInfo"] = _info(_scaled(text, UNITS[options["unit"]]))


def add_3d(definition, layer, kind, to_arcade, notes):
    """Agrega a una ``CIMFeatureLayer`` la simbología 3D de la capa, si tiene. Devuelve ``True`` si la agregó."""
    stored = stored_options(layer)
    if stored is None:
        return False
    options = {**DEFAULTS, **stored}
    _elevation(definition, options, layer, to_arcade, notes)
    definition["layer3DProperties"] = {
        "type": "CIM3DLayerProperties", "castShadows": True, "isLayerLit": options["material"] != "flat",
        "layerFaceCulling": _CULLING[options["culling"]], "verticalExaggeration": 1,
    }

    text = ""
    if options["extrusion"] == "parts":
        notes.append(tr("los edificios de la galería no van en el archivo: elígelos en la galería de ArcGIS"))
    elif options["extrusion"] != "none":
        text = _arcade(options["expression"], layer, to_arcade, tr("extrusión"), notes)
    if text:
        text = _scaled(text, options["exaggeration"])
        if kind == "point" and options["shape"] in _SHAPES:
            _height_variable(definition, options, text, notes)
        else:
            definition["extrusion"] = {
                "type": "CIMFeatureExtrusion", "extrusionType": _EXTRUSIONS[options["extrusion"]],
                "extrusionExpressionInfo": _info(text), "extrusionUnit": {"uwkid": _UNIT_CODES[options["unit"]]},
            }

    color = _single_color(options)
    for symbol in _symbols(definition["renderer"], _SYMBOLS[kind]):
        if kind == "point":
            _marker(symbol, options, color, notes)
        elif kind == "line" and options["line_style"] != "simple":
            _line(symbol, options, color)
        elif kind == "polygon" and color is not None:
            for item in symbol.get("symbolLayers") or []:
                if item.get("type") == "CIMSolidFill":
                    item["color"] = color
    if options["material"] not in ("matte", "flat"):
        notes.append(tr("material 3D (brillo, metal, ilustrado o textura) omitido: ArcGIS usa el color"))
    if kind == "polygon" and options["extrusion"] not in ("none", "parts") and options["faces"] != "both":
        notes.append(tr("ArcGIS dibuja siempre muros y techo de la extrusión"))
    if options["edges"] and kind == "polygon":
        notes.append(tr("bordes 3D omitidos: en ArcGIS los da el contorno del símbolo"))
    return True
