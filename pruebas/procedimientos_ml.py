"""Procedimientos (2.63.0): grabar, revisar archivos ajenos, dar otros datos, frases y traducciones, sin QGIS."""
import copy
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from owen.core import guards, i18n, procedures as P
from owen.core.schema import Step
from owen.providers import translate_rules
from owen.providers.rules import parse_intent

i18n._STATE["lang"] = "es"
CTX = ("SRC del mapa: EPSG:6372\n- Escuelas [id=esc1] vector/Point, SRC EPSG:6372, visible, 20 entidades, campos: nivel:String\n"
       "- Municipios [id=mun1] vector/Polygon, SRC EPSG:6372, visible, 43 entidades, campos: NOMGEO:String\n"
       "- Hospitales [id=hos1] vector/Point, SRC EPSG:6372, visible, 8 entidades, campos: tipo:String\nLayouts: ninguno\n")
ok = n = 0


def check(name, good, extra=""):
    global ok, n
    n, ok = n + 1, ok + bool(good)
    if not good:
        print("MAL", name, str(extra)[:600])


def fails(func, *args, **kw):
    try:
        func(*args, **kw)
    except P.ProcedureError as exc:
        return str(exc)
    return ""


ESC = {"id": "esc1", "name": "Escuelas", "kind": "point", "fields": ["nivel"]}
MUN = {"id": "mun1", "name": "Municipios", "kind": "polygon", "fields": ["NOMGEO"]}
HOS = {"id": "hos1", "name": "Hospitales", "kind": "point", "fields": ["tipo", "nivel"]}
rec = P.Recorder()
rec.begin()
rec.note("list_layers", {}, {}, [])
rec.note("buffer_layer", {"layer": "esc1", "distance": 200}, {"esc1": ESC}, [("b1", "Escuelas 200 m")])
rec.note("clip_layer", {"layer": "Escuelas 200 m", "mask": "Municipios"}, {"Municipios": MUN, "Escuelas 200 m": dict(MUN, id="b1", name="Escuelas 200 m")},
         [("c1", "Recorte")])
rec.note("set_categorized_style", {"layer": "esc1", "field": "nivel"}, {"esc1": ESC}, [])
rec.note("design_map", {"title": "Municipios", "layer": "c1", "layers": ["c1", "b1"]}, {"c1": dict(MUN, id="c1"), "b1": dict(MUN, id="b1")}, [],
         {"layout": "Municipios"})
rec.note("export_layout", {"layout": "Municipios", "path": "D:/Descargas/mapa.pdf"}, {}, [])
proc = P.build(rec.last(), "Zona de escuelas", "Escuelas cerca", "", "2.63.0", "2026-12-22")
A = [s["args"] for s in proc["pasos"]]
kinds = {e["id"]: e for e in proc["entradas"]}
check("se salta las consultas", [s["tool"] for s in proc["pasos"]][0] == "buffer_layer" and len(A) == 5)
check("capa de entrada", A[0] == {"layer": "{capa1}", "distance": "{distance}"}, A[0])
check("resultado por nombre", A[1] == {"layer": "{paso-1.1}", "mask": "{capa2}"}, A[1])
check("campo exigido", kinds["capa1"]["campos"] == ["nivel"] and A[2]["field"] == "nivel", kinds)
check("un título igual a una capa sigue siendo texto", A[3]["title"] == "{title}" and A[3]["layer"] == "{paso-2.1}" and A[3]["layers"] == ["{paso-2.1}", "{paso-3.1}"], A[3])
check("layout y archivo", A[4] == {"layout": "{title}", "path": "{archivo}"}, A[4])
check("tipos de entrada", [kinds[k]["tipo"] for k in ("capa1", "distance", "capa2", "title", "archivo")] == ["capa", "numero", "capa", "texto", "archivo"])
check("sin rutas al compartir", "Descargas" not in json.dumps(P.shareable(proc)) and P.shareable(proc)["huella"] != proc["huella"])
check("describe", all(x in P.describe(proc) for x in ("Zona de escuelas", "puntos con los campos nivel", "Distancia (200)", "guarda archivos")), P.describe(proc))

done = P.fill(proc, [HOS], {"distancia": "300", "archivo": "D:/x.pdf"}, [MUN, HOS, ESC])
check("otra capa y otro valor", done[0]["args"] == {"layer": "hos1", "distance": 300} and done[1]["args"]["mask"] == "mun1", done[:2])
check("título por omisión", done[3]["args"]["title"] == "Municipios")
check("falta campo", "nivel" in fails(P.fill, proc, [dict(HOS, fields=["tipo"])], {}, [MUN, HOS]))
check("capa de otro tipo", "polígonos" in fails(P.fill, proc, [MUN, dict(MUN, id="z")], {}, [MUN]))
check("falta la capa", "Falta una capa de puntos" in fails(P.fill, proc, [], {}, [MUN]))
check("varias posibles: pregunta", "«Hospitales»" in fails(P.fill, proc, [], {}, [MUN, HOS, dict(HOS, id="q", name="Clínicas")]))
check("la activa", P.fill(proc, [], {}, [MUN, HOS, dict(HOS, id="q", name="Clínicas")], "q")[0]["args"]["layer"] == "q")
check("dato que no existe", "no es un dato" in fails(P.fill, proc, [ESC], {"altura": 3}, [MUN, ESC]))
check("número malo", "número" in fails(P.fill, proc, [ESC], {"distance": "mucho"}, [MUN, ESC]))
check("número infinito", "número" in fails(P.fill, proc, [ESC], {"distance": "inf"}, [MUN, ESC]))

one = P.build([dict(tool="buffer_layer", args={"layer": "esc1", "distance": 200}, inputs={"esc1": ESC}, made=[("b1", "Zona")], extra={}),
               dict(tool="polygon_areas", args={"layer": "b1"}, inputs={"b1": dict(MUN, id="b1")}, made=[], extra={})], "Zona")
many = P.fill(one, [ESC, HOS], {}, [ESC, HOS])
check("repite por capa", [s["args"]["layer"] for s in many] == ["esc1", "{paso-1.1}", "hos1", "{paso-1.1}"], many)
check("tope de repeticiones", "máximo" in fails(P.fill, one, [dict(ESC, id=str(i)) for i in range(11)], {}, []))
args = P.resolve(many[1]["args"], 1, [("n9", "Zona")], {})
check("referencia resuelta", args == {"layer": "n9"} and not P.pending(args))
check("la que falta queda pendiente", P.pending(P.resolve({"layer": "{paso-1.2}"}, 1, [("n9", "Zona")], {})))
check("no toca otras distancias", P.resolve({"layer": "{paso-2.1}"}, 1, [("n9", "Z")], {}) == {"layer": "{paso-2.1}"})
check("ruta de un paso", P.resolve(["{paso-1:path}"], 1, [], {"path": "D:/a.gpkg"}) == ["D:/a.gpkg"])
check("orden de las capas nuevas", P.order_made({"layers": ["B"]}, {"1": "A", "2": "B"}) == [("2", "B"), ("1", "A")])
codes = P.build([dict(tool="download_inegi_charts", args={"codes": ["F14B24"]}, inputs={}, made=[], extra={"folder": "D:/x"}),
                 dict(tool="load_inegi_layers", args={"codes": ["F14B24"], "what": "curvas"}, inputs={}, made=[], extra={})], "Carta")
check("la misma clave es una sola entrada", len(codes["entradas"]) == 1 and P.fill(codes, [], {"claves": ["G14D83"]})[1]["args"]["codes"] == ["G14D83"], codes)
two = P.build([dict(tool="buffer_layer", args={"layer": "esc1", "distance": d}, inputs={"esc1": ESC}, made=[], extra={}) for d in (100, 200)], "Dos")
check("dos distancias", [e["nombre"] for e in two["entradas"]][1:] == ["Distancia", "Distancia 2"], two["entradas"])
check("no graba código", "no se puede guardar" in fails(P.build, [dict(tool="run_pyqgis", args={"code": "x"}, inputs={}, made=[], extra={})], "Malo"))
check("no graba contraseñas", "contraseña" in fails(P.build, [dict(tool="load_x", args={"password": "x"}, inputs={}, made=[], extra={})], "Malo"))
check("sin pasos", "Todavía no hay pasos" in fails(P.build, [], "Vacío"))
rec.begin()
rec.note("slope", {"dem": "d"}, {}, [])
check("últimas peticiones", len(rec.last()) == 1 and len(rec.last(2)) == 6)

# ---------------------------------------------------------------- archivos ajenos
tools = {"buffer_layer", "clip_layer", "set_categorized_style", "design_map", "export_layout", "run_processing", "run_pyqgis", "polygon_areas"}
good = P.shareable(proc)
clean = P.check(copy.deepcopy(good), tools, "2.63.0", foreign=True)
check("uno bueno pasa", clean["nombre"] == "Zona de escuelas" and not clean["cambiado"] and clean["origen"] == "archivo")


def bad(change, version="2.63.0"):
    p = copy.deepcopy(good)
    change(p)
    return fails(P.check, p, tools, version, foreign=True)


step = lambda tool, **a: (lambda p: p["pasos"].append({"tool": tool, "args": a}))      # noqa: E731
check("no es un procedimiento", fails(P.check, [1]) and fails(P.check, {"formato": 9}))
check("código", "no se permite" in bad(step("run_pyqgis", code="import os")))
check("herramienta desconocida", "no tiene la herramienta" in bad(step("otra_cosa")))
check("SQL por Processing", "no se permite" in bad(step("run_processing", algorithm="native:postgisexecutesql", parameters={})))
check("guion por Processing", "no se permite" in bad(step("run_processing", algorithm="script:malo", parameters={})))
check("descarga por Processing", "no se permite" in bad(step("run_processing", algorithm="native:filedownloader", parameters={})))
check("opciones de GDAL", "opciones avanzadas" in bad(step("run_processing", algorithm="gdal:cliprasterbyextent", parameters={"EXTRA": "--config X"})))
check("ruta escrita", "ruta" in bad(step("export_layout", path="C:/Windows/x.pdf")) and "ruta" in bad(step("export_layout", path="..\\x.pdf")))
check("ruta dentro de una lista", "ruta" in bad(step("design_map", options=[[{"a": "/etc/passwd"}]])))
check("dirección web", bad(step("design_map", title="<img src='https://x.com/a.png'>")))
check("función que lee el equipo", "escondida" in bad(step("buffer_layer", layer="{capa1}", where="env('PATH') = '1'")))
check("contraseña anidada", "contraseña" in bad(step("design_map", options={"a": [{"password": "x"}]})))
check("entrada que no existe", "no existe" in bad(step("buffer_layer", layer="{capa9}")))
check("resultado que no existe", "no existe" in bad(step("buffer_layer", layer="{paso-9.1}")))
check("versión más nueva", "necesita Owen" in bad(lambda p: p.update(owen_minimo="9.0.0")))
check("nombre con etiquetas", "nombre" in bad(lambda p: p.update(nombre="<b>x</b>")))
check("demasiados pasos", "demasiados" in bad(lambda p: p.update(pasos=p["pasos"] * 20)))
p = copy.deepcopy(good)
p["entradas"][0]["nombre"] = "Otra"
check("avisa si lo cambiaron", P.check(p, tools, "2.63.0", foreign=True)["cambiado"])
p = copy.deepcopy(proc)
check("la ruta ajena no se conserva", next(e for e in P.check(p, tools, "2.63.0", foreign=True)["entradas"] if e["tipo"] == "archivo")["valor"] is None)

root = tempfile.mkdtemp()
P.folder = lambda: root
path = P.save(proc)
check("guardar y leer", P.find("zona de escuelas")[1]["pasos"] == proc["pasos"] and path.endswith(".owen.json"))
check("no reemplaza sin pedirlo", "Ya tienes" in fails(P.save, proc))
P.save(proc, replace=True)
check("guarda la versión anterior", os.path.exists(os.path.join(root, "anteriores", os.path.basename(path))))
P.save(one)
P.save(codes)
open(os.path.join(root, "roto.owen.json"), "w").write("{")
check("salta archivos dañados", len(P.library()) == 3)
check("contexto", P.context_line(P.library()).startswith("Procedimientos guardados (run_procedure): «Carta» (claves)"), P.context_line(P.library()))
check("sin parecido", "Tienes: «Carta»" in fails(P.find, "sismos"))

# ---------------------------------------------------------------- frases
S = [Step("buffer_layer", {"layer": "esc1", "distance": 1}), Step("polygon_areas", {"layer": "{paso-1.1}"})]
check("el plan acepta resultados futuros", guards.check_steps("usa el procedimiento Zona", S, CTX) is None)


def ask(text, lang="es"):
    if lang != "es":
        text = translate_rules.to_spanish(text, lang, CTX) or ""
    out = parse_intent(text, CTX)
    if out and out[0] == "plan":
        s = out[1]["steps"][0]
        return s["tool"], s["args"]
    return out and out[0]


for text, want in [
        ("guarda los pasos como procedimiento «Mapa de zonas»", ("save_procedure", {"name": "Mapa de zonas"})),
        ("guarda lo que hiciste como un procedimiento llamado Mapa de zonas", ("save_procedure", {"name": "Mapa de zonas"})),
        ("guarda las últimas 2 peticiones como procedimiento «Mapa»", ("save_procedure", {"name": "Mapa", "turns": 2})),
        ("guarda los pasos como procedimiento «Mapa» y reemplaza el anterior", ("save_procedure", {"name": "Mapa", "replace": True})),
        ("guarda esto como procedimiento", "ask_info"),
        ("mis procedimientos", ("list_procedures", {})),
        ("¿qué procedimientos tengo?", ("list_procedures", {})),
        ("¿qué hace el procedimiento zona de escuelas?", ("describe_procedure", {"name": "Zona de escuelas"})),
        ("usa el procedimiento Zona de escuelas con Hospitales y Municipios, distancia 300",
         ("run_procedure", {"name": "Zona de escuelas", "layers": ["hos1", "mun1"], "values": {"distance": 300.0}})),
        ("usa el procedimiento «Zona de escuelas» con «Hospitales», «Municipios», title = «Mapa de hospitales»",
         ("run_procedure", {"name": "Zona de escuelas", "layers": ["hos1", "mun1"], "values": {"title": "Mapa de hospitales"}})),
        ("aplica el procedimiento Carta con la G14D83", ("run_procedure", {"name": "Carta", "codes": ["G14D83"]})),
        ("repite el procedimiento Zona con la capa activa", ("run_procedure", {"name": "Zona", "layers": ["capa activa"]})),
        ("usa el procedimiento Zona con Bibliotecas", ("run_procedure", {"name": "Zona", "layers": ["Bibliotecas"]})),
        ("usa el procedimiento Zona con «Bibliotecas»", ("run_procedure", {"name": "Zona", "layers": ["Bibliotecas"]})),
        ("usa el procedimiento Zona con distancia 300", ("run_procedure", {"name": "Zona", "values": {"distance": 300.0}})),
        ("usa el procedimiento inexistente", ("run_procedure", {"name": "inexistente"})),
        ("exporta el procedimiento Zona", ("export_procedure", {"name": "Zona"})),
        ("borra el procedimiento «Zona»", ("delete_procedure", {"name": "Zona"})),
        ("importa el procedimiento «D:/Descargas/mapa bonito.owen.json»", ("preview_procedure_file", {"path": "D:/Descargas/mapa bonito.owen.json"})),
        ("importa un procedimiento", "ask_info")]:
    got = ask(text)
    check(text, got == want, got)
for lang, text, want in [
        ("en", "my procedures", ("list_procedures", {})),
        ("en", "save the steps as procedure «My map»", ("save_procedure", {"name": "My map"})),
        ("en", "run the procedure «Zona de escuelas» with Hospitales and Municipios, distance 300",
         ("run_procedure", {"name": "Zona de escuelas", "layers": ["hos1", "mun1"], "values": {"distance": 300.0}})),
        ("pt", "meus procedimentos", ("list_procedures", {})),
        ("pt", "exporta o procedimento «Zona»", ("export_procedure", {"name": "Zona"})),
        ("fr", "mes procédures", ("list_procedures", {})),
        ("fr", "utilise la procédure «Zona» avec Hospitales", ("run_procedure", {"name": "Zona", "layers": ["hos1"]}))]:
    got = ask(text, lang)
    check(lang + " " + text, got == want, got)
for text in ("¿cuál es el procedimiento para hacer un buffer?", "crea un procedimiento para calcular pendientes", "importalo", "guarda el proyecto"):
    got = ask(text)
    check("no es suyo: " + text, not (isinstance(got, tuple) and "procedure" in got[0]), got)
P.PENDING["path"] = "D:/x.owen.json"
check("impórtalo", ask("impórtalo") == ("import_procedure", {}))
P.PENDING["path"] = None

for lang, word in (("en", "Load it first"), ("pt", "Carregue-a"), ("fr", "Chargez-la")):
    text = i18n.translate_text(fails(P.fill, proc, [], {}, [MUN]), lang)
    check("motivo en " + lang, word in text and "capa" not in text, text)
    text = i18n.translate_text(P.describe(dict(one, pasos=[]), None, None), lang)
    check("ficha en " + lang, "Una capa" not in text and "Necesita" not in text and "Procedimiento " not in text, text)
print("%d / %d" % (ok, n))
sys.exit(ok != n)
