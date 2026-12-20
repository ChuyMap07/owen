"""Encuadre compartido de dos vistas en un diseño A3."""
import math

from ..tools.registry import ToolError


def frame(bounds, aspect=194/161):
    if len(bounds) != 2 or not all(len(rect) == 4 and all(math.isfinite(v) for v in rect)
                                  and rect[0] <= rect[2] and rect[1] <= rect[3] for rect in bounds):
        raise ToolError("Revisa las extensiones de ambas capas.")
    x, y = min(r[0] for r in bounds), min(r[1] for r in bounds)
    w, h = max(r[2] for r in bounds)-x, max(r[3] for r in bounds)-y
    height = max(h, w/aspect) * 1.08
    if height <= 0 or not math.isfinite(height):
        raise ToolError("Revisa las extensiones de ambas capas.")
    width = aspect * height
    return x+(w-width)/2, y+(h-height)/2, x+(w+width)/2, y+(h+height)/2


def caption(text, limit):
    if (not isinstance(text, str) or not text.strip() or len(text) > limit or "[%" in text
            or not text.isprintable()):
        raise ToolError("Usa títulos y fuentes breves en texto simple.")
    return text.strip()
