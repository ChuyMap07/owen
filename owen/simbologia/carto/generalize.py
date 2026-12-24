"""Simplificar y suavizar una lista de puntos. Los extremos de una línea abierta no se mueven."""

import heapq
import math

import numpy as np

from .geometry import polyline


def _area(a, b, c):
    """Área con signo del triángulo; positiva si gira a la izquierda."""
    return ((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])) / 2.0


# -- simplificar --------------------------------------------------------------------------

def douglas_peucker(points, closed, tolerance):
    """Conservar puntos críticos: el algoritmo de GEOS que ya usa QGIS."""
    if closed:
        # Un anillo no tiene cuerda: se parte en el vértice más alejado del primero.
        x0, y0 = points[0]
        far = max(range(len(points)), key=lambda i: (points[i][0] - x0) ** 2 + (points[i][1] - y0) ** 2)
        if 0 < far < len(points) - 1:
            return (douglas_peucker(points[:far + 1], False, tolerance)[:-1]
                    + douglas_peucker(points[far:], False, tolerance))
    if len(points) < 3:
        return list(points)
    return [(p.x(), p.y()) for p in polyline(points).simplify(tolerance).asPolyline()]


def _by_area(points, closed, tolerance, weight):
    limit, count = tolerance * tolerance, len(points)
    before, after = list(range(-1, count - 1)), list(range(1, count + 1))
    alive, version = [True] * count, [0] * count
    keep = 4 if closed else 2

    def effective(i):
        a, b, c = points[before[i]], points[i], points[after[i]]
        return abs(_area(a, b, c)) * weight(a, b, c)

    heap = [(effective(i), i, 0) for i in range(1, count - 1)]
    heapq.heapify(heap)
    left = count
    while heap and left > keep:
        area, i, stamp = heapq.heappop(heap)
        if not alive[i] or stamp != version[i]:
            continue
        if area >= limit:
            break
        alive[i] = False
        left -= 1
        previous, following = before[i], after[i]
        after[previous], before[following] = following, previous
        for j in (previous, following):
            if 0 < j < count - 1:
                version[j] += 1
                # Un vértice nunca pesa menos que el que se acaba de quitar (Visvalingam-Whyatt).
                heapq.heappush(heap, (max(area, effective(j)), j, version[j]))
    return [point for point, here in zip(points, alive) if here]


def visvalingam(points, closed, tolerance):
    """Conservar áreas efectivas (Visvalingam-Whyatt): quita triángulos menores que ``tolerance²``."""
    return _by_area(points, closed, tolerance, lambda a, b, c: 1.0)


#: Diferencia con 90° (en grados) hasta la que un vértice cuenta como esquina recta.
_SQUARE = 15.0


def _shape_weight(a, b, c):
    """Peso de un vértice en ArcGIS Pro (medido en 3.4): alargado pesa más y una esquina casi recta pesa 1."""
    base, first, second = math.dist(a, c), math.dist(a, b), math.dist(b, c)
    height = 2.0 * abs(_area(a, b, c)) / base if base else 0.0
    if height == 0:
        return 1.0
    cosine = (first * first + second * second - base * base) / (2.0 * first * second)
    if abs(math.degrees(math.acos(max(-1.0, min(1.0, cosine)))) - 90.0) <= _SQUARE:
        return 1.0
    return max(base / height, height / base)


def weighted_area(points, closed, tolerance):
    """Áreas efectivas ponderadas (Zhou y Jones), con el peso por forma que usa ArcGIS Pro."""
    return _by_area(points, closed, tolerance, _shape_weight)


def _bend_size(points):
    """Superficie de la curva, corregida por su forma: una curva compacta pesa menos (Wang y Müller)."""
    ring = points + points[:1]
    area = abs(sum(_area(points[0], b, c) for b, c in zip(ring[1:], ring[2:])))
    perimeter = sum(math.dist(b, c) for b, c in zip(ring, ring[1:]))
    # superficie × raíz(0.75 / compacidad); 0.75 es la compacidad de un semicírculo.
    return perimeter * math.sqrt(0.75 * area / (4.0 * math.pi))


def bends(points, closed, tolerance):
    """Conservar curvas críticas (Wang y Müller).

    Una curva es un tramo que gira siempre hacia el mismo lado. Se quita, de la menor a la mayor, la que
    pesa menos que un semicírculo de diámetro ``tolerance``.
    """
    limit = math.pi * tolerance * tolerance / 8.0
    points = list(points)
    while len(points) > (4 if closed else 2):
        runs, start, sign = [], 1, 0
        for i in range(1, len(points) - 1):
            turn = _area(points[i - 1], points[i], points[i + 1])
            here = (turn > 0) - (turn < 0)
            if here and sign and here != sign:
                runs.append((start, i - 1))
                start = i
            sign = here or sign
        runs.append((start, len(points) - 2))
        sizes = [_bend_size(points[a - 1:b + 2]) for a, b in runs]
        drop = set()
        for i, (a, b) in enumerate(runs):
            neighbours = sizes[max(0, i - 1):i] + sizes[i + 1:i + 2]
            if 1e-9 * limit < sizes[i] < limit and all(sizes[i] <= other for other in neighbours) and a - 1 not in drop:
                drop.update(range(a, b + 1))
        if not drop or len(points) - len(drop) < (4 if closed else 2):
            break
        points = [point for i, point in enumerate(points) if i not in drop]
    return points


# -- suavizar -----------------------------------------------------------------------------

#: Muestras por tolerancia de suavizado.
_SAMPLES = 24
#: La tolerancia no pasa de esta parte del largo de la línea.
_LONGEST = 5.0
#: Alcance del núcleo, en veces su escala (tolerancia / 3); más lejos pesa menos de 1e-6.
_REACH = 16.0


def paek(points, closed, tolerance):
    """Aproximación polinómica con núcleo exponencial (Bodansky y otros), igual a la de ArcGIS Pro 3.4.

    Cada punto es una regresión cuadrática local con peso exp(-3·distancia / tolerancia). En una línea abierta
    el resultado se acerca al extremo original en la primera y la última tolerancia, para no moverlo.
    """
    line = np.array(points, dtype=float)
    lengths = np.concatenate(([0.0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))))
    total = float(lengths[-1])
    if len(points) < 3 or total <= 0:
        return list(points)
    tolerance = min(tolerance, total / _LONGEST)
    count = int(math.ceil(total / (tolerance / _SAMPLES)))
    step = total / count
    at = np.linspace(0.0, total, count + 1)
    samples = np.column_stack([np.interp(at, lengths, line[:, axis]) for axis in (0, 1)])
    half = int(math.ceil(_REACH * tolerance / 3.0 / step))
    if closed:
        places, inside = np.arange(-half, count + half + 1), np.ones(count + 2 * half + 1)
        extended = samples[places % count]
    else:  # más allá del extremo no hay datos: esas muestras no pesan
        extended = np.vstack([np.zeros((half, 2)), samples - samples[0], np.zeros((half, 2))])
        inside = np.concatenate([np.zeros(half), np.ones(count + 1), np.zeros(half)])
        inside[half] = inside[half + count] = 0.5
    origin = np.zeros(2) if closed else samples[0]
    offsets = np.arange(-half, half + 1) * step * 3.0 / tolerance
    weights = np.exp(-np.abs(offsets))

    def moment(power, values):  # suma, alrededor de cada muestra, de peso · distancia^potencia · valor
        return np.convolve(values, (weights * offsets ** power)[::-1], mode="valid")

    grid = [moment(power, inside) for power in range(5)]
    system = np.stack([np.stack([grid[row + col] for col in range(3)], axis=-1) for row in range(3)], axis=-2)
    sides = np.stack([np.stack([moment(row, extended[:, axis] * inside) for axis in (0, 1)], axis=-1)
                      for row in range(3)], axis=-2)
    smooth = np.linalg.solve(system, sides)[:, 0, :] + origin
    if not closed:
        for distance, end in ((at, line[0]), (total - at, line[-1])):
            pull = (np.clip(1.0 - distance / tolerance, 0.0, 1.0) ** 2)[:, None]
            smooth = (1.0 - pull) * smooth + pull * end
    result = [tuple(map(float, point)) for point in smooth]
    if closed:
        result[-1] = result[0]
    else:
        result[0], result[-1] = tuple(points[0]), tuple(points[-1])
    # Quita las muestras que no aportan forma (1/1500 de la tolerancia).
    return douglas_peucker(result, closed, tolerance / 1500.0)


def bezier(points, closed, strength=1.0, steps=10):
    """Curvas de Bézier que pasan por todos los vértices. QGIS no guarda curvas de Bézier: salen en segmentos."""
    count = len(points)
    if count < 3:
        return list(points)

    def tangent(i):
        if closed:
            before, after = points[i - 1] if i % (count - 1) else points[-2], points[i % (count - 1) + 1]
        elif i in (0, count - 1):
            return 0.0, 0.0
        else:
            before, after = points[i - 1], points[i + 1]
        dx, dy = after[0] - before[0], after[1] - before[1]
        size = math.hypot(dx, dy)
        return (dx / size, dy / size) if size else (0.0, 0.0)

    result = [tuple(points[0])]
    for i in range(count - 1):
        a, d = points[i], points[i + 1]
        handle = strength * math.dist(a, d) / 3.0
        (ax, ay), (dx, dy) = tangent(i), tangent(i + 1)
        b = (a[0] + ax * handle, a[1] + ay * handle)
        c = (d[0] - dx * handle, d[1] - dy * handle)
        for step in range(1, steps):
            t = step / steps
            u = 1.0 - t
            result.append(tuple(u ** 3 * a[k] + 3 * u * u * t * b[k] + 3 * u * t * t * c[k] + t ** 3 * d[k]
                                for k in (0, 1)))
        result.append(tuple(d))
    return result
