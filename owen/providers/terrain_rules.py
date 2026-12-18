"""Órdenes explícitas de análisis de terreno y cuadrículas de control."""
import re

from .course_rules import _ask, _dem, _layers, _named, _path, _plan


def _value(n, key, default):
    m = re.search(key + r"\s*(?:de\s+)?(\d+(?:[.,]\d+)?)\s*(km|m)?\b", n)
    return float(m[1].replace(",", ".")) * (1000 if m[2] == "km" else 1) if m else default


def terrain_intent(text, n, context=None):
    if re.search(r"\bgeorreferenc\w*.*\b(?:escanead\w*|imagen|png|tiff?|jpe?g)\b", n):
        image = _path(text)
        crs = re.search(r"epsg\s*:?\s*(\d+)", n)
        number = r"(-?\d+(?:\.\d+)?)"
        points = re.findall(r"[\[(]\s*" + r"\s*,\s*".join([number]*4) + r"\s*[\])]", text)
        if not image or not crs or len(points) < 3:
            return _ask("Dime la ruta entre comillas, EPSG y tres o más cruces de la cuadrícula "
                        "[columna, fila, X, Y]. Usa las coordenadas impresas en los márgenes, en puntos no alineados.")
        args = {"image": image, "crs": "EPSG:" + crs[1], "points": [list(map(float, p)) for p in points]}
        return _plan("Ajusto el escaneo a la cuadrícula.", [{"tool": "georeference_image", "args": args}])
    profile = re.search(r"\bperfil (?:de(?:l)? terreno|topografico|geologico|de elevacion)\b", n)
    if not profile and not re.search(r"\b(?:cuenca visual|viewshed|visibilidad desde)\b", n):
        return None
    layers = _layers(context, "line" if profile else "point")
    selected = _named(n, layers) or layers
    dem = _dem(n, context)
    if not dem or len(selected) != 1:
        return _ask("Indica el MDE y la capa de " + ("la traza." if profile else "puntos del observador."))
    if profile:
        name = "terrain_profile"
        args = {"dem": dem["id"], "line": selected[0]["id"], "exaggeration": _value(n, "exageracion", 1)}
    else:
        name = "viewshed"
        args = {"dem": dem["id"], "point": selected[0]["id"], "height": _value(n, "altura", 1.7),
                "radius": _value(n, "radio", 5000)}
    return _plan("Calculo el perfil." if profile else "Calculo la cuenca visual.", [{"tool": name, "args": args}])
