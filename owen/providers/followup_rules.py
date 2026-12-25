"""Peticiones que continúan la anterior sobre cartas de INEGI, del SGM o de otros países:

- «Descarga la F14-A37» después del índice de geología            → la carta geológica, no la topográfica
- «descarga la de geología» / «la geológica» / «y la de INEGI»    → la misma clave que se venía pidiendo
- «carga todo a QGIS» / «cárgala» después de una descarga         → todas las capas de esa carta
- «F14-A37» al contestar «¿Qué carta geológica…?»                 → descargarla

Aquí sólo se completa la frase; el plan lo arman después las reglas de cada fuente."""

import json
import re

from ..core.text import normalize

TURNS = 4            # peticiones hacia atrás en las que «la geológica» todavía se refiere a la misma carta

_DOWN = r"(?:descarg\w*|baj(?:a|ar|ame|ala|alas|amela)|obten\w*|consigue\w*|trae\w*|vectoriz\w*|download|get|fetch|baix\w*|" \
        r"telecharg\w*)"
_LOAD = r"(?:carg\w*|agreg\w*|anad\w*|pon(?:me|la|las|lo|los|er|melas?|melos?)?|abr\w*|met(?:e\w*|er)|load|add|open|carreg\w*|" \
        r"adicion\w*|charg\w*|ajout\w*|ouvr\w*)"
_LEAD = r"(?:(?:no|y|e|o|pero|ahora|tambien|mejor|ok|si|por favor|please|quiero|quiero que|necesito|dame|puedes|now|and|also|" \
        r"i want|want|et|maintenant|aussi|agora|quero|je veux)\b[\s,.:;]*)*"
_TAIL = r"(?:\s*(?:(?:de|of|du|do) mexico|por favor|please|tambien|also|one|s il vous plait))*[\s.!?]*"
_ART = r"(?:(?:la|las|el|los|una|the|a|o|as|os|le|les)\s+)?"
_CHART = r"(?:(?:cartas?|hojas?|mapas?|charts?|maps?|sheets?|folhas?|cartes?|feuilles?)\s+)?"
_OF = r"(?:(?:de|del|da|do|du|of|from)\s+)?(?:(?:la|el|the)\s+)?"
_KINDS = {"sgm": r"(?:geolog\w*(?:[ -]miner\w*)?|sgm|servicio geologico(?: mexicano)?)",
          "inegi": r"(?:topogra\w*|inegi)"}
_CODE = r"[a-i]\d{2}[- ]?(?:[a-d]\d{2}|\d{1,2}(?:-\d{1,2})*)"
_CODES = r"%s(?:(?:\s*,\s*|\s+)(?:(?:y|e|and|et)\s+)?(?:la\s+)?%s)*" % (_CODE, _CODE)

_SAME_CHART = {k: re.compile(r"^%s(?:(?P<verb>%s|%s)\s+)?%s%s%s%s(?:\s+%s)?%s$" % (
    _LEAD, _DOWN, _LOAD, _ART, _CHART, _OF, v, r"(?:cartas?|charts?|maps?)", _TAIL)) for k, v in _KINDS.items()}
_ONLY_CODE = re.compile(r"^%s(?P<verb>%s\s+)?%s%s%s(?P<codes>%s)%s$" % (_LEAD, _DOWN, _ART, _CHART, _OF, _CODES, _TAIL))
_THOSE = re.compile(r"\b(las?|cuales|the|as|les)\s+(?:cartas\s+|charts\s+|sheets\s+)?"
                    r"(?=(?:que (?:caen|tocan|cubren|estan)|seleccionad\w*|selected)\b)")
_WHERE = r"(?:\s+(?:a|al|en|en el|to|in|into|on|the|no|ao|dans|sur|la|le|mi|my|qgis|mapa|map|proyecto|project|projeto|projet|" \
         r"carte|carta|lienzo))*"
_ALL_OF_IT = re.compile(r"^%s(?:%s\s+(?:todo|todos|todas|all|everything|tudo|tout|toutes|(?:todas )?(?:las|sus) capas|"
                        r"todas las capas|all (?:the )?layers|todas as camadas|toutes les couches)(?:\s+(?:las? )?(?:capas|layers))?"
                        r"(?:\s+(?:de|of) (?:la|esa|esta|that|the) (?:carta|hoja|chart|sheet))?|"
                        r"(?:carga|agrega|anade|pon|abre|mete)(?:me)?l[ao]s?|(?:load|add|open) (?:it|them))%s%s$" % (
                            _LEAD, _LOAD, _WHERE, _TAIL))

_TOOLS = {"show_inegi_index": "inegi", "inegi_charts_for_area": "inegi", "download_inegi_charts": "inegi",
          "load_inegi_layers": "inegi", "list_inegi_downloads": "inegi", "show_sgm_index": "sgm", "sgm_charts_for_area": "sgm",
          "download_sgm_charts": "sgm", "load_sgm_layers": "sgm", "list_sgm_downloads": "sgm",
          "show_country_index": "pais", "download_country_sheets": "pais", "load_country_layers": "pais",
          "list_country_downloads": "pais"}
_GENERAL = ("show_data_index", "download_data", "data_for_area", "load_downloaded", "list_downloads")
_COUNTRIES = ("argentina", "brasil", "peru", "colombia", "costa_rica", "guatemala", "paises")


def _source(step):
    """Fuente de cartas de un paso («sgm», «inegi», «pais»), «otra» si trae datos de otro lado o None."""
    tool, args = step.get("tool") or "", step.get("args") or {}
    if tool in _TOOLS:
        return _TOOLS[tool]
    if tool in _GENERAL:
        src = str(args.get("source") or "")
        return src if src in ("inegi", "sgm") else "pais" if src in _COUNTRIES else "otra"
    return "otra" if tool.startswith(("download_", "load_")) else None


def _steps(msg):
    try:
        data = json.loads(msg.get("content") or "")
    except (TypeError, ValueError):
        return []
    steps = data.get("steps") if isinstance(data, dict) else None
    return [s for s in steps or [] if isinstance(s, dict)]


def _past(history):
    """Lo anterior, de lo más nuevo a lo más viejo: ("user", texto) o ("step", paso), hasta TURNS peticiones."""
    from .rules import _is_plain_user
    turns = 0
    for msg in reversed(history):
        if _is_plain_user(msg):
            turns += 1
            yield "user", msg["content"]
            if turns >= TURNS:
                return
        elif msg.get("role") == "assistant":
            for st in reversed(_steps(msg)):
                yield "step", st


def _last_source(history, context):
    for kind, item in _past(history):
        src = _source(item) if kind == "step" else None
        if src:
            return src
    # nada en la conversación: manda el índice que está activo en el panel de capas
    from ..core import gis_knowledge as gk
    active = gk.active_layer(context or "")
    name = next((l["name"] for l in gk.context_layers(context or "") if l["id"] == active), "") if active else ""
    return "sgm" if re.match(r"indice de cartas geologicas sgm", normalize(name)) else None


def _last_codes(history):
    """Las claves de carta de las que se venía hablando, escritas como las del SGM (F14-A37)."""
    from ..core import sgm
    for kind, item in _past(history):
        if kind == "step":
            if _source(item) not in ("inegi", "sgm"):
                continue
            codes = (item.get("args") or {}).get("codes") or []
            item = " ".join(str(c) for c in codes) if isinstance(codes, (list, tuple)) else str(codes)
        found = sgm.codes_in(item)
        if found:
            return found
    return []


def _asked_geology(history):
    if not history or history[-1].get("role") != "assistant":
        return False
    try:
        data = json.loads(history[-1]["content"])
    except (TypeError, ValueError):
        return False
    return isinstance(data, dict) and data.get("action") == "ask" and "carta geologica" in normalize(data.get("message") or "")


def complete(text, history, context=None):
    """La petición completa, o None si no continúa la anterior."""
    from ..core import inegi, sgm
    n = " ".join(normalize(text).replace("’", " ").replace("'", " ").split())
    if len(n.split()) > 16:
        return None
    only = _ONLY_CODE.match(n)
    if only:
        codes = " y ".join(sgm.codes_in(text))
        if codes and (_asked_geology(history) or (only.group("verb") and _last_source(history, context) == "sgm")):
            return "descarga la carta geologica " + codes
        return None
    if _asked_geology(history) and len(n.split()) <= 6:
        named = sgm.by_name(re.sub(r"^(?:de|la de|del?|of)\s+", "", n), 50000)
        if named:                           # «Pachuca»
            return "descarga la carta geologica " + " y ".join(named)
    for kind, rx in _SAME_CHART.items():
        m = rx.match(n)
        if not m:
            continue
        codes = _last_codes(history)
        loading = bool(m.group("verb") and re.fullmatch(_LOAD, m.group("verb")))
        if not codes:                       # «descarga la de geología» sin carta de la que se venga hablando: preguntar cuál
            return "descarga la carta geologica" if kind == "sgm" and m.group("verb") and not loading else None
        if kind == "sgm":
            line = next((l for l in (context or "").splitlines() if "Cartas geológicas del SGM descargadas" in l), "")
            if loading and all(c in line for c in codes):
                return "carga todas las capas de la carta geologica " + " y ".join(codes)
            return "descarga la carta geologica " + " y ".join(codes)
        plain = [c for c in (inegi.valid_code(c.replace("-", "")) for c in codes) if c]
        if not plain:
            return None
        return ("carga todas las capas de la carta %s de inegi" if loading else "descarga la carta %s de inegi") % " y ".join(plain)
    if _THOSE.search(n) and not re.search(_KINDS["sgm"] + "|" + _KINDS["inegi"], n) and _last_source(history, context) == "sgm":
        return _THOSE.sub(lambda m: "%s cartas geologicas " % m.group(1), n, count=1)
    if _ALL_OF_IT.match(n):
        step = next((it for kind, it in _past(history) if kind == "step"), None)     # sólo si lo último fue una descarga
        src = _source(step) if step else None
        codes = (step.get("args") or {}).get("codes") if step else None
        if not codes or not isinstance(codes, (list, tuple)):
            return None
        codes = " y ".join(str(c) for c in codes)
        if src == "inegi":
            return "carga todas las capas de la carta %s de inegi" % codes
        if src == "sgm":
            return "carga todas las capas de la carta geologica " + codes
        if src == "pais":
            args = step.get("args") or {}
            return "carga todas las capas de la hoja %s de %s" % (codes, str(args.get("country") or args.get("source")).replace("_", " "))
    return None


def with_followup(messages):
    """Los mensajes con la última petición completa, o los mismos."""
    from .rules import _is_plain_user, _replace_last, context_of
    history = [m for m in messages if m.get("role") != "system"]
    if not history or not _is_plain_user(history[-1]):
        return messages
    full = complete(history[-1]["content"], history[:-1], context_of(messages))
    return _replace_last(messages, history[-1], full) if full else messages
