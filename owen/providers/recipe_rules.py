"""Reglas de las recetas: «¿qué recetas hay?», «usa la receta de pendientes con la carta F14B24».

Sólo atienden frases con la palabra receta (recipe, receita, recette): así no le quitan nada a las demás reglas.
Entienden es/en/pt/fr directamente (texto ya sin acentos).
"""

import re

_WORD = r"(?:recetas?|recipes?|receitas?|recettes?)"
_LIST = re.compile(r"\b(?:que|cuales|what|which|quais|que|quelles?)\s+(?:son\s+(?:las\s+|tus\s+)?|are\s+(?:the\s+)?|"
                   r"sao\s+(?:as\s+)?|sont\s+(?:les\s+)?)?" + _WORD + r"\b|"
                   r"\b(?:lista|listame|muestra|muestrame|ensename|dime|list|show|liste|mostre|montre)\w*\s+"
                   r"(?:las\s+|tus\s+|the\s+|your\s+|as\s+|suas\s+|les\s+|tes\s+)?" + _WORD + r"\b|"
                   r"^\W*" + _WORD + r"(?:\s+(?:disponibles|available|disponiveis))?\W*$|"
                   r"\b" + _WORD + r"\s+(?:disponibles|available|disponiveis|que (?:hay|tienes|tengo))\b")
_RUN = re.compile(r"\b" + _WORD + r"\b")
_INEGI = re.compile(r"\b([a-i])\s?-?(\d{2})\s?-?([a-d])\s?-?(\d{2})\b")
_SGM = re.compile(r"\b([a-i]\d{2})-([a-d])(\d{2})\b")
_STATION = re.compile(r"\b(\d{4,5})\b")
_TITLE = re.compile(r"\b(?:titulo|titulada|titulado|que se llame|llamad[ao]|title|titled|called|intitulad[ao]|"
                    r"titre|intitule)\s*[:«\"']?\s*(?P<t>[^«»\"']+?)\s*[»\"']?\s*$")
_EVERY = re.compile(r"\bcada\s+(\d+(?:[.,]\d+)?)\s*(?:m|metros)?\b|\bevery\s+(\d+(?:[.,]\d+)?)|"
                    r"\ba cada\s+(\d+(?:[.,]\d+)?)|\btous les\s+(\d+(?:[.,]\d+)?)")
_LAYER = re.compile(r"\b(?:de la capa|del mde|del dem|de la|del|capa|layer|camada|couche)\s+[«\"']?(?P<l>[\w\- .]+?)[»\"']?"
                    r"\s*(?:$|,|\bcada\b|\bevery\b)")


def recipe_intent(text, n, context=None):
    if not _RUN.search(n):
        return None
    from ..core import recipes
    if _LIST.search(n):
        return "plan", {"message": "Estas son las recetas que tengo.", "steps": [{"tool": "list_recipes", "args": {}}]}
    rest = n[_RUN.search(n).end():]
    recipe = None
    for r in recipes.recipes():           # por su nombre («pendientes_carta» o «pendientes carta»)
        if r["name"] in n or r["name"].replace("_", " ") in n:
            recipe = r
            break
    recipe = recipe or recipes.find(rest) or recipes.find(n)
    if recipe is None:
        return "plan", {"message": "No reconocí la receta; estas son las que tengo.",
                        "steps": [{"tool": "list_recipes", "args": {}}]}
    args = {"name": recipe["name"]}
    codes = ["%s%s-%s%s" % (m.group(1)[0], m.group(1)[1:], m.group(2), m.group(3)) for m in _SGM.finditer(n)] \
        if recipe["name"] == "geologia_carta" else []
    codes = [c.upper() for c in codes] or ["".join(m.groups()).upper() for m in _INEGI.finditer(n)]
    if not codes and recipe["name"] == "clima_estacion":
        codes = _STATION.findall(n)
    if codes:
        args["codes"] = codes
    title = _TITLE.search(text.strip()) or _TITLE.search(n)
    if title:
        args["text"] = title.group("t").strip()
    every = _EVERY.search(n)
    if every:
        val = next(g for g in every.groups() if g)
        args["options"] = {"interval": float(val.replace(",", "."))}
    if "layer" in recipe.get("needs", []):
        found = _LAYER.search(n)
        args["layer"] = found.group("l").strip() if found else "capa activa"
    if "codes" in recipe.get("needs", []) and not codes:
        return "ask_info", {"message": "¿De qué clave? Por ejemplo: «usa la receta %s con la carta F14B24»."
                                  % recipe["name"]}
    return "plan", {"message": "Uso la receta «%s»." % recipe.get("title", recipe["name"]),
                    "steps": [{"tool": "run_recipe", "args": args}]}


def to_spanish_phrase(text, context=None):
    from ..core.text import normalize
    n = normalize(text)
    if not _RUN.search(n):
        return None
    found = recipe_intent(text, n, context)
    if not found or found[0] != "plan":
        return None
    step = found[1]["steps"][0]
    if step["tool"] == "list_recipes":
        return "que recetas hay"
    a = step["args"]
    out = "usa la receta %s" % a["name"]
    if a.get("codes"):
        out += " con " + " y ".join(a["codes"])
    if a.get("layer") and a["layer"] != "capa activa":
        out += " de la capa " + a["layer"]
    if a.get("options", {}).get("interval"):
        out += " cada %g m" % a["options"]["interval"]
    if a.get("text"):
        out += " titulo " + a["text"]
    return out
