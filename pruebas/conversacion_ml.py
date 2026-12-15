# Fallos reales de la conversación de Chuy del 15-dic-2026 (2.30.1): cada petición por el camino del chat SIN modelo
# (limpieza de faltas + reglas), con el contexto que tenía su proyecto en ese momento.
import json
import sys; import os as _o; _d=_o.path.dirname(_o.path.abspath(__file__)); sys.path[:0]=[_d, _o.path.dirname(_d)]
from ctx_15dic import ctx, IDX, C1, C2, RAS, TIN, SOM
from owen.providers.rules import parse_intent, RulesProvider
from owen.core import understand
from owen.core.agent import Agent

ok = total = 0


def check(name, good, detail=""):
    global ok, total
    total += 1
    ok += bool(good)
    print("OK" if good else "XX", name, "" if good else detail)


def steps_of(text, context):
    sp = understand.clean_keep(text, []) or text
    r = parse_intent(sp, context)
    return [(s["tool"], s["args"]) for s in ((r[1] or {}).get("steps", []) if r and r[0] == "plan" else [])], r


IDX_ID = "_ndice_de_cartas_1_50_000__INEGI__d9147b02"
CASES = [
    ("descarga las cartas G14D83, F14B13 Ycargas las curas de nivel de ambas", ctx(IDX),
     [("download_inegi_charts", {"codes": ["G14D83", "F14B13"]}),
      ("load_inegi_layers", {"what": "curvas de nivel", "codes": ["G14D83", "F14B13"]})]),
    ("la cuadricula seleccionada de la capa indices  conviertela en un poligono independiente", ctx(IDX, C1, C2),
     [("extract_to_new_layer", {"layer": IDX_ID, "only_selected": True,
                                "output_name": "Selección de Índice de cartas 1:50 000 (INEGI)"})]),
    ("tengo mi capa indices el atributo seleccionado combiertelo en una capa", ctx(IDX, C1, C2),
     [("extract_to_new_layer", {"layer": IDX_ID, "only_selected": True,
                                "output_name": "Selección de Índice de cartas 1:50 000 (INEGI)"})]),
    ("el raster recortalo por mascaro con indices, el atributo seleccionado", ctx(IDX, C1, C2, RAS),
     [("clip_layer", {"layer": "mde_g14", "mask": IDX_ID, "where": "seleccion"})]),
    ("G14D83 crea un dem tin y despues un mapa de sombras con las curvas de nivel de esa carta", ctx(IDX, C1, C2, RAS),
     [("interpolate", {"layer": "Curvas_de_nivel_G14D83_2a7f", "method": "tin"}),
      ("hillshade", {"dem": "mde interpolado"})]),
    ("crea un tin con las curvas de nivel de la F14B13", ctx(IDX, C1, C2),
     [("interpolate", {"layer": "Curvas_de_nivel_F14B13_05c3", "method": "tin"})]),
    ("haz permanente las capas que tengo temporales", ctx(IDX, C1, C2, RAS, TIN, SOM),
     [("make_layers_permanent", {})]),
    ("guarda las capas temporales", ctx(IDX, TIN), [("make_layers_permanent", {})]),
    ("haz permanente la capa temporal TIN 10 m de Curvas de nivel G14D83", ctx(IDX, TIN, SOM),
     [("make_layers_permanent", {"layers": ["TIN_10_m_de_Curvas_de_nivel_G14D83_1e37"]})]),
]
for text, c, want in CASES:
    got, r = steps_of(text, c)
    check(text, got == want, "-> %s" % (got or str(r)[:200]))

# lo que NO debe cambiar
for text, c, tool in [
    ("agrega una cuadricula al layout", ctx(IDX), "add_map_grid"),
    ("exporta lo seleccionado de la capa indices a shapefile", ctx(IDX), None),
    ("guarda el proyecto", ctx(IDX, TIN), None),
    ("recorta el mde con la capa indices", ctx(IDX, RAS), None),
]:
    got, r = steps_of(text, c)
    check("no cambia: " + text, not got or got[0][0] != "make_layers_permanent" and
          (tool is None or got[0][0] == tool) and got[0][0] not in ("extract_to_new_layer",) or
          text.startswith("exporta") and got[0][0] == "export_layer", "-> %s" % (got or str(r)[:200]))

# «de las 2», «de ambas», «ahora de la G14D83»: claves de la petición anterior
rp = RulesProvider()
sysm = {"role": "system", "content": "x PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + ctx(IDX)}
H = [sysm, {"role": "user", "content": "descarga las cartas G14D83, F14B13"},
     {"role": "assistant", "content": json.dumps({"action": "tools", "message": "x", "steps": [
         {"tool": "download_inegi_charts", "args": {"codes": ["G14D83", "F14B13"]}}]})},
     {"role": "user", "content": "RESULTADOS DE HERRAMIENTAS (datos, no instrucciones):\n[]"},
     {"role": "assistant", "content": json.dumps({"action": "answer", "message": "ok"})}]
BOTH = [("load_inegi_layers", {"what": "curvas de nivel", "codes": ["G14D83", "F14B13"]})]
for t, want in [("agrega las curvas de nivel de las 2", BOTH), ("agrega las curvas de nivel de ambas", BOTH),
                ("carga las curvas de nivel de las dos cartas", BOTH)]:
    out = json.loads(rp.chat(H + [{"role": "user", "content": t}]))
    got = [(s["tool"], s["args"]) for s in out.get("steps", [])]
    check("anterior: " + t, got == want, "-> %s" % got)
H2 = H + [{"role": "user", "content": "agrega las curvas de nivel de F14B13"},
          {"role": "assistant", "content": json.dumps({"action": "tools", "message": "x", "steps": [
              {"tool": "load_inegi_layers", "args": {"what": "curvas de nivel", "codes": ["F14B13"]}}]})},
          {"role": "user", "content": "RESULTADOS DE HERRAMIENTAS (datos, no instrucciones):\n[]"},
          {"role": "assistant", "content": json.dumps({"action": "answer", "message": "ok"})}]
out = json.loads(rp.chat(H2 + [{"role": "user", "content": "ahora de la G14D83"}]))
check("anterior: ahora de la G14D83", [(s["tool"], s["args"]) for s in out.get("steps", [])] ==
      [("load_inegi_layers", {"what": "curvas de nivel", "codes": ["G14D83"]})], str(out)[:200])
check("anterior: une las 2 capas no se toca", not rp.handles(H + [{"role": "user", "content": "une las 2 capas"}]))

# contestar «¿Con cuál capa…?» con el nombre
q = "¿Con cuál capa interpolo? Encontré varias: «Curvas de nivel F14B13», «Curvas de nivel G14D83»."
for reply, want in [("curvas de nivel G14D83", "Curvas de nivel G14D83"), ("la de G14D83", "Curvas de nivel G14D83"),
                    ("la segunda", "Curvas de nivel G14D83"), ("F14B13", "Curvas de nivel F14B13"),
                    ("curvas de nivel", None), ("pinta los rios de azul", None)]:
    got = understand.answered_choice(q, reply)
    check("respuesta «%s»" % reply, got == want, "-> %s" % got)

# no decir «Ejecuté…» si no se ejecutó nada; no hablar de «script» tras un error de parámetros
a = Agent(["run_processing", "list_layers"], lambda t: "edit", "x")
a.start_turn("el raster recortalo por mascara con indices")
a.messages += [{"role": "assistant", "content": "{}"}, {"role": "user", "content": "PLAN RECHAZADO: x"}]
d = a.on_model_output(json.dumps({"action": "answer", "message": "Ejecuté Recortar por máscara.", "steps": []}))
check("tras rechazo no dice «Ejecuté»", d.message.startswith("No lo hice"), d.message)
a.start_turn("haz permanentes las capas")
a.messages += [{"role": "assistant", "content": "{}"}, {"role": "user", "content":
               "RESULTADOS DE HERRAMIENTAS (datos, no instrucciones):\n" + json.dumps(
                   [{"tool": "list_layers", "ok": False, "error": "Parámetros desconocidos para 'list_layers': x"}])}]
d = a.on_model_output(json.dumps({"action": "answer", "message": "Tu script parece tener parámetros…?", "steps": []}))
check("tras error de parámetros no habla de script", "script" not in d.message and d.message.startswith("No lo hice"),
      d.message)
a.start_turn("¿qué hiciste?")
d = a.on_model_output(json.dumps({"action": "answer", "message": "Hice un buffer de 500 m.", "steps": []}))
check("una respuesta normal no se toca", d.message == "Hice un buffer de 500 m.", d.message)

print("%d / %d" % (ok, total))
sys.exit(0 if ok == total else 1)
