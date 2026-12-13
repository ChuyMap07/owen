# Climogramas y clima de Köppen-García en es/en/pt/fr por el camino completo (traducción + reglas).
import sys; import os as _o; _d=_o.path.dirname(_o.path.abspath(__file__)); sys.path[:0]=[_d, _o.path.dirname(_d)]
from bateria import CTX as BASE
from owen.providers.rules import parse_intent
from owen.providers.translate_rules import to_spanish
CTX = BASE + "\n- Estaciones climatológicas SMN [id=smn1] vector/Point, campos: CLAVE:String, SITUACION:String"
G, K, M = "make_climograph", "classify_climate", "make_climate_maps"
CASES = [
("es","haz el climograma de la estación 28001",G,{"stations":["28001"]}),
("es","climograma clásico de las estaciones 28001 y 28041",G,{"stations":["28001","28041"],"style":"clasico"}),
("es","hazme el diagrama ombrotérmico de la estación 1001 con las normales 1981-2010",G,{"stations":["1001"],"period":"1981-2010"}),
("es","haz los climogramas de las estaciones seleccionadas",G,{"area":"smn1"}),
("en","make the climograph of station 28001",G,{"stations":["28001"]}),
("es","haz el climograma de la estación 28001 en excel",G,{"stations":["28001"],"excel":True}),
("es","climograma clásico de 28001 en una hoja de cálculo",G,{"stations":["28001"],"style":"clasico","excel":True}),
("en","make the climograph of station 28001 in Excel",G,{"stations":["28001"],"excel":True}),
("pt","faça o climograma da estação 28001 em planilha",G,{"stations":["28001"],"excel":True}),
("en","climate diagram for stations 28001 and 28041",G,{"stations":["28001","28041"]}),
("pt","faça o climograma da estação 28001",G,{"stations":["28001"]}),
("fr","fais le climogramme de la station 28001",G,{"stations":["28001"]}),
("es","¿qué clima tiene la estación 28001?",K,{"stations":["28001"]}),
("es","explícame el clima de la estación 28001 paso a paso",K,{"stations":["28001"]}),
("es","clasifica el clima de la estación 28001 con Köppen García",K,{"stations":["28001"]}),
("es","clasifica el clima de las estaciones que caen en la cuenca",K,{"area":"cuenca"}),
("es","clasifica el clima de las estaciones operando que caen en ese polígono",K,{"area":"capa activa","situacion":"operando"}),
("es","¿cuál es el clima de las estaciones seleccionadas?",K,{"area":"smn1"}),
("en","what climate does station 28001 have?",K,{"stations":["28001"]}),
("en","classify the climate of the stations inside the cuenca",K,{"area":"cuenca"}),
("pt","qual é o clima da estação 28001?",K,{"stations":["28001"]}),
("es","haz el mapa de climas de la cuenca",M,{"area":"cuenca"}),
("es","genera los rasters de clima de ese polígono usando el mde",M,{"area":"capa activa","dem":"dem"}),
("es","haz las isoyetas y las isotermas de municipios con celdas de 500 m",M,{"area":"mun","cell_size":500.0}),
("en","make the climate map of the cuenca",M,{"area":"cuenca"}),
("pt","faça o mapa de climas da cuenca",M,{"area":"cuenca"}),
("fr","fais la carte des climats de la cuenca",M,{"area":"cuenca"}),
("es","clasifica el clima de las estaciones que caen en la capa activa",K,{"area":"capa activa"}),
("pt","classifique o clima das estações que caem na camada ativa",K,{"area":"capa activa"}),
("fr","quel est le climat de la station 28001 ?",K,{"stations":["28001"]}),
]
NOT = ["¿qué clima hace hoy?", "muestra las estaciones climatológicas", "descarga los datos de la estación 28001",
       "haz un buffer de 500 m", "pinta la capa de rojo"]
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
    good = not any(s["tool"] in (G, K) for s in steps)
    ok+=good
    print("OK" if good else "XX", "no clima |", t, "->", steps[:1])
print(ok, "/", len(CASES)+len(NOT))
