"""Reglas de las prácticas para alumnos (A4): «arma una práctica de pendientes con la carta F14B24», «prepara un
ejercicio de clima con la estación 28001», «práctica de geología con la carta G14-C67», «make a slope exercise for my
students with chart F14B24».

Plan: los pasos de datos del tema (bajar y cargar; el análisis lo hacen los alumnos) y write_practice_sheet. Sin tema
(«prepara una práctica para mis alumnos») no es esta regla: lo atiende la receta practica_alumnos. Con la palabra
«receta» tampoco (recetas explícitas)."""

import re

from ..core import practice

_PRACTICE = re.compile(r"\b(?:practicas?|ejercicios?|actividad(?:es)?|tareas?|laboratorio|exercises?|practices?|"
                       r"assignments?|lab|praticas?|exercicios?|atividades?|exercices?|travaux pratiques|tp)\b")
_SKIP = re.compile(r"\breceta|\brecipe|\breceita|\brecette|\bque es\b|\bwhat is\b")
_TITLE = re.compile(r"[«\"“]([^»\"”]{3,80})[»\"”]|\b(?:titulad[oa]|con (?:el )?titulo|titled|intitulada)\s+(.+?)"
                    r"(?:\s*(?:,|;|$)|\s+(?:con|para|with|for|de la carta|elaborad)\b)", re.I)
_AUTHOR = re.compile(r"\b(?:profesor(?:a)?|maestr[oa]|teacher|professor(?:a)?|professeur|elaborad[oa] por)\s*:?\s+"
                     r"(?P<a>[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+){0,3})")
_ASK = {"inegi": "¿Con qué carta de INEGI? Por ejemplo: «arma una práctica de %s con la carta F14B24».",
        "sgm": "¿Con qué carta geológica del SGM? Por ejemplo: «arma una práctica de geología con la carta G14-C67».",
        "smn": "¿Con qué estación del SMN? Por ejemplo: «arma una práctica de clima con la estación 28001»."}


def practice_intent(text, n, context=None):
    """("plan", {...}) con los pasos de datos y write_practice_sheet; ("ask_info", …) si falta la clave; o None."""
    if not _PRACTICE.search(n) or _SKIP.search(n):
        return None
    topic = practice.topic_of(n)
    if topic is None:
        return None
    codes = practice.codes_for(topic, text)
    spec = practice.TOPICS[topic]
    if not codes:
        msg = _ASK[spec["needs"]]
        return "ask_info", {"message": msg % _ES[topic] if "%s" in msg else msg}
    args = {"topic": topic, "codes": codes}
    m = _TITLE.search(text)
    if m:
        args["title"] = (m.group(1) or m.group(2)).strip(" «»\"“”")
    m = _AUTHOR.search(text)
    if m:
        args["author"] = m.group("a").strip()
    steps = practice.data_steps(topic, codes) + [{"tool": "write_practice_sheet", "args": args}]
    return "plan", {"message": "Preparo la práctica «%s» con %s: bajo y cargo los datos y escribo la hoja con "
                               "actividades, preguntas y rúbrica." % (spec["name"], ", ".join(codes)),
                    "steps": steps}


_ES = {"pendientes": "pendientes", "relieve": "relieve sombreado", "cuenca": "cuenca", "lectura": "lectura de carta",
       "geologia": "geologia", "clima": "clima"}


def to_spanish_phrase(text, context=None):
    from ..core.text import normalize
    n = normalize(text).replace("’", "'")
    found = practice_intent(text, n, context)
    if not found or found[0] != "plan":
        return None
    args = found[1]["steps"][-1]["args"]
    need = practice.TOPICS[args["topic"]]["needs"]
    where = {"inegi": "con la carta", "sgm": "con la carta", "smn": "con la estacion"}[need]
    out = "arma una practica de %s %s %s" % (_ES[args["topic"]], where, " y ".join(args["codes"]))
    if args.get("title"):
        out += " titulada «%s»" % args["title"]
    return out
