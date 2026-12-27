"""Controles de calidad del agente y del conjunto ampliado sin cargar QGIS."""
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examen.variantes import series
from owen.core import assistant_context as ac, router
from owen.core.agent import Agent, estimate_tokens
from owen.core.schema import Step
from owen.core.scoring import score, args_match
from owen.core.plan_review import review, ToolError
from owen.providers.rules import context_of, parse_intent
from training.specs import load_registry
sys.path.insert(0, str(ROOT / "training"))
from practica_sig import examples

r = load_registry()
count = 0


def check(value):
    global count
    assert value, count
    count += 1


answer = lambda text: json.dumps(dict(action="answer", message=text, steps=[]))
check(not score(answer("Hay 12 entidades"), answer("Hay 999 entidades"))["args"])
check(not args_match(dict(layer="Rios_2025_abcdef"), dict(layer="Rios")))
check(not args_match(dict(DISTANCE=30), dict(DISTANCE=30, DISSOLVE=True)))
check(not args_match(dict(expression="A = 'X'"), dict(expression="A = 'x'")))
check(not args_match(dict(distance=1), dict(distance=True)))
agent = Agent(r.names(), r.risk_of, "")
agent.start_turn("Enumera las capas y guarda la salida")
agent.record_results([dict(tool="list_layers", ok=True, result={}),
                      dict(tool="export_layer", ok=False, error="Disco lleno")])
check("Disco lleno" in agent.on_model_output(answer("Exporté la capa.")).message)
for ref in ("{paso-1.1}", "{paso-0.1}", "{paso-3.0}"):
    try:
        review("capas", [Step("inspect_layer", {"layer": ref})], type("Tools", (), {"registry": r}), r.names())
    except ToolError as exc:
        check("inexistente" in str(exc))
    else:
        raise AssertionError(ref)
cases = series()
check(len(cases) == len(set(q.texto for q in cases)) == len(set(q.id for q in cases)) == 1000)
for text, key in [("Calcula NDVI con Landsat 9", "ndvi"), ("Buffer de 30 m para Caminos", "buffer_layer"),
                  ("Obtén la pendiente del MDE", "slope"), ("Pon estilo por categorías", "set_style")]:
    full = router.tools_text(r, text, api=2)
    small = router.tools_text(r, text, api=2, compact=True)
    print(text, estimate_tokens(full), estimate_tokens(small))
    check(key in small)
    check(len(small) < len(full))
    check("run_pyqgis" not in small)
    check(bool(ac.reference(text)))
check("buffer_layer" not in ac.shortlist(r, "buffer", {"inspect_layer"}, 2))
check(ac.shortlist(r, "buffer", set(), 2) == [])
check("run_pyqgis" not in router.tools_text(r, "código", api=2, compact=True,
                                          available=["inspect_layer", "run_pyqgis"]))
for text in ("haz un mapa para imprimir", "¿cuántas escuelas hay dentro de un polígono?",
             "exporta la capa a un archivo", "clasifica un ráster de uso del suelo"):
    full = router.tools_text(r, text, api=2)
    short = router.tools_text(r, text, api=2, compact=True)
    for line in full.splitlines():
        if line.startswith("- "):
            check(line.partition("]: ")[0] + "]" in short)
    check("run_pyqgis" not in short)
ctx = "- Escuelas [id=e] vector/Point\n- Estados [id=z] vector/Polygon, campos: nombre:String\nVALORES [z] nombre: Colima"
selected = ac.shortlist(r, "¿Cuántas escuelas hay dentro de Colima?", r.names(), 2, context=ctx)
check(selected[:3] == ["extract_to_new_layer", "extract_by_location", "count_features"])
check(len(selected) <= 10 and len(selected) == len(set(selected)))
check(ac.shortlist(r, "¿Cuántas escuelas hay dentro de Colima?", {"count_features"}, 2, context=ctx) == ["count_features"])
text = "Genera un radio de 425 metros en Escuelas y extrae los puntos de Parques que caen dentro."
pair = ctx + "\n- Parques [id=p] vector/Point"
check(ac.shortlist(r, text, r.names(), 2, context=pair)[:2] == ["buffer_layer", "extract_by_location"])
check(ac.shortlist(r, text, {"buffer_layer"}, 2, context=pair) == ["buffer_layer"])
# Cada bloque de práctica incluye seis familias. Verificar también las herramientas posteriores a la primera.
for example in examples(20, 281):
    messages = example["messages"]
    target = json.loads(messages[-1]["content"])
    for step in target["steps"]:
        check(("- " + step["tool"] + "(") in messages[0]["content"])
    if example["meta"]["template"] == "practica_cadena":
        kind, data = parse_intent(messages[-2]["content"], context_of(messages[:-1]))
        check(kind == "plan" and data["steps"] == target["steps"])
print("OK %d BAD 0" % count)
