"""Carbono forestal sin QGIS: ecuaciones, cuentas a mano, el Excel recalculado y las frases en es/en/pt/fr.
Correr desde la raíz: python3 pruebas/carbono_ml.py"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ["OWEN_STRICT_RULES"] = "1"
from owen.core import carbon_excel as X, forest_carbon as F, guards, i18n, router
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider

ok = bad = 0


def check(name, got, want=True):
    global ok, bad
    if got == want:
        ok += 1
    else:
        bad += 1
        print("MAL", name, "->", got, "esperado", want)


def near(name, got, want, tol=1e-6):
    check("%s (%r ≈ %r)" % (name, got, want), got is not None and abs(got - want) <= tol)


def fails(name, fn, text):
    try:
        fn()
    except F.CarbonError as exc:
        check(name + ": " + str(exc), text in str(exc))
    else:
        check(name + ": debía avisar", False)


# ------------------------------------------------------------------------------- ecuaciones
E = lambda t: F.equations(t)[0][1]  # noqa: E731
near("Chave 2014 con D=30, H=20, R=0.6", E(F.CHAVE)(30, 20, .6), .0673 * (.6 * 900 * 20) ** .976)
near("coma decimal y superíndice", E("B = 0,5·D² + 1,5")(10), 51.5)
near("signo y potencia", E("-D^2 + 200")(10), 100)
near("logaritmo natural", E("exp(-2.134 + 2.53*ln(D))")(10), math.exp(-2.134 + 2.53 * math.log(10)))
eqs = F.equations("Pinus: 0.1*D^2; Pinus patula: 0.2*D^2; otras: 0.3*D^2")
check("la especie más precisa", [F.pick(eqs, s)(10) for s in ("Pinus patula", "Pinus teocote", "Quercus", "", "Pinusoides x")], [20.0, 10.0, 30.0, 30.0, 30.0])
fails("log ambiguo", lambda: E("10^(log(D))"), "ln")
for evil in ("__import__('os').system('x')", "D.real", "(lambda: 1)()", "[D for D in (1,)]", "exp(D, 1)", "D if D else 1", "'a'*D", "D**True", "foo(D)", "D+", "5"):
    fails("no es una cuenta", lambda e=evil: E(e), "")
fails("número enorme no traba", lambda: E("9^9^9^9*D")(10), "no da una biomasa válida")
fails("biomasa negativa", lambda: E("D-100")(10), "no da una biomasa válida")
fails("ecuación repetida", lambda: F.equations("Pinus: D; pinus: 2*D"), "dos ecuaciones")

# ------------------------------------------------------------------------------- lectura de datos
for text, want in (("parcelas de 400 m²", 400), ("400 m2", 400), ("20 x 20 m", 400), ("de 10m x 50m", 500), ("radio de 11.28 m", 399.73), ("17,84 m de radio", 999.86), ("1000 metros cuadrados", 1000),
                   ("0.5 ha", None), ("árboles de 30 cm", None), ("", None), ("plots of 400 square meters", 400)):
    check("tamaño: " + text, F.parse_area(text), want)
for text, want in (("selva seca", "selva_seca"), ("bosque tropical húmedo", "selva_humeda"), ("selva subhúmeda", "selva_subhumeda"), ("tropical dry forest", "selva_seca"), ("floresta tropical úmida", "selva_humeda"),
                   ("forêt tropicale sèche", "selva_seca"), ("bosque mesófilo", "montana_tropical"), ("bosque templado de coníferas", "templado_coniferas"), ("bosque de pino", None), ("montana_tropical", "montana_tropical"),
                   ("rainforest", "selva_humeda"), ("selva", None)):
    check("zona: " + text, F.zone_in(text), want)
check("vivo o muerto", [F.is_dead(v, c) for v, c in (("Vivo", "cond"), ("muerto en pie", "cond"), (1, "muerto"), (0, "muerto"), (1, "vivo"), (1, "cond"), ("raro", "cond"))], [False, True, True, False, False, None, None])
check("campos", [F.guess(["fid", "Parcela", "DAP_cm", "Altura", "Especie", "dens_mad", "densidad"], k) for k in ("plot", "dbh", "height", "species", "density", "status")],
      ["Parcela", "DAP_cm", "Altura", "Especie", "densidad", None])

# ------------------------------------------------------------------------------- cuentas hechas a mano
flat = F.equations("100+0*D")                                   # cada árbol pesa 100 kg
tree = lambda p, n=1, **k: [dict(plot=p, d=20.0, area=400.0, **k) for _ in range(n)]  # noqa: E731
rows, notes, _fit = F.prepare(tree("1", 4) + tree("01", 8) + tree("2", 12), flat)
plots = {"1": {}, "01": {}, "2": {}, "vacía": {}}
r = F.compute(rows, plots, {"": 100.0}, (0.25, 0.5))
by = {p["plot"]: p for p in r["plots"]}
near("4 árboles de 100 kg en 400 m² son 10 t/ha", by["1"]["agb"], 10)
near("«1» y «01» son parcelas distintas", by["01"]["agb"], 20)
near("raíces y carbono", by["2"]["total"], 30 * 1.25 * .47)
near("una parcela vacía cuenta como cero", r["strata"][0]["mean"], 15 * 1.25 * .47)
near("CO₂e", r["total"]["co2"], 15 * 1.25 * .47 * 100 * 44 / 12)
sd = .5875 * math.sqrt((25 + 25 + 225 + 225) / 3.0)
near("margen del 95 % con t de Student", r["strata"][0]["half"], 3.182446 * sd / 2, 1e-4)
near("t con muchas parcelas", F.t95(100), 1.98397, 1e-4)
near("raíces de un bosque denso", F.compute(tree("a", 60, kg=100.0), {"a": {}}, {}, (0.25, 0.5))["plots"][0]["raices"], 150 * .5 * .47)
check("una sola parcela no tiene margen", F.compute(tree("a", 1, kg=1.0), {"a": {}}, {"": 1.0})["strata"][0]["half"], None)
r = F.compute([dict(t, dead=i % 2 == 0) for i, t in enumerate(tree("a", 4, kg=100.0))], {"a": {"litter": 3.0, "soil": None}}, {"": None})
check("reservorios: el suelo sin dato no entra y las raíces sin zona tampoco", r["pools"], ["aerea", "muerta", "hojarasca"])
near("muertos en pie aparte", r["plots"][0]["muerta"], 5 * .47)
check("sin superficie no hay total", r["total"], None)
two = F.compute(tree("a", 4, kg=100.0) + tree("b", 8, kg=100.0) + tree("c", 40, kg=100.0) + tree("d", 44, kg=100.0),
                {"a": {"stratum": "S"}, "b": {"stratum": "S"}, "c": {"stratum": "T"}, "d": {"stratum": "T"}}, {"S": 900.0, "T": 100.0})
near("estratos: manda la superficie y no el número de parcelas", two["total"]["c"], (15 * 900 + 105 * 100) * .47)
near("margen combinado", two["total"]["half"], F.t95(2) * .47 * math.sqrt((900 * 5) ** 2 + (100 * 5) ** 2), 1e-6)
nested = F.compute([dict(plot="a", kg=100.0, area=400.0), dict(plot="a", kg=10.0, area=40.0)], {"a": {}}, {})
near("subparcelas de otro tamaño", nested["plots"][0]["agb"], 5)

P = F.prepare
fails("sin diámetro", lambda: P(tree("a") + [dict(plot="b", d=None, area=400.0)], flat), "sin diámetro")
fails("sin parcela", lambda: P(tree(""), flat), "sin parcela")
fails("diámetro en metros", lambda: P([dict(plot="a", d=.3, area=400.0)], flat), "metros")
fails("diámetro en milímetros", lambda: P([dict(plot="a", d=300., area=400.0)], flat), "milímetros")
fails("sin tamaño", lambda: P([dict(plot="a", d=30., area=None)], flat), "tamaño de la parcela")
fails("especie sin ecuación", lambda: P(tree("a", species="Alnus"), F.equations("Pinus: D")), "Alnus")
fails("densidad en kg/m³", lambda: P(tree("a", r=600., h=10.), F.equations(F.CHAVE)), "kg/m³")
fails("sin densidad", lambda: P(tree("a", h=10.), F.equations(F.CHAVE)), "densidad")
fails("sin alturas", lambda: P(tree("a", r=.6), F.equations(F.CHAVE)), "altura")
fails("resultado absurdo", lambda: P(tree("a"), F.equations("D^6")), "toneladas")
pairs = [dict(plot="a", d=10. + i, h=2 * (10. + i) ** .5, area=400.0) for i in range(20)] + tree("a")
got, notes, fit = P(pairs, F.equations("D*H"))
near("altura que faltaba", got[-1]["h"], 2 * 20 ** .5, 1e-6)
check("y lo dice", "Estimé la altura de 1 árbol" in notes[0])

# ------------------------------------------------------------------------------- el libro de Excel
from openpyxl import load_workbook
trees = [dict(plot=k, d=10. + 3 * i, h=None if i == 3 else 2 * (10. + 3 * i) ** .6, r=.6 if i % 2 else None, species="=1+1" if i == 1 else "Pinus" if i % 3 else "Quercus", area=400., dead=i == 5)
         for k in ("1", "01", "9", "10") for i in range(9)]
base = {k: dict(stratum=s, deadwood=1.5, litter=2. + i, soil=40. - i) for i, (k, s) in enumerate((("1", "A"), ("01", "A"), ("9", "B*"), ("10", "B*"), ("sin árboles", "A")))}
eqs = F.equations("Pinus: 0.084*D^2.475; otras: " + F.CHAVE)
done, notes, fit = P(trees, eqs, .5)
res = F.compute(done, base, {"A": 120., "B*": 35.5}, (.334, .379))
meta = dict(cf=.47, ratios=(.334, .379), zone="selva_seca", equations=[(k, e.text) for k, e in eqs], fit=fit, notes=notes, plots=base, area_text="400 m²", source="prueba")
with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, "c.xlsx")
    X.write(path, "=1+1", res, done, meta)
    wb = load_workbook(path)
    check("hojas", wb.sheetnames, ["Resumen", "Parcelas", "Árboles", "Método"])
    check("un texto de los datos nunca es fórmula", (wb["Resumen"]["A1"].data_type, [c.data_type for c in wb["Árboles"]["B"] if c.value == "=1+1"][:1]), ("s", ["s"]))
    check("dice de dónde sale la relación de raíces", "cuadro 4.4" in wb["Método"]["C7"].value)
    text = " ".join(str(c.value) for row in wb["Método"].iter_rows() for c in row)
    check("cita la guía de la FAO y a Chave", "Datos que cuentan" in text and "Chave" in text)
    office = shutil.which("soffice")
    if office:                                       # donde hay LibreOffice, el libro se recalcula y debe dar lo mismo que Owen
        subprocess.run([office, "-env:UserInstallation=file://" + folder + "/perfil", "--headless", "--convert-to", "xlsx", "--outdir", folder + "/r", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
        calc = load_workbook(folder + "/r/c.xlsx", data_only=True)
        ws = calc["Resumen"]
        for i, s in enumerate(res["strata"], 5):
            near("Excel: media de " + s["name"], ws["D%d" % i].value, s["mean"], 1e-6)
            near("Excel: margen de " + s["name"], ws["G%d" % i].value, s["half"], 1e-3)
        near("Excel: total", ws["K7"].value, res["total"]["c"], 1e-4)
        near("Excel: CO₂e", ws["L7"].value, res["total"]["co2"], 1e-3)
        near("Excel: margen del total", ws["H7"].value, res["total"]["error"], 1e-3)
        near("Excel: madera muerta", ws["D11"].value, res["strata"][0]["pools"]["muerta"], 1e-6)
        check("sin errores de fórmula", [c.coordinate for sheet in calc for row in sheet.iter_rows() for c in row if c.data_type == "e"], [])
    bare = F.compute([dict(t, dead=None) for t in done], {k: {} for k in base}, {})
    X.write(path, "sin nada más", bare, done, dict(meta, ratios=None, zone=None, plots={k: {} for k in base}))
    check("dice lo que falta", all(w in load_workbook(path)["Resumen"]["A2"].value for w in ("NO incluidos", "raíces", "madera muerta", "hojarasca", "suelo")))

# ------------------------------------------------------------------------------- frases
BASE = """Capas del proyecto (de arriba a abajo):
- Árboles medidos [id=arb] vector/Point, campos: fid:Integer64, parcela:String, especie:String, dap:Real, altura:Real, densidad:Real
- Municipios [id=mun] vector/Polygon, campos: NOMGEO:String, POBTOT:Integer
- Escuelas [id=esc] vector/Point, campos: nombre:String, nivel:String
Capa activa: Municipios [id=mun]
"""
FULL = BASE.replace("- Municipios", "- Sitios de muestreo [id=sit] vector/Point, campos: parcela:String, hojarasca:Real\n- Tipos de bosque [id=tip] vector/Polygon, campos: tipo:String\n- Municipios")
NONE_ = "\n".join(l for l in BASE.splitlines() if "id=arb" not in l) + "\n"


class Model:
    label = "falso"

    def status(self):
        return True, "falso"

    def chat(self, messages, schema=None):
        raise AssertionError("fue al modelo")


def talk(turns, lang="es", ctx=BASE):
    i18n._STATE["lang"] = lang
    try:
        raw = HybridProvider(RulesProvider(), Model()).chat([{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + ctx}] + turns)
    except AssertionError:
        return "modelo", None
    finally:
        i18n._STATE["lang"] = "es"
    d = json.loads(raw)
    return (d["steps"][0]["tool"], d["steps"][0]["args"]) if d.get("steps") else ("pregunta", d.get("message", ""))


def ask(text, lang="es", ctx=BASE):
    return talk([{"role": "user", "content": text}], lang, ctx)


T = "forest_carbon"
dry = {"trees": "arb", "plot_area": "400", "zone": "selva_seca"}
for lang, text, want in [
        ("es", "calcula el carbono forestal de mis árboles, parcelas de 400 m², selva seca", dry),
        ("es", "Calcula el carbono forestal con parcelas de 400 m2 en selva seca", dry),
        ("es", "¿cuánto carbono hay en el bosque? son parcelas de 20 x 20 m de selva seca", dry),
        ("es", "estima la biomasa y el CO2e del inventario forestal: parcelas de 400 m², selva seca, 1,250 ha", dict(dry, area_ha=1250.0)),
        ("es", "calcula la biomasa de Árboles medidos, parcelas de 1000 m², ecuación «0.084*D^2.475»", {"trees": "arb", "plot_area": "1000", "equation": "0.084*D^2.475"}),
        ("es", "carbono forestal, parcelas de 400 m², ecuación «Pinus: 0.084*D^2.475; otras: 0.1*D^2.4», bosque mesófilo",
         {"trees": "arb", "plot_area": "400", "zone": "montana_tropical", "equation": "Pinus: 0.084*D^2.475; otras: 0.1*D^2.4"}),
        ("en", "calculate the forest carbon of my trees, plots of 400 m², tropical dry forest", dry),
        ("en", "how much carbon is stored in the forest? 400 m2 plots, dry tropical forest", dry),
        ("pt", "calcule o carbono florestal das minhas árvores, parcelas de 400 m², floresta tropical seca", dry),
        ("fr", "calcule le carbone forestier de mes arbres, placettes de 400 m², forêt tropicale sèche", dry)]:
    check("%s: %s" % (lang, text), ask(text, lang), (T, want))
check("con parcelas y estratos", ask("calcula el carbono forestal, parcelas de 400 m², selva seca", ctx=FULL), (T, dict(dry, plots="sit", strata="tip")))
kind, message = ask("calcula el carbono forestal de mis árboles")
check("pregunta las dos cosas juntas", (kind, "tamaño de las parcelas" in message, "ecuación de biomasa" in message), ("pregunta", True, True))
kind, message = ask("calcula el carbono forestal, parcelas de 400 m² en bosque de pino")
check("en un pinar no supone la ecuación de selva", (kind, "tamaño de las parcelas" in message, "ecuación de biomasa" in message), ("pregunta", False, True))
check("sin inventario lo pide", ask("¿cuánto carbono hay en el bosque?", ctx=NONE_)[0], "pregunta")
first = "calcula el carbono forestal de mis árboles"
for lang, start, answer, want in (("es", first, "400 m², selva seca", dry), ("es", first, "son de 400 m2 y la ecuación es «0.1*D^2.4»", {"trees": "arb", "plot_area": "400", "equation": "0.1*D^2.4"}),
                                  ("es", first, "de 400 m², 0.1*D^2.4", {"trees": "arb", "plot_area": "400", "equation": "0.1*D^2.4"}),
                                  ("en", "calculate the forest carbon of my trees", "400 m², tropical dry forest", dry)):
    question = ask(start, lang)[1]
    check("contesta: " + answer, talk([{"role": "user", "content": start}, {"role": "assistant", "content": json.dumps({"action": "ask", "message": question})}, {"role": "user", "content": answer}], lang), (T, want))
    check("contesta a la pregunta traducida: " + answer, talk([{"role": "user", "content": start}, {"role": "assistant", "content": json.dumps({"action": "ask", "message": i18n.translate_text(question, lang)})}, {"role": "user", "content": answer}], lang), (T, want))
for text in ("¿qué es el carbono forestal?", "descarga el carbono del bosque de Colima", "calcula mi huella de carbono", "pinta las escuelas de verde", "¿cuántos árboles medidos hay?", "calcula el NDVI del bosque",
             "exporta Árboles medidos a Excel", "calcula el área de los municipios"):
    check("no es esto: " + text, ask(text)[0] == T, False)
for text in ("cuántas toneladas por hectárea guardan mis árboles", "saca el co2 de esas parcelas", "how much biomass do these trees have"):
    check("el modelo recibe la herramienta: " + text, T in router.task_tools(text, BASE))
print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
