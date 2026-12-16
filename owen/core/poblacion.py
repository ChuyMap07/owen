"""Mapas de población de México con el Censo 2020 (y 2010 para el crecimiento). Puro, sin QGIS.

Pedido de Chuy (16-dic-2026): los mapas de un atlas escolar de población, de todo el país:
- población absoluta y relativa (estatal): habitantes (círculos proporcionales) y densidad (hab/km², coropletas);
- crecimiento 2010-2020 (estatal): tasa de crecimiento media anual entre las fechas de los dos censos;
- pirámide de población 2020 (nacional o de un estado): grupos quinquenales por sexo;
- población urbana 2020 (localidad): localidades de 2 500 habitantes y más, con el % urbano de cada estado de fondo;
- hablantes de lengua indígena (municipal), población afromexicana (municipal);
- saldo neto migratorio 2015-2020 (estatal): inmigrantes − emigrantes de 5 años y más;
- población económicamente activa (estatal): tasa de participación (PEA / población de 12 años y más).

Los datos van DENTRO del complemento (`resources/censo_mx/`): las tablas nacionales del Censo ya recortadas a lo que
usan estos mapas y los contornos simplificados de estados y municipios del Marco Geoestadístico. Así el mapa sale sin
Internet y en segundos (la tabla nacional del ITER pesa cientos de MB). Las tablas se arman con
`scripts/build_poblacion_mx.py` a partir de los archivos oficiales de INEGI.
"""

import csv
import math
import os
import re
from datetime import date

from .text import normalize

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "resources", "censo_mx")
FILES = {"estados": "entidades.csv", "municipios": "municipios.csv", "localidades": "localidades_urbanas.csv"}
GEOMETRY = "mexico_contornos.gpkg"     # capas «estados» y «municipios» (EPSG:6372, CVEGEO, AREA_KM2)

# Fechas de referencia de los censos (INEGI): 12 de junio de 2010 y 15 de marzo de 2020.
CENSUS_DATES = {2010: date(2010, 6, 12), 2020: date(2020, 3, 15)}
URBAN_MIN = 2500            # INEGI: localidad urbana = 2 500 habitantes y más

SOURCE = "INEGI. Censo de Población y Vivienda 2020"
SOURCE_2010 = "INEGI. Censo de Población y Vivienda 2010 y 2020"
SOURCE_MIG = ("INEGI. Censo de Población y Vivienda 2020, población de 5 años y más inmigrante, emigrante y saldo "
              "neto migratorio por entidad federativa")

AGES = ["0A4", "5A9", "10A14", "15A19", "20A24", "25A29", "30A34", "35A39", "40A44", "45A49", "50A54", "55A59",
        "60A64", "65A69", "70A74", "75A79", "80A84", "85YMAS"]


def age_label(group):
    return "85 y más" if group == "85YMAS" else group.replace("A", "-")


# tema → cómo se calcula y se dibuja. «field» = campo del mapa; «kind»: coropleta, divergente, circulos, puntos.
TOPICS = {
    "poblacion": {
        "title": "Población absoluta y relativa, %(year)s", "level": "estados", "levels": ["estados", "municipios"],
        "field": "DENS", "kind": "coropleta", "ramp": "YlOrRd", "circles": "POBTOT",
        "label": "Densidad de población (hab/km²)",
        "words": ["poblacion absoluta", "poblacion relativa", "densidad de poblacion", "densidad poblacional",
                  "habitantes", "numero de habitantes", "poblacion total", "cuanta gente", "population density",
                  "densidade populacional", "densite de population", "absolute population"],
    },
    "crecimiento": {
        "title": "Crecimiento de la población, 2010-2020", "level": "estados", "levels": ["estados", "municipios"],
        "field": "TCMA", "kind": "divergente", "ramp": "RdBu", "label": "Tasa de crecimiento media anual (%)",
        "words": ["crecimiento de la poblacion", "crecimiento poblacional", "crecimiento demografico", "tasa de crecimiento",
                  "crecio la poblacion", "crecimiento 2010", "population growth", "crescimento populacional",
                  "croissance de la population", "croissance demographique"],
    },
    "piramide": {
        "title": "Pirámide de población, %(year)s", "level": "nacional", "levels": ["nacional", "estados"],
        "kind": "piramide", "label": "Grupos quinquenales de edad por sexo",
        "words": ["piramide de poblacion", "piramide poblacional", "piramide de edades", "piramide", "population pyramid",
                  "age pyramid", "piramide etaria", "pyramide des ages"],
    },
    "urbana": {
        "title": "Población urbana, %(year)s", "level": "localidades", "levels": ["localidades", "estados"],
        "field": "PCT_URB", "kind": "puntos", "ramp": "Blues", "label": "% de población urbana",
        "words": ["poblacion urbana", "urbana", "localidades urbanas", "urbanizacion", "urban population",
                  "populacao urbana", "population urbaine"],
    },
    "indigena": {
        "title": "Población hablante de lengua indígena, %(year)s", "level": "municipios",
        "levels": ["municipios", "estados"], "field": "PCT_HLI", "kind": "coropleta", "ramp": "YlOrBr",
        "label": "% de hablantes de lengua indígena (3 años y más)",
        "words": ["lengua indigena", "hablantes de lengua indigena", "hablante de lengua indigena", "indigena",
                  "indigenas", "pueblos indigenas", "indigenous", "indigenous language", "lingua indigena",
                  "langue autochtone", "langues autochtones"],
    },
    "afro": {
        "title": "Población afromexicana, %(year)s", "level": "municipios", "levels": ["municipios", "estados"],
        "field": "PCT_AFRO", "kind": "coropleta", "ramp": "PuRd", "label": "% de población afromexicana o afrodescendiente",
        "words": ["afromexicana", "afromexicanos", "afromexicano", "afrodescendiente", "afrodescendientes", "afro",
                  "afro mexican", "afro-mexican", "afrodescendant", "afrodescendentes"],
    },
    "migracion": {
        "title": "Saldo neto migratorio, 2015-2020", "level": "estados", "levels": ["estados"],
        "field": "SALDO_PCT", "kind": "divergente", "ramp": "RdBu",
        "label": "Saldo neto migratorio (% de la población de 5 años y más)",
        "words": ["saldo neto migratorio", "saldo migratorio", "migracion neta", "migracion interna", "migracion",
                  "migratorio", "inmigrantes", "emigrantes", "net migration", "migration", "saldo migratorio",
                  "solde migratoire"],
    },
    "pea": {
        "title": "Población Económicamente Activa, %(year)s", "level": "estados", "levels": ["estados", "municipios"],
        "field": "PCT_PEA", "kind": "coropleta", "ramp": "Greens",
        "label": "Tasa de participación económica (% de 12 años y más)",
        "words": ["poblacion economicamente activa", "economicamente activa", "pea", "tasa de participacion",
                  "fuerza de trabajo", "fuerza laboral", "labor force", "economically active", "populacao economicamente ativa",
                  "population active"],
    },
}
ORDER = ["piramide", "migracion", "crecimiento", "afro", "indigena", "pea", "urbana", "poblacion"]

LEVEL_WORDS = [
    ("localidades", r"\blocalidad(?:es)?\b|\blocalities\b|\blocalites\b|\bciudades\b|\bpuntos\b"),
    ("municipios", r"\bmunicip\w*|\balcaldias?\b|\bcommunes?\b|\bmunicipal\b"),
    ("estados", r"\bestados?\b|\bestatal\b|\bentidad(?:es)?\b|\bentidades federativas\b|\bstates?\b|\betats?\b|"
                r"\bstate level\b"),
    ("nacional", r"\bnacional\b|\bpais\b|\bnational\b|\bcountry\b"),
]


def topic_of(text):
    """Tema de mapa de población que nombra el texto, o None."""
    n = " %s " % normalize(text or "")
    best, size = None, 0
    for key in ORDER:
        for w in TOPICS[key]["words"]:
            if re.search(r"\b%s\b" % re.escape(w), n) and len(w) > size:
                best, size = key, len(w)
    return best


def level_in(text, topic=None):
    n = normalize(text or "")
    for lv, rx in LEVEL_WORDS:
        if re.search(rx, n):
            if topic and lv not in TOPICS[topic]["levels"]:
                continue
            return lv
    return None


def level_for(topic, level=None):
    t = TOPICS[topic]
    if level:
        key = normalize(str(level)).strip()
        for lv, rx in LEVEL_WORDS:
            if key == lv or re.search(rx, key):
                if lv in t["levels"]:
                    return lv
                return t["level"]
    return t["level"]


def title_for(topic, year=2020, place=None):
    t = TOPICS[topic]["title"] % {"year": year}
    return t + (" — " + place if place else "")


# ------------------------------------------------------------------ cálculos
def years_between(a=2010, b=2020):
    return (CENSUS_DATES[b] - CENSUS_DATES[a]).days / 365.25


def growth_rate(p_old, p_new, a=2010, b=2020):
    """Tasa de crecimiento media anual (%), exponencial entre las fechas de los censos (como INEGI)."""
    if not p_old or not p_new or p_old <= 0 or p_new <= 0:
        return None
    return round(100.0 * math.log(float(p_new) / p_old) / years_between(a, b), 2)


def pct(num, den, nd=2):
    if num is None or not den:
        return None
    return round(100.0 * num / den, nd)


def derive(rec, national=None):
    """Campos calculados de una fila (estado o municipio): DENS, PCT_*, TCMA, SALDO_PCT, PCT_NAC."""
    out = dict(rec)
    area = rec.get("AREA_KM2")
    if rec.get("POBTOT") is not None and area:
        out["DENS"] = round(rec["POBTOT"] / float(area), 1)
    out["PCT_HLI"] = pct(rec.get("P3YM_HLI"), rec.get("P_3YMAS"))
    out["PCT_AFRO"] = pct(rec.get("POB_AFRO"), rec.get("POBTOT"))
    out["PCT_PEA"] = pct(rec.get("PEA"), rec.get("P_12YMAS"))
    out["PCT_URB"] = pct(rec.get("POB_URB"), rec.get("POBTOT"))
    out["TCMA"] = growth_rate(rec.get("POB2010"), rec.get("POBTOT"))
    if rec.get("SALDO") is not None:
        out["SALDO_PCT"] = pct(rec.get("SALDO"), rec.get("P_5YMAS"))
    if national and national.get("POBTOT"):
        out["PCT_NAC"] = pct(rec.get("POBTOT"), national["POBTOT"])
    return out


def pyramid(rec):
    """[(grupo, hombres, mujeres)] del más joven al más viejo; None si la fila no trae los grupos."""
    rows = []
    for g in AGES:
        m, f = rec.get("P_%s_M" % g), rec.get("P_%s_F" % g)
        if m is None or f is None:
            return None
        rows.append((g, m, f))
    return rows


def pyramid_summary(rows):
    """Lectura para clase: población por grandes grupos, relación hombres-mujeres, forma de la pirámide."""
    men = sum(r[1] for r in rows)
    women = sum(r[2] for r in rows)
    total = men + women
    young = sum(r[1] + r[2] for r in rows[:3])           # 0-14
    old = sum(r[1] + r[2] for r in rows[13:])            # 65 y más
    work = total - young - old
    base = rows[0][1] + rows[0][2]
    next_ = rows[1][1] + rows[1][2]
    peak = max(range(len(rows)), key=lambda i: rows[i][1] + rows[i][2])
    if base < next_ or peak > 1:
        shape = ("Forma: base que se angosta: nacen menos niños que hace unos años (transición demográfica avanzada); "
                 "el grupo más numeroso es el de %s años." % age_label(rows[peak][0]))
    else:
        shape = "Forma: base ancha: población joven, con más nacimientos que en los grupos siguientes."
    return {
        "total": total, "men": men, "women": women,
        "pct_young": pct(young, total, 1), "pct_work": pct(work, total, 1), "pct_old": pct(old, total, 1),
        "ratio": round(100.0 * men / women, 1) if women else None,
        "dependency": round(100.0 * (young + old) / work, 1) if work else None,
        "shape": shape,
    }


# ------------------------------------------------------------------ tablas
_INT = re.compile(r"^-?\d+$")


def _value(v):
    v = (v or "").strip()
    if v in ("", "*", "N/D", "ND", "NA"):
        return None
    if _INT.match(v):
        return int(v)
    try:
        return float(v)
    except ValueError:
        return v


def read_csv(path):
    """{CVEGEO: {campo: valor}} de una tabla de `resources/censo_mx`."""
    out = {}
    with open(path, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            key = row.get("CVEGEO", "").strip()
            if not key:
                continue
            out[key] = {k: (row[k] if k in ("CVEGEO", "NOMBRE", "MUNICIPIO", "ENTIDAD") else _value(row[k]))
                        for k in row}
    return out


def table(level, folder=None):
    path = os.path.join(folder or DATA, FILES["estados" if level == "nacional" else level])
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    return read_csv(path)


def available(folder=None):
    folder = folder or DATA
    return all(os.path.isfile(os.path.join(folder, f)) for f in FILES.values()) and \
        os.path.isfile(os.path.join(folder, GEOMETRY))


def state_key(text):
    """Clave del estado que nombra el texto (para la pirámide de un estado), o None."""
    from . import marco
    found = [c for c in marco.states_in(text or "") if c != "00"]
    return found[0] if found else None


def legend_note(topic, level):
    t = TOPICS[topic]
    notes = {
        "poblacion": "Colores: densidad (hab/km²); círculos: población total.",
        "crecimiento": "Azul: crece más que el promedio; rojo: crece menos o pierde población. Tasa media anual "
                       "entre el 12 de junio de 2010 y el 15 de marzo de 2020.",
        "urbana": "Puntos: localidades de 2 500 habitantes y más (tamaño según su población); fondo: %% de la "
                  "población de cada estado que vive en ellas.",
        "migracion": "Azul: llegan más personas de las que se van (saldo positivo); rojo: se van más de las que llegan. "
                     "Migración entre estados de la población de 5 años y más (dónde vivía en marzo de 2015).",
        "pea": "Población de 12 años y más que trabaja o busca trabajo, como %% de la población de 12 años y más.",
    }
    return notes.get(topic, t["label"] + ".").replace("%%", "%")
