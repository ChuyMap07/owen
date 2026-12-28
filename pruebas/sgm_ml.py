# Fuente SGM (cartas geológico-mineras) en es/en/pt/fr por el camino completo (traducción + reglas).
import sys; import os as _o; _d=_o.path.dirname(_o.path.abspath(__file__)); sys.path[:0]=[_d, _o.path.dirname(_d)]
from bateria import CTX
from owen.providers.rules import parse_intent
from owen.providers.translate_rules import to_spanish
D, SH, AR, LI = "download_sgm_charts", "show_sgm_index", "sgm_charts_for_area", "list_sgm_downloads"
CASES = [
("es","descarga la carta geológica G14-A61",D,{"codes":["G14-A61"]}),
("es","baja y vectoriza la carta del SGM g14c67",D,{"codes":["G14-C67"]}),
("es","vectoriza la carta geológica G14-A61",D,{"codes":["G14-A61"]}),
("es","descarga las cartas geológicas G14-A61 y G14-C67",D,{"codes":["G14-A61","G14-C67"]}),
("es","descarga la carta geológica-minera G14-8",D,{"codes":["G14-8"]}),
("es","descarga la carta geologica G14-A61 sin vectorizar",D,{"codes":["G14-A61"],"vectorize":False}),
("es","bájame solo el pdf de la carta geológica E13-B16",D,{"codes":["E13-B16"],"vectorize":False}),
("es","descarga la carta geológica G14-A61 con etiquetas",D,{"codes":["G14-A61"],"labels":True}),
("es","descarga las cartas geológicas que caen en ese polígono",D,{"area":"capa activa"}),
("es","descarga las cartas geológicas que caen en la cuenca",D,{"area":"cuenca"}),
("es","descarga las cartas geológicas 1:250 000 que caen en la cuenca",D,{"area":"cuenca","scale":"250000"}),
("es","¿qué cartas geológicas caen en la cuenca?",AR,{"area":"cuenca"}),
("es","muestra el índice de cartas geológicas",SH,{}),
("es","muestra el índice de cartas geológicas 1:250 000",SH,{"scale":"250000"}),
("es","¿qué cartas geológicas tengo descargadas?",LI,{}),
("en","download the geological map G14-A61",D,{"codes":["G14-A61"]}),
("en","download the geological map G14-A61 without vectorizing",D,{"codes":["G14-A61"],"vectorize":False}),
("en","download the geological maps inside the cuenca",D,{"area":"cuenca"}),
("en","show the index of geological maps",SH,{}),
("pt","baixe a carta geológica G14-A61",D,{"codes":["G14-A61"]}),
("pt","quais cartas geológicas caem na cuenca?",AR,{"area":"cuenca"}),
("fr","télécharge la carte géologique G14-A61",D,{"codes":["G14-A61"]}),
("fr","affiche l'index des cartes géologiques",SH,{}),
]
NOT = ["descarga la carta G14C67", "descarga las cartas H13A11", "muestra el índice de cartas",
       "importa esta carta geológica\nArchivo adjunto: «C:\\cartas\\1294_G14-A61_GM.pdf»",
       "¿qué es una carta geológica?", "haz el mapa de climas de la cuenca", "descarga los datos de la estación 28001"]
ok=0
for lang,t,tool,args in CASES:
    sp = t if lang=="es" else to_spanish(t,lang,CTX)
    r = parse_intent(sp, CTX)
    steps = (r[1] or {}).get("steps",[]) if r and r[0] in ("plan","workflow") else []
    got = steps[0] if steps else None
    good = bool(got) and got["tool"]==tool and got["args"]==args
    ok+=good
    print("OK" if good else "XX", lang, "|", t, "|", sp, "->", got if got else str(r)[:140])
for t in NOT:
    r = parse_intent(t, CTX)
    steps = (r[1] or {}).get("steps",[]) if r and r[0] in ("plan","workflow") else []
    good = not any("sgm" in s["tool"] for s in steps)
    ok+=good
    print("OK" if good else "XX", "no SGM |", t.replace("\n"," "), "->", steps[:1])
print(ok, "/", len(CASES)+len(NOT))


# --- 2.25.1: capas de cartas YA vectorizadas (load_sgm_layers), sin volver a vectorizar
from owen.core import understand as _u
_C = CTX + "\nCartas geológicas del SGM descargadas: G14-A61, G14-C67; la más reciente: G14-C67"
_L = "load_sgm_layers"
_CASES = [
    ("es", "carga los contactos de G14-C67", {"what": "contactos", "codes": ["G14-C67"]}),
    ("es", "agrega las estructuras de la última carta geológica", {"what": "estructuras", "codes": ["G14-C67"]}),
    ("es", "pon el fondo de G14-A61", {"what": "fondo", "codes": ["G14-A61"]}),
    ("es", "quiero las fallas", {"what": "estructuras", "codes": ["G14-C67"]}),
    ("es", "carga los contactos y el fondo de la carta geológica que acabas de descargar",
     {"what": "contactos, fondo", "codes": ["G14-C67"]}),
    ("es", "carga todas las capas de la carta geológica G14-A61",
     {"what": "contactos, estructuras, datos estructurales, alteración, fondo", "codes": ["G14-A61"]}),
    ("es", "carga los datos estructurales de G14-C67", {"what": "datos estructurales", "codes": ["G14-C67"]}),
    ("es", "pon los rumbos y echados de la carta geológica", {"what": "datos estructurales", "codes": ["G14-C67"]}),
    ("es", "quiero los echados", {"what": "datos estructurales", "codes": ["G14-C67"]}),
    ("es", "agrega las fallas y los datos estructurales de G14-A61",
     {"what": "estructuras, datos estructurales", "codes": ["G14-A61"]}),
    ("en", "load the structural data of chart G14-C67", {"what": "datos estructurales", "codes": ["G14-C67"]}),
    ("pt", "carregue os dados estruturais da carta geológica G14-A61",
     {"what": "datos estructurales", "codes": ["G14-A61"]}),
    ("fr", "charge les données structurales de la carte géologique G14-C67",
     {"what": "datos estructurales", "codes": ["G14-C67"]}),
    ("es", "agrega las estructuras geológicas de todas las cartas", {"what": "estructuras", "all": True}),
    ("en", "load the faults of chart G14-C67", {"what": "estructuras", "codes": ["G14-C67"]}),
    ("pt", "carregue os contatos da carta geológica G14-A61", {"what": "contactos", "codes": ["G14-A61"]}),
    ("fr", "charge les failles de la carte géologique G14-C67", {"what": "estructuras", "codes": ["G14-C67"]}),
]
_extra = 0
for lang, t, want in _CASES:
    sp = (_u.clean_keep(t, []) or t) if lang == "es" else to_spanish(t, lang, _C)
    r = parse_intent(sp or t, _C)
    st = (r[1] or {}).get("steps", []) if r and r[0] in ("plan", "workflow") else []
    good = [(x["tool"], x["args"]) for x in st] == [(_L, want)]
    _extra += good
    print("OK" if good else "XX", "capas ya vectorizadas:", lang, t, "->", [(x["tool"], x["args"]) for x in st])
for t, tool in (("vectoriza la carta geológica G14-C67", "download_sgm_charts"),
                ("descarga la carta geológica G14-C67", "download_sgm_charts"),
                ("descarga los datos estructurales de G14-C67", "download_sgm_charts"),
                ("baja los rumbos y echados de la G14-A61", "download_sgm_charts"),
                ("carga las curvas de nivel de F14B61", "load_inegi_layers")):
    r = parse_intent(t, _C)
    st = (r[1] or {}).get("steps", []) if r and r[0] in ("plan", "workflow") else []
    good = bool(st) and st[0]["tool"] == tool
    _extra += good
    print("OK" if good else "XX", "no es cargar capas SGM:", t)
for t in ("pon el fondo", "carga la capa municipios"):
    r = parse_intent(t, _C)
    st = (r[1] or {}).get("steps", []) if r and r[0] in ("plan", "workflow") else []
    good = not any(x["tool"] == _L for x in st)
    _extra += good
    print("OK" if good else "XX", "sin SGM:", t)
print("capas ya vectorizadas: %d / %d" % (_extra, len(_CASES) + 7))

# 23-dic: Chuy pidió «descarga la carta de geologia de mexico G14-C73» y el modelo la buscó en CONABIO.
from owen.core.understand import fix_words as _fw
_ok = 0
_SPOKEN = [("es", "descarga la carta de geologia de mexico G14-C73", "G14-C73"), ("es", "descarga la carta de geología de México G14C73", "G14-C73"),
           ("es", "baja la geología de G14-C73", "G14-C73"), ("es", "descarga geología de la carta G14-C73", "G14-C73"),
           ("es", "quiero el mapa de geología G14-C73", "G14-C73"), ("es", "descarga la carta minera G14-C73", "G14-C73"),
           ("es", "descarga la carta de geología de Pachuca", "F14-D81"), ("en", "download the geology map of Mexico G14-C73", "G14-C73"),
           ("pt", "baixe a carta de geologia G14-C73", "G14-C73"), ("fr", "télécharge la carte de géologie G14-C73", "G14-C73")]
for lang, t, code in _SPOKEN:
    sp = _fw(t) if lang == "es" else to_spanish(t, lang, "Capas: ninguna")
    r = parse_intent(sp or t, "Capas: ninguna")
    st = r[1]["steps"] if r and r[0] in ("plan", "workflow") else []
    good = [(x["tool"], x["args"]) for x in st] == [("download_sgm_charts", {"codes": [code]})]
    _ok += good
    print("OK" if good else "XX", "carta de geología:", lang, t, "->", st)
for lang, t in (("es", "descarga la carta geológica F14-C13 con los símbolos de la carta"),
                ("en", "download the geological chart F14-C13 with the symbols on the chart")):
    sp = _fw(t) if lang == "es" else to_spanish(t, lang, "Capas: ninguna")
    r = parse_intent(sp or t, "Capas: ninguna")
    good = bool(r) and r[1].get("steps") == [{"tool": "download_sgm_charts", "args": {"codes": ["F14-C13"], "data_from": "ambos"}}]
    _ok += good
    print("OK" if good else "XX", "símbolos de la carta:", lang, t, "->", r and r[1].get("steps"))
r = parse_intent("descarga la carta G14-C73", "Capas: ninguna")
good = r[1]["steps"] == [{"tool": "download_inegi_charts", "args": {"codes": ["G14C73"]}}] if r and r[0] == "plan" else False
_ok += good
print("OK" if good else "XX", "sin geología sigue siendo INEGI", r)
print("carta de geología: %d / %d" % (_ok, len(_SPOKEN) + 3))
