"""Construcción segura de expresiones de QGIS (Python puro).

Nunca se concatena un nombre de campo sin protegerlo: un campo llamado
``Población "2020"`` o ``nombre's`` no debe romper la expresión.
"""

from ..i18n import tr

#: Va dentro de las expresiones guardadas en los proyectos: es el mismo en todos los idiomas, no se traduce.
NULL_LABEL = "<Nulo>"
#: Valores que la expresión de los graduados devuelve para las clases especiales (ningún dato real los alcanza).
EXCLUDED_VALUE = -2e30
OUT_OF_RANGE_VALUE = -1e30
MULTI_FIELD_SEPARATOR = ", "

NORMALIZE_NONE = "none"
NORMALIZE_FIELD = "field"
NORMALIZE_PERCENT = "percent_of_total"
NORMALIZE_LOG = "log"

NORMALIZATIONS = {
    NORMALIZE_NONE: tr("<Ninguno>"),
    NORMALIZE_PERCENT: tr("Porcentaje del total"),
    NORMALIZE_LOG: tr("Logaritmo"),
}


def quote_field(name):
    """``nombre`` → ``"nombre"`` (las comillas dobles internas se duplican)."""
    return '"' + str(name).replace('"', '""') + '"'


def quote_string(value):
    """``texto`` → ``'texto'`` (las comillas simples internas se duplican)."""
    return "'" + str(value).replace("'", "''") + "'"


def source_expression(source, is_expression=False):
    """Convierte la selección del usuario (campo o expresión) en una expresión."""
    if is_expression:
        return f"({source})"
    return quote_field(source)


def normalized_expression(source, is_expression=False, mode=NORMALIZE_NONE, normalization_field=None):
    """Expresión numérica con la normalización de ArcGIS Pro aplicada."""
    value = source_expression(source, is_expression)
    if mode in (None, NORMALIZE_NONE):
        return source if not is_expression else value
    if mode == NORMALIZE_FIELD:
        if not normalization_field:
            raise ValueError(tr("Elige el campo de normalización."))
        return f"{value} / nullif({quote_field(normalization_field)}, 0)"
    if mode == NORMALIZE_PERCENT:
        return f"{value} / nullif(sum({value}), 0) * 100"
    if mode == NORMALIZE_LOG:
        return f"CASE WHEN {value} > 0 THEN log10({value}) END"
    raise ValueError(tr("Normalización desconocida: {mode}").format(mode=mode))


def value_expression(source, is_expression=False, mode=NORMALIZE_NONE, normalization_field=None):
    """Como :func:`normalized_expression`, pero un campo simple va siempre entre comillas."""
    if mode in (None, NORMALIZE_NONE):
        return source_expression(source, is_expression)
    return normalized_expression(source, is_expression, mode, normalization_field)


def guarded_expression(value, exclusion="", limits=None, show_excluded=False):
    """Agrega a una expresión numérica la exclusión de datos y los valores fuera de rango.

    * ``exclusion``: condición; las entidades que la cumplen devuelven nulo (no se dibujan) o
      ``EXCLUDED_VALUE`` si ``show_excluded``.
    * ``limits``: ``(mínimo, máximo)`` de las clases; lo que quede fuera, y los nulos, devuelve
      ``OUT_OF_RANGE_VALUE``. ``None`` para no mostrarlos.
    """
    cases = []
    if exclusion:
        cases.append(f"WHEN ({exclusion}) THEN {EXCLUDED_VALUE!r}" if show_excluded else f"WHEN ({exclusion}) THEN NULL")
    if limits is not None:
        low, high = (float(v) for v in limits)
        cases.append(f"WHEN ({value}) >= {low!r} AND ({value}) <= {high!r} THEN {value}")
        return f"CASE {' '.join(cases)} ELSE {OUT_OF_RANGE_VALUE!r} END"
    return f"CASE {' '.join(cases)} ELSE {value} END" if cases else value


def unique_values_expression(fields, has_nulls=False, expression=None):
    """Expresión de clasificación para valores únicos (1 a 3 campos, o una expresión).

    * Un campo sin nulos → el nombre del campo (QGIS lo muestra como campo normal).
    * Un campo o una expresión con nulos → ``coalesce(..., '<Nulo>')``, para que los nulos
      tengan su propia clase (en QGIS una categoría con valor nulo significa "todos los demás").
    * Varios campos → ``concat`` con ``", "`` como separador, igual que ArcGIS Pro.
    """
    null = quote_string(NULL_LABEL)
    if expression:
        return f"coalesce(({expression}), {null})" if has_nulls else expression
    fields = [f for f in (fields or []) if f]
    if not fields:
        raise ValueError(tr("Elige al menos un campo."))
    if len(fields) == 1:
        if not has_nulls:
            return fields[0]
        return f"coalesce({quote_field(fields[0])}, {null})"
    parts = [f"coalesce(to_string({quote_field(f)}), {null})" for f in fields]
    separator = quote_string(MULTI_FIELD_SEPARATOR)
    return "concat(" + f", {separator}, ".join(parts) + ")"
