"""Reglas del revisor cartográfico (A1): «revisa mi mapa», «¿qué le falta a mi mapa?», «corrige mi mapa», «agrega
al layout lo que le falta», «¿mi mapa sirve para daltónicos?». Entiende es/en/pt/fr directamente (texto ya sin
acentos) y `to_spanish_phrase` deja la forma canónica en español para el camino de traducción.

No atiende «revisa el proyecto» (analyze_project), «¿por qué el mapa está lento?» ni la calidad de los datos."""

import re

_MAP = r"(?:mapa|mapas|map|maps|carte|cartes|layout|layouts|composicion|lamina|maquette|mise en page)"
_POSS = r"(?:mi|mis|el|este|esta|la|my|the|this|meu|minha|o|esse|este|ma|mon|la|le|cette|ce)"
_REVIEW = (r"(?:revis\w*|revisa\w*|chec\w*|cheque\w*|evalu\w*|califica\w*|review\w*|check\w*|verifi\w*|inspect\w*|"
           r"relis|relire|relisez|audit\w*|examin\w*|critica\w*|critique\w*|analiz\w*|analys\w*)")
_FIX = (r"(?:corrig\w*|corrij\w*|correg\w*|arregl\w*|complet\w*|fix\w*|repair\w*|repar\w*|consert\w*|mejor\w*|"
        r"improve\w*|melhor\w*|amelior\w*|ajust\w*)")
_SKIP = re.compile(r"\b(?:proyecto|project|projeto|projet|lent[oa]s?|tarda\w*|slow|calidad|quality|qualidade|qualite|"
                   r"datos|data|dados|donnees|geometri\w*|topolog\w*|atributos|attributes)\b|\bmapa de calor\b|"
                   r"\bheat ?map\b|\bsrc\b|\bcrs\b")
_REVIEW_RX = re.compile(
    r"\b%s\b(?:\s+\w+){0,2}?\s+%s\s+%s\b|" % (_REVIEW, _POSS, _MAP) +
    r"\b%s\b\s+%s\b|" % (_REVIEW, _MAP) +
    r"\brevisi[oó]n cartografica\b|\brevisao cartografica\b|\bmap review\b|\brevision cartographique\b|"
    r"\b(?:que|what|o que|qu'?est-ce qui|qu est ce qui|qu'?est ce qui)\b.{0,20}\b(?:le )?(?:falta\w*|missing|manque\w*)"
    r"\b.{0,20}\b%s\b|" % _MAP +
    r"\ble falta algo a (?:mi|el|este) %s\b|" % _MAP +
    r"\besta (?:bien|correct[oa]|complet[oa])(?: hecho)? (?:mi|el|este) %s\b|\bmi %s esta (?:bien|correct[oa]|completo)\b|"
    % (_MAP, _MAP) +
    r"\bis (?:my|the|this) %s (?:ok|okay|good|correct|right|complete|fine)\b|" % _MAP +
    r"\b(?:meu|o) mapa esta (?:bom|certo|correto|completo)\b|\b(?:ma|la) carte est[- ]elle (?:bonne|correcte|complete)\b")
_CVD = re.compile(r"\bdaltonic\w*|\bdaltonism\w*|\bcolou?r ?blind\w*|\bdaltonien\w*|\bdeuteranop\w*|\bprotanop\w*")
_COLORS = re.compile(r"\b(?:colou?res?|colors?|colours?|cores|couleurs?|paleta|palette)\b")
_FIX_RX = re.compile(r"\b%s\b(?:\s+\w+){0,2}?\s+%s\s+%s\b|\b%s\b\s+%s\b" % (_FIX, _POSS, _MAP, _FIX, _MAP))
# «agrega (al layout) lo que le falta», «add what's missing to my map», «adicione o que falta»
_ADD_MISSING = re.compile(
    r"\b(?:agrega\w*|anade\w*|ponle|pon|añade\w*|add|adicion\w*|acrescent\w*|coloque|ajoute\w*|mets)\b.{0,30}"
    r"\b(?:lo que (?:le )?falt\w*|what'?s missing|what is missing|o que (?:lhe )?falta|ce qui manque)\b")
_LAYOUT_ONLY = re.compile(r"\b(?:layout|composicion|lamina|maquette|mise en page|elementos|elements|elementos do|"
                          r"titulo|escala|norte|leyenda|title|scale|north|legend)\b")


def review_intent(text, n, context=None):
    """("plan", {...}) con review_map o fix_map, o None."""
    if (re.search(r"\b(?:qfield|proyecto de campo|salir a campo|field project|projeto de campo|projet de terrain)\b", n)
            and re.search(r"\b%s\b" % _REVIEW, n)):
        return "plan", {"message": "Reviso el proyecto para QField.",
                        "steps": [{"tool": "review_field_project", "args": {}}]}
    if _SKIP.search(n) or re.search(r"\b[a-i]\d{2}-?[a-d]\d{2}\b|\b\d{1,2}-[a-z]\b", n):
        return None            # «vérifie la carte G14C67»: una carta por su clave, no el mapa del usuario
    cvd = bool(_CVD.search(n))
    fix = bool(_FIX_RX.search(n)) or (bool(re.search(r"\b%s\b" % _FIX, n)) and cvd and bool(_COLORS.search(n)))
    add = bool(_ADD_MISSING.search(n))
    review = bool(_REVIEW_RX.search(n)) or (cvd and (bool(re.search(r"\b%s\b" % _MAP, n)) or bool(_COLORS.search(n))))
    if not (fix or add or review):
        return None
    if review and not fix and re.search(r"\b(?:y|and|e|et)\s+(?:luego\s+|despues\s+)?%s\b" % _FIX, n):
        fix = True             # «revisa el mapa y corrige lo que esté mal»
    if add:
        scope = "layout" if _LAYOUT_ONLY.search(n) or not re.search(r"\b(?:colou?res|colors|cores|couleurs|"
                                                                   r"etiquetas|labels|rotulos|etiquettes)\b", n) \
            else "todo"
        return "plan", {"message": "Agrego al layout lo que le falta.",
                        "steps": [{"tool": "fix_map", "args": {"scope": scope}}]}
    if fix:
        if cvd or (_COLORS.search(n) and not re.search(r"\b%s\b" % _MAP, n)):
            return "plan", {"message": "Corrijo los colores, las etiquetas y la leyenda del mapa.",
                            "steps": [{"tool": "fix_map", "args": {"scope": "colores"}}]}
        return "plan", {"message": "Reviso el mapa y corrijo lo que se puede arreglar solo.",
                        "steps": [{"tool": "fix_map", "args": {}}]}
    return "plan", {"message": "Reviso el mapa como en una revisión de cartografía.",
                    "steps": [{"tool": "review_map", "args": {}}]}


def to_spanish_phrase(text, context=None):
    """en/pt/fr → «revisa mi mapa», «corrige mi mapa», «agrega al layout lo que le falta» o «corrige los colores
    para daltonicos»."""
    from ..core.text import normalize
    found = review_intent(text, normalize(text).replace("’", "'"), context)
    if not found:
        return None
    step = found[1]["steps"][0]
    if step["tool"] == "review_field_project":
        return "revisa mi proyecto de campo para QField"
    if step["tool"] == "review_map":
        return "revisa mi mapa"
    scope = step["args"].get("scope")
    if scope == "layout":
        return "agrega al layout lo que le falta"
    if scope == "colores":
        return "corrige los colores para daltonicos"
    if scope == "todo":
        return "agrega lo que le falta a mi mapa con colores y etiquetas"
    return "corrige mi mapa"
