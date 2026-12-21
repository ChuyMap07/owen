"""Priorización relativa y reproducible de sitios. No infiere demanda ni tiempos de viaje."""
from dataclasses import dataclass, replace
import math

KEYS = ("demand", "service", "road")


@dataclass(frozen=True)
class Site:
    fid: int
    xy: tuple
    demand: float
    service: float
    road: float
    excluded: bool
    score: float = None
    rank: int = None


def rank(sites, weights):
    if len(weights) != 3 or any(type(w) is not int or not 0 <= w <= 100 for w in weights) or sum(weights) != 100:
        raise ValueError("Los tres pesos deben sumar 100 %.")
    available = [s for s in sites if not s.excluded]
    if len(available) < 2:
        raise ValueError("Se necesitan al menos dos sitios fuera de las exclusiones.")
    scales = []
    for key, weight in zip(KEYS, weights):
        values = [getattr(s, key) for s in available]
        if not all(math.isfinite(v) and v >= 0 for v in values):
            raise ValueError("La demanda y las distancias deben ser finitas y no negativas.")
        low, high = min(values), max(values)
        if high > low and weight:
            scales.append((key, low, high-low, weight))
    total = sum(w for _, _, _, w in scales)
    if not total:
        raise ValueError("Los criterios con peso son idénticos en todos los sitios admisibles.")

    def score(site):
        points = 0.0
        for key, low, span, weight in scales:
            fraction = (getattr(site, key)-low)/span
            points += weight * (1-fraction if key == "road" else fraction)
        return round(points/total*100, 6)

    ordered = sorted((replace(s, score=score(s)) for s in available), key=lambda s: (-s.score, s.fid))
    result = []
    for i, s in enumerate(ordered):
        place = i+1 if not i or s.score != ordered[i-1].score else result[-1].rank
        result.append(replace(s, rank=place))
    effective = {k: round(100*w/total, 2) for k, _, _, w in scales}
    return result + sorted((replace(s, rank=None, score=None) for s in sites if s.excluded),
                           key=lambda s: s.fid), effective


@dataclass(frozen=True)
class Scenario:
    weights: tuple
    effective: tuple
    leaders: tuple
    score: float


@dataclass(frozen=True)
class Range:
    best: int
    worst: int
    first: int
    low: float
    high: float


def compare(sites, weights, step=10):
    """Base y transferencias entre dos criterios activos, sobre las mismas mediciones."""
    if type(step) is not int or not 1 <= step <= 100:
        raise ValueError("La variación debe estar entre 1 y 100 puntos porcentuales.")
    if len({s.fid for s in sites}) != len(sites):
        raise ValueError("Los identificadores de los sitios se repiten.")
    base, used = rank(sites, weights)
    samples = {s.fid: [] for s in base if not s.excluded}
    scenarios = []

    def record(requested, ordered, effective):
        leaders = tuple(s.fid for s in ordered if s.rank == 1)
        scenarios.append(Scenario(tuple(requested), tuple(effective.get(k, 0) for k in KEYS),
                                  leaders, ordered[0].score))
        for s in ordered:
            if not s.excluded:
                samples[s.fid].append(s)

    record(weights, base, used)
    active = [i for i, name in enumerate(KEYS) if name in used]
    for source in active:
        if weights[source] < step:
            continue
        for target in active:
            if source == target:
                continue
            modified = list(weights)
            modified[source] -= step
            modified[target] += step
            record(modified, *rank(sites, modified))

    ranges = {}
    for fid, variants in samples.items():
        ranks = [s.rank for s in variants]
        scores = [s.score for s in variants]
        ranges[fid] = Range(min(ranks), max(ranks), ranks.count(1), min(scores), max(scores))
    return base, used, tuple(scenarios), ranges
