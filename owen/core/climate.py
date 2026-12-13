"""Normales climatológicas del SMN y clasificación de Köppen modificada por Enriqueta García (sin QGIS).

Fuentes de los criterios (se citan en la explicación de cada paso):
- García, E. (1964/2004). Modificaciones al sistema de clasificación climática de Köppen. Instituto de Geografía,
  UNAM — regímenes de lluvia y porcentaje de lluvia invernal (García, 1965, reimpreso en Investigaciones
  Geográficas 50, 2003).
- INEGI (2021). Diccionario de datos de climas — límites térmicos de grupos y subgrupos, cociente P/T, oscilación.
- INEGI. Guía para la interpretación de cartografía climatológica — fórmulas de los límites de los climas secos.

La clasificación usa las normales mensuales (temperatura media y precipitación). Los meses de «invierno» para el
porcentaje de lluvia invernal son enero, febrero y marzo (INEGI, 2021).
"""

import re

MONTHS = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]
MONTH_NAMES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
               "noviembre", "diciembre"]
WARM_HALF = [4, 5, 6, 7, 8, 9]          # mayo a octubre
COLD_HALF = [10, 11, 0, 1, 2, 3]        # noviembre a abril
PERIODS = ["9120", "8110", "7100", "6190"]
PERIOD_LABEL = {"9120": "1991-2020", "8110": "1981-2010", "7100": "1971-2000", "6190": "1961-1990"}
SECTIONS = {"TEMPERATURA MÁXIMA": "tmax", "TEMPERATURA MÍNIMA": "tmin", "TEMPERATURA MEDIA": "tmed",
            "PRECIPITACIÓN": "precip", "EVAPORACIÓN TOTAL": "evap", "EVAPORACIÓN": "evap",
            "NÚMERO DE DÍAS CON LLUVIA": "dias_lluvia"}
SOURCES = ("Criterios: Köppen modificado por E. García (1964, 2004); límites y nombres: INEGI, Diccionario de datos "
           "de climas (2021) y Guía para la interpretación de cartografía climatológica.")


class ClimateError(Exception):
    pass


def _num(s):
    s = (s or "").strip()
    if not s or s.upper() in ("NULO", "NULL", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_normals(text):
    """Archivo de normales del SMN → dict con la estación, el periodo y, por variable (tmax, tmin, tmed, precip,
    evap, dias_lluvia), los 12 valores normales, el anual y los años con datos."""
    out = {"station": {}, "period": None}
    m = re.search(r"NORMAL CLIMATOL[ÓO]GICA\s+(\d{4})-(\d{4})", text)
    if m:
        out["period"] = "%s-%s" % (m.group(1), m.group(2))
    for key, field in (("ESTACI[ÓO]N", "clave"), ("NOMBRE", "nombre"), ("ESTADO", "estado"),
                       ("MUNICIPIO", "municipio"), ("SITUACI[ÓO]N", "situacion"), ("LATITUD", "lat"),
                       ("LONGITUD", "lon"), ("ALTITUD", "alt")):
        mm = re.search(r"^\s*%s\s*:\s*(.*?)\s*$" % key, text, re.M)
        if mm:
            val = mm.group(1).replace("°", "").replace("msnm", "").strip()
            out["station"][field] = _num(val) if field in ("lat", "lon", "alt") else val
    current = None
    for line in text.splitlines():
        head = line.strip().upper()
        if head in SECTIONS:
            current = SECTIONS[head]
            out.setdefault(current, {})
            continue
        if current is None or not line:
            continue
        parts = line.split("\t")
        label = parts[0].strip().upper()
        vals = [p for p in parts[1:]]
        if label == "NORMAL":
            nums = [_num(v) for v in vals if v.strip() != ""]
            if len(nums) >= 12:
                out[current]["normal"] = nums[:12]
                out[current]["annual"] = nums[12] if len(nums) > 12 else None
        elif label == "AÑOS CON DATOS":
            nums = [_num(v) for v in vals if v.strip() != ""]
            out[current]["years"] = nums[:12]
    if "tmed" not in out or "normal" not in out.get("tmed", {}) or "precip" not in out or \
            "normal" not in out.get("precip", {}):
        raise ClimateError("Sus normales no traen temperatura media y precipitación (sólo otras variables).")
    return out


def series(normals):
    t = normals["tmed"]["normal"]
    p = normals["precip"]["normal"]
    if any(v is None for v in t) or any(v is None for v in p):
        raise ClimateError("A las normales les faltan meses de temperatura media o de precipitación.")
    return t, p


def _fmt(v, nd=1):
    return ("%%.%df" % nd) % v


def classify(normals, force_regime=None):
    """Fórmula de Köppen-García con su explicación paso a paso.

    Devuelve dict: formula, name, group, steps [(título, texto)], values (números usados) y notes."""
    t, p = series(normals)
    T = sum(t) / 12.0
    P = sum(p)
    Pcm = P / 10.0
    tcold, thot = min(t), max(t)
    icold, ihot = t.index(tcold), t.index(thot)
    osc = thot - tcold
    pdry, pwet = min(p), max(p)
    idry, iwet = p.index(pdry), p.index(pwet)
    winter = (p[0] + p[1] + p[2]) / P * 100.0 if P > 0 else 0.0
    pt = P / T if T > 0 else float("inf")
    v = {"T": T, "P": P, "tcold": tcold, "thot": thot, "osc": osc, "pdry": pdry, "pwet": pwet, "winter": winter,
         "pt": pt, "months_hot": MONTH_NAMES[ihot], "months_cold": MONTH_NAMES[icold],
         "month_wet": MONTH_NAMES[iwet], "month_dry": MONTH_NAMES[idry]}
    steps, notes = [], []
    steps.append(("1. Datos de la estación", (
        "Temperatura media anual T = %s °C (promedio de las 12 normales). Precipitación anual P = %s mm (suma de las "
        "12 normales). Mes más frío: %s (%s °C); mes más cálido: %s (%s °C). Oscilación térmica = %s − %s = %s °C. "
        "Mes más lluvioso: %s (%s mm); mes más seco: %s (%s mm). Lluvia invernal (enero + febrero + marzo) = "
        "%s %% de la anual. Cociente P/T = %s / %s = %s.") % (
        _fmt(T), _fmt(P), MONTH_NAMES[icold], _fmt(tcold), MONTH_NAMES[ihot], _fmt(thot), _fmt(thot), _fmt(tcold),
        _fmt(osc), MONTH_NAMES[iwet], _fmt(pwet), MONTH_NAMES[idry], _fmt(pdry), _fmt(winter), _fmt(P),
        _fmt(T), _fmt(pt))))

    # ---------------------------------------------------------------- régimen de lluvias (García)
    wet_warm = max(p[i] for i in WARM_HALF)
    dry_cold = min(p[i] for i in COLD_HALF)
    wet_cold = max(p[i] for i in COLD_HALF)
    dry_warm = min(p[i] for i in WARM_HALF)
    r_summer = wet_warm / dry_cold if dry_cold > 0 else float("inf")
    r_winter = wet_cold / dry_warm if dry_warm > 0 else float("inf")
    if force_regime:
        regime = force_regime
    elif r_summer >= 10:
        regime = "verano"
    elif r_winter >= 3:
        regime = "invierno"
    else:
        regime = "intermedio"
    steps.append(("2. Régimen de lluvias", (
        "Mes más lluvioso de la mitad caliente (mayo–octubre): %s mm; mes más seco de la mitad fría "
        "(noviembre–abril): %s mm → razón %s. Mes más lluvioso de la mitad fría: %s mm; mes más seco de la mitad "
        "caliente: %s mm → razón %s. Regla de García: lluvias de verano si la primera razón es al menos 10; de "
        "invierno si la segunda es al menos 3; si no, intermedio (lluvias repartidas en el año). Resultado: régimen "
        "de %s.") % (_fmt(wet_warm), _fmt(dry_cold), _fmt(r_summer) if r_summer != float("inf") else "∞",
                     _fmt(wet_cold), _fmt(dry_warm), _fmt(r_winter) if r_winter != float("inf") else "∞",
                     {"verano": "lluvias de verano", "invierno": "lluvias de invierno",
                      "intermedio": "lluvias intermedias (repartidas)"}[regime])))

    # ---------------------------------------------------------------- ¿seco? (límites de Köppen usados por García)
    if regime == "verano" and winter > 10.2:
        k_hum, k_dry, rule = 21.0, 10.5, "lluvias de verano con más de 10.2 % de lluvia invernal: r = 2t + 21; BW si r < t + 10.5"
    elif regime == "verano":
        k_hum, k_dry, rule = 28.0, 14.0, "lluvias de verano: r = 2t + 28; BW si r < t + 14"
    elif regime == "invierno":
        k_hum, k_dry, rule = 0.0, 0.0, "lluvias de invierno: r = 2t; BW si r < t"
    else:
        k_hum, k_dry, rule = 14.0, 7.0, "lluvias repartidas: r = 2t + 14; BW si r < t + 7"
    lim_hum = 2 * T + k_hum
    lim_dry = T + k_dry
    dry = Pcm < lim_hum
    desert = Pcm < lim_dry
    steps.append(("3. ¿Es un clima seco (B)?", (
        "Límite (%s), con r = precipitación anual en cm y t = temperatura media anual en °C: 2 × %s + %s = %s cm. "
        "La estación tiene %s cm, %s límite → %s.") % (
        rule, _fmt(T), _fmt(k_hum, 1), _fmt(lim_hum), _fmt(Pcm), "por debajo del" if dry else "por encima del",
        ("clima seco (grupo B); y como %s cm %s t + %s = %s cm, es %s" % (
            _fmt(Pcm), "<" if desert else "≥", _fmt(k_dry, 1), _fmt(lim_dry),
            "muy seco (BW)" if desert else "seco o semiseco (BS)")) if dry else "no es seco")))

    def temp_label():
        if thot < 6.5:
            if T < -2:
                return "EFH", "Muy frío de altura"
            return ("E(T)HC", "Frío de altura") if tcold > 0 else ("E(T)H", "Frío de altura con marcado invierno")
        if tcold > 18:
            return ("A", "Cálido") if T > 22 else ("A(C)", "Semicálido (del grupo de los cálidos)")
        if T > 18:
            return "(A)C", "Semicálido"
        if T >= 12:
            return "C", "Templado"
        if T >= 5:
            return "C(E)", "Semifrío"
        return "E(T)HC", "Frío de altura"

    formula, name = "", ""
    if dry:
        sub = "W" if desert else ("S0" if pt < 22.9 else "S1")
        sub_name = {"W": "Muy seco", "S0": "Seco", "S1": "Semiseco"}[sub]
        if not desert:
            steps.append(("4. BS0 o BS1", "P/T = %s; García separa BS0 (el más seco de los BS, P/T < 22.9) de BS1 "
                                         "(el menos seco, P/T > 22.9) → B%s." % (_fmt(pt), sub)))
        if T > 22:
            th, th_name = ("(h')", "muy cálido") if tcold > 18 else ("(h')h", "cálido")
        elif T > 18:
            th, th_name = ("h'(h)", "semicálido") if tcold > 18 else ("h", "semicálido con invierno fresco")
        elif T >= 12:
            th, th_name = ("k", "templado con verano cálido") if thot > 18 else ("k'", "templado con verano fresco")
        else:
            th, th_name = "k''", "semifrío"
        steps.append(("5. Temperatura de los secos", (
            "T = %s °C, mes más frío %s °C, mes más cálido %s °C → %s (%s). Límites: (h') T > 22 y mes frío > 18; "
            "(h')h T > 22 y mes frío < 18; h'(h) T 18–22 y mes frío > 18; h T 18–22 y mes frío < 18; k T 12–18 "
            "y mes cálido > 18; k' T 12–18 y mes cálido < 18; k'' T 5–12 (INEGI, 2021).") % (
            _fmt(T), _fmt(tcold), _fmt(thot), th, th_name)))
        reg_letter = {"verano": "w", "invierno": "s", "intermedio": "x'"}[regime]
        formula = "B" + sub + th + reg_letter
        name = "%s %s" % (sub_name, th_name)
        name += {"verano": ", con lluvias en verano", "invierno": ", con lluvias en invierno",
                 "intermedio": ", con lluvias escasas repartidas en el año"}[regime]
        group = "B" + sub
    else:
        group, gname = temp_label()
        steps.append(("4. Grupo por temperatura", (
            "No es seco, así que manda la temperatura: T = %s °C, mes más frío %s °C, mes más cálido %s °C → %s "
            "(%s). Límites: A cálido T > 22 y mes frío > 18; A(C) semicálido mes frío > 18 y T < 22; (A)C "
            "semicálido T > 18 y mes frío < 18; C templado T 12–18; C(E) semifrío T 5–12; E frío mes cálido < 6.5 "
            "(INEGI, 2021).") % (_fmt(T), _fmt(tcold), _fmt(thot), group, gname)))
        hot_letter = ""
        if group in ("(A)C", "C"):
            hot_letter = "a" if thot > 22 else "b"
            steps.append(("5. Verano", "Mes más cálido %s °C: %s → «%s» (%s)." % (
                _fmt(thot), "más de 22 °C" if thot > 22 else "22 °C o menos", hot_letter,
                "verano cálido" if hot_letter == "a" else "verano fresco largo")))
        humid_dry = 60.0 if group in ("A", "A(C)") else 40.0
        is_a = group in ("A", "A(C)")
        if group.startswith("E"):
            formula, name = group, gname
            hum = ""
        elif pdry >= humid_dry:
            hum = "f" + ("(m)" if winter < 18 else "")
            steps.append(("6. Humedad", (
                "El mes más seco tiene %s mm, al menos %d mm → húmedo con lluvias todo el año (f)%s.") % (
                _fmt(pdry), humid_dry, "; como la lluvia invernal es menor de 18 %, se agrega (m): lluvias más "
                "abundantes en verano" if winter < 18 else "")))
            name = "%s húmedo con lluvias todo el año" % gname
        elif regime == "verano" and pdry >= 100 - P / 25.0:
            suf = "(w)" if winter < 5 else ("(f)" if winter > 10.2 else "")
            hum = "m" + suf
            steps.append(("6. Humedad", (
                "Lluvias de verano y el mes más seco (%s mm) es al menos 100 − P/25 = %s mm → húmedo con "
                "abundantes lluvias en verano (m, criterio de Köppen). Lluvia invernal %s %% → %s.") % (
                _fmt(pdry), _fmt(100 - P / 25.0), _fmt(winter),
                "(w): menor de 5 %" if suf == "(w)" else ("(f): mayor de 10.2 %" if suf else "sin letra: entre 5 y 10.2 %"))))
            name = "%s húmedo con abundantes lluvias en verano" % gname
        elif regime == "verano":
            lim2 = 55.3 if is_a else 55.0
            wn = "w0" if pt < 43.2 else ("w1" if pt <= lim2 else "w2")
            suf = "(w)" if winter < 5 else ("(x')" if winter > 10.2 else "")
            hum = (wn + suf) if is_a else ("(%s)%s" % (wn, suf))
            steps.append(("6. Humedad (subhúmedo)", (
                "Lluvias de verano con el mes más seco por debajo de %d mm → subhúmedo. Cociente P/T = %s: w0 si es "
                "menor de 43.2 (el más seco de los subhúmedos), w1 entre 43.2 y %s, w2 si es mayor (el más "
                "húmedo) → %s. Lluvia invernal %s %% → %s.") % (
                humid_dry, _fmt(pt), _fmt(lim2), wn, _fmt(winter),
                "(w): menor de 5 %" if suf == "(w)" else ("(x'): mayor de 10.2 %" if suf else
                                                         "sin letra: entre 5 y 10.2 %"))))
            name = "%s subhúmedo %s, con lluvias en verano" % (gname, {
                "w0": "(el más seco de los subhúmedos)", "w1": "(de humedad media)",
                "w2": "(el más húmedo de los subhúmedos)"}[wn])
        elif regime == "invierno":
            hum = "s"
            steps.append(("6. Humedad", "Lluvias de invierno y el mes más seco por debajo de %d mm → «s»." % humid_dry))
            name = "%s con lluvias en invierno" % gname
        else:
            hum = "x'"
            steps.append(("6. Humedad", (
                "Lluvias repartidas en el año y el mes más seco (%s mm) por debajo de %d mm → lluvias escasas todo el "
                "año (x'). García usa x' para lluvia repartida y escasa, y f cuando es abundante.") % (_fmt(pdry),
                                                                                                     humid_dry)))
            name = "%s subhúmedo con lluvias escasas todo el año" % gname
        if not group.startswith("E"):
            if is_a:
                formula = group + hum
            else:
                formula = group + hot_letter + hum
            if hot_letter:
                name += ", verano cálido" if hot_letter == "a" else ", verano fresco largo"
    # ---------------------------------------------------------------- lluvia invernal para los secos con lluvias de verano
    if dry and regime == "verano":
        suf = "(w)" if winter < 5 else ("(x')" if winter > 10.2 else "")
        formula += suf
        steps.append(("6. Lluvia invernal", "Lluvia invernal %s %% → %s." % (
            _fmt(winter), "(w): menor de 5 %" if suf == "(w)" else ("(x'): mayor de 10.2 %" if suf else
                                                                   "sin letra: entre 5 y 10.2 %"))))
    # ---------------------------------------------------------------- oscilación, Ganges, canícula
    if osc < 5:
        o, oname = "i", "isotermal"
    elif osc <= 7:
        o, oname = "(i')", "con poca oscilación"
    elif osc <= 14:
        o, oname = "(e)", "extremoso"
    else:
        o, oname = "(e')", "muy extremoso"
    formula += o
    steps.append(("7. Oscilación térmica", "%s °C → %s, %s (i menor de 5; (i') de 5 a 7; (e) de 7 a 14; (e') más "
                                           "de 14)." % (_fmt(osc), o, oname)))
    g = ihot < 5
    if g:
        formula += "g"
    steps.append(("8. Marcha de la temperatura", "El mes más cálido es %s: %s." % (
        MONTH_NAMES[ihot], "antes de junio → tipo Ganges (g)" if g else "no es antes de junio → sin «g»")))
    can = None
    if regime == "verano":
        for j in (6, 7):                      # julio o agosto más secos que los meses de antes y de después
            before = max(p[4:j])
            after = max(p[j + 1:10])
            if p[j] < before * 0.95 and p[j] < after * 0.95:
                can = j
                break
        if can is not None:
            formula += "w''"
        steps.append(("9. Canícula", ("%s tiene menos lluvia (%s mm) que los meses de antes (hasta %s mm) y de "
                                      "después (hasta %s mm) dentro de la temporada de lluvias → canícula o sequía "
                                      "de medio verano (w'')." % (MONTH_NAMES[can].capitalize(), _fmt(p[can]),
                                                                 _fmt(max(p[4:can])), _fmt(max(p[can + 1:10]))))
                     if can is not None else "No hay una baja de lluvia a mitad de la temporada → sin w''."))
    name += ", " + oname
    if g:
        name += ", marcha tipo Ganges"
    if can is not None:
        name += ", con canícula"
    years = normals["precip"].get("years") or []
    if years and min(y for y in years if y is not None) < 20:
        notes.append("Algunos meses tienen menos de 20 años con datos (mínimo %d); tómalo con cautela." %
                     min(y for y in years if y is not None))
    if not force_regime and regime == "intermedio" and 6 <= r_summer < 10 and dry_cold > 0:
        alt = classify(normals, force_regime="verano")
        notes.append("Caso de frontera: la razón de lluvia de verano es %s, cerca del 10 que pide García. Con "
                     "lluvias de verano la fórmula sería %s (%s). Las cartas de INEGI suelen clasificar así esta "
                     "zona, así que conviene revisar los años con datos y estaciones vecinas." % (
                         _fmt(r_summer), alt["formula"], alt["name"].lower()))
    steps.append(("Resultado", "%s — %s." % (formula, name[0].upper() + name[1:])))
    return {"formula": formula, "name": name[0].upper() + name[1:], "group": group if not dry else "B",
            "steps": steps, "values": v, "regime": regime, "notes": notes}


def indices(normals):
    """Índices sencillos: Lang (P/T) y De Martonne (P / (T + 10))."""
    t, p = series(normals)
    T = sum(t) / 12.0
    P = sum(p)
    return {"lang": P / T if T > 0 else None, "martonne": P / (T + 10.0)}


def monthly_csv(normals):
    """CSV de las normales mensuales (mes, tmed, tmax, tmin, precip, días con lluvia)."""
    rows = ["mes,tmed_c,tmax_c,tmin_c,precip_mm,dias_lluvia"]
    get = lambda k, i: (normals.get(k, {}).get("normal") or [None] * 12)[i]  # noqa: E731
    for i, m in enumerate(MONTH_NAMES):
        vals = [get("tmed", i), get("tmax", i), get("tmin", i), get("precip", i), get("dias_lluvia", i)]
        rows.append(",".join([m] + ["" if v is None else ("%g" % v) for v in vals]))
    t, p = series(normals)
    rows.append("anual,%.1f,,,%.1f," % (sum(t) / 12.0, sum(p)))
    return "\n".join(rows) + "\n"


def explanation_text(station, result, period):
    """Texto de la explicación (para el chat y para el archivo junto al climograma)."""
    head = "Clima de la estación %s — %s (normales %s)" % (station.get("clave") or station.get("CLAVE") or "",
                                                         station.get("nombre") or station.get("NOMBRE") or "",
                                                         period or "")
    lines = [head, ""]
    for title, text in result["steps"]:
        t = title.rstrip(".")
        lines.append("**%s%s** %s" % (t, "" if t.endswith("?") else ".", text) if title != "Resultado"
                     else "**Resultado: %s**" % text)
    for n in result["notes"]:
        lines.append("Nota: " + n)
    lines.append(SOURCES)
    return "\n\n".join(l for l in lines if l != "")
