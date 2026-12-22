"""Revisar los objetos que reconoció la IA y medir sus aciertos (v18). Reconocerlos sigue en geoai_rules."""

import re

from ..core import objects
from ..core.gis_knowledge import context_layers
from ..core.text import normalize
from .course_rules import _ask, _named, _plan

_OBJECTS = r"(?:objetos?|detecci\w*|detectad[oa]s?|reconocid[oa]s?|edificios|casas|arboles|autos|carros|barcos|aviones|tanques|caminos|ia)"
_REVIEW = re.compile(r"\b(?:revisa\w*|revisemos|verifica\w*|valida\w*|continua\w* (?:con )?la revision)\b.*\b" + _OBJECTS + r"\b")
_START = re.compile(r"^(?:revisa\w*|revisemos|empieza a revisar|continua\w* (?:con )?la revision|sigue (?:con la revision|revisando)) ?(?:de )?(?:l[oa]s )?"
                    r"(?:objetos|detecciones)?(?: (?:detectad|reconocid)[oa]s)?(?: uno por uno)?$")
_FINISH = re.compile(r"\b(?:termina\w*|acaba\w*|cierra|finaliza\w*)\b.*\brevision\b|\bquita\w*\b.*\b(?:objetos|detecciones)?\s*incorrect[oa]s\b")
_MEASURE = re.compile(r"\b(?:compar\w*|evalua\w*|mide|medir|calcula\w*|que tan bien|cuantos aciertos|que tan (?:buena|exacta|precisa))\b")
_WHAT = re.compile(r"\b(?:objetos|deteccion(?:es)?|detectad[oa]s|detecto|reconocid[oa]s|reconocio|aciertos|f1)\b")
_OTHER = re.compile(r"\b(?:mapa|layout|proyecto|sismos?|temblores|versiones|capas del proyecto|datos|topologia)\b")


def _detected(context):
    """Capas de objetos reconocidos: las que tienen los campos «confianza» y «revision»."""
    lines = {m[1]: m[0] for m in re.finditer(r"^- .+? \[id=([^\]]+)\].*$", context or "", re.M)}
    return [x for x in context_layers(context) if x["kind"] == "polygon" and re.search(r"\bconfianza:", lines.get(x["id"], "")) and
            re.search(r"\brevision:", lines.get(x["id"], ""))]


def object_intent(text, n, context=None):
    short = n.strip(" .!¡¿?")
    if objects.REVIEW["fid"] is not None and short not in ("si", "no", "yes", "sim", "oui"):
        state = objects.verdict(short)
        if state:
            return _plan("Guardo tu respuesta y paso al siguiente." if state != "saltar" else "Paso al siguiente.",
                         [{"tool": "review_objects", "args": {"mark": "siguiente" if state == "saltar" else state.lower()}}])
    ready = _detected(context)
    if not ready and objects.REVIEW["layer"] is None and not re.search(r"\bobjetos (?:detectad|reconocid)", n):
        return None
    named = _named(n, ready)
    args = {"layer": named[0]["id"]} if len(named) == 1 and len(ready) > 1 else {}
    if _FINISH.search(n) and not _OTHER.search(n):
        return _plan("Termino la revisión y quito los incorrectos.", [{"tool": "finish_object_review", "args": args}])
    if _MEASURE.search(n) and _WHAT.search(n) and not (re.search(r"\bcalcula\w*\b", n) and not re.search(
            r"\b(?:aciertos|precision|exactitud|exhaustividad|f1)\b", n)) and not re.search(r"\b(?:sismos?|encimad\w* entre)\b", n):
        ids = {x["id"] for x in ready}
        others = [x for x in context_layers(context) if x["kind"] in ("polygon", "point") and x["id"] not in ids
                  and not re.match(r"aciertos de ", normalize(x["name"]))]
        rest = n
        for x in ready:
            rest = rest.replace(normalize(x["name"]), " ")
        refs = _named(rest, others)
        if len(refs) != 1:
            return _ask("¿Con qué capa de referencia comparo? Debe tener los objetos reales, en polígonos o puntos, por ejemplo: «compara los objetos "
                        "detectados con la capa Edificios verificados».")
        found = {"reference": refs[0]["id"]}
        if args:
            found["detected"] = args["layer"]
        m = re.search(r"\b(\d{2}) ?(?:%|por ciento)", text)
        if m and re.search(r"\b(?:encim|traslap|iou|coincid)", n):
            found["overlap"] = int(m[1]) / 100
        return _plan("Comparo lo que marcó la IA con la capa «%s»." % refs[0]["name"], [{"tool": "evaluate_objects", "args": found}])
    if not _OTHER.search(n) and (_START.match(short) or _REVIEW.search(n)):
        return _plan("Te muestro los objetos uno por uno.", [{"tool": "review_objects", "args": args}])
    return None


def limits(n):
    """Condiciones de una detección: «con confianza de 0.7», «confianza 70 %», «de más de 50 m²»."""
    out = {}
    m = re.search(r"\bconfianza\s*(?:minima)?\s*(?:de|del|mayor (?:a|que)|=|:|>)?\s*(?:al menos\s*)?(\d+(?:[.,]\d+)?)\s*(%|por ciento)?", n)
    if m:
        value = float(m[1].replace(",", "."))
        value = value / 100 if value > 1 else value
        if 0 < value < 1:
            out["confidence"] = round(value, 3)
    m = re.search(r"\b(?:mas de|mayores (?:a|de|que)|minimo(?: de)?|al menos|de menos de quita)\s*(\d+(?:[.,]\d+)?)\s*(?:m2|m²|metros cuadrados)", n)
    if m:
        out["min_area"] = float(m[1].replace(",", "."))
    return out


def to_spanish_phrase(text, context=None):
    n = normalize(text)
    short = n.strip(" .!")
    if objects.REVIEW["fid"] is not None and short not in ("si", "no", "yes", "sim", "oui"):
        state = objects.verdict(short)
        if state:
            return "siguiente" if state == "saltar" else state.lower()
    ready = _detected(context)
    if not ready and objects.REVIEW["layer"] is None:
        return None
    thing = re.search(r"\b(?:objects?|objetos?|objets?|detections?|deteccoes|detected|detectad[oa]s|detectee?s?|buildings?|trees|edificios|arvores|batiments|arbres)\b", n)
    if re.search(r"\b(?:finish|end|termine\w*|finaliz\w*|encerr\w*)\b.*\b(?:review|revisao|revision)\b", n):
        return "termina la revision"
    if thing and re.search(r"\b(?:compare\w*|evaluat\w*|avali\w*|evalue\w*|measure|how (?:good|accurate))\b", n):
        ids = {x["id"] for x in ready}
        refs = _named(n, [x for x in context_layers(context) if x["kind"] in ("polygon", "point") and x["id"] not in ids])
        return "compara los objetos detectados con la capa «%s»" % refs[0]["name"] if len(refs) == 1 else "evalua los objetos detectados"
    if thing and re.search(r"\b(?:review|check|verify|revise|verifique|reviser|verifie\w*|revisar)\b", n) and not re.search(r"\b(?:map|project|layout|carte|projet)\b", n):
        return "revisa los objetos"
    return None
