"""Las peticiones de diagnóstico sólo leen el proyecto."""
import re
from ..core.text import normalize
from .course_rules import _plan, _ask, _layers, _fields


def join_review_intent(text, n, context=None):
    if re.fullmatch(r"[¿ ]*(?:que (?:puedo hacer con|le falta a|debo revisar en) (?:este|mi|el) proyecto|"
                    r"what can i do with (?:this|my) project|"
                    r"o que posso fazer com (?:este|meu) projeto|que faire avec (?:ce|mon) projet)[ ?.!]*", n):
        return _plan("Reviso el proyecto sin cambiar las capas.", [{"tool":"project_next_steps", "args":{}}])
    start = re.search(r"\b(?:revisa(?:r)? (?:antes de unir|la union de)|comprueba (?:la union de|antes de unir)|"
                      r"antes de unir|puedo unir|preview join|verificar uniao de|verifier la jointure de)\b", n)
    if not start:
        return None
    terms = re.split(r"\s+(?:por|usando|on|par|pelo)\s+", n[start.end():].strip(" ?."), maxsplit=1)
    names = re.split(r"\s+(?:con|y|with|and|com|e|avec|et)\s+", terms[0], maxsplit=1)
    if len(names) != 2:
        return _ask("Indica la capa y la tabla. Por ejemplo «revisa antes de unir parcelas con censo por clave».")
    layers = [l for l in _layers(context) if l["kind"] != "raster"]
    found = [[l for l in layers if normalize(l["name"]) == part.strip(' "«»')] for part in names]
    if any(len(matches) != 1 for matches in found) or found[0] == found[1]:
        return _ask("Carga ambas capas con nombres distintos o elígelas en Datos y conexiones → Revisar unión.")
    dest, src = [m[0] for m in found]
    keys = re.split(r"\s*(?:=)\s*|\s+(?:y|con|and|et|e)\s+", terms[1], maxsplit=1) if len(terms) > 1 else []
    fields = [{normalize(k): k for k in _fields(context, l["id"])} for l in (dest, src)]
    if not keys:
        common = fields[0].keys() & fields[1].keys() - {"fid", "id", "objectid"}
        if len(common) == 1:
            keys = list(common)
    if not keys or keys[0] not in fields[0] or keys[-1] not in fields[1]:
        return _ask("Indica ambas claves. Por ejemplo «revisa antes de unir parcelas con censo por CVE = CODIGO».")
    args = dict(layer=dest["id"], table=src["id"], layer_field=fields[0][keys[0]], table_field=fields[1][keys[-1]])
    if dest["kind"] == "table" and src["kind"] != "table":
        args = dict(layer=src["id"], table=dest["id"], layer_field=args["table_field"], table_field=args["layer_field"])
    return _plan("Comparo las claves sin crear la unión.", [{"tool":"preview_join", "args":args}])
