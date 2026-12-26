"""Cambiar un detalle de lo último que se hizo, sin repetir la petición completa:

- buffer de 500 m        → «ahora de 1 km», «mejor de 200 metros»
- pinta los ríos de azul → «mejor de verde», «ahora las carreteras»
- calcula la pendiente   → «no, la quiero en porcentaje»
- ¿cuántas primarias hay? → «¿y secundarias?»

Se repite el plan anterior cambiando sólo ese dato. Lo que ya se creó no se borra."""

import json
import re

from ..core import gis_knowledge as gk
from ..core.text import normalize, parse_color

_LEAD = re.compile(r"^(?:(?:no|y|e|o|pero|ahora|mejor|tambien|ok|bueno|entonces|perdon|owen|por favor|si|que tal|now|and|but|better|mejor dicho)\b[\s,.:;]*)*"
                   r"(?:(?:(?:lo|la|los|las) quier[oe]|quiero(?:lo|la|los|las)?|ponl[oea]s?|hazl[oea]s?|pint[ae]l[oa]s?|cambial[oa]s?|que sean?|"
                   r"con?viertel[oa]s?|haz(?:me)?l[oa]s?|haz(?:me)? (?:uno|una|otro|otra)|uno|una|otro|otra|make it|i want it)\b\s*)?"
                   r"(?:(?:que sea|sea)\s+)?")
_TAIL = re.compile(r"[\s,]*(?:por favor|gracias|please|tambien|mejor)?[\s.!?¿¡]*$")
_DIST = re.compile(r"^(?:a |de |en |con |cada )*(?P<v>\d+(?:[.,]\d+)?)\s*(?P<u>km|kms|kilometros?|m|mts|metros?|kilometers?|meters?)$")
_CLASSES = re.compile(r"^(?:a |de |en |con )*(?P<v>\d{1,2})\s*(?:clases|rangos|intervalos|categorias|classes)$")
_DISTANCE_KEYS = ("distance", "interval")


def _last_plan(messages):
    """Los pasos del plan de la petición ANTERIOR, si se ejecutó completo y sin errores."""
    from .rules import _is_plain_user
    history = [m for m in messages if m.get("role") != "system"]
    if len(history) < 3 or not _is_plain_user(history[-1]):
        return None
    results = None
    for m in reversed(history[:-1]):
        content = m.get("content") or ""
        if m.get("role") == "user":
            if not content.startswith("RESULTADOS DE HERRAMIENTAS"):
                return None                   # sólo la petición inmediata anterior
            try:
                results = json.loads(content.split("\n", 1)[1])
            except (IndexError, ValueError):
                results = "[recortado]" in content[-20:] and '"ok": false' not in content or None
            continue
        if results is None:
            continue
        try:
            plan = json.loads(content)
        except (TypeError, ValueError):
            continue
        if isinstance(plan, dict) and plan.get("steps"):
            done = results is True or (isinstance(results, list) and results
                                       and all(isinstance(r, dict) and r.get("ok") for r in results))
            return [s for s in plan["steps"] if isinstance(s, dict)] if done else None
    return None


def _swap(steps, change):
    """Los pasos con `change(args) -> args nuevos o None` aplicado; None si no cambia exactamente un paso."""
    out, count = [], 0
    for step in steps:
        new = change(step.get("tool") or "", dict(step.get("args") or {}))
        if new is not None:
            count += 1
            step = dict(step, args=new)
        out.append(step)
    return out if count == 1 else None


def _value_swap(rest, steps, context):
    """«¿y secundarias?»: el mismo filtro con otro valor del mismo campo."""
    from .value_rules import context_values, find_values
    values = context_values(context)
    words = [w for w in re.findall(r"[^\W_]+", rest) if w not in ("las", "los", "la", "el", "de", "del", "cuantas", "cuantos", "hay")]

    def change(_tool, args):
        layer = next((l for l in gk.context_layers(context) if args.get("layer") in (l["id"], l["name"])), None)
        expr = args.get("expression")
        if not layer or not isinstance(expr, str):
            return None
        for field, options in values.get(layer["id"], {}).items():
            old = [v for v in options if "'%s'" % v.replace("'", "''") in expr]
            new = find_values(words, {field: options})
            if len(old) == 1 and new and len(new) == 1 and new[0][3] - new[0][2] == len(words) and new[0][1] != old[0]:
                args["expression"] = expr.replace("'%s'" % old[0].replace("'", "''"), "'%s'" % new[0][1].replace("'", "''"))
                return args
        return None
    return _swap(steps, change)


def _layer_swap(rest, steps, context):
    """«ahora con las carreteras»: el mismo paso sobre otra capa del mismo tipo."""
    layers = gk.context_layers(context)
    phrase = re.sub(r"^(?:a |con |en |para |de |sobre )*(?:la |el |los |las )?(?:capa )?(?:de )?", "", rest)
    named = [l for l in layers if normalize(l["name"]) == phrase] or [
        l for l in gk.mentioned_layers(phrase, layers) if len(phrase.split()) <= len(l["name"].split())]
    if len(named) != 1:
        return None
    key = next((k for k in ("layer", "dem", "raster") if any(k in (s.get("args") or {}) for s in steps)), None)

    def change(_tool, args):
        old = next((l for l in layers if args.get(key) in (l["id"], l["name"])), None)
        if old is None or old["id"] == named[0]["id"] or (old["kind"] == "raster") != (named[0]["kind"] == "raster"):
            return None
        if any(k in args for k in ("field", "expression", "values", "order_by", "category_field")):
            return None                       # los campos son de la otra capa
        args[key] = named[0]["id"]
        return args
    return _swap(steps, change) if key else None


def amend_plan(messages, context):
    """(mensaje, pasos) si la petición sólo cambia un dato de la anterior; si no, None."""
    steps = _last_plan(messages)
    if not steps:
        return None
    text = messages[-1].get("content") or ""
    n = " ".join(normalize(text).replace("¿", " ").replace("¡", " ").split())
    if len(n.split()) > 9:
        return None
    rest = _TAIL.sub("", _LEAD.sub("", n, count=1)).strip()
    if not rest:
        return None
    m = _DIST.match(rest)
    if m:
        value = float(m.group("v").replace(",", "."))
        km = m.group("u").startswith("k")

        def change(_tool, args):
            key = next((k for k in _DISTANCE_KEYS if k in args), None)
            if not key:
                return None
            if key == "distance" and ("unit" in args or not km):
                args.update(distance=value, unit="km" if km else "m")
            else:
                args[key] = value * (1000 if km else 1)
            return args
        found = _swap(steps, change)
        return ("Lo repito con %s." % re.sub(r"^(?:a |de |en |con |cada )+", "", rest), found) if found else None
    m = _CLASSES.match(rest)
    if m:
        def change(tool, args):
            if "classes" not in args and "graduated" not in tool and args.get("kind") != "graduado":
                return None
            args["classes"] = int(m.group("v"))
            return args
        found = _swap(steps, change)
        return ("Lo repito con %s clases." % m.group("v"), found) if found else None
    m = re.match(r"^(?:en |a |de )?(?P<u>porcentajes?|por ciento|%|grados|percent|degrees)$", rest)
    if m:
        unit = "grados" if m.group("u") in ("grados", "degrees") else "porcentaje"

        def change(tool, args):
            if not re.search(r"slope|pendiente", tool):
                return None
            args["unit"] = unit
            return args
        found = _swap(steps, change)
        return ("Lo repito en %s." % unit, found) if found else None
    color = re.sub(r"^(?:de |en |a |con |color |colou?r )+", "", rest)
    if re.fullmatch(r"#[0-9a-f]{6}|[a-z]+(?: [a-z]+){0,2}", color) and parse_color(color):
        def change(_tool, args):
            key = next((k for k in ("color", "fill_color", "stroke_color") if args.get(k)), None)
            if not key:
                return None
            args[key] = color
            return args
        found = _swap(steps, change)
        return ("Lo cambio a %s." % color, found) if found else None
    found = _value_swap(rest, steps, context) or _layer_swap(rest, steps, context)
    return ("Repito lo mismo con «%s»." % re.sub(r"^(?:a |con |en |para |de )?(?:la |el |los |las )?", "", rest), found) if found else None
