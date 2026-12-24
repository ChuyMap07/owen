"""Geomorfología de cuencas en Excel (2.75.0) sin QGIS: cálculos contra el libro de Chuy, el archivo y las frases en es/en/pt/fr.
Correr desde la raíz: python3 pruebas/cuencas_excel_ml.py"""
import math
import os
import sys
import tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ["OWEN_STRICT_RULES"] = "1"
from owen.core import basin_excel as X, basin_net as N, guards, router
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


def near(name, got, want, tol):
    check("%s (%.4f ≈ %.4f)" % (name, got, want), abs(got - want) <= tol)


# ------------------------------------------------------------------------------- tres cuencas reales, resultados del libro original
REAL = {
    "La Virgen": (dict(area=36760102.132, perimetro=29329.418, longitud=10576.487, zmin=1071.4680176, zmax=2260, corrientes_km=281.586236,
                       counts=[206, 906, 3699, 5037, 15831, 18195, 23726, 34611, 53242, 70691, 83683, 54150, 3639]),
                  dict(kc=1.364, re=.6466, kf=.3286, media=1406.5519, mediana=1359.8888, ponderada_simple=1488.8731, pc=.08105, L=11455.8628, l=3208.8462)),
    "El Azufre": (dict(area=5901666.387, perimetro=10105.04, longitud=3097.123, zmin=1015.769, zmax=1760, corrientes_km=37.276606,
                       counts=[517, 2337, 5989, 9247, 11499, 10486, 12967, 5961]),
                  dict(kc=1.1730, re=.8848, kf=.6153, media=1309.3258, mediana=1300.7609, ponderada_simple=1350.0457, pc=.1473, L=3219.3135, l=1833.2065)),
    "Los Chanos": (dict(area=7467078.363, perimetro=16034.73, longitud=5819.518, zmin=1055.24, zmax=2180, corrientes_km=46.118684,
                        counts=[267, 609, 1356, 1495, 3703, 10575, 14334, 16374, 13827, 6448, 4470, 1203]),
                   dict(kc=1.6548, re=.5297, kf=.2205, media=1476.6953, mediana=1469.5157, ponderada_simple=1548.9115, pc=.1403, L=6941.677, l=1075.688))}
books = []
for name, (data, want) in REAL.items():
    data = dict(data, name=name, step=100, pixel=10)
    books.append(data)
    got = X.compute(data)
    for k, v in want.items():
        near("%s %s" % (name, k), got[k], v, abs(v) * 1e-3 if v < 10 else .01)
    near(name + ": la ponderada por trapecios coincide con la media", got["ponderada"], got["media"], 1.5)
    near(name + ": densidad de drenaje por km²", got["dd"], data["corrientes_km"] / (data["area"] / 1e6), 1e-9)
check("franjas", X.limits(1071.5, 2260, 100), (2300, 1000, 13))
check("cota justo en el límite", X.limits(1000, 1800, 100), (1800, 1000, 8))
check("terreno plano", X.limits(10, 10, 5)[2], 1)
check("intervalo redondo", [X.pick_step(r) for r in (1188, 90, 6, 4000)], [100, 10, 1, 500])
check("cuadrado: sin rectángulo", "L" in X.compute(dict(books[0], perimetro=math.sqrt(16 * books[0]["area"]) - 1)), False)

with tempfile.TemporaryDirectory() as folder:
    from openpyxl import load_workbook
    path = os.path.join(folder, "libro.xlsx")
    X.write(books + [dict(books[0], name="=1+1", orders=[(1, 5, 3.2), (2, 1, 2.0)], profile=[(0, 2000), (1, 1500), (2, 1300)])], path)
    wb = load_workbook(path)
    check("hojas", wb.sheetnames, ["Resumen", "La Virgen", "El Azufre", "Los Chanos", "=1+1", "Guía"])
    check("las 4 gráficas del libro y 2 más", len(wb["La Virgen"]._charts), 6)
    check("con drenaje, 8", len(wb["=1+1"]._charts), 8)
    check("comparativas", len(wb["Resumen"]._charts), 4)
    check("un nombre nunca es fórmula", wb["=1+1"]["D5"].data_type, "s")
    formulas = [c for ws in wb for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=") and c.data_type == "f"]
    check("todo son fórmulas", len(formulas) > 800, True)
    check("paréntesis", [c.coordinate for c in formulas if c.value.count("(") != c.value.count(")")], [])
    check("textos de menos de 255 letras (límite de Excel)", [c.coordinate for c in formulas if max(map(len, c.value.split('"')[1::2]), default=0) > 250], [])
    X.blank(path)
    check("plantilla", load_workbook(path).sheetnames, ["Resumen", "Cuenca 1", "Cuenca 2", "Cuenca 3", "Guía"])
used = set()
check("nombres de hoja", [X.sheet_name(x, used) for x in ("a/b", "A b", "", "x" * 40)], ["a b", "A b 2", "Cuenca", "x" * 28])

# ------------------------------------------------------------------------------- red de drenaje
net = [[(0, 400), (100, 300)], [(200, 400), (100, 300)], [(100, 300), (200, 200)], [(300, 400), (300, 300)], [(400, 400), (300, 300)], [(300, 300), (200, 200)],
       [(200, 0), (200, 100), (200, 200)], [(300, 100), (200, 100)]]
info = N.analyze(net, lambda x, y: y)
check("Strahler aunque estén digitalizadas al revés y sin cortar", [(o, c) for o, c, _k in info["orders"]], [(1, 5), (2, 2), (3, 1)])
check("cauce principal de arriba a abajo", (info["main"][0][1], info["main"][-1]), (400, (200, 0)))
check("redes sueltas", N.analyze(net + [[(900, 900), (950, 950)]], lambda x, y: y)["parts"], 2)
check("perfil", [round(z) for _d, z in N.profile(info["main"], lambda x, y: y, 3)], [400, 229, 0])
check("orientación", N.axis_text((1, 1), (0, 0)), "Noreste 45° a suroeste 225°")

# ------------------------------------------------------------------------------- frases
BASE = """Capas del proyecto (de arriba a abajo):
- MDE Colima [id=mde] raster, SRC EPSG:32613, 1 banda
- Corrientes [id=rios] vector/LineString, campos: fid:Integer64
- Cuenca La Virgen [id=virgen] vector/Polygon, campos: fid:Integer64
- Cuenca El Azufre [id=azufre] vector/Polygon, campos: fid:Integer64, nombre:String
- Municipios [id=mun] vector/Polygon, campos: NOMGEO:String, POBTOT:Integer
Capa activa: MDE Colima
"""
ONE = BASE.replace("- Cuenca La Virgen [id=virgen] vector/Polygon, campos: fid:Integer64\n", "")
NO_DEM = "\n".join(l for l in ONE.splitlines() if "raster" not in l and "activa" not in l) + "\n"


class Model:
    label = "falso"

    def status(self):
        return True, "falso"

    def chat(self, messages, schema=None):
        raise AssertionError("fue al modelo")


def ask(text, lang="es", ctx=ONE):
    import json
    from owen.core import i18n
    i18n._STATE["lang"] = lang
    try:
        raw = HybridProvider(RulesProvider(), Model()).chat([{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + ctx}, {"role": "user", "content": text}])
    except AssertionError:
        return "modelo", None
    finally:
        i18n._STATE["lang"] = "es"
    d = json.loads(raw)
    return (d["steps"][0]["tool"], d["steps"][0]["args"]) if d.get("steps") else ("pregunta", d.get("message", ""))


G = "basin_geomorphology"
ALL = {"basins": ["azufre"], "dem": "mde", "streams": "rios"}
for lang, text, want in [
        ("es", "calcula los parámetros geomorfológicos de la cuenca", ALL), ("es", "saca los parametros geomorfologicos en excel", ALL),
        ("es", "dame la morfometría de la cuenca en Excel", ALL), ("es", "Calcula la morfometría de la cuenca", ALL),
        ("es", "geomorfología de la cuenca El Azufre cada 50 m", dict(ALL, interval=50.0)), ("es", "curva hipsométrica de la cuenca en Excel", ALL),
        ("es", "parámetros morfométricos de la cuenca con intervalos de 20 m", dict(ALL, interval=20.0)),
        ("es", "dame la plantilla de Excel de geomorfología de cuencas", {"template": True}), ("es", "quiero la plantilla en blanco de los parámetros geomorfológicos", {"template": True}),
        ("en", "calculate the geomorphological parameters of the watershed in Excel", ALL), ("en", "basin morphometry every 50 m in a spreadsheet", dict(ALL, interval=50.0)),
        ("en", "give me the blank geomorphology template", {"template": True}),
        ("pt", "calcule os parâmetros geomorfológicos da bacia em Excel", ALL), ("pt", "quero a morfometria da bacia em uma planilha", ALL),
        ("fr", "calcule les paramètres géomorphologiques du bassin versant dans Excel", ALL)]:
    check("%s: %s" % (lang, text), ask(text, lang), (G, want))
check("dos cuencas", ask("parámetros geomorfológicos de Cuenca La Virgen y Cuenca El Azufre en Excel", ctx=BASE)[1]["basins"] in (["virgen", "azufre"], ["azufre", "virgen"]))
check("sin MDE pregunta", ask("parámetros geomorfológicos de la cuenca en Excel", ctx=NO_DEM)[0], "pregunta")
check("sin MDE, la morfometría rápida", ask("calcula la morfometría de la cuenca", ctx=NO_DEM)[0], "basin_morphometry")
for text, tool in (("calcula el índice de compacidad de Gravelius de la cuenca", "basin_morphometry"), ("genera la curva hipsométrica de la cuenca", "hypsometric_curve"),
                   ("calcula el perímetro y el área de la cuenca", "basin_morphometry")):
    check("sigue igual: " + text, ask(text)[0], tool)
for text in ("¿qué es la geomorfología?", "descarga la geomorfología de Colima", "exporta la cuenca a Excel", "haz un informe en Word de la cuenca", "delimita la cuenca del MDE",
             "plantilla de layout para la cuenca", "exporta Municipios a Excel", "une el Excel de cuencas a Municipios por nombre"):
    check("no es esto: " + text, ask(text)[0] == G, False)
for text in ("necesito saber qué tan alargada es mi cuenca, con sus gráficas", "compara las cuencas por su forma", "medir la geomorfologia fluvial de mis cuencas"):
    check("el modelo recibe la herramienta: " + text, G in router.task_tools(text, ONE))
print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
