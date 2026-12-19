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
    return raw if url == SECTORS_ZIP else json.loads(raw)


def _number(value):
    try:
        num = float(value)
        return num if 0 <= num < 1e12 else None
    except (TypeError, ValueError):
        return None


# La tabla 4714 no desglosa sectores. El archivo básico y la malla definitiva usan CD_SETOR.
SECTORS_WFS = ("https://geoservicos.ibge.gov.br/geoserver/CGMAT/ows?service=WFS&version=2.0.0"
               "&request=GetFeature&typeNames=CGMAT:qg_2022_600_setcensitario__v02"
               "&outputFormat=application/json&srsName=EPSG:4326")
SECTORS_ZIP = ("https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/"
               "Agregados_por_Setor_csv/Agregados_por_setores_basico_BR_20260520.zip")


def _sector_values(code, raw):
    import csv
    from io import BytesIO, TextIOWrapper
    from zipfile import ZipFile, BadZipFile
    rows = {}
    try:
        with ZipFile(BytesIO(raw)) as z:
            member = z.getinfo("Agregados_por_setores_basico_BR.csv")
            if member.file_size > 200*1024*1024:
                raise ValueError("El archivo de sectores supera los 200 MiB descomprimidos.")
            with z.open(member) as source, TextIOWrapper(source, encoding="latin-1", newline="") as f:
                reader = csv.reader(f, delimiter=";")
                header = [name.lower() for name in next(reader, [])]
                idx = [header.index(k) for k in ("cd_setor", "area_km2", "v0001", "v0002")]
                for row in reader:
                    if not row or not row[idx[0]].startswith(code):
                        continue
                    key, area, pop, homes = (row[i] for i in idx)
                    if key in rows or not re.fullmatch("[0-9]{15}", key):
                        raise ValueError("Clave de sector duplicada o inválida.")
                    km, persons = _number(area.replace(",", ".")), _number(pop)
                    rows[key] = dict(area=km, poblacion=persons, viviendas=_number(homes),
                                     densidad=persons/km if persons is not None and km else None)
    except (BadZipFile, KeyError, IndexError) as exc:
        raise ValueError("El formato del archivo básico de sectores del IBGE cambió.") from exc
    return rows


def _sectors(code, variable, get):
    if not re.fullmatch("[0-9]{7}", code):
        raise ValueError("Se necesita el código municipal de siete dígitos del IBGE.")
    if variable not in ("poblacion", "viviendas", "area", "densidad"):
        raise ValueError("Para sectores elige población, viviendas, superficie o densidad.")
    features = []
    seen = set()
    for _ in range(120):
        params = dict(count=100, sortBy="cd_setor", cql_filter="cd_mun='%s'" % code, startIndex=len(features))
        result = get(SECTORS_WFS+"&"+urlencode(params))
        expected = int(result["numberMatched"])
        if expected > 12000:
            raise ValueError("El municipio supera el límite de 12 000 sectores.")
        batch = result["features"]
        for item in batch:
            attrs = item["properties"]
            key = str(attrs["cd_setor"])
            if not item.get("geometry") or not key.startswith(code) or key in seen:
                raise ValueError("El IBGE devolvió un sector ajeno, repetido o sin geometría.")
            seen.add(key)
            features.append(item)
        if len(features) == expected:
            break
        if not batch:
            raise ValueError("El IBGE entregó una malla incompleta.")
    else:
        raise ValueError("No se completó la consulta de sectores.")
    if not features:
        raise ValueError("No se encontraron sectores. Verifica el código municipal del IBGE.")
    values = _sector_values(code, get(SECTORS_ZIP))
    if seen != set(values):
        raise ValueError("La malla y el archivo de sectores del IBGE tienen distintas claves. Revisa la edición.")
    for item in features:
        attrs = item["properties"]
        key = str(attrs["cd_setor"])
        item["properties"] = {"codigo": key, "nombre": attrs["nm_mun"], variable: values[key][variable]}
    return features


def brazil(level, code, variable, get):
    if level == "sectores":
        return _sectors(code, variable, get)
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
