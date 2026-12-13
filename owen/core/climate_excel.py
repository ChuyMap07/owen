"""Climograma en Excel (.xlsx) con openpyxl: tabla de normales y gráfica nativa (barras de precipitación y línea
de temperatura en un segundo eje), más una hoja con la explicación del clima. Se puede editar en Excel."""

from . import climate


def available():
    try:
        import openpyxl  # noqa: F401
        return True
    except ImportError:
        return False


def write(normals, result, path, style="gaussen"):
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, LineChart, Reference
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    t, p = climate.series(normals)
    st = normals.get("station", {})
    wb = Workbook()
    ws = wb.active
    ws.title = "Climograma"
    bold = Font(bold=True)
    ws["A1"] = "Climograma · %s %s" % (st.get("clave", ""), st.get("nombre", ""))
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "%s · lat %s, lon %s, altitud %s m · Normales %s (SMN-CONAGUA)" % (
        ", ".join(x.title() for x in (st.get("municipio"), st.get("estado")) if x), st.get("lat"), st.get("lon"),
        st.get("alt"), normals.get("period") or "")
    ws["A3"] = "Clima (Köppen-García): %s — %s" % (result["formula"], result["name"])
    ws["A3"].font = bold
    head = ["Mes", "T media (°C)", "T máxima (°C)", "T mínima (°C)", "Precipitación (mm)", "Días con lluvia"]
    if style == "gaussen":
        head.append("2T (Gaussen)")
    ws.append([])
    ws.append(head)
    hrow = ws.max_row
    fill = PatternFill("solid", fgColor="DCE7F7")
    for c in range(1, len(head) + 1):
        ws.cell(hrow, c).font = bold
        ws.cell(hrow, c).fill = fill
        ws.cell(hrow, c).alignment = Alignment(horizontal="center", wrap_text=True)
    get = lambda k, i: (normals.get(k, {}).get("normal") or [None] * 12)[i]  # noqa: E731
    for i, m in enumerate(climate.MONTH_NAMES):
        row = [m.capitalize(), t[i], get("tmax", i), get("tmin", i), p[i], get("dias_lluvia", i)]
        if style == "gaussen":
            row.append(round(2 * t[i], 1))
        ws.append(row)
    first, last = hrow + 1, hrow + 12
    ws.append(["Anual", round(sum(t) / 12.0, 1), None, None, round(sum(p), 1)])
    for c in range(1, 8):
        ws.cell(last + 1, c).font = bold
    for col, width in zip("ABCDEFG", (14, 13, 13, 13, 17, 14, 13)):
        ws.column_dimensions[col].width = width
    bars = BarChart()
    bars.type = "col"
    bars.title = "Climograma · %s %s" % (st.get("clave", ""), st.get("nombre", ""))
    bars.y_axis.title = "Precipitación (mm)"
    bars.x_axis.title = None
    bars.add_data(Reference(ws, min_col=5, min_row=hrow, max_row=last), titles_from_data=True)
    bars.set_categories(Reference(ws, min_col=1, min_row=first, max_row=last))
    bars.series[0].graphicalProperties.solidFill = "3B82F6"
    bars.gapWidth = 40
    line = LineChart()
    line.add_data(Reference(ws, min_col=2, min_row=hrow, max_row=last), titles_from_data=True)
    line.series[0].graphicalProperties.line.solidFill = "DC2626"
    line.series[0].graphicalProperties.line.width = 38000
    line.series[0].marker.symbol = "circle"
    line.series[0].smooth = False
    if style != "gaussen":
        for col, color in ((3, "FCA5A5"), (4, "FDBA74")):
            if all(ws.cell(r, col).value is not None for r in range(first, last + 1)):
                line.add_data(Reference(ws, min_col=col, min_row=hrow, max_row=last), titles_from_data=True)
                s = line.series[-1]
                s.graphicalProperties.line.solidFill = color
                s.graphicalProperties.line.dashStyle = "dash"
    line.y_axis.axId = 200
    line.y_axis.title = "Temperatura (°C)"
    line.y_axis.crosses = "max"
    if style == "gaussen":                       # P = 2T: la escala de precipitación es el doble de la de temperatura
        import math
        top = max(10, math.ceil(max(max(t), max(p) / 2.0) / 5.0) * 5)
        low = min(0, math.floor(min(t) / 5.0) * 5)
        line.y_axis.scaling.min, line.y_axis.scaling.max = low, top
        bars.y_axis.scaling.min, bars.y_axis.scaling.max = 2 * low, 2 * top
    bars.y_axis.majorGridlines = None
    bars += line
    bars.height, bars.width = 11, 22
    bars.legend.position = "b"
    ws.add_chart(bars, "I2")
    ex = wb.create_sheet("Clima")
    ex["A1"] = "Clima de la estación %s — %s (normales %s)" % (st.get("clave", ""), st.get("nombre", ""),
                                                             normals.get("period") or "")
    ex["A1"].font = Font(bold=True, size=13)
    r = 3
    for title, text in result["steps"]:
        ex.cell(r, 1, title).font = bold
        ex.cell(r, 2, text).alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    for note in result["notes"]:
        ex.cell(r, 1, "Nota").font = bold
        ex.cell(r, 2, note).alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    ex.cell(r + 1, 1, climate.SOURCES)
    ex.column_dimensions["A"].width = 30
    ex.column_dimensions[get_column_letter(2)].width = 110
    wb.save(path)
    return path
