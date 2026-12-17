"""Uso del suelo y vegetación de INEGI (2.35.0) sin QGIS: series, cartas 1:250 000, campos legibles y reglas
es/en/pt/fr. Correr desde la raíz: python3 pruebas/usv_ml.py"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from owen.core import usv as U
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


# --- series (lo que devuelve el buscador de INEGI el 16-dic-2026)
rows = [{"CVE_UNICA": "794551207529", "TITULO": "Conjunto de datos vectoriales de Uso del Suelo y Vegetación. Escala "
         "1:250 000. Serie VIII. Capa unión", "FECHA_PUBLICACION": "2026-12-08"},
        {"CVE_UNICA": "794551163054", "TITULO": "Sistema de Cuentas Nacionales de México. Cuentas de los ecosistemas"},
        {"CVE_UNICA": "889463842781", "TITULO": "Conjunto de datos vectoriales de uso del suelo y vegetación. Escala "
         "1:250 000. Serie VII. Conjunto Nacional", "FECHA_PUBLICACION": "2021-11-30"},
        {"CVE_UNICA": "889463173359", "TITULO": "Conjunto de datos vectoriales de Uso del Suelo y Vegetación. Escala "
         "1:250 000. Serie VI. Capa unión"}]
c = U.candidates(rows)
check("series ordenadas", [(x["serie"], x["upc"]) for x in c], [(8, "794551207529"), (7, "889463842781"),
                                                               (6, "889463173359")])
check("romano", [U.roman(r) for r in ("vii", "viii", "iv", "ix", "x", "abc")], [7, 8, 4, 9, 10, 0])
check("a romano", U.to_roman(8), "VIII")


def fake_opener(url, data):
    if "busqueda" in url:
        return rows
    return {"success": True, "info": {"generales": {"titulo": "Serie VIII. Capa unión", "edicion": 2026, "formatos": [
        {"extension": "SHP", "peso": 589.58, "url": {"valor": "/contenidos/productos/x/794551207529_s.zip"}}]}}}


ed = U.latest(fake_opener)
check("latest", (ed["serie"], ed["slug"], ed["url"].endswith("794551207529_s.zip"), ed["mb"]),
      (8, "Serie_VIII", True, 589.58))

# --- cartas 1:250 000 (comprobadas contra el índice del SGM: G12-3 y G14-2)
check("bbox G12-3", U.sheet250_bbox("G12-3"), (-110, 27, -108, 28))
check("bbox G14-2", U.sheet250_bbox("G14-2"), (-100, 27, -98, 28))
check("bbox E13-3", U.sheet250_bbox("E13-3"), (-104, 19, -102, 20))
check("bbox F14-12", U.sheet250_bbox("F14-12"), (-98, 20, -96, 21))
check("clave sin guion", U.sheet250("f1406"), "F14-6")
check("clave inválida", U.sheet250("F14-13"), None)
check("en texto", U.sheets250_in("de la F14-6 y la G14 2, no la F14B24"), ["F14-6", "G14-2"])

# --- campos legibles
CASES = [
    ({"cve_union": "VSa/BQP", "Tip_Ecov": "Bosque de encino", "Tip_veg": "Bosque de encino-pino",
      "Desveg": "Secundaria", "Fase_vs": "Arbustiva"},
     "Vegetación secundaria arbustiva de bosque de encino-pino", "Bosque de encino"),
    ({"cve_union": "BPQ", "Tip_Ecov": "Bosque de coníferas", "Tip_veg": "Bosque de pino-encino", "Desveg": "Primaria"},
     "Bosque de pino-encino", "Bosque de coníferas"),
    ({"cve_union": "TA", "Tipages": "Temporal", "TIP_CUL1": "Anual", "TIP_CUL2": "Ninguno"},
     "Agricultura de temporal anual", "Agricultura de temporal"),
    ({"cve_union": "RAP", "Tipages": "Riego", "TIP_CUL1": "Anual", "TIP_CUL2": "Permanente"},
     "Agricultura de riego anual y permanente", "Agricultura de riego"),
    ({"cve_union": "AP", "Tipages": "Protegida"}, "Agricultura protegida", "Otra agricultura"),
    ({"cve_union": "PC", "Comp": "Pastizal cultivado"}, "Pastizal cultivado", "Pastizal cultivado"),
    ({"cve_union": "BC", "Comp": "Bosque cultivado"}, "Bosque cultivado", "Bosque cultivado"),
    ({"cve_union": "H2O", "TIP_INFO": "Complementaria"}, "Cuerpo de agua", "Cuerpo de agua"),
    ({"cve_union": "AH", "TIP_INFO": "Complementaria"}, "Asentamientos humanos", "Asentamientos humanos"),
    ({"cve_union": "ADV", "TIP_INFO": "Complementaria"}, "Área desprovista de vegetación", "Sin vegetación aparente"),
    ({"cve_union": "VM", "Tip_Ecov": "Vegetación hidrófila", "Tip_veg": "Manglar", "Desveg": "Primaria"},
     "Manglar", "Vegetación hidrófila"),
    ({"cve_union": "PI", "Tip_Ecov": "Vegetación inducida", "Tip_veg": "Pastizal inducido", "Desveg": "Inducida"},
     "Pastizal inducido", "Vegetación inducida"),
    ({"CLAVE": "VSA/SBC", "DESCRIPCIO": "VEGETACIÓN SECUNDARIA ARBÓREA DE SELVA BAJA CADUCIFOLIA"},
     "Vegetación secundaria arbórea de selva baja caducifolia", "Selva caducifolia"),
    ({"CLAVE": "TA", "DESCRIPCIO": "AGRICULTURA DE TEMPORAL ANUAL"}, "Agricultura de temporal anual",
     "Agricultura de temporal"),
    ({"CLAVE": "BQ", "DESCRIPCIO": "BOSQUE DE ENCINO"}, "Bosque de encino", "Bosque de encino"),
]
for rec, label, group in CASES:
    check("etiqueta %s" % (rec.get("cve_union") or rec.get("CLAVE")), U.label_of(rec), label)
    check("grupo %s" % (rec.get("cve_union") or rec.get("CLAVE")), U.group_of(rec), group)
check("todos los grupos tienen color", all(U.COLOR.get(g) for _r, _l, g in CASES), True)
check("nombre seguro", U.safe_name("Área de estudio/1"), "Área_de_estudio1")

# --- reglas
RULES = [
    ("descarga el uso de suelo de la carta F14B24", ("download_land_use", {"codes": ["F14B24"]})),
    ("uso de suelo y vegetación de Colima", ("download_land_use", {"state": "Colima"})),
    ("mapa de uso del suelo de la F14-6", ("download_land_use", {"codes": ["F14-6"]})),
    ("el uso de suelo de Nuevo León", ("download_land_use", {"state": "Nuevo León"})),
    ("dame la serie VIII de uso de suelo de la carta E13B35", ("download_land_use", {"codes": ["E13B35"]})),
    ("¿qué uso de suelo tengo descargado?", ("list_land_use_downloads", {})),
    ("land use of chart F14B24", ("download_land_use", {"codes": ["F14B24"]})),
    ("uso do solo de Jalisco", ("download_land_use", {"state": "Jalisco"})),
    ("occupation du sol de la carte F14-6", ("download_land_use", {"codes": ["F14-6"]})),
]
for text, (tool, args) in RULES:
    kind, data = parse_intent(text, "")
    got = (data["steps"][0]["tool"], data["steps"][0]["args"]) if kind == "plan" else (kind, None)
    check("regla " + text, got, (tool, args))
check("sin lugar pregunta", parse_intent("descarga el uso de suelo", "")[0], "ask_info")
for text in ("identifica cambios en el uso de suelo entre uso_suelo_2015 y uso_suelo_2023",
             "calcula el área de cada uso de suelo", "carga la vegetación de la F14B24",
             "clasifica la imagen en uso de suelo", "descarga el uso de suelo de Brasil"):
    kind, data = parse_intent(text, "")
    check("no usv " + text, kind == "plan" and data["steps"][0]["tool"] == "download_land_use", False)
for text in ("land use of chart F14B24", "occupation du sol de la carte F14-6", "uso do solo de Jalisco"):
    kind, data = parse_intent(translate(text) or "", "")
    check("traducción " + text, kind == "plan" and data["steps"][0]["tool"], "download_land_use")

print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
