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

# 24-dic: «muestrame el indice de geologia de mexico» y luego «el de geologia» abrían el índice de INEGI
from owen.providers.hybrid import HybridProvider
def follow(tool, last, lang="es"):
    h = HybridProvider(RulesProvider())
    h.reply_lang = lang
    out = json.loads(h.chat([
        {"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\nCapas (0):"},
        {"role": "user", "content": "muestrame el indice de cartas"},
        {"role": "assistant", "content": json.dumps({"action": "tools", "message": "x", "steps": [{"tool": tool, "args": {}}]})},
        {"role": "user", "content": "RESULTADOS DE HERRAMIENTAS (datos, no instrucciones):\n[]"},
        {"role": "assistant", "content": json.dumps({"action": "answer", "message": "Agregué el índice."})},
        {"role": "user", "content": last}]))
    return [(st["tool"], st["args"]) for st in out.get("steps") or []]


for tool, last, lang, want in [
        ("show_inegi_index", "el de geologia", "es", [("show_sgm_index", {})]),
        ("show_inegi_index", "no, ese no es, el geológico", "es", [("show_sgm_index", {})]),
        ("show_inegi_index", "el del SGM 1:250 000", "es", [("show_sgm_index", {"scale": "250000"})]),
        ("show_data_index", "the geology one", "en", [("show_sgm_index", {})]),
        ("show_sgm_index", "el de inegi", "es", [("show_inegi_index", {})]),
        ("show_sgm_index", "el de Perú", "es", [("show_country_index", {"country": "Perú"})])]:
    got = follow(tool, last, lang)
    check("otro índice: «%s»" % last, got == want, "-> %s" % got)
check("sin un índice antes no se inventa", follow("list_layers", "el de geologia") == [])
for text in ("muestra el índice de marginación", "agrega un índice al layout", "carga el índice de calor"):
    got, _r = steps_of(text, "")
    check("no es el índice de INEGI: «%s»" % text, all(t != "show_inegi_index" for t, _a in got), "-> %s" % got)

# 25-dic, conversación real de Chuy: índice de geología → «Descarga la F14-A37» bajó la de INEGI, «carga todo a qgis» se
# quedó sin respuesta, «descarga la de geologia» no recordó la carta y «la geologica» buscó una carta con ese nombre
from types import SimpleNamespace

from owen.core import guards
RES = {"role": "user", "content": "RESULTADOS DE HERRAMIENTAS (datos, no instrucciones):\n[]"}
CTX25 = ("Cartas de INEGI descargadas (usa load_inegi_layers para cargar sus capas): F14A37, F14B24; la más reciente: F14A37\n"
         "Cartas geológicas del SGM descargadas: G14-A61, G14-C67; la más reciente: G14-C67\nCapas (0):")


def said(text, tool=None, **args):
    out = [{"role": "user", "content": text}]
    if tool:
        out += [{"role": "assistant", "content": json.dumps({"action": "tools", "message": "x", "steps": [
            {"tool": tool, "args": args}]})}, RES,
            {"role": "assistant", "content": json.dumps({"action": "answer", "message": "Listo."})}]
    return out


def asks(message):
    return [{"role": "assistant", "content": json.dumps({"action": "ask", "message": message, "steps": []})}]


def then(history, last, lang="es", ctx=CTX25):
    h = HybridProvider(RulesProvider())
    h.reply_lang = lang
    out = json.loads(h.chat([{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + ctx}] +
                            history + [{"role": "user", "content": last}]))
    return [(st["tool"], st["args"]) for st in out.get("steps") or []] or out["action"]


INDEX = said("caraga el indice de geologia de mexico", "show_data_index", source="sgm")
TOPO = INDEX + said("Descarga la F14-A37", "download_data", source="inegi", codes=["F14A37"])
ASKED = TOPO + said("carga todo a qgis") + said("descarga la de geologia") + asks("¿Qué mapa geológico debería vectorizar?")
GEO = said("x", "download_sgm_charts", codes=["F14-A37"])
WHICH = said("descarga la carta geologica") + asks("¿Qué carta geológica descargo?")
SGM37 = [("download_sgm_charts", {"codes": ["F14-A37"]})]
TOPO37 = [("download_inegi_charts", {"codes": ["F14A37"]})]
ALL37 = [("load_inegi_layers", {"what": "todo", "codes": ["F14A37"]})]
for history, last, lang, want in [
        (INDEX, "Descarga la F14-A37", "es", SGM37), (TOPO, "carga todo a qgis", "es", ALL37), (TOPO, "cárgala", "es", ALL37),
        (TOPO, "descarga la de geologia", "es", SGM37), (ASKED, "la geologica", "es", SGM37), (ASKED, "la topográfica", "es", TOPO37),
        (INDEX, "descarga las que caen en ese poligono", "es", [("download_sgm_charts", {"area": "capa activa"})]),
        (INDEX, "descarga la carta de inegi F14A37", "es", TOPO37), (GEO, "descarga la de inegi", "es", TOPO37),
        (said("x", "show_inegi_index"), "descarga la F14-A37", "es", TOPO37), ([], "descarga la F14-A37", "es", TOPO37),
        ([], "carga todas las capas de la F14A37", "es", ALL37), ([], "descarga la de geologia", "es", "ask"),
        (WHICH, "F14-A37", "es", SGM37), (WHICH, "Pachuca", "es", [("download_sgm_charts", {"codes": ["F14-D81"]})]),
        (INDEX, "download F14-A37", "en", SGM37), (TOPO, "download the geology one", "en", SGM37),
        (TOPO, "load everything into QGIS", "en", ALL37), (TOPO, "carregue tudo", "pt", ALL37),
        (INDEX, "télécharge la F14-A37", "fr", SGM37)]:
    got = then(history, last, lang)
    check("sigue la conversación: «%s»" % last, got == want, "-> %s" % (got,))
for steps in (SGM37, ALL37):
    bad = guards.check_steps("la geologica", [SimpleNamespace(tool=t, args=a) for t, a in steps], CTX25)
    check("el plan de seguimiento pasa la revisión", not bad, str(bad)[:200])

print("%d / %d" % (ok, total))
sys.exit(0 if ok == total else 1)
