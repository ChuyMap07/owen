"""Tiempo en los mapas (2.55.0): fechas escritas de cualquier forma, años en nombres de capas o columnas, y los cuadros
de una animación. Puro, sin QGIS.

`tools/animation_tools.py` lo usa para hacer GIF y video de cuatro clases de datos:
- entidades con fecha (incendios, sismos, licencias, avistamientos…), con o sin fecha de término;
- una columna por año (POB_2000, POB_2010, POB_2020);
- la misma zona repetida en cada año, con un valor (tablas largas);
- una capa o una banda por fecha (NDVI_2019, NDVI_2020…).
"""

import datetime as _dt
import math
import re

from .text import normalize

MIN_YEAR, MAX_YEAR = 1000, 2200
LAST = {}                  # lo que pidió la última animación, para «ahora más lento» o «hazlo en video»
UNITS = ("hora", "dia", "semana", "mes", "ano")        # de fina a gruesa
_MONTHS = {}
for _i, _names in enumerate((
        "enero ene january jan janeiro janvier janv", "febrero feb february fevereiro fev fevrier fevr",
        "marzo mar march marco mars", "abril abr april apr avril avr", "mayo may maio mai",
        "junio jun june junho juin", "julio jul july julho juillet juil", "agosto ago august aug aout",
        "septiembre setiembre sep sept set september setembro septembre", "octubre oct october outubro out octobre",
        "noviembre nov november novembro novembre", "diciembre dic december dec dezembro dez decembre"), 1):
    for _n in _names.split():
        _MONTHS[_n] = _i
_MONTH_RX = "|".join(sorted(_MONTHS, key=len, reverse=True))

SHORT = {"es": "ene feb mar abr may jun jul ago sep oct nov dic".split(),
         "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
         "pt": "jan fev mar abr mai jun jul ago set out nov dez".split(),
         "fr": "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split()}
LONG = {"es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(),
        "en": "January February March April May June July August September October November December".split(),
        "pt": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(),
        "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()}


# ------------------------------------------------------------------------------------------------- leer una fecha
def _make(y, m=1, d=1, h=0, mi=0, s=0):
    try:
        return _dt.datetime(int(y), int(m), int(d), int(h), int(mi), int(float(s)))
    except (ValueError, OverflowError):
        return None


def _year(y):
    return MIN_YEAR <= int(y) <= MAX_YEAR


def parse_when(value, dayfirst=True):
    """(datetime, precisión) de un valor de fecha: 2015, 201503, «2015-03-01T10:30», «31/12/2015», «mar 2015»… o None.
    La precisión es la unidad de UNITS que de verdad trae el dato."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, _dt.datetime):
        v = value.replace(tzinfo=None)
        return v, "hora" if (v.hour or v.minute or v.second) else "dia"
    if isinstance(value, _dt.date):
        return _dt.datetime(value.year, value.month, value.day), "dia"
    if isinstance(value, float):
        if not math.isfinite(value) or value != int(value):
            return None
        value = int(value)
    s = normalize(str(value)).strip()
    if not s:
        return None
    m = re.match(r"^(\d{4})(?:\.0+)?$", s)
    if m:
        return (_make(m.group(1)), "ano") if _year(m.group(1)) else None
    m = re.match(r"^((?:1[5-9]|20)\d{2})(\d{2})(\d{2})?$", s)
    if m:
        v = _make(m.group(1), m.group(2), m.group(3) or 1)
        return (v, "dia" if m.group(3) else "mes") if v else None
    clock = r"(?:[t ,]+(\d{1,2}):(\d{2})(?::(\d{2})(?:[.,]\d+)?)?\s*(am|pm|a\. ?m\.?|p\. ?m\.?)?\s*(?:z|utc|gmt|[+-]\d{2}:?\d{2})?)?"
    m = re.match(r"^(\d{4})[-/. ](\d{1,2})(?:[-/. ](\d{1,2}))?%s$" % clock, s)
    if m and _year(m.group(1)):
        return _clocked(m.group(1), m.group(2), m.group(3), m.groups()[3:])
    m = re.match(r"^(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{4})%s$" % clock, s)
    if m and _year(m.group(3)):
        a, b = int(m.group(1)), int(m.group(2))
        d, mo = (a, b) if (dayfirst and b <= 12) or a > 12 else (b, a)
        return _clocked(m.group(3), mo, d, m.groups()[3:])
    m = re.match(r"^(\d{1,2})[-/](\d{4})$", s)
    if m and _year(m.group(2)):
        v = _make(m.group(2), m.group(1))
        return (v, "mes") if v else None
    m = re.match(r"^(?:(\d{1,2})(?:st|nd|rd|th|er)?[-/. ]*(?:de |of )?)?(%s)\.?[-/., ]*(?:de |del |of )?(\d{4})$" % _MONTH_RX, s)
    if m and _year(m.group(3)):
        v = _make(m.group(3), _MONTHS[m.group(2)], m.group(1) or 1)
        return (v, "dia" if m.group(1) else "mes") if v else None
    m = re.match(r"^(%s)\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})$" % _MONTH_RX, s)
    if m and _year(m.group(3)):
        v = _make(m.group(3), _MONTHS[m.group(1)], m.group(2))
        return (v, "dia") if v else None
    m = re.match(r"^(\d{4})[-/. ]+(%s)\.?$" % _MONTH_RX, s)
    if m and _year(m.group(1)):
        return _make(m.group(1), _MONTHS[m.group(2)]), "mes"
    return None


def _clocked(y, m, d, clock):
    h, mi, s, half = clock
    h = int(h or 0)
    if half and half.startswith("p") and h < 12:
        h += 12
    elif half and half.startswith("a") and h == 12:
        h = 0
    v = _make(y, m, d or 1, h, mi or 0, s or 0)
    if v is None:
        return None
    return v, "hora" if (v.hour or v.minute or v.second) else "dia" if d else "mes"


def is_dayfirst(samples):
    """¿Las fechas con diagonales van día/mes? Sólo se decide que no si alguna lo demuestra (12/31/2015)."""
    for s in samples:
        m = re.match(r"^\s*(\d{1,2})[-/. ](\d{1,2})[-/. ]\d{4}", str(s))
        if m and int(m.group(2)) > 12:
            return False
        if m and int(m.group(1)) > 12:
            return True
    return True


# -------------------------------------------------------------------------------------- fechas en nombres de capas
def date_in_name(name):
    """(datetime, precisión, resto) de «NDVI_2019», «S2 20230415», «pob2010», «lluvia_ene_2020»; o None."""
    n = normalize(str(name or "")).replace("_", " ")
    pats = (
        r"(?<!\d)((?:1[5-9]|20)\d{2})[-. ]?(0[1-9]|1[0-2])[-. ]?(0[1-9]|[12]\d|3[01])(?!\d)",
        r"(?<!\d)(0[1-9]|[12]\d|3[01])[-. ](0[1-9]|1[0-2])[-. ]((?:19|20)\d{2})(?!\d)",
        r"(?<![a-z])(%s)[-. ]?((?:19|20)\d{2})(?!\d)" % _MONTH_RX,
        r"(?<!\d)((?:19|20)\d{2})[-. ]?(%s)(?![a-z])" % _MONTH_RX,
        r"(?<!\d)((?:19|20)\d{2})[-. ]?(0[1-9]|1[0-2])(?!\d)",
        r"(?<!\d)((?:1[5-9]|20)\d{2})(?!\d)")
    for i, rx in enumerate(pats):
        m = re.search(rx, n)
        if not m:
            continue
        g = m.groups()
        v = (_make(*g) if i == 0 else _make(g[2], g[1], g[0]) if i == 1 else _make(g[1], _MONTHS[g[0]]) if i == 2 else
             _make(g[0], _MONTHS[g[1]]) if i == 3 else _make(g[0], g[1]) if i == 4 else _make(g[0]))
        if v is None:
            continue
        rest = re.sub(r"[\s\-.()]+", " ", n[:m.start()] + " " + n[m.end():]).strip()
        return v, "dia" if i < 2 else "mes" if i < 5 else "ano", rest
    return None


def group_series(names, minimum=2):
    """Nombres que sólo se distinguen por la fecha → [{"stem", "precision", "items": [(datetime, nombre)]}], primero la
    serie más larga. Sirve igual para columnas (POB_2000, POB_2010) y para capas (NDVI 2019, NDVI 2020)."""
    groups = {}
    for name in names:
        found = date_in_name(name)
        if found:
            groups.setdefault(found[2], []).append((found[0], found[1], name))
    out = []
    for stem, items in groups.items():
        by_date = {}
        for when, prec, name in items:
            by_date.setdefault(when, (prec, name))
        if len(by_date) < minimum:
            continue
        rows = sorted((w, p, n) for w, (p, n) in by_date.items())
        out.append({"stem": stem, "precision": min((p for _w, p, _n in rows), key=UNITS.index),
                    "items": [(w, n) for w, _p, n in rows]})
    return sorted(out, key=lambda g: -len(g["items"]))


_TIME_WORDS = re.compile(r"(?:^|_)(?:fecha|date|data|dia|day|time|tiempo|hora|datetime|timestamp|fec|fch)|"
                         r"^(?:ano|anio|year|yr|annee|mes ano|periodo|period|epoca)(?:$|_)|(?:_|^)(?:ano|anio|year)$")
_BOOKKEEPING = re.compile(r"actualiz|modific|creac|creat|edit|updat|captura|carga|descarga|registr|elabor|valid|upload")
_START = re.compile(r"inic|start|begin|desde|apert|alta|debut|from|ignit|detec")
_END = re.compile(r"(?:^|_)fin(?:$|_|al)|end|hasta|termin|cierre|baja|clos|extin|(?:^|_)to$|liquid|conclu")
YEAR_NAME = re.compile(r"(?:^|_)(?:ano|anio|year|yr|annee|agno)(?:$|_|\d)|^(?:ano|anio|year)")


def field_score(name, kind):
    """Qué tan probable es que el campo diga cuándo pasó algo. kind: «fecha», «entero», «texto»."""
    n = normalize(name).replace(" ", "_")
    named = bool(_TIME_WORDS.search(n) or YEAR_NAME.search(n))
    if kind != "fecha" and not named and not _START.search(n):
        return 0
    score = (4 if kind == "fecha" else 2) + (2 if named else 0) + (1 if _START.search(n) else 0)
    if _BOOKKEEPING.search(n):
        score -= 4
    if _END.search(n):
        score -= 1.5
    return max(score, 0.5 if kind == "fecha" else 0)


def end_partner(start, names):
    """El campo de término que hace pareja con el de inicio («fecha_inicio» → «fecha_fin»), o None."""
    base = normalize(start).replace(" ", "_")
    if not _START.search(base):
        return None
    core = _START.split(base)[0].strip("_")
    ends = [x for x in names if x != start and _END.search(normalize(x).replace(" ", "_"))
            and not _BOOKKEEPING.search(normalize(x))]
    same = [x for x in ends if core and normalize(x).replace(" ", "_").startswith(core)]
    return (same or ends or [None])[0]


# ------------------------------------------------------------------------------------------------- pasos y cuadros
_UNIT_WORDS = (("hora", r"horas?|hours?|heures?|horari[oa]|hourly"), ("dia", r"dias?|days?|jours?|diari[oa]s?|daily"),
               ("semana", r"semanas?|weeks?|semaines?|semanal(?:es)?|weekly"),
               ("quincena", r"quincenas?|quincenal(?:es)?|fortnights?"),
               ("mes", r"mes(?:es)?|months?|mois|mensual(?:es)?|monthly|mensa(?:l|is)"),
               ("bimestre", r"bimestres?|bimestral"), ("trimestre", r"trimestres?|quarters?|trimestral(?:es)?|quarterly"),
               ("semestre", r"semestres?|semestral"), ("ano", r"anos?|years?|ans?|annees?|anual(?:es)?|yearly|annual|anuais"),
               ("lustro", r"lustros?|quinquenios?|quinquenal"), ("decada", r"decadas?|decades?|decennies?"),
               ("siglo", r"siglos?|centur(?:y|ies)|siecles?|seculos?"))
_TIMES = {"quincena": ("dia", 15), "bimestre": ("mes", 2), "trimestre": ("mes", 3), "semestre": ("mes", 6),
          "lustro": ("ano", 5), "decada": ("ano", 10), "siglo": ("ano", 100)}
_NUM = {"dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "diez": 10, "quince": 15, "two": 2, "three": 3, "four": 4,
        "five": 5, "six": 6, "ten": 10, "dois": 2, "cinq": 5, "deux": 2, "trois": 3, "dez": 10, "dix": 10}


def parse_step(text):
    """«mes», «cada 2 años», «por década», «15 días», «5 years» → (unidad, cantidad) o None."""
    n = normalize(str(text or ""))
    for key, rx in _UNIT_WORDS:
        m = re.search(r"(?:\b(\d+|%s)\s+)?\b(?:%s)\b" % ("|".join(_NUM), rx), n)
        if m:
            q = m.group(1)
            q = int(q) if q and q.isdigit() else _NUM.get(q, 1)
            unit, times = _TIMES.get(key, (key, 1))
            return unit, max(1, q * times)
    return None


def step_in(n):
    """El paso que pide una frase ya normalizada («por mes», «cada 5 años», «año con año», «mensual»); None si no pide."""
    n = re.sub(r"\b(ano|mes|semana|dia|year|month|week|day)\s+(?:con|a|by|tras|apres|por|after)\s+\1\b", r"por \1", n)
    qty = r"(?:\d+|%s)" % "|".join(_NUM)
    for key, rx in _UNIT_WORDS:
        m = re.search(r"\b(?:por|cada|by|per|every|each|par|chaque|a cada|toutes? les|tous les)\s+((?:%s\s+)?(?:%s))\b"
                      % (qty, rx), n)
        if m:
            return parse_step(m.group(1))
    m = re.search(r"\b(anual(?:es)?|mensual(?:es)?|semanal(?:es)?|diari[oa]s?|trimestral(?:es)?|semestral|bimestral|quincenal(?:es)?|"
                  r"yearly|monthly|weekly|daily|hourly|quarterly|anuais|mensal|mensais)\b", n)
    return parse_step(m.group(1)) if m else None


def add(when, unit, n):
    try:
        if unit == "hora":
            return when + _dt.timedelta(hours=n)
        if unit == "dia":
            return when + _dt.timedelta(days=n)
        if unit == "semana":
            return when + _dt.timedelta(days=7 * n)
        months = when.year * 12 + when.month - 1 + n * (12 if unit == "ano" else 1)
        return when.replace(year=months // 12, month=months % 12 + 1)
    except (OverflowError, ValueError):
        return _dt.datetime.max


def floor(when, unit, n):
    """Principio del periodo que contiene la fecha: las semanas empiezan en lunes, las décadas en 0."""
    day = _dt.datetime(when.year, when.month, when.day)
    if unit == "hora":
        return day + _dt.timedelta(hours=when.hour - when.hour % n if n < 24 else 0)
    if unit == "dia":
        return day
    if unit == "semana":
        return day - _dt.timedelta(days=min(day.weekday(), day.toordinal() - 1))
    if unit == "mes":
        month = when.month - 1
        return _dt.datetime(when.year, (month - month % n if n <= 12 else 0) + 1, 1)
    return _dt.datetime(max(1, when.year - when.year % n), 1, 1)


_LADDER = (("hora", 1), ("hora", 3), ("hora", 6), ("hora", 12), ("dia", 1), ("dia", 2), ("semana", 1), ("semana", 2),
           ("mes", 1), ("mes", 3), ("mes", 6), ("ano", 1), ("ano", 2), ("ano", 5), ("ano", 10), ("ano", 20), ("ano", 50),
           ("ano", 100))
_SECONDS = {"hora": 3600.0, "dia": 86400.0, "semana": 604800.0, "mes": 2629746.0, "ano": 31556952.0}


def count_frames(first, last, step):
    return int((last - floor(first, *step)).total_seconds() / (_SECONDS[step[0]] * step[1])) + 1


def auto_step(first, last, precision="dia", limit=60):
    """El paso más fino que da `limit` cuadros o menos sin inventar detalle que el dato no tiene."""
    for step in _LADDER:
        if UNITS.index(step[0]) >= UNITS.index(precision) and count_frames(first, last, step) <= limit:
            return step
    return _LADDER[-1]


def frames(first, last, step):
    """[(inicio, fin)] de cada cuadro; el fin no se incluye."""
    out, t = [], floor(first, *step)
    while t <= last and len(out) < 100000:
        t2 = add(t, *step)
        out.append((t, t2))
        t = t2
    return out


def frame_index(when, starts):
    """Cuadro donde cae la fecha (−1 si es anterior al primero)."""
    import bisect
    return bisect.bisect_right(starts, when) - 1


def label(start, end, step, lang="es", short=False):
    """«2015», «2010–2019», «marzo 2015», «ene–mar 2015», «9–15 mar 2015», «15 mar 2015, 06:00»."""
    lang = lang if lang in SHORT else "es"
    unit, n = step
    s, lg = SHORT[lang], LONG[lang]
    last = end - _dt.timedelta(seconds=1)
    if unit == "ano":
        return str(start.year) if n == 1 else "%d–%d" % (start.year, last.year)
    if unit == "mes":
        if n == 1:
            return "%s %d" % (s[start.month - 1] if short else lg[start.month - 1], start.year)
        if start.year == last.year:
            return "%s–%s %d" % (s[start.month - 1], s[last.month - 1], start.year)
        return "%s %d–%s %d" % (s[start.month - 1], start.year, s[last.month - 1], last.year)

    def day(d, year=True):
        text = "%s %d" % (s[d.month - 1], d.day) if lang == "en" else "%d %s" % (d.day, s[d.month - 1])
        return text + ((", %d" if lang == "en" else " %d") % d.year if year else "")
    if unit == "hora":
        return "%s, %02d:00" % (day(start, not short), start.hour)
    if (unit, n) == ("dia", 1):
        return day(start)
    if short:
        return day(start)
    if start.month == last.month:
        if lang == "en":
            return "%s %d–%d, %d" % (s[start.month - 1], start.day, last.day, start.year)
        return "%d–%d %s %d" % (start.day, last.day, s[start.month - 1], start.year)
    return "%s – %s" % (day(start, start.year != last.year), day(last))


def when_label(when, precision, lang="es", short=False):
    """Fecha de un dato suelto (una columna o una capa): «2020», «marzo 2020», «15 mar 2020»."""
    unit = precision if precision in ("ano", "mes", "hora") else "dia"
    return label(when, add(when, unit, 1), (unit, 1), lang, short)


def span_label(first, end, lang="es", single=""):
    """El periodo completo para el título: «2019 – 2023», «enero – junio 2020» o, si cabe en un mes, la fecha final."""
    lang = lang if lang in LONG else "es"
    last = max(end - _dt.timedelta(seconds=1), first)
    if first.year != last.year:
        return "%d – %d" % (first.year, last.year)
    if first.month != last.month:
        return "%s – %s %d" % (LONG[lang][first.month - 1], LONG[lang][last.month - 1], first.year)
    return single or "%s %d" % (LONG[lang][first.month - 1], first.year)


_VARIABLES = {"pop": "Población", "pob": "Población", "pobtot": "Población", "poblacion": "Población", "viv": "Viviendas", "sup": "Superficie",
              "dens": "Densidad", "temp": "Temperatura", "precip": "Precipitación", "pp": "Precipitación",
              "hab": "Habitantes", "prod": "Producción"}


def variable_name(stem):
    """El nombre común de las columnas por año, presentable: «pob» → «Población», «ndvi» → «NDVI»."""
    s = str(stem or "").strip()
    known = _VARIABLES.get(normalize(s))
    return known or (s.upper() if len(s) <= 4 else s[:1].upper() + s[1:])


def without_date(name):
    """El nombre de la capa sin su fecha y con sus mayúsculas: «NDVI_2024» → «NDVI»."""
    found = date_in_name(name)
    if not found:
        return str(name)
    left = [w for w in re.split(r"[\s_()]+", str(name)) if w and date_in_name(w) is None]
    text = re.sub(r"[-_\s]+$|^[-_\s]+", "", " ".join(left))
    return text if normalize(text) == found[2] else found[2]


STEP_TEXT = {"es": {"hora": ("hora", "horas"), "dia": ("día", "días"), "semana": ("semana", "semanas"),
                    "mes": ("mes", "meses"), "ano": ("año", "años")}}


def step_text(step):
    """(«mes», 3) → «3 meses»; («ano», 1) → «año»."""
    one, many = STEP_TEXT["es"][step[0]]
    return one if step[1] == 1 else "%d %s" % (step[1], many)


# ---------------------------------------------------------------------------------------------- ritmo, medidas, clases
def seconds_per_frame(count, total=None, speed=1.0):
    """Cuánto dura cada cuadro. Pocos cuadros van despacio (hay que leerlos); muchos, fluidos."""
    if total:
        return min(max(float(total) / max(count, 1), 0.04), 10.0)
    base = 1.6 if count <= 4 else 1.0 if count <= 8 else min(max(14.0 / count, 0.1), 0.8)
    return min(max(base / max(speed, 0.05), 0.04), 10.0)


SIZES = {"presentacion": (1920, 1080), "cuadrado": (1080, 1080), "historia": (1080, 1920)}


def parse_size(text):
    """«instagram» → cuadrado, «reels» → historia, lo demás → horizontal 16:9."""
    from .map_style import parse_screen
    n = normalize(str(text or ""))
    found = parse_screen(n)
    if found:
        return found[0]
    return "historia" if re.search(r"\b(?:vertical|portrait|retrato|shorts?|estado de whatsapp)\b", n) else "presentacion"


def boxes(w, h, subtitle=False, title_lines=1):
    """Rectángulos en pixeles de cada bloque del cuadro. Horizontal: columna a la derecha con fecha y simbología;
    cuadrado y vertical: la fecha arriba del mapa y la simbología encima, en la esquina más despejada."""
    u = min(w, h) / 1080.0
    tall = h > w * 1.2
    m = 44 * u
    top = (110 if tall else 34) * u                          # en historias, arriba tapa la interfaz de la red
    bottom = h - (150 if tall else 26) * u
    out = {"u": u, "accent": (m, top, 70 * u, 6 * u), "title": (m, top + 14 * u, w - 2 * m, 60 * u * title_lines)}
    y = out["title"][1] + out["title"][3]
    if subtitle:
        out["subtitle"] = (m, y, w - 2 * m, 36 * u)
        y += 38 * u
    out["source"] = (m, bottom - 24 * u, w - 2 * m, 24 * u)
    out["timeline"] = (m, bottom - 24 * u - 108 * u, w - 2 * m, 98 * u)
    end = out["timeline"][1] - 14 * u
    if w > h * 1.2:
        side = 400 * u
        y += 14 * u
        x = w - m - side
        out["map"] = (m, y, w - 2 * m - side - 32 * u, end - y)
        out["date"] = (x, y - 8 * u, side, 84 * u)
        out["counter"] = (x, y + 80 * u, side, 42 * u)
        out["scale"] = (x, end - 46 * u, side, 46 * u)
        out["legend"] = (x, y + 146 * u, side, end - 62 * u - y - 146 * u)
        out["side"] = True
    else:
        y += 6 * u
        out["date"] = (m, y, (w - 2 * m) * 0.6, 78 * u)
        out["counter"] = (m + (w - 2 * m) * 0.6, y + 30 * u, (w - 2 * m) * 0.4, 40 * u)
        y += 90 * u
        out["map"] = (m, y, w - 2 * m, end - y)
        out["side"] = False
    return out


def pooled_breaks(values, classes=5):
    """Límites iguales para TODOS los años: [mínimo, …, máximo]. Sin esto cada cuadro cambiaría de escala y el color
    dejaría de significar lo mismo."""
    from .lab import round_nice
    vals = sorted(float(v) for v in values if v is not None and math.isfinite(float(v)))
    if not vals:
        return []
    low, high = vals[0], vals[-1]
    if low == high:
        return [low, high]
    if low < 0 < high:                                       # sube y baja: clases simétricas alrededor del cero
        top = max(abs(vals[int(0.02 * (len(vals) - 1))]), abs(vals[int(0.98 * (len(vals) - 1))])) or max(-low, high)
        a, b = float(round_nice(top * 0.2)), float(round_nice(top * 0.6))
        inner = [-b, -a, a, b]
    else:
        zeros = sum(1 for v in vals if v == 0)
        pool = [v for v in vals if v != 0] if zeros > 0.1 * len(vals) else vals      # muchos ceros se comen las clases
        cuts = range(0 if pool is not vals else 1, classes)
        inner = [float(round_nice(pool[int(round(i * (len(pool) - 1) / float(classes)))])) for i in cuts]
        inner = [b for i, b in enumerate(inner) if i == 0 or b != inner[i - 1]]
        if pool is not vals and len(inner) > classes - 1:
            inner = inner[1:]
    out = [low]
    for b in inner:
        if out[-1] < b < high:
            out.append(b)
    return out + [high]


_RAMPS = (
    (r"\b(?:ndvi|evi|savi|ndre|gndvi|vegetacion|verdor|biomasa)\b", ("#A6713D", "#DDBE82", "#F3EFC3", "#8FBF6A", "#1F6B3A")),
    (r"\b(?:ndwi|mndwi|humedad|lluvia|precipita\w*|chirps|rain\w*|agua|nivel|inund\w*)\b",
     ("#F7F3E3", "#C5E1E6", "#7DBAD6", "#3B82B8", "#1B3F7F")),
    (r"\b(?:temp\w*|lst|calor|heat|tmax|tmin|tmed)\b", ("#2F6DA8", "#9CCBE0", "#FBF3C8", "#F2A65A", "#B7312C")),
    (r"\b(?:luces|noctur\w*|viirs|night\w*|dmsp)\b", ("#0B0F1A", "#3B2F5C", "#A8485E", "#F2A24B", "#FFF6C9")))


def raster_ramp(name, default):
    """Colores que dicen qué mide el ráster: verde para vegetación, azul para lluvia, de frío a calor para temperatura."""
    n = normalize(str(name or "")).replace("_", " ")
    n = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", n)
    for rx, colors in _RAMPS:
        if re.search(rx, n):
            return colors
    return tuple(default)


# -------------------------------------------------------------------------------------------------- textos del cuadro
TEXTS = {
    "es": {"total": "%s acumulados", "period": "%s en este periodo", "active": "%s activos", "legend": "Simbología",
           "source": "Fuente: %s", "own": "elaboración propia", "more": "y %d más", "one": "1 en total"},
    "en": {"total": "%s so far", "period": "%s in this period", "active": "%s active", "legend": "Legend",
           "source": "Source: %s", "own": "own work", "more": "and %d more", "one": "1 so far"},
    "pt": {"total": "%s acumulados", "period": "%s neste período", "active": "%s ativos", "legend": "Legenda",
           "source": "Fonte: %s", "own": "elaboração própria", "more": "e mais %d", "one": "1 no total"},
    "fr": {"total": "%s au total", "period": "%s sur cette période", "active": "%s actifs", "legend": "Légende",
           "source": "Source : %s", "own": "élaboration personnelle", "more": "et %d de plus", "one": "1 au total"},
}


def texts(lang):
    return TEXTS.get(lang, TEXTS["es"])


# ------------------------------------------------------------------------------- frases que hablan de cambios en el tiempo
MAKES = (r"(?:gifs?|gifts?|video ?clips?|videos?|mp4|anima(?:r|me|la|las|lo|los|cion|ciones|do|da|dos|das)?|"
          r"time[- ]?lapses?|animations?|animate[ds]?|animating|animacao|animacoes|anime[er]?s?|animees?|"
          r"mapas? tempora(?:l|les|is)|cartes? temporelles?|temporal maps?|serie de tiempo animada)")
STRONG = re.compile(r"\b%s\b" % MAKES)
CHANGE = (r"(?:evoluci\w*|evolu\w*|cambi\w*|crec\w*|aument\w*|disminu\w*|avan[cz]\w*|expan\w*|desarroll\w*|chang\w*|"
           r"evolv\w*|grow\w*|grew|spread\w*|mud(?:ou|ar|anca\w*)|cresc\w*|change\w*|croiss\w*|variaci\w*|varia\w*|"
           r"movi\w*|propag\w*|perd\w*|retroce\w*)")
OVER = (r"(?:(?:en|con|a traves de|a lo largo de|durante|in|over|through|across|com|no|ao longo do|au fil du|dans le)\s*"
         r"(?:el|los|l|the|o|os|del?|le|la)?\s*(?:tiempo|anos|time|years|tempo|temps|meses|months)|(?:de|del)\s+(?:tiempo|los anos)|"
         r"ano (?:con|tras|a|por) ano|mes (?:con|tras|a|por) mes|dia (?:con|tras|a|por) dia|year (?:by|after|over) year|"
         r"month by month|day by day|annee (?:par|apres) annee|por ano|cada ano|temporal(?:mente)?|historic\w*)")
SOFT = re.compile(r"\b%s\b.*\b%s\b|\b%s\b.*\b%s\b" % (CHANGE, OVER, OVER, CHANGE))
_YEARS = re.compile(r"\b(?:1[5-9]|20)\d\d\b")
_CHANGES = re.compile(r"\b%s\b" % CHANGE)


def over_time(n):
    """¿La petición (normalizada) puede ser una animación? Para que el modelo vea los parámetros de la herramienta."""
    return bool(STRONG.search(n) or SOFT.search(n) or (_CHANGES.search(n) and _YEARS.search(n)))
