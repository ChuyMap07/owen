"""Paquetes portátiles de QField. Pedir la ruta cuando falta."""
import re
from .course_rules import _ask, _layers, _named, _path, _plan


def field_intent(text, n, context=None):
    if not re.search(r"\b(?:qfield|de campo|para campo)\b", n):
        return None
    if re.search(r"\b(?:prepara|arma|crea)\w*\b", n) and "fichas" not in n:
        parts = re.split(r"\bcon (mapa base|apoyos|datos de apoyo)\b", n, maxsplit=1)
        matches = [k for k, pat in [("afloramientos", "afloramiento"), ("arboles", "arbol"),
                                     ("suelos", "muestreo|muestra"), ("riesgos", "riesgo|dano"),
                                     ("uso_suelo", "uso de(?:l)? suelo"), ("gps", "gps")]
                   if re.search(pat, parts[0])]
        if len(matches) != 1:
            return _ask("Elige afloramientos, uso de suelo, daños, muestreo de suelos, árboles o GPS.")
        args = {"template": matches[0]}
        areas = _named(parts[0], _layers(context, "polygon"))
        if len(areas) == 1:
            args["area"] = areas[0]["id"]
        if len(parts) == 3:
            if len(areas) != 1:
                return _ask("Indica una capa de área antes de pedir el mapa base de QField.")
            if parts[1] == "mapa base":
                layers = _named(parts[2], [layer for layer in _layers(context) if layer["id"] != args["area"]])
                if not layers:
                    return _ask("Indica el nombre de la capa local del mapa base.")
                args["basemap"] = [layer["id"] for layer in layers]
            else:
                support = [k for k, pat in (("inegi", "inegi|cartas?"), ("cem", "cem|sombreado"),
                           ("sgm", "sgm|geologia"), ("usv", "usv|uso de(?:l)? suelo"))
                           if re.search(r"\b(?:"+pat+r")\b", parts[2])]
                if re.search(r"\b(?:no|sin|excepto|evita|excluye|menos)\b", parts[2]):
                    return _ask("Enumera únicamente las fuentes que deseas descargar para QField.")
                if not support:
                    return _ask("Elige las fuentes de apoyo de México entre INEGI, CEM, SGM y USV.")
                args["support"] = support
                return _plan("Descargo los apoyos elegidos de México y preparo QField. Pueden ocupar varios GB.",
                             [{"tool": "prepare_field_project", "args": args}])
        return _plan("Preparo la carpeta de QField.", [{"tool": "prepare_field_project", "args": args}])
    report = bool(re.search(r"\b(?:fichas?|pdf)\b", n))
    if report or re.search(r"\b(?:importa|recibe|recibir|sincroniza)\b", n):
        path = _path(text)
        if not path:
            return _ask("¿Dónde está la carpeta del paquete con campo.json? Escribe la ruta entre comillas.")
        tool = "field_report" if report else "import_field_data"
        return _plan("Leo las capturas de QField.", [{"tool": tool, "args": {"folder": path}}])
    return None
