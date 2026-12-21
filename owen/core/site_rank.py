"""Priorización relativa y reproducible de sitios. No infiere demanda ni tiempos de viaje."""
from dataclasses import dataclass, replace
import math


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
    keys = ("demand", "service", "road")
    scales = []
    for key, weight in zip(keys, weights):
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
    return result + sorted((s for s in sites if s.excluded), key=lambda s: s.fid), effective
