"""Variables visuales de ArcGIS Pro (``CIMVisualVariable``) → "Variar por atributo" del plugin.

ArcGIS guarda en el renderizador las variaciones de **tamaño**, **color**, **rotación** y
**transparencia** por atributo. Aquí se convierten a la configuración de ``core/variation.py``.

El esquema de claves (``valueExpressionInfo``, ``minValue``, ``minSize``, ``visualVariableInfoZ``…)
se tomó de la documentación del CIM de ArcGIS Pro; lo que no se reconoce se anota en las notas
en lugar de ignorarse en silencio.
"""

import re

from qgis.PyQt.QtGui import QColor
from qgis.core import QgsGradientColorRamp

from . import cim_ramps, data, ramps
from . import variation as var
from .class_table import FILL
from .expressions import NORMALIZE_FIELD, NORMALIZE_LOG, NORMALIZE_NONE, NORMALIZE_PERCENT, value_expression
from .labels import arcade_to_qgis
from ..i18n import tr

NORMALIZATIONS = {
    # Nombres de la especificación del CIM (enumeration DataNormalizationMethod).
    "Field": NORMALIZE_FIELD,
    "Log": NORMALIZE_LOG,
    "PercentOfTotal": NORMALIZE_PERCENT,
    "ByField": NORMALIZE_FIELD,
    "ByLog": NORMALIZE_LOG,
    "ByPercentOfTotal": NORMALIZE_PERCENT,
}


def _expression_info(variable):
    """``valueExpressionInfo`` de la variable (o de su ``visualVariableInfo*``)."""
    for holder in (variable, variable.get("visualVariableInfo") or {}, variable.get("visualVariableInfoZ") or {},
                   variable.get("visualVariableInfoX") or {}, variable.get("visualVariableInfoY") or {}):
        info = holder.get("valueExpressionInfo")
        if info and info.get("expression"):
            return info["expression"]
        if holder.get("valueExpression"):
            return holder["valueExpression"]
    return None


def _random_info(variable):
    """``(mínimo, máximo)`` si la variable es aleatoria (``VisualVariableInfoType``/``SizeVisualVariableType`` Random)."""
    for holder in (variable, variable.get("visualVariableInfoZ") or {}):
        if "Random" in (holder.get("variableType"), holder.get("visualVariableInfoType")):
            return float(holder.get("randomMin") or 0), float(holder.get("randomMax") or 0)
    return None


def _has_field(layer, name):
    if layer.fields().indexFromName(name) < 0:
        raise ValueError(tr("la capa no tiene el campo «{name}»").format(name=name))
    return name


def _source(variable, layer, notes, label):
    """``(fuente, es_expresión)``: un campo simple o una expresión (sin la normalización, ver :func:`_normalization`)."""
    raw = _expression_info(variable)
    if not raw and variable.get("field"):
        return _has_field(layer, variable["field"]), False
    if not raw:
        raise ValueError(tr("no indica el campo"))
    expression, converted = arcade_to_qgis(raw)
    if converted:
        return _has_field(layer, expression[1:-1].replace('""', '"')), False
    # Arcade con operadores aritméticos: se sustituyen solo las referencias a campos
    substituted = re.sub(r"\$feature\.([A-Za-z_]\w*)", lambda m: '"' + m.group(1) + '"', raw)
    substituted = re.sub(r"\$feature\[\s*[\"']([^\"']+)[\"']\s*\]", lambda m: '"' + m.group(1) + '"', substituted)
    if re.fullmatch(r"[\w\s\"+\-*/().,%<>=]*", substituted):
        notes.append(tr("{label}: la expresión Arcade «{raw}» se convirtió a «{substituted}»; revísala").format(label=label, raw=raw, substituted=substituted))
        return substituted, True
    notes.append(tr("{label}: la expresión Arcade «{raw}» se copió tal cual y puede no ser válida en QGIS").format(label=label, raw=raw))
    return expression, True


def _normalization(variable, layer, notes, label):
    """``[modo, campo]`` como lo guarda el panel."""
    name = variable.get("normalizationType") or "Nothing"
    mode = NORMALIZATIONS.get(name, NORMALIZE_NONE)
    if mode == NORMALIZE_NONE:
        if name != "Nothing":
            notes.append(tr("{label}: normalización {name} no reconocida, omitida").format(label=label, name=name))
        return [NORMALIZE_NONE, None]
    return [mode, _has_field(layer, variable.get("normalizationField") or "") if mode == NORMALIZE_FIELD else None]


def _base(variable, layer, notes, label):
    """Claves comunes de tamaño, color y transparencia."""
    source, is_expression = _source(variable, layer, notes, label)
    return {"enabled": True, "source": source, "is_expression": is_expression,
            "normalization": _normalization(variable, layer, notes, label)}


def _range(variable, layer, base):
    """Rango de datos: el del archivo o, si no lo trae, el de los datos."""
    low, high = variable.get("minValue"), variable.get("maxValue")
    if low is None or high is None or float(high) <= float(low):
        values = data.numeric_values(layer, value_expression(base["source"], base["is_expression"], *base["normalization"]))
        if not values:
            raise ValueError(tr("el campo no tiene valores numéricos"))
        low, high = min(values), max(values)
    return float(low), float(high)


def _steps(variable, outputs, notes, label):
    """Listas ``dataValues`` → ``outputs`` como ``(dato_mín, dato_máx, salida_mín, salida_máx)``, o ``None`` si no las trae."""
    values, results = variable.get("dataValues") or [], variable.get(outputs) or []
    if len(values) != len(results) or len(values) < 2 or float(values[-1]) <= float(values[0]):
        return None
    if len(values) > 2 and notes is not None:
        notes.append(tr("{label}: {values} valores de control reducidos al primero y al último").format(label=label, values=len(values)))
    return float(values[0]), float(values[-1]), float(results[0]), float(results[-1])


def size_scale(variable, from_zero=False):
    """Escala del plugin que siguen los tramos ``dataValues`` / ``sizeValues``, o ``None`` si no siguen ninguna.

    ``from_zero``: curva que nace en cero (proporcionales sin tamaño máximo) en vez de en el valor mínimo.
    """
    values, sizes = ([float(v) for v in variable.get(key) or []] for key in ("dataValues", "sizeValues"))
    if len(values) != len(sizes) or len(values) < 3 or values[-1] <= values[0] or sizes[-1] == sizes[0] or (from_zero and values[0] <= 0):
        return None
    first, start = (0.0, 0.0) if from_zero else (values[0], sizes[0])
    for scale, exponent in var.SCALE_EXPONENTS.items():
        if all(abs((s - start) / (sizes[-1] - start) - ((v - first) / (values[-1] - first)) ** exponent) < 0.005 for v, s in zip(values, sizes)):
            return scale
    return None


def _size(variable, layer, kind, notes):
    out_min, out_max = float(variable.get("minSize", 1)), float(variable.get("maxSize", 10))
    random = _random_info(variable)
    if random:
        # El tamaño es el propio número al azar (con el id de la entidad como semilla: siempre sale igual).
        low, high = random
        if high <= low:
            raise ValueError(tr("el rango aleatorio no es válido"))
        base = {"enabled": True, "source": f"randf({low!r}, {high!r}, $id)", "is_expression": True, "normalization": [NORMALIZE_NONE, None]}
        out_min, out_max = low, high
    else:
        base = _base(variable, layer, notes, tr("tamaño"))
        scale = size_scale(variable)
        steps = _steps(variable, "sizeValues", None if scale else notes, tr("tamaño"))
        if steps:
            low, high, out_min, out_max = steps
        else:
            low, high = _range(variable, layer, base)
    # ``valueRepresentation`` no cambia el dibujo: ArcGIS Pro 3.4 da el mismo tamaño con Radius, Area o Diameter.
    return dict(base, data_min=low, data_max=high, out_min=out_min, out_max=out_max, scale=(None if random else scale) or var.SCALE_LINEAR)


def _color(variable, layer, kind, notes):
    base = _base(variable, layer, notes, "color")
    low, high = _range(variable, layer, base)
    ramp = cim_ramps.ramp_from_cim(variable.get("colorRamp"), notes) or QgsGradientColorRamp(QColor("white"), QColor("black"))
    return dict(base, data_min=low, data_max=high, ramp=ramps.ramp_to_config(ramp),
                target=variable.get("polygonSymbolColorTarget") or FILL)


def _rotation(variable, layer, kind, notes):
    if kind != "point":
        raise ValueError(tr("la rotación solo aplica a puntos"))
    random = _random_info(variable)
    if random:
        source, is_expression = f"randf({random[0]!r}, {random[1]!r}, $id)", True
    else:
        source, is_expression = _source(variable, layer, notes, tr("rotación"))
    kind_name = variable.get("rotationTypeZ") or variable.get("rotationType") or "Geographic"
    style = var.ARITHMETIC if str(kind_name).startswith("Arith") else var.GEOGRAPHIC
    return {"enabled": True, "source": source, "is_expression": is_expression, "style": style}


def _transparency(variable, layer, kind, notes):
    """En ArcGIS la variable de transparencia no suele guardar un rango: su expresión devuelve **directamente**
    el porcentaje de transparencia (verificado en el CIM de ArcGIS Pro 3.x), y entonces es la identidad 0–100.
    Si trae ``dataValues`` y ``transparencyValues``, se usan."""
    base = _base(variable, layer, notes, tr("transparencia"))
    low, high, out_min, out_max = _steps(variable, "transparencyValues", notes, tr("transparencia")) or (0.0, 100.0, 0, 100)
    return dict(base, data_min=low, data_max=high, out_min=out_min, out_max=out_max)


_CONVERTERS = {
    "CIMSizeVisualVariable": (var.SIZE, _size),
    "CIMColorVisualVariable": (var.COLOR, _color),
    "CIMRotationVisualVariable": (var.ROTATION, _rotation),
    "CIMTransparencyVisualVariable": (var.TRANSPARENCY, _transparency),
}


def variations_from_cim(variables, layer, kind, notes):
    """Lista de variables visuales CIM → ``{tipo: configuración}`` de ``variation.py``."""
    result = {}
    for variable in variables or []:
        name = variable.get("type")
        entry = _CONVERTERS.get(name)
        if entry is None:
            notes.append(tr("variable visual {name} no soportada").format(name=name))
            continue
        key, convert = entry
        try:
            result[key] = convert(variable, layer, kind, notes)
        except ValueError as error:
            notes.append(tr("variable visual de {key}: {error}").format(key=key, error=error))
    return result
