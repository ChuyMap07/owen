"""Opciones de simbología 3D → renderizador 3D nativo de una capa vectorial.

Los colores salen de la simbología 2D (una regla 3D por clase) o de un color único. La altura y la
elevación pueden depender de un campo: en polígonos, con las propiedades definidas por datos de QGIS;
en puntos y líneas QGIS no las tiene, así que se crea una regla por valor (o por intervalo si hay muchos).
"""

import hashlib
import json

from qgis._3d import (
    Qgs3DTypes,
    QgsGoochMaterialSettings,
    QgsLine3DSymbol,
    QgsPhongMaterialSettings,
    QgsPhongTexturedMaterialSettings,
    QgsPoint3DSymbol,
    QgsPolygon3DSymbol,
    QgsRuleBased3DRenderer,
    QgsSimpleLineMaterialSettings,
    QgsVectorLayer3DRenderer,
)
from qgis.core import (
    Qgis,
    QgsAbstract3DSymbol,
    QgsExpression,
    QgsExpressionContext,
    QgsExpressionContextUtils,
    QgsFeatureRequest,
    QgsProperty,
    QgsPropertyCollection,
    QgsPropertyDefinition,
    QgsReadWriteContext,
    QgsSymbolLayer,
    QgsWkbTypes,
)
from qgis.PyQt import sip
from qgis.PyQt.QtGui import QColor, QImageReader, QMatrix4x4, QVector3D
from qgis.PyQt.QtXml import QDomDocument

from ...core import symbol3d
from . import CONFIG_KEY, stored_options
from .options import DEFAULTS, UNITS
from .i18n import tr

#: Con más valores distintos que ``EXACT`` se agrupa en ``BINS`` intervalos iguales.
EXACT, BINS = 60, 40
#: Límites cuando la altura y la elevación varían a la vez (las reglas se multiplican).
EXACT_BOTH, BINS_BOTH = 12, 8
WALL_THICKNESS = 0.05
EPSILON = 1e-9


class Symbology3DError(ValueError):
    """Error con un mensaje para el usuario."""


def _set_material(symbol, material):
    getattr(symbol, "setMaterialSettings", getattr(symbol, "setMaterial", None))(material)          # hasta QGIS 3.28 se llamaba setMaterial


def _member(owner, scoped, name):
    """Miembro de una enumeración que en unas versiones está anidada y en otras no."""
    return getattr(getattr(owner, scoped, owner), name)


# -- configuración guardada en la capa ---------------------------------------------------


def load_options(layer):
    """Opciones guardadas en la capa, o ``None`` si no tiene simbología 3D de este panel."""
    stored = stored_options(layer)
    return None if stored is None else {**DEFAULTS, **stored}


def geometry_type(layer):
    """``"point"``, ``"line"``, ``"polygon"`` o ``None``."""
    kind = QgsWkbTypes.geometryType(layer.wkbType())
    names = {"Point": "point", "Line": "line", "Polygon": "polygon"}
    for name, result in names.items():
        if kind == (getattr(Qgis.GeometryType, name) if hasattr(Qgis, "GeometryType") else getattr(QgsWkbTypes, name + "Geometry")):
            return result
    return None


# -- clases de la simbología 2D -------------------------------------------------------------


def _quoted_attribute(name, layer):
    return QgsExpression.quotedColumnRef(name) if layer.fields().indexFromName(name) >= 0 else f"({name})"


def _not_matching(filters):
    """Filtro de "todo lo demás": lo que no cumple ninguno (un nulo tampoco cumple)."""
    return " AND ".join(f"NOT coalesce({item}, false)" for item in filters) or "true"


def _category_classes(renderer, layer):
    attribute = _quoted_attribute(renderer.classAttribute(), layer)
    filters, others, result = [], [], []
    for category in renderer.categories():
        value = category.value()
        values = value if isinstance(value, (list, tuple)) else [value]
        values = [item for item in values if not _is_empty(item)]
        if not values:
            others.append(category)
            continue
        text = f"{attribute} IN ({', '.join(QgsExpression.quotedValue(item) for item in values)})"
        filters.append(text)
        if category.renderState():
            result.append((text, category.label(), category.symbol().clone()))
    # La categoría sin valor recibe los nulos y todo lo que no está en la lista.
    for category in others[:1]:
        if category.renderState():
            result.append((_not_matching(filters), category.label() or tr("Todos los demás"), category.symbol().clone()))
    return result


def _is_empty(value):
    return value is None or value == "" or (hasattr(value, "isNull") and value.isNull())


def _range_classes(renderer, layer):
    attribute = _quoted_attribute(renderer.classAttribute(), layer)
    result, uppers = [], set()
    for item in renderer.ranges():
        # Un valor en el corte es de la primera clase que lo incluye, como en el mapa 2D.
        operator = ">" if item.lowerValue() in uppers else ">="
        uppers.add(item.upperValue())
        if item.renderState():
            text = f"{attribute} {operator} {item.lowerValue()!r} AND {attribute} <= {item.upperValue()!r}"
            result.append((text, item.label(), item.symbol().clone()))
    return result


def _rule_classes(rule, notes, parent=""):
    result, active = [], []
    children = [child for child in rule.children() if child.active()]
    for child in children:
        if not child.isElse():
            active.append(f"({child.filterExpression() or 'true'})")
    for child in children:
        own = _not_matching(active) if child.isElse() else child.filterExpression()
        text = " AND ".join(f"({part})" for part in (parent, own) if part)
        if child.minimumScale() or child.maximumScale():
            notes.append(tr("los rangos de escala de las reglas no existen en 3D"))
        if child.symbol() is not None:
            result.append((text, child.label(), child.symbol().clone()))
        result.extend(_rule_classes(child, notes, text))
    return result


def symbol_classes(layer, notes):
    """Clases de la simbología 2D: lista de ``(filtro, etiqueta, símbolo)``, o ``None`` si no tiene clases.

    Los símbolos son copias: los originales mueren con la lista de clases que devuelve QGIS.
    """
    renderer = layer.renderer()
    kind = renderer.type() if renderer is not None else ""
    if kind == "singleSymbol":
        return [("", "", renderer.symbol().clone())]
    if kind == "categorizedSymbol":
        return _category_classes(renderer, layer)
    if kind == "graduatedSymbol":
        return _range_classes(renderer, layer)
    if kind == "RuleRenderer":
        return _rule_classes(renderer.rootRule(), notes)
    embedded = getattr(renderer, "embeddedRenderer", None)
    notes.append(
        tr("la simbología 2D agrupa o transforma las entidades y no tiene un color por clase para 3D: se usa el color único")
        if embedded is not None and embedded() is not None
        else tr("la simbología 2D de esta capa no tiene clases: se usa el color único")
    )
    return None


def _symbol_color(symbol):
    color = QColor(symbol.color())
    if color.alpha() == 0:
        color.setAlpha(255)
    color.setAlphaF(color.alphaF() * symbol.opacity())
    return color


def _color_expression(symbol, notes):
    """Color por atributo del símbolo 2D (pestaña Variar), como expresión; ``""`` si no tiene."""
    for index in range(symbol.symbolLayerCount()):
        properties = symbol.symbolLayer(index).dataDefinedProperties()
        for name in ("FillColor", "StrokeColor"):
            scoped = getattr(QgsSymbolLayer, "Property", QgsSymbolLayer)
            key = getattr(scoped, name, None)
            if key is None:
                key = getattr(QgsSymbolLayer, "Property" + name)
            prop = properties.property(key)
            if not prop or not prop.isActive():
                continue
            text = prop.asExpression()
            if prop.transformer() is not None:
                text = prop.transformer().toExpression(text)
            if "@" in text:
                notes.append(tr("el color por atributo usa variables del mapa 2D que no existen en 3D"))
                return ""
            return text
    return ""


# -- alturas ------------------------------------------------------------------------------------


def _metres(options, name):
    return float(options[name])


def _number(text):
    return f"coalesce(to_real({text}), 0)"


def _as_expression(text, layer):
    """El texto puede ser el nombre de un campo o una expresión."""
    text = (text or "").strip()
    if not text:
        return ""
    if layer.fields().indexFromName(text) >= 0:
        return QgsExpression.quotedColumnRef(text)
    parsed = QgsExpression(text)
    if parsed.hasParserError():
        raise Symbology3DError(tr("La expresión «{text}» no es válida: {strip}").format(text=text, strip=parsed.parserErrorString().strip()))
    missing = [name for name in parsed.referencedColumns()
               if name != QgsFeatureRequest.ALL_ATTRIBUTES and layer.fields().indexFromName(name) < 0]
    if missing:
        raise Symbology3DError(tr("La capa no tiene los campos: ") + ", ".join(sorted(missing)))
    return text


def elevation_expression(options, layer):
    """Elevación que se suma a cada entidad, o ``""`` si es constante (solo el desplazamiento)."""
    text = _as_expression(options["elevation"], layer)
    if not text:
        return ""
    return f"{_number(text)} * {UNITS[options['unit']]!r} + {_metres(options, 'offset')!r}"


def extrusion_expression(options, layer, notes):
    """Altura de extrusión en metros, o ``""`` si no hay extrusión."""
    mode = options["extrusion"]
    if mode == "none":
        return ""
    text = _as_expression(options["expression"], layer)
    if mode == "parts" and not text:
        return ""  # cada parte tiene su altura
    if not text:
        raise Symbology3DError(tr("Elige un campo o escribe una expresión para la extrusión."))
    value = f"{_number(text)} * {UNITS[options['unit']]!r}"
    uses_z = QgsWkbTypes.hasZ(layer.wkbType()) and options["altitude"] != "ground"
    if mode == "absolute":
        base = elevation_expression(options, layer) or repr(_metres(options, "offset"))
        if options["altitude"] != "absolute":
            notes.append(tr("la extrusión absoluta solo llega a la altura exacta con la elevación «Absoluta»"))
        value = f"{value} - ({base})" + (" - coalesce(z_min($geometry), 0)" if uses_z else "")
    elif mode == "max" and uses_z:
        value = f"{value} + coalesce(z_max($geometry) - z_min($geometry), 0)"
    if uses_z and mode in ("min", "max", "absolute"):
        notes.append(tr("en geometrías inclinadas QGIS sube cada vértice por igual y el techo no queda plano"))
    exaggeration = float(options["exaggeration"])
    return value if exaggeration == 1 else f"({value}) * {exaggeration!r}"


def _evaluate(layer, expression):
    parsed = QgsExpression(expression)
    context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    parsed.prepare(context)
    request = QgsFeatureRequest()
    if not parsed.needsGeometry():
        flags = getattr(Qgis, "FeatureRequestFlag", None)
        request.setFlags(flags.NoGeometry if hasattr(flags, "NoGeometry") else QgsFeatureRequest.NoGeometry)
    values = []
    for feature in layer.getFeatures(request):
        context.setFeature(feature)
        value = parsed.evaluate(context)
        if parsed.hasEvalError():
            raise Symbology3DError(tr("No se pudo calcular la altura: {strip}").format(strip=parsed.evalErrorString().strip()))
        values.append(float(value or 0))
    return values


def _axis(expression, values, exact, bins):
    """Agrupa los valores: lista de ``(filtro, valor)`` y, para cada valor, su posición en la lista."""
    distinct = sorted(set(values))
    if len(distinct) <= exact:
        groups = []
        for value in distinct:
            margin = max(abs(value), 1.0) * EPSILON
            groups.append((f"({expression}) BETWEEN {value - margin!r} AND {value + margin!r}", value))
        position = {value: index for index, value in enumerate(distinct)}
        return groups, [position[value] for value in values], False
    low, high = distinct[0], distinct[-1]
    step = (high - low) / bins
    positions = [min(bins - 1, int((value - low) / step)) for value in values]
    members = {}
    for position, value in zip(positions, values):
        members.setdefault(position, []).append(value)
    groups, order = [], {}
    for position in sorted(members):
        inside = members[position]
        order[position] = len(groups)
        groups.append((f"({expression}) BETWEEN {min(inside)!r} AND {max(inside)!r}", sum(inside) / len(inside)))
    return groups, [order[position] for position in positions], True


def height_groups(layer, extrusion, elevation, notes):
    """Reglas por altura para puntos y líneas: lista de ``(filtro, extrusión, elevación)``.

    ``extrusion`` y ``elevation`` son expresiones; con ``""`` el valor del grupo es ``None``.
    """
    if not extrusion and not elevation:
        return [("", None, None)]
    limits = (EXACT_BOTH, BINS_BOTH) if extrusion and elevation else (EXACT, BINS)
    axes, grouped = [], False
    for expression in (extrusion, elevation):
        if expression:
            groups, positions, binned = _axis(expression, _evaluate(layer, expression), *limits)
            grouped = grouped or binned
        else:
            groups, positions = [("", None)], None
        axes.append((groups, positions))
    (heights, height_positions), (bases, base_positions) = axes
    count = len(height_positions if height_positions is not None else base_positions)
    used = sorted({(height_positions[i] if height_positions else 0, base_positions[i] if base_positions else 0) for i in range(count)})
    if grouped:
        notes.append(tr("QGIS no varía la altura de puntos ni líneas por entidad: los valores se agruparon en {v} intervalos").format(v=limits[1]))
    result = []
    for first, second in used:
        text = " AND ".join(item for item in (heights[first][0], bases[second][0]) if item)
        result.append((text, heights[first][1], bases[second][1]))
    return result


# -- materiales ------------------------------------------------------------------------------------


def _with_colors_by_data(material, diffuse, ambient):
    """Pone los colores definidos por datos. La API de Python no los expone: van por el XML del material."""
    document = QDomDocument()
    element = document.createElement("material")
    document.appendChild(element)
    material.writeXml(element, QgsReadWriteContext())
    old = element.firstChildElement("data-defined-properties")
    if not old.isNull():
        element.removeChild(old)
    collection, definitions = QgsPropertyCollection(), {}
    template = getattr(QgsPropertyDefinition, "StandardPropertyTemplate", QgsPropertyDefinition).ColorNoAlpha
    for key, (name, text) in enumerate((("diffuse", diffuse), ("ambient", ambient))):
        definitions[key] = QgsPropertyDefinition(name, name, template)
        collection.setProperty(key, QgsProperty.fromExpression(text))
    child = document.createElement("data-defined-properties")
    collection.writeXml(child, definitions)
    element.appendChild(child)
    material.readXml(element, QgsReadWriteContext())
    return material


def build_material(options, color, notes, color_expression=""):
    """Material de QGIS con el aspecto pedido. ``color`` lleva la transparencia."""
    kind, opacity = options["material"], color.alphaF()
    solid = QColor(color.red(), color.green(), color.blue())
    black = QColor(0, 0, 0)
    if kind == "texture":
        if not options["texture"]:
            raise Symbology3DError(tr("Elige la imagen de la textura."))
        size = QImageReader(options["texture"]).size()
        if (size.width(), size.height()) == (256, 256):
            notes.append(tr("QGIS 4.0 deja gris una textura de 256 × 256 píxeles: guarda la imagen con otro tamaño"))
        material = QgsPhongTexturedMaterialSettings()
        material.setDiffuseTexturePath(options["texture"])
        material.setTextureScale(1.0 / max(float(options["texture_size"]), 1e-6))
        material.setAmbient(QColor(90, 90, 90))
        material.setSpecular(black)
        material.setOpacity(opacity)
        return material
    if kind == "gooch":
        material = QgsGoochMaterialSettings()
        material.setDiffuse(solid)
        material.setWarm(solid.lighter(130))
        material.setCool(solid.darker(180))
        if opacity < 1:
            notes.append(tr("el material Ilustrado de QGIS no admite transparencia"))
        return material
    # «Metálico» también usa Phong: el material físico de QGIS 4 sale casi negro sin un cielo que reflejar.
    material = QgsPhongMaterialSettings()
    material.setOpacity(opacity)
    if kind == "flat":
        # Sin sombreado: todo el color es luz ambiental.
        material.setAmbient(solid)
        material.setDiffuse(black)
        material.setSpecular(black)
        if color_expression:
            _with_colors_by_data(material, "color_rgb(0, 0, 0)", color_expression)
        return material
    material.setDiffuse(solid)
    material.setAmbient(solid.darker(250))
    if kind == "matte":
        material.setSpecular(black)
        material.setShininess(0)
    else:
        material.setSpecular(QColor(255, 255, 255) if kind == "glossy" else solid.lighter(150))
        material.setShininess(80 if kind == "glossy" else 30)
    if color_expression:
        _with_colors_by_data(material, color_expression, f"darker({color_expression}, 250)")
    return material


def _works_on_points(material):
    import qgis._3d as module

    # En QGIS 4.4 la enumeración está en ``Qgis``.
    techniques = getattr(module, "QgsMaterialSettingsRenderingTechnique", None) or Qgis.MaterialRenderingTechnique
    return material.supportsTechnique(techniques.InstancedPoints)


# -- símbolos --------------------------------------------------------------------------------------


def _clamping(options):
    name = {"ground": "Terrain", "relative": "Relative", "absolute": "Absolute"}[options["altitude"]]
    if hasattr(Qgis, "AltitudeClamping"):
        return getattr(Qgis.AltitudeClamping, name)
    return getattr(Qgs3DTypes, "AltClamp" + name)


def _binding(name):
    if hasattr(Qgis, "AltitudeBinding"):
        return getattr(Qgis.AltitudeBinding, name)
    return getattr(Qgs3DTypes, "AltBind" + name)


def polygon_symbol(options, material, extrusion, elevation):
    symbol = QgsPolygon3DSymbol()
    symbol.setAltitudeClamping(_clamping(options))
    # Con extrusión la base se apoya en un solo punto del terreno, para que el techo salga plano.
    symbol.setAltitudeBinding(_binding("Centroid" if extrusion else "Vertex"))
    symbol.setHeight(_metres(options, "offset"))
    properties = QgsPropertyCollection()
    if elevation:
        properties.setProperty(_property_key("Height"), QgsProperty.fromExpression(elevation))
    if extrusion:
        properties.setProperty(_property_key("ExtrusionHeight"), QgsProperty.fromExpression(extrusion))
    symbol.setDataDefinedProperties(properties)
    _set_faces(symbol, options["faces"])
    culling = {"none": "NoCulling", "back": "Back", "front": "Front"}[options["culling"]]
    symbol.setCullingMode(_member(Qgs3DTypes, "CullingMode", culling))
    symbol.setAddBackFaces(options["culling"] == "none" and options["faces"] != "both")
    symbol.setEdgesEnabled(bool(options["edges"]))
    symbol.setEdgeColor(QColor(options["edge_color"]))
    symbol.setEdgeWidth(float(options["edge_width"]))
    _set_material(symbol, material)
    return symbol


def _property_key(name):
    scoped = getattr(QgsAbstract3DSymbol, "Property", None)
    if hasattr(scoped, name):
        return getattr(scoped, name)
    return getattr(QgsAbstract3DSymbol, "Property" + name)


def _set_faces(symbol, faces):
    if hasattr(symbol, "setExtrusionFaces"):  # QGIS 4
        flags = Qgis.ExtrusionFace
        symbol.setExtrusionFaces({"both": flags.Walls | flags.Roof, "walls": flags.Walls, "roof": flags.Roof}[faces])
    else:
        symbol.setRenderedFacade({"walls": 1, "roof": 2, "both": 3}[faces])


def line_symbol(options, material, color, extrusion, elevation):
    style = options["line_style"]
    width = float(options["line_width"])
    height = {"strip": 0.0, "simple": 0.0, "wall": float(options["line_height"]), "square": width,
              "rectangle": float(options["line_height"])}[style]
    if extrusion is not None:
        height = extrusion
    base = _metres(options, "offset") if elevation is None else elevation
    if style in ("square", "rectangle") and extrusion is None:
        base -= {"bottom": 0.0, "center": height / 2, "top": height}[options["line_anchor"]]
    symbol = QgsLine3DSymbol()
    symbol.setAltitudeClamping(_clamping(options))
    symbol.setAltitudeBinding(_binding("Vertex"))
    symbol.setHeight(base)
    symbol.setExtrusionHeight(height)
    symbol.setWidth(WALL_THICKNESS if style == "wall" else width)
    if style == "simple":
        symbol.setRenderAsSimpleLines(True)
        material = QgsSimpleLineMaterialSettings()
        material.setAmbient(color)
    _set_material(symbol, material)
    return symbol


def point_matrix(z, heading, tilt, roll, size, model=False, version=None):
    """Matriz de un símbolo de punto a partir de medidas con Z hacia arriba.

    La escena de QGIS tiene Y hacia arriba hasta 3.40 y Z hacia arriba desde 3.42; las formas y los modelos
    glTF siempre se construyen con Y hacia arriba, y QGIS 4 ya gira solo las formas.
    ``size``: escala (este, norte, arriba).
    """
    version = Qgis.QGIS_VERSION_INT if version is None else version
    matrix = QMatrix4x4()
    if version < 34200:
        matrix.rotate(-90, QVector3D(1, 0, 0))
    matrix.translate(QVector3D(0, 0, z))
    matrix.rotate(-heading, QVector3D(0, 0, 1))
    matrix.rotate(tilt, QVector3D(1, 0, 0))
    matrix.rotate(roll, QVector3D(0, 1, 0))
    matrix.scale(QVector3D(*size))
    if model or version < 40000:
        matrix.rotate(90, QVector3D(1, 0, 0))
    return matrix


def model_key(symbol):
    """Lo que identifica un símbolo 2D hecho con la imagen de un modelo, o ``""``: así cada clase encuentra el suyo."""
    if symbol is None:
        return ""
    for index in range(symbol.symbolLayerCount()):
        layer = symbol.symbolLayer(index)
        if layer.layerType() == "RasterMarker":
            return hashlib.sha1(layer.path().encode()).hexdigest()[:16]  # nosec B324
    return ""


def _shape(name):
    enum = getattr(Qgis, "Point3DShape", None)
    return getattr(enum if enum is not None else QgsPoint3DSymbol, name.capitalize())


def point_symbol(options, material, symbol_2d, extrusion, elevation):
    shape = options["shape"]
    entry = options["models"].get(model_key(symbol_2d)) if shape == "model" and options["models"] else None
    if shape == "model" and entry is None and not options["model"] and options["models"]:
        shape = "billboard"  # esta clase no tiene modelo: queda su imagen
    width = float(options["width"])
    height = float(options["height"]) if extrusion is None else extrusion
    base = _metres(options, "offset") if elevation is None else elevation
    if options["proportional"] and extrusion is not None:
        width = abs(extrusion) * width / (float(options["height"]) or 1.0)
    # Una medida en cero deja la matriz sin inversa y QGIS no puede calcular la luz.
    width, height = max(width, 1e-3), height if abs(height) > 1e-3 else 1e-3
    symbol = QgsPoint3DSymbol()
    symbol.setAltitudeClamping(_clamping(options))
    symbol.setShape(_shape(shape))
    if shape == "billboard":
        if symbol_2d is None:
            raise Symbology3DError(tr("El cartel usa el símbolo 2D: elige «Colores de la simbología 2D»."))
        marker = symbol_2d.clone()
        symbol.setBillboardSymbol(marker)
        # QGIS se queda con el símbolo pero su API no lo declara: sin esto Python lo borra y QGIS se cierra.
        sip.transferto(marker, None)
        matrix = QMatrix4x4()
        up = base + (0.0 if extrusion is None else extrusion)
        matrix.translate(QVector3D(0, up, 0) if Qgis.QGIS_VERSION_INT < 34200 else QVector3D(0, 0, up))
        symbol.setTransform(matrix)
        return symbol
    # Formas de tamaño 1: las medidas van en la escala de la matriz.
    size, half, properties = (width, width, height), 0.5, {}
    if shape == "sphere":
        properties = {"radius": 0.5}
    elif shape == "cylinder":
        properties = {"radius": 0.5, "length": 1.0}
    elif shape == "cone":
        properties = {"length": 1.0, "bottomRadius": 0.5, "topRadius": 0.0}
    elif shape == "cube":
        properties = {"size": 1.0}
    elif shape == "plane":
        properties, half, size = {"size": 1.0}, 0.0, (width, width, 1.0)
    elif shape == "torus":
        # El aro de Qt queda de pie sobre el plano XY de la forma (Y arriba); mide 1 de alto y 0.25 de fondo.
        properties = {"radius": 0.375, "minorRadius": 0.125}
    elif shape == "model":
        path = entry["model"] if entry else options["model"]
        if not path:
            raise Symbology3DError(tr("Elige el archivo del modelo 3D."))
        painted = bool(options["model_color"])
        properties, half = {"model": path, "overwriteMaterial": painted}, 0.0
        if entry:
            scale = entry.get("scale") or [1.0, 1.0]
            size = (width * scale[0], width * scale[-1 if len(scale) > 2 else 0], height * scale[1])  # este, norte, arriba
        # Un modelo ya tiene sus medidas: ancho y altura son factores de escala.
    symbol.setShapeProperties(properties)
    lift = half * height if options["anchor_base"] else 0.0
    matrix = point_matrix(base + lift, float(options["heading"]), float(options["tilt"]), float(options["roll"]), size, model=shape == "model")
    if entry and entry.get("origin"):  # el punto del modelo que queda sobre la entidad
        matrix.translate(QVector3D(*[-value for value in entry["origin"]]))
    symbol.setTransform(matrix)
    if shape == "model" and not painted:
        from qgis._3d import QgsNullMaterialSettings

        material = QgsNullMaterialSettings()  # conserva los materiales del archivo
    _set_material(symbol, material)
    return symbol


# -- renderizador ------------------------------------------------------------------------------------


def _colored_classes(options, layer, notes):
    """Lista de ``(filtro, etiqueta, color, símbolo 2D, expresión de color)``."""
    classes = symbol_classes(layer, notes) if options["color_source"] == "2d" else None
    if classes is None:
        color = QColor(options["color"])
        color.setAlphaF(color.alphaF() * layer.opacity())
        return [("", "", color, None, "")]
    if not classes:
        raise Symbology3DError(tr("La simbología 2D no tiene clases visibles."))
    kind = geometry_type(layer)
    result = []
    for text, label, symbol in classes:
        color = _symbol_color(symbol)
        color.setAlphaF(color.alphaF() * layer.opacity())
        by_data = _color_expression(symbol, notes)
        if by_data and (kind != "polygon" or options["material"] not in ("matte", "glossy", "flat")):
            notes.append(tr("QGIS solo varía el color por atributo en polígonos con material Mate, Brillante o Sin sombreado"))
            by_data = ""
        result.append((text, label, color, symbol, by_data))
    return result


def build_renderer(layer, options):
    """``(renderizador 3D, avisos)`` para una capa vectorial."""
    options = {**DEFAULTS, **options}
    notes = []
    kind = geometry_type(layer)
    if kind is None:
        raise Symbology3DError(tr("La simbología 3D necesita una capa de puntos, líneas o polígonos."))
    extrusion = extrusion_expression(options, layer, notes)
    elevation = elevation_expression(options, layer)
    classes = _colored_classes(options, layer, notes)
    if kind == "polygon":
        groups = [("", extrusion, elevation)]
    else:
        groups = height_groups(layer, extrusion, elevation, notes) or [("", None, None)]

    parts = options["parts"] if kind == "polygon" and options["extrusion"] == "parts" else []
    if options["extrusion"] == "parts" and not parts:
        raise Symbology3DError(tr("La extrusión por partes viene de un edificio de la galería: elige uno o cambia el tipo."))

    def symbol_for(color, symbol_2d, by_data, height, base):
        if kind == "point" and options["shape"] in ("billboard", "model") and options["material"] == "texture":
            raise Symbology3DError(tr("La textura no se aplica a modelos ni carteles."))
        if options["material"] == "texture" and kind != "polygon":
            raise Symbology3DError(tr("QGIS solo aplica texturas a polígonos."))
        material = build_material(options, color, notes, by_data)
        if kind == "point" and options["shape"] not in ("billboard", "model") and not _works_on_points(material):
            notes.append(tr("esta versión de QGIS no dibuja el material Ilustrado en puntos: se usó Mate"))
            material = build_material({**options, "material": "matte"}, color, notes)
        if kind == "polygon":
            return polygon_symbol(options, material, height, base)
        if kind == "line":
            return line_symbol(options, material, color, height, base)
        return point_symbol(options, material, symbol_2d, height, base)

    if parts:
        root = QgsRuleBased3DRenderer.Rule(None)
        for text, label, *_ in classes:
            for number, part in enumerate(parts, 1):
                symbol = _part_symbol(options, part, parts, extrusion, elevation, notes)
                root.appendChild(QgsRuleBased3DRenderer.Rule(symbol, text, tr("{label} parte {number}").format(label=label, number=number).strip()))
        renderer = QgsRuleBased3DRenderer(root)
    elif len(classes) == 1 and not classes[0][0] and len(groups) == 1:
        # Un solo símbolo: queda como renderizador simple, que también se edita en las propiedades de QGIS.
        _, _, color, symbol_2d, by_data = classes[0]
        renderer = QgsVectorLayer3DRenderer(symbol_for(color, symbol_2d, by_data, *groups[0][1:]))
    else:
        root = QgsRuleBased3DRenderer.Rule(None)
        for text, label, color, symbol_2d, by_data in classes:
            if len(groups) == 1:
                symbol = symbol_for(color, symbol_2d, by_data, *groups[0][1:])
                root.appendChild(QgsRuleBased3DRenderer.Rule(symbol, text, label))
                continue
            parent = root
            if text:
                parent = QgsRuleBased3DRenderer.Rule(None, text, label)
                root.appendChild(parent)
            for group_text, height, base in groups:
                symbol = symbol_for(color, symbol_2d, by_data, height, base)
                parent.appendChild(QgsRuleBased3DRenderer.Rule(symbol, group_text, _group_label(height, base)))
        renderer = QgsRuleBased3DRenderer(root)
    if layer.crs().isGeographic():
        notes.append(tr("la capa está en grados: usa un proyecto con coordenadas proyectadas, o el mapa 3D saldrá deformado"))
    return renderer, sorted(set(notes))


def _part_symbol(options, part, parts, total, elevation, notes):
    """Símbolo de un piso. Con ``total`` (expresión de la altura), los pisos se estiran para llegar a ella."""
    whole = max(p["base"] + p["height"] for p in parts)
    own = {**options, "faces": "both", "edges": False, "texture": "", "material": "matte", **{k: v for k, v in part.items() if k in DEFAULTS and k != "height"}}
    color = QColor(part.get("color") or options["color"])
    color.setAlphaF(float(part.get("opacity", 1.0)))
    ground = elevation or repr(_metres(options, "offset"))
    base, height = float(part["base"]), float(part["height"])
    if total:
        return polygon_symbol(own, build_material(own, color, notes), f"({total}) * {height / whole!r}", f"{ground} + ({total}) * {base / whole!r}")
    exaggeration = float(options["exaggeration"])
    return polygon_symbol(own, build_material(own, color, notes), repr(height * exaggeration), f"{ground} + {base * exaggeration!r}")


def _group_label(height, base):
    parts = []
    if height is not None:
        parts.append(tr("altura {height:g}").format(height=height))
    if base is not None:
        parts.append(tr("elevación {base:g}").format(base=base))
    return ", ".join(parts)


def apply_to_layer(layer, options):
    """Pone la simbología 3D en la capa y guarda las opciones. Devuelve los avisos."""
    renderer, notes = build_renderer(layer, options)
    renderer.setLayer(layer)
    layer.setRenderer3D(renderer)
    clean = {key: options[key] for key in DEFAULTS if key in options and options[key] != DEFAULTS[key]}
    layer.setCustomProperty(CONFIG_KEY, json.dumps(clean, ensure_ascii=False))
    for key in (symbol3d.KEY, symbol3d.PAUSED_KEY):  # las de la escena de Owen: ya no describen a esta capa
        layer.removeCustomProperty(key)
    layer.trigger3DUpdate()
    return notes


def remove_from_layer(layer):
    layer.setRenderer3D(None)
    for key in symbol3d.KEYS:
        layer.removeCustomProperty(key)
    layer.trigger3DUpdate()
