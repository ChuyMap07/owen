"""Selección de censo, nivel territorial y variable sin confundir el año con un código."""
import re

from .course_rules import _ask, _plan

LEVELS = [
    ("sectores", "setor(?:es)?|sector(?:es|s)?|tracts?"),
    ("manzanas", "manzanas?|quarteiroes|blocks?"), ("zonas", "zonas?|zones?"),
    ("municipios", "municipios?|municipalities|municipalidad(?:es)?"), ("comunas", "comunas?|communes?"),
    ("regiones", "regiones|regions|regioes"), ("departamentos", "departamentos|departments"),
    ("estados", "estados|states|ufs?")]
VARIABLES = [("densidad", "densidad|densidade|density"), ("area", "superficie|area territorial|land area"),
             ("hombres", "hombres|homens|males|men"), ("mujeres", "mujeres|mulheres|women|females"),
             ("viviendas", "viviendas|domicilios|moradias|housing units|dwellings")]


def world_census_intent(text, n, context=None):
    if not re.search(r"\b(?:censo|census|cnpv|ibge|dane|poblacion|populacao|population|habitantes|inhabitants|"
                     r"viviendas|domicilios|moradias)\b", n):
        return None
    if re.search(r"\b(?:folhas?|hojas?|planchas?|cartas?|indice)\b", n):   # «la folha SF-23… del IBGE» = otros países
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
    level = next((k for k, rx in LEVELS if re.search(r"\b(?:"+rx+r")\b", n)),
                 {"br": "estados", "cl": "regiones", "co": "departamentos"}[c])
    var = next((k for k, rx in VARIABLES if re.search(r"\b(?:"+rx+r")\b", n)), "poblacion")
    codes = [s for s in re.findall(r"\b(?:\d{2}|\d{4,5})\b", n) if s != year]
    if level == "sectores":
        codes = re.findall(r"\b[0-9]{7}\b", n)
        if c != "br":
            return _ask("Elige un nivel territorial del censo de ese país.")
        if len(codes) != 1:
            return _ask("¿Cuál es el código de siete dígitos del municipio del IBGE?")
    if (level in ("zonas", "manzanas") and not codes) or (level == "municipios" and c == "br" and not codes):
        return _ask("¿Cuál es el código territorial? Para municipios de Brasil usa los dos dígitos del estado.")
    args = {"country": c, "level": level, "variable": var}
    if codes:
        args["code"] = codes[-1]
    return _plan("Preparo el mapa del censo.", [{"tool": "download_census_country", "args": args}])
