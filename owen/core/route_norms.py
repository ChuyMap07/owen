"""Valores de norma para trazar carreteras y vías férreas (2.71.0). Python puro.

Cada valor lleva la clave de su documento (`SOURCES`): Owen lo muestra junto a la revisión del trazo. Tres clases de valores:
- «norma»: lo dice una norma, ley, reglamento o manual oficial de México;
- «referencia»: en México no hay un límite oficial y se usa el de un organismo ferroviario reconocido (AREMA, Amtrak) o Ferromex;
- «criterio»: lo eligió Owen para un anteproyecto (taludes, cuándo conviene un puente o un túnel). Se puede cambiar.
"""

import math

SOURCES = {
    "manual": ("norma", "SICT, Manual de Proyecto Geométrico de Carreteras 2018",
               # la SICT lo quitó de su sitio (dic-2026); ésta es la copia que publica el Ayuntamiento de Playas de Rosarito
               "https://www.rosarito.gob.mx/ix-transparencia/archivo/2021-12/manual-del-proyecto-geometrico-de-carreteras,-2018.pdf"),
    "ley_caminos": ("norma", "Ley de Caminos, Puentes y Autotransporte Federal, art. 2, fracción III",
                    "https://www.diputados.gob.mx/LeyesBiblio/pdf_mov/Ley_de_Caminos_Puentes_y_Autotransporte.pdf"),
    "nom003": ("norma", "NOM-003-ARTF-2023, Clasificación y especificaciones de vía",
               "https://platiica.economia.gob.mx/wp-content/uploads/sites/2/PDF_Normas_Publicas/NOM-003-ARTF-2023.pdf"),
    "reglamento": ("norma", "Reglamento del Servicio Ferroviario",
                   "https://ordenjuridico.gob.mx/Federal/Combo/R-229.pdf"),
    "ferromex": ("referencia", "Ferromex, Especificaciones técnicas para vías particulares (2024)",
                 "https://ferromex.mx/wp-content/uploads/2024/06/vp_EspecificacionesTecnicas.pdf"),
    "arema": ("referencia", "AREMA, Manual for Railway Engineering, capítulo 5",
              "https://railtec.illinois.edu/wp/wp-content/uploads/AREMA-Chapter-5-2007.pdf"),
    "amtrak": ("referencia", "Amtrak, Specification 63, Track Design (2015)",
               "https://www.amtrak.com/content/dam/projects/dotcom/english/public/documents/real-estate/"
               "Amtrak-Specification-063-Track-Design-060115.pdf"),
    "owen": ("criterio", "Criterio de Owen para anteproyecto", ""),
}

# ------------------------------------------------------------------ carreteras (Manual 2018; cotejado página por página con el PDF)
GMAX = {30: 60.0, 40: 30.0, 50: 17.0, 60: 11.0, 70: 7.5, 80: 5.5, 90: 4.0, 100: 3.25, 110: 2.5}           # tablas II.1 (p. 32) y III.13 (p. 185): la más estricta
FRICTION = {30: .297, 40: .224, 50: .201, 60: .183, 70: .167, 80: .154, 90: .142, 100: .130, 110: .126}   # tabla I.3, p. 20
STOP = {30: 31, 40: 46, 50: 63, 60: 83, 70: 104, 80: 128, 90: 155, 100: 183, 110: 214}                    # tabla I.4
EMAX = 0.10                                                                                            # p. 32
TERRAINS = ("plano", "lomerio", "montanoso")
# tipo → terreno → (pendiente gobernadora %, {velocidad: pendiente máxima %}); pp. 41-42
_A = {"plano": (2, {100: 5, 110: 4}), "lomerio": (3, {90: 5, 100: 5}), "montanoso": (4, {80: 6, 90: 5})}
GRADES = {
    "A": _A, "ET": _A,
    "B": {"plano": (3, {90: 6, 100: 5}), "lomerio": (4, {80: 6, 90: 6}), "montanoso": (5, {70: 7, 80: 6})},
    "C": {"plano": (4, {80: 6, 90: 6}), "lomerio": (5, {60: 7, 70: 7, 80: 6}), "montanoso": (6, {50: 8, 60: 7})},
    "D": {"plano": (6, {60: 8, 70: 7}), "lomerio": (7, {50: 8, 60: 8}), "montanoso": (8, {40: 9, 50: 8})},
}
# tabla III.13 (p. 185): tipo → {velocidad: (K cresta, K columpio, longitud mínima de la curva vertical)}
VERTICAL = {
    "A": {80: (43, 31, 50), 90: (57, 37, 60), 100: (72, 43, 60), 110: (87, 53, 70)},
    "B": {70: (20, 20, 40), 80: (31, 25, 50), 90: (43, 31, 50), 100: (57, 37, 60)},
    "C": {50: (4, 7, 30), 60: (8, 10, 30), 70: (14, 15, 40), 80: (20, 20, 40), 90: (31, 25, 50)},
    "D": {40: (3, 4, 20), 50: (4, 7, 30), 60: (8, 10, 30), 70: (14, 15, 40)},
}
VERTICAL["ET"] = VERTICAL["A"]
# tabla III.13: tipo → (corona, calzada, acotamiento, carriles)
SECTIONS = {"D": (9.0, 7.0, 1.0, 2), "C": (10.6, 7.0, 1.8, 2), "B": (12.0, 7.0, 2.5, 2), "A": (13.0, 7.0, 3.0, 2),
            "ET": (13.0, 7.0, 3.0, 2)}
FOUR = (23.0, 14.0, 3.0, 4)                 # A4/ET4 de un solo cuerpo: corona mínima
# Ampliación de la calzada en curva: 0.1·V/√R + c/R. La forma es la del manual (p. 59) y c reproduce sus tablas III.4 a III.7 con menos de 3 cm.
WIDEN = {"ET": 234.0, "A": 234.0, "B": 150.4, "C": 145.5, "D": 74.4}
ROAD_NAMES = {"ET": "ET (eje de transporte)", "A": "A", "B": "B", "C": "C", "D": "D"}

# ------------------------------------------------------------------ vías férreas
# clase de vía → (carga, pasajeros) km/h; NOM-003-ARTF-2023, tabla 1 (y tabla 13 para la clase 6)
CLASSES = {1: (15, 25), 2: (40, 45), 3: (65, 95), 4: (95, 125), 5: (125, 145), 6: (125, 177)}
GAUGE_BASE = 11.8                            # e[mm] = 11.8 V²/R (E = 0.0007 V²D de AREMA en unidades métricas)
RAIL = {                                     # uso → velocidad, sobreelevación y desbalance de proyecto (mm)
    "carga": dict(speed=80, freight=80, ea=100, eu=50, name="de carga"),
    "mixta": dict(speed=100, freight=80, ea=100, eu=50, name="de carga y pasajeros"),
    "pasajeros": dict(speed=160, freight=0, ea=150, eu=76, name="de pasajeros"),
}
FT = 0.3048
MPH = 1.609344


LAST = {}                 # último trazo pedido: «ahora a 80 km/h», «lo mismo evitando la capa Lagunas»


class NormError(ValueError):
    pass


def stopping(v):
    """Distancia de visibilidad de parada (m). La tabla llega a 100 km/h; más allá, la misma fórmula (2.5 s y 3.4 m/s²)."""
    return STOP.get(v) or math.ceil(2.5 * v / 3.6 + (v / 3.6) ** 2 / (2 * 3.4))


def degree(radius):
    """Grado de curvatura (cuerda de 20 m), como lo usan el manual y la NOM ferroviaria."""
    return 1145.92 / radius


def _up(value, step):
    return math.ceil(value / step - 1e-9) * step


def terrain_label(terrain):
    return {"plano": "plano", "lomerio": "lomerío", "montanoso": "montañoso"}[terrain]


def road(kind="C", terrain="lomerio", speed=None, lanes=2, grade=None):
    """Parámetros de proyecto de una carretera. `grade` = pendiente máxima pedida (%), nunca mayor que la de norma."""
    kind = str(kind).upper()
    lanes = 4 if kind.endswith("4") else int(lanes or 2)
    kind = kind.rstrip("24")
    if kind not in GRADES:
        raise NormError("El tipo de carretera debe ser ET, A, B, C o D.")
    if lanes not in (2, 4) or (lanes == 4 and kind not in ("A", "ET")):
        raise NormError("De cuatro carriles sólo trazo carreteras ET4 o A4.")
    governing, table = GRADES[kind][terrain]
    notes = []
    if speed is None:
        speed = min(table) if terrain == "montanoso" else max(table)
    speed = int(round(speed))
    if speed not in GMAX:
        raise NormError("La velocidad de proyecto debe ir de 30 a 110 km/h, de 10 en 10.")
    if speed in table:
        gmax = table[speed]
    else:
        near = min(table, key=lambda k: (abs(k - speed), k))
        gmax = table[near]
        notes.append("El manual no da %d km/h para una carretera tipo %s en terreno %s (da %s): usé la pendiente máxima de %d km/h." % (
            speed, kind, terrain_label(terrain), " y ".join("%d" % k for k in sorted(table)), near))
    asked = grade
    if grade is not None and grade > gmax:
        notes.append("Pediste %g %% de pendiente, pero el máximo de norma es %g %%: usé %g %%." % (grade, gmax, gmax))
    gmax = min(gmax, grade) if grade else gmax
    if gmax <= 0:
        raise NormError("La pendiente máxima debe ser mayor que cero.")
    s = stopping(speed)
    corona, paved, shoulder, n = FOUR if lanes == 4 else SECTIONS[kind]
    crest, sag, least = VERTICAL[kind].get(speed, (0, 0, 0))      # de la tabla y de la fórmula (p. 49), lo más estricto
    rmin = _up(max(1145.92 / GMAX[speed], speed ** 2 / (127 * (EMAX + FRICTION[speed]))), 5)
    return dict(
        mode="carretera", type=kind + ("4" if lanes == 4 else "2" if kind in "AB" or kind == "ET" else ""), terrain=terrain, speed=speed,
        lanes=n, rmin=float(rmin), gmax=gmax / 100.0, governing=min(governing, gmax) / 100.0, asked_grade=asked, compensation=0.0,
        k_crest=max(crest, _up(s * s / 658.0, 1)), k_sag=max(sag, _up(s * s / (120 + 3.5 * s), 1)), vmin=max(least, 0.6 * speed),
        tangent=1.7 * speed, tangent_max=20.0 * speed, corona=corona, paved=paved, shoulder=shoulder, sight=s,
        row=20.0, cut=1.0, fill=1.5, ditch=1.0, bridge=15.0, tunnel=30.0, notes=notes)


def rail(use="mixta", terrain="lomerio", speed=None, tracks=1, grade=None):
    use = str(use)
    if use not in RAIL:
        raise NormError("La vía férrea puede ser de carga, mixta o de pasajeros.")
    d = RAIL[use]
    v = int(round(speed or d["speed"]))
    top = CLASSES[6][0] if use == "carga" else CLASSES[6][1]
    if not 20 <= v <= top:
        raise NormError("Para vía %s trazo de 20 a %d km/h: es lo que cubren las clases de vía que revisé en la NOM-003-ARTF-2023." % (
            d["name"], top))
    if tracks not in (1, 2):
        raise NormError("Trazo una o dos vías.")
    col = 0 if use == "carga" else 1
    klass = next(k for k in sorted(CLASSES) if CLASSES[k][col] >= v and (use != "mixta" or CLASSES[k][0] >= min(v, d["freight"])))
    notes = []
    limit = 1.5
    if grade is not None and grade > limit:
        notes.append("Pediste %g %% de pendiente. Trenes pesados no la suben con seguridad: usé 1.5 %%, que es el límite de las "
                     "referencias." % grade)
    g = min(limit, grade) if grade else limit
    if g <= 0:
        raise NormError("La pendiente máxima debe ser mayor que cero.")
    rmin = _up(max(GAUGE_BASE * v * v / (d["ea"] + d["eu"]), 127.5), 5)
    # Curva vertical de AREMA: L = D·V²·K/A → metros por cada 1 % de cambio de pendiente
    k = 0.0
    for speed_, accel in ([(v, 0.6)] if use == "pasajeros" else [(v, 0.10)] if use == "carga" else [(v, 0.6), (min(v, d["freight"]), 0.10)]):
        k = max(k, 0.01 * (speed_ / 3.6) ** 2 / (accel * FT))
    return dict(
        mode="ferrocarril", type=use, name=d["name"], terrain=terrain, speed=v, klass=klass, tracks=tracks, rmin=float(rmin),
        gmax=g / 100.0, governing=g / 100.0, asked_grade=grade, compensation=0.0004, ea=d["ea"], eu=d["eu"],
        k_crest=_up(k, 1), k_sag=_up(k, 1), vmin=100 * FT, tangent=max(100 * FT, 3 * FT * v / MPH), tangent_max=None,
        corona=7.0 + 5.0 * (tracks - 1), paved=None, shoulder=None, row=15.0 + 5.0 * (tracks - 1) / 2, cut=1.0, fill=1.5, ditch=1.0,
        bridge=15.0, tunnel=25.0, notes=notes)


def cant(p, radius):
    """Sobreelevación de proyecto: carretera en m/m (lineal con el grado, manual p. 33); vía férrea en mm (Ea, Eu)."""
    if p["mode"] == "carretera":
        return min(EMAX, EMAX * p["rmin"] / radius)
    need = GAUGE_BASE * p["speed"] ** 2 / radius
    ea = min(p["ea"], round(max(need * p["ea"] / float(p["ea"] + p["eu"]), need - p["eu"]) / 5.0) * 5.0)
    return ea


def unbalance(p, radius):
    return max(0.0, GAUGE_BASE * p["speed"] ** 2 / radius - cant(p, radius))


def spiral(p, radius):
    """Longitud mínima de la espiral (m), redondeada hacia arriba a 5 m.

    El manual (p. 36) imprime «le = 10·VP·e ≥ 6 VP», imposible porque 10·VP·e nunca pasa de VP: le falta el punto decimal (0.6 VP)."""
    if p["mode"] == "carretera":
        v = p["speed"]
        base = max(10 * v * cant(p, radius), 0.6 * v)
        return _up(base * (2 if p["lanes"] == 4 else 1), 5)
    ea, eu = cant(p, radius), unbalance(p, radius)
    return _up(max(1.63 * FT / 25.4 / MPH * eu * p["speed"], 62 * FT / 25.4 * ea, 20.0), 5)


def widening(p, radius):
    """Ampliación de la calzada en una curva (m), al medio metro; menos de 0.25 m no se considera (manual, p. 60)."""
    if p["mode"] != "carretera":
        return 0.0
    each = 0.1 * p["speed"] / math.sqrt(radius) + WIDEN[p["type"].rstrip("24")] / radius
    return max(0.0, math.floor(each * 2 + .5) / 2) * (2 if p["lanes"] == 4 else 1)


def sheet(p):
    """[(concepto, valor, clave de fuente)] con todo lo que se usa para trazar."""
    f = lambda x, n=0: ("%%.%df" % n) % x  # noqa: E731
    road_ = p["mode"] == "carretera"
    src = "manual" if road_ else "arema"
    rows = [("Velocidad de proyecto", "%d km/h" % p["speed"], "manual" if road_ else "owen")]
    if road_:
        rows += [("Grado máximo de curvatura", "%g°" % GMAX[p["speed"]], "manual"), ("Radio mínimo", f(p["rmin"]) + " m", "manual"),
                 ("Sobreelevación máxima", "10 %", "manual"),
                 ("Espiral mínima en la curva más cerrada", f(spiral(p, p["rmin"])) + " m", "manual"),
                 ("Tangente mínima entre curvas", f(p["tangent"]) + " m, menos media suma de las espirales", "manual"),
                 ("Tangente máxima (72 s de recorrido)", f(p["tangent_max"]) + " m", "manual"),
                 ("Pendiente gobernadora", "%g %%" % (p["governing"] * 100), "manual"),
                 ("Pendiente máxima", "%g %%" % (p["gmax"] * 100), "manual"),
                 ("Pendiente mínima en corte", "0.5 %", "manual"),
                 ("Distancia de visibilidad de parada", f(p["sight"]) + " m", "manual"),
                 ("K mínimo en cresta", f(p["k_crest"]) + " m/%", "manual"), ("K mínimo en columpio", f(p["k_sag"]) + " m/%", "manual"),
                 ("Longitud mínima de curva vertical", f(p["vmin"]) + " m", "manual"),
                 ("Ancho de corona", "%g m" % p["corona"], "manual"), ("Ancho de calzada", "%g m" % p["paved"], "manual"),
                 ("Ancho de cada acotamiento", "%g m" % p["shoulder"], "manual"),
                 ("Ampliación en la curva más cerrada", "%g m" % widening(p, p["rmin"]), "manual"),
                 ("Bombeo", "2 %", "manual"), ("Derecho de vía", "20 m a cada lado del eje", "ley_caminos")]
    else:
        rows += [("Clase de vía", "%d" % p["klass"], "nom003"), ("Escantillón", "1 435 mm", "nom003"),
                 ("Sobreelevación máxima de proyecto", "%d mm (la NOM permite hasta 152 mm)" % p["ea"], "nom003"),
                 ("Desbalance máximo de proyecto", "%d mm (la NOM permite hasta 76 mm)" % p["eu"], "nom003"),
                 ("Radio mínimo", "%s m (%.2f°)" % (f(p["rmin"]), degree(p["rmin"])), "arema"),
                 ("Espiral mínima en la curva más cerrada", f(spiral(p, p["rmin"])) + " m", "arema"),
                 ("Tangente mínima entre curvas", f(p["tangent"]) + " m", "amtrak"),
                 ("Pendiente máxima compensada", "%g %%" % (p["gmax"] * 100), "amtrak"),
                 ("Compensación por curvatura", "0.04 % por grado", "arema"),
                 ("K mínimo de curva vertical", f(p["k_crest"]) + " m/%", src), ("Longitud mínima de curva vertical", f(p["vmin"], 1) + " m", src),
                 ("Ancho de corona", "%g m" % p["corona"], "ferromex")]
        if p["tracks"] == 2:
            rows.append(("Distancia entre ejes de vía", "5 m", "ferromex"))
        rows += [("Derecho de vía", "15 m a cada lado del eje de la vía exterior", "reglamento"),
                 ("Paso superior sobre la vía", "7.50 m de altura sobre el riel y 3.50 m del eje", "reglamento")]
    return rows + [("Taludes", "corte %g:1, terraplén %g:1" % (p["cut"], p["fill"]), "owen"),
                   ("Viaducto o puente", "sobre agua o con más de %g m de terraplén" % p["bridge"], "owen"),
                   ("Túnel", "con más de %g m de corte" % p["tunnel"], "owen")]
