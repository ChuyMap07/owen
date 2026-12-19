"""Paquetes portátiles de QField. Pedir la ruta cuando falta."""
import re
from .course_rules import _ask, _layers, _named, _path, _plan


def field_intent(text, n, context=None):
    if not re.search(r"\b(?:qfield|de campo|para campo)\b", n):
        return None
    if re.search(r"\b(?:prepara|arma|crea)\w*\b", n) and "fichas" not in n:
        matches = [k for k, pat in [("afloramientos", "afloramiento"), ("arboles", "arbol"),
                                     ("suelos", "muestreo|muestra"), ("riesgos", "riesgo|dano"),
                                     ("uso_suelo", "uso de(?:l)? suelo"), ("gps", "gps")]
                   if re.search(pat, n)]
        if len(matches) != 1:
            return _ask("Elige afloramientos, uso de suelo, daños, muestreo de suelos, árboles o GPS.")
        args = {"template": matches[0]}
        areas = _named(n, _layers(context, "polygon"))
        if len(areas) == 1:
            args["area"] = areas[0]["id"]
        return _plan("Preparo la carpeta de QField.", [{"tool": "prepare_field_project", "args": args}])
    report = bool(re.search(r"\b(?:fichas?|pdf)\b", n))
    if report or re.search(r"\b(?:importa|recibe|recibir|sincroniza)\b", n):
        path = _path(text)
        if not path:
            return _ask("¿Dónde está la carpeta del paquete con campo.json? Escribe la ruta entre comillas.")
        tool = "field_report" if report else "import_field_data"
        return _plan("Leo las capturas de QField.", [{"tool": tool, "args": {"folder": path}}])
    return None
