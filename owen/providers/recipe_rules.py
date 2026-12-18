"""Reglas de las recetas.

- `natural_intent`: lo que la gente de verdad pide, sin decir «receta»: «hazme un mapa de pendientes de la F14B24»,
  «saca el relieve sombreado de la carta F14B24», «mapa base de la F14B24», «prepara una práctica para mis alumnos»,
  «curvas de nivel y sombreado del mde». Va al final de «flujos»: todas las reglas de antes ganan (descargas, TIN/IDW,
  CEM, clima…); sólo toma lo que antes se quedaba en «¿sobre qué ráster?» o sin entender.
- `recipe_intent`: «¿qué recetas hay?», «usa la receta X» (con la palabra receta, recipe, receita, recette).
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
        return natural_to_spanish(text, context)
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


# ------------------------------------------------------------------ peticiones naturales (sin «receta»)
_NOT_RECIPE = re.compile(r"\b(?:tin|idw|interpol\w*|triangul\w*|resolucion|resolution|resolucao|pixel\w*|celdas?|cem|"
                         r"continuo de elevaciones|lineas? de (?:ruptura|estructura)|break ?lines?)\b")
_SLOPE = re.compile(r"\b(?:pendientes?|declividad(?:es)?|declividade|inclinacion|slopes?|pentes?)\b")
_SHADE = re.compile(r"\b(?:sombreado|sombras?|hillshade|relieve sombreado|sombreamento|relevo sombreado|ombrage|"
                    r"relief ombre|shaded relief)\b")
_BASE = re.compile(r"\b(?:mapa base|mapa basico|base map|basemap|carta base|fond de carte|mapa de base)\b")
_CLASS = re.compile(r"\b(?:practicas?|ejercicios?|practice|exercise|pratica|exercicio|exercice|tp)\b.{0,40}\b(?:alumn\w*|"
                    r"estudiantes?|clase|cartografia|students?|pupils?|class|alunos?|aula|eleves?|cours)\b|"
                    r"\b(?:para|for|pour) (?:mis|my|meus|mes|los|the|os|les) (?:alumn\w*|estudiantes|students|alunos|eleves)\b")
_CONTOURS = re.compile(r"\b(?:curvas(?: de nivel)?|contours?|courbes(?: de niveau)?|curvas de nivel|isohipsas)\b")
_PLACE = re.compile(r"\b(?:debajo|abajo|encima|arriba|bajo|sobre|detras|below|under|above|over|sous|dessus)\s+"
                    r"(?:de\s+)?(?:las?|los?|the|les?|des|as|os)?\s*(?:curvas|contours?|courbes)\b")
_LOAD_ONLY = re.compile(r"^(?:carga|cargame|agrega|anade|abre|muestra|load|add|open|carregue|carrega|charge|ajoute)\b")

_SAY = {"pendientes_carta": "Hago el mapa de pendientes de la %s: bajo la carta, cargo sus curvas de nivel, interpolo un "
                            "MDE (TIN) y clasifico las pendientes.",
        "sombreado_carta": "Hago el relieve sombreado de la %s: bajo la carta, cargo sus curvas de nivel, interpolo un MDE "
                           "(TIN) y lo sombreo.",
        "mapa_base_carta": "Armo el mapa base de la %s: bajo la carta y cargo curvas, ríos, cuerpos de agua, caminos, "
                           "vialidades y localidades.",
        "practica_alumnos": "Preparo la práctica: un mapa con norma (cuadrícula UTM, ubicación, simbología, escalas, norte y créditos) y lo reviso como en "
                            "clase de cartografía.",
        "curvas_de_mde": "Hago curvas de nivel cada %g m y el relieve sombreado de «%s»."}


def _inegi_codes(n):
    return ["".join(m.groups()).upper() for m in _INEGI.finditer(n)]


def natural_intent(text, n, context=None):
    """(name, args) de la receta que pide una frase normal, o None."""
    if _RUN.search(n) or _NOT_RECIPE.search(n):
        return None
    codes = _inegi_codes(n)
    if codes and _SLOPE.search(n):
        return "pendientes_carta", {"codes": codes}
    if codes and _SHADE.search(n) and not _CONTOURS.search(n):
        return "sombreado_carta", {"codes": codes}
    if codes and _BASE.search(n) and not _LOAD_ONLY.search(n):
        return "mapa_base_carta", {"codes": codes}
    if _CLASS.search(n):
        args = {}
        title = _TITLE.search(text.strip()) or _TITLE.search(n)
        if title:
            args["text"] = title.group("t").strip()
        return "practica_alumnos", args
    if not codes and _CONTOURS.search(n) and _SHADE.search(n) and not _PLACE.search(n):
        from .course_rules import _dem
        dem = _dem(n, context or "")
        if dem is None:
            return None
        args = {"layer": dem["name"]}
        every = _EVERY.search(n)
        if every:
            args["options"] = {"interval": float(next(g for g in every.groups() if g).replace(",", "."))}
        return "curvas_de_mde", args
    return None


def natural_plan(text, n, context=None):
    """Regla de prioridad: la receta como plan de un solo paso run_recipe (el plan la desarma al ejecutarla)."""
    found = natural_intent(text, n, context)
    if not found:
        return None
    name, args = found
    say = _SAY[name]
    if "%s" in say and name == "curvas_de_mde":
        say = say % ((args.get("options") or {}).get("interval", 20), args["layer"])
    elif "%s" in say:
        say = say % " y ".join(args.get("codes") or [])
    return "plan", {"message": say, "steps": [{"tool": "run_recipe", "args": dict(args, name=name)}]}


_NAT_ES = {"pendientes_carta": "haz el mapa de pendientes de la %s", "sombreado_carta": "haz el relieve sombreado de la %s",
           "mapa_base_carta": "haz el mapa base de la carta %s"}


def natural_to_spanish(text, context=None):
    from ..core.text import normalize
    n = normalize(text)
    found = natural_intent(text, n, context)
    if not found:
        return None
    name, args = found
    if name in _NAT_ES:
        return _NAT_ES[name] % " y ".join(args["codes"])
    if name == "practica_alumnos":
        return "prepara una practica para mis alumnos" + (" titulo " + args["text"] if args.get("text") else "")
    if name == "curvas_de_mde":
        every = (args.get("options") or {}).get("interval")
        return "curvas de nivel y sombreado de %s%s" % (args["layer"], " cada %g m" % every if every else "")
    return None
