# Diagrama de pasos, sin QGIS: cajas y conexiones, qué falta repetir, procedimientos y las frases que lo abren.
# Correr desde la raíz:  python3 pruebas/diagrama_ml.py
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from owen.core import procedures as P
from owen.core.diagram import Diagram, DiagramError, locked, wants, wants_run, wants_save
from owen.core.schema import Step

ok = n = 0


def check(name, good, extra=""):
    global ok, n
    n, ok = n + 1, ok + bool(good)
    if not good:
        print("MAL", name, str(extra)[:500])


def raises(func, *args):
    try:
        func(*args)
    except DiagramError as exc:
        return str(exc)
    return ""


ESC = {"id": "esc1", "name": "Escuelas", "kind": "point", "fields": ["nivel"]}
MUN = {"id": "mun1", "name": "Municipios", "kind": "polygon", "fields": ["NOMGEO"]}
BUF = {"id": "b1", "name": "Buffer", "kind": "polygon", "fields": []}
INFOS = {"esc1": ESC, "mun1": MUN}


def worked():
    """Dos pasos encadenados ya ejecutados: Escuelas → buffer → recorte con Municipios."""
    d = Diagram()
    d.begin("Zona de las escuelas")
    steps = [Step("buffer_layer", {"layer": "Escuelas", "distance": 500}), Step("clip_layer", {"layer": "{paso-1.1}", "mask": "Municipios"})]
    d.propose(steps, [{"Escuelas": ESC}, {"Municipios": MUN}])
    check("la propuesta se dibuja punteada", [b["state"] for b in d.boxes] == ["offer", "offer"])
    ids = [i for i, _known in d.take(steps)]
    check("al aceptar son las mismas cajas", len(d.boxes) == 2 and list(ids) == [b["id"] for b in d.boxes], ids)
    d.start(ids[0])
    check("se ve cuál trabaja", d.box(ids[0])["state"] == "run")
    d.done(ids[0], steps[0].args, {"Escuelas": ESC}, [("b1", "Buffer")], {})
    d.done(ids[1], {"layer": "b1", "mask": "Municipios"}, {"b1": BUF, "Municipios": MUN}, [("c1", "Recorte")], {})
    return d, ids


d, (one, two) = worked()
check("la capa del paso anterior queda como conexión", d.box(two)["args"]["layer"] == "{sale-%d.1}" % one, d.box(two)["args"])
check("lo demás es una capa fija", d.box(two)["args"]["mask"] == "mun1", d.box(two)["args"])
g = d.graph()
b1, b2 = g["nodes"]["b%d" % one], g["nodes"]["b%d" % two]
check("se lee de izquierda a derecha", b1["x"] < b2["x"])
check("cada cosa en su lugar", len({(x["x"], x["y"]) for x in g["nodes"].values()}) == len(g["nodes"]))
check("una franja por petición", [x["title"] for x in g["bands"]] == ["Zona de las escuelas"], g["bands"])
check("nada pendiente", not d.dirty())

# cambiar un dato: esa caja y las que usan su resultado quedan por ejecutar
d.set(one, ("distance",), 800)
check("cambio en cadena", d.dirty() == {one, two}, d.dirty())
steps, order = d.compile(d.dirty(), lambda _i: True)[:2]
check("se repite encadenado", [s.tool if hasattr(s, "tool") else s["tool"] for s in steps] == ["buffer_layer", "clip_layer"], steps)
check("el segundo usa el resultado nuevo", "{paso-1.1}" in str(steps[1].args if hasattr(steps[1], "args") else steps[1]), steps[1])
check("deshacer", d.can_undo() and (d.undo() or True) and d.box(one)["args"]["distance"] == 500 and not d.dirty())
check("si la capa anterior ya no existe, lo dice", raises(d.compile, [two], lambda i: i != "b1") != "" or len(d.compile([two], lambda i: i != "b1")[0]) == 2)

# conexiones
check("sin vueltas en círculo", raises(d.set, one, ("layer",), "{sale-%d.1}" % two))
copy = d.duplicate(two)
check("duplicar", (copy or d.boxes[-1]["id"]) and len(d.boxes) == 3 and d.boxes[-1]["state"] == "new")
d.remove([one])
check("quitar una caja deja su capa a las demás", "{sale-%d" % one not in str(d.box(two)["args"]), d.box(two)["args"])
new = d.add("centroids", {"layer": "{sale-%d.1}" % two}, "Tus pasos")
check("agregar una caja", d.parents(d.box(new)) and two in d.parents(d.box(new)), d.parents(d.box(new)))
d.clear()
check("vaciar se puede deshacer", not d.boxes and d.can_undo() and (d.undo() or True) and d.boxes)

# rechazar y fallar
d = Diagram()
d.begin("x")
d.propose([Step("buffer_layer", {"layer": "Escuelas", "distance": 1})], [{"Escuelas": ESC}])
d.reject()
check("un plan cancelado no deja cajas", d.boxes == [], d.boxes)
ids = [i for i, _known in d.take([Step("buffer_layer", {"layer": "Escuelas", "distance": 1})], [{"Escuelas": ESC}])]
d.fail(ids[0], "No encontré la capa")
check("el error se ve en la caja", d.box(ids[0])["state"] == "error" and "capa" in d.box(ids[0])["error"])

# procedimientos: guardar y abrir
d, (one, two) = worked()
proc = P.check(P.build(d.records(INFOS.get), "Zona"))
check("se guarda como procedimiento", proc["pasos"][1]["args"]["layer"] == "{paso-1.1}" and "esc1" not in str(proc), proc)
e = Diagram()
ids = e.load(proc, lambda entry: next((x for x in INFOS.values() if x["name"] == entry["nombre"]), None))
check("se abre como cajas", [b["tool"] for b in e.boxes] == ["buffer_layer", "clip_layer"] and e.box(ids[1])["args"]["layer"] == "{sale-%d.1}" % ids[0], e.boxes)
check("con las capas del proyecto", e.box(ids[0])["args"]["layer"] == "esc1", e.box(ids[0])["args"])
check("listas para ejecutar", e.dirty() == set(ids))
e = Diagram()
ids = e.load(proc)
check("sin capas parecidas queda el hueco", not e.box(ids[0])["args"].get("layer"), e.box(ids[0])["args"])
check("código y SQL no se repiten desde aquí", locked("run_pyqgis") and not locked("buffer_layer"))

# frases
for text in ("abre el diagrama", "muéstrame el diagrama", "abre el diagrama de los pasos", "ver mapa mental de lo que hiciste", "show me the diagram",
             "quiero ver el diagrama", "abra o diagrama", "ouvre le diagramme"):
    check("lo abre: " + text, wants(text) == "", wants(text))
check("procedimiento como diagrama", wants("abre el procedimiento «Zona de X» como diagrama") == "Zona de X", wants("abre el procedimiento «Zona de X» como diagrama"))
check("diagrama del procedimiento", wants("abre el diagrama del procedimiento «Zona de X»") == "Zona de X")
for text in ("abre el diagrama ombrotérmico", "haz un diagrama de pastel", "ver el diagrama de dispersión", "abre la capa diagrama",
             "pon diagramas de barras en Municipios", "haz un buffer de 500 m", "usa el procedimiento «Zona»"):
    check("no es esto: " + text, wants(text) is None, wants(text))
for text in ("ejecuta el diagrama", "Corre el diagrama por favor", "haz lo que está en el diagrama", "ejecuta los pasos del diagrama", "haz el diagrama", "repite el diagrama",
             "¿puedes ejecutar mi diagrama?", "ejecuta los cambios del diagrama", "run the diagram", "execute o diagrama", "lance le diagramme"):
    check("lo ejecuta: " + text, wants_run(text) == "" and wants(text) is None, (wants_run(text), wants(text)))
for text in ("ejecuta todo el diagrama", "ejecuta el diagrama completo", "corre el diagrama desde el principio"):
    check("completo: " + text, wants_run(text) == "all", wants_run(text))
for text in ("ejecútalo", "hazlo", "córrelo ya", "ok, hazlo", "run it"):
    check("sólo si el diagrama espera: " + text, wants_run(text) is None and wants_run(text, True) == "", wants_run(text, True))
for text in ("haz un diagrama de pastel", "haz el diagrama ombrotérmico de Reynosa", "haz un diagrama de barras", "abre el diagrama", "hazlo más grande", "ejecuta el script"):
    check("no lo ejecuta: " + text, wants_run(text, True) is None, wants_run(text, True))
for text, want in (("guarda el diagrama", ("nombre", "")), ("guarda el diagrama como «Zona Norte»", ("nombre", "Zona Norte")), ("Guarda el diagrama con el nombre Mis Escuelas.", ("nombre", "Mis Escuelas")),
                   ("guarda el diagrama como imagen", ("imagen", "")), ("save the diagram as Zone A", ("nombre", "Zone A")), ("guarda este diagrama como procedimiento «X1»", ("nombre", "X1"))):
    check("lo guarda: " + text, wants_save(text) == want, wants_save(text))
for text in ("guarda el diagrama ombrotérmico", "guarda los pasos como procedimiento «X»", "guarda el proyecto"):
    check("no lo guarda: " + text, wants_save(text) is None, wants_save(text))

for text in ("Haz un diagrama de lo que hiciste", "hazme un diagrama con los pasos que hiciste", "muéstrame los pasos como diagrama", "pon lo que hiciste en un diagrama",
             "enséñame los pasos en un mapa mental", "¿Puedes hacer un diagrama de esos pasos?", "convierte los pasos en diagrama", "quiero ver lo que hiciste como diagrama", "crea un mapa mental de los pasos",
             "make a diagram of what you did", "show me the steps as a diagram", "faça um diagrama do que você fez", "fais un diagramme de ce que tu as fait"):
    check("lo ya hecho como diagrama: " + text, wants(text) == "", wants(text))
for text in ("haz un diagrama de pastel de la población", "haz un diagrama de los municipios", "guarda los pasos como procedimiento", "haz un diagrama de flujo de la cuenca", "crea un diagrama ombrotérmico", "haz el diagrama"):
    check("no es lo ya hecho: " + text, wants(text) is None, wants(text))

# dentro del proyecto: ida y vuelta, y archivos ajenos o rotos
d, (one, two) = worked()
d.pos["b1"] = (5.0, 6.0)
code = d._new("run_pyqgis", {"code": "import os"}, d.turns[0]["id"], "ok")
text = d.dump()
check("sin código en el proyecto", "import os" not in text and text)
e = Diagram()
check("vuelve", e.restore(text) == 3 and [b["args"] for b in e.boxes[:2]] == [b["args"] for b in d.boxes[:2]] and e.pos == {"b1": (5.0, 6.0)} and not e.dirty())
check("las cajas nuevas siguen la cuenta", e.add("centroids", {}) == 4 and all(b.get("foreign") for b in e.boxes[:3]))
check("herramientas que no existen se quitan", e.restore(text, {"clip_layer"}) == 1 and e.boxes[0]["args"]["layer"] == "", e.boxes)
bad = text.replace('"mun1"', '"/vsicurl/http://x.y/z"')
e.restore(bad)
check("fuentes escondidas no pasan", "vsicurl" not in str([b["args"] for b in e.boxes]), e.boxes)
alg = json.dumps({"formato": 1, "peticiones": [{"id": 1, "title": "x"}], "lugares": {}, "cajas": [{"id": 1, "tool": "run_processing", "turn": 1, "state": "new", "made": [],
                 "extra": {}, "inputs": {}, "args": {"algorithm": "native:filedownloader", "parameters": {"URL": "http://x"}}}]})
check("algoritmos que no se permiten", e.restore(alg) == 0)
loop = text.replace('"layer":"esc1"', '"layer":"{sale-2.1}"')
check("en círculo no se abre", e.restore(loop) == 0 and not e.boxes)
for junk in ("", "{", "[]", "null", '{"formato":1}', '{"formato":1,"peticiones":[],"cajas":[1],"lugares":{}}', '{"formato":2}'):
    check("archivo roto: " + junk, e.restore(junk) == 0 and not e.boxes)

# al abrirlo por nombre conserva los grupos
d, ids = worked()
d.begin("Otra petición")
d.done(d.take([Step("centroids", {"layer": "Municipios"})], [{"Municipios": MUN}])[0][0], {"layer": "Municipios"}, {"Municipios": MUN}, [("k1", "Centros")], {})
raw = P.build(d.records(INFOS.get), "Todo")
raw["grupos"] = d.groups()
e = Diagram()
e.load(P.check(raw))
check("conserva las franjas", [t["title"] for t in e.turns] == ["Zona de las escuelas", "Otra petición"], e.turns)
print("%d / %d" % (ok, n))
sys.exit(ok != n)
