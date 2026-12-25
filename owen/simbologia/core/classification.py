"""Métodos de clasificación equivalentes a los de ArcGIS Pro.

Este módulo es Python puro (numpy es opcional) para poder probarlo sin QGIS.

Todas las funciones devuelven un :class:`Classification` con:

* ``minimum``: el límite inferior de la primera clase (el mínimo de los datos).
* ``breaks``: los límites *superiores* de cada clase, en orden ascendente.
  La clase ``i`` cubre ``(breaks[i-1], breaks[i]]`` y la primera ``[minimum, breaks[0]]``.
* ``labels``: etiquetas sugeridas (solo algunos métodos, como desviación estándar).
"""

import bisect
import math
from dataclasses import dataclass, field
from ..i18n import tr

try:  # numpy acelera Jenks, pero no es obligatorio.
    import numpy as _np
except Exception:  # pragma: no cover - depende del entorno
    _np = None


NATURAL_BREAKS = "natural_breaks"
EQUAL_INTERVAL = "equal_interval"
DEFINED_INTERVAL = "defined_interval"
QUANTILE = "quantile"
GEOMETRIC_INTERVAL = "geometric_interval"
STANDARD_DEVIATION = "standard_deviation"
MANUAL = "manual"

METHODS = {
    NATURAL_BREAKS: tr("Rupturas naturales (Jenks)"),
    EQUAL_INTERVAL: tr("Intervalos iguales"),
    DEFINED_INTERVAL: tr("Intervalo definido"),
    QUANTILE: tr("Cuantil"),
    GEOMETRIC_INTERVAL: tr("Intervalo geométrico"),
    STANDARD_DEVIATION: tr("Desviación Típica"),
    MANUAL: tr("Intervalo manual"),
}

#: Fracciones de desviación estándar que ofrece ArcGIS Pro.
#: ``ClassificationMethod`` del CIM (CIMRenderers.md) → método del complemento.
CIM_METHODS = {
    "DefinedInterval": DEFINED_INTERVAL, "EqualInterval": EQUAL_INTERVAL, "GeometricalInterval": GEOMETRIC_INTERVAL,
    "Manual": MANUAL, "NaturalBreaks": NATURAL_BREAKS, "Quantile": QUANTILE, "StandardDeviation": STANDARD_DEVIATION,
}

STD_DEV_FRACTIONS = {
    1.0: tr("1 desv. est."),
    0.5: tr("1/2 desv. est."),
    1.0 / 3.0: tr("1/3 desv. est."),
    0.25: tr("1/4 desv. est."),
}

MAX_CLASSES = 32
#: Máximo de clases que puede producir "intervalo definido" antes de pedir un intervalo mayor.
MAX_DEFINED_CLASSES = 100
#: Tamaño de muestra para Jenks (el algoritmo es cuadrático).
JENKS_SAMPLE_SIZE = 3000
#: "Tamaño máximo de muestra" por defecto de ArcGIS Pro para estadísticas y cortes.
DEFAULT_SAMPLE_SIZE = 10000
#: Las clases de desviación estándar se extienden como mucho ±3 desviaciones.
STD_DEV_LIMIT = 3.0


@dataclass
class Classification:
    minimum: float
    breaks: list
    labels: list = field(default_factory=list)

    @property
    def class_count(self):
        return len(self.breaks)

    def ranges(self):
        """Lista de tuplas ``(inferior, superior)``."""
        result = []
        lower = self.minimum
        for upper in self.breaks:
            result.append((lower, upper))
            lower = upper
        return result


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def clean_values(values):
    """Convierte a float, descarta nulos/NaN/infinitos y ordena."""
    result = []
    for value in values:
        if value is None:
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(number):
            result.append(number)
    result.sort()
    return result


def _finish(minimum, maximum, breaks, labels=None):
    """Ordena, elimina duplicados y garantiza que el último corte sea >= máximo."""
    unique = []
    for value in sorted(breaks):
        if value < minimum:
            continue
        if not unique or not math.isclose(value, unique[-1], rel_tol=1e-12, abs_tol=1e-12):
            unique.append(value)
    if not unique or unique[-1] < maximum:
        unique.append(maximum)
    if labels is not None and len(labels) != len(unique):
        labels = []
    return Classification(minimum, unique, labels or [])


def class_counts(values, classification):
    """Cuenta cuántos valores caen en cada clase."""
    data = clean_values(values)
    counts = [0] * classification.class_count
    for value in data:
        counts[class_index(value, classification.breaks)] += 1
    return counts


def class_counts_and_outside(values, classification):
    """``(recuento por clase, valores fuera de los límites)``: lo que de verdad se dibuja."""
    counts = [0] * classification.class_count
    if not counts:
        return counts, len(values)
    outside = 0
    for value in values:
        if value < classification.minimum or value > classification.breaks[-1]:
            outside += 1
        else:
            counts[class_index(value, classification.breaks)] += 1
    return counts, outside


def sample_values(values, size):
    """Muestra de como mucho ``size`` valores (0 = todos), ordenada.

    Es determinista y siempre incluye el mínimo y el máximo, para que ninguna entidad quede fuera
    de las clases por culpa de la muestra."""
    data = clean_values(values)
    return _sample(data, max(2, int(size))) if size else data


def class_index(value, breaks):
    """Índice de clase para ``value`` (búsqueda binaria sobre los límites superiores)."""
    low, high = 0, len(breaks) - 1
    if high < 0:
        return -1
    if value > breaks[high]:
        return high
    while low < high:
        mid = (low + high) // 2
        if value <= breaks[mid]:
            high = mid
        else:
            low = mid + 1
    return low


def statistics(values):
    """Estadísticas descriptivas como las que muestra ArcGIS Pro junto al histograma."""
    data = clean_values(values)
    if not data:
        return {"count": 0, "minimum": None, "maximum": None, "sum": None, "mean": None, "std_dev": None}
    count = len(data)
    total = sum(data)
    mean = total / count
    variance = sum((value - mean) ** 2 for value in data) / count
    return {
        "count": count,
        "minimum": data[0],
        "maximum": data[-1],
        "sum": total,
        "mean": mean,
        "std_dev": math.sqrt(variance),
    }


def histogram(values, bins=40, minimum=None, maximum=None):
    """Devuelve ``(conteos, bordes)``; ``bordes`` tiene ``len(conteos) + 1`` elementos."""
    data = clean_values(values)
    if not data:
        return [], []
    low = data[0] if minimum is None else minimum
    high = data[-1] if maximum is None else maximum
    bins = max(1, int(bins))
    if high <= low:
        return [len(data)], [low, high]
    width = (high - low) / bins
    counts = [0] * bins
    for value in data:
        if value < low or value > high:
            continue
        index = min(bins - 1, int((value - low) / width))
        counts[index] += 1
    edges = [low + width * i for i in range(bins)] + [high]
    return counts, edges


# ---------------------------------------------------------------------------
# Métodos
# ---------------------------------------------------------------------------

def equal_interval(values, classes):
    data = clean_values(values)
    if not data:
        return Classification(0.0, [])
    minimum, maximum = data[0], data[-1]
    classes = _clamp_classes(classes)
    if maximum == minimum:
        return Classification(minimum, [maximum])
    step = (maximum - minimum) / classes
    breaks = [minimum + step * (i + 1) for i in range(classes - 1)] + [maximum]
    return _finish(minimum, maximum, breaks)


def defined_interval(values, interval):
    data = clean_values(values)
    if not data:
        return Classification(0.0, [])
    minimum, maximum = data[0], data[-1]
    interval = float(interval or 0)
    if interval <= 0:
        raise ValueError(tr("El tamaño del intervalo debe ser mayor que cero."))
    if maximum == minimum:
        return Classification(minimum, [maximum])
    start = math.floor(minimum / interval) * interval
    count = math.ceil((maximum - start) / interval - 1e-9)
    if count > MAX_DEFINED_CLASSES:
        raise ValueError(
            tr("Ese intervalo produciría {count} clases (máximo {MAX_DEFINED_CLASSES}). Usa un intervalo mayor.").format(count=count, MAX_DEFINED_CLASSES=MAX_DEFINED_CLASSES)
        )
    breaks = [start + interval * (i + 1) for i in range(max(1, count))]
    # Los límites son múltiplos exactos del intervalo, como en ArcGIS Pro.
    breaks = [round(b, 12) for b in breaks]
    if breaks[-1] < maximum:
        breaks.append(breaks[-1] + interval)
    return _finish(minimum, breaks[-1], breaks)


def quantile(values, classes):
    data = clean_values(values)
    if not data:
        return Classification(0.0, [])
    minimum, maximum = data[0], data[-1]
    classes = _clamp_classes(classes)
    n = len(data)
    breaks = []
    for i in range(1, classes):
        position = math.ceil(i * n / classes) - 1
        breaks.append(data[max(0, min(n - 1, position))])
    breaks.append(maximum)
    return _finish(minimum, maximum, breaks)


def natural_breaks(values, classes):
    """Cortes naturales de Jenks (algoritmo exacto de Fisher sobre una muestra)."""
    data = clean_values(values)
    if not data:
        return Classification(0.0, [])
    minimum, maximum = data[0], data[-1]
    distinct = sorted(set(data))
    classes = min(_clamp_classes(classes), len(distinct))
    if classes <= 1:
        return Classification(minimum, [maximum])
    if len(distinct) <= classes:
        return _finish(minimum, maximum, distinct)

    sample = _sample(data, JENKS_SAMPLE_SIZE)
    if _np is not None:
        breaks = _jenks_numpy(sample, classes)
    else:
        breaks = _jenks_python(_sample(data, 600), classes)
    breaks[-1] = maximum
    return _finish(minimum, maximum, breaks)


def geometric_interval(values, classes):
    """Intervalo geométrico.

    Los anchos de clase siguen una serie geométrica ``w, w·r, w·r², …`` que suma el
    rango de los datos. Igual que en ArcGIS Pro, se elige la razón ``r`` que hace que
    cada clase tenga aproximadamente la misma cantidad de valores, manteniendo un
    cambio constante entre intervalos.
    """
    data = clean_values(values)
    if not data:
        return Classification(0.0, [])
    minimum, maximum = data[0], data[-1]
    classes = _clamp_classes(classes)
    if maximum == minimum or classes == 1:
        return Classification(minimum, [maximum])

    span = maximum - minimum
    target = len(data) / classes
    best = None
    # Búsqueda en escala logarítmica de r entre 1/50 y 50.
    steps = 400
    for step in range(steps + 1):
        ratio = math.exp(math.log(1 / 50) + (math.log(50) - math.log(1 / 50)) * step / steps)
        breaks = _geometric_breaks(minimum, span, classes, ratio)
        counts = class_counts(data, Classification(minimum, breaks))
        score = sum((count - target) ** 2 for count in counts)
        # En empate, preferir la razón más cercana a 1 (intervalos más regulares).
        key = (score, abs(math.log(ratio)))
        if best is None or key < best[0]:
            best = (key, breaks)
    return _finish(minimum, maximum, best[1])


def _geometric_breaks(minimum, span, classes, ratio):
    if math.isclose(ratio, 1.0):
        widths = [span / classes] * classes
    else:
        first = span * (ratio - 1) / (ratio ** classes - 1)
        widths = [first * ratio ** i for i in range(classes)]
    breaks = []
    position = minimum
    for width in widths:
        position += width
        breaks.append(position)
    breaks[-1] = minimum + span
    return breaks


def standard_deviation(values, fraction=1.0):
    """Clases a partir de la media y la desviación estándar.

    Con 1 desviación, la clase central queda centrada en la media (±0.5 desv.),
    como en ArcGIS Pro. Con fracciones menores, los cortes parten de la media.
    """
    data = clean_values(values)
    if not data:
        return Classification(0.0, [])
    stats = statistics(data)
    minimum, maximum = data[0], data[-1]
    mean, std = stats["mean"], stats["std_dev"]
    if std == 0:
        return Classification(minimum, [maximum], [_sd_label(None, None)])

    fraction = float(fraction)
    if fraction <= 0:
        raise ValueError(tr("La fracción de desviación estándar debe ser mayor que cero."))
    offset = fraction / 2.0 if math.isclose(fraction, 1.0) else 0.0
    positions = []
    k = 0
    while True:
        position = offset + k * fraction
        if position > STD_DEV_LIMIT + 1e-9:
            break
        positions.append(position)
        if position != 0:
            positions.append(-position)
        k += 1
    positions = sorted(set(round(p, 9) for p in positions))

    cut_positions = [p for p in positions if minimum < mean + p * std < maximum]
    breaks = [mean + p * std for p in cut_positions] + [maximum]

    labels = []
    lower_position = None
    for upper_position in cut_positions + [None]:
        labels.append(_sd_label(lower_position, upper_position))
        lower_position = upper_position
    return _finish(minimum, maximum, breaks, labels)


def _sd_label(lower, upper):
    def fmt(value):
        text = f"{value:.2f}".rstrip("0").rstrip(".")
        return "0" if text in ("-0", "") else text

    if lower is None and upper is None:
        return tr("Media")
    if lower is None:
        return tr("< {upper} desv. est.").format(upper=fmt(upper))
    if upper is None:
        return tr("> {lower} desv. est.").format(lower=fmt(lower))
    return tr("{lower} – {upper} desv. est.").format(lower=fmt(lower), upper=fmt(upper))


def manual(values, breaks):
    data = clean_values(values)
    if not data:
        return Classification(0.0, sorted(float(b) for b in breaks))
    minimum, maximum = data[0], data[-1]
    ordered = sorted(float(b) for b in breaks)
    upper = max(maximum, ordered[-1]) if ordered else maximum
    return _finish(minimum, upper, ordered)


def custom_breaks(minimum, breaks):
    """Cortes escritos por el usuario, sin extenderlos a los datos (lo que sobra queda fuera de rango)."""
    ordered = sorted(float(b) for b in breaks)
    if not ordered:
        raise ValueError(tr("Se necesita al menos una clase."))
    minimum = float(minimum)
    if ordered[0] < minimum:
        raise ValueError(tr("El límite superior de la primera clase no puede ser menor que el valor mínimo."))
    return _finish(minimum, ordered[-1], ordered)


def insert_break(classification, value):
    """Divide en dos la clase que contiene ``value`` → ``(clasificación, índice del corte nuevo)``."""
    value = float(value)
    breaks = classification.breaks
    if not breaks or not classification.minimum < value < breaks[-1]:
        raise ValueError(tr("El corte nuevo debe quedar entre el valor mínimo y el máximo de las clases."))
    if len(breaks) >= MAX_DEFINED_CLASSES:
        raise ValueError(tr("No se admiten más de {MAX_DEFINED_CLASSES} clases.").format(MAX_DEFINED_CLASSES=MAX_DEFINED_CLASSES))
    result = custom_breaks(classification.minimum, [*breaks, value])
    if len(result.breaks) == len(breaks):
        raise ValueError(tr("Ya existe un corte en ese valor."))
    return result, class_index(value, breaks)


def merge_classes(classification, first, last):
    """Combina las clases contiguas ``first``…``last`` (quita los cortes que las separan)."""
    if not 0 <= first < last < classification.class_count:
        raise ValueError(tr("Elige dos o más clases contiguas para combinarlas."))
    breaks = classification.breaks[:first] + classification.breaks[last:]
    return Classification(classification.minimum, breaks)


def ramp_positions(count, critical=None):
    """Posición (0 a 1) de cada clase en la rampa.

    ``critical`` es el índice de la clase cuyo límite superior es el corte crítico: las clases de
    abajo usan la primera mitad de la rampa y las de arriba la segunda. Con las mismas clases a
    cada lado el resultado es igual que sin corte crítico."""
    if critical is None or not 0 <= critical < count - 1:
        return [0.0] if count == 1 else [i / (count - 1) for i in range(count)]
    below, above = critical + 1, count - critical - 1
    low = [i / (2 * below - 1) for i in range(below)]
    high = [(above + i) / (2 * above - 1) for i in range(above)]
    return low + high


def classify(values, method, classes=5, interval=None, std_fraction=1.0, manual_breaks=None):
    """Punto de entrada único que despacha según ``method``."""
    if method == NATURAL_BREAKS:
        return natural_breaks(values, classes)
    if method == EQUAL_INTERVAL:
        return equal_interval(values, classes)
    if method == DEFINED_INTERVAL:
        return defined_interval(values, interval)
    if method == QUANTILE:
        return quantile(values, classes)
    if method == GEOMETRIC_INTERVAL:
        return geometric_interval(values, classes)
    if method == STANDARD_DEVIATION:
        return standard_deviation(values, std_fraction)
    if method == MANUAL:
        return manual(values, manual_breaks or [])
    raise ValueError(tr("Método de clasificación desconocido: {method}").format(method=method))


def suggested_interval(values, classes=5):
    """Un intervalo "redondo" razonable para el método de intervalo definido."""
    data = clean_values(values)
    if len(data) < 2 or data[-1] == data[0]:
        return 1.0
    raw = (data[-1] - data[0]) / max(1, classes)
    magnitude = 10 ** math.floor(math.log10(raw))
    for nice in (1, 2, 2.5, 5, 10):
        if raw <= nice * magnitude:
            return nice * magnitude
    return 10 * magnitude


# ---------------------------------------------------------------------------
# Etiquetas
# ---------------------------------------------------------------------------

def format_number(value, decimals=2, thousands=",", decimal=".", trim_zeros=False):
    text = f"{value:,.{max(0, int(decimals))}f}"
    if trim_zeros and "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(",", "\x00").replace(".", decimal).replace("\x00", thousands)


def range_labels(classification, decimals=2, first_as_range=False, **fmt):
    """Etiquetas al estilo ArcGIS Pro: ``≤ 10``, ``10.01 - 20``, ``20.01 - 30``…

    Con ``first_as_range`` la primera clase también es un rango (``-38.916 - 302.689``), como en el
    ráster Clasificar de ArcGIS Pro (verificado contra su CIM)."""
    labels = []
    unit = 10 ** (-max(0, int(decimals)))
    for index, (lower, upper) in enumerate(classification.ranges()):
        if index == 0 and first_as_range:
            labels.append(f"{format_number(lower, decimals, **fmt)} - {format_number(upper, decimals, **fmt)}")
        elif index == 0:
            labels.append(f"≤ {format_number(upper, decimals, **fmt)}")
        else:
            start = lower + unit
            if start > upper:
                start = upper
            labels.append(f"{format_number(start, decimals, **fmt)} - {format_number(upper, decimals, **fmt)}")
    return labels


def feature_labels(classification, values, decimals=2):
    """Etiquetas con el menor y el mayor valor que hay en cada clase; una clase vacía conserva la de sus cortes."""
    labels = range_labels(classification, decimals)
    values = sorted(values)
    ranges = classification.ranges()
    start = bisect.bisect_left(values, ranges[0][0]) if ranges else 0
    for index, (_, upper) in enumerate(ranges):
        end = bisect.bisect_right(values, upper)
        if end > start:
            low, high = format_number(values[start], decimals), format_number(values[end - 1], decimals)
            labels[index] = low if low == high else f"{low} - {high}"
        start = max(start, end)
    return labels


# ---------------------------------------------------------------------------
# Implementación interna
# ---------------------------------------------------------------------------

def _clamp_classes(classes):
    try:
        classes = int(classes)
    except (TypeError, ValueError):
        classes = 5
    return max(1, min(MAX_CLASSES, classes))


def _sample(data, size):
    """Muestra determinista y uniforme sobre los datos ordenados (conserva la distribución)."""
    n = len(data)
    if n <= size:
        return list(data)
    step = (n - 1) / (size - 1)
    return [data[round(i * step)] for i in range(size)]


def _jenks_numpy(data, classes):
    x = _np.asarray(data, dtype=float)
    n = len(x)
    s1 = _np.concatenate(([0.0], _np.cumsum(x)))
    s2 = _np.concatenate(([0.0], _np.cumsum(x * x)))

    def ssd(j, i):  # j: arreglo de inicios, i: fin inclusivo
        count = i + 1 - j
        total = s1[i + 1] - s1[j]
        return (s2[i + 1] - s2[j]) - total * total / count

    idx = _np.arange(n)
    previous = ssd(_np.zeros(n, dtype=int), idx)
    back = []
    for c in range(1, classes):
        current = _np.full(n, _np.inf)
        arg = _np.zeros(n, dtype=int)
        for i in range(c, n):
            j = _np.arange(c, i + 1)
            candidates = previous[j - 1] + ssd(j, i)
            best = int(_np.argmin(candidates))
            current[i] = candidates[best]
            arg[i] = j[best]
        back.append(arg)
        previous = current
    return _backtrack(data, back, classes)


def _jenks_python(data, classes):
    n = len(data)
    s1 = [0.0]
    s2 = [0.0]
    for value in data:
        s1.append(s1[-1] + value)
        s2.append(s2[-1] + value * value)

    def ssd(j, i):
        count = i + 1 - j
        total = s1[i + 1] - s1[j]
        return (s2[i + 1] - s2[j]) - total * total / count

    previous = [ssd(0, i) for i in range(n)]
    back = []
    for c in range(1, classes):
        current = [math.inf] * n
        arg = [0] * n
        for i in range(c, n):
            best_value, best_j = math.inf, c
            for j in range(c, i + 1):
                value = previous[j - 1] + ssd(j, i)
                if value < best_value:
                    best_value, best_j = value, j
            current[i] = best_value
            arg[i] = best_j
        back.append(arg)
        previous = current
    return _backtrack(data, back, classes)


def _backtrack(data, back, classes):
    n = len(data)
    breaks = [data[n - 1]]
    i = n - 1
    for c in range(classes - 1, 0, -1):
        j = int(back[c - 1][i])
        breaks.append(data[j - 1])
        i = j - 1
    breaks.reverse()
    return breaks
