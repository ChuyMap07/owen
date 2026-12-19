"""Reglas para los sismos del Servicio Sismológico Nacional (SSN, UNAM), en es/en/pt/fr.

- «los sismos de esta semana», «el último temblor», «sismos de hoy» → download_ssn_quakes(kind=recientes, days)
- «sismos fuertes de México desde 1900», «terremotos históricos de Guerrero» → download_ssn_quakes(kind=fuertes, …)
- «sismos de Oaxaca de 2010 a 2020 de magnitud 4 o más», «temblores de Chiapas en septiembre de 2017 a menos de 40 km
  de profundidad», «sismos del área de estudio del último año», «earthquakes in Jalisco since 2015 M5+» →
  download_ssn_quakes(kind=catalogo, start, end, min_mag, max_mag, min_depth, max_depth, states | area, provider)
- más un mapa: «… y haz un mapa de densidad / por estado / por año / por profundidad / perfil / gráfica» →
  [download_ssn_quakes, make_quake_map(kind) …] (la descarga ya deja el mapa por magnitud)
- con sismos ya descargados o cargados y sin pedir datos nuevos: «mapa de densidad de los sismos», «perfil de
  profundidad», «sismos por estado» → make_quake_map(kind); «resume los sismos», «¿qué me recomiendas hacer con los
  sismos?» → quake_summary; peticiones con datos y «recomienda/analiza/resume» agregan quake_summary al final.
- «¿qué sismos tengo descargados?» → list_ssn_downloads
- un CSV del catálogo del SSN («SSNMX_catalogo_….csv») → download_ssn_quakes(file=…)

Cede con seleccionar/etiquetar/buffer/campo (una capa que ya está cargada). Para países fuera de México usa USGS.
"""

import re

from ..core import marco, ssn, quake_regions

_QUAKE = re.compile(r"\b(?:sism\w*|temblor\w*|terremot\w*|epicentr\w*|hipocentr\w*|ssn|sismologic\w*|"
                    r"earthquakes?|quakes?|seism\w*|tremor(?:es)?|sismicidad\w*)\b")
_EDIT = re.compile(r"\b(?:selecciona\w*|select\w*|etiqueta\w*|label\w*|buffer|zona de influencia|campo|field|"
                   r"columna|exporta\w*|export|borra\w*|elimina\w*|delete|renombra\w*|rename)\b")
_OTHER = re.compile(r"\b(?:japon|japan|chile|peru|turquia|turkey|california|indonesia|italia|italy|nepal|haiti|"
                    r"ecuador|guatemala|el salvador|mundo|world|monde|estados unidos|united states|usa|eeuu|"
                    r"alaska|nueva zelanda|china|taiwan|filipinas)\b")
_NOT = re.compile(r"\b(?:alerta sismica|simulacro|que hacer en un sismo|mochila|protocolo|norma de construccion|"
                  r"peligro sismico|riesgo sismico|zonificacion sismica|seismic hazard|zona sismica)\b")
_LIST = re.compile(r"^[¿]?(?:que|cuales|which|what|quais|quels?|quelles?)\b.*\b(?:tengo|descargad\w*|downloaded|"
                   r"have|tenho|baixad\w*|telecharge\w*|j ai)\b")
_RECENT = re.compile(r"\b(?:recientes?|ultimos sismos|ultimo sismo|ultimo temblor|ultimos temblores|hoy|ayer|ahorita|"
                     r"ahora mismo|en tiempo real|esta semana|this week|today|yesterday|latest|recent|last earthquake|"
                     r"aujourd'?hui|hier|cette semaine|recents?|hoje|ontem|esta semana|ultimos dias|"
                     r"ultimas horas|last days|past days|derniers jours)\b")
_STRONG = re.compile(r"\b(?:fuertes|grandes sismos|sismos grandes|terremotos historicos|sismos historicos|historicos|"
                     r"desde 1900|historicals?|historical|major|strong|great earthquakes|forts|historiques|"
                     r"mas fuertes|mas grandes|mas importantes|biggest|largest|maiores|plus forts)\b")
_OFFICIAL = re.compile(r"\bcatalogo (oficial|completo)\b|\b(oficial|official|officiel) (del|of the|du|do) ssn\b|"
                       r"\bssn (oficial|official|officiel)\b|\bcon (el )?captcha\b|\bdirecto del ssn\b")
_SUMMARY = re.compile(r"\b(?:resum\w*|summar\w*|estadistic\w*|statistic\w*|analiza\w*|analy[sz]\w*|analis\w*|"
                      r"recomienda\w*|recomendaci\w*|recommend\w*|sugier\w*|suggest\w*|que puedo hacer|que hago|"
                      r"que me recomiendas|interpreta\w*|explica\w*|explain|describe\w*|cuantos|how many|combien|"
                      r"quantos|valor b|b value|completitud)\b")
_FETCH = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|alo|ala|en)|obten\w*|consigue\w*|traeme|download\w*|fetch|get|"
                    r"baix\w*|telecharg\w*|actualiza\w*|update|nuevos?)\b")

# (tipo de mapa, patrón)
_KINDS = [
    ("perfil", r"\b(?:perfil\w*|profile|corte|seccion transversal|cross section|coupe|subduccion|subduction|"
               r"placa de cocos|slab)\b"),
    ("densidad", r"\b(?:densidad|density|densite|densidade|calor|heat ?map|kernel|concentra\w*|hotspots?|"
                 r"puntos calientes|agrupamient\w*)\b"),
    ("estado", r"\b(?:por (?:estado|entidad|entidades|estados)|by state|per state|par etat|por estado|"
               r"coropletas?|choropleth|cada estado|each state|que estados?|which states?|estados con mas)\b"),
    ("tiempo", r"\b(?:por anos?|por ano|per year|by year|par an(?:nee)?|anual\w*|yearly|tiempo|temporal|"
               r"animaci\w*|animat\w*|evoluci\w*|evolution|a lo largo del tiempo|over time|linea de tiempo|timeline|"
               r"por fecha|cronolog\w*)\b"),
    ("grafica", r"\b(?:grafica\w*|grafico\w*|chart\w*|graph\w*|histograma\w*|histogram\w*|gutenberg|richter|"
                r"frecuencia|frequency)\b"),
    ("profundidad", r"\b(?:por profundidad|by depth|par profondeur|por profundidade|segun (?:su )?profundidad|"
                    r"mapa de profundidad|depth map|profundidad de los sismos|depth of the earthquakes)\b"),
    ("magnitud", r"\b(?:por magnitud|by magnitude|par magnitude|segun (?:su )?magnitud|mapa de (?:los )?"
                 r"(?:sismos|epicentros|temblores)|epicentros|mapa de sismicidad|seismicity map)\b"),
]
_KINDS = [(k, re.compile(rx)) for k, rx in _KINDS]
_MAP = re.compile(r"\b(?:mapas?|maps?|cartes?|haz\w*|hazme|crea\w*|genera\w*|elabora\w*|dibuja\w*|muestra\w*|show|"
                  r"make|draw|create|faz|fazer|mostre|montre|fais|visualiza\w*|representa\w*|grafica\w*|plot)\b")
_DAYS = {"ultimo sismo": 1, "ultimo temblor": 1, "last earthquake": 1, "hoy": 1, "today": 1, "aujourd'hui": 1, "aujourdhui": 1, "hoje": 1, "ahorita": 1, "ahora mismo": 1,
         "ayer": 2, "yesterday": 2, "hier": 2, "ontem": 2}

_KIND_TEXT = {"magnitud": "por magnitud", "profundidad": "por profundidad", "densidad": "de densidad",
              "estado": "por estado", "tiempo": "por año", "grafica": "con las gráficas por año y de "
                                                          "Gutenberg-Richter", "perfil": "con el perfil de profundidad"}


def _has_quakes(context):
    return bool(context) and ("Sismos del SSN descargados" in context or re.search(r"(?im)^.*\bsismos?\b.*$",
                                                                                     context or "") is not None)


def kinds_in(n):
    found = []
    for k, rx in _KINDS:
        if rx.search(n) and k not in found:
            found.append(k)
    # «por profundidad» y «por magnitud» juntos = el mapa por magnitud (ya colorea por profundidad)
    if "profundidad" in found and ("magnitud" in found or "perfil" in found):
        found.remove("profundidad")
    return found


def query_in(text, n, context=None, today=None):
    """Lo que pide la frase sobre los datos: dict con kind, start, end, days, min_mag, max_mag, min_depth, max_depth,
    states, area, provider, file (sólo lo que aparece)."""
    from .mexico_rules import _area
    args = {}
    per = ssn.period_in(n, today)
    mn, mx = ssn.magnitudes_in(n)
    dmin, dmax = ssn.depths_in(n)
    cves = [c for c in marco.states_in(n) if c != "00"]
    if per:
        args["start"], args["end"] = per[0], per[1]
    if mn is not None:
        args["min_mag"] = mn
    if mx is not None:
        args["max_mag"] = mx
    if dmin is not None:
        args["min_depth"] = dmin
    if dmax is not None:
        args["max_depth"] = dmax
    if cves:
        args["states"] = [marco.state(c)["short"] for c in cves]
    else:
        area, _name = _area(text, n, context)
        if area and _name and re.search(r"\b(?:sismos?|quakes?|earthquakes?|seismes?|temblores)\b",
                                        ssn.plain(_name) if hasattr(ssn, "plain") else _name.lower()):
            area = None                 # «resumen de los sismos»: la capa de sismos no es un área para bajar más
        if area:
            args["area"] = area
    if re.search(r"\busgs\b", n):
        args["provider"] = "usgs"
    elif re.search(r"\bemsc\b", n):
        args["provider"] = "emsc"
    elif _OFFICIAL.search(n):
        args["provider"] = "ssn"
    m = re.search(r"([A-Za-z]:[\\/][^\"'«»]+?\.csv|\S*ssnmx_catalogo\S*\.csv)", text, re.I)
    if m:
        args["file"] = m.group(1).strip()
    recent = _RECENT.search(n)
    strong = _STRONG.search(n) and not re.search(r"\bmas fuertes que\b", n)
    if args.get("file"):
        args["kind"] = "catalogo"
    elif recent and not (per and per[2] not in ("hoy", "desde ayer", "última semana")):
        args["kind"] = "recientes"
        for w, d in _DAYS.items():
            if re.search(r"\b%s\b" % w, n):
                args["days"] = d
                break
        m = re.search(r"\bultim[oa]s\s+(\d+)\s+(?:dias|days|jours)\b", n)
        if m:
            args["days"] = int(m.group(1))
        args.pop("start", None)
        args.pop("end", None)
    elif strong and ("min_mag" not in args or args["min_mag"] >= 5.5):
        args["kind"] = "fuertes"
        if args.get("min_mag") == 6.0 and not re.search(r"\b6\b", n):
            args.pop("min_mag")            # «sismos fuertes» ya es la lista de fuertes del SSN
    else:
        args["kind"] = "catalogo"
    return args


def _data_asked(args):
    return any(k in args for k in ("start", "end", "min_mag", "max_mag", "min_depth", "max_depth", "states", "area",
                                   "file", "days", "provider")) or args.get("kind") in ("recientes", "fuertes")


def _where(args):
    if args.get("country"):
        return "de " + args["country"]
    if args.get("states"):
        return "de " + " y ".join(args["states"])
    if args.get("area"):
        return "de «%s»" % args["area"]
    return "de México"


def _describe(args):
    k = args.get("kind", "catalogo")
    bits = []
    if k == "recientes":
        d = args.get("days", 7)
        bits.append("los sismos de hoy" if d == 1 else "los sismos de los últimos %d días" % d)
    elif k == "fuertes":
        bits.append("los sismos fuertes")
    else:
        bits.append("los sismos")
    bits.append(_where(args))
    if args.get("start") and args.get("end"):
        bits.append("del %s al %s" % (args["start"], args["end"]))
    if args.get("min_mag") is not None and args.get("max_mag") is not None:
        bits.append("de magnitud %g a %g" % (args["min_mag"], args["max_mag"]))
    elif args.get("min_mag") is not None:
        bits.append("de magnitud %g o más" % args["min_mag"])
    elif args.get("max_mag") is not None:
        bits.append("de magnitud menor a %g" % args["max_mag"])
    if args.get("min_depth") is not None and args.get("max_depth") is not None:
        bits.append("entre %g y %g km de profundidad" % (args["min_depth"], args["max_depth"]))
    elif args.get("min_depth") is not None:
        bits.append("a más de %g km de profundidad" % args["min_depth"])
    elif args.get("max_depth") is not None:
        bits.append("a menos de %g km de profundidad" % args["max_depth"])
    return " ".join(bits)


def ssn_intent(text, n, context=None, today=None):
    from .source_rules import _FILE
    countries = quake_regions.places(n) if _QUAKE.search(n) else []
    if not _QUAKE.search(n) or _NOT.search(n) or (_OTHER.search(n) and not countries and "baja california" not in n):
        return None
    if _EDIT.search(n) and not _FETCH.search(n):
        return None
    if _FILE.search(text) and not re.search(r"\.csv\b", text, re.I):
        return None
    if _LIST.search(n) and not ssn.period_in(n, today):
        return "plan", {"message": "Reviso los sismos que ya descargaste.",
                        "steps": [{"tool": "list_ssn_downloads", "args": {}}]}
    args = query_in(text, n, context, today)
    csn = re.search(r"\bcsn\b|centro sismologico nacional", n)
    if csn:
        if countries and countries != ["CL"] or args.get("provider") or args.get("file"):
            return "ask_info", {"message": "El catálogo histórico del CSN corresponde a Chile. ¿Qué fuente quieres usar?"}
        countries = ["CL"]
    if countries:
        if len(countries) > 1 or re.search(r"\bmexico\b", n):
            return "ask_info", {"message": "¿De qué país quieres los sismos primero?"}
        if args.get("states"):
            # «sismos en Chiapas cerca de Guatemala»: hay un estado de México; no se cambia de país sin preguntar.
            return "ask_info", {"message": "¿Quieres los sismos de %s (México) o los de %s?" % (
                " y ".join(args["states"]), quake_regions.name(countries[0]))}
        if args.get("provider") in ("ssn", "emsc") or args.get("file"):
            return "ask_info", {"message": "Para ese país puedo consultar USGS. ¿Quieres usarlo?"}
        args.pop("states", None)
        if csn:
            args.pop("area", None)
        if not args.get("area"):
            args["country"] = quake_regions.name(countries[0])
        args["provider"] = "csn" if csn else "usgs"
    kinds = kinds_in(n)
    summary = bool(_SUMMARY.search(n))
    have = _has_quakes(context)
    fetch = _data_asked(args) or bool(_FETCH.search(n)) or not have
    if not fetch:
        steps = [{"tool": "make_quake_map", "args": {"kind": k}} for k in kinds]
        if summary or not steps:
            steps.append({"tool": "quake_summary", "args": {}})
        msg = ("Hago con los sismos que ya tienes: %s." % ", ".join(
            "el mapa %s" % _KIND_TEXT[k] for k in kinds) if kinds else "Resumo los sismos que ya tienes y te digo qué "
                                                                       "conviene hacer.")
        return "plan", {"message": msg, "steps": steps}
    if not (kinds or summary or _MAP.search(n) or _FETCH.search(n) or _data_asked(args)
            or re.match(r"^\W*(?:los?|las?|el|the|os|les)?\s*(?:sism|temblor|terremot|earthquake|quake|seism)", n)):
        return None
    if args.get("kind") == "catalogo" and not any(k in args for k in ("start", "end", "file")):
        if args.get("min_mag") is not None and args["min_mag"] >= 5.5:
            args["kind"] = "fuertes"
        else:
            args["days"] = 365            # sin periodo: el último año
            if args.get("min_mag") is None and not args.get("states") and not args.get("area"):
                args["min_mag"] = 4.0     # todo México en un año con M≥3 son >10 mil puntos; M≥4 se lee bien
    if args.get("kind") == "catalogo":
        args.pop("days", None) if "start" in args else None
    order = ["kind", "start", "end", "days", "min_mag", "max_mag", "min_depth", "max_depth", "states", "area",
             "country", "provider", "file"]
    clean = {k: args[k] for k in order if k in args}
    if clean.get("kind") == "catalogo":
        clean.pop("kind")
    steps = [{"tool": "download_ssn_quakes", "args": clean}]
    for k in kinds:
        if k != "magnitud":                 # la descarga ya deja el mapa por magnitud
            steps.append({"tool": "make_quake_map", "args": {"kind": k}})
    if summary and not re.search(r"\bcuantos\b|\bhow many\b|\bcombien\b|\bquantos\b", n):
        steps.append({"tool": "quake_summary", "args": {}})
    d = _describe(args)
    if args.get("kind") == "catalogo" and "start" not in args and args.get("days") == 365:
        d += " del último año"
    extra = [_KIND_TEXT[k] for k in kinds if k != "magnitud"]
    source = {"usgs": "USGS", "emsc": "EMSC", "csn": "catálogo histórico del CSN de Chile"}.get(args.get("provider"))
    if not source:
        source = "catálogo disponible para el área" if args.get("area") else "Servicio Sismológico Nacional"
    msg = "Descargo %s del %s y los pongo en el mapa por magnitud%s." % (
        d, source, (" y " + ", ".join("el mapa " + e if not e.startswith("con") else e[4:] for e in extra)) if extra else "")
    return "plan", {"message": msg, "steps": steps}


# ------------------------------------------------------------------ traducción (en/pt/fr → español)
_TR = [(r"\bearthquakes?\b|\bquakes?\b|\bseismes?\b|\bséismes?\b|\bterremotos?\b|\bsismos?\b|\btremores?\b", "sismos"),
       (r"\bdownload\b|\btelecharge\w*\b|\bbaixe\b|\bbaixar\b", "descarga"),
       (r"\bsince\b|\bdepuis\b|\bdesde\b", "desde"), (r"\bfrom\b|\bde\b", "de"), (r"\bto\b|\ba\b|\bau\b|\bate\b", "a"),
       (r"\bbetween\b|\bentre\b", "entre"), (r"\band\b|\bet\b|\be\b", "y"),
       (r"\bin\b|\bem\b|\ben\b|\bno\b|\bna\b|\bdu\b|\bdo\b|\bda\b|\bof\b", "de"),
       (r"\bmagnitude\b", "magnitud"), (r"\bdepth\b|\bprofondeur\b|\bprofundidade\b", "profundidad"),
       (r"\bgreater than\b|\babove\b|\bover\b|\bmaiores? (?:que|de)\b|\bsuperieurs? a\b|\bplus de\b", "mayores de"),
       (r"\bless than\b|\bbelow\b|\bmenores? (?:que|de)\b|\bmoins de\b", "menores de"),
       (r"\bdensity\b|\bdensite\b|\bdensidade\b|\bheat ?map\b", "densidad"),
       (r"\bby state\b|\bper state\b|\bpar etat\b|\bpor estado\b", "por estado"),
       (r"\bby year\b|\bper year\b|\bpar an(?:nee)?\b|\bpor ano\b", "por ano"),
       (r"\bprofile\b|\bcoupe\b", "perfil"), (r"\bchart\b|\bgraph\b|\bgraphique\b|\bgrafico\b", "grafica"),
       (r"\bmap\b|\bcarte\b|\bmapa\b", "mapa"), (r"\bmake\b|\bfais\b|\bfaca\b|\bfaz\b", "haz"),
       (r"\bstrong\b|\bforts\b|\bfortes\b|\bmajor\b", "fuertes"),
       (r"\blatest\b|\brecent\b|\brecents\b|\brecentes\b", "recientes"),
       (r"\btoday\b|\baujourd'?hui\b|\bhoje\b", "hoy"), (r"\byesterday\b|\bhier\b|\bontem\b", "ayer"),
       (r"\bthis week\b|\bcette semaine\b|\besta semana\b", "esta semana"),
       (r"\blast\b|\bpast\b|\bderniers?\b|\bultimos\b", "ultimos"), (r"\byears\b|\bans\b|\banos\b", "anos"),
       (r"\bdays\b|\bjours\b|\bdias\b", "dias"), (r"\bmonths\b|\bmois\b|\bmeses\b", "meses"),
       (r"\bsummar\w*\b|\bresum\w*\b", "resume"), (r"\brecommend\w*\b|\brecommande\w*\b|\brecomend\w*\b",
                                                   "recomienda"),
       (r"\bwhat\b.*\b(?:downloaded|have)\b|\bquais\b.*\bbaixad\w*|\bquels?\b.*\btelecharge\w*", "que sismos tengo "
                                                                                                 "descargados")]


def to_spanish_phrase(text, context=None):
    """en/pt/fr → frase en español que ssn_intent entiende (o None si no es de sismos)."""
    from ..core.text import normalize
    n = normalize(text).replace("’", "'")
    if not _QUAKE.search(n):
        return None
    out = n
    for rx, rep in _TR:
        out = re.sub(rx, rep, out)
    out = " ".join(out.split())
    found = ssn_intent(out, out, context)
    return out if found else None
