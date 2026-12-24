"""Opciones de la simbología 3D y sus valores por defecto (no necesita el módulo 3D de QGIS)."""

#: Metros por unidad de altura.
UNITS = {"m": 1.0, "ft": 0.3048, "km": 1000.0}

DEFAULTS = {
    "altitude": "ground",  # ground (en el suelo), relative (relativa al suelo) o absolute
    "elevation": "",  # campo o expresión que se suma a la elevación
    "offset": 0.0,  # desplazamiento de la capa, en metros
    "extrusion": "none",  # none, base, min, max, absolute o parts (con ``parts``)
    "expression": "",
    "unit": "m",
    "exaggeration": 1.0,
    "color_source": "2d",  # 2d (clases de la simbología) o single
    "color": "#b3b3b3",
    "material": "matte",  # matte, glossy, metal, gooch, flat o texture
    "texture": "",
    "texture_size": 10.0,  # metros que mide la imagen sobre la superficie
    # Polígonos
    "faces": "both",  # both, walls o roof
    "culling": "none",  # none, back o front
    "edges": False,
    "edge_color": "#404040",
    "edge_width": 1.0,
    # Puntos
    "shape": "cylinder",
    "width": 10.0,
    "height": 10.0,
    "proportional": False,  # el ancho crece igual que la altura
    "anchor_base": True,
    "heading": 0.0,
    "tilt": 0.0,
    "roll": 0.0,
    "model": "",
    "model_color": False,  # pintar el modelo con el color de la clase
    # Un modelo por símbolo 2D: {engine.model_key(símbolo): {"model", "scale": [ancho, alto, fondo], "origin": [x, y, z]}}.
    # Con esto ``width`` y ``height`` multiplican la escala de cada modelo.
    "models": {},
    # Polígonos con extrusión "parts": pisos con su propio aspecto, de abajo hacia arriba. Cada uno lleva "base" y "height" (metros) y
    # las opciones que cambian: color, faces, material, texture, texture_size, edges, edge_color, edge_width y opacity.
    "parts": [],
    # Líneas
    "line_style": "strip",  # strip, wall, square, rectangle o simple
    "line_width": 2.0,
    "line_height": 2.0,
    "line_anchor": "bottom",  # bottom, center o top
}
