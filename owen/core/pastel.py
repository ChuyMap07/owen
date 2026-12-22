"""Colores pastel para mapas estadísticos (2.49.0): azul, amarillo, verde y morado, como los usa Chuy. Puro, sin QGIS.

La rampa «pastel» sigue el orden de sus mapas del país: lila, crema, amarillo, celeste y verde, de menor a mayor, en tonos
suaves para que los nombres se lean encima; «vivo» son sus tonos originales. «morada» va del amarillo al morado y cada
paso es más oscuro, para cuando también se imprime en blanco y negro. Las divergentes separan lo que baja de lo que sube, y
las de categorías dan un color distinto a cada grupo.
"""

import re

from .text import normalize
from .wada import hex_to_lab, lab_to_hex

RAMPS = {
    "pastel": ("#DDD7EC", "#FBF6CE", "#F6DF7C", "#96CDE6", "#6DBD8C"),
    "vivo": ("#DAD9E8", "#FDFBC6", "#F3EE22", "#5CF2F2", "#12E873"),
    "morada": ("#FAF3B5", "#CDE7AE", "#98D2C0", "#86B4DC", "#8F7FC6"),
    "azul": ("#E9F2FB", "#C5DDF2", "#9CC3E6", "#74A4D4", "#5583BC"),
    "verde": ("#EEF7E2", "#CDE7BF", "#A3D2A2", "#76B68A", "#4E9672"),
    "morado": ("#F4EEF9", "#DCCDEC", "#C0A9DC", "#A085C8", "#7F63AE"),
    "amarillo": ("#FFFBE0", "#FDF0AF", "#F8DF80", "#EDC558", "#D29C3A"),
}
DIVERGING = {
    "pastel": ("#8A70BE", "#C9B6E2", "#F7F4E6", "#B4DBB4", "#5FA67E"),            # baja morado, sube verde
    "azul-amarillo": ("#5B8FC7", "#B1D0EA", "#F8F5E6", "#F8E29A", "#D9A83F"),
}
CATEGORIES = ("#A9CBE8", "#FBE59A", "#B5DDB0", "#CDB8E4", "#F7C6B0", "#A3DAD4", "#F2BCD0", "#D8D2C0")
# Bivariado 3 × 3 (variable 1, variable 2): amarillo y azul que al juntarse dan verde.
BIVARIATE = {
    (1, 1): "#F1EFE6", (1, 2): "#C2D6EC", (1, 3): "#89ABDB",
    (2, 1): "#F8E8A6", (2, 2): "#C1DAB6", (2, 3): "#83B5B4",
    (3, 1): "#EFCB62", (3, 2): "#A8C377", (3, 3): "#58957A",
}

_COLOR_WORDS = (
    ("azul", r"azul(?:es)?|celestes?|blues?|bleus?|bleues?"),
    ("amarillo", r"amarill[oa]s?|yellows?|amarel[oa]s?|jaunes?"),
    ("verde", r"verdes?|greens?|verts?|vertes?"),
    ("morado", r"morad[oa]s?|moradit[oa]s?|violetas?|lilas?|lavanda|purpuras?|purples?|violets?|rox[oa]s?|violettes?|lavender"),
)
_WORD = re.compile(r"\b(?:pastel(?:es)?|pastell?|tonos? (?:suaves?|claros?|tenues?)|colores? (?:suaves?|tenues?)|"
                   r"soft colou?rs?|cores suaves|couleurs douces)\b")
# «diagrama/gráfico de pastel» es otra cosa
_PIE = re.compile(r"\b(?:graficos?|graficas?|diagramas?|chart|charts)\s+(?:de\s+|en\s+)?(?:pastel|pasteles)\b|"
                  r"\b(?:pastel|pasteles)\s+(?:por|en)\s+cada\b")


def mentions(n):
    """¿La frase (normalizada) pide colores pastel? Los gráficos de pastel no cuentan."""
    return bool(_WORD.search(_PIE.sub(" ", n)))


def colors_in(n):
    """Colores de la familia pastel nombrados en la frase, en orden: «azul, amarillo y verde»."""
    found = []
    for key, rx in _COLOR_WORDS:
        m = re.search(r"\b(?:%s)\b" % rx, n)
        if m:
            found.append((m.start(), key))
    return [k for _p, k in sorted(found)]


def interpolate(stops, count):
    """`count` colores parejos a lo largo de `stops`, en L*a*b* y respetando el orden."""
    labs = [hex_to_lab(h) for h in stops]
    if count <= 1:
        return [stops[-1]]
    out = []
    for i in range(count):
        t = i * (len(labs) - 1) / float(count - 1)
        k = min(int(t), len(labs) - 2)
        out.append(lab_to_hex(tuple(labs[k][j] + (labs[k + 1][j] - labs[k][j]) * (t - k) for j in range(3))))
    return out


def ramp(name="pastel", count=5, diverging=False):
    """Colores de la rampa. `name`: pastel, azul, amarillo, verde, morado, o varios («azul y amarillo»)."""
    n = normalize(str(name or "pastel"))
    if "wada" in n:
        from . import wada
        spec = n.replace("sanzo", " ").replace("wada", " ").strip()
        pid = int(spec) if spec.isdigit() else wada.number_in(spec)
        base = [c["hex"] for c in (wada.palette(pid) or wada.palette(wada.pick(1, spec)[0][0]))["colors"]]
        return interpolate(wada.diverging(base), count) if diverging else wada.spread(base, count)
    if diverging:
        both = set(colors_in(n))
        return interpolate(DIVERGING["azul-amarillo" if both == {"azul", "amarillo"} else "pastel"], count)
    if re.search(r"\bviv[oa]s?\b|\bintens[oa]s?\b|\bbright\b|\bvivid\b", n):
        return interpolate(RAMPS["vivo"], count)
    if n in RAMPS:
        return interpolate(RAMPS[n], count)
    cols = colors_in(n)
    if len(cols) == 1:
        return interpolate(RAMPS[cols[0]], count)
    if len(cols) in (2, 3):         # de claro a oscuro, con los tonos que pidió la persona
        order = [c for c in ("amarillo", "verde", "azul", "morado") if c in cols]
        first = RAMPS[order[0]][0 if order[0] != "amarillo" else 1]
        middle = [RAMPS[c][2] for c in order[1:-1]]
        return interpolate([first] + middle + [RAMPS[order[-1]][2], RAMPS[order[-1]][4]], count)
    return interpolate(RAMPS["pastel"], count)


def categories(count, name=""):
    """Colores para grupos. Con más de 8 se repiten en otro tono para que no haya dos iguales."""
    chosen = colors_in(normalize(str(name or "")))
    base = list(CATEGORIES)
    if chosen:
        first = [dict(azul=CATEGORIES[0], amarillo=CATEGORIES[1], verde=CATEGORIES[2],
                      morado=CATEGORIES[3])[c] for c in chosen]
        base = first + [c for c in base if c not in first]
    out = []
    for i in range(max(count, 0)):
        L, a, b = hex_to_lab(base[i % len(base)])
        turn = i // len(base)
        out.append(lab_to_hex((max(35.0, L - 13.0 * turn), a * (1 + 0.25 * turn), b * (1 + 0.25 * turn))))
    return out


def map_coloring(neighbors, colors=4, budget=60000):
    """Un color por polígono sin que dos vecinos lo repitan: {id: 0…}. Empieza con `colors` (4 alcanzan para casi
    cualquier mapa) y agrega otro sólo si hace falta. `neighbors`: {id: {ids que lo tocan}}."""
    ids = list(neighbors)
    for limit in range(max(1, colors), 9):
        out, steps = {}, [0]

        def pick():
            best, key = None, None
            for i in ids:
                if i not in out:
                    used = {out[j] for j in neighbors[i] if j in out}
                    k = (len(used), len(neighbors[i]))
                    if key is None or k > key:
                        best, key = i, k
            return best

        if len(ids) > 400:              # muchos polígonos: por grado, sin volver atrás
            for i in sorted(ids, key=lambda x: -len(neighbors[x])):
                used = {out[j] for j in neighbors[i] if j in out}
                free = [c for c in range(limit) if c not in used]
                if not free:
                    break
                count = [sum(1 for v in out.values() if v == c) for c in free] if len(out) < 400 else [
                    (len(out) + c) % limit for c in free]
                out[i] = free[count.index(min(count))]
            if len(out) == len(ids):
                return out
            continue

        def solve():
            i = pick()
            if i is None:
                return True
            used = {out[j] for j in neighbors[i] if j in out}
            tally = [0] * limit
            for v in out.values():
                tally[v] += 1
            for c in sorted((c for c in range(limit) if c not in used), key=lambda c: tally[c]):
                steps[0] += 1
                if steps[0] > budget:
                    return False
                out[i] = c
                if solve():
                    return True
                del out[i]
            return False

        if solve():
            return out
    return {i: k % 8 for k, i in enumerate(ids)}
