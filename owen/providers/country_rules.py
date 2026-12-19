"""Reglas de la cartografía de otros países (core/countries.py): descargar hojas por clave y cargar sus temas.

Se activan si se nombra el país o su institución (Colombia/IGAC, Brasil/IBGE, Perú, Argentina), si la clave sólo
puede ser de un país (folhas de Brasil como SF-23-Y-C-IV), o, para cargar, con «hoja/folha/plancha» cuando ya hay
hojas descargadas. Sin país, «carga los ríos» sigue siendo de INEGI."""

import re

from ..core import countries as C

_DOWN = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|ate|alas?|alos?)|download\w*|fetch|get|baix\w*|"
                   r"telecharg\w*|recuper\w*|obten\w*|trae\w*|traeme)\b")
_LOADV = re.compile(r"\b(?:carga\w*|agrega\w*|anade\w*|pon|ponme|ponle|abre|mete\w*|muestra\w*|load|add|open|show|"
                    r"carregue|carrega\w*|adicione|abra|mostre|charge\w*|ajoute\w*|ouvre|montre\w*|affiche\w*)\b")
_WANT = re.compile(r"\b(?:quiero|dame|necesito|me cargas|i want|give me|quero|me de|je veux|donne)\b")
_LIST = re.compile(r"\b(?:que|cuales|which|what|quais|quelles?)\b.*\b(?:hojas|planchas|folhas|cartas|sheets|"
                   r"feuilles)\b.*\b(?:tengo|hay|descargad\w*|have|downloaded|tenho|baixad\w*|ai)\b|"
                   r"\blista\w*\b.*\b(?:hojas|planchas|folhas|sheets)\b")
_SHEET = re.compile(r"\b(?:hojas?|planchas?|folhas?|sheets?|feuilles?)\b")
_LINE = "Hojas descargadas de otros países"
_INDEX = re.compile(r"\b(?:indices?|index|indexes|articulac\w*|assemblage|empalme|cuadricula|grilla|grade|"
                    r"mapa indice)\b")
_SEL = re.compile(r"\b(?:seleccionad\w*|selected|selecionad\w*|selectionn\w*|marcad\w*)\b")
_ACTIVE_INDEX = re.compile(r"Capa activa: Índice de (?:hojas|cartas|planchas|folhas) — (\w+)")


def _latest(context, key=None):
    """Clave de la hoja más reciente («…; la más reciente: Perú 24-k»), si es del país `key` (o de cualquiera)."""
    m = re.search(_LINE + r"[^\n]*?la más reciente: ([^\n;]+)", context or "")
    if not m:
        line = re.search(_LINE + r"[^:]*: ([^\n;]+)", context or "")
        items = [x.strip() for x in line.group(1).split(",")] if line else []
        if len(items) != 1:
            return None
        last = items[0]
    else:
        last = m.group(1).strip()
    parts = last.rsplit(" ", 1)
    if len(parts) == 2 and (key is None or C.country_in(parts[0]) == key):
        return parts[1]
    return None


def country_intent(text, n, context=None):
    from .source_rules import _ALL, _LATEST, strip_latest
    key = C.country_in(text)
    if not key and C.codes_in("br", text):
        key = "br"
    have = _LINE in (context or "")
    if not key and have:      # «carga los ríos de la hoja 24-k»: la clave es de una hoja ya descargada de ese país
        line = (context or "").split(_LINE, 1)[1].split("\n", 1)[0]
        for k in C.ORDER_COUNTRIES:
            if any(("%s %s" % (C.COUNTRIES[k]["name"], code)) in line for code in C.codes_in(k, text)):
                key = k
                break
    latest = bool(_LATEST.search(n))
    nn = strip_latest(n)
    act = _ACTIVE_INDEX.search(context or "")
    if _DOWN.search(nn) and _SEL.search(nn) and (key or act) and not (key and C.codes_in(key, text)):
        k = key or C.country_in(act.group(1))      # las hojas seleccionadas en el índice del mapa
        if k:
            c = C.COUNTRIES[k]
            args = {"country": c["name"]}
            th = C.themes_in(text)
            if th:
                args["themes"] = ", ".join(C.THEMES[t][0].lower() for t in th)
            return "plan", {"message": "Descargo de %s (%s) las %s seleccionadas en el índice." % (
                c["name"], c["acronym"], C.units(k)),
                "steps": [{"tool": "download_country_sheets", "args": args}]}
    if key and _INDEX.search(nn) and not C.codes_in(key, text):
        c = C.COUNTRIES[key]
        args = {"country": c["name"]}
        sc = C.scale_in(key, text)
        if sc:
            args["scale"] = sc
        if re.search(r"\b(?:actualiz\w*|atualiz\w*|refresh\w*|update\w*|mets? a jour|mettre a jour)\b", nn):
            args["refresh"] = True
        return "plan", {"message": "Pongo en el mapa el índice de %s de %s." % (C.units(key), c["name"]),
                        "steps": [{"tool": "show_country_index", "args": args}]}
    if not key and not (have and _SHEET.search(n)):
        return None
    name = C.COUNTRIES[key]["name"] if key else None
    if key and _LIST.search(n):
        return "plan", {"message": "Reviso las hojas de %s descargadas." % name,
                        "steps": [{"tool": "list_country_downloads", "args": {"country": name}}]}
    codes = C.codes_in(key, text) if key else []
    themes = C.themes_in(text)
    if key and codes and _DOWN.search(nn):
        c = C.COUNTRIES[key]
        steps = [{"tool": "download_country_sheets", "args": {"country": name, "codes": codes}}]
        msg = ("Descargo de %s (%s) la %s %s." % (name, c["acronym"], c["unit"], codes[0])) if len(codes) == 1 else \
            ("Descargo de %s (%s) %d hojas: %s." % (name, c["acronym"], len(codes), ", ".join(codes)))
        if themes and (_LOADV.search(nn) or _WANT.search(nn) or re.search(
                r"\b(?:con sus|y sus|with (?:its|their)|com (?:suas|seus)|avec ses)\b", n)):
            what = ", ".join(C.THEMES[t][0].lower() for t in themes)
            steps.append({"tool": "load_country_layers", "args": {"what": what, "codes": codes}})
            msg = msg[:-1] + " y cargo %s." % what
        elif themes:            # «descarga los ríos y las curvas de la hoja 24-k»: sólo esos temas (y se rehacen si ya estaban)
            what = ", ".join(C.THEMES[t][0].lower() for t in themes)
            steps[0]["args"]["themes"] = what
            msg = "Descargo de %s (%s) %s de la %s %s." % (name, c["acronym"], what, c["unit"], ", ".join(codes))
        if key == "gt":
            msg += " Curvas 1:250 000 y sólo ríos grandes. El índice es 1:50 000."
        return "plan", {"message": msg, "steps": steps}
    if _DOWN.search(nn) or not themes:
        return None
    # sin verbo sólo si EMPIEZA con el tema: «(quiero) las curvas de nivel de la hoja 24-k»; «pinta la capa Curvas
    # de nivel 24-k (Perú) de café» actúa sobre una capa que ya está en el proyecto
    start = re.sub(r"^\W*(?:(?:las?|los|el|sus?|the|os|as|les)\s+)?", "", nn)
    bare = bool(C.themes_in(" ".join(start.split()[:3]))) and not re.search(
        r"\b(?:haz|calcula|genera|crea|extrae|make|compute|generate|create)\w*\b", nn)
    if not (_LOADV.search(nn) or _WANT.search(nn) or bare):
        return None
    what = ", ".join(C.THEMES[t][0].lower() for t in themes)
    args = {"what": what}
    if codes:
        args["codes"] = codes
    elif latest:
        last = _latest(context, key)
        if last:
            args["codes"] = [last]
        elif name:
            args["country"] = name
    elif _ALL.search(n) and name:
        args["country"] = name
        args["all"] = True
    elif name:
        args["country"] = name
    else:
        last = _latest(context)
        if last:
            args["codes"] = [last]
    where = ", ".join(args["codes"]) if args.get("codes") else (
        ("todas las hojas de %s" % name) if args.get("all") else ("la hoja más reciente de %s" % name if name
                                                                  else "la hoja más reciente"))
    return "plan", {"message": "Cargo %s de %s." % (what, where),
                    "steps": [{"tool": "load_country_layers", "args": args}]}


def to_spanish_phrase(text, context=None):
    """en/pt/fr → frase en español para las reglas (claves intactas)."""
    from ..core.text import normalize
    found = country_intent(text, normalize(text), context)
    if not found:
        return None
    steps = found[1]["steps"]
    a = steps[0]["args"]
    if steps[0]["tool"] == "show_country_index":
        return "%s el indice de hojas de %s%s" % ("actualiza" if a.get("refresh") else "muestra", a["country"],
                                                  (" " + a["scale"]) if a.get("scale") else "")
    if steps[0]["tool"] == "download_country_sheets" and not a.get("codes"):
        return "descarga %slas hojas seleccionadas de %s" % ((a["themes"] + " de ") if a.get("themes") else "",
                                                            a["country"])
    if steps[0]["tool"] == "list_country_downloads":
        return "que hojas de %s tengo descargadas" % a["country"]
    if steps[0]["tool"] == "download_country_sheets":
        out = "descarga la hoja %s de %s" % (" y ".join(a["codes"]), a["country"])
        if a["country"] == "Colombia":
            out = "descarga la plancha %s de Colombia" % " y ".join(a["codes"])
        if len(steps) > 1:
            out += " y carga sus %s" % steps[1]["args"]["what"]
        elif a.get("themes"):
            out = out.replace("descarga ", "descarga %s de " % a["themes"], 1)
        return out
    out = "carga %s" % a["what"]
    if a.get("codes"):
        out += " de la hoja %s" % " y ".join(a["codes"])
        key = C.country_in(text)
        if key and not a.get("country"):     # «… de la feuille 24-k du Pérou»: sin el país, sería la hoja de otro
            out += " de %s" % C.COUNTRIES[key]["name"]
    if a.get("country"):
        out += (" de todas las hojas de %s" if a.get("all") else " de la hoja de %s") % a["country"]
    return out
