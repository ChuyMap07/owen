"""Simbología 3D de una capa vectorial con los conceptos de una escena de ArcGIS Pro.

Viene de la pestaña 3D del complemento Simbología Avanzada de Jesús Mora (0.9.2, noviembre de 2026), adaptada a Owen. Junta en una
sola configuración la elevación (sobre el suelo, relativa o absoluta), la extrusión (base, plana o absoluta, con un campo, una
expresión o metros) y el símbolo (polígonos; líneas como franja, muro o tubo; puntos como forma, modelo o símbolo hacia la cámara).
Se aplica con el renderizador 3D de QGIS: el proyecto se ve igual sin Owen.
"""
import copy
import json
import re

KEY = "owen/simbolo3d"
ADVANCED_KEY = "simbologia_avanzada/3d"      # la pestaña 3D del panel Simbología avanzada; en una capa sólo manda una de las dos
PAUSED_KEY = "owen/simbolo3d_avanzado"      # lo que tenía esa pestaña cuando la capa se tendió: vuelve al levantarla otra vez
KEYS = (KEY, ADVANCED_KEY, PAUSED_KEY)
MAX_CLASSES = 60

ELEVATION = {"suelo": "Sobre el suelo", "relativa": "Relativa al suelo", "absoluta": "A una altura absoluta"}
EXTRUSION = {"ninguna": "Ninguna", "base": "Altura base (la tapa copia el relieve)", "plana": "Tapa plana", "absoluta": "Altura absoluta"}
UNITS = {"m": ("Metros", 1.0), "pisos": ("Pisos", 3.2), "km": ("Kilómetros", 1000.0), "ft": ("Pies", .3048)}
MATERIALS = {"normal": "Estándar", "ilustracion": "Ilustración", "metal": "Metálico"}
LINES = {"franja": "Franja sobre el suelo", "muro": "Muro", "tubo": "Tubo", "simple": "Línea simple"}
SHAPES = {"esfera": "Esfera", "cilindro": "Cilindro", "cono": "Cono", "cubo": "Cubo", "toro": "Dona", "plano": "Plano",
          "modelo": "Modelo 3D (.obj, .glb…)", "simbolo": "Símbolo del mapa hacia la cámara"}
COLORS = {"mapa": "Colores del mapa", "uno": "Un solo color"}
OPTIONS = {"elevation": ELEVATION, "extrusion": EXTRUSION, "unit": UNITS, "material": MATERIALS, "line": LINES, "shape": SHAPES, "colors": COLORS}

DEFAULTS = {"enabled": True, "elevation": "suelo", "offset": 0.0, "extrusion": "ninguna", "height": "", "height_value": 10.0, "unit": "m",
            "colors": "mapa", "color": "#e4dccf", "opacity": 1.0, "material": "normal", "edges": False, "edge_color": "#333333",
            "line": "franja", "line_width": 5.0, "line_height": 20.0, "shape": "esfera", "size": 20.0, "model": "",
            "scaled": False}                 # la altura crece junto con la exageración del relieve (terrazas y curvas)


class Symbol3DError(ValueError):
    """Algo que la persona puede corregir."""


def normalized(config=None):
    data = copy.deepcopy(DEFAULTS)
    data.update({k: v for k, v in (config or {}).items() if k in data and v is not None})
    for key, options in OPTIONS.items():
        if data[key] not in options:
            data[key] = DEFAULTS[key]
    return data


# ------------------------------------------------------------------ expresiones (Python puro)
def quoted(name):
    return '"%s"' % str(name).replace('"', '""')


def height_expression(config, names=(), scale=1.0):
    """Altura de la extrusión en metros. `height` es un campo o una expresión; vacío = `height_value`."""
    factor = UNITS[config["unit"]][1] * (scale if config["scaled"] else 1.0)
    source = str(config["height"] or "").strip()
    text = quoted(source) if source in set(names) else "(%s)" % source if source else "%.12g" % float(config["height_value"] or 0)
    text = "coalesce(to_real(%s), 0) * %.12g" % (text, factor)
    if config["extrusion"] == "absoluta":        # la tapa queda en esa cota, sea cual sea la base
        text = "max(0, %s - coalesce(z_min($geometry), 0))" % text
    return text


def class_rules(renderer, names=None):
    """[(filtro, color, etiqueta)] de un mapa por categorías, rangos o reglas; None si no tiene clases."""
    kind = renderer.type() if renderer is not None else ""
    literal = lambda v: ("%.15g" % v if isinstance(v, (int, float)) and not isinstance(v, bool) else "'%s'" % str(v).replace("'", "''"))  # noqa: E731
    out = []
    if kind == "categorizedSymbol":
        attribute = renderer.classAttribute()
        field = quoted(attribute) if names is None or attribute in set(names) else "(%s)" % attribute
        categories = renderer.categories()
        for c in categories:
            if c.renderState() and c.symbol() is not None:
                v, color = c.value(), c.symbol().color().name()
                if isinstance(v, (list, tuple)):
                    out.append(("%s IN (%s)" % (field, ", ".join(literal(x) for x in v)), color, c.label()))
                elif v is None or str(v) in ("", "NULL"):
                    out.append(("ELSE", color, c.label()))
                else:
                    out.append(("%s = %s" % (field, literal(v)), color, c.label()))
        return out
    if kind == "graduatedSymbol":
        attribute = renderer.classAttribute()
        field = quoted(attribute) if names is None or attribute in set(names) else "(%s)" % attribute
        ranges = renderer.ranges()
        for k, r in enumerate(ranges):
            if r.renderState() and r.symbol() is not None:
                out.append(("%s %s %.15g AND %s <= %.15g" % (field, ">=" if k == 0 else ">", r.lowerValue(), field, r.upperValue()),
                            r.symbol().color().name(), r.label()))
        return out
    if kind == "RuleRenderer":
        root = renderer.rootRule()
        rules = root.children()
        for r in rules:
            if r.active() and r.symbol() is not None:
                out.append(("ELSE" if r.isElse() else r.filterExpression() or "", r.symbol().color().name(), r.label()))
        return out
    return None


# ------------------------------------------------------------------ símbolo de QGIS
def _material(config, color, line=False):
    from qgis import _3d as q3
    from qgis.PyQt.QtGui import QColor
    c = QColor(color)
    if line:
        out = q3.QgsSimpleLineMaterialSettings()
        out.setAmbient(c)
        return out
    if config["material"] == "ilustracion":
        out = q3.QgsGoochMaterialSettings()
        out.setDiffuse(c)
        out.setWarm(c.lighter(130))
        out.setCool(c.darker(160))
        return out
    if config["material"] == "metal" and hasattr(q3, "QgsMetalRoughMaterialSettings"):
        out = q3.QgsMetalRoughMaterialSettings()
        out.setBaseColor(c)
        out.setMetalness(.6)
        out.setRoughness(.4)
        return out
    out = q3.QgsPhongMaterialSettings()
    out.setDiffuse(c)
    out.setAmbient(c.darker(230))
    out.setSpecular(QColor("#141414"))
    if hasattr(out, "setOpacity"):
        out.setOpacity(max(0.0, min(1.0, float(config["opacity"]))))
    return out


def _shape(config):
    """(nombre de Qgis.Point3DShape, propiedades, cuánto subirla para que se apoye en el suelo)"""
    s = float(config["size"])
    kind = config["shape"]
    if kind == "modelo":
        if not str(config["model"]).strip():
            raise Symbol3DError("Elige el archivo del modelo 3D.")
        return "Model", {"model": str(config["model"]).strip()}, 0.0
    return {"esfera": ("Sphere", {"radius": s / 2}, s / 2), "cilindro": ("Cylinder", {"radius": s / 4, "length": s}, s / 2),
            "cono": ("Cone", {"length": s, "bottomRadius": s / 2, "topRadius": 0.0}, s / 2), "cubo": ("Cube", {"size": s}, s / 2),
            "toro": ("Torus", {"radius": s / 2, "minorRadius": s / 8}, s / 8), "plano": ("Plane", {"size": s}, 0.0),
            "simbolo": ("Billboard", {}, 0.0)}[kind]


def _symbol(kind, config, color, names, marker, scale):
    from qgis import _3d as q3
    from qgis.core import Qgis, QgsAbstract3DSymbol, QgsProperty, QgsPropertyCollection
    from qgis.PyQt.QtGui import QColor
    clamp = getattr(Qgis.AltitudeClamping, {"suelo": "Terrain", "relativa": "Relative", "absoluta": "Absolute"}[config["elevation"]])
    extrude, offset = config["extrusion"] != "ninguna", float(config["offset"])
    binding = Qgis.AltitudeBinding.Vertex if config["extrusion"] in ("ninguna", "base") else Qgis.AltitudeBinding.Centroid
    expression = height_expression(config, names, scale) if extrude else None
    if kind == 0:
        symbol = q3.QgsPoint3DSymbol()
        symbol.setAltitudeClamping(clamp)
        shape, properties, lift = _shape(config)
        symbol.setShape(getattr(Qgis.Point3DShape, shape))
        symbol.setShapeProperties(properties)
        if shape == "Billboard":
            if marker is not None:
                # QGIS se queda con el símbolo sin avisarle a Python: sin transferto los dos lo borran y QGIS se cierra
                from qgis.PyQt import sip
                own = marker.clone()
                symbol.setBillboardSymbol(own)
                sip.transferto(own, None)
        else:
            symbol.setMaterialSettings(_material(config, color))
        from qgis.PyQt.QtGui import QMatrix4x4
        matrix = QMatrix4x4()
        matrix.translate(0.0, 0.0, offset + lift)
        symbol.setTransform(matrix)
        return symbol
    if kind == 1:
        symbol = q3.QgsLine3DSymbol()
        style = config["line"]
        symbol.setAltitudeClamping(clamp)
        symbol.setAltitudeBinding(binding if extrude else Qgis.AltitudeBinding.Vertex)
        symbol.setRenderAsSimpleLines(style == "simple")
        symbol.setWidth(float(config["line_width"]))
        if style == "tubo":                      # QGIS no dibuja tubos: prisma cuadrado del mismo ancho, centrado en la línea
            symbol.setExtrusionHeight(float(config["line_width"]))
            offset -= float(config["line_width"]) / 2
            expression = None
        elif style == "muro" and not extrude:
            symbol.setExtrusionHeight(float(config["line_height"]))
        symbol.setOffset(offset)
        symbol.setMaterialSettings(_material(config, color, style == "simple"))
        if style == "simple":
            expression = None
    else:
        symbol = q3.QgsPolygon3DSymbol()
        symbol.setAltitudeClamping(clamp)
        symbol.setAltitudeBinding(binding)
        symbol.setOffset(offset)
        symbol.setMaterialSettings(_material(config, color))
        symbol.setEdgesEnabled(bool(config["edges"]))
        symbol.setEdgeColor(QColor(config["edge_color"]))
    if expression:
        properties = QgsPropertyCollection()
        properties.setProperty(QgsAbstract3DSymbol.Property.ExtrusionHeight, QgsProperty.fromExpression(expression))
        symbol.setDataDefinedProperties(properties)
    return symbol


def can_rise(layer):
    """¿Se le puede poner 3D? Sólo capas vectoriales: `renderer3D` lo tienen también las imágenes."""
    from qgis.core import QgsVectorLayer
    return isinstance(layer, QgsVectorLayer) and layer.isSpatial()


def _kind(layer):
    kind = int(getattr(layer.geometryType(), "value", layer.geometryType()))
    if kind not in (0, 1, 2):
        raise Symbol3DError("La capa no tiene puntos, líneas ni polígonos.")
    return kind


def apply(layer, config, scale=1.0):
    """Pone (o quita, si `enabled` es falso) el 3D de la capa y lo guarda en ella."""
    from qgis import _3d as q3
    from qgis.core import QgsExpression, QgsRenderContext
    config = normalized(config)
    advanced = _json(layer, ADVANCED_KEY) or _json(layer, PAUSED_KEY)
    if advanced is not None and config["enabled"]:
        options = merged(advanced, config)
        if options is not None:              # sus texturas, giros o modelos se conservan: los dibuja su propio motor
            from .symbology import apply_3d
            apply_3d(layer, options)
            return
    if not config["enabled"]:
        layer.setRenderer3D(None)
    else:
        kind, names = _kind(layer), layer.fields().names()
        source = str(config["height"] or "").strip()
        if config["extrusion"] != "ninguna" and source and source not in names:
            parsed = QgsExpression(source)
            if parsed.hasParserError():
                raise Symbol3DError("No entendí la altura «%s»: usa un campo, metros o una expresión." % source)
        flat = layer.renderer()
        symbols = flat.symbols(QgsRenderContext()) if flat is not None else []
        marker = symbols[0] if symbols and kind == 0 else None
        rules = class_rules(flat, names) if config["colors"] == "mapa" else None
        if rules and len(rules) <= MAX_CLASSES and not (kind == 0 and config["shape"] == "simbolo"):
            root = q3.QgsRuleBased3DRenderer.Rule(None)
            for text, color, label in rules:
                symbol = _symbol(kind, config, color, names, marker, scale)
                root.appendChild(q3.QgsRuleBased3DRenderer.Rule(symbol, "" if text == "ELSE" else text, label or "", text == "ELSE"))
            layer.setRenderer3D(q3.QgsRuleBased3DRenderer(root))
        else:
            color = symbols[0].color().name() if config["colors"] == "mapa" and symbols else config["color"]
            renderer = q3.QgsVectorLayer3DRenderer()
            renderer.setSymbol(_symbol(kind, config, color, names, marker, scale))
            layer.setRenderer3D(renderer)
    layer.setCustomProperty(KEY, json.dumps(config, ensure_ascii=False))
    if advanced is not None and not config["enabled"]:
        layer.setCustomProperty(PAUSED_KEY, json.dumps(advanced, ensure_ascii=False))
    else:
        layer.removeCustomProperty(PAUSED_KEY)
    layer.removeCustomProperty(ADVANCED_KEY)
    if hasattr(layer, "trigger3DUpdate"):
        layer.trigger3DUpdate()


def _json(layer, key):
    try:
        data = json.loads(str(layer.customProperty(key, "") or ""))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def saved(layer):
    data = _json(layer, KEY)
    return normalized(data) if data is not None else None


# ------------------------------------------------------------------ la misma capa en el panel Simbología avanzada
# «Capas 3D» (la escena) y la pestaña 3D del panel escriben el mismo renderizador de QGIS con opciones distintas. Cada una lee lo que
# dejó la otra, para que al abrir una capa se vea cómo está y no los valores de fábrica.
_ALTITUDES = {"suelo": "ground", "relativa": "relative", "absoluta": "absolute"}
_EXTRUSIONS = {"ninguna": "none", "base": "base", "plana": "min", "absoluta": "absolute"}
_MATERIALS = {"normal": "matte", "ilustracion": "gooch", "metal": "metal"}
_LINES = {"franja": "strip", "muro": "wall", "tubo": "square", "simple": "simple"}
_SHAPES = {"esfera": "sphere", "cilindro": "cylinder", "cono": "cone", "cubo": "cube", "toro": "torus", "plano": "plane",
           "modelo": "model", "simbolo": "billboard"}


def _back(table, value, default):
    return next((k for k, v in table.items() if v == value), default)


def from_advanced(data):
    """Las opciones de la pestaña 3D del panel, como configuración de la escena; None si no hay."""
    if data is None:
        return None
    unit = data.get("unit", "m")
    config = {"enabled": True, "elevation": _back(_ALTITUDES, data.get("altitude", "ground"), "suelo"), "offset": data.get("offset", 0.0),
              "extrusion": "plana" if data.get("extrusion") == "max" else _back(_EXTRUSIONS, data.get("extrusion", "none"), "ninguna"),
              "height": data.get("expression", ""), "unit": unit if unit in UNITS else "m",
              "colors": "uno" if data.get("color_source") == "single" else "mapa", "color": data.get("color", "#b3b3b3"),
              "material": _back(_MATERIALS, data.get("material", "matte"), "normal"),
              "edges": data.get("edges", False), "edge_color": data.get("edge_color", "#404040"),
              "line": "muro" if data.get("line_style") == "rectangle" else _back(_LINES, data.get("line_style", "strip"), "franja"),
              "line_width": data.get("line_width", 2.0), "line_height": data.get("line_height", 2.0),
              "shape": _back(_SHAPES, data.get("shape", "cylinder"), "cilindro"), "size": data.get("height", 10.0), "model": data.get("model", "")}
    factor = float(data.get("exaggeration", 1.0) or 1.0)
    if factor != 1 and config["height"]:
        text = str(config["height"]).strip()
        config["height"] = "(%s) * %.12g" % (quoted(text) if re.fullmatch(r"[^\W\d]\w*", text) else text, factor)
    return normalized(config)


def to_advanced(config):
    """La configuración de la escena, como opciones de la pestaña 3D del panel; None si no hay o la capa está plana."""
    if config is None or not config["enabled"]:
        return None
    height, unit = str(config["height"] or "").strip() or "%.12g" % float(config["height_value"] or 0), config["unit"]
    out = {"altitude": _ALTITUDES[config["elevation"]], "offset": float(config["offset"]), "extrusion": _EXTRUSIONS[config["extrusion"]],
           "expression": height if config["extrusion"] != "ninguna" else "", "unit": "m" if unit == "pisos" else unit,
           "exaggeration": UNITS["pisos"][1] if unit == "pisos" else 1.0,
           "color_source": "2d" if config["colors"] == "mapa" else "single", "color": config["color"],
           "material": _MATERIALS[config["material"]], "edges": bool(config["edges"]), "edge_color": config["edge_color"],
           "line_style": _LINES[config["line"]], "line_width": float(config["line_width"]), "line_height": float(config["line_height"]),
           "shape": _SHAPES[config["shape"]], "width": float(config["size"]), "height": float(config["size"]), "model": config["model"]}
    if config["shape"] == "modelo":
        out.update(width=1.0, height=1.0)
    elif config["shape"] == "cilindro":
        out["width"] = float(config["size"]) / 2
    return out


# opciones que dependen una de otra: si cambia una, valen las tres nuevas
_TOGETHER = (("expression", "unit", "exaggeration"), ("shape", "width", "height"))


def _same(key, a, b):
    if key in ("color", "edge_color"):       # aquí el color no lleva transparencia; allá sí
        return str(a).lower()[-6:] == str(b).lower()[-6:]
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) < .006             # lo que redondea una casilla de dos decimales
    return a == b


def merged(advanced, config):
    """Las opciones de la pestaña 3D del panel con sólo lo que cambió en `config`; None si allá no se pueden decir."""
    if config["scaled"] or config["opacity"] < 1:
        return None
    old, new = to_advanced(from_advanced(advanced)), to_advanced(config)
    changed = {k for k in new if not _same(k, old[k], new[k])}
    for group in _TOGETHER:
        if changed & set(group):
            changed |= set(group)
    return dict(advanced, **{k: new[k] for k in changed})


def read(layer):
    """La configuración guardada o una propuesta para la capa, sin aplicarla."""
    from . import scene3d
    found = saved(layer) or from_advanced(_json(layer, ADVANCED_KEY))
    if found:
        return found
    config = normalized({"enabled": layer.renderer3D() is not None})
    names = layer.fields().names()
    if _kind(layer) == 2:
        tall = next((n for n in names if scene3d.HEIGHT_FIELD.match(n)), None)
        floors = next((n for n in names if scene3d.FLOOR_FIELD.match(n)), None)
        if tall or floors:
            config.update(extrusion="plana", height=tall or floors, unit="m" if tall else "pisos")
    return config
