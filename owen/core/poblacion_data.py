"""Datos nacionales del Censo para los mapas de población (2.39.1). Puro, sin QGIS (la geometría usa OGR aparte).

Owen NO trae los datos dentro: los baja de INEGI la primera vez que hacen falta y los guarda en
`<descargas>/INEGI_Censo/nacional/` (pedido de Chuy, 17-dic-2026: «que la descargue y lo haga»):

- ITER 2020 nacional (36 MB): una fila por localidad con los totales de municipio, estado y país. De ahí salen las
  tablas `entidades.csv`, `municipios.csv` (todas las variables del Censo que Owen conoce, más grupos quinquenales
  por sexo) y `localidades_urbanas.csv` (2 500 habitantes y más, con coordenadas).
- ITER 2010 por estado (32 archivos chicos, sólo si se pide el crecimiento): población de estados y municipios.
- Saldo migratorio: tabulado de INEGI «Población de 5 y más años inmigrante, emigrante y saldo neto migratorio por
  entidad federativa» por su API PxWeb (GET `tabquery?pxq=…` y POST `datatable` con esa consulta).
- Contornos: Marco Geoestadístico del Censo 2020 integrado (245 MB, una sola vez): `00ent` y `00mun`.
"""

import csv
import io
import json
import os
import re
import struct
import zipfile

from . import censo

FOLDER = os.path.join("INEGI_Censo", "nacional")
README = "LEEME_Owen.txt"
SITE = "https://www.inegi.org.mx"
ITER2020 = SITE + "/contenidos/programas/ccpv/2020/datosabiertos/iter/iter_00_cpv2020_csv.zip"
ITER2010 = SITE + "/contenidos/programas/ccpv/iter/zip/iter2010/iter_%02ddbf10.zip"
MARCO2020 = (SITE + "/contenidos/productos/prod_serv/contenidos/espanol/bvinegi/productos/geografia/marcogeo/"
             "889463807469/mg_2020_integrado.zip")
MARCO2020_MB = 246
PXWEB = SITE + "/app/tabulados/pxwebapi/api"
MIGRATION_PXQ = "Migracion_Migracion_02_e6c2bedd-a5b0-49ad-b74a-0d2101d90f3e"

AGES = ["0A4", "5A9", "10A14", "15A19", "20A24", "25A29", "30A34", "35A39", "40A44", "45A49", "50A54", "55A59",
        "60A64", "65A69", "70A74", "75A79", "80A84", "85YMAS"]
PYR = ["P_%s_%s" % (g, s) for g in AGES for s in ("M", "F")]
EXTRA = ["POBTOT", "POBFEM", "POBMAS", "P_3YMAS", "P_5YMAS", "P_12YMAS", "P_15YMAS", "P3YM_HLI", "POB_AFRO", "PEA",
         "POCUPADA", "PDESOCUP", "PRESOE15", "PNACOE", "REL_H_M", "TVIVPARHAB", "VIVTOT"]


def columns():
    """Columnas que se guardan: las de los mapas + todas las variables del Censo que Owen entiende + denominadores."""
    out = []
    for c in EXTRA + [c for c, _n, _w in censo.VARIABLES] + [d for d in (censo.denominator(c) for c, _n, _w in
                                                                         censo.VARIABLES) if d]:
        if c not in out:
            out.append(c)
    return out


def folder(root):
    return os.path.join(root, FOLDER)


def paths(root):
    base = folder(root)
    return {"iter2020": os.path.join(base, "iter_00_cpv2020_csv.zip"),
            "iter2010": os.path.join(base, "iter2010"),
            "marco": os.path.join(base, "mg_2020_integrado.zip"),
            "estados": os.path.join(base, "entidades.csv"),
            "municipios": os.path.join(base, "municipios.csv"),
            "localidades": os.path.join(base, "localidades_urbanas.csv"),
            "pob2010": os.path.join(base, "poblacion_2010.csv"),
            "migracion": os.path.join(base, "migracion_2020.csv"),
            "contornos": os.path.join(base, "contornos_2020.gpkg")}


# ------------------------------------------------------------------ lectura
def num(v):
    v = (v or "").strip()
    if v in ("", "*", "N/D", "ND"):
        return None
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return None


def dms(text):
    """«99°05'33.441" W» → −99.0926 (grados decimales; oeste y sur negativos)."""
    m = re.match(r"\s*(\d+)\D+(\d+)\D+([\d.]+)", text or "")
    if not m:
        return None
    d = int(m.group(1)) + int(m.group(2)) / 60.0 + float(m.group(3)) / 3600.0
    return round(-d if re.search(r"[WOS]\s*$", (text or "").strip()) else d, 6)


def _csv_rows(zpath):
    with zipfile.ZipFile(zpath) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".csv") and "conjunto_de_datos" in n.lower()]
        if not names:
            raise ValueError("El ZIP del Censo no trae la tabla (conjunto_de_datos/*.csv).")
        with z.open(names[0]) as fh:
            text = io.TextIOWrapper(fh, encoding="utf-8-sig", newline="")
            for row in csv.DictReader(text):
                yield row


def read_2020(zpath):
    """(estados, municipios, localidades urbanas) del ITER nacional. Estados incluye «00» = país."""
    cols = columns()
    states, muns, locs = {}, {}, {}
    for row in _csv_rows(zpath):
        ent, mun, loc = row["ENTIDAD"].zfill(2), row["MUN"].zfill(3), row["LOC"].zfill(4)
        if loc == "0000":
            key = ent if mun == "000" else ent + mun
            rec = {"CVEGEO": key, "NOMBRE": (row.get("NOM_ENT") if mun == "000" else row.get("NOM_MUN") or "").strip()}
            if ent == "00":
                rec["NOMBRE"] = "Estados Unidos Mexicanos"
            if mun != "000":
                rec["ENTIDAD"] = (row.get("NOM_ENT") or "").strip()
            rec.update({c: num(row.get(c)) for c in cols + PYR})
            (states if mun == "000" else muns)[key] = rec
        elif loc not in ("9998", "9999") and mun != "000":
            pob = num(row.get("POBTOT"))
            if pob and pob >= 2500:
                locs[ent + mun + loc] = {"CVEGEO": ent + mun + loc, "NOMBRE": (row.get("NOM_LOC") or "").strip(),
                                         "MUNICIPIO": (row.get("NOM_MUN") or "").strip(),
                                         "ENTIDAD": (row.get("NOM_ENT") or "").strip(), "POBTOT": pob,
                                         "LON": dms(row.get("LONGITUD")), "LAT": dms(row.get("LATITUD"))}
    for key, rec in locs.items():
        for k, tab in ((key[:2], states), (key[:5], muns)):
            if k in tab:
                tab[k]["POB_URB"] = (tab[k].get("POB_URB") or 0) + rec["POBTOT"]
    if "00" in states:
        states["00"]["POB_URB"] = sum(r["POBTOT"] for r in locs.values())
    return states, muns, locs


def dbf_rows(raw):
    """Lector mínimo de DBF (dBase III) → dicts de texto (el ITER 2010 viene en DBF)."""
    nrec, hlen, rlen = struct.unpack("<IHH", raw[4:12])
    fields, pos = [], 32
    while raw[pos] != 0x0D:
        name = raw[pos:pos + 11].split(b"\0")[0].decode("latin-1").strip().upper()
        fields.append((name, raw[pos + 16]))
        pos += 32
    for i in range(nrec):
        rec = raw[hlen + i * rlen:hlen + (i + 1) * rlen]
        if rec[:1] == b"*":
            continue
        p, row = 1, {}
        for name, flen in fields:
            row[name] = rec[p:p + flen].decode("latin-1").strip()
            p += flen
        yield row


def read_2010(zpath):
    """{CVEGEO: población 2010} de estado y municipios de un ZIP del ITER 2010."""
    out = {}
    with zipfile.ZipFile(zpath) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".dbf")]
        if not names:
            raise ValueError("El ZIP del ITER 2010 no trae el DBF.")
        for row in dbf_rows(z.read(names[0])):
            if row.get("LOC", "").zfill(4) != "0000":
                continue
            ent, mun = row.get("ENTIDAD", "").zfill(2), row.get("MUN", "").zfill(3)
            out[ent if mun == "000" else ent + mun] = num(row.get("POBTOT"))
    return out


def migration_query():
    return PXWEB + "/tabquery?pxq=" + MIGRATION_PXQ


def parse_migration(datatable):
    """Respuesta de `datatable` (JSON) → {CVE: {INMIG, EMIG, SALDO}} del último censo (2020)."""
    d = json.loads(datatable) if isinstance(datatable, (str, bytes)) else datatable
    heading = d["heading"]
    if isinstance(heading, str):
        raise ValueError("Formato inesperado del tabulado de migración.")
    periods = heading[0]["label"]
    kinds = [normalize_label(k) for k in heading[1]["label"]]
    stub = d["stub"][0]["label"]
    width = len(periods) * len(kinds)
    vals = []
    for x in d["data"]:
        v = str(x).split("|")[0].replace(",", "").strip()
        vals.append(int(v) if re.fullmatch(r"-?\d+", v) else None)
    last = len(periods) - 1
    out = {}
    for i, name in enumerate(stub):
        row = vals[i * width:(i + 1) * width]
        cells = dict(zip(kinds, row[last * len(kinds):(last + 1) * len(kinds)]))
        out["%02d" % i] = {"INMIG": cells.get("inmigrante"), "EMIG": cells.get("emigrante"),
                           "SALDO": cells.get("saldo neto"), "NOMBRE": name}
    out["_year"] = periods[last]
    return out


def normalize_label(text):
    from .text import normalize
    return normalize(text).strip()


# ------------------------------------------------------------------ CSV
def write_csv(path, rows, cols):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in rows:
            w.writerow(["" if r.get(c) is None else r.get(c) for c in cols])
    os.replace(tmp, path)


def write_tables(root, states, muns, locs):
    p = paths(root)
    cols = ["CVEGEO", "NOMBRE"] + columns() + ["POB_URB"]
    write_csv(p["estados"], [states[k] for k in sorted(states)], cols + PYR)
    write_csv(p["municipios"], [muns[k] for k in sorted(muns)], ["CVEGEO", "NOMBRE", "ENTIDAD"] + cols[2:] + PYR)
    write_csv(p["localidades"], [locs[k] for k in sorted(locs)],
              ["CVEGEO", "NOMBRE", "MUNICIPIO", "ENTIDAD", "POBTOT", "LON", "LAT"])


def readme_text(root):
    return "\n".join([
        "Datos nacionales del Censo que Owen bajó de INEGI para los mapas de población.",
        "",
        "- ITER 2020 nacional: %s" % ITER2020,
        "- ITER 2010 por estado (sólo para el crecimiento): %s" % (ITER2010 % 1).replace("01dbf", "NNdbf"),
        "- Saldo migratorio 2015-2020: tabulado de INEGI (Migración 02) por su API, %s" % migration_query(),
        "- Contornos: Marco Geoestadístico del Censo 2020 (integrado): %s" % MARCO2020,
        "",
        "Las tablas *.csv se arman de esos archivos; se pueden borrar y Owen las vuelve a armar.",
        "Carpeta: %s" % folder(root),
        "",
        "Fuente: INEGI. Censo de Población y Vivienda 2010 y 2020. Marco Geoestadístico 2020.",
    ])
