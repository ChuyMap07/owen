"""Clasificación de Köppen-García (PYTHONPATH=. python3 pruebas/clima_t.py).

1) Las 17 estaciones de Bahía de Banderas publicadas por Velázquez-Ruiz et al. (2012, Investigaciones Geográficas
   79, tabla 4): con su T, P, mes más frío y más cálido se arman 12 meses y la fórmula debe salir igual.
2) La estación 28001 (Abasolo, Tamaulipas) con su archivo real de normales 1991-2020 del SMN.
"""
import os, sys, types
sys.modules.setdefault("qgis", types.ModuleType("qgis"))
from owen.core import climate as C  # noqa: E402

ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("OK  " if cond else "FALLA ") + name + ((" → " + extra) if extra and not cond else ""))


def fake(T, P, tf, tc, canicula=False, winter_pct=2.0):
    """Normales sintéticas: enero el más frío, agosto el más cálido, media anual exacta; lluvias de verano."""
    rest = (12 * T - tf - tc) / 10.0
    t = [rest] * 12
    t[0], t[7] = tf, tc
    shape = [0, 0, 0, 0.5, 4, 14, 18 if not canicula else 11, 19, 20, 8, 1.5, 0.5]
    if canicula:
        shape[5] = 17
    w = P * winter_pct / 100.0
    rest_p = P - w
    s = sum(shape[3:])
    p = [w / 3.0] * 3 + [rest_p * x / s for x in shape[3:]]
    return {"tmed": {"normal": t}, "precip": {"normal": p}, "station": {}, "period": "test"}


BB = [  # estación, T, P, mes cálido, mes frío, fórmula publicada
    ("Puerto Vallarta", 26.0, 1405.2, 28.7, 22.9, "Aw1(w)(i')w''"),
    ("San José del Valle", 27.9, 1035.6, 30.7, 24.5, "Aw0(w)(i')"),
    ("Tomatlán", 26.4, 831.3, 28.8, 23.8, "Aw0(w)(i')w''"),
    ("San Juan de Abajo", 24.9, 1128.5, 27.9, 21.3, "Aw1(w)(i')"),
    ("Gaviotas", 26.1, 1586.3, 28.8, 22.9, "Aw2(w)(i')"),
    ("Desembocada", 26.1, 1071.8, 28.7, 22.5, "Aw0(w)(i')w''"),
    ("Valle de Banderas", 25.9, 1027.8, 28.8, 22.5, "Aw0(w)(i')"),
    ("El Cuale", 22.6, 1635.0, 25.7, 19.2, "Aw2(w)(i')"),
    ("Cajón de Peña", 25.7, 1317.7, 28.4, 22.6, "Aw1(w)(i')w''"),
    ("Cabo Corrientes", 25.6, 900.0, 28.3, 23.0, "Aw0(w)(i')"),
    ("El Bramador", 25.3, 1968.4, 28.0, 22.2, "Aw2(w)(i')w''"),
    ("El Tuito", 22.4, 1782.8, 24.9, 19.0, "Aw2(w)(i')"),
    ("Talpa de Allende", 20.8, 1014.2, 23.9, 16.7, "(A)Ca(w1)(w)(e)"),
    ("Mascota", 21.4, 939.6, 24.2, 18.0, "(A)Ca(w1)(w)(i')"),
    ("Mascota2", 20.9, 996.5, 24.1, 17.0, "(A)Ca(w1)(w)(e)"),
    ("San Sebastián", 18.8, 1348.0, 20.7, 16.3, "(A)Cb(w2)(w)i"),
    ("Corrinchis", 18.6, 1185.7, 22.1, 14.2, "(A)Ca(w2)(w)(e)"),
]
for name, T, P, tc, tf, expected in BB:
    if name == "Mascota":
        tf = 17.99         # la tabla redondea a 18.0; con más de 18 sería del grupo A, y el artículo dice (A)C
    r = C.classify(fake(T, P, tf, tc, canicula=expected.endswith("w''")))
    check("Bahía de Banderas · %s: %s" % (name, expected), r["formula"] == expected, r["formula"])

here = os.path.dirname(os.path.abspath(__file__))
n = C.parse_normals(open(os.path.join(here, "datos", "nor9120_28001.txt"), encoding="utf-8").read())
check("normales: estación y periodo", n["station"]["clave"] == "28001" and n["period"] == "1991-2020")
check("normales: valores", n["tmed"]["annual"] == 24.2 and n["precip"]["annual"] == 725.7 and len(n["precip"]["normal"]) == 12)
r = C.classify(n)
check("28001: (A)Cax'(e)", r["formula"] == "(A)Cax'(e)", r["formula"])
check("28001: avisa el caso de frontera con la fórmula de INEGI", r["notes"] and "(A)Ca(w0)(x')(e)" in r["notes"][0])
check("28001: lluvia invernal 10.4 %", abs(r["values"]["winter"] - 10.4) < 0.05)
txt = C.explanation_text(n["station"], r, n["period"])
check("explicación con fuentes", "INEGI" in txt and "García" in txt and "**Resultado:" in txt)

# secos y otros casos
dry = fake(23.0, 450.0, 16.0, 30.0)
r = C.classify(dry)
check("seco: BS0(h')hw", r["formula"].startswith("BS0(h')hw"), r["formula"])
desert = fake(22.5, 120.0, 14.0, 31.0)
check("muy seco: BW", C.classify(desert)["formula"].startswith("BW"), C.classify(desert)["formula"])
humid = {"tmed": {"normal": [23, 23.2, 23.5, 24, 24.4, 24.8, 25, 24.9, 24.6, 24.2, 23.6, 23.2]}, "precip": {"normal": [150, 120, 90, 80, 120, 250, 300, 280, 320, 260, 180, 160]},
         "station": {}, "period": "t"}
check("húmedo todo el año: Af(m) isotermal", C.classify(humid)["formula"].startswith("Af") and
      C.classify(humid)["formula"].endswith("i"), C.classify(humid)["formula"])
ganges = fake(24.0, 1200.0, 18.5, 30.0)
ganges["tmed"]["normal"][4], ganges["tmed"]["normal"][7] = 30.0, ganges["tmed"]["normal"][4 - 1]
check("marcha tipo Ganges (mes más cálido en mayo)", C.classify(ganges)["formula"].endswith("g") or "g" in C.classify(ganges)["formula"], C.classify(ganges)["formula"])
csv = C.monthly_csv(n)
check("CSV mensual", csv.splitlines()[0] == "mes,tmed_c,tmax_c,tmin_c,precip_mm,dias_lluvia" and len(csv.splitlines()) == 14)
print("%d/%d" % (ok, ok + fail))
