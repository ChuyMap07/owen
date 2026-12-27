"""Libro de Excel del carbono forestal (openpyxl, sin QGIS): Resumen, Parcelas, Árboles y Método, todo con fórmulas ligadas a los datos.

Las sumas usan rangos de renglones seguidos y no SUMAR.SI por clave: para Excel las parcelas «1» y «01» son la misma."""

from . import forest_carbon as F
from .basin_excel import DARK, GRAY, GREEN, INPUT, SERIES, SOFT, _dress, _safe, _Styles

SOURCES = (
    "FAO (2026). Datos que cuentan: recetas prácticas para la estimación transparente del carbono forestal. https://openknowledge.fao.org/items/a29dfdcf-8573-4b17-98d1-306018343352",
    "IPCC (2006). Directrices para los inventarios nacionales de gases de efecto invernadero, vol. 4, cap. 4: fracción de carbono de 0.47.",
    "IPCC (2019). Refinamiento de 2019, vol. 4, cap. 4, cuadro 4.4: relación entre raíces y parte aérea.",
    "Chave et al. (2014). Improved allometric models to estimate the aboveground biomass of tropical trees. Global Change Biology 20: 3177-3190.",
)
NAMES = dict(F.POOLS)
FIRST = 5                      # primer renglón de datos en todas las hojas
_COL = {"aerea": "G", "raices": "H", "hojarasca": "K", "suelo": "L"}        # columnas de Parcelas


def _head(ws, st, title, note, last):
    st.put(ws, "A1", title, box=False, size=15, bold=True, color=DARK)
    st.put(ws, "A2", _safe(note), box=False, color=GRAY, italic=True)
    ws.sheet_view.showGridLines = False
    ws.row_dimensions[1].height = 24


def _titles(ws, st, row, names):
    from openpyxl.utils import get_column_letter
    for i, (name, width) in enumerate(names, 1):
        letter = get_column_letter(i)
        st.put(ws, "%s%d" % (letter, row), name, fill=GREEN, h="center", wrap=True, bold=True, color="FFFFFF")
        ws.column_dimensions[letter].width = max(width, ws.column_dimensions[letter].width if ws.column_dimensions[letter].customWidth else 0)
    ws.row_dimensions[row].height = 44


def write(path, title, result, trees, meta):
    """result: forest_carbon.compute(); trees: los de prepare(); meta: cf, ratios, zone, equations [(especie, texto)], fit, notes, plots, area_text, source."""
    from openpyxl import Workbook
    wb, st = Workbook(), _Styles()
    res, par, arb, met = wb.active, wb.create_sheet("Parcelas"), wb.create_sheet("Árboles"), wb.create_sheet("Método")
    res.title = "Resumen"
    pools = result["pools"]
    # ------------------------------------------------------------------ Método: los números que mandan
    _head(met, st, "Método y supuestos", "Cambia un número amarillo y todo el libro se recalcula.", "C")
    met.column_dimensions["A"].width, met.column_dimensions["B"].width, met.column_dimensions["C"].width = 44, 16, 90
    zone = F.ZONES.get(meta.get("zone") or "")
    ratio_from = "IPCC 2019, cuadro 4.4, %s, bosque natural de América" % zone[0] if zone and not meta.get("own_ratio") else "Valor dado por la persona"
    rows = [("Fracción de carbono", meta["cf"], "t de carbono por t de biomasa seca. IPCC 2006: 0.47." if meta["cf"] == F.CF else "Valor dado por la persona. El del IPCC 2006 es 0.47."),
            ("CO₂ por carbono", "=44/12", "Masa molecular del CO₂ entre la del carbono."),
            ("Raíces / parte aérea, hasta 125 t/ha", meta["ratios"][0] if meta["ratios"] else "—", ratio_from if meta["ratios"] else "Sin zona ecológica ni relación propia: las raíces NO están incluidas."),
            ("Raíces / parte aérea, más de 125 t/ha", meta["ratios"][1] if meta["ratios"] else "—", "Se elige con la biomasa aérea media del estrato." if meta["ratios"] else "")]
    fit = meta.get("fit")
    if fit:
        rows += [("Altura estimada: a", fit[0], "ln(H) = a + b · ln(D), con %d árboles medidos" % fit[3]), ("Altura estimada: b", fit[1], ""),
                 ("Altura estimada: varianza", fit[2], "Corrige el sesgo de pasar de logaritmos a metros: exp(s²/2)")]
    for i, (a, b, c) in enumerate(rows, FIRST):
        st.put(met, "A%d" % i, a, bold=True)
        st.put(met, "B%d" % i, b, fmt="0.0000", fill=INPUT if isinstance(b, float) and i != FIRST + 1 else None, h="center")
        st.put(met, "C%d" % i, _safe(c), wrap=True)
    cf, co2, r1, r2 = ("Método!$B$%d" % (FIRST + i) for i in range(4))
    ha, hb, hs = ("Método!$B$%d" % (FIRST + 4 + i) for i in range(3))
    r = FIRST + len(rows) + 1

    def block(name, lines):
        nonlocal r
        st.put(met, "A%d" % r, name, fill=GREEN, bold=True, color="FFFFFF", merge="C%d" % r)
        for line in lines:
            r += 1
            st.put(met, "A%d" % r, _safe(line), wrap=True, merge="C%d" % r, v="top")
            met.row_dimensions[r].height = 15 * (1 + len(line) // 135) + 3
        r += 2
    block("Ecuaciones de biomasa (kg; D = diámetro en cm, H = altura en m, R = densidad de la madera en g/cm³)", ["%s: %s" % (k or "Todas las especies", v) for k, v in meta["equations"]])
    block("Los cinco reservorios del IPCC", ["%s: %s" % (NAMES[k], _pool_text(k, result)) for k, _n in F.POOLS])
    block("Lo que hay que saber", (meta["notes"] or []) + [
        "El margen del 95 % es sólo el del muestreo (diferencias entre parcelas). No incluye el error de las ecuaciones, de las mediciones ni de los factores.",
        "La superficie de cada parcela y estrato debe ser la horizontal, no la medida sobre la ladera.",
        "Una parcela sin árboles cuenta como cero sólo si viene en la capa de parcelas."])
    block("Datos y fuentes", [meta["source"], "Tamaño de parcela: %s." % meta["area_text"]] + list(SOURCES))
    # ------------------------------------------------------------------ Árboles
    order = {row["plot"]: i for i, row in enumerate(result["plots"])}
    trees = sorted(trees, key=lambda t: order[t["plot"]])
    _head(arb, st, "Árboles", "Cada renglón es un árbol. La biomasa por hectárea es kg × 10 / m² de la parcela.", "J")
    _titles(arb, st, FIRST - 1, [("Parcela", 14), ("Especie", 28), ("Estado", 10), ("Diámetro (cm)", 12), ("Altura (m)", 12), ("Densidad (g/cm³)", 12), ("Origen de altura y densidad", 24),
                                 ("Área de la parcela (m²)", 13), ("Biomasa (kg)", 14), ("Biomasa (t/ha)", 14)])
    span = {}
    for i, t in enumerate(trees, FIRST):
        span.setdefault(t["plot"], [i, i])[1] = i
        cells = {"D": "D%d" % i, "H": "E%d" % i, "R": "F%d" % i}
        est = [w for w, k in (("altura estimada", "h_est"), ("densidad supuesta", "r_est")) if t.get(k)]
        height = "=EXP(%s+%s*LN(D%d)+%s/2)" % (ha, hb, i, hs) if t.get("h_est") else t.get("h")
        values = (_safe(t["plot"]), _safe(t.get("species") or ""), "muerto" if t.get("dead") else "vivo", t.get("d"), height, t.get("r"), ", ".join(est), t["area"],
                  "=" + t["eq"].excel(cells) if t.get("eq") else t["kg"], "=I%d*10/H%d" % (i, i))
        for c, v in enumerate(values, 1):
            cell = arb.cell(i, c)
            cell.value = str(v) if isinstance(v, _safe) else v
            if isinstance(v, _safe):
                cell.data_type = "s"
            if c in (4, 5, 6):
                cell.number_format = "0.00"
            elif c > 8:
                cell.number_format = "#,##0.00"
    arb.freeze_panes = "A%d" % FIRST
    # ------------------------------------------------------------------ Parcelas
    _head(par, st, "Parcelas", "Carbono por hectárea en cada parcela, ya expandido con su tamaño.", "N")
    _titles(par, st, FIRST - 1, [("Parcela", 14), ("Estrato", 24), ("Árboles", 10), ("Biomasa aérea (t/ha)", 13), ("Relación de raíces", 11), ("Biomasa de raíces (t/ha)", 13),
                                 ("Biomasa aérea (t C/ha)", 13), ("Raíces (t C/ha)", 13), ("Muertos en pie (t C/ha)", 13), ("Madera muerta caída (t C/ha)", 13), ("Hojarasca (t C/ha)", 13),
                                 ("Suelo (t C/ha)", 13), ("Carbono total (t C/ha)", 13), ("CO₂e (t/ha)", 13)])
    rng = {}
    for i, row in enumerate(result["plots"], FIRST):
        rng.setdefault(row["stratum"], [i, i])[1] = i
    dead_col = result["extra"]["muerta"]
    for i, row in enumerate(result["plots"], FIRST):
        a, b = span.get(row["plot"], (None, None))
        a0, b0 = rng[row["stratum"]]
        source = meta["plots"][row["plot"]]
        total = lambda what: "=SUMIF(Árboles!C%d:C%d,\"%s\",Árboles!J%d:J%d)" % (a, b, what, a, b) if a else 0  # noqa: E731,B023
        dead = total("muerto")
        values = {"A": _safe(row["plot"]), "B": _safe(row["stratum"]), "C": b - a + 1 if a else 0, "D": total("vivo"), "G": "=D%d*%s" % (i, cf), "M": None, "N": "=M%d*%s" % (i, co2)}
        if "raices" in pools:
            values.update(E="=IF(AVERAGE(D$%d:D$%d)<=125,%s,%s)" % (a0, b0, r1, r2), F="=D%d*E%d" % (i, i), H="=F%d*%s" % (i, cf))
        if "muerta" in pools:
            values["I"] = dead + "*" + cf if a else 0
            if dead_col:
                values["J"] = float(source[dead_col])
        for pool in ("hojarasca", "suelo"):
            if pool in pools:
                values[_COL[pool]] = float(source[result["extra"][pool]])
        values["M"] = "=SUM(G%d:L%d)" % (i, i)
        for letter in "ABCDEFGHIJKLMN":
            v = values.get(letter, "—")
            st.put(par, "%s%d" % (letter, i), v, fmt="0" if letter == "C" else "0.000" if letter == "E" else "#,##0.00", h=None if letter in "AB" else "center",
                   fill=INPUT if letter in "JKL" and v != "—" else SOFT if letter in "MN" else None, bold=letter in "MN")
    par.freeze_panes = "C%d" % FIRST
    # ------------------------------------------------------------------ Resumen
    _head(res, st, _safe(title), "Reservorios incluidos: %s.%s" % (", ".join(NAMES[p].lower() for p in pools), _missing(pools)), "L")
    _titles(res, st, FIRST - 1, [("Estrato", 28), ("Superficie (ha)", 13), ("Parcelas", 10), ("Carbono medio (t C/ha)", 13), ("Desviación estándar", 12), ("Error estándar", 11), ("± al 95 % (t C/ha)", 12),
                                 ("Error de muestreo (%)", 12), ("Mínimo del intervalo", 12), ("Máximo del intervalo", 12), ("Carbono total (t C)", 16), ("CO₂e total (t)", 16)])
    strata, last = result["strata"], FIRST + len(result["strata"]) - 1
    for i, s in enumerate(strata, FIRST):
        a, b = rng[s["name"]]
        cells = "Parcelas!M%d:M%d" % (a, b)
        many = s["n"] > 1
        values = {"A": _safe(s["name"] or "Todo el inventario"), "B": s["area"] or "—", "C": "=COUNT(%s)" % cells, "D": "=AVERAGE(%s)" % cells, "E": "=STDEV(%s)" % cells if many else "—",
                  "F": "=E%d/SQRT(C%d)" % (i, i) if many else "—", "G": "=TINV(0.05,C%d-1)*F%d" % (i, i) if many else "—", "H": "=IF(D%d>0,100*G%d/D%d,0)" % (i, i, i) if many else "—",
                  "I": "=MAX(0,D%d-G%d)" % (i, i) if many else "—", "J": "=D%d+G%d" % (i, i) if many else "—", "K": "=D%d*B%d" % (i, i) if s["area"] else "—",
                  "L": "=K%d*%s" % (i, co2) if s["area"] else "—"}
        for letter, v in values.items():
            st.put(res, "%s%d" % (letter, i), v, fmt="0" if letter == "C" else "0.0" if letter == "H" else "#,##0" if letter in "KL" else "#,##0.00", h=None if letter == "A" else "center",
                   fill=INPUT if letter == "B" and s["area"] else SOFT if letter in "DKL" else None, bold=letter in "ADKL")
    row = last + 1
    if result["total"]:
        sums = {"A": "TOTAL", "B": "=SUM(B%d:B%d)" % (FIRST, last), "C": "=SUM(C%d:C%d)" % (FIRST, last), "D": "=K%d/B%d" % (row, row), "E": "", "F": "", "G": "", "H": "", "I": "", "J": "",
                "K": "=SUM(K%d:K%d)" % (FIRST, last), "L": "=K%d*%s" % (row, co2)}
        if result["total"]["half"] is not None:
            sums.update(F="=SQRT(SUMPRODUCT((B%d:B%d*F%d:F%d)^2))/B%d" % (FIRST, last, FIRST, last, row), G="=TINV(0.05,C%d-%d)*F%d" % (row, len(strata), row),
                        H="=IF(D%d>0,100*G%d/D%d,0)" % (row, row, row), I="=MAX(0,D%d-G%d)" % (row, row), J="=D%d+G%d" % (row, row))
        for letter, v in sums.items():
            st.put(res, "%s%d" % (letter, row), v, fmt="0" if letter == "C" else "0.0" if letter == "H" else "#,##0" if letter in "KL" else "#,##0.00", h=None if letter == "A" else "center",
                   fill=DARK, bold=True, color="FFFFFF")
        row += 1
    # tabla de reservorios y gráfica
    row += 2
    st.put(res, "A%d" % (row - 1), "Carbono por reservorio (t C/ha)", box=False, bold=True, size=12, color=DARK)
    for c, name in enumerate(["Estrato"] + [NAMES[p] for p in pools]):
        st.put(res, "%s%d" % ("ABCDEF"[c], row), name, fill=GREEN, h="center", wrap=True, bold=True, color="FFFFFF")
    for i, s in enumerate(strata, row + 1):
        a, b = rng[s["name"]]
        st.put(res, "A%d" % i, _safe(s["name"] or "Todo el inventario"), bold=True)
        for c, p in enumerate(pools, 1):
            both = "SUM(Parcelas!I%d:J%d)/COUNT(Parcelas!M%d:M%d)" % (a, b, a, b)
            st.put(res, "%s%d" % ("ABCDEF"[c], i), "=" + (both if p == "muerta" else "AVERAGE(Parcelas!%s%d:%s%d)" % (_COL[p], a, _COL[p], b)), fmt="#,##0.00", h="center")
    end = row + len(strata)
    from openpyxl.chart import BarChart, Reference
    ch = BarChart()
    ch.type, ch.grouping, ch.overlap, ch.gapWidth = "col", "stacked", 100, 60
    ch.add_data(Reference(res, min_col=2, max_col=1 + len(pools), min_row=row, max_row=end), titles_from_data=True)
    ch.set_categories(Reference(res, min_col=1, min_row=row + 1, max_row=end))
    for s, color in zip(ch.series, SERIES):
        s.graphicalProperties.solidFill = color
        s.graphicalProperties.line.solidFill = color
    _dress(ch, "Carbono por hectárea y reservorio", None, "t C/ha", size=(20, 9.5), legend="b", fmt=(None, "0"))
    res.add_chart(ch, "A%d" % (end + 3))
    res.freeze_panes = "B%d" % FIRST
    for ws in (res, par, met):
        ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(path)
    return path


def _missing(pools):
    lost = [n.lower() for k, n in F.POOLS if k not in pools]
    return " NO incluidos: %s." % ", ".join(lost) if lost else ""


def _pool_text(key, result):
    if key not in result["pools"]:
        return "no incluido, no hay dato en todas las parcelas" if key != "raices" else "no incluidas, falta la zona ecológica o una relación propia"
    return {"aerea": "árboles vivos, con las ecuaciones de arriba", "raices": "biomasa aérea por la relación del IPCC o la propia",
            "muerta": "sólo árboles muertos en pie, con la ecuación de los vivos (da de más si ya perdieron ramas)" if result["only_standing"] else "árboles muertos en pie, si los hay, más el dato medido por parcela",
            "hojarasca": "dato medido por parcela", "suelo": "dato medido por parcela (anota la profundidad)"}[key]
