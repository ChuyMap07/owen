# Peticiones encadenadas y «la que acabas de descargar» en INEGI, SGM y SMN/clima (es/en/pt/fr), por el camino
# completo (traducción + reglas). Compara TODOS los pasos del plan.
import sys; import os as _o; _d=_o.path.dirname(_o.path.abspath(__file__)); sys.path[:0]=[_d, _o.path.dirname(_d)]
from bateria import CTX as BASE
from owen.providers.rules import parse_intent
from owen.providers.translate_rules import to_spanish
from owen.core import understand          # el chat limpia el texto antes de las reglas (quita «quiero», etc.)
CTX = BASE + ("\nCartas de INEGI descargadas (usa load_inegi_layers para cargar sus capas): F14B24, H13A11, I12C83; "
              "la más reciente: F14B24"
              "\nEstaciones del SMN: catálogo descargado; con datos: 28001, 28165; la más reciente: 28165"
              "\nCartas geológicas del SGM descargadas: G14-A61, G14-C67; la más reciente: G14-C67")
DL, LD = "download_inegi_charts", "load_inegi_layers"
SG, SD, CG, CC = "download_sgm_charts", "download_smn_data", "make_climograph", "classify_climate"
CURV = {"what": "curvas de nivel", "codes": ["F14B24"]}
CASES = [
# INEGI: descargar y cargar en una sola petición (lo que falló con la F14B24)
("es", "descarga la carta topografica F14B24 me cargas las curvas de nivel al proyecto",
 [(DL, {"codes": ["F14B24"]}), (LD, CURV)]),
("es", "descarga la carta F14B24 y carga sus curvas de nivel y ríos",
 [(DL, {"codes": ["F14B24"]}), (LD, {"what": "curvas de nivel, corrientes de agua", "codes": ["F14B24"]})]),
("es", "bájame la carta H13A12 con sus caminos", [(DL, {"codes": ["H13A12"]}), (LD, {"what": "caminos", "codes": ["H13A12"]})]),
("en", "download chart F14B24 and load its contour lines", [(DL, {"codes": ["F14B24"]}), (LD, CURV)]),
("pt", "baixe a carta F14B24 e carregue as curvas de nível", [(DL, {"codes": ["F14B24"]}), (LD, CURV)]),
("fr", "télécharge la carte F14B24 et charge les courbes de niveau", [(DL, {"codes": ["F14B24"]}), (LD, CURV)]),
# INEGI: «la que acabas de descargar», «la última», «esa carta»
("es", "quiero las curvas de nivel solo de la carta que acabas de descargar", [(LD, CURV)]),
("es", "carga las curvas de nivel de la última carta", [(LD, CURV)]),
("es", "agrega los caminos de esa carta", [(LD, {"what": "caminos", "codes": ["F14B24"]})]),
("es", "las curvas de nivel de la carta que acabas de descargar", [(LD, CURV)]),
("es", "dame los ríos de la carta que descargué", [(LD, {"what": "corrientes de agua", "codes": ["F14B24"]})]),
("en", "load the contour lines of the chart you just downloaded", [(LD, CURV)]),
("pt", "carregue as curvas de nível da carta que você acabou de baixar", [(LD, CURV)]),
("fr", "charge les courbes de niveau de la carte que tu viens de télécharger", [(LD, CURV)]),
# INEGI serie III
("es", "carga los puntos acotados de F14B24", [(LD, {"what": "puntos acotados", "codes": ["F14B24"]})]),
("es", "agrega la vegetación de F14B24", [(LD, {"what": "vegetación densa", "codes": ["F14B24"]})]),
("es", "carga las carreteras de F14B24", [(LD, {"what": "carreteras", "codes": ["F14B24"]})]),
("es", "agrega las calles de esa carta", [(LD, {"what": "calles", "codes": ["F14B24"]})]),
("en", "add the highways of chart F14B24", [(LD, {"what": "carreteras", "codes": ["F14B24"]})]),
# SGM
("es", "vectoriza la carta geológica que acabas de descargar", [(SG, {"codes": ["G14-C67"]})]),
("es", "vectoriza la última carta geológica", [(SG, {"codes": ["G14-C67"]})]),
("en", "vectorize the geological map you just downloaded", [(SG, {"codes": ["G14-C67"]})]),
("pt", "vetorize a carta geológica que você acabou de baixar", [(SG, {"codes": ["G14-C67"]})]),
("fr", "vectorise la carte géologique que tu viens de télécharger", [(SG, {"codes": ["G14-C67"]})]),
# SMN y clima
("es", "descarga los datos de la estación 28001 y haz su climograma",
 [(SD, {"stations": ["28001"]}), (CG, {"stations": ["28001"]})]),
("es", "descarga la estación 28041 y dime su clima", [(SD, {"stations": ["28041"]}), (CC, {"stations": ["28041"]})]),
("es", "haz el climograma de la estación que acabas de descargar", [(CG, {"stations": ["28165"]})]),
("es", "haz el climograma en excel de la estación que descargué", [(CG, {"stations": ["28165"], "excel": True})]),
("es", "clasifica el clima de la última estación", [(CC, {"stations": ["28165"]})]),
("es", "¿qué clima tiene esa estación?", [(CC, {"stations": ["28165"]})]),
("en", "make the climograph of the station you just downloaded", [(CG, {"stations": ["28165"]})]),
("en", "download the data of station 28001 and make its climograph",
 [(SD, {"stations": ["28001"]}), (CG, {"stations": ["28001"]})]),
("pt", "faça o climograma da estação que você acabou de baixar", [(CG, {"stations": ["28165"]})]),
("fr", "fais le climogramme de la station que tu viens de télécharger", [(CG, {"stations": ["28165"]})]),
]
NOT_LOAD = ["descarga la carta F14B24", "haz las curvas de nivel del mde cada 10 m", "carga las curvas de nivel",
            "genera curvas de nivel del mde que acabas de descargar"]
ok = 0
for lang, t, want in CASES:
    sp = understand.clean_keep(t, []) or t if lang == "es" else to_spanish(t, lang, CTX)
    r = parse_intent(sp, CTX)
    steps = (r[1] or {}).get("steps", []) if r and r[0] in ("plan", "workflow") else []
    got = [(s["tool"], s["args"]) for s in steps]
    good = got == want
    ok += good
    print("OK" if good else "XX", lang, "|", t, "|", sp, "->", got if got else str(r)[:160])
# lo que NO debe volverse «cargar de la más reciente»
for t in NOT_LOAD:
    r = parse_intent(t, CTX)
    steps = (r[1] or {}).get("steps", []) if r and r[0] in ("plan", "workflow") else []
    good = not any(s["tool"] == LD and s["args"].get("codes") == ["F14B24"] and "descarga" not in t for s in steps)
    ok += good
    print("OK" if good else "XX", "| no", t, "->", [(s["tool"], s["args"]) for s in steps])
print(ok, "/", len(CASES) + len(NOT_LOAD))
