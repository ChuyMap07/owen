# Fuente SMN-CONAGUA (estaciones climatológicas) en es/en/pt/fr por el camino completo (traducción + reglas).
import sys; import os as _o; _d=_o.path.dirname(_o.path.abspath(__file__)); sys.path[:0]=[_d, _o.path.dirname(_d)]
from bateria import CTX as BASE
from owen.providers.rules import parse_intent
from owen.providers.translate_rules import to_spanish
CTX = BASE + "\n- Estaciones climatológicas SMN [id=smn1] vector/Point, campos: CLAVE:String, SITUACION:String"
SH, CA, DA, AR, LI = "show_smn_stations", "download_smn_stations", "download_smn_data", "smn_stations_for_area", "list_smn_downloads"
ALL = None
CASES = [
("es","muestra las estaciones climatológicas",SH,{}),
("es","carga las estaciones climatológicas operando de Tamaulipas",SH,{"situacion":"operando","estado":"Tamaulipas"}),
("es","quiero ver las estaciones del SMN suspendidas",SH,{"situacion":"suspendida"}),
("en","show the climate stations of Veracruz",SH,{"estado":"Veracruz De Ignacio De La Llave"}),
("pt","mostre as estações climatológicas ativas",SH,{"situacion":"operando"}),
("fr","affiche les stations climatologiques",SH,{}),
("es","descarga las estaciones climatológicas del SMN",CA,{}),
("es","actualiza las estaciones del smn",CA,{}),
("en","download the SMN weather stations",CA,{}),
("pt","baixe as estações climatológicas do SMN",CA,{}),
("fr","télécharge les stations climatologiques du SMN",CA,{}),
("es","descarga los datos de la estación 28001",DA,{"stations":["28001"]}),
("es","descarga los datos diarios y las normales 1991-2020 de las estaciones 28001 y 28165",DA,{"stations":["28001","28165"],"kinds":["diarios","normales 1991-2020"]}),
("es","bájame los datos mensuales de la estación 1001",DA,{"stations":["1001"],"kinds":["mensuales"]}),
("es","descarga los datos de las estaciones que caen en la cuenca",DA,{"area":"cuenca"}),
("es","descarga los datos de las estaciones operando que caen en ese polígono",DA,{"area":"capa activa","situacion":"operando"}),
("es","descarga los datos diarios de las estaciones seleccionadas",DA,{"area":"smn1","kinds":["diarios"]}),
("en","download the daily data of station 28001",DA,{"stations":["28001"],"kinds":["diarios"]}),
("en","download the data of the weather stations inside the cuenca",DA,{"area":"cuenca"}),
("pt","baixe os dados diários da estação 28001",DA,{"stations":["28001"],"kinds":["diarios"]}),
("pt","baixe os dados das estações que caem no polígono",DA,{"area":"capa activa"}),
("fr","télécharge les données quotidiennes de la station 28001",DA,{"stations":["28001"],"kinds":["diarios"]}),
("fr","télécharge les données des stations qui tombent dans la cuenca",DA,{"area":"cuenca"}),
("es","¿qué estaciones climatológicas caen en la cuenca?",AR,{"area":"cuenca"}),
("es","¿cuántas estaciones del SMN operando caen en municipios?",AR,{"area":"mun","situacion":"operando"}),
("en","which weather stations fall within the cuenca?",AR,{"area":"cuenca"}),
("pt","quais estações climatológicas caem na cuenca?",AR,{"area":"cuenca"}),
("fr","quelles stations climatologiques tombent dans la cuenca ?",AR,{"area":"cuenca"}),
("es","¿qué estaciones del SMN tengo descargadas?",LI,{}),
("es","¿qué estaciones caen en la cuenca?",AR,{"area":"cuenca"}),
("es","descarga los datos de las estaciones que caen en la capa activa",DA,{"area":"capa activa"}),
("es","muestra las estaciones",SH,{}),
("en","which SMN stations have I downloaded?",LI,{}),
]
NOT = ["haz un buffer de 1500 m a los ríos", "reproyecta a EPSG:6372", "descarga las cartas H13A11", "muestra el índice de cartas",
       "pinta la capa de rojo", "agrega las curvas de nivel de todas las cartas"]
ok=0
for lang,t,tool,args in CASES:
    sp = t if lang=="es" else to_spanish(t,lang,CTX)
    r = parse_intent(sp, CTX)
    steps = (r[1] or {}).get("steps",[]) if r and r[0] in ("plan","workflow") else []
    got = steps[0] if steps else None
    good = bool(got) and got["tool"]==tool and got["args"]==args
    ok+=good
    print("OK" if good else "XX", lang, "|", t, "|", sp, "->", got if got else str(r)[:140])
CTX_B = BASE + "\n- Estaciones de bomberos [id=bom] vector/Point, campos: nombre:String"
for t in ["¿qué estaciones caen en la cuenca?", "muestra las estaciones de bomberos"]:
    r = parse_intent(t, CTX_B)
    steps = (r[1] or {}).get("steps",[]) if r and r[0] in ("plan","workflow") else []
    good = not any("smn" in s["tool"] for s in steps)
    ok += good; NOT.append(t)
    print("OK" if good else "XX", "bomberos |", t, "->", steps[:1])
for t in NOT[:-2]:
    r = parse_intent(t, CTX)
    steps = (r[1] or {}).get("steps",[]) if r and r[0] in ("plan","workflow") else []
    good = not any("smn" in s["tool"] for s in steps)
    ok+=good
    print("OK" if good else "XX", "no SMN |", t, "->", steps[:1])
print(ok, "/", len(CASES)+len(NOT))
