"""Censo de Población y Vivienda de INEGI por municipio, localidad, AGEB urbana o manzana (B3). Puro, sin QGIS.

Los resultados del Censo vienen en dos archivos por estado (datos abiertos, CSV dentro de un ZIP):
- ITER (principales resultados por localidad): una fila por localidad, con los totales del municipio (LOC=0000) y
  del estado (MUN=000). Sirve para municipios y localidades.
- AGEB y manzana urbana: una fila por manzana, con los totales de cada AGEB urbana (MZA=000). Sirve para AGEB y
  manzanas.
Owen baja el del nivel pedido, lo guarda en `<descargas>/INEGI_Censo/<censo>/<CVE>_<Estado>/` con un LEEME, saca las
variables pedidas y las une por CVEGEO a la capa del Marco Geoestadístico (tools/censo_tools.py).

Valores: «*» = confidencial (pocos habitantes) y «N/D» = no disponible → vacío.
El Censo más reciente con datos por AGEB es el de 2020 (las encuestas intercensales no publican AGEB). `CENSUSES`
deja lista la entrada para el siguiente censo: Owen prueba primero el más nuevo.
"""

import csv
import io
import os
import re
import zipfile

from . import marco
from .text import normalize

FOLDER = "INEGI_Censo"
README = "LEEME_Owen.txt"

# Del más nuevo al más viejo. {cve} = clave del estado.
CENSUSES = [
    {"id": "cpv2020", "title": "Censo de Población y Vivienda 2020", "year": 2020,
     "iter": "https://www.inegi.org.mx/contenidos/programas/ccpv/2020/datosabiertos/iter/iter_{cve}_cpv2020_csv.zip",
     "ageb": "https://www.inegi.org.mx/contenidos/programas/ccpv/2020/datosabiertos/ageb_manzana/"
             "ageb_mza_urbana_{cve}_cpv2020_csv.zip",
     "page": "https://www.inegi.org.mx/programas/ccpv/2020/#datos_abiertos"},
]

LEVELS = ("municipios", "localidades", "ageb", "manzanas")
FILE_OF = {"municipios": "iter", "localidades": "iter", "ageb": "ageb", "manzanas": "ageb"}

# Variables con nombre para el usuario (alias en es/en/pt/fr sin acentos) → columna del Censo
VARIABLES = [
    ("POBTOT", "Población total", ["poblacion", "poblacion total", "habitantes", "population", "populacao"]),
    ("POBFEM", "Mujeres", ["mujeres", "poblacion femenina", "women", "female", "mulheres", "femmes"]),
    ("POBMAS", "Hombres", ["hombres", "poblacion masculina", "men", "male", "homens", "hommes"]),
    ("POB0_14", "Población de 0 a 14 años", ["ninos", "0 a 14", "infantil", "children", "criancas", "enfants"]),
    ("POB15_64", "Población de 15 a 64 años", ["15 a 64", "edad laboral", "working age"]),
    ("POB65_MAS", "Población de 65 años y más", ["65 y mas", "adultos mayores", "tercera edad", "elderly", "idosos",
                                                 "personnes agees", "65 anos"]),
    ("P3YM_HLI", "Hablantes de lengua indígena (3 años y más)", ["indigena", "lengua indigena", "hablantes",
                                                                  "indigenous", "indigenas", "autochtones"]),
    ("POB_AFRO", "Población afromexicana", ["afromexicana", "afro", "afrodescendiente", "afrodescendant"]),
    ("PCON_DISC", "Población con discapacidad", ["discapacidad", "disability", "deficiencia", "handicap"]),
    ("P15YM_AN", "Analfabetas (15 años y más)", ["analfabetas", "analfabetismo", "illiterate", "illiteracy",
                                                 "analfabetos", "analphabetes"]),
    ("GRAPROES", "Grado promedio de escolaridad", ["escolaridad", "educacion", "schooling", "education",
                                                   "escolaridade", "scolarite"]),
    ("PEA", "Población económicamente activa", ["pea", "economicamente activa", "workforce", "labor force"]),
    ("PDESOCUP", "Población desocupada", ["desocupados", "desempleo", "desocupada", "unemployed",
                                          "unemployment", "desempregados", "chomage"]),
    ("PSINDER", "Sin afiliación a servicios de salud", ["sin servicios de salud", "sin seguro", "sin derechohabiencia",
                                                        "without health", "sem saude"]),
    ("PDER_SS", "Con afiliación a servicios de salud", ["con servicios de salud", "derechohabiencia",
                                                        "health insurance", "seguro social"]),
    ("TOTHOG", "Hogares", ["hogares", "households", "domicilios", "menages"]),
    ("VIVTOT", "Viviendas", ["viviendas", "vivienda", "housing", "dwellings", "domicilios", "logements"]),
    ("TVIVPARHAB", "Viviendas particulares habitadas", ["viviendas habitadas", "habitadas", "inhabited"]),
    ("VIVPAR_DES", "Viviendas deshabitadas", ["deshabitadas", "vacias", "empty houses", "vacant"]),
    ("PROM_OCUP", "Promedio de ocupantes por vivienda", ["ocupantes", "hacinamiento", "occupants", "overcrowding"]),
    ("VPH_PISOTI", "Viviendas con piso de tierra", ["piso de tierra", "dirt floor", "chao de terra"]),
    ("VPH_S_ELEC", "Viviendas sin electricidad", ["sin luz", "sin electricidad", "electricidad", "without electricity",
                                                  "sem eletricidade"]),
    ("VPH_AGUAFV", "Viviendas sin agua entubada", ["sin agua", "agua entubada", "without water", "sem agua"]),
    ("VPH_NODREN", "Viviendas sin drenaje", ["sin drenaje", "drenaje", "without sewage", "sem esgoto"]),
    ("VPH_INTER", "Viviendas con internet", ["internet"]),
    ("VPH_PC", "Viviendas con computadora", ["computadora", "computer", "computador", "ordinateur"]),
    ("VPH_AUTOM", "Viviendas con automóvil", ["automovil", "auto", "coche", "carro", "car", "voiture"]),
    ("VPH_CEL", "Viviendas con celular", ["celular", "telefono celular", "cell phone", "mobile"]),
]
DEFAULT = ["POBTOT", "POBFEM", "POBMAS", "POB0_14", "POB65_MAS", "GRAPROES", "VIVTOT", "TVIVPARHAB", "PROM_OCUP",
           "VPH_INTER", "VPH_S_ELEC", "VPH_AGUAFV"]
FLOATS = {"GRAPROES", "PROM_OCUP", "REL_H_M", "PROM_HNV", "PRO_OCUP_C"}
LABEL = {c: name for c, name, _w in VARIABLES}


class CensoError(Exception):
    pass


def variables_in(text):
    """Columnas del Censo que nombra la frase («población indígena», «viviendas sin agua», «POBTOT»)."""
    n = " " + normalize(text or "") + " "
    found = []
    for col, _name, words in VARIABLES:
        if re.search(r"\b%s\b" % re.escape(col.lower()), n):
            found.append((n.find(col.lower()), col))
            continue
        for w in sorted(words, key=len, reverse=True):
            m = re.search(r"\b%s\b" % re.escape(w), n)
            if m:
                found.append((m.start(), col))
                break
    found.sort()
    out = []
    for _p, col in found:
        if col not in out:
            out.append(col)
    # «población» sola dentro de «población indígena/afromexicana…» no es POBTOT
    if "POBTOT" in out and len(out) > 1 and not re.search(r"\bpoblacion total\b|\bhabitantes\b|\btotal\b", n):
        if any(c in out for c in ("P3YM_HLI", "POB_AFRO", "PCON_DISC", "PEA", "PDESOCUP", "POBFEM", "POBMAS",
                                  "POB0_14", "POB15_64", "POB65_MAS")):
            out.remove("POBTOT")
    # «viviendas sin agua» es VPH_AGUAFV, no también el total de viviendas
    if "VIVTOT" in out and any(c.startswith("VPH_") or c in ("VIVPAR_DES", "TVIVPARHAB", "PROM_OCUP") for c in out) \
            and not re.search(r"\btotal de viviendas\b|\bviviendas totales\b|\bvivtot\b", n):
        out.remove("VIVTOT")
    return out


def resolve_variables(values):
    """Lista de alias o columnas → columnas válidas (las desconocidas se reportan aparte)."""
    if not values:
        return list(DEFAULT), []
    if isinstance(values, str):
        values = [values]
    cols, unknown = [], []
    for v in values:
        s = str(v).strip()
        if not s:
            continue
        if re.fullmatch(r"[A-Z0-9_]{3,12}", s):
            got = [s]
        else:
            got = variables_in(s)
        if not got:
            unknown.append(s)
        cols += [c for c in got if c not in cols]
    if "POBTOT" not in cols:
        cols.insert(0, "POBTOT")       # siempre: sirve para la densidad y para ver dónde faltan datos
    return cols, unknown


def level_of(text):
    n = normalize(text or "")
    if re.search(r"\bmanzanas?\b|\bblocks?\b|\bquarteiroes\b|\bilots\b", n):
        return "manzanas"
    if re.search(r"\bagebs?\b|\bareas? geoestadisticas? basicas?\b", n):
        return "ageb"
    if re.search(r"\blocalidad(?:es)?\b|\blocalities\b|\bpoblados\b|\blocalites\b", n):
        return "localidades"
    if re.search(r"\bmunicipios?\b|\bmunicipalit\w*|\bmunicipal\b|\balcaldias?\b|\bmunicipes\b|\bcommunes?\b", n):
        return "municipios"
    return None


def url_for(census, level, cve):
    return census[FILE_OF[level]].format(cve=str(cve).zfill(2))


def folder_for(root, census, cve):
    st = marco.state(cve)
    return os.path.join(root, FOLDER, census["id"], st["slug"] if st else str(cve))


def zip_path(root, census, level, cve):
    return os.path.join(folder_for(root, census, cve), os.path.basename(url_for(census, level, cve)))


def _number(value, col):
    v = (value or "").strip()
    if v in ("", "*", "N/D", "N/A", "ND"):
        return None
    try:
        return float(v) if col in FLOATS or "." in v else int(v)
    except ValueError:
        return None


def cvegeo(row, level):
    """Clave geoestadística de la fila (5, 9, 13 o 16 caracteres) o None si la fila no es de ese nivel."""
    ent, mun, loc = row.get("ENTIDAD", ""), row.get("MUN", ""), row.get("LOC", "")
    ageb, mza = row.get("AGEB", ""), row.get("MZA", "")
    if mun in ("", "000"):
        return None
    if level == "municipios":
        return ent + mun if loc == "0000" and not ageb else None
    if level == "localidades":
        return ent + mun + loc if loc not in ("0000", "9998", "9999") and not ageb else None
    if level == "ageb":
        return ent + mun + loc + ageb if ageb and ageb != "0000" and mza == "000" else None
    if level == "manzanas":
        return ent + mun + loc + ageb + mza if ageb and ageb != "0000" and mza not in ("", "000") else None
    return None


def read_table(path_or_bytes, level, columns):
    """{cvegeo: {col: valor, "NOMBRE": …}} del CSV del Censo dentro del ZIP (ruta o bytes)."""
    if isinstance(path_or_bytes, (bytes, bytearray)):
        z = zipfile.ZipFile(io.BytesIO(path_or_bytes))
    else:
        z = zipfile.ZipFile(path_or_bytes)
    with z:
        names = [n for n in z.namelist() if n.lower().endswith(".csv") and "conjunto_de_datos" in n.lower()]
        if not names:
            raise CensoError("El ZIP del Censo no trae la tabla de datos (conjunto_de_datos/*.csv).")
        raw = z.read(names[0])
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in columns if c not in (reader.fieldnames or [])]
    out = {}
    for row in reader:
        key = cvegeo(row, level)
        if not key:
            continue
        rec = {c: _number(row.get(c), c) for c in columns if c not in missing}
        rec["NOMBRE"] = row.get("NOM_LOC") if level in ("localidades",) else row.get("NOM_MUN")
        out[key] = rec
    return out, missing


def readme_text(census, cve, level, url, folder):
    st = marco.state(cve)
    return "\n".join([
        "Datos del %s de INEGI — %s" % (census["title"], st["name"] if st else cve),
        "",
        "Nivel: %s. Archivo original: %s" % (level, url),
        "Página: %s" % census["page"],
        "Valores «*» (confidenciales) y «N/D» quedan vacíos en las capas de Owen.",
        "Se unen al Marco Geoestadístico por CVEGEO (clave geoestadística).",
        "Carpeta: %s" % folder,
        "censo: %s" % census["id"],
        "cve: %s" % str(cve).zfill(2),
        "",
        "Fuente: INEGI. %s. Datos abiertos." % census["title"],
    ])


def downloaded(root):
    """[{cve, name, census, folder, levels}] de lo que ya está en la carpeta."""
    base = os.path.join(root or "", FOLDER)
    out = []
    if not os.path.isdir(base):
        return out
    for cid in sorted(os.listdir(base)):
        cpath = os.path.join(base, cid)
        if not os.path.isdir(cpath):
            continue
        for st in sorted(os.listdir(cpath)):
            folder = os.path.join(cpath, st)
            if not os.path.isdir(folder):
                continue
            files = os.listdir(folder)
            levels = []
            if any(f.startswith("iter_") and f.endswith(".zip") for f in files):
                levels += ["municipios", "localidades"]
            if any(f.startswith("ageb_mza_urbana_") and f.endswith(".zip") for f in files):
                levels += ["ageb", "manzanas"]
            if not levels:
                continue
            cve = st[:2]
            out.append({"cve": cve, "name": (marco.state(cve) or {"short": st})["short"], "census": cid,
                        "folder": folder, "levels": levels})
    return out


def layer_name(level, state_short, census, column=None):
    what = {"municipios": "por municipio", "localidades": "por localidad", "ageb": "por AGEB",
            "manzanas": "por manzana"}[level]
    return "Censo %d %s, %s" % (census["year"], what, state_short)


def context_line(items):
    if not items:
        return ""
    return "Censo de INEGI descargado (usa download_census): " + ", ".join(
        "%s (%s)" % (d["name"], ", ".join(d["levels"])) for d in items)


# ------------------------------------------------------------------ porcentajes (nunca mapear conteos crudos)
# columna → denominador. Si el Censo no trae el denominador en ese archivo, no se calcula el porcentaje.
_DENOM = {"POBFEM": "POBTOT", "POBMAS": "POBTOT", "POB0_14": "POBTOT", "POB15_64": "POBTOT", "POB65_MAS": "POBTOT",
          "P3YM_HLI": "P_3YMAS", "POB_AFRO": "POBTOT", "PCON_DISC": "POBTOT", "P15YM_AN": "P_15YMAS",
          "PEA": "P_12YMAS", "PDESOCUP": "PEA", "PSINDER": "POBTOT", "PDER_SS": "POBTOT", "VIVPAR_DES": "VIVTOT"}


def denominator(col):
    if col.startswith("VPH_"):
        return "TVIVPARHAB"
    return _DENOM.get(col)


def helpers(cols):
    """Columnas extra que hay que leer para los porcentajes (no se piden al usuario)."""
    out = []
    for c in cols:
        d = denominator(c)
        if d and d not in cols and d not in out:
            out.append(d)
    return out


def percent(rec, col):
    d = denominator(col)
    num, den = rec.get(col), rec.get(d) if d else None
    if num is None or not den:
        return None
    return round(100.0 * num / den, 2)


def style_field(cols, polygons=True):
    """Campo para el mapa de coropletas: el % de la primera variable pedida; población → densidad."""
    for c in cols:
        if c == "POBTOT":
            continue
        return ("PCT_" + c) if denominator(c) else c
    return "DENS" if polygons else "POBTOT"


KEY_LEN = {"municipios": 5, "localidades": 9, "ageb": 13, "manzanas": 16}
MARCO_LEVELS = {"municipios": ["municipios"], "localidades": ["localidades", "rurales"], "ageb": ["ageb"],
                "manzanas": ["manzanas"]}
