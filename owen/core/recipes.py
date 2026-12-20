"""Recetas: flujos de varios pasos guardados en un archivo (puro, sin QGIS).

`run_recipe(name)` no ejecuta nada por sí misma: el plan la cambia por sus pasos (las herramientas de siempre)
antes de ejecutarlo, así se ve «Paso 2/4…», cada paso se revisa y se puede deshacer, y si un paso pide
confirmación se pide. Agregar una receta en `resources/recetas/recetas.json` no cambia lo que el modelo tiene que
aprender: sólo conoce `run_recipe` y `list_recipes`.
"""

import json
import os
import re

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(_HERE, "resources", "recetas", "recetas.json")
_cache = {}


class RecipeError(ValueError):
    """Receta desconocida o sin los datos que necesita (mensaje para el usuario y el modelo)."""


def _plain(text):
    import unicodedata
    text = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(c for c in text if not unicodedata.combining(c)).strip().lower()


def recipes(path=None):
    path = path or PATH
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return []
    if _cache.get(path, (None,))[0] != stamp:
        with open(path, encoding="utf-8") as fh:
            _cache[path] = (stamp, json.load(fh).get("recetas", []))
    return _cache[path][1]


def names(path=None):
    return [r["name"] for r in recipes(path)]


def find(name, path=None):
    """Receta por nombre exacto, sin acentos/espacios o por sus palabras («pendientes» → pendientes_carta)."""
    n = _plain(name).replace(" ", "_").replace("-", "_")
    rs = recipes(path)
    for r in rs:
        if r["name"] == n or _plain(r.get("title")) == _plain(name):
            return r
    hits = [r for r in rs if any(_plain(w) in _plain(name) for w in r.get("words", []))]
    if len(hits) == 1:
        return hits[0]
    import difflib
    close = difflib.get_close_matches(n, [r["name"] for r in rs], n=1, cutoff=0.75)
    return next((r for r in rs if close and r["name"] == close[0]), None)


def catalog(path=None):
    """Lo que devuelve list_recipes: nombre, título, qué hace y qué necesita."""
    return [{"name": r["name"], "title": r.get("title", ""), "description": r.get("description", ""),
             "needs": r.get("needs", [])} for r in recipes(path)]


_ONE = re.compile(r"^\{(\w+)\}$")
_ANY = re.compile(r"\{(\w+)\}")


def _fill(value, values):
    if isinstance(value, str):
        whole = _ONE.match(value)
        if whole and whole.group(1) in values:
            return values[whole.group(1)]          # «{claves}» → la lista; «{intervalo}» → el número
        return _ANY.sub(lambda m: str(values.get(m.group(1), m.group(0))), value)
    if isinstance(value, list):
        return [_fill(v, values) for v in value]
    if isinstance(value, dict):
        return {k: _fill(v, values) for k, v in value.items()}
    return value


def expand(name, codes=None, layer=None, text=None, options=None, path=None):
    """Pasos [{"tool", "args"}] de la receta con sus marcadores rellenos. Lanza RecipeError."""
    recipe = find(name, path)
    if recipe is None:
        raise RecipeError("No conozco la receta '%s'. Recetas: %s." % (name, ", ".join(names(path))))
    if isinstance(codes, str):
        codes = [c for c in re.split(r"[,\s]+", codes) if c]
    codes = [str(c).upper() for c in (codes or [])]
    options = options or {}
    needs = recipe.get("needs", [])
    if "codes" in needs and not codes:
        raise RecipeError("La receta '%s' necesita la clave (codes), p. ej. [\"F14B24\"]." % recipe["name"])
    if "layer" in needs and not layer:
        raise RecipeError("La receta '%s' necesita la capa (layer)." % recipe["name"])
    if "text" in needs and not (text or "").strip():
        raise RecipeError("Indica un municipio o su clave como texto de la receta.")
    values = {"clave": codes[0] if codes else "", "claves": codes, "capa": layer or "",
              "titulo": text or options.get("title") or "Mapa", "intervalo": options.get("interval") or 20}
    steps = [{"tool": s["tool"], "args": _fill(dict(s.get("args") or {}), values)} for s in recipe["steps"]]
    if recipe["name"] == "atlas_riesgos" and layer:
        steps[0]["args"]["zone"] = layer
    return steps
