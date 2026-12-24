"""Modos de mezcla de capa (ArcGIS Pro: Layer blend / Feature blend) como modos de composición de QGIS."""

from qgis.PyQt.QtGui import QPainter

# etiqueta ArcGIS (español), nombre en QGIS 4 (Qgis.BlendMode), nombre en QGIS 3 (QPainter.CompositionMode_*)
MODES = [
    ("Normal", "Normal", "SourceOver"),
    ("Multiplicar", "Multiply", "Multiply"),
    ("Pantalla", "Screen", "Screen"),
    ("Superponer", "Overlay", "Overlay"),
    ("Luz suave", "SoftLight", "SoftLight"),
    ("Luz fuerte", "HardLight", "HardLight"),
    ("Color Dodge", "ColorDodge", "ColorDodge"),
    ("Dodge lineal", "Addition", "Plus"),
    ("Color quemado", "ColorBurn", "ColorBurn"),
    ("Oscurecer", "Darken", "Darken"),
    ("Aclarar", "Lighten", "Lighten"),
    ("Diferencia", "Difference", "Difference"),
    ("Exclusión", "Exclusion", "Exclusion"),
]


# ``blendingMode`` del CIM (enumeración BlendingMode) → etiqueta. Medidos en ArcGIS Pro 3.4 con 64 pares de colores: dibujan lo mismo que QGIS.
CIM_MODES = {
    "Multiply": "Multiplicar", "Screen": "Pantalla", "Overlay": "Superponer", "SoftLight": "Luz suave", "HardLight": "Luz fuerte",
    "ColorDodge": "Color Dodge", "LinearDodge": "Dodge lineal", "ColorBurn": "Color quemado", "Darken": "Oscurecer", "Lighten": "Aclarar",
    "Difference": "Diferencia", "Exclusion": "Exclusión",
}
CIM_NORMAL = ("Normal", "Alpha", "None", "Add")  # «Add» se dibuja como «Alpha»
CIM_BAKED = {"Luminosity": "Luminosidad", "Color": "Color", "Hue": "Tono", "Saturation": "Saturación"}
CIM_MISSING = {"LinearBurn": "Quemadura lineal", "LinearLight": "Luz lineal", "PinLight": "Luz de chincheta", "VividLight": "Luz intensa"}


def _from_cim(name, notes):
    if name in CIM_BAKED:
        notes.append(f"combinación «{CIM_BAKED[name]}» omitida: está en ≡ → Terreno → Mezclas calculadas")
    elif name not in CIM_MODES and name not in CIM_NORMAL:
        notes.append(f"combinación «{CIM_MISSING.get(name, name)}» omitida: QGIS no la tiene")
    return CIM_MODES.get(name, "Normal")


def apply_cim(layer, definition):
    """Pone la combinación de capa y de entidades de una definición CIM. Devuelve las notas; sin claves no cambia nada."""
    notes = []
    layer_mode, feature_mode = definition.get("blendingMode"), definition.get("featureBlendingMode")
    if layer_mode is not None or feature_mode is not None:
        apply_blend(layer, _from_cim(layer_mode or "Normal", notes), _from_cim(feature_mode or "Normal", notes))
    return notes


def to_cim(layer, notes):
    """Claves CIM de la combinación de la capa (vacío si es Normal)."""
    names = {label: name for name, label in CIM_MODES.items()}
    keys = ["blendingMode"] + (["featureBlendingMode"] if hasattr(layer, "featureBlendMode") else [])
    values = [layer.blendMode()] + ([layer.featureBlendMode()] if len(keys) == 2 else [])
    result = {}
    for key, value in zip(keys, values):
        label = _label_of(value)
        if label != "Normal":
            result[key] = names[label]
        elif value != _mode_value("Normal"):
            notes.append("modo de mezcla omitido: ArcGIS no lo tiene")
    return result


def labels():
    return [label for label, _new, _old in MODES]


def _entry(label):
    for item in MODES:
        if item[0] == label:
            return item
    raise ValueError("Modo de mezcla desconocido: %s" % label)


def _mode_value(label):
    """Valor del modo para la API de la versión de QGIS en uso."""
    _label, new_name, old_name = _entry(label)
    owner = getattr(QPainter, "CompositionMode", QPainter)
    return getattr(owner, "CompositionMode_" + old_name)


def _label_of(value):
    # En QGIS 3 (PyQt5) el modo llega como entero y ``str`` da "13": se compara por valor.
    for label, _new_name, _old_name in MODES:
        if value == _mode_value(label):
            return label
    text = str(value)
    for label, new_name, old_name in MODES:
        if text.endswith("." + new_name) or text.endswith("CompositionMode_" + old_name):
            return label
    return "Normal"


def apply_blend(layer, layer_mode="Normal", feature_mode="Normal"):
    """Modo de mezcla de la capa entera y de sus entidades entre sí (solo vectoriales)."""
    layer.setBlendMode(_mode_value(layer_mode))
    if hasattr(layer, "setFeatureBlendMode"):
        layer.setFeatureBlendMode(_mode_value(feature_mode))
    layer.triggerRepaint()


def current_blend(layer):
    """(modo de capa, modo de entidades) en etiquetas ArcGIS."""
    feature = _label_of(layer.featureBlendMode()) if hasattr(layer, "featureBlendMode") else "Normal"
    return _label_of(layer.blendMode()), feature
