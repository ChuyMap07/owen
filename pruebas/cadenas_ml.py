"""Los ejemplos de varios pasos: cada `{paso-N.k}` apunta a un paso que sí da una capa, los ids están en el contexto y nada se repite entre particiones."""
import json
from pathlib import Path
import random
import re
import sys

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "training"), str(root)]
import familias_cadenas as F
from examen import preguntas

NO_LAYER = {"polygon_areas", "set_style", "summarize_by_field", "add_calculated_field", "set_labels", "export_layer", "export_layout"}
TOKEN = re.compile(r"\{paso-(\d+)(\.1|:layout)\}")
ok = bad = 0


def check(name, cond, extra=""):
    global ok, bad
    ok, bad = ok + bool(cond), bad + (not cond)
    if not cond:
        print("MAL", name, extra)


groups = [[c for i in range(12) for c in F.examples(s, i, random.Random(s * 100 + i))] for s in (0, 1, 2)] + [F.reserved()]
exam = {q.texto.lower() for q in preguntas.PREGUNTAS}
for g in groups:
    check("todos los temas", {c.topic for c in g} == set(F.TOPICS))
    for c in g:
        check("no es del examen", c.request.lower() not in exam, c.request)
        check("con pasos o pregunta", bool(c.steps) != c.reply.endswith("?"), c.reply)
        if c.steps:
            check("varios pasos", len(c.steps) > 1, c.request)
        ids = set(re.findall(r"\[id=([^\]]+)\]", c.context))
        for n, s in enumerate(c.steps):
            for back, what in TOKEN.findall(json.dumps(s["args"])):
                source = c.steps[n - int(back)]["tool"] if int(back) <= n else None
                good = source == "design_map" if what == ":layout" else source and source not in NO_LAYER | {"design_map"}
                check("el paso da esa salida", good, (c.request, s, source))
            for key in ("layer", "mask", "overlay", "points", "polygons", "raster", "dem", "nir", "near_layer"):
                v = s["args"].get(key)
                check("la capa existe", v is None or TOKEN.fullmatch(v) or v in ids, v)
said = [{c.request for c in g} for g in groups]
check("sin frases compartidas", not any(a & b for i, a in enumerate(said) for b in said[i + 1:]))
print("OK %d BAD %d" % (ok, bad))
sys.exit(1 if bad else 0)
