"""Comparación exacta de claves. Las variantes normalizadas sólo sirven para explicar el problema."""
from collections import Counter

LIMIT = 50000


def _index(values):
    keys = Counter()
    empty = 0
    size = 0
    for i, v in enumerate(values):
        if i >= LIMIT:
            raise ValueError("Filtra primero las capas a un máximo de 50 000 filas cada una.")
        if v is None or not str(v).strip():
            empty += 1
        else:
            key = str(v)
            size += len(key)
            if size > 5000000:
                raise ValueError("Elige un campo clave más corto.")
            keys[key] += 1
    return keys, empty


def compare(left, right):
    layer, blank = _index(left)
    table, nulls = _index(right)
    trimmed = {v.strip() for v in table}
    numbers = {v.lstrip("0") or "0" for v in trimmed if v.isascii() and v.isdigit()}
    matches = spaces = padding = 0
    for value, count in layer.items():
        clean = value.strip()
        if value in table:
            matches += count
        elif clean in trimmed:
            spaces += count
        elif clean.isascii() and clean.isdigit() and (clean.lstrip("0") or "0") in numbers:
            padding += count
    rows = sum(layer.values())+blank
    repeated = sum(v > 1 for v in table.values())
    notes = ["Coinciden %d de %d filas de la capa por su clave." % (matches, rows)]
    if rows != matches:
        notes.append("Quedan %d filas sin pareja." % (rows-matches))
    if blank or nulls:
        notes.append("Hay %d claves vacías en la capa y %d en la tabla." % (blank, nulls))
    if repeated:
        notes.append("La tabla contiene %d claves repetidas." % repeated)
    if repeated:
        notes.append("Agrupa o depura los duplicados de la tabla antes de unir.")
    if spaces:
        notes.append("Revisa los espacios al principio o al final de las claves de %d filas." % spaces)
    if padding:
        notes.append("En %d filas podrían faltar ceros iniciales. Comprueba el ancho oficial del código." % padding)
    if not matches and not (spaces or padding):
        notes.append("Revisa que ambos campos identifiquen lo mismo.")
    return dict(rows=rows, matched=matches, missing=rows-matches, repeated=repeated, spaces=spaces,
                padding=padding, empty=blank, empty_table=nulls, message=" ".join(notes),
                ready=bool(matches) and rows == matches and not (nulls or repeated))


def advise(stats):
    if not stats["layers"]:
        return ["Carga una hoja de Excel o una capa desde Datos y conexiones para empezar."]
    actions = []
    for key, text in [
        ("broken", "Repara %d fuentes sin acceso desde el panel Capas."),
        ("editing", "Revisa %d capas con ediciones pendientes antes de cerrar."),
        ("temporary", "Guarda %d capas en memoria en GeoPackage para conservarlas."),
        ("crs", "Comprueba el sistema de referencia de %d capas antes de medir o cruzar datos."),
        ("selected", "Hay una selección en %d capas. Comprueba el alcance antes de exportar."),
    ]:
        if stats[key]:
            actions.append(text % stats[key])
    if stats["tables"] and stats["vectors"]:
        actions.append("En Datos y conexiones abre Revisar unión y comprueba las claves antes de unir la tabla.")
    if not actions and stats["vectors"]:
        actions.append("Selecciona una capa y pide «revisa la calidad de mis datos» antes del análisis.")
    if not actions:
        actions.append("Comprueba la resolución y el área de interés antes de combinar rásteres.")
    return actions
