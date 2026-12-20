"""Tendencia sobre fechas irregulares. No se rellena el NoData de una fecha con otra."""
from datetime import date
import re

from ..tools.registry import ToolError


def timeline(layers, dates):
    if (not isinstance(layers, list) or not isinstance(dates, list) or len(layers) != len(dates)
            or not 3 <= len(layers) <= 8 or any(not isinstance(k, str) or not k.strip() for k in layers)
            or len(set(layers)) != len(layers)):
        raise ToolError("Elige entre 3 y 8 capas NDVI distintas, cada una con su fecha.")
    try:
        if not all(isinstance(d, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", d) for d in dates):
            raise ValueError
        if len(set(dates)) != len(dates):
            raise ValueError
        return sorted((date.fromisoformat(d), k) for d, k in zip(dates, layers))
    except ValueError:
        raise ToolError("Usa fechas distintas con el formato AAAA-MM-DD.")


def regression(cube, days):
    """Pendiente OLS por año medio. Las medias usan la misma huella en todas las fechas."""
    import numpy as np
    years = np.asarray(days, dtype="float64") / 365.2425
    x = years - years.mean()
    valid = np.all(np.isfinite(cube) & (cube >= -1) & (cube <= 1), axis=0)
    slope = np.full(valid.shape, np.nan, dtype="float64")
    values = cube[:, valid].astype("float64")
    slope[valid] = (x[:, None] * (values - values.mean(axis=0))).sum(axis=0) / (x @ x)
    return slope, values.sum(axis=1), int(valid.sum())
