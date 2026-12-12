# Fuentes de datos (INEGI) en es/en/pt/fr por el camino completo (traducción + reglas): descargar, cargar lo ya
# descargado (load_inegi_layers) y listar lo descargado.
import sys; import os as _o; _d=_o.path.dirname(_o.path.abspath(__file__)); sys.path[:0]=[_d, _o.path.dirname(_d)]
from bateria import CTX as BASE
from owen.providers.rules import parse_intent
from owen.providers.translate_rules import to_spanish
CTX = BASE + "\nCartas de INEGI descargadas (usa load_inegi_layers para cargar sus capas): H13A11, I12C83"
D, L, S = "download_inegi_charts", "load_inegi_layers", "list_inegi_downloads"
I, A = "show_inegi_index", "inegi_charts_for_area"
CASES=[("es","descarga las cartas H13A11 y G14C15",D,{"codes":["H13A11","G14C15"]}),
("es","bájame de INEGI la carta h13a11",D,{"codes":["H13A11"]}),
("es","Owen, descarga las cartas topográficas F13C77, E14D71",D,{"codes":["F13C77","E14D71"]}),
("en","download the charts H13A11 and G14C15",D,{"codes":["H13A11","G14C15"]}),
("en","get me the topographic maps H13A11, H13A12",D,{"codes":["H13A11","H13A12"]}),
("pt","baixe as cartas H13A11 e G14C15",D,{"codes":["H13A11","G14C15"]}),
("fr","télécharge les cartes H13A11 et G14C15",D,{"codes":["H13A11","G14C15"]}),
("es","descarga las cartas seleccionadas",D,{"layer":"capa activa"}),
("en","download the selected charts",D,{"layer":"capa activa"}),
("pt","baixe as cartas selecionadas",D,{"layer":"capa activa"}),
("fr","télécharge les cartes sélectionnées",D,{"layer":"capa activa"}),
("es","agrega todas las curvas de nivel de todas las cartas",L,{"what":"curvas de nivel"}),
("es","carga los ríos y caminos de H13A11 y I12C83",L,{"what":"caminos, corrientes de agua","codes":["H13A11","I12C83"]}),
("es","pon las escuelas de la carta H13A11",L,{"what":"escuelas","codes":["H13A11"]}),
("es","carga las curvas de nivel",L,{"what":"curvas de nivel"}),
("en","add the contour lines of all the charts",L,{"what":"curvas de nivel"}),
("en","load the rivers and roads of H13A11",L,{"what":"vialidades, corrientes de agua","codes":["H13A11"]}),
("pt","adicione as curvas de nível de todas as cartas",L,{"what":"curvas de nivel"}),
("pt","carregue os rios da carta H13A11",L,{"what":"corrientes de agua","codes":["H13A11"]}),
("fr","ajoute les courbes de niveau de toutes les cartes",L,{"what":"curvas de nivel"}),
("fr","charge les cours d'eau de la carte H13A11",L,{"what":"corrientes de agua","codes":["H13A11"]}),
("es","¿qué cartas tengo descargadas?",S,{}),
("en","which charts have I downloaded?",S,{}),
("pt","quais cartas eu tenho baixadas?",S,{}),
("fr","quelles cartes j'ai téléchargées ?",S,{}),
("es","muestra el índice de cartas",I,{}),
("es","quiero ver el índice de cartas 1:50 000 de inegi",I,{}),
("en","show the chart index",I,{}),
("pt","mostre o índice de cartas",I,{}),
("fr","affiche l'index des cartes",I,{}),
("es","descarga las cartas que caen en la cuenca",D,{"area":"cuenca"}),
("es","descarga las cartas que caen en ese polígono",D,{"area":"capa activa"}),
("es","bájame las cartas que cubren municipios",D,{"area":"mun"}),
("es","¿qué cartas caen en la cuenca?",A,{"area":"cuenca"}),
("es","¿qué cartas cubren mi área de estudio?",A,{"area":"capa activa"}),
("en","download the charts that fall within the cuenca",D,{"area":"cuenca"}),
("en","download the charts inside this polygon",D,{"area":"capa activa"}),
("en","which charts cover municipios?",A,{"area":"mun"}),
("pt","baixe as cartas que caem no polígono",D,{"area":"capa activa"}),
("pt","quais cartas cobrem a cuenca?",A,{"area":"cuenca"}),
("fr","télécharge les cartes qui tombent dans la cuenca",D,{"area":"cuenca"}),
("fr","quelles cartes couvrent municipios ?",A,{"area":"mun"})]
ok=0
for lang,t,tool,args in CASES:
    sp = t if lang=="es" else to_spanish(t,lang,CTX)
    r = parse_intent(sp, CTX)
    steps = (r[1] or {}).get("steps",[]) if r and r[0] in ("plan","workflow") else []
    got = steps[0] if steps else None
    good = bool(got) and got["tool"]==tool and got["args"]==args
    ok+=good
    print("OK" if good else "XX", lang, "|", t, "|", sp, "->", got if got else str(r)[:140])
print(ok, "/", len(CASES))
