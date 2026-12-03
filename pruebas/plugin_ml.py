# Opciones de complementos con botón desplegable (Índices INEGI simulado) en es/en/pt/fr: deben llegar a run_app_action.
import sys; import os as _o; _d=_o.path.dirname(_o.path.abspath(__file__)); sys.path[:0]=[_d, _o.path.dirname(_d)]
from bateria import CTX
from owen.tools import app_tools
from owen.providers import workflow_rules as w
from owen.providers.rules import parse_intent
from owen.providers.translate_rules import to_spanish
from owen.core.text import normalize
OPTS=["Indice de Cartas 1:50,000 - cartas en ITRF","Zonas UTM Mexico","Estados de Mexico","Municipios de Mexico","Provincias Fisiograficas 1:1,000,000","Unidades Climaticas 1:1,000,000"]
ACTS=[{"ruta":"Indices INEGI › Indices INEGI › "+o,"texto":o,"complemento":"Índices INEGI","atajo":None,"activa":True,"accion":None} for o in OPTS]
app_tools.collect_actions=lambda: ACTS
CASES=[("es","desde el complemento de indices, carga las zonas utm","Zonas UTM Mexico"),
("es","carga los municipios con el complemento indices inegi","Municipios de Mexico"),
("en","from the indices plugin, load the UTM zones","Zonas UTM Mexico"),
("en","load the municipalities with the Indices INEGI plugin","Municipios de Mexico"),
("en","using the indices plugin, add the states","Estados de Mexico"),
("pt","pelo complemento de índices, carregue as zonas UTM","Zonas UTM Mexico"),
("pt","carregue os municípios com o plugin indices inegi","Municipios de Mexico"),
("pt","com o complemento indices, adicione as unidades climáticas","Unidades Climaticas 1:1,000,000"),
("fr","depuis l'extension indices, charge les zones UTM","Zonas UTM Mexico"),
("fr","charge les municipalités avec le plugin indices inegi","Municipios de Mexico"),
("fr","avec le plugin indices, ajoute les provinces physiographiques","Provincias Fisiograficas 1:1,000,000")]
ok=0
for lang,t,exp in CASES:
    sp = t if lang=="es" else to_spanish(t,lang,CTX)
    r = parse_intent(sp, CTX)
    steps = (r[1] or {}).get("steps",[]) if r and r[0] in ("plan","workflow") else []
    got = steps[0]["args"].get("action","") if steps and steps[0]["tool"]=="run_app_action" else None
    good = got is not None and got.endswith(exp); ok+=good
    print("OK" if good else "XX", lang, "|", t, "|", sp, "->", got or str(r)[:120])
print(ok, "/", len(CASES))
