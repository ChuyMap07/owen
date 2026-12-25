"""Compatibilidad entre QGIS 3 (Qt5) y QGIS 4 (Qt6).

En QGIS 4 muchos enums pasaron a ser "con alcance" (``QgsSymbolLayer.Property.Size``)
y los nombres antiguos (``QgsSymbolLayer.PropertySize``) desaparecieron. Estas
funciones buscan primero el nombre nuevo y luego el antiguo, y **fallan con un
error claro** si no encuentran ninguno, en vez de ignorar el problema en silencio.
"""

from qgis.PyQt import sip
from qgis.core import Qgis, QgsSymbol, QgsSymbolLayer, QgsWkbTypes
from .i18n import tr

try:  # Qt6 movió QAction a QtGui
    from qgis.PyQt.QtGui import QAction  # noqa: F401
except ImportError:  # pragma: no cover - Qt5 antiguo
    from qgis.PyQt.QtWidgets import QAction  # noqa: F401


def _resolve(owner, scoped_enum, name, legacy_prefix=""):
    enum = getattr(owner, scoped_enum, None)
    if enum is not None and hasattr(enum, name):
        return getattr(enum, name)
    legacy = getattr(owner, legacy_prefix + name, None)
    if legacy is not None:
        return legacy
    raise AttributeError(tr("{name}: no existe la propiedad '{name2}' en esta versión de QGIS").format(name=owner.__name__, name2=name))


def symbol_layer_property(name):
    """``symbol_layer_property("Opacity")`` → ``QgsSymbolLayer.Property.Opacity`` o el nombre antiguo."""
    return _resolve(QgsSymbolLayer, "Property", name, "Property")


def symbol_property(name):
    return _resolve(QgsSymbol, "Property", name, "Property")


def _geometry_constant(new_name, old_name):
    enum = getattr(Qgis, "GeometryType", None)
    if enum is not None and hasattr(enum, new_name):
        return getattr(enum, new_name)
    return getattr(QgsWkbTypes, old_name)


POINT = _geometry_constant("Point", "PointGeometry")
LINE = _geometry_constant("Line", "LineGeometry")
POLYGON = _geometry_constant("Polygon", "PolygonGeometry")


def symbol_of(kind, layers):
    """Símbolo de la clase ``kind`` (p. ej. ``QgsFillSymbol``) hecho con ``layers``.

    No usar ``QgsFillSymbol([capa])``: en el QGIS 3.28 de Ubuntu el símbolo no se queda con las capas de la lista, Python las
    borra al salir de la función y QGIS se cierra. ``appendSymbolLayer`` sí las entrega en todas las versiones.
    """
    symbol = kind()  # nace con una capa sencilla, que se quita al final
    for layer in layers:
        symbol.appendSymbolLayer(layer)
    if symbol.symbolLayerCount() > 1:
        symbol.deleteSymbolLayer(0)
    return symbol


def replace_layer(symbol, index, layer=None):
    """Cambia la capa ``index`` de un símbolo que sigue en uso; sin ``layer``, la quita.

    QGIS borra la capa anterior sin avisarle a Python, que la conserva mientras viva el símbolo. Si QGIS crea después otra capa
    en esa misma memoria, Python la toma por la vieja, con otro tipo («QgsMarkerLineSymbolLayer has no attribute shape»).
    """
    old = symbol.symbolLayer(index)
    done = symbol.deleteSymbolLayer(index) if layer is None else symbol.changeSymbolLayer(index, layer)
    if done and old is not None and old is not layer and not sip.isdeleted(old):
        sip.transferback(old)       # suelta la referencia que Python guardó al entregarla; si no, seguiría en su registro
        sip.setdeleted(old)
    return done


def geometry_kind(layer):
    """``"point"``, ``"line"``, ``"polygon"`` o ``None`` para tablas sin geometría."""
    if layer is None or not hasattr(layer, "geometryType"):
        return None
    geometry_type = layer.geometryType()
    if geometry_type == POINT:
        return "point"
    if geometry_type == LINE:
        return "line"
    if geometry_type == POLYGON:
        return "polygon"
    return None


def is_null(value):
    """En QGIS 3 los nulos llegan como ``QVariant`` nulo; en QGIS 4 como ``None``."""
    if value is None:
        return True
    is_null_method = getattr(value, "isNull", None)
    if callable(is_null_method):
        try:
            return bool(is_null_method())
        except TypeError:
            return False
    return False


def python_value(value):
    """Convierte un ``QVariant`` en un valor de Python (o ``None``)."""
    if is_null(value):
        return None
    if hasattr(value, "value") and type(value).__name__ == "QVariant":
        return value.value()
    return value


def exec_dialog(dialog):
    method = getattr(dialog, "exec", None) or getattr(dialog, "exec_")
    return method()


def dialog_accepted(result):
    try:
        from qgis.PyQt.QtWidgets import QDialog

        accepted = QDialog.DialogCode.Accepted
    except AttributeError:  # pragma: no cover
        from qgis.PyQt.QtWidgets import QDialog

        accepted = QDialog.Accepted
    return result == accepted or result == 1


def no_geometry_flag():
    from qgis.core import QgsFeatureRequest

    for owner, enum in ((Qgis, "FeatureRequestFlag"), (QgsFeatureRequest, "Flag")):
        container = getattr(owner, enum, None)
        if container is not None and hasattr(container, "NoGeometry"):
            return container.NoGeometry
    return QgsFeatureRequest.NoGeometry


def field_type(name):
    """Tipo de campo para ``QgsField``: ``"Int"``, ``"LongLong"``, ``"Double"`` o ``"String"``.

    QGIS 3.38+ y QGIS 4 usan ``QMetaType.Type``; versiones anteriores, ``QVariant``.
    """
    from qgis.core import Qgis

    meta_names = {"Int": "Int", "LongLong": "LongLong", "Double": "Double", "String": "QString"}
    if Qgis.QGIS_VERSION_INT >= 33800:
        from qgis.PyQt.QtCore import QMetaType

        return getattr(QMetaType.Type, meta_names[name])
    from qgis.PyQt.QtCore import QVariant

    return getattr(QVariant, name)


def shader_type(name):
    """Tipo de sombreador de rampa: ``"Interpolated"``, ``"Discrete"`` o ``"Exact"``.

    QGIS 3.38+ y QGIS 4 usan ``Qgis.ShaderInterpolationMethod`` (Linear/Discrete/Exact).
    """
    from qgis.core import QgsColorRampShader

    enum = getattr(Qgis, "ShaderInterpolationMethod", None)
    new_name = {"Interpolated": "Linear"}.get(name, name)
    if enum is not None and hasattr(enum, new_name):
        return getattr(enum, new_name)
    container = getattr(QgsColorRampShader, "Type", None)
    if container is not None and hasattr(container, name):
        return getattr(container, name)
    return getattr(QgsColorRampShader, name)


def contrast_algorithm(name="StretchToMinimumMaximum"):
    from qgis.core import QgsContrastEnhancement

    container = getattr(QgsContrastEnhancement, "ContrastEnhancementAlgorithm", None)
    if container is not None and hasattr(container, name):
        return getattr(container, name)
    return getattr(QgsContrastEnhancement, name)


def font_families():
    """Familias de fuentes instaladas.

    En Qt6 ``QFontDatabase`` solo tiene métodos estáticos y ya no se puede crear una instancia;
    en Qt5 ``families()`` es un método de instancia.
    """
    from qgis.PyQt.QtGui import QFontDatabase

    try:
        return list(QFontDatabase.families())
    except TypeError:  # Qt5
        return list(QFontDatabase().families())


def is_raster(layer):
    from qgis.core import QgsRasterLayer

    return isinstance(layer, QgsRasterLayer)


def style_categories(*names):
    """Categorías de estilo (``"Symbology"``, ``"Labeling"``, ``"Diagrams"``, ``"CustomProperties"``…)."""
    from qgis.core import Qgis, QgsMapLayer

    container = getattr(Qgis, "MapLayerStyleCategory", None) or getattr(QgsMapLayer, "StyleCategory")
    result = None
    for name in names:
        member = getattr(container, name)
        result = member if result is None else result | member
    return result
