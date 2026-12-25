"""Formas de las máscaras (contorno de entidades e intersección de capas)."""

from qgis.core import QgsGeometry

from ..compat import geometry_kind
from .footprint import SEGMENTS
from .geometry import polygon_parts

BOX, HULL, EXACT_SIMPLIFIED, EXACT = "box", "hull", "exact_simplified", "exact"


def grow(shape, margin):
    return shape.buffer(margin, SEGMENTS) if margin > 0 else QgsGeometry(shape)


def usable_kind(kind, *layers):
    """ArcGIS Pro solo usa rectángulo, envolvente o simplificada con puntos; líneas y polígonos van exactos."""
    return kind if any(geometry_kind(layer) == "point" for layer in layers) else EXACT


def mask_shape(shape, kind, tolerance):
    """Da a ``shape`` la forma pedida. ``tolerance`` solo se usa en la exacta simplificada."""
    if kind == BOX:
        return QgsGeometry.fromRect(shape.boundingBox())
    if kind == HULL:
        return shape.convexHull()
    if kind == EXACT_SIMPLIFIED:
        simple = shape.simplify(tolerance)
        return QgsGeometry(shape) if simple.isEmpty() else simple
    return QgsGeometry(shape)


def intersection_masks(masking, masked, margin, kind, tolerance):
    """Una máscara por cada lugar donde se enciman los dos símbolos, con el margen alrededor de ambos."""
    if not masking.intersects(masked):
        return []
    common = grow(masking, margin).intersection(grow(masked, margin))
    return [mask_shape(part, kind, tolerance) for part in polygon_parts(common)]
