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
