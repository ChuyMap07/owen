"""Parámetros geomorfológicos de cuencas en Excel (openpyxl, sin QGIS): una hoja por cuenca con el proceso paso a paso y sus gráficas,
un resumen que las compara y una guía. Todo son fórmulas: al cambiar un dato se recalcula. También hace la plantilla en blanco.

Parte del libro «Geomorfología Fluvial» de Chuy (24-dic-2026): mismas tablas y gráficas, con las fórmulas ligadas a los datos."""

import math
import re

GREEN, DARK, SOFT, INPUT, LINE, GRAY = "0F766E", "134E4A", "E6F2F0", "FFF7D6", "D5DDDB", "5B6663"
SERIES = ["0F766E", "C2570C", "4F46A5", "A16207", "0369A1", "BE185D", "4D7C0F", "57534E"]
RAMP = ["8C4A2F", "B8703A", "D9A04E", "EFCF7A", "F3EBA8", "C9DD8E", "8FC27A", "4F9D69", "2B7A5B"]     # de la cima a la salida
NONE = "—"
MAX_CLASSES = 60
STEPS = (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000)

KC = ((1.25, "casi redonda a oval redonda"), (1.5, "oval redonda a oval oblonga"), (1.75, "oval oblonga a rectangular oblonga"), (None, "rectangular, muy alargada"))
RE = ((.5, "muy alargada"), (.7, "alargada"), (.8, "ligeramente alargada"), (.9, "ovalada"), (None, "casi circular"))
KF = ((.22, "muy alargada"), (.3, "alargada"), (.37, "ligeramente alargada"), (.45, "ni alargada ni ancha"), (.6, "ligeramente ancha"), (.8, "ancha"), (None, "muy ancha"))
SIZE = ((25, "muy pequeña"), (250, "pequeña"), (500, "intermedia pequeña"), (2500, "intermedia grande"), (5000, "grande"), (None, "muy grande"))
AGE = ((.35, "vieja: predomina el depósito"), (.6, "madura: en equilibrio"), (None, "joven: predomina la erosión"))
DD = ((.5, "poco drenada"), (3.5, "con drenaje intermedio"), (None, "muy bien drenada"))


def available():
    try:
        import openpyxl  # noqa: F401
        return True
    except ImportError:
        return False


def pick_step(relief, target=15):
    """Intervalo redondo que da como mucho `target` franjas."""
    for s in STEPS:
        if relief / float(s) <= target:
            return float(s)
    return float(STEPS[-1])


def limits(zmin, zmax, step):
    """(cota superior, cota inferior, número de franjas) de la tabla altimétrica."""
    top, bottom = math.ceil(round(zmax / step, 9)) * step, math.floor(round(zmin / step, 9)) * step
    if top <= bottom:
        top = bottom + step
    return top, bottom, int(round((top - bottom) / step))


def label_of(value, table):
    for limit, name in table:
        if limit is None or value < limit:
            return name


def compute(b):
    """Los mismos resultados que las fórmulas del libro, en Python: para el mensaje del chat y para comprobar el Excel."""
    a, p, length = b["area"], b["perimetro"], b["longitud"]
    top, _bottom, n = limits(b["zmin"], b["zmax"], b["step"])
    counts = list(b["counts"])
    if len(counts) != n:
        raise ValueError("La tabla necesita %d franjas y llegaron %d." % (n, len(counts)))
    total = float(sum(counts))
    relief = b["zmax"] - b["zmin"]
    out = {"area_km2": a / 1e6, "kc": .282 * p / math.sqrt(a), "re": 1.128 * math.sqrt(a) / length, "kf": a / length ** 2, "rc": 4 * math.pi * a / p ** 2,
           "desnivel": relief, "pc": 2 * relief / p}
    cum, mean, integral, median, prev_h, prev_a = 0.0, 0.0, 0.0, None, 1.0, 0.0
    simple = 0.0
    for i, c in enumerate(counts):
        hi, share = top - i * b["step"], c / total
        mean += share * (hi - b["step"] / 2.0)
        if median is None and cum + share >= .5:
            median = hi - b["step"] * (.5 - cum) / share
        cum += share
        simple += cum
        h = (max(hi - b["step"], b["zmin"]) - b["zmin"]) / relief if relief else 0.0
        integral += (cum - prev_a) * (h + prev_h) / 2.0
        prev_h, prev_a = h, cum
    k = counts.index(max(counts))
    out.update(media=mean, mediana=median, integral=integral, ponderada=b["zmin"] + integral * relief, ponderada_simple=b["zmin"] + simple / n * relief,
               frecuente=(top - (k + 1) * b["step"], top - k * b["step"], 100.0 * counts[k] / total), cobertura=100.0 * total * b["pixel"] ** 2 / a)
    root = p * p - 16 * a
    if root >= 0:
        out["L"] = (p + math.sqrt(root)) / 4.0
        out["l"] = a / out["L"]
    if b.get("corrientes_km"):
        out["dd"] = b["corrientes_km"] / out["area_km2"]
    if b.get("cauce_km") and b.get("cauce_zini") is not None and b.get("cauce_zfin") is not None:
        s = (b["cauce_zini"] - b["cauce_zfin"]) / (b["cauce_km"] * 1000.0)
        out["pend_cauce"] = 100 * s
        if s > 0:
            out["tc_h"] = .0195 * (b["cauce_km"] * 1000.0) ** .77 * s ** -.385 / 60.0
    return out


def sheet_name(name, used):
    base = re.sub(r"[\[\]:*?/\\]", " ", str(name or "Cuenca")).strip().strip("'")[:28] or "Cuenca"
    out, i = base, 2
    while out.lower() in used:
        out, i = "%s %d" % (base[:25], i), i + 1
    used.add(out.lower())
    return out


def _classes(cell, table):
    """Fórmula que nombra la clase del valor de `cell`."""
    text = '"%s"' % table[-1][1]
    for limit, name in reversed(table[:-1]):
        text = 'IF(%s<%s,"%s",%s)' % (cell, limit, name, text)
    return 'IF(ISNUMBER(%s),%s,"")' % (cell, text)


# ------------------------------------------------------------------------------------------ filas fijas de la hoja de una cuenca
INPUTS = [("name", "Nombre", ""), ("tipo", "Tipo de cuenca", ""), ("orientacion", "Orientación", ""), ("patron", "Patrón de drenaje", ""),
          ("area", "Área", "m²"), ("perimetro", "Perímetro", "m"), ("longitud", "Longitud máxima", "m"), ("zmin", "Elevación mínima", "m"),
          ("zmax", "Elevación máxima", "m"), ("step", "Intervalo altimétrico", "m"), ("pixel", "Lado del píxel del MDE", "m"),
          ("corrientes_km", "Longitud total de corrientes", "km"), ("cauce_km", "Longitud del cauce principal", "km"),
          ("cauce_zini", "Elevación donde nace el cauce", "m"), ("cauce_zfin", "Elevación de la salida", "m"), ("pend_pct", "Pendiente media del terreno (MDE)", "%")]
ROW = {k: 5 + i for i, (k, _l, _u) in enumerate(INPUTS)}
N_ROW, TOP_ROW = 21, 22          # número de franjas y cota superior, calculados
TEXT_ROW, BANNER = 26, 31
FIRST = BANNER + 2               # renglón de la cima; las franjas empiezan en FIRST + 1
RESULTS = ["area_km2", "kc", "re", "kf", "rc", "desnivel", "media", "mediana", "frecuente", "ponderada", "ponderada_simple", "integral", "pc", "dd", "L", "l", "pend_cauce",
           "tc_h", "cobertura"]
RES = {k: 5 + i for i, k in enumerate(RESULTS)}

FORMULAS = {     # clave: (nombre, unidad, fórmula, formato)
    "area_km2": ("Área", "km²", "A / 1 000 000", "#,##0.00"),
    "kc": ("Compacidad o índice de Gravelius (Kc)", "", "Kc = 0.282 · P / √A", "0.000"),
    "re": ("Relación de elongación (Re)", "", "Re = 1.128 · √A / Lm", "0.000"),
    "kf": ("Factor de forma (Kf)", "", "Kf = A / Lm²", "0.000"),
    "rc": ("Relación de circularidad (Rc)", "", "Rc = 4π · A / P²", "0.000"),
    "desnivel": ("Desnivel (H)", "m", "H = Hmáx − Hmín", "#,##0.0"),
    "media": ("Altitud media (Hm)", "m", "Hm = Σ(marca de clase · área) / Σ área", "#,##0.0"),
    "mediana": ("Altitud mediana", "m", "Cota con la mitad del área arriba y la mitad abajo", "#,##0.0"),
    "frecuente": ("Altitud más frecuente", "m", "Franja con más área (moda)", "@"),
    "ponderada": ("Altitud media ponderada (Hmp)", "m", "Hmp = Hmín + área bajo la curva hipsométrica · H", "#,##0.0"),
    "ponderada_simple": ("Hmp por suma simple", "m", "Hmín + Σ% acumulado / (n · 100) · H", "#,##0.0"),
    "integral": ("Integral hipsométrica", "", "Área bajo la curva normalizada (trapecios)", "0.000"),
    "pc": ("Pendiente de la cuenca (Pc)", "m/m", "Pc = 2H / P", "0.000"),
    "dd": ("Densidad de drenaje (Dd)", "km/km²", "Dd = Σ longitud de corrientes / A", "0.00"),
    "L": ("Rectángulo equivalente: lado mayor (L)", "km", "L = [P + √(P² − 16A)] / 4", "0.00"),
    "l": ("Rectángulo equivalente: lado menor (l)", "km", "l = A / L", "0.00"),
    "pend_cauce": ("Pendiente del cauce principal", "%", "(cota donde nace − cota de salida) / longitud · 100", "0.00"),
    "tc_h": ("Tiempo de concentración (Kirpich)", "h", "Tc = 0.0195 · L^0.77 · S^−0.385 / 60", "0.00"),
    "cobertura": ("Píxeles contra el área del polígono", "%", "Debe quedar cerca de 100", "0.0"),
}

GUIDE = [
    ("Índice de Gravelius (Kc)", "Perímetro de la cuenca contra el de un círculo de la misma área.", "Irregular o alargada: las crecidas llegan más repartidas.",
     "Compacta, parecida a un círculo: el agua se junta rápido.", "1.0 (círculo) a 2.0; más de 1.75 es muy alargada", "Gravelius (1914)"),
    ("Relación de elongación (Re)", "Diámetro del círculo de igual área contra la longitud máxima.", "Casi circular: respuesta rápida, posibles crecidas repentinas.",
     "Muy alargada: escurrimiento más lento y prolongado.", "0.6 a 1.0; menos de 0.7 es alargada", "Schumm (1956)"),
    ("Factor de forma (Kf)", "Área contra el cuadrado de la longitud máxima.", "Ancha: favorece escurrimientos rápidos e intensos.", "Estrecha y alargada: escurrimientos más lentos.",
     "Menos de 0.22 muy alargada; más de 0.80 muy ancha", "Horton (1932)"),
    ("Relación de circularidad (Rc)", "Área contra la del círculo con el mismo perímetro.", "Cercana a 1: casi circular.", "Contorno alargado o muy irregular.", "0.4 a 0.8", "Miller (1953)"),
    ("Integral hipsométrica", "Volumen de relieve que queda por erosionar.", "Más de 0.60: cuenca joven, predomina la erosión.", "Menos de 0.35: cuenca vieja, predomina el depósito.",
     "0.35 a 0.60 es madura", "Strahler (1952)"),
    ("Densidad de drenaje (Dd)", "Kilómetros de corrientes por cada km² de cuenca.", "Muchos cauces: suelo poco permeable o muy disecado, el agua sale rápido.",
     "Pocos cauces: terreno permeable o con poca pendiente.", "0.5 pobre; más de 3.5 muy bien drenada", "Horton (1945)"),
    ("Pendiente de la cuenca (Pc)", "Desnivel contra la mitad del perímetro.", "Terreno inclinado: más velocidad y erosión.", "Terreno tendido: el agua se infiltra o se queda más tiempo.",
     "Depende del relieve; sirve para comparar cuencas", "Cociente simple 2H / P"),
    ("Rectángulo equivalente", "Un rectángulo con la misma área y el mismo perímetro.", "L mucho mayor que l: cuenca alargada.", "L parecida a l: cuenca compacta.",
     "Existe si Kc es de 1.128 o más", "Roche (1963)"),
    ("Relación de bifurcación (Rb)", "Corrientes de un orden contra las del siguiente.", "Más de 5: control de fallas, plegamientos o valles angostos.", "De 3 a 5: drenaje sin control estructural.",
     "3 a 5", "Strahler (1957)"),
    ("Tiempo de concentración (Tc)", "Lo que tarda el agua del punto más lejano en llegar a la salida.", "Crecida lenta, da tiempo de avisar.", "Crecida repentina.",
     "Kirpich se hizo para cuencas pequeñas", "Kirpich (1940)"),
]


class _Styles:
    def __init__(self):
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        side = Side(style="thin", color=LINE)
        self.font = lambda **k: Font(name="Arial", **dict({"size": 10, "color": "1F2937"}, **k))
        self.fill = lambda c: PatternFill("solid", fgColor=c)
        self.box = Border(left=side, right=side, top=side, bottom=side)
        self.align = lambda h=None, wrap=False, v="center": Alignment(horizontal=h or "left", vertical=v, wrap_text=wrap, indent=0 if h == "center" else 1)

    def put(self, ws, ref, value=None, fmt=None, fill=None, h=None, wrap=False, box=True, v="center", merge=None, **font):
        c = ws[ref]
        if value is not None:
            c.value = str(value) if isinstance(value, _safe) else value
            if isinstance(value, _safe):
                c.data_type = "s"
        c.font, c.alignment = self.font(**font), self.align(h, wrap, v)
        if fmt:
            c.number_format = fmt
        cells = [c]
        if merge:
            ws.merge_cells("%s:%s" % (ref, merge))
            cells = [x for row in ws["%s:%s" % (ref, merge)] for x in row]
        for x in cells:
            if box:
                x.border = self.box
            if fill:
                x.fill = self.fill(fill)
        return c


class _safe(str):
    """Un texto que viene de los datos: nunca se escribe como fórmula."""


# ------------------------------------------------------------------------------------------ gráficas
def _text(size=900, bold=False, color="374151"):
    from openpyxl.chart.text import RichText
    from openpyxl.drawing.text import CharacterProperties, Font, Paragraph, ParagraphProperties
    cp = CharacterProperties(sz=size, b=bold, solidFill=color, latin=Font(typeface="Arial"))
    return RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=cp), endParaRPr=cp)])


def _title(text, size=1100, bold=True):
    from openpyxl.chart.text import RichText, Text
    from openpyxl.chart.title import Title
    from openpyxl.drawing.text import CharacterProperties, Font, Paragraph, ParagraphProperties, RegularTextRun
    cp = CharacterProperties(sz=size, b=bold, solidFill="1F2937", latin=Font(typeface="Arial"))
    return Title(tx=Text(rich=RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=cp), r=[RegularTextRun(rPr=cp, t=text)])])), overlay=False)


def _dress(ch, title, x=None, y=None, size=None, legend=None, fmt=(None, None)):
    from openpyxl.chart.shapes import GraphicalProperties
    from openpyxl.drawing.line import LineProperties
    ch.title, (ch.width, ch.height), ch.roundedCorners = _title(title), size or (14.4, 9.1), False
    if legend:
        ch.legend.position, ch.legend.overlay, ch.legend.txPr = legend, False, _text(800)
    else:
        ch.legend = None
    for ax, name, code in ((ch.x_axis, x, fmt[0]), (ch.y_axis, y, fmt[1])):
        if code:
            ax.number_format = code
        ax.delete, ax.txPr = False, _text(800)
        ax.title = _title(name, 850, False) if name else None
        ax.graphicalProperties = GraphicalProperties(ln=LineProperties(solidFill="9CA3AF"))
        if ax.majorGridlines is not None:
            ax.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill="E5E7EB", w=6350))
    return ch


def _bars(ws, title, axis, col, first, last, color, trend=False, labels=None, fmt="0"):
    """Barras horizontales con la franja más alta arriba, como en el libro original."""
    from openpyxl.chart import BarChart, Reference
    from openpyxl.chart.label import DataLabelList
    from openpyxl.chart.trendline import Trendline
    ch = BarChart()
    ch.type, ch.gapWidth = "bar", 35
    ch.add_data(Reference(ws, min_col=col, min_row=first, max_row=last), titles_from_data=False)
    ch.set_categories(Reference(ws, min_col=4, min_row=first, max_row=last))
    _dress(ch, title, "Altitud (m)", axis, fmt=(None, fmt))
    ch.x_axis.scaling.orientation, ch.y_axis.crosses = "maxMin", "max"
    ch.x_axis.tickLblSkip = 1 if last - first < 26 else 2
    ch.y_axis.scaling.min = 0
    s = ch.series[0]
    s.graphicalProperties.solidFill = color
    s.graphicalProperties.line.solidFill = color
    if labels:
        s.dLbls = DataLabelList(showVal=True, showSerName=False, showCatName=False, showLegendKey=False, showPercent=False, numFmt=labels, txPr=_text(750))
        s.dLbls.position = "outEnd"
    if trend:
        from openpyxl.chart.shapes import GraphicalProperties
        from openpyxl.drawing.line import LineProperties
        s.trendline = Trendline(trendlineType="movingAvg", period=2, dispRSqr=False, dispEq=False, spPr=GraphicalProperties(ln=LineProperties(solidFill="C2570C", w=15875)))
        ch.y_axis.scaling.max = 100
    return ch


def _curve(title, x, y, size=None, legend=None, fmt=("0.0", "#,##0")):
    from openpyxl.chart import ScatterChart
    ch = ScatterChart()
    ch.style, ch.scatterStyle = 2, "lineMarker"
    return _dress(ch, title, x, y, size, legend, fmt)


def _line(ch, ws, xcol, ycol, first, last, color, name=None, marker=True, dash=None, width=22225):
    from openpyxl.chart import Reference, Series
    s = Series(Reference(ws, min_col=ycol, min_row=first, max_row=last), Reference(ws, min_col=xcol, min_row=first, max_row=last), title=name)
    s.smooth = False
    s.graphicalProperties.line.solidFill, s.graphicalProperties.line.width = color, width
    if dash:
        s.graphicalProperties.line.dashStyle = dash
    s.marker.symbol = "circle" if marker else "none"
    if marker:
        s.marker.size = 5
        s.marker.graphicalProperties.solidFill = color
        s.marker.graphicalProperties.line.solidFill = color
    ch.series.append(s)
    return s


def _ramp(i, n):
    t = (len(RAMP) - 1) * i / float(max(1, n - 1))
    k = min(int(t), len(RAMP) - 2)
    a, b, f = RAMP[k], RAMP[k + 1], t - k
    return "".join("%02X" % int(round(int(a[j:j + 2], 16) * (1 - f) + int(b[j:j + 2], 16) * f)) for j in (0, 2, 4))


def _rectangle(ws, first, last):
    """El rectángulo equivalente como una sola barra: cada franja mide lo que ocupa a lo largo del lado mayor."""
    from openpyxl.chart import BarChart, Reference, Series
    ch = BarChart()
    ch.type, ch.grouping, ch.overlap, ch.gapWidth = "bar", "stacked", 100, 25
    n = last - first + 1
    for i, r in enumerate(range(first, last + 1)):
        s = Series(Reference(ws, min_col=17, min_row=r), title_from_data=False)
        from openpyxl.chart.series import SeriesLabel
        from openpyxl.chart.data_source import StrRef
        s.tx = SeriesLabel(strRef=StrRef("%s!$D$%d" % (_q(ws.title), r)))
        s.graphicalProperties.solidFill = _ramp(i, n)
        s.graphicalProperties.line.solidFill = "FFFFFF"
        ch.series.append(s)
    _dress(ch, "6. Rectángulo equivalente, de la cima a la salida", None, "Distancia sobre el lado mayor (m)", legend="b", fmt=(None, "#,##0"))
    ch.x_axis.delete = True
    return ch


def _place(ws, thing, x, y_row, widths, size=None):
    """Pone una gráfica o imagen a `x` píxeles del borde izquierdo, en el renglón `y_row`; `size` en píxeles. No cambia de tamaño con las celdas."""
    from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
    from openpyxl.drawing.xdr import XDRPositiveSize2D
    col = 0
    while col < len(widths) - 1 and x >= widths[col]:
        x -= widths[col]
        col += 1
    w, h = size
    thing.anchor = OneCellAnchor(_from=AnchorMarker(col=col, colOff=int(x * 9525), row=y_row - 1, rowOff=0), ext=XDRPositiveSize2D(int(w * 9525), int(h * 9525)))


def _pixels(ws, count):
    from openpyxl.utils import get_column_letter
    return [int(ws.column_dimensions[get_column_letter(i + 1)].width * 7 + 5) for i in range(count)]


def _break(ws, row):
    from openpyxl.worksheet.pagebreak import Break
    ws.row_breaks.append(Break(id=row - 1))


def _q(title):
    return "'%s'" % title.replace("'", "''")


# ------------------------------------------------------------------------------------------ hoja de una cuenca
def _basin_sheet(wb, st, b, title, rows, template):
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.utils import get_column_letter as L
    ws = wb.create_sheet(title)
    ws.sheet_view.showGridLines, ws.sheet_view.zoomScale = False, 85
    ws.sheet_properties.tabColor = GREEN
    for i in range(1, 19):
        ws.column_dimensions[L(i)].width = 6 if i == 1 else 13
    v = {k: "$D$%d" % r for k, r in ROW.items()}
    res = {k: "$J$%d" % r for k, r in RES.items()}
    st.put(ws, "A1", '=IF(%s="","Cuenca sin nombre",%s)' % (v["name"], v["name"]), size=18, bold=True, color=DARK, box=False)
    ws.row_dimensions[1].height = 28
    st.put(ws, "A2", _safe(b.get("source") or "Escribe los datos en las celdas amarillas; lo demás se calcula solo."), size=9, color=GRAY, box=False)

    # --- datos
    st.put(ws, "A4", "Datos de la cuenca", fill=GREEN, color="FFFFFF", bold=True, merge="E4")
    for k, name, unit in INPUTS:
        r = ROW[k]
        st.put(ws, "A%d" % r, name, merge="C%d" % r)
        val = b.get(k)
        c = st.put(ws, "D%d" % r, _safe(val) if isinstance(val, str) and val else val, fill=INPUT, h="left" if r <= ROW["patron"] else "right", color="1D4ED8", wrap=r <= ROW["patron"],
                   fmt=None if r <= ROW["patron"] else "#,##0.00" if k in ("corrientes_km", "cauce_km", "pend_pct") else "#,##0.##" if k in ("step", "pixel") else "#,##0.0")
        if k in ("step", "pixel") and (val is None or float(val).is_integer()):
            c.number_format = "#,##0"
        if r <= ROW["patron"]:
            ws.merge_cells("D%d:E%d" % (r, r))
            ws["E%d" % r].border = st.box
            if len(str(val or "")) > 30:
                ws.row_dimensions[r].height = 27
        else:
            st.put(ws, "E%d" % r, unit, color=GRAY)
    st.put(ws, "A%d" % N_ROW, "Número de franjas", merge="C%d" % N_ROW)
    st.put(ws, "A%d" % TOP_ROW, "Cota superior de la tabla", merge="C%d" % TOP_ROW)
    zlo, zhi, step, n_cell, top = v["zmin"], v["zmax"], v["step"], "$D$%d" % N_ROW, "$D$%d" % TOP_ROW
    st.put(ws, "D%d" % TOP_ROW, '=IF(COUNT(%s,%s,%s)<3,"%s",-INT(-ROUND(%s/%s,9))*%s)' % (zlo, zhi, step, NONE, zhi, step, step), "#,##0.##" if not float(b.get("step") or 1).is_integer() else "#,##0", h="right")
    st.put(ws, "D%d" % N_ROW, '=IF(COUNT(%s)=0,0,ROUND(MAX(1,(%s-INT(ROUND(%s/%s,9))*%s)/%s),0))' % (top, top, zlo, step, step, step), "0", h="right")
    st.put(ws, "E%d" % N_ROW, "")
    st.put(ws, "E%d" % TOP_ROW, "m", color=GRAY)

    # --- tabla del proceso
    f0, f1, fl = FIRST, FIRST + 1, FIRST + rows
    rng = lambda c, a=f1, z=fl: "$%s$%d:$%s$%d" % (c, a, c, z)  # noqa: E731
    st.put(ws, "A%d" % (BANNER - 1), "El proceso, paso a paso", size=13, bold=True, color=DARK, box=False)
    for a, z, text in (("A", "G", "Paso 1 · Frecuencia altimétrica"), ("H", "H", "2 · Relativa"), ("I", "J", "3 · Acumulada"), ("K", "L", "4 · Altitud media"),
                       ("M", "O", "5 · Curva hipsométrica"), ("P", "Q", "6 · Rectángulo equiv."), ("R", "R", "7 · Mediana")):
        st.put(ws, "%s%d" % (a, BANNER), text, fill=GREEN, color="FFFFFF", bold=True, h="center", merge="%s%d" % (z, BANNER) if a != z else None)
    heads = ["N.º", "Límite inferior (m)", "Límite superior (m)", "Intervalo altimétrico (m)", "Número de píxeles", "Área (m²)", "Área (km²)", "Área (%)", "Área acumulada (%)",
             "Área sobre la cota (km²)", "Marca de clase (m)", "Marca de clase × área", "Cota (m)", "Área relativa a/A", "Altura relativa h/H", "Distancia d = % · L (m)",
             "Ancho de la franja (m)", "Cota del 50 % (m)"]
    for i, h in enumerate(heads):
        st.put(ws, "%s%d" % (L(i + 1), BANNER + 1), h, fill=SOFT, bold=True, h="center", wrap=True, size=9)
    ws.row_dimensions[BANNER + 1].height = 40
    big, small = res["L"], res["l"]
    ok = "ISNUMBER(%s)" % n_cell
    zero = {4: "Cima", 9: 0, 10: 0, 13: '=IF(COUNT(%s)=0,0,%s)' % (zhi, zhi), 14: 0, 15: 1, 16: 0}
    for i in range(1, 19):
        st.put(ws, "%s%d" % (L(i), f0), zero.get(i), "0.000" if i in (14, 15) else "#,##0.0", h="center" if i == 4 else "right", color=GRAY)
    counts = b.get("counts") or []
    for k in range(1, rows + 1):
        r, p = f0 + k, f0 + k - 1
        on = lambda expr, off='""': '=IF($A%d="",%s,%s)' % (r, off, expr)  # noqa: E731,B023
        vals = [
            ('=IF(%s<=%s,%d,"")' % (k, n_cell, k), "0"),
            (on("C%d-%s" % (r, step)), "#,##0.##"), (on("%s-(%d-1)*%s" % (top, k, step)), "#,##0.##"), (on('B%d&"–"&C%d' % (r, r)), "@"),
            (counts[k - 1] if k <= len(counts) else None, "#,##0"),
            (on("E%d*%s^2" % (r, v["pixel"])), "#,##0"), (on("F%d/1000000" % r), "#,##0.0000"),
            (on("IF(SUM(%s)=0,0,F%d/SUM(%s)*100)" % (rng("F"), r, rng("F"))), "0.00"),
            (on("I%d+H%d" % (p, r)), "0.00"), (on("J%d+G%d" % (p, r), "J%d" % p), "#,##0.0000"),
            (on("(B%d+C%d)/2" % (r, r)), "#,##0.##"), (on("K%d*G%d" % (r, r)), "#,##0.00"),
            (on("MAX(B%d,%s)" % (r, zlo), "M%d" % p), "#,##0.0"),
            (on("I%d/100" % r, "N%d" % p), "0.000"),
            (on("IF(%s>%s,(M%d-%s)/(%s-%s),0)" % (zhi, zlo, r, zlo, zhi, zlo), "O%d" % p), "0.000"),
            (on('IF(ISNUMBER(%s),I%d/100*%s*1000,"")' % (big, r, big)), "#,##0.0"), (on('IF(ISNUMBER(%s),H%d/100*%s*1000,"")' % (big, r, big)), "#,##0.0"),
            (on('IF(AND(I%d>=50,I%d<50),C%d-%s*(50-I%d)/H%d,"")' % (r, p, r, step, p, r)), "#,##0.00")]
        for i, (val, fmt) in enumerate(vals, 1):
            whole = float(b.get("step") or 1).is_integer() and i in (2, 3)
            st.put(ws, "%s%d" % (L(i), r), val, "#,##0" if whole else "#,##0.0" if fmt == "#,##0.##" else fmt, h="center" if i in (1, 4) else "right",
                   fill=INPUT if i == 5 else None, color="1D4ED8" if i == 5 else "1F2937")
    t = fl + 1
    st.put(ws, "A%d" % t, "Total", bold=True, fill=SOFT, merge="D%d" % t)
    for col, fmt in (("E", "#,##0"), ("F", "#,##0"), ("G", "#,##0.0000"), ("H", "0.00"), ("L", "#,##0.00"), ("Q", "#,##0.0")):
        st.put(ws, "%s%d" % (col, t), "=SUM(%s%d:%s%d)" % (col, f1, col, fl), fmt, h="right", bold=True, fill=SOFT)
    table = "A%d:R%d" % (f1, fl)
    ws.conditional_formatting.add(table, FormulaRule(formula=['$A%d=""' % f1], font=st.font(color="FFFFFF"), stopIfTrue=False))
    ws.conditional_formatting.add("D%d:H%d" % (f1, fl), FormulaRule(formula=['AND($A%d<>"",$H%d>0,$H%d=MAX($H$%d:$H$%d))' % (f1, f1, f1, f1, fl)], fill=st.fill("FDE68A"), font=st.font(bold=True)))
    if template:
        ws.auto_filter.ref = "A%d:R%d" % (BANNER + 1, fl)

    # --- resultados
    st.put(ws, "G4", "Parámetros geomorfológicos", fill=GREEN, color="FFFFFF", bold=True, merge="R4")
    a, p, lm = v["area"], v["perimetro"], v["longitud"]
    has = lambda cells, expr: '=IF(COUNT(%s)<%d,"%s",%s)' % (",".join(cells), len(cells), NONE, expr)  # noqa: E731
    filled = "SUM(%s)" % rng("F")
    tab = lambda expr: '=IF(OR(COUNT(%s,%s,%s,%s)<4,%s=0),"%s",%s)' % (zlo, zhi, step, v["pixel"], filled, NONE, expr)  # noqa: E731
    H = "(%s-%s)" % (zhi, zlo)
    trap = "SUMPRODUCT((%s-%s)*(%s+%s))/2" % (rng("N"), rng("N", f0, fl - 1), rng("O"), rng("O", f0, fl - 1))
    slope = "(%s-%s)/(%s*1000)" % (v["cauce_zini"], v["cauce_zfin"], v["cauce_km"])
    form = {
        "area_km2": has([a], "%s/1000000" % a), "kc": has([a, p], "0.282*%s/SQRT(%s)" % (p, a)), "re": has([a, lm], "1.128*SQRT(%s)/%s" % (a, lm)),
        "kf": has([a, lm], "%s/%s^2" % (a, lm)), "rc": has([a, p], "4*PI()*%s/%s^2" % (a, p)), "desnivel": has([zlo, zhi], "%s-%s" % (zhi, zlo)),
        "media": tab("SUM(%s)/SUM(%s)" % (rng("L"), rng("G"))), "mediana": tab("SUM(%s)" % rng("R")),
        "frecuente": tab('INDEX(%s,MATCH(MAX(%s),%s,0))' % (rng("D"), rng("H"), rng("H"))),
        "ponderada": tab("%s+%s*%s" % (zlo, res["integral"], H)), "ponderada_simple": tab("%s+SUM(%s)/(%s*100)*%s" % (zlo, rng("I"), n_cell, H)),
        "integral": tab(trap), "pc": has([zlo, zhi, p], "2*%s/%s" % (H, p)),
        "dd": has([a, v["corrientes_km"]], "%s/(%s/1000000)" % (v["corrientes_km"], a)),
        "L": '=IF(COUNT(%s,%s)<2,"%s",IF(%s^2<16*%s,"%s",(%s+SQRT(%s^2-16*%s))/4000))' % (a, p, NONE, p, a, NONE, p, p, a),
        "l": '=IF(ISNUMBER(%s),%s/1000000/%s,"%s")' % (big, a, big, NONE),
        "pend_cauce": has([v["cauce_km"], v["cauce_zini"], v["cauce_zfin"]], "100*" + slope),
        "tc_h": '=IF(ISNUMBER(%s),IF(%s>0,0.0195*(%s*1000)^0.77*(%s/100)^-0.385/60,"%s"),"%s")' % (res["pend_cauce"], res["pend_cauce"], v["cauce_km"], res["pend_cauce"], NONE, NONE),
        "cobertura": '=IF(OR(N(%s)=0,%s=0),"%s",%s/%s*100)' % (a, filled, NONE, filled, a),
    }
    r_ = res
    read = {
        "area_km2": '=IF(ISNUMBER(%s),"Cuenca ","")&' % r_["area_km2"] + _classes(r_["area_km2"], SIZE), "kc": '=IF(ISNUMBER(%s),"Forma ","")&' % r_["kc"] + _classes(r_["kc"], KC), "re": '=IF(ISNUMBER(%s),"Forma ","")&' % r_["re"] + _classes(r_["re"], RE), "kf": '=IF(ISNUMBER(%s),"Forma ","")&' % r_["kf"] + _classes(r_["kf"], KF),
        "rc": '=IF(ISNUMBER({0}),IF({0}<0.4,"Contorno alargado o irregular",IF({0}<0.7,"Contorno intermedio","Cercana a un círculo")),"")'.format(r_["rc"]),
        "desnivel": '=IF(ISNUMBER({0}),"De "&FIXED({1},0)&" a "&FIXED({2},0)&" m","")'.format(r_["desnivel"], zlo, zhi),
        "media": "Promedio del relieve según el área de cada franja", "mediana": "La mitad de la cuenca está más arriba de esta cota",
        "frecuente": '=IF(COUNT(%s)=0,"",FIXED(MAX(%s),1)&" %% del área; está marcada en la tabla")' % (r_["media"], rng("H")), "ponderada": "Con la curva hipsométrica; debe parecerse a la altitud media",
        "ponderada_simple": "Suma franjas completas y queda más alta; úsala sólo para comparar con trabajos que la usaron", "integral": '=IF(ISNUMBER(%s),"Cuenca ","")&' % r_["integral"] + _classes(r_["integral"], AGE),
        "pc": '=IF(ISNUMBER({0}),"Equivale a "&FIXED(100*{0},1)&" %"&IF(ISNUMBER({1}),"; el terreno, medido en el MDE, tiene "&FIXED({1},1)&" %",""),"")'.format(r_["pc"], v["pend_pct"]),
        "dd": '=IF(ISNUMBER({0}),"Cuenca "&{1}&"; compara sólo redes trazadas con el mismo detalle","Falta la longitud total de corrientes")'.format(r_["dd"], _classes(r_["dd"], DD)),
        "L": '=IF(ISNUMBER({0}),"El lado mayor es "&FIXED({0}/{1},1)&" veces el menor",IF(COUNT({2},{3})=2,"No existe: la cuenca es más compacta que un cuadrado (Kc < 1.128)",""))'.format(big, small, a, p),
        "l": "", "pend_cauce": '=IF(ISNUMBER(%s),"","Faltan los datos del cauce principal")' % r_["pend_cauce"], "tc_h": "Tiempo del punto más lejano a la salida; orientativo",
        "cobertura": '=IF({0}>{1},"Faltan renglones: usa un intervalo mayor",IF(ISNUMBER({2}),IF(ABS({2}-100)<=2,"Correcto: la tabla cubre la cuenca","Revisa los píxeles, su tamaño o el área"),""))'.format(n_cell, rows, r_["cobertura"]),
    }
    for k in RESULTS:
        name, unit, _formula, fmt = FORMULAS[k]
        r = RES[k]
        st.put(ws, "G%d" % r, name, merge="I%d" % r)
        st.put(ws, "J%d" % r, form[k], fmt, bold=True, h="right")
        st.put(ws, "K%d" % r, unit, color=GRAY)
        st.put(ws, "L%d" % r, read[k] or None, merge="R%d" % r, color=GRAY)

    # --- lectura automática
    kc, re_, dd, ih = r_["kc"], r_["re"], r_["dd"], r_["integral"]
    texts = [
        '=IF(COUNT({kc},{re})<2,"Forma: faltan el área, el perímetro o la longitud máxima.","Forma: mide "&FIXED({a},2)&" km². Por su Kc de "&FIXED({kc},3)&" es "&{ckc}&", y por su relación de elongación de "'
        '&FIXED({re},3)&" es "&{cre}&". "&IF(AND({kc}<1.25,{re}>=0.7),"El agua se junta rápido en la salida: hay que cuidar las crecidas repentinas.",IF(OR({kc}>=1.5,{re}<0.6),'
        '"El agua llega repartida a la salida: las crecidas son más lentas y prolongadas.","Su respuesta a la lluvia es intermedia.")))'.format(
            kc=kc, re=re_, a=r_["area_km2"], ckc=_classes(kc, KC), cre=_classes(re_, RE)),
        '=IF(ISNUMBER({ih}),"Relieve: tiene "&FIXED({h},0)&" m de desnivel. La mitad de su superficie está arriba de "&FIXED({med},0)&" m y la franja más extensa es "&{fr}&" m ("&FIXED(MAX({pct}),1)&" % del área). '
        'La integral hipsométrica de "&FIXED({ih},2)&" corresponde a una cuenca "&{cih}&".","Relieve: falta la tabla de altitudes.")'.format(
            ih=ih, h=r_["desnivel"], med=r_["mediana"], fr=r_["frecuente"], pct=rng("H"), cih=_classes(ih, AGE)),
        '=IF(ISNUMBER({dd}),"Drenaje: hay "&FIXED({dd},2)&" km de corrientes por cada km²; es una cuenca "&{cdd}&IF({pat}="","",", con patrón "&LOWER({pat}))&"."&IF(ISNUMBER({tc}),'
        '" El agua del punto más lejano tarda cerca de "&FIXED({tc},1)&" h en llegar a la salida.",""),"Drenaje: escribe la longitud total de corrientes para obtener la densidad.")'.format(
            dd=dd, cdd=_classes(dd, DD), pat=v["patron"], tc=r_["tc_h"])]
    st.put(ws, "A%d" % (TEXT_ROW - 1), "Lectura de los resultados (se escribe sola)", fill=GREEN, color="FFFFFF", bold=True, merge="R%d" % (TEXT_ROW - 1))
    for i, x in enumerate(texts):
        st.put(ws, "A%d" % (TEXT_ROW + i), x, wrap=True, merge="R%d" % (TEXT_ROW + i), fill=SOFT)
        ws.row_dimensions[TEXT_ROW + i].height = 31

    # --- gráficas, de tres en tres
    row = t + 2
    st.put(ws, "A%d" % row, "Gráficas", size=13, bold=True, color=DARK, box=False)
    tiles = [_bars(ws, "1. Distribución de frecuencia altimétrica", "Área (km²)", 7, f1, fl, GREEN, fmt="0.0##"),
             _bars(ws, "2. Frecuencias altimétricas relativas", "Área (%)", 8, f1, fl, GREEN, labels="0.0"),
             _bars(ws, "3. Frecuencias altimétricas relativas acumuladas", "Área acumulada (%)", 9, f1, fl, "7FB8B1", trend=True)]
    norm = _curve("5. Curva hipsométrica normalizada", "Área relativa (a/A)", "Altura relativa (h/H)")
    _line(norm, ws, 14, 15, f0, fl, GREEN)
    for ax in (norm.x_axis, norm.y_axis):
        ax.scaling.min, ax.scaling.max, ax.majorUnit, ax.number_format = 0, 1, .2, "0.0"
    absol = _curve("5b. Curva hipsométrica con altitudes reales", "Área sobre la cota (km²)", "Altitud (m)")
    _line(absol, ws, 10, 13, f0, fl, "C2570C")
    absol.x_axis.scaling.min = 0
    if b.get("zmin") is not None and b.get("zmax") is not None:
        top_, bottom_, _n = limits(b["zmin"], b["zmax"], b["step"])
        absol.y_axis.scaling.min, absol.y_axis.scaling.max = bottom_, top_
    tiles += [norm, absol, _rectangle(ws, f1, fl)]
    under = row + 1
    orders, profile = b.get("orders") or [], b.get("profile") or []
    height, wide, tall = 18, 552, 350        # renglones que ocupa cada gráfica y su tamaño en píxeles
    widths = _pixels(ws, 18)
    _break(ws, row)
    third = bool(b.get("image") or orders or profile or template)
    data_row = under + height * (3 if third else 2) + 1
    if orders or template:
        o1, olast = data_row + 2, data_row + 1 + max(len(orders), 7 if template else 2)
        st.put(ws, "A%d" % data_row, "Red de drenaje por orden de Strahler", fill=GREEN, color="FFFFFF", bold=True, merge="E%d" % data_row)
        for col, h in zip("ABCDE", ("Orden", "Corrientes", "Longitud (km)", "Longitud media (km)", "Relación de bifurcación (Rb)")):
            st.put(ws, "%s%d" % (col, o1 - 1), h, fill=SOFT, bold=True, size=9, wrap=True, h="center")
        ws.row_dimensions[o1 - 1].height = 40
        for i, r in enumerate(range(o1, olast + 1)):
            o = orders[i] if i < len(orders) else (i + 1, None, None)
            st.put(ws, "A%d" % r, o[0], h="center")
            st.put(ws, "B%d" % r, o[1], "#,##0", fill=INPUT, color="1D4ED8")
            st.put(ws, "C%d" % r, o[2], "#,##0.00", fill=INPUT, color="1D4ED8")
            st.put(ws, "D%d" % r, '=IF(N(B{0})>0,C{0}/B{0},"")'.format(r), "0.00")
            st.put(ws, "E%d" % r, '=IF(N(B%d)>0,B%d/B%d,"")' % (r + 1, r, r + 1) if r < olast else None, "0.00")
        st.put(ws, "A%d" % (olast + 1), "Total", bold=True, fill=SOFT)
        st.put(ws, "B%d" % (olast + 1), "=SUM(B%d:B%d)" % (o1, olast), "#,##0", bold=True, fill=SOFT)
        st.put(ws, "C%d" % (olast + 1), "=SUM(C%d:C%d)" % (o1, olast), "#,##0.00", bold=True, fill=SOFT)
        st.put(ws, "D%d" % (olast + 1), "Rb media", bold=True, fill=SOFT, h="right")
        st.put(ws, "E%d" % (olast + 1), '=IF(COUNT(E%d:E%d)=0,"%s",AVERAGE(E%d:E%d))' % (o1, olast, NONE, o1, olast), "0.00", bold=True, fill=SOFT)
        from openpyxl.chart import BarChart, Reference
        ch = BarChart()
        ch.type, ch.gapWidth = "col", 50
        ch.add_data(Reference(ws, min_col=2, min_row=o1, max_row=olast), titles_from_data=False)
        ch.set_categories(Reference(ws, min_col=1, min_row=o1, max_row=olast))
        _dress(ch, "7. Corrientes por orden de Strahler", "Orden", "Número de corrientes")
        ch.series[0].graphicalProperties.solidFill = SERIES[4]
        from openpyxl.chart.label import DataLabelList
        ch.series[0].dLbls = DataLabelList(showVal=True, showSerName=False, showCatName=False, showLegendKey=False, showPercent=False)
        tiles.append(ch)
    if profile or template:
        p1, plast = data_row + 2, data_row + 1 + (len(profile) or 20)
        st.put(ws, "H%d" % data_row, "Perfil del cauce principal", fill=GREEN, color="FFFFFF", bold=True, merge="I%d" % data_row)
        st.put(ws, "H%d" % (p1 - 1), "Distancia (km)", fill=SOFT, bold=True, size=9, wrap=True, h="center")
        st.put(ws, "I%d" % (p1 - 1), "Elevación (m)", fill=SOFT, bold=True, size=9, wrap=True, h="center")
        for i, r in enumerate(range(p1, plast + 1)):
            d, z = profile[i] if i < len(profile) else (None, None)
            st.put(ws, "H%d" % r, d, "0.00", fill=INPUT, color="1D4ED8")
            st.put(ws, "I%d" % r, z, "#,##0.0", fill=INPUT, color="1D4ED8")
        ch = _curve("8. Perfil longitudinal del cauce principal", "Distancia desde donde nace (km)", "Elevación (m)")
        _line(ch, ws, 8, 9, p1, plast, SERIES[4], marker=False)
        ch.x_axis.scaling.min = 0
        if profile:
            zs = [z for _d, z in profile]
            unit = pick_step(max(zs) - min(zs) or 1, 8)
            ch.y_axis.scaling.min, ch.y_axis.scaling.max = math.floor(min(zs) / unit) * unit, math.ceil(max(zs) / unit) * unit
        tiles.append(ch)
    for i, ch in enumerate(tiles):
        _place(ws, ch, (i % 3) * (wide + 10), under + (i // 3) * height, widths, (wide, tall))
        ws.add_chart(ch)
    if b.get("image"):
        from openpyxl.drawing.image import Image
        im = Image(b["image"])
        f = min(float(wide) / im.width, float(tall) / im.height)
        im.width, im.height = int(im.width * f), int(im.height * f)
        spot = len(tiles)
        _place(ws, im, (spot % 3) * (wide + 10) + (wide - im.width) // 2, under + (spot // 3) * height, widths, (im.width, im.height))
        ws.add_image(im)
    ws.freeze_panes = "A3"
    _page(ws)
    return ws, (f0, fl)


def _page(ws):
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = ws.page_margins.right = .4
    ws.page_margins.top = ws.page_margins.bottom = .5


# ------------------------------------------------------------------------------------------ resumen y guía
def _summary(wb, st, sheets, title, template):
    from openpyxl.chart import BarChart, Reference
    from openpyxl.utils import get_column_letter as L
    ws = wb["Resumen"]
    ws.sheet_view.showGridLines, ws.sheet_view.zoomScale = False, 90
    ws.sheet_properties.tabColor = DARK
    n = len(sheets)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 50, 9
    for i in range(n):
        ws.column_dimensions[L(3 + i)].width = 23
    fcol = L(3 + n)
    ws.column_dimensions[fcol].width = 52
    st.put(ws, "A1", _safe(title), size=18, bold=True, color=DARK, box=False)
    ws.row_dimensions[1].height = 28
    st.put(ws, "A2", "Cada valor viene de la hoja de su cuenca; aquí no hay que escribir nada. En «Guía» está qué significa cada parámetro.", size=9, color=GRAY, box=False)
    st.put(ws, "A4", "Parámetro", fill=GREEN, color="FFFFFF", bold=True)
    st.put(ws, "B4", "Unidad", fill=GREEN, color="FFFFFF", bold=True)
    st.put(ws, "%s4" % fcol, "Fórmula", fill=GREEN, color="FFFFFF", bold=True)
    for i, (ws_b, _r) in enumerate(sheets):
        q = _q(ws_b.title)
        c = st.put(ws, "%s4" % L(3 + i), '=IF({0}!$D$5="","Sin nombre",{0}!$D$5)'.format(q), fill=GREEN, color="FFFFFF", bold=True, h="center", wrap=True)
        c.hyperlink = "#%s!A1" % q
        c.font = st.font(bold=True, color="FFFFFF")
    pick = lambda q, ref: '=IF({0}!{1}="","{2}",{0}!{1})'.format(q, ref, NONE)  # noqa: E731
    groups = [("Datos generales", [("in", "tipo"), ("in", "orientacion"), ("in", "patron"), ("res", "area_km2"), ("in", "perimetro"), ("in", "longitud")]),
              ("Forma", [("res", k) for k in ("kc", "re", "kf", "rc", "L", "l")]),
              ("Altitudes y relieve", [("in", "zmin"), ("in", "zmax")] + [("res", k) for k in ("desnivel", "media", "mediana", "frecuente", "ponderada", "ponderada_simple", "integral", "pc")]),
              ("Drenaje", [("in", "corrientes_km"), ("res", "dd"), ("in", "cauce_km"), ("res", "pend_cauce"), ("res", "tc_h")])]
    names = {k: (l, u) for k, l, u in INPUTS}
    r, at = 5, {}
    for group, items in groups:
        st.put(ws, "A%d" % r, group, bold=True, fill=SOFT, color=DARK, merge="%s%d" % (fcol, r))
        r += 1
        for kind, k in items:
            name, unit = names[k] if kind == "in" else FORMULAS[k][:2]
            at[k] = r
            st.put(ws, "A%d" % r, name)
            st.put(ws, "B%d" % r, unit, color=GRAY)
            for i, (ws_b, _x) in enumerate(sheets):
                ref = "$D$%d" % ROW[k] if kind == "in" else "$J$%d" % RES[k]
                st.put(ws, "%s%d" % (L(3 + i), r), pick(_q(ws_b.title), ref), FORMULAS[k][3] if kind == "res" else "#,##0.00" if unit == "km" else "#,##0.0" if unit else "@",
                       h="center" if k in ("tipo", "orientacion", "patron", "frecuente") else "right", wrap=k in ("tipo", "orientacion", "patron"))
            if k == "orientacion":
                ws.row_dimensions[r].height = 27
            st.put(ws, "%s%d" % (fcol, r), FORMULAS[k][2] if kind == "res" else "Dato de entrada", color=GRAY)
            r += 1
    last = L(2 + n)
    if n > 1:
        best = lambda k, fn: 'INDEX($C$4:${0}$4,MATCH({1}($C${2}:${0}${2}),$C${2}:${0}${2},0))'.format(last, fn, at[k])  # noqa: E731
        some = lambda k: "COUNT($C$%d:$%s$%d)>1" % (at[k], last, at[k])  # noqa: E731
        lines = [('kc', '"La más compacta es "&%s&" (Kc más bajo) y la más alargada o irregular, "&%s&" (Kc más alto)."' % (best("kc", "MIN"), best("kc", "MAX"))),
                 ('area_km2', '"La más grande es "&%s&" y la más pequeña, "&%s&"."' % (best("area_km2", "MAX"), best("area_km2", "MIN"))),
                 ('media', '"La más alta en promedio es "&%s&"; la que conserva más relieve por erosionar, "&%s&" (mayor integral hipsométrica)."' % (best("media", "MAX"), best("integral", "MAX"))),
                 ('dd', '"La red de drenaje más densa es la de "&%s&" y la menos densa, la de "&%s&"."' % (best("dd", "MAX"), best("dd", "MIN")))]
        r += 1
        st.put(ws, "A%d" % r, "Comparación (se escribe sola)", fill=GREEN, color="FFFFFF", bold=True, merge="%s%d" % (fcol, r))
        for k, x in lines:
            r += 1
            st.put(ws, "A%d" % r, '=IF(%s,%s,"")' % (some(k), x), merge="%s%d" % (fcol, r), fill=SOFT)
    r += 2
    st.put(ws, "A%d" % r, "Gráficas comparativas", size=13, bold=True, color=DARK, box=False)
    hyp = _curve("Curvas hipsométricas normalizadas", "Área relativa (a/A)", "Altura relativa (h/H)", legend="b")
    from openpyxl.chart.data_source import StrRef
    from openpyxl.chart.series import SeriesLabel
    for i, (ws_b, (f0, fl)) in enumerate(sheets):
        s = _line(hyp, ws_b, 14, 15, f0, fl, SERIES[i % 8], marker=n <= 4, dash=None if i < 8 else "dash")
        s.tx = SeriesLabel(strRef=StrRef("Resumen!$%s$4" % L(3 + i)))
    for ax in (hyp.x_axis, hyp.y_axis):
        ax.scaling.min, ax.scaling.max, ax.majorUnit, ax.number_format = 0, 1, .2, "0.0"

    def columns(title, keys, axis, fmt, one):
        ch = BarChart()
        ch.type, ch.gapWidth = "col", 60
        from openpyxl.chart.label import DataLabelList
        for j, k in enumerate(keys):
            ch.add_data(Reference(ws, min_col=3, max_col=2 + n, min_row=at[k]), from_rows=True, titles_from_data=False)
            s = ch.series[-1]
            s.graphicalProperties.solidFill = one or SERIES[j]
            if not one:
                s.tx = SeriesLabel(v={"kc": "Kc", "re": "Re", "kf": "Kf"}[k])
            s.dLbls = DataLabelList(showVal=True, showSerName=False, showCatName=False, showLegendKey=False, showPercent=False, numFmt=fmt, txPr=_text(750))
        ch.set_categories(Reference(ws, min_col=3, max_col=2 + n, min_row=4))
        _dress(ch, title, None, axis, legend=None if one else "b", fmt=(None, fmt))
        ch.y_axis.scaling.min = 0
        return ch
    charts = [hyp, columns("Índices de forma", ("kc", "re", "kf"), "Valor", "0.00", None), columns("Área", ("area_km2",), "km²", "0.0", GREEN),
              columns("Densidad de drenaje", ("dd",), "km de corrientes por km²", "0.00", SERIES[4])]
    _break(ws, r)
    widths = _pixels(ws, 3 + n)
    for i, ch in enumerate(charts):
        _place(ws, ch, (i % 2) * 640, r + 1 + (i // 2) * 20, widths, (630, 385))
        ws.add_chart(ch)
    ws.freeze_panes = "C5"
    _page(ws)


def _guide(wb, st, template):
    ws = wb.create_sheet("Guía")
    ws.sheet_view.showGridLines = False
    for c, w in zip("ABCDEF", (30, 38, 40, 40, 36, 24)):
        ws.column_dimensions[c].width = w
    st.put(ws, "A1", "Guía de los parámetros", size=18, bold=True, color=DARK, box=False)
    ws.row_dimensions[1].height = 28
    for c, h in zip("ABCDEF", ("Parámetro", "¿Qué compara?", "Un valor alto significa", "Un valor bajo significa", "Rango típico", "Fuente")):
        st.put(ws, c + "3", h, fill=GREEN, color="FFFFFF", bold=True)
    r = 4
    for g in GUIDE:
        for c, x in zip("ABCDEF", g):
            st.put(ws, "%s%d" % (c, r), x, wrap=True, bold=c == "A", v="top")
        ws.row_dimensions[r].height = 42
        r += 1
    r += 1
    notes = [("Cómo usar este libro", [
        "1. En la hoja de cada cuenca escribe sólo en las celdas amarillas. Lo que está en blanco o verde se calcula solo.",
        "2. Los píxeles de cada franja salen de clasificar el MDE recortado con la cuenca. La primera franja es la más alta.",
        "3. Si cambias el intervalo o las elevaciones, los límites de la tabla se acomodan; vuelve a escribir los píxeles.",
        "4. El rectángulo equivalente y las gráficas se actualizan con la tabla."]
        + (["5. Si sobran renglones, usa el filtro de la columna «N.º» y quita «(Vacías)»: también desaparecen de las gráficas."] if template else [])),
        ("Cómo se calculó", [
            "Longitud máxima: la línea recta más larga entre dos puntos del contorno de la cuenca.",
            "Curva hipsométrica: cada punto usa la cota real. La primera franja empieza en la elevación máxima y la última termina en la mínima.",
            "Altitud mediana: se interpola dentro de la franja donde el área acumulada llega a 50 %.",
            "Densidad de drenaje: depende del detalle de la red. Compara sólo cuencas trazadas con la misma fuente y escala.",
            "Clases de forma, tamaño y drenaje: son convenciones de la literatura. Los límites cambian un poco entre autores."]),
        ("Patrones de drenaje", [
            "Dendrítico: ramas de árbol, roca homogénea.   Paralelo: corrientes en la misma dirección, pendiente fuerte.   Enrejado: ángulos rectos, capas plegadas.",
            "Rectangular: giros de 90°, fracturas y fallas.   Radial: sale de un centro, volcanes y domos.   Anular: anillos, domos erosionados."])]
    for head, lines in notes:
        st.put(ws, "A%d" % r, head, fill=GREEN, color="FFFFFF", bold=True, merge="F%d" % r)
        r += 1
        for x in lines:
            st.put(ws, "A%d" % r, x, merge="F%d" % r, wrap=True)
            ws.row_dimensions[r].height = 18
            r += 1
        r += 1
    _page(ws)


def write(basins, path, title="Parámetros geomorfológicos de cuencas", template=False, rows=20):
    """Escribe el libro. Cada cuenca es un dict con las claves de INPUTS y `counts` (píxeles de la franja más alta a la más baja), y si hay,
    `orders` [(orden, número, km)], `profile` [(km, m)], `image` (PNG) y `source` (de dónde salió)."""
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.title = "Resumen"
    st, used, sheets = _Styles(), {"resumen", "guía", "guia"}, []
    for b in basins:
        n = rows if template else limits(b["zmin"], b["zmax"], b["step"])[2]
        if n > MAX_CLASSES:
            raise ValueError("Con ese intervalo salen %d franjas; usa uno mayor (máximo %d franjas)." % (n, MAX_CLASSES))
        sheets.append(_basin_sheet(wb, st, b, sheet_name(b.get("name") or "Cuenca", used), n, template))
    _summary(wb, st, sheets, title, template)
    _guide(wb, st, template)
    wb.calculation.fullCalcOnLoad = True
    wb.save(path)
    return path


def blank(path, count=3, rows=20):
    return write([{"name": "Cuenca %d" % (i + 1), "step": 100, "pixel": 15} for i in range(count)], path, template=True, rows=rows)
