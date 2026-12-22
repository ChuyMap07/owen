"""Guardar, usar, explicar y compartir procedimientos (v17). Sólo con la palabra procedimiento (procedure, procedimento, procédure)."""

import re

from ..core import inegi, procedures
from ..core.text import normalize
from .course_rules import _ask, _layers, _named, _plan

_WORD = re.compile(r"\b(?:procedimientos?|procedures?|procedimentos?)\b")
_SAVE = re.compile(r"\b(?:guard\w*|graba\w*|save|record|salv\w*|grav\w*|enregistr\w*|sauvegard\w*|crea|create|cria|cree)\b")
_LIST = re.compile(r"\b(?:mis|que|cuales|lista\w*|muestra\w*|my|which|what|list|show|meus|quais|quels|quelles|mes|liste|mostre|montre)\b")
_ABOUT = re.compile(r"\b(?:que hace|que necesita|explica\w*|describ\w*|en que consiste|what does|explain|o que faz|explique|que fait|qu est ce que fait|decri\w*)\b")
_RUN = re.compile(r"\b(?:usa\w*|aplica\w*|repit\w*|repet\w*|ejecut\w*|corre\w*|haz|use|apply|run|repeat|execut\w*|rode|aplique|utilise\w*|applique\w*|lance\w*)\b")
_EXPORT = re.compile(r"\b(?:export\w*|compart\w*|share|partag\w*)\b")
_IMPORT = re.compile(r"\b(?:import\w*|revisa el archivo)\b")
_DELETE = re.compile(r"\b(?:borr\w*|elimin\w*|quita|delete|remove|apag\w*|exclu\w*|supprim\w*)\b")
_QUOTED = re.compile(r"[«\"“']([^«»\"”']{2,300})[»\"”']")
_FILE = re.compile(r"(?:[A-Za-z]:[\\/]|/|~/|\\\\)[^«»\"'<>|\n]*?\.(?:owen\.)?json\b", re.I)
_CALLED = re.compile(r"\b(?:llamad[oa]|que se llame|con (?:el )?nombre|called|named|chamado|com o nome|nomme|appele)\s+(?:de\s+)?(.+?)\s*[.!]*$", re.I)
_TURNS = re.compile(r"\b(?:ultim[oa]s|last|derni\w+) (\d{1,2}) (?:peticion\w*|pedido\w*|requests?|demandes?|cosas|things)\b")
_CONFIRM = re.compile(r"^(?:si,? )?(?:importalo|import it|importa ?o|importe ?(?:o|le))$")
_WITH = re.compile(r"\b(?:con|en|sobre|para|with|on|to|com|em|avec|sur|pour)\b")


def _name(text, tail=True):
    """Nombre escrito: entre comillas, tras «llamado» o lo que sigue a la palabra procedimiento."""
    m = _WORD_RAW.search(text)
    after = text[m.end():] if m else text
    quoted = _QUOTED.search(after) or _QUOTED.search(text)
    if quoted:
        return quoted[1].strip()
    called = _CALLED.search(after)
    if called:
        return called[1].strip(" «»\"'")
    after = re.sub(r"(?i)\s+(?:y|and|e|et)\s+(?:reempla|replace|substitu|rempla).*$", "", after)
    return re.sub(r"(?i)^(?:como|as|comme|con|with)\s+", "", after.strip(" .,:;¿?¡!")) if tail else ""


_WORD_RAW = re.compile(r"\bproc[ée]d(?:imientos?|ures?|imentos?)\b", re.I)


def _saved(text, n):
    """El procedimiento guardado que se nombra (el nombre más largo que aparece en la frase)."""
    hits = [p for _path, p in procedures.library() if re.search(r"(?<!\w)%s(?!\w)" % re.escape(normalize(p["nombre"])), n)]
    if hits:
        return max(hits, key=lambda p: len(p["nombre"]))
    return None


def _value(entry, rest, names):
    """Valor que se dice para una entrada: «distancia 300», «distancia = «300»», «título «Mapa»»."""
    for label in sorted({entry["nombre"], entry["id"], entry["id"].replace("_", " ")}, key=len, reverse=True):
        m = re.search(r"(?<!\w)%s(?!\w)\s*(?:=|:|de|a|of|to|d[eo])?\s*(?:«([^»]*)»|\"([^\"]*)\"|(-?\d+(?:[.,]\d+)?)%s)" % (
            re.escape(label), r"" if entry["tipo"] == "numero" else r"|([^,;«»]+?)(?=\s*(?:,|;|$| y | and | e | et ))"), rest, re.I)
        if not m:
            m = re.search(r"(?<!\w)%s(?!\w)\s*(?:=|:|de|a)?\s*(-?\d+(?:[.,]\d+)?)" % re.escape(normalize(label)), normalize(rest)) if entry["tipo"] == "numero" else None
        if m:
            value = next((g for g in m.groups() if g), "").strip()
            if value:
                return float(value.replace(",", ".")) if entry["tipo"] == "numero" and re.fullmatch(r"-?\d+(?:[.,]\d+)?", value) else value
    return None


def _run(text, n, context):
    proc = _saved(text, n)
    if proc is None:
        name = re.split(r"\s(?:con|with|com|avec)\s", _name(text))[0].strip()
        if len(name) < 2:
            return _plan("¿Cuál? Estos son tus procedimientos.", [{"tool": "list_procedures", "args": {}}])
        return _plan("Uso el procedimiento «%s»." % name, [{"tool": "run_procedure", "args": {"name": name}}])
    args = {"name": proc["nombre"]}
    raw = re.search(re.escape(proc["nombre"]), text, re.I)
    rest = text[raw.end():].lstrip("»\"' ") if raw else text
    nrest = normalize(rest)
    layers = [x for kind in ("polygon", "line", "point", "raster", "table") for x in _layers(context, kind)]
    found = []
    for m in re.finditer(r"(=\s*)?[«\"“']([^«»\"”']{2,300})[»\"”']", rest):
        if m[1] or re.search(r"(?:^|[,;]|con|with|com|avec|y|and|e|et|capas?|layers?)\s*$", rest[:m.start()]) is None:
            continue                                                     # el valor de un dato
        hit = [x for x in layers if m[2] in (x["name"], x["id"])] or [x for x in layers if normalize(m[2]) == normalize(x["name"])]
        found.append(hit[0] if hit else {"id": m[2], "name": m[2]})      # si no existe, la herramienta lo dice con las parecidas
    if not found:
        found = _named(nrest, layers)
    if found:
        order = sorted(found, key=lambda x: nrest.find(normalize(x["name"])) if normalize(x["name"]) in nrest else len(nrest))
        args["layers"] = [x["id"] for x in order]
    elif re.search(r"\b(?:esta capa|capa activa|this layer|active layer|esta camada|cette couche)\b", nrest):
        args["layers"] = ["capa activa"]
    codes = inegi.codes_in(rest)
    if codes:
        args["codes"] = codes
    elif not args.get("layers") and any(e["tipo"] == "capa" for e in proc["entradas"]):
        # «con Hospitles»: se nombró algo que no se reconoce; se pregunta en vez de usar otra capa
        said = re.match(r"\s*(?:con|with|com|avec)\s+(?:(?:la|las|el|los|the|a|as|o|os|le|les)\s+)?(?:capas?\s+|layers?\s+)?([^,;=«»]+?)\s*(?:[,;.]|$)", rest, re.I)
        labels = [normalize(x) for e in proc["entradas"] for x in (e["nombre"], e["id"], e["id"].replace("_", " ")) if e["tipo"] != "capa"]
        if said and not any(normalize(said[1]).startswith(x) for x in labels):
            args["layers"] = [said[1]]
    values = {}
    for e in proc["entradas"]:
        if e["tipo"] in ("capa", "claves"):
            continue
        value = _value(e, rest, found)
        if value is None and e["tipo"] == "lugar":
            from ..core import marco
            states = marco.states_in(rest)
            if states and e["id"].startswith("state"):
                full = {row[0]: row[1] for row in marco.STATES}
                names = [full.get(k, k) for k in states]
                value = names if isinstance(e["valor"], list) else names[0]
        if value is None and e["tipo"] == "archivo":
            m = re.search(r"(?:[A-Za-z]:[\\/]|/)[^«»\"'<>|\n,]+\.\w{2,5}\b", rest)
            value = m[0] if m else None
        if value is not None:
            values[e["id"]] = value
    if values:
        args["values"] = values
    return _plan("Uso el procedimiento «%s». Revisa los pasos antes de aplicarlos." % proc["nombre"], [{"tool": "run_procedure", "args": args}])


def procedure_intent(text, n, context=None):
    if _CONFIRM.match(n.strip(" .!¡")) and procedures.PENDING["path"]:
        return _plan("Guardo el procedimiento que revisaste.", [{"tool": "import_procedure", "args": {}}])
    if not _WORD.search(n):
        return None
    head = n[:_WORD.search(n).start()]
    if _IMPORT.search(head):
        m = _FILE.search(text)
        path = m[0] if m else next((q for q in _QUOTED.findall(text) if q.lower().endswith(".json")), None)
        if not path:
            return _ask("¿Qué archivo importo? Escribe la ruta, por ejemplo: «importa el procedimiento «D:/Descargas/mapa.owen.json»».")
        return _plan("Primero reviso el archivo. No guardo nada todavía.", [{"tool": "preview_procedure_file", "args": {"path": path}}])
    if _SAVE.search(head) or re.search(r"\b(?:guard|graba|salv|grav)\w*(?:lo|la|los)?\b.*\bcomo (?:un )?procedim", n):
        name = _name(text)
        if re.match(r"(?i)(?:para|que|de|for|to|that|pour|qui)\s", name) and not _QUOTED.search(text):
            return None                                  # «crea un procedimiento para calcular…»: lo piensa el modelo
        if len(name) < 2 or re.fullmatch(r"(?i)(?:de )?(?:lo|esto|eso|this|that|isso|ça|los pasos)\b.*", name):
            return _ask("¿Cómo se va a llamar el procedimiento? Por ejemplo: «guarda los pasos como procedimiento «Zona de 500 m»».")
        args = {"name": name}
        turns = _TURNS.search(n)
        if turns:
            args["turns"] = int(turns[1])
        if re.search(r"\b(?:reemplaz\w*|sustituy\w*|replace|substitu\w*|remplac\w*)\b", n.replace(normalize(name), "")):
            args["replace"] = True
        return _plan("Guardo los pasos que hice como el procedimiento «%s»." % name, [{"tool": "save_procedure", "args": args}])
    known = _saved(text, n)
    named = known["nombre"] if known else _name(text) if _QUOTED.search(text) else None
    if _DELETE.search(head) and named:
        return _plan("Borro el procedimiento «%s». Las capas no se tocan." % named, [{"tool": "delete_procedure", "args": {"name": named}}])
    if _EXPORT.search(head) and named:
        return _plan("Preparo un archivo para compartir el procedimiento.", [{"tool": "export_procedure", "args": {"name": named}}])
    if _ABOUT.search(n) and named:
        return _plan("Te digo qué hace.", [{"tool": "describe_procedure", "args": {"name": named}}])
    if _RUN.search(head) and (named or re.search(r"\b(?:el|mi|un|the|my|o|meu|le|mon|la|ma)\s*$", head)):
        return _run(text, n, context)
    if (_LIST.search(head) or re.fullmatch(r"\W*(?:mis )?procedimientos\W*", n)) and re.search(r"\bprocedimientos|procedures|procedimentos\b", n) \
            and len(n.split()) <= 8:
        return _plan("Estos son tus procedimientos.", [{"tool": "list_procedures", "args": {}}])
    return None


def to_spanish_phrase(text, context=None):
    n = normalize(text)
    if _CONFIRM.match(n.strip(" .!")) and procedures.PENDING["path"]:
        return "importalo"
    if not _WORD.search(n) or re.search(r"\bprocedimientos?\b", n) and not re.search(r"\b(?:use|run|save)\b", n):
        return None
    found = procedure_intent(text, n, context)
    if not found or found[0] != "plan":
        return None
    step = found[1]["steps"][0]
    a, tool = step["args"], step["tool"]
    if tool == "list_procedures":
        return "mis procedimientos"
    if tool == "preview_procedure_file":
        return "importa el procedimiento «%s»" % a["path"]
    if tool == "save_procedure":
        return "guarda %scomo procedimiento «%s»%s" % ("las ultimas %d peticiones " % a["turns"] if a.get("turns") else "los pasos ", a["name"],
                                                       " y reemplaza el anterior" if a.get("replace") else "")
    if tool == "run_procedure":
        parts = ["«%s»" % x for x in a.get("layers", []) if x != "capa activa"] + (["la capa activa"] if a.get("layers") == ["capa activa"] else [])
        parts += a.get("codes", []) + ["%s = «%s»" % (k, ", ".join(v) if isinstance(v, list) else "%g" % v if isinstance(v, float) else v)
                                       for k, v in a.get("values", {}).items()]
        return "usa el procedimiento «%s»%s" % (a["name"], " con " + ", ".join(parts) if parts else "")
    return {"delete_procedure": "borra", "export_procedure": "exporta", "describe_procedure": "que hace"}[tool] + " el procedimiento «%s»" % a["name"]
