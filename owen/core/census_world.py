"""Censos agregados. Los polígonos conservan los valores ausentes como nulos."""
import json
import re
from urllib.parse import urlencode
import urllib.request

IBGE = "https://servicodados.ibge.gov.br/api/v3/"
CHILE = "https://services5.arcgis.com/hUyD8u3TeZLKPe4T/arcgis/rest/services/Censo2024_v2/FeatureServer/"
DANE = "https://geoportal.dane.gov.co/mparcgis/rest/services/MGN2018/Serv_Capa"
CREDIT = {"br": "IBGE · Censo 2022 · SIDRA 4714", "cl": "INE Chile · Censo 2024 · CPV24",
          "co": "DANE · MGN integrado con CNPV 2018"}
BR = {"poblacion": 93, "area": 6318, "densidad": 614}
CL = {"poblacion": "n_per", "hombres": "n_hombres", "mujeres": "n_mujeres"}
LEVELS_CL = {"regiones": (3, "COD_REGION"), "comunas": (11, "CUT"), "zonas": (2, "ID_ZONA"),
             "manzanas": (6, "MANZENT")}
LEVELS_CO = {"departamentos": ("Departamentos", "DPTO_CCDGO"), "municipios": ("Municipios", "MPIO_CDPMP"),
             "manzanas": ("Manzana", "COD_DANE_A")}


def _read(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Owen-QGIS/2 (https://github.com/ChuyMap07/owen)"})
    with urllib.request.urlopen(req, timeout=60) as r:  # nosec B310 - orígenes constantes
        raw = r.read(32*1024*1024+1)
    if len(raw) > 32*1024*1024:
        raise ValueError("El servidor entregó demasiados datos. Pide una subdivisión menor.")
    return json.loads(raw)


def _number(value):
    try:
        num = float(value)
        return num if 0 <= num < 1e12 else None
    except (TypeError, ValueError):
        return None


def brazil(level, code, variable, get):
    if variable not in BR:
        raise ValueError("Para Brasil elige población, superficie o densidad.")
    if level == "estados":
        if code:
            raise ValueError("Para el mapa de estados de Brasil omite el código.")
        path, part, loc = "paises/BR", "UF", "N3[all]"
    elif level == "municipios" and re.fullmatch("[0-9]{2}", code):
        path, part, loc = "estados/"+code, "municipio", "N6[N3[%s]]" % code
    else:
        raise ValueError("Indica estados o municipios y el código de dos dígitos del estado de Brasil.")
    params = {"formato": "application/vnd.geo+json", "qualidade": "minima", "intrarregiao": part, "periodo": 2022}
    geo = get(IBGE+"malhas/"+path+"?"+urlencode(params, safe="/+"))
    table = get(IBGE+"agregados/4714/periodos/2022/variaveis/%d?" % BR[variable]+urlencode({"localidades": loc}))
    lookup = {s["localidade"]["id"]: s for s in table[0]["resultados"][0]["series"]}
    for f in geo["features"]:
        key = str(f["properties"]["codarea"])
        row = lookup.get(key)
        f["properties"] = {"codigo": key, "nombre": row["localidade"]["nome"] if row else None,
                           variable: _number(row["serie"].get("2022")) if row else None}
    return geo["features"]


def arc(country, level, code, variable, get):
    if not re.fullmatch(r"(?:[0-9]{2}|[0-9]{4,5})?", code):
        raise ValueError("Usa un código territorial numérico.")
    small = level in ("manzanas", "zonas")
    if small and len(code) < 4:
        raise ValueError("Para zonas o manzanas hace falta el código de comuna o municipio.")
    if country == "cl" and level in LEVELS_CL:
        num, key = LEVELS_CL[level]
        url, fields = CHILE+str(num), CL
        where = ("CUT" if small else "COD_REGION")+"="+str(int(code)) if code else "1=1"
    elif country == "co" and level in LEVELS_CO:
        name, key = LEVELS_CO[level]
        url = DANE+name+"Int_2018/MapServer/0"
        fields = ({"poblacion": "PERSONAS_L,PERSONAS_S", "viviendas": "TVIVIENDA",
                   "hombres": "TP32_1_SEX", "mujeres": "TP32_2_SEX"} if small else
                  {"poblacion": "STPERSON_L,STPERSON_S", "viviendas": "STVIVIENDA",
                   "hombres": "STP32_1_SE", "mujeres": "STP32_2_SE"})
        where = ("MPIO_CDPMP" if small else "DPTO_CCDGO")+"='%s'" % code if code else "1=1"
    else:
        raise ValueError("Ese nivel no está disponible para el país.")
    if variable not in fields:
        raise ValueError("Elige una de estas variables de censo: "+", ".join(fields))
    params = dict(where=where, outFields=key+","+fields[variable], outSR=4326, returnGeometry="true",
                  orderByFields="OBJECTID", f="geojson", resultRecordCount=150)
    if not small:
        params["maxAllowableOffset"] = .0005
    rows = []
    for _ in range(80):
        params["resultOffset"] = len(rows)
        obj = get(url+"/query?"+urlencode(params))
        if "error" in obj:
            raise ValueError("El servicio de censo rechazó la consulta.")
        part = obj["features"]
        if not part:
            break
        for f in part:
            props = f["properties"]
            amounts = [_number(props[name]) for name in fields[variable].split(",")]
            f["properties"] = {"codigo": str(props[key]), variable: None if None in amounts else sum(amounts)}
            if f.get("geometry"):
                rows.append(f)
            else:
                raise ValueError("El servicio devolvió una entidad sin geometría.")
        if not obj.get("exceededTransferLimit") and len(part) < 150:
            break
    else:
        raise ValueError("La consulta supera 12 000 polígonos. Reduce la zona.")
    return rows


def download(country, level, code="", variable="poblacion", get=_read):
    rows = (brazil(level, code or "", variable, get) if country == "br"
            else arc(country, level, code or "", variable, get))
    if not rows or not any(f["properties"][variable] is not None for f in rows):
        raise ValueError("No encontré valores para el código y nivel indicados.")
    if len(set(f["properties"]["codigo"] for f in rows)) != len(rows):
        raise ValueError("El catálogo devolvió identificadores repetidos. Verifica el nivel geográfico.")
    return {"type": "FeatureCollection", "features": rows}
