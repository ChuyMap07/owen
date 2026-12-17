"""Censo de INEGI (B3) sin QGIS: variables, niveles, CVEGEO, lectura del ZIP, porcentajes y reglas es/en/pt/fr.
Correr desde la raíz: python3 pruebas/censo_ml.py"""
import io
import os
import sys
import tempfile
import zipfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from owen.core import censo as C
from owen.providers.rules import parse_intent
from owen.providers.priority import translate

ok = bad = 0


def check(name, got, want):
    global ok, bad
    if got == want:
        ok += 1
    else:
        bad += 1
        print("MAL", name, "->", got, "esperado", want)


# --- variables y niveles
for text, want in (("población indígena", ["P3YM_HLI"]), ("viviendas sin agua", ["VPH_AGUAFV"]),
                   ("población total y viviendas", ["POBTOT", "VIVTOT"]), ("habitantes", ["POBTOT"]),
                   ("escolaridad y desempleo", ["GRAPROES", "PDESOCUP"]), ("POBTOT y VPH_INTER", ["POBTOT", "VPH_INTER"]),
                   ("adultos mayores", ["POB65_MAS"]), ("homes with internet", ["VPH_INTER"]),
                   ("viviendas sin drenaje ni electricidad", ["VPH_NODREN", "VPH_S_ELEC"]), ("astronomía", [])):
    check("variables " + text, C.variables_in(text), want)
check("resolve vacío", C.resolve_variables(None)[0], C.DEFAULT)
check("resolve agrega POBTOT", C.resolve_variables(["internet"]), (["POBTOT", "VPH_INTER"], []))
check("resolve desconocida", C.resolve_variables(["astronomía"]), (["POBTOT"], ["astronomía"]))
for text, want in (("por manzana", "manzanas"), ("por AGEB", "ageb"), ("por localidad", "localidades"),
                   ("by municipality", "municipios"), ("par commune", "municipios"), ("de Colima", None)):
    check("nivel " + text, C.level_of(text), want)
check("url iter", C.url_for(C.CENSUSES[0], "municipios", "6").endswith("iter_06_cpv2020_csv.zip"), True)
check("url ageb", C.url_for(C.CENSUSES[0], "manzanas", "28").endswith("ageb_mza_urbana_28_cpv2020_csv.zip"), True)

# --- CVEGEO por nivel
row = {"ENTIDAD": "06", "MUN": "002", "LOC": "0000"}
check("cvegeo municipio", C.cvegeo(row, "municipios"), "06002")
check("municipio no es localidad", C.cvegeo(row, "localidades"), None)
check("estado no", C.cvegeo({"ENTIDAD": "06", "MUN": "000", "LOC": "0000"}, "municipios"), None)
check("localidad", C.cvegeo({"ENTIDAD": "06", "MUN": "002", "LOC": "0001"}, "localidades"), "060020001")
check("localidades de 1-2 viviendas no", C.cvegeo({"ENTIDAD": "06", "MUN": "002", "LOC": "9998"}, "localidades"), None)
ag = {"ENTIDAD": "06", "MUN": "002", "LOC": "0001", "AGEB": "0123", "MZA": "000"}
check("ageb", C.cvegeo(ag, "ageb"), "0600200010123")
check("ageb no es manzana", C.cvegeo(ag, "manzanas"), None)
check("manzana", C.cvegeo(dict(ag, MZA="015"), "manzanas"), "0600200010123015")
check("total de localidad no es ageb", C.cvegeo(dict(ag, AGEB="0000"), "ageb"), None)

# --- ZIP falso con el formato de INEGI (utf-8 con BOM, «*» confidencial)
iter_csv = ("﻿ENTIDAD,NOM_ENT,MUN,NOM_MUN,LOC,NOM_LOC,POBTOT,POBFEM,P_3YMAS,P3YM_HLI,GRAPROES,TVIVPARHAB,"
            "VPH_AGUAFV\n"
            "06,Colima,000,Total de la Entidad,0000,Total de la Entidad,731391,371040,700000,3000,10.4,200000,900\n"
            "06,Colima,002,Colima,0000,Total del Municipio,157048,80000,150000,500,11.6,45000,100\n"
            "06,Colima,002,Colima,0001,Colima,137383,70000,130000,400,12.0,40000,50\n"
            "06,Colima,002,Colima,0010,El Chanal,*,*,*,*,*,*,*\n"
            "06,Colima,002,Colima,9998,Localidades de una vivienda,12,6,11,0,N/D,4,0\n")
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    z.writestr("iter_06_cpv2020/conjunto_de_datos/conjunto_de_datos_iter_06CSV20.csv", iter_csv.encode("utf-8"))
    z.writestr("iter_06_cpv2020/diccionario_datos/diccionario.csv", b"x")
cols = ["POBTOT", "P3YM_HLI", "VPH_AGUAFV", "GRAPROES"]
t, missing = C.read_table(buf.getvalue(), "municipios", cols + C.helpers(cols) + ["NOEXISTE"])
check("municipios leídos", sorted(t), ["06002"])
check("faltante", missing, ["NOEXISTE"])
check("valor entero", t["06002"]["POBTOT"], 157048)
check("valor decimal", t["06002"]["GRAPROES"], 11.6)
check("nombre", t["06002"]["NOMBRE"], "Colima")
check("% indígena", C.percent(t["06002"], "P3YM_HLI"), round(100 * 500 / 150000, 2))
check("% sin agua", C.percent(t["06002"], "VPH_AGUAFV"), round(100 * 100 / 45000, 2))
t2, _m = C.read_table(buf.getvalue(), "localidades", ["POBTOT"])
check("localidades", sorted(t2), ["060020001", "060020010"])
check("confidencial vacío", t2["060020010"]["POBTOT"], None)
check("nombre localidad", t2["060020001"]["NOMBRE"], "Colima")
check("estilo % de la primera", C.style_field(["POBTOT", "VPH_AGUAFV"]), "PCT_VPH_AGUAFV")
check("estilo densidad", C.style_field(["POBTOT"]), "DENS")
check("estilo puntos", C.style_field(["POBTOT"], polygons=False), "POBTOT")
check("estilo escolaridad", C.style_field(["POBTOT", "GRAPROES"]), "GRAPROES")
try:
    C.read_table(b"PK\x05\x06" + b"\0" * 18, "municipios", ["POBTOT"])
    check("zip sin tabla", "sin error", "CensoError")
except C.CensoError:
    check("zip sin tabla", "CensoError", "CensoError")

# --- carpeta y lo ya descargado
root = tempfile.mkdtemp()
z = C.zip_path(root, C.CENSUSES[0], "municipios", "06")
os.makedirs(os.path.dirname(z))
open(z, "wb").write(buf.getvalue())
got = C.downloaded(root)
check("descargado", [(d["cve"], d["name"], d["levels"]) for d in got], [("06", "Colima", ["municipios", "localidades"])])
check("contexto", C.context_line(got).startswith("Censo de INEGI descargado"), True)
check("nombre de capa", C.layer_name("ageb", "Colima", C.CENSUSES[0]), "Censo 2020 por AGEB, Colima")

# --- reglas
CASES = [
    ("población por municipio de Colima", ("download_census", {"states": ["Colima"], "level": "municipios",
                                                               "variables": ["POBTOT"]})),
    ("mapa de viviendas sin agua por AGEB de Colima", ("download_census", {"states": ["Colima"], "level": "ageb",
                                                                           "variables": ["VPH_AGUAFV"]})),
    ("descarga el censo de Jalisco por localidad", ("download_census", {"states": ["Jalisco"],
                                                                        "level": "localidades"})),
    ("baja los datos del censo de Nuevo León", ("download_census", {"states": ["Nuevo León"], "level": "municipios"})),
    ("dame la escolaridad por manzana de Aguascalientes", ("download_census", {"states": ["Aguascalientes"],
                                                                               "level": "manzanas",
                                                                               "variables": ["GRAPROES"]})),
    ("población indígena por municipio de Oaxaca y Chiapas", ("download_census", {"states": ["Oaxaca", "Chiapas"],
                                                                                 "level": "municipios",
                                                                                 "variables": ["P3YM_HLI"]})),
    ("habitantes por municipio de Nuevo León", ("download_census", {"states": ["Nuevo León"], "level": "municipios",
                                                                    "variables": ["POBTOT"]})),
    ("¿qué datos del censo tengo descargados?", ("list_census_downloads", {})),
    ("population by municipality of Oaxaca", ("download_census", {"states": ["Oaxaca"], "level": "municipios",
                                                                  "variables": ["POBTOT"]})),
    ("download the census of Puebla by AGEB", ("download_census", {"states": ["Puebla"], "level": "ageb"})),
    ("população indígena por município de Chiapas", ("download_census", {"states": ["Chiapas"],
                                                                         "level": "municipios",
                                                                         "variables": ["P3YM_HLI"]})),
    ("carte de la population par commune de Puebla", ("download_census", {"states": ["Puebla"],
                                                                           "level": "municipios",
                                                                           "variables": ["POBTOT"]})),
]
for text, (tool, args) in CASES:
    kind, data = parse_intent(text, "")
    got = (data["steps"][0]["tool"], data["steps"][0]["args"]) if kind == "plan" else (kind, None)
    check("regla " + text, got, (tool, args))
kind, data = parse_intent("descarga el censo", "")
check("sin estado pregunta", kind, "ask_info")
# lo que NO es del Censo
for text, tool in (("descarga los municipios de Colima", "download_marco_geo"),
                   ("descarga la carta F14B24", "download_inegi_charts")):
    kind, data = parse_intent(text, "")
    check("no censo " + text, data["steps"][0]["tool"] if kind == "plan" else kind, tool)
for text in ("selecciona las localidades de Jalisco con población mayor a 1000", "buffer de 5 km a la población",
             "carga la capa de población"):
    kind, data = parse_intent(text, "")
    check("no censo " + text, kind == "plan" and data["steps"][0]["tool"] == "download_census", False)
# traducción en/pt/fr → español que la regla entiende
for text in ("population by municipality of Oaxaca", "carte de la population par commune de Puebla",
             "download the census of Puebla by AGEB"):
    es = translate(text)
    kind, data = parse_intent(es or "", "")
    check("traducción " + text, kind == "plan" and data["steps"][0]["tool"], "download_census")

# batería real 16-dic: con la capa del Marco «Municipios de Tamaulipas» cargada sigue siendo el Censo
ctx = "Capas del proyecto:\n- Municipios de Tamaulipas [id=m1] vector/MultiPolygon, 43 entidades"
r = parse_intent("población por municipio de Tamaulipas", ctx)
check("con capa del Marco", r[0] == "plan" and r[1]["steps"][0]["tool"], "download_census")
ctx = "Capas del proyecto:\n- Censo municipios Tamaulipas [id=m1] vector/MultiPolygon, 43 entidades"
check("con capa del Censo", parse_intent("población por municipio de Tamaulipas", ctx)[0], None)
print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
