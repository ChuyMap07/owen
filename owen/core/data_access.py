"""Selección explícita de bases y campos del panel de datos. Sin credenciales ni SQL."""
import re
from .text import normalize


def connection_name(names, requested=None):
    names = sorted(names)
    if requested:
        if requested in names:
            return requested
        matches = [s for s in names if s.casefold() == requested.casefold()]
        if len(matches) == 1:
            return matches[0]
        raise ValueError("Elige una conexión guardada de la lista. No encuentro ese nombre exacto.")
    if len(names) == 1:
        return names[0]
    if not names:
        raise ValueError("Primero crea una conexión PostgreSQL en el administrador de fuentes de QGIS.")
    raise ValueError("Hay varias conexiones. Indica cuál usar entre %s." % ", ".join(names))


def field_hint(fields, hints):
    for hint in hints:
        candidates = [f for f in fields if normalize(f).replace(" ", "_") == hint]
        if len(candidates) == 1:
            return candidates[0]
    return ""


def table_name(label):
    value = re.sub("[^a-z0-9_]+", "_", normalize(label)).strip("_") or "capa"
    return ("capa_"+value if value[0].isdigit() else value)[:63]


def new_table(name):
    return bool(re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", name))
