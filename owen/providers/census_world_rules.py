"""Selección de censo, nivel territorial y variable sin confundir el año con un código."""
import re

from .course_rules import _ask, _plan

LEVELS = [
    ("manzanas", "manzanas?|quarteiroes|blocks?"), ("zonas", "zonas?|zones?"),
    ("municipios", "municipios?|municipalities|municipalidad(?:es)?"), ("comunas", "comunas?|communes?"),
    ("regiones", "regiones|regions|regioes"), ("departamentos", "departamentos|departments"),
    ("estados", "estados|states|ufs?")]
VARIABLES = [("densidad", "densidad|densidade|density"), ("area", "superficie|area territorial|land area"),
             ("hombres", "hombres|homens|males|men"), ("mujeres", "mujeres|mulheres|women|females"),
             ("viviendas", "viviendas|dwellings")]


def world_census_intent(text, n, context=None):
    if not re.search(r"\b(?:censo|census|cnpv|ibge|dane)\b", n):
        return None
    countries = [c for c, pat in [("br", "brasil|brazil|ibge"), ("cl", "chile"), ("co", "colombia|dane")]
                 if re.search(r"\b(?:"+pat+r")\b", n)]
    if not countries:
        return None
    if len(countries) != 1:
        return _ask("Elige un solo país por consulta censal.")
    c = countries[0]
    year = {"br": "2022", "cl": "2024", "co": "2018"}[c]
    if any(y != year for y in re.findall(r"\b(?:19|20)\d\d\b", n)):
        return _ask("La fuente integrada para ese país corresponde al censo de %s. ¿Quieres usarlo?" % year)
    if re.search(r"\b(?:setores|sectores|tracts)\b", n):
        return _ask("Aún no hay sectores censales de Brasil. ¿Quieres municipios de un estado?")
    level = next((k for k, rx in LEVELS if re.search(r"\b(?:"+rx+r")\b", n)),
                 {"br": "estados", "cl": "regiones", "co": "departamentos"}[c])
    var = next((k for k, rx in VARIABLES if re.search(r"\b(?:"+rx+r")\b", n)), "poblacion")
    codes = [s for s in re.findall(r"\b(?:\d{2}|\d{4,5})\b", n) if s != year]
    if (level in ("zonas", "manzanas") and not codes) or (level == "municipios" and c == "br" and not codes):
        return _ask("¿Cuál es el código territorial? Para municipios de Brasil usa los dos dígitos del estado.")
    args = {"country": c, "level": level, "variable": var}
    if codes:
        args["code"] = codes[-1]
    return _plan("Preparo el mapa del censo.", [{"tool": "download_census_country", "args": args}])
