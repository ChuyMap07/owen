"""Mapas de clima por interpolación de las normales del SMN (numpy, sin QGIS).

Método (se explica también en el mapa que genera Owen):
1. Temperatura media de cada mes: se ajusta un gradiente con la altitud por mínimos cuadrados (T = a + γ·z) con
   las estaciones; se interpola el residuo reducido a nivel del mar (T − γ·z) por inverso de la distancia (IDW,
   potencia 2) y se vuelve a la altitud del MDE: T = residuo + γ·MDE. Sin MDE se interpola T directamente.
2. Precipitación de cada mes: IDW (potencia 2) de las normales, sin corrección orográfica.
3. Clima de cada píxel: la misma clasificación de Köppen-García que para una estación (`formula_only`, que da la
   misma fórmula que `climate.classify`).
"""

from . import climate


# ------------------------------------------------------------------ clasificación rápida (sin explicación)
def formula_only(t, p, force_regime=None):
    """La misma fórmula que climate.classify(...)["formula"], sin textos (para miles de píxeles)."""
    T = sum(t) / 12.0
    P = sum(p)
    Pcm = P / 10.0
    tcold, thot = min(t), max(t)
    ihot = t.index(thot)
    osc = thot - tcold
    pdry = min(p)
    winter = (p[0] + p[1] + p[2]) / P * 100.0 if P > 0 else 0.0
    pt = P / T if T > 0 else float("inf")
    wet_warm = max(p[4:10])
    dry_cold = min(p[10], p[11], p[0], p[1], p[2], p[3])
    wet_cold = max(p[10], p[11], p[0], p[1], p[2], p[3])
    dry_warm = min(p[4:10])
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
    if regime == "verano" and winter > 10.2:
        k_hum, k_dry = 21.0, 10.5
    elif regime == "verano":
        k_hum, k_dry = 28.0, 14.0
    elif regime == "invierno":
        k_hum, k_dry = 0.0, 0.0
    else:
        k_hum, k_dry = 14.0, 7.0
    dry = Pcm < 2 * T + k_hum
    if dry:
        desert = Pcm < T + k_dry
        sub = "W" if desert else ("S0" if pt < 22.9 else "S1")
        if T > 22:
            th = "(h')" if tcold > 18 else "(h')h"
        elif T > 18:
            th = "h'(h)" if tcold > 18 else "h"
        elif T >= 12:
            th = "k" if thot > 18 else "k'"
        else:
            th = "k''"
        f = "B" + sub + th + {"verano": "w", "invierno": "s", "intermedio": "x'"}[regime]
        if regime == "verano":
            f += "(w)" if winter < 5 else ("(x')" if winter > 10.2 else "")
    else:
        if thot < 6.5:
            group = "EFH" if T < -2 else ("E(T)HC" if tcold > 0 else "E(T)H")
        elif tcold > 18:
            group = "A" if T > 22 else "A(C)"
        elif T > 18:
            group = "(A)C"
        elif T >= 12:
            group = "C"
        elif T >= 5:
            group = "C(E)"
        else:
            group = "E(T)HC"
        is_a = group in ("A", "A(C)")
        hot = ("a" if thot > 22 else "b") if group in ("(A)C", "C") else ""
        humid_dry = 60.0 if is_a else 40.0
        if group.startswith("E"):
            f = group
        else:
            if pdry >= humid_dry:
                hum = "f" + ("(m)" if winter < 18 else "")
            elif regime == "verano" and pdry >= 100 - P / 25.0:
                hum = "m" + ("(w)" if winter < 5 else ("(f)" if winter > 10.2 else ""))
            elif regime == "verano":
                lim2 = 55.3 if is_a else 55.0
                wn = "w0" if pt < 43.2 else ("w1" if pt <= lim2 else "w2")
                suf = "(w)" if winter < 5 else ("(x')" if winter > 10.2 else "")
                hum = (wn + suf) if is_a else ("(%s)%s" % (wn, suf))
            elif regime == "invierno":
                hum = "s"
            else:
                hum = "x'"
            f = group + (hum if is_a else hot + hum)
    if osc < 5:
        f += "i"
    elif osc <= 7:
        f += "(i')"
    elif osc <= 14:
        f += "(e)"
    else:
        f += "(e')"
    if ihot < 5:
        f += "g"
    if regime == "verano":
        for j in (6, 7):
            if p[j] < max(p[4:j]) * 0.95 and p[j] < max(p[j + 1:10]) * 0.95:
                f += "w''"
                break
    return f


def group_of(formula):
    for g in ("BW", "BS0", "BS1", "A(C)", "(A)C", "C(E)", "E"):
        if formula.startswith(g):
            return g
    if formula.startswith("C"):
        return "C"
    if formula.startswith("A"):
        return "A"
    return "E"


GROUP_ORDER = ["A", "A(C)", "(A)C", "C", "C(E)", "E", "BS1", "BS0", "BW"]
GROUP_NAMES = {"A": "Cálidos", "A(C)": "Semicálidos del grupo A", "(A)C": "Semicálidos", "C": "Templados",
               "C(E)": "Semifríos", "E": "Fríos", "BS1": "Semisecos", "BS0": "Secos", "BW": "Muy secos"}


# ---------------------------------------------------------------------------------- interpolación
def idw(xs, ys, vals, gx, gy, power=2.0, chunk=40000):
    """IDW de todas las estaciones a los puntos (gx, gy) (arreglos 1D del mismo largo)."""
    import numpy as np
    xs = np.asarray(xs, dtype="float64")
    ys = np.asarray(ys, dtype="float64")
    vals = np.asarray(vals, dtype="float64")
    out = np.empty(gx.shape[0], dtype="float64")
    for i in range(0, gx.shape[0], chunk):
        dx = gx[i:i + chunk, None] - xs[None, :]
        dy = gy[i:i + chunk, None] - ys[None, :]
        d2 = dx * dx + dy * dy
        d2 = np.maximum(d2, 1.0)                     # en la estación misma: su valor
        w = 1.0 / d2 ** (power / 2.0)
        out[i:i + chunk] = (w * vals[None, :]).sum(axis=1) / w.sum(axis=1)
    return out


def lapse(alts, temps):
    """Gradiente térmico por altitud: (γ en °C/m, intercepto, r²)."""
    import numpy as np
    z = np.asarray(alts, dtype="float64")
    t = np.asarray(temps, dtype="float64")
    if len(z) < 3 or np.ptp(z) < 50:
        return 0.0, float(t.mean()), 0.0
    g, a = np.polyfit(z, t, 1)
    pred = a + g * z
    ss_res = ((t - pred) ** 2).sum()
    ss_tot = ((t - t.mean()) ** 2).sum()
    return float(g), float(a), float(1 - ss_res / ss_tot) if ss_tot > 0 else 0.0


def gauss(xs, ys, vals, gx, gy, h, chunk=40000):
    """Regresión de kernel gaussiano (Nadaraya-Watson) con ancho de banda h (m): campos suaves, sin «ojos de
    buey» alrededor de cada estación (generaliza como un mapa de climas)."""
    import numpy as np
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    v = np.asarray(vals, float)
    out = np.empty(gx.shape[0])
    for a in range(0, gx.shape[0], chunk):
        dx = gx[a:a + chunk, None] - xs[None, :]
        dy = gy[a:a + chunk, None] - ys[None, :]
        d2 = dx * dx + dy * dy
        w = np.exp(-d2 / (2.0 * h * h) + (d2.min(axis=1, keepdims=True) / (2.0 * h * h)))
        out[a:a + chunk] = (w * v).sum(axis=1) / w.sum(axis=1)
    return out


def bandwidth(xs, ys):
    """Ancho de banda automático: 1.2 × la mediana de la distancia de cada estación a su vecina (mín. 8 km)."""
    import numpy as np
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    d = np.hypot(xs[:, None] - xs[None, :], ys[:, None] - ys[None, :])
    np.fill_diagonal(d, np.inf)
    return max(8000.0, 1.2 * float(np.median(d.min(axis=1))))


STD_LAPSE = -0.0065      # °C/m: gradiente estándar, cuando el ajuste con las estaciones no es confiable


def build(stations, gx, gy, dem=None, power=2.0, method="gauss", h=None):
    """stations: [{x, y, alt, t[12], p[12]}]; gx, gy: coordenadas de los píxeles a calcular (1D);
    dem: altitud de esos píxeles (1D) o None. Devuelve dict con t (12×n), p (12×n), gradientes y r²."""
    import numpy as np
    xs = [s["x"] for s in stations]
    ys = [s["y"] for s in stations]
    alts = [s["alt"] for s in stations]
    tm = np.empty((12, gx.shape[0]))
    pm = np.empty((12, gx.shape[0]))
    lapses, r2s, fixed = [], [], []
    if method == "gauss":
        h = h or bandwidth(xs, ys)

        def interp(v):
            return gauss(xs, ys, v, gx, gy, h)
    else:
        def interp(v):
            return idw(xs, ys, v, gx, gy, power)
    for m in range(12):
        temps = [s["t"][m] for s in stations]
        if dem is not None and all(a is not None for a in alts):
            g, _a, r2 = lapse(alts, temps)
            if len(stations) < 8 or r2 < 0.6 or not (-0.0098 <= g <= -0.0030):
                fixed.append(m)
                g = STD_LAPSE
            resid = [temps[i] - g * alts[i] for i in range(len(stations))]
            tm[m] = interp(resid) + g * dem
        else:
            g, r2 = 0.0, 0.0
            tm[m] = interp(temps)
        lapses.append(g)
        r2s.append(r2)
        pm[m] = interp([s["p"][m] for s in stations])
    return {"t": tm, "p": pm, "lapse": lapses, "r2": r2s, "method": method, "h": h, "fixed": fixed}


def classify_cells(tm, pm):
    """Fórmula de cada píxel (columnas de las matrices 12×n). Devuelve (códigos 1..k, leyenda [(código, fórmula)]).

    Los valores se redondean a 0.1 °C y 1 mm (como en las normales) y se calcula una vez por combinación."""
    import numpy as np
    n = tm.shape[1]
    codes = np.zeros(n, dtype="int16")
    cache, legend = {}, {}
    tr = np.round(tm, 1)
    pr = np.round(pm, 0)
    for i in range(n):
        key = tuple(tr[:, i]) + tuple(pr[:, i])
        f = cache.get(key)
        if f is None:
            f = formula_only(list(tr[:, i]), list(pr[:, i]))
            cache[key] = f
        if f not in legend:
            legend[f] = len(legend) + 1
        codes[i] = legend[f]
    ordered = sorted(legend.items(), key=lambda kv: (GROUP_ORDER.index(group_of(kv[0])), kv[0]))
    remap = {old: new for new, (f, old) in enumerate(ordered, start=1)}
    codes = np.vectorize(lambda c: remap.get(int(c), 0), otypes=["int16"])(codes) if n else codes
    return codes, [(remap[old], f) for f, old in ordered]


def describe(formula):
    """Nombre en palabras de una fórmula (para la leyenda): se arma con classify sobre la fórmula no se puede,
    así que se usan las letras."""
    g = group_of(formula)
    parts = [GROUP_NAMES.get(g, g)]
    if "(w0)" in formula or formula[1:3] == "w0":
        parts.append("el más seco de los subhúmedos")
    elif "(w1)" in formula or formula[1:3] == "w1":
        parts.append("humedad media")
    elif "(w2)" in formula or formula[1:3] == "w2":
        parts.append("el más húmedo de los subhúmedos")
    elif "x'" in formula.split("(")[0] or formula.endswith("x'") or "ax'" in formula or "bx'" in formula:
        parts.append("lluvias escasas todo el año")
    if "w''" in formula:
        parts.append("con canícula")
    return ", ".join(parts)
