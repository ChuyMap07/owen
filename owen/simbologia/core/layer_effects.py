"""Efectos de capa de ArcGIS Pro (sombra, desenfoque, brillo…) como efectos de dibujo de QGIS.

Los valores salen del CIM de ArcGIS Pro 3.x: brillo, contraste y saturación son porcentajes con 100
= sin cambio; gris, sepia, invertir y transparencia van de 0 a 100. Se aplican al renderizador.
"""

import math

from qgis.PyQt.QtGui import QColor
from qgis.core import (
    QgsBlurEffect,
    QgsColorEffect,
    QgsDropShadowEffect,
    QgsEffectStack,
)

SEPIA = QColor(112, 66, 20)

# nombre, tipo CIM, [(clave, etiqueta, valor inicial, mínimo, máximo)]
CATALOG = [
    ("Sombra", "CIMDropShadowEffect", [("xOffset", "Desplazamiento X (pt)", 2, -100, 100), ("yOffset", "Desplazamiento Y (pt)", -2, -100, 100), ("shadowRadius", "Radio (pt)", 2, 0, 100)]),
    ("Desenfoque", "CIMBlurEffect", [("blurRadius", "Radio (pt)", 2, 0, 100)]),
    ("Brillo", "CIMBrightnessEffect", [("strength", "Intensidad (%)", 120, 0, 300)]),
    ("Contraste", "CIMContrastEffect", [("strength", "Intensidad (%)", 120, 0, 300)]),
    ("Saturación", "CIMSaturateEffect", [("strength", "Intensidad (%)", 120, 0, 300)]),
    ("Escala de grises", "CIMGrayScaleEffect", [("strength", "Intensidad (%)", 100, 0, 100)]),
    ("Sepia", "CIMSepiaEffect", [("strength", "Intensidad (%)", 100, 0, 100)]),
    ("Transparencia", "CIMTransparencyEffect", [("strength", "Intensidad (%)", 50, 0, 100)]),
    ("Invertir", "CIMInvertEffect", [("strength", "Intensidad (%)", 100, 0, 100)]),
    ("Rotar tono", "CIMHueRotateEffect", [("angle", "Ángulo (°)", 90, -360, 360)]),
    ("Brillo difuso (aprox.)", "CIMBloomEffect", [("radius", "Radio (pt)", 4, 0, 100), ("intensity", "Intensidad", 0.5, 0, 1), ("threshold", "Umbral", 0, 0, 1)]),
]

# Invertir y Rotar tono no son efectos de dibujo en QGIS: los aplica ``composite.apply_color_transform``.
COLOR_TRANSFORMS = ("CIMInvertEffect", "CIMHueRotateEffect")
UNSUPPORTED = ()


def _clamp(value, low, high):
    return max(low, min(high, value))


def _color_effect(**kwargs):
    effect = QgsColorEffect()
    for name, value in kwargs.items():
        getattr(effect, "set" + name)(value)
    return effect


def build_effect(data, notes=None):
    """Un efecto CIM (dict) → ``QgsPaintEffect`` o ``None``."""
    kind = data.get("type")
    strength = float(data.get("strength", 100))
    if kind == "CIMDropShadowEffect":
        x, y = float(data.get("xOffset", 0)), float(data.get("yOffset", 0))
        effect = QgsDropShadowEffect()
        effect.setOffsetDistance(math.hypot(x, y))
        effect.setOffsetAngle(int(round(math.degrees(math.atan2(-y, x)) % 360)) if x or y else 135)
        effect.setBlurLevel(float(data.get("shadowRadius", 0)))
        color = data.get("color") or {}
        values = color.get("values")
        effect.setColor(QColor(int(values[0]), int(values[1]), int(values[2])) if values and len(values) >= 3 else QColor("black"))
        return effect
    if kind == "CIMBlurEffect":
        effect = QgsBlurEffect()
        effect.setBlurLevel(float(data.get("blurRadius", 0)))
        return effect
    if kind == "CIMBrightnessEffect":
        return _color_effect(Brightness=int(_clamp(math.floor((strength - 100) * 255 / 100 + 0.5), -255, 255)))
    if kind == "CIMContrastEffect":
        return _color_effect(Contrast=int(_clamp(round(strength - 100), -100, 100)))
    if kind == "CIMSaturateEffect":
        return _color_effect(Saturation=int(_clamp(round(strength - 100), -100, 100)))
    if kind == "CIMGrayScaleEffect":
        if 0 < strength < 100 and notes is not None:
            notes.append("escala de grises parcial: se aplica completa si es ≥ 50 %")
        from qgis.core import QgsImageOperation

        mode = QgsImageOperation.GrayscaleLuminosity if strength >= 50 else QgsImageOperation.GrayscaleOff
        return _color_effect(GrayscaleMode=mode)
    if kind == "CIMSepiaEffect":
        return _color_effect(ColorizeOn=strength > 0, ColorizeColor=SEPIA, ColorizeStrength=int(_clamp(round(strength), 0, 100)))
    if kind == "CIMTransparencyEffect":
        return _color_effect(Opacity=_clamp(1 - strength / 100.0, 0.0, 1.0))
    if kind == "CIMBloomEffect":
        from qgis.core import QgsOuterGlowEffect

        effect = QgsOuterGlowEffect()
        effect.setSpread(float(data.get("radius", 4)))
        effect.setColor(QColor("white"))
        effect.setOpacity(_clamp(float(data.get("intensity", 0.5)), 0.0, 1.0))
        if notes is not None:
            notes.append("brillo difuso aproximado con un resplandor exterior blanco")
        return effect
    if kind in COLOR_TRANSFORMS:
        return None  # lo aplica composite.apply_color_transform (no es un efecto de dibujo)
    if notes is not None:
        notes.append(f"efecto {kind} sin equivalente")
    return None


def apply_layer_effects(renderer, effects):
    """Pone la pila de efectos en el renderizador (o la quita si ``effects`` está vacío). Devuelve las notas."""
    notes = []
    built = [e for e in (build_effect(data, notes) for data in effects) if e is not None]
    if not built:
        renderer.setPaintEffect(None)
        return notes
    stack = QgsEffectStack()
    for effect in reversed(built):  # el primero de la lista queda arriba
        stack.appendEffect(effect)
    renderer.setPaintEffect(stack)
    return notes


def color_transform(effects):
    """(invertir, grados de rotación de tono) de la lista de efectos CIM (ignora los desactivados)."""
    invert, hue = False, 0.0
    for data in effects:
        if data.get("enabled", True) is False:
            continue
        if data.get("type") == "CIMInvertEffect" and float(data.get("strength", 100)) >= 50:
            invert = True
        elif data.get("type") == "CIMHueRotateEffect":
            hue += float(data.get("angle", 0))
    return invert, hue
