"""Reglas de los informes (v15): «haz un informe de este proyecto», «informe en Word de la capa Predios titulado “…”»,
«revisa las cifras del informe», «actualiza el informe», «¿cómo se obtuvo la capa X?», «¿qué has hecho en este proyecto?».
Entiende es/en/pt/fr. No atiende las fichas o reportes por municipio (atlas) ni los informes de campo o de fallos."""

import re

from ..core.text import normalize

_NOUN = r"(?:informes?|reportes?|memoria tecnica|reports?|relatorios?|rapports?)"
_MAKE = r"(?:haz\w*|hacer?|arma\w*|crea\w*|genera\w*|gener\w*|escrib\w*|redacta\w*|elabora\w*|prepara\w*|quiero|necesito|dame|make|write|create|build|prepare|faca|faz\w*|" \
        r"escreva\w*|quero|preciso|fais|faire|ecris\w*|cree\w*|redige\w*|je veux|i want|i need)"
_WRITE = re.compile(r"^(?:por favor |please |oye |owen )*(?:me |puedes |podrias |can you |voce pode |peux-tu |peux tu )*%s\b(?: \w+){0,4}? %s\b|"
                    r"^(?:un |el |a |um |une? )?%s (?:tecnico\b|technical\b|technique\b|(?:en|in|em) (?:word|pdf)\b|de las? capas? |del proyecto|de este proyecto|of this project|"
                    r"deste projeto|de ce projet)" % (_MAKE, _NOUN, _NOUN))
_CHECK = re.compile(r"\b(?:revisa\w*|comprueba\w*|verific\w*|check\w*|verifi\w*|confere\w*|confira\w*|valida\w*)\b.{0,30}\b(?:cifras|numeros|datos|figures|numbers|"
                    r"valores|chiffres)?\b.{0,16}\b%s\b|\b(?:siguen|estan|sigue|are|still|ainda|encore)\b.{0,24}\b(?:cifras|numbers|figures|numeros|chiffres)\b.{0,24}\b%s\b|"
                    r"\b(?:sigue|esta) (?:al dia|vigente|actualizado) (?:el|mi) %s\b|\bis (?:my|the) report (?:still )?(?:up to date|valid)\b" % (_NOUN, _NOUN, _NOUN))
_UPDATE = re.compile(r"\b(?:actualiza\w*|rehaz\w*|vuelve a hacer|update|redo|refresh|atualiz\w*|refaca|refaz\w*|refais|mets a jour|actualise\w*)\b.{0,16}\b%s\b" % _NOUN)
_ORIGIN = re.compile(r"\b(?:como|de donde) (?:se )?(?:obtuvo|hizo|hiciste|obtuviste|salio|calculaste|calculo|genero|generaste)\b(?: (?:la|el|esta|este))?(?: capa| mapa)?\s+(?P<a>.+)|"
                     r"\b(?:how (?:was|did you (?:make|get|create)|were))\b(?: the)?(?: layer)?\s+(?P<b>.+?)(?: made| obtained| created| done)?$|"
                     r"\bcomo (?:foi feita|foi obtida|voce fez) (?:a )?(?:camada )?(?P<c>.+)|\bcomment (?:a ete (?:faite|obtenue)|as-tu fait|as tu fait) (?:la )?(?:couche )?(?P<d>.+)")
_LOG = re.compile(r"\b(?:bitacora|historial de operaciones|work ?log|registro de operacoes|journal des operations)\b|"
                  r"\bque (?:has hecho|hiciste|operaciones has hecho|se ha hecho) en (?:este|el|mi) proyecto\b|\bwhat have you done in (?:this|the|my) project\b|"
                  r"\bo que voce fez n(?:este|o) projeto\b|\bqu'?as[- ]tu fait dans (?:ce|le) projet\b")
_CLEAR = re.compile(r"\b(?:borra\w*|limpia\w*|elimina\w*|clear|delete|erase|apaga\w*|limpe|efface\w*|supprime\w*)\b")
_NOT = re.compile(r"\bfichas?\b|\bpor cada\b|\bun(?:o|a)? por\b|\b(?:for|per) (?:each|every)\b|\bone per\b|\bpara cada\b|\bpour chaque\b|\bfallos?\b|\berror(?:es)?\b|\bbugs?\b|"
                  r"\bqfield\b|\bde campo\b|\bdashboard\b|\btablero\b|\bmetar\b|\bestaciones\b|\bsismos?\b|\bque es\b|\bwhat is\b|\bo que e\b|\bqu'?est\b|\bpluma\b")
_QUOTED = re.compile(r"[«\"“]([^»\"”]{2,120})[»\"”]")
_TITLE = re.compile(r"\b(?:titulad[oa]|con (?:el )?titulo|que se llame|llamado|titled|called|intitulado|com (?:o )?titulo|intitule|avec le titre)\s*[:«\"“]?\s*"
                    r"(?P<t>[^«»\"“”,.;]{3,120}?)\s*(?:$|[»\"”,.;]|\s(?:en word|en pdf|in word|in pdf|em word|em pdf|autor|author|de las? capas?|elaborad))", re.I)
_AUTHOR = re.compile(r"\b(?:autora?|elaborad[oa] por|hecho por|author|by|autoria de|auteur|par)\s*:?\s+(?P<a>[A-ZÁÉÍÓÚÑ][\w.áéíóúñç]+(?:\s+(?:de |del |da |la )?[A-ZÁÉÍÓÚÑ][\w.áéíóúñç]+){0,4})")
_GOAL = re.compile(r"\b(?:objetivo|objective|goal|objectif)\s*:\s*(?P<g>.+?)(?=\s*(?:conclusion(?:es)?|conclusions?|conclusoes|observaciones|notes?|notas)\s*:|$)", re.I | re.S)
_END = re.compile(r"\b(?:conclusi[oó]n(?:es)?|conclusions?|conclus(?:ões|oes|ão))\s*:\s*(?P<c>.+?)(?=\s*(?:objetivo|objective|observaciones|notes?|notas)\s*:|$)", re.I | re.S)
_NOTES = re.compile(r"\b(?:observaciones|notas?|notes?|observações|remarques)\s*:\s*(?P<n>.+?)(?=\s*(?:objetivo|objective|conclusi\w+)\s*:|$)", re.I | re.S)
_FIELD = re.compile(r"\b(?:desglosad[oa] por|por clase de|por el campo|broken down by|by the field|detalhado por|ventile par)\s+[«\"]?(?P<f>[\w]+)")


def _plan(message, tool, args):
    return "plan", {"message": message, "steps": [{"tool": tool, "args": args}]}


def _layers(n, context):
    """Capas del proyecto que nombra la petición (nombre completo), en orden."""
    from .course_rules import _layers as pool
    hits = []
    for layer in pool(context):
        name = normalize(layer["name"])
        m = re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(name), n) if len(name) >= 3 else None
        if m:
            hits.append((m.start(), -len(name), layer))
    hits.sort(key=lambda h: (h[0], h[1]))
    out, end = [], -1
    for pos, size, layer in hits:
        if pos >= end:
            out.append(layer)
            end = pos - size
    return out


def report_intent(text, n, context=None):
    if _LOG.search(n):
        if _CLEAR.search(n):
            return _plan("Borro la bitácora de este proyecto.", "clear_work_log", {})
        return _plan("Esto es lo que he hecho en el proyecto.", "work_log", {})
    origin = _ORIGIN.search(n)
    if origin:
        named = _layers(n, context)
        if len(named) == 1:
            return _plan("Busco cómo se obtuvo «%s»." % named[0]["name"], "work_log", {"layer": named[0]["name"]})
        return None
    asked = n                 # lo que se pide, sin los nombres de las capas («Sismos — Oaxaca 2023» no pide sismos)
    for layer in _layers(n, context):
        asked = asked.replace(normalize(layer["name"]), " ")
    if _NOT.search(asked) or not re.search(r"\b%s\b" % _NOUN, asked):
        return None
    if _UPDATE.search(n):
        return _plan("Rehago el informe con los datos de ahora.", "write_report", {"update": True})
    if _WRITE.search(n):
        args = {}
        body = text
        for key, rx, group in (("objective", _GOAL, "g"), ("conclusions", _END, "c"), ("notes", _NOTES, "n")):
            m = rx.search(text)
            if m:
                args[key] = m.group(group).strip(" .\n") + "."
                body = body.replace(m.group(0), " ")
        plain = normalize(body)
        m = _TITLE.search(body)
        quoted = _QUOTED.search(body)
        author = _AUTHOR.search(body)
        if m:
            args["title"] = (quoted.group(1) if quoted and quoted.start() >= m.start() - 1 and quoted.start() <= m.end() else m.group("t")).strip()
        if author:
            args["author"] = author.group("a").strip()
        field = _FIELD.search(plain)
        if field:
            args["field"] = field.group("f")
        named = _layers(normalize(body.replace(args.get("title", "\0"), " ")), context)
        if named:
            args["layers"] = [l["name"] for l in named]
        word, pdf = re.search(r"\bword\b|\bdocx?\b", plain), re.search(r"\bpdf\b", plain)
        if bool(word) != bool(pdf):
            args["format"] = "word" if word else "pdf"
        return _plan("Mido las capas y escribo el informe. Lo que falte queda marcado como pendiente.", "write_report", args)
    if _CHECK.search(n):
        return _plan("Vuelvo a medir las capas y comparo las cifras del informe.", "check_report", {})
    return None


def to_spanish_phrase(text, context=None):
    n = normalize(text).replace("’", "'")
    found = report_intent(text, n, context)
    if not found:
        return None
    step = found[1]["steps"][0]
    a = step["args"]
    if step["tool"] == "check_report":
        return "revisa las cifras del informe"
    if step["tool"] == "clear_work_log":
        return "borra la bitacora"
    if step["tool"] == "work_log":
        return "como se obtuvo la capa %s" % a["layer"] if a.get("layer") else "que has hecho en este proyecto"
    if a.get("update"):
        return "actualiza el informe"
    out = "haz un informe"
    if a.get("format"):
        out += " en " + a["format"]
    if a.get("layers"):
        out += " de las capas " + " y ".join(a["layers"])
    if a.get("field"):
        out += " desglosado por " + a["field"]
    if a.get("title"):
        out += " titulado «%s»" % a["title"]
    if a.get("author"):
        out += " autor " + a["author"]
    for key, word in (("objective", "objetivo"), ("notes", "observaciones"), ("conclusions", "conclusiones")):
        if a.get(key):
            out += " %s: %s" % (word, a[key])
    return out
