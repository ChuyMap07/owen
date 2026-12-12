# Descargas de INEGI en es/en/pt/fr por el camino completo (traducción + reglas): deben llegar a download_inegi_charts.
import sys; import os as _o; _d=_o.path.dirname(_o.path.abspath(__file__)); sys.path[:0]=[_d, _o.path.dirname(_d)]
from bateria import CTX
from owen.providers.rules import parse_intent
from owen.providers.translate_rules import to_spanish
CASES=[("es","descarga las cartas H13A11 y G14C15",["H13A11","G14C15"],False),
("es","bájame de INEGI la carta h13a11",["H13A11"],False),
("es","descarga la carta E14C21 y cárgala al mapa",["E14C21"],True),
("es","Owen, descarga las cartas topográficas F13C77, E14D71",["F13C77","E14D71"],False),
("en","download the charts H13A11 and G14C15",["H13A11","G14C15"],False),
("en","download INEGI sheet E14C21 and add it to the map",["E14C21"],True),
("en","get me the topographic maps H13A11, H13A12",["H13A11","H13A12"],False),
("pt","baixe as cartas H13A11 e G14C15",["H13A11","G14C15"],False),
("pt","baixe do INEGI a carta E14C21 e adicione no mapa",["E14C21"],True),
("fr","télécharge les cartes H13A11 et G14C15",["H13A11","G14C15"],False),
("fr","télécharge la carte E14C21 de l'INEGI et ajoute-la à la carte",["E14C21"],True),
("es","descarga las cartas seleccionadas",None,False),
("en","download the selected charts",None,False),
("pt","baixe as cartas selecionadas",None,False),
("fr","télécharge les cartes sélectionnées",None,False)]
ok=0
for lang,t,codes,load in CASES:
    sp = t if lang=="es" else to_spanish(t,lang,CTX)
    r = parse_intent(sp, CTX)
    steps = (r[1] or {}).get("steps",[]) if r and r[0] in ("plan","workflow") else []
    a = steps[0]["args"] if steps and steps[0]["tool"]=="download_inegi_charts" else None
    good = a is not None and (a.get("codes")==codes if codes else a.get("layer")=="capa activa") and bool(a.get("add_to_map"))==load
    ok+=good
    print("OK" if good else "XX", lang, "|", t, "|", sp, "->", a if a else str(r)[:140])
print(ok, "/", len(CASES))
