"""Carbono forestal a partir de un inventario de campo (puro, sin QGIS): biomasa por árbol, por hectárea y por estrato.

Sigue el camino que la FAO propone en «Datos que cuentan: recetas prácticas para la estimación transparente del carbono forestal» (2026) y las directrices
del IPCC: árbol → parcela → estrato → superficie, con los cinco reservorios por separado. Lo que no se midió se dice; nunca se rellena con un valor supuesto.

- Biomasa aérea: ecuación de la persona («0.084*D^2.475», una por especie si hace falta) o la pantropical de Chave et al. (2014), sólo para selvas.
- Raíces: relación raíz/parte aérea del IPCC (Refinamiento 2019, vol. 4, cap. 4, cuadro 4.4; bosque natural de América) o la que dé la persona.
- Carbono = biomasa × 0.47 (IPCC 2006) y CO₂e = carbono × 44/12.
- La incertidumbre es la del muestreo (entre parcelas). No incluye la de las ecuaciones ni la de los factores.
"""

import ast
import math
import re

from .text import normalize

CF, CO2 = 0.47, 44 / 12.0
CHAVE = "0.0673*(R*D^2*H)^0.976"
CHAVE_NAME = "Chave et al. (2014), ecuación 4"
MIN_PAIRS = 15                       # árboles con altura medida para poder estimar las que faltan
POOLS = (("aerea", "Biomasa aérea"), ("raices", "Raíces"), ("muerta", "Madera muerta"), ("hojarasca", "Hojarasca"), ("suelo", "Suelo"))

# zona → (nombre, raíz/aérea con hasta 125 t/ha de biomasa aérea, con más de 125, ¿sirve la ecuación de Chave?)
ZONES = {
    "selva_humeda": ("selva húmeda", 0.221, 0.221, True),
    "selva_subhumeda": ("selva subhúmeda (tropical húmeda caducifolia)", 0.2845, 0.284, True),
    "selva_seca": ("selva seca", 0.334, 0.379, True),
    "montana_tropical": ("montaña tropical", 0.348, 0.283, False),
    "subtropical_humedo": ("subtropical húmedo", 0.175, 0.284, False),
    "subtropical_seco": ("subtropical seco", 0.336, 0.352, False),
    "templado_coniferas": ("templado oceánico, coníferas", 0.337, 0.338, False),
    "templado_latifoliadas": ("templado continental, latifoliadas", 0.481, 0.277, False),
}
_ZONE_RX = (
    ("templado_coniferas", r"templad\w* (?:oceanic\w* )?(?:de |con )?(?:coniferas|pinos?)|temperate (?:conifer\w*|pine)"),
    ("templado_latifoliadas", r"templad\w* (?:continental )?(?:de |con )?(?:latifoliad\w*|encinos?|hojosas)|temperate broad ?lea\w*"),
    ("montana_tropical", r"(?:montana|montanos[oa]|mountain|montanha|montagne)\w* tropical\w*|(?:tropical|bosque mesofilo de) (?:mountain|montan)\w*|bosque mesofilo|bosque de niebla|cloud forest"),
    ("subtropical_humedo", r"sub ?tropical\w* (?:humed|humid|umid)\w*|humid sub ?tropical"),
    ("subtropical_seco", r"sub ?tropical\w* (?:sec|dry)\w*|dry sub ?tropical"),
    ("selva_subhumeda", r"(?:selvas?|bosques?|florestas?|forets?) (?:tropical\w* )?(?:sub ?humed|sub ?humid|subumid|mediana)\w*|tropical moist"),
    ("selva_seca", r"(?:selvas?|bosques?|florestas?|forets?) (?:tropical\w* )?(?:sec[ao]s?|seche|baja|caducifoli[ao])\w*|tropical dry|dry tropical"),
    ("selva_humeda", r"(?:selvas?|bosques?|florestas?|forets?) (?:tropical\w* )?(?:humed|humid|umid|lluvios|alta|perennifoli)\w*|rain ?forests?|tropical wet"),
)

FIELDS = {
    "dbh": r"^(?:dap|dbh|dn|d130|diam\w*|dap_?cm|dbh_?cm|dn_?cm|diametro\w*)$",
    "height": r"^(?:alt|altura\w*|alt_?(?:tot\w*|m)|h|ht|h_?(?:tot\w*|m)|height\w*|hauteur\w*)$",
    "species": r"^(?:especies?|sp|spp|species|nom_?cient\w*|nombre_?cient\w*|scientific\w*|espece\w*|especie\w*)$",
    "density": r"^(?:densidad(?:_?(?:mad\w*|g_?cm3|basica))?|dens|rho|wd|wood_?dens\w*|wsg|densidade\w*|densite\w*)$",
    "plot": r"^(?:parcelas?|sitios?|plots?|plot_?id|id_?(?:parcela|sitio|plot)|parcela_?id|sitio_?id|placettes?|cve_?(?:sitio|parcela)|unidad_?muestreo)$",
    "status": r"^(?:estado_?arbol|condicion\w*|cond|status|vivo\w*|vitalidad|estatus|muerto|tree_?status)$",
    "plot_area": r"^(?:area_?(?:parcela|sitio|plot|m2)|sup_?(?:parcela|sitio|m2)|plot_?area\w*|superficie_?(?:parcela|sitio))$",
    "deadwood": r"^(?:c_?)?(?:madera_?muerta|mat\w*_?lenoso|dead_?wood|madeira_?morta|bois_?mort)\w*$",
    "litter": r"^(?:c_?)?(?:hojarasca|mantillo|litter|serapilheira|serrapilheira|litiere)\w*$",
    "soil": r"^(?:c_?)?(?:suelo|soil|solo|sol|cos|soc)(?:_?(?:c|tc?_?ha|carbono))?$",
}
_DEAD = {"muerto", "muerta", "muerto en pie", "muerta en pie", "muertos", "seco", "seca", "dead", "standing dead", "morto", "morta", "mort", "m", "d"}
_ALIVE = {"vivo", "viva", "vivos", "alive", "live", "living", "vivant", "v", "a", "l", "en pie", "sano", "sana"}


class CarbonError(ValueError):
    """Un dato que falta o no puede ser: el mensaje va tal cual a la persona."""


def guess(names, what):
    """El campo que parece ser `what`, o None."""
    return next((n for n in names if re.match(FIELDS[what], normalize(n).replace(" ", "_"))), None)


def zone_in(text):
    n = normalize(text or "").replace("_", " ")
    return next((k for k, rx in _ZONE_RX if re.search(rx, n) or k.replace("_", " ") == n), None)


def parse_area(text):
    """Metros cuadrados de «400 m²», «20 x 20 m» o «radio de 11.28 m»; None si no lo dice."""
    n = normalize(str(text or "")).replace("²", "2").replace("×", "x")
    num = r"(\d+(?:[.,]\d+)?)"
    val = lambda s: float(s.replace(",", "."))  # noqa: E731
    metres = r"\s*(?:m|mts?|metros?|meters?|metres?)\b"
    m = re.search(num + r"(?:\s*(?:m|metros|meters|metres))?\s*(?:x|por|by|par)\s*" + num + metres, n)
    if m:
        return val(m[1]) * val(m[2])
    m = re.search(r"\b(?:radio|radius|raio|rayon)\w*\s*(?:de|of|=|:)?\s*" + num + metres, n) or re.search(num + metres + r"\s*(?:de |of )?(?:radio|radius|raio|rayon)\b", n)
    if m:
        return round(math.pi * val(m[1]) ** 2, 2)
    m = re.search(num + r"\s*(?:m2\b|m\^2|(?:metros|metres|mts) (?:cuadrados|quadrados|carres)|square (?:meters|metres)|sq\.? ?m\b)", n)
    return val(m[1]) if m else None


def is_dead(value, field=""):
    """True, False o None si no se entiende. En un campo «muerto» manda el sí o no."""
    n = normalize(str(value)).strip()
    if n in ("1", "0", "true", "false", "si", "no", "yes"):
        yes = n in ("1", "true", "si", "yes")
        name = normalize(field)
        if name.startswith("vivo"):
            return not yes
        return yes if name.startswith("muerto") else None
    return True if n in _DEAD else False if n in _ALIVE else None


# ------------------------------------------------------------------------------------------------ ecuaciones de la persona
_VARS = {"d": "D", "dap": "D", "dbh": "D", "dn": "D", "h": "H", "alt": "H", "altura": "H", "ht": "H", "r": "R", "rho": "R", "densidad": "R", "wd": "R", "ρ": "R"}
_FUNCS = {"ln": (math.log, "LN"), "exp": (math.exp, "EXP"), "log10": (math.log10, "LOG10"), "sqrt": (math.sqrt, "SQRT")}
_OPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "^"}
_REST = {"*", "otras", "otros", "resto", "las demas", "demas", "others", "other", "outras", "autres", "todas"}


class Equation:
    """Una ecuación de biomasa en kg con D (cm), H (m) y R (densidad de la madera, g/cm³). Sólo cuentas: nunca ejecuta código."""

    def __init__(self, text):
        self.text = text.strip()
        plain = re.sub(r"^\s*(?:agb|bat?|biomasa|b|y)\s*=\s*", "", self.text, flags=re.I)
        plain = plain.replace("²", "^2").replace("³", "^3").replace("×", "*").replace("·", "*").replace("−", "-").replace("[", "(").replace("]", ")")
        plain = re.sub(r"(?<=\d),(?=\d)", ".", plain).replace("^", "**")
        if not plain or len(plain) > 300:
            raise CarbonError("No entendí la ecuación «%s»." % self.text[:80])
        try:
            self.tree = ast.parse(plain.strip(), mode="eval").body
            self.vars = set()
            self._check(self.tree)
        except (SyntaxError, RecursionError, MemoryError):
            raise CarbonError("No entendí la ecuación «%s». Escríbela como 0.084*D^2.475, con D en cm, H en m y R en g/cm³." % self.text[:80])
        if not self.vars:
            raise CarbonError("La ecuación «%s» no usa el diámetro (D)." % self.text[:80])

    def _check(self, node):
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            self._check(node.left)
            self._check(node.right)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            self._check(node.operand)
        elif isinstance(node, ast.Constant) and type(node.value) in (int, float):
            pass
        elif isinstance(node, ast.Name) and node.id.lower() in _VARS:
            self.vars.add(_VARS[node.id.lower()])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and len(node.args) == 1 and not node.keywords:
            name = node.func.id.lower()
            if name == "log":
                raise CarbonError("En la ecuación «%s» no sé qué logaritmo es «log»: escribe ln (natural) o log10." % self.text[:80])
            if name not in _FUNCS:
                raise CarbonError("No conozco «%s» en la ecuación. Puedes usar ln, log10, exp y sqrt." % name[:30])
            self._check(node.args[0])
        else:
            raise CarbonError("No entendí la ecuación «%s». Escríbela como 0.084*D^2.475, con D en cm, H en m y R en g/cm³." % self.text[:80])

    def __call__(self, d, h=None, r=None):
        values = {"D": d, "H": h, "R": r}

        def go(n):
            if isinstance(n, ast.Constant):
                return float(n.value)
            if isinstance(n, ast.Name):
                return float(values[_VARS[n.id.lower()]])
            if isinstance(n, ast.Call):
                return _FUNCS[n.func.id.lower()][0](go(n.args[0]))
            if isinstance(n, ast.UnaryOp):
                return -go(n.operand) if isinstance(n.op, ast.USub) else go(n.operand)
            a, b = go(n.left), go(n.right)
            return {ast.Add: lambda: a + b, ast.Sub: lambda: a - b, ast.Mult: lambda: a * b, ast.Div: lambda: a / b, ast.Pow: lambda: a ** b}[type(n.op)]()
        try:
            kg = go(self.tree)
        except (ArithmeticError, ValueError):
            kg = None
        if not isinstance(kg, float) or not math.isfinite(kg) or kg < 0:
            raise CarbonError("La ecuación «%s» no da una biomasa válida para un árbol de %g cm." % (self.text[:80], d))
        return kg

    def excel(self, cells):
        """La misma ecuación como fórmula de Excel; `cells` = {"D": "D5", …}. Con paréntesis en todo: Excel ordena distinto el signo y las potencias."""
        def go(n):
            if isinstance(n, ast.Constant):
                return repr(n.value)
            if isinstance(n, ast.Name):
                return cells[_VARS[n.id.lower()]]
            if isinstance(n, ast.Call):
                return "%s(%s)" % (_FUNCS[n.func.id.lower()][1], go(n.args[0]))
            if isinstance(n, ast.UnaryOp):
                return "(0%s%s)" % ("-" if isinstance(n.op, ast.USub) else "+", go(n.operand))
            return "(%s%s%s)" % (go(n.left), _OPS[type(n.op)], go(n.right))
        return go(self.tree)


def equations(text):
    """«Pinus: 0.084*D^2.475; otras: …» → [(especie o None, Equation)]. Sin nombre, la ecuación vale para todos."""
    out = []
    for part in re.split(r";|\n", text or ""):
        if not part.strip():
            continue
        name, sep, body = part.partition(":")
        key = normalize(name).strip() if sep else ""
        out.append((None if not sep or key in _REST else key, Equation(body if sep else part)))
    if not out:
        raise CarbonError("No entendí la ecuación «%s»." % (text or ""))
    if len({k for k, _e in out}) < len(out):
        raise CarbonError("Hay dos ecuaciones para la misma especie.")
    return out


def pick(eqs, species):
    """La ecuación de la especie: la de nombre más largo que coincida («pinus patula» antes que «pinus»), o la general."""
    n = normalize(species or "").strip()
    named = [(len(k), e) for k, e in eqs if k and re.match(re.escape(k) + r"(?!\w)", n)]
    return max(named, key=lambda x: x[0])[1] if named else next((e for k, e in eqs if k is None), None)


# ------------------------------------------------------------------------------------------------ cuentas
_T95 = (12.706205, 4.302653, 3.182446, 2.776445, 2.570582, 2.446912, 2.364624, 2.306004, 2.262157, 2.228139, 2.200985, 2.178813, 2.160369, 2.144787, 2.131450,
        2.119905, 2.109816, 2.100922, 2.093024, 2.085963, 2.079614, 2.073873, 2.068658, 2.063899, 2.059539, 2.055529, 2.051831, 2.048407, 2.045230, 2.042272)


def t95(df):
    """t de Student para un intervalo de confianza del 95 %."""
    if df < 1:
        return None
    if df <= len(_T95):
        return _T95[df - 1]
    z = 1.959964
    return z + (z ** 3 + z) / (4.0 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96.0 * df * df)


def spread(values):
    """(media, desviación estándar o None con un solo dato)."""
    n = len(values)
    mean = sum(values) / float(n)
    return mean, math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1)) if n > 1 else None


def fit_heights(pairs):
    """(a, b, s², n) de ln(H) = a + b·ln(D) con los árboles que sí tienen altura."""
    xs, ys = [math.log(d) for d, _h in pairs], [math.log(h) for _d, h in pairs]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if n < MIN_PAIRS or sxx < 1e-6:
        return None
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    a = my - b * mx
    return a, b, sum((y - a - b * x) ** 2 for x, y in zip(xs, ys)) / (n - 2), n


def _middle(values):
    v = sorted(values)
    return v[len(v) // 2]


def prepare(trees, eqs, density=None):
    """Revisa los árboles y completa altura y densidad cuando hay con qué. Devuelve (árboles, notas, regresión de alturas).

    Cada árbol: plot, d (cm), y si los hay h (m), r (g/cm³), species, dead, area (m² de su parcela), kg (biomasa ya calculada)."""
    notes = []
    no_plot = sum(1 for t in trees if t.get("plot") in (None, ""))
    if no_plot:
        raise CarbonError("Hay %d árboles sin parcela. Corrígelos antes de calcular: sin su parcela no se pueden pasar a hectáreas." % no_plot)
    ready = all(t.get("kg") is not None for t in trees)
    if not ready:
        if any(t.get("kg") is not None for t in trees):
            raise CarbonError("El campo de biomasa tiene valores vacíos en %d árboles." % sum(1 for t in trees if t.get("kg") is None))
        bad = [t for t in trees if not t.get("d") or t["d"] <= 0]
        if bad:
            raise CarbonError("Hay %d árboles sin diámetro (parcelas: %s). Si los dejo fuera, el carbono sale de menos: complétalos o bórralos."
                              % (len(bad), ", ".join(sorted({str(t["plot"]) for t in bad})[:8])))
        ds = [t["d"] for t in trees]
        if max(ds) < 3:
            raise CarbonError("El diámetro más grande es %g: parece estar en metros. Lo necesito en centímetros." % max(ds))
        if _middle(ds) > 120:
            raise CarbonError("La mitad de los diámetros pasa de %g: parecen estar en milímetros o ser perímetros. Los necesito en centímetros." % _middle(ds))
    elif any(t["kg"] < 0 for t in trees):
        raise CarbonError("El campo de biomasa tiene valores negativos.")
    if any(not t.get("area") or t["area"] <= 0 for t in trees):
        raise CarbonError("Falta el tamaño de la parcela, en metros cuadrados.")
    out, fit = [dict(t) for t in trees], None
    if ready:
        return out, notes, fit
    lost = {}
    for t in out:
        t["eq"] = pick(eqs, t.get("species"))
        if t["eq"] is None:
            lost[t.get("species") or "(sin especie)"] = lost.get(t.get("species") or "(sin especie)", 0) + 1
    if lost:
        raise CarbonError("Falta la ecuación de %d especies: %s. Agrega la suya o una general con «otras: …»." % (len(lost), ", ".join(sorted(lost, key=lambda k: -lost[k])[:8])))
    need_h, need_r = [t for t in out if "H" in t["eq"].vars], [t for t in out if "R" in t["eq"].vars]
    if need_h:
        pairs = [(t["d"], t["h"]) for t in out if t.get("h") and t["h"] > 0 and not t.get("dead")]
        if pairs and max(h for _d, h in pairs) > 120:
            raise CarbonError("Hay alturas de más de 120 m. Las necesito en metros.")
        missing = [t for t in need_h if not t.get("h") or t["h"] <= 0]
        if missing:
            fit = fit_heights(pairs) if len(pairs) >= MIN_PAIRS else None
            if not fit:
                raise CarbonError("La ecuación usa la altura y faltan %d. Para estimarlas necesito al menos %d árboles con altura medida; o dame una ecuación que sólo use el diámetro." % (len(missing), MIN_PAIRS))
            for t in missing:
                t["h"], t["h_est"] = math.exp(fit[0] + fit[1] * math.log(t["d"]) + fit[2] / 2), True
            notes.append("Estimé la altura de %d árbol(es) con la relación diámetro-altura de los %d que sí la tienen." % (len(missing), fit[3]))
    if need_r:
        known = [t["r"] for t in out if t.get("r") and t["r"] > 0]
        if known and _middle(known) > 1.5:
            raise CarbonError("La densidad de la madera parece estar en kg/m³. La necesito en g/cm³ (por ejemplo 0.55).")
        by_sp, by_plot = {}, {}
        for t in out:
            if t.get("r") and t["r"] > 0:
                by_sp.setdefault(normalize(t.get("species") or ""), []).append(t["r"])
                by_plot.setdefault(t["plot"], []).append(t["r"])
        filled = 0
        for t in need_r:
            if t.get("r") and t["r"] > 0:
                continue
            same = by_sp.get(normalize(t.get("species") or "")) if t.get("species") else None
            pool = same or by_plot.get(t["plot"])
            r = sum(pool) / len(pool) if pool else density
            if not r:
                raise CarbonError("La ecuación usa la densidad de la madera. Dime en qué campo está (g/cm³) o un valor promedio, por ejemplo 0.55.")
            t["r"], t["r_est"] = r, True
            filled += bool(pool)
        if filled:
            notes.append("A %d árbol(es) sin densidad de madera les puse el promedio de su especie o de su parcela." % filled)
        if len(need_r) > filled and any(t.get("r_est") for t in need_r) and density:
            notes.append("Usé una sola densidad de madera (%g g/cm³) donde no había dato. Si las especies son muy distintas, cambia el resultado." % density)
    small = sum(1 for t in out if t["d"] < 5)
    if small and any(e.text == CHAVE for _k, e in eqs):
        notes.append("%d árboles miden menos de 5 cm de diámetro, fuera de los datos con que se hizo la ecuación." % small)
    for t in out:
        t["kg"] = t["eq"](t["d"], t.get("h"), t.get("r"))
    big = max(out, key=lambda t: t["kg"])
    if big["kg"] > 100000:
        raise CarbonError("Un árbol de %g cm sale con %.0f toneladas de biomasa. Revisa la ecuación: D va en cm y el resultado en kg." % (big["d"], big["kg"] / 1000))
    return out, notes, fit


def compute(trees, plots, areas, ratios=None, cf=CF):
    """Carbono por parcela y por estrato.

    trees: los de prepare(). plots: {clave: {"stratum": …, "deadwood"/"litter"/"soil": t C/ha}}, con TODAS las parcelas, también las que no tienen árboles.
    areas: {estrato: hectáreas o None}. ratios: (hasta 125 t/ha, más de 125) o None = raíces sin estimar.
    Devuelve {"plots": […], "strata": […], "total": …, "pools": [reservorios incluidos]}; todo en t C/ha y t C."""
    dead_seen = any(t.get("dead") is not None for t in trees)
    extra = {}
    for key, pool in (("deadwood", "muerta"), ("litter", "hojarasca"), ("soil", "suelo")):
        have = [p.get(key) is not None for p in plots.values()]
        extra[pool] = key if have and all(have) else None
    pools = ["aerea"] + (["raices"] if ratios else []) + (["muerta"] if dead_seen or extra["muerta"] else []) + [p for p in ("hojarasca", "suelo") if extra[p]]
    live, dead = dict.fromkeys(plots, 0.0), dict.fromkeys(plots, 0.0)
    for t in trees:
        (dead if t.get("dead") else live)[t["plot"]] += t["kg"] * 10.0 / t["area"]          # kg/m² → t/ha
    groups = {}
    for key, p in plots.items():
        groups.setdefault(p.get("stratum") or "", []).append(key)
    rows, strata = [], []
    for name in sorted(groups, key=lambda s: normalize(s)):
        keys = sorted(groups[name], key=lambda k: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", str(k))])
        agb = sum(live[k] for k in keys) / len(keys)
        ratio = ratios[0 if agb <= 125 else 1] if ratios else None
        mine = []
        for k in keys:
            row = {"plot": k, "stratum": name, "agb": live[k], "aerea": live[k] * cf, "en_pie": dead[k] * cf}
            if ratio is not None:
                row["raices"] = live[k] * ratio * cf
            if "muerta" in pools:
                row["muerta"] = dead[k] * cf + (float(plots[k]["deadwood"]) if extra["muerta"] else 0.0)
            for pool in ("hojarasca", "suelo"):
                if extra[pool]:
                    row[pool] = float(plots[k][extra[pool]])
            row["total"] = sum(row[p] for p in pools)
            mine.append(row)
        rows += mine
        mean, sd = spread([r["total"] for r in mine])
        n, area = len(mine), areas.get(name)
        se = sd / math.sqrt(n) if sd is not None else None
        half = t95(n - 1) * se if se is not None else None
        strata.append({"name": name, "n": n, "area": area, "mean": mean, "sd": sd, "se": se, "half": half, "error": 100 * half / mean if half is not None and mean else None,
                       "agb": agb, "ratio": ratio, "pools": {p: sum(r[p] for r in mine) / n for p in pools}, "total": mean * area if area else None})
    total = None
    if all(s["area"] for s in strata):
        c = sum(s["total"] for s in strata)
        total = {"c": c, "co2": c * CO2, "area": sum(s["area"] for s in strata), "half": None, "error": None}
        if all(s["se"] is not None for s in strata):
            df = sum(s["n"] - 1 for s in strata)
            total["half"] = t95(df) * math.sqrt(sum((s["area"] * s["se"]) ** 2 for s in strata))
            total["error"] = 100 * total["half"] / c if c else None
    return {"plots": rows, "strata": strata, "total": total, "pools": pools, "extra": extra, "only_standing": "muerta" in pools and not extra["muerta"]}
